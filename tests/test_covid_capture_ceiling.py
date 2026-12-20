"""Coverage for tools/covid_capture_ceiling.py algebra."""

import pytest

from tools.covid_capture_ceiling import (
    load_inputs,
    serial_roster_ceiling,
    single_swab_ceiling,
    summarize,
)
from tools.covid_capture_ceiling import (
    main as capture_main,
)


def test_declared_curve_peak_and_calendar() -> None:
    curve, test_days = load_inputs()
    assert max(curve) == pytest.approx(0.8)
    assert curve.index(max(curve)) == 8
    assert test_days["passenger"][:3] == [16, 17, 18]
    assert 34 not in test_days["passenger"]
    assert test_days["crew"][-1] == 34


def test_single_swab_best_uses_calendar_not_ideal_peak() -> None:
    curve, test_days = load_inputs()
    day8 = single_swab_ceiling(curve, 8, test_days["passenger"])
    assert day8["sensitivity"] == pytest.approx(0.8)
    assert day8["dpi"] == 8
    day0 = single_swab_ceiling(curve, 0, test_days["passenger"])
    assert day0["sensitivity"] == pytest.approx(curve[16])
    assert day0["test_day"] == 16


def test_serial_roster_can_exceed_single_swab_peak() -> None:
    curve, test_days = load_inputs()
    serial = serial_roster_ceiling(curve, 16, test_days["passenger"])
    assert serial["capture_probability"] > 0.8
    assert serial["n_swabs"] == len(test_days["passenger"])


def test_main_rejects_output_outside_repository_root(tmp_path, monkeypatch) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    monkeypatch.setattr(
        "tools.covid_capture_ceiling._REPO_ROOT", repo_root,
    )
    with pytest.raises(ValueError, match="escapes repository root"):
        capture_main(["--out", str(tmp_path / "outside.json")])


def test_summary_separates_single_and_serial_implications() -> None:
    curve, test_days = load_inputs()
    payload = summarize(curve, test_days)
    passenger = payload["by_role"]["passenger"]
    assert payload["curve_max_sensitivity"] == pytest.approx(0.8)
    assert passenger["mean_ideal_single_swab_days_16_29"] < 0.8
    assert passenger["mean_ideal_serial_days_16_29"] > 0.8
    assert passenger["latest_infection_day_reaching_dpi5"] == 26
    assert payload["by_role"]["crew"]["latest_infection_day_reaching_dpi5"] == 29
    assert "single-swab" in payload["contract_implication"]
