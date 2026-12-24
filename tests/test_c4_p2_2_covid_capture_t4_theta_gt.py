"""Regression & integration tests for C4 P2-2 (ADV-073/066/079/029/032/053/057).

Covers:
  (a) Mechanistic Davies-2020 subclinical vs clinical partition, confirmed-only
      Step-1 cabin contacts, backlogged reported-symptomatic retention, >=72 h
      persistent clinical/contact follow-up retest, PCR-negative-cleared
      disembarkation priority, and shipped-config coupled capture >= 0.67,
      onset_share in [0.22, 0.34], and realistic T4 asymptomatic share.
  (b) Re-centered unsaturated DP-UNION-04 theta lattice [1e3..1e5], exact
      monotonic theta scale direction (E_peak * E[s] == theta), campaign.json /
      design.json 1:1 sync, and sens_zhou_mask_rna comparator.
  (c) Promoted onset-peaked viable shedding profile (intrinsic GT in [4.5, 6.0] d,
      max_viable_day = 3) with Zhou-RNA sensitivity comparator (9.54 d) and
      Day-+7 viable cutoff anchored on ZHOU_MASK_RNA_DAILY.
  (d) ADV-057 GrandPlaza HVAC passenger enforcement audit cleanly partitioning
      pre-enforcement (epoch <= activation_epoch) vs post-enforcement
      (epoch > activation_epoch) in cell payload and DP-UNION-04 rung readout.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from campaigns.covid.dp_union_04.readout import (
    _aggregate_grandplaza_hvac_audit,
    evaluate_rung,
)
from campaigns.covid.dp_union_04.runner import (
    SENSITIVITY_ARMS,
    _sensitivity_pathogen_override,
)
from crusher_labs import testing_campaigns_from_config as campaigns_from_config
from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.testing_campaign import (
    RULE_PASSENGERS_IN_AGE_BANDS,
    RULE_SYMPTOMATIC_OR_CONTACT,
    CampaignDay,
    EligibilityTier,
)
from crusher_labs.testing_campaign import TestingCampaign as CampaignSchedule
from engines.sim_clock import SimClock
from picard_framework.covid_boarding_screen import (
    QuarantineAttributionLedger,
    _grandplaza_hvac_enforcement_audit,
)
from picard_framework.covid_theta_fit import (
    ONSET_PEAKED_VIABLE_DAILY,
    ZHOU_MASK_RNA_DAILY,
    compute_intrinsic_gt_and_growth_rate,
    day7_viable_cutoff_overrides,
    load_covid_profile,
    theta_profile_overrides,
    with_ancestral_incubation,
    zhou_mask_rna_overrides,
)
from picard_framework.simulation.disembarkation import (
    DisembarkationController,
    DisembarkationMilestone,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PATHOGEN = "sars_cov2_resp"
EXPECTED_THETAS = [1000.0, 1780.0, 3160.0, 5620.0, 10000.0, 31600.0, 100000.0]


def _load_json(rel_path: str) -> dict[str, Any]:
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def _pathogen_by_id(rel_path: str, pid: str) -> dict[str, Any]:
    data = _load_json(rel_path)
    entries = data["pathogens"]
    if isinstance(entries, dict):
        return entries[pid]
    for entry in entries:
        if entry.get("pathogen_id") == pid or entry.get("id") == pid:
            return entry
    raise KeyError(f"{pid!r} not found in {rel_path}")


def _unit_agent(
    aid: int,
    *,
    role: str = "passenger",
    age_band: str = "adult",
    infected: bool = False,
    symptomatic: bool = False,
    severity: str = "",
    time_infected: int = 0,
    cabin_mates: tuple[int, ...] = (),
    include_presentation: bool = True,
) -> dict[str, Any]:
    sev = severity if severity else ("mild" if symptomatic else "")
    infection: dict[str, Any] = {
        "status": "INFECTED" if infected else "SUSCEPTIBLE",
        "illness": "SYMPTOMATIC" if symptomatic else "ASYMPTOMATIC",
        "symptom_severity": sev,
        "time_infected": time_infected,
    }
    agent: dict[str, Any] = {
        "agent_id": aid,
        "role": role,
        "age_band": age_band,
        "infection_state": "infected" if infected else "susceptible",
        "compliance_status": "compliant",
        "pathogen_infections": {PATHOGEN: infection},
    }
    if include_presentation:
        agent["symptom_presentation"] = sev if symptomatic else "asymptomatic"
    if cabin_mates:
        agent["cabin_mate_ids"] = list(cabin_mates)
    return agent


def _minimal_campaign(
    tests_by_day: list[int | None],
    start_day: int = 0,
) -> CampaignSchedule:
    tiers = {
        "symptomatic": EligibilityTier("symptomatic", "symptomatic_or_cabin_contact"),
        "rest": EligibilityTier("rest", "remaining_passengers"),
        "crew": EligibilityTier("crew", "crew"),
    }
    days = [
        CampaignDay(day_offset=i, tests=t, tiers=("symptomatic", "rest", "crew"))
        for i, t in enumerate(tests_by_day)
    ]
    return CampaignSchedule(
        campaign_id="unit_p2_2",
        pathogen_id=PATHOGEN,
        source="unit",
        evidence_grade="n/a",
        tiers=tiers,
        days=days,
        start_day=start_day,
    )


def _minimal_profile(curve: list[float] | None = None) -> dict[str, dict[str, Any]]:
    return {
        PATHOGEN: {
            "severity_model": {
                "states": [
                    "asymptomatic",
                    "subclinical",
                    "mild",
                    "moderate",
                    "severe_critical",
                ],
                "base_probabilities": [0.31, 0.30, 0.35, 0.03, 0.01],
            },
            "observation_model": {
                "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
                "reporting_probability_by_severity_pre_recognition": [0.0] * 5,
                "reporting_probability_by_severity_post_recognition": [0.0] * 5,
                "episode_reporting_window_days": 7.0,
                "lab_sampling_probability_by_severity": [0.0] * 5,
                "assay_sensitivity_by_time_since_infection": curve or [1.0],
                "detectable_duration_days": 21,
                "onset_recording": {
                    "report_probability": 0.56,
                    "symptomatic_at_confirmation_required": True,
                },
            },
        },
    }


def _assign_synthetic_infection(
    schedule: dict[int, dict[str, Any]],
    agents: list[dict[str, Any]],
    aid: int,
    acq_day: int,
    rng: np.random.Generator,
    symp_by_band: dict[str, float],
    cond_by_band: dict[str, list[float]],
) -> None:
    if aid in schedule:
        return
    cond_states = ("subclinical", "mild", "moderate", "severe_critical")
    band = agents[aid]["age_band"]
    if rng.random() < float(symp_by_band[band]):
        probs = np.asarray(cond_by_band[band], dtype=float)
        probs = probs / probs.sum()
        severity = str(rng.choice(cond_states, p=probs))
        incub_days = int(np.clip(round(rng.lognormal(np.log(5.1), 0.35)), 2, 11))
        onset_day = acq_day + incub_days
        recover_day = onset_day + int(rng.integers(5, 11))
    else:
        severity, onset_day, recover_day = "asymptomatic", -1, acq_day + 12
    schedule[aid] = {
        "acq_day": acq_day,
        "onset_day": onset_day,
        "recover_day": recover_day,
        "severity": severity,
    }


def _build_synthetic_dp_cohort(
    profile: dict[str, Any],
    seed: int = 20200205,
) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    """Build a 3,710-host Diamond Princess cohort with cabin-clustered spread."""
    rng = np.random.default_rng(seed)
    n_pax, n_crew = 2665, 1045
    n_total = n_pax + n_crew
    pax_bands, pax_weights = ["18-34", "35-49", "50-64", "65-74", "75+"], [0.08, 0.12, 0.25, 0.35, 0.20]
    crew_bands, crew_weights = ["18-34", "35-49", "50-64"], [0.55, 0.35, 0.10]

    agents: list[dict[str, Any]] = []
    for aid in range(n_total):
        is_pax = aid < n_pax
        band = str(
            rng.choice(pax_bands, p=pax_weights)
            if is_pax
            else rng.choice(crew_bands, p=crew_weights)
        )
        comorbid = (
            ["hypertension"]
            if (is_pax and band in ("65-74", "75+") and rng.random() < 0.35)
            else []
        )
        agents.append({
            "agent_id": aid,
            "role": "passenger" if is_pax else "crew",
            "age_band": band,
            "cabin_mate_ids": [],
            "chronic_disease_ids": comorbid,
            "departure_epoch": None,
            "current_location": "Cabin",
        })

    for aid in range(0, n_pax - 1, 2):
        agents[aid]["cabin_mate_ids"] = [aid + 1]
        agents[aid + 1]["cabin_mate_ids"] = [aid]
    for aid in range(n_pax, n_total - 2, 3):
        grp = [aid, aid + 1, aid + 2]
        for member in grp:
            agents[member]["cabin_mate_ids"] = [m for m in grp if m != member]

    symp_by_band = profile["symptomatic_fraction_by_age_band"]
    cond_by_band = profile["severity_model"]["conditional_symptomatic_probabilities_by_age_band"]
    pre_days = np.arange(9, 16)
    pre_p = np.exp(0.55 * (pre_days - 9))
    pre_p = pre_p / pre_p.sum()

    schedule: dict[int, dict[str, Any]] = {}
    for cabin in rng.choice(n_pax // 2, size=310, replace=False):
        aid = int(2 * cabin)
        acq_day = int(rng.choice(pre_days, p=pre_p))
        _assign_synthetic_infection(schedule, agents, aid, acq_day, rng, symp_by_band, cond_by_band)
        if rng.random() < 0.40:
            sec_day = min(26, acq_day + int(rng.integers(3, 6)))
            _assign_synthetic_infection(schedule, agents, aid + 1, sec_day, rng, symp_by_band, cond_by_band)

    for cabin in rng.choice((n_total - n_pax) // 3, size=85, replace=False):
        base = n_pax + int(3 * cabin)
        acq_day = int(rng.integers(15, 25))
        _assign_synthetic_infection(schedule, agents, base, acq_day, rng, symp_by_band, cond_by_band)
        for offset in (1, 2):
            if rng.random() < 0.40:
                sec_day = min(28, acq_day + int(rng.integers(3, 6)))
                _assign_synthetic_infection(schedule, agents, base + offset, sec_day, rng, symp_by_band, cond_by_band)
    return agents, schedule


def _snapshot_for_day(
    agents: list[dict[str, Any]],
    schedule: dict[int, dict[str, Any]],
    day: int,
    clock: SimClock,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for base in agents:
        aid = int(base["agent_id"])
        rec = schedule.get(aid)
        if rec is None or day < rec["acq_day"]:
            status, illness, sev, pres, acq_ep = "SUSCEPTIBLE", "ASYMPTOMATIC", "", "asymptomatic", None
        else:
            acq_ep = int(clock.epochs_for_days(int(rec["acq_day"])))
            sev = rec["severity"]
            if day >= rec["recover_day"]:
                status, illness, pres = "RECOVERED", "ASYMPTOMATIC", "asymptomatic"
            elif sev != "asymptomatic" and day >= rec["onset_day"]:
                status, illness, pres = "INFECTED", "SYMPTOMATIC", sev
            else:
                status, illness, pres = "INFECTED", "ASYMPTOMATIC", "asymptomatic"
        inf_dict: dict[str, Any] = {
            "status": status,
            "illness": illness,
            "symptom_severity": sev if illness == "SYMPTOMATIC" else "",
            "symptom_severity_peak": sev if status != "SUSCEPTIBLE" else "",
        }
        if acq_ep is not None:
            cur_ep = int(clock.epochs_for_days(day))
            inf_dict["acquisition_epoch"] = acq_ep
            inf_dict["time_infected"] = max(0, cur_ep - acq_ep)
        row: dict[str, Any] = {
            "agent_id": aid,
            "role": base["role"],
            "age_band": base["age_band"],
            "cabin_mate_ids": base["cabin_mate_ids"],
            "infection_state": status.lower(),
            "symptom_presentation": pres,
            "compliance_status": "compliant",
            "departure_epoch": base["departure_epoch"],
            "current_location": base["current_location"],
            "pathogen_infections": {PATHOGEN: inf_dict},
        }
        if base.get("chronic_disease_ids"):
            row["chronic_disease_ids"] = base["chronic_disease_ids"]
        rows.append(row)
    return rows


# ── Target (a): Capture, T4 asym, onset_share, disembarkation ─────────────


def test_active_profile_davies_subclinical_partition_preserves_isr_icr() -> None:
    """Every age band sums to 1.0, has positive subclinical mass, and 0% ISR/ICR inflation."""
    profile = load_covid_profile()
    sev = profile["severity_model"]
    base_by_band = sev["base_probabilities_by_age_band"]
    cond_by_band = sev["conditional_symptomatic_probabilities_by_age_band"]
    symp_by_band = profile["symptomatic_fraction_by_age_band"]

    assert len(cond_by_band) == len(base_by_band) == 17
    for band, cond in cond_by_band.items():
        assert len(cond) == 4
        assert pytest.approx(sum(cond), abs=1e-6) == 1.0
        subclin, mild, moderate, severe_crit = cond
        assert subclin > 0.15, f"{band} missing Davies subclinical share"
        assert mild > 0.30, f"{band} unexpectedly low clinical mild share"
        p_symp = float(symp_by_band[band])
        base_vec = base_by_band[band]
        assert pytest.approx(moderate * p_symp, abs=1e-6) == float(base_vec[3])
        assert pytest.approx(severe_crit * p_symp, abs=1e-6) == float(base_vec[4])


def test_testing_campaign_confirmed_only_contacts_and_reported_symptomatic_backlog() -> None:
    """Step 1 excludes unconfirmed-symptomatic cabinmates and retains reported backlogs."""
    campaign = _minimal_campaign([2], start_day=0)
    agents = [
        _unit_agent(
            1, infected=True, symptomatic=True, cabin_mates=(2,),
            include_presentation=False,
        ),
        _unit_agent(2, infected=False, symptomatic=False, cabin_mates=(1,)),
        _unit_agent(3, infected=True, symptomatic=False),
        _unit_agent(4, infected=False, symptomatic=False, cabin_mates=(5,)),
        _unit_agent(5, infected=True, symptomatic=False, cabin_mates=(4,)),
    ]
    trace: dict[str, Any] = {}
    roster = campaign.specimen_roster(
        agents,
        day_index=0,
        confirmed_ids={5},
        already_sampled={5},
        reported_symptomatic_ids={3, 5},
        rng=np.random.default_rng(13),
        trace=trace,
    )
    step1_members = set(trace["tier_members"]["symptomatic"])
    assert step1_members == {1, 3, 4}
    assert 2 not in step1_members
    assert len(roster) == 2
    assert set(roster).issubset({1, 3, 4})


def test_syndromic_subclinical_excluded_from_dated_onset_and_t4_symptomatic() -> None:
    """Subclinical hosts are excluded from dated clinical onset and T4 symptomatic status."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    campaign = _minimal_campaign([2], start_day=1)
    surv = SyndromicSurveillance(
        rng=np.random.default_rng(7),
        symptom_severity_profiles=_minimal_profile([1.0] * 15),
        clock=clock,
        testing_campaigns=[campaign],
    )
    agents = [
        _unit_agent(10, infected=True, symptomatic=True, severity="subclinical", time_infected=0),
        _unit_agent(11, infected=True, symptomatic=True, severity="mild", time_infected=0),
    ]
    surv.query_ground_truth({"epoch": int(clock.epochs_for_days(1)), "agents": agents})
    assert 10 not in surv._presentation_onset_epoch
    assert (PATHOGEN, 10) not in surv._pathogen_presentation
    assert (PATHOGEN, 11) in surv._pathogen_presentation

    surv.collect_specimens(agents, int(clock.epochs_for_days(1)), [])
    log_by_id = {row["agent_id"]: row for row in surv.campaign_specimen_log(PATHOGEN)}
    assert set(log_by_id) == {10, 11}
    assert log_by_id[10]["positive"] is True
    assert log_by_id[10]["ever_symptomatic_by_specimen"] is False
    assert log_by_id[10]["currently_symptomatic_at_specimen"] is False
    assert log_by_id[11]["positive"] is True
    assert log_by_id[11]["ever_symptomatic_by_specimen"] is True
    assert log_by_id[11]["currently_symptomatic_at_specimen"] is True


