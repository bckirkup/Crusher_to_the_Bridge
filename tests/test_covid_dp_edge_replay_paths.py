"""Path containment for the DP generation-edge replay CLI (S8707)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

from tools.diag import covid_dp_edge_replay as replay

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_prepare_out_dir_rejects_escape_outside_repo(tmp_path: Path) -> None:
    outside = tmp_path / "escape"
    with pytest.raises(ValueError, match="escapes allowed base"):
        replay._prepare_out_dir(str(outside))


def test_prepare_out_dir_rejects_parent_traversal() -> None:
    with pytest.raises(ValueError, match="escapes allowed base"):
        replay._prepare_out_dir(str(REPO_ROOT / ".." / "escape"))


def test_cli_refuses_out_dir_outside_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sys, "argv",
        ["covid_dp_edge_replay", "--out-dir", str(tmp_path / "escape")],
    )
    with pytest.raises(ValueError, match="escapes allowed base"):
        replay.main()


def test_write_helpers_round_trip_under_repo() -> None:
    out_dir = Path(
        replay._prepare_out_dir("results/test_covid_dp_edge_replay_paths"),
    )
    summary_path = out_dir / "summary_s1_t1.json"
    edges_path = out_dir / "edges_s1_t1.csv"
    payload = {"seed": 1, "theta": 1.0, "pre_day5_tx": 0}
    edges = [{"epoch": 0, "infector_id": -1, "infectee_id": 7}]
    try:
        replay._write_json(str(summary_path), payload)
        replay._write_edges_csv(str(edges_path), edges)
        loaded = json.loads(summary_path.read_text(encoding="utf-8"))
        assert loaded["seed"] == 1
        assert loaded["pre_day5_tx"] == 0
        with edges_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert rows[0]["infectee_id"] == "7"
        assert rows[0]["epoch"] == "0"
    finally:
        summary_path.unlink(missing_ok=True)
        edges_path.unlink(missing_ok=True)
        out_dir.rmdir()


def test_write_json_rejects_path_outside_repo(tmp_path: Path) -> None:
    target = tmp_path / "summary.json"
    with pytest.raises(ValueError, match="outside allowed roots"):
        replay._write_json(str(target), {"seed": 1})
    assert not target.exists()


def test_load_zone_types_reads_diamond_princess_layout() -> None:
    zone_types = replay.load_zone_types()
    assert zone_types
    assert all(isinstance(zone_id, str) for zone_id in zone_types)
    assert all(isinstance(ztype, str) for ztype in zone_types.values())
