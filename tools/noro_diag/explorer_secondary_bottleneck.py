#!/usr/bin/env python3
"""Explorer post-hand secondary-transmission bottleneck diagnostic.

Two bounded readouts, neither of which changes the engine or fits an input:

* ``archive`` re-reads retained compact run zips and reproduces the cascade the
  archives can support: final infection and onboard acquisition counts by role,
  dominant-route acquisition counts pooled over roles, clinical onset and
  report counts/delays by role, and reported route by role. It also records the
  joins the compact archives do not retain.
* ``probe`` replays selected tier seeds verbatim through the campaign worker's
  composition functions under the read-only per-host dose instrumentation. The
  replay writes the measured summed challenge hazard, route-specific onboard
  acquisitions joined to role and clinical outcome, common-source object
  witnesses, and the loaded-carrier encounters excluded by the frozen
  ``shedders_only`` hand redeposition/donor gates.

The probe is a diagnostic replay of individual frozen cells, not a campaign and
not an arm contrast. It requires ``PYTHONHASHSEED=1`` at interpreter start,
matching the Batch worker.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import importlib.util
import json
import math
import os
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
_CAMPAIGN_RUNNER = REPO_ROOT / "picard_framework" / "runs" / "mega_cruise_campaign"
if str(_CAMPAIGN_RUNNER) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_RUNNER))

from campaign_runner import generate_tier_runs  # noqa: E402

from engines import transmission_core as tc  # noqa: E402
from engines.fomite_surfaces import pickup_gate_open  # noqa: E402
from picard_framework.pathogen_overrides import load_pathogen_bundle  # noqa: E402
from simulation_utils import asset_defaults  # noqa: E402
from simulation_utils.paths import (  # noqa: E402
    prepare_output_directory,
    resolve_child_path,
    resolve_repo_path,
)
from tools.diag.instrument_common import attr_patches, jsonable  # noqa: E402
from tools.diag.json_io import validated_json_load  # noqa: E402
from tools.noro_diag.dose_response import load_dose_response  # noqa: E402
from tools.noro_diag.explorer_archive_linkage import (  # noqa: E402
    FOOD_ROUTES,
    compute_cabin_clustering,
)
from tools.noro_diag.per_host_dose_challenge import (  # noqa: E402
    Recorder,
    _route_attribution_from_acquisitions,
    instrumented,
    summarise,
)

ROLES = ("passenger", "crew")
NONFOOD_ROUTES = ("fomite", "caregiver", "emesis_aerosol", "direct_contact")
HASH_SEED = "1"


def _quantile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _interval(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "median": statistics.median(values) if values else None,
        "q05": _quantile(values, 0.05),
        "q95": _quantile(values, 0.95),
    }


def _role_cases(cases: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        role: [case for case in cases if ("crew" if case["crew"] else "passenger") == role]
        for role in ROLES
    }


def _report_delays(cases: list[dict[str, Any]]) -> dict[str, list[int]]:
    by_role = _role_cases(cases)
    return {
        role: [
            int(case["report_epoch"] - case["onset_epoch"])
            for case in rows
            if case.get("report_epoch") is not None
        ]
        for role, rows in by_role.items()
    }


def _optional_archive_json(
    archive: zipfile.ZipFile, names: set[str], member: str,
) -> dict[str, Any] | None:
    if member not in names:
        return None
    return json.loads(archive.read(member))


def _attach_compact_linkage(
    row: dict[str, Any],
    summary: dict[str, Any],
    line_list: dict[str, Any],
    onset_provenance: dict[str, Any] | None,
    cabin_roster: dict[str, Any] | None,
) -> None:
    prov_summary = (
        onset_provenance.get("summary")
        if onset_provenance is not None
        else summary.get("onset_provenance_summary")
    )
    if prov_summary is not None:
        excl = prov_summary["excluding_declared_by_role"]["passenger"]
        inc = prov_summary["incident_by_role"]["passenger"]
        row["onset_provenance_present"] = True
        row["exact_nonfood_passenger_onsets_excluding_declared"] = int(
            excl["non_food"],
        )
        row["exact_nonfood_onboard_passenger_onsets"] = int(
            excl["non_food_onboard"],
        )
        row["exact_nonfood_passenger_onsets_incident"] = int(inc["non_food"])
        row["exact_food_passenger_onsets_excluding_declared"] = int(
            excl["food"],
        )
        row["onsets_by_route_and_role"] = prov_summary["counts_by_role_and_route"]
        row["nonfood_passenger_evaluable"] = int(excl["non_food"]) >= 20
        row["nonfood_onboard_passenger_evaluable"] = (
            int(excl["non_food_onboard"]) >= 20
        )
    if cabin_roster is not None:
        row["cabin_roster_present"] = True
        row["cabin_roster_agents"] = int(cabin_roster["n_agents"])
        row["cabin_roster_cabins"] = int(cabin_roster["n_cabins"])
        cases = (
            onset_provenance["cases"]
            if onset_provenance is not None
            else (line_list.get("clinical_cases") or [])
        )
        declared_ids = set(
            (summary.get("introduction") or {}).get("declared_seed_agent_ids") or (),
        )
        row["cabin_clustering"] = compute_cabin_clustering(
            cabin_roster,
            cases,
            role="passenger",
            declared_ids=declared_ids,
        )
    elif summary.get("cabin_clustering") is not None:
        row["cabin_roster_present"] = False
        row["cabin_clustering"] = summary["cabin_clustering"]


def archive_seed_row(zip_path: Path) -> dict[str, Any]:
    """Extract the compact-archive cascade row for one seed."""
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        summary = json.loads(archive.read("summary.json"))
        line_list = json.loads(archive.read("sentinel_line_list.json"))
        onset_provenance = _optional_archive_json(
            archive, names, "onset_provenance.json",
        )
        cabin_roster = _optional_archive_json(
            archive, names, "cabin_roster.json",
        )
    block = summary["summary"]
    initiation = summary["introduction"]["initiation_manifest"]
    boarding = initiation["boarding"]["norwalk_gi"]
    explicit = sum(int(seed.get("seeded", 0)) for seed in initiation.get("seeds", ()))
    drawn = boarding["drawn_by_role"]
    initial_by_role = {
        "passenger": int(drawn.get("passenger", 0)) + explicit,
        "crew": int(drawn.get("crew", 0)),
    }
    final_infection = {
        role: int(block.get(f"cumulative_ever_infected_{role}", 0))
        for role in ROLES
    }
    routes = {
        str(route): int(count)
        for route, count in (block.get("infections_by_dominant_route") or {}).items()
    }
    cases = line_list.get("clinical_cases") or []
    case_roles = _role_cases(cases)
    aboard = summary["onsets_by_day"]["excluding_declared_seeds"]
    row = {
        "seed": int(summary["seed"]),
        "run_id": summary["run_id"],
        "engine_git_sha": summary["engine_git_sha"],
        "initial_infected_by_role": initial_by_role,
        "initial_infected_total": len(summary.get("initially_infected_agent_ids") or ()),
        "boarding_composition": boarding["composition"],
        "final_infection_by_role": final_infection,
        "onboard_acquisition_by_role": {
            role: final_infection[role] - initial_by_role[role] for role in ROLES
        },
        "onboard_acquisition_total": sum(routes.values()),
        "dominant_route_acquisitions_all_roles": routes,
        "food_acquisitions": sum(
            int(routes.get(route, 0)) for route in FOOD_ROUTES
        ),
        "person_object_acquisitions": sum(
            int(routes.get(route, 0)) for route in NONFOOD_ROUTES
        ),
        "ever_ill_by_role": {
            role: int(block.get(f"cumulative_ever_ill_{role}", 0)) for role in ROLES
        },
        "reported_by_role": {
            role: int(block.get(f"cumulative_reported_cases_{role}", 0))
            for role in ROLES
        },
        "clinical_cases_by_role": {role: len(rows) for role, rows in case_roles.items()},
        "unreported_clinical_by_role": {
            role: sum(case.get("report_epoch") is None for case in rows)
            for role, rows in case_roles.items()
        },
        "report_delay_epochs_by_role": _report_delays(cases),
        "onsets_excluding_declared_by_role": {
            role: int(sum(aboard[role])) for role in ROLES
        },
        "evaluable": (
            sum(aboard["passenger"]) >= 20 and sum(aboard["crew"]) >= 5
        ),
        "reported_cases_by_dominant_route": block.get(
            "reported_cases_by_dominant_route", {},
        ),
        "reported_cases_by_channel": block.get("reported_cases_by_channel", {}),
        "protocols": summary.get("protocols", {}),
    }
    _attach_compact_linkage(row, summary, line_list, onset_provenance, cabin_roster)
    return row


def passenger_nonfood_onset_upper_bound(row: dict[str, Any]) -> int:
    """Population-consistent upper bound on non-food passenger onsets.

    The evaluability threshold scores ``onsets_excluding_declared_by_role``
    (all passenger clinical line-list onsets excluding the declared boarding
    seeds). Every passenger counted in
    ``reported_cases_by_dominant_route["passenger"]["common_source_food"]`` is
    a symptomatic true-positive infirmary reporter whose dominant establishing
    onboard acquisition was food (never a declared boarding seed, which
    buckets under ``"imported"``). Subtracting that proven food-reported subset
    from ``onsets_excluding_declared_by_role["passenger"]`` yields a
    population-consistent upper bound on non-food passenger onsets that retains
    every non-sick-call line-list case (both unreported cases and
    wearable/screening/cascade detections whose ``report_epoch`` is populated)
    as well as non-declared boarding imports.
    """
    onsets = int(row["onsets_excluding_declared_by_role"]["passenger"])
    reported = row["reported_cases_by_dominant_route"].get("passenger") or {}
    food_reported = sum(int(reported.get(route, 0)) for route in FOOD_ROUTES)
    return max(0, onsets - food_reported)


def _sum_route(rows: list[dict[str, Any]]) -> dict[str, int]:
    totals: Counter[str] = Counter()
    for row in rows:
        totals.update(row["dominant_route_acquisitions_all_roles"])
    return dict(sorted(totals.items()))


def _sum_nested_counter(rows: list[dict[str, Any]], field: str) -> dict[str, dict[str, int]]:
    return {
        role: dict(sum(
            (Counter((row[field].get(role) or {})) for row in rows),
            Counter(),
        ))
        for role in ROLES
    }


def _sum_reported_route(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    return _sum_nested_counter(rows, "reported_cases_by_dominant_route")


def _sum_reported_channel(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    return _sum_nested_counter(rows, "reported_cases_by_channel")


def _flatten_delays(rows: list[dict[str, Any]]) -> dict[str, list[int]]:
    return {
        role: [
            delay
            for row in rows
            for delay in row["report_delay_epochs_by_role"][role]
        ]
        for role in ROLES
    }


def archive_aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Fleet-level archive cascade, with food and person/object routes split."""
    delays = _flatten_delays(rows)
    clinical_counts = [
        sum(row["clinical_cases_by_role"].values()) for row in rows
    ]
    unreported_fraction = [
        sum(row["unreported_clinical_by_role"].values()) / clinical
        for row, clinical in zip(rows, clinical_counts)
        if clinical
    ]
    evaluable = [row for row in rows if row["evaluable"]]
    evaluable_delays = _flatten_delays(evaluable)
    evaluable_unreported_fraction = [
        sum(row["unreported_clinical_by_role"].values())
        / sum(row["clinical_cases_by_role"].values())
        for row in evaluable
        if sum(row["clinical_cases_by_role"].values())
    ]
    food_positive = [row for row in rows if row["food_acquisitions"] > 0]
    composition: Counter[str] = Counter()
    for row in rows:
        composition.update(row["boarding_composition"])
    out: dict[str, Any] = {
        "cells": len(rows),
        "evaluable_seeds": sorted(row["seed"] for row in evaluable),
        "route_acquisitions_all_roles": _sum_route(rows),
        "food_zero_cells": sum(row["food_acquisitions"] == 0 for row in rows),
        "food_positive_cells": len(food_positive),
        "evaluable_food_positive": (
            evaluable_food_pos := sum(row["food_acquisitions"] > 0 for row in evaluable)
        ),
        "food_positive_evaluable_fraction": (
            evaluable_food_pos / len(food_positive) if food_positive else None
        ),
        "person_object_positive_non_evaluable_cells": sum(
            row["person_object_acquisitions"] > 0 for row in rows if not row["evaluable"]
        ),
        "person_object_non_evaluable_median": statistics.median([
            row["person_object_acquisitions"] for row in rows if not row["evaluable"]
        ]) if any(not row["evaluable"] for row in rows) else None,
        "boarding_composition_totals": dict(sorted(composition.items())),
        "clinical_cases_per_seed": _interval([float(v) for v in clinical_counts]),
        "unreported_fraction_per_seed": _interval(unreported_fraction),
        "unreported_total_by_role": {
            role: sum(row["unreported_clinical_by_role"][role] for row in rows)
            for role in ROLES
        },
        "report_delay_epochs": {
            role: _interval([float(v) for v in delays[role]]) for role in ROLES
        },
        "evaluable_report_delay_epochs": {
            role: _interval([float(v) for v in evaluable_delays[role]])
            for role in ROLES
        },
        "evaluable_unreported_fraction_per_seed": _interval(
            evaluable_unreported_fraction,
        ),
        "evaluable_passenger_nonfood_onset_upper_bounds": {
            str(row["seed"]): passenger_nonfood_onset_upper_bound(row)
            for row in evaluable
        },
        "evaluable_passenger_nonfood_onset_upper_bound_max": max(
            (passenger_nonfood_onset_upper_bound(row) for row in evaluable),
            default=None,
        ),
        "reported_route_totals_by_role": _sum_reported_route(rows),
        "reported_channel_totals_by_role": _sum_reported_channel(rows),
        "evaluable_reported_route_totals_by_role": _sum_reported_route(evaluable),
        "evaluable_reported_channel_totals_by_role": _sum_reported_channel(evaluable),
        "infection_acquisition_ill_report_by_role": {
            role: {
                "final_infections": sum(row["final_infection_by_role"][role] for row in rows),
                "onboard_acquisitions": sum(row["onboard_acquisition_by_role"][role] for row in rows),
                "ever_ill": sum(row["ever_ill_by_role"][role] for row in rows),
                "reported": sum(row["reported_by_role"][role] for row in rows),
            }
            for role in ROLES
        },
    }
    prov_rows = [row for row in rows if row.get("onset_provenance_present")]
    if prov_rows:
        out["exact_nonfood_passenger_onsets_excluding_declared_by_seed"] = {
            str(row["seed"]): int(row["exact_nonfood_passenger_onsets_excluding_declared"])
            for row in prov_rows
        }
        out["exact_nonfood_onboard_passenger_onsets_by_seed"] = {
            str(row["seed"]): int(row["exact_nonfood_onboard_passenger_onsets"])
            for row in prov_rows
        }
        out["nonfood_passenger_evaluable_seeds"] = sorted(
            row["seed"] for row in prov_rows if row.get("nonfood_passenger_evaluable")
        )
        out["food_zero_nonfood_evaluable_seeds"] = sorted(
            row["seed"]
            for row in prov_rows
            if row["food_acquisitions"] == 0 and row.get("nonfood_passenger_evaluable")
        )
    roster_rows = [row for row in rows if row.get("cabin_clustering") is not None]
    if roster_rows:
        temporal_ors = [
            float(row["cabin_clustering"]["full_voyage_temporal_multi_berth"]["odds_ratio"])
            for row in roster_rows
            if row["cabin_clustering"]["full_voyage_temporal_multi_berth"]["odds_ratio"] is not None
        ]
        day5_ors = [
            float(row["cabin_clustering"]["day5_window_temporal_multi_berth"]["odds_ratio"])
            for row in roster_rows
            if row["cabin_clustering"]["day5_window_temporal_multi_berth"]["odds_ratio"] is not None
        ]
        sars = [
            float(row["cabin_clustering"]["sar_and_multiplicity"]["cabinmate_sar_strict_temporal"])
            for row in roster_rows
            if row["cabin_clustering"]["sar_and_multiplicity"]["cabinmate_sar_strict_temporal"] is not None
        ]
        out["cabin_clustering_summary"] = {
            "cells_with_cabin_clustering": len(roster_rows),
            "full_voyage_temporal_or": _interval(temporal_ors),
            "day5_window_temporal_or": _interval(day5_ors),
            "cabinmate_sar_strict_temporal": _interval(sars),
        }
    return out


