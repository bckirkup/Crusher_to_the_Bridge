"""C5-S0B tests for norovirus gate integrity, live VSP 7.3.1 telemetry, and MIDRS/A7c/A5 scorers.

Covers Gate IDs:
- ADV-087: live runtime ``vsp_731_violations`` & ``surveillance_strategy``, fail-closed C7,
  positive/negative sanitary crossover controls, and AST hard-gate lint (``scripts/gate_integrity_guard.py``).
- ADV-088: expanded Gate C6 asserting < 1% FWER across ALL THREE stoplight tiers
  (ALERT, AMBER, RED), verified on read-only ``docs/norovirus/run_summary.csv`` and synthetic controls.
- ADV-090 / ADV-019 / ADV-080: passenger-only ``A5_posted`` and ``a7c()`` (zero crew-only leaks),
  robust median ``A5_posted`` gating, C4 Isakbaeva SAR alignment (Day-5 cabinmate OR strictly unscored),
  restored ``GPD_CHECK_RATIO_BOUNDS = (0.90, 1.10)``, and ``3-21 d`` pure-pax MIDRS numerator
  reconciliation (150 vs 152 vs 161).
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
P2_4_DIR = REPO_ROOT / "campaigns" / "noro" / "p2_4_single_operating_point_reverify"
if str(P2_4_DIR) not in sys.path:
    sys.path.insert(0, str(P2_4_DIR))

import cell as p2_4_cell  # noqa: E402
import reduce as p2_4_reduce  # noqa: E402
import report as p2_4_report  # noqa: E402
import validate as p2_4_validate  # noqa: E402
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from scripts import gate_integrity_guard  # noqa: E402
from telemetry_buffer.observation_model import era_joint_scoring as joint  # noqa: E402
from telemetry_buffer.observation_model import midrs_incidence_targets as midrs  # noqa: E402
from telemetry_buffer.observation_model import score_anchors  # noqa: E402
from telemetry_buffer.observation_model import vsp_class_era_scoring as vsp  # noqa: E402
from telemetry_buffer.observation_model import vsp_discontinuity_analysis as vda  # noqa: E402
from telemetry_buffer.observation_model.era_configuration_sets import swept_lever_names  # noqa: E402
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402

RUN_SUMMARY_CSV = REPO_ROOT / "docs" / "norovirus" / "run_summary.csv"
PRE_COORDS = {"hvac.filter_efficiency": 0.5}
POST_COORDS = {name: 0.5 for name in swept_lever_names("post")}


def _synthetic_p2_4_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run_id": "nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s9001",
        "arm_id": "arm_1_dw_rot0_k3",
        "cohort_type": "nonfood_explicit5",
        "hull_label": "explorer_seas_06",
        "platform_id": "explorer_seas_06",
        "provenance_badge": "reconstructed",
        "pathogen": "norovirus",
        "pathogen_id": "norwalk_gi",
        "seed": 9001,
        "num_epochs": 168,
        "surveillance_strategy": "cascade_mpx",
        "dose_adjustment": 7.57,
        "vsp_lockdown_threshold": 0.03,
        "sanitary_visit_mode": "deck_weighted",
        "dining_rotation_probability": 0.0,
        "emesis_detectable_min_episodes": 3,
        "prevalence_scale": 0.0,
        "outbreak_occurred": True,
        "vsp_posted": True,
        "epidemic_took_off": True,
        "first_vsp_epoch": 60,
        "max_trigger_status": "ALERT",
        "final_trigger_status": "ALERT",
        "n_pax": 3000,
        "n_crew": 1100,
        "n_hotel_stewards": 100,
        "ever_infected": 200,
        "ever_infected_pax": 180,
        "ever_infected_crew": 20,
        "ever_ill": 160,
        "ever_ill_pax": 145,
        "ever_ill_crew": 15,
        "reported_total": 145,
        "reported_pax": 135,
        "reported_crew": 10,
        "pax_reported_ar": 0.045,
        "crew_reported_ar": 0.015,
        "a2_onboard_presentation": 0.80,
        "a5_posted": 3.0,
        "a5_raw": 3.0,
        "gi_onsets_day7_pax": 145,
        "gi_onsets_day7_crew": 15,
        "infirmary_ex_decl_pax": 130,
        "infirmary_crew": 10,
        "recon_ok": True,
        "cabinmate_sar_strict_temporal": 0.20,
        "cabinmate_sar_any_additional": 0.25,
        "strict_secondary_cases": 20,
        "strict_at_risk_cabinmates": 100,
        "affected_multi_berth_cabins": 50,
        "sukhrie_r_sym": 1.2,
        "sukhrie_r_asym": 0.3,
        "sukhrie_r_asym_over_r_sym": 0.25,
        "sukhrie_within_upper_bound": True,
        "sukhrie_sec_sym": 100,
        "sukhrie_sec_asym_only": 10,
        "sukhrie_sec_recovered_shedding": 5,
        "sukhrie_sec_unknown": 0,
        "sukhrie_sym_hosts": 80,
        "sukhrie_asym_hosts": 20,
        "galley_crew_cabin_deliveries": 0,
        "galley_crew_emesis_cleanups": 0,
        "service_deliveries": 10,
        "cleanup_steward_responses": 10,
        "cs_objects_count": 0,
        "food_dominant_infections": 0,
        "fomite_dominant_infections": 80,
        "direct_contact_dominant_infections": 60,
        "caregiver_dominant_infections": 5,
        "aerosol_dominant_infections": 5,
        "stoplight_alert_fired": False,
        "stoplight_syndromic_amber_fired": False,
        "stoplight_syndromic_red_fired": False,
        "stoplight_env_amber_or_red_fired": False,
        "stoplight_clinical_amber_or_red_fired": False,
        "stoplight_amber_fired": False,
        "stoplight_red_fired": False,
        "vsp_731_violations": 0,
        "wall_clock_s": 1.0,
    }
    row.update(overrides)
    return row


def _audited_cell(
    matrix_index: int,
    row: dict[str, Any],
    *,
    audit_epochs: int | None = None,
    audit_violations: int | None = None,
) -> dict[str, Any]:
    return {
        "matrix_index": matrix_index,
        "row": row,
        "diagnostics": {
            "vsp_731_audit": {
                "audit_epochs": row["num_epochs"] if audit_epochs is None else audit_epochs,
                "violations": row["vsp_731_violations"] if audit_violations is None else audit_violations,
                "sample_events": [],
            },
        },
    }


def _era_row(
    *,
    era: str,
    run_id: str,
    pax_rate: float,
    crew_rate: float,
    dose: float = 1.0,
    hull: str = "classic_cruise_1900",
    passenger_complement: int = 1350,
    voyage_days: float = 7.0,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "hull": hull,
        "strategy": "syndromic",
        "era": era,
        "era_coordinates": dict(PRE_COORDS if era == "pre" else POST_COORDS),
        "dose_adjustment": dose,
        "sick_call_probability": 1.0,
        "took_off": True,
        "voyage_days": voyage_days,
        "passenger_complement": passenger_complement,
        "crew_complement": 650,
        "A1_ever_ill_passenger": max(pax_rate, 0.05),
        "infection_attack_rate_passenger": max(pax_rate, 0.06),
        "infection_attack_rate_crew": max(crew_rate, 0.03),
        "ever_ill_attack_rate_crew": max(crew_rate, 0.02),
        "A2_ill_per_infected": 0.75,
        "A3_reported_per_symptomatic": 0.90,
        "A5_passenger_crew_ratio": pax_rate / crew_rate if crew_rate > 0 else None,
        "reported_case_attack_rate_passenger": pax_rate,
        "reported_case_attack_rate_crew": crew_rate,
        "vsp_trigger_epoch": 24 if (pax_rate >= 0.03 or crew_rate >= 0.03) else None,
        "_source_path": f"{run_id}.zip",
    }


# ---------------------------------------------------------------------------
# ADV-087: Live vsp_731_violations telemetry, surveillance_strategy, C7 fail-closed, AST guard
# ---------------------------------------------------------------------------


def test_vsp_731_positive_and_negative_controls_and_c7_fail_closed() -> None:
    """ADV-087: sanitary crossover injects vsp_731_violations > 0 and fails Gate C7; clean run passes."""
    zone_metadata = {
        "Pax_Head_D5": {"zone_function": "sanitary_passenger"},
        "Crew_Head_D1": {"zone_function": "sanitary_crew"},
        "Med_Head_D1": {"zone_function": "sanitary_medical"},
        "Cabin_D5": {"zone_function": "cabin_passenger"},
    }
    agents = [
        SimpleNamespace(agent_id=10, role="crew", current_location="Crew_Head_D1"),
        SimpleNamespace(agent_id=20, role="passenger", current_location="Pax_Head_D5"),
        SimpleNamespace(agent_id=30, role="crew", current_location="Med_Head_D1"),
    ]
    work = SimpleNamespace(epoch=1, state=SimpleNamespace(trigger_status="BASELINE"), stoplights={})

    # Negative control: role-compliant visits + medical restroom access produce 0 violations.
    clean_sim = SimpleNamespace(
        tx_core=SimpleNamespace(
            zone_metadata=zone_metadata,
            _sanitary_visits={10: ["Crew_Head_D1"], 20: ["Pax_Head_D5"], 30: ["Med_Head_D1"]},
            _sanitary_stool_venues={"norwalk_gi": {20: "Pax_Head_D5"}},
        ),
        engine=SimpleNamespace(agents=agents),
    )
    clean_watch = p2_4_cell.StoplightWatch()
    clean_watch.observe(clean_sim, work)
    assert clean_watch.sanitary_audit_epochs == 1
    assert clean_watch.vsp_731_violations == 0

    clean_cells = {
        0: _audited_cell(0, _synthetic_p2_4_row(vsp_731_violations=clean_watch.vsp_731_violations)),
        1: _audited_cell(1, _synthetic_p2_4_row(cohort_type="pathogen_free_fwer", vsp_731_violations=0)),
    }
    clean_gates = p2_4_reduce.evaluate_gates(clean_cells)
    clean_c7 = clean_gates["arms"]["arm_1_dw_rot0_k3"]["safety"]["c7_vsp_731_violations"]
    assert clean_c7["total"] == 0
    assert clean_c7["missing_or_invalid"] == 0
    assert clean_c7["audited_rows"] == 2
    assert clean_c7["unaudited_rows"] == 0
    assert clean_c7["status"] == "verified_pass"
    assert clean_c7["pass"] is True

    # Historical/unaudited zero rows (no audit witness, partial epochs, or mismatched count) must fail closed.
    no_witness_cells = {
        0: {"matrix_index": 0, "row": _synthetic_p2_4_row(vsp_731_violations=0)},
        1: _audited_cell(1, _synthetic_p2_4_row(cohort_type="pathogen_free_fwer", vsp_731_violations=0)),
    }
    no_witness_c7 = p2_4_reduce.evaluate_gates(no_witness_cells)["arms"]["arm_1_dw_rot0_k3"]["safety"]["c7_vsp_731_violations"]
    assert no_witness_c7["total"] == 0
    assert no_witness_c7["audited_rows"] == 1
    assert no_witness_c7["unaudited_rows"] == 1
    assert no_witness_c7["status"] == "unverified_missing_audit_witness"
    assert no_witness_c7["pass"] is False

    partial_epoch_cells = copy.deepcopy(clean_cells)
    partial_epoch_cells[0]["diagnostics"]["vsp_731_audit"]["audit_epochs"] = 167
    partial_c7 = p2_4_reduce.evaluate_gates(partial_epoch_cells)["arms"]["arm_1_dw_rot0_k3"]["safety"]["c7_vsp_731_violations"]
    assert partial_c7["unaudited_rows"] == 1
    assert partial_c7["status"] == "unverified_missing_audit_witness"
    assert partial_c7["pass"] is False

    mismatched_cells = copy.deepcopy(clean_cells)
    mismatched_cells[0]["diagnostics"]["vsp_731_audit"]["violations"] = 1
    mismatch_c7 = p2_4_reduce.evaluate_gates(mismatched_cells)["arms"]["arm_1_dw_rot0_k3"]["safety"]["c7_vsp_731_violations"]
    assert mismatch_c7["unaudited_rows"] == 1
    assert mismatch_c7["status"] == "unverified_missing_audit_witness"
    assert mismatch_c7["pass"] is False

    # Positive control: inject crew in sanitary_passenger + passenger in sanitary_crew + stool + location.
    crossover_agents = [
        SimpleNamespace(agent_id=10, role="crew", current_location="Cabin_D5"),
        SimpleNamespace(agent_id=20, role="passenger", current_location="Crew_Head_D1"),
        SimpleNamespace(agent_id=30, role="crew", current_location="Pax_Head_D5"),
    ]
    crossover_sim = SimpleNamespace(
        tx_core=SimpleNamespace(
            zone_metadata=zone_metadata,
            _sanitary_visits={10: ["Pax_Head_D5"]},
            _sanitary_stool_venues={"norwalk_gi": {20: "Crew_Head_D1"}},
        ),
        engine=SimpleNamespace(agents=crossover_agents),
    )
    bad_watch = p2_4_cell.StoplightWatch()
    bad_watch.observe(crossover_sim, work)
    # 3 distinct crossovers: agent 10 visit -> Pax_Head_D5, agent 20 stool -> Crew_Head_D1
    # (agent 20 current_location deduplicated with stool on same epoch/venue), agent 30 location -> Pax_Head_D5.
    assert bad_watch.vsp_731_violations == 3
    assert len(bad_watch.vsp_731_violation_events) == 3

    bad_cells = copy.deepcopy(clean_cells)
    bad_cells[0]["row"]["vsp_731_violations"] = bad_watch.vsp_731_violations
    bad_cells[0]["diagnostics"]["vsp_731_audit"]["violations"] = bad_watch.vsp_731_violations
    bad_gates = p2_4_reduce.evaluate_gates(bad_cells)
    bad_c7 = bad_gates["arms"]["arm_1_dw_rot0_k3"]["safety"]["c7_vsp_731_violations"]
    assert bad_c7["total"] == 3
    assert bad_c7["status"] == "failed_violations"
    assert bad_c7["pass"] is False

    # Fail-closed checks: missing, None, blank, bool, or negative vsp_731_violations fail Gate C7.
    for invalid_val in (None, "", False, True, -1, 1.5):
        invalid_cells = copy.deepcopy(clean_cells)
        invalid_cells[0]["row"]["vsp_731_violations"] = invalid_val
        inv_gates = p2_4_reduce.evaluate_gates(invalid_cells)
        inv_c7 = inv_gates["arms"]["arm_1_dw_rot0_k3"]["safety"]["c7_vsp_731_violations"]
        assert inv_c7["missing_or_invalid"] == 1
        assert inv_c7["pass"] is False


def test_live_runtime_short_run_emits_live_surveillance_strategy_and_zero_vsp_731(tmp_path: Path) -> None:
    """ADV-087 live negative control: 2-epoch ShipSimulation reports cascade_mpx and 0 VSP 7.3.1 violations."""
    cell_spec = p2_4_cell.cell_for_index(4)  # arm_1_dw_rot0_k3, classic_cruise_1900, nonfood_explicit5
    line_list = tmp_path / "line_list.json"
    spec = p2_4_cell.build_spec(cell_spec, line_list, epochs_override=2)
    spec["run"].pop("sentinel_line_list", None)
    watch = p2_4_cell.StoplightWatch()
    with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
        sim = ShipSimulation(picard_spec, display=False)
        sim.initialize()
        witness = p2_4_cell._resolved_config_witness(sim, cell_spec)
        assert witness["surveillance_strategy"] == "cascade_mpx"
        assert witness["surveillance_strategy"] != "syndromic_shipped"
        sim.epoch_observer = watch.observe
        sim.run()
    assert watch.sanitary_audit_epochs == 2
    assert watch.vsp_731_violations == 0


def test_resolve_surveillance_strategy_covers_all_manifest_modes() -> None:
    """ADV-087: _resolve_surveillance_strategy reflects live runtime config across all 6 modes."""
    assert p2_4_cell._resolve_surveillance_strategy(
        {"diagnostic_cascade": {"enabled": True, "config_path": "data/config/diagnostic_cascade_multiplex.json"}},
    ) == "cascade_mpx"
    assert p2_4_cell._resolve_surveillance_strategy(
        {"diagnostic_cascade": {"enabled": True, "config_path": "data/config/diagnostic_cascade.json"}},
    ) == "cascade"
    assert p2_4_cell._resolve_surveillance_strategy(
        {"diagnostic_cascade": {"enabled": False}, "syndromic": {"sick_call_probability": 0.4}},
    ) == "syndromic"
    assert p2_4_cell._resolve_surveillance_strategy(
        {
            "diagnostic_cascade": {"enabled": False},
            "syndromic": {"sick_call_probability": 0.0},
            "observation": {"enabled": True},
        },
    ) == "none"
    assert p2_4_cell._resolve_surveillance_strategy(
        {
            "diagnostic_cascade": {"enabled": False},
            "syndromic": {"sick_call_probability": 0.0},
            "observation": {"enabled": False},
            "wearable_monitoring": {"enabled": True},
        },
    ) == "none_env"
    assert p2_4_cell._resolve_surveillance_strategy(
        {
            "diagnostic_cascade": {"enabled": False},
            "syndromic": {"sick_call_probability": 0.0},
            "observation": {"enabled": False},
            "wearable_monitoring": {"enabled": False},
            "ship_graph": {"counter_confinement_enabled": False},
        },
    ) == "none_true"


def test_ast_gate_integrity_guard_positive_negative_and_repo_campaigns() -> None:
    """ADV-087: AST hard-gate lint rejects constant-zero/pass literals and passes clean campaigns/."""
    bad_source = """
