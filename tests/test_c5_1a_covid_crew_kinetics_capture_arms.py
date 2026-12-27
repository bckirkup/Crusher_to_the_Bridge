"""Cycle 5 Stage 1A/1B Code Closures (ADV-084, ADV-085, ADV-029, ADV-086, ADV-093).

Comprehensive positive + negative control unit and bounded integration tests covering:
- Pillar 1 (ADV-084): Fleet-wide 83-hull zone_function preservation (0 SelfLaundry -> crew_service),
  realistic 6-department Diamond Princess crew complement, elimination of exempt_work_zones x
  exempt_fraction double-thinning, crew_berthing reconciliation, and fail-closed [0.20, 0.30] gate.
- Pillar 2 (ADV-085 / ADV-029): Transparently digitized PRIMARY_CULTURE_VIABLE_DAILY curve,
  Lauer 2020 ancestral incubation, min_latent_days eclipse floor, intrinsic + growth-weighted
  realized unsaturated GT in [4.5, 6.0] d, and provenance register / prose reconciliation.
- Pillar 3 (ADV-086): Mild-COVID outpatient recovery_day=12 & subclinical specimen-time audit,
  ban on unweighted all-cell capture PASS (founder-class median AND pooled ex_index required),
  pre-stratified paired seeding (zero outcome-coupled stopping), full bootstrap 95% equivalence
  set (no lowest-theta tiebreak), and 0-3 d reporting-lag sensitivity.
- Pillar 4 (ADV-093): All 5 mandatory sensitivity arms (4 virological + Davies flat adult
  susceptibility), physical_units=True default (E_peak * k == theta within 1e-9), 100% cell
  observation/reach provenance & exposure_cap_status, fail-closed single-seed fit_theta guard,
  and NPY_DISABLE_CPU_FEATURES Docker pin.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from campaigns.covid.dp_union_04.readout import (
    assert_crew_exemption_share_in_range,
    compute_reporting_lag_sensitivity,
    evaluate_crew_exemption_window,
    evaluate_crew_policy_assignment,
    evaluate_rung,
    evaluate_t4_founder_class,
    select_theta_equivalence_set,
)
from campaigns.covid.dp_union_04.runner import (
    ALL_ARM_IDS,
    PRIMARY_ARM_ID,
    REPORTING_LAG_DAYS,
    SENSITIVITY_ARMS,
    _enable_provenance,
    build_dp_union_04_run_spec,
    build_prestratified_paired_plan,
    run_adaptive_founder_quota,
    run_prestratified_paired_seeding,
    schedule_sensitivity_arms,
)
from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
from crusher_labs.protocol_engine import _zone_matches_function
from engines.infection_dynamics_bridge import IllnessStatus, InfectionStatus, KorkinAgent
from orchestrator_init import load_spatial_layout
from picard_framework.covid_boarding_screen import (
    QuarantineAttributionLedger,
    ScreenCell,
    cell_payload,
    load_design,
    run_fit_spec,
)
from picard_framework.covid_hull_scenarios import load_hull_scenarios
from picard_framework.covid_theta_fit import (
    PRIMARY_CULTURE_VIABLE_DAILY,
    compute_intrinsic_gt_and_growth_rate,
    exponential_dose_response_overrides,
    fit_theta,
    load_covid_profile,
    theta_profile_overrides,
    with_ancestral_incubation,
)
from picard_framework.run_spec import PicardRunSpec
from picard_framework.simulation.ship_simulation import ShipSimulation

REPO = Path(__file__).resolve().parent.parent
PATHOGEN_ID = "sars_cov2_resp"
DIAMOND = "diamond_princess_2020"


def _load_json(relpath: str) -> Any:
    return json.loads((REPO / relpath).read_text(encoding="utf-8"))


def _synthetic_dp04_cell(
    *,
    theta: float,
    seed: int,
    is_founder: bool = True,
    kagoshima_ashore: bool = True,
    before_share: float = 0.175,
    during_passenger: float = 250.0,
    during_crew: float = 20.0,
    capture_serial_icc: float = 0.80,
    confirmed_ex_index: int = 200,
    infections_ex_index: int = 250,
    realized_exempt_share: float = 0.2565,
    realized_exempt_crew_count: int = 268,
    assigned_exempt_crew_count: int = 268,
    crew_total: int = 1045,
    crew_berthing_conserved: bool = True,
    mixed_status_cabins: int = 0,
    pre_day16_attack_rate: float | None = 0.01,
) -> dict[str, Any]:
    return {
        "cell": {"theta": theta, "seed": seed, "arm_id": "union_niid"},
        "dp_union_04_arm_id": "union_niid",
        "is_founder": is_founder,
        "ignition_day": 7.0 if is_founder else None,
        "kagoshima_index_ashore": kagoshima_ashore,
        "before_share": before_share,
        "during_passenger": during_passenger,
        "during_crew": during_crew,
        "capture_serial_icc": capture_serial_icc,
        "capture_ex_index_confirmed": confirmed_ex_index,
        "capture_ex_index_eligible": infections_ex_index,
        "realized_exempt_share": realized_exempt_share,
        "realized_exempt_crew_count": realized_exempt_crew_count,
        "assigned_exempt_share": assigned_exempt_crew_count / crew_total,
        "assigned_exempt_crew_count": assigned_exempt_crew_count,
        "crew_total": crew_total,
        "crew_berthing_conserved": crew_berthing_conserved,
        "mixed_status_cabins": mixed_status_cabins,
        "pre_day16_attack_rate": pre_day16_attack_rate,
        "has_observation_provenance": True,
        "has_reach_provenance": True,
        "exposure_cap_status": {"enabled": True, "any_capped": False},
    }


def _t4_specimen_cell(
    *,
    theta: float,
    seed: int,
    is_founder: bool,
    positive: int,
    currently_symptomatic: int,
) -> dict[str, Any]:
    cell = _synthetic_dp04_cell(theta=theta, seed=seed, is_founder=is_founder)
    rows = [
        {
            "agent_id": 10_000 + i,
            "positive": True,
            "day": 20,
            "currently_symptomatic_at_specimen": i < currently_symptomatic,
        }
        for i in range(positive)
    ]
    rows.append({
        "agent_id": 99_999,
        "positive": True,
        "day": 32,
        "currently_symptomatic_at_specimen": True,
    })
    cell["campaign_specimen_log"] = rows
    return cell


# ── Pillar 1: ADV-084 ────────────────────────────────────────────────────


def test_adv084_zone_function_preserved_fleetwide_and_zero_self_laundry_as_crew_service() -> None:
    """Fleet-wide 83-hull generality: SelfLaundry never matches crew_service; zone_function preserved."""
    layouts = sorted((REPO / "data/platforms").glob("*/spatial_layout.json"))
    assert len(layouts) >= 83

    laundry_checked = 0
    for layout_path in layouts:
        rel_layout = str(layout_path.relative_to(REPO))
        zones_list = load_spatial_layout({"ship_graph": {"spatial_layout": rel_layout}})
        assert zones_list, f"Empty zones in {layout_path}"
        for z in zones_list:
            zid = str(z.get("name") or z.get("id") or "")
            zf = str(z.get("zone_function") or "")
            if "selflaundry" in zid.lower() or "self_laundry" in zid.lower():
                laundry_checked += 1
                assert zf == "public_entertainment", f"{layout_path}: {zid} has zone_function={zf!r}"
                assert not _zone_matches_function(zid, str(z.get("type") or ""), z, "crew_service")

    assert laundry_checked > 0

    # Negative control: even if zone_function metadata is missing, SelfLaundry never matches crew_service.
    assert not _zone_matches_function("Deck8_SelfLaundry", "Public_Venue", {}, "crew_service")
    assert _zone_matches_function("Deck2_CrewLaundry", "Crew_Space", {}, "crew_service")

    # Live ShipSimulation preserves zone_function on KorkinShipEngine.zones.
    raw = build_dp_union_04_run_spec(theta=1e4, seed=20200205, num_epochs=2, repo_root=REPO)
    spec = PicardRunSpec.from_picard_dict(str(REPO), raw)
    sim = ShipSimulation(spec, display=False)
    with contextlib.redirect_stdout(io.StringIO()):
        sim.initialize()
    eng_zones = sim.engine.zones
    assert eng_zones
    assert all("zone_function" in z for z in eng_zones)
    for z in eng_zones:
        zid = str(z.get("id") or z.get("name") or "")
        if "selflaundry" in zid.lower():
            assert z["zone_function"] == "public_entertainment"


def test_adv084_diamond_princess_crew_departments_and_fail_closed_exemption_gate() -> None:
    """Realistic DP crew departments yield 210-315 active crew; out-of-range shares fail closed."""
    scenarios = load_hull_scenarios()
    dp = scenarios[DIAMOND]
    crew_roles = {rc.class_id: rc.count for rc in dp.role_classes if rc.role_group == "crew"}
    assert sum(crew_roles.values()) == 1045
    assert {
        "Hotel_Steward",
        "crew_galley",
        "crew_engineering",
        "crew_medical",
        "crew_bridge",
        "crew_general",
    } == set(crew_roles)
    assert crew_roles["Hotel_Steward"] > 0

    # Positive control: realistic 268/1045 = 0.2565 passes.
    ok_cells = [
        _synthetic_dp04_cell(theta=1e4, seed=20200205 + i, realized_exempt_share=268 / 1045)
        for i in range(6)
    ]
    win_ok = evaluate_crew_exemption_window(ok_cells)
    assert win_ok["ok"] is True
    assert 0.20 <= win_ok["median_share"] <= 0.30
    assert_crew_exemption_share_in_range(ok_cells)

    # Negative controls: collapsed 29-40/1045 (double-filter collapse) and >0.30 MUST fail closed!
    for bad_count in (29, 40, 180, 350):
        bad_cells = [
            _synthetic_dp04_cell(
                theta=1e4,
                seed=20200205 + i,
                realized_exempt_share=bad_count / 1045,
                realized_exempt_crew_count=bad_count,
            )
            for i in range(6)
        ]
        win_bad = evaluate_crew_exemption_window(bad_cells)
        assert win_bad["ok"] is False, f"Expected fail-closed for {bad_count}/1045"
        with pytest.raises(ValueError, match="ADV-084"):
            assert_crew_exemption_share_in_range(bad_cells)

    # Rung admissibility fails closed when crew exemption collapses even if all other legs pass.
    collapsed_rung = [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200205 + i,
            kagoshima_ashore=(i % 2 == 0),
            realized_exempt_share=35 / 1045,
            realized_exempt_crew_count=35,
        )
        for i in range(20)
    ]
    rung_res = evaluate_rung(1e4, collapsed_rung)
    assert rung_res["crew_exemption_window"]["ok"] is False
    assert rung_res["admissible"] is False


def test_adv084_assignment_gate_separates_saturated_depletion_and_fails_closed() -> None:
    """Saturated healthy-working depletion is diagnostic; assignment defects still fail closed."""
    saturated_cells = [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200205 + i,
            realized_exempt_share=136 / 1045,
            realized_exempt_crew_count=136,
            pre_day16_attack_rate=0.50,
        )
        for i in range(8)
    ]
    saturated = evaluate_crew_exemption_window(saturated_cells, require_present=True)
    assert saturated["ok"] is True
    assert saturated["assignment_gate"]["ok"] is True
    assert saturated["assignment_gate"]["n_in_range"] == 8
    assert saturated["activation_gate"]["evaluated"] is False
    assert saturated["saturated_depletion_diagnostic"]["active"] is True
    assert saturated["saturated_depletion_diagnostic"]["below_range_count"] == 8
    assert_crew_exemption_share_in_range(saturated_cells)

    for bad_assigned_count in (180, 350):
        bad_assignment = evaluate_crew_exemption_window(
            [
                _synthetic_dp04_cell(
                    theta=1e4,
                    seed=20200205 + i,
                    assigned_exempt_crew_count=bad_assigned_count,
                    realized_exempt_share=0.13,
                    realized_exempt_crew_count=136,
                    pre_day16_attack_rate=0.50,
                )
                for i in range(8)
            ],
            require_present=True,
        )
        assert bad_assignment["assignment_gate"]["ok"] is False
        assert bad_assignment["ok"] is False

    unsaturated_depleted = evaluate_crew_exemption_window(
        [
            _synthetic_dp04_cell(
                theta=3160.0,
                seed=20200205 + i,
                realized_exempt_share=0.13,
                realized_exempt_crew_count=136,
                pre_day16_attack_rate=0.01,
            )
            for i in range(8)
        ],
        require_present=True,
    )
    assert unsaturated_depleted["assignment_gate"]["ok"] is True
    assert unsaturated_depleted["activation_gate"]["evaluated"] is True
    assert unsaturated_depleted["activation_gate"]["ok"] is False
    assert unsaturated_depleted["ok"] is False

    mixed_cabins = [
        _synthetic_dp04_cell(
            theta=3160.0,
            seed=20200205,
            mixed_status_cabins=1,
            pre_day16_attack_rate=0.01,
        ),
    ]
    mixed = evaluate_crew_exemption_window(mixed_cabins, require_present=True)
    assert mixed["assignment_gate"]["mixed_status_cabin_cell_count"] == 1
    assert mixed["assignment_gate"]["ok"] is False
    assert mixed["ok"] is False

    unconserved = evaluate_crew_exemption_window(
        [
            _synthetic_dp04_cell(
                theta=3160.0,
                seed=20200205,
                crew_berthing_conserved=False,
                pre_day16_attack_rate=0.01,
            ),
        ],
        require_present=True,
    )
    assert unconserved["assignment_gate"]["crew_berthing_unconserved_count"] == 1
    assert unconserved["assignment_gate"]["ok"] is False
    assert unconserved["ok"] is False

    missing_regime = evaluate_crew_exemption_window(
        [_synthetic_dp04_cell(theta=3160.0, seed=20200205, pre_day16_attack_rate=None)],
        require_present=True,
    )
    assert missing_regime["regime_evidence_missing"] is True
    assert missing_regime["assignment_gate"]["ok"] is True
    assert missing_regime["activation_gate"]["ok"] is True
    assert missing_regime["ok"] is False


# ── Pillar 2: ADV-085 / ADV-029 ──────────────────────────────────────────


def test_adv085_primary_culture_viable_curve_shares_gt_and_eclipse_floor() -> None:
    """Primary-culture viable curve meets all ADV-085/ADV-029 biological and GT constraints."""
    active = load_covid_profile()
    edison_all = _load_json("data/pathogens/edison_10pathogen_profiles.json")["pathogens"]
    edison = next(p for p in edison_all if p["pathogen_id"] == PATHOGEN_ID)
    assert active["emission_shape"]["daily"] == edison["emission_shape"]["daily"]
    assert active["emission_shape"]["daily"] == [dict(r) for r in PRIMARY_CULTURE_VIABLE_DAILY]

    rows = active["emission_shape"]["daily"]
    masses = {
        int(r["day"]): float(r["detection_probability"]) * float(r["conditional_positive_relative_shape"])
        for r in rows
    }
    total = sum(masses.values())
    pre_share = sum(v for d, v in masses.items() if d < 0) / total
    post_day0_share = sum(v for d, v in masses.items() if d >= 1) / total
    ge8_share = sum(v for d, v in masses.items() if d >= 8) / total
    ge9_share = sum(v for d, v in masses.items() if d >= 9) / total
    max_viable_day = int(active["emission_shape"]["episodic_burst"]["max_viable_day"])

    assert 0.35 <= pre_share <= 0.55
    assert post_day0_share >= 0.10
    assert max_viable_day in {7, 8, 9}
    assert ge8_share <= 0.03
    assert ge9_share == pytest.approx(0.0)

    # Shipped catalog incubation stays synced with sentinel catalog (5.8/1.57, min_days=1.7);
    # scenario-level DP-UNION-04 / theta_profile_overrides applies Lauer 2020 ancestral (5.2/1.43).
    inc = active["incubation"]
    assert inc["median_days"] == pytest.approx(5.8)
    assert inc["dispersion"] == pytest.approx(1.57)
    assert inc["min_days"] == pytest.approx(1.7)
    assert inc["dose_log10_shortening"] == pytest.approx(0.0)
    assert active["min_latent_days"] == pytest.approx(1.7)

    ov_inc = theta_profile_overrides(active, 1e4)["incubation"]
    # Cycle 8 unification (ADV-085 / ADV-079): theta_profile_overrides preserves catalog Wei 2021 incubation.
    assert ov_inc["median_days"] == pytest.approx(inc["median_days"])
    assert ov_inc["dispersion"] == pytest.approx(inc["dispersion"])
    assert ov_inc["min_days"] == pytest.approx(1.7)

    # Analytical intrinsic GT under ancestral Lauer 2020 incubation lands in [4.5, 6.0] d
    ancestral = with_ancestral_incubation(active)
    gt_stats = compute_intrinsic_gt_and_growth_rate(ancestral, r0=2.5)
    assert 4.5 <= gt_stats["intrinsic_gt_mean_days"] <= 6.0

    # Verify zero pre-eclipse emission and zero post-max_viable_day emission at agent level
    agent = KorkinAgent(1, "passenger_general", False, "C1", "D1", "C1", "L1", ["home"] * 24)
    n_days = len(rows)
    agent.infections[PATHOGEN_ID] = {
        "status": InfectionStatus.INFECTED,
        "infection_epoch": 0,
        "infection_age_days": 1.0,
        "incubation_days": 5.2,
        "illness_status": IllnessStatus.NOT_ILL,
        "emission_shape_occurrence": [0.0] * n_days,
        "emission_shape_burst": [1.0] * n_days,
        "shedding_multiplier": 1.0,
    }
    assert agent.get_pathogen_shedding(PATHOGEN_ID, active) == pytest.approx(0.0)

    # Day +9 (age 14.2, onset 5.2 -> floor(9.0)=9 > max_viable_day=8): 0.0 emission
    agent.infections[PATHOGEN_ID]["infection_age_days"] = 14.2
    agent.infections[PATHOGEN_ID]["illness_status"] = IllnessStatus.SYMPTOMATIC
    assert agent.get_pathogen_shedding(PATHOGEN_ID, active) == pytest.approx(0.0)

    # Negative control: zero stale max_viable_day = 3 or 75.88% notes in active_profiles.json
    notes_blob = json.dumps(active)
    assert "max_viable_day = 3" not in notes_blob
    assert "75.88%" not in notes_blob

    # Provenance register records PRIMARY_CULTURE_VIABLE_DAILY, Lauer 2020, and recovery_day 12
    reg_text = (REPO / "docs/parameter_provenance_register.md").read_text(encoding="utf-8")
    assert "PRIMARY_CULTURE_VIABLE_DAILY" in reg_text
    assert "Lauer et al. 2020" in reg_text
    assert "Schneider et al. 2021" in reg_text


# ── Pillar 3: ADV-086 ────────────────────────────────────────────────────


def test_adv086_mild_covid_symptom_duration_and_subclinical_audit_fields() -> None:
    """ADV-086: recovery_day=12 matches outpatient mild-COVID duration; subclinical audited explicitly."""
    active = load_covid_profile()
    assert active["recovery_day"] == 12
    assert active["observation_model"]["episode_reporting_window_days"] == pytest.approx(12.0)
    assert active["observation_model"]["syndrome_case_eligibility_by_severity"] == [0.0, 0.0, 1.0, 1.0, 1.0]

    mod = SyndromicSurveillance(
        SyndromicParams(),
        symptom_severity_profiles={PATHOGEN_ID: active},
    )
    a_sub = {
        "agent_id": 10,
        "role": "passenger",
        "agent_class": "passenger_general",
        "age_band": "65-74",
        "pathogen_infections": {
            PATHOGEN_ID: {
                "infection_epoch": 0,
                "epochs_since_symptom_onset": 72,
                "illness": "SYMPTOMATIC",
                "symptom_severity": "subclinical",
                "symptom_severity_peak": "subclinical",
            }
        },
    }
    a_mild = {
        "agent_id": 11,
        "role": "passenger",
        "agent_class": "passenger_general",
        "age_band": "65-74",
        "pathogen_infections": {
            PATHOGEN_ID: {
                "infection_epoch": 0,
                "epochs_since_symptom_onset": 216,
                "illness": "SYMPTOMATIC",
                "symptom_severity": "mild",
                "symptom_severity_peak": "mild",
            }
        },
    }
    mod._log_campaign_specimens(
        [a_sub, a_mild],
        epoch=336,
        pathogen_id=PATHOGEN_ID,
        roster=[10, 11],
        positive={10, 11},
    )
    log = mod.campaign_specimen_log(PATHOGEN_ID)
    assert len(log) == 2
    by_id = {int(r["agent_id"]): r for r in log}
    assert by_id[10]["subclinical_at_specimen"] is True
    assert by_id[10]["onset_severity_eligible"] is False
    assert by_id[10]["currently_symptomatic_at_specimen"] is False
    assert by_id[10]["currently_any_symptom_at_specimen"] is True

    assert by_id[11]["subclinical_at_specimen"] is False
    assert by_id[11]["onset_severity_eligible"] is True
    assert by_id[11]["currently_symptomatic_at_specimen"] is True


def test_adv086_capture_bans_unweighted_all_cell_pass_positive_and_negative() -> None:
    """ADV-086: extinction-inflated unweighted capture mean CANNOT pass; requires founder AND pooled ex_index."""
    # Negative control 1: 15 extinction cells (capture=1.0) + 5 founder cells (capture=0.50)
    # Unweighted all-cell mean = 0.875 (>= 0.67), but founder median = 0.50 (< 0.67) -> MUST FAIL!
    cells_ext = [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200205 + i,
            is_founder=False,
            capture_serial_icc=1.0,
            confirmed_ex_index=1,
            infections_ex_index=1,
        )
        for i in range(15)
    ] + [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200305 + i,
            is_founder=True,
            kagoshima_ashore=(i % 2 == 0),
            capture_serial_icc=0.50,
            confirmed_ex_index=100,
            infections_ex_index=200,
        )
        for i in range(5)
    ]
    res_ext = evaluate_rung(1e4, cells_ext, require_kagoshima_balance=False)
    assert res_ext["medians"]["capture_unweighted_all_cell_diagnostic"] > 0.80
    assert res_ext["medians"]["capture_serial_icc"] == pytest.approx(0.50)
    assert res_ext["legs"]["capture_serial_icc"] is False
    assert res_ext["admissible"] is False

    # Negative control 2: founder median >= 0.67 (0.72), but pooled ex_index < 0.67 (heavy low-capture founders)
    cells_split = [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200405 + i,
            is_founder=True,
            kagoshima_ashore=(i % 2 == 0),
            capture_serial_icc=0.72,
            confirmed_ex_index=36,
            infections_ex_index=50,
        )
        for i in range(12)
    ] + [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200505 + i,
            is_founder=True,
            kagoshima_ashore=(i % 2 == 0),
            capture_serial_icc=0.50,
            confirmed_ex_index=500,
            infections_ex_index=1000,
        )
        for i in range(8)
    ]
    res_split = evaluate_rung(1e4, cells_split, require_kagoshima_balance=True)
    assert res_split["medians"]["capture_serial_icc"] >= 0.67
    assert res_split["medians"]["capture_serial_icc_pooled_ex_index"] < 0.67
    assert res_split["legs"]["capture_serial_icc"] is False
    assert res_split["admissible"] is False

    # Positive control: BOTH founder median >= 0.67 AND pooled ex_index >= 0.67 PASS!
    cells_ok = [
        _synthetic_dp04_cell(
            theta=1e4,
            seed=20200605 + i,
            is_founder=True,
            kagoshima_ashore=(i % 2 == 0),
            capture_serial_icc=0.78,
            confirmed_ex_index=195,
            infections_ex_index=250,
        )
        for i in range(20)
    ]
    res_ok = evaluate_rung(1e4, cells_ok, require_kagoshima_balance=True)
    assert res_ok["medians"]["capture_serial_icc"] >= 0.67
    assert res_ok["medians"]["capture_serial_icc_pooled_ex_index"] >= 0.67
    assert res_ok["legs"]["capture_serial_icc"] is True
    assert res_ok["admissible"] is True


def test_adv086_t4_founder_class_specimen_weighting_and_fizzle_controls() -> None:
    """n=1 fizzles remain diagnostic-only; founder median and pooled specimen weighting gate T4."""
    passing_founders = [
        _t4_specimen_cell(
            theta=3160.0, seed=20200205, is_founder=True,
            positive=100, currently_symptomatic=55,
        ),
        _t4_specimen_cell(
            theta=3160.0, seed=20200206, is_founder=True,
            positive=200, currently_symptomatic=104,
        ),
        _t4_specimen_cell(
            theta=3160.0, seed=20200207, is_founder=True,
            positive=300, currently_symptomatic=141,
        ),
    ]
    base = evaluate_t4_founder_class(passing_founders)
    assert base["pass"] is True
    assert base["founder_class_median"] == pytest.approx(0.48)
    assert base["founder_class_pooled_specimen_weighted"] == pytest.approx(0.50)
    assert base["positive_specimens"] == 600

    fizzle_high = _t4_specimen_cell(
        theta=3160.0, seed=20200208, is_founder=False,
        positive=1, currently_symptomatic=0,
    )
    with_fizzle = evaluate_t4_founder_class([*passing_founders, fizzle_high])
    assert with_fizzle["pass"] is True
    assert with_fizzle["founder_class_median"] == pytest.approx(
        base["founder_class_median"],
    )
    assert with_fizzle["founder_class_pooled_specimen_weighted"] == pytest.approx(
        base["founder_class_pooled_specimen_weighted"],
    )
    assert with_fizzle["all_cell_mean_diagnostic"] - base["all_cell_mean_diagnostic"] > 0.10

    fizzle_low = _t4_specimen_cell(
        theta=3160.0, seed=20200209, is_founder=False,
        positive=1, currently_symptomatic=1,
    )
    with_low_fizzle = evaluate_t4_founder_class([*passing_founders, fizzle_low])
    assert with_low_fizzle["pass"] is True
    assert with_low_fizzle["founder_class_median"] == pytest.approx(
        base["founder_class_median"],
    )
    assert with_low_fizzle["founder_class_pooled_specimen_weighted"] == pytest.approx(
        base["founder_class_pooled_specimen_weighted"],
    )
    assert base["all_cell_mean_diagnostic"] - with_low_fizzle[
        "all_cell_mean_diagnostic"
    ] > 0.10

    failing_founders = [
        _t4_specimen_cell(
            theta=3160.0, seed=20200305 + i, is_founder=True,
            positive=100, currently_symptomatic=70 - i,
        )
        for i in range(3)
    ]
    fail_base = evaluate_t4_founder_class(failing_founders)
    assert fail_base["pass"] is False
    assert fail_base["founder_class_median"] == pytest.approx(0.31)
    fail_with_fizzle = evaluate_t4_founder_class([*failing_founders, fizzle_high])
    assert fail_with_fizzle["pass"] is False
    assert fail_with_fizzle["founder_class_median"] == pytest.approx(
        fail_base["founder_class_median"],
    )
    assert 0.44 <= fail_with_fizzle["all_cell_mean_diagnostic"] <= 0.50

    heavy_low = [
        _t4_specimen_cell(
            theta=3160.0, seed=20200405, is_founder=True,
            positive=2, currently_symptomatic=1,
        ),
        _t4_specimen_cell(
            theta=3160.0, seed=20200406, is_founder=True,
            positive=2, currently_symptomatic=1,
        ),
        _t4_specimen_cell(
            theta=3160.0, seed=20200407, is_founder=True,
            positive=100, currently_symptomatic=60,
        ),
    ]
    weighted = evaluate_t4_founder_class(heavy_low)
    assert weighted["founder_class_median"] == pytest.approx(0.50)
    assert weighted["founder_class_pooled_specimen_weighted"] == pytest.approx(
        42 / 104,
    )
    assert weighted["pass"] is False


def test_adv086_t4_specimen_audit_fallback_counts_current_symptomatic() -> None:
    """The compact receipt audit shape is a valid T4 source when the row log is absent."""
    cell = _synthetic_dp04_cell(theta=3160.0, seed=20200205, is_founder=True)
    cell["specimen_time_audit"] = {
        "positive_specimens_through_day31": 10,
        "currently_symptomatic_at_specimen": {"count": 5, "share": 0.5},
    }
    result = evaluate_t4_founder_class([cell])
    assert result["positive_specimens"] == 10
    assert result["founder_class_median"] == pytest.approx(0.50)
    assert result["founder_class_pooled_specimen_weighted"] == pytest.approx(0.50)
    assert result["pass"] is True


def test_adv086_t4_zero_positive_founders_fail_closed() -> None:
    """T4 cannot pass when no founder-class positive specimens exist through Day 31."""
    zero_positive = _t4_specimen_cell(
        theta=3160.0, seed=20200205, is_founder=True,
        positive=0, currently_symptomatic=0,
    )
    result = evaluate_t4_founder_class([zero_positive])
    assert result["evaluable"] is False
    assert result["pass"] is False
    assert result["positive_specimens"] == 0


def test_adv086_t4_evaluation_is_serialized_on_rung_readout() -> None:
    """evaluate_rung exposes founder-class primary T4 plus all-cell fizzle diagnostics."""
    cells = [
        _t4_specimen_cell(
            theta=3160.0, seed=20200205 + i, is_founder=True,
            positive=10, currently_symptomatic=5,
        )
        for i in range(3)
    ]
    cells.append(_t4_specimen_cell(
        theta=3160.0, seed=20200208, is_founder=False,
        positive=1, currently_symptomatic=0,
    ))
    rung = evaluate_rung(3160.0, cells, require_kagoshima_balance=False)
    t4 = rung["t4_evaluation"]
    assert t4["n_founder"] == 3
    assert t4["positive_specimens"] == 30
    assert t4["founder_class_median"] == pytest.approx(0.50)
    assert t4["founder_class_pooled_specimen_weighted"] == pytest.approx(0.50)
    assert t4["all_cell_mean_diagnostic"] == pytest.approx((1.5 + 1.0) / 4)
    assert t4["pass"] is True


def test_decomp02b_v4_receipt_readonly_replay_assignment_realized_and_t4() -> None:
    """Frozen 45-cell v4 receipt replay: strict hygiene fixed accounting without weakening targets."""
    receipt = _load_json("docs/covid/covid_dp_route_decomp_02b_receipt_v4.json")
    primary_cells = receipt["aggregate"]["cells"]
    sensitivity_cells = receipt["aggregate"]["sensitivity"]["cells"]
    all_cells = [*primary_cells, *sensitivity_cells]
    assert len(all_cells) == 45

    assignment = evaluate_crew_policy_assignment(all_cells, require_present=True)
    assert assignment["ok"] is True
    assert assignment["n_cells"] == 45
    assert assignment["n_in_range"] == 45
    assert assignment["violation_count"] == 0
    assert assignment["mixed_status_cabins_total"] == 0
    assert assignment["min_share"] == pytest.approx(268 / 1045)
    assert assignment["max_share"] == pytest.approx(268 / 1045)

    unsaturated_reported = 0
    unsaturated_in_range = 0
    crew_by_theta = {}
    for theta in (1000.0, 1780.0, 3160.0, 5620.0):
        cells = [c for c in primary_cells if c["theta"] == theta]
        summary = evaluate_crew_exemption_window(cells, require_present=True)
        crew_by_theta[theta] = summary
        assert summary["regime"] == "unsaturated"
        assert summary["assignment_gate"]["n_in_range"] == 8
        assert summary["activation_gate"]["evaluated"] is True
        assert summary["activation_gate"]["ok"] is True
        unsaturated_reported += summary["activation_gate"]["n_reported"]
        unsaturated_in_range += summary["activation_gate"]["n_in_range"]
    assert unsaturated_reported == 32
    assert unsaturated_in_range == 32

    saturated_cells = [c for c in primary_cells if c["theta"] == 10000.0]
    saturated = evaluate_crew_exemption_window(saturated_cells, require_present=True)
    crew_by_theta[10000.0] = saturated
    assert saturated["regime"] == "saturated"
    assert saturated["assignment_gate"]["ok"] is True
    assert saturated["activation_gate"]["evaluated"] is False
    assert saturated["ok"] is True
    assert saturated["saturated_depletion_diagnostic"]["active"] is True
    assert saturated["saturated_depletion_diagnostic"]["below_range_count"] == 3
    assert saturated["saturated_depletion_diagnostic"]["min_share"] == pytest.approx(
        0.13014354066985645,
    )

    exponential = next(
        c for c in sensitivity_cells if c["arm_id"] == "sens_exponential_dose_response"
    )
    sens_summary = evaluate_crew_exemption_window([exponential], require_present=True)
    assert sens_summary["regime"] == "saturated"
    assert sens_summary["assignment_gate"]["ok"] is True
    assert sens_summary["activation_gate"]["evaluated"] is False
    assert sens_summary["saturated_depletion_diagnostic"]["below_range_count"] == 1

    t4_by_theta = {
        theta: evaluate_t4_founder_class(
            [c for c in primary_cells if c["theta"] == theta],
            primary=crew_by_theta[theta]["regime"] == "unsaturated",
        )
        for theta in (1000.0, 1780.0, 3160.0, 5620.0, 10000.0)
    }
    t4_3160 = t4_by_theta[3160.0]
    assert t4_3160["n_founder"] == 1
    assert t4_3160["positive_specimens"] == 717
    assert t4_3160["founder_class_median"] == pytest.approx(0.41283124128312415)
    assert t4_3160["founder_class_pooled_specimen_weighted"] == pytest.approx(
        0.41283124128312415,
    )
    assert t4_3160["all_cell_mean_diagnostic"] == pytest.approx(0.5485370036559541)
    assert t4_3160["all_cell_median_diagnostic"] == pytest.approx(0.48244729143548876)
    assert t4_3160["pass"] is False

    t4_5620 = t4_by_theta[5620.0]
    assert t4_5620["n_founder"] == 3
    assert t4_5620["positive_specimens"] == 2819
    assert t4_5620["founder_class_median"] == pytest.approx(0.42433862433862435)
    assert t4_5620["founder_class_pooled_specimen_weighted"] == pytest.approx(
        0.43135863781482797,
    )
    assert t4_5620["all_cell_mean_diagnostic"] == pytest.approx(0.3856487429045666)
    assert t4_5620["pass"] is False

    for theta in (1000.0, 1780.0, 3160.0, 5620.0):
        assert t4_by_theta[theta]["evaluable"] is True
        assert t4_by_theta[theta]["pass"] is False
    assert t4_by_theta[10000.0]["evaluable"] is False
    assert t4_by_theta[10000.0]["pass"] is False


def test_adv086_prestratified_paired_seeding_zero_outcome_coupled_stopping() -> None:
    """ADV-086: fixed pre-stratified paired seed block never stops conditionally on realized outcomes."""
    plan = build_prestratified_paired_plan(n_pairs=6, seed_base=20200205)
    assert len(plan) == 12
    assert [slot["prestratified_kagoshima_stratum"] for slot in plan] == ["ashore", "aboard"] * 6

    # Negative control: 0% founders vs 100% founders run the EXACT same fixed seed sequence.
    out_zero = run_prestratified_paired_seeding(
        theta=1e4,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="ashore": {
            "is_founder": False,
            "kagoshima_index_ashore": (kagoshima_stratum == "ashore"),
        },
        n_pairs=5,
        founder_quota_min=4,
        seed_budget_cap=10,
    )
    out_all = run_prestratified_paired_seeding(
        theta=1e4,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="ashore": {
            "is_founder": True,
            "kagoshima_index_ashore": (kagoshima_stratum == "ashore"),
        },
        n_pairs=5,
        founder_quota_min=4,
        seed_budget_cap=10,
    )
    assert out_zero["outcome_coupled_stopping"] is False
    assert out_all["outcome_coupled_stopping"] is False
    assert out_zero["seeds_run"] == out_all["seeds_run"]
    assert out_zero["n_seeds_run"] == 10
    assert out_all["n_seeds_run"] == 10
    assert out_all["pair_stratification_verified"] is True
    assert out_all["kagoshima_balance_met"] is True

    # Wrapper run_adaptive_founder_quota also runs fixed paired block with zero outcome-coupled stopping.
    wrapped = run_adaptive_founder_quota(
        theta=1e4,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="ashore": {
            "is_founder": True,
            "kagoshima_index_ashore": (kagoshima_stratum == "ashore"),
        },
        founder_quota_min=4,
        seed_budget_cap=12,
        n_pairs=5,
    )
    assert wrapped["outcome_coupled_stopping"] is False
    assert wrapped["n_seeds_run"] == 10


def test_adv086_full_bootstrap_equivalence_set_and_reporting_lag_sensitivity() -> None:
    """ADV-086: emits full equivalence set without lowest-theta tiebreak; computes 0-3 d reporting lag."""
    # Two indistinguishable admissible rungs -> status == EQUIVALENCE_SET, theta_star == None
    summaries_tied = [
        evaluate_rung(
            3.16e3,
            [_synthetic_dp04_cell(theta=3.16e3, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0)) for i in range(20)],
        ),
        evaluate_rung(
            1e4,
            [_synthetic_dp04_cell(theta=1e4, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0)) for i in range(20)],
        ),
    ]
    tied_sel = select_theta_equivalence_set(summaries_tied, n_resamples=300, seed=7)
    assert tied_sel["status"] == "EQUIVALENCE_SET"
    assert tied_sel["selection_rule"] == "bootstrap_95_ci_equivalence_set"
    assert tied_sel["theta_star"] is None
    assert len(tied_sel["final_equivalence_thetas"]) == 2

    # Single clearly separated winner -> status == LOCKED
    summaries_unique = [
        evaluate_rung(
            3.16e3,
            [
                _synthetic_dp04_cell(
                    theta=3.16e3, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0),
                    before_share=0.175, during_passenger=250.0,
                )
                for i in range(20)
            ],
        ),
        evaluate_rung(
            1e4,
            [
                _synthetic_dp04_cell(
                    theta=1e4, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0),
                    before_share=0.295, during_passenger=182.0,
                )
                for i in range(20)
            ],
        ),
    ]
    uniq_sel = select_theta_equivalence_set(summaries_unique, n_resamples=300, seed=7)
    assert uniq_sel["status"] == "LOCKED"
    assert uniq_sel["theta_star"] == pytest.approx(3.16e3)
    assert uniq_sel["final_equivalence_thetas"] == [pytest.approx(3.16e3)]

    # Reporting-lag sensitivity (0-3 d): shifting Day 14-15 onsets across Day 16 boundary reduces before_share
    lag_cells = [
        {
            "is_founder": True,
            "onset_curve": {
                "10": {"passenger": 1, "crew": 0},
                "15": {"passenger": 2, "crew": 0},
                "16": {"passenger": 3, "crew": 1},
                "18": {"passenger": 4, "crew": 1},
                "20": {"passenger": 4, "crew": 1},
                "22": {"passenger": 4, "crew": 1},
            },
        }
    ]
    lags = compute_reporting_lag_sensitivity(lag_cells)
    assert set(lags) == {"lag_0d", "lag_1d", "lag_2d", "lag_3d"}
    assert lags["lag_0d"]["before_share_median"] > lags["lag_1d"]["before_share_median"]
    assert lags["lag_1d"]["before_share_median"] > lags["lag_2d"]["before_share_median"]
    assert lags["lag_3d"]["before_share_median"] <= lags["lag_2d"]["before_share_median"]


# ── Pillar 4: ADV-093 ────────────────────────────────────────────────────


def test_adv093_all_five_sensitivity_arms_scheduled_in_campaign_and_runner() -> None:
    """ADV-093: 4 virological + Davies flat adult susceptibility arms scheduled across campaign/design/runner."""
    expected = {
        "sens_puhach_correlated_bursts",
        "sens_exponential_dose_response",
        "sens_day7_viable_cutoff",
        "sens_zhou_mask_rna",
        "sens_davies_flat_adult_susceptibility",
    }
    assert set(SENSITIVITY_ARMS) == expected
    assert len(ALL_ARM_IDS) == 6

    campaign = _load_json("campaigns/covid/dp_union_04/campaign.json")
    design = _load_json("picard_framework/runs/covid_dp_union_04_design.json")
    assert {a["arm_id"] for a in design["virological_sensitivity_arms"]} == expected
    block_arms = {b["args"].get("arm_id") for b in campaign["blocks"].values()}
    assert expected.issubset(block_arms)

    scheduled = schedule_sensitivity_arms(1e4, seeds=[20200205], repo_root=REPO)
    assert set(scheduled) == expected
    davies_dr = scheduled["sens_davies_flat_adult_susceptibility"][0]["pathogen_overrides"][PATHOGEN_ID]["dose_response"]
    for band in ("18-24", "18-34", "young_adult", "25-34", "35-44", "35-49", "adult", "45-54", "50-64", "middle_aged", "55+", "65-74", "senior", "75+"):
        assert davies_dr["susceptibility_by_age_band"][band] == pytest.approx(1.0)
    for youth in ("0-4", "5-17", "child"):
        assert davies_dr["susceptibility_by_age_band"][youth] == pytest.approx(0.5)


def test_adv093_exponential_physical_units_default_and_fit_theta_single_seed_guard() -> None:
    """ADV-093: exponential comparator defaults to physical_units=True (E_peak*k == theta); fit_theta fails closed."""
    profile = load_covid_profile()
    e_peak = 10.0 ** float(profile["emission_shape"]["peak_positive_log10_copies_per_day"])
    for theta in (1e3, 3.16e3, 1e4, 1e5):
        ov_default = exponential_dose_response_overrides(profile, theta)
        dr_default = ov_default["dose_response"]
        assert dr_default["model"] == "exponential"
        assert dr_default["match_mode"] == "n50"
        assert float(dr_default["susceptibility_scale"]) == pytest.approx(float(dr_default["k"]), rel=1e-9)
        ov = exponential_dose_response_overrides(profile, theta, match_mode="initial_slope")
        dr = ov["dose_response"]
        assert dr["model"] == "exponential"
        assert e_peak * float(dr["k"]) == pytest.approx(theta, rel=1e-9)
        assert float(dr["susceptibility_scale"]) == pytest.approx(float(dr["k"]), rel=1e-9)

    class _DummyObjective:
        def evaluate(self, theta: float, seed: int) -> Any:
            return SimpleNamespace(theta=theta, loss=(math.log10(theta) - 4.0) ** 2, seed=seed, details={})

    # Negative control: single-seed fit_theta fails closed by default.
    with pytest.raises(RuntimeError, match="Single-seed fit_theta"):
        fit_theta(_DummyObjective(), [1e3, 1e4, 1e5], seed=11)

    # Explicit legacy opt-in emits DeprecationWarning and runs.
    with pytest.warns(DeprecationWarning, match="allow_legacy_single_seed"):
        res = fit_theta(_DummyObjective(), [1e3, 1e4, 1e5], seed=11, allow_legacy_single_seed=True)
    assert res.theta == pytest.approx(1e4)


def test_adv093_dockerfiles_pin_numpy_cpu_features() -> None:
    """ADV-093: all 4 production Dockerfiles pin NPY_DISABLE_CPU_FEATURES for Intel/AMD parity."""
    for rel in (
        "Dockerfile",
        "deploy/aws/Dockerfile.analysis",
        "deploy/aws/Dockerfile.campaign",
        "deploy/aws/Dockerfile.design",
    ):
        txt = (REPO / rel).read_text(encoding="utf-8")
        assert 'NPY_DISABLE_CPU_FEATURES="X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"' in txt, rel
        assert "OPENBLAS_CORETYPE=NEHALEM" in txt, rel


def test_c5_1a_bounded_live_dp_cell_smoke_provenance_crew_berthing_and_lags(monkeypatch) -> None:
    """Bounded live Diamond Princess smoke cell verifies Pillars 1-4 end-to-end (< 15s)."""
    design = load_design(
        str(REPO / "picard_framework/runs/covid_dp_union_04_design.json"),
        repo_root=str(REPO),
    )
    scell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=1e4,
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=20200205,
        arm_id=PRIMARY_ARM_ID,
    )
    raw = build_dp_union_04_run_spec(theta=1e4, seed=20200205, num_epochs=18, repo_root=REPO)
    raw["config_overrides"]["epoch_duration_hours"] = 24
    raw["config_overrides"]["voyage"]["epoch_duration_hours"] = 24
    raw["config_overrides"]["voyage"]["total_epochs"] = 18
    raw["config_overrides"].setdefault("labs", {}).setdefault("wastewater_sequencing_grid", {})["enabled"] = False

    from picard_framework.simulation.ship_simulation import ShipSimulation

    monkeypatch.setattr(ShipSimulation, "_query_pcr_seq", lambda self, work: None)
    ledger = QuarantineAttributionLedger()
    with contextlib.redirect_stdout(io.StringIO()):
        sim = run_fit_spec(
            raw,
            repo_root=str(REPO),
            epoch_observer=ledger.observe,
            before_run=_enable_provenance,
        )
    cell = cell_payload(design, scell, sim, ledger, raw)
    cell["reporting_lag_sensitivity"] = compute_reporting_lag_sensitivity([cell], lags=REPORTING_LAG_DAYS)

    assert cell["has_observation_provenance"] is True
    assert cell["has_reach_provenance"] is True
    assert isinstance(cell.get("exposure_cap_status"), dict)
    assert cell["crew_total"] == 1045
    assert 210 <= cell["realized_exempt_crew_count"] <= 315
    assert 0.20 <= cell["realized_exempt_share"] <= 0.30
    assert 210 <= cell["assigned_exempt_crew_count"] <= 315
    assert 0.20 <= cell["assigned_exempt_share"] <= 0.30
    assert isinstance(cell.get("reporting_lag_sensitivity"), dict)
    assert set(cell["reporting_lag_sensitivity"]) == {"lag_0d", "lag_1d", "lag_2d", "lag_3d"}
    bw = cell.get("crew_berthing_witness")
    assert isinstance(bw, dict)
    assert bw.get("mode") == "cohort"
    assert 210 <= bw.get("working_count", 0) <= 315
    assert bw.get("working_count", 0) + bw.get("confined_count", 0) == 1045
    assert cell["assigned_exempt_crew_count"] == bw.get("working_count")
    assert cell["assigned_exempt_share"] == pytest.approx(
        bw.get("working_count", 0) / 1045,
    )
    assert cell["realized_exempt_crew_count"] <= bw.get("working_count", 0)
    assert bw.get("mixed_status_cabins") == 0

    # Cabin capacity preservation after quarantine cohorting (Devin #5):
    # crew_medical and crew_engineering cabins must never exceed their 2-person cap.
    assert any(z.get("cabin_size_by_class") for z in sim.engine.zones)
    for cls_name in ("crew_medical", "crew_engineering"):
        cls_agents = [a for a in sim.engine.agents if getattr(a, "agent_class", "") == cls_name]
        assert cls_agents
        max_occ = max(1 + len(getattr(a, "cabin_mate_ids", ()) or ()) for a in cls_agents)
        assert max_occ <= 2, f"{cls_name} cabin overfilled after cohorting: max_occ={max_occ}"


def test_c5_1a_real_worker_kagoshima_prestratification_and_batch_argv(monkeypatch) -> None:
    """Devin #1: real DP-UNION-04 worker and Batch entrypoint enforce ashore/aboard pairs."""
    from campaigns.covid.dp_union_04 import entry as dp04_entry
    from campaigns.covid.dp_union_04.runner import (
        preassigned_kagoshima_stratum_for_seed,
        run_single_cell,
    )

    # Batch entrypoint emits alternating --kagoshima-stratum ashore / aboard for paired seeds.
    block = {
        "artifact": "cell_union_niid_t3160_{seed}.json",
        "args": {
            "theta": 3160.0,
            "arm_id": "union_niid",
            "design": "picard_framework/runs/covid_dp_union_04_design.json",
        },
    }
    ns = SimpleNamespace(block="union_t3160_pilot", platform="diamond_princess")
    cmd_even, _ = dp04_entry.build_argv(ns, block, 20200205, REPO / "tmp_out")
    cmd_odd, _ = dp04_entry.build_argv(ns, block, 20200206, REPO / "tmp_out")
    assert "--kagoshima-stratum" in cmd_even
    assert cmd_even[cmd_even.index("--kagoshima-stratum") + 1] == "ashore"
    assert cmd_odd[cmd_odd.index("--kagoshima-stratum") + 1] == "aboard"
    assert preassigned_kagoshima_stratum_for_seed(20200205) == "ashore"
    assert preassigned_kagoshima_stratum_for_seed(20200206) == "aboard"

    # Real worker path crossing Kagoshima Day 3 (08:00-16:00) via 2h epochs (32 epochs = 64h)
    # so 2 live 3,711-agent cells sample Day 3 excursion hours (10:00-14:00) in ~15s.
    from campaigns.covid.dp_union_04 import runner as dp04_runner
    from picard_framework.simulation.ship_simulation import ShipSimulation

    orig_prepare = dp04_runner.prepare_cell_run_spec

    def _fast_prepare(*args, **kwargs):
        raw = orig_prepare(*args, **kwargs)
        raw.setdefault("config_overrides", {})["epoch_duration_hours"] = 2
        raw["config_overrides"].setdefault("voyage", {})["epoch_duration_hours"] = 2
        raw["config_overrides"]["voyage"]["total_epochs"] = 32
        return raw

    monkeypatch.setattr(dp04_runner, "prepare_cell_run_spec", _fast_prepare)
    monkeypatch.setattr(ShipSimulation, "_query_pcr_seq", lambda self, work: None)
    with contextlib.redirect_stdout(io.StringIO()):
        ashore_cell = run_single_cell(
            1e4, 20200205, num_epochs=32, repo_root=REPO, kagoshima_stratum="ashore",
        )
        aboard_cell = run_single_cell(
            1e4, 20200205, num_epochs=32, repo_root=REPO, kagoshima_stratum="aboard",
        )
    assert ashore_cell["prestratified_kagoshima_stratum"] == "ashore"
    assert ashore_cell["kagoshima_index_ashore"] is True
    assert ashore_cell["kagoshima_stratum_verified"] is True
    assert aboard_cell["prestratified_kagoshima_stratum"] == "aboard"
    assert aboard_cell["kagoshima_index_ashore"] is False
    assert aboard_cell["kagoshima_stratum_verified"] is True

    # Negative control: paired runner rejects mismatched observed strata.
    mismatch_cohort = run_prestratified_paired_seeding(
        theta=1e4,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="ashore": {
            "cell": {"theta": th, "seed": sd, "arm_id": arm},
            "is_founder": True,
            "kagoshima_index_ashore": False,
        },
        n_pairs=2,
        founder_quota_min=4,
        seed_budget_cap=4,
        require_kagoshima_balance=True,
    )
    assert mismatch_cohort["pair_stratification_verified"] is False
    assert len(mismatch_cohort["stratum_mismatch_seeds"]) == 2
    assert mismatch_cohort["kagoshima_balance_met"] is False


