"""Synthetic machinery contracts for the frozen n=20 norovirus confirmatory design.

These tests use hand-built rows only. They are machinery evidence, not
simulation output and not scientific evidence.
"""

from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
import sys
import types
import zipfile
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
CAMPAIGN_DIR = REPO / "campaigns/noro/c5_confirmatory_n20"
WAVE3_IMAGE_TAG = "noro-wave3-9646d591-20261225205831"
WAVE3_IMAGE_DIGEST = "sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d"
WAVE3_ENGINE_GIT_SHA = "9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9"
WAVE3_RUNTIME_TREE_SHA256 = "ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7"


def _load_module(path: Path, name: str, module_overrides: dict[str, Any] | None = None):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    overrides = module_overrides or {}
    sentinel = object()
    old = {key: sys.modules.get(key, sentinel) for key in overrides}
    sys.modules.update(overrides)
    try:
        spec.loader.exec_module(module)
    finally:
        for key, value in old.items():
            if value is sentinel:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value
    return module


DESIGN = _load_module(CAMPAIGN_DIR / "design.py", "c5_n20_design")
REDUCE = _load_module(
    CAMPAIGN_DIR / "reduce.py",
    "c5_n20_reduce",
    {"design": DESIGN},
)
VALIDATE = _load_module(
    CAMPAIGN_DIR / "validate.py",
    "c5_n20_validate",
    {"design": DESIGN, "reduce": REDUCE},
)
CELL = _load_module(
    CAMPAIGN_DIR / "cell.py",
    "c5_n20_cell",
    {"design": DESIGN},
)
ENTRY = _load_module(
    CAMPAIGN_DIR / "entry.py",
    "c5_n20_entry",
    {"design": DESIGN},
)

BOOL_COLUMNS = {
    "outbreak_occurred",
    "vsp_posted",
    "epidemic_took_off",
    "recon_ok",
    "day5_cabinmate_or_scored",
    "sukhrie_within_upper_bound",
    "stoplight_alert_fired",
    "stoplight_syndromic_amber_fired",
    "stoplight_syndromic_red_fired",
    "stoplight_env_amber_or_red_fired",
    "stoplight_clinical_amber_or_red_fired",
    "stoplight_amber_fired",
    "stoplight_red_fired",
}


def _synthetic_row(cell: dict[str, Any]) -> dict[str, Any]:
    """Build one internally complete synthetic row; not a simulation result."""
    hull = cell["hull"]
    arm = cell["arm"]
    row: dict[str, Any] = {column: 0 for column in DESIGN.SCHEMA_COLUMNS}
    for column in BOOL_COLUMNS:
        row[column] = False
    row.update({
        "run_id": DESIGN.run_id_for_cell(cell),
        "arm_id": arm["arm_id"],
        "cohort_type": cell["cohort_type"],
        "hull_label": hull["hull_label"],
        "platform_id": hull["platform_id"],
        "provenance_badge": hull["provenance_badge"],
        "pathogen": "none" if cell["cohort_type"] == "pathogen_free_null" else "norovirus",
        "pathogen_id": "none" if cell["cohort_type"] == "pathogen_free_null" else DESIGN.PATHOGEN_ID,
        "seed": int(cell["seed"]),
        "num_epochs": int(hull["epochs"]),
        "surveillance_strategy": "cascade",
        "dose_adjustment": 1.0,
        "vsp_lockdown_threshold": "never",
        "sanitary_visit_mode": arm["sanitary_visit_mode"],
        "dining_rotation_probability": arm["dining_rotation_probability"],
        "emesis_detectable_min_episodes": arm["emesis_detectable_min_episodes"],
        "prevalence_scale": cell["prevalence_scale"],
        "first_vsp_epoch": None,
        "max_trigger_status": "BASELINE",
        "final_trigger_status": "BASELINE",
        "n_pax": int(hull["passengers"]),
        "n_crew": int(hull["crew"]),
        "n_hotel_stewards": 1,
        "recon_ok": True,
        "cabinmate_sar_strict_temporal": 0.2,
        "cabinmate_sar_any_additional": 0.2,
        "strict_secondary_cases": 2,
        "strict_at_risk_cabinmates": 10,
        "affected_multi_berth_cabins": 1,
        "resolved_a2_clinical_fraction": 0.5,
        "sukhrie_r_sym": 1.0,
        "sukhrie_r_asym": 0.5,
        "sukhrie_r_asym_over_r_sym": 0.5,
        "sukhrie_within_upper_bound": True,
        "sukhrie_sec_sym": 2,
        "sukhrie_sec_asym_only": 1,
        "sukhrie_sec_incubating_source": 0,
        "sukhrie_sec_recovered_shedding": 0,
        "sukhrie_sec_unknown": 0,
        "sukhrie_total_human_secondaries": 3,
        "sukhrie_sym_hosts": 2,
        "sukhrie_asym_hosts": 2,
        "sukhrie_incubating_hosts": 0,
        "a2_onboard_presentation": 0.5,
        "a3_runtime": 0.8,
        "wall_clock_s": 0.1,
    })
    if cell["cohort_type"] == "nonfood_primary":
        row.update({
            "ever_infected": 20,
            "ever_infected_pax": 15,
            "ever_infected_crew": 5,
            "ever_ill": 10,
            "ever_ill_pax": 8,
            "ever_ill_crew": 2,
            "reported_total": 8,
            "reported_pax": 6,
            "reported_crew": 2,
            "pax_reported_ar": 0.04,
            "crew_reported_ar": 0.01,
            "a5_posted": 4.0,
            "a5_raw": 4.0,
            "outbreak_occurred": True,
            "vsp_posted": True,
            "first_vsp_epoch": 10,
        })
    if hull["hull_label"] == DESIGN.EXPLORER_HULL_LABEL and cell["cohort_type"] == "nonfood_primary":
        row["epidemic_took_off"] = int(cell["seed"]) < 8115
    if cell["cohort_type"] == "food_only_parity":
        row.update({
            "reported_total": 4,
            "reported_pax": 3,
            "reported_crew": 1,
            "route_count_food": 3,
            "route_count_flush_aerosol": 1,
            "food_dominant_infections": 3,
        })
    return row


