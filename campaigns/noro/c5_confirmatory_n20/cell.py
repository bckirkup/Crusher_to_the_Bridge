#!/usr/bin/env python3
"""Run one frozen bounded n=20 Norovirus confirmatory cell."""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_RUNNER_DIR = _REPO_ROOT / "picard_framework" / "runs" / "mega_cruise_campaign"
if str(_RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(_RUNNER_DIR))
_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

import yaml  # noqa: E402
from campaign_runner import engine_git_sha, make_picard_spec  # noqa: E402
from design import BUNDLE_ID, CELL_SCHEMA, PATHOGEN_ID, cell_for_index, run_id_for_cell  # noqa: E402

from orchestrator_types import STATUS_RANK  # noqa: E402
from picard_framework.analysis.sentinel.line_list import (  # noqa: E402
    filter_infirmary_cases,
    reconcile_line_list_channels,
)
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.epidemic_labels import epidemic_took_off, first_vsp_posting_index  # noqa: E402
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402
from simulation_utils.platform_complement import allocate_nominal_agent_classes  # noqa: E402
from telemetry_buffer.observation_model.score_anchors import (  # noqa: E402
    passes_vsp_passenger_posting_rule,
)
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402
from tools.diag.readout_common import write_run_zip  # noqa: E402
from tools.noro_diag.explorer_archive_linkage import (  # noqa: E402
    build_cabin_roster,
    build_onset_provenance,
    compute_cabin_clustering,
)
from tools.noro_diag.per_host_dose_challenge import _attach_voyage_blocks  # noqa: E402

HASH_SEED = "1"
DISEMBARKATION_CENSOR_EPOCH = 175

FOOD_ROUTES = {"common_source_food", "food", "food_contamination"}
DIRECT_ROUTES = {"direct_contact", "direct", "droplet_contact"}
CAREGIVER_ROUTES = {"caregiver", "service_to_host"}
AEROSOL_ROUTES = {
    "aerosol", "droplet", "hvac_airborne", "emesis_aerosol", "flush_aerosol",
}
ROUTE_GROUPS = {
    "food_dominant_infections": FOOD_ROUTES,
    "fomite_dominant_infections": {"fomite"},
    "direct_contact_dominant_infections": DIRECT_ROUTES,
    "caregiver_dominant_infections": CAREGIVER_ROUTES,
    "aerosol_dominant_infections": AEROSOL_ROUTES,
}
ROUTE_COUNT_SPECS = {
    "route_count_direct_contact": DIRECT_ROUTES,
    "route_count_caregiver": CAREGIVER_ROUTES,
    "route_count_fomite": {"fomite"},
    "route_count_food": FOOD_ROUTES,
    "route_count_aerosol": {"aerosol"},
    "route_count_droplet": {"droplet"},
    "route_count_hvac_airborne": {"hvac_airborne"},
    "route_count_emesis_aerosol": {"emesis_aerosol"},
    "route_count_flush_aerosol": {"flush_aerosol"},
    "route_count_environmental_source": {"environmental_source"},
}


_MAX_RECORDED_VSP_731_EVENTS = 50


def _is_vsp_731_crossover(
    role: str, venue: str, zone_metadata: dict[str, Any],
) -> bool:
    """Return True when a crew/passenger enters the opposite role's sanitary head (VSP §7.3.1)."""
    zfunc = str((zone_metadata.get(venue) or {}).get("zone_function") or "").lower()
    role_norm = role.lower()
    return (
        (role_norm == "crew" and zfunc == "sanitary_passenger")
        or (role_norm == "passenger" and zfunc == "sanitary_crew")
    )


