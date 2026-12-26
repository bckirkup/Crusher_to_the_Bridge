"""Epidemic takeoff vs fizzle labels for campaign derived metrics / Stan Stage A.

Pre-registered diurnal-invariant daily-window takeoff rule (ADV-098):

**Takeoff** — VSP / reactive escalation fires (``trigger_status`` enters
SUSPECTED/CONFIRMED/LOCKDOWN at index ``onset``) while incidence over the
trailing diurnal cycle is positive and non-declining relative to the preceding
matched-phase cycle:

- Window length ``W`` resolves from explicit ``window_epochs``, else from
  ``SimClock.epochs_per_day`` (via ``clock`` or ``epoch_duration_hours``), else
  ``DEFAULT_TAKEOFF_WINDOW_EPOCHS`` (24 hourly epochs).
- For ``onset >= W``: let ``prev_end = max(W - 1, onset - W)`` and compare the
  non-overlapping matched-phase slices
  ``matched_curr = sum(inc[prev_end + 1 : onset + 1])`` vs
  ``matched_prev = sum(inc[prev_end - W + 1 : onset - W + 1])``.
  Notice ``matched_curr - matched_prev == D(onset) - D(prev_end)`` identically
  where ``D(t) = sum(inc[t - W + 1 : t + 1])``, and for ``onset >= 2*W - 1``
  (Day 3+) the two slices are the full disjoint daily windows ``D(onset)`` and
  ``D(onset - W)``. Requiring ``matched_curr > 0 and matched_curr >= matched_prev``
  preserves exact matched-phase diurnal cancellation, accepts genuine ties on
  matched active hours, and rejects overlap-only overnight ties on early Day 2
  (where both non-overlapping slices are zero).
- For sub-daily early onsets (``2 <= onset < W``): compare equal contiguous
  pre-onset half-windows ending at ``onset`` alongside a non-declining terminal
  step (``curr_half > 0 and curr_half >= prev_half and inc[onset] >= inc[onset - 1]``).
- The classifier is strictly causal (reads only ``timeseries[: onset + 1]``)
  so post-VSP interventions never confound takeoff status.

**Fizzle** — incidence never reaches a VSP trigger, triggers before multi-epoch
growth can be established (``onset < 2``), triggers on an overlap-only overnight
tie with zero Day-2 incidence, or triggers only after matched-phase daily-window
incidence is already declining or zero.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from engines.sim_clock import HOURS, SimClock

# Pre-registered diurnal cycle length (epochs at 1 h/epoch; one full ship day).
DEFAULT_TAKEOFF_WINDOW_EPOCHS: int = 24

# Engine tokens that mean VSP / reactive escalation has kicked in.
_VSP_ACTIVE = frozenset(
    {
        "SUSPECTED",
        "SUSPECT",
        "CONFIRMED",
        "CONFIRM",
        "LOCKDOWN",
    }
)


def _status_token(raw: Any) -> str:
    return str(raw if raw is not None else "none").strip().upper()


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
    """Index of first epoch where VSP / reactive trigger is active."""
    for idx, point in enumerate(timeseries):
        if _status_token(point.get("trigger_status", "none")) in _VSP_ACTIVE:
            return idx
    return None


def incidence_second_difference(incidence: Sequence[int], index: int) -> int | None:
    """Legacy discrete second derivative of incidence at ``index`` (needs >=3 points).

    Retained for backward compatibility; ``epidemic_took_off`` uses the
    diurnal-invariant rolling-window growth rule ``daily_incidence_growth``.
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


def epidemic_took_off(
    timeseries: Sequence[Mapping[str, Any]],
    *,
    window_epochs: int | None = None,
    clock: SimClock | None = None,
    epoch_duration_hours: float | None = None,
) -> bool:
    """True if the epidemic took off into VSP without prior wave decline (ADV-098).

    Causal, clock-aware, diurnal-invariant classification evaluated at
    ``onset = first_vsp_index`` with daily window ``W``:
    1. VSP (or equivalent trigger) fires at some epoch ``onset >= 2``.
    2. When ``onset >= W``, the non-overlapping matched-phase trailing incidence
       ``matched_curr`` must be strictly positive and non-declining relative to
       its preceding matched-phase counterpart ``matched_prev``
       (``matched_curr > 0 and matched_curr >= matched_prev``).
    3. For sub-daily early triggers (``2 <= onset < W``), the trailing pre-onset
       half-window must be positive and non-declining relative to the preceding
       half-window with ``inc[onset] >= inc[onset - 1]``.
    """
    resolved_window = resolve_takeoff_window_epochs(
        window_epochs=window_epochs,
        clock=clock,
        epoch_duration_hours=epoch_duration_hours,
    )
    if not timeseries or len(timeseries) < 3:
        return False
    onset = first_vsp_index(timeseries)
    if onset is None or onset < 2:
        return False
    incidence = _incidence_series(timeseries[: onset + 1])
    daily = daily_incidence_growth(
        incidence,
        onset,
        window_epochs=resolved_window,
    )
    if daily is not None:
        matched_curr, matched_prev = daily
        return matched_curr > 0 and matched_curr >= matched_prev

    # Sub-daily early onset (2 <= onset < resolved_window): compare equal
    # pre-onset half-windows plus non-declining terminal incidence at VSP onset.
    half = (onset + 1) // 2
    curr_half = sum(incidence[onset - half + 1 : onset + 1])
    prev_half = sum(incidence[onset - 2 * half + 1 : onset - half + 1])
    return curr_half > 0 and curr_half >= prev_half and incidence[onset] >= incidence[onset - 1]


def seed_established(ever_infected: int) -> bool:
    """Legacy weak signal: more than the usual 1–2 index cases."""
    return ever_infected > 2
