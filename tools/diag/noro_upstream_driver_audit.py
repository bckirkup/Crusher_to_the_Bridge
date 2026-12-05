#!/usr/bin/env python3
"""Measure upstream driver populations behind norovirus zero-fire channels.

Local diagnostic harness only.  It replays the frozen food/high-touch
``fl_probe_q_base`` coordinate on one catalogued cruise hull and seed,
wrapping execution witnesses without consuming RNG.  The per-epoch census
is taken immediately before transmission, after movement and natural-history
progression for that epoch.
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

from engines.infection_dynamics_bridge import (  # noqa: E402
    KorkinAgent,
    ever_presented,
)
from engines.transmission_core import TransmissionCore  # noqa: E402
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.paths import (  # noqa: E402
    confine_to_base,
    prepare_output_directory,
    validated_open,
)
from simulation_utils.platform_complement import (  # noqa: E402
    declared_complement,
    declared_total,
)
from tools.diag.instrument_common import (  # noqa: E402
    materialized_picard_spec,
    wrap_emit_emesis,
)

PID = "norwalk_gi"
BASE_MANIFEST = (
    "picard_framework/runs/mega_cruise_campaign/"
    "noro_food_hightouch_refit_probe_v1_manifest.json"
)
BASE_TIER = "fl_probe_q_base"


class _NullText:
    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        return None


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


def _load_manifest() -> dict[str, Any]:
    with validated_open(
        str(REPO_ROOT / BASE_MANIFEST), "r",
        allowed_roots=(str(REPO_ROOT),), encoding="utf-8",
    ) as handle:
        return json.load(handle)


def _base_spec(seed: int) -> dict[str, Any]:
    for _run_id, spec in generate_tier_runs(_load_manifest(), BASE_TIER):
        if int(spec["run"]["random_seed"]) == int(seed):
            return copy.deepcopy(spec)
    raise ValueError(f"seed {seed} is not in {BASE_TIER}")


def hull_spec(platform_id: str, seed: int, epochs: int | None = None) -> dict[str, Any]:
    """The frozen probe coordinate re-sited to one declared hull total.

    Only the population total is re-sited: agent allocation runs on the
    configured class fractions of the total, so ``passenger_fraction`` below
    is a documented-intent echo, not the realized split. The realized role
    counts are measured and reported in the output payload.
    """
    spec = _base_spec(seed)
    total = declared_total(platform_id)
    passengers, crew = declared_complement(platform_id)
    spec["catalog"]["platform_id"] = platform_id
    spec["run"]["num_agents"] = total
    if epochs is not None:
        spec["run"]["num_epochs"] = int(epochs)
    spec["config_overrides"].setdefault("ship_graph", {})["num_agents"] = total
    spec["config_overrides"]["ship_graph"].setdefault("agent_roles", {})[
        "passenger_fraction"
    ] = passengers / total
    params = spec.setdefault("campaign_parameters", {})
    params["platform_id"] = platform_id
    params["num_agents"] = total
    params["num_epochs"] = spec["run"]["num_epochs"]
    params["audit_nominal_passengers"] = passengers
    params["audit_nominal_crew"] = crew
    return spec


def _new_recorder() -> dict[str, Any]:
    return {
        "epoch_rows": [],
        "host_epochs": [],
        "emesis_events": [],
        "objects_minted": Counter(),
        "events_fired": Counter(),
        "hazard_evaluations": 0,
        "hazard_positive_dose_evaluations": 0,
        "hazard_sum": 0.0,
        "infect_calls": [],
    }


def _clinical_state(agent: KorkinAgent, shedding: bool) -> str:
    if not shedding:
        return "not_shedding"
    if agent.is_symptomatic:
        return "symptomatic"
    inf = agent.infections.get(PID)
    if inf is not None and ever_presented(inf):
        return "post_symptomatic"
    return "pre_or_never_symptomatic"


def _census_epoch(core: TransmissionCore, agents: list[KorkinAgent], epoch: int, rec: dict[str, Any]) -> None:
    profile = (core.pathogen_profiles or {}).get(PID, {})
    row = {
        "epoch": epoch,
        "infected": 0,
        "infected_crew": 0,
        "infected_passenger": 0,
        "shedding": 0,
        "shedding_crew": 0,
        "shedding_passenger": 0,
        "shedding_symptomatic": 0,
        "shedding_post_symptomatic": 0,
        "shedding_pre_or_never_symptomatic": 0,
        "symptomatic": 0,
        "symptomatic_crew": 0,
        "symptomatic_passenger": 0,
        "food_handler_structural": 0,
        "food_handler_shedding": 0,
        "food_handler_source_eligible": 0,
        "food_handler_eligible": 0,
        "food_handler_eligible_symptomatic": 0,
        "food_handler_eligible_post_symptomatic": 0,
        "food_handler_eligible_pre_or_never_symptomatic": 0,
        "diner_structural": 0,
        "diner_shedding": 0,
        "diner_source_eligible": 0,
        "diner_eligible": 0,
        "diner_eligible_symptomatic": 0,
        "diner_eligible_post_symptomatic": 0,
        "diner_eligible_pre_or_never_symptomatic": 0,
        "shedding_but_quarantined": 0,
        "shedding_but_confined": 0,
    }
    for agent in agents:
        role = str(getattr(agent, "role", ""))
        infected = bool(agent.is_infected_with(PID))
        shedding_value = agent.get_pathogen_shedding(PID, profile)
        shedding = shedding_value > 0.0
        symptomatic = bool(agent.is_symptomatic)
        clinical = _clinical_state(agent, shedding)
        quarantined = agent.agent_id in core._quarantined_ids
        confined = core._cabin_confinement_active(agent)
        handler_station = str(getattr(agent, "work_zone", "") or "")
        handler_structural = core._on_service_duty(agent, handler_station, epoch)
        diner_station = str(getattr(agent, "dining_zone", "") or "")
        diner_structural = core._cs_venue_self_serve(diner_station)
        source_eligible = core._cs_source_eligible(agent, PID, profile)
        handler_eligible = handler_structural and source_eligible
        diner_eligible = diner_structural and source_eligible
        row["infected"] += int(infected)
        row["infected_crew"] += int(infected and role == "crew")
        row["infected_passenger"] += int(infected and role == "passenger")
        row["shedding"] += int(shedding)
        row["shedding_crew"] += int(shedding and role == "crew")
        row["shedding_passenger"] += int(shedding and role == "passenger")
        row["symptomatic"] += int(symptomatic)
        row["symptomatic_crew"] += int(symptomatic and role == "crew")
        row["symptomatic_passenger"] += int(symptomatic and role == "passenger")
        row["shedding_but_quarantined"] += int(shedding and quarantined)
        row["shedding_but_confined"] += int(shedding and confined)
        if shedding:
            row[f"shedding_{clinical}"] += 1
        row["food_handler_structural"] += int(handler_structural)
        row["food_handler_shedding"] += int(handler_structural and shedding)
        row["food_handler_source_eligible"] += int(handler_structural and source_eligible)
        row["food_handler_eligible"] += int(handler_eligible)
        row["diner_structural"] += int(diner_structural)
        row["diner_shedding"] += int(diner_structural and shedding)
        row["diner_source_eligible"] += int(diner_structural and source_eligible)
        row["diner_eligible"] += int(diner_eligible)
        if handler_eligible:
            row[f"food_handler_eligible_{clinical}"] += 1
        if diner_eligible:
            row[f"diner_eligible_{clinical}"] += 1
        if infected or shedding:
            rec["host_epochs"].append({
                "epoch": epoch,
                "agent_id": agent.agent_id,
                "role": role,
                "work_zone": getattr(agent, "work_zone", ""),
                "dining_zone": getattr(agent, "dining_zone", ""),
                "infected": infected,
                "shedding": shedding,
                "shedding_value": shedding_value,
                "symptomatic": symptomatic,
                "clinical_state": clinical,
                "quarantined": quarantined,
                "confined": confined,
                "food_handler_structural": handler_structural,
                "food_handler_eligible": handler_eligible,
                "diner_structural": diner_structural,
                "diner_eligible": diner_eligible,
                "source_eligible": source_eligible,
            })
    rec["epoch_rows"].append(row)


def install_wrappers(rec: dict[str, Any]) -> None:
    orig_execute = TransmissionCore.execute_transmission
    orig_realize = TransmissionCore._cs_realize_agent_object
    orig_fire = TransmissionCore._cs_fire
    orig_hazard = TransmissionCore._dose_response_hazard
    orig_infect = KorkinAgent.infect_with_pathogen

    def execute(self, epoch, agents, zone_pathogen_mass, hvac_downstream_zones=None, multi_pathogen_mass=None, quarantined_ids=None):
        self._quarantined_ids = set(quarantined_ids or ())
        _census_epoch(self, agents, epoch, rec)
        return orig_execute(
            self, epoch, agents, zone_pathogen_mass,
            hvac_downstream_zones=hvac_downstream_zones,
            multi_pathogen_mass=multi_pathogen_mass,
            quarantined_ids=quarantined_ids,
        )

    def realize(self, agent, kind, station, epoch, pathogen_id):
        obj = orig_realize(self, agent, kind, station, epoch, pathogen_id)
        if pathogen_id == PID:
            rec["objects_minted"][kind] += 1
        return obj

    def fire(self, source, state, epoch, zone_name, token, members, pathogen_id, profile, matrix, obj=None):
        if pathogen_id == PID:
            rec["events_fired"][source[0]] += 1
        return orig_fire(
            self, source, state, epoch, zone_name, token, members,
            pathogen_id, profile, matrix, obj=obj,
        )

    def hazard(self, agent, pathogen_id, effective_dose):
        value = orig_hazard(self, agent, pathogen_id, effective_dose)
        if pathogen_id == PID:
            rec["hazard_evaluations"] += 1
            rec["hazard_positive_dose_evaluations"] += int(effective_dose > 0.0)
            rec["hazard_sum"] += value
        return value

    def infect(self, pathogen_id, dose, epoch, **kwargs):
        already = bool(self.is_infected_with(pathogen_id))
        orig_infect(self, pathogen_id, dose, epoch, **kwargs)
        if pathogen_id == PID and not already:
            rec["infect_calls"].append({
                "agent_id": self.agent_id,
                "role": self.role,
                "work_zone": getattr(self, "work_zone", ""),
                "dining_zone": getattr(self, "dining_zone", ""),
                "epoch": epoch,
                "dose": dose,
            })

    def on_emit(_core, agent, pathogen_id, zone_name, epoch, pool_gain, before, _ctx):
        if pathogen_id != PID:
            return
        records = getattr(
            agent, "emesis_deposition_records_by_pathogen", {},
        ).get(pathogen_id, [])
        fired = len(records) - int(before)
        if fired <= 0:
            return
        rec["emesis_events"].append({
            "epoch": epoch,
            "agent_id": agent.agent_id,
            "role": getattr(agent, "role", ""),
            "zone": zone_name,
            "pool_gain": pool_gain,
            "episodes_fired": fired,
            "episode_loads": [row.get("episode_load") for row in records[before:]],
        })

    TransmissionCore.execute_transmission = execute
    TransmissionCore._cs_realize_agent_object = realize
    TransmissionCore._cs_fire = fire
    TransmissionCore._dose_response_hazard = hazard
    TransmissionCore._emit_emesis = wrap_emit_emesis(TransmissionCore, on_emit)
    KorkinAgent.infect_with_pathogen = infect


def _sum_epochs(rows: list[dict[str, Any]], key: str) -> int:
    return sum(int(row.get(key, 0)) for row in rows)


def _aggregate_epoch_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keys = [
        "infected", "infected_crew", "infected_passenger", "shedding",
        "shedding_crew", "shedding_passenger", "symptomatic",
        "symptomatic_crew", "symptomatic_passenger",
        "food_handler_structural", "food_handler_shedding",
        "food_handler_eligible", "food_handler_eligible_symptomatic",
        "food_handler_eligible_post_symptomatic",
        "food_handler_eligible_pre_or_never_symptomatic",
        "diner_structural", "diner_shedding", "diner_eligible",
        "diner_eligible_symptomatic", "diner_eligible_post_symptomatic",
        "diner_eligible_pre_or_never_symptomatic",
        "shedding_but_quarantined", "shedding_but_confined",
    ]
    return {
        f"{key}_host_epochs": _sum_epochs(rows, key) for key in keys
    } | {
        f"max_{key}": max((int(row.get(key, 0)) for row in rows), default=0)
        for key in keys
    } | {
        f"epochs_positive_{key}": sum(int(int(row.get(key, 0)) > 0) for row in rows)
        for key in keys
    }


def _final_infected_hosts(agents: list[KorkinAgent]) -> list[dict[str, Any]]:
    rows = []
    for agent in agents:
        inf = agent.infections.get(PID)
        if inf is None:
            continue
        rows.append({
            "agent_id": agent.agent_id,
            "role": getattr(agent, "role", ""),
            "work_zone": getattr(agent, "work_zone", ""),
            "dining_zone": getattr(agent, "dining_zone", ""),
            "status": str(inf.get("status")),
            "ever_presented": ever_presented(inf),
            "will_present": inf.get("will_present"),
            "boarding_state": inf.get("boarding_state"),
            "onset_time_infected": inf.get("onset_time_infected"),
            "incubation_days": inf.get("incubation_days"),
            "shedding_duration_days": inf.get("shedding_duration_days"),
            "time_infected": inf.get("time_infected"),
            "infection_epoch": inf.get("infection_epoch"),
            "days_since_onset_at_boarding": inf.get("days_since_onset_at_boarding"),
            "symptom_axes": dict(inf.get("symptom_axes") or {}),
            "emesis_schedule": list(
                agent.emesis_episode_schedule_by_pathogen.get(PID, []),
            ),
            "emesis_censored_below_lod": (
                agent.emesis_censored_below_lod_by_pathogen.get(PID)
            ),
        })
    return rows


def run_one(platform_id: str, seed: int, epochs: int | None = None) -> dict[str, Any]:
    rec = _new_recorder()
    install_wrappers(rec)
    spec = hull_spec(platform_id, seed, epochs)
    with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
        with contextlib.redirect_stdout(_NullText()):
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            initial_ids = {
                a.agent_id for a in sim.engine.agents if a.is_infected_with(PID)
            }
            initial_rows = _final_infected_hosts(sim.engine.agents)
            result = sim.run()
        final = result.history[-1].get("summary", {}) if result.history else {}
        core = sim.tx_core
        epoch_rows = rec["epoch_rows"]
        host_epochs = rec["host_epochs"]
        final_hosts = _final_infected_hosts(sim.engine.agents)
        acquired_ids = {
            row["agent_id"] for row in final_hosts if row["agent_id"] not in initial_ids
        }
        return _jsonable({
            "platform_id": platform_id,
            "seed": seed,
            "epochs": sim.num_epochs,
            "num_agents": len(sim.engine.agents),
            "realized_passengers": sum(
                1 for a in sim.engine.agents if getattr(a, "role", "") == "passenger"
            ),
            "realized_crew": sum(
                1 for a in sim.engine.agents if getattr(a, "role", "") == "crew"
            ),
            "run_seed": sim.seed,
            "config_echo": {
                "passenger_fraction": spec["config_overrides"]["ship_graph"]["agent_roles"]["passenger_fraction"],
                "boarding": spec["config_overrides"]["initiation"]["boarding"][PID],
                "crew_duty_exclusion": spec["config_overrides"].get("crew_duty_exclusion"),
                "common_source_events": spec["pathogen_overrides"][PID].get("common_source_events"),
                "dose_adjustment": spec["pathogen_overrides"][PID].get("dose_adjustment"),
            },
            "initial_infected_count": len(initial_ids),
            "initial_infected_by_role": Counter(row["role"] for row in initial_rows),
            "initial_infected_food_worker_count": sum(
                1 for row in initial_rows if row["role"] == "crew" and row["work_zone"] in core._service_zones
            ),
            "initial_infected_rows": initial_rows,
            "acquired_infected_count": len(acquired_ids),
            "final_infected_host_rows": final_hosts,
            "epoch_aggregates": _aggregate_epoch_rows(epoch_rows),
            "epoch_rows": epoch_rows,
            "host_epochs": host_epochs,
            "emesis_event_count": len(rec["emesis_events"]),
            "emesis_events": rec["emesis_events"],
            "objects_minted": rec["objects_minted"],
            "events_fired": rec["events_fired"],
            "provisioned_source": core._cs_provisioned_source.get(PID, {}),
            "common_source_telemetry": core.common_source_telemetry,
            "object_rows": list(core._cs_object_log),
            "event_rows": list(core._cs_event_log),
            "hazard": {
                "evaluations": rec["hazard_evaluations"],
                "positive_dose_evaluations": rec["hazard_positive_dose_evaluations"],
                "summed_naive_hazard": rec["hazard_sum"],
            },
            "infect_calls": rec["infect_calls"],
            "final_summary": final,
            "compliance_log": list(sim.state.compliance_log),
            "explicit_seed_agent_ids": sorted(getattr(sim.engine, "explicit_seed_agent_ids", [])),
        })


def _write_json(path: str, payload: dict[str, Any]) -> None:
    safe = confine_to_base(str(REPO_ROOT), path)
    parent = os.path.dirname(safe) or str(REPO_ROOT)
    prepare_output_directory(parent, allowed_roots=(str(REPO_ROOT),))
    with validated_open(
        safe, "w", allowed_roots=(str(REPO_ROOT),), encoding="utf-8",
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    payload = run_one(args.platform, args.seed, args.epochs)
    _write_json(args.out, payload)


if __name__ == "__main__":
    main()
