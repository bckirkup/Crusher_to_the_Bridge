"""Step 1 Track S1-B tests: determinism, manifest back-pins, and operational cleanup.

Covers G5 (ADV-021/124), G6 (ADV-126), and operational cleanup
(ADV-113, ADV-127, ADV-015, ADV-080).
"""

from __future__ import annotations

import copy
import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from engines.crew_duty_exclusion import ACTION_EXCLUDED, ACTION_REFUSED, ACTION_RELEASED
from engines.sim_clock import SimClock
from orchestrator_types import STATUS_BASELINE, STATUS_CONFIRMED, STATUS_SUSPECTED
from telemetry_buffer.observation_model import midrs_incidence_targets as midrs

REPO_ROOT = Path(__file__).resolve().parents[1]
C7_DIR = REPO_ROOT / "campaigns/noro/c7_confirmatory"
C5_DIR = REPO_ROOT / "campaigns/noro/c5_confirmatory_n20"

EXPECTED_CPU_FEATURES = "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"
WAVE3_IMAGE_DIGEST = "sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739"
WAVE3_IMAGE_REF = (
    "994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@" + WAVE3_IMAGE_DIGEST
)
WAVE3_ENGINE_GIT_SHA = "61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4"
WAVE3_ENGINE_TREE_SHA256 = "823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2"
C5_SUMMARY_SHA256 = "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"


def _load_module(module_dir: Path, name: str, alias: str) -> Any:
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(module_dir))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location(alias, module_dir / f"{name}.py")
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


def _c7_epi_fields(
    cell: dict[str, Any],
    index: int,
    *,
    is_null: bool,
    row_vsp_violations: int,
) -> dict[str, Any]:
    if is_null:
        return {
            "pathogen": "none",
            "pathogen_id": "none",
            "outbreak_occurred": False,
            "vsp_posted": False,
            "epidemic_took_off": False,
            "first_vsp_epoch": None,
            "max_trigger_status": "BASELINE",
            "final_trigger_status": "BASELINE",
            "ever_infected": 0,
            "ever_infected_pax": 0,
            "ever_ill": 0,
            "ever_ill_pax": 0,
            "reported_total": 0,
            "reported_pax": 0,
            "reported_crew": 0,
            "pax_reported_ar": 0.0,
            "crew_reported_ar": 0.0,
            "a2_onboard_presentation": None,
            "a3_runtime": None,
            "a5_posted": None,
            "a5_raw": None,
            "cabinmate_sar_strict_temporal": None,
            "cabinmate_sar_any_additional": None,
            "sukhrie_r_asym_over_r_sym": None,
            "sukhrie_within_upper_bound": None,
            "vsp_731_violations": row_vsp_violations,
        }
    is_food = cell["cohort_type"] == "food_only_parity"
    food_posted = (not is_food) or (int(cell["seed"]) in (1021, 2960, 2989, 3669))
    eff_pax = (0.04 if food_posted else 0.015) + 0.0001 * (index % 50)
    eff_crew = 0.015 if food_posted else 0.006
    eff_inf = 50 + index
    a5_val = eff_pax / eff_crew
    route_fields = (
        {
            "route_count_food": 30 + (index % 5),
            "route_count_fomite": 10,
            "route_count_direct_contact": 10,
        }
        if is_food
        else {}
    )
    return {
        "pathogen": "norovirus",
        "pathogen_id": "norwalk_gi",
        "outbreak_occurred": True,
        "vsp_posted": food_posted,
        "epidemic_took_off": True,
        "first_vsp_epoch": 60 if food_posted else None,
        "max_trigger_status": "CONFIRMED" if food_posted else "CLEAR",
        "final_trigger_status": "CONFIRMED" if food_posted else "CLEAR",
        "ever_infected": eff_inf,
        "ever_infected_pax": eff_inf,
        "ever_ill": eff_inf,
        "ever_ill_pax": eff_inf,
        "reported_total": eff_inf,
        "reported_pax": int(round(eff_pax * int(cell["hull"]["passengers"]))),
        "reported_crew": int(round(eff_crew * int(cell["hull"]["crew"]))),
        "pax_reported_ar": eff_pax,
        "crew_reported_ar": eff_crew,
        "a2_onboard_presentation": 0.80,
        "a3_runtime": 0.40,
        "a5_posted": a5_val if food_posted else None,
        "a5_raw": a5_val,
        "cabinmate_sar_strict_temporal": 0.25,
        "cabinmate_sar_any_additional": 0.30,
        "sukhrie_r_asym_over_r_sym": 0.20,
        "sukhrie_within_upper_bound": True,
        "vsp_731_violations": row_vsp_violations,
        **route_fields,
    }