def _resolve_surveillance_strategy(cfg: dict[str, Any]) -> str:
    """Resolve the live active surveillance strategy from the runtime engine config."""
    cascade = cfg.get("diagnostic_cascade") or {}
    if bool(cascade.get("enabled", False)):
        config_path = str(cascade.get("config_path") or "").lower()
        return "cascade_mpx" if ("multiplex" in config_path or "mpx" in config_path) else "cascade"
    syndromic = cfg.get("syndromic") or {}
    sick_call = float(syndromic.get("sick_call_probability", 0.0) or 0.0)
    if sick_call > 0.0:
        return "syndromic"
    obs_enabled = bool((cfg.get("observation") or {}).get("enabled", True))
    if obs_enabled:
        return "none"
    wearable_enabled = bool((cfg.get("wearable_monitoring") or {}).get("enabled", True))
    counter_conf = bool((cfg.get("ship_graph") or {}).get("counter_confinement_enabled", True))
    if not wearable_enabled and not counter_conf:
        return "none_true"
    return "none_env"


class StoplightWatch:
    """Accumulate stoplight channels and live VSP §7.3.1 sanitary segregation audits."""

    def __init__(self) -> None:
        self.alert = False
        self.syndromic_amber = False
        self.syndromic_red = False
        self.environmental = False
        self.clinical = False
        self.any_amber = False
        self.any_red = False
        self.vsp_731_violations = 0
        self.sanitary_audit_epochs = 0
        self.vsp_731_violation_events: list[dict[str, Any]] = []

    def _record_vsp_731_violation(
        self, epoch: int, agent_id: int, role: str, venue: str, zone_function: str, channel: str,
    ) -> None:
        self.vsp_731_violations += 1
        if len(self.vsp_731_violation_events) < _MAX_RECORDED_VSP_731_EVENTS:
            self.vsp_731_violation_events.append({
                "epoch": epoch,
                "agent_id": agent_id,
                "role": role,
                "venue": venue,
                "zone_function": zone_function,
                "channel": channel,
            })

    def _observe_sanitary_access(self, sim: Any, work: Any) -> None:
        self.sanitary_audit_epochs += 1
        tx_core = getattr(sim, "tx_core", None)
        engine = getattr(sim, "engine", None)
        if tx_core is None or engine is None:
            return
        zone_metadata = getattr(tx_core, "zone_metadata", None) or {}
        if not zone_metadata:
            return
        agents = getattr(engine, "agents", None) or ()
        role_by_id = {
            int(agent.agent_id): str(getattr(agent, "role", "")).lower()
            for agent in agents
        }
        epoch = int(getattr(work, "epoch", -1))
        seen_pairs: set[tuple[int, str]] = set()

        for aid, venues in (getattr(tx_core, "_sanitary_visits", None) or {}).items():
            agent_id = int(aid)
            role = role_by_id.get(agent_id, "")
            for venue in venues or ():
                venue_name = str(venue)
                if _is_vsp_731_crossover(role, venue_name, zone_metadata):
                    zfunc = str((zone_metadata.get(venue_name) or {}).get("zone_function") or "")
                    self._record_vsp_731_violation(epoch, agent_id, role, venue_name, zfunc, "sanitary_visit")
                    seen_pairs.add((agent_id, venue_name))

        for stool_map in (getattr(tx_core, "_sanitary_stool_venues", None) or {}).values():
            for aid, venue in (stool_map or {}).items():
                agent_id = int(aid)
                venue_name = str(venue)
                if (agent_id, venue_name) in seen_pairs:
                    continue
                role = role_by_id.get(agent_id, "")
                if _is_vsp_731_crossover(role, venue_name, zone_metadata):
                    zfunc = str((zone_metadata.get(venue_name) or {}).get("zone_function") or "")
                    self._record_vsp_731_violation(epoch, agent_id, role, venue_name, zfunc, "sanitary_stool")
                    seen_pairs.add((agent_id, venue_name))

        for agent in agents:
            loc = getattr(agent, "current_location", None) or getattr(agent, "current_zone", None)
            if not loc:
                continue
            agent_id = int(agent.agent_id)
            venue_name = str(loc)
            if (agent_id, venue_name) in seen_pairs:
                continue
            role = role_by_id.get(agent_id, "")
            if _is_vsp_731_crossover(role, venue_name, zone_metadata):
                zfunc = str((zone_metadata.get(venue_name) or {}).get("zone_function") or "")
                self._record_vsp_731_violation(epoch, agent_id, role, venue_name, zfunc, "current_location")
                seen_pairs.add((agent_id, venue_name))

    def observe(self, sim: Any, work: Any) -> None:
        status = str(getattr(getattr(work, "state", None), "trigger_status", "BASELINE"))
        self.alert |= STATUS_RANK.get(status, 0) >= STATUS_RANK["ALERT"]
        modes = (getattr(work, "stoplights", None) or {}).get(
            "detection_escalation",
        ) or {}
        levels = {str(k): str(v).upper() for k, v in modes.items()}
        syndromic = levels.get("syndromic", "GREEN")
        self.syndromic_amber |= syndromic in {"AMBER", "RED"}
        self.syndromic_red |= syndromic == "RED"
        self.environmental |= levels.get("environmental", "GREEN") in {"AMBER", "RED"}
        self.clinical |= levels.get("clinical", "GREEN") in {"AMBER", "RED"}
        self.any_amber |= any(v in {"AMBER", "RED"} for v in levels.values())
        self.any_red |= any(v == "RED" for v in levels.values())
        self._observe_sanitary_access(sim, work)


