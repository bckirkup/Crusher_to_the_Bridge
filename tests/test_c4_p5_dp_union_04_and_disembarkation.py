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
    design = load_dp_union_04_raw(DP04_DESIGN_PATH, repo_root=REPO)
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
    assert sel["status"] == "LOCKED"
    assert sel["selection_rule"] == "equivalence_set_parsimony_tiebreak"
    assert sel["theta_star"] == pytest.approx(3.16e6)
    assert sel["held_out_targets_read"] is False
    assert sel["blocked_targets_scored"] == []


def test_dp_union_04_schedules_all_four_virological_sensitivity_arms() -> None:
    """ADV-005 / ADV-066: all 4 pre-registered sensitivity arms emit distinct pathogen overrides."""
    assert len(SENSITIVITY_ARMS) == 4
    assert len(ALL_ARM_IDS) == 5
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

    gt_arm = scheduled["sens_onset_peaked_viable_gt"][0]["pathogen_overrides"][PATHOGEN_ID]
    assert gt_arm["emission_shape"]["source_family"] == "onset_peaked_viable_gt_sensitivity_adv005"


def test_ship_simulation_disembarkation_schedule_enforces_day25_and_day28_census() -> None:
    """ADV-053 integration test: real ShipSimulation enforces Day-25 <= 3,451 and Day-28 <= 3,183."""
    raw = build_dp_union_04_run_spec(theta=1e2, seed=20200205, num_epochs=30, repo_root=REPO)
    raw["config_overrides"]["epoch_duration_hours"] = 24
    raw["config_overrides"]["voyage"]["epoch_duration_hours"] = 24
    raw["config_overrides"]["voyage"]["total_epochs"] = 30
    spec = PicardRunSpec.from_picard_dict(str(REPO), raw)
    sim = ShipSimulation(spec, display=False)
    with contextlib.redirect_stdout(io.StringIO()):
        sim.initialize()
        for _ in range(30):
            sim.step()

    telem = sim.disembarkation_telemetry
    assert telem is not None
    assert telem["enabled"] is True
    census = telem["aboard_census_by_day"]
    assert census["0"] == 3711
    assert census["25"] <= 3451
    assert census["28"] <= 3183
    assert telem["total_disembarked"] > 0
