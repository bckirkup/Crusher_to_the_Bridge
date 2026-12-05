#!/usr/bin/env python3
"""Trace the norovirus common-source handler/diner eligibility chain.

The wrappers are read-only witnesses around the shipped transmission-core
methods: they count gate outcomes and downstream object/pan/dose events, then
call the original implementation without consuming extra RNG draws.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
CAMPAIGN_DIR = REPO_ROOT / "picard_framework" / "runs" / "mega_cruise_campaign"
if str(CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(CAMPAIGN_DIR))

from campaign_runner import generate_tier_runs  # noqa: E402

from engines.infection_dynamics_bridge import KorkinAgent  # noqa: E402
from engines.transmission_core import TransmissionCore  # noqa: E402
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.paths import (  # noqa: E402
    confine_to_base,
    prepare_output_directory,
    validated_open,
)
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402

PID = "norwalk_gi"

_EXPLICIT_OVERLAP_INFECTION_AGE_DAYS = 2.0
_EXPLICIT_OVERLAP_ONSET_DAY = 0.5


class _NullText:
    """Discard stdout without opening a filesystem path."""

    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        return None


def _eligibility_example_key(
    *, eligible: bool, structural: bool, shedding: bool,
) -> str:
    if eligible:
        return "eligible"
    if structural and not shedding:
        return "structural_not_shedding"
    if shedding and not structural:
        return "shedding_not_structural"
    return "other"


def _confined_cli_path(path: str) -> str:
    """Canonicalize a CLI path and require it to stay inside the repository."""
    return confine_to_base(str(REPO_ROOT), path)


def _read_manifest(path: str) -> dict[str, Any]:
    safe = _confined_cli_path(path)
    with validated_open(
        safe, "r", allowed_roots=(str(REPO_ROOT),), encoding="utf-8",
    ) as handle:
        return json.load(handle)


def _write_trace(path: str, payload: dict[str, Any]) -> None:
    safe = _confined_cli_path(path)
    parent = os.path.dirname(safe) or str(REPO_ROOT)
    prepare_output_directory(parent, allowed_roots=(str(REPO_ROOT),))
    with validated_open(
        safe, "w", allowed_roots=(str(REPO_ROOT),), encoding="utf-8",
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def _with_explicit_crew_overlap(
    spec: dict[str, Any],
    crew_seed_count: int,
) -> dict[str, Any]:
    """Return a copy whose initiation explicitly seeds shedding CrewMess crew.

    This is a diagnostic realization scaffold, not a parameter change: it
    creates the upstream crew-infection overlap that NORO-CS-ABOARD-ELIGIBILITY-01
    measured as absent at probe seeds 8105/8106.
    """
    cloned = copy.deepcopy(spec)
    if crew_seed_count <= 0:
        return cloned
    seed = {
        "pathogen": PID,
        "count": crew_seed_count,
        "role": "crew",
        "epoch": 0,
        "infection_age_days": _EXPLICIT_OVERLAP_INFECTION_AGE_DAYS,
        "onset_day": _EXPLICIT_OVERLAP_ONSET_DAY,
        "placement": {"dining_service_type": "crew_mess"},
    }
    initiation = cloned.setdefault("config_overrides", {}).setdefault(
        "initiation", {},
    )
    initiation["explicit_seeds"] = [
        *(initiation.get("explicit_seeds") or []),
        seed,
    ]
    return cloned


def _new_recorder() -> dict[str, Any]:
    return {
        "span": defaultdict(lambda: {
            "calls": 0,
            "structural_pass_calls": 0,
            "shedding_positive_calls": 0,
            "source_eligible_calls": 0,
            "eligible_calls": 0,
            "structural_pass_not_shedding_calls": 0,
            "shedding_not_structural_calls": 0,
            "both_structural_shedding_excluded_calls": 0,
            "combos": Counter(),
            "ever_infected_ids": set(),
            "ever_shedding_ids": set(),
            "ever_structural_ids": set(),
            "ever_both_structural_shedding_ids": set(),
            "ever_eligible_ids": set(),
            "examples": {},
        }),
        "objects_minted": Counter(),
        "objects_serve_calls": Counter(),
        "objects_serve_pass": Counter(),
        "events_fired": Counter(),
        "window_steps": 0,
        "window_keys": set(),
        "window_zone_token_counts": Counter(),
        "accumulate_calls": Counter(),
        "accumulate_dose": Counter(),
        "hazard_evaluations": 0,
        "hazard_positive_dose_evaluations": 0,
        "hazard_sum": 0.0,
        "hazard_effective_dose_sum": 0.0,
        "infect_calls": [],
    }


def _jsonable(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, Counter):
        return {str(k): v for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, defaultdict):
        return {str(k): _jsonable(v) for k, v in sorted(value.items())}
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def install_wrappers(rec: dict[str, Any]) -> None:
    orig_span_eligibility = TransmissionCore._cs_span_eligibility
    orig_realize_agent_object = TransmissionCore._cs_realize_agent_object
    orig_agent_object_serve = TransmissionCore._cs_agent_object_serve
    orig_fire = TransmissionCore._cs_fire
    orig_window_step = TransmissionCore._cs_window_step
    orig_accumulate = TransmissionCore._accumulate
    orig_hazard = TransmissionCore._dose_response_hazard
    orig_infect = KorkinAgent.infect_with_pathogen

    def span_eligibility(self, agent, kind, epoch, pathogen_id, profile):
        station, eligible = orig_span_eligibility(
            self, agent, kind, epoch, pathogen_id, profile,
        )
        if pathogen_id != PID:
            return station, eligible
        if kind == "ill_handler":
            structural = self._on_service_duty(agent, station, epoch)
        else:
            structural = self._cs_venue_self_serve(station)
        shedding_value = agent.get_pathogen_shedding(pathogen_id, profile or {})
        shedding = shedding_value > 0.0
        quarantined = agent.agent_id in self._quarantined_ids
        confined = self._cabin_confinement_active(agent)
        infected = bool(agent.is_infected_with(pathogen_id))
        source_eligible = self._cs_source_eligible(agent, pathogen_id, profile)
        bucket = rec["span"][kind]
        bucket["calls"] += 1
        bucket["structural_pass_calls"] += int(structural)
        bucket["shedding_positive_calls"] += int(shedding)
        bucket["source_eligible_calls"] += int(source_eligible)
        bucket["eligible_calls"] += int(eligible)
        bucket["structural_pass_not_shedding_calls"] += int(structural and not shedding)
        bucket["shedding_not_structural_calls"] += int(shedding and not structural)
        bucket["both_structural_shedding_excluded_calls"] += int(
            structural and shedding and not source_eligible
        )
        combo = (
            f"structural={int(structural)},shedding={int(shedding)},"
            f"quarantined={int(quarantined)},confined={int(confined)},"
            f"eligible={int(eligible)}"
        )
        bucket["combos"][combo] += 1
        if infected:
            bucket["ever_infected_ids"].add(agent.agent_id)
        if shedding:
            bucket["ever_shedding_ids"].add(agent.agent_id)
        if structural:
            bucket["ever_structural_ids"].add(agent.agent_id)
        if structural and shedding:
            bucket["ever_both_structural_shedding_ids"].add(agent.agent_id)
        if eligible:
            bucket["ever_eligible_ids"].add(agent.agent_id)
        example_key = _eligibility_example_key(
            eligible=eligible, structural=structural, shedding=shedding,
        )
        bucket["examples"].setdefault(example_key, {
            "epoch": epoch,
            "agent_id": agent.agent_id,
            "role": agent.role,
            "station": station,
            "work_zone": agent.work_zone,
            "dining_zone": agent.dining_zone,
            "current_location": getattr(agent, "current_location", ""),
            "current_activity": getattr(agent, "current_activity", ""),
            "infected": infected,
            "shedding_value": shedding_value,
            "structural": structural,
            "quarantined": quarantined,
            "confined": confined,
            "eligible": eligible,
        })
        return station, eligible

    def realize_agent_object(self, agent, kind, station, epoch, pathogen_id):
        obj = orig_realize_agent_object(
            self, agent, kind, station, epoch, pathogen_id,
        )
        if pathogen_id == PID:
            rec["objects_minted"][kind] += 1
        return obj

    def agent_object_serve(self, obj, state, epoch, zone_name, token, occupant_ids, members, pathogen_id, profile, matrix):
        passes = self._cs_agent_passes(obj, epoch, token, occupant_ids)
        if pathogen_id == PID:
            rec["objects_serve_calls"][obj["source_kind"]] += 1
            rec["objects_serve_pass"][obj["source_kind"]] += int(passes)
        return orig_agent_object_serve(
            self, obj, state, epoch, zone_name, token, occupant_ids,
            members, pathogen_id, profile, matrix,
        )

    def fire(self, source, state, epoch, zone_name, token, members, pathogen_id, profile, matrix, obj=None):
        if pathogen_id == PID:
            rec["events_fired"][source[0]] += 1
        return orig_fire(
            self, source, state, epoch, zone_name, token, members,
            pathogen_id, profile, matrix, obj=obj,
        )

    def window_step(self, epoch, day, zone_name, token, members, occupants, pathogen_id, profile, agent_doses, agent_pathway_doses, matrix, ledger):
        if pathogen_id == PID:
            rec["window_steps"] += 1
            rec["window_keys"].add((zone_name, token, day))
            rec["window_zone_token_counts"][(zone_name, token)] += 1
        return orig_window_step(
            self, epoch, day, zone_name, token, members, occupants,
            pathogen_id, profile, agent_doses, agent_pathway_doses,
            matrix, ledger,
        )

    def accumulate(self, target_id, pathway, dose, agent_doses, agent_pathway_doses, attribution_=None):
        credited = orig_accumulate(
            self, target_id, pathway, dose, agent_doses,
            agent_pathway_doses, attribution_,
        )
        rec["accumulate_calls"][pathway] += 1
        rec["accumulate_dose"][pathway] += credited
        return credited

    def hazard(self, agent, pathogen_id, effective_dose):
        value = orig_hazard(self, agent, pathogen_id, effective_dose)
        if pathogen_id == PID:
            rec["hazard_evaluations"] += 1
            rec["hazard_positive_dose_evaluations"] += int(effective_dose > 0.0)
            rec["hazard_sum"] += value
            rec["hazard_effective_dose_sum"] += effective_dose
        return value

    def infect(self, pathogen_id, dose, epoch, **kwargs):
        already = bool(self.is_infected_with(pathogen_id))
        orig_infect(self, pathogen_id, dose, epoch, **kwargs)
        if pathogen_id == PID and not already:
            rec["infect_calls"].append({
                "agent_id": self.agent_id,
                "role": self.role,
                "work_zone": self.work_zone,
                "dining_zone": self.dining_zone,
                "epoch": epoch,
                "dose": dose,
                "time_infected": kwargs.get("time_infected", 0),
            })
        return None

    TransmissionCore._cs_span_eligibility = span_eligibility
    TransmissionCore._cs_realize_agent_object = realize_agent_object
    TransmissionCore._cs_agent_object_serve = agent_object_serve
    TransmissionCore._cs_fire = fire
    TransmissionCore._cs_window_step = window_step
    TransmissionCore._accumulate = accumulate
    TransmissionCore._dose_response_hazard = hazard
    KorkinAgent.infect_with_pathogen = infect


def run_one(
    manifest: dict[str, Any],
    tier: str,
    index: int,
    *,
    explicit_crew_seed_count: int = 0,
) -> dict[str, Any]:
    rec = _new_recorder()
    install_wrappers(rec)
    run_id, spec = list(generate_tier_runs(manifest, tier))[index]
    spec = _with_explicit_crew_overlap(spec, explicit_crew_seed_count)
    with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
        with contextlib.redirect_stdout(_NullText()):
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            core = sim.tx_core
            initial = [
                {
                    "agent_id": a.agent_id,
                    "role": a.role,
                    "work_zone": a.work_zone,
                    "dining_zone": a.dining_zone,
                    "shedding": a.get_pathogen_shedding(PID, sim.pathogen_profiles[PID]),
                }
                for a in sim.engine.agents
                if a.is_infected_with(PID)
            ]
            food_workers = [
                {
                    "agent_id": a.agent_id,
                    "work_zone": a.work_zone,
                    "dining_zone": a.dining_zone,
                }
                for a in sim.engine.agents
                if a.role == "crew" and a.work_zone in core._service_zones
            ]
            service_type_by_zone = {
                z["name"]: z.get("dining_service_type") or ""
                for z in sim.engine.zones if z["type"] == "Dining"
            }
            result = sim.run()
        final = result.history[-1].get("summary", {}) if result.history else {}
        core = sim.tx_core
        explicit_seed_ids = sorted(getattr(
            sim.engine, "explicit_seed_agent_ids", [],
        ))
        return _jsonable({
            "tier": tier,
            "index": index,
            "run_id": run_id,
            "seed": sim.seed,
            "pathogen_id": PID,
            "initial_infected": initial,
            "explicit_seed_agent_ids": explicit_seed_ids,
            "explicit_seed_hosts": [
                row for row in initial if row["agent_id"] in explicit_seed_ids
            ],
            "validation_scaffold": (
                {
                    "explicit_crew_seed_count": explicit_crew_seed_count,
                    "infection_age_days": _EXPLICIT_OVERLAP_INFECTION_AGE_DAYS,
                    "onset_day": _EXPLICIT_OVERLAP_ONSET_DAY,
                    "placement_dining_service_type": "crew_mess",
                }
                if explicit_crew_seed_count > 0
                else None
            ),
            "food_worker_roster_count": len(food_workers),
            "food_worker_work_zone_counts": Counter(x["work_zone"] for x in food_workers),
            "service_type_by_zone": service_type_by_zone,
            "cs_modes": {
                "lot": core._cs_lot_mode,
                "handler": core._cs_handler_mode,
                "diner": core._cs_diner_mode,
                "posture": core._cs_posture,
            },
            "cs_rates": core._cs_rates.get(PID, {}),
            "provisioned_source": core._cs_provisioned_source.get(PID, {}),
            "common_source_telemetry": core.common_source_telemetry,
            "final_summary_selected": {
                "cumulative_ever_infected": final.get("cumulative_ever_infected"),
                "cumulative_ever_infected_passenger": final.get("cumulative_ever_infected_passenger"),
                "cumulative_ever_infected_crew": final.get("cumulative_ever_infected_crew"),
                "infections_by_dominant_route": final.get("infections_by_dominant_route"),
            },
            "trace": rec,
            "object_rows": list(core._cs_object_log),
            "event_rows": list(core._cs_event_log),
            "epochs": sim.num_epochs,
        })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--tier", required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--explicit-crew-seed-count",
        type=int,
        default=0,
        help=(
            "diagnostic scaffold count: explicitly seed this many shedding "
            "crew placed by crew_mess dining service at epoch 0"
        ),
    )
    args = parser.parse_args()
    manifest = _read_manifest(args.manifest)
    payload = run_one(
        manifest,
        args.tier,
        args.index,
        explicit_crew_seed_count=args.explicit_crew_seed_count,
    )
    _write_trace(args.out, payload)


if __name__ == "__main__":
    main()