def pin_hash_seed() -> None:
    if os.environ.get("PYTHONHASHSEED") == HASH_SEED:
        return
    env = {**os.environ, "PYTHONHASHSEED": HASH_SEED}
    os.execve(sys.executable, [sys.executable, *sys.argv], env)


def _exact_agent_classes(passengers: int, crew: int) -> list[dict[str, Any]]:
    cfg = yaml.safe_load((_REPO_ROOT / "crusher_labs" / "config.yaml").read_text())
    classes = copy.deepcopy(cfg["ship_graph"]["agent_classes"])
    return allocate_nominal_agent_classes(classes, passengers=passengers, crew=crew)


def build_spec(cell: dict[str, Any], line_list_path: Path, epochs_override: int | None) -> dict[str, Any]:
    hull = cell["hull"]
    arm = cell["arm"]
    passengers = int(hull["passengers"])
    crew = int(hull["crew"])
    total = passengers + crew
    epochs = int(hull["epochs"] if epochs_override is None else epochs_override)
    initiation: dict[str, Any] = {"boarding": {"enabled": False}}
    if cell["explicit_seeds"]:
        initiation["explicit_seeds"] = copy.deepcopy(cell["explicit_seeds"])
    overrides = {
        "ship_graph": {
            "num_agents": total,
            "agent_classes": _exact_agent_classes(passengers, crew),
        },
        "initiation": initiation,
        "transmission": {
            "sanitary_visit_mode": arm["sanitary_visit_mode"],
            "emesis_detectable_min_episodes": int(arm["emesis_detectable_min_episodes"]),
            "common_source": {
                "provisioned_source": {
                    "prevalence_scale": float(cell["prevalence_scale"]),
                },
            },
        },
        "agent_behavior": {
            "dining_rotation_probability": float(arm["dining_rotation_probability"]),
        },
    }
    run_id = run_id_for_cell(cell)
    spec = make_picard_spec(
        run_id,
        platform=hull["platform_id"],
        bundle=BUNDLE_ID,
        pathogen_overrides=None,
        config_overrides=overrides,
        seed=int(cell["seed"]),
        epochs=epochs,
        num_agents=total,
        history_retention="compact",
    )
    spec["run"]["sentinel_line_list"] = os.path.relpath(line_list_path, _REPO_ROOT)
    return spec


def _initially_infected(sim: Any) -> set[int]:
    infected: set[int] = set()
    for agent in sim.engine.agents:
        for record in (getattr(agent, "infections", None) or {}).values():
            status = (record or {}).get("status")
            if getattr(status, "name", status) == "INFECTED":
                infected.add(int(agent.agent_id))
                break
    return infected


