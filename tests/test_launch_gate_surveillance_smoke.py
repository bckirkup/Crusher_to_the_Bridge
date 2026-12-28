"""Unit tests for Launch Gate populated-backlog syndromic surveillance smoke check."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crusher_labs.modalities.syndromic import SyndromicSurveillance  # noqa: E402
from simulation_utils.launch_gate import (  # noqa: E402
    SURVEILLANCE_SMOKE_BUDGET_SECONDS,
    LaunchGateError,
    collect_campaign_subclinical_predicate_modes,
    run_launch_gate,
    run_tier2_preflight_gate,
    verify_surveillance_backlog_smoke,
)
from simulation_utils.launch_gate import surveillance_smoke as smoke_mod  # noqa: E402


def _load_v6_campaign() -> tuple[Path, dict[str, Any]]:
    path = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v6/campaign.json"
    return path, json.loads(path.read_text(encoding="utf-8"))


def test_surveillance_smoke_passes_on_main_and_v6_campaign_under_budget() -> None:
    """Smoke check passes on main baseline and dp_route_decomp_02b_v6 well under 5s."""
    t0 = time.monotonic()
    baseline = verify_surveillance_backlog_smoke(repo_root=REPO_ROOT)
    elapsed = time.monotonic() - t0
    assert baseline.passed is True
    assert baseline.name == "surveillance_backlog_smoke"
    assert elapsed < SURVEILLANCE_SMOKE_BUDGET_SECONDS
    assert baseline.metrics["probed"] is True
    assert baseline.metrics["modes_checked"] == ["legacy", "clinical_only"]
    assert baseline.metrics["severities_exercised"] == [
        "asymptomatic",
        "subclinical",
        "mild",
        "moderate",
        "severe_critical",
    ]

    # Verify core semantic invariant directly in emitted per_mode telemetry
    clin = baseline.metrics["per_mode"]["clinical_only"]
    leg = baseline.metrics["per_mode"]["legacy"]
    for sub_id in (smoke_mod._AID_SUBCLINICAL_ACTIVE, smoke_mod._AID_SUBCLINICAL_RECOVERED):
        assert sub_id not in clin["reported_symptomatic_ids"]
        assert sub_id not in clin["roster_ids"]
        assert sub_id in leg["reported_symptomatic_ids"]
        assert sub_id in leg["roster_ids"]
    for clin_id in (
        smoke_mod._AID_MILD,
        smoke_mod._AID_MODERATE,
        smoke_mod._AID_SEVERE_CRITICAL,
        smoke_mod._AID_CLINICAL_RECOVERED,
    ):
        assert clin_id in clin["reported_symptomatic_ids"]
        assert clin_id in clin["roster_ids"]
        assert clin_id in leg["reported_symptomatic_ids"]
        assert clin_id in leg["roster_ids"]
    assert smoke_mod._AID_ASYMPTOMATIC not in clin["roster_ids"]
    assert smoke_mod._AID_ASYMPTOMATIC not in leg["roster_ids"]

    # Validate against real campaigns/covid/dp_route_decomp_02b_v6/campaign.json
    spec_path, spec = _load_v6_campaign()
    for block_name in ("arm_0_control_t3160_ashore", "arm_1a_subclinical_t3160_ashore"):
        t1 = time.monotonic()
        res = verify_surveillance_backlog_smoke(
            spec,
            block_name,
            campaign_dir=spec_path.parent,
            repo_root=REPO_ROOT,
        )
        assert res.passed is True, res.detail
        assert (time.monotonic() - t1) < SURVEILLANCE_SMOKE_BUDGET_SECONDS
        assert "clinical_only" in res.metrics["declared_modes"]
        assert set(res.metrics["modes_checked"]) >= {"legacy", "clinical_only"}


def test_surveillance_smoke_mode_discovery_and_non_syndromic_skip(tmp_path: Path) -> None:
    """Mode discovery inspects blocks, CLI flags, and linked design JSON; contam skips cleanly."""
    design_path = tmp_path / "design.json"
    design_path.write_text(
        json.dumps({
            "arms": [
                {"arm_id": "a1", "overrides": {"subclinical_predicate_mode": "include_subclinical"}},
            ],
        }),
        encoding="utf-8",
    )
    spec = {
        "name": "covid_custom_modes",
        "pathogen": "covid",
        "design": "design.json",
        "blocks": {
            "b1": {"args": ["--subclinical-predicate-mode=clinical_only"]},
        },
    }
    modes, declared = collect_campaign_subclinical_predicate_modes(
        spec, "b1", campaign_dir=tmp_path, repo_root=tmp_path,
    )
    assert modes == ("legacy", "clinical_only", "include_subclinical")
    assert set(declared) == {"clinical_only", "include_subclinical"}

    res = verify_surveillance_backlog_smoke(spec, "b1", campaign_dir=tmp_path, repo_root=tmp_path)
    assert res.passed is True, res.detail
    assert res.metrics["modes_checked"] == ["legacy", "clinical_only", "include_subclinical"]

    # Invalid declared mode fails closed
    bad_spec = {
        "name": "covid_bad_mode",
        "pathogen": "covid",
        "blocks": {"b1": {"args": {"subclinical_predicate_mode": "invalid_predicate_mode"}}},
    }
    bad_res = verify_surveillance_backlog_smoke(bad_spec, "b1", repo_root=REPO_ROOT)
    assert bad_res.passed is False
    assert "invalid_predicate_mode" in bad_res.detail

    # Pure CONTAM tracer campaign skips surveillance smoke cleanly
    contam_spec = {
        "name": "contam_tracer_01",
        "pathogen": "contam",
        "blocks": {"b1": {"seeds": [1]}},
    }
    contam_res = verify_surveillance_backlog_smoke(contam_spec, "b1", repo_root=REPO_ROOT)
    assert contam_res.passed is True
    assert contam_res.metrics["probed"] is False
    assert contam_res.metrics["modes_checked"] == []


def test_surveillance_smoke_catches_simulated_pr1605_attribute_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deterministically catches the PR #1605 _pathogen_presentations AttributeError regression."""
    def _buggy_pr1605_typo(
        self: SyndromicSurveillance,
        pathogen_id: str,
        agents: list[dict[str, Any]] | None = None,
    ) -> set[int]:
        if self.subclinical_predicate_mode != "clinical_only":
            return {int(aid) for aid in self._presentation_onset_epoch}
        out: set[int] = set()
        for aid in self._presentation_onset_epoch:
            rec = self._pathogen_presentations.get((str(pathogen_id), int(aid)))  # type: ignore[attr-defined]
            sev = str((rec or {}).get("severity") or "").strip().lower()
            if not sev or self._onset_eligible(pathogen_id, sev):
                out.add(int(aid))
        return out

    monkeypatch.setattr(
        SyndromicSurveillance,
        "_reported_symptomatic_ids_for_campaign",
        _buggy_pr1605_typo,
    )

    spec_path, spec = _load_v6_campaign()
    chk = verify_surveillance_backlog_smoke(
        spec,
        "arm_1a_subclinical_t3160_ashore",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
    )
    assert chk.passed is False
    assert "AttributeError" in chk.detail
    assert "_pathogen_presentations" in chk.detail

    # Also prove Tier 2 preflight fails closed immediately on this regression
    t2 = run_tier2_preflight_gate(
        spec,
        "arm_1a_subclinical_t3160_ashore",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
    )
    assert t2.passed is False
    smoke_checks = [c for c in t2.checks if c.name == "surveillance_backlog_smoke"]
    assert len(smoke_checks) == 1
    assert smoke_checks[0].passed is False
    assert "_pathogen_presentations" in smoke_checks[0].detail