def emit(watch):
    row = {
        "vsp_731_violations": 0,
        "pass": True,
        "stoplight_alert_fired": False,
    }
    alt = dict(vsp_731_violations=0.0, all_eight_pass=True)
    row["galley_crew_cabin_deliveries"] = 0
    return row, alt
"""
    findings = gate_integrity_guard.check_source(bad_source, Path("synthetic_bad.py"))
    rules = [f.rule for f in findings]
    assert rules.count("GATE001") == 3
    assert rules.count("GATE002") == 2
    assert rules.count("GATE003") == 1

    good_source = """
def emit(watch, total):
    row = {
        "vsp_731_violations": int(watch.vsp_731_violations),
        "pass": total == 0,
        "stoplight_alert_fired": bool(watch.alert),
        "day5_cabinmate_or_scored": False,
    }
    return row
"""
    assert gate_integrity_guard.check_source(good_source, Path("synthetic_good.py")) == []

    # Entire campaigns/ tree must have zero hard-gate literal violations.
    repo_findings = gate_integrity_guard.check_paths([REPO_ROOT / "campaigns"])
    assert repo_findings == [], [f.render() for f in repo_findings]


def test_validate_cells_rejects_missing_vsp_731_violations() -> None:
    """validate.py enforces non-negative integer vsp_731_violations fail-closed."""
    design = p2_4_cell.cell_for_index(0)
    bad_payload = {
        "schema": "crusher/p2-4-noro-cell/v1",
        "matrix_index": 0,
        "cell": {
            "cohort_type": design["cohort_type"],
            "seed": int(design["seed"]),
            "arm_id": design["arm"]["arm_id"],
            "hull_label": design["hull"]["hull_label"],
        },
        "config_witness": {"surveillance_strategy": "cascade_mpx"},
        "row": _synthetic_p2_4_row(
            run_id=p2_4_reduce.run_id_for_cell(design),
            cohort_type=design["cohort_type"],
            seed=int(design["seed"]),
            arm_id=design["arm"]["arm_id"],
            hull_label=design["hull"]["hull_label"],
            vsp_731_violations=None,
        ),
    }
    errors, _warnings, _nondeg = p2_4_validate.validate_cells({0: bad_payload}, expected_count=1)
    assert any("vsp_731_violations" in err for err in errors)

    # Zero violations without diagnostics.vsp_731_audit must also be rejected fail-closed.
    unaudited_payload = copy.deepcopy(bad_payload)
    unaudited_payload["row"]["vsp_731_violations"] = 0
    errors_u, _w, _n = p2_4_validate.validate_cells({0: unaudited_payload}, expected_count=1)
    assert any("vsp_731_audit" in err for err in errors_u)
    assert any("vsp_731_audit" in err for err in p2_4_reduce.validate_complete({0: unaudited_payload}, expected=1))

    # With a complete per-epoch audit witness, cell validation passes cleanly.
    audited_payload = copy.deepcopy(unaudited_payload)
    audited_payload["diagnostics"] = {
        "vsp_731_audit": {"audit_epochs": 168, "violations": 0, "sample_events": []},
    }
    errors_ok, _w2, _n2 = p2_4_validate.validate_cells({0: audited_payload}, expected_count=1)
    assert errors_ok == []
    assert p2_4_reduce.validate_complete({0: audited_payload}, expected=1) == []


# ---------------------------------------------------------------------------
# ADV-088 & ADV-090: Read-only run_summary.csv verification + C6 / C2 / C4 controls
# ---------------------------------------------------------------------------


def test_readonly_run_summary_rescoring_c6_c2_c4() -> None:
    """Verify ADV-088 (expanded C6) and ADV-090 (pax-only C2, C4 alignment) on read-only run_summary.csv."""
    assert RUN_SUMMARY_CSV.is_file()
    cells = p2_4_reduce.load_csv_cells(RUN_SUMMARY_CSV)
    assert len(cells) == 400

    # Confirm 5/219 crew-only postings including s8114 exist in the committed receipt.
    rows = [cells[i]["row"] for i in sorted(cells)]
    vsp_posted_rows = [r for r in rows if r["vsp_posted"] is True]
    crew_only_rows = [r for r in vsp_posted_rows if (r["pax_reported_ar"] or 0.0) < 0.03]
    assert len(vsp_posted_rows) == 219
    assert len(crew_only_rows) == 5
    assert any(
        r["run_id"] == "nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8114"
        for r in crew_only_rows
    )

    gates = p2_4_reduce.evaluate_gates(cells)
    arm1 = gates["arms"]["arm_1_dw_rot0_k3"]

    # ADV-088: Expanded C6 fails because AMBER (40/40) and RED (40/40) fire on pathogen-free voyages.
    c6 = arm1["safety"]["c6_pathogen_free_stoplight_fwer"]
    assert c6["n"] == 40
    assert c6["tiers_checked"] == ["ALERT", "AMBER", "RED"]
    assert c6["alerts"] == 0
    assert c6["amber"] == 40
    assert c6["red"] == 40
    assert c6["rate"] == pytest.approx(0.0)
    assert c6["amber_rate"] == pytest.approx(1.0)
    assert c6["red_rate"] == pytest.approx(1.0)
    assert c6["pass"] is False

    # ADV-090: Passenger-only filtering drops s8114 on arm_1 Explorer (k=4), exposing arithmetic mean 4.649 FAIL.
    c2_exp = arm1["c2_explorer_a5"]
    assert c2_exp["estimator"] == "median"
    assert c2_exp["posted_rows"] == 4
    assert c2_exp["crew_only_excluded"] == 1
    assert c2_exp["mean_a5_posted"] == pytest.approx(4.649236, abs=1e-4)
    assert c2_exp["mean_a5_posted"] > 4.5
    assert c2_exp["median_a5_posted"] == pytest.approx(4.094800, abs=1e-4)
    assert c2_exp["pooled_a5_posted"] == pytest.approx(3.672626, abs=1e-4)
    assert c2_exp["pass"] is True

    # ADV-090: Gate C4 uses pre-registered median (0.080128 FAIL < 0.10), pooled as diagnostic, Day-5 OR unscored.
    c4 = arm1["c4_isakbaeva_cabinmate_sar"]
    assert c4["estimator"] == "median"
    assert c4["day5_cabinmate_or_scored"] is False
    assert c4["median"] == pytest.approx(0.080128, abs=1e-5)
    assert c4["pooled"] == pytest.approx(222 / 1744, abs=1e-5)
    assert c4["pass"] is False

    # Legacy CSV lacks live diagnostics.vsp_731_audit witness -> C7 fails closed as unverified.
    assert gates["schema"] == "crusher/p2-4-gate-evaluation/v2"
    c7 = arm1["safety"]["c7_vsp_731_violations"]
    assert c7["total"] == 0
    assert c7["audited_rows"] == 0
    assert c7["unaudited_rows"] == 400
    assert c7["status"] == "unverified_missing_audit_witness"
    assert c7["pass"] is False

    # Report gate_matrix aligns C2, C4, 3-tier C6, and unaudited C7 with reduce.py.
    md = p2_4_report.gate_matrix({"gates": gates})
    assert "ALERT 0/40; AMBER 40/40; RED 40/40 FAIL" in md
    assert "0 (unverified: 400 unaudited) FAIL" in md
    assert "median 0.0801 (pooled 0.1273) FAIL" in md
    assert "Explorer med 4.095 (k=4, mean 4.649)" in md


def test_report_rejects_stale_v1_or_mismatched_c6_receipts() -> None:
    """report.py rejects stale v1 or ALERT-only receipts and C6/CSV count mismatches."""
    cells = p2_4_reduce.load_csv_cells(RUN_SUMMARY_CSV)
    gates = p2_4_reduce.evaluate_gates(cells)

    # Stale v1 receipt schema must fail fast instead of rendering legacy counts.
    stale_v1 = copy.deepcopy(gates)
    stale_v1["schema"] = "crusher/p2-4-gate-evaluation/v1"
    with pytest.raises(ValueError, match="stale or unsupported gate receipt schema"):
        p2_4_report.gate_matrix({"gates": stale_v1})

    # Stale ALERT-only C6 block (missing all-channel amber/red tiers) must fail fast.
    stale_c6 = copy.deepcopy(gates)
    arm1_c6 = stale_c6["arms"]["arm_1_dw_rot0_k3"]["safety"]["c6_pathogen_free_stoplight_fwer"]
    arm1_c6["tiers_checked"] = ["ALERT"]
    arm1_c6.pop("amber")
    with pytest.raises(ValueError, match="stale C6 gate block"):
        p2_4_report.gate_matrix({"gates": stale_c6})

    # Cross-check against run_summary.csv rejects C6 count drift.
    csv_rows = [
        {
            "cohort_type": cells[i]["row"]["cohort_type"],
            "stoplight_alert_fired": str(cells[i]["row"]["stoplight_alert_fired"]),
            "stoplight_amber_fired": str(cells[i]["row"]["stoplight_amber_fired"]),
            "stoplight_red_fired": str(cells[i]["row"]["stoplight_red_fired"]),
        }
        for i in sorted(cells)
    ]
    p2_4_report._validate_gate_receipt({"gates": gates}, csv_rows)

    drifted = copy.deepcopy(gates)
    drifted["arms"]["arm_1_dw_rot0_k3"]["safety"]["c6_pathogen_free_stoplight_fwer"]["amber"] = 0
    with pytest.raises(ValueError, match="C6 receipt mismatch"):
        p2_4_report._validate_gate_receipt({"gates": drifted}, csv_rows)


def test_c6_expanded_three_tier_positive_and_negative_controls() -> None:
    """ADV-088: C6 passes iff ALERT, AMBER, and RED are all < 1% (n > 0); any tier >= 1% fails."""
    clean_nulls = [
        _synthetic_p2_4_row(
            cohort_type="pathogen_free_fwer",
            stoplight_alert_fired=False,
            stoplight_amber_fired=False,
            stoplight_red_fired=False,
        )
        for _ in range(100)
    ]
    res_clean = p2_4_reduce._evaluate_c6_stoplight_fwer(clean_nulls)
    assert res_clean["pass"] is True
    assert res_clean["rate"] == pytest.approx(0.0)
    assert res_clean["amber_rate"] == pytest.approx(0.0)
    assert res_clean["red_rate"] == pytest.approx(0.0)

    # Empty null cohort fails closed.
    assert p2_4_reduce._evaluate_c6_stoplight_fwer([])["pass"] is False

    # Firing 1/100 (1.0% >= 0.01) on ANY individual tier must fail C6.
    for tier_key in ("stoplight_alert_fired", "stoplight_amber_fired", "stoplight_red_fired"):
        tier_rows = copy.deepcopy(clean_nulls)
        tier_rows[0][tier_key] = True
        res = p2_4_reduce._evaluate_c6_stoplight_fwer(tier_rows)
        assert res["pass"] is False, f"C6 should fail when {tier_key} fires at 1.0%"


def test_c2_a5_robust_median_and_crew_only_exclusion_controls() -> None:
    """ADV-090: C2 excludes crew-only postings and uses robust median immune to heavy-tailed spikes."""
    # Heavy-tailed k=5 passenger-posted set: mean=5.6 (would false-fail) vs median=3.3 (passes [2.5, 4.5]).
    pax_rows = [
        _synthetic_p2_4_row(
            hull_label="explorer_seas_06",
            vsp_posted=True,
            pax_reported_ar=ar,
            crew_reported_ar=ar / a5,
            a5_posted=a5,
            a5_raw=a5,
        )
        for ar, a5 in [(0.06, 3.1), (0.06, 3.2), (0.06, 3.3), (0.06, 3.4), (0.06, 15.0)]
    ]
    # Add 5 extreme crew-only rows with bogus a5_posted=0.1 that must be completely excluded.
    crew_only = [
        _synthetic_p2_4_row(
            hull_label="explorer_seas_06",
            vsp_posted=True,
            pax_reported_ar=0.004,
            crew_reported_ar=0.04,
            a5_posted=0.1,
            a5_raw=0.1,
        )
        for _ in range(5)
    ]
    gate = p2_4_reduce._a5_gate(pax_rows + crew_only, {"explorer_seas_06"})
    assert gate["posted_rows"] == 5
    assert gate["crew_only_excluded"] == 5
    assert gate["mean_a5_posted"] == pytest.approx(5.6)
    assert gate["median_a5_posted"] == pytest.approx(3.3)
    assert gate["pass"] is True

    # Negative control: median outside [2.5, 4.5] fails C2 even if crew-only rows sit inside [2.5, 4.5].
    high_pax = [
        _synthetic_p2_4_row(
            hull_label="explorer_seas_06",
            vsp_posted=True,
            pax_reported_ar=0.06,
            crew_reported_ar=0.01,
            a5_posted=6.0,
            a5_raw=6.0,
        )
        for _ in range(4)
    ]
    bad_gate = p2_4_reduce._a5_gate(high_pax + crew_only, {"explorer_seas_06"})
    assert bad_gate["posted_rows"] == 4
    assert bad_gate["median_a5_posted"] == pytest.approx(6.0)
    assert bad_gate["pass"] is False


# ---------------------------------------------------------------------------
# ADV-090 / ADV-080 / ADV-019: Passenger-only a7c(), GPD bounds (0.90, 1.10), MIDRS 150/152/161
# ---------------------------------------------------------------------------


def test_era_joint_a7c_strictly_passenger_only_and_enforces_n10() -> None:
    """ADV-090 / ADV-080: a7c() and score_discontinuity() drop crew-only leaks and require n>=10."""
    pre_pax = [
        _era_row(era="pre", run_id=f"pre-{i}", pax_rate=0.08, crew_rate=0.025)
        for i in range(12)
    ]
    post_pax = [
        _era_row(era="post", run_id=f"post-{i}", pax_rate=0.056, crew_rate=0.025)
        for i in range(12)
    ]
    crew_only_pre = [
        _era_row(era="pre", run_id=f"pre-co-{i}", pax_rate=0.005, crew_rate=0.06)
        for i in range(20)
    ]
    crew_only_post = [
        _era_row(era="post", run_id=f"post-co-{i}", pax_rate=0.005, crew_rate=0.09)
        for i in range(20)
    ]

    # Direct a7c() call must be 100% invariant to crew-only rows in either arm.
    clean_val = joint.a7c(pre_pax, post_pax)
    mixed_val = joint.a7c(pre_pax + crew_only_pre, post_pax + crew_only_post)
    assert clean_val == pytest.approx(0.70, rel=1e-9)
    assert mixed_val == pytest.approx(clean_val, rel=1e-12)
    assert joint.a7c(crew_only_pre, post_pax) is None
    assert joint.a7c(pre_pax, crew_only_post) is None

    # Full score_discontinuity(): n_pre >= 10 and n_post >= 10 enforced on passenger-posted rows only.
    fit = joint.CommonDoseFit(doses=(1.0,), cell_verdicts={}, rejected={}, arms_seen=("pre",))
    pts_clean = joint.score_discontinuity(fit, pre_pax, post_pax)
    pts_mixed = joint.score_discontinuity(fit, pre_pax + crew_only_pre, post_pax + crew_only_post)
    assert pts_clean[0].verdict == joint.PASS
    assert pts_mixed[0].verdict == joint.PASS
    assert pts_mixed[0].n_pre_posted == 12
    assert pts_mixed[0].n_post_posted == 12
    assert pts_mixed[0].value == pytest.approx(pts_clean[0].value)
    assert pts_mixed[0].composition_controlled == pytest.approx(pts_clean[0].composition_controlled)

    # Below n=10 passenger-posted (even with 20 crew-only postings) -> INSUFFICIENT_POSTINGS.
    pts_low_post = joint.score_discontinuity(fit, pre_pax, post_pax[:9] + crew_only_post)
    assert pts_low_post[0].n_post_posted == 9
    assert pts_low_post[0].verdict == joint.INSUFFICIENT_POSTINGS

    pts_low_pre = joint.score_discontinuity(fit, pre_pax[:9] + crew_only_pre, post_pax)
    assert pts_low_pre[0].n_pre_posted == 9
    assert pts_low_pre[0].verdict == joint.INSUFFICIENT_POSTINGS


def test_midrs_gpd_bounds_090_110_and_3_21d_pure_pax_reconciliation() -> None:
    """ADV-080 / ADV-019: GPD_CHECK_RATIO_BOUNDS=(0.90, 1.10), 150 pure-pax 3-21d numerator, ordered A9."""
    assert midrs.GPD_CHECK_RATIO_BOUNDS == pytest.approx((0.90, 1.10))

    # Positive controls (inside [0.90, 1.10])
    for modelled in (0.0090, 0.0100, 0.0110):
        g = midrs.gpd_check_level_guard(modelled, 0.0100)
        assert g["extrapolation_licensed"] is True
        assert g["reason"] == "ok"

    # Negative controls (outside [0.90, 1.10], including 0.89 and 1.11 / 1.20 that old (0.5, 2.0) missed)
    for modelled in (0.0089, 0.0111, 0.0120, 0.0200):
        g = midrs.gpd_check_level_guard(modelled, 0.0100)
        assert g["extrapolation_licensed"] is False
        assert g["reason"] == "check_level_miscalibrated"

    # Reconcile vsp_outbreak_series.csv (2006-2019, >=100 pax, pure-norovirus) counts: 161 -> 152 -> 150.
    first, last = vsp.MIDRS_WINDOW
    all_len = [p for p in vsp.load_postings(voyage_days_range=None) if first <= p.year <= last]
    d3_21 = [p for p in vsp.load_postings(voyage_days_range=(3, 21)) if first <= p.year <= last]
    channels = vsp.observed_posting_channels(d3_21)
    assert len(all_len) == 161 == midrs.MIDRS_PASSENGER_OUTBREAKS_POSTED_ALL_LENGTHS
    assert len(d3_21) == 152 == midrs.MIDRS_PASSENGER_OUTBREAKS_POSTED_3_21_DAYS
    assert channels["passenger_only"] == 137
    assert channels["both"] == 13
    assert channels["crew_only"] == 1
    assert channels["neither_at_threshold"] == 1
    assert channels["passenger_only"] + channels["both"] == 150 == midrs.MIDRS_PASSENGER_OUTBREAKS_POSTED

    # Ordered A9 interval (posted=4.0260 < investigated=4.1870) and non-swapped score_anchors ratios.
    a9 = midrs.a9_targets("pre")
    assert a9 is not None
    low, high = a9["fleet"]["interval"]
    assert low < high
    assert low == pytest.approx(a9["fleet"]["posted"])
    assert high == pytest.approx(a9["fleet"]["investigated"])
    assert a9["fleet"]["reconciliation"] == {
        "pure_pax_3_21_days": 150,
        "all_channel_3_21_days": 152,
        "all_lengths": 161,
        "investigated_mmwr": 156,
    }

    # Verify score_anchors._a9_verdict divides by explicit investigated & posted rates (not swapped).
    test_prob = 0.0041
    verdict, ratios = score_anchors._a9_verdict(
        {"A9_posting_probability": test_prob, "A9_eligible_runs": 1000, "A9_posted_eligible": 4},
        "pre",
    )
    assert verdict == "PASS"
    assert ratios["A9_ratio_to_investigated"] == pytest.approx(
        test_prob / (a9["fleet"]["investigated"] / 1000.0),
    )
    assert ratios["A9_ratio_to_posted"] == pytest.approx(
        test_prob / (a9["fleet"]["posted"] / 1000.0),
    )


def test_vsp_discontinuity_passenger_only_noro_alignment() -> None:
    """ADV-090: observed VSP discontinuity report aligns passenger-only norovirus A7c with era_joint_scoring."""
    series_csv = REPO_ROOT / "telemetry_buffer" / "observation_model" / "vsp_outbreak_series.csv"
    outbreaks = vda.load_series(series_csv)
    pre_noro_all = [o for o in outbreaks if o.era == "pre" and o.agent == "norovirus"]
    post_noro_all = [o for o in outbreaks if o.era == "post" and o.agent == "norovirus"]
    pre_noro_pax = vda.passenger_posted_outbreaks(pre_noro_all)
    post_noro_pax = vda.passenger_posted_outbreaks(post_noro_all)

    assert len(pre_noro_pax) == 191
    assert len(post_noro_pax) == 50
    assert len(pre_noro_pax) < len(pre_noro_all)
    assert all(o.pax_rate >= 3.0 for o in pre_noro_pax + post_noro_pax)

    a7c_stat = vda.STATISTICS["A7c_did_pax_over_crew"]
    obs_point = a7c_stat(pre_noro_pax, post_noro_pax)
    assert obs_point == pytest.approx(joint.A7C_PAX_ONLY_NORO_POINT, abs=5e-4)

    pre_large = [o for o in pre_noro_pax if o.pax_total >= vda.LARGE_SHIP_MIN_PAX]
    post_large = [o for o in post_noro_pax if o.pax_total >= vda.LARGE_SHIP_MIN_PAX]
    assert len(pre_large) == 178
    assert len(post_large) == 44
    assert a7c_stat(pre_large, post_large) == pytest.approx(0.693, abs=5e-4)

    md_report = vda.build_report(outbreaks)
    assert "Norovirus-confirmed passenger-posted outbreaks only (pax_rate >= 3%, ADV-090 aligned)" in md_report
    assert "Norovirus-confirmed passenger-posted ships carrying 1000+ passengers" in md_report
    assert "| A7c_did_pax_over_crew | 0.650 | 0.527-0.893 |" in md_report
    assert "| A7c_did_pax_over_crew | 0.693 | 0.523-0.945 |" in md_report

    discont_md = "\n".join(joint._discontinuity_lines([]))
    assert "passenger-posted voyages (pax_rate >= 3%, zero crew-only leaks)" in discont_md
    assert "0.65" in discont_md
    assert "0.527-0.893" in discont_md
    assert "0.523-0.945" in discont_md
