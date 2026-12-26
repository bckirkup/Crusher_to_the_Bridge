"""Epidemic takeoff vs fizzle labels for campaign derived metrics / Stan Stage A.

Pre-registered diurnal-invariant daily-window takeoff rule (ADV-098):

**Takeoff** — VSP / reactive escalation fires (``trigger_status`` enters
SUSPECTED/CONFIRMED/LOCKDOWN at index ``onset``) while the trailing diurnal
daily-window incidence is positive and non-declining relative to the preceding
matched-phase daily window:

- For ``onset >= window_epochs`` (default ``window_epochs = 24`` hours): let
  ``D(t) = sum(inc[t - W + 1 : t + 1])`` be the exact ``W``-epoch trailing
  incidence sum and ``t0 = max(W - 1, onset - W)``. Takeoff holds iff
  ``D(onset) > 0`` and ``D(onset) >= D(t0)``. Because ``D(onset) - D(t0)``
  cancels any overlapping hours identically, every remaining term compares
  exact matched diurnal phases ``(k, k - W)``, yielding exact diurnal
  invariance across all 24 hours of day without single-hour ``Δ²`` noise.
- For sub-daily early onsets (``2 <= onset < window_epochs``): compare equal
  contiguous pre-onset half-windows ending at ``onset`` alongside a
  non-declining terminal step (``curr_half > 0 and curr_half >= prev_half and
  inc[onset] >= inc[onset - 1]``).
- The classifier is strictly causal (reads only ``timeseries[: onset + 1]``)
  so post-VSP interventions never confound takeoff status.

**Fizzle** — incidence never reaches a VSP trigger, triggers before multi-epoch
growth can be established (``onset < 2``), or triggers only after daily-window
incidence is already declining (``D(onset) < D(t0)``) or zero.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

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
    window_epochs: int = DEFAULT_TAKEOFF_WINDOW_EPOCHS,
) -> tuple[int, int] | None:
    """Return ``(curr_window_sum, prev_window_sum)`` at ``onset`` for diurnal-invariant growth.

    When ``onset >= window_epochs`` both sums cover exact ``window_epochs``
    intervals ending at ``onset`` and ``max(window_epochs - 1, onset - window_epochs)``,
    so their difference compares strictly matched diurnal phases. Returns
    ``None`` when ``onset < window_epochs`` or out of range.
    """
    if window_epochs < 1 or onset < window_epochs or onset >= len(incidence):
        return None
    curr = rolling_window_incidence(incidence, onset, window_epochs)
    prev_end = max(window_epochs - 1, onset - window_epochs)
    prev = rolling_window_incidence(incidence, prev_end, window_epochs)
    if curr is None or prev is None:
        return None
    return curr, prev


def epidemic_took_off(
    timeseries: Sequence[Mapping[str, Any]],
    *,
    window_epochs: int = DEFAULT_TAKEOFF_WINDOW_EPOCHS,
) -> bool:
    """True if the epidemic took off into VSP without prior wave decline (ADV-098).

    Causal, diurnal-invariant classification evaluated at ``onset = first_vsp_index``:
    1. VSP (or equivalent trigger) fires at some epoch ``onset >= 2``.
    2. When ``onset >= window_epochs`` (default 24 h), the trailing daily window
       sum ``D(onset)`` must be positive and non-declining relative to the
       preceding matched-phase daily window ``D(max(W - 1, onset - W))``.
    3. For sub-daily early triggers (``2 <= onset < window_epochs``), the
       trailing pre-onset half-window must be positive and non-declining
       relative to the preceding half-window with ``inc[onset] >= inc[onset - 1]``.
    """
    if window_epochs < 1:
        raise ValueError(f"window_epochs must be >= 1, got {window_epochs}")
    if not timeseries or len(timeseries) < 3:
        return False
    onset = first_vsp_index(timeseries)
    if onset is None or onset < 2:
        return False
    incidence = _incidence_series(timeseries[: onset + 1])
    daily = daily_incidence_growth(incidence, onset, window_epochs=window_epochs)
    if daily is not None:
        curr_daily, prev_daily = daily
        return curr_daily > 0 and curr_daily >= prev_daily

    # Sub-daily early onset (2 <= onset < window_epochs): compare equal pre-onset
    # half-windows plus non-declining terminal incidence at VSP onset.
    half = (onset + 1) // 2
    curr_half = sum(incidence[onset - half + 1 : onset + 1])
    prev_half = sum(incidence[onset - 2 * half + 1 : onset - half + 1])
    return curr_half > 0 and curr_half >= prev_half and incidence[onset] >= incidence[onset - 1]


def seed_established(ever_infected: int) -> bool:
    """Legacy weak signal: more than the usual 1–2 index cases."""
    return ever_infected > 2