def test_c5_1a_cli_readout_fails_closed_on_missing_crew_telemetry_and_completes_fixed_blocks(
    tmp_path: Path,
) -> None:
    """Devin #2 & #4: design/CLI readout fails closed on missing crew telemetry and marks finished fixed blocks complete."""
    from campaigns.covid.dp_union_04.readout import evaluate_dp_union_04
    from campaigns.covid.dp_union_04.readout import main as readout_main

    design = _load_json("picard_framework/runs/covid_dp_union_04_design.json")
    one_rung_design = copy.deepcopy(design)
    one_rung_design["thetas"] = [3160.0]

    # Devin #2: cells omitting realized_exempt_share MUST fail closed under shipped design & CLI.
    cells_missing_crew = []
    for i in range(20):
        c = _synthetic_dp04_cell(
            theta=3160.0, seed=20200205 + i, kagoshima_ashore=(i % 2 == 0),
        )
        c.pop("realized_exempt_share", None)
        c.pop("realized_exempt_crew_count", None)
        c.pop("assigned_exempt_share", None)
        c.pop("assigned_exempt_crew_count", None)
        c.pop("crew_total", None)
        c.pop("crew_berthing_conserved", None)
        c.pop("mixed_status_cabins", None)
        cells_missing_crew.append(c)

    res_missing = evaluate_dp_union_04(
        {3160.0: cells_missing_crew},
        design=one_rung_design,
        n_resamples=100,
    )
    assert res_missing["rungs"][0]["crew_exemption_window"]["n_missing"] == 20
    assert res_missing["rungs"][0]["crew_exemption_window"]["ok"] is False
    assert res_missing["rungs"][0]["admissible"] is False
    assert res_missing["theta_selection"]["status"] == "NO-ADMISSIBLE"

    # Explicit legacy opt-out (require_crew_exemption_window=False) still works when requested.
    res_opt_out = evaluate_dp_union_04(
        {3160.0: cells_missing_crew},
        design=one_rung_design,
        require_crew_exemption_window=False,
        n_resamples=100,
    )
    assert res_opt_out["rungs"][0]["admissible"] is True

    # CLI equivalent on disk fails closed when crew telemetry is omitted.
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    for c in cells_missing_crew:
        seed = c["cell"]["seed"]
        (cells_dir / f"cell_union_niid_t3160_{seed}.json").write_text(
            json.dumps(c), encoding="utf-8",
        )
    design_file = tmp_path / "design.json"
    design_file.write_text(json.dumps(one_rung_design), encoding="utf-8")
    out_file = tmp_path / "readout.json"
    rc = readout_main([
        "--cells-dir", str(cells_dir),
        "--design", str(design_file),
        "--out", str(out_file),
    ])
    assert rc == 0
    cli_doc = json.loads(out_file.read_text(encoding="utf-8"))
    assert cli_doc["rungs"][0]["crew_exemption_window"]["ok"] is False
    assert cli_doc["theta_selection"]["status"] == "NO-ADMISSIBLE"

    # Devin #4: finished 40-cell fixed paired block with only 19 founders is block_complete (NOT INCOMPLETE!).
    finished_40 = [
        _synthetic_dp04_cell(
            theta=3160.0,
            seed=20200205 + i,
            is_founder=(i < 19),
            kagoshima_ashore=(i % 2 == 0),
        )
        for i in range(40)
    ]
    res_finished = evaluate_dp_union_04(
        {3160.0: finished_40},
        design=one_rung_design,
        n_resamples=100,
    )
    assert res_finished["completeness"]["planned_cells_per_rung"] == 40
    assert res_finished["completeness"]["complete"] is True
    assert res_finished["completeness"]["incomplete_rungs"] == []
    assert res_finished["completeness"]["failed_quota_or_balance_rungs"] == [pytest.approx(3160.0)]
    assert res_finished["rungs"][0]["block_complete"] is True
    assert res_finished["rungs"][0]["founder_quota_met"] is False
    assert res_finished["rungs"][0]["admissible"] is False
    assert res_finished["theta_selection"]["status"] == "NO-ADMISSIBLE"