def _synthetic_payload(index: int, cell: dict[str, Any]) -> dict[str, Any]:
    row = _synthetic_row(cell)
    return {
        "schema": DESIGN.CELL_SCHEMA,
        "matrix_index": index,
        "cell": {
            "cohort_type": cell["cohort_type"],
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
            "hull_label": cell["hull"]["hull_label"],
        },
        "config_witness": {},
        "row": row,
        "diagnostics": {
            "vsp_731_audit": {
                "audit_epochs": row["num_epochs"],
                "violations": row["vsp_731_violations"],
                "sample_events": [],
            },
        },
    }


def _synthetic_cells() -> dict[int, dict[str, Any]]:
    return {
        index: _synthetic_payload(index, cell)
        for index, cell in enumerate(DESIGN.MATRIX)
    }


def test_matrix_exact_counts_cohorts_and_tokens() -> None:
    assert len(DESIGN.MATRIX) == 296
    assert DESIGN.MATRIX_TOKENS == tuple(range(296))
    counts = {
        cohort: sum(1 for cell in DESIGN.MATRIX if cell["cohort_type"] == cohort)
        for cohort in ("nonfood_primary", "food_only_parity", "pathogen_free_null")
    }
    assert counts == {
        "nonfood_primary": 200,
        "food_only_parity": 16,
        "pathogen_free_null": 80,
    }
    assert sum(1 for cell in DESIGN.MATRIX if cell["cohort_type"] == "pathogen_free_null" and cell["hull"]["hull_label"] == "expedition_cruise_450") == 0


def test_matrix_cohort_seed_prevalence_and_explicit_seed_contracts() -> None:
    nonfood = [cell for cell in DESIGN.MATRIX if cell["cohort_type"] == "nonfood_primary"]
    food = [cell for cell in DESIGN.MATRIX if cell["cohort_type"] == "food_only_parity"]
    nulls = [cell for cell in DESIGN.MATRIX if cell["cohort_type"] == "pathogen_free_null"]
    assert {cell["seed"] for cell in nonfood} == set(range(8105, 8125))
    assert {cell["seed"] for cell in food} == {1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066}
    assert {cell["seed"] for cell in nulls} == set(range(9101, 9111))
    assert all(cell["prevalence_scale"] == 0.0 for cell in nonfood)
    assert all(cell["prevalence_scale"] == 0.1 for cell in food)
    assert all(cell["prevalence_scale"] == 0.0 for cell in nulls)
    assert all(len(cell["explicit_seeds"]) == 1 for cell in nonfood)
    assert all(cell["explicit_seeds"][0]["count"] == 5 for cell in nonfood)
    assert all(cell["explicit_seeds"][0]["role"] == "passenger" for cell in nonfood)
    assert all(cell["explicit_seeds"][0]["onset_day"] == -1.0 for cell in nonfood)
    assert all(cell["explicit_seeds"][0]["infection_age_days"] == 2.2 for cell in nonfood)
    assert all(cell["explicit_seeds"] == [] for cell in food + nulls)