def test_syndromic_persistent_clinical_indication_retest_cap_and_delay() -> None:
    """Prior-negative clinical or confirmed-contact hosts get 1 follow-up retest >= 3 d later."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    surv = SyndromicSurveillance(
        rng=np.random.default_rng(11),
        symptom_severity_profiles=_minimal_profile([0.0] * 15),
        clock=clock,
        retest_negatives_on_indication=True,
    )
    a_symp = _unit_agent(1, infected=True, symptomatic=True, severity="mild", time_infected=0)
    a_contact = _unit_agent(2, infected=False, symptomatic=False, cabin_mates=(99,))
    a_other = _unit_agent(3, infected=False, symptomatic=False)

    for aid in (1, 2, 3):
        surv._lab_sampled[(PATHOGEN, aid)] = int(clock.epochs_for_days(1))
        surv._lab_sample_count[(PATHOGEN, aid)] = 1
    surv._lab_confirmed[(PATHOGEN, 99)] = 0
    negatives = {1, 2, 3}

    assert not surv._has_new_post_negative_indication(a_symp, PATHOGEN, negatives, current_day=None)
    assert surv._new_indication_retestable([a_symp, a_contact, a_other], PATHOGEN, negatives, current_day=3) == set()
    assert surv._new_indication_retestable([a_symp, a_contact, a_other], PATHOGEN, negatives, current_day=4) == {1, 2}

    surv._lab_sample_count[(PATHOGEN, 1)] = 2
    assert not surv._has_persistent_clinical_indication(a_symp, PATHOGEN, 1, int(clock.epochs_for_days(1)), current_day=10)


def test_disembarkation_prioritizes_pcr_negative_cleared_passengers() -> None:
    """PCR-negative-cleared passengers disembark ahead of unsampled hosts at milestones."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    milestones = (
        DisembarkationMilestone(
            voyage_day=25,
            aboard_ex_index=3,
            calendar_date="2020-02-14",
        ),
    )
    ctrl = DisembarkationController(milestones=milestones, remove_confirmed_positives=False, seed=42)
    agents = [
        SimpleNamespace(agent_id=aid, role="passenger", departure_epoch=None, current_location="Cabin")
        for aid in range(1, 6)
    ]
    fake_syndromic = SimpleNamespace(
        _lab_sampled={(PATHOGEN, 1): 400, (PATHOGEN, 4): 400, (PATHOGEN, 5): 400},
        _lab_confirmed={(PATHOGEN, 1): 400},
    )
    fallback_ids = [a.agent_id for a in ctrl._prioritized_passenger_pool(agents, None)]
    assert sorted(fallback_ids) == [1, 2, 3, 4, 5]

    aboard = ctrl.apply_epoch(int(clock.epochs_for_days(25)), clock, agents, fake_syndromic)
    assert aboard == 3
    departed_ids = {a.agent_id for a in agents if a.departure_epoch is not None}
    assert departed_ids == {4, 5}


