"""Regression tests for Wave 1B SARS-CoV-2 structural repairs (ADV-135 through ADV-139)."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from campaigns.covid.dp_route_decomp_02b_v6.readout import (
    audit_mizumoto_day31_t4 as audit_v6_t4,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (
    audit_mizumoto_day31_t4 as audit_v7_t4,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (
    project_cell_for_memory,
)
from campaigns.covid.dp_union_04.readout import evaluate_rung
from crusher_labs.modalities.syndromic import (
    PCR_SENSITIVITY_MODE_CT_COUPLED,
    SyndromicSurveillance,
    mizumoto_day31_t4_summary,
)
from engines.sim_clock import SimClock
from engines.transmission_core import (
    BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR,
    TransmissionCore,
    _parse_room_air_removal,
)
from picard_framework.analysis.generation_time import (
    aggregate_realized_generation_time,
    extract_cell_realized_generation_time,
)
from picard_framework.simulation.disembarkation import (
    DisembarkationController,
    DisembarkationMilestone,
)
from scripts.extract_realized_generation_time import main as gt_cli_main


def _load_sars_cov2_profile() -> dict:
    raw = json.loads(Path("data/pathogens/active_profiles.json").read_text(encoding="utf-8"))
    return next(p for p in raw["pathogens"] if p.get("pathogen_id") == "sars_cov2_resp")


# ── ADV-136: ct_coupled_probit true host viral-load coupling ─────────────


def test_adv136_ct_coupled_reads_active_or_peak_row_never_inert_eclipse_day() -> None:
    """ct_coupled_probit reads active swab-day or peak row (day -1, idx 4), ignoring inert occ[0]."""
    profile = _load_sars_cov2_profile()
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    surv = SyndromicSurveillance(
        rng=np.random.default_rng(7),
        symptom_severity_profiles={"sars_cov2_resp": profile},
        clock=clock,
        pcr_sensitivity_mode=PCR_SENSITIVITY_MODE_CT_COUPLED,
        pcr_ct_coupled=False,  # Mode alone must activate true viral-load coupling.
    )

    occ_a = [0.99] + [0.50] * 18  # Eclipse day -5 (idx 0) very high (low VL if wrongly read)
    occ_b = [0.01] + [0.50] * 18  # Eclipse day -5 (idx 0) very low (high VL if wrongly read)
    # Peak active row (idx 4, day -1) set to high VL (occ=0.05 -> 1-occ=0.95)
    occ_a[4] = 0.05
    occ_b[4] = 0.05
    # Active day +1 (idx 6) set to low VL (occ=0.95 -> 1-occ=0.05)
    occ_a[6] = 0.95
    occ_b[6] = 0.95

    # Without onset-relative swab day, both read peak active row idx 4 (identical, positive Z).
    z_a_peak = surv._host_viral_load_z(
        {"emission_shape_occurrence": occ_a}, ("sars_cov2_resp", 10),
    )
    z_b_peak = surv._host_viral_load_z(
        {"emission_shape_occurrence": occ_b}, ("sars_cov2_resp", 11),
    )
    assert math.isclose(z_a_peak, z_b_peak, rel_tol=1e-12)
    assert z_a_peak > 1.5

    # On active swab day +1 (idx 6), reads idx 6 (negative Z), still ignoring inert occ[0].
    inf_day1 = {
        "emission_shape_occurrence": occ_a,
        "epochs_since_symptom_onset": int(clock.epochs_for_days(1)),
    }
    z_day1 = surv._host_viral_load_z(inf_day1, ("sars_cov2_resp", 10))
    assert z_day1 < -1.5

    # Marginal calibration check: E[p_host] == s across uniform occurrence draws.
    rng = np.random.default_rng(12345)
    probs = [
        surv._ct_coupled_host_probability(
            0.70,
            {"emission_shape_occurrence": list(rng.random(19))},
            ("sars_cov2_resp", i),
        )
        for i in range(4000)
    ]
    assert abs(float(np.mean(probs)) - 0.70) < 0.015


def test_adv136_shedding_multiplier_fallback_when_no_emission_shape() -> None:
    """Profiles using shedding_variance_log10 couple probit Z monotonically to shedding_multiplier."""
    prof = {"shedding_variance_log10": 0.8, "shedding_multiplier_cap_sigma": 3.0}
    surv = SyndromicSurveillance(
        rng=np.random.default_rng(11),
        symptom_severity_profiles={"path_x": prof},
        clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        pcr_sensitivity_mode=PCR_SENSITIVITY_MODE_CT_COUPLED,
    )
    p_low = surv._ct_coupled_host_probability(0.65, {"shedding_multiplier": 0.1}, ("path_x", 1))
    p_high = surv._ct_coupled_host_probability(0.65, {"shedding_multiplier": 10.0}, ("path_x", 2))
    assert p_high > p_low


# ── ADV-137: Hardened DisembarkationController ───────────────────────────


def test_adv137_coherent_cliques_exclusions_and_fail_closed_crew() -> None:
    """Disembarkation keeps cabin cliques intact, excludes symptomatic/14d-reset, blocks crew."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    day30_epoch = int(clock.epochs_for_days(30))
    day20_epoch = int(clock.epochs_for_days(20))  # 10 days prior (< 14d reset)
    day10_epoch = int(clock.epochs_for_days(10))  # 20 days prior (>= 14d reset, expired)

    # Cabin A (1, 2): healthy cleared pair -> eligible
    # Cabin B (3, 4): agent 3 is actively symptomatic -> entire cabin B excluded
    # Cabin C (5, 6): cabinmate 99 was confirmed positive 10 days ago -> cabin C excluded (14d reset)
    # Cabin D (7, 8): cabinmate 98 was confirmed positive 20 days ago -> reset expired, eligible
    # Crew (101, 102): MUST NOT disembark under default allow_crew_disembarkation=False
    agents = [
        SimpleNamespace(agent_id=1, role="passenger", departure_epoch=None, current_location="C1", cabin_mate_ids=frozenset({2}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=2, role="passenger", departure_epoch=None, current_location="C1", cabin_mate_ids=frozenset({1}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=3, role="passenger", departure_epoch=None, current_location="C2", cabin_mate_ids=frozenset({4}), illness_status="SYMPTOMATIC"),
        SimpleNamespace(agent_id=4, role="passenger", departure_epoch=None, current_location="C2", cabin_mate_ids=frozenset({3}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=5, role="passenger", departure_epoch=None, current_location="C3", cabin_mate_ids=frozenset({6, 99}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=6, role="passenger", departure_epoch=None, current_location="C3", cabin_mate_ids=frozenset({5, 99}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=7, role="passenger", departure_epoch=None, current_location="C4", cabin_mate_ids=frozenset({8, 98}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=8, role="passenger", departure_epoch=None, current_location="C4", cabin_mate_ids=frozenset({7, 98}), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=101, role="crew", departure_epoch=None, current_location="Crew1", cabin_mate_ids=frozenset(), illness_status="NOT_ILL"),
        SimpleNamespace(agent_id=102, role="crew", departure_epoch=None, current_location="Crew2", cabin_mate_ids=frozenset(), illness_status="NOT_ILL"),
    ]
    fake_syn = SimpleNamespace(
        _lab_sampled={("sars_cov2_resp", aid): day20_epoch for aid in (1, 2, 7, 8)},
        _lab_confirmed={
            ("sars_cov2_resp", 99): day20_epoch,
            ("sars_cov2_resp", 98): day10_epoch,
        },
    )
    # Target aboard = 5 (excess = 5), so only 2-person eligible cabins fit without splitting:
    # Cabin A (2) + Cabin D (2) = 4 disembarked; cannot split another cabin or disembark crew.
    ctrl = DisembarkationController(
        milestones=(DisembarkationMilestone(voyage_day=30, aboard_ex_index=5, calendar_date="2020-02-19"),),
        remove_confirmed_positives=False,
        seed=42,
    )
    aboard_after = ctrl.apply_epoch(day30_epoch, clock, agents, fake_syn)
    departed = {a.agent_id for a in agents if a.departure_epoch is not None}

    assert departed == {1, 2, 7, 8}
    assert aboard_after == 6
    assert all(a.departure_epoch is None for a in agents if a.role == "crew")
    rec = ctrl.milestones_fired[0]
    assert rec["crew_disembarked_at_milestone"] == 0
    assert rec["crew_disembarkation_blocked_count"] == 1
    assert rec["excluded_symptomatic_count"] == 2
    assert rec["excluded_cabinmate_reset_count"] == 2
    assert rec["split_cabins_count"] == 0
    assert rec["cliques_disembarked"] == 2


def test_adv137_from_config_defaults_and_overrides() -> None:
    """from_config enforces allow_crew_disembarkation=False fail-closed by default."""
    cfg = {
        "voyage": {
            "disembarkation_schedule": {
                "milestones": [{"voyage_day": 30, "aboard_ex_index": 100}],
            },
        },
    }
    ctrl = DisembarkationController.from_config(cfg, seed=1)
    assert ctrl is not None
    assert ctrl.allow_crew_disembarkation is False
    assert ctrl.coherent_cabin_cliques is True
    assert ctrl.exclude_symptomatic is True
    assert ctrl.cabinmate_reset_days == 14


# ── ADV-135: Role-stratified Day-31 readouts & pooled in_band removal ────


def test_adv135_role_stratified_day31_and_no_pooled_in_band() -> None:
    """Removes pooled in_band from v6/v7 audits and preserves passenger/crew Day-31 metrics."""
    log = [
        {"positive": True, "day": 25, "role": "passenger", "wave": "feb16", "currently_symptomatic_at_specimen": True, "subclinical_at_specimen": False},
        {"positive": True, "day": 28, "role": "passenger", "wave": "feb17", "currently_symptomatic_at_specimen": False, "subclinical_at_specimen": True},
        {"positive": False, "day": 28, "role": "passenger", "wave": "feb17"},
        {"positive": True, "day": 30, "role": "crew", "wave": "feb19", "currently_symptomatic_at_specimen": False, "subclinical_at_specimen": False},
        {"positive": False, "day": 30, "role": "crew", "wave": "feb19"},
        {"positive": True, "day": 34, "role": "crew", "wave": "crew_wave", "currently_symptomatic_at_specimen": False},
    ]
    summary = mizumoto_day31_t4_summary(log)
    assert summary["total_specimens"] == 5
    assert summary["positive_specimens"] == 3
    assert summary["excluded_crew_wave_positives"] == 1
    assert summary["role_stratified"]["passenger"]["swabs"] == 3
    assert summary["role_stratified"]["passenger"]["positive_specimens"] == 2
    assert math.isclose(summary["role_stratified"]["passenger"]["positive_share_of_total"], 2 / 3)
    assert math.isclose(summary["role_stratified"]["passenger"]["t4_asymptomatic_share"], 0.5)
    assert summary["role_stratified"]["crew"]["swabs"] == 2
    assert summary["role_stratified"]["crew"]["positive_specimens"] == 1
    assert math.isclose(summary["role_stratified"]["crew"]["positive_share_of_total"], 1 / 3)
    assert math.isclose(summary["role_stratified"]["crew"]["t4_asymptomatic_share"], 1.0)

    raw_cell = {
        "mizumoto_day31_t4": summary,
        "campaign_specimen_log": copy.deepcopy(log),
    }
    proj_cell = project_cell_for_memory(copy.deepcopy(raw_cell))
    # Slimmed log retains role & wave on positives while precomputed role_stratified_day31 preserves swabs.
    assert all("role" in r for r in proj_cell["campaign_specimen_log"])
    assert all("wave" in r for r in proj_cell["campaign_specimen_log"])
    assert proj_cell["role_stratified_day31"]["passenger"]["swabs"] == 3
    assert proj_cell["role_stratified_day31"]["crew"]["swabs"] == 2

    for audit_fn in (audit_v6_t4, audit_v7_t4):
        audit = audit_fn([proj_cell])
        assert "in_band" not in audit
        assert audit["pooled_in_band_removed"] is True
        assert audit["pooled_diagnostic_only"] is True
        assert audit["role_stratified_day31"]["passenger"]["swabs_total"] == 3
        assert audit["role_stratified_day31"]["crew"]["positives_total"] == 1


# ── ADV-138: Realized D0-15 founder generation time & offline CLI ────────


def test_adv138_realized_generation_time_and_cli(tmp_path: Path) -> None:
    """Extracts exact D0-15 overall, Gen-1, and Gen-2+ generation times and matches projection."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    tree = [
        # Index host 1 -> agent 2 at Day 4.0 (Gen-1, GT=4.0d)
        {"epoch": int(clock.epochs_for_days(4)), "source_agent_id": 1, "target_agent_id": 2, "generation": 1, "superinfection": False},
        # Index host 1 -> agent 3 at Day 6.0 (Gen-1, GT=6.0d)
        {"epoch": int(clock.epochs_for_days(6)), "source_agent_id": 1, "target_agent_id": 3, "generation": 1, "superinfection": False},
        # Agent 2 -> agent 4 at Day 9.0 (Gen-2, GT=5.0d)
        {"epoch": int(clock.epochs_for_days(9)), "source_agent_id": 2, "target_agent_id": 4, "generation": 2, "superinfection": False},
        # Agent 4 -> agent 5 at Day 13.0 (Gen-3 -> Gen-2+, GT=4.0d)
        {"epoch": int(clock.epochs_for_days(13)), "source_agent_id": 4, "target_agent_id": 5, "generation": 3, "superinfection": False},
        # Post-D15 edge (Day 18.0) -> excluded from D0-15 window
        {"epoch": int(clock.epochs_for_days(18)), "source_agent_id": 5, "target_agent_id": 6, "generation": 4, "superinfection": False},
        # Superinfection -> excluded
        {"epoch": int(clock.epochs_for_days(10)), "source_agent_id": 3, "target_agent_id": 4, "generation": 2, "superinfection": True},
    ]
    cell = {
        "arm_id": "arm_2_3_agnostic",
        "cell": {"theta": 2500.0, "arm_id": "arm_2_3_agnostic", "seed": 101},
        "is_founder": True,
        "seed_ring": {"seeded_hosts": [{"agent_id": 1, "infection_epoch": 0}], "aboard_window_acquisitions": 5},
        "passive_transmission_tree": copy.deepcopy(tree),
        "transmission_tree": copy.deepcopy(tree),
    }

    gt = extract_cell_realized_generation_time(cell, max_day=15, include_samples=True)
    assert gt["n_window_edges"] == 4
    assert gt["n_resolved_edges"] == 4
    assert math.isclose(gt["overall"]["mean_days"], 4.75, rel_tol=1e-12)
    assert math.isclose(gt["gen_1"]["mean_days"], 5.0, rel_tol=1e-12)
    assert gt["gen_1"]["n_edges"] == 2
    assert math.isclose(gt["gen_2_plus"]["mean_days"], 4.5, rel_tol=1e-12)
    assert gt["gen_2_plus"]["n_edges"] == 2

    projected = project_cell_for_memory(copy.deepcopy(cell))
    agg_raw = aggregate_realized_generation_time([cell])
    agg_proj = aggregate_realized_generation_time([projected])
    assert agg_proj == agg_raw

    # Native evaluate_rung wiring includes realized_generation_time_d0_15 and role_stratified_day31.
    rung = evaluate_rung(
        2500.0,
        [projected],
        founder_min_cells=1,
        require_kagoshima_balance=False,
        require_crew_exemption_window=False,
        arm_id="arm_2_3_agnostic",
    )
    assert math.isclose(rung["realized_generation_time_d0_15"]["overall"]["edge_weighted_mean_days"], 4.75)
    assert "passenger" in rung["role_stratified_day31"]
    assert "crew" in rung["role_stratified_day31"]

    # Offline CLI test
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    (cells_dir / "cell_101.json").write_text(json.dumps(cell), encoding="utf-8")
    out_json = tmp_path / "gt_summary.json"
    out_md = tmp_path / "gt_summary.md"
    rc = gt_cli_main(["--cells-dir", str(cells_dir), "--out-json", str(out_json), "--out-md", str(out_md)])
    assert rc == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["n_cells_included"] == 1
    assert math.isclose(payload["overall"]["overall"]["edge_weighted_mean_days"], 4.75)
    assert "arm_2_3_agnostic" in out_md.read_text(encoding="utf-8")


# ── ADV-139: Configurable balcony_outdoor_air_exchange_per_hour ──────────


def test_adv139_balcony_outdoor_air_exchange_override_and_validation() -> None:
    """RoomAirRemoval exposes balcony_outdoor_air_exchange_per_hour with fail-closed validation."""
    default_cfg = _parse_room_air_removal({})
    assert default_cfg.balcony_outdoor_air_exchange_per_hour == pytest.approx(BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR)

    winter_cfg = _parse_room_air_removal({
        "room_air_removal": {"mode": "first_order", "balcony_outdoor_air_exchange_per_hour": 0.0},
    })
    assert winter_cfg.balcony_outdoor_air_exchange_per_hour == pytest.approx(0.0)

    with pytest.raises(ValueError, match="balcony_outdoor_air_exchange_per_hour"):
        _parse_room_air_removal({"room_air_removal": {"balcony_outdoor_air_exchange_per_hour": -1.0}})
    with pytest.raises(ValueError, match="balcony_outdoor_air_exchange_per_hour"):
        _parse_room_air_removal({"room_air_removal": {"balcony_outdoor_air_exchange_per_hour": float("nan")}})

    # Verify _unit_air_exchange_rate shifts balcony_partial by exact delta while interior is invariant.
    zone_volumes = {"Cabin_Balcony": 500.0, "Cabin_Interior": 500.0}
    zone_vent = {"Cabin_Balcony": "balcony_partial", "Cabin_Interior": "mechanical"}
    tx_open = TransmissionCore(
        rng=np.random.default_rng(1),
        zone_volumes=zone_volumes,
        pathogen_profiles={},
        zone_ventilation=zone_vent,
        cfg={"transmission": {"room_air_removal": {"mode": "first_order", "balcony_outdoor_air_exchange_per_hour": 4.0}}},
    )
    tx_closed = TransmissionCore(
        rng=np.random.default_rng(1),
        zone_volumes=zone_volumes,
        pathogen_profiles={},
        zone_ventilation=zone_vent,
        cfg={"transmission": {"room_air_removal": {"mode": "first_order", "balcony_outdoor_air_exchange_per_hour": 0.0}}},
    )
    tx_open.zone_air_exchange_per_hour = {"Cabin_Balcony": 3.0, "Cabin_Interior": 3.0}
    tx_closed.zone_air_exchange_per_hour = {"Cabin_Balcony": 3.0, "Cabin_Interior": 3.0}
    assert math.isclose(tx_open._unit_air_exchange_rate("Cabin_Balcony"), 7.0)
    assert math.isclose(tx_closed._unit_air_exchange_rate("Cabin_Balcony"), 3.0)
    assert math.isclose(tx_open._unit_air_exchange_rate("Cabin_Interior"), tx_closed._unit_air_exchange_rate("Cabin_Interior"))


# ── PR #1631 review regressions ──────────────────────────────────────────


def test_adv138_worker_shaped_seed_age_and_canonical_founder_parity(tmp_path: Path) -> None:
    """PR #1631: recover pre-boarding seed acquisition epoch and align founder filtering across paths."""
    from campaigns.covid.dp_route_decomp_02b_theta_bracket.readout import (
        evaluate_theta_bracket,
    )
    from campaigns.covid.dp_union_04.readout import _is_founder
    from scripts.extract_realized_generation_time import summarize_cells

    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    # Worker-shaped artifact: seeded_hosts has no infection_epoch/acquisition_epoch; age lives in seed_spec.
    day5_epoch = int(clock.epochs_for_days(5))
    day9_epoch = int(clock.epochs_for_days(9))
    worker_tree = [
        {"epoch": day5_epoch, "source_agent_id": 10, "target_agent_id": 20, "generation": 1, "superinfection": False},
        {"epoch": day9_epoch, "source_agent_id": 20, "target_agent_id": 30, "generation": 2, "superinfection": False},
    ]
    expected_seed_acq = -int(round(clock.epochs_for_days(2.8)))
    expected_gen1_days = float(clock.days_elapsed(day5_epoch - expected_seed_acq))

    founder_cell = {
        "arm_id": "arm_2_3_agnostic",
        "cell": {"theta": 2500.0, "arm_id": "arm_2_3_agnostic", "seed": 201},
        "seed_ring": {
            "seeded_count": 1,
            "seed_spec": {"count": 1, "infection_age_days": 2.8, "onset_day": 3.0},
            "seeded_hosts": [{"agent_id": 10, "role": "passenger", "agent_class": "passenger"}],
            "aboard_window_acquisitions": 12,
        },
        "passive_transmission_tree": copy.deepcopy(worker_tree),
    }
    gt = extract_cell_realized_generation_time(founder_cell, max_day=15, include_samples=True)
    assert math.isclose(gt["gen_1"]["mean_days"], expected_gen1_days, rel_tol=1e-12)
    assert math.isclose(gt["gen_2_plus"]["mean_days"], 4.0, rel_tol=1e-12)

    # Non-founder worker cell (5 aboard-window acquisitions < 10, no explicit is_founder flag)
    non_founder_cell = copy.deepcopy(founder_cell)
    non_founder_cell["cell"]["seed"] = 202
    non_founder_cell["seed_ring"]["aboard_window_acquisitions"] = 5

    assert _is_founder(founder_cell) is True
    assert _is_founder(non_founder_cell) is False

    rung = evaluate_rung(
        2500.0,
        [founder_cell, non_founder_cell],
        founder_min_cells=1,
        require_kagoshima_balance=False,
        require_crew_exemption_window=False,
        arm_id="arm_2_3_agnostic",
    )
    offline = summarize_cells([founder_cell, non_founder_cell], max_day=15, founders_only=True)
    assert rung["n_founder"] == 1
    assert offline["n_cells_included"] == 1
    assert rung["realized_generation_time_d0_15"]["n_cells_with_tree"] == 1
    assert offline["overall"]["n_cells_with_tree"] == 1
    assert math.isclose(
        offline["overall"]["gen_1"]["edge_weighted_mean_days"],
        rung["realized_generation_time_d0_15"]["gen_1"]["edge_weighted_mean_days"],
        rel_tol=1e-12,
    )

    # Verify theta-bracket top-level readout excludes non-founder cell too.
    tb_cell = copy.deepcopy(non_founder_cell)
    tb_cell["cell"]["theta"] = 1860.0
    tb_readout = evaluate_theta_bracket({1860.0: [tb_cell]}, smoke_sample=True)
    assert tb_readout["realized_generation_time_d0_15"]["n_cells_with_tree"] == 0

    # Rerun safety when --out-json sits inside --cells-dir alongside non-cell JSONs
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    (cells_dir / "cell_arm_2_3_agnostic_t2500_201.json").write_text(
        json.dumps(founder_cell), encoding="utf-8",
    )
    (cells_dir / "manifest.json").write_text(json.dumps({"note": "not a cell"}), encoding="utf-8")
    out_in_dir = cells_dir / "summary.json"
    out_cell_prefixed = cells_dir / "cell_summary.json"
    assert gt_cli_main(["--cells-dir", str(cells_dir), "--out-json", str(out_in_dir)]) == 0
    first_run = json.loads(out_in_dir.read_text(encoding="utf-8"))
    assert gt_cli_main(["--cells-dir", str(cells_dir), "--out-json", str(out_in_dir)]) == 0
    second_run = json.loads(out_in_dir.read_text(encoding="utf-8"))
    assert first_run == second_run
    assert second_run["n_cells_scanned"] == 1
    assert second_run["n_cells_included"] == 1
    assert len(second_run["by_arm_theta"]) == 1

    # Even a cell_-prefixed summary inside --cells-dir is rejected on rerun.
    assert gt_cli_main(["--cells-dir", str(cells_dir), "--out-json", str(out_cell_prefixed)]) == 0
    assert gt_cli_main(["--cells-dir", str(cells_dir), "--out-json", str(out_in_dir)]) == 0
    third_run = json.loads(out_in_dir.read_text(encoding="utf-8"))
    assert third_run["n_cells_scanned"] == 1
    assert third_run["n_cells_included"] == 1


def test_adv135_firewall_receipt_writers_preserve_legacy_pooled_in_band_status(
    tmp_path: Path,
) -> None:
    """PR #1631: archived readouts containing legacy in_band report pooled_in_band_removed=False."""
    from campaigns.covid.dp_route_decomp_02b_onset_linkage.write_firewall_receipt import (
        DEFAULT_READOUT as ONSET_READOUT,
    )
    from campaigns.covid.dp_route_decomp_02b_onset_linkage.write_firewall_receipt import (
        build_receipt as build_onset_receipt,
    )
    from campaigns.covid.dp_route_decomp_02b_pass1_ablation.write_firewall_receipt import (
        DEFAULT_READOUT as PASS1_READOUT,
    )
    from campaigns.covid.dp_route_decomp_02b_pass1_ablation.write_firewall_receipt import (
        build_receipt as build_pass1_receipt,
    )
    from campaigns.covid.dp_route_decomp_02b_theta_bracket.write_firewall_receipt import (
        DEFAULT_READOUT as TB_READOUT,
    )
    from campaigns.covid.dp_route_decomp_02b_theta_bracket.write_firewall_receipt import (
        build_receipt as build_tb_receipt,
    )

    for build_fn, default_path in (
        (build_tb_receipt, TB_READOUT),
        (build_pass1_receipt, PASS1_READOUT),
        (build_onset_receipt, ONSET_READOUT),
    ):
        archived_receipt = build_fn(default_path)
        assert archived_receipt["t4_day31_boundary"]["pooled_in_band_removed"] is False

    # Modern readout with explicit pooled_in_band_removed=True (and no in_band) reports True.
    modern_readout = json.loads(TB_READOUT.read_text(encoding="utf-8"))
    modern_readout["t4_mizumoto_day31_audit"].pop("in_band", None)
    modern_readout["t4_mizumoto_day31_audit"]["pooled_in_band_removed"] = True
    modern_path = tmp_path / "modern_readout.json"
    modern_path.write_text(json.dumps(modern_readout), encoding="utf-8")
    modern_receipt = build_tb_receipt(modern_path)
    assert modern_receipt["t4_day31_boundary"]["pooled_in_band_removed"] is True