def test_matrix_exact_first_twenty_canary_coordinates() -> None:
    hulls = [
        "classic_cruise_1900",
        "mega_cruise_5000",
        "explorer_seas_06",
        "isakbaeva_c1",
        "expedition_cruise_450",
    ]
    null_hulls = hulls[:4]
    expected = []
    for arm in ("arm_1_dw_rot0_k3", "arm_3_dw_rot0_k1"):
        expected.extend(("nonfood_primary", arm, hull, 8105) for hull in hulls)
    expected.extend(("food_only_parity", arm, "mega_cruise_5000", 1021) for arm in (
        "arm_1_dw_rot0_k3", "arm_3_dw_rot0_k1",
    ))
    for arm in ("arm_1_dw_rot0_k3", "arm_3_dw_rot0_k1"):
        expected.extend(("pathogen_free_null", arm, hull, 9101) for hull in null_hulls)
    assert len(expected) == 20
    assert [DESIGN.matrix_coordinate(cell) for cell in DESIGN.MATRIX[:20]] == expected


def test_matrix_remainder_is_deterministic_seed_arm_hull_order() -> None:
    expected_points = {
        20: ("nonfood_primary", "arm_1_dw_rot0_k3", "classic_cruise_1900", 8106),
        209: ("nonfood_primary", "arm_3_dw_rot0_k1", "expedition_cruise_450", 8124),
        210: ("food_only_parity", "arm_1_dw_rot0_k3", "mega_cruise_5000", 1883),
        223: ("food_only_parity", "arm_3_dw_rot0_k1", "mega_cruise_5000", 4066),
        224: ("pathogen_free_null", "arm_1_dw_rot0_k3", "classic_cruise_1900", 9102),
        295: ("pathogen_free_null", "arm_3_dw_rot0_k1", "isakbaeva_c1", 9110),
    }
    assert {
        index: DESIGN.matrix_coordinate(DESIGN.MATRIX[index])
        for index in expected_points
    } == expected_points


def test_matrix_run_ids_and_coordinates_are_unique() -> None:
    run_ids = [DESIGN.run_id_for_cell(cell) for cell in DESIGN.MATRIX]
    coordinates = [DESIGN.matrix_coordinate(cell) for cell in DESIGN.MATRIX]
    assert len(run_ids) == len(set(run_ids)) == 296
    assert len(coordinates) == len(set(coordinates)) == 296
    for index, cell in enumerate(DESIGN.MATRIX):
        assert DESIGN.cell_for_index(index) is cell


def test_campaign_spec_parseable_and_runtime_image_pins() -> None:
    loader = importlib.machinery.SourceFileLoader(
        "c5_campaign_launcher", str(REPO / "scripts/campaign"),
    )
    launcher_spec = importlib.util.spec_from_loader(loader.name, loader)
    launcher = importlib.util.module_from_spec(launcher_spec)
    loader.exec_module(launcher)
    directory, spec = launcher._load_spec("noro/c5_confirmatory_n20")
    assert directory == CAMPAIGN_DIR
    launcher._block(spec, "matrix")
    assert spec["name"] == "noro_c5_confirmatory_n20"
    assert spec["pathogen"] == "norovirus"
    assert spec["pathogen_id"] == "norwalk_gi"
    assert spec["bundle"] == "norwalk_only"
    assert spec["queue"] == "picard-campaign-queue"
    assert spec["s3_prefix"] == "campaign/noro_c5_confirmatory_n20/"
    assert spec["resources"] == {"vcpu": "1", "memory": "4096", "shm": 512}
    block = spec["blocks"]["matrix"]
    assert block["seeds"] == list(range(296))
    assert block["prereceipt_canary_sizes"] == [20]
    assert spec["canary"] == {"block": "matrix", "seeds": 20}
    assert block["artifact"] == "c5_cell_{seed:03d}.json"
    assert "p2_4_cell" not in block["artifact"]
    assert block["worker"].endswith("c5_confirmatory_n20/cell.py")
    assert spec["readout"].endswith("c5_confirmatory_n20/reduce.py")
    assert spec["image_tag"] == WAVE3_IMAGE_TAG
    assert spec["image_digest"] == WAVE3_IMAGE_DIGEST
    assert spec["engine_git_sha"] == WAVE3_ENGINE_GIT_SHA
    assert spec["engine_tree_sha256"] == WAVE3_RUNTIME_TREE_SHA256
    assert spec["require_image_digest"] is True
    assert "lifecycle_status" not in spec
    assert "execution_lock" not in spec