def test_shipped_config_coupled_capture_onset_share_and_t4_asym() -> None:
    """Shipped COVID profile + NIID campaign reaches capture >= 0.67, onset_share in [0.22, 0.34], T4 asym in [0.40, 0.56]."""
    profile = load_covid_profile()
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    campaigns = campaigns_from_config({
        "testing_campaigns": {
            "campaign_file": "data/observation/covid_testing_campaigns.json",
            "campaigns": [{"campaign_id": "diamond_princess_2020", "start_day": 16}],
            "waves": ["crew_wave"],
        },
    })
    surv = SyndromicSurveillance(
        rng=np.random.default_rng(20200205),
        symptom_severity_profiles={PATHOGEN: profile},
        clock=clock,
        testing_campaigns=campaigns,
        retest_negatives_on_indication=True,
        retest_negatives_on_sweep=True,
        passive_molecular_sampling_enabled=False,
        serial_swab_icc=0.825,
    )
    design = _load_json("picard_framework/runs/covid_dp_union_04_design.json")
    milestones = tuple(
        DisembarkationMilestone(
            voyage_day=int(m["voyage_day"]),
            aboard_ex_index=int(m["aboard_ex_index"]),
            calendar_date=m["calendar_date"],
        )
        for m in design["disembarkation_schedule"]["milestones"]
    )
    disembark = DisembarkationController(
        milestones=milestones, remove_confirmed_positives=True, seed=20200205,
    )
    agents, schedule = _build_synthetic_dp_cohort(profile, seed=20200205)
    agent_objs = [
        SimpleNamespace(
            agent_id=a["agent_id"],
            role=a["role"],
            departure_epoch=None,
            current_location="Cabin",
        )
        for a in agents
    ]

    for day in range(36):
        epoch = int(clock.epochs_for_days(day))
        for a_dict, a_obj in zip(agents, agent_objs):
            a_dict["departure_epoch"] = a_obj.departure_epoch
            a_dict["current_location"] = a_obj.current_location
        snap = _snapshot_for_day(agents, schedule, day, clock)
        surv.query_ground_truth({"epoch": epoch, "agents": snap}, outbreak_recognized=(day >= 16))
        surv.collect_specimens(snap, epoch, [])
        disembark.apply_epoch(epoch, clock, agent_objs, surv)

    eligible_ids = {aid for aid, rec in schedule.items() if rec["acq_day"] <= 29}
    confirmed_ids = {aid for (pid, aid) in surv._lab_confirmed if pid == PATHOGEN}
    capture = len(confirmed_ids & eligible_ids) / len(eligible_ids)

    dated_onsets = len(surv.onset_observation_agent_records(PATHOGEN))
    onset_share = dated_onsets / len(confirmed_ids)

    pos_log = [row for row in surv.campaign_specimen_log(PATHOGEN) if row["positive"]]
    t4_asym = sum(1 for row in pos_log if not row["currently_symptomatic_at_specimen"]) / len(pos_log)

    assert capture >= 0.67, f"Coupled serial capture {capture:.4f} < 0.67"
    assert 0.22 <= onset_share <= 0.34, f"onset_share {onset_share:.4f} outside [0.22, 0.34]"
    assert 0.40 <= t4_asym <= 0.56, f"T4 asym {t4_asym:.4f} outside [0.40, 0.56]"
    assert disembark.aboard_census_by_day[25] <= 3451
    assert disembark.aboard_census_by_day[28] <= 3183