def _validate_initial_state(sim: Any, cell: dict[str, Any]) -> set[int]:
    hull = cell["hull"]
    counts = {"passenger": 0, "crew": 0}
    stewards = 0
    for agent in sim.engine.agents:
        counts[str(agent.role)] = counts.get(str(agent.role), 0) + 1
        stewards += str(getattr(agent, "agent_class", "")) == "Hotel_Steward"
    intended = {"passenger": int(hull["passengers"]), "crew": int(hull["crew"])}
    if counts.get("passenger") != intended["passenger"] or counts.get("crew") != intended["crew"]:
        raise RuntimeError(f"complement mismatch: initialized {counts}, intended {intended}")
    if stewards <= 0:
        raise RuntimeError("no Hotel_Steward agents initialized")
    prevalent = _initially_infected(sim)
    expected_prevalent = 5 if cell["cohort_type"] == "nonfood_primary" else 0
    if len(prevalent) != expected_prevalent:
        raise RuntimeError(
            f"initially infected count {len(prevalent)} != expected {expected_prevalent}",
        )
    return prevalent


def _resolved_config_witness(sim: Any, cell: dict[str, Any]) -> dict[str, Any]:
    tx = sim.cfg.get("transmission") or {}
    profile = sim.tx_core.pathogen_profiles[PATHOGEN_ID]
    ps = ((tx.get("common_source") or {}).get("provisioned_source") or {})
    escalation = sim.cfg.get("escalation") or {}
    return {
        "sanitary_visit_mode": tx.get("sanitary_visit_mode"),
        "emesis_detectable_min_episodes": profile.get("emesis_detectable_min_episodes", 3),
        "dining_rotation_probability": (sim.cfg.get("agent_behavior") or {}).get(
            "dining_rotation_probability",
        ),
        "prevalence_scale": ps.get("prevalence_scale"),
        "dose_adjustment": profile.get("dose_adjustment"),
        "vsp_lockdown_threshold": escalation.get("lockdown_attack_rate"),
        "surveillance_strategy": _resolve_surveillance_strategy(sim.cfg),
        "expected": {
            "sanitary_visit_mode": cell["arm"]["sanitary_visit_mode"],
            "emesis_detectable_min_episodes": cell["arm"]["emesis_detectable_min_episodes"],
            "dining_rotation_probability": cell["arm"]["dining_rotation_probability"],
            "prevalence_scale": cell["prevalence_scale"],
        },
    }


def _validate_witness(witness: dict[str, Any]) -> None:
    mismatches = {
        key: (witness.get(key), value)
        for key, value in witness["expected"].items()
        if witness.get(key) != value
    }
    if mismatches:
        raise RuntimeError(f"arm resolution mismatch: {mismatches}")


def _max_trigger_status(series: list[dict[str, Any]], final_status: str) -> str:
    statuses = [str(row.get("trigger_status") or "BASELINE") for row in series]
    statuses.append(str(final_status or "BASELINE"))
    return max(statuses, key=lambda s: STATUS_RANK.get(s, -1))


def _route_counts(final_summary: dict[str, Any]) -> dict[str, int]:
    routes = final_summary.get("infections_by_dominant_route") or {}
    row = {
        column: int(sum(int(routes.get(route, 0)) for route in names))
        for column, names in ROUTE_GROUPS.items()
    }
    row.update({
        column: int(sum(int(routes.get(route, 0)) for route in names))
        for column, names in ROUTE_COUNT_SPECS.items()
    })
    assigned = set().union(*ROUTE_COUNT_SPECS.values())
    row["route_count_other"] = int(sum(
        int(count) for route, count in routes.items() if route not in assigned
    ))
    return row


def _rate(num: int, den: int) -> float | None:
    return float(num) / float(den) if den > 0 else None


