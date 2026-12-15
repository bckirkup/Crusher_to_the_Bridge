"""Pure-helper coverage for the DP union presence cohort readout."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from tools.dp_union_presence_cohort import (  # noqa: E402
    _child_command,
    _declared_seeds,
    _summarize_rows,
    _summary,
    _validate_kagoshima_coverage,
    _validate_requested_epochs,
)


def test_declared_seeds_prefer_explicit_seed_values(tmp_path) -> None:
    design = tmp_path / "design.json"
    design.write_text(json.dumps({
        "seed_base": 20200205,
        "seeds": 2,
        "seed_values": [20200208, 20200213],
    }))
    assert _declared_seeds(design) == [20200208, 20200213]

    design.write_text(json.dumps({"seed_base": 1, "seeds": 1025}), encoding="utf-8")
    try:
        _declared_seeds(design)
    except SystemExit as exc:
        assert "expected at most" in str(exc)
    else:
        raise AssertionError("unbounded generated seed count was accepted")


def test_child_command_marks_short_trace_as_unverified() -> None:
    resolved_design = Path(REPO_ROOT) / "picard_framework/runs/covid_dp_union_02_design.json"
    args = SimpleNamespace(
        design="../picard_framework/runs/covid_dp_union_02_design.json",
        design_path=resolved_design,
        arm="union_niid",
        theta=100000000.0,
        num_epochs=64,
    )
    out = Path("/tmp/x.csv")
    command = _child_command(args, 20200208, out)
    assert "--no-activation-check" in command
    assert command[command.index("--design") + 1] == str(resolved_design)
    assert command[command.index("--theta") + 1] == "100000000.0"
    assert command[command.index("--seed") + 1] == "20200208"
    assert command[command.index("--out") + 1] == str(out)


def test_short_census_is_rejected_before_absence_can_be_misread() -> None:
    try:
        _validate_requested_epochs(48)
    except SystemExit as exc:
        assert "cannot distinguish" in str(exc)
    else:
        raise AssertionError("48-epoch Kagoshima census was accepted")

    partial = [{
        "itinerary_port": "Kagoshima",
        "hour_of_day": "14",
    }]
    try:
        _validate_kagoshima_coverage(partial)
    except RuntimeError as exc:
        assert "absence is unobserved" in str(exc)
    else:
        raise AssertionError("partial Kagoshima coverage was accepted")

    complete = [dict(partial[0], hour_of_day="15")]
    _validate_kagoshima_coverage(complete)


def test_summarize_rows_marks_only_kagoshima_ashore_as_realized() -> None:
    rows = [
        {
            "epoch": "57",
            "interval_start": "2020-01-22 09:00",
            "itinerary_port": "Kagoshima",
            "index_presence": "aboard",
        },
        {
            "epoch": "58",
            "interval_start": "2020-01-22 10:00",
            "itinerary_port": "Kagoshima",
            "index_presence": "temporarily_ashore",
        },
        {
            "epoch": "59",
            "interval_start": "2020-01-22 11:00",
            "itinerary_port": "Kagoshima",
            "index_presence": "aboard",
        },
    ]
    summary = {
        "seeded_agent_id": 1826,
        "seeded_agent_role": "passenger",
        "seeded_agent_class": "passenger_general",
        "seeded_agent_gender": "male",
        "seeded_agent_age_band": "75+",
        "epochs": 3,
        "presence_state_spans": {
            "temporarily_ashore": ["58"],
            "aboard": ["57", "59"],
            "permanently_departed": [],
        },
    }
    row = _summarize_rows(20200208, summary, rows)
    assert row["kagoshima_ashore_span_realized"] is True
    assert row["ashore_epoch_count"] == 1
    assert row["first_ashore_epoch"] == "58"
    assert row["first_permanently_departed_epoch"] == ""

    other_port_rows = [dict(item, itinerary_port="Okinawa") for item in rows]
    other_port = _summarize_rows(20200208, summary, other_port_rows)
    assert other_port["kagoshima_ashore_span_realized"] is False


def test_summary_partitions_realized_and_absent_seeds() -> None:
    args = SimpleNamespace(
        design="design.json",
        arm="union_niid",
        theta=100000000.0,
        num_epochs=64,
    )
    rows = [
        {
            "seed": 1,
            "kagoshima_ashore_span_realized": True,
            "seeded_agent_age_band": "75+",
            "temporarily_ashore_spans": "58-60",
        },
        {
            "seed": 2,
            "kagoshima_ashore_span_realized": False,
            "seeded_agent_age_band": "65-74",
            "temporarily_ashore_spans": "",
        },
    ]
    summary = _summary(args, [1, 2], rows)
    assert summary["activation_boundary"].startswith("not covered")
    assert summary["kagoshima_ashore_span_realized_count"] == 1
    assert summary["kagoshima_ashore_span_absent_seeds"] == [2]
    assert summary["seeded_agent_age_band_index"] == {"75+": [1], "65-74": [2]}
    assert summary["realized_temporarily_ashore_span_index"] == {"58-60": [1]}
