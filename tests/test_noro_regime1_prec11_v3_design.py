"""Tests for Norovirus Pre-C11 nondegeneracy/v3 two-stage campaign specification."""

from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_prec11_v3_v1"
V1_SEED_BANK = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v1" / "seed_bank.json"
V2_SEED_BANK = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v2" / "seed_bank.json"


def _load_module(path: Path, name: str) -> Any:
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module


def _load_campaign_modules() -> tuple[Any, Any, Any, Any, Any]:
    design = _load_module(CAMPAIGN_DIR / "design.py", "noro_regime1_prec11_v3_v1_design")
    stage_gate = _load_module(CAMPAIGN_DIR / "stage_gate.py", "noro_regime1_prec11_v3_v1_stage_gate")
    validate = _load_module(CAMPAIGN_DIR / "validate.py", "test_prec11_v3_validate")
    reduce_mod = _load_module(CAMPAIGN_DIR / "reduce.py", "noro_regime1_prec11_v3_v1_reduce")
    entry = _load_module(CAMPAIGN_DIR / "entry.py", "test_prec11_v3_entry")
    return design, stage_gate, validate, reduce_mod, entry


def _load_launcher_module() -> Any:
    from importlib.machinery import SourceFileLoader

    name = "test_prec11_v3_scripts_campaign"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    loader = SourceFileLoader(name, str(REPO_ROOT / "scripts" / "campaign"))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    loader.exec_module(module)
    return module


def _adv127_defaults() -> dict[str, Any]:
    return {
        "n_hotel_stewards": 25,
        "n_crew_bridge": 5,
        "crew_duty_exclusion_enabled": True,
        "crew_duty_exclusion_excluded_hosts": 1,
        "crew_duty_exclusion_food_hosts": 1,
        "crew_duty_exclusion_nonfood_hosts": 0,
        "crew_duty_exclusion_refused_events": 1,
        "crew_duty_exclusion_released_events": 1,
        "crew_duty_exclusion_off_duty_at_end": 0,
        "steward_deliveries_per_steward_day": 0.4,
        "steward_cleanups_per_steward_day": 0.2,
        "steward_mlc_load_hours_per_steward_day": 0.5,
        "steward_mlc_14h_utilization": 0.035,
        "steward_mlc_14h_exceeded": False,
    }


def _build_host_witness(
    *,
    design: Any,
    hull_label: str,
    seed: int,
    is_null: bool,
    is_food: bool,
    state_cleared_only: bool,
    salt: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], str, dict[str, Any]]:
    hull_info = next(h for h in design.HULLS if h["hull_label"] == hull_label)
    n_pax = int(hull_info["passengers"])
    n_crew = int(hull_info["crew"])

    if is_food:
        return {}, [], hashlib.sha256(b"[]").hexdigest(), {}

    expected_counts = design.BOARDING_EXPECTED_DETAIL.get((hull_label, seed))
    if expected_counts is not None:
        sym_pax = int(expected_counts["sym_pax"])
        asym_pax = int(expected_counts["asym_pax"])
        sym_crew = int(expected_counts["sym_crew"])
        asym_crew = int(expected_counts["asym_crew"])
        count_witness = {
            "rng_stream_key": "0xb0ad",
            "rng_count_subkey": "0xc001",
            "day": 0,
            "n_pax": n_pax,
            "n_crew": n_crew,
            "sym_pax": sym_pax,
            "asym_pax": asym_pax,
            "sym_crew": sym_crew,
            "asym_crew": asym_crew,
            "sym_total": sym_pax + sym_crew,
            "asym_total": asym_pax + asym_crew,
            "total_boarded_drawn": sym_pax + asym_pax + sym_crew + asym_crew,
        }
    else:
        total = 0 if is_null else 1
        count_witness = {
            "rng_stream_key": "0xb0ad",
            "rng_count_subkey": "0xc001",
            "day": 0,
            "n_pax": n_pax,
            "n_crew": n_crew,
            "sym_pax": 0,
            "asym_pax": total,
            "sym_crew": 0,
            "asym_crew": 0,
            "sym_total": 0,
            "asym_total": total,
            "total_boarded_drawn": total,
        }

    total_drawn = int(count_witness["total_boarded_drawn"])
    host_witness: list[dict[str, Any]] = []
    for k in range(total_drawn):
        host_witness.append(
            {
                "stream": "prevalent",
                "role": "passenger",
                "agent_id": 100 + salt * 10 + k,
                "agent_class": "passenger_general",
                "home_zone": "PC_D4_P_A",
                "secretor_negative": False,
                "drawn_state": "never_symptomatic",
                "outcome_state": "cleared" if state_cleared_only else "never_symptomatic",
                "admitted_infectious": not state_cleared_only,
                "incubation_days": 1.2,
                "shedding_duration_days": 15.0,
                "detectable_duration_days": 28.0,
                "infection_age_days": (18.0 if state_cleared_only else 3.0) + 0.001 * (salt * 10 + k),
                "cleared_detectable_tail": state_cleared_only,
            },
        )
    canonical = json.dumps(host_witness, sort_keys=True, separators=(",", ":"))
    host_sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    admitted = sum(1 for h in host_witness if h["admitted_infectious"])
    cleared = sum(1 for h in host_witness if h["cleared_detectable_tail"])
    reconciliation = {
        "age_draw": "stationary_detectable",
        "detectable_duration_days": 28.0,
        "shedding_duration_days": 15.0,
        "post_shedding_detectable_tail_days": 13.0,
        "drawn_total": total_drawn,
        "admitted_infectious_total": admitted,
        "cleared_post_shedding_total": cleared,
        "screened_out_total": 0,
    }
    return count_witness, host_witness, host_sha, reconciliation