def _role_counts(summary: dict[str, Any], stem: str) -> tuple[int, int, int]:
    return (
        int(summary.get(f"cumulative_{stem}", 0)),
        int(summary.get(f"cumulative_{stem}_passenger", 0)),
        int(summary.get(f"cumulative_{stem}_crew", 0)),
    )


def _clinical_case_counts(
    line_list: dict[str, Any], declared_ids: set[int], censor_epoch: int,
) -> tuple[int, int]:
    cases = filter_infirmary_cases(
        line_list.get("clinical_cases") or [],
        exclude_unreported=True,
        exclude_subclinical=True,
        require_sick_call=True,
        max_epoch=censor_epoch,
    )
    pax = 0
    crew = 0
    for case in cases:
        pid = int(case["person_id"])
        if bool(case.get("crew")):
            crew += 1
        elif pid not in declared_ids:
            pax += 1
    return pax, crew


def _gi_onset_counts(cases: list[dict[str, Any]]) -> tuple[int, int]:
    pax = sum(1 for case in cases if case.get("role") == "passenger")
    crew = sum(1 for case in cases if case.get("role") == "crew")
    return pax, crew


def _reconciliation(
    line_list: dict[str, Any], summary: dict[str, Any], preboarding: dict[str, int],
) -> dict[str, Any]:
    reported = {
        "passenger": int(
            summary.get(
                "cumulative_genuine_reported_cases_passenger",
                summary.get("cumulative_reported_cases_passenger", 0),
            ),
        ),
        "crew": int(
            summary.get(
                "cumulative_genuine_reported_cases_crew",
                summary.get("cumulative_reported_cases_crew", 0),
            ),
        ),
    }
    return reconcile_line_list_channels(
        line_list.get("clinical_cases") or [],
        reported_totals_by_role=reported,
        preboarding_declared_by_role=preboarding,
        strict=False,
    )


def _metrics_context(
    sim: Any, result: Any, line_list: dict[str, Any], prevalent_ids: set[int],
) -> dict[str, Any]:
    clock = sim.engine.clock
    voyage_days_exact = float(clock.days_elapsed(int(result.num_epochs)))
    n_days = max(1, math.ceil(voyage_days_exact))
    censor_epoch = (
        DISEMBARKATION_CENSOR_EPOCH
        if int(result.num_epochs) > DISEMBARKATION_CENSOR_EPOCH
        else max(0, int(result.num_epochs) - 1)
    )
    roster = build_cabin_roster(sim)
    provenance = build_onset_provenance(
        sim, line_list, prevalent_ids, prevalent_ids, clock, n_days,
        censor_epoch=censor_epoch,
    )
    clustering = compute_cabin_clustering(
        roster, provenance["cases"], role="passenger", declared_ids=prevalent_ids,
    )
    return {
        "n_days": n_days,
        "voyage_days_exact": voyage_days_exact,
        "censor_epoch": censor_epoch,
        "cabin_roster": roster,
        "onset_provenance": provenance,
        "cabin_clustering": clustering,
    }


def _sukhrie_row(sim: Any) -> dict[str, Any]:
    block = sim.tx_core.sukhrie_transmission_summary(PATHOGEN_ID, sim.engine.agents)
    return {
        "resolved_a2_clinical_fraction": block.get("resolved_a2_clinical_fraction"),
        "sukhrie_r_sym": block.get("r_sym"),
        "sukhrie_r_asym": block.get("r_asym"),
        "sukhrie_r_asym_over_r_sym": block.get("r_asym_over_r_sym"),
        "sukhrie_within_upper_bound": block.get("within_sukhrie_upper_bound"),
        "sukhrie_sec_sym": int(block.get("secondary_from_symptomatic") or 0),
        "sukhrie_sec_asym_only": int(block.get("secondary_from_asymptomatic") or 0),
        "sukhrie_sec_incubating_source": int(block.get("secondary_from_incubating_source") or 0),
        "sukhrie_sec_recovered_shedding": int(block.get("secondary_from_recovered_shedding") or 0),
        "sukhrie_sec_unknown": int(block.get("secondary_from_unknown") or 0),
        "sukhrie_total_human_secondaries": int(block.get("total_human_secondaries") or 0),
        "sukhrie_sym_hosts": int(block.get("symptomatic_source_hosts") or 0),
        "sukhrie_asym_hosts": int(block.get("asymptomatic_source_hosts") or 0),
        "sukhrie_incubating_hosts": int(block.get("incubating_source_hosts") or 0),
    }