def paired_archive_rows(
    pre_rows: list[dict[str, Any]], post_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Seed-label paired evaluability transitions, not common-random pairing."""
    pre = {row["seed"]: row for row in pre_rows}
    post = {row["seed"]: row for row in post_rows}
    transitions: Counter[str] = Counter()
    for seed in sorted(set(pre) & set(post)):
        before = pre[seed]["evaluable"]
        after = post[seed]["evaluable"]
        if before and after:
            key = "both_evaluable"
        elif before:
            key = "pre_only_evaluable"
        elif after:
            key = "post_only_evaluable"
        else:
            key = "neither_evaluable"
        transitions[key] += 1
    return {
        "paired_seed_labels": len(set(pre) & set(post)),
        "evaluable_transitions": dict(transitions),
        "pairing_limitation": "matched seed labels only; mechanism changes alter RNG streams",
    }


def load_archive_rows(root: Path) -> list[dict[str, Any]]:
    rows = [archive_seed_row(path) for path in sorted(root.rglob("*.zip"))]
    if not rows:
        raise SystemExit(f"no run zips under {root}")
    return rows


def write_json(path: Path, payload: dict[str, Any], *, gzipped: bool = False) -> None:
    if gzipped:
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=1, sort_keys=True)
        return
    path.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_archive(args: argparse.Namespace) -> int:
    post_rows = load_archive_rows(args.post_results)
    payload: dict[str, Any] = {
        "schema": "explorer_secondary_bottleneck_archive/1.0",
        "post_results": str(args.post_results),
        "post": {
            "aggregate": archive_aggregate(post_rows),
            "seeds": post_rows,
        },
        "definitions": {
            "infection": "cumulative_ever_infected_* final count, imports included",
            "onboard_acquisition_by_role": "final ever-infected minus initialized infectious boarders and five explicit passenger seeds",
            "route_acquisition": "engine final infections_by_dominant_route; pooled over roles because compact archives retain no per-acquisition rows",
            "onset": "sentinel line-list clinical case onset_epoch; route and infection-import status are not retained per case",
            "report": "cumulative true-positive reported cases; reported_cases_by_dominant_route is the only role x route route dimension retained",
            "evaluable": "at least 20 passenger and 5 crew onsets excluding only the five declared seeds",
        },
        "compact_archive_limitations": [
            "no susceptible dose, effective dose, frailty, or per-epoch hazard is retained",
            "no acquisition-level host role, epoch, route ledger, or clinical outcome join is retained",
            "infections_by_dominant_route is pooled across passenger and crew",
            "clinical line-list cases carry person, crew, onset and report epoch, but not acquisition route or import/onboard status",
            "common-source lot minting, pan extent, object exhaustion, and pan-cohort witnesses are dropped",
            "boarding composition is aggregate counts, not per-host state, although initially_infected_agent_ids is retained",
            "confinement and protocol timing are aggregate witnesses, not per-exposure factors",
        ],
    }
    if args.pre_results is not None:
        pre_rows = load_archive_rows(args.pre_results)
        payload["pre"] = {
            "aggregate": archive_aggregate(pre_rows),
            "seeds": pre_rows,
        }
        payload["paired_pre_post"] = paired_archive_rows(pre_rows, post_rows)
    out_dir = Path(prepare_output_directory(str(args.out), allowed_roots=(str(REPO_ROOT),)))
    path = Path(resolve_child_path(str(out_dir), "archive_cascade.json"))
    write_json(path, payload)
    print(f"written: {path}")
    return 0


class CarrierGateRecorder:
    """Witness loaded non-shedding carriers excluded by shedders_only pools."""

    def __init__(self, pathogen_id: str) -> None:
        self.pathogen_id = pathogen_id
        self.rows: dict[str, dict[str, Any]] = defaultdict(self._bucket)

    @staticmethod
    def _bucket() -> dict[str, Any]:
        return {
            "excluded_encounters": 0,
            "excluded_load_gec": 0.0,
            "max_load_gec": 0.0,
            "unique_agent_ids": set(),
        }

    def _record(
        self,
        site: str,
        agents: list[Any],
        admitted: list[tuple[Any, float]],
        shedding_ids: set[int] | None = None,
        profile: dict[str, Any] | None = None,
    ) -> None:
        admitted_ids = {int(agent.agent_id) for agent, _sv in admitted}
        shedding_ids = shedding_ids or set()
        for agent in agents:
            if int(agent.agent_id) in admitted_ids:
                continue
            load = float(agent.hand_load_by_pathogen.get(self.pathogen_id, 0.0))
            if not pickup_gate_open(load):
                continue
            shedding = (
                int(agent.agent_id) in shedding_ids
                if shedding_ids
                else float(agent.get_pathogen_shedding(self.pathogen_id, profile or {})) > 0.0
            )
            if shedding:
                continue
            row = self.rows[site]
            row["excluded_encounters"] += 1
            row["excluded_load_gec"] += load
            row["max_load_gec"] = max(row["max_load_gec"], load)
            row["unique_agent_ids"].add(int(agent.agent_id))

    def install(self, patches: Any) -> None:
        recorder = self
        core_cls = tc.TransmissionCore
        original_depositors = core_cls._get_hand_depositors
        original_donors = core_cls._get_hand_donors

        def depositors(core: Any, agents: list[Any], pathogen_id: str, profile: dict | None = None) -> Any:
            admitted = original_depositors(core, agents, pathogen_id, profile)
            if pathogen_id == recorder.pathogen_id:
                recorder._record("environmental_redeposit", agents, admitted, profile=profile)
            return admitted

        def donors(core: Any, occupants: list[Any], shedders: list[tuple[Any, float]], pathogen_id: str) -> Any:
            admitted = original_donors(core, occupants, shedders, pathogen_id)
            if pathogen_id == recorder.pathogen_id:
                shedding_ids = {int(agent.agent_id) for agent, _sv in shedders}
                recorder._record("direct_hand_donor", occupants, admitted, shedding_ids=shedding_ids)
            return admitted

        patches.swap(core_cls, "_get_hand_depositors", depositors)
        patches.swap(core_cls, "_get_hand_donors", donors)

    def as_dict(self) -> dict[str, Any]:
        return {
            site: {
                **{key: value for key, value in row.items() if key != "unique_agent_ids"},
                "unique_agents": len(row["unique_agent_ids"]),
                "unique_agent_ids": sorted(row["unique_agent_ids"]),
            }
            for site, row in sorted(self.rows.items())
        }


def load_explorer_cell() -> Any:
    path = REPO_ROOT / "campaigns" / "noro" / "explorer_reconstruction_posthand_01" / "cell.py"
    spec = importlib.util.spec_from_file_location("explorer_posthand_cell", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pin_hash_seed() -> None:
    if os.environ.get("PYTHONHASHSEED") == HASH_SEED:
        return
    raise SystemExit(f"PYTHONHASHSEED={HASH_SEED} is required at interpreter start")


def select_specs(
    manifest_path: Path,
    tier: str,
    seeds: list[int],
    epochs_override: int | None = None,
) -> list[tuple[str, dict[str, Any]]]:
    manifest = validated_json_load(REPO_ROOT, manifest_path)
    wanted = set(seeds)
    clock = manifest.get("natural_history_clock")
    rows = []
    for run_id, spec in generate_tier_runs(
        manifest,
        tier,
        epochs_override=epochs_override,
        natural_history_clock=str(clock) if clock is not None else None,
    ):
        if int(spec["run"]["random_seed"]) in wanted:
            rows.append((run_id, copy.deepcopy(spec)))
    missing = sorted(wanted - {int(spec["run"]["random_seed"]) for _rid, spec in rows})
    if missing:
        raise SystemExit(f"tier {tier} does not generate seeds {missing}")
    return rows


def acquisition_outcomes(rec: Recorder, sim: Any, line_list: dict[str, Any]) -> list[dict[str, Any]]:
    agents_by_id = {int(agent.agent_id): agent for agent in sim.engine.agents}
    roles = {agent_id: str(agent.role) for agent_id, agent in agents_by_id.items()}
    cases = {str(case["person_id"]): case for case in line_list.get("clinical_cases", [])}
    rows = []
    for row in rec.acquisitions:
        agent_id = int(row["agent_id"])
        case = cases.get(str(agent_id))
        infection = (agents_by_id[agent_id].infections or {}).get(rec.pathogen_id, {})
        rows.append({
            **row,
            "role": roles.get(agent_id),
            "became_clinical": case is not None,
            "onset_epoch": case.get("onset_epoch") if case else None,
            "report_epoch": case.get("report_epoch") if case else None,
            "report_delay_epochs": (
                case["report_epoch"] - case["onset_epoch"]
                if case and case.get("report_epoch") is not None else None
            ),
            "will_present": infection.get("will_present"),
            "presented": infection.get("presented"),
        })
    return rows


def common_source_witness(core: Any) -> dict[str, Any]:
    return {
        "telemetry": jsonable(getattr(core, "common_source_telemetry", {})),
        "provisioned_source": jsonable(getattr(core, "_cs_provisioned_source", {})),
        "object_log": jsonable(getattr(core, "_cs_object_log", [])),
        "event_log": jsonable(getattr(core, "_cs_event_log", [])),
    }


def mechanism_config_witness(core: Any) -> dict[str, Any]:
    return {
        "hand_surface_pickup_scope": getattr(core, "hand_surface_pickup_scope", None),
        "hand_redeposit_mode": getattr(core, "hand_redeposit_mode", None),
        "hand_donor_mode": getattr(core, "hand_donor_mode", None),
        "contamination_solver": getattr(core, "contamination_solver", None),
        "contact_mode": getattr(core, "contact_mode", None),
        "common_source_mode": getattr(core, "common_source_mode", None),
    }


def archive_reference(zip_root: Path | None, seed: int) -> dict[str, Any] | None:
    if zip_root is None:
        return None
    matches = sorted(zip_root.glob(f"*s{seed}.zip"))
    if not matches:
        return None
    row = archive_seed_row(matches[0])
    return {
        "zip": str(matches[0]),
        "dominant_route_acquisitions_all_roles": row["dominant_route_acquisitions_all_roles"],
        "onboard_acquisition_by_role": row["onboard_acquisition_by_role"],
        "final_infection_by_role": row["final_infection_by_role"],
        "ever_ill_by_role": row["ever_ill_by_role"],
        "reported_by_role": row["reported_by_role"],
    }


def fidelity_block(probe_summary: dict[str, Any], reference: dict[str, Any] | None) -> dict[str, Any]:
    recomputed = probe_summary["transmission"]["route_attribution"]["recomputed"]["infections_by_dominant_route"]
    out: dict[str, Any] = {"recomputed_route_counts": recomputed}
    if reference is not None:
        out["reference_archive"] = reference
        out["route_counts_match_reference"] = (
            {key: int(value) for key, value in recomputed.items()}
            == reference["dominant_route_acquisitions_all_roles"]
        )
    return out


def run_one_probe(
    run_id: str,
    spec: dict[str, Any],
    manifest: dict[str, Any],
    tier: str,
    out_dir: Path,
    reference_root: Path | None,
) -> dict[str, Any]:
    cell = load_explorer_cell()
    seed = int(spec["run"]["random_seed"])
    pathogen_id = "norwalk_gi"
    alpha, beta = load_dose_response(pathogen_id, str(spec["catalog"]["pathogen_bundle_id"]))
    rec = Recorder(pathogen_id=pathogen_id)
    carrier = CarrierGateRecorder(pathogen_id)
    line_path = Path(resolve_child_path(str(out_dir), f"{run_id}.line_list.json"))
    captured: dict[str, Any] = {}
    original_run = cell.ShipSimulation.run

    def capturing_run(self: Any, *args: Any, **kwargs: Any) -> Any:
        captured["sim"] = self
        return original_run(self, *args, **kwargs)

    with attr_patches() as patches:
        carrier.install(patches)
        patches.swap(cell.ShipSimulation, "run", capturing_run)
        with instrumented(rec, set()):
            payload, line_list = cell.run_cell(spec, manifest, tier, line_path)
    sim = captured.get("sim")
    if sim is None:
        raise RuntimeError(f"seed {seed}: simulation object was not captured")
    epochs = int(spec["run"]["num_epochs"])
    probe = summarise(rec, alpha, beta, seed, epochs)
    probe["transmission"]["route_attribution"] = {
        "engine_tally": {
            "infections_by_dominant_route": (
                payload["summary"].get("infections_by_dominant_route") or {}
            ),
        },
        "recomputed": _route_attribution_from_acquisitions(rec.acquisitions),
    }
    probe.update({
        "schema": "explorer_secondary_bottleneck_probe/1.0",
        "run_id": run_id,
        "tier": tier,
        "engine_git_sha": payload.get("engine_git_sha"),
        "python_hash_seed": payload.get("python_hash_seed"),
        "acquisition_outcomes": acquisition_outcomes(rec, sim, line_list),
        "carrier_gate": carrier.as_dict(),
        "common_source": common_source_witness(sim.tx_core),
        "mechanism_config": mechanism_config_witness(sim.tx_core),
        "introduction": payload.get("introduction"),
        "archive_shape": {
            "final_infection_by_role": {
                role: int(payload["summary"].get(f"cumulative_ever_infected_{role}", 0))
                for role in ROLES
            },
            "ever_ill_by_role": {
                role: int(payload["summary"].get(f"cumulative_ever_ill_{role}", 0))
                for role in ROLES
            },
            "reported_by_role": {
                role: int(payload["summary"].get(f"cumulative_reported_cases_{role}", 0))
                for role in ROLES
            },
            "engine_route_tally": payload["summary"].get("infections_by_dominant_route", {}),
        },
        "clinical_line_list": {
            "cases": line_list.get("clinical_cases", []),
            "n_cases": len(line_list.get("clinical_cases", [])),
        },
        "onset_provenance_summary": payload.get("onset_provenance_summary"),
        "cabin_clustering": payload.get("cabin_clustering"),
        "presentation_model": load_presentation_model(pathogen_id),
    })
    probe["fidelity"] = fidelity_block(probe, archive_reference(reference_root, seed))
    path = Path(resolve_child_path(str(out_dir), f"explorer_bottleneck_seed{seed}.json.gz"))
    write_json(path, probe, gzipped=True)
    print(
        f"seed {seed}: evaluated hazard {probe['reconciliation']['sum_evaluated_hazard']:.6g}, "
        f"acquisitions {len(rec.acquired_ids)}, routes {probe['fidelity']['recomputed_route_counts']}; "
        f"written: {path}",
    )
    return probe



def _count_by(rows: list[dict[str, Any]], *keys: str) -> dict[str, int]:
    counts: Counter[tuple[str, ...]] = Counter()
    for row in rows:
        counts[tuple(str(row.get(key)) for key in keys)] += 1
    return {
        "|".join(key): int(count)
        for key, count in sorted(counts.items())
    }



def _route_epochs(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_route: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        by_route[str(row.get("dominant_route"))].append(int(row["epoch"]))
    return {
        route: {
            "count": len(epochs),
            "first_epoch": min(epochs),
            "last_epoch": max(epochs),
            "median_epoch": statistics.median(epochs),
        }
        for route, epochs in sorted(by_route.items())
    }

def _object_summaries(objects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            key: obj.get(key)
            for key in (
                "object_id", "source_kind", "zone", "item_label",
                "provisioned_source_id", "receipt_id", "lot_id",
                "seeded_epoch", "exhausted_epoch", "end_reason",
                "windows_covered", "pans_emitted", "servings_served",
                "dose_credited", "lot_servings", "quantity_servings",
                "quantity_g", "lot_titre_gec_per_g",
            )
        }
        for obj in objects
    ]



def load_presentation_model(
    pathogen_id: str,
    bundle: str = asset_defaults.DEFAULT_PATHOGEN_BUNDLE_ID,
) -> dict[str, Any]:
    """Return active presentation model spec (symptomatic_fraction or Hill)."""
    path = resolve_repo_path(
        str(REPO_ROOT), asset_defaults.pathogen_bundle_rel(bundle),
    )
    profile = load_pathogen_bundle(path).get(pathogen_id)
    if profile is None:
        raise SystemExit(
            f"no profile with pathogen_id {pathogen_id!r} in bundle {bundle!r}",
        )
    if "symptomatic_fraction" in profile:
        return {
            "mode": "symptomatic_fraction",
            "symptomatic_fraction": float(profile["symptomatic_fraction"]),
            "symptomatic_fraction_by_age_band": dict(
                profile.get("symptomatic_fraction_by_age_band") or {},
            ),
        }
    illness = profile["illness_probability"]
    return {
        "mode": "illness_probability_hill",
        "eta": float(illness["eta"]),
        "gamma": float(illness["gamma"]),
    }


def _presentation_base_probability(
    dose: float | None, model: dict[str, Any],
) -> float:
    if model["mode"] == "symptomatic_fraction":
        return float(model["symptomatic_fraction"])
    if dose is None:
        return 0.0
    return 1.0 - math.pow(1.0 + float(model["eta"]) * dose, -float(model["gamma"]))


def _route_role_conversion(
    rows: list[dict[str, Any]],
    model: dict[str, Any],
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(str(row.get("dominant_route")), str(row.get("role")))].append(row)
    out = []
    for (route, role), group in sorted(groups.items()):
        effective = [
            float(row["effective_dose"])
            for row in group
            if row.get("effective_dose") is not None
        ]
        hazards = [
            float(row["hazard"])
            for row in group
            if row.get("hazard") is not None
        ]
        clinical = sum(bool(row["became_clinical"]) for row in group)
        reported = sum(row.get("report_epoch") is not None for row in group)
        expected_clinical = sum(
            _presentation_base_probability(
                float(row["effective_dose"])
                if row.get("effective_dose") is not None else None,
                model,
            )
            for row in group
            if model["mode"] == "symptomatic_fraction"
            or row.get("effective_dose") is not None
        )
        out.append({
            "route": route,
            "role": role,
            "acquisitions": len(group),
            "clinical": int(clinical),
            "reported": int(reported),
            "clinical_fraction": clinical / len(group),
            "reported_fraction": reported / len(group),
            "expected_clinical_base_model": expected_clinical,
            "median_effective_dose_gec": (
                statistics.median(effective) if effective else None
            ),
            "median_acquisition_hazard": (
                statistics.median(hazards) if hazards else None
            ),
        })
    return out

def probe_synthesis(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        probe = json.load(handle)
    acquisitions = probe.get("acquisition_outcomes") or []
    common = probe.get("common_source") or {}
    objects = common.get("object_log") or []
    reconciliation = probe["reconciliation"]
    joint = probe["joint"]
    hazard = float(reconciliation["sum_evaluated_hazard"])
    embedded = probe.get("presentation_model")
    if isinstance(embedded, dict) and embedded.get("mode"):
        pres_model = dict(embedded)
        model_source = "probe_embedded"
        model_note = (
            "presentation model recorded in the probe at capture time; "
            "age-band and host-factor modifiers are not reapplied in this "
            "scalar expectation"
        )
    else:
        # Pre-change probes lack an embedded model; ledger expectations for
        # those inventories stay in NORO-EXPLORER-SECONDARY-BOTTLENECK-01.
        pres_model = load_presentation_model("norwalk_gi")
        model_source = "active_profiles_fallback"
        model_note = (
            "probe has no embedded presentation_model; expectation uses "
            "active_profiles.json (not a historical remapping). Age-band and "
            "host-factor modifiers are not reapplied in this scalar expectation"
        )
    expected_clinical = sum(
        _presentation_base_probability(
            float(row["effective_dose"])
            if row.get("effective_dose") is not None else None,
            pres_model,
        )
        for row in acquisitions
        if pres_model["mode"] == "symptomatic_fraction"
        or row.get("effective_dose") is not None
    )
    return {
        "seed": int(probe["seed"]),
        "run_id": probe["run_id"],
        "engine_git_sha": probe.get("engine_git_sha"),
        "fidelity": probe.get("fidelity"),
        "mechanism_config": probe.get("mechanism_config"),
        "dose_response": probe.get("dose_response"),
        "frailty_drawn": probe.get("frailty_drawn"),
        "hazard": {
            "sum_evaluated_hazard": hazard,
            "poisson_zero_probability_from_summed_hazard": math.exp(-hazard),
            "naive_hazard": probe.get("naive_hazard"),
            "observed_onboard_acquisitions": len(acquisitions),
        },
        "dose_chain": {
            "sum_credited_scaled_gec": reconciliation["sum_credited_scaled_gec"],
            "sum_dose_read_at_challenge_gec": reconciliation["sum_dose_read_at_challenge_gec"],
            "sum_effective_dose_evaluated_gec": reconciliation["sum_effective_dose_evaluated_gec"],
            "hosts_credited_any_dose": joint["hosts_credited_any_dose"],
            "hosts_with_evaluated_challenge": joint["hosts_with_evaluated_challenge"],
            "hosts_credited_but_never_evaluated": joint["hosts_credited_but_never_evaluated"],
            "challenge_exit_reasons": joint["challenge_exit_reasons"],
        },
        "route_acquisitions": probe["transmission"]["route_attribution"]["recomputed"],
        "route_epochs": _route_epochs(acquisitions),
        "clinical_conversion": {
            "acquisitions_by_route_role": _count_by(acquisitions, "dominant_route", "role"),
            "clinical_by_route_role": _count_by(
                [row for row in acquisitions if row["became_clinical"]],
                "dominant_route", "role",
            ),
            "reported_by_route_role": _count_by(
                [row for row in acquisitions if row["report_epoch"] is not None],
                "dominant_route", "role",
            ),
            "by_route_role": _route_role_conversion(acquisitions, pres_model),
            "expected_clinical_base_model": expected_clinical,
            "presentation_model": {
                **pres_model,
                "source": model_source,
                "note": model_note,
            },
            "clinical_fraction": (
                sum(row["became_clinical"] for row in acquisitions) / len(acquisitions)
                if acquisitions else None
            ),
            "reported_fraction": (
                sum(row["report_epoch"] is not None for row in acquisitions) / len(acquisitions)
                if acquisitions else None
            ),
        },
        "carrier_gate": probe.get("carrier_gate"),
        "common_source": {
            "telemetry": common.get("telemetry"),
            "provisioned_source": common.get("provisioned_source"),
            "objects": _object_summaries(objects),
            "n_objects": len(objects),
            "n_events": len(common.get("event_log") or []),
        },
        "execution_witnesses": {
            "emesis": probe.get("emesis_witness"),
            "fomite": probe.get("fomite_witness"),
            "delivery_scale": probe.get("delivery_scale_witness"),
            "release_composition": probe.get("release_composition"),
        },
        "archive_shape": probe.get("archive_shape"),
    }



def archive_block_digest(block: dict[str, Any], keep_seeds: set[int]) -> dict[str, Any]:
    return {
        "aggregate": block["aggregate"],
        "seed_rows": [
            row for row in block["seeds"] if int(row["seed"]) in keep_seeds
        ],
    }

def run_synthesize(args: argparse.Namespace) -> int:
    archive = json.loads(args.archive.read_text(encoding="utf-8"))
    probes = [
        probe_synthesis(path)
        for directory in args.probe_dirs
        for path in sorted(directory.glob("explorer_bottleneck_seed*.json.gz"))
    ]
    if not probes:
        raise SystemExit("no explorer_bottleneck_seed*.json.gz probes found")
    probe_seeds = {int(probe["seed"]) for probe in probes}
    keep_seeds = set(probe_seeds)
    keep_seeds.update(archive["post"]["aggregate"]["evaluable_seeds"])
    archive_digest = {
        key: archive[key]
        for key in ("definitions", "compact_archive_limitations", "paired_pre_post")
        if key in archive
    }
    for arm in ("post", "pre"):
        if arm in archive:
            archive_digest[arm] = archive_block_digest(archive[arm], keep_seeds)
    payload = {
        "schema": "explorer_secondary_bottleneck_synthesis/1.0",
        "archive": archive_digest,
        "probes": probes,
        "probe_limits": [
            "two representative seeds, not a tier estimate",
            "pre/post labels are not common-random-number pairs",
            "local replay fidelity is the per-seed route-count comparison recorded in fidelity",
        ],
    }
    out_dir = Path(prepare_output_directory(str(args.out), allowed_roots=(str(REPO_ROOT),)))
    path = Path(resolve_child_path(str(out_dir), "probe_synthesis.json"))
    write_json(path, payload)
    print(f"written: {path}")
    return 0

def run_probe(args: argparse.Namespace) -> int:
    manifest = validated_json_load(REPO_ROOT, args.manifest)
    rows = select_specs(args.manifest, args.tier, args.seeds, args.epochs_override)
    out_dir = Path(prepare_output_directory(str(args.out), allowed_roots=(str(REPO_ROOT),)))
    for run_id, spec in rows:
        run_one_probe(run_id, spec, manifest, args.tier, out_dir, args.reference_archives)
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    archive = sub.add_parser("archive")
    archive.add_argument("--post-results", type=Path, required=True)
    archive.add_argument("--pre-results", type=Path, default=None)
    archive.add_argument("--out", type=Path, required=True)
    probe = sub.add_parser("probe")
    probe.add_argument("--manifest", type=Path, required=True)
    probe.add_argument("--tier", required=True)
    probe.add_argument("--seeds", type=int, nargs="+", required=True)
    probe.add_argument("--epochs-override", type=int, default=None)
    probe.add_argument("--reference-archives", type=Path, default=None)
    probe.add_argument("--out", type=Path, required=True)
    synth = sub.add_parser("synthesize")
    synth.add_argument("--archive", type=Path, required=True)
    synth.add_argument("--probe-dirs", type=Path, nargs="+", required=True)
    synth.add_argument("--out", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "archive":
        return run_archive(args)
    if args.command == "synthesize":
        return run_synthesize(args)
    pin_hash_seed()
    return run_probe(args)


if __name__ == "__main__":
    raise SystemExit(main())
