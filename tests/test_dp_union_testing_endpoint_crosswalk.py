"""The DP-UNION-02 testing-endpoint crosswalk matches its sources and the saved control.

The checks are arithmetic and identity. They do not run a voyage and they do
not pick a date or a unit because a saved cell lands nearer 634 or 691.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CROSSWALK = REPO / "docs/covid/dp_union_02_testing_endpoint_crosswalk.json"
READOUT = REPO / "docs/covid/dp_union_02_elig_expand_01_readout.json"

_REPORTED_TESTS = (31, 71, 171, 6, 57, 103, 53, 221, 217, 289, 504, 681, 607, 52)
_REPORTED_POSITIVES = (10, 10, 41, 3, 6, 65, 39, 44, 67, 70, 99, 88, 79, 13)


def _crosswalk() -> dict:
    return json.loads(CROSSWALK.read_text(encoding="utf-8"))


def test_published_daily_cells_close_on_the_printed_cumulatives() -> None:
    body = _crosswalk()
    checks = body["published_daily_series"]["arithmetic_checks"]
    assert sum(_REPORTED_TESTS) == 3063
    assert sum(_REPORTED_POSITIVES) == 634
    assert checks["mizumoto_reported_daily_tests_sum"] == 3063
    assert checks["mizumoto_reported_daily_positives_sum"] == 634
    assert checks["3063_plus_831"] == 3894
    assert checks["634_plus_57"] == 691
    step = checks["217_67_is_one_step"]
    assert step["to_tests_cumulative"] - step["from_tests_cumulative"] == 217
    assert step["to_positive_cumulative"] - step["from_positive_cumulative"] == 67


def test_unavailable_days_are_not_observed_zeros() -> None:
    rows = {
        row["calendar_date"]: row
        for row in _crosswalk()["published_daily_series"]["rows"]
    }
    for day in ("2020-02-11", "2020-02-21", "2020-02-22"):
        assert rows[day]["printed_zero"] is False
        assert rows[day]["availability"].startswith("unavailable")
    assert rows["2020-02-14"]["mizumoto_daily_cell"] == "NA"
    assert rows["2020-02-15"]["yamahata_daily_cell"] == "not_available"
    assert rows["2020-02-14"]["yamahata_tests"] == 217
    assert rows["2020-02-15"]["mizumoto_tests"] == 217


def test_control_seed_channels_match_the_saved_readout_and_stay_separate() -> None:
    body = _crosswalk()
    seed = body["control_seed"]
    identity = seed["identity"]
    readout = json.loads(READOUT.read_text(encoding="utf-8"))
    arm = readout["seeds"]["20200208"]["replicas"][0]["stratum"]["arms"]["record_control"]
    day31 = seed["channel_reconciliation"]["through_day_31"]
    day34 = seed["channel_reconciliation"]["through_day_34"]
    volume31 = arm["specimen_volume_counts"]["through_day31"]
    positive31 = arm["positive_unit_counts"]["through_day31"]
    t3 = arm["secondary_diagnostics"]["dp_union_t3"]
    onboard = arm["secondary_diagnostics"]["dp_union_onboard_table"]

    assert identity["sha256"].startswith("ad73c470")
    assert identity["arm_id"] == "record_control"
    assert day31["campaign_specimens"] == volume31["campaign_specimens"] == 3063
    assert day31["passive_specimens"] == volume31["passive_specimens"] == 1651
    assert day31["total_specimens"] == 3063 + 1651
    assert day31["campaign_positive_specimens"] == positive31["campaign"]["positive_specimens"] == 150
    assert day31["passive_positive_specimens"] == positive31["passive"]["positive_specimens"] == 953
    assert day31["total_positive_specimens"] == 150 + 953
    assert t3["positives_through_day"] == 150
    assert t3["specimens_through_day"] == 3063
    assert t3["positives_through_day"] == day31["campaign_positive_specimens"]
    assert onboard["positives_through_day"] == day34["campaign_positive_specimens"] == 151
    assert onboard["specimens_through_day"] == day34["campaign_specimens"] == 3834
    assert day34["campaign_specimens"] == 3063 + day34["crew_wave_specimens_rostered"]
    assert day34["crew_wave_cap"] - day34["crew_wave_specimens_rostered"] == day34["crew_wave_unspent"] == 60
    assert day31["passive_not_in_t3_numerator_or_denominator"] is True


def test_blocked_comparisons_name_missing_fields_and_do_not_retarget() -> None:
    body = _crosswalk()
    assert body["output_contract"]["t3"]["cumulative_positives"] == 634
    assert body["output_contract"]["onboard_table"]["positives"] == 691
    blocked = body["decision"]["blocked"]
    assert blocked
    for item in blocked:
        assert item["missing_fields"]
    classes = {item["comparison_class"] for item in body["endpoints"]}
    assert classes == {"defensible_now", "alternative_or_bound", "blocked"}
    absent = [
        day for day in body["control_seed"]["days"]
        if day.get("model_row") == "absent"
    ]
    assert {day["calendar_date"] for day in absent} == {
        "2020-02-11", "2020-02-14", "2020-02-21", "2020-02-22",
    }
    simulated_zeros = [
        day["calendar_date"] for day in body["control_seed"]["days"]
        if day.get("model_zero_is_simulated") is True
    ]
    assert "2020-02-11" not in simulated_zeros
    assert "2020-02-14" not in simulated_zeros
    assert "2020-02-12" in simulated_zeros