def test_cell_build_spec_static_wiring_for_each_canary_cohort() -> None:
    expectations = {
        0: (8105, "classic_cruise_1900", 168, 1910, 0.0, 1, 3),
        5: (8105, "classic_cruise_1900", 168, 1910, 0.0, 1, 1),
        10: (1021, "mega_cruise_5000", 168, 7000, 0.1, 0, 3),
        12: (9101, "classic_cruise_1900", 168, 1910, 0.0, 0, 3),
    }
    for index, (seed, platform, epochs, agents, prevalence, explicit_count, emesis_k) in expectations.items():
        spec = CELL.build_spec(
            DESIGN.cell_for_index(index), REPO / "nonexistent.line_list.json", None,
        )
        assert spec["run"]["random_seed"] == seed
        assert spec["run"]["num_epochs"] == epochs
        assert spec["catalog"] == {
            "platform_id": platform,
            "pathogen_bundle_id": "norwalk_only",
        }
        overrides = spec["config_overrides"]
        assert overrides["ship_graph"]["num_agents"] == agents
        assert overrides["agent_behavior"]["dining_rotation_probability"] == 0.0
        transmission = overrides["transmission"]
        assert transmission["sanitary_visit_mode"] == "dwell_weighted"
        assert transmission["emesis_detectable_min_episodes"] == emesis_k
        assert transmission["common_source"]["provisioned_source"]["prevalence_scale"] == prevalence
        initiation = overrides["initiation"]
        assert initiation["boarding"] == {"enabled": False}
        assert len(initiation.get("explicit_seeds", [])) == explicit_count
        if explicit_count:
            assert initiation["explicit_seeds"][0]["count"] == 5
            assert initiation["explicit_seeds"][0]["role"] == "passenger"
    wiring_cell = DESIGN.cell_for_index(0)
    assert CELL.build_spec(wiring_cell, REPO / "x.line_list.json", 1)["run"]["num_epochs"] == 1
    assert CELL.build_spec(wiring_cell, REPO / "x.line_list.json", 0)["run"]["num_epochs"] == 0


def test_evidence_zip_members_include_preflight_output_contract(tmp_path: Path) -> None:
    members = CELL._evidence_zip_members(
        {"run": {"num_epochs": 1}},
        {"timeseries": [{"epoch": 0}]},
        {"clinical_cases": []},
        {"cabin_roster": [], "onset_provenance": {"cases": []}},
    )
    zip_path = CELL.write_run_zip(tmp_path, "c5", "synthetic", {"summary": True}, members)
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
    assert {"run_spec.json", "summary.json", "timeseries.json"} <= names
    assert json.loads(members["run_spec.json"])["run"]["num_epochs"] == 1
    assert json.loads(members["timeseries.json"])[0]["epoch"] == 0
    assert "sentinel_line_list.json" in members
    assert "cabin_roster.json" in members
    assert "onset_provenance.json" in members


def test_entry_hook_maps_array_token_to_matrix_index_not_biological_seed() -> None:
    out_dir = REPO / "out" / "c5-test"
    command, artifact, extra = ENTRY.build_argv(
        types.SimpleNamespace(), {"worker": "campaigns/noro/c5_confirmatory_n20/cell.py"}, 17, out_dir,
    )
    assert command[command.index("--matrix-index") + 1] == "17"
    assert artifact == out_dir / "c5_cell_017.json"
    assert len(extra) == 1
    assert extra[0].name == f"{DESIGN.run_id_for_cell(DESIGN.cell_for_index(17))}.zip"
    assert DESIGN.cell_for_index(17)["seed"] == 9101