def _make_synthetic_cell_payload(
    design: Any,
    idx: int,
    cell: dict[str, Any],
    *,
    pax_ar: float = 0.04,
    crew_ar: float = 0.015,
    total_infections: int = 20,
    food_infections: int = 0,
    fomite_infections: int = 18,
    emesis_infections: int = 0,
    state_cleared_only: bool = False,
    host_seed_salt: int | None = None,
    day0_2_food_share: float = 0.85,
) -> dict[str, Any]:
    hull = cell["hull"]
    arm = cell["arm"]
    hull_label = str(hull["hull_label"])
    n_pax = int(hull["passengers"])
    n_crew = int(hull["crew"])
    epochs = int(hull["epochs"])
    seed = int(cell["seed"])
    cohort = str(cell["cohort_type"])
    stratum = str(cell.get("stratum") or "")
    is_null = cohort in ("food_only_receipt_null", "renewal_boarding_null")
    is_food = cohort in ("food_only_receipt_conditioned", "food_only_receipt_null")

    if is_null or state_cleared_only:
        pax_ar = 0.0
        crew_ar = 0.0
        total_infections = 0
        food_infections = 0
        fomite_infections = 0
        emesis_infections = 0

    droplet_infections = max(0, total_infections - food_infections - fomite_infections - emesis_infections)
    a5_raw = (pax_ar / crew_ar) if crew_ar > 0 else (math.inf if pax_ar > 0 else None)
    strict_posted = pax_ar >= 0.03
    vsp_any = pax_ar >= 0.03 or crew_ar >= 0.03
    a5_posted = a5_raw if strict_posted else None

    salt = idx if host_seed_salt is None else host_seed_salt
    count_witness, host_witness, host_sha, cleared_rec = _build_host_witness(
        design=design,
        hull_label=hull_label,
        seed=seed,
        is_null=is_null,
        is_food=is_food,
        state_cleared_only=state_cleared_only,
        salt=salt,
    )

    rep_pax = int(round(pax_ar * n_pax))
    rep_crew = int(round(crew_ar * n_crew))
    food_day0_2 = int(round(food_infections * day0_2_food_share)) if food_infections > 0 else 0

    row: dict[str, Any] = {
        "run_id": design.run_id_for_cell(cell),
        "arm_id": str(arm["arm_id"]),
        "arm_group": str(arm["group"]),
        "cohort_type": cohort,
        "hull_label": hull_label,
        "platform_id": str(hull["platform_id"]),
        "provenance_badge": str(hull["provenance_badge"]),
        "pathogen": "norovirus",
        "pathogen_id": "norwalk_gi",
        "seed": seed,
        "num_epochs": epochs,
        "stratum": stratum,
        "food_receipt_conditioned": bool(cell["food_receipt_conditioned"]),
        "boarding_enabled": bool(cell["boarding_enabled"]),
        "gi_specificity": 1.0,
        "sanitary_exit_hand_wash": True,
        "flush_aerosol_fraction": 0.0,
        "prevalence_scale": float(cell["prevalence_scale"]),
        "n_pax": n_pax,
        "n_crew": n_crew,
        "ever_infected": total_infections,
        "ever_infected_pax": total_infections,
        "ever_infected_crew": 0,
        "ever_ill": total_infections,
        "ever_ill_pax": total_infections,
        "ever_ill_crew": 0,
        "reported_total": rep_pax + rep_crew,
        "reported_pax": rep_pax,
        "reported_crew": rep_crew,
        "pax_reported_ar": pax_ar,
        "crew_reported_ar": crew_ar,
        "vsp_posted": vsp_any,
        "outbreak_occurred": vsp_any,
        "a5_raw": a5_raw,
        "a5_posted": a5_posted,
        "recon_ok": True,
        "day5_cabinmate_or_scored": False,
        "route_count_direct_contact": 0,
        "route_count_caregiver": 0,
        "route_count_fomite": fomite_infections,
        "route_count_food": food_infections,
        "route_count_aerosol": 0,
        "route_count_droplet": droplet_infections,
        "route_count_hvac_airborne": 0,
        "route_count_emesis_aerosol": emesis_infections,
        "route_count_flush_aerosol": 0,
        "route_count_environmental_source": 0,
        "route_count_other": 0,
        "food3_lots_minted": 1 if cohort == "food_only_receipt_conditioned" else 0,
        "food3_servings_served": food_infections * 5 if food_infections > 0 else 0,
        "food3_primary_food_onsets": food_infections,
        "food3_day0_2_food_onsets": food_day0_2,
        "food3_day0_2_food_share": day0_2_food_share if food_infections > 0 else None,
        "food3_secondary_nonfood_onsets": fomite_infections + droplet_infections,
        "food3_secondary_per_primary_ratio": (
            (fomite_infections + droplet_infections) / food_infections if food_infections > 0 else None
        ),
        "cumulative_gi_noise_misclassifications": 0,
        "a3_runtime": 0.5 if total_infections > 0 else None,
        "a3_1_pre_censoring_age_reportable": 0.5 if total_infections > 0 else None,
        "a3_1_uncensored_all_symptomatic": 0.5 if total_infections > 0 else None,
        "a3_2_onboard_right_censored": 0.5 if total_infections > 0 else None,
        "a3_2_onboard_age_reportable": 0.5 if total_infections > 0 else None,
        "age_eligible_count": 0,
        "age_ineligible_reported_count": 0,
        "caregiver_expedited_reports": 0,
        "day3_6_fomite_flush_events": 0,
        "food_handler_infections": 0,
        "vsp_731_violations": 0,
        "route_parity_ok": True,
        "route_parity_dropped_events": 0,
        "wall_clock_s": 1.0,
        **_adv127_defaults(),
    }

    expected_cfg = {
        "sanitary_visit_mode": "dwell_weighted",
        "emesis_detectable_min_episodes": 3,
        "dining_rotation_probability": 0.3,
        "prevalence_scale": float(cell["prevalence_scale"]),
        "flush_aerosol_fraction": 0.0,
        "flush_aerosol_exhaust_overboard": True,
        "sanitary_exit_hand_wash": True,
        "flush_cabin_wet_unit_exhaust": False,
        "gi_specificity": 1.0,
        "boarding_enabled": bool(cell["boarding_enabled"]),
        "common_source_mode": str(cell["common_source_mode"]),
        "hvac_airborne_multiplier": 0.2,
        "emesis_aerosol_multiplier": 0.2,
        "cabin_occupancy_profile": "dp_mean_matched_rank_stratified_v1",
        "variable_occupancy_declared": True,
    }

    diagnostics: dict[str, Any] = {
        "route_accounting_parity": {
            "parity_ok": True,
            "dropped_events": 0,
            "total_infections": total_infections,
            "route_sum": total_infections,
        },
        "common_source_telemetry": {
            "infections": food_infections,
            "handler_food_infections": 0,
        },
        "secondary_fomite_cascade_telemetry": {
            "by_pathway_family": {
                "fomite": {"total": fomite_infections},
                "droplet": {"total": droplet_infections},
                "emesis_aerosol": {"total": emesis_infections},
            },
            "total_secondary_events": fomite_infections + droplet_infections + emesis_infections,
            "hub_counts": {"buffet": fomite_infections},
        },
        "food3_telemetry": {
            "lots_minted": 1 if cohort == "food_only_receipt_conditioned" else 0,
            "objects_provisioned_lot": 1 if cohort == "food_only_receipt_conditioned" else 0,
            "lots_minted_by_item_line": (
                {line: 1 for line in sorted(design.FOOD_RECEIPT_EXPECTED_ITEM_LINES.get(seed, [stratum]))}
                if cohort == "food_only_receipt_conditioned" else {}
            ),
        },
        "vsp_731_audit": {
            "audit_epochs": epochs,
            "violations": 0,
        },
        "cabin_occupancy_witness": {
            "variable_occupancy_declared": True,
            "solo_minor_cabins_total": 0,
            "all_minor_cabins_total": 0,
        },
        "emesis_aerosol_policy": {
            "contract": "telemetry_only_per_adv149",
            "is_pass_fail_gate": False,
            "hvac_airborne_multiplier": 0.2,
            "emesis_aerosol_multiplier": 0.2,
        },
    }

    if is_food:
        is_pos = cohort == "food_only_receipt_conditioned"
        food_draw_sha = hashlib.sha256(f"food:{seed}:{stratum}".encode("utf-8")).hexdigest()
        diagnostics["common_source_receipt_planner_witness"] = {
            "norwalk_gi": {
                "witness_schema": "crusher/receipt-planner-witness/v1",
                "planner_executed": True,
                "pathogen_id": "norwalk_gi",
                "rng_stream_key": "0xf00d",
                "source_id": "generic_cruise_port",
                "lot_layer_mode": "single_line_receipt",
                "preparation_survival_mode": "raw_rte_only",
                "prevalence_scale": float(cell["prevalence_scale"]),
                "n_receipts": 7,
                "n_positive_receipts": 1 if is_pos else 0,
                "n_negative_receipts": 6 if is_pos else 7,
                "n_contaminated_receipts": 1 if is_pos else 0,
                "n_rna_positive_noninfectious_receipts": 0,
                "positive_item_lines": sorted(design.FOOD_RECEIPT_EXPECTED_ITEM_LINES.get(seed, [stratum])) if is_pos else [],
                "first_canonical_positive_item_line": stratum if is_pos else None,
                "receipt_rows_sha256": food_draw_sha,
                "positive_receipt_rows_sha256": food_draw_sha,
                "negative_receipt_rows_sha256": food_draw_sha,
                "planner_draws_sha256": food_draw_sha,
                "n_lots_realized": 1 if is_pos else 0,
            },
        }
        diagnostics["initiation_manifest"] = {"boarding": {}}
    else:
        diagnostics["boarding_count_stream_witness"] = count_witness
        diagnostics["initiation_manifest"] = {
            "boarding": {
                "norwalk_gi": {
                    "count_stream_witness": count_witness,
                    "host_draw_witness": host_witness,
                    "host_draws_sha256": host_sha,
                    "cleared_reconciliation": cleared_rec,
                },
            },
        }

    return {
        "schema": "crusher/noro-regime1-prec11-v3-v1-cell/v1",
        "scientific_payload_contract": "crusher/scientific-realization-nondegeneracy/v3",
        "matrix_index": idx,
        "python_hash_seed": "0",
        "engine_git_sha": "b" * 40,
        "cell": {
            "cohort_type": cohort,
            "food_receipt_conditioned": bool(cell["food_receipt_conditioned"]),
            "seed": seed,
            "arm_id": str(arm["arm_id"]),
            "arm_group": str(arm["group"]),
            "hull_label": hull_label,
        },
        "config_witness": {**expected_cfg, "expected": expected_cfg},
        "execution_provenance": {
            "instance_type_source": "synthetic_unit_test",
            "matrix_index": idx,
            "seed": seed,
            "hull_label": hull_label,
            "cohort_type": cohort,
            "run_id": design.run_id_for_cell(cell),
            "host_draws_sha256": host_sha,
        },
        "reconciliation": {"reconciled": True},
        "row": row,
        "diagnostics": diagnostics,
    }


