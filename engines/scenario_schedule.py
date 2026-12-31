"""Calendar-driven protocol forcing for replayed historical events.

A reactive SOP fires when the ship's own surveillance trips its trigger. A
replayed event is different: the record says what the authority did and on
which day, and the run has to do the same thing on the same day whether or not
its simulated surveillance would have got there. This module carries that
calendar. It names existing protocols and the simulated days they were in
force; it invents no modifier of its own, so what a scheduled protocol does is
still whatever ``protocols.json`` says it does.

Days are simulated days as :class:`engines.sim_clock.SimClock` counts them, so
the same schedule means the same wall-clock window at any epoch length.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from engines.sim_clock import HOURS_PER_DAY, SimClock

CONFIG_KEY = "scenario_schedule"
DP_DEDICATED_QUARANTINE_PROTOCOL_ID = "SOP-017-DEDDEPT"
DP_FEB19_21_DISEMBARKATION_DAY_END = 34

# ADV-120 / C8-MOD-03: Historical Feb 19-21 Diamond Princess passenger
# disembarkation milestones (Yamahata & Shibata 2020, JMIR 22(5):e18821).
# All ceilings stay strictly above initial crew complement (1,045) so
# DisembarkationController removes passengers first and preserves 100% of
# surviving crew aboard for the Day-34 (23 Feb) crew_wave testing sweep.
DP_FEB19_21_DISEMBARKATION_MILESTONES: tuple[dict[str, Any], ...] = (
    {
        "calendar_date": "2020-02-19",
        "voyage_day": 30,
        "aboard_ex_index": 2460,
        "cumulative_disembarked": 1250,
        "event": "Historical Feb 19 passenger disembarkation wave (Yamahata & Shibata 2020)",
    },
    {
        "calendar_date": "2020-02-20",
        "voyage_day": 31,
        "aboard_ex_index": 1750,
        "cumulative_disembarked": 1960,
        "event": "Historical Feb 20 passenger disembarkation wave (Yamahata & Shibata 2020)",
    },
    {
        "calendar_date": "2020-02-21",
        "voyage_day": 32,
        "aboard_ex_index": 1050,
        "cumulative_disembarked": 2660,
        "event": (
            "Historical Feb 21 passenger disembarkation completion leaving "
            "crew aboard for Day-34 crew_wave (Yamahata & Shibata 2020)"
        ),
    },
)


@dataclass(frozen=True)
class ScheduledProtocol:
    """One protocol held active from ``start_day`` through ``end_day`` inclusive.

    ``end_day`` of ``None`` holds it to the end of the run. The optional
    hour fields move the boundary inside the boundary day: a historical
    order that took effect at 07:00 on its start day declares
    ``start_hour_of_day=7``, and one lifted mid-day declares
    ``end_hour_of_day``. ``None`` keeps the whole-day default.
    """

    protocol_id: str
    start_day: int
    end_day: int | None = None
    start_hour_of_day: int | None = None
    end_hour_of_day: int | None = None

    def __post_init__(self) -> None:
        if not self.protocol_id:
            raise ValueError("scheduled protocol needs a protocol_id")
        if self.start_day < 0:
            raise ValueError(
                f"{self.protocol_id}: start_day {self.start_day} is negative",
            )
        if self.end_day is not None and self.end_day < self.start_day:
            raise ValueError(
                f"{self.protocol_id}: end_day {self.end_day} precedes "
                f"start_day {self.start_day}",
            )
        for name, value in (
            ("start_hour_of_day", self.start_hour_of_day),
            ("end_hour_of_day", self.end_hour_of_day),
        ):
            if value is not None and not 0 <= value < int(HOURS_PER_DAY):
                raise ValueError(
                    f"{self.protocol_id}: {name} {value} is not in [0, {int(HOURS_PER_DAY)})",
                )

    def active_on(self, day_index: int, hour_of_day: int = 0) -> bool:
        if day_index < self.start_day:
            return False
        if (
            day_index == self.start_day
            and self.start_hour_of_day is not None
            and hour_of_day < self.start_hour_of_day
        ):
            return False
        if self.end_day is None:
            return True
        if day_index > self.end_day:
            return False
        if (
            day_index == self.end_day
            and self.end_hour_of_day is not None
            and hour_of_day >= self.end_hour_of_day
        ):
            return False
        return True


@dataclass(frozen=True)
class ScenarioSchedule:
    """Every scheduled protocol of one run, in declaration order."""

    entries: tuple[ScheduledProtocol, ...] = ()

    @property
    def protocol_ids(self) -> frozenset[str]:
        return frozenset(entry.protocol_id for entry in self.entries)

    def validate_against(self, valid_protocol_ids: Iterable[str]) -> None:
        """Fail closed if any scheduled entry references an unknown protocol ID."""
        valid = {str(pid) for pid in valid_protocol_ids}
        unknown = sorted(self.protocol_ids - valid)
        if unknown:
            raise ValueError(
                f"{CONFIG_KEY} references unknown SOP protocol_id(s): {unknown}; "
                f"valid IDs: {sorted(valid)}"
            )

    def active_protocol_ids(
        self,
        day_index: int,
        hour_of_day: int = 0,
    ) -> set[str]:
        """Protocols the calendar holds active at this day-and-hour mark."""
        return {
            entry.protocol_id
            for entry in self.entries
            if entry.active_on(int(day_index), int(hour_of_day))
        }

    def protocol_ids_for_day(self, day_index: int) -> set[str]:
        """Protocols the calendar activates at ANY hour of this day.

        The dealing-day union DP-REPLAY-ENVIRON-01 needs: an order that
        opens at 07:00 belongs to the day it opens on, so the rhythm
        layer's first-epoch-of-day deal sees its variant even though the
        order's modifiers do not bind until the declared hour.
        """
        day = int(day_index)
        return {
            entry.protocol_id
            for entry in self.entries
            if entry.start_day <= day
            and (entry.end_day is None or day <= entry.end_day)
        }

    def apply(self, epoch: int, clock: SimClock, forced: set[str]) -> set[str]:
        """Reconcile ``forced`` with the calendar for this epoch, in place.

        Protocols the schedule names are added while their window is open and
        removed once it closes; protocols it does not name are left exactly as
        command actions set them, so a scheduled window and a live command
        decision coexist.
        """
        day = clock.day_index(int(epoch))
        active = self.active_protocol_ids(day, clock.hour_of_day(int(epoch)))
        forced.difference_update(self.protocol_ids - active)
        forced.update(active)
        return forced


def _parse_entry(index: int, raw: Any) -> ScheduledProtocol:
    if not isinstance(raw, Mapping):
        raise ValueError(f"{CONFIG_KEY}[{index}] must be a mapping")
    end = raw.get("end_day")
    start_hour = raw.get("start_hour_of_day")
    end_hour = raw.get("end_hour_of_day")
    return ScheduledProtocol(
        protocol_id=str(raw.get("protocol_id", "")),
        start_day=int(raw.get("start_day", 0)),
        end_day=None if end is None else int(end),
        start_hour_of_day=None if start_hour is None else int(start_hour),
        end_hour_of_day=None if end_hour is None else int(end_hour),
    )


def _feb19_21_continuity_enabled(cfg: Mapping[str, Any] | None) -> bool:
    if not isinstance(cfg, Mapping):
        return False
    if bool(cfg.get("dp_feb19_21_disembarkation")):
        return True
    sched = cfg.get(CONFIG_KEY)
    if isinstance(sched, Mapping) and bool(sched.get("dp_feb19_21_disembarkation")):
        return True
    voyage = cfg.get("voyage")
    if isinstance(voyage, Mapping):
        if bool(voyage.get("dp_feb19_21_disembarkation")):
            return True
        dis = voyage.get("disembarkation_schedule")
        if isinstance(dis, Mapping) and bool(dis.get("dp_feb19_21_disembarkation")):
            return True
    return False


def _ensure_dict_child(parent: dict[str, Any], key: str) -> dict[str, Any]:
    child = parent.get(key)
    if not isinstance(child, dict):
        child = {}
        parent[key] = child
    return child


def _merge_feb19_21_milestones(voyage: dict[str, Any]) -> None:
    voyage["dp_feb19_21_disembarkation"] = True
    schedule = _ensure_dict_child(voyage, "disembarkation_schedule")
    schedule["dp_feb19_21_disembarkation"] = True
    by_day = {
        int(item["voyage_day"]): dict(item)
        for item in (schedule.get("milestones") or ())
        if isinstance(item, Mapping) and "voyage_day" in item
    }
    for milestone in DP_FEB19_21_DISEMBARKATION_MILESTONES:
        by_day.setdefault(int(milestone["voyage_day"]), dict(milestone))
    schedule["milestones"] = [by_day[day] for day in sorted(by_day)]


def _extend_scheduled_protocol_window(
    sched_block: Any,
    protocol_id: str,
    end_day: int,
) -> None:
    if not isinstance(sched_block, dict):
        return
    sched_block["dp_feb19_21_disembarkation"] = True
    entries = sched_block.get("protocols")
    if not isinstance(entries, list):
        return
    target_id = str(protocol_id)
    target_end = int(end_day)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("protocol_id") or "") != target_id:
            continue
        cur_end = entry.get("end_day")
        if cur_end is not None and int(cur_end) < target_end:
            entry["end_day"] = target_end


def apply_scheduled_protocol_end_day(
    cfg: Mapping[str, Any],
    *,
    protocol_id: str,
    end_day: int,
) -> dict[str, Any]:
    """Return a copy of *cfg* with exactly one scheduled protocol end day replaced.

    Unlike the historical Feb 19-21 continuity helper, this performs no voyage
    milestone merge and does not infer intent from a campaign flag. It exists
    for explicitly pre-registered symmetric schedule contrasts. Missing,
    malformed, or duplicate protocol entries fail closed rather than silently
    selecting one of several possible windows.
    """
    out = copy.deepcopy(dict(cfg))
    sched = out.get(CONFIG_KEY)
    if not isinstance(sched, dict):
        raise ValueError(f"{CONFIG_KEY} must be a mapping for an explicit end-day override")
    entries = sched.get("protocols")
    if not isinstance(entries, list):
        raise ValueError(f"{CONFIG_KEY}.protocols must be a list for an explicit end-day override")
    target_id = str(protocol_id)
    matches = [
        entry for entry in entries
        if isinstance(entry, dict) and str(entry.get("protocol_id") or "") == target_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"explicit end-day override requires exactly one {target_id!r} schedule entry; "
            f"found {len(matches)}",
        )
    entry = matches[0]
    start_day = int(entry.get("start_day", 0))
    if int(end_day) < start_day:
        raise ValueError(
            f"explicit end-day override for {target_id!r} precedes start_day {start_day}",
        )
    entry["end_day"] = int(end_day)
    return out


def apply_dp_feb19_21_disembarkation_schedule(
    cfg: Mapping[str, Any],
    *,
    enabled: bool = True,
    protocol_id: str = DP_DEDICATED_QUARANTINE_PROTOCOL_ID,
    end_day: int = DP_FEB19_21_DISEMBARKATION_DAY_END,
) -> dict[str, Any]:
    """Return a copy of *cfg* with Arm 1b Feb 19-21 disembarkation + Day-34 SOP continuity.

    When ``enabled=False``, returns an unmodified deep copy of *cfg*.
    When ``enabled=True``, appends the historical Feb 19-21 (Days 30-32)
    passenger disembarkation milestones to ``voyage.disembarkation_schedule``
    without duplicating existing ``voyage_day`` entries and extends any
    scheduled ``SOP-017-DEDDEPT`` window ending before Day 34 through Day 34
    so zero remaining passengers become unconfined before Day-34 ``crew_wave``.
    """
    out = copy.deepcopy(dict(cfg))
    if not enabled:
        return out
    _merge_feb19_21_milestones(_ensure_dict_child(out, "voyage"))
    _extend_scheduled_protocol_window(out.get(CONFIG_KEY), protocol_id, end_day)
    return out


def resolve_scenario_schedule(cfg: Mapping[str, Any] | None) -> ScenarioSchedule:
    """Read ``cfg['scenario_schedule']``; absent means no calendar at all."""
    raw = (cfg or {}).get(CONFIG_KEY)
    if raw is None:
        return ScenarioSchedule()
    if not isinstance(raw, Mapping):
        raise ValueError(f"{CONFIG_KEY} must be a mapping")
    protocols = raw.get("protocols") or ()
    if not isinstance(protocols, (list, tuple)):
        raise ValueError(f"{CONFIG_KEY}.protocols must be a list")
    continuity = _feb19_21_continuity_enabled(cfg)
    parsed: list[ScheduledProtocol] = []
    for i, entry in enumerate(protocols):
        item = _parse_entry(i, entry)
        if (
            continuity
            and item.protocol_id == DP_DEDICATED_QUARANTINE_PROTOCOL_ID
            and item.end_day is not None
            and item.end_day < DP_FEB19_21_DISEMBARKATION_DAY_END
        ):
            item = replace(item, end_day=DP_FEB19_21_DISEMBARKATION_DAY_END)
        parsed.append(item)
    return ScenarioSchedule(tuple(parsed))
