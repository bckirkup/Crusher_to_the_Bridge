"""Path containment for the common-source eligibility trace CLI."""

from __future__ import annotations

import json
import os

import pytest

from tools.diag import noro_common_source_eligibility_trace as trace


def test_example_key_prefers_eligibility_over_the_partial_gates() -> None:
    assert trace._eligibility_example_key(
        eligible=True, structural=False, shedding=False,
    ) == "eligible"
    assert trace._eligibility_example_key(
        eligible=False, structural=True, shedding=False,
    ) == "structural_not_shedding"
    assert trace._eligibility_example_key(
        eligible=False, structural=False, shedding=True,
    ) == "shedding_not_structural"
    assert trace._eligibility_example_key(
        eligible=False, structural=True, shedding=True,
    ) == "other"


def test_cli_paths_stay_inside_the_chosen_root(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(trace, "REPO_ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    safe = trace._confined_cli_path("nested/trace.json")
    assert safe == os.path.realpath(tmp_path / "nested" / "trace.json")

    payload = {"tier": "probe", "index": 0, "ok": True}
    trace._write_trace("nested/trace.json", payload)
    loaded = trace._read_manifest("nested/trace.json")
    assert loaded == payload
    on_disk = json.loads((tmp_path / "nested" / "trace.json").read_text(encoding="utf-8"))
    assert on_disk == payload


def test_cli_paths_refuse_to_leave_the_chosen_root(tmp_path, monkeypatch) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(trace, "REPO_ROOT", root)
    monkeypatch.chdir(root)
    outside = tmp_path / "escape.json"
    with pytest.raises(ValueError):
        trace._confined_cli_path(str(outside))
    with pytest.raises(ValueError):
        trace._confined_cli_path("../escape.json")
    with pytest.raises(ValueError):
        trace._write_trace(str(outside), {"ok": False})
    assert not outside.exists()
