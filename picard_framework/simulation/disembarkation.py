"""Runtime disembarkation schedule controller for cruise quarantine replays (ADV-053 / ADV-137).

Applies two deterministic departure channels without perturbing the main biology RNG:
  1. Confirmed PCR-positive hospital transfers (``remove_confirmed_positives``):
     newly lab-confirmed hosts disembark to shore hospitals on confirmation.
  2. Dated repatriation / medical disembarkation milestones (e.g. Mizumoto Table 1
     Feb 14 Day-25 aboard cap <= 3,451, Feb 17 Day-28 aboard cap <= 3,183, and
     Feb 19-21 passenger disembarkations):
     departures disembark coherent cabin cliques, exclude actively symptomatic
     passengers and 14-day positive-cabinmate reset contacts, and enforce
     ``allow_crew_disembarkation=False`` fail-closed for safe ship manning.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from engines.voyage_itinerary import LOCATION_DEPARTED, agent_is_departed

_DISEMBARK_SEED_XOR = 0xD15E4B
DEFAULT_CABINMATE_RESET_DAYS: int = 14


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


def _is_actively_symptomatic(agent: Any) -> bool:
    """Return True when an agent is actively symptomatic on the disembarkation epoch."""
    if bool(getattr(agent, "is_symptomatic", False)):
        return True
    illness = str(getattr(agent, "illness_status", "") or "").upper()
    if illness == "SYMPTOMATIC":
        return True
    infections = getattr(agent, "infections", None)
    if isinstance(infections, Mapping):
        for rec in infections.values():
            if isinstance(rec, Mapping) and str(rec.get("illness") or "").upper() == "SYMPTOMATIC":
                return True
    return False


def _confirmed_epoch_by_agent(syndromic: Any) -> dict[int, int]:
    """Return latest lab-confirmed epoch per agent ID across pathogens."""
    confirmed_map = getattr(syndromic, "_lab_confirmed", None) or {}
    latest: dict[int, int] = {}
    for (_pid, aid), conf_epoch in confirmed_map.items():
        aid_int = int(aid)
        ep_int = int(conf_epoch)
        if aid_int not in latest or ep_int > latest[aid_int]:
            latest[aid_int] = ep_int
    return latest


def _cabin_mate_ids(agent: Any) -> set[int]:
    raw = getattr(agent, "cabin_mate_ids", None)
    if not raw:
        return set()
    return {int(mid) for mid in raw}


def _build_cabin_cliques(passengers: list[Any]) -> list[list[Any]]:
    """Group aboard passengers into coherent connected-component cabin cliques (ADV-137)."""
    by_id = {int(a.agent_id): a for a in passengers}
    adj: dict[int, set[int]] = {aid: set() for aid in by_id}
    for aid, agent in by_id.items():
        for mid in _cabin_mate_ids(agent):
            if mid in by_id and mid != aid:
                adj[aid].add(mid)
                adj[mid].add(aid)
    visited: set[int] = set()
    cliques: list[list[Any]] = []
    for aid in sorted(by_id):
        if aid in visited:
            continue
        stack = [aid]
        comp: list[int] = []
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            comp.append(cur)
            stack.extend(adj[cur] - visited)
        comp.sort()
        cliques.append([by_id[m] for m in comp])
    return cliques


def _has_recent_positive_cabinmate(
    agent: Any,
    epoch: int,
    confirmed_epochs: Mapping[int, int],
    reset_epochs: int | None,
) -> bool:
    if reset_epochs is None or reset_epochs <= 0 or not confirmed_epochs:
        return False
    for mid in _cabin_mate_ids(agent):
        conf_ep = confirmed_epochs.get(mid)
        if conf_ep is None:
            continue
        elapsed = int(epoch) - int(conf_ep)
        if 0 <= elapsed < reset_epochs:
            return True
    return False


class DisembarkationController:
    """Enforces runtime confirmed-positive removals and dated repatriation milestones."""

    def __init__(
        self,
        *,
        milestones: tuple[DisembarkationMilestone, ...],
        remove_confirmed_positives: bool = True,
        allow_crew_disembarkation: bool = False,
        coherent_cabin_cliques: bool = True,
        exclude_symptomatic: bool = True,
        cabinmate_reset_days: int = DEFAULT_CABINMATE_RESET_DAYS,
        seed: int = 0,
    ) -> None:
        self.milestones = tuple(sorted(milestones, key=lambda m: m.voyage_day))
        self.remove_confirmed_positives = bool(remove_confirmed_positives)
        self.allow_crew_disembarkation = bool(allow_crew_disembarkation)
        self.coherent_cabin_cliques = bool(coherent_cabin_cliques)
        self.exclude_symptomatic = bool(exclude_symptomatic)
        if int(cabinmate_reset_days) < 0:
            raise ValueError(
                f"cabinmate_reset_days must be non-negative, got {cabinmate_reset_days!r}",
            )
        self.cabinmate_reset_days = int(cabinmate_reset_days)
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
            allow_crew_disembarkation=bool(schedule.get("allow_crew_disembarkation", False)),
            coherent_cabin_cliques=bool(schedule.get("coherent_cabin_cliques", True)),
            exclude_symptomatic=bool(schedule.get("exclude_symptomatic", True)),
            cabinmate_reset_days=int(
                schedule.get("cabinmate_reset_days", DEFAULT_CABINMATE_RESET_DAYS),
            ),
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

    def _ordered_cliques(self, cliques: list[list[Any]]) -> list[list[Any]]:
        if len(cliques) <= 1:
            return list(cliques)
        ordered = sorted(cliques, key=lambda c: min(int(a.agent_id) for a in c))
        idx = self._rng.permutation(len(ordered))
        return [ordered[int(i)] for i in idx]

    def _screen_passenger_cliques(
        self,
        passengers: list[Any],
        epoch: int,
        syndromic: Any,
        reset_epochs: int | None,
    ) -> tuple[list[list[Any]], dict[str, int]]:
        """Filter passenger cabin cliques by confirmed, symptomatic, and 14-day reset rules."""
        confirmed_epochs = _confirmed_epoch_by_agent(syndromic)
        sampled_map = getattr(syndromic, "_lab_sampled", None) or {}
        cleared_ids = {int(aid) for (_pid, aid) in sampled_map} - set(confirmed_epochs)
        raw_cliques = (
            _build_cabin_cliques(passengers)
            if self.coherent_cabin_cliques
            else [[a] for a in passengers]
        )
        counts = {"confirmed": 0, "symptomatic": 0, "cabinmate_reset": 0}
        fully_cleared: list[list[Any]] = []
        partially_cleared: list[list[Any]] = []
        other_eligible: list[list[Any]] = []
        for clique in raw_cliques:
            if any(int(a.agent_id) in confirmed_epochs for a in clique):
                counts["confirmed"] += len(clique)
                continue
            if self.exclude_symptomatic and any(_is_actively_symptomatic(a) for a in clique):
                counts["symptomatic"] += len(clique)
                continue
            if any(
                _has_recent_positive_cabinmate(a, epoch, confirmed_epochs, reset_epochs)
                for a in clique
            ):
                counts["cabinmate_reset"] += len(clique)
                continue
            n_cleared = sum(1 for a in clique if int(a.agent_id) in cleared_ids)
            if n_cleared == len(clique):
                fully_cleared.append(clique)
            elif n_cleared > 0:
                partially_cleared.append(clique)
            else:
                other_eligible.append(clique)
        ordered = (
            self._ordered_cliques(fully_cleared)
            + self._ordered_cliques(partially_cleared)
            + self._ordered_cliques(other_eligible)
        )
        return ordered, counts

    def _disembark_cliques(
        self,
        cliques: list[list[Any]],
        excess: int,
        epoch: int,
    ) -> tuple[int, int]:
        removed = 0
        cliques_disembarked = 0
        deferred: list[tuple[int, list[Any]]] = []
        for idx, clique in enumerate(cliques):
            if removed + len(clique) > excess:
                deferred.append((idx, clique))
                continue
            for agent in clique:
                _mark_agent_departed(agent, epoch)
                removed += 1
            cliques_disembarked += 1
            if removed >= excess:
                break
        if removed < excess and deferred:
            # Meet the aboard ceiling with the smallest remaining whole cabin rather than
            # splitting a cabin or leaving an eligible ceiling deficit.
            deferred.sort(key=lambda item: (len(item[1]), item[0]))
            for _idx, clique in deferred:
                for agent in clique:
                    _mark_agent_departed(agent, epoch)
                    removed += 1
                cliques_disembarked += 1
                if removed >= excess:
                    break
        return removed, cliques_disembarked

    def _enforce_milestone(
        self,
        milestone: DisembarkationMilestone,
        epoch: int,
        agents: list[Any],
        syndromic: Any = None,
        clock: Any = None,
    ) -> None:
        aboard = [a for a in agents if _is_currently_aboard(a, epoch)]
        excess = len(aboard) - milestone.aboard_ex_index
        removed = 0
        passengers_removed = 0
        crew_removed = 0
        cliques_disembarked = 0
        crew_blocked = 0
        excl_counts = {"confirmed": 0, "symptomatic": 0, "cabinmate_reset": 0}
        if excess > 0:
            reset_epochs = (
                int(clock.epochs_for_days(self.cabinmate_reset_days))
                if clock is not None and self.cabinmate_reset_days > 0
                else None
            )
            passengers = [a for a in aboard if _is_passenger_agent(a)]
            crew = [a for a in aboard if not _is_passenger_agent(a)]
            eligible_cliques, excl_counts = self._screen_passenger_cliques(
                passengers, epoch, syndromic, reset_epochs,
            )
            passengers_removed, cliques_disembarked = self._disembark_cliques(
                eligible_cliques, excess, epoch,
            )
            removed += passengers_removed
            remaining = excess - removed
            if remaining > 0 and crew:
                if self.allow_crew_disembarkation:
                    confirmed_ids = set(_confirmed_epoch_by_agent(syndromic))
                    eligible_crew = [
                        c for c in self._ordered_pool(crew)
                        if int(c.agent_id) not in confirmed_ids
                        and (not self.exclude_symptomatic or not _is_actively_symptomatic(c))
                    ]
                    for agent in eligible_crew[:remaining]:
                        _mark_agent_departed(agent, epoch)
                        crew_removed += 1
                        removed += 1
                else:
                    crew_blocked = min(remaining, len(crew))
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
            "cliques_disembarked": cliques_disembarked,
            "split_cabins_count": 0,
            "excluded_confirmed_count": excl_counts["confirmed"],
            "excluded_symptomatic_count": excl_counts["symptomatic"],
            "excluded_cabinmate_reset_count": excl_counts["cabinmate_reset"],
            "crew_disembarkation_blocked_count": crew_blocked,
            "shortfall_due_to_exclusions_or_cliques": max(0, max(excess, 0) - removed),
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
                self._enforce_milestone(
                    milestone, epoch, agents, syndromic=syndromic, clock=clock,
                )
        aboard = sum(1 for a in agents if _is_currently_aboard(a, epoch))
        self.aboard_census_by_day[day] = aboard
        return aboard

    def telemetry(self) -> dict[str, Any]:
        """Serializable runtime disembarkation summary."""
        return {
            "enabled": True,
            "remove_confirmed_positives": self.remove_confirmed_positives,
            "allow_crew_disembarkation": self.allow_crew_disembarkation,
            "coherent_cabin_cliques": self.coherent_cabin_cliques,
            "exclude_symptomatic": self.exclude_symptomatic,
            "cabinmate_reset_days": self.cabinmate_reset_days,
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
