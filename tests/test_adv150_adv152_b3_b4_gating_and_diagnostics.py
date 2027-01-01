"""Regression tests for ADV-150 / ADV-152 (Track B Cycle 10 B-3 & B-4 offline).

Verifies:
1. Tautological onset_record_linkage strict/inclusive bounds retired from Owner Regime 2 tables.
2. Undated-symptomatic censoring audit shows |censored_T4 - operational_T4| == 0.0.
3. dp_union_04/readout.py and regime13_clinical_only_bridge_v1/{readout,validate}.py enforce
   role-stratified clinical_only T4 (zero pooled in_band: true flags), cohort_forward_gt parity,
   and founder-conditional pre-Day-16 saturation (P(> 0.25 | founder) <= 0.20, defeating all-cell dilution).
4. Zero-sim 3-way T4 decomposition and archived transmission-tree GT edge decomposition scripts.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from campaigns.covid.dp_union_04.readout import (
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
    evaluate_founder_pre_day16_saturation,
    evaluate_role_stratified_t4_clinical_only,
    evaluate_rung,
    summarize_epidemic_outcomes,
)
from campaigns.covid.iteration12_paired_exploratory_v1.onset_linkage_crosswalk import (
    reduce_onset_crosswalk,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.gt_edge_decomposition import (
    _load_sars_emission_kernel,
    _zone_class,
    reduce_gt_edge_decomposition,
    score_cell_gt_edges,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.t4_3way_decomposition import (
    reduce_t4_3way,
    score_cell_t4_3way,
)
from crusher_labs.onset_record_linkage import (
    OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS,
    RECORDED_ONSET_VARIANT_DECISION_STATUS,
    compute_undated_symptomatic_censoring_audit,
    linkage_positive_rows_through_day,
    score_recorded_onset_t4_variants,
)

REPO = Path(__file__).resolve().parent.parent


def _dp04_cell(
    *,
    theta: float,
    seed: int,
    founder: bool,
    pre_day16_ar: float,
    subclinical_mode: str = "clinical_only",
    kagoshima_ashore: bool = False,
) -> dict[str, Any]:
    return {
        "cell": {"theta": float(theta), "seed": int(seed), "arm_id": "union_niid"},
        "is_founder": founder,
        "kagoshima_index_ashore": kagoshima_ashore,
        "ignition_day": 7.0 if founder else None,
        "before_share": 0.173 if founder else None,
        "during_passenger": 250.0 if founder else 0.0,
        "during_crew": 15.0 if founder else 0.0,
        "capture_serial_icc": 0.78 if founder else None,
        "realized_exempt_share": 0.256,
        "realized_exempt_crew_count": 268,
        "assigned_exempt_share": 268 / 1045,
        "assigned_exempt_crew_count": 268,
        "crew_total": 1045,
        "crew_berthing_conserved": True,
        "mixed_status_cabins": 0,
        "pre_day16_attack_rate": float(pre_day16_ar),
        "arm_controls": {"subclinical_predicate_mode": subclinical_mode},
        "campaign_specimen_log": (
            [
                {"agent_id": 1000 + i, "role": "passenger", "day": 25, "epoch": 600, "positive": True, "wave": "pax_sweep", "currently_symptomatic_at_specimen": False, "subclinical_at_specimen": (i < 16)}
                for i in range(32)
            ]
            + [
                {"agent_id": 2000 + i, "role": "passenger", "day": 25, "epoch": 600, "positive": True, "wave": "pax_sweep", "currently_symptomatic_at_specimen": True, "subclinical_at_specimen": False}
                for i in range(68)
            ]
            + [
                {"agent_id": 3000 + i, "role": "crew", "day": 25, "epoch": 600, "positive": True, "wave": "crew_sweep", "currently_symptomatic_at_specimen": False, "subclinical_at_specimen": (i < 2)}
                for i in range(5)
            ]
            + [
                {"agent_id": 4000 + i, "role": "crew", "day": 25, "epoch": 600, "positive": True, "wave": "crew_sweep", "currently_symptomatic_at_specimen": True, "subclinical_at_specimen": False}
                for i in range(15)
            ]
        ) if founder else [],
        "infection_truth": {
            "acquisition_epoch_by_agent": {"0": 0, "1": 24, "2": 144},
            "incubation_days_by_agent": {"0": 4.0, "1": 4.0},
        },
        "passive_transmission_tree": [
            {
                "source_agent_id": 0,
                "target_agent_id": 1,
                "epoch": 24,
                "generation": 1,
                "dominant_pathway": "droplet",
                "zone": "PAX_CABIN_101",
            },
            {
                "source_agent_id": 1,
                "target_agent_id": 2,
                "epoch": 144,
                "generation": 2,
                "dominant_pathway": "droplet",
                "zone": "PAX_CABIN_101",
            },
        ] if founder else [],
    }


def test_adv150_onset_linkage_variants_retired_from_owner_decision_tables() -> None:
    """Strict/inclusive onset-linkage variants are retired from Owner Regime 2 tables."""
    assert OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS == ()
    assert (
        RECORDED_ONSET_VARIANT_DECISION_STATUS["ship_record_strict_pre_specimen_epoch"]["status"]
        == "retired_tautological"
    )
    assert (
        RECORDED_ONSET_VARIANT_DECISION_STATUS["ship_record_strict_pre_specimen_epoch"]["owner_decision_table_eligible"]
        is False
    )
    assert (
        RECORDED_ONSET_VARIANT_DECISION_STATUS["ship_record_inclusive_through_specimen_epoch"]["status"]
        == "retired_report_probability_rescaled"
    )
    assert (
        RECORDED_ONSET_VARIANT_DECISION_STATUS["eventual_dated_onset_at_specimen_time"]["status"]
        == "retired_report_probability_rescaled"
    )

    linkage = {
        "schema": "crusher/onset-record-linkage/v1",
        "positive_specimen_rows": [
            {
                "agent_id": 1,
                "role": "passenger",
                "day": 25,
                "specimen_epoch": 600, "specimen_day": 25, "epoch": 600,
                "positive": True,
                "wave": "passenger_sweep",
                "currently_symptomatic_at_specimen": True,
                "ever_symptomatic_by_specimen": True,
                "has_dated_onset_record": True,
                "recorded_onset_epoch": 600,
            },
            {
                "agent_id": 2,
                "role": "passenger",
                "day": 25,
                "specimen_epoch": 600, "specimen_day": 25, "epoch": 600,
                "positive": True,
                "wave": "passenger_sweep",
                "currently_symptomatic_at_specimen": True,
                "ever_symptomatic_by_specimen": True,
                "has_dated_onset_record": False,
                "recorded_onset_epoch": None,  # undated symptomatic
            },
            {
                "agent_id": 3,
                "role": "passenger",
                "day": 25,
                "specimen_epoch": 600, "specimen_day": 25, "epoch": 600,
                "positive": True,
                "wave": "passenger_sweep",
                "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False,
                "has_dated_onset_record": False,
                "recorded_onset_epoch": None,
            },
            {
                "agent_id": 4,
                "role": "crew",
                "day": 25,
                "specimen_epoch": 600, "specimen_day": 25, "epoch": 600,
                "positive": True,
                "wave": "crew_sweep",
                "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False,
                "has_dated_onset_record": False,
                "recorded_onset_epoch": None,
            },
        ],
    }
    scored = score_recorded_onset_t4_variants(linkage, through_day=31)
    assert scored["owner_decision_table_eligible"] is False
    assert scored["owner_decision_table_variants"] == []
    assert scored["retirement_status"] == "retired_from_owner_regime2_decision_tables"

    rows = linkage_positive_rows_through_day(linkage, through_day=31)
    audit = compute_undated_symptomatic_censoring_audit(rows)
    assert audit["dated_symptomatic_count"] == 1
    assert audit["undated_symptomatic_count"] == 1
    assert audit["asymptomatic_at_specimen_count"] == 2
    assert audit["abs_diff_vs_operational_t4"] == pytest.approx(0.0, abs=1e-12)
    assert audit["undated_symptomatic_censored_t4_share"] == pytest.approx(audit["operational_t4_share"])

    crosswalk = reduce_onset_crosswalk({"arm_a": [{"onset_record_linkage": linkage, "is_founder": True}]}, campaign_id="TEST", pairings={})
    assert crosswalk["owner_decision_table_eligible"] is False
    assert crosswalk["owner_decision_table_variants"] == []
    assert "retirement_notice" in crosswalk


def test_adv150_adv152_dp_union_04_role_stratified_t4_and_founder_saturation_gate() -> None:
    """Founder-conditional saturation catches all-cell dilution and strips pooled in_band flags."""
    cells: list[dict[str, Any]] = []
    for i in range(60):
        cells.append(_dp04_cell(theta=2320.0, seed=1000 + i, founder=False, pre_day16_ar=0.0, kagoshima_ashore=(i % 2 == 0)))
    for i in range(28):
        cells.append(_dp04_cell(theta=2320.0, seed=2000 + i, founder=True, pre_day16_ar=0.18, kagoshima_ashore=(i % 2 == 0)))
    for i in range(12):
        cells.append(_dp04_cell(theta=2320.0, seed=3000 + i, founder=True, pre_day16_ar=0.31, kagoshima_ashore=(i % 2 == 0)))

    sat = evaluate_founder_pre_day16_saturation(cells)
    assert sat["all_cell_median_diagnostic"] == pytest.approx(0.0)
    assert sat["founder_median"] == pytest.approx(0.18)
    assert sat["founder_gt_025_count"] == 12
    assert sat["founder_gt_025_prob"] == pytest.approx(12 / 40)
    assert sat["tail_prob_ceiling"] == pytest.approx(FOUNDER_SATURATION_TAIL_PROB_CEILING)
    assert sat["saturated"] is True
    assert sat["pass"] is False

    rung = evaluate_rung(2320.0, cells, arm_id="union_niid")
    assert rung["founder_pre_day16_saturation"]["pass"] is False
    assert rung["admissible"] is False
    assert rung["cohort_forward_gt"]["by_source_cohort"]["d0_5"]["overall"]["edge_weighted_mean_days"] == pytest.approx(5.0)

    t4 = evaluate_role_stratified_t4_clinical_only(cells)
    assert t4["clinical_only_enforced"] is True
    assert t4["pooled_in_band_removed"] is True
    assert t4["pooled_diagnostic_only"] is True
    assert "in_band" not in t4
    assert t4["role_stratified_day31"]["passenger"]["t4_asymptomatic_share_pooled"] == pytest.approx(0.32)
    assert t4["role_stratified_day31"]["crew"]["t4_asymptomatic_share_pooled"] == pytest.approx(0.25)
    assert t4["subclinical_share_of_t4_numerator_by_role"]["passenger"] == pytest.approx(0.5)

    legacy_cells = [
        _dp04_cell(theta=1944.0, seed=4000 + i, founder=True, pre_day16_ar=0.10, subclinical_mode="legacy", kagoshima_ashore=(i % 2 == 0))
        for i in range(20)
    ]
    rung_legacy = evaluate_rung(1944.0, legacy_cells, arm_id="union_niid")
    assert rung_legacy['role_stratified_t4_clinical_only']["clinical_only_enforced"] is False
    assert rung_legacy["admissible"] is False

    operational_legacy = evaluate_rung(
        1944.0,
        legacy_cells,
        arm_id="arm_2_3_agnostic",
        require_clinical_only_predicate=False,
    )
    assert operational_legacy['role_stratified_t4_clinical_only']["clinical_only_enforced"] is False
    assert operational_legacy["admissible"] is True

    clean_cells = [
        _dp04_cell(theta=1944.0, seed=5000 + i, founder=True, pre_day16_ar=0.12 if i < 18 else 0.27, kagoshima_ashore=(i % 2 == 0))
        for i in range(20)
    ]
    rung_clean = evaluate_rung(1944.0, clean_cells, arm_id="union_niid")
    assert rung_clean["founder_pre_day16_saturation"]["pass"] is True
    assert rung_clean['role_stratified_t4_clinical_only']["clinical_only_enforced"] is True
    assert rung_clean["admissible"] is True

    epi_clean = summarize_epidemic_outcomes(clean_cells)
    epi_sat = summarize_epidemic_outcomes(cells)
    assert epi_clean["adv099_clause1_check"]["pass"] is True
    assert epi_sat["adv099_clause1_check"]["pass"] is False


def test_adv150_t4_3way_decomposition_is_100pct_mece_and_role_stratified() -> None:
    """3-way operational T4 numerator decomposition partitions 100.0% of numerator by role."""
    payload = {
        "cell": {"theta": 2320.0, "seed": 20200205},
        "is_founder": True,
        "campaign_specimen_log": [
            {
                "agent_id": 10, "role": "passenger", "day": 25, "specimen_epoch": 600, "specimen_day": 25, "epoch": 600, "positive": True,
                "wave": "passenger_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": True,
            },
            {
                "agent_id": 11, "role": "passenger", "day": 25, "specimen_epoch": 600, "specimen_day": 25, "epoch": 600, "positive": True,
                "wave": "passenger_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 12, "role": "passenger", "day": 25, "specimen_epoch": 600, "specimen_day": 25, "epoch": 600, "positive": True,
                "wave": "passenger_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 13, "role": "passenger", "day": 25, "specimen_epoch": 600, "specimen_day": 25, "epoch": 600, "positive": True,
                "wave": "passenger_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": True, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 14, "role": "passenger", "day": 25, "specimen_epoch": 600, "specimen_day": 25, "epoch": 600, "positive": True,
                "wave": "passenger_sweep", "currently_symptomatic_at_specimen": True,
                "ever_symptomatic_by_specimen": True, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 15, "role": "passenger", "day": 25, "specimen_epoch": 600, "specimen_day": 25, "epoch": 600, "positive": False,
                "wave": "passenger_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 20, "role": "crew", "day": 28, "epoch": 672, "positive": True,
                "wave": "crew_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": True,
            },
            {
                "agent_id": 21, "role": "crew", "day": 28, "epoch": 672, "positive": True,
                "wave": "crew_sweep", "currently_symptomatic_at_specimen": True,
                "ever_symptomatic_by_specimen": True, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 22, "role": "crew", "day": 28, "epoch": 672, "positive": False,
                "wave": "crew_sweep", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": False,
            },
            {
                "agent_id": 23, "role": "crew", "day": 31, "epoch": 744, "positive": True,
                "wave": "crew_wave", "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False, "subclinical_at_specimen": False,
            },
        ],
        "onset_record_linkage": {
            "records": [
                {"agent_id": 11, "onset_epoch": 648},
            ]
        },
        "funnel_hosts": {
            "11": {"symptom_severity_peak": "mild"},
            "12": {"symptom_severity_peak": "asymptomatic"},
        },
    }
    scored = score_cell_t4_3way(payload)
    reduced = reduce_t4_3way({"r13_t2320_clinical_only": [scored]})
    blk = reduced["blocks"]["r13_t2320_clinical_only"]["founders_only"]
    d31 = blk["day31_t4_3way"]
    pax = d31["passenger"]
    assert pax["positives_total"] == 5
    assert pax["t4_numerator_total"] == 4
    assert pax["numerator_counts"]["subclinical"] == 1
    assert pax["numerator_counts"]["presymptomatic"] == 1
    assert pax["numerator_counts"]["true_asymptomatic"] == 1
    assert pax["numerator_counts"]["post_symptomatic_resolved"] == 1
    assert pax["numerator_share_sum"] == pytest.approx(1.0)

    crew = d31["crew"]
    assert crew["positives_total"] == 2  # crew_wave excluded
    assert crew["t4_numerator_total"] == 1
    assert crew["numerator_counts"]["subclinical"] == 1
    assert crew["numerator_share_sum"] == pytest.approx(1.0)

    pre = blk["pre_day31_positivity_and_t4"]
    assert pre["passenger"]["positivity_pooled"] == pytest.approx(5 / 6)
    assert pre["crew"]["positivity_pooled"] == pytest.approx(2 / 3)


def test_adv150_truth_incubation_future_clinical_onset_is_presymptomatic() -> None:
    """Truth incubation plus tree acquisition separates presymptomatic from truly asymptomatic."""
    payload = {
        "cell": {"theta": 2320.0, "seed": 20200205},
        "epoch_duration_hours": 1.0,
        "is_founder": True,
        "infection_truth": {
            "incubation_days_by_agent": {"30": 6.3, "31": 6.3},
        },
        "passive_transmission_tree": [
            {
                "source_agent_id": 1,
                "target_agent_id": 30,
                "epoch": 312,
                "generation": 1,
                "superinfection": False,
            },
            {
                "source_agent_id": 1,
                "target_agent_id": 31,
                "epoch": 312,
                "generation": 1,
                "superinfection": False,
            },
        ],
        "funnel_hosts": {
            "30": {"infection_day": 13, "symptom_severity_peak": "mild"},
            "31": {"infection_day": 13, "symptom_severity_peak": "asymptomatic"},
        },
        "campaign_specimen_log": [
            {
                "agent_id": 30,
                "role": "passenger",
                "day": 17,
                "epoch": 408,
                "positive": True,
                "wave": "",
                "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False,
                "subclinical_at_specimen": False,
                "symptom_severity_peak": "asymptomatic",
            },
            {
                "agent_id": 31,
                "role": "passenger",
                "day": 17,
                "epoch": 408,
                "positive": True,
                "wave": "",
                "currently_symptomatic_at_specimen": False,
                "ever_symptomatic_by_specimen": False,
                "subclinical_at_specimen": False,
                "symptom_severity_peak": "asymptomatic",
            },
        ],
    }

    scored = score_cell_t4_3way(payload)
    pax = scored["day31_by_role"]["passenger"]
    assert pax["t4_numerator"] == 2
    assert pax["presymptomatic"] == 1
    assert pax["true_asymptomatic"] == 1


def test_adv152_growth_rate_window_ignores_post_day15_acquisitions() -> None:
    """The analytic d5-to-d15 growth term does not use the longer Day-25 follow-through window."""
    payload = {
        "cell": {"theta": 2320.0, "seed": 20200205},
        "infection_truth": {
            "acquisition_epoch_by_agent": {"1": 0, "2": 144, "3": 480},
            "incubation_days_by_agent": {},
        },
        "passive_transmission_tree": [],
    }

    scored = score_cell_gt_edges(payload, kernel=[])
    custom_cohort = score_cell_gt_edges(payload, kernel=[], cohort_max_day=15)
    assert scored["r_cell_d5_to_d15"] == pytest.approx(math.log(2.0) / 10.0)
    assert custom_cohort["r_cell_d5_to_d15"] == pytest.approx(math.log(2.0) / 10.0)


def test_adv152_zone_class_recognizes_archived_hull_cabin_prefixes() -> None:
    """Diamond Princess archived tree zones use PC/CC/OC prefixes rather than literal cabin names."""
    assert _zone_class("PC_D8_S_F") == "passenger_cabin"
    assert _zone_class("CC_D3_F") == "crew_cabin"
    assert _zone_class("OC_D5_A") == "crew_cabin"
    assert _zone_class("HorizonCourt") == "public_venue"


def test_adv152_gt_edge_decomposition_and_regime13_founder_saturation_readout() -> None:
    """GT edge decomposition attributes forward-GT contraction and computes founder AR quantiles."""
    kernel = _load_sars_emission_kernel()
    payload = {
        "cell": {"theta": 2320.0, "seed": 20200205},
        "is_founder": True,
        "aboard_total": 3710,
        "infections_before_quarantine": int(round(0.28 * 3710)),
        "infection_truth": {
            "acquisition_epoch_by_agent": {"1": 24, "2": 120, "3": 144, "4": 240, "5": 264},
            "incubation_days_by_agent": {"1": 3.5, "2": 4.2},
        },
        "passive_transmission_tree": [
            {
                "source_agent_id": 1, "target_agent_id": 2, "epoch": 120,
                "generation": 1, "dominant_pathway": "droplet", "zone": "PAX_CABIN_101",
                "emitter_class": "baseline",
            },
            {
                "source_agent_id": 1, "target_agent_id": 3, "epoch": 144,
                "generation": 1, "dominant_pathway": "airborne", "zone": "DINING_MAIN",
                "emitter_class": "baseline",
            },
            {
                "source_agent_id": 2, "target_agent_id": 4, "epoch": 240,
                "generation": 2, "dominant_pathway": "droplet", "zone": "PAX_CABIN_101",
                "emitter_class": "baseline",
            },
            {
                "source_agent_id": 2, "target_agent_id": 5, "epoch": 264,
                "generation": 2, "dominant_pathway": "airborne", "zone": "LOUNGE_A",
                "emitter_class": "baseline",
            },
        ],
    }
    non_founder = {
        "cell": {"theta": 2320.0, "seed": 20200206},
        "is_founder": False,
        "aboard_total": 3710,
        "infections_before_quarantine": 0,
        "passive_transmission_tree": [],
    }
    scored = [score_cell_gt_edges(payload, kernel=kernel), score_cell_gt_edges(non_founder, kernel=kernel)]
    reduced = reduce_gt_edge_decomposition({"r13_t2320_clinical_only": scored})
    blk = reduced["blocks"]["r13_t2320_clinical_only"]
    fsat = blk["founder_pre_day16_saturation"]
    assert fsat["n_founders_with_rate"] == 1
    assert fsat["p50"] == pytest.approx(round(0.28 * 3710) / 3710)
    assert fsat["gt_025_prob"] == pytest.approx(1.0)
    assert fsat["pass"] is False
    assert fsat["all_cell_median_diagnostic"] < 0.25

    fgt = blk["forward_gt_d0_5"]
    assert fgt["n_edges_through_follow_day"] == 4
    assert fgt["realized_d05_forward_gt_days"] == pytest.approx(5.0)
    assert fgt["total_gap_intrinsic_minus_realized_days"] > 1.7
    assert fgt["gap_attribution_days"]["attributed_fraction_of_gap"] >= 0.90
