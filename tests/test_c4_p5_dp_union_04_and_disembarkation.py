"""Shipped-default tests for DP-UNION-04 runner/readout, disembarkation, and blocked targets.

Closes ADV-066, ADV-053, ADV-033, ADV-035, ADV-036, ADV-037, and ADV-005.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
from pathlib import Path
from typing import Any

import pytest

from campaigns.covid.dp_union_04.readout import (
    SCORED_LEGS,
    assert_firewall_clean,
    evaluate_dp_union_04,
)
from campaigns.covid.dp_union_04.runner import (
    ALL_ARM_IDS,
    SENSITIVITY_ARMS,
    apply_arm_controls_to_run_spec,
    build_dp_union_04_run_spec,
    load_dp_union_04_raw,
    run_adaptive_founder_quota,
    schedule_sensitivity_arms,
)
from picard_framework.covid_boarding_screen import load_design
from picard_framework.covid_fit_targets import load_fit_targets
from picard_framework.covid_theta_fit import PATHOGEN_ID, ThetaObjective
from picard_framework.run_spec import PicardRunSpec
from picard_framework.simulation.ship_simulation import ShipSimulation

REPO = Path(__file__).resolve().parent.parent
DP04_DESIGN_PATH = REPO / "picard_framework/runs/covid_dp_union_04_design.json"


def _synthetic_cell(
    *,
    theta: float,
    seed: int,
    founder: bool = True,
    kagoshima_ashore: bool = False,
    ignition_day: float = 7.0,
    before_share: float = 0.173,
    during_passenger: float = 250.0,
    during_crew: float = 12.0,
    capture_serial_icc: float = 0.78,
) -> dict[str, Any]:
    return {
        "cell": {"theta": float(theta), "seed": int(seed), "arm_id": "union_niid"},
        "is_founder": founder,
        "kagoshima_index_ashore": kagoshima_ashore,
        "ignition_day": ignition_day,
        "before_share": before_share,
        "during_passenger": during_passenger,
        "during_crew": during_crew,
        "capture_serial_icc": capture_serial_icc,
        "realized_exempt_share": 0.256,
        "realized_exempt_crew_count": 268,
        "assigned_exempt_share": 268 / 1045,
        "assigned_exempt_crew_count": 268,
        "crew_total": 1045,
        "crew_berthing_conserved": True,
        "mixed_status_cabins": 0,
        "pre_day16_attack_rate": 0.01,
    }


def test_dp_union_04_design_invariants_and_quarantine_berthed_schedule() -> None:
    """ADV-036 / ADV-037 / ADV-053 / ADV-066: design fixes age=2.8, Days 15-35 berthed, disembarkation."""
    raw = load_dp_union_04_raw(DP04_DESIGN_PATH, repo_root=REPO)
    design = load_design(str(DP04_DESIGN_PATH), repo_root=str(REPO))

    assert design.infection_age_days == (pytest.approx(2.8),)
    assert raw["infection_age_days"] == [pytest.approx(2.8)]
    assert tuple(raw["joint_contract"]["scored_legs"]) == SCORED_LEGS
    assert raw["adaptive_founder_quota"]["min_founder_cells"] == 20
    assert raw["kagoshima_excursion_balance"]["pilot_min_seeds"] == 20

    union_arm = next(a for a in raw["arms"] if a["arm_id"] == "union_niid")
    voyage = union_arm["overrides"]["voyage_overrides"]
    itinerary = {int(row["day"]): row["type"] for row in voyage["itinerary"]}
    for day in range(15, 36):
        assert itinerary.get(day) == "quarantine_berthed", f"Day {day} fell back from quarantine_berthed"

    disembark = voyage["disembarkation_schedule"]
    assert disembark["enabled"] is True
    assert disembark["remove_confirmed_positives"] is True
    milestones = {int(m["voyage_day"]): int(m["aboard_ex_index"]) for m in disembark["milestones"]}
    assert milestones[25] == 3451
    assert milestones[28] == 3183

    run_spec = build_dp_union_04_run_spec(theta=1e7, seed=20200205, repo_root=REPO)
    assert run_spec["config_overrides"]["voyage"]["disembarkation_schedule"]["enabled"] is True
    assert run_spec["config_overrides"]["initiation"]["explicit_seeds"][0]["infection_age_days"] == pytest.approx(2.8)


def _operative_milestone_days(run_spec: dict[str, Any]) -> list[int]:
    milestones = run_spec["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
    return [int(row["voyage_day"]) for row in milestones]


def test_assay_controls_without_predicate_retain_design_clinical_default() -> None:
    assay_controls = {
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    }
    inherited = build_dp_union_04_run_spec(
        theta=1e7,
        seed=20200205,
        num_epochs=1,
        repo_root=REPO,
        arm_controls=assay_controls,
    )
    explicit_legacy = build_dp_union_04_run_spec(
        theta=1e7,
        seed=20200205,
        num_epochs=1,
        repo_root=REPO,
        arm_controls={**assay_controls, "subclinical_predicate_mode": "legacy"},
    )
    assert inherited["config_overrides"]["syndromic"]["subclinical_predicate_mode"] == "clinical_only"
    assert "subclinical_predicate_mode" not in explicit_legacy["config_overrides"]["syndromic"]


def test_feb19_21_control_wires_operative_voyage_and_off_is_exactly_inert() -> None:
    absent = build_dp_union_04_run_spec(theta=1e7, seed=20200205, num_epochs=1, repo_root=REPO)
    explicit_false = build_dp_union_04_run_spec(
        theta=1e7,
        seed=20200205,
        num_epochs=1,
        repo_root=REPO,
        arm_controls={"dp_feb19_21_disembarkation": False},
    )
    active = build_dp_union_04_run_spec(
        theta=1e7,
        seed=20200205,
        num_epochs=1,
        repo_root=REPO,
        arm_controls={"dp_feb19_21_disembarkation": True},
    )

    assert explicit_false == absent
    assert _operative_milestone_days(absent) == [16, 25, 28]
    assert "voyage_overrides" not in absent
    assert "voyage_overrides" not in explicit_false
    assert "voyage_overrides" not in active
    assert _operative_milestone_days(active) == [16, 25, 28, 30, 31, 32]

    protocols = active["config_overrides"]["scenario_schedule"]["protocols"]
    deddept = next(row for row in protocols if row["protocol_id"] == "SOP-017-DEDDEPT")
    assert deddept["end_day"] == 34

    spec = PicardRunSpec.from_picard_dict(str(REPO), active)
    merged = spec.cfg["voyage"]["disembarkation_schedule"]["milestones"]
    assert [int(row["voyage_day"]) for row in merged] == [16, 25, 28, 30, 31, 32]


def test_unconsumed_top_level_voyage_overrides_fail_closed() -> None:
    raw = build_dp_union_04_run_spec(theta=1e7, seed=20200205, num_epochs=1, repo_root=REPO)
    raw["voyage_overrides"] = {"effects_enabled": True}
    with pytest.raises(ValueError, match="top-level voyage_overrides is not consumed"):
        PicardRunSpec.from_picard_dict(str(REPO), raw)

    runner_raw = build_dp_union_04_run_spec(theta=1e7, seed=20200205, num_epochs=1, repo_root=REPO)
    runner_raw["voyage_overrides"] = {"effects_enabled": True}
    with pytest.raises(ValueError, match="top-level voyage_overrides is not consumed"):
        apply_arm_controls_to_run_spec(runner_raw, {}, 1e7, None)


def test_blocked_t3_stripped_and_fail_closed_in_fit_targets_and_theta_objective(
    tmp_path: Path,
) -> None:
    """ADV-033: covid.T3 stripped from fitted_against and rejected fail-closed."""
    targets = load_fit_targets(repo_root=str(REPO))
    assert targets.objective_anchor_ids == ("covid.T1",)
    assert "covid.T3" not in targets.objective_anchor_ids
    assert targets.by_id("covid.T3").crosswalk_status == "blocked"
    with pytest.raises(ValueError, match="blocked"):
        targets.assert_fittable("covid.T3")

    obj = ThetaObjective(targets=targets, runner=lambda *_a, **_kw: None)
    assert [a.anchor_id for a in obj.targets.objective_anchors()] == ["covid.T1"]

    raw_targets = json.loads(
        (REPO / "data/observation/covid_fit_targets.json").read_text(encoding="utf-8"),
    )
    corrupted = copy.deepcopy(raw_targets)
    corrupted["split"]["fitted_against"] = ["covid.T1", "covid.T3"]
    bad_path = tmp_path / "data" / "observation" / "covid_fit_targets.json"
    bad_path.parent.mkdir(parents=True, exist_ok=True)
    bad_path.write_text(json.dumps(corrupted), encoding="utf-8")
    with pytest.raises(ValueError, match="blocked"):
        load_fit_targets(repo_root=str(tmp_path))


def test_dp_union_04_firewall_rejects_h5_and_blocked_t3() -> None:
    """ADV-033 / ADV-066: DP-UNION-04 readout and loader fail closed on H5 or T3."""
    base = load_dp_union_04_raw(DP04_DESIGN_PATH, repo_root=REPO)
    assert_firewall_clean(base)

    h5_bad = copy.deepcopy(base)
    h5_bad["joint_contract"]["attack_infections_band"] = [712, 960]
    with pytest.raises(ValueError, match="covid.H5"):
        assert_firewall_clean(h5_bad)

    t3_bad = copy.deepcopy(base)
    t3_bad["joint_contract"]["scored_legs"] = [*SCORED_LEGS, "covid.T3"]
    with pytest.raises(ValueError, match="Blocked"):
        assert_firewall_clean(t3_bad)


def test_adaptive_founder_quota_guarantees_20_founders_and_kagoshima_balance() -> None:
    """ADV-035 / ADV-066: adaptive seeding guarantees n_founder >= 20 and balanced Kagoshima strata."""
    def _mock_runner(theta: float, seed: int, arm_id: str) -> dict[str, Any]:
        idx = seed - 20200205
        # First 40% of seeds go extinct; surviving founders alternate Kagoshima ashore/aboard
        is_founder = (idx % 5) >= 2
        ashore = (idx % 2) == 0
        return _synthetic_cell(
            theta=theta,
            seed=seed,
            founder=is_founder,
            kagoshima_ashore=ashore,
        )

    res = run_adaptive_founder_quota(
        theta=1e7,
        cell_runner=_mock_runner,
        founder_quota_min=20,
        seed_budget_cap=100,
        seed_base=20200205,
        require_kagoshima_balance=True,
    )
    assert res["founder_quota_met"] is True
    assert res["n_founder"] >= 20
    assert res["n_seeds_run"] > 20
    assert res["n_seeds_run"] <= 100
    assert res["kagoshima_balance_met"] is True
    assert 0.4 <= res["kagoshima_founder_ashore_share"] <= 0.6
    assert res["held_out_targets_read"] is False
    assert res["blocked_targets_scored"] == []


def test_dp_union_04_readout_all_four_legs_and_bootstrap_equivalence_parsimony() -> None:
    """ADV-066 / ADV-035 / ADV-037: 4 legs, passenger-only during, bootstrap CI overlap tiebreak."""
    design = copy.deepcopy(load_dp_union_04_raw(DP04_DESIGN_PATH, repo_root=REPO))
    design["thetas"] = [1e6, 3.16e6, 1e7]
    rungs: dict[float, list[dict[str, Any]]] = {}

    # Theta 1e6: fails capture_serial_icc (< 0.67) -> inadmissible
    rungs[1e6] = [
        _synthetic_cell(
            theta=1e6,
            seed=20200205 + i,
            kagoshima_ashore=(i % 2 == 0),
            capture_serial_icc=0.60,
        )
        for i in range(20)
    ]
    # Theta 3.16e6 & 1e7: both pass all 4 legs with overlapping bootstrap 95% CIs;
    # crew during spike (999) must NOT fail passenger-aligned during_passenger leg.
    rungs[3.16e6] = [
        _synthetic_cell(
            theta=3.16e6,
            seed=20200205 + i,
            kagoshima_ashore=(i % 2 == 0),
            before_share=0.173 + (0.015 if i % 2 == 0 else -0.015),
            during_passenger=248.0 + (8.0 if i % 2 == 0 else -8.0),
            during_crew=999.0,
            capture_serial_icc=0.80,
        )
        for i in range(20)
    ]
    rungs[1e7] = [
        _synthetic_cell(
            theta=1e7,
            seed=20200205 + i,
            kagoshima_ashore=(i % 2 == 0),
            before_share=0.174 + (0.015 if i % 2 == 0 else -0.015),
            during_passenger=250.0 + (8.0 if i % 2 == 0 else -8.0),
            during_crew=15.0,
            capture_serial_icc=0.82,
        )
        for i in range(20)
    ]

    readout = evaluate_dp_union_04(rungs, design=design, n_resamples=400, bootstrap_seed=42)
    by_theta = {row["theta"]: row for row in readout["rungs"]}
    assert by_theta[1e6]["legs"]["capture_serial_icc"] is False
    assert by_theta[1e6]["admissible"] is False
    assert by_theta[3.16e6]["admissible"] is True
    assert by_theta[3.16e6]["legs"]["during_passenger"] is True
    assert by_theta[1e7]["admissible"] is True

    sel = readout["theta_selection"]
    assert sel["status"] == "EQUIVALENCE_SET"
    assert sel["selection_rule"] == "bootstrap_95_ci_equivalence_set"
    assert sel["theta_star"] is None
    assert sel["final_equivalence_thetas"] == [pytest.approx(3.16e6), pytest.approx(1e7)]
    assert sel["held_out_targets_read"] is False
    assert sel["blocked_targets_scored"] == []


def test_dp_union_04_schedules_all_four_virological_sensitivity_arms() -> None:
    """ADV-005 / ADV-066 / ADV-093: all 5 pre-registered sensitivity arms emit distinct overrides."""
    assert len(SENSITIVITY_ARMS) == 5
    assert len(ALL_ARM_IDS) == 6
    scheduled = schedule_sensitivity_arms(1e7, seeds=[20200205], repo_root=REPO)
    assert tuple(scheduled.keys()) == SENSITIVITY_ARMS

    puhach = scheduled["sens_puhach_correlated_bursts"][0]["pathogen_overrides"][PATHOGEN_ID]
    assert puhach["emission_shape"]["episodic_burst"]["puhach_viable_exponent"] == pytest.approx(0.2403)
    assert puhach["emission_shape"]["within_host_correlation"] == pytest.approx(0.5)

    exp_dr = scheduled["sens_exponential_dose_response"][0]["pathogen_overrides"][PATHOGEN_ID]
    assert exp_dr["dose_response"]["model"] == "exponential"

    day7 = scheduled["sens_day7_viable_cutoff"][0]["pathogen_overrides"][PATHOGEN_ID]
    day7_rows = {int(r["day"]): float(r["detection_probability"]) for r in day7["emission_shape"]["daily"]}
    assert day7_rows[8] == pytest.approx(0.0)
    assert day7_rows[7] > 0.0

    gt_arm = scheduled["sens_zhou_mask_rna"][0]["pathogen_overrides"][PATHOGEN_ID]
    assert gt_arm["emission_shape"]["source_family"] == "zhou2023_mask_rna_hakki2022_cevik2020_viable_envelope"

    davies = scheduled["sens_davies_flat_adult_susceptibility"][0]["pathogen_overrides"][PATHOGEN_ID]
    assert davies["dose_response"]["susceptibility_by_age_band"]["65-74"] == pytest.approx(1.0)


def test_ship_simulation_feb19_21_schedule_removes_passengers_on_days30_to32() -> None:
    """Real DP simulation: the repaired seam fires passenger removals at Days 30-32."""
    raw = build_dp_union_04_run_spec(
        theta=1e2,
        seed=20200205,
        num_epochs=33,
        repo_root=REPO,
        arm_controls={"dp_feb19_21_disembarkation": True},
    )
    raw["config_overrides"]["epoch_duration_hours"] = 24
    raw["config_overrides"]["voyage"]["epoch_duration_hours"] = 24
    raw["config_overrides"]["voyage"]["total_epochs"] = 33
    spec = PicardRunSpec.from_picard_dict(str(REPO), raw)
    sim = ShipSimulation(spec, display=False)
    with contextlib.redirect_stdout(io.StringIO()):
        sim.initialize()
        for _ in range(33):
            sim.step()

    telem = sim.disembarkation_telemetry
    assert telem is not None
    assert telem["enabled"] is True
    census = telem["aboard_census_by_day"]
    assert census["0"] == 3711
    assert census["25"] <= 3451
    assert census["28"] <= 3183
    assert telem["total_disembarked"] > 0

    fired = {int(row["voyage_day"]): row for row in telem["milestones_fired"]}
    assert set(fired) == {16, 25, 28, 30, 31, 32}
    for day, target in ((30, 2460), (31, 1750), (32, 1050)):
        row = fired[day]
        assert row["passengers_disembarked_at_milestone"] > 0
        assert row["passengers_disembarked_at_milestone"] == row["disembarked_at_milestone"]
        assert row["crew_disembarked_at_milestone"] == 0
        assert row["aboard_after"] <= target
        assert census[str(day)] <= target


def test_dp_union_04_readout_fails_closed_on_missing_kagoshima_labels() -> None:
    """ADV-035: missing Kagoshima excursion labels fail closed in both readout and adaptive runner."""
    from campaigns.covid.dp_union_04.readout import evaluate_rung

    unlabeled = [
        {
            "cell": {"theta": 1e7, "seed": 20200205 + i, "arm_id": "union_niid"},
            "is_founder": True,
            "ignition_day": 7.0,
            "before_share": 0.173,
            "during_passenger": 250.0,
            "capture_serial_icc": 0.80,
        }
        for i in range(20)
    ]
    summary = evaluate_rung(1e7, unlabeled, require_kagoshima_balance=True)
    assert summary["kagoshima_balance"]["n_labeled_founders"] == 0
    assert summary["kagoshima_balance"]["n_unlabeled_founders"] == 20
    assert summary["kagoshima_balance"]["balanced"] is False
    assert summary["admissible"] is False

    # Partial labels (19/20 labeled) also fail closed
    partial = copy.deepcopy(unlabeled)
    for idx in range(19):
        partial[idx]["kagoshima_index_ashore"] = (idx % 2 == 0)
    partial_summary = evaluate_rung(1e7, partial, require_kagoshima_balance=True)
    assert partial_summary["kagoshima_balance"]["n_unlabeled_founders"] == 1
    assert partial_summary["kagoshima_balance"]["balanced"] is False
    assert partial_summary["admissible"] is False

    # Adaptive runner also fails closed (cannot satisfy balance without labels)
    cohort = run_adaptive_founder_quota(
        theta=1e7,
        cell_runner=lambda th, sd, arm: {
            "cell": {"theta": th, "seed": sd, "arm_id": arm},
            "is_founder": True,
        },
        founder_quota_min=5,
        seed_budget_cap=8,
        require_kagoshima_balance=True,
    )
    assert cohort["kagoshima_balance_met"] is False
    assert cohort["budget_exhausted"] is True


def test_dp_union_04_readout_separates_sensitivity_arms_and_rejects_duplicate_seeds(
    tmp_path: Path,
) -> None:
    """Sensitivity cells must never contaminate primary theta selection; duplicate seeds raise."""
    from campaigns.covid.dp_union_04.readout import _load_cells_from_dir
    from campaigns.covid.dp_union_04.runner import cell_artifact_name

    # Write 20 primary cells at theta=1e7 + 20 sensitivity cells at the same theta/seeds
    for i in range(20):
        seed = 20200205 + i
        prim = _synthetic_cell(
            theta=1e7, seed=seed, kagoshima_ashore=(i % 2 == 0), before_share=0.173,
        )
        prim["dp_union_04_arm_id"] = "union_niid"
        (tmp_path / cell_artifact_name("union_niid", 1e7, seed)).write_text(
            json.dumps(prim), encoding="utf-8",
        )
        # Sensitivity cell with wild values that would fail primary if mixed in
        sens = _synthetic_cell(
            theta=1e7,
            seed=seed,
            kagoshima_ashore=True,
            before_share=0.95,
            during_passenger=900.0,
            capture_serial_icc=0.10,
        )
        sens["cell"]["arm_id"] = "sens_day7_viable_cutoff"
        sens["dp_union_04_arm_id"] = "sens_day7_viable_cutoff"
        (tmp_path / cell_artifact_name("sens_day7_viable_cutoff", 1e7, seed)).write_text(
            json.dumps(sens), encoding="utf-8",
        )

    design = copy.deepcopy(load_dp_union_04_raw(DP04_DESIGN_PATH, repo_root=REPO))
    design["thetas"] = [1e7]
    loaded = _load_cells_from_dir(tmp_path)
    res = evaluate_dp_union_04(loaded, design=design, n_resamples=200, bootstrap_seed=7)
    assert res["theta_selection"]["status"] == "LOCKED"
    assert res["theta_selection"]["theta_star"] == pytest.approx(1e7)
    assert res["rungs"][0]["n_cells"] == 20
    assert "sens_day7_viable_cutoff" in res["sensitivity_arms"]
    assert res["sensitivity_arms"]["sens_day7_viable_cutoff"][0]["admissible"] is False

    # Duplicate primary seed must fail closed
    dup = [
        _synthetic_cell(theta=1e7, seed=20200205, kagoshima_ashore=True),
        _synthetic_cell(theta=1e7, seed=20200205, kagoshima_ashore=False),
    ]
    with pytest.raises(ValueError, match="Duplicate seeds"):
        evaluate_dp_union_04({1e7: dup})


def test_dp_union_04_readout_blocks_lock_on_missing_or_incomplete_rungs() -> None:
    """Incomplete campaigns cannot emit LOCKED until every declared rung completes or hits cap."""
    design = load_dp_union_04_raw(DP04_DESIGN_PATH, repo_root=REPO)
    # Only 1 of declared thetas present -> INCOMPLETE
    first_theta = float(design["thetas"][0])
    partial_rungs = {
        first_theta: [
            _synthetic_cell(theta=first_theta, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0))
            for i in range(20)
        ],
    }
    res_missing = evaluate_dp_union_04(partial_rungs, design=design, n_resamples=100)
    assert res_missing["theta_selection"]["status"] == "INCOMPLETE"
    assert res_missing["theta_selection"]["theta_star"] is None
    assert len(res_missing["completeness"]["missing_rungs"]) == len(design["thetas"]) - 1

    # All declared thetas present, but one rung has only 10 founders and < seed_budget_cap
    two_rung_design = copy.deepcopy(design)
    two_rung_design["thetas"] = [1e6, 1e7]
    two_rungs = {
        1e6: [
            _synthetic_cell(theta=1e6, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0))
            for i in range(10)
        ],
        1e7: [
            _synthetic_cell(theta=1e7, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0))
            for i in range(20)
        ],
    }
    res_inc = evaluate_dp_union_04(two_rungs, design=two_rung_design, n_resamples=100)
    assert res_inc["theta_selection"]["status"] == "INCOMPLETE"
    assert res_inc["theta_selection"]["theta_star"] is None
    assert res_inc["completeness"]["incomplete_rungs"] == [pytest.approx(1e6)]


def test_dp_union_04_ignition_median_retains_non_igniting_founders_as_right_censored() -> None:
    """Non-igniting founders must remain in the cohort median as +inf right-censored non-events."""
    from campaigns.covid.dp_union_04.readout import evaluate_rung

    # 7 early ignitions (day 7), 5 late ignitions (day 12), 8 non-igniting (None) -> median = 12.0
    mixed_cells: list[dict[str, Any]] = []
    for i in range(20):
        if i < 7:
            ign = 7.0
        elif i < 12:
            ign = 12.0
        else:
            ign = None
        cell = _synthetic_cell(theta=1e7, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0))
        cell["ignition_day"] = ign
        mixed_cells.append(cell)

    summary = evaluate_rung(1e7, mixed_cells)
    assert summary["medians"]["ignition_day"] == pytest.approx(12.0)
    assert summary["medians"]["ignition_day_censored"] is False
    assert summary["medians"]["n_ignited_founders"] == 12
    assert summary["medians"]["n_non_igniting_founders"] == 8
    assert summary["legs"]["timing_ignition"] is False

    # 9 ignitions at day 7 + 11 non-igniting -> median censored (+inf -> None) and fails leg
    censored_cells: list[dict[str, Any]] = []
    for i in range(20):
        cell = _synthetic_cell(theta=1e7, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0))
        cell["ignition_day"] = 7.0 if i < 9 else None
        censored_cells.append(cell)
    c_summary = evaluate_rung(1e7, censored_cells)
    assert c_summary["medians"]["ignition_day"] is None
    assert c_summary["medians"]["ignition_day_censored"] is True
    assert c_summary["legs"]["timing_ignition"] is False


def test_dp_union_04_launcher_registration_and_entry_hook(tmp_path: Path) -> None:
    """DP-UNION-04 is registered in scripts/campaign with collision-free theta-qualified artifacts."""
    import importlib.util
    import subprocess
    import sys
    from types import SimpleNamespace

    from campaigns.covid.dp_union_04.runner import cell_artifact_name

    # Verify scripts/campaign describe and list succeed
    desc = subprocess.run(
        [sys.executable, str(REPO / "scripts/campaign"), "describe", "covid/dp_union_04"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "covid_dp_union_04" in desc.stdout
    assert "campaigns/covid/dp_union_04/readout.py" in desc.stdout

    lst = subprocess.run(
        [sys.executable, str(REPO / "scripts/campaign"), "list"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "covid/dp_union_04" in lst.stdout

    # Verify entry.py builds exact runner argv and unique filenames across all 7 thetas
    spec_data = json.loads(
        (REPO / "campaigns/covid/dp_union_04/campaign.json").read_text(encoding="utf-8"),
    )
    entry_spec = importlib.util.spec_from_file_location(
        "dp_union_04_entry", REPO / "campaigns/covid/dp_union_04/entry.py",
    )
    entry_mod = importlib.util.module_from_spec(entry_spec)
    assert entry_spec.loader is not None
    entry_spec.loader.exec_module(entry_mod)

    names = set()
    for block_name, block in spec_data["blocks"].items():
        if not block_name.endswith("_pilot"):
            continue
        cmd, artifact = entry_mod.build_argv(
            SimpleNamespace(block=block_name, platform="diamond_princess"),
            block,
            20200205,
            tmp_path,
        )
        assert "campaigns/covid/dp_union_04/runner.py" in cmd
        assert "--theta" in cmd
        expected_name = cell_artifact_name("union_niid", block["args"]["theta"], 20200205)
        assert artifact.name == expected_name
        names.add(artifact.name)
    assert len(names) == 7


def test_adv140_unconsumed_arbitrary_top_level_picard_keys_fail_closed() -> None:
    """ADV-140: schema, PicardRunSpec loader, and DP-UNION-04 runner reject ANY unknown top-level key."""
    import json

    import jsonschema

    schema = json.loads((REPO / "schemas" / "picard_run_spec.schema.json").read_text(encoding="utf-8"))
    assert schema["additionalProperties"] is False

    base_raw = build_dp_union_04_run_spec(theta=2000.0, seed=42, arm_id="union_niid")
    jsonschema.validate(instance=base_raw, schema=schema)

    for bad_key in ("voyage_overrides", "voyage_override", "disembarkation_overrides", "config_override"):
        mutated = dict(base_raw)
        mutated[bad_key] = {"effects_enabled": True}
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(instance=mutated, schema=schema)
        with pytest.raises(ValueError):
            PicardRunSpec.from_picard_dict(str(REPO), mutated)
        with pytest.raises(ValueError):
            apply_arm_controls_to_run_spec(
                mutated, {}, theta=2000.0, arm_controls={"dp_feb19_21_disembarkation": True},
            )


def test_picard_run_spec_schema_accepts_null_overrides(tmp_path: Path) -> None:
    """Explicit null config_overrides and pathogen_overrides remain valid no-op run specs."""
    import json

    import jsonschema

    schema = json.loads((REPO / "schemas" / "picard_run_spec.schema.json").read_text(encoding="utf-8"))
    spec_payload = {
        "catalog": {
            "platform_id": "diamond_princess",
            "pathogen_bundle_id": "active_profiles",
        },
        "run": {
            "random_seed": 42,
            "num_epochs": 1,
        },
        "config_overrides": None,
        "pathogen_overrides": None,
    }
    jsonschema.validate(instance=spec_payload, schema=schema)

    spec_path = tmp_path / "null_overrides_spec.json"
    spec_path.write_text(json.dumps(spec_payload), encoding="utf-8")
    loaded = PicardRunSpec.from_picard_json(str(REPO), str(spec_path))
    assert loaded.platform_id == "diamond_princess"
    assert loaded.num_epochs == 1
