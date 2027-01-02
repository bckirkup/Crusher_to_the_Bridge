"""Tests for PR #1686 observational telemetry amendment & 24-cell ablation campaign."""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_prec11_v3_ablation_v1"

from engines import mechanistic_telemetry as mt  # noqa: E402
from engines import transmission_core as tc_mod  # noqa: E402
from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    evaluate_option_a_food_contract,
    row_has_non_operating_ablation,
)
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.launch_gate import (  # noqa: E402
    run_tier1_manifest_gate,
    run_tier2_preflight_gate,
    run_tier15_anticheat_gate,
)
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402


def _load_campaign_module(filename: str, mod_name: str) -> Any:
    if str(CAMPAIGN_DIR) not in sys.path:
        sys.path.insert(0, str(CAMPAIGN_DIR))
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    path = CAMPAIGN_DIR / filename
    spec = importlib.util.spec_from_file_location(mod_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module


def _load_all_campaign_modules() -> tuple[Any, Any, Any, Any]:
    design = _load_campaign_module("design.py", "noro_regime1_prec11_v3_ablation_v1_design")
    cell_mod = _load_campaign_module("cell.py", "noro_regime1_prec11_v3_ablation_v1_cell_test")
    val_mod = _load_campaign_module("validate.py", "noro_regime1_prec11_v3_ablation_v1_validate")
    red_mod = _load_campaign_module("reduce.py", "noro_regime1_prec11_v3_ablation_v1_reduce")
    return design, cell_mod, val_mod, red_mod


# ---------------------------------------------------------------------------
# 1. Unit tests for mechanistic_telemetry.py (parsing, compartments, roles, occupancy)
# ---------------------------------------------------------------------------


def test_parse_diagnostic_ablations_defaults_and_strict_validation() -> None:
    cfg = mt.parse_diagnostic_ablations(None)
    assert cfg.non_operating_disable_secondary_transmission is False
    assert cfg.non_operating_unity_disinfection_zero_refuge is False
    assert cfg.any_active is False
    assert cfg.to_witness()["operating_gate_eligible"] is True

    active = mt.parse_diagnostic_ablations(
        {
            "diagnostic_ablations": {
                "non_operating_disable_secondary_transmission": True,
                "non_operating_unity_disinfection_zero_refuge": False,
            },
        },
    )
    assert active.any_active is True
    assert active.to_witness()["operating_gate_eligible"] is False

    with pytest.raises(ValueError, match="unknown"):
        mt.parse_diagnostic_ablations({"diagnostic_ablations": {"unknown_flag": True}})

    with pytest.raises(ValueError, match="must be a boolean"):
        mt.parse_diagnostic_ablations(
            {"diagnostic_ablations": {"non_operating_disable_secondary_transmission": 1}},
        )


def test_surface_compartment_and_role_cascade_conservation() -> None:
    tel = mt.init_secondary_cascade_telemetry()
    tel["total_secondary_events"] = 3
    tel["total_fomite_flush_events"] = 2

    mt.accumulate_secondary_role_and_day(
        tel,
        day_index=3,
        in_day3_6=True,
        pathway_family="fomite",
        susceptible_role="crew",
        source_role="passenger",
    )
    mt.accumulate_secondary_role_and_day(
        tel,
        day_index=4,
        in_day3_6=True,
        pathway_family="flush_aerosol",
        susceptible_role="passenger",
        source_role="unattributed",
    )
    mt.accumulate_secondary_role_and_day(
        tel,
        day_index=2,
        in_day3_6=False,
        pathway_family="direct_contact",
        susceptible_role="crew",
        source_role="crew",
    )
    mt.accumulate_fomite_surface_compartment(
        tel,
        pathway_family="fomite",
        in_day3_6=True,
        zone_group="crew_mess_galley_workservice",
        outbreak_state_key="outbreak_alert",
        compartment_doses={"uncleaned_refuge": 0.42, "outbreak_extra": 0.21, "routine_cleanable": 0.37},
    )
    mt.accumulate_fomite_surface_compartment(
        tel,
        pathway_family="flush_aerosol",
        in_day3_6=True,
        zone_group="public_restroom",
        outbreak_state_key="routine_only",
        compartment_doses=None,
    )

    assert tel["by_role_pair"]["passenger->crew"]["total"] == 1
    assert tel["by_role_pair"]["unattributed->passenger"]["total"] == 1
    assert tel["by_role_pair"]["crew->crew"]["total"] == 1
    assert sum(v["total"] for v in tel["by_role_pair"].values()) == 3
    assert sum(v["total"] for v in tel["by_susceptible_role"].values()) == 3
    assert tel["by_day"]["3"]["by_role_pair"]["passenger->crew"] == 1
    assert tel["by_surface_compartment"]["uncleaned_refuge"]["total"] == 1
    assert tel["by_surface_compartment"]["non_surface_flush_aerosol"]["total"] == 1
    assert sum(v["total"] for v in tel["by_surface_compartment"].values()) == 2
    assert sum(v["total"] for v in tel["by_surface_compartment_dose_weighted"].values()) == pytest.approx(2.0)
    assert tel["by_surface_compartment_dose_weighted"]["uncleaned_refuge"]["total"] == pytest.approx(0.42)


def test_zone_occupancy_person_time_conservation_and_sanitary_visits() -> None:
    class _FakeAgent:
        def __init__(self, agent_id: int, role: str, loc: str, ashore: bool = False) -> None:
            self.agent_id = agent_id
            self.role = role
            self.current_location = loc
            self.ashore = ashore

        def has_departed(self, _epoch: int) -> bool:
            return False

    agents = [
        _FakeAgent(1, "passenger", "Dining_MDR_1"),
        _FakeAgent(2, "crew", "Galley_Main"),
        _FakeAgent(3, "passenger", "Isolated_In_Quarters"),
        _FakeAgent(4, "passenger", "Cabin_101"),
    ]
    hub_map = {"Dining_MDR_1": "dining_mdr", "Galley_Main": "galley", "Cabin_101": "cabin_passenger"}
    tel = mt.init_zone_occupancy_person_time_telemetry()
    mt.accumulate_epoch_zone_occupancy(
        tel,
        epoch=5,
        hours_per_epoch=1.0,
        agents=agents,
        caregiver_absorbed_ids=frozenset({4}),
        resolve_hub=lambda z: hub_map.get(z, "public"),
        resolve_zone_type=lambda z: hub_map.get(z, "public"),
    )
    mt.accumulate_sanitary_visit_person_time(
        tel,
        role="passenger",
        venue_zone="Restroom_Deck4",
        spatial_hub="sanitary_passenger",
        zone_type="sanitary",
        dwell_seconds=180.0,
    )

    assert tel["total_agent_person_hours"] == pytest.approx(4.0)
    assert tel["onboard_person_hours"] == pytest.approx(2.0)
    assert tel["off_floor_person_hours"] == pytest.approx(2.0)
    assert tel["by_zone_group"]["dining_buffet_mdr_specialty"]["passenger"] == pytest.approx(1.0)
    assert tel["by_zone_group"]["crew_mess_galley_workservice"]["crew"] == pytest.approx(1.0)
    assert tel["off_floor_by_status"]["Isolated_In_Quarters"]["passenger"] == pytest.approx(1.0)
    assert tel["off_floor_by_status"]["caregiver_absorbed"]["passenger"] == pytest.approx(1.0)
    assert tel["sanitary_visits"]["by_role_visits"]["passenger"] == 1
    assert tel["sanitary_visits"]["by_role_person_hours"]["passenger"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# 2. Baseline observational parity test (zero RNG drift & identical outcomes)
# ---------------------------------------------------------------------------


def _run_expedition_baseline_probe(epochs: int = 36) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    _, cell_mod, _, _ = _load_all_campaign_modules()
    design = _load_campaign_module("design.py", "noro_regime1_prec11_v3_ablation_v1_design")
    exp_cell = copy.deepcopy(design.MATRIX[0])
    exp_cell["hull"] = {
        "hull_label": "expedition_cruise_450",
        "platform_id": "expedition_cruise_450",
        "provenance_badge": "Fleet Expedition Reference",
        "passengers": 300,
        "crew": 150,
        "epochs": epochs,
    }
    with tempfile.TemporaryDirectory(dir=REPO_ROOT, prefix=".obs_parity_") as tmp:
        ll_path = Path(tmp) / "ll.json"
        spec = cell_mod.build_spec(exp_cell, ll_path, epochs_override=epochs)
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            sim.run()
        ll = json.loads(ll_path.read_text(encoding="utf-8"))
        engine_rng_state = copy.deepcopy(sim.engine.rng.bit_generator.state)
        tx_rng_state = copy.deepcopy(sim.tx_core.rng.bit_generator.state)
        outcomes = {
            "infected_ids": sorted(
                a.agent_id for a in sim.engine.agents if getattr(a, "ever_infected", False)
            ),
            "ill_ids": sorted(
                a.agent_id for a in sim.engine.agents if getattr(a, "ever_ill", False)
            ),
            "line_list": ll,
            "cs_infections": int(sim.tx_core.common_source_telemetry.get("infections", 0)),
            "sec_total": int(
                sim.tx_core.secondary_fomite_cascade_telemetry.get("total_secondary_events", 0),
            ),
            "fomite_total": int(
                sim.tx_core.secondary_fomite_cascade_telemetry.get("total_fomite_flush_events", 0),
            ),
        }
        return outcomes, engine_rng_state, tx_rng_state


def test_baseline_observational_telemetry_zero_rng_drift_and_outcome_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Observational telemetry hooks consume zero RNG and preserve bit-exact outcomes."""
    with_telemetry, eng_state_on, tx_state_on = _run_expedition_baseline_probe(epochs=36)
    assert with_telemetry["cs_infections"] > 0

    def _noop(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(tc_mod, "accumulate_epoch_zone_occupancy", _noop)
    monkeypatch.setattr(tc_mod, "accumulate_sanitary_visit_person_time", _noop)
    monkeypatch.setattr(tc_mod, "accumulate_secondary_role_and_day", _noop)
    monkeypatch.setattr(tc_mod, "accumulate_fomite_surface_compartment", _noop)

    without_telemetry, eng_state_off, tx_state_off = _run_expedition_baseline_probe(epochs=36)

    assert with_telemetry == without_telemetry
    assert eng_state_on == eng_state_off
    assert tx_state_on == tx_state_off


# ---------------------------------------------------------------------------
# 3. Operating-gate fail-closed firewall tests
# ---------------------------------------------------------------------------


def test_option_a_food_contract_fails_closed_on_non_operating_ablated_rows() -> None:
    clean_row = {
        "stratum": "salad_leaf",
        "hull_label": "explorer_seas_06",
        "vsp_posted": False,
        "pax_reported_ar": 0.01,
        "crew_reported_ar": 0.002,
        "food3_primary_food_onsets": 100,
        "food3_day0_2_food_onsets": 90,
        "food3_day0_2_food_share": 0.90,
        "food3_secondary_nonfood_onsets": 10,
        "common_source_infections": 100,
        "fomite_infections": 10,
        "total_infected": 110,
        "route_parity_ok": True,
        "route_parity_dropped_events": 0,
        "operating_gate_eligible": True,
    }
    ablated_row = {
        **clean_row,
        "non_operating_disable_secondary_transmission": True,
        "any_non_operating_ablation": True,
        "operating_gate_eligible": False,
    }
    assert row_has_non_operating_ablation(clean_row) is False
    assert row_has_non_operating_ablation(ablated_row) is True

    result = evaluate_option_a_food_contract(
        [ablated_row],
        unconditional_posting_estimate=None,
    )
    assert result["pass"] is False
    assert result["checks"]["no_non_operating_ablations"] is False


# ---------------------------------------------------------------------------
# 4. Campaign matrix, pin-lock, short-epoch smoke, validator, reducer & gates
# ---------------------------------------------------------------------------


def test_campaign_matrix_and_execution_pin_lock_contract() -> None:
    design, _, _, _ = _load_all_campaign_modules()
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    manifest = json.loads((CAMPAIGN_DIR / "manifest.json").read_text(encoding="utf-8"))

    assert len(design.MATRIX) == 24
    assert len(design.block_seed_indexes()["food_mechanistic_ablation"]) == 12
    assert len(design.block_seed_indexes()["renewal_founder_ablation"]) == 12
    assert isinstance(spec["image_digest"], str)
    assert spec["image_digest"].startswith("sha256:")
    assert isinstance(spec["engine_git_sha"], str)
    assert len(spec["engine_git_sha"]) == 40
    assert isinstance(spec["engine_tree_sha256"], str)
    assert len(spec["engine_tree_sha256"]) == 64
    assert spec["require_image_digest"] is True
    assert spec["require_engine_tree_sha256"] is True
    assert spec["execution_lock"]["production_fanout_authorized"] is False
    assert spec["execution_lock"]["authorized_single_child_canaries"]["food_mechanistic_ablation"] == [0]
    assert spec["execution_lock"]["authorized_single_child_canaries"]["renewal_founder_ablation"] == [0]
    assert spec["governance"]["aws_submission_authorized_by_this_declaration"] is False
    assert spec["governance"]["production_fanout_authorized_by_this_declaration"] is False
    assert manifest["governance"]["stage2b_authorized"] is False

    for block_name in spec["blocks"]:
        pinned_t1 = run_tier1_manifest_gate(
            spec, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT,
        )
        assert pinned_t1.passed is True
        unpinned = copy.deepcopy(spec)
        unpinned["image_digest"] = None
        unpinned["engine_git_sha"] = None
        unpinned["engine_tree_sha256"] = None
        unpinned_t1 = run_tier1_manifest_gate(
            unpinned, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT,
        )
        assert unpinned_t1.passed is False
        failed_names = [c.name for c in unpinned_t1.checks if not c.passed]
        assert failed_names == ["manifest_pins"]


def test_pinned_copy_passes_tier1_tier15_tier2_launch_gates() -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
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


def test_short_epoch_cell_smoke_validator_and_reducer_end_to_end(tmp_path: Path) -> None:
    _, _, val_mod, red_mod = _load_all_campaign_modules()
    smoke_indexes = (0, 1, 2, 12, 13)
    for idx in smoke_indexes:
        res = subprocess.run(
            [
                sys.executable,
                str(CAMPAIGN_DIR / "cell.py"),
                "--matrix-index",
                str(idx),
                "--out",
                str(tmp_path),
                "--epochs",
                "4",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, res.stderr

    # Verify renewal pair (12 vs 13) keeps identical passenger founder IDs and zeros crew founders
    p12 = json.loads((tmp_path / "r1prec11v3_ablation_cell_012.json").read_text(encoding="utf-8"))
    p13 = json.loads((tmp_path / "r1prec11v3_ablation_cell_013.json").read_text(encoding="utf-8"))
    b12 = p12["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
    b13 = p13["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
    pax12 = sorted(h["agent_id"] for h in b12["host_draw_witness"] if h["role"] == "passenger")
    pax13 = sorted(h["agent_id"] for h in b13["host_draw_witness"] if h["role"] == "passenger")
    crew12 = [h for h in b12["host_draw_witness"] if h["role"] == "crew"]
    crew13 = [h for h in b13["host_draw_witness"] if h["role"] == "crew"]
    assert pax12 == pax13
    assert len(crew12) > 0
    assert len(crew13) == 0

    # Validate subset via validate.py
    val_report = val_mod.validate_directory(tmp_path, expected_indexes=smoke_indexes)
    assert val_report["valid"] is True
    assert val_report["errors"] == []

    # Fault injection: duplicate scientific payload replay must fail closed
    cells_loaded = val_mod.load_artifact_directory(tmp_path)
    dup_cells = {0: cells_loaded[0], 3: copy.deepcopy(cells_loaded[0])}
    dup_report = val_mod.validate_cells(dup_cells, expected_indexes=(0, 3))
    assert dup_report["valid"] is False
    assert len(dup_report["duplicate_payload_groups"]) == 1

    # Reduce subset and verify JSON, CSV, and Markdown attribution tables
    out_dir = tmp_path / "reduced"
    report = red_mod.reduce_directory(tmp_path, out_dir, expected_indexes=smoke_indexes)
    assert report["validation"]["valid"] is True
    assert report["stage2b_authorized"] is False
    assert report["operating_gate_firewall"]["ablated_food_rows_rejected_by_option_a"] is True
    assert len(report["food_mechanistic_pairs"]) == 1
    assert len(report["renewal_founder_pairs"]) == 1
    assert len(report["food_treatment_summary"]) == 6
    assert len(report["food_ablation_effect_summary"]) == 2
    assert len(report["renewal_treatment_summary"]) == 2
    assert len(report["renewal_founder_effect_summary"]) == 1
    assert len(report["zone_occupancy_summary"]) > 0

    summaries_by_idx = {
        idx: red_mod._extract_cell_summary(cells_loaded[idx])
        for idx in smoke_indexes
    }
    food_summaries = [copy.deepcopy(summaries_by_idx[idx]) for idx in (0, 1, 2)]
    unmatched_food = copy.deepcopy(food_summaries[0])
    unmatched_food["pair_id"] = "food_pair_unmatched_baseline_only"
    food_summaries.append(unmatched_food)
    food_effects = red_mod._build_food_effect_summary(food_summaries)
    explorer_effect = next(row for row in food_effects if row["scope"] == "explorer_seas_06")
    assert explorer_effect["n_matched_pairs"] == 1
    assert explorer_effect["baseline"]["n_cells"] == 1

    renewal_summaries = [copy.deepcopy(summaries_by_idx[idx]) for idx in (12, 13)]
    unmatched_renewal = copy.deepcopy(renewal_summaries[0])
    unmatched_renewal["pair_id"] = "renewal_pair_unmatched_crew_inclusive_only"
    renewal_effects = red_mod._build_renewal_effect_summary([*renewal_summaries, unmatched_renewal])
    assert len(renewal_effects) == 1
    assert renewal_effects[0]["n_matched_pairs"] == 1
    assert renewal_effects[0]["renewal_crew_inclusive"]["n_cells"] == 1
    mismatched_renewal = copy.deepcopy(renewal_summaries)
    mismatched_renewal[1]["pair_id"] = "renewal_pair_without_matching_treatment"
    assert red_mod._build_renewal_effect_summary(mismatched_renewal) == []
    assert all("treatment_id" in row for row in report["zone_occupancy_summary"])
    first_outbreak = report["cells"][0]["surface_compartments_by_outbreak_state"]["outbreak_active"]
    assert set(first_outbreak["counts"]) == set(first_outbreak["shares"])
    assert sum(first_outbreak["counts"].values()) == first_outbreak["total"]
    first_treatment = report["food_treatment_summary"][0]
    assert math.isclose(
        sum(first_treatment["surface_compartment_dose_weighted_totals"].values()),
        float(first_treatment["route_count_fomite_plus_flush"]),
        rel_tol=0.0,
        abs_tol=1e-6,
    )
    if first_treatment["positive_receipt_rows"] > 0:
        assert math.isclose(
            first_treatment["conditional_posting_rate"],
            first_treatment["strict_passenger_posted_rows"] / first_treatment["positive_receipt_rows"],
            rel_tol=0.0,
            abs_tol=1e-12,
        )
    md_text = (out_dir / red_mod.REPORT_MD_NAME).read_text(encoding="utf-8")
    assert "Food Leg: Primary vs. Cascade Posting and ADV-148 Refuge Attribution" in md_text
    assert "Renewal Leg: Founder Composition and Passenger-to-Crew Bridging" in md_text
    assert "Zone Occupancy Person-Time" in md_text
    assert (out_dir / red_mod.SUMMARY_JSON_NAME).stat().st_size > 0
    assert (out_dir / red_mod.SUMMARY_CSV_NAME).stat().st_size > 0
    csv_header = (out_dir / red_mod.SUMMARY_CSV_NAME).read_text(encoding="utf-8").splitlines()[0]
    assert "food_receipt_conditioned" in csv_header
    smoke_cli_out = tmp_path / "reduced_smoke_cli"
    smoke_rc = red_mod.main([
        "--input-dir",
        str(tmp_path),
        "--output-dir",
        str(smoke_cli_out),
        "--smoke-sample",
    ])
    assert smoke_rc == 0
    assert (smoke_cli_out / red_mod.SUMMARY_JSON_NAME).stat().st_size > 0
    assert math.isinf(red_mod.compute_a5_row({"pax_reported_ar": 0.05, "crew_reported_ar": 0.0}))

    renewal_cli_out = tmp_path / "reduced_renewal_cli"
    renewal_rc = red_mod.main([
        "--input-dir",
        str(tmp_path),
        "--output-dir",
        str(renewal_cli_out),
        "--block",
        "renewal_founder_ablation",
        "--smoke-sample",
    ])
    assert renewal_rc == 0
    renewal_report = json.loads((renewal_cli_out / red_mod.SUMMARY_JSON_NAME).read_text(encoding="utf-8"))
    assert renewal_report["validation"]["observed_indexes"] == [12, 13]
    assert {cell["leg"] for cell in renewal_report["cells"]} == {"renewal_founder_ablation"}
    assert renewal_report["food_treatment_summary"] == []

    contaminated_dir = tmp_path / "contaminated"
    contaminated_dir.mkdir()
    valid_payload = json.loads((tmp_path / "r1prec11v3_ablation_cell_012.json").read_text(encoding="utf-8"))
    (contaminated_dir / "r1prec11v3_ablation_cell_012.json").write_text(
        json.dumps(valid_payload),
        encoding="utf-8",
    )
    invalid_payload = copy.deepcopy(valid_payload)
    invalid_payload["matrix_index"] = 99
    (contaminated_dir / "r1prec11v3_ablation_cell_099.json").write_text(
        json.dumps(invalid_payload),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="out-of-range matrix indexes"):
        red_mod.reduce_directory(
            contaminated_dir,
            tmp_path / "contaminated_reduced",
            expected_indexes=[12, 13],
            allow_partial=True,
        )


def test_reduce_rejects_empty_partial_input(tmp_path: Path) -> None:
    _, _, _, red = _load_all_campaign_modules()
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="no ablation cell artifacts"):
        red.reduce_directory(empty_dir, tmp_path / "out", allow_partial=True)


def test_live_food_ablations_primary_only_and_unity_disinfection() -> None:
    design, cell_mod, _, _ = _load_all_campaign_modules()
    exp_hull = {
        "hull_label": "expedition_cruise_450",
        "platform_id": "expedition_cruise_450",
        "provenance_badge": "Fleet Expedition Reference",
        "passengers": 300,
        "crew": 150,
        "epochs": 48,
    }
    results: dict[str, dict[str, Any]] = {}
    for idx in (0, 1, 2):
        cell = copy.deepcopy(design.MATRIX[idx])
        cell["hull"] = exp_hull
        with tempfile.TemporaryDirectory(dir=REPO_ROOT, prefix=".food_abl_") as tmp:
            spec = cell_mod.build_spec(cell, Path(tmp) / "ll.json", epochs_override=48)
            with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
                sim = ShipSimulation(picard_spec, display=False)
                sim.initialize()
                sim.run()
            results[cell["treatment_id"]] = {
                "cs": int(sim.tx_core.common_source_telemetry.get("infections", 0)),
                "sf": copy.deepcopy(sim.tx_core.secondary_fomite_cascade_telemetry),
                "witness": sim.tx_core.diagnostic_ablation_witness(),
            }

    base = results["baseline_full_cascade"]
    prim = results["ablation_primary_only"]
    unit = results["ablation_unity_disinfection_zero_refuge"]

    assert base["cs"] > 0
    assert base["sf"]["total_secondary_events"] > 0
    assert base["witness"]["operating_gate_eligible"] is True

    assert prim["cs"] > 0
    assert prim["sf"]["total_secondary_events"] == 0
    assert prim["sf"]["total_fomite_flush_events"] == 0
    assert prim["witness"]["operating_gate_eligible"] is False

    assert unit["cs"] > 0
    assert unit["witness"]["operating_gate_eligible"] is False
    unit_comp = unit["sf"]["by_surface_compartment"]
    unit_dw = unit["sf"]["by_surface_compartment_dose_weighted"]
    assert int((unit_comp.get("uncleaned_refuge") or {}).get("total", 0)) == 0
    assert float((unit_dw.get("uncleaned_refuge") or {}).get("total", 0.0)) == pytest.approx(0.0)
def test_reduce_renders_infinite_a5_ratio_cleanly_in_markdown(tmp_path: Path) -> None:
    """Sanitized '+inf'/'-inf' and float inf A5 ratios render cleanly in Markdown."""
    _, _, _, red = _load_all_campaign_modules()
    assert red._fmt_float("+inf", 3) == "+inf"
    assert red._fmt_float("-inf", 3) == "-inf"
    assert red._fmt_float(math.inf, 3) == "+inf"
    assert red._fmt_float(-math.inf, 3) == "-inf"
    assert red._fmt_float(math.nan, 3) == "NA"
    assert red._fmt_float(None, 3) == "NA"
    assert red._fmt_float("2.5", 3) == "2.500"

    in_dir = tmp_path / "artifacts"
    in_dir.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            sys.executable,
            str(CAMPAIGN_DIR / "cell.py"),
            "--matrix-index",
            "13",
            "--out",
            str(in_dir),
            "--epochs",
            "4",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr

    art_path = in_dir / "r1prec11v3_ablation_cell_013.json"
    payload = json.loads(art_path.read_text(encoding="utf-8"))
    payload["row"]["pax_reported_ar"] = 0.025
    payload["row"]["crew_reported_ar"] = 0.0
    payload["row"]["a5_posted"] = None
    art_path.write_text(json.dumps(payload), encoding="utf-8")

    out_dir = tmp_path / "reduced"
    report = red.reduce_directory(in_dir, out_dir, expected_indexes=[13])
    assert report["cells"][0]["a5_ratio"] == "+inf"
    md_text = (out_dir / red.REPORT_MD_NAME).read_text(encoding="utf-8")
    assert "| +inf |" in md_text