# ── Target (b): Unsaturated DP-UNION-04 theta lattice & scale direction ───


def test_dp_union_04_theta_lattice_design_and_campaign_sync() -> None:
    """Design and campaign.json share the exact 7-rung [1e3..1e5] theta lattice."""
    design = _load_json("picard_framework/runs/covid_dp_union_04_design.json")
    campaign = _load_json("campaigns/covid/dp_union_04/campaign.json")

    assert design["thetas"] == EXPECTED_THETAS
    assert max(design["thetas"]) < 1e7
    assert design["cells"] == len(EXPECTED_THETAS) * int(design["seeds"]) == 140
    assert design["adaptive_founder_quota"]["min_founder_cells"] >= 20
    assert "per_copy_susceptibility = theta / E_peak" in design["theta_lattice_rationale"]
    assert "monotonically" in design["theta_lattice_rationale"]

    blocks = campaign["blocks"]
    # ADV-093: 14 primary blocks (7 thetas x 2 seeds blocks) + 5 sensitivity arms = 19.
    assert len(blocks) == 19
    primary_blocks = [
        b for b in blocks.values()
        if str(b["args"].get("arm_id", "union_niid")) == "union_niid"
    ]
    assert len(primary_blocks) == 14
    block_thetas = sorted({float(b["args"]["theta"]) for b in primary_blocks})
    assert block_thetas == EXPECTED_THETAS