def test_moratorium_execution_lock_and_holdout_flags() -> None:
    assert DESIGN.EXECUTION_LOCK == {
        "status": "design_frozen_no_cells_executed",
        "adv048_execution_blocked": True,
        "image_digest_pin_required_before_submission": True,
        "engine_git_sha_pin_required_before_submission": True,
        "docker_or_ecr_execution_image_built": False,
        "aws_batch_submission_performed": False,
    }
    assert all(value is False for value in DESIGN.HOLDOUT_PROTECTIONS.values())


def test_exact_binomial_and_upper_bound_reference_values() -> None:
    assert REDUCE.exact_binomial_upper_tail(5, 20, 0.25) == pytest.approx(0.5851584974698198)
    assert REDUCE.exact_binomial_upper_tail(8, 20, 0.25) == pytest.approx(0.10181185692272265)
    assert REDUCE.exact_binomial_upper_tail(10, 20, 0.25) == pytest.approx(0.01386441694376117)
    assert REDUCE.one_sided_binomial_upper_bound(0, 40) == pytest.approx(0.07215752450551455)
    assert REDUCE.one_sided_binomial_upper_bound(1, 40) == pytest.approx(0.11318836094473754)
    assert REDUCE.one_sided_binomial_upper_bound(40, 40) == 1.0


def test_holm_adjustment_is_monotone_and_familywise() -> None:
    assert REDUCE.holm_adjust({"a": 0.01, "b": 0.04}) == {"a": 0.02, "b": 0.04}
    assert REDUCE.holm_adjust({"a": 0.03, "b": 0.04}) == {"a": 0.06, "b": 0.06}
    with pytest.raises(ValueError, match="p-value"):
        REDUCE.holm_adjust({"a": -0.01})


def test_c3_exact_binomial_holm_gate_behavior() -> None:
    rows_by_arm = {}
    for arm_id, took_off in (("arm_1_dw_rot0_k3", 10), ("arm_3_dw_rot0_k1", 5)):
        rows = []
        for idx in range(20):
            rows.append({
                "cohort_type": "nonfood_primary",
                "hull_label": DESIGN.EXPLORER_HULL_LABEL,
                "epidemic_took_off": idx < took_off,
            })
        rows_by_arm[arm_id] = rows
    gates = REDUCE._evaluate_c3_family(rows_by_arm)
    arm1 = gates["arm_1_dw_rot0_k3"]
    arm3 = gates["arm_3_dw_rot0_k1"]
    assert arm1["took_off_count"] == 10
    assert arm1["takeoff_rate"] == pytest.approx(0.5)
    assert arm1["clopper_pearson_ci95"][0] == pytest.approx(0.27195784956079183)
    assert arm1["clopper_pearson_ci95"][1] == pytest.approx(0.7280421504392081)
    assert arm1["exact_binomial_p_one_sided"] == pytest.approx(0.01386441694376117)
    assert arm1["holm_adjusted_p"] == pytest.approx(2 * 0.01386441694376117)
    assert arm1["pass"] is True
    assert arm3["exact_binomial_p_one_sided"] == pytest.approx(0.5851584974698198)
    assert arm3["holm_adjusted_p"] == pytest.approx(0.5851584974698198)
    assert arm3["pass"] is False


def test_reducer_validate_complete_accepts_synthetic_positive_set() -> None:
    cells = _synthetic_cells()
    assert len(cells) == 296
    assert all(set(payload["row"]) == set(DESIGN.SCHEMA_COLUMNS) for payload in cells.values())
    assert REDUCE.validate_complete(cells) == []


def test_reducer_validate_complete_rejects_missing_and_wrong_run_id() -> None:
    missing = _synthetic_cells()
    missing.pop(295)
    errors = REDUCE.validate_complete(missing)
    assert any("expected exactly 296" in error for error in errors)
    assert any("missing matrix indexes" in error for error in errors)

    wrong_id = _synthetic_cells()
    wrong_id[0]["row"]["run_id"] = "not-the-frozen-run-id"
    errors = REDUCE.validate_complete(wrong_id)
    assert any("index 0 run_id mismatch" in error for error in errors)
    assert any("unexpected run ids" in error for error in errors)
    assert any("absent run ids" in error for error in errors)