def _core_count_row(sim: Any) -> dict[str, Any]:
    telemetry = sim.tx_core.caregiver_telemetry
    return {
        "galley_crew_cabin_deliveries": int(telemetry.get("galley_crew_cabin_deliveries", 0)),
        "galley_crew_emesis_cleanups": int(telemetry.get("galley_crew_emesis_cleanups", 0)),
        "service_deliveries": int(telemetry.get("service_deliveries", 0)),
        "cleanup_steward_responses": int(telemetry.get("cleanup_steward_responses", 0)),
        "cs_objects_count": len(getattr(sim.tx_core, "_cs_object_log", ()) or ()),
    }


def build_flat_row(
    cell: dict[str, Any], spec: dict[str, Any], result: Any, payload: dict[str, Any],
    sim: Any, line_list: dict[str, Any], prevalent_ids: set[int],
    watch: StoplightWatch, wall_clock_s: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    summary = payload["summary"]
    series = payload.get("timeseries") or []
    final_status = str(result.final_trigger_status or "BASELINE")
    infected, infected_pax, infected_crew = _role_counts(summary, "ever_infected")
    ill, ill_pax, ill_crew = _role_counts(summary, "ever_ill")
    reported, reported_pax, reported_crew = _role_counts(summary, "reported_cases")
    n_pax = int(summary.get("passenger_complement") or cell["hull"]["passengers"])
    n_crew = int(summary.get("crew_complement") or cell["hull"]["crew"])
    pax_rate = _rate(reported_pax, n_pax)
    crew_rate = _rate(reported_crew, n_crew)
    pax_posted = passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_rate if pax_rate is not None else 0.0},
    )
    posted = bool(pax_posted or (crew_rate or 0.0) >= 0.03)
    a5_raw = pax_rate / crew_rate if pax_rate is not None and crew_rate not in (None, 0.0) else None
    context = _metrics_context(sim, result, line_list, prevalent_ids)
    gi_pax, gi_crew = _gi_onset_counts(context["onset_provenance"]["cases"])
    inf_pax, inf_crew = _clinical_case_counts(
        line_list, prevalent_ids, int(context["censor_epoch"]),
    )
    sar = context["cabin_clustering"]["sar_and_multiplicity"]
    preboarding = {
        role: int(summary.get(f"preboarding_declared_cases_{role}", 0))
        for role in ("passenger", "crew")
    }
    reconciliation = _reconciliation(line_list, summary, preboarding)
    witness = _resolved_config_witness(sim, cell)
    row: dict[str, Any] = {
        "run_id": run_id_for_cell(cell),
        "arm_id": cell["arm"]["arm_id"],
        "cohort_type": cell["cohort_type"],
        "hull_label": cell["hull"]["hull_label"],
        "platform_id": cell["hull"]["platform_id"],
        "provenance_badge": cell["hull"]["provenance_badge"],
        "pathogen": "none" if cell["cohort_type"] == "pathogen_free_null" else "norovirus",
        "pathogen_id": "none" if cell["cohort_type"] == "pathogen_free_null" else PATHOGEN_ID,
        "seed": int(cell["seed"]),
        "num_epochs": int(result.num_epochs),
        "surveillance_strategy": witness["surveillance_strategy"],
        "dose_adjustment": witness["dose_adjustment"],
        "vsp_lockdown_threshold": witness["vsp_lockdown_threshold"],
        "sanitary_visit_mode": witness["sanitary_visit_mode"],
        "dining_rotation_probability": witness["dining_rotation_probability"],
        "emesis_detectable_min_episodes": witness["emesis_detectable_min_episodes"],
        "prevalence_scale": witness["prevalence_scale"],
        "outbreak_occurred": epidemic_took_off(
            series,
            clock=sim.engine.clock,
            pax_reported_ar=pax_rate if pax_rate is not None else 0.0,
        ),
        "vsp_posted": posted,
        "epidemic_took_off": epidemic_took_off(
            series,
            clock=sim.engine.clock,
            pax_reported_ar=pax_rate if pax_rate is not None else 0.0,
        ),
        "first_vsp_epoch": (
            int(series[posting_idx]["epoch"])
            if pax_posted and (posting_idx := first_vsp_posting_index(series)) is not None
            else None
        ),
        "max_trigger_status": _max_trigger_status(series, final_status),
        "final_trigger_status": final_status,
        "n_pax": n_pax,
        "n_crew": n_crew,
        "n_hotel_stewards": sum(str(getattr(a, "agent_class", "")) == "Hotel_Steward" for a in sim.engine.agents),
        "ever_infected": infected,
        "ever_infected_pax": infected_pax,
        "ever_infected_crew": infected_crew,
        "ever_ill": ill,
        "ever_ill_pax": ill_pax,
        "ever_ill_crew": ill_crew,
        "reported_total": reported,
        "reported_pax": reported_pax,
        "reported_crew": reported_crew,
        "pax_reported_ar": pax_rate,
        "crew_reported_ar": crew_rate,
        "a2_onboard_presentation": ill / infected if infected > 0 else None,
        "a3_runtime": reported / ill if ill > 0 else None,
        "a5_posted": a5_raw if pax_posted else None,
        "a5_raw": a5_raw,
        "gi_onsets_day7_pax": gi_pax,
        "gi_onsets_day7_crew": gi_crew,
        "infirmary_ex_decl_pax": inf_pax,
        "infirmary_crew": inf_crew,
        "recon_ok": bool(reconciliation.get("reconciled", False)),
        "cabinmate_sar_strict_temporal": sar.get("cabinmate_sar_strict_temporal"),
        "cabinmate_sar_any_additional": sar.get("cabinmate_sar_any_additional"),
        "day5_cabinmate_or_scored": False,
        "strict_secondary_cases": int(sar.get("strict_secondary_cases") or 0),
        "strict_at_risk_cabinmates": int(sar.get("strict_at_risk_cabinmates") or 0),
        "affected_multi_berth_cabins": int(sar.get("affected_multi_berth_cabins") or 0),
        **_sukhrie_row(sim),
        **_core_count_row(sim),
        **_route_counts(summary),
        "stoplight_alert_fired": bool(watch.alert),
        "stoplight_syndromic_amber_fired": bool(watch.syndromic_amber),
        "stoplight_syndromic_red_fired": bool(watch.syndromic_red),
        "stoplight_env_amber_or_red_fired": bool(watch.environmental),
        "stoplight_clinical_amber_or_red_fired": bool(watch.clinical),
        "stoplight_amber_fired": bool(watch.any_amber),
        "stoplight_red_fired": bool(watch.any_red),
        "vsp_731_violations": int(watch.vsp_731_violations),
        "wall_clock_s": round(float(wall_clock_s), 1),
    }
    return row, context


