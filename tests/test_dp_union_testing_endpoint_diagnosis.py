"""Lock the DP-UNION-02 testing-endpoint diagnosis against saved artifacts.

Arithmetic and identity only. No voyage. No theta selection. No retargeting.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DIAGNOSIS = REPO / "docs/covid/dp_union_02_testing_endpoint_diagnosis.json"
ELIG = REPO / "docs/covid/dp_union_02_elig_expand_01_readout.json"
PILOT = REPO / "docs/covid/dp_union_02_pilot_readout.json"
OBS = REPO / "docs/covid/dp_union_02_obs_attrib_02_readout.json"
CROSSWALK = REPO / "docs/covid/dp_union_02_testing_endpoint_crosswalk.json"

SEEDS = ("20200208", "20200213", "20200302", "20200320", "20200321")


def _diagnosis() -> dict:
    return json.loads(DIAGNOSIS.read_text(encoding="utf-8"))


def test_diagnosis_keeps_images_targets_and_channels_separate() -> None:
    body = _diagnosis()
    assert body["review_baseline"].startswith("d92161eb")
    images = body["execution_images"]
    pilot_digest = images["pilot_and_canary"]["image"].split("@", 1)[1]
    obs_digest = images["obs_attrib_02"]["image"]["digest"]
    elig_digest = images["elig_expand_01_record_control"]["image_digest"]
    assert len({pilot_digest, obs_digest, elig_digest}) == 3
    assert "run voyages" in body["does_not"]
    assert "score or select a theta row" in body["does_not"]
    assert body["five_control_prewave_reconciliation"]["finding"]["passive_kept_separate"] is True
    alt = next(
        row for row in body["per_seed_calendar"]["rows"] if row["voyage_day"] == 25
    )
    assert alt["217_67_alternatives"]["mizumoto_report_date"] == "2020-02-15"
    assert alt["217_67_alternatives"]["yamahata_date"] == "2020-02-14"


def test_five_controls_spend_3063_on_top_selecting_tier_after_ladder_opens() -> None:
    body = _diagnosis()
    elig = json.loads(ELIG.read_text(encoding="utf-8"))
    finding = body["five_control_prewave_reconciliation"]["finding"]
    assert "top tier consumed every pre-wave slot" in finding["after_broader_screening"]
    assert "cannot establish the historical age-band mix" in finding["after_broader_screening"]

    for seed in SEEDS:
        control = body["five_control_prewave_reconciliation"]["controls"][seed]
        arm = elig["seeds"][seed]["replicas"][0]["stratum"]["arms"]["record_control"]
        assert control["campaign_specimens_through_day_31"] == 3063
        assert control["prewave_campaign_tier_symptomatic_or_contact"] == 3063
        assert arm["specimen_count_shifts"]["tier"]["symptomatic_or_contact"] == 3063
        assert control["after_broader_screening_campaign_specimens"] == 2624
        assert control["after_broader_screening_unspent_sum"] == 0
        assert control["absent_voyage_days_in_log"] == [22, 25, 32, 33]
        for day_row in control["after_broader_screening_days"]:
            assert day_row["candidate_total"] == 3710
            assert day_row["unspent_capacity"] == 0
            assert day_row["rostered_total"] == day_row["declared_capacity"]


def test_compact_table_matches_elig_pilot_obs_without_splicing() -> None:
    body = _diagnosis()
    elig = json.loads(ELIG.read_text(encoding="utf-8"))
    pilot = json.loads(PILOT.read_text(encoding="utf-8"))
    obs = json.loads(OBS.read_text(encoding="utf-8"))
    pilot_1e9 = next(row for row in pilot["rows"] if row["theta"] == 1e9)["reported_only"]
    obs_1e9 = obs["reduction"]["theta"]["1000000000.0"]["seeds"]
    by_seed = {row["seed"]: row for row in body["compact_table"]}

    for seed in SEEDS:
        arm = elig["seeds"][seed]["replicas"][0]["stratum"]["arms"]["record_control"]
        row = by_seed[int(seed)]
        elig_p31 = arm["positive_unit_counts"]["through_day31"]["campaign"][
            "positive_specimens"
        ]
        pilot_p31 = pilot_1e9["p31_per_seed"][seed]
        obs_p31 = obs_1e9[seed]["aggregate_scalars"]["p31_positive_specimens"]["median"]
        assert row["elig_p31"] == elig_p31
        assert row["pilot_p31"] == pilot_p31 == obs_p31
        assert row["top_tier_prewave_specimens"] == 3063
        # Pilot/OBS and ELIG control are different images; do not require equality.
        assert "do_not_splice" in body["per_seed_calendar"]["onsets_and_first_confirmations"]


def test_timing_discrepancy_and_next_check_are_independent_of_h5() -> None:
    body = _diagnosis()
    cross = json.loads(CROSSWALK.read_text(encoding="utf-8"))
    timing = body["timing_discrepancy_independent_of_testing_comparison"]["evidence"]
    assert timing["obs_attrib_02_acquisition_share_by_day4_median_across_seeds"] > 0.98
    assert timing["pilot_during_window_infections_median"] == 0
    assert "Greg Mortimer" in timing["note"]
    assert "not used" in timing["note"]
    decision = body["decision"]["most_useful_next_check"]
    assert "generation-resolved acquisition audit" in decision
    assert "not a correction or theta selection" in decision
    assert cross["output_contract"]["t3"]["cumulative_positives"] == 634
    assert cross["output_contract"]["onboard_table"]["positives"] == 691
    missing = {item["field"] for item in body["cannot_determine"]}
    assert "collection_date_and_collection_to_report_lag_of_each_reported_row" in missing
    assert "infector_generation_venue_or_ring_provenance_for_day0_to_day4_acquisitions" in missing
    assert "campaign_only_first_versus_retest_matrix_for_the_3063" not in missing

    matrix = body["five_control_prewave_reconciliation"]["campaign_first_retest_by_seed"]
    assert sum(counts["first"] for counts in matrix.values()) == 3967
    assert sum(counts["retest"] for counts in matrix.values()) == 11348
    assert all(counts["first"] + counts["retest"] == 3063 for counts in matrix.values())