def _make_c7_cell_artifact(
    design_mod: Any,
    index: int,
    *,
    vsp_audit_epochs: int | None = None,
    vsp_audit_violations: int = 0,
    row_vsp_violations: int = 0,
) -> dict[str, Any]:
    cell = design_mod.cell_for_index(index)
    is_null = cell["cohort_type"] == "pathogen_free_null"
    row: dict[str, Any] = {col: 0 for col in design_mod.SCHEMA_COLUMNS}
    row.update({
        "run_id": design_mod.run_id_for_cell(cell),
        "arm_id": cell["arm"]["arm_id"],
        "cohort_type": cell["cohort_type"],
        "hull_label": cell["hull"]["hull_label"],
        "platform_id": cell["hull"]["platform_id"],
        "provenance_badge": cell["hull"]["provenance_badge"],
        "seed": int(cell["seed"]),
        "num_epochs": int(cell["hull"]["epochs"]),
        "surveillance_strategy": "syndromic",
        "dose_adjustment": 1.0,
        "vsp_lockdown_threshold": 0.03,
        "sanitary_visit_mode": cell["arm"]["sanitary_visit_mode"],
        "dining_rotation_probability": cell["arm"]["dining_rotation_probability"],
        "emesis_detectable_min_episodes": cell["arm"]["emesis_detectable_min_episodes"],
        "flush_aerosol_fraction": cell["arm"]["flush_aerosol_fraction"],
        "flush_aerosol_exhaust_overboard": cell["arm"]["flush_aerosol_exhaust_overboard"],
        "sanitary_exit_hand_wash": cell["arm"]["sanitary_exit_hand_wash"],
        "prevalence_scale": cell["prevalence_scale"],
        "n_pax": int(cell["hull"]["passengers"]),
        "n_crew": int(cell["hull"]["crew"]),
        "n_hotel_stewards": max(1, int(cell["hull"]["crew"]) // 6),
        "ever_infected_crew": 0,
        "ever_ill_crew": 0,
        "recon_ok": True,
        "day5_cabinmate_or_scored": False,
        "galley_crew_cabin_deliveries": 0,
        "galley_crew_emesis_cleanups": 0,
        "route_count_hvac_airborne": 0,
        "stoplight_alert_fired": False,
        "stoplight_syndromic_amber_fired": False,
        "stoplight_syndromic_red_fired": False,
        "stoplight_env_amber_or_red_fired": False,
        "stoplight_clinical_amber_or_red_fired": False,
        "stoplight_amber_fired": False,
        "stoplight_red_fired": False,
        "wall_clock_s": 1.0,
    })
    row.update(_c7_epi_fields(cell, index, is_null=is_null, row_vsp_violations=row_vsp_violations))
    return {
        "schema": design_mod.CELL_SCHEMA,
        "matrix_index": index,
        "engine_git_sha": WAVE3_ENGINE_GIT_SHA,
        "python_hash_seed": "1",
        "execution_provenance": {
            "instance_type_source": "unit_test",
            "campaign_image_digest": WAVE3_IMAGE_DIGEST,
            "engine_git_sha": WAVE3_ENGINE_GIT_SHA,
        },
        "cell": {
            "cohort_type": cell["cohort_type"],
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
            "hull_label": cell["hull"]["hull_label"],
        },
        "config_witness": {"sanitary_visit_mode": cell["arm"]["sanitary_visit_mode"]},
        "row": row,
        "diagnostics": {
            "vsp_731_audit": {
                "audit_epochs": int(cell["hull"]["epochs"]) if vsp_audit_epochs is None else vsp_audit_epochs,
                "violations": vsp_audit_violations,
                "sample_events": [],
            },
        },
    }


# ── G5 (ADV-021 / ADV-124): NPY_DISABLE_CPU_FEATURES ───────────────────


def test_g5_jobdef_and_entrypoint_serialize_npy_disable_cpu_features(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobdef = json.loads((REPO_ROOT / "deploy/aws/campaign_jobdef.json").read_text(encoding="utf-8"))
    env_map = {
        item["name"]: item["value"]
        for item in jobdef["containerProperties"]["environment"]
    }
    assert env_map["NPY_DISABLE_CPU_FEATURES"] == EXPECTED_CPU_FEATURES

    entrypoint = _load_module(REPO_ROOT / "deploy/aws", "campaign_entrypoint", "_s1b_entrypoint")
    assert entrypoint.EXPECTED_NPY_DISABLE_CPU_FEATURES == EXPECTED_CPU_FEATURES

    monkeypatch.setenv("NPY_DISABLE_CPU_FEATURES", EXPECTED_CPU_FEATURES)
    prov_set = entrypoint.runtime_host_provenance()
    assert prov_set["npy_disable_cpu_features"] == EXPECTED_CPU_FEATURES

    monkeypatch.delenv("NPY_DISABLE_CPU_FEATURES", raising=False)
    prov_unset = entrypoint.runtime_host_provenance()
    assert prov_unset["npy_disable_cpu_features"] is None


# ── G6 (ADV-126): Wave 3 Manifest Back-Pins & Docs Sync ────────────────


@pytest.mark.parametrize(
    "manifest_rel",
    [
        "campaigns/noro/c7_confirmatory/campaign.json",
        "campaigns/covid/dp_route_decomp_02b_v5/campaign.json",
    ],
)
def test_g6_completed_wave3_manifests_are_back_pinned(manifest_rel: str) -> None:
    manifest = json.loads((REPO_ROOT / manifest_rel).read_text(encoding="utf-8"))
    assert manifest["image_digest"] == WAVE3_IMAGE_DIGEST
    assert manifest["image_ref"] == WAVE3_IMAGE_REF
    assert manifest["engine_git_sha"] == WAVE3_ENGINE_GIT_SHA
    assert manifest["engine_tree_sha256"] == WAVE3_ENGINE_TREE_SHA256
    assert manifest["status"] == "completed"


def test_g6_stale_docs_and_ledgers_synchronized() -> None:
    design_md = (C7_DIR / "DESIGN.md").read_text(encoding="utf-8")
    assert "315" in design_md
    assert "320 cells" not in design_md

    handoff = (REPO_ROOT / "docs/norovirus/c7_confirmatory_handoff_2026_12_27.md").read_text(
        encoding="utf-8",
    )
    assert "Cycle 6" not in handoff
    assert WAVE3_ENGINE_GIT_SHA[:8] in handoff

    docs_readme = (REPO_ROOT / "docs/README.md").read_text(encoding="utf-8")
    assert "c7_confirmatory_handoff_2026_12_27.md" in docs_readme

    for ledger_rel in (
        "campaigns/noro/c7_confirmatory/LEDGER.md",
        "campaigns/covid/dp_route_decomp_02b_v5/LEDGER.md",
    ):
        ledger = (REPO_ROOT / ledger_rel).read_text(encoding="utf-8")
        assert WAVE3_ENGINE_GIT_SHA in ledger
        assert WAVE3_IMAGE_DIGEST in ledger


# ── G6 (ADV-126): C7 validate.py null-cohort hash-uniqueness rule ──────


def test_g6_c7_validate_accepts_multiple_zero_event_null_seeds_per_hull(tmp_path: Path) -> None:
    design_mod = _load_module(C7_DIR, "design", "_s1b_c7_design_v1")
    val_mod = _load_module(C7_DIR, "validate", "_s1b_c7_validate_v1")

    # Build a full 315-cell matrix with 10 zero-event null seeds per hull (identical scientific hash per hull)
    cells = {
        idx: _make_c7_cell_artifact(design_mod, idx)
        for idx in range(len(design_mod.MATRIX))
    }
    errors, _warnings, nondegenerate = val_mod.validate_cells(
        cells,
        expected_count=len(design_mod.MATRIX),
        expected_image_digest=WAVE3_IMAGE_DIGEST,
        expected_engine_git_sha=WAVE3_ENGINE_GIT_SHA,
    )
    assert errors == []
    assert nondegenerate is True

    # Negative control 1: non-null duplicate scientific payload fails closed
    dup_nonnull = copy.deepcopy(cells)
    dup_nonnull[1]["row"]["pax_reported_ar"] = dup_nonnull[0]["row"]["pax_reported_ar"]
    dup_nonnull[1]["row"]["ever_infected"] = dup_nonnull[0]["row"]["ever_infected"]
    dup_nonnull[1]["row"]["ever_infected_pax"] = dup_nonnull[0]["row"]["ever_infected_pax"]
    dup_nonnull[1]["row"]["ever_ill"] = dup_nonnull[0]["row"]["ever_ill"]
    dup_nonnull[1]["row"]["ever_ill_pax"] = dup_nonnull[0]["row"]["ever_ill_pax"]
    dup_nonnull[1]["row"]["reported_total"] = dup_nonnull[0]["row"]["reported_total"]
    dup_nonnull[1]["row"]["reported_pax"] = dup_nonnull[0]["row"]["reported_pax"]
    dup_nonnull[1]["row"]["reported_crew"] = dup_nonnull[0]["row"]["reported_crew"]
    dup_nonnull[1]["row"]["n_pax"] = dup_nonnull[0]["row"]["n_pax"]
    dup_nonnull[1]["row"]["n_crew"] = dup_nonnull[0]["row"]["n_crew"]
    dup_nonnull[1]["row"]["n_hotel_stewards"] = dup_nonnull[0]["row"]["n_hotel_stewards"]
    dup_nonnull[1]["row"]["num_epochs"] = dup_nonnull[0]["row"]["num_epochs"]
    dup_nonnull[1]["row"]["a5_posted"] = dup_nonnull[0]["row"]["a5_posted"]
    dup_nonnull[1]["row"]["a5_raw"] = dup_nonnull[0]["row"]["a5_raw"]
    err_nn, _, nondeg_nn = val_mod.validate_cells(dup_nonnull, expected_count=len(design_mod.MATRIX))
    assert any("non-null" in e for e in err_nn)
    assert nondeg_nn is False

    # Negative control 2: raw artifact duplicate across two null cells fails closed
    null_indices = [i for i, c in enumerate(design_mod.MATRIX) if c["cohort_type"] == "pathogen_free_null"]
    dup_raw = copy.deepcopy(cells)
    dup_raw[null_indices[1]] = copy.deepcopy(dup_raw[null_indices[0]])
    err_raw, _, nondeg_raw = val_mod.validate_cells(dup_raw, expected_count=len(design_mod.MATRIX))
    assert any("raw artifact" in e for e in err_raw)
    assert nondeg_raw is False

    # Negative control 3: non-zero event inside a pathogen_free_null cell fails closed
    bad_null = copy.deepcopy(cells)
    bad_null[null_indices[0]]["row"]["ever_infected"] = 1
    err_nz, _, nondeg_nz = val_mod.validate_cells(bad_null, expected_count=len(design_mod.MATRIX))
    assert any("non-zero events" in e for e in err_nz)
    assert nondeg_nz is False


# ── G6 (ADV-126): C7 reduce.py live VSP 7.3.1 witness & food_only C1 ──


def test_g6_c7_reduce_enforces_live_vsp_731_witness_and_food_only_c1(tmp_path: Path) -> None:
    design_mod = _load_module(C7_DIR, "design", "_s1b_c7_design_r1")
    reduce_mod = _load_module(C7_DIR, "reduce", "_s1b_c7_reduce_r1")

    cells = {
        idx: _make_c7_cell_artifact(design_mod, idx)
        for idx in range(len(design_mod.MATRIX))
    }
    arm_id = design_mod.ARMS[0]["arm_id"]
    baseline_gates = reduce_mod.evaluate_gates(cells)["arms"][arm_id]
    assert baseline_gates["C7_vsp_731"]["pass"] is True
    assert baseline_gates["C7_vsp_731"]["audit_witness_invalid_cells"] == 0
    assert baseline_gates["C1_fleet_passenger_posting"]["food_only_parity_crew_only_posting_leaks"] == 0
    assert baseline_gates["C1_fleet_passenger_posting"]["cohorts_checked"] == [
        "nonfood_primary", "food_only_parity",
    ]

    # Tamper VSP 7.3.1 audit witness (audit_epochs=0) -> must fail closed in evaluate_gates()
    tampered_vsp = copy.deepcopy(cells)
    tampered_vsp[0]["diagnostics"]["vsp_731_audit"]["audit_epochs"] = 0
    vsp_gate = reduce_mod.evaluate_gates(tampered_vsp)["arms"][arm_id]["C7_vsp_731"]
    assert vsp_gate["pass"] is False
    assert vsp_gate["audit_witness_invalid_cells"] == 1
    assert vsp_gate["audit_witness_valid"] is False

    # Inject a crew-only posting into a food_only_parity cell -> must fail C1
    food_idx = next(i for i, c in enumerate(design_mod.MATRIX) if c["cohort_type"] == "food_only_parity")
    food_leak = copy.deepcopy(cells)
    food_leak[food_idx]["row"]["pax_reported_ar"] = 0.01
    food_leak[food_idx]["row"]["crew_reported_ar"] = 0.04
    food_leak[food_idx]["row"]["vsp_posted"] = True
    c1_gate = reduce_mod.evaluate_gates(food_leak)["arms"][arm_id]["C1_fleet_passenger_posting"]
    assert c1_gate["food_only_parity_crew_only_posting_leaks"] == 1
    assert c1_gate["fleet_crew_only_posting_leaks"] >= 1
    assert c1_gate["pass"] is False

    # Verify write_csv exports extended operational telemetry headers
    csv_path = tmp_path / "c7_summary.csv"
    reduce_mod.write_csv({0: cells[0]}, csv_path)
    with csv_path.open("r", encoding="utf-8") as handle:
        headers = next(csv.reader(handle))
    for col in design_mod.EXTENDED_OPERATIONAL_TELEMETRY_COLUMNS:
        assert col in headers


# ── G6 (ADV-126): first_vsp_epoch excludes <3% SUSPECTED & crew-only ──


def test_g6_first_vsp_epoch_excludes_sub3_suspected_and_crew_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c5_cell = _load_module(C5_DIR, "cell", "_s1b_c5_cell_fve")
    monkeypatch.setattr(
        c5_cell,
        "_metrics_context",
        lambda *a, **kw: {
            "n_days": 7,
            "censor_epoch": 168,
            "onset_provenance": {"cases": []},
            "cabin_clustering": {"sar_and_multiplicity": {}},
        },
    )
    monkeypatch.setattr(c5_cell, "_gi_onset_counts", lambda *a, **kw: (0, 0))
    monkeypatch.setattr(c5_cell, "_clinical_case_counts", lambda *a, **kw: (0, 0))
    monkeypatch.setattr(c5_cell, "_reconciliation", lambda *a, **kw: {"reconciled": True})
    monkeypatch.setattr(c5_cell, "_sukhrie_row", lambda *a, **kw: {})
    monkeypatch.setattr(c5_cell, "_core_count_row", lambda *a, **kw: {})
    monkeypatch.setattr(c5_cell, "_route_counts", lambda *a, **kw: {})
    monkeypatch.setattr(
        c5_cell,
        "_resolved_config_witness",
        lambda *a, **kw: {
            "surveillance_strategy": "syndromic",
            "dose_adjustment": 1.0,
            "vsp_lockdown_threshold": 0.03,
            "sanitary_visit_mode": "dwell_weighted",
            "dining_rotation_probability": 0.0,
            "emesis_detectable_min_episodes": 1,
            "prevalence_scale": 0.0,
        },
    )

    clock = SimClock(epoch_duration_hours=1.0)
    sim = SimpleNamespace(engine=SimpleNamespace(clock=clock, agents=[]))
    cell_dict = {
        "arm": {"arm_id": "arm_test"},
        "cohort_type": "nonfood_primary",
        "hull": {
            "hull_label": "classic_cruise_1900",
            "platform_id": "classic_cruise_1900",
            "provenance_badge": "test",
            "passengers": 1000,
            "crew": 200,
        },
        "seed": 8105,
    }
    watch = c5_cell.StoplightWatch()

    # Case 1: <3% SUSPECTED only -> first_vsp_epoch must be None
    series_sus = [
        {"epoch": h, "new_infections": 1, "trigger_status": STATUS_SUSPECTED if h >= 48 else STATUS_BASELINE}
        for h in range(96)
    ]
    payload_sus = {
        "summary": {
            "passenger_complement": 1000,
            "crew_complement": 200,
            "cumulative_ever_infected": 40,
            "cumulative_ever_infected_passenger": 40,
            "cumulative_ever_infected_crew": 0,
            "cumulative_ever_ill": 30,
            "cumulative_ever_ill_passenger": 30,
            "cumulative_ever_ill_crew": 0,
            "cumulative_reported_cases": 25,
            "cumulative_reported_cases_passenger": 25,
            "cumulative_reported_cases_crew": 0,
        },
        "timeseries": series_sus,
    }
    row_sus, _ = c5_cell.build_flat_row(
        cell_dict, {}, SimpleNamespace(final_trigger_status="SUSPECTED", num_epochs=96),
        payload_sus, sim, {}, set(), watch, 0.1,
    )
    assert row_sus["first_vsp_epoch"] is None

    # Case 2: SUSPECTED at 48, CONFIRMED at 72 with pax_ar=4.0% -> first_vsp_epoch == 72 (not 48)
    series_conf = [
        {
            "epoch": h,
            "new_infections": 1,
            "trigger_status": (
                STATUS_CONFIRMED if h >= 72 else (STATUS_SUSPECTED if h >= 48 else STATUS_BASELINE)
            ),
        }
        for h in range(96)
    ]
    payload_conf = copy.deepcopy(payload_sus)
    payload_conf["summary"]["cumulative_reported_cases"] = 40
    payload_conf["summary"]["cumulative_reported_cases_passenger"] = 40
    payload_conf["timeseries"] = series_conf
    row_conf, _ = c5_cell.build_flat_row(
        cell_dict, {}, SimpleNamespace(final_trigger_status="CONFIRMED", num_epochs=96),
        payload_conf, sim, {}, set(), watch, 0.1,
    )
    assert row_conf["first_vsp_epoch"] == 72

    # Case 3: Crew-only posting (pax=0.5%, crew=5.0%, CONFIRMED at 60) -> first_vsp_epoch is None
    payload_crew = copy.deepcopy(payload_conf)
    payload_crew["summary"]["cumulative_reported_cases"] = 15
    payload_crew["summary"]["cumulative_reported_cases_passenger"] = 5
    payload_crew["summary"]["cumulative_reported_cases_crew"] = 10
    row_crew, _ = c5_cell.build_flat_row(
        cell_dict, {}, SimpleNamespace(final_trigger_status="CONFIRMED", num_epochs=96),
        payload_crew, sim, {}, set(), watch, 0.1,
    )
    assert row_crew["first_vsp_epoch"] is None


# ── Operational Cleanup (ADV-113, ADV-127, ADV-015, ADV-080) ───────────


def test_ops_protocols_json_cleaned_and_generalizable() -> None:
    raw_text = (REPO_ROOT / "data/config/protocols.json").read_text(encoding="utf-8")
    assert "CC_D4" not in raw_text
    catalog = json.loads(raw_text)
    by_id = {p["protocol_id"]: p for p in catalog["protocols"]}

    for proto in catalog["protocols"]:
        mods = proto.get("modifiers") or {}
        if mods.get("confine_all_to_quarters"):
            assert mods.get("crew_berthing") == {"mode": "cohort"}, proto["protocol_id"]

    for pid in ("SOP-017-QUARTER", "SOP-017-QUARTERMB", "SOP-017-HALF", "SOP-017-THREEQ"):
        assert by_id[pid].get("retired") is True
        assert by_id[pid].get("superseded_by") == "SOP-017-DEDDEPT"
    for pid in ("SOP-017-BERTHRZ", "SOP-017-BERTHPODS"):
        assert by_id[pid].get("retired") is True
        assert by_id[pid].get("superseded_by") == "SOP-017-BERTHCOH"

    sop11_exempt = set(by_id["SOP-011"]["modifiers"]["exempt_classes"])
    assert {"Hotel_Steward", "crew_bridge"}.issubset(sop11_exempt)


def test_ops_config_yaml_populates_crew_bridge_and_preserves_invariants() -> None:
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"

    classes = cfg["ship_graph"]["agent_classes"]
    by_id = {c["class_id"]: c for c in classes}
    assert by_id["crew_bridge"]["fraction"] == pytest.approx(0.01)
    assert by_id["crew_bridge"]["duty_zone"] == "function:bridge"
    assert by_id["crew_engineering"]["fraction"] == pytest.approx(0.09)
    assert sum(float(c["fraction"]) for c in classes if c["role_group"] == "crew") == pytest.approx(0.30)
    assert sum(float(c["fraction"]) for c in classes) == pytest.approx(1.00)

    c5_cell = _load_module(C5_DIR, "cell", "_s1b_c5_cell_alloc")
    design_mod = _load_module(C7_DIR, "design", "_s1b_c7_design_alloc")
    for hull in design_mod.HULLS:
        alloc = c5_cell._exact_agent_classes(int(hull["passengers"]), int(hull["crew"]))
        bridge_entry = next(c for c in alloc if c["class_id"] == "crew_bridge")
        approx_n = round(float(bridge_entry["fraction"]) * (int(hull["passengers"]) + int(hull["crew"])))
        assert approx_n > 0, hull["hull_label"]


def test_ops_noro_crew_duty_exclusion_and_mlc_steward_telemetry() -> None:
    c7_cell = _load_module(C7_DIR, "cell", "_s1b_c7_cell_ops")
    sim = SimpleNamespace(
        engine=SimpleNamespace(
            agents=[
                SimpleNamespace(agent_class="crew_bridge"),
                SimpleNamespace(agent_class="crew_bridge"),
                SimpleNamespace(agent_class="Hotel_Steward"),
            ],
        ),
        crew_exclusion=SimpleNamespace(
            policy=SimpleNamespace(enabled=True),
            excluded_ids={101},
        ),
        state=SimpleNamespace(
            compliance_log=[
                {"epoch": 12, "agent_id": 101, "action": ACTION_EXCLUDED, "food_employee": True},
                {"epoch": 15, "agent_id": 102, "action": ACTION_EXCLUDED, "food_employee": False},
                {"epoch": 18, "agent_id": 103, "action": ACTION_REFUSED},
                {"epoch": 60, "agent_id": 102, "action": ACTION_RELEASED},
            ],
        ),
    )

    row = {
        "n_hotel_stewards": 10,
        "service_deliveries": 420,
        "cleanup_steward_responses": 70,
    }
    excl, mlc = c7_cell.enrich_operational_telemetry(row, sim, n_days=7.0)
    assert row["n_crew_bridge"] == 2
    assert excl["crew_duty_exclusion_enabled"] is True
    assert excl["crew_duty_exclusion_excluded_hosts"] == 2
    assert excl["crew_duty_exclusion_food_hosts"] == 1
    assert excl["crew_duty_exclusion_nonfood_hosts"] == 1
    assert excl["crew_duty_exclusion_refused_events"] == 1
    assert excl["crew_duty_exclusion_released_events"] == 1
    assert excl["crew_duty_exclusion_off_duty_at_end"] == 1

    # 420 / (10 * 7) = 6 deliveries/steward/day (60 min) + 70 / 70 = 1 cleanup/steward/day (30 min) => 1.5 h/day
    assert mlc["steward_deliveries_per_steward_day"] == pytest.approx(6.0)
    assert mlc["steward_cleanups_per_steward_day"] == pytest.approx(1.0)
    assert mlc["steward_mlc_load_hours_per_steward_day"] == pytest.approx(1.5)
    assert mlc["steward_mlc_14h_utilization"] == pytest.approx(1.5 / 14.0)
    assert mlc["steward_mlc_14h_exceeded"] is False

    # Overload negative control: > 14 h/steward/day triggers exceeded flag
    overload_row = {
        "n_hotel_stewards": 1,
        "service_deliveries": 60,
        "cleanup_steward_responses": 10,
    }
    _, mlc_over = c7_cell.enrich_operational_telemetry(overload_row, sim, n_days=1.0)
    assert mlc_over["steward_mlc_load_hours_per_steward_day"] == pytest.approx(15.0)
    assert mlc_over["steward_mlc_14h_exceeded"] is True


def test_ops_midrs_stale_208_docstrings_removed_and_c5_csv_immutable() -> None:
    midrs_text = (
        REPO_ROOT / "telemetry_buffer/observation_model/midrs_incidence_targets.py"
    ).read_text(encoding="utf-8")
    assert "208" not in midrs_text
    share = midrs.observed_crew_channel_share()
    assert share["posted_series_crew_only"] == pytest.approx(1.0 / 152.0)

    c5_csv = REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
    assert hashlib.sha256(c5_csv.read_bytes()).hexdigest() == C5_SUMMARY_SHA256


def test_ops_crew_berth_01_bound_to_historical_protocol_catalog() -> None:
    import jsonschema

    import picard_framework.covid_boarding_screen as cbs
    from crusher_labs.protocol_engine import load_protocols

    schema = json.loads((REPO_ROOT / "schemas/protocols.schema.json").read_text(encoding="utf-8"))
    hist_rel = "data/config/protocols_covid_crew_berth_01.json"
    catalog = json.loads((REPO_ROOT / hist_rel).read_text(encoding="utf-8"))
    jsonschema.validate(catalog, schema)

    design = cbs.load_design(str(REPO_ROOT / "picard_framework/runs/covid_crew_berth_01_design.json"))
    assert design.protocols_path == hist_rel

    readout_mod = _load_module(
        REPO_ROOT / "campaigns/covid/crew_berth_01",
        "readout",
        "_s1b_crew_berth_01_readout",
    )
    first_cell_by_arm = {}
    for cell in cbs.enumerate_cells(design):
        first_cell_by_arm.setdefault(cell.arm_id, cell)

    assert set(first_cell_by_arm) == set(readout_mod._ARM_WITNESS)
    for arm_id, cell in first_cell_by_arm.items():
        run_spec = cbs.prepare_cell_run_spec(design, cell, num_epochs=5)
        assert run_spec["catalog"]["protocols_path"] == hist_rel
        sched_pid = run_spec["config_overrides"]["scenario_schedule"]["protocols"][0]["protocol_id"]
        by_id = {p.protocol_id: p for p in load_protocols(str(REPO_ROOT / hist_rel))}
        mods = by_id[sched_pid].modifiers or {}
        berth = mods.get("crew_berthing")
        cohort = mods.get("crew_work_cohorts")
        want_berth_mode, want_berth_params, _, want_cohort_mode, want_pods, _ = (
            readout_mod._ARM_WITNESS[arm_id]
        )
        assert (berth.get("mode") if isinstance(berth, dict) else None) == want_berth_mode
        for key, val in want_berth_params.items():
            assert isinstance(berth, dict)
            assert berth.get(key) == val
        assert (cohort.get("mode") if isinstance(cohort, dict) else None) == want_cohort_mode
        if want_pods is not None:
            assert isinstance(cohort, dict)
            assert cohort.get("pods") == want_pods


def test_g6_c7_reduce_fails_c1_on_incomplete_food_only_coverage(tmp_path: Path) -> None:
    design_mod = _load_module(C7_DIR, "design", "_s1b_c7_design_r2")
    reduce_mod = _load_module(C7_DIR, "reduce", "_s1b_c7_reduce_r2")
    arm_id = design_mod.ARMS[0]["arm_id"]

    full_cells = {
        idx: _make_c7_cell_artifact(design_mod, idx)
        for idx in range(len(design_mod.MATRIX))
    }
    full_arm = reduce_mod.evaluate_gates(full_cells)["arms"][arm_id]
    full_c1 = full_arm["C1_fleet_passenger_posting"]
    assert full_c1["pass"] is True
    assert full_c1["food_only_parity_expected_cells"] == 40
    assert full_c1["food_only_parity_observed_cells"] == 40
    assert full_c1["food_only_parity_missing_cells"] == 0
    assert full_c1["food_only_parity_missing_coordinates"] == []
    assert full_c1["food_only_parity_unexpected_coordinates"] == []
    assert full_c1["food_only_parity_coverage_complete"] is True
    assert full_arm["all_gates_pass"] is True

    # Incomplete download: all 225 nonfood + 50 null + only 1 food-only cell
    food_indices = [
        idx for idx, c in enumerate(design_mod.MATRIX) if c["cohort_type"] == "food_only_parity"
    ]
    keep_food = food_indices[0]
    partial_cells = {
        idx: payload
        for idx, payload in full_cells.items()
        if idx not in set(food_indices[1:])
    }
    partial_arm = reduce_mod.evaluate_gates(partial_cells)["arms"][arm_id]
    partial_c1 = partial_arm["C1_fleet_passenger_posting"]
    assert partial_c1["food_only_parity_crew_only_posting_leaks"] == 0
    assert partial_c1["food_only_parity_observed_cells"] == 1
    assert partial_c1["food_only_parity_missing_cells"] == 39
    assert len(partial_c1["food_only_parity_missing_coordinates"]) == 39
    assert partial_c1["food_only_parity_coverage_complete"] is False
    assert partial_c1["pass"] is False
    assert partial_arm["all_gates_pass"] is False

    # Partial CLI invocation still emits diagnostics cleanly without a passing verdict
    in_dir = tmp_path / "partial_in"
    out_dir = tmp_path / "partial_out"
    in_dir.mkdir()
    for idx in (0, keep_food):
        (in_dir / f"c7_cell_{idx:03d}.json").write_text(
            json.dumps(full_cells[idx]), encoding="utf-8",
        )
    assert reduce_mod.main(["--input-dir", str(in_dir), "--output-dir", str(out_dir)]) == 0
    smoke_gates = json.loads((out_dir / "c7_confirmatory_gates.json").read_text(encoding="utf-8"))
    assert smoke_gates["arms"][arm_id]["C1_fleet_passenger_posting"]["pass"] is False
    assert smoke_gates["arms"][arm_id]["all_gates_pass"] is False

    # Single missing food-only coordinate (39/40) must fail C1 and name the coordinate
    drop_idx = food_indices[-1]
    dropped_spec = design_mod.MATRIX[drop_idx]
    missing_one = {idx: p for idx, p in full_cells.items() if idx != drop_idx}
    m1_arm = reduce_mod.evaluate_gates(missing_one)["arms"][arm_id]
    m1_c1 = m1_arm["C1_fleet_passenger_posting"]
    assert m1_c1["pass"] is False
    assert m1_arm["all_gates_pass"] is False
    assert m1_c1["food_only_parity_crew_only_posting_leaks"] == 0
    assert m1_c1["food_only_parity_missing_coordinates"] == [
        {
            "hull_label": dropped_spec["hull"]["hull_label"],
            "seed": int(dropped_spec["seed"]),
        },
    ]

    # Unexpected non-design seed replacing a design seed (still 40 rows) must fail C1
    swapped = copy.deepcopy(full_cells)
    swapped[drop_idx]["row"]["seed"] = 99999
    sw_c1 = reduce_mod.evaluate_gates(swapped)["arms"][arm_id]["C1_fleet_passenger_posting"]
    assert sw_c1["pass"] is False
    assert sw_c1["food_only_parity_coverage_complete"] is False
    assert sw_c1["food_only_parity_unexpected_coordinates"] == [
        {"hull_label": dropped_spec["hull"]["hull_label"], "seed": 99999},
    ]