def test_theta_scale_direction_monotonically_scales_per_copy_susceptibility() -> None:
    """Larger theta monotonically increases susceptibility_scale (E_peak * E[s] == theta)."""
    profile = load_covid_profile()
    e_peak = 10.0 ** float(profile["emission_shape"]["peak_positive_log10_copies_per_day"])
    susceptibilities = []
    for theta in EXPECTED_THETAS:
        ov = theta_profile_overrides(profile, theta)
        dr = ov["dose_response"]
        alpha = float(dr["alpha"])
        beta = float(dr["beta"])
        mean_s = float(dr["susceptibility_scale"]) * alpha / (alpha + beta)
        assert pytest.approx(e_peak * mean_s, rel=1e-9) == theta
        susceptibilities.append(mean_s)
    assert all(a < b for a, b in zip(susceptibilities, susceptibilities[1:]))


def test_dp_union_04_sensitivity_arms_include_zhou_mask_rna() -> None:
    """DP-UNION-04 runner exposes sens_zhou_mask_rna and dispatches all 4 sensitivity arms."""
    assert "sens_zhou_mask_rna" in SENSITIVITY_ARMS
    assert "sens_onset_peaked_viable_gt" not in SENSITIVITY_ARMS
    profile = load_covid_profile()
    for arm_id in SENSITIVITY_ARMS:
        ov = _sensitivity_pathogen_override(arm_id, profile, 10000.0)
        assert isinstance(ov, dict)
        assert ov
    with pytest.raises(ValueError, match="Unknown DP-UNION-04 arm_id"):
        _sensitivity_pathogen_override("nonexistent_arm", profile, 10000.0)