def test_surveillance_smoke_catches_broken_clinical_only_subclinical_leak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deterministically catches a broken clinical_only backlog filter leaking subclinical hosts."""
    def _leaking_backlog(
        self: SyndromicSurveillance,
        pathogen_id: str,
        agents: list[dict[str, Any]] | None = None,
    ) -> set[int]:
        # Simulate pre-PR#1605 defect where subclinical hosts skipped by
        # _record_one_pathogen_presentation (not in _pathogen_presentation) fall
        # through into Step-1 reported_symptomatic_ids in clinical_only mode.
        del agents
        out: set[int] = set()
        for aid in self._presentation_onset_epoch:
            rec = self._pathogen_presentation.get((str(pathogen_id), int(aid)))
            sev = str((rec or {}).get("severity") or "").strip().lower()
            if not sev or self._onset_eligible(pathogen_id, sev):
                out.add(int(aid))
        return out

    monkeypatch.setattr(
        SyndromicSurveillance,
        "_reported_symptomatic_ids_for_campaign",
        _leaking_backlog,
    )

    spec_path, spec = _load_v6_campaign()
    chk = verify_surveillance_backlog_smoke(
        spec,
        "arm_1a_subclinical_t3160_ashore",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
    )
    assert chk.passed is False
    assert "subclinical" in chk.detail.lower()
    assert str(smoke_mod._AID_SUBCLINICAL_ACTIVE) in chk.detail
    assert str(smoke_mod._AID_SUBCLINICAL_RECOVERED) in chk.detail

    # Prove full run_launch_gate fails closed at Tier 2 with LaunchGateError
    with pytest.raises(LaunchGateError) as exc_info:
        run_launch_gate(
            "covid/dp_route_decomp_02b_v6",
            spec,
            "arm_1a_subclinical_t3160_ashore",
            campaign_dir=spec_path.parent,
            repo_root=REPO_ROOT,
        )
    assert exc_info.value.tier == 2
    assert exc_info.value.check == "surveillance_backlog_smoke"


def test_surveillance_smoke_catches_record_presentation_regression(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches regressions in _record_one_pathogen_presentation skipping clinical memoization."""
    def _noop_record(
        self: SyndromicSurveillance,
        aid: int,
        pathogen_id: str,
        infection: Any,
        epoch: int,
    ) -> None:
        del self, aid, pathogen_id, infection, epoch

    monkeypatch.setattr(
        SyndromicSurveillance,
        "_record_one_pathogen_presentation",
        _noop_record,
    )
    chk = verify_surveillance_backlog_smoke(repo_root=REPO_ROOT)
    assert chk.passed is False
    assert "_record_one_pathogen_presentation" in chk.detail