def _evidence_zip_members(
    spec: dict[str, Any], payload: dict[str, Any], line_list: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, str]:
    return {
        "run_spec.json": json.dumps(spec),
        "timeseries.json": json.dumps(payload.get("timeseries") or []),
        "sentinel_line_list.json": json.dumps(line_list),
        "cabin_roster.json": json.dumps(context["cabin_roster"]),
        "onset_provenance.json": json.dumps(context["onset_provenance"]),
    }


def run_cell(
    index: int, out_dir: Path, epochs_override: int | None = None,
    evidence_artifact: Path | None = None,
) -> tuple[Path, Path]:
    cell = cell_for_index(index)
    run_id = run_id_for_cell(cell)
    json_path = Path(resolve_child_path(str(out_dir), f"c5_cell_{index:03d}.json"))
    line_list_path = Path(resolve_child_path(str(out_dir), f"c5_cell_{index:03d}.line_list.json"))
    spec = build_spec(cell, line_list_path, epochs_override)
    watch = StoplightWatch()
    started = time.perf_counter()
    with materialized_picard_spec(spec, _REPO_ROOT) as picard_spec:
        sim = ShipSimulation(picard_spec, display=False)
        sim.initialize()
        prevalent_ids = _validate_initial_state(sim, cell)
        witness = _resolved_config_witness(sim, cell)
        _validate_witness(witness)
        sim.epoch_observer = watch.observe
        result = sim.run()
    wall_clock_s = time.perf_counter() - started
    line_list = json.loads(line_list_path.read_text(encoding="utf-8"))
    line_list_path.unlink()
    payload: dict[str, Any] = {}
    _attach_voyage_blocks(payload, spec, result, int(cell["hull"]["passengers"]) + int(cell["hull"]["crew"]))
    row, context = build_flat_row(
        cell, spec, result, payload, sim, line_list, prevalent_ids, watch, wall_clock_s,
    )
    artifact = {
        "schema": CELL_SCHEMA,
        "matrix_index": int(index),
        "engine_git_sha": engine_git_sha(),
        "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "cell": {
            "cohort_type": cell["cohort_type"],
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
            "hull_label": cell["hull"]["hull_label"],
        },
        "config_witness": witness,
        "row": row,
        "reconciliation": _reconciliation(
            line_list,
            payload["summary"],
            {
                role: int(payload["summary"].get(f"preboarding_declared_cases_{role}", 0))
                for role in ("passenger", "crew")
            },
        ),
        "diagnostics": {
            "censor_epoch": context["censor_epoch"],
            "onset_provenance_summary": context["onset_provenance"]["summary"],
            "cabin_clustering": context["cabin_clustering"]["sar_and_multiplicity"],
            "common_source_telemetry": sim.tx_core.common_source_telemetry,
            "caregiver_telemetry": sim.tx_core.caregiver_telemetry,
            "sukhrie_summary": sim.tx_core.sukhrie_transmission_summary(
                PATHOGEN_ID, sim.engine.agents,
            ),
            "vsp_731_audit": {
                "audit_epochs": int(watch.sanitary_audit_epochs),
                "violations": int(watch.vsp_731_violations),
                "sample_events": list(watch.vsp_731_violation_events),
            },
        },
    }
    json_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    zip_path = write_run_zip(
        out_dir, "c5", run_id, payload,
        _evidence_zip_members(spec, payload, line_list, context),
    )
    if evidence_artifact is not None:
        evidence_artifact.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(zip_path, evidence_artifact)
        zip_path = evidence_artifact
    return json_path, zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-index", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs-override", type=int, default=None)
    parser.add_argument("--evidence-artifact", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if argv is None:
        pin_hash_seed()
    out_dir = Path(prepare_output_directory(
        str(args.out), allowed_roots=(str(_REPO_ROOT),),
    ))
    json_path, zip_path = run_cell(
        args.matrix_index, out_dir, args.epochs_override, args.evidence_artifact,
    )
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    row = payload["row"]
    print(
        f"index {args.matrix_index}: infected={row['ever_infected']} "
        f"reported={row['reported_total']} posted={row['vsp_posted']} "
        f"recon={row['recon_ok']} wall={row['wall_clock_s']}s -> {json_path} {zip_path}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