def test_reducer_synthetic_positive_gates_pass_per_arm() -> None:
    gates = REDUCE.evaluate_gates(_synthetic_cells())
    assert set(gates["arms"]) == {"arm_1_dw_rot0_k3", "arm_3_dw_rot0_k1"}
    for arm in gates["arms"].values():
        assert arm["rows"] == 148
        assert arm["all_scientific_pass"] is True
        assert arm["all_safety_pass"] is True
        assert arm["all_eight_pass"] is True
        c6 = arm["safety"]["c6_pathogen_free_stoplight_zero_event_screen"]
        assert c6["null_voyages"] == 40
        assert c6["family_events"] == 0
        assert c6["family_event_rate_upper95_one_sided_exact"] == pytest.approx(0.07215752450551455)


def test_expedition_and_food_outputs_are_diagnostics_not_selection_gates() -> None:
    gates = REDUCE.evaluate_gates(_synthetic_cells())
    arm = gates["arms"]["arm_1_dw_rot0_k3"]
    fleet = arm["scientific"]["c2_a5_fleet_passenger_median"]
    assert fleet["posted_rows"] == 60
    expedition = arm["diagnostics"]["expedition_reference"]
    assert expedition["provenance_badge"] == "Fleet Expedition Reference"
    assert "not_in_legacy_fleet_gate" in expedition["selection"]
    assert expedition["rows"] == 20
    food = arm["diagnostics"]["food_only_parity"]
    assert food["rows"] == 8
    assert food["expected_rows"] == 8
    assert food["selection"] == "diagnostic_only_not_a_gate"
    assert "route_count_flush_aerosol" in food["route_share_decomposition"]["dominant_route_shares"]
    assert food["a3_runtime_median"] is not None


def test_reducer_negative_sukhrie_unknown_or_edge_gap_fails_c5() -> None:
    cells = _synthetic_cells()
    active_index = next(
        index for index, payload in cells.items()
        if payload["row"]["cohort_type"] != "pathogen_free_null"
    )
    cells[active_index]["row"]["sukhrie_sec_unknown"] = 1
    gates = REDUCE.evaluate_gates(cells)
    arm_id = cells[active_index]["row"]["arm_id"]
    c5 = gates["arms"][arm_id]["scientific"]["c5_sukhrie_conservation_and_ratio"]
    assert c5["pass"] is False

    cells = _synthetic_cells()
    cells[active_index]["row"]["sukhrie_total_human_secondaries"] += 1
    gates = REDUCE.evaluate_gates(cells)
    c5 = gates["arms"][arm_id]["scientific"]["c5_sukhrie_conservation_and_ratio"]
    assert c5["secondary_edge_accounting"]["conserved"] is False
    assert c5["pass"] is False


def test_reducer_negative_unmeasurable_sukhrie_ratio_fails_closed() -> None:
    cells = _synthetic_cells()
    for payload in cells.values():
        if payload["row"]["cohort_type"] == "food_only_parity":
            payload["row"]["sukhrie_r_asym_over_r_sym"] = None
    gates = REDUCE.evaluate_gates(cells)
    for arm in gates["arms"].values():
        c5 = arm["scientific"]["c5_sukhrie_conservation_and_ratio"]
        assert c5["food_median_r_asym_over_r_sym"] is None
        assert c5["cohort_ratios_measurable"] is False
        assert c5["pass"] is False


def test_c6_is_per_arm_never_pooled_and_one_event_fails_only_that_arm() -> None:
    cells = _synthetic_cells()
    null_index = next(
        index for index, payload in cells.items()
        if payload["row"]["cohort_type"] == "pathogen_free_null"
        and payload["row"]["arm_id"] == "arm_1_dw_rot0_k3"
    )
    cells[null_index]["row"]["stoplight_alert_fired"] = True
    gates = REDUCE.evaluate_gates(cells)
    arm1 = gates["arms"]["arm_1_dw_rot0_k3"]["safety"]["c6_pathogen_free_stoplight_zero_event_screen"]
    arm3 = gates["arms"]["arm_3_dw_rot0_k1"]["safety"]["c6_pathogen_free_stoplight_zero_event_screen"]
    assert arm1["family_events"] == 1
    assert arm1["alert_voyages"] == 1
    assert arm1["pass"] is False
    assert arm1["family_event_rate_upper95_one_sided_exact"] == pytest.approx(0.11318836094473754)
    assert arm3["family_events"] == 0
    assert arm3["pass"] is True
    assert "zero-event operational screen" in arm1["language_note"]
    assert "do not statistically prove FWER < 1%" in arm1["language_note"]