# ── Target (c): Unsaturated D0-15 GT & ONSET_PEAKED_VIABLE_DAILY ──────────


def test_shipped_primary_viable_profile_intrinsic_gt_and_zhou_comparator() -> None:
    """Primary profile yields intrinsic GT in [4.5, 6.0] d; Zhou-RNA retained as comparator."""
    active = _pathogen_by_id("data/pathogens/active_profiles.json", PATHOGEN)
    edison = _pathogen_by_id("data/pathogens/edison_10pathogen_profiles.json", PATHOGEN)
    assert active["emission_shape"]["daily"] == edison["emission_shape"]["daily"]
    assert active["emission_shape"]["daily"] == [dict(r) for r in ONSET_PEAKED_VIABLE_DAILY]
    assert active["emission_shape"]["episodic_burst"]["max_viable_day"] == 8

    ancestral = with_ancestral_incubation(active)
    primary_gt = compute_intrinsic_gt_and_growth_rate(ancestral, r0=2.5)
    assert 4.5 <= primary_gt["intrinsic_gt_mean_days"] <= 6.0

    zhou_ov = zhou_mask_rna_overrides(active, 1e5)
    assert zhou_ov["emission_shape"]["daily"] == [dict(r) for r in ZHOU_MASK_RNA_DAILY]
    assert zhou_ov["emission_shape"]["episodic_burst"]["max_viable_day"] == 9
    zhou_profile = {**ancestral, "emission_shape": zhou_ov["emission_shape"]}
    zhou_gt = compute_intrinsic_gt_and_growth_rate(zhou_profile, r0=2.5)
    # Under Lauer 2020 ancestral incubation (5.2 d, GSD 1.43), Zhou mask-RNA
    # shifts to ~8.65 d (still > 8.0 d and > 2.5 d above primary viable GT).
    assert zhou_gt["intrinsic_gt_mean_days"] > 8.0
    assert zhou_gt["intrinsic_gt_mean_days"] - primary_gt["intrinsic_gt_mean_days"] > 2.5

    primary_total = sum(
        r["detection_probability"] * r["conditional_positive_relative_shape"]
        for r in ONSET_PEAKED_VIABLE_DAILY
    )
    zhou_total = sum(
        r["detection_probability"] * r["conditional_positive_relative_shape"]
        for r in ZHOU_MASK_RNA_DAILY
    )
    primary_pre = sum(
        r["detection_probability"] * r["conditional_positive_relative_shape"]
        for r in ONSET_PEAKED_VIABLE_DAILY
        if int(r["day"]) < 0
    )
    zhou_pre = sum(
        r["detection_probability"] * r["conditional_positive_relative_shape"]
        for r in ZHOU_MASK_RNA_DAILY
        if int(r["day"]) < 0
    )
    assert primary_total / zhou_total > 1.8
    assert primary_pre / zhou_pre > 5.0

    day7_ov = day7_viable_cutoff_overrides(active, 1e5)
    day7_shape = day7_ov["emission_shape"]
    assert day7_shape["source_family"] == "primary_culture_day7_viable_cutoff_adv005"
    assert day7_shape["episodic_burst"]["max_viable_day"] == 7
    tail_rows = [row for row in day7_shape["daily"] if int(row["day"]) >= 8]
    assert tail_rows
    for row in tail_rows:
        assert row["detection_probability"] == pytest.approx(0.0)
        assert row["conditional_positive_relative_shape"] == pytest.approx(0.0)
    assert any(
        row["detection_probability"] > 0.0
        for row in day7_shape["daily"]
        if int(row["day"]) == 7
    )


