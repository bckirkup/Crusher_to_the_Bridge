"""Runtime disembarkation schedule controller for cruise quarantine replays (ADV-053).

Applies two deterministic departure channels without perturbing the main biology RNG:
  1. Confirmed PCR-positive hospital transfers (``remove_confirmed_positives``):
     newly lab-confirmed hosts disembark to shore hospitals on confirmation.
  2. Dated repatriation / medical disembarkation milestones (e.g. Mizumoto Table 1
     Feb 14 Day-25 aboard cap <= 3,451 and Feb 17 Day-28 aboard cap <= 3,183):
     once a milestone voyage day arrives, excess non-departed hosts (passengers
     first) are disembarked deterministically until the aboard census satisfies
     the milestone cap.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from engines.voyage_itinerary import LOCATION_DEPARTED, agent_is_departed

_DISEMBARK_SEED_XOR = 0xD15E4B


@dataclass(frozen=True)
class DisembarkationMilestone:
    """One dated aboard-census ceiling from a historical disembarkation schedule."""

    voyage_day: int
    aboard_ex_index: int
    calendar_date: str = ""
    event: str = ""


def _is_currently_aboard(agent: Any, epoch: int) -> bool:
    if agent_is_departed(agent):
        return False
    dep = getattr(agent, "departure_epoch", None)
    return dep is None or int(epoch) < int(dep)


def _mark_agent_departed(agent: Any, epoch: int) -> None:
    agent.departure_epoch = int(epoch)
    if hasattr(agent, "current_location"):
        agent.current_location = LOCATION_DEPARTED
    if hasattr(agent, "ashore"):
        agent.ashore = False


def _is_passenger_agent(agent: Any) -> bool:
    role = str(getattr(agent, "role", "") or "").lower()
    if role:
        return role != "crew"
    cls = str(getattr(agent, "agent_class", "") or "").lower()
    return "crew" not in cls


class DisembarkationController:
    """Enforces runtime confirmed-positive removals and dated repatriation milestones."""

    def __init__(
        self,
        *,
        milestones: tuple[DisembarkationMilestone, ...],
        remove_confirmed_positives: bool = True,
        seed: int = 0,
    ) -> None:
        self.milestones = tuple(sorted(milestones, key=lambda m: m.voyage_day))
        self.remove_confirmed_positives = bool(remove_confirmed_positives)
        self._rng = np.random.default_rng((int(seed) ^ _DISEMBARK_SEED_XOR) & 0xFFFFFFFF)
        self._fired_days: set[int] = set()
        self.confirmed_positive_disembarked: int = 0
        self.milestone_disembarked: int = 0
        self.milestones_fired: list[dict[str, Any]] = []
        self.aboard_census_by_day: dict[int, int] = {}

    @classmethod
    def from_config(
        cls,
        cfg: Mapping[str, Any],
        *,
        seed: int = 0,
    ) -> DisembarkationController | None:
        """Build a controller when ``cfg['voyage']['disembarkation_schedule']`` is armed."""
        voyage = cfg.get("voyage")
        if not isinstance(voyage, Mapping):
            return None
        schedule = voyage.get("disembarkation_schedule")
        if not isinstance(schedule, Mapping):
            return None
        if schedule.get("enabled") is False:
            return None
        raw_milestones = schedule.get("milestones") or []
        milestones = tuple(
            DisembarkationMilestone(
                voyage_day=int(item["voyage_day"]),
                aboard_ex_index=int(item["aboard_ex_index"]),
                calendar_date=str(item.get("calendar_date", "")),
                event=str(item.get("event", "")),
            )
            for item in raw_milestones
            if "voyage_day" in item and "aboard_ex_index" in item
        )
        remove_pos = bool(
            schedule.get(
                "remove_confirmed_positives",
                bool(schedule.get("confirmed_positive_removal", True)),
            ),
        )
        if not milestones and not remove_pos:
            return None
        return cls(
            milestones=milestones,
            remove_confirmed_positives=remove_pos,
            seed=seed,
        )

    def _remove_confirmed(
        self,
        epoch: int,
        agents: list[Any],
        syndromic: Any,
    ) -> int:
        if not self.remove_confirmed_positives or syndromic is None:
            return 0
        confirmed_map = getattr(syndromic, "_lab_confirmed", None) or {}
        if not confirmed_map:
            return 0
        confirmed_ids = {int(aid) for (_pid, aid) in confirmed_map}
        removed = 0
        for agent in agents:
            if int(agent.agent_id) in confirmed_ids and _is_currently_aboard(agent, epoch):
                _mark_agent_departed(agent, epoch)
                removed += 1
        self.confirmed_positive_disembarked += removed
        return removed

    def _prioritized_passenger_pool(
        self,
        passengers: list[Any],
        syndromic: Any,
    ) -> list[Any]:
        """Disembark PCR-negative-cleared passengers ahead of unsampled hosts."""
        if syndromic is None:
            return self._ordered_pool(passengers)
        sampled_map = getattr(syndromic, "_lab_sampled", None) or {}
        confirmed_map = getattr(syndromic, "_lab_confirmed", None) or {}
        cleared_ids = {int(aid) for (_pid, aid) in sampled_map} - {
            int(aid) for (_pid, aid) in confirmed_map
        }
        cleared = [a for a in passengers if int(a.agent_id) in cleared_ids]
        other = [a for a in passengers if int(a.agent_id) not in cleared_ids]
        return self._ordered_pool(cleared) + self._ordered_pool(other)

    def _enforce_milestone(
        self,
        milestone: DisembarkationMilestone,
        epoch: int,
        agents: list[Any],
        syndromic: Any = None,
    ) -> None:
        aboard = [a for a in agents if _is_currently_aboard(a, epoch)]
        excess = len(aboard) - milestone.aboard_ex_index
        removed = 0
        passengers_removed = 0
        crew_removed = 0
        if excess > 0:
            passengers = [a for a in aboard if _is_passenger_agent(a)]
            crew = [a for a in aboard if not _is_passenger_agent(a)]
            pool = (
                self._prioritized_passenger_pool(passengers, syndromic)
                + self._ordered_pool(crew)
            )
            for agent in pool[:excess]:
                _mark_agent_departed(agent, epoch)
                removed += 1
                if _is_passenger_agent(agent):
                    passengers_removed += 1
                else:
                    crew_removed += 1
            self.milestone_disembarked += removed
        aboard_after = sum(1 for a in agents if _is_currently_aboard(a, epoch))
        self._fired_days.add(milestone.voyage_day)
        self.milestones_fired.append({
            "voyage_day": milestone.voyage_day,
            "calendar_date": milestone.calendar_date,
            "target_aboard_ex_index": milestone.aboard_ex_index,
            "disembarked_at_milestone": removed,
            "passengers_disembarked_at_milestone": passengers_removed,
            "crew_disembarked_at_milestone": crew_removed,
            "aboard_after": aboard_after,
            "epoch": int(epoch),
        })

    def _ordered_pool(self, candidates: list[Any]) -> list[Any]:
        if len(candidates) <= 1:
            return list(candidates)
        ordered = sorted(candidates, key=lambda a: int(a.agent_id))
        idx = self._rng.permutation(len(ordered))
        return [ordered[int(i)] for i in idx]

    def apply_epoch(
        self,
        epoch: int,
        clock: Any,
        agents: list[Any],
        syndromic: Any,
    ) -> int:
        """Apply confirmed removals and due milestones for ``epoch``; return aboard count."""
        self._remove_confirmed(epoch, agents, syndromic)
        day = int(clock.day_index(int(epoch)))
        for milestone in self.milestones:
            if milestone.voyage_day <= day and milestone.voyage_day not in self._fired_days:
                self._enforce_milestone(milestone, epoch, agents, syndromic=syndromic)
        aboard_now = sum(1 for a in agents if _is_currently_aboard(a, epoch))
        self.aboard_census_by_day[day] = aboard_now
        return aboard_now

    def telemetry(self) -> dict[str, Any]:
        """Serializable runtime disembarkation summary."""
        return {
            "enabled": True,
            "remove_confirmed_positives": self.remove_confirmed_positives,
            "confirmed_positive_disembarked": self.confirmed_positive_disembarked,
            "milestone_disembarked": self.milestone_disembarked,
            "total_disembarked": (
                self.confirmed_positive_disembarked + self.milestone_disembarked
            ),
            "milestones_fired": list(self.milestones_fired),
            "aboard_census_by_day": {
                str(day): count for day, count in sorted(self.aboard_census_by_day.items())
            },
        }