def test_canary_validator_accepts_mixed_cohort_shape_on_synthetic_rows() -> None:
    canary = {
        index: copy.deepcopy(payload)
        for index, payload in _synthetic_cells().items()
        if index < 20
    }
    errors, warnings, nondegenerate = VALIDATE.validate_cells(canary, 20)
    assert errors == []
    assert warnings == []
    assert nondegenerate is True


def test_canary_validator_rejects_short_wiring_artifact_as_full_voyage() -> None:
    canary = {
        index: copy.deepcopy(payload)
        for index, payload in _synthetic_cells().items()
        if index < 20
    }
    canary[0]["row"]["num_epochs"] = 1
    canary[0]["diagnostics"]["vsp_731_audit"]["audit_epochs"] = 1
    errors, _, _ = VALIDATE.validate_cells(canary, 20)
    assert any("index 0: missing or incomplete vsp_731_audit witness" in error for error in errors)

    cells = _synthetic_cells()
    cells[0]["row"]["num_epochs"] = 1
    cells[0]["diagnostics"]["vsp_731_audit"]["audit_epochs"] = 1
    errors = REDUCE.validate_complete(cells)
    assert any("index 0 missing or incomplete vsp_731_audit witness" in error for error in errors)


def test_canary_validator_checks_artifact_execution_provenance_against_pins() -> None:
    canary = {
        index: copy.deepcopy(payload)
        for index, payload in _synthetic_cells().items()
        if index < 20
    }
    digest = "sha256:" + "a" * 64
    engine_sha = "b" * 40
    for payload in canary.values():
        payload["execution_provenance"] = {
            "campaign_image_digest": digest,
            "engine_git_sha": engine_sha,
        }
    errors, _, _ = VALIDATE.validate_cells(
        canary, 20, expected_image_digest=digest, expected_engine_git_sha=engine_sha,
    )
    assert errors == []

    stale_image = copy.deepcopy(canary)
    stale_image[0]["execution_provenance"]["campaign_image_digest"] = "sha256:" + "c" * 64
    errors, _, _ = VALIDATE.validate_cells(
        stale_image, 20, expected_image_digest=digest, expected_engine_git_sha=engine_sha,
    )
    assert any("index 0: artifact image digest" in error for error in errors)

    stale_source = copy.deepcopy(canary)
    stale_source[0]["execution_provenance"]["engine_git_sha"] = "d" * 40
    errors, _, _ = VALIDATE.validate_cells(
        stale_source, 20, expected_image_digest=digest, expected_engine_git_sha=engine_sha,
    )
    assert any("index 0: artifact engine git sha" in error for error in errors)


def _write_cells(directory: Path, cells: dict[int, dict[str, Any]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for index, payload in cells.items():
        (directory / f"c5_cell_{index:03d}.json").write_text(
            json.dumps(payload), encoding="utf-8",
        )


def test_reduce_end_to_end_synthetic_positive_and_exact_count_negative(tmp_path: Path) -> None:
    input_dir = tmp_path / "artifacts"
    output_dir = tmp_path / "reduced"
    cells = _synthetic_cells()
    _write_cells(input_dir, cells)
    payload = REDUCE.reduce(input_dir, output_dir)
    assert payload["schema"] == REDUCE.GATE_SCHEMA
    assert payload["matrix_cells"] == 296
    assert (output_dir / "run_summary.csv").is_file()
    assert len((output_dir / "run_summary.csv").read_text(encoding="utf-8").splitlines()) == 297
    assert (output_dir / "gate_evaluation.json").is_file()
    assert all(
        arm["all_eight_pass"] is True
        for arm in payload["gates"]["arms"].values()
    )

    incomplete_dir = tmp_path / "incomplete"
    incomplete = dict(cells)
    incomplete.pop(295)
    _write_cells(incomplete_dir, incomplete)
    with pytest.raises(ValueError, match="expected exactly 296"):
        REDUCE.reduce(incomplete_dir, tmp_path / "incomplete_out")


def test_load_artifacts_rejects_duplicate_matrix_index(tmp_path: Path) -> None:
    payload = _synthetic_payload(0, DESIGN.MATRIX[0])
    (tmp_path / "c5_cell_000.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "c5_cell_duplicate.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate matrix index 0"):
        REDUCE.load_artifacts(tmp_path)