def test_tier2_preflight_executes_surveillance_smoke_on_v6_campaign() -> None:
    """Tier 2 preflight automatically runs surveillance_backlog_smoke on dp_route_decomp_02b_v6."""
    spec_path, spec = _load_v6_campaign()
    t2 = run_tier2_preflight_gate(
        spec,
        "arm_1a_subclinical_t3160_ashore",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
    )
    assert t2.passed is True, [c.to_dict() for c in t2.checks if not c.passed]
    smoke_checks = [c for c in t2.checks if c.name == "surveillance_backlog_smoke"]
    assert len(smoke_checks) == 1
    assert smoke_checks[0].passed is True
    assert smoke_checks[0].metrics["duration_seconds"] < SURVEILLANCE_SMOKE_BUDGET_SECONDS
    assert set(smoke_checks[0].metrics["modes_checked"]) >= {"legacy", "clinical_only"}
def test_surveillance_smoke_fails_when_backlog_consultation_dropped_despite_active_hosts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dropping backlog consultation fails smoke even when active-symptom hosts still qualify."""
    from crusher_labs.testing_campaign import TestingCampaign

    def _empty_clinical_only_backlog(
        self: SyndromicSurveillance,
        pathogen_id: str,
        agents: list[dict[str, Any]] | None = None,
    ) -> set[int]:
        del pathogen_id, agents
        if self.subclinical_predicate_mode == "clinical_only":
            return set()
        return {int(aid) for aid in self._presentation_onset_epoch}

    monkeypatch.setattr(
        SyndromicSurveillance,
        "_reported_symptomatic_ids_for_campaign",
        _empty_clinical_only_backlog,
    )

    chk = verify_surveillance_backlog_smoke(repo_root=REPO_ROOT)
    assert chk.passed is False
    clin_summary = chk.metrics["per_mode"]["clinical_only"]
    # Active clinical hosts still qualify via active symptom presentation
    for active_id in (smoke_mod._AID_MILD, smoke_mod._AID_MODERATE, smoke_mod._AID_SEVERE_CRITICAL):
        assert active_id in clin_summary["roster_ids"]
    # Recovered clinical host loses its swab when backlog consultation is dropped
    assert smoke_mod._AID_CLINICAL_RECOVERED not in clin_summary["roster_ids"]
    assert str(smoke_mod._AID_CLINICAL_RECOVERED) in chk.detail

    # Also verify that even if _reported_symptomatic_ids_for_campaign is intact,
    # dropping reported_symptomatic_ids during specimen_roster selection fails smoke.
    monkeypatch.undo()
    orig_specimen_roster = TestingCampaign.specimen_roster

    def _roster_ignoring_backlog(
        self: TestingCampaign,
        agents: Any,
        day_index: int,
        **kwargs: Any,
    ) -> list[int]:
        kwargs["reported_symptomatic_ids"] = ()
        return orig_specimen_roster(self, agents, day_index, **kwargs)

    monkeypatch.setattr(TestingCampaign, "specimen_roster", _roster_ignoring_backlog)
    chk_roster = verify_surveillance_backlog_smoke(repo_root=REPO_ROOT)
    assert chk_roster.passed is False
    clin_roster = chk_roster.metrics["per_mode"]["clinical_only"]
    for active_id in (smoke_mod._AID_MILD, smoke_mod._AID_MODERATE, smoke_mod._AID_SEVERE_CRITICAL):
        assert active_id in clin_roster["roster_ids"]
    assert smoke_mod._AID_CLINICAL_RECOVERED not in clin_roster["roster_ids"]
    assert str(smoke_mod._AID_CLINICAL_RECOVERED) in chk_roster.detail
