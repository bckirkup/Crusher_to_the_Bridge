"""Epidemic takeoff vs fizzle labels for campaign derived metrics / Stan Stage A.

Gate C3 passenger-channel VSP posting & diurnal-invariant sustained-transmission
rule (ADV-098 / ADV-109):

**Primary Gate C3 Takeoff (``epidemic_took_off``):**
- When passenger reported attack-rate telemetry is available (via explicit
  ``pax_reported_ar`` or per-epoch timeseries fields such as
  ``reported_case_rate_passenger`` / ``reported_case_attack_rate_passenger`` /
  ``pax_reported_ar`` / ``summary["reported_case_rate_passenger"]``), primary
  takeoff aligns directly onto CDC VSP passenger-channel posting
  (``pax_reported_ar >= 0.03``; ``VSP_PASSENGER_POSTING_THRESHOLD``). This
  guarantees:
  1. Zero false admissions of non-posted ``< 3.0%`` ``SUSPECTED``-only voyages
     (e.g., N20 ``s8120``/``s8105`` at ``2.71%`` passenger AR).
  2. Zero false admissions of crew-only clusters (e.g., ``3/150 = 2.0%`` or
     ``>= 3.0%`` crew AR with ``0%`` passenger reported AR).
  3. Zero false drops of genuine fast ``>= 3.0%`` VSP-posted outbreaks whose
     latent ``new_infections`` wave peaked ~36 h earlier due to incubation and
     infirmary reporting lag.
- When passenger reported AR telemetry is absent (incidence-only synthetic
  timeseries), ``epidemic_took_off`` requires a posted VSP trigger token
  (``CONFIRMED`` / ``CONFIRM`` / ``LOCKDOWN``; never ``SUSPECTED`` alone) and
  delegates to the strictly causal, clock-aware, diurnal-invariant rolling-window
  diagnostic ``sustained_transmission_at_onset``.

**Secondary Sustained-Transmission Diagnostic (``sustained_transmission_at_onset``):**
- Window length ``W`` resolves from explicit ``window_epochs``, else from
  ``SimClock.epochs_per_day`` (via ``clock`` or ``epoch_duration_hours``), else
  ``DEFAULT_TAKEOFF_WINDOW_EPOCHS`` (24 hourly epochs).
- For Day 3+ (``onset >= 2 * W - 1``): compares disjoint full daily windows
  ``D(onset)`` vs ``D(onset - W)`` via ``daily_incidence_growth``
  (``matched_curr > 0 and matched_curr >= matched_prev``).
- For Day 2 (``W <= onset < 2 * W - 1``): when the matched Day-1 reference slice
  is active (``matched_prev > 0``), uses exact matched-phase diurnal cancellation
  (``matched_curr > 0 and matched_curr >= matched_prev``). When ``matched_prev == 0``
  (overnight inactive Day-1 reference such as ``h = 25``), falls back to
  active-span half-window comparison on completed Day 1 (when ``matched_curr == 0``,
  preventing false drops on overnight pauses of growing waves) or through ``onset``
  (when ``matched_curr > 0``, preventing ``100 -> 1`` Day-1 peak collapses from
  masquerading as takeoff).
- For Day 1 sub-daily onsets (``2 <= onset < W``): compares equal contiguous
  active-span half-windows (``curr_half > 0 and curr_half >= prev_half``) without
  fragile single-hour terminal-step checks (so a ``5 -> 2`` lunch-hour dip on a
  growing wave is not falsely rejected).
- Strictly causal: reads only ``timeseries[: onset + 1]``.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from engines.sim_clock import HOURS, SimClock

# Pre-registered diurnal cycle length (epochs at 1 h/epoch; one full ship day).
DEFAULT_TAKEOFF_WINDOW_EPOCHS: int = 24

# CDC VSP passenger-channel outbreak posting threshold (matches A9_POSTING_THRESHOLD).
VSP_PASSENGER_POSTING_THRESHOLD: float = 0.03

# Engine tokens indicating a posted VSP outbreak threshold (>= 3% CONFIRMED / LOCKDOWN).
_VSP_POSTED = frozenset(
    {
        "CONFIRMED",
        "CONFIRM",
        "LOCKDOWN",
    }
)

# Engine tokens indicating any reactive VSP escalation (including 2% SUSPECTED).
_VSP_ACTIVE = frozenset(
    {
        "SUSPECTED",
        "SUSPECT",
        *_VSP_POSTED,
    }
)

_PAX_AR_KEYS: tuple[str, ...] = (
    "reported_case_rate_passenger",
    "reported_case_attack_rate_passenger",
    "pax_reported_ar",
)


def _status_token(raw: Any) -> str:
    return str(raw if raw is not None else "none").strip().upper()


def _coerce_finite_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val if math.isfinite(val) else None


def _extract_passenger_reported_ar(point: Mapping[str, Any]) -> float | None:
    """Extract passenger reported AR from an epoch record if present."""
    for key in _PAX_AR_KEYS:
        val = _coerce_finite_float(point.get(key))
        if val is not None:
            return val
    summary = point.get("summary")
    if isinstance(summary, Mapping):
        for key in _PAX_AR_KEYS:
            val = _coerce_finite_float(summary.get(key))
            if val is not None:
                return val
    reported_pax = _coerce_finite_float(
        point.get("cumulative_reported_cases_passenger", point.get("reported_pax")),
    )
    n_pax = _coerce_finite_float(point.get("passenger_complement", point.get("n_pax")))
    if reported_pax is not None and n_pax is not None and n_pax > 0.0:
        return reported_pax / n_pax
    return None


def resolve_takeoff_window_epochs(
    *,
    window_epochs: int | None = None,
    clock: SimClock | None = None,
    epoch_duration_hours: float | None = None,
) -> int:
    """Resolve the one-day takeoff window length in epochs.

    Precedence: explicit ``window_epochs`` > ``clock`` > ``epoch_duration_hours``
    > ``DEFAULT_TAKEOFF_WINDOW_EPOCHS`` (24 hourly epochs).
    """
    if window_epochs is not None:
        resolved = int(window_epochs)
        if resolved < 1:
            raise ValueError(f"window_epochs must be >= 1, got {window_epochs}")
        return resolved
    if clock is not None and epoch_duration_hours is not None:
        if abs(clock.epoch_duration_hours - float(epoch_duration_hours)) > 1e-9:
            raise ValueError(
                f"clock.epoch_duration_hours ({clock.epoch_duration_hours}) "
                f"disagrees with epoch_duration_hours ({epoch_duration_hours})",
            )
    if clock is not None:
        return max(1, int(round(clock.epochs_per_day)))
    if epoch_duration_hours is not None:
        resolved_clock = SimClock(
            epoch_duration_hours=float(epoch_duration_hours),
            mode=HOURS,
        )
        return max(1, int(round(resolved_clock.epochs_per_day)))
    return DEFAULT_TAKEOFF_WINDOW_EPOCHS


def _incidence_series(timeseries: Sequence[Mapping[str, Any]]) -> list[int]:
    """Per-epoch new infections; prefer ``new_infections``, else Δ(I+R)."""
    inc: list[int] = []
    prev_ever = 0
    for point in timeseries:
        if "new_infections" in point and point.get("new_infections") is not None:
            inc.append(max(0, int(point.get("new_infections") or 0)))
            prev_ever = int(point.get("infected", 0) or 0) + int(
                point.get("recovered", 0) or 0
            )
            continue
        ever = int(point.get("infected", 0) or 0) + int(
            point.get("recovered", 0) or 0
        )
        inc.append(max(0, ever - prev_ever))
        prev_ever = ever
    return inc


def first_vsp_index(timeseries: Sequence[Mapping[str, Any]]) -> int | None:
    """Index of first epoch where any VSP / reactive trigger is active."""
    for idx, point in enumerate(timeseries):
        if _status_token(point.get("trigger_status", "none")) in _VSP_ACTIVE:
            return idx
    return None


def first_vsp_posting_index(
    timeseries: Sequence[Mapping[str, Any]],
    *,
    posting_threshold: float = VSP_PASSENGER_POSTING_THRESHOLD,
) -> int | None:
    """Index of first epoch reaching passenger-channel VSP posting.

    When passenger reported AR telemetry is present in ``timeseries``, returns
    the first epoch with ``pax_reported_ar >= posting_threshold`` (strictly
    ignoring crew-only triggers and sub-3% ``SUSPECTED`` statuses). When
    passenger AR telemetry is absent, returns the first epoch carrying a posted
    status token (``CONFIRMED`` / ``CONFIRM`` / ``LOCKDOWN``).
    """
    saw_pax_ar = False
    for idx, point in enumerate(timeseries):
        pax_ar = _extract_passenger_reported_ar(point)
        if pax_ar is not None:
            saw_pax_ar = True
            if pax_ar >= posting_threshold:
                return idx
    if saw_pax_ar:
        return None
    for idx, point in enumerate(timeseries):
        if _status_token(point.get("trigger_status", "none")) in _VSP_POSTED:
            return idx
    return None


def incidence_second_difference(incidence: Sequence[int], index: int) -> int | None:
    """Legacy discrete second derivative of incidence at ``index`` (needs >=3 points).

    Retained for backward compatibility; ``sustained_transmission_at_onset`` uses
    the diurnal-invariant rolling-window growth rule ``daily_incidence_growth``.
    """
    if index < 2 or index >= len(incidence):
        return None
    return int(incidence[index]) - 2 * int(incidence[index - 1]) + int(
        incidence[index - 2]
    )


def rolling_window_incidence(
    incidence: Sequence[int],
    end_index: int,
    window_epochs: int = DEFAULT_TAKEOFF_WINDOW_EPOCHS,
) -> int | None:
    """Sum of incidence over the exact ``window_epochs`` ending at ``end_index``."""
    if window_epochs < 1 or end_index < window_epochs - 1 or end_index >= len(incidence):
        return None
    start = end_index - window_epochs + 1
    return sum(int(x) for x in incidence[start : end_index + 1])


def daily_incidence_growth(
    incidence: Sequence[int],
    onset: int,
    *,
    window_epochs: int | None = None,
    clock: SimClock | None = None,
    epoch_duration_hours: float | None = None,
) -> tuple[int, int] | None:
    """Return ``(matched_curr, matched_prev)`` at ``onset`` for diurnal-invariant growth.

    Compares strictly non-overlapping matched-phase slices:
    - For ``onset >= 2 * W - 1`` (Day 3+): exact disjoint ``W``-epoch trailing
      daily windows ``D(onset)`` and ``D(onset - W)``.
    - For ``W <= onset < 2 * W - 1`` (Day 2): the newly elapsed Day-2 slice
      ``inc[W : onset + 1]`` against the exact matched Day-1 slice
      ``inc[0 : onset - W + 1]``, whose difference equals ``D(onset) - D(W - 1)``
      without shared-overlap inflation on inactive overnight hours.
    Returns ``None`` when ``onset < W`` or out of range.
    """
    resolved_window = resolve_takeoff_window_epochs(
        window_epochs=window_epochs,
        clock=clock,
        epoch_duration_hours=epoch_duration_hours,
    )
    if onset < resolved_window or onset >= len(incidence):
        return None
    prev_end = max(resolved_window - 1, onset - resolved_window)
    matched_curr = sum(int(x) for x in incidence[prev_end + 1 : onset + 1])
    matched_prev = sum(
        int(x) for x in incidence[prev_end - resolved_window + 1 : onset - resolved_window + 1]
    )
    return matched_curr, matched_prev


def _active_span_half_growth(incidence: Sequence[int]) -> tuple[int, int]:
    """Compare equal contiguous half-windows over the active span since first incidence."""
    first_pos = next((idx for idx, val in enumerate(incidence) if int(val) > 0), None)
    if first_pos is None:
        return 0, 0
    active = incidence[first_pos:]
    if len(active) < 2:
        return 0, int(active[0])
    half = len(active) // 2
    curr_half = sum(int(x) for x in active[-half:])
    prev_half = sum(int(x) for x in active[-2 * half : -half])
    return curr_half, prev_half


def sustained_transmission_at_onset(
    timeseries: Sequence[Mapping[str, Any]],
    onset: int,
    *,
    window_epochs: int | None = None,
    clock: SimClock | None = None,
    epoch_duration_hours: float | None = None,
) -> bool:
    """Strictly causal diurnal-invariant growth diagnostic evaluated at ``onset``.

    Handles Day 3+ disjoint daily windows, Day 2 matched-phase windows with
    overnight boundary guards (preventing both ``(0, 0)`` growing-wave drops and
    ``100 -> 1`` peak-collapse false admissions at ``h = 25``), and Day 1
    sub-daily active-span half-windows without brittle single-hour terminal checks.
    """
    resolved_window = resolve_takeoff_window_epochs(
        window_epochs=window_epochs,
        clock=clock,
        epoch_duration_hours=epoch_duration_hours,
    )
    if onset < 2 or onset >= len(timeseries):
        return False
    incidence = _incidence_series(timeseries[: onset + 1])
    daily = daily_incidence_growth(
        incidence,
        onset,
        window_epochs=resolved_window,
    )
    if daily is not None:
        matched_curr, matched_prev = daily
        if onset >= 2 * resolved_window - 1 or matched_prev > 0:
            return matched_curr > 0 and matched_curr >= matched_prev
        # Day 2 with inactive Day-1 overnight reference (matched_prev == 0):
        # evaluate active-span half-windows over completed Day 1 on pure overnight
        # pauses, or through onset when Day-2 stray cases occur after collapse.
        span = incidence[:resolved_window] if matched_curr == 0 else incidence
        curr_half, prev_half = _active_span_half_growth(span)
        return curr_half > 0 and curr_half >= prev_half

    curr_half, prev_half = _active_span_half_growth(incidence)
    return curr_half > 0 and curr_half >= prev_half


def epidemic_took_off(
    timeseries: Sequence[Mapping[str, Any]],
    *,
    window_epochs: int | None = None,
    clock: SimClock | None = None,
    epoch_duration_hours: float | None = None,
    pax_reported_ar: float | None = None,
    posting_threshold: float = VSP_PASSENGER_POSTING_THRESHOLD,
) -> bool:
    """True if the voyage met Gate C3 passenger-channel VSP takeoff (ADV-098 / ADV-109).

    1. Always validates ``window_epochs`` / ``clock`` / ``epoch_duration_hours``.
    2. When ``pax_reported_ar`` is supplied explicitly or passenger reported AR
       telemetry is present in ``timeseries``, aligns directly onto CDC VSP
       passenger-channel posting (``pax_reported_ar >= posting_threshold``,
       default ``0.03``): excludes sub-3% ``SUSPECTED`` voyages and crew-only
       clusters, and never drops genuine ``>= 3%`` posted outbreaks under
       incubation/reporting lag.
    3. When passenger AR telemetry is absent (incidence-only timeseries),
       requires a posted VSP status (``CONFIRMED`` / ``LOCKDOWN``; never
       ``SUSPECTED`` alone) at ``onset >= 2`` and evaluates
       ``sustained_transmission_at_onset``.
    """
    resolved_window = resolve_takeoff_window_epochs(
        window_epochs=window_epochs,
        clock=clock,
        epoch_duration_hours=epoch_duration_hours,
    )
    if pax_reported_ar is not None:
        coerced = _coerce_finite_float(pax_reported_ar)
        return coerced is not None and coerced >= posting_threshold
    if not timeseries:
        return False

    pax_ars = [
        ar
        for point in timeseries
        if (ar := _extract_passenger_reported_ar(point)) is not None
    ]
    if pax_ars:
        return any(ar >= posting_threshold for ar in pax_ars)

    if len(timeseries) < 3:
        return False
    onset = first_vsp_posting_index(timeseries, posting_threshold=posting_threshold)
    if onset is None or onset < 2:
        return False
    return sustained_transmission_at_onset(
        timeseries,
        onset,
        window_epochs=resolved_window,
    )


def seed_established(ever_infected: int) -> bool:
    """Legacy weak signal: more than the usual 1–2 index cases."""
    return ever_infected > 2
