#!/usr/bin/env python3
"""Cell worker for the 24-cell Norovirus Stage 2a mechanistic ablation campaign.

Runs paired food-leg and renewal-leg mechanistic ablation cells on the exact
Stage 2a N1_hand_wash + PR #1629 variable cabin occupancy wiring, emitting
observational ADV-148 surface-compartment attribution, role/day-resolved
secondary cascades, and passenger-vs-crew zone-occupancy person-time alongside
explicit non-operating ablation witnesses.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _ablation_runtime import (  # noqa: E402
    REPO_ROOT,
    load_local_design,
    load_regime1_module,
    load_stage2a_stage_gate,
)

from engines.mechanistic_telemetry import ZONE_GROUP_HUBS  # noqa: E402
from picard_framework.analysis.cabin_occupancy_wiring import (  # noqa: E402
    apply_cabin_occupancy_wiring,
    realized_cabin_occupancy_witness,
)
from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    check_route_accounting_parity,
    compute_dual_a3_estimands,
    compute_food3_telemetry,
)
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.execution_provenance import execution_provenance  # noqa: E402
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402
from tools.diag.readout_common import write_run_zip  # noqa: E402
from tools.noro_diag.per_host_dose_challenge import _attach_voyage_blocks  # noqa: E402

_design = load_local_design()
_stage_gate = load_stage2a_stage_gate()
_base = load_regime1_module("cell.py", "noro_regime1_prec11_v3_ablation_v1_base_cell")
_C5 = _base._C5
_C7 = _base._C7
_C10 = _base._C10

_CANONICAL_ZONE_GROUPS: tuple[str, ...] = tuple(ZONE_GROUP_HUBS.keys()) + ("other",)


def _bucket_int(container: dict[str, Any], key: str, field: str = "total") -> int:
    val = container.get(key)
    if isinstance(val, dict):
        return int(val.get(field, 0))
    return int(val or 0)


def _bucket_float(container: dict[str, Any], key: str, field: str = "total") -> float:
    val = container.get(key)
    if isinstance(val, dict):
        return float(val.get(field, 0.0))
    return float(val or 0.0)


def _build_initiation_overrides(cell: dict[str, Any]) -> dict[str, Any]:
    boarding: dict[str, Any] = {"enabled": bool(cell["boarding_enabled"])}
    flags = dict(cell["diagnostic_ablations"])
    if bool(flags.get("non_operating_zero_crew_renewal_founders")):
        boarding[_design.PATHOGEN_ID] = {
            "non_operating_zero_crew_renewal_founders": True,
        }
    initiation: dict[str, Any] = {"boarding": boarding}
    if cell["explicit_seeds"]:
        initiation["explicit_seeds"] = copy.deepcopy(cell["explicit_seeds"])
    return initiation


def _build_transmission_overrides(cell: dict[str, Any]) -> dict[str, Any]:
    arm = cell["arm"]
    tx: dict[str, Any] = {
        "sanitary_visit_mode": arm["sanitary_visit_mode"],
        "emesis_detectable_min_episodes": int(arm["emesis_detectable_min_episodes"]),
        "flush_aerosol_fraction": float(arm["flush_aerosol_fraction"]),
        "flush_aerosol_exhaust_overboard": bool(arm["flush_aerosol_exhaust_overboard"]),
        "flush_cabin_wet_unit_exhaust": bool(arm["flush_cabin_wet_unit_exhaust"]),
        "sanitary_exit_hand_wash": bool(arm["sanitary_exit_hand_wash"]),
        "common_source": {
            "mode": str(cell["common_source_mode"]),
            "provisioned_source": {
                "prevalence_scale": float(cell["prevalence_scale"]),
            },
        },
    }
    flags = dict(cell["diagnostic_ablations"])
    disable_sec = bool(flags.get("non_operating_disable_secondary_transmission"))
    unity_dis = bool(flags.get("non_operating_unity_disinfection_zero_refuge"))
    if disable_sec or unity_dis:
        tx["diagnostic_ablations"] = {
            "non_operating_disable_secondary_transmission": disable_sec,
            "non_operating_unity_disinfection_zero_refuge": unity_dis,
        }
    return tx


def build_spec(
    cell: dict[str, Any],
    line_list_path: Path,
    epochs_override: int | None = None,
) -> dict[str, Any]:
    hull = cell["hull"]
    arm = cell["arm"]
    passengers = int(hull["passengers"])
    crew = int(hull["crew"])
    total = passengers + crew
    epochs = int(hull["epochs"] if epochs_override is None else epochs_override)
    agent_classes, _ = apply_cabin_occupancy_wiring(
        _C5._exact_agent_classes(passengers, crew),
        occupancy_profile=cell.get("cabin_occupancy_profile", arm.get("cabin_occupancy_profile")),
    )
    overrides = {
        "ship_graph": {
            "num_agents": total,
            "agent_classes": agent_classes,
        },
        "initiation": _build_initiation_overrides(cell),
        "syndromic": {
            "gi_specificity": float(arm.get("gi_specificity", 1.0)),
        },
        "transmission": _build_transmission_overrides(cell),
        "agent_behavior": {
            "dining_rotation_probability": float(arm["dining_rotation_probability"]),
        },
    }
    spec = _base.make_picard_spec(
        _design.run_id_for_cell(cell),
        platform=hull["platform_id"],
        bundle=_design.BUNDLE_ID,
        pathogen_overrides=None,
        config_overrides=overrides,
        seed=int(cell["seed"]),
        epochs=epochs,
        num_agents=total,
        history_retention="compact",
    )
    spec["run"]["sentinel_line_list"] = os.path.relpath(line_list_path, REPO_ROOT)
    return spec


def _extract_boarding_entry(sim: Any) -> dict[str, Any] | None:
    manifest = getattr(sim.engine, "initiation_manifest", None)
    if not isinstance(manifest, dict):
        return None
    boarding = manifest.get("boarding")
    if not isinstance(boarding, dict):
        return None
    entry = boarding.get(_design.PATHOGEN_ID)
    return dict(entry) if isinstance(entry, dict) else None


def _extract_boarding_count_witness(sim: Any) -> dict[str, Any] | None:
    entry = _extract_boarding_entry(sim)
    if entry is None:
        return None
    witness = entry.get("count_stream_witness")
    return dict(witness) if isinstance(witness, dict) else None


def _expected_boarding_counts(cell: dict[str, Any]) -> dict[str, int]:
    key = (str(cell["hull"]["hull_label"]), int(cell["seed"]))
    expected = dict(_design.BOARDING_EXPECTED_DETAIL[key])
    if bool(cell["diagnostic_ablations"].get("non_operating_zero_crew_renewal_founders")):
        expected["sym_crew"] = 0
        expected["asym_crew"] = 0
        expected["sym_total"] = int(expected["sym_pax"])
        expected["asym_total"] = int(expected["asym_pax"])
    return expected


def _verify_boarding_count_witness(sim: Any, cell: dict[str, Any]) -> None:
    actual = _extract_boarding_count_witness(sim)
    if actual is None:
        raise RuntimeError("missing renewal boarding count_stream_witness on initiation_manifest")
    expected = _expected_boarding_counts(cell)
    for field in ("sym_pax", "asym_pax", "sym_crew", "asym_crew", "sym_total", "asym_total"):
        if int(actual.get(field, -1)) != int(expected[field]):
            raise RuntimeError(
                f"boarding count_stream_witness mismatch on {field}: "
                f"{actual.get(field)} != {expected[field]}",
            )
    entry = _extract_boarding_entry(sim) or {}
    if not isinstance(entry.get("host_draw_witness"), list):
        raise RuntimeError("missing v3 host_draw_witness on boarding initiation_manifest")
    if not isinstance(entry.get("cleared_reconciliation"), dict):
        raise RuntimeError("missing v3 cleared_reconciliation on boarding initiation_manifest")
    zero_crew = bool(cell["diagnostic_ablations"].get("non_operating_zero_crew_renewal_founders"))
    if zero_crew and not bool(entry.get("non_operating_zero_crew_renewal_founders")):
        raise RuntimeError("expected non_operating_zero_crew_renewal_founders witness on boarding manifest")


def _validate_initial_state(sim: Any, cell: dict[str, Any]) -> set[int]:
    hull = cell["hull"]
    counts = {"passenger": 0, "crew": 0}
    stewards = 0
    bridge = 0
    for agent in sim.engine.agents:
        counts[str(agent.role)] = counts.get(str(agent.role), 0) + 1
        stewards += str(getattr(agent, "agent_class", "")) == "Hotel_Steward"
        bridge += str(getattr(agent, "agent_class", "")) == "crew_bridge"
    if counts["passenger"] != int(hull["passengers"]) or counts["crew"] != int(hull["crew"]):
        raise RuntimeError(f"complement mismatch: initialized {counts}")
    if stewards <= 0 or bridge <= 0:
        raise RuntimeError(f"required crew classes missing: stewards={stewards}, bridge={bridge}")
    occ_witness = realized_cabin_occupancy_witness(sim)
    if not occ_witness.get("variable_occupancy_declared"):
        raise RuntimeError("PR #1629 variable cabin occupancy was not declared on ship_graph")
    if int(occ_witness.get("solo_minor_cabins_total", -1)) != 0:
        raise RuntimeError("solo_minor_cabins_total != 0")
    prevalent = _C5._initially_infected(sim)
    if bool(cell["boarding_enabled"]):
        _verify_boarding_count_witness(sim, cell)
    elif len(prevalent) != 0:
        raise RuntimeError(f"food-only cell expected 0 initial infections, got {len(prevalent)}")
    return prevalent


def _resolved_witness(sim: Any, cell: dict[str, Any]) -> dict[str, Any]:
    witness = _C10._resolved_config_witness(sim, cell)
    synd_cfg = sim.cfg.get("syndromic") or {}
    tx = sim.cfg.get("transmission") or {}
    cs = tx.get("common_source") or {}
    profile = sim.tx_core.pathogen_profiles[_design.PATHOGEN_ID]
    rem = profile.get("route_efficiency_multipliers") or {}
    init_cfg = (sim.cfg.get("initiation") or {}).get("boarding") or {}
    occ_witness = realized_cabin_occupancy_witness(sim)

    witness["gi_specificity"] = float(synd_cfg.get("gi_specificity", 1.0))
    witness["boarding_enabled"] = bool(init_cfg.get("enabled", False))
    witness["common_source_mode"] = str(cs.get("mode", "on")).strip().lower()
    witness["hvac_airborne_multiplier"] = float(rem.get("hvac_airborne", 0.0))
    witness["emesis_aerosol_multiplier"] = float(rem.get("emesis_aerosol", 0.0))
    witness["cabin_occupancy_profile"] = str(cell.get("cabin_occupancy_profile"))
    witness["variable_occupancy_declared"] = bool(occ_witness.get("variable_occupancy_declared"))

    witness["expected"]["gi_specificity"] = float(cell["arm"].get("gi_specificity", 1.0))
    witness["expected"]["boarding_enabled"] = bool(cell["boarding_enabled"])
    witness["expected"]["common_source_mode"] = str(cell["common_source_mode"])
    witness["expected"]["hvac_airborne_multiplier"] = float(_design.EXPECTED_HVAC_AIRBORNE_MULTIPLIER)
    witness["expected"]["emesis_aerosol_multiplier"] = float(_design.EXPECTED_EMESIS_AEROSOL_MULTIPLIER)
    witness["expected"]["cabin_occupancy_profile"] = str(_design.CABIN_OCCUPANCY_PROFILE)
    witness["expected"]["variable_occupancy_declared"] = True
    return witness


def _combined_ablation_witness(sim: Any, cell: dict[str, Any]) -> dict[str, Any]:
    tx_witness = dict(sim.tx_core.diagnostic_ablation_witness())
    tx_flags = dict(tx_witness.get("flags") or {})
    entry = _extract_boarding_entry(sim) or {}
    zero_crew = bool(entry.get("non_operating_zero_crew_renewal_founders", False))
    disable_sec = bool(tx_flags.get("non_operating_disable_secondary_transmission", False))
    unity_dis = bool(tx_flags.get("non_operating_unity_disinfection_zero_refuge", False))
    any_non_op = (
        bool(tx_witness.get("non_operating_ablation_active", False))
        or disable_sec
        or unity_dis
        or zero_crew
    )
    return {
        "non_operating_disable_secondary_transmission": disable_sec,
        "non_operating_unity_disinfection_zero_refuge": unity_dis,
        "non_operating_zero_crew_renewal_founders": zero_crew,
        "any_non_operating_ablation": any_non_op,
        "non_operating_ablation_active": any_non_op,
        "operating_gate_eligible": not any_non_op,
        "declared_treatment_id": str(cell["treatment_id"]),
        "declared_pair_id": str(cell["pair_id"]),
        "declared_leg": str(cell["leg"]),
    }


def _safe_ratio(num: float, den: float) -> float | None:
    if den <= 0.0:
        return None
    return float(num) / float(den)


def _populate_mechanistic_row_fields(
    row: dict[str, Any],
    sf_tel: dict[str, Any],
    occ_tel: dict[str, Any],
    ablation_witness: dict[str, Any],
) -> None:
    row["non_operating_disable_secondary_transmission"] = bool(
        ablation_witness["non_operating_disable_secondary_transmission"],
    )
    row["non_operating_unity_disinfection_zero_refuge"] = bool(
        ablation_witness["non_operating_unity_disinfection_zero_refuge"],
    )
    row["non_operating_zero_crew_renewal_founders"] = bool(
        ablation_witness["non_operating_zero_crew_renewal_founders"],
    )
    row["any_non_operating_ablation"] = bool(ablation_witness["any_non_operating_ablation"])
    row["operating_gate_eligible"] = bool(ablation_witness["operating_gate_eligible"])
    row["diagnostic_ablations"] = {
        flag: bool(ablation_witness[flag]) for flag in _design.NON_OPERATING_ABLATION_FLAGS
    }

    by_comp = dict(sf_tel.get("by_surface_compartment") or {})
    by_comp_dw = dict(sf_tel.get("by_surface_compartment_dose_weighted") or {})
    fomite_total = int(sf_tel.get("total_fomite_flush_events", 0))
    row["fomite_surface_routine_cleanable_events"] = _bucket_int(by_comp, "routine_cleanable")
    row["fomite_surface_outbreak_extra_events"] = _bucket_int(by_comp, "outbreak_extra")
    row["fomite_surface_uncleaned_refuge_events"] = _bucket_int(by_comp, "uncleaned_refuge")
    row["fomite_surface_emesis_patch_events"] = _bucket_int(by_comp, "emesis_patch")
    row["fomite_surface_uncleaned_refuge_dose_weighted"] = _bucket_float(
        by_comp_dw, "uncleaned_refuge",
    )
    row["fomite_surface_routine_cleanable_dose_weighted"] = _bucket_float(
        by_comp_dw, "routine_cleanable",
    )
    row["fomite_surface_outbreak_extra_dose_weighted"] = _bucket_float(
        by_comp_dw, "outbreak_extra",
    )
    row["fomite_surface_emesis_patch_dose_weighted"] = _bucket_float(
        by_comp_dw, "emesis_patch",
    )
    row["fomite_surface_refuge_share_dominant"] = _safe_ratio(
        row["fomite_surface_uncleaned_refuge_events"], float(fomite_total),
    )
    row["fomite_surface_refuge_share_dose_weighted"] = _safe_ratio(
        row["fomite_surface_uncleaned_refuge_dose_weighted"], float(fomite_total),
    )

    by_rp = dict(sf_tel.get("by_role_pair") or {})
    row["secondary_pax_to_pax_events"] = _bucket_int(by_rp, "passenger->passenger")
    row["secondary_pax_to_crew_events"] = _bucket_int(by_rp, "passenger->crew")
    row["secondary_crew_to_pax_events"] = _bucket_int(by_rp, "crew->passenger")
    row["secondary_crew_to_crew_events"] = _bucket_int(by_rp, "crew->crew")
    row["secondary_unattributed_to_pax_events"] = _bucket_int(by_rp, "unattributed->passenger")
    row["secondary_unattributed_to_crew_events"] = _bucket_int(by_rp, "unattributed->crew")

    by_zg = dict(occ_tel.get("by_zone_group") or {})
    for zg in _CANONICAL_ZONE_GROUPS:
        entry = dict(by_zg.get(zg) or {})
        row[f"pax_{zg}_person_hours"] = float(entry.get("passenger", 0.0))
        row[f"crew_{zg}_person_hours"] = float(entry.get("crew", 0.0))


def _populate_flat_row(
    row: dict[str, Any],
    cell: dict[str, Any],
    payload: dict[str, Any],
    a3_telemetry: dict[str, Any],
    dual_a3: dict[str, Any],
    food3: dict[str, Any],
    parity: dict[str, Any],
    sf_tel: dict[str, Any],
    occ_tel: dict[str, Any],
    ablation_witness: dict[str, Any],
) -> None:
    row["run_id"] = _design.run_id_for_cell(cell)
    row["leg"] = str(cell["leg"])
    row["pair_id"] = str(cell["pair_id"])
    row["treatment_id"] = str(cell["treatment_id"])
    row["arm_group"] = str(cell["arm"]["group"])
    row["food_receipt_conditioned"] = bool(cell["food_receipt_conditioned"])
    row["boarding_enabled"] = bool(cell["boarding_enabled"])
    row["stratum"] = str(cell["stratum"])
    row["gi_specificity"] = float(cell["arm"].get("gi_specificity", 1.0))
    row["cumulative_gi_noise_misclassifications"] = int(
        payload["summary"].get("cumulative_gi_noise_misclassifications", 0),
    )
    row["flush_aerosol_fraction"] = float(cell["arm"]["flush_aerosol_fraction"])
    row["sanitary_exit_hand_wash"] = bool(cell["arm"]["sanitary_exit_hand_wash"])
    row["day5_cabinmate_or_scored"] = False
    row.update(a3_telemetry)
    row["a3_1_pre_censoring_age_reportable"] = dual_a3["a3_1_pre_censoring_age_reportable"]
    row["a3_1_uncensored_all_symptomatic"] = dual_a3["a3_1_uncensored_all_symptomatic"]
    row["a3_2_onboard_right_censored"] = dual_a3["a3_2_onboard_right_censored"]
    row["a3_2_onboard_age_reportable"] = dual_a3["a3_2_onboard_age_reportable"]
    row["food3_lots_minted"] = food3["lots_minted"]
    row["food3_servings_served"] = food3["servings_served"]
    row["food3_primary_food_onsets"] = food3["primary_food_onsets"]
    row["food3_day0_2_food_onsets"] = food3["day0_2_food_onsets"]
    row["food3_day0_2_food_share"] = food3["day0_2_food_share"]
    row["food3_secondary_nonfood_onsets"] = food3["secondary_nonfood_onsets"]
    row["food3_secondary_per_primary_ratio"] = food3["secondary_per_primary_ratio"]
    row["day3_6_fomite_flush_events"] = food3["secondary_fomite_cascade"]["day3_6_fomite_flush_events"]
    row["food_handler_infections"] = int(food3.get("handler_food_infections", 0))
    row["route_parity_ok"] = bool(parity["parity_ok"])
    row["route_parity_dropped_events"] = int(parity["dropped_events"])
    _populate_mechanistic_row_fields(row, sf_tel, occ_tel, ablation_witness)


def _line_list_workspace(out_dir: Path) -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
    out_resolved = out_dir.resolve()
    repo_resolved = REPO_ROOT.resolve()
    if out_resolved == repo_resolved or repo_resolved in out_resolved.parents:
        return out_resolved, None
    cleanup_dir = tempfile.TemporaryDirectory(dir=repo_resolved, prefix=".r1prec11v3_abl_ll_")
    return Path(cleanup_dir.name), cleanup_dir


def run_cell(
    index: int,
    out_dir: Path,
    epochs_override: int | None = None,
    evidence_artifact: Path | None = None,
) -> tuple[Path, Path]:
    cell = _design.cell_for_index(index)
    run_id = _design.run_id_for_cell(cell)
    json_path = Path(resolve_child_path(str(out_dir), f"r1prec11v3_ablation_cell_{index:03d}.json"))
    line_list_dir, cleanup_dir = _line_list_workspace(out_dir)
    try:
        line_list_path = Path(
            resolve_child_path(str(line_list_dir), f"r1prec11v3_ablation_cell_{index:03d}.line_list.json"),
        )
        spec = build_spec(cell, line_list_path, epochs_override)
        watch = _C5.StoplightWatch()
        started = time.perf_counter()
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            prevalent_ids = _validate_initial_state(sim, cell)
            witness = _resolved_witness(sim, cell)
            _C5._validate_witness(witness)
            sim.epoch_observer = watch.observe
            result = sim.run()
        wall_clock_s = time.perf_counter() - started
        line_list = json.loads(line_list_path.read_text(encoding="utf-8"))
        line_list_path.unlink(missing_ok=True)
    finally:
        if cleanup_dir is not None:
            cleanup_dir.cleanup()

    payload: dict[str, Any] = {}
    _attach_voyage_blocks(
        payload, spec, result, int(cell["hull"]["passengers"]) + int(cell["hull"]["crew"]),
    )
    row, context = _C5.build_flat_row(
        cell, spec, result, payload, sim, line_list, prevalent_ids, watch, wall_clock_s,
    )
    a3_telemetry = _C10._extract_a3_expedite_telemetry(sim)
    dual_a3 = compute_dual_a3_estimands(line_list, voyage_days=float(context["voyage_days_exact"]))
    sf_tel = dict(getattr(sim.tx_core, "secondary_fomite_cascade_telemetry", {}) or {})
    occ_tel = dict(getattr(sim.tx_core, "zone_occupancy_person_time_telemetry", {}) or {})
    ablation_witness = _combined_ablation_witness(sim, cell)
    food3 = compute_food3_telemetry(
        sim.tx_core.common_source_telemetry,
        sf_tel,
        line_list,
        lots_minted_by_item_line=getattr(sim.tx_core, "common_source_lots_by_item_line", None),
    )
    parity = check_route_accounting_parity(row, sim.tx_core.common_source_telemetry, sf_tel)
    _populate_flat_row(
        row, cell, payload, a3_telemetry, dual_a3, food3, parity, sf_tel, occ_tel, ablation_witness,
    )
    excl_telemetry, mlc_telemetry = _C7.enrich_operational_telemetry(
        row, sim, float(context["voyage_days_exact"]),
    )
    adv127_errs = _stage_gate.validate_adv127_row_fields(row)
    if adv127_errs:
        raise RuntimeError("ADV-127 telemetry incomplete: " + "; ".join(adv127_errs))
    occupancy_witness = realized_cabin_occupancy_witness(sim)

    exec_prov = execution_provenance()
    exec_prov["engine_git_sha"] = _base.engine_git_sha()
    init_manifest = dict(getattr(sim.engine, "initiation_manifest", {}) or {})
    boarding_witness = _extract_boarding_count_witness(sim)
    artifact = {
        "schema": _design.CELL_SCHEMA,
        "scientific_payload_contract": _design.SCIENTIFIC_PAYLOAD_CONTRACT,
        "matrix_index": int(index),
        "engine_git_sha": exec_prov["engine_git_sha"],
        "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "execution_provenance": exec_prov,
        "cell": {
            "leg": str(cell["leg"]),
            "pair_id": str(cell["pair_id"]),
            "treatment_id": str(cell["treatment_id"]),
            "cohort_type": str(cell["cohort_type"]),
            "food_receipt_conditioned": bool(cell["food_receipt_conditioned"]),
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
            "arm_group": cell["arm"]["group"],
            "hull_label": cell["hull"]["hull_label"],
            "stratum": str(cell["stratum"]),
            "operating_gate_eligible": bool(cell["operating_gate_eligible"]),
        },
        "config_witness": witness,
        "row": row,
        "reconciliation": _C5._reconciliation(
            line_list,
            payload["summary"],
            {
                role: int(payload["summary"].get(f"preboarding_declared_cases_{role}", 0))
                for role in ("passenger", "crew")
            },
        ),
        "diagnostics": {
            "diagnostic_ablation_witness": ablation_witness,
            "dual_a3_estimands": dual_a3,
            "food3_telemetry": food3,
            "route_accounting_parity": parity,
            "initiation_manifest": init_manifest,
            "boarding_count_stream_witness": boarding_witness,
            "common_source_telemetry": sim.tx_core.common_source_telemetry,
            "common_source_receipt_planner_witness": dict(
                getattr(sim.tx_core, "common_source_receipt_planner_witness", {}) or {},
            ),
            "secondary_fomite_cascade_telemetry": sf_tel,
            "zone_occupancy_person_time_telemetry": occ_tel,
            "crew_duty_exclusion_telemetry": excl_telemetry,
            "steward_mlc_load_telemetry": mlc_telemetry,
            "cabin_occupancy_witness": occupancy_witness,
            "emesis_aerosol_policy": {
                "contract": _design.EMESIS_AEROSOL_CONTRACT,
                "is_pass_fail_gate": False,
                "hvac_airborne_multiplier": _design.EXPECTED_HVAC_AIRBORNE_MULTIPLIER,
                "emesis_aerosol_multiplier": _design.EXPECTED_EMESIS_AEROSOL_MULTIPLIER,
            },
            "caregiver_telemetry": sim.tx_core.caregiver_telemetry,
            "a3_expedite_telemetry": a3_telemetry,
            "sanitary_telemetry": dict(getattr(sim.tx_core, "sanitary_telemetry", {}) or {}),
            "sukhrie_summary": sim.tx_core.sukhrie_transmission_summary(
                _design.PATHOGEN_ID, sim.engine.agents,
            ),
            "vsp_731_audit": {
                "audit_epochs": int(watch.sanitary_audit_epochs),
                "violations": int(watch.vsp_731_violations),
                "sample_events": list(watch.vsp_731_violation_events),
            },
        },
    }
    json_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    zip_members = _C5._evidence_zip_members(spec, payload, line_list, context)
    zip_members["diagnostic_ablation_witness.json"] = json.dumps(ablation_witness, indent=2)
    zip_members["zone_occupancy_person_time_telemetry.json"] = json.dumps(occ_tel, indent=2)
    zip_members["receipt_planner_witness.json"] = json.dumps(
        dict(getattr(sim.tx_core, "common_source_receipt_planner_witness", {}) or {}),
        indent=2,
    )
    zip_members["boarding_count_stream_witness.json"] = json.dumps(boarding_witness or {}, indent=2)
    zip_members["cabin_occupancy_witness.json"] = json.dumps(occupancy_witness, indent=2)
    zip_path = write_run_zip(out_dir, "r1prec11v3_abl", run_id, payload, zip_members)
    if evidence_artifact is not None:
        evidence_artifact.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(zip_path, evidence_artifact)
        zip_path = evidence_artifact
    return json_path, zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run one Norovirus Stage 2a mechanistic ablation cell.",
    )
    parser.add_argument("--matrix-index", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--epochs-override",
        "--epochs",
        dest="epochs_override",
        type=int,
        default=None,
        help="Optional epoch cap for Launch Gate preflight and smoke dry-runs.",
    )
    parser.add_argument("--evidence-artifact", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if argv is None:
        _C5.pin_hash_seed()
    out_dir = Path(
        prepare_output_directory(
            str(args.out),
            allowed_roots=(str(REPO_ROOT), tempfile.gettempdir()),
        ),
    )
    json_path, zip_path = run_cell(
        args.matrix_index,
        out_dir,
        epochs_override=args.epochs_override,
        evidence_artifact=args.evidence_artifact,
    )
    print(f"index {args.matrix_index} -> {json_path} {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
