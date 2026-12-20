"""DP-UNION-03 frozen selection-rule contracts over synthetic cells."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DESIGN_PATH = REPO / "picard_framework/runs/covid_dp_union_03_design.json"
DESIGN = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
CONTRACT = DESIGN["joint_contract"]


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


SHARED = _load_module(
    REPO / "campaigns/covid/dp_union_01/readout.py", "dp_union03_shared",
)
READOUT = _load_module(
    REPO / "campaigns/covid/dp_union_03/readout.py", "dp_union03_readout",
)
FIXTURES = _load_module(
    REPO / "tests/test_covid_dp_union_02_scoring.py", "dp_union02_fixtures",
)


def _reduce(cells: list[dict], contract: dict | None = None) -> dict:
    by_seed = {cell["dp_union"]["seed"]: cell for cell in cells}
    return SHARED._theta_row(
        1e9, by_seed, contract or CONTRACT, 24,
        SHARED.scoring_profile("DP-UNION-03"),
    )


def test_contract_declares_report_only_proxy_and_has_no_heldout_band():
    serialized = json.dumps(CONTRACT)
    assert "attack_infections_band" not in serialized
    assert "covid.H5" not in serialized
    assert CONTRACT["scored_legs"] == [
        "timing_ignition", "timing_before_share", "during", "capture",
        "t3", "onboard_table",
    ]
    rule = CONTRACT["representativeness_rule"]
    assert rule["production_choice"] == "positive_count_proxy_report_only"
    assert rule["effect"].startswith("reported only")
    assert CONTRACT["tie_breaker"]["firewall"].startswith("only training")


def test_union03_scoring_never_reads_the_heldout_target_file(monkeypatch):
    assert not hasattr(SHARED, "_held_out_h5_band")
    orig_read_text = Path.read_text

    def guarded_read_text(self: Path, *args, **kwargs):
        if self.name == "covid_fit_targets.json":
            raise AssertionError("training reducer read covid_fit_targets.json")
        return orig_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    cells = [
        FIXTURES._cell(seed, p31=634, wave_pos=57, founders=12)
        for seed in range(24)
    ]
    row = _reduce(cells)
    assert row["consistent"] is True
    assert "h5_attack_dependency" not in row


def test_report_only_proxy_never_changes_training_consistency():
    cells = []
    for seed in range(24):
        # 17 below plus 7 above is compatible under the strict 75% side rule
        # while no cell sits in the report-only P31 representativeness band.
        p31 = 200 if seed < 17 else 1500
        cells.append(FIXTURES._cell(
            seed, p31=p31, wave_pos=0, founders=12,
        ))
    row = _reduce(cells)
    rep = row["representativeness"]
    assert rep["production_choice"] == "positive_count_proxy_report_only"
    assert rep["positive_count_proxy"]["status"] == "adopted_report_only"
    assert rep["positive_count_proxy"]["not_representative"] is True
    assert rep["infection_based_wording"]["status"] == "not_adopted"
    assert rep["side_by_side_distributions"]["rule_adopted"] is True
    assert row["consistent"] is True
    assert row["row_may_be_scored"] is True
    assert row["median_not_representative"] is None


def test_scored_attack_dispersion_is_available_only_when_contract_declares_it():
    contract = copy.deepcopy(CONTRACT)
    contract["representativeness_rule"]["production_choice"] = (
        "scored_attack_dispersion"
    )
    cells = []
    for seed in range(24):
        infections = 800 if seed < 20 else 10000
        cells.append(FIXTURES._cell(
            seed, infections=infections, founders=12, p31=634,
        ))
    row = _reduce(cells, contract)
    infection = row["representativeness"]["infection_based_wording"]
    assert infection["status"] == "adopted_scored"
    assert infection["formula_exact"] is True
    assert infection["scored"] is True
    assert infection["not_representative"] is True
    assert row["consistent"] is False
    assert row["row_may_be_scored"] is True


def test_theta_selection_is_lexicographic_and_unique():
    rows = [
        {"theta": 1e6, "n": 24, "consistent": True,
         "legs": {"timing_before_share": {"median": 0.2}},
         "reported_only": {"historical_positive_count_diagnostics": {
             "by_population": {"founder": {"t3_campaign_only": {"median": 500}}},
         }}},
        {"theta": 1e7, "n": 24, "consistent": True,
         "legs": {"timing_before_share": {"median": 0.173}},
         "reported_only": {"historical_positive_count_diagnostics": {
             "by_population": {"founder": {"t3_campaign_only": {"median": 900}}},
         }}},
        {"theta": 3.16e6, "n": 24, "consistent": True,
         "legs": {"timing_before_share": {"median": 0.173}},
         "reported_only": {"historical_positive_count_diagnostics": {
             "by_population": {"founder": {"t3_campaign_only": {"median": 634}}},
         }}},
    ]
    selection = READOUT.theta_selection(rows, 24, CONTRACT)
    assert selection["status"] == "LOCKED"
    assert selection["theta_star"] == pytest.approx(3.16e6)
    assert [row["rank"] for row in selection["ranked_candidates"]] == [1, 2, 3]
    assert selection["ranked_candidates"][1]["theta"] == pytest.approx(1e7)
    assert selection["uses_only_training_observables"] is True


def test_theta_selection_declares_no_admissible_without_a_consistent_row():
    rows = [{"theta": 1e6, "n": 24, "consistent": False}]
    selection = READOUT.theta_selection(rows, 24, CONTRACT)
    assert selection["status"] == "NO-ADMISSIBLE"
    assert selection["theta_star"] is None
    assert selection["candidate_count"] == 0


def test_theta_selection_never_locks_while_required_rows_are_incomplete():
    def consistent_row(theta: float, n: int) -> dict:
        return {
            "theta": theta, "n": n, "consistent": True,
            "legs": {"timing_before_share": {"median": 0.173}},
            "reported_only": {"historical_positive_count_diagnostics": {
                "by_population": {"founder": {"t3_campaign_only": {"median": 634}}},
            }},
        }

    rows = [consistent_row(1e6, 24), consistent_row(3.16e6, 23)]
    selection = READOUT.theta_selection(
        rows, 24, CONTRACT, required_thetas=[1e6, 3.16e6, 1e7],
    )
    assert selection["status"] == "INCOMPLETE"
    assert selection["theta_star"] is None
    assert selection["candidate_count"] == 1
    assert selection["missing_required_thetas"] == pytest.approx([1e7])
    assert selection["incomplete_required_thetas"] == {"3160000.0": 23}


def test_theta_selection_tolerates_an_empty_founder_diagnostic():
    rows = [{
        "theta": 1e6, "n": 24, "consistent": False,
        "reported_only": {"historical_positive_count_diagnostics": {
            "by_population": {"founder": {"t3_campaign_only": None}},
        }},
    }]
    selection = READOUT.theta_selection(rows, 24, CONTRACT)
    assert selection["status"] == "NO-ADMISSIBLE"


def test_pilot_bracket_applies_the_frozen_decade_rule():
    lattice = DESIGN["thetas"]
    pilot = [
        {"theta": theta, "median_p31": median, "n": 5}
        for theta, median in zip(
            [1e5, 1e6, 1e7, 1e8, 1e9, 1e10],
            [100.0, 200.0, 700.0, 900.0, 1200.0, 1500.0],
        )
    ]
    bracket = READOUT.pilot_bracket(pilot, lattice)
    assert bracket["status"] == "READY_FOR_CANARY"
    assert bracket["theta_lo"] == pytest.approx(1e6)
    assert bracket["theta_hi"] == pytest.approx(1e7)
    assert bracket["scored_thetas"] == pytest.approx([1e6, 3.16e6, 1e7, 3.16e7])
    assert bracket["canary_theta"] == pytest.approx(3.16e6)


def test_pilot_bracket_stops_at_edges():
    lattice = DESIGN["thetas"]
    thetas = [1e5, 1e6, 1e7, 1e8, 1e9, 1e10]
    low = READOUT.pilot_bracket([
        {"theta": theta, "median_p31": 100.0, "n": 5} for theta in thetas
    ], lattice)
    high = READOUT.pilot_bracket([
        {"theta": theta, "median_p31": 700.0, "n": 5} for theta in thetas
    ], lattice)
    assert low["status"] == "STOP_NO_PILOT_DECADE_REACHES_T3"
    assert high["status"] == "STOP_LOWEST_PILOT_DECADE_ALREADY_REACHES_T3"


def _artifact_cell(
    theta: float, seed: int, p31: int, before: int, onsets: int = 200,
) -> dict:
    cell = FIXTURES._cell(
        seed, p31=p31, before=before, onsets=onsets, founders=12,
    )
    cell["design_id"] = DESIGN["design_id"]
    cell["dp_union"]["theta"] = theta
    cell["dose_response"]["susceptibility_scale"] = (
        theta * (SHARED._ALPHA + SHARED._BETA) / SHARED._ALPHA
    )
    return cell


def test_main_rederives_the_frozen_grid_and_excludes_extra_lattice_rows(tmp_path):
    pilot_medians = {
        1e5: 100, 1e6: 200, 1e7: 700, 1e8: 900,
        1e9: 1200, 1e10: 1500,
    }
    scored_thetas = [1e6, 3.16e6, 1e7, 3.16e7]
    seeds = [int(seed) for seed in DESIGN["seed_values"]]

    def write(
        theta: float, seed: int, p31: int, before: int = 35,
        onsets: int = 200,
    ) -> None:
        directory = tmp_path / f"theta_{theta:g}"
        directory.mkdir(exist_ok=True)
        payload = _artifact_cell(theta, seed, p31, before, onsets)
        (directory / f"cell_{seed}.json").write_text(json.dumps(payload))

    for theta, median in pilot_medians.items():
        row_seeds = seeds if theta in {1e6, 1e7} else seeds[:5]
        for seed in row_seeds:
            write(theta, seed, median)
    for seed in seeds:
        write(3.16e6, seed, 634)
        write(3.16e7, seed, 900)
    # This complete 1e8 row has a better full-row T1/T3 tie-breaker than every
    # scored-grid row, while its first five seeds still give the pilot median
    # 900 required by the bracket. It is theta_hi + one decade rather than part
    # of the frozen pilot-derived grid; including it would be post-hoc lattice
    # shopping.
    for index, seed in enumerate(seeds):
        if index < 5:
            write(1e8, seed, 900)
        else:
            write(1e8, seed, 634, before=34, onsets=197)

    out = tmp_path / "readout.json"
    assert READOUT.main([
        "--cells-dir", str(tmp_path), "--design", str(DESIGN_PATH),
        "--out", str(out),
    ]) == 0
    readout = json.loads(out.read_text())
    assert readout["pilot_bracket"]["status"] == "READY_FOR_CANARY"
    assert readout["pilot_bracket"]["scored_thetas"] == pytest.approx(scored_thetas)
    assert readout["theta_selection"]["status"] == "LOCKED"
    assert readout["theta_selection"]["theta_star"] == pytest.approx(3.16e6)
    assert 1e8 not in [
        row["theta"] for row in readout["theta_selection"]["ranked_candidates"]
    ]


def test_training_diagnostic_summary_pools_and_medians_without_scoring():
    cells = []
    for seed, positive, symptomatic in ((1, 4, 1), (2, 6, 4)):
        cells.append({
            "dp_union": {
                "seed": seed,
                "training_diagnostics": {
                    "covid_t1": {"recorded_onsets": 200, "before_share": 0.2},
                    "covid_t2": {
                        "passenger_decrease": True,
                        "crew_persist": True,
                        "passenger_onsets_before": 10,
                        "passenger_onsets_after": 5,
                        "crew_onsets_before": 2,
                        "crew_onsets_after": 2,
                    },
                    "covid_t4": {
                        "positive_specimens": positive,
                        "ever_symptomatic_by_specimen": {
                            "symptomatic": symptomatic,
                            "asymptomatic_share": 1 - symptomatic / positive,
                        },
                        "currently_symptomatic_at_specimen": {
                            "symptomatic": symptomatic,
                            "asymptomatic_share": 1 - symptomatic / positive,
                        },
                    },
                    "retest_churn": {
                        "pre_wave": {"specimens": 10, "retests": 2, "retest_share": 0.2},
                        "days_23_31": {"specimens": 5, "retests": 1, "retest_share": 0.2},
                    },
                    "non_soc_share": {
                        "pre_wave": {"specimens": 10, "non_soc": 3, "non_soc_share": 0.3},
                    },
                    "pre_day5_burn": {
                        "acquisitions": 2,
                        "voyage_acquisitions": 10,
                        "share_of_voyage_acquisitions": 0.2,
                    },
                    "adv014_cabin_occupancy": {
                        "withdrawal_telemetry": {"epochs_redirected_to_cabin": 3},
                        "buckets": {
                            "passenger_quarantine_symptomatic_day": {
                                "host_epochs": 10,
                                "cabin_host_epochs": 5,
                                "cabin_share": 0.5,
                            },
                        },
                    },
                },
            },
        })
    summary = READOUT.summarize_training_diagnostics(cells)
    assert summary["covid_t4"]["positive_specimens_sum"] == 10
    assert summary["covid_t4"]["ever_symptomatic_by_specimen"][
        "pooled_asymptomatic_share"
    ] == pytest.approx(0.5)
    assert summary["retest_churn"]["pre_wave"]["pooled_share"] == pytest.approx(0.2)
    assert summary["non_soc_share"]["pre_wave"]["pooled_share"] == pytest.approx(0.3)
    assert summary["pre_day5_burn"]["pooled_share_of_voyage_acquisitions"] == pytest.approx(0.2)
    bucket = summary["adv014_cabin_occupancy"]["buckets"][
        "passenger_quarantine_symptomatic_day"
    ]
    assert bucket["host_epochs_sum"] == 20
    assert bucket["pooled_cabin_share"] == pytest.approx(0.5)


def test_input_cohort_audit_rejects_extra_seed_and_off_lattice_theta(tmp_path):
    good_seed = int(DESIGN["seed_values"][0])
    bad_seed_payload = _artifact_cell(1e7, 19990101, 634, 35)
    bad_theta_payload = _artifact_cell(2e7, good_seed, 634, 35)
    (tmp_path / "cell_19990101.json").write_text(json.dumps(bad_seed_payload))
    (tmp_path / "cell_bad_theta.json").write_text(json.dumps(bad_theta_payload))
    failed = tmp_path / "union_t1e7_canary" / "failed" / "attempt-1"
    failed.mkdir(parents=True)
    (failed / "cell_19990102.json").write_text(json.dumps(bad_seed_payload))
    errors = READOUT.audit_input_cohort(tmp_path, DESIGN)
    assert any("outside frozen cohort" in error for error in errors)
    assert any("outside declared lattice" in error for error in errors)
    assert not any("19990102" in error for error in errors)
    with pytest.raises(SystemExit, match="input cohort invalid"):
        READOUT.main([
            "--cells-dir", str(tmp_path), "--design", str(DESIGN_PATH),
        ])


def test_pilot_bracket_fails_closed_on_incomplete_frozen_pilot():
    lattice = DESIGN["thetas"]
    thetas = [1e5, 1e6, 1e7, 1e8, 1e9, 1e10]
    rows = [
        {"theta": theta, "median_p31": 700.0, "n": 5} for theta in thetas
    ]
    rows[2]["n"] = 4
    bracket = READOUT.pilot_bracket(
        rows, lattice, expected_thetas=thetas, expected_n=5,
    )
    assert bracket["status"] == "STOP_PILOT_INCOMPLETE"
    assert bracket["incomplete_pilot_thetas"] == {"10000000.0": 4}


def test_positive_count_side_rules_are_scored_training_legs():
    cells = [
        FIXTURES._cell(seed, p31=150, wave_pos=1, founders=12)
        for seed in range(24)
    ]
    row = _reduce(cells)
    assert row["legs"]["t3"]["side"] == "below"
    assert row["legs"]["onboard_table"]["side"] == "below"
    assert row["legs"]["t3"]["pass"] is False
    assert row["legs"]["onboard_table"]["pass"] is False
    assert "t3" in row["failing_legs"]
    assert "onboard_table" in row["failing_legs"]
    assert row["consistent"] is False
