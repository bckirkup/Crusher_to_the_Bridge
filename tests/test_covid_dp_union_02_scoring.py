"""Hand-counted DP-UNION-02 scoring fixtures over the shared union reducer.

The DP-UNION-02 shim loads ``campaigns/covid/dp_union_01/readout.py``. These
fixtures do not run voyages and do not read committed campaign artifacts.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
_DESIGN = json.loads(
    (_REPO / "picard_framework/runs/covid_dp_union_02_design.json").read_text(
        encoding="utf-8",
    ),
)
_CONTRACT = _DESIGN["joint_contract"]
_ORDER = "SOP-017-DEDQUARTER"
_READOUT_PATH = _REPO / "campaigns/covid/dp_union_01/readout.py"


def _load_readout():
    spec = importlib.util.spec_from_file_location(
        "dp_union_shared_readout", _READOUT_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cell(
    seed: int, *, p31: int = 634, wave_pos: int = 57, during: int = 250,
    onsets: int = 200, before: int = 35, reach: int = 800, conf: int = 700,
    infections: int = 850, founders: int = 12, ignition: int | None = 8,
    specimens_31: int = 3063, wave_specimens: int = 831,
) -> dict:
    """One audit-shaped cell. Counts are the arguments, with no hidden jitter."""
    specimens_34 = specimens_31 + wave_specimens
    by_day = {
        "16": {"specimens": specimens_31, "positives": p31},
        "34": {"specimens": wave_specimens, "positives": wave_pos},
    }
    waves = {"crew_wave": wave_specimens}

    def _block(through: int) -> dict:
        late = through >= 34
        return {
            "positives_through_day": p31 + (wave_pos if late else 0),
            "specimens_through_day": specimens_34 if late else specimens_31,
            "last_specimen_day": 34,
            "specimens_by_wave": waves,
            "by_day": by_day,
        }

    return {
        "infections_total": infections,
        "aboard_total": 3711,
        "attack_rate": infections / 3711,
        "lab_confirmed_total": conf,
        "infections_before_quarantine": 400,
        "infections_during_window": during,
        "index_onset_day": 3.0,
        "index_shedding_at_day0": True,
        "dose_response": {"susceptibility_scale": 1e9 * 58.18 / 0.18},
        "quarantine_witness": {"activated": True, "activation_epoch": 391},
        "platform_fidelity": {
            "resolved_platform_id": "diamond_princess",
            "protocols_path": "data/config/protocols_covid_dp_dedicated.json",
            "fired_protocol_ids": [_ORDER],
            "close_zones_fired_flag": False,
        },
        "seed_ring": {"aboard_window_acquisitions": founders},
        "crew_window": {
            "exempt_fraction": {"crew_general": 0.25},
            "exempt_work_zones": None,
            "exempt_fraction_drawn": {_ORDER: {"crew_general": 261}},
            "at_activation": {"total_crew": 1045, "realized_exempt_share": 0.25},
        },
        "crew_duty_exclusion": {
            "resolved": {"enabled": True}, "excluded_hosts": 4,
        },
        "specimen_channel": {
            "retest_negatives_on_sweep": True,
            "campaign_waves": ["crew_wave"],
        },
        "observables": {
            "recorded_onsets": onsets,
            "onsets_before_split_day": before,
            "campaign_positives": p31 + wave_pos,
        },
        "dp_union": {
            "seed": seed, "theta": 1e9, "arm_id": "union_niid",
            "timing": {"ignition_day": ignition},
            "t3": _block(31),
            "onboard_table": _block(34),
            "capture": {
                "infections_funnel": infections,
                "confirmed_funnel": conf,
                "infections_reachable": reach,
                "confirmed_reachable": conf,
                "conditioned_capture": conf / reach if reach else None,
            },
        },
    }


def _reduce(cells: list[dict], *, expected: int = 24, task: str = "DP-UNION-02"):
    readout = _load_readout()
    by_seed = {cell["dp_union"]["seed"]: cell for cell in cells}
    return readout._theta_row(
        1e9, by_seed, _CONTRACT, expected, readout.scoring_profile(task),
    )


def test_shim_scores_through_the_shared_reducer():
    shim = (
        _REPO / "campaigns/covid/dp_union_02/readout.py"
    ).read_text(encoding="utf-8")
    assert "dp_union_01" in shim
    assert "readout.py" in shim
    readout = _load_readout()
    profile = readout.scoring_profile(_DESIGN["task_id"])
    assert profile["dead_rule"] == "no_aboard_window_acquisitions"
    assert profile["representativeness"] == "pending_owner_approval"


def test_union01_profile_still_treats_zero_p31_as_dead():
    """The shared default stays the historical P31 rule."""
    cells = [_cell(seed, p31=0, wave_pos=0, founders=12) for seed in range(24)]
    row = _reduce(cells, task="DP-UNION-01")
    assert row["dead"] is True
    assert "dead_rule" not in row
    assert "representativeness" not in row
    assert row["median_not_representative"] is True


def test_zero_positives_and_zero_acquisitions_are_different_states():
    """Complete rows: acquisitions decide dead; P31 == 0 does not."""
    assert _CONTRACT["dead_seeds"] == 20
    dark = _reduce([
        _cell(seed, p31=0, wave_pos=0, founders=12) for seed in range(24)
    ])
    quiet = _reduce([
        _cell(seed, p31=634, founders=0) for seed in range(24)
    ])
    assert dark["full_row_verdict"] is True
    assert dark["p31_zero_seeds"] == 24
    assert dark["zero_aboard_window_acquisition_seeds"] == 0
    assert dark["p31_zero_seeds"] >= _CONTRACT["dead_seeds"]
    assert dark["dead"] is False
    assert quiet["full_row_verdict"] is True
    assert quiet["p31_zero_seeds"] == 0
    assert quiet["zero_aboard_window_acquisition_seeds"] == 24
    assert quiet["p31_zero_seeds"] < _CONTRACT["dead_seeds"]
    assert quiet["dead"] is True


def test_dead_boundary_is_twenty_of_twenty_four_acquisitions():
    def mixed(zeros: int) -> dict:
        return _reduce([
            _cell(seed, p31=100, founders=0 if seed < zeros else 12)
            for seed in range(24)
        ])

    twenty = mixed(20)
    nineteen = mixed(19)
    assert twenty["p31_zero_seeds"] == 0
    assert nineteen["p31_zero_seeds"] == 0
    assert twenty["zero_aboard_window_acquisition_seeds"] == 20
    assert nineteen["zero_aboard_window_acquisition_seeds"] == 19
    assert twenty["dead"] is True
    assert nineteen["dead"] is False


def test_pilot_does_not_receive_a_full_row_verdict():
    readout = _load_readout()
    cells = [
        _cell(seed, p31=0, wave_pos=0, founders=0) for seed in range(5)
    ]
    row = _reduce(cells, expected=24)
    assert row["provisional"] is True
    assert row["n"] == 5
    assert row["p31_zero_seeds"] == 5
    assert row["zero_aboard_window_acquisition_seeds"] == 5
    assert row["dead"] is None
    assert row["consistent"] is None
    assert row["full_row_verdict"] is False
    assert row["row_may_be_scored"] is False
    pilot = readout._pilot(
        [row],
        {"pilot": {"thetas": [1e9], "seeds": [0, 1, 2, 3, 4]}},
        _CONTRACT,
    )
    assert len(pilot) == 1
    assert pilot[0]["dead"] is None
    assert pilot[0]["consistent"] is None
    assert pilot[0]["full_row_verdict"] is False
    assert "cannot be measured" in pilot[0]["dead_provenance"]
    assert pilot[0]["median_p31"] == 0


def _founder_specimen(seed: int) -> tuple[int, int]:
    """Eight founders: day 31 has 6/8 in band; day 34 has 5/8 in band."""
    if seed < 3:
        return 3063, 831
    if seed < 5:
        return 1531, 831
    return 1600, 100


def _specimen_row(day31_out_extra: int = 0) -> dict:
    cells = []
    for seed in range(24):
        if seed < 8:
            specimens_31, wave = _founder_specimen(seed)
            if seed < day31_out_extra:
                specimens_31, wave = 1531, 831
            cells.append(_cell(
                seed, founders=12, infections=850,
                specimens_31=specimens_31, wave_specimens=wave,
            ))
        else:
            cells.append(_cell(
                seed, founders=2, infections=3,
                specimens_31=1, wave_specimens=100,
            ))
    return _reduce(cells)


def test_specimen_side_rules_report_each_day_and_stay_out_of_selection():
    """6/8 day-31 cells pass the exact 75% line; 5/8 day-34 cells fail it."""
    assert _CONTRACT["side_fraction"] == pytest.approx(0.75)
    assert _CONTRACT["t3"]["cumulative_tests"] == 3063
    assert _CONTRACT["onboard_table"]["tests"] == 3894
    row = _specimen_row()
    rules = row["reported_only"]["specimen_count_side_rules"]
    day31, day34 = rules["day_31"], rules["day_34"]
    assert rules["enters_selection"] is False
    assert rules["enters_consistent"] is False
    assert rules["population"] == "founder"
    assert day31["eligible_denominator"] == 8
    assert day31["in_band_count"] == 6
    assert day31["seeds_needed"] == 6
    assert day31["result"] == "pass"
    assert day31["band"] == pytest.approx([1531.5, 4594.5])
    assert day34["eligible_denominator"] == 8
    assert day34["in_band_count"] == 5
    assert day34["seeds_needed"] == 6
    assert day34["result"] == "fail"
    assert day34["band"] == pytest.approx([1947, 5841])
    assert row["class_n"]["founder"] == 8
    assert row["failing_legs"] == []
    assert row["consistent"] is True
    assert "specimen_count_side_rules" not in row["passing_legs"]
    assert "specimen_count_side_rules" not in row["failing_legs"]

    crossed = _specimen_row(day31_out_extra=1)
    crossed_day31 = (
        crossed["reported_only"]["specimen_count_side_rules"]["day_31"]
    )
    assert crossed_day31["eligible_denominator"] == 8
    assert crossed_day31["in_band_count"] == 5
    assert crossed_day31["result"] == "fail"
    assert crossed["consistent"] is True
    assert crossed["consistent"] == row["consistent"]


@pytest.mark.parametrize(
    "counts, target, fraction, in_band, needed, result",
    [
        ([3063] * 18 + [1] * 6, 3063, 0.75, 18, 18, "pass"),
        ([3063] * 17 + [1] * 7, 3063, 0.75, 17, 18, "fail"),
        ([3063] * 3 + [1], 3063, 0.75, 3, 3, "pass"),
        ([3063] * 2 + [1] * 2, 3063, 0.75, 2, 3, "fail"),
        ([3063] * 4 + [1], 3063, 0.75, 4, 4, "pass"),
        ([3063] * 3 + [1] * 2, 3063, 0.75, 3, 4, "fail"),
        ([1532, 4594], 3063, 0.75, 2, 2, "pass"),
        ([1531, 4595], 3063, 0.75, 0, 2, "fail"),
        ([1947, 5841], 3894, 0.75, 2, 2, "pass"),
        ([1946, 5842], 3894, 0.75, 0, 2, "fail"),
        ([3063, None], 3063, 0.75, 1, 2, "fail"),
        ([], 3063, 0.75, 0, 0, "fail"),
    ],
)
def test_specimen_count_band_and_seventy_five_percent_boundary(
    counts, target, fraction, in_band, needed, result,
):
    report = _load_readout()._specimen_count_rule(counts, target, fraction)
    assert report["eligible_denominator"] == len(counts)
    assert report["in_band_count"] == in_band
    assert report["seeds_needed"] == needed
    assert report["result"] == result


def test_representativeness_interpretations_disagree_and_stay_unadopted():
    """20 seeds at 800 infections and 4 at 10000.

    Mean is 56000/24. The mean-scaled band is [28000/24, 112000/24]. Every
    seed falls outside it, while every day-31 positive count (634) is inside
    the proxy band [317, 1268]. The two consistency effects disagree, so
    production consistent is withheld.
    """
    cells = []
    for seed in range(24):
        infections = 800 if seed < 20 else 10000
        cells.append(_cell(seed, infections=infections, founders=12, p31=634))
    assert (20 * 800 + 4 * 10000) == 56000
    mean = 56000 / 24
    assert 800 < 0.5 * mean
    assert 10000 > 2.0 * mean
    row = _reduce(cells)
    rep = row["representativeness"]
    proxy = rep["positive_count_proxy"]
    infection = rep["infection_based_wording"]
    assert row["failing_legs"] == []
    assert row["legs"]["attack"]["pass"] is True
    assert row["legs"]["attack"]["median"] == pytest.approx(800)
    assert row["dead"] is False
    assert row["audit_deviations"] == {}
    assert proxy["population"] == "all_seeds_in_row"
    assert proxy["eligible_denominator"] == 24
    assert proxy["in_band_count"] == 24
    assert proxy["band"] == pytest.approx([317, 1268])
    assert proxy["not_representative"] is False
    assert proxy["would_force_consistent_false"] is False
    assert proxy["status"] == "not_adopted"
    assert infection["population"] == "founder"
    assert infection["eligible_denominator"] == 24
    assert infection["in_band_count"] == 0
    assert infection["per_seed_mean"] == pytest.approx(mean)
    assert infection["median_attack"] == pytest.approx(800)
    assert infection["band"] == pytest.approx([0.5 * mean, 2.0 * mean])
    assert infection["median_outside_mean_scaled_band"] is True
    assert infection["fewer_than_min_seeds_inside_band"] is True
    assert infection["not_representative"] is True
    assert infection["formula_exact"] is False
    assert infection["status"] == "not_adopted"
    assert rep["interpretations_disagree"] is True
    assert rep["adopted_interpretation"] is None
    assert rep["production_choice"] == "pending_owner_approval"
    assert rep["affects_production_consistent"] is False
    assert rep["consistency_under_positive_count_proxy"] is True
    assert rep["consistency_under_infection_wording"] is False
    assert rep["consistency_effects_disagree"] is True
    assert row["consistent"] is None
    assert row["median_not_representative"] is None
    assert row["row_may_be_scored"] is False


def test_attack_selector_uses_the_h5_band_and_names_the_removal_site():
    readout = _load_readout()
    targets = json.loads(
        (_REPO / "data/observation/covid_fit_targets.json").read_text(
            encoding="utf-8",
        ),
    )
    h5 = next(
        anchor for anchor in targets["anchors"]
        if anchor["anchor_id"] == "covid.H5"
    )
    assert h5["split_role"] == "held_out"
    assert h5["values"]["admissible_band"] == [712, 960]
    assert _CONTRACT["attack_infections_band"] == [712, 960]
    flag = readout.attack_selector_h5_dependency(_CONTRACT)
    assert flag["same_band_as_h5"] is True
    assert flag["h5_admissible_band"] == [712, 960]
    assert flag["attack_infections_band"] == [712, 960]
    assert flag["independent_validation"] is False
    assert flag["substitute_band"] is None
    assert flag["h5_remains_post_hoc"] is True
    assert "_class_legs" in flag["removal_site"]
    assert flag["historical_observation_mapping"]["status"] == (
        "unchanged_pending_devin_crosswalk"
    )
    assert flag["historical_observation_mapping"]["path"] == (
        "data/observation/covid_fit_targets.json"
    )
    row = _reduce([_cell(seed) for seed in range(24)])
    assert row["h5_attack_dependency"]["removal_site"] == flag["removal_site"]
    assert row["legs"]["attack"]["band"] == [712, 960]
    assert row["decisions_before_scoring"] == list(
        readout.DECISIONS_BEFORE_ANY_ROW_IS_SCORED
    )
    assert row["row_may_be_scored"] is False
    assert row["consistent"] is True
    joint = readout._joint([row])
    assert joint["consistent_thetas"] == []
    assert joint["leg_pass_thetas"]["attack"] == []
    assert joint["split_verdict"] is False
