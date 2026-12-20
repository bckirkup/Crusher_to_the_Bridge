"""Cycle 3 P1 contract, partition, reachability, and provenance tests.

Covers ADV-063 (specimen provenance 3-way partition & host-day roster),
ADV-053 (DP-UNION-04 passenger during, Beta-Binomial ICC serial capture, disembarkation),
ADV-033 (covid.T3 crosswalk downgrade & holdout firewall),
ADV-035 (N_eff >= 20 statistical power, uncertainty-interval selection, Kagoshima balance),
ADV-056 (GM-BLIND-VAL-02 algebraic reachability & n>0 ascertainment), and
ADV-003 (sars_cov2_resp severity_model vs Wang 2022 / onset_recording reconciliation).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from campaigns.covid.dp_union_01 import readout as dp01_readout
from crusher_labs.specimen_provenance import (
    INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA,
    ROSTER_SEMANTICS_VERSION,
    InfectedRosterHostDayRequest,
    infected_roster_host_day_rows,
    roster_day_counters,
)
from engines.sim_clock import SimClock
from engines.voyage_itinerary import LOCATION_DEPARTED
from picard_framework.covid_boarding_screen import load_design

REPO_ROOT = Path(__file__).resolve().parents[1]
PATHOGEN = "sars_cov2_resp"


def _load_json(rel: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def _shipped_sars_cov2() -> dict[str, Any]:
    payload = _load_json("data/pathogens/active_profiles.json")
    return next(
        entry for entry in payload["pathogens"]
        if entry["pathogen_id"] == PATHOGEN
    )


def _bb_serial_capture(p: float, k: int, rho: float) -> float:
    """Exact Beta-Binomial probability of >=1 positive in k swabs with ICC rho."""
    p_all_neg = 1.0
    for j in range(k):
        p_all_neg *= ((1.0 - p) * (1.0 - rho) + j * rho) / ((1.0 - rho) + j * rho)
    return 1.0 - p_all_neg


def _binom_two_sided_alpha(n: int, k: int) -> float:
    tail = sum(math.comb(n, i) * (0.5**n) for i in range(k, n + 1))
    return 2.0 * tail


def _binom_power(n: int, k: int, p: float) -> float:
    return sum(math.comb(n, i) * (p**i) * ((1.0 - p) ** (n - i)) for i in range(k, n + 1))


# ── ADV-063: 10-host mixed cohort partition integrity & roster rows ─────────


def _mixed_10_host_cohort() -> list[dict[str, Any]]:
    return [
        # 3 active INFECTED hosts
        {"agent_id": 1, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "INFECTED", "infection_epoch": 24, "episode": 1}}},
        {"agent_id": 2, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "INFECTED", "infection_epoch": 48, "episode": 1}}},
        {"agent_id": 3, "role": "crew", "pathogen_infections": {PATHOGEN: {"status": "INFECTED", "infection_epoch": 72, "episode": 1}}},
        # 3 RECOVERED PCR-detectable hosts
        {"agent_id": 4, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "RECOVERED", "infection_epoch": 0, "episode": 1}}},
        {"agent_id": 5, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "RECOVERED", "infection_epoch": 24, "episode": 1}}},
        {"agent_id": 6, "role": "crew", "pathogen_infections": {PATHOGEN: {"status": "RECOVERED", "infection_epoch": 48, "episode": 1}}},
        # 4 uninfected / SUSCEPTIBLE hosts
        {"agent_id": 7, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "SUSCEPTIBLE"}}},
        {"agent_id": 8, "role": "passenger", "pathogen_infections": {}},
        {"agent_id": 9, "role": "crew", "pathogen_infections": {PATHOGEN: {"status": "SUSCEPTIBLE"}}},
        {"agent_id": 10, "role": "crew", "pathogen_infections": {}},
        # 1 departed host (excluded from aboard partition)
        {"agent_id": 11, "role": "passenger", "location": LOCATION_DEPARTED, "pathogen_infections": {PATHOGEN: {"status": "RECOVERED", "infection_epoch": 0, "episode": 1}}},
    ]


def test_adv063_ten_host_mixed_cohort_partition_conservation_and_roster_rows() -> None:
    """ADV-063: 10-host mixed cohort has zero double-counting and emits all recovered hosts in roster rows."""
    agents = _mixed_10_host_cohort()
    tier_members = {"priority": [1, 2, 4, 5, 7, 8, 9]}
    confirmed_ids = {2, 5}
    already_sampled = {7}
    roster = [1, 4, 8]
    counters = roster_day_counters(
        day=18,
        wave="quarantine",
        capacity=3,
        agents=agents,
        pathogen_id=PATHOGEN,
        tier_members=tier_members,
        reopened_by_tier={},
        indication_reopened_by_tier={},
        sweep_reopened_by_tier={},
        roster=roster,
        confirmed_ids=confirmed_ids,
        already_sampled=already_sampled,
    )

    assert counters["roster_semantics_version"] == ROSTER_SEMANTICS_VERSION
    assert counters["host_total"] == 10
    assert counters["active_infected_host_total"] == 3
    assert counters["recovered_pcr_detectable_host_total"] == 3
    assert counters["uninfected_host_total"] == 4
    assert counters["partition_conserved"] is True
    assert counters["candidate_reconciled"] is True

    dispositions = (
        "never_rostered",
        "barred_after_confirmation",
        "skipped_after_prior_negative",
        "unreached_capacity_exhausted",
        "rostered",
    )
    for disp in dispositions:
        part_sum = (
            counters[f"{disp}_infected"]
            + counters[f"{disp}_recovered_pcr_detectable"]
            + counters[f"{disp}_uninfected"]
        )
        assert part_sum == counters[f"{disp}_total"]
        assert counters[f"{disp}_recovered"] == counters[f"{disp}_recovered_pcr_detectable"]

    assert counters["rostered_infected"] == 1
    assert counters["rostered_recovered_pcr_detectable"] == 1
    assert counters["rostered_uninfected"] == 1
    assert counters["barred_after_confirmation_recovered_pcr_detectable"] == 1
    assert counters["barred_after_confirmation_uninfected"] == 0
    assert counters["never_rostered_recovered_pcr_detectable"] == 1
    assert counters["never_rostered_uninfected"] == 1

    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    rows = infected_roster_host_day_rows(
        InfectedRosterHostDayRequest(
            agents=agents,
            pathogen_id=PATHOGEN,
            day=18,
            wave="quarantine",
            evaluation_epoch=clock.epochs_for_days(18),
            clock=clock,
            unreported_capacity=False,
            tier_members=tier_members,
            roster=roster,
            confirmed_ids=confirmed_ids,
            already_sampled=already_sampled,
            selected_tiers={1: "priority", 4: "priority", 8: "priority"},
        ),
    )
    records = [
        dict(zip(INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, row, strict=True))
        for row in rows
    ]
    by_host = {rec["host_id"]: rec for rec in records}
    assert set(by_host) == {1, 2, 3, 4, 5, 6}
    assert by_host[1]["infection_status"] == "infected"
    assert by_host[4]["infection_status"] == "recovered_pcr_detectable"
    assert by_host[4]["disposition"] == "rostered"
    assert by_host[5]["disposition"] == "barred_after_confirmation"
    assert by_host[6]["disposition"] == "never_rostered"
    assert all(rec["roster_semantics_version"] == ROSTER_SEMANTICS_VERSION for rec in records)


# ── ADV-053 & ADV-035: DP-UNION-04 pre-registered contract & Beta-Binomial ──


def test_adv053_dp_union_04_loads_cleanly_and_beta_binomial_capture_is_reachable() -> None:
    """ADV-053: DP-UNION-04 loads cleanly, aligns during to passengers, and adopts reachable ICC capture."""
    design_path = REPO_ROOT / "picard_framework/runs/covid_dp_union_04_design.json"
    raw_text = design_path.read_text(encoding="utf-8")
    assert "covid.H5" not in raw_text
    assert "attack_infections_band" not in raw_text

    loaded = load_design(str(design_path), repo_root=str(REPO_ROOT))
    assert loaded.design_id == "covid-dp-union-04"
    assert loaded.scenario_id == "diamond_princess_2020"
    assert loaded.split_role == "training"

    raw = json.loads(raw_text)
    contract = raw["joint_contract"]
    assert "t3" not in contract["scored_legs"]
    assert "onboard_table" not in contract["scored_legs"]
    assert "during_passenger" in contract["scored_legs"]
    assert "capture_serial_icc" in contract["scored_legs"]

    during = contract["during_passenger"]
    assert during["population"] == "passenger_only"
    assert during["band"] == [150, 350]
    assert during["crew_during_role"] == "reported_diagnostic_only"

    # Verify Beta-Binomial correlated-swab serial capture against shipped Kucirka curve peak
    sc2 = _shipped_sars_cov2()
    curve = sc2["observation_model"]["assay_sensitivity_by_time_since_infection"]
    assert max(curve) == pytest.approx(0.80)

    cap = contract["conditioned_capture"]
    rho_lo, rho_hi = cap["icc_rho_range"]
    assert rho_lo == pytest.approx(0.75)
    assert rho_hi == pytest.approx(0.90)

    p_pooled = cap["single_swab_oracle_reference"]["pooled"]
    pooled_lo = _bb_serial_capture(p_pooled, 2, rho_hi)
    pooled_hi = _bb_serial_capture(p_pooled, 3, rho_lo)
    assert cap["correlated_serial_envelope_pooled"][0] == pytest.approx(round(pooled_lo, 3), abs=1e-3)
    assert cap["correlated_serial_envelope_pooled"][1] == pytest.approx(round(pooled_hi, 3), abs=1e-3)

    p_unif_pax = cap["single_swab_oracle_reference"]["uniform_calendar_passenger"]
    worst_serial = _bb_serial_capture(p_unif_pax, 2, rho_hi)
    assert cap["floor"] <= worst_serial
    assert cap["floor"] < p_pooled

    # Dated Diamond Princess disembarkation schedule (Mizumoto Table 1)
    milestones = raw["disembarkation_schedule"]["milestones"]
    aboard_series = [m["aboard_ex_index"] for m in milestones]
    assert aboard_series == [3710, 3451, 3183]


def test_adv035_dp_union_04_power_and_uncertainty_interval_selection() -> None:
    """ADV-035: N_eff >= 20 reaches two-sided alpha <= 0.05 with >=80% power at p=0.80 (unlike n=5)."""
    raw = _load_json("picard_framework/runs/covid_dp_union_04_design.json")
    cond = raw["joint_contract"]["conditioning"]
    n_min = cond["min_class_cells"]
    assert n_min >= 20
    assert _binom_two_sided_alpha(5, 5) > 0.05

    k_star = cond["statistical_power"]["critical_k_at_n20"]
    assert _binom_two_sided_alpha(n_min, k_star) <= 0.05
    assert _binom_power(n_min, k_star, 0.80) >= 0.80

    sel = raw["joint_contract"]["uncertainty_interval_selection"]
    assert sel["method"] == "bootstrap_95_ci_overlap_equivalence_set"
    assert sel["ci_level"] == pytest.approx(0.95)
    assert raw["kagoshima_excursion_balance"]["require_stratified_balance"] is True


# ── ADV-033: covid.T3 crosswalk downgrade & H5 holdout firewall ─────────────


def test_adv033_fit_targets_schema_valid_and_t3_crosswalk_downgraded() -> None:
    """ADV-033: covid_fit_targets.json validates against schema, downgrades T3, and H5 reader is absent."""
    schema = _load_json("schemas/covid_fit_targets.schema.json")
    targets = _load_json("data/observation/covid_fit_targets.json")
    jsonschema.validate(instance=targets, schema=schema)

    by_id = {a["anchor_id"]: a for a in targets["anchors"]}
    t3 = by_id["covid.T3"]
    assert t3["evidence_grade"] != "A"
    assert t3["crosswalk_status"] == "blocked"
    assert t3["unit_uncertainty_bounds"]["niid_certified_cases_day30"] == 619
    assert t3["unit_uncertainty_bounds"]["niid_total_specimens_day30"] == 3011

    assert not hasattr(dp01_readout, "_held_out_h5_band")
    dep = dp01_readout.attack_selector_h5_dependency({})
    assert dep["held_out_targets_read"] is False
    assert dep["h5_admissible_band"] is None


# ── ADV-056: GM-BLIND-VAL-02 algebraic reachability & n>0 ascertainment ─────


def test_adv056_gm_blind_val_02_is_algebraically_reachable_and_unexecuted() -> None:
    """ADV-056: static algebraic check proves H2 is diagnostic-only, infection age >= min_latent, and theta is null."""
    design_path = REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_02_design.json"
    loaded = load_design(str(design_path), repo_root=str(REPO_ROOT))
    assert loaded.design_id == "covid_gm_blind_val_02"
    assert loaded.scenario_id == "greg_mortimer_2020"
    assert loaded.split_role == "held_out"

    raw = json.loads(design_path.read_text(encoding="utf-8"))
    assert raw["status"] == "pre_registered_unexecuted"
    assert raw["theta_lock"]["theta"] is None

    sc2 = _shipped_sars_cov2()
    wang_sym = sc2["symptomatic_fraction_by_age_band"]
    never_sym_min = min(1.0 - float(v) for v in wang_sym.values())
    never_sym_max = max(1.0 - float(v) for v in wang_sym.values())
    assert never_sym_min == pytest.approx(0.12)
    assert never_sym_max == pytest.approx(0.36)

    h2 = raw["blind_validation"]["covid_h2"]
    hist_lo, _ = h2["historical_band"]
    # Static algebraic proof: Wang 2022 never-symptomatic cannot intersect [0.7125, 0.9125]
    assert never_sym_max < hist_lo
    assert h2["enters_replays_verdict"] is False
    assert h2["role"] == "diagnostic_only_case_definition_mismatch"

    # Elimination of guaranteed n = 0 ascertainment class
    min_latent = float(sc2["min_latent_days"])
    assert raw["cell_conditioning"]["infection_age_days"] >= min_latent
    assert all(age >= min_latent for age in loaded.infection_age_days)

    # DP-UNION-04 intervention/rhythm stack parity
    arms = {a["arm_id"]: a["overrides"] for a in raw["arms"]}
    assert arms["gm_dp_parity"]["crew_duty_exclusion"]["enabled"] is True
    assert arms["gm_dp_parity"]["rhythm_overrides"]["port_day_onboard_midday_residual"] == pytest.approx(0.5)


# ── ADV-003 sub-check: severity_model vs Wang 2022 / onset_recording ────────


def test_adv003_shipped_severity_model_reconciles_with_wang_2022_and_onset_recording() -> None:
    """ADV-003: exact algebraic consistency of shipped severity_model, Wang 2022, and onset_recording."""
    sc2 = _shipped_sars_cov2()
    sev = sc2["severity_model"]
    wang = sc2["symptomatic_fraction_by_age_band"]
    onset_rec = sc2["observation_model"]["onset_recording"]
    rp = float(onset_rec["report_probability"])

    assert onset_rec["symptomatic_at_confirmation_required"] is True
    assert rp == pytest.approx(0.56)

    bands = sev["base_probabilities_by_age_band"]
    assert set(bands) == set(wang)

    for band, vec in bands.items():
        assert vec[0] == pytest.approx(0.31)
        assert sum(vec) == pytest.approx(1.0)
        cond_sym = sum(vec[1:]) / (1.0 - vec[0])
        assert cond_sym == pytest.approx(1.0)
        dated_onset_prob = float(wang[band]) * rp
        assert 0.35 <= dated_onset_prob <= 0.50

    for older_band in ("50-64", "middle_aged", "55+", "65-74", "senior"):
        vec = bands[older_band]
        non_mod_sev = 1.0 - (vec[3] + vec[4])
        assert 0.82 <= non_mod_sev <= 0.96


def test_adv050_adv063_post_cutoff_recovered_host_is_undetectable_and_omitted_from_roster_rows() -> None:
    """Devin #3: RECOVERED host past detectable_duration_days is recovered_undetectable, not detectable."""
    import numpy as np

    from crusher_labs.modalities.syndromic import SyndromicSurveillance
    from crusher_labs.testing_campaign import (
        RULE_EVERYONE,
        CampaignDay,
        EligibilityTier,
        TestingCampaign,
    )

    profiles_payload = json.loads(
        (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"),
    )
    profiles = {p["pathogen_id"]: p for p in profiles_payload["pathogens"]}
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    campaign = TestingCampaign(
        "dp_day31",
        PATHOGEN,
        "test",
        "measured",
        {"all": EligibilityTier("all", RULE_EVERYONE)},
        [CampaignDay(day_offset=0, tests=4, tiers=("all",))],
        start_day=31,
    )
    syn = SyndromicSurveillance(
        testing_campaigns=[campaign],
        rng=np.random.default_rng(7),
        clock=clock,
        symptom_severity_profiles=profiles,
    )
    syn.enable_specimen_provenance()
    syn.enable_reach_provenance()

    agents = [
        # Host 1: actively infected on day 25 (day 6 of infection at day 31)
        {
            "agent_id": 1,
            "role": "passenger",
            "pathogen_infections": {
                PATHOGEN: {
                    "status": "INFECTED",
                    "infection_epoch": clock.epochs_for_days(25),
                    "time_infected": clock.epochs_for_days(6),
                    "episode": 1,
                },
            },
        },
        # Host 2: recovered, infected day 15 -> day 16 at day 31 (<= 21 d cutoff: PCR-detectable)
        {
            "agent_id": 2,
            "role": "passenger",
            "pathogen_infections": {
                PATHOGEN: {
                    "status": "RECOVERED",
                    "infection_epoch": clock.epochs_for_days(15),
                    "time_infected": clock.epochs_for_days(7),
                    "episode": 1,
                },
            },
        },
        # Host 3: recovered, infected day 0 -> day 31 at day 31 (> 21 d cutoff: undetectable)
        {
            "agent_id": 3,
            "role": "passenger",
            "pathogen_infections": {
                PATHOGEN: {
                    "status": "RECOVERED",
                    "infection_epoch": clock.epochs_for_days(0),
                    "time_infected": clock.epochs_for_days(7),
                    "episode": 1,
                },
            },
        },
        # Host 4: susceptible / uninfected
        {
            "agent_id": 4,
            "role": "crew",
            "pathogen_infections": {PATHOGEN: {"status": "SUSCEPTIBLE"}},
        },
    ]

    syn._campaign_roster(agents, clock.epochs_for_days(31), PATHOGEN)
    counters = syn._roster_denial_counters["31"]

    assert counters["partition_conserved"] is True
    assert counters["host_total"] == 4
    assert counters["active_infected_host_total"] == 1
    assert counters["recovered_pcr_detectable_host_total"] == 1
    assert counters["recovered_undetectable_host_total"] == 1
    assert counters["recovered_host_total"] == 2
    assert counters["uninfected_host_total"] == 1
    assert counters["rostered_infected"] == 1
    assert counters["rostered_recovered_pcr_detectable"] == 1
    assert counters["rostered_recovered_undetectable"] == 1
    assert counters["rostered_recovered"] == 2
    assert counters["rostered_uninfected"] == 1

    rows = syn.infected_roster_host_days(PATHOGEN) or []
    records = [
        dict(zip(INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, row, strict=True))
        for row in rows
    ]
    by_host = {rec["host_id"]: rec for rec in records}
    assert set(by_host) == {1, 2}
    assert by_host[1]["infection_status"] == "infected"
    assert by_host[2]["infection_status"] == "recovered_pcr_detectable"
    assert 3 not in by_host


def test_adv064_legacy_and_fictional_pathogen_bundles_pass_sanity_checker() -> None:
    """Devin #4: frozen legacy/fictional bundles pass sanity_checker while active_profiles enforces ADV-064."""
    from tools.sanity_checker import run_checks

    config_dir = str(REPO_ROOT / "data/config")
    platform_dir = str(REPO_ROOT / "data/platforms/diamond_princess_2020")
    for bundle in (
        "active_profiles.json",
        "edison_10pathogen_profiles.json",
        "enterprise_tng_profiles.json",
        "enterprise_tos_profiles.json",
    ):
        report = run_checks(
            config_dir,
            platform_dir,
            pathogen_file=str(REPO_ROOT / "data/pathogens" / bundle),
        )
        route_errors = [
            f for f in report.errors if "ADV-064" in f.message
        ]
        assert route_errors == [], f"{bundle} raised unexpected ADV-064 errors: {route_errors}"