def test_execution_pin_contract_and_terminal_lifecycle() -> None:
    design, _, _, _, _ = _load_campaign_modules()
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    manifest = json.loads((CAMPAIGN_DIR / "manifest.json").read_text(encoding="utf-8"))
    seed_bank = json.loads((CAMPAIGN_DIR / "seed_bank.json").read_text(encoding="utf-8"))

    assert spec["name"] == "noro_regime1_prec11_v3_v1"
    assert spec["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v3"
    assert manifest["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v3"
    assert spec["s3_prefix"] == "campaign/noro_regime1_prec11_v3_v1_reexec_20270101/"
    assert spec["image_digest"] == "sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737"
    assert spec["engine_git_sha"] == "8fbb06755382d4aac0dd5c38d918b6f8bf09a740"
    assert spec["engine_tree_sha256"] == "256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12"
    assert spec["require_image_digest"] is True
    assert spec["require_engine_tree_sha256"] is True
    assert spec["lifecycle_status"] == "executed_stage2a_canary_gate_failed_no_stage2b"

    lock = spec["execution_lock"]
    assert lock["production_fanout_authorized"] is False
    assert lock["engine_tree_sha256_pin_required"] is True
    assert lock["production_receipt_gate_path"] == "stage2a_decision_gate.go_for_stage2b"

    gov = spec["governance"]
    assert gov["aws_submission_authorized_by_this_declaration"] is False
    assert gov["production_fanout_authorized_by_this_declaration"] is False
    assert gov["hvac_airborne_multiplier_preserved"] == pytest.approx(0.2)
    assert gov["emesis_aerosol_contract"]["mode"] == "telemetry_only_per_adv149"
    assert gov["emesis_aerosol_contract"]["gating"] is False
    assert gov["emesis_aerosol_contract"]["emesis_aerosol_multiplier_preserved"] == pytest.approx(0.2)
    assert gov["variable_occupancy_wiring"]["enabled"] is True
    assert gov["variable_occupancy_wiring"]["solo_minor_cabins_ceiling"] == 0
    assert gov["adv127_telemetry_contract"]["required_coverage_fraction"] == pytest.approx(1.0)
    assert tuple(gov["adv127_telemetry_contract"]["required_columns"]) == design.ADV127_TELEMETRY_COLUMNS
    assert gov["seed_bank_bundle"]["bundle_sha256"] == seed_bank["bundle_sha256"]
    assert gov["seed_bank_bundle"]["food_bank_sha256"] == seed_bank["food_receipt_bank"]["manifest_sha256"]
    assert gov["holdout_protections"]["day5_cabinmate_or_scored"] is False
    assert gov["holdout_protections"]["c5_confirmatory_read_prohibited"] is True
    assert gov["holdout_protections"]["greg_mortimer_sealed"] is True
    assert gov["holdout_protections"]["production_config_untouched"] is True


def test_seed_bank_integrity_wave0_complements_and_disjointness() -> None:
    sb_v3 = json.loads((CAMPAIGN_DIR / "seed_bank.json").read_text(encoding="utf-8"))
    sb_v1 = json.loads(V1_SEED_BANK.read_text(encoding="utf-8"))
    sb_v2 = json.loads(V2_SEED_BANK.read_text(encoding="utf-8"))

    expected_complements = {
        "expedition_cruise_450": (300, 150),
        "classic_cruise_1900": (1350, 560),
        "spirit_cruise_3000": (2100, 900),
        "explorer_seas_06": (3245, 1183),
        "mega_cruise_5000": (5000, 2000),
    }
    for hull, (want_pax, want_crew) in expected_complements.items():
        probe = sb_v3["renewal_boarding_banks"][hull]["probe"]
        assert probe["n_pax"] == want_pax
        assert probe["n_crew"] == want_crew
        windows = {w["stratum"]: w for w in sb_v3["renewal_boarding_banks"][hull]["windows"]}
        assert len(windows["sym_founder_present"]["selected_seeds"]) == 80
        assert len(windows["asym_only_founder"]["selected_seeds"]) == 40

    def _collect_ranges(bundle: dict[str, Any]) -> list[tuple[int, int]]:
        ranges: list[tuple[int, int]] = []
        for w in bundle["food_receipt_bank"]["windows"]:
            ranges.append((int(w["start_seed"]), int(w["end_seed"])))
        for bank in bundle["renewal_boarding_banks"].values():
            for w in bank["windows"]:
                ranges.append((int(w["start_seed"]), int(w["end_seed"])))
        return ranges

    v3_ranges = _collect_ranges(sb_v3)
    prior_ranges = _collect_ranges(sb_v1) + _collect_ranges(sb_v2)
    for lo3, hi3 in v3_ranges:
        for lo_old, hi_old in prior_ranges:
            assert hi3 < lo_old or lo3 > hi_old

    res = subprocess.run(
        [sys.executable, str(CAMPAIGN_DIR / "generate_seed_bank.py"), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0


def test_stage2a_invariant_prefix_and_stage2b_scaling(tmp_path: Path) -> None:
    design, _, _, _, entry = _load_campaign_modules()
    default_matrix = design.build_matrix()
    assert len(default_matrix) == 268

    canary_indexes = design.stage2a_canary_indexes()
    assert len(canary_indexes) == 74

    first5_hulls = [default_matrix[i]["hull"]["hull_label"] for i in range(70, 75)]
    assert len(set(first5_hulls)) == 5

    stage2a_active = [
        default_matrix[i]
        for i in canary_indexes
        if default_matrix[i]["cohort_type"] == "renewal_boarding_primary"
    ]
    assert len(stage2a_active) == 32
    exp_count = sum(1 for c in stage2a_active if c["hull"]["hull_label"] == "expedition_cruise_450")
    assert exp_count == 20

    scaled_alloc = {
        "expedition_cruise_450": {"sym_founder_present": 80, "asym_only_founder": 40},
        "classic_cruise_1900": {"sym_founder_present": 60, "asym_only_founder": 30},
        "spirit_cruise_3000": {"sym_founder_present": 40, "asym_only_founder": 20},
        "explorer_seas_06": {"sym_founder_present": 30, "asym_only_founder": 15},
        "mega_cruise_5000": {"sym_founder_present": 30, "asym_only_founder": 15},
    }
    scaled_matrix = design.build_matrix(boarding_allocation=scaled_alloc)
    assert len(scaled_matrix) == 70 + sum(sum(v.values()) for v in scaled_alloc.values())
    for idx in canary_indexes:
        assert scaled_matrix[idx] == default_matrix[idx]

    alloc_file = tmp_path / "stage2b_alloc.json"
    alloc_file.write_text(json.dumps({"boarding_allocation": scaled_alloc}), encoding="utf-8")
    receipt_alloc_file = tmp_path / "stage2a_receipt_with_alloc.json"
    receipt_alloc_file.write_text(
        json.dumps({
            "stage2a_decision_gate": {
                "stage2b_replicate_sizing": {
                    "recommended_stage2b_boarding_allocation": scaled_alloc,
                },
            },
        }),
        encoding="utf-8",
    )
    assert design.load_boarding_allocation_json(receipt_alloc_file) == scaled_alloc
    bad_alloc = copy.deepcopy(scaled_alloc)
    bad_alloc["expedition_cruise_450"]["sym_founder_present"] = "80"
    with pytest.raises(ValueError, match="must be an integer"):
        design.validate_boarding_allocation(bad_alloc)
    block = {
        "worker": "campaigns/noro/regime1_prec11_v3_v1/cell.py",
        "stage2b_allocation_file": str(alloc_file),
    }
    high_idx = len(scaled_matrix) - 1
    cmd, artifact, extras = entry.build_argv(None, block, high_idx, tmp_path)
    assert "--allocation-payload-b64" in cmd
    assert "--allocation-json" not in cmd
    encoded = cmd[cmd.index("--allocation-payload-b64") + 1]
    decoded = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")))
    assert decoded == {"boarding_allocation": scaled_alloc}
    assert artifact.name == f"r1prec11v3_cell_{high_idx:03d}.json"
    assert len(extras) == 1


def test_nondegeneracy_v3_separates_sparse_cleared_and_fails_duplicate_replay() -> None:
    design, _, validate, _, _ = _load_campaign_modules()
    stage2a_exp_indexes = [
        idx
        for idx in design.stage2a_canary_indexes()
        if design.MATRIX[idx]["cohort_type"] == "renewal_boarding_primary"
        and design.MATRIX[idx]["hull"]["hull_label"] == "expedition_cruise_450"
    ]
    assert len(stage2a_exp_indexes) == 20

    sparse_cells = {
        idx: _make_synthetic_cell_payload(
            design,
            idx,
            design.MATRIX[idx],
            state_cleared_only=True,
            host_seed_salt=idx,
        )
        for idx in stage2a_exp_indexes
    }
    res_ok = validate.validate_cells(
        sparse_cells,
        len(stage2a_exp_indexes),
        expected_indexes=tuple(stage2a_exp_indexes),
    )
    assert res_ok["valid"] is True
    assert res_ok["canary_nondegenerate"] is True
    assert res_ok["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v3"
    assert res_ok["errors"] == []

    # Fault injection 1a: Identical replayed host-draw realization across two same-count slots -> MUST FAIL CLOSED
    by_drawn: dict[int, list[int]] = {}
    for idx in stage2a_exp_indexes:
        drawn_n = int(sparse_cells[idx]["diagnostics"]["boarding_count_stream_witness"]["total_boarded_drawn"])
        by_drawn.setdefault(drawn_n, []).append(idx)
    pair = next(idxs[:2] for idxs in by_drawn.values() if len(idxs) >= 2)
    i0, i1 = pair[0], pair[1]
    dup_cells = copy.deepcopy(sparse_cells)
    b0 = dup_cells[i0]["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
    b1 = dup_cells[i1]["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
    b1["host_draw_witness"] = copy.deepcopy(b0["host_draw_witness"])
    b1["host_draws_sha256"] = b0["host_draws_sha256"]
    b1["cleared_reconciliation"] = copy.deepcopy(b0["cleared_reconciliation"])
    dup_cells[i1]["execution_provenance"]["host_draws_sha256"] = b0["host_draws_sha256"]
    res_dup = validate.validate_cells(
        dup_cells,
        len(stage2a_exp_indexes),
        expected_indexes=tuple(stage2a_exp_indexes),
    )
    assert res_dup["valid"] is False
    assert res_dup["canary_nondegenerate"] is False
    assert any("duplicate" in err.lower() for err in res_dup["errors"])

    # Fault injection 1b: Unknown scientific_payload_contract -> MUST FAIL CLOSED
    with pytest.raises(RuntimeError):
        validate._base.resolve_scientific_payload_canonicalizer(
            "crusher/scientific-realization-nondegeneracy/v999",
        )

    # Fault injection 2: Broken cleared_reconciliation conservation -> MUST FAIL CLOSED
    bad_rec = copy.deepcopy(sparse_cells)
    bad_rec[i0]["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]["cleared_reconciliation"]["cleared_post_shedding_total"] = 999
    res_rec = validate.validate_cells(
        bad_rec,
        len(stage2a_exp_indexes),
        expected_indexes=tuple(stage2a_exp_indexes),
    )
    assert res_rec["valid"] is False

    # Fault injection 3: Missing ADV-127 telemetry column -> MUST FAIL CLOSED
    bad_adv = copy.deepcopy(sparse_cells)
    del bad_adv[i0]["row"]["steward_mlc_14h_utilization"]
    res_adv = validate.validate_cells(
        bad_adv,
        len(stage2a_exp_indexes),
        expected_indexes=tuple(stage2a_exp_indexes),
    )
    assert res_adv["valid"] is False

    # Fault injection 4: Solo minor cabin violation -> MUST FAIL CLOSED
    bad_occ = copy.deepcopy(sparse_cells)
    bad_occ[i0]["diagnostics"]["cabin_occupancy_witness"]["solo_minor_cabins_total"] = 1
    res_occ = validate.validate_cells(
        bad_occ,
        len(stage2a_exp_indexes),
        expected_indexes=tuple(stage2a_exp_indexes),
    )
    assert res_occ["valid"] is False


def test_food1_option_a_pass_and_fault_injections() -> None:
    design, _, _, reduce_mod, _ = _load_campaign_modules()
    food_pos_idxs = list(range(30))
    food_null_idxs = list(range(50, 60))

    def _build_food_rows(
        *,
        cond_posted_count: int = 2,
        crew_only_count: int = 0,
        day0_2_share: float = 0.85,
        parity_ok: bool = True,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rows: list[dict[str, Any]] = []
        parities: list[dict[str, Any]] = []
        for k, idx in enumerate(food_pos_idxs):
            if k < cond_posted_count:
                pax_ar, crew_ar = 0.045, 0.015
            elif k < cond_posted_count + crew_only_count:
                pax_ar, crew_ar = 0.01, 0.05
            else:
                pax_ar, crew_ar = 0.01, 0.005
            payload = _make_synthetic_cell_payload(
                design,
                idx,
                design.MATRIX[idx],
                pax_ar=pax_ar,
                crew_ar=crew_ar,
                total_infections=25,
                food_infections=20,
                fomite_infections=5,
                day0_2_food_share=day0_2_share,
            )
            rows.append(payload["row"])
            parities.append({"parity_ok": parity_ok, "dropped_events": 0 if parity_ok else 1})
        for idx in food_null_idxs:
            payload = _make_synthetic_cell_payload(design, idx, design.MATRIX[idx])
            rows.append(payload["row"])
            parities.append({"parity_ok": True, "dropped_events": 0})
        return rows, parities

    rows_ok, par_ok = _build_food_rows(cond_posted_count=2, day0_2_share=0.85)
    rep_ok = reduce_mod.build_food_option_a_report(
        rows_ok,
        par_ok,
        expected_positive_rows=30,
        expected_null_rows=10,
    )
    assert rep_ok["option_a_contract"]["pass"] is True
    assert rep_ok["crew_only_leaks_detected"] == 0

    rows_hi, par_hi = _build_food_rows(cond_posted_count=20, day0_2_share=0.85)
    rep_hi = reduce_mod.build_food_option_a_report(
        rows_hi,
        par_hi,
        expected_positive_rows=30,
        expected_null_rows=10,
    )
    assert rep_hi["option_a_contract"]["pass"] is False

    rows_lo, par_lo = _build_food_rows(cond_posted_count=1, day0_2_share=0.40)
    rep_lo = reduce_mod.build_food_option_a_report(
        rows_lo,
        par_lo,
        expected_positive_rows=30,
        expected_null_rows=10,
    )
    assert rep_lo["option_a_contract"]["pass"] is False

    rows_crew, par_crew = _build_food_rows(cond_posted_count=0, crew_only_count=10, day0_2_share=0.85)
    rep_crew = reduce_mod.build_food_option_a_report(
        rows_crew,
        par_crew,
        expected_positive_rows=30,
        expected_null_rows=10,
    )
    assert rep_crew["option_a_contract"]["conditional_posting_rate"] == pytest.approx(0.0)
    assert rep_crew["crew_only_posted_rows_in_food_option_a"] == 0
    assert rep_crew["crew_only_leaks_detected"] == 10
    assert rep_crew["option_a_contract"]["pass"] is False

    rows_par, par_bad = _build_food_rows(cond_posted_count=1, parity_ok=False)
    rep_par = reduce_mod.build_food_option_a_report(
        rows_par,
        par_bad,
        expected_positive_rows=30,
        expected_null_rows=10,
    )
    assert rep_par["option_a_contract"]["pass"] is False


def test_stage2a_decision_gate_launcher_enforcement_and_stage2b_criteria(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    design, stage_gate, validate, reduce_mod, _ = _load_campaign_modules()
    launcher = _load_launcher_module()
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))

    stage2a_idxs = design.stage2a_canary_indexes()
    cells_74: dict[int, dict[str, Any]] = {}
    for idx in stage2a_idxs:
        cell = design.MATRIX[idx]
        cohort = cell["cohort_type"]
        if cohort == "food_only_receipt_conditioned":
            is_posted = idx < 2
            cells_74[idx] = _make_synthetic_cell_payload(
                design,
                idx,
                cell,
                pax_ar=0.04 if is_posted else 0.01,
                crew_ar=0.015 if is_posted else 0.005,
                total_infections=25,
                food_infections=20,
                fomite_infections=5,
                emesis_infections=0,
                day0_2_food_share=0.85,
            )
        elif cohort == "renewal_boarding_primary":
            cells_74[idx] = _make_synthetic_cell_payload(
                design,
                idx,
                cell,
                pax_ar=0.045,
                crew_ar=0.015,
                total_infections=40,
                food_infections=0,
                fomite_infections=38,
                emesis_infections=0,
            )
        else:
            cells_74[idx] = _make_synthetic_cell_payload(design, idx, cell)

    val_res = validate.validate_cells(
        cells_74,
        len(stage2a_idxs),
        expected_indexes=stage2a_idxs,
    )
    assert val_res["valid"] is True
    gate = validate.compute_stage2a_gate_for_receipt(cells_74, val_res, n_bootstrap=50)
    assert gate["go_for_stage2b"] is True
    assert gate["emesis_aerosol_telemetry_only"]["is_pass_fail_gate"] is False
    assert gate["emesis_aerosol_telemetry_only"]["emesis_share_of_routed"] == pytest.approx(0.0)
    assert gate["adv127_telemetry"]["complete_100pct"] is True
    assert gate["stage2b_replicate_sizing"]["all_hulls_within_bank_capacity"] is True

    # Launcher mechanical gate enforcement via production_receipt_gate_path
    pinned_spec = copy.deepcopy(spec)
    pinned_spec["image_digest"] = "sha256:" + "a" * 64
    pinned_spec["engine_git_sha"] = "b" * 40
    pinned_spec["engine_tree_sha256"] = "c" * 64

    receipt_ok = {
        "valid": True,
        "errors": [],
        "cells_present": 74,
        "canary_cells_validated": 20,
        "canary_nondegenerate": True,
        "scientific_payload_contract": "crusher/scientific-realization-nondegeneracy/v3",
        "campaign_image_digest": pinned_spec["image_digest"],
        "campaign_engine_git_sha": pinned_spec["engine_git_sha"],
        "campaign_engine_tree_sha256": pinned_spec["engine_tree_sha256"],
        "campaign_queue": pinned_spec["queue"],
        "campaign_s3_prefix": pinned_spec["s3_prefix"],
        "stage2a_decision_gate": gate,
    }
    monkeypatch.chdir(tmp_path)
    ok_path = tmp_path / "receipt_ok.json"
    ok_path.write_text(json.dumps(receipt_ok), encoding="utf-8")
    launcher._validate_canary_receipt(
        str(ok_path),
        pinned_spec,
        pinned_spec["queue"],
        block_name="renewal_boarding_active",
        block=pinned_spec["blocks"]["renewal_boarding_active"],
    )

    receipt_blocked = copy.deepcopy(receipt_ok)
    receipt_blocked["stage2a_decision_gate"]["go_for_stage2b"] = False
    blocked_path = tmp_path / "receipt_blocked.json"
    blocked_path.write_text(json.dumps(receipt_blocked), encoding="utf-8")
    with pytest.raises(SystemExit):
        launcher._validate_canary_receipt(
            str(blocked_path),
            pinned_spec,
            pinned_spec["queue"],
            block_name="renewal_boarding_active",
            block=pinned_spec["blocks"]["renewal_boarding_active"],
        )

    # Active compute_a5_row preserves +inf on zero crew denominator
    inf_a5 = reduce_mod.compute_a5_row({"pax_reported_ar": 0.04, "crew_reported_ar": 0.0})
    assert inf_a5 is not None
    assert math.isinf(inf_a5)
    assert inf_a5 > 0

    # Stage 2b production acceptance criteria: pass + failure modes
    hulls = [h["hull_label"] for h in design.HULLS]
    rows_sample = [cells_74[i]["row"] for i in stage2a_idxs]
    diags_sample = [cells_74[i]["diagnostics"] for i in stage2a_idxs]
    good_food = {"option_a_contract": {"pass": True, "crew_only_leaks": 0}}
    good_boarding = {
        "importance_weighted_a5_posted": {
            "a5_posted": 3.1,
            "bootstrap_ci_95": [2.6, 3.6],
            "dropped_inf_bootstrap_draws": 0,
            "crew_only_posted_rows_in_renewal_a5": 0,
            "per_hull": {
                h: {"strict_posted_rows": 14, "a5_posted": 3.0 + 0.1 * i}
                for i, h in enumerate(hulls)
            },
        },
    }

    prod_ok = stage_gate.evaluate_stage2b_production_criteria(
        rows=rows_sample,
        diags=diags_sample,
        food_option_a_report=good_food,
        renewal_boarding_report=good_boarding,
        route_parity_all_exact=True,
        v3_validation_passed=True,
    )
    assert prod_ok["pass"] is True

    # Fail mode 1: hull below 10 strict pax postings
    low_hull = copy.deepcopy(good_boarding)
    low_hull["importance_weighted_a5_posted"]["per_hull"]["expedition_cruise_450"]["strict_posted_rows"] = 9
    assert stage_gate.evaluate_stage2b_production_criteria(
        rows=rows_sample,
        diags=diags_sample,
        food_option_a_report=good_food,
        renewal_boarding_report=low_hull,
        route_parity_all_exact=True,
        v3_validation_passed=True,
    )["pass"] is False

    # Fail mode 2: CI half-width exceeds 0.75
    wide_ci = copy.deepcopy(good_boarding)
    wide_ci["importance_weighted_a5_posted"]["bootstrap_ci_95"] = [2.0, 4.0]
    assert stage_gate.evaluate_stage2b_production_criteria(
        rows=rows_sample,
        diags=diags_sample,
        food_option_a_report=good_food,
        renewal_boarding_report=wide_ci,
        route_parity_all_exact=True,
        v3_validation_passed=True,
    )["pass"] is False

    # Fail mode 3: cross-hull max/min A5 exceeds 3.0x
    wide_hull = copy.deepcopy(good_boarding)
    wide_hull["importance_weighted_a5_posted"]["per_hull"]["expedition_cruise_450"]["a5_posted"] = 1.0
    wide_hull["importance_weighted_a5_posted"]["per_hull"]["mega_cruise_5000"]["a5_posted"] = 3.5
    assert stage_gate.evaluate_stage2b_production_criteria(
        rows=rows_sample,
        diags=diags_sample,
        food_option_a_report=good_food,
        renewal_boarding_report=wide_hull,
        route_parity_all_exact=True,
        v3_validation_passed=True,
    )["pass"] is False


def test_live_one_epoch_smoke_and_launch_gates(tmp_path: Path) -> None:
    from simulation_utils.launch_gate import (
        run_tier1_manifest_gate,
        run_tier2_preflight_gate,
        run_tier15_anticheat_gate,
    )

    design, _, _, _, _ = _load_campaign_modules()
    ev_path = tmp_path / "smoke_070.zip"
    res = subprocess.run(
        [
            sys.executable,
            str(CAMPAIGN_DIR / "cell.py"),
            "--matrix-index",
            "70",
            "--out",
            str(tmp_path),
            "--epochs",
            "1",
            "--evidence-artifact",
            str(ev_path),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    payload = json.loads((tmp_path / "r1prec11v3_cell_070.json").read_text(encoding="utf-8"))
    assert payload["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v3"
    assert payload["config_witness"]["hvac_airborne_multiplier"] == pytest.approx(0.2)
    assert payload["config_witness"]["emesis_aerosol_multiplier"] == pytest.approx(0.2)
    assert payload["diagnostics"]["cabin_occupancy_witness"]["variable_occupancy_declared"] is True
    assert payload["diagnostics"]["cabin_occupancy_witness"]["solo_minor_cabins_total"] == 0
    assert payload["diagnostics"]["route_accounting_parity"]["parity_ok"] is True
    assert payload["diagnostics"]["emesis_aerosol_policy"]["is_pass_fail_gate"] is False
    for col in design.ADV127_TELEMETRY_COLUMNS:
        assert col in payload["row"]
    boarding = payload["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
    assert isinstance(boarding["host_draws_sha256"], str)
    assert len(boarding["host_draws_sha256"]) == 64
    rec = boarding["cleared_reconciliation"]
    assert rec["detectable_duration_days"] == pytest.approx(28.0)
    assert rec["shedding_duration_days"] == pytest.approx(15.0)
    assert rec["drawn_total"] == (
        rec["admitted_infectious_total"]
        + rec["cleared_post_shedding_total"]
        + rec["screened_out_total"]
    )

    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    pinned_t1 = run_tier1_manifest_gate(spec, "renewal_boarding_active", campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
    assert pinned_t1.passed is True
    assert [c.name for c in pinned_t1.checks if not c.passed] == []

    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "a" * 64
    pinned["engine_git_sha"] = "b" * 40
    pinned["engine_tree_sha256"] = "c" * 64
    for block_name in pinned["blocks"]:
        t1 = run_tier1_manifest_gate(pinned, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        t15 = run_tier15_anticheat_gate(pinned, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        t2 = run_tier2_preflight_gate(pinned, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        assert t1.passed is True
        assert t15.passed is True
        assert t2.passed is True


def test_validate_cli_rejects_cell_overwrite_and_substitute_scientific_indexes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    _, _, validate, _, _ = _load_campaign_modules()
    monkeypatch.chdir(tmp_path)
    input_dir = tmp_path / "cells"
    input_dir.mkdir()

    with pytest.raises(SystemExit):
        validate.parse_args([
            "--input-dir", str(input_dir),
            "--expected-count", "2",
            "--output", str(input_dir / "r1prec11v3_cell_000.json"),
            "--campaign-queue", "q",
            "--campaign-s3-prefix", "p/",
            "--matrix-indexes", "0,1",
        ])
    assert "must not overwrite a cell artifact" in capsys.readouterr().err

    receipt_path = tmp_path / "receipt.json"
    rc = validate.main([
        "--input-dir", str(input_dir),
        "--expected-count", "2",
        "--output", str(receipt_path),
        "--campaign-queue", "q",
        "--campaign-s3-prefix", "p/",
        "--matrix-indexes", "0,1",
    ])
    assert rc == 2
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["valid"] is False
    assert any("frozen Stage 2a panel" in err for err in receipt["errors"])


def test_resized_production_cells_validate_against_their_own_matrix() -> None:
    design, _, validate, _, _ = _load_campaign_modules()
    scaled_alloc = {
        "expedition_cruise_450": {"sym_founder_present": 80, "asym_only_founder": 40},
        "classic_cruise_1900": {"sym_founder_present": 60, "asym_only_founder": 30},
        "spirit_cruise_3000": {"sym_founder_present": 40, "asym_only_founder": 20},
        "explorer_seas_06": {"sym_founder_present": 30, "asym_only_founder": 15},
        "mega_cruise_5000": {"sym_founder_present": 30, "asym_only_founder": 15},
    }
    scaled_matrix = design.build_matrix(boarding_allocation=scaled_alloc)
    idx = 200
    cell = scaled_matrix[idx]
    assert design.matrix_coordinate(cell) != design.matrix_coordinate(design.MATRIX[idx])
    payload = _make_synthetic_cell_payload(design, idx, cell, host_seed_salt=idx)

    assert validate.validate_cell_payload(idx, payload, matrix=scaled_matrix) == []
    wrong_matrix_errors = validate.validate_cell_payload(idx, payload)
    assert any("mismatch" in err for err in wrong_matrix_errors)


def test_reduction_receipt_must_cover_exact_observed_indexes() -> None:
    _, _, _, reduce_mod, _ = _load_campaign_modules()
    observed = [70, 71, 72]
    assert reduce_mod._validation_covers_observed_indexes(
        {"valid": True, "expected_indexes": [72, 70, 71]},
        observed,
    ) is True
    assert reduce_mod._validation_covers_observed_indexes(
        {"valid": True, "expected_indexes": [70, 71]},
        observed,
    ) is False
    assert reduce_mod._validation_covers_observed_indexes(
        {"valid": False, "expected_indexes": observed},
        observed,
    ) is False
    assert reduce_mod._validation_covers_observed_indexes(
        {"valid": True, "expected_indexes": ["70"]},
        observed,
    ) is False
    assert reduce_mod._validation_covers_observed_indexes({}, observed) is None


def test_production_submit_uses_receipt_allocation_and_runtime_block_args(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    design, _, _, _, _ = _load_campaign_modules()
    launcher = _load_launcher_module()
    spec = copy.deepcopy(json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8")))
    spec["lifecycle_status"] = "declared_pre_execution"
    spec["image_digest"] = "sha256:" + "a" * 64
    spec["engine_git_sha"] = "b" * 40
    spec["engine_tree_sha256"] = "c" * 64
    allocation = {
        "expedition_cruise_450": {"sym_founder_present": 80, "asym_only_founder": 40},
        "classic_cruise_1900": {"sym_founder_present": 60, "asym_only_founder": 30},
        "spirit_cruise_3000": {"sym_founder_present": 40, "asym_only_founder": 20},
        "explorer_seas_06": {"sym_founder_present": 30, "asym_only_founder": 15},
        "mega_cruise_5000": {"sym_founder_present": 30, "asym_only_founder": 15},
    }
    receipt = {
        "valid": True,
        "errors": [],
        "stage2a_decision_gate": {
            "go_for_stage2b": True,
            "stage2b_replicate_sizing": {
                "recommended_stage2b_boarding_allocation": allocation,
            },
        },
    }
    monkeypatch.chdir(tmp_path)
    receipt_path = tmp_path / "stage2a_receipt.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

    monkeypatch.setattr(launcher, "_load_spec", lambda _campaign: (CAMPAIGN_DIR, spec))
    monkeypatch.setattr(launcher, "_aws_context", lambda _args: ({}, "123456789012"))
    monkeypatch.setattr(launcher, "_register_jobdef", lambda *_args, **_kwargs: 7)
    monkeypatch.setattr(launcher, "_enforce_launch_gate", lambda *_args, **_kwargs: None)
    args = argparse.Namespace(
        analysis_spec=None,
        campaign="noro/regime1_prec11_v3_v1",
        block="renewal_boarding_active",
        bucket="example-bucket",
        account=None,
        region="us-east-1",
        queue=None,
        profile="",
        canary=False,
        canary_receipt=str(receipt_path),
        size=None,
        index=0,
        job_name="receipt-sized-production-test",
        register_only=False,
        dry_run=True,
    )

    assert launcher.cmd_submit(args) == 0
    submit_json, _ = json.JSONDecoder().raw_decode(capsys.readouterr().out)
    expected_indexes = design.block_seed_indexes(boarding_allocation=allocation)["renewal_boarding_active"]
    assert submit_json["arrayProperties"]["size"] == len(expected_indexes)
    command = submit_json["containerOverrides"]["command"]
    seeds_token = command[command.index("--seeds") + 1]
    assert [int(v) for v in seeds_token.split(",")] == expected_indexes
    assert len(expected_indexes) != len(spec["blocks"]["renewal_boarding_active"]["seeds"])
    assert min(expected_indexes) == 70

    encoded_args = command[command.index("--block-args-b64") + 1]
    block_args = json.loads(base64.urlsafe_b64decode(encoded_args.encode("ascii")))
    assert json.loads(block_args["stage2b_allocation_json"]) == allocation


def test_resized_production_reducer_reads_custom_matrix_and_rejects_default_matrix(
    tmp_path: Path,
) -> None:
    design, _, _, reduce_mod, _ = _load_campaign_modules()
    scaled_alloc = {
        "expedition_cruise_450": {"sym_founder_present": 80, "asym_only_founder": 40},
        "classic_cruise_1900": {"sym_founder_present": 60, "asym_only_founder": 30},
        "spirit_cruise_3000": {"sym_founder_present": 40, "asym_only_founder": 20},
        "explorer_seas_06": {"sym_founder_present": 30, "asym_only_founder": 15},
        "mega_cruise_5000": {"sym_founder_present": 30, "asym_only_founder": 15},
    }
    scaled_matrix = design.build_matrix(boarding_allocation=scaled_alloc)
    idx = 200
    payload = _make_synthetic_cell_payload(
        design,
        idx,
        scaled_matrix[idx],
        host_seed_salt=idx,
    )
    input_dir = tmp_path / "cells"
    input_dir.mkdir()
    (input_dir / f"r1prec11v3_cell_{idx:03d}.json").write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="coordinate mismatch"):
        reduce_mod.reduce_directory(
            input_dir,
            tmp_path / "wrong_reduce",
            boarding_allocation=None,
            allow_partial=True,
            n_bootstrap=20,
        )

    report = reduce_mod.reduce_directory(
        input_dir,
        tmp_path / "scaled_reduce",
        boarding_allocation=scaled_alloc,
        allow_partial=True,
        n_bootstrap=20,
    )
    assert report["evaluation"]["observed_cells"] == 1
    assert report["evaluation"]["expected_cells"] == len(scaled_matrix)
    assert report["execution_stage"] == "stage2b"

def test_stage2a_execution_evidence_mapping_covers_exact_panel() -> None:
    evidence = _load_module(
        CAMPAIGN_DIR / "execution_evidence.py",
        "noro_regime1_prec11_v3_v1_execution_evidence",
    )
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    submissions = json.loads((CAMPAIGN_DIR / "receipts" / "stage2a_submissions.json").read_text(encoding="utf-8"))

    operational, arrays = evidence.submission_targets(spec, submissions)
    assert sorted(operational) == [0, 50, 60, 70]
    assert sorted(arrays) == evidence.STAGE2A_INDEXES
    assert len(arrays) == 74
    assert arrays[0]["expected_batch_identity"].endswith(":0")

    keys = evidence.expected_keys(spec)
    assert len(keys) == 148
    assert sum(row["kind"] == "primary_json" for row in keys.values()) == 74
    assert sum(row["kind"] == "evidence_zip" for row in keys.values()) == 74


def _patch_execution_evidence_refresh(
    monkeypatch: pytest.MonkeyPatch,
    evidence: Any,
    *,
    audit_valid: bool,
    census_objects: list[dict[str, Any]] | None = None,
    image_readback_exact: bool = True,
) -> None:
    monkeypatch.setattr(evidence, "load_spec", lambda: {})
    monkeypatch.setattr(evidence, "read_json", lambda _path: [])
    monkeypatch.setattr(evidence, "batch_manifest", lambda *_args: {
        "totals": {"child_status_counts": {}},
        "job_definition_image_readback": {"all_images_match_campaign_digest": image_readback_exact},
    })
    monkeypatch.setattr(evidence, "s3_census", lambda *_args: {
        "object_count": len(census_objects or []),
        "objects": census_objects or [],
        "missing_expected_keys": [],
        "unexpected_keys": [],
    })
    monkeypatch.setattr(evidence, "artifact_audit", lambda *_args: {
        "valid": audit_valid,
        "errors": [] if audit_valid else ["missing artifact"],
        "four_field_provenance_parity": {"all_exact": audit_valid},
    })


def test_execution_evidence_failed_refresh_preserves_committed_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_module(
        CAMPAIGN_DIR / "execution_evidence.py",
        "noro_regime1_prec11_v3_v1_execution_evidence",
    )
    _patch_execution_evidence_refresh(monkeypatch, evidence, audit_valid=False)
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()
    canonical = out_dir / "stage2a_artifact_provenance_audit.json"
    canonical.write_text('{"canonical": true}\n', encoding="utf-8")

    rc = evidence.main(["--artifact-root", str(tmp_path), "--out-dir", str(out_dir)])

    assert rc == 2
    assert json.loads(canonical.read_text(encoding="utf-8")) == {"canonical": True}
    assert not (out_dir / "stage2a_batch_execution_manifest.json").exists()
    assert not (out_dir / "stage2a_s3_census.json").exists()
    assert not (out_dir / "execution_image_pins.json").exists()


def test_execution_evidence_s3_byte_mismatch_preserves_committed_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_module(
        CAMPAIGN_DIR / "execution_evidence.py",
        "noro_regime1_prec11_v3_v1_execution_evidence",
    )
    artifact_root = tmp_path / "artifacts"
    local = artifact_root / "block" / "cell.json"
    local.parent.mkdir(parents=True)
    local.write_text('{"local": true}\n', encoding="utf-8")
    census_objects = [{
        "relative_key": "block/cell.json",
        "classification": "primary_json",
        "sha256": "0" * 64,
    }]
    _patch_execution_evidence_refresh(monkeypatch, evidence, audit_valid=True, census_objects=census_objects)
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()

    rc = evidence.main(["--artifact-root", str(artifact_root), "--out-dir", str(out_dir)])

    assert rc == 2
    assert not (out_dir / "stage2a_artifact_provenance_audit.json").exists()


def test_execution_evidence_missing_jobdef_readback_preserves_committed_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_module(
        CAMPAIGN_DIR / "execution_evidence.py",
        "noro_regime1_prec11_v3_v1_execution_evidence",
    )
    _patch_execution_evidence_refresh(
        monkeypatch,
        evidence,
        audit_valid=True,
        image_readback_exact=False,
    )
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()

    rc = evidence.main(["--artifact-root", str(tmp_path), "--out-dir", str(out_dir)])

    assert rc == 2
    assert not (out_dir / "execution_image_pins.json").exists()