# ── Target (d): ADV-057 GrandPlaza pre/post enforcement reporting ─────────


def test_grandplaza_hvac_enforcement_audit_partitions_pre_and_post_epochs() -> None:
    """Events with epoch <= activation_epoch are pre-enforcement; epoch > activation_epoch are post."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    sim = SimpleNamespace(clock=clock)
    ledger = QuarantineAttributionLedger()
    ledger.activation_epoch = 391
    ledger.events = [
        {"epoch": 370, "zone": "GrandPlaza", "pathway": "hvac", "target_agent_id": 1},
        {"epoch": 386, "zone": "GrandPlaza", "pathway": "hvac", "target_agent_id": 1},
        {"epoch": 391, "zone": "GrandPlaza", "pathway": "hvac", "target_agent_id": 1},
        {"epoch": 392, "zone": "GrandPlaza", "pathway": "hvac", "target_agent_id": 1},
        {"epoch": 395, "zone": "CabinDeck", "pathway": "hvac", "target_agent_id": 1},
        {"epoch": 395, "zone": "GrandPlaza", "pathway": "aerosol", "target_agent_id": 1},
        {"epoch": 395, "zone": "GrandPlaza", "pathway": "hvac", "target_agent_id": 2},
    ]
    agents_by_id = {
        1: SimpleNamespace(role="passenger"),
        2: SimpleNamespace(role="crew"),
    }
    audit = _grandplaza_hvac_enforcement_audit(sim, ledger, agents_by_id, start=16, end=30)
    assert audit["activated"] is True
    assert audit["activation_epoch"] == 391
    assert audit["enforcement_boundary_semantics"] == "post_enforcement_strictly_gt_activation_epoch"
    assert audit["total_quarantine_window_events"] == 3
    assert audit["pre_enforcement_events"] == 2
    assert audit["post_enforcement_events"] == 1
    assert audit["pre_enforcement_epochs"] == [386, 391]
    assert audit["post_enforcement_epochs"] == [392]


def test_readout_aggregate_grandplaza_hvac_audit_and_evaluate_rung() -> None:
    """evaluate_rung aggregates pre/post GrandPlaza HVAC events across cells cleanly."""
    agg = _aggregate_grandplaza_hvac_audit([
        {"grandplaza_hvac_enforcement_audit": {"pre_enforcement_events": 2, "post_enforcement_events": 0}},
        {"grandplaza_hvac_enforcement_audit": {"pre_enforcement_events": 1, "post_enforcement_events": 3}},
        {"other": True},
    ])
    assert agg == {
        "enforcement_boundary_semantics": "post_enforcement_strictly_gt_activation_epoch",
        "cells_with_audit": 2,
        "total_pre_enforcement_events": 3,
        "total_post_enforcement_events": 3,
        "cells_with_post_enforcement_events": 1,
    }

    cell = {
        "cell": {"theta": 5620.0, "seed": 20200205, "arm_id": "union_niid"},
        "seed_ring": {"aboard_window_acquisitions": 12},
        "kagoshima_index_ashore": True,
        "infections_total": 500,
        "infections_before_quarantine": 200,
        "infections_during_window": 250,
        "during_window_by_role": {"passenger": 200, "crew": 50},
        "during_quarantine_by_role": {"passenger": 200, "crew": 50},
        "lab_confirmed_total": 350,
        "acquisition_curve": [0] * 10 + [50] * 10 + [0] * 16,
        "onset_curve": [0] * 5 + [10] * 10 + [0] * 21,
        "grandplaza_hvac_enforcement_audit": {
            "pre_enforcement_events": 1,
            "post_enforcement_events": 0,
        },
    }
    rung = evaluate_rung(5620.0, [cell], arm_id="union_niid")
    assert rung["grandplaza_hvac_enforcement_audit"]["cells_with_audit"] == 1
    assert rung["grandplaza_hvac_enforcement_audit"]["total_pre_enforcement_events"] == 1
    assert rung["grandplaza_hvac_enforcement_audit"]["total_post_enforcement_events"] == 0
    assert rung["grandplaza_hvac_enforcement_audit"]["cells_with_post_enforcement_events"] == 0


def test_resolved_symptom_prior_negative_does_not_take_first_pass_retest() -> None:
    """Devin review regression: resolved pre-swab symptoms must not take Pass-1 retests."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    tiers = {
        "symptomatic_or_contact": EligibilityTier(
            tier_id="symptomatic_or_contact",
            rule=RULE_SYMPTOMATIC_OR_CONTACT,
        ),
        "age_80_plus": EligibilityTier(
            tier_id="age_80_plus",
            rule=RULE_PASSENGERS_IN_AGE_BANDS,
            age_bands=("80+",),
        ),
    }
    campaign = CampaignSchedule(
        campaign_id="dp_tight",
        pathogen_id=PATHOGEN,
        source="unit",
        evidence_grade="n/a",
        tiers=tiers,
        days=[
            CampaignDay(
                day_offset=0,
                tests=2,
                tiers=("symptomatic_or_contact", "age_80_plus"),
            ),
        ],
        start_day=20,
    )
    mod = SyndromicSurveillance(
        clock=clock,
        rng=np.random.default_rng(20200205),
        symptom_severity_profiles=_minimal_profile([1.0] * 15),
        testing_campaigns=[campaign],
        retest_negatives_on_indication=True,
    )
    # Two prior-negative passengers sampled on Day 16 (epoch 384), both with
    # historical symptom onset on Day 10 (epoch 240):
    # - agent 1: already RECOVERED, no confirmed cabin contact -> must NOT get Pass-1 retest
    # - agent 2: still SYMPTOMATIC on Day 20 -> MUST get Pass-1 follow-up retest
    # - agent 3: never-sampled passenger (age 80+) -> MUST beat agent 1 for Pass-1 capacity
    mod._presentation_onset_epoch[1] = 240
    mod._presentation_onset_epoch[2] = 240
    mod._lab_sampled[(PATHOGEN, 1)] = 384
    mod._lab_sampled[(PATHOGEN, 2)] = 384
    mod._lab_sample_count[(PATHOGEN, 1)] = 1
    mod._lab_sample_count[(PATHOGEN, 2)] = 1

    agents = [
        {
            "agent_id": 1,
            "role": "passenger",
            "age_band": "70-79",
            "cabin_mate_ids": (),
            "pathogen_infections": {PATHOGEN: {"illness": "RECOVERED"}},
        },
        {
            "agent_id": 2,
            "role": "passenger",
            "age_band": "70-79",
            "cabin_mate_ids": (),
            "pathogen_infections": {PATHOGEN: {"illness": "SYMPTOMATIC"}},
        },
        {
            "agent_id": 3,
            "role": "passenger",
            "age_band": "80+",
            "cabin_mate_ids": (),
            "pathogen_infections": {},
        },
    ]
    negatives = {1, 2}
    new_ind = mod._new_indication_retestable(agents, PATHOGEN, negatives, current_day=20)
    assert 2 in new_ind
    assert 1 not in new_ind

    roster = campaign.specimen_roster(
        agents,
        20,
        confirmed_ids=set(),
        already_sampled={1, 2},
        reported_symptomatic_ids={1, 2},
        retest_on_indication=negatives,
        retest_on_new_indication=new_ind,
        rng=np.random.default_rng(7),
    )
    assert set(roster) == {2, 3}
    assert 1 not in roster
