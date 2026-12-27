"""Mandatory fail-closed 3-tier launch gate orchestrator (NO bypass flags)."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from simulation_utils.launch_gate.models import (
    REPO_ROOT,
    LaunchGateError,
    LaunchGateReport,
    TierResult,
)
from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate
from simulation_utils.launch_gate.tier2_preflight import run_tier2_preflight_gate
from simulation_utils.launch_gate.tier3_dryrun import (
    _pinned_provenance_env,
    run_tier3_dryrun_gate,
)


def _first_failure(tier_result: TierResult) -> tuple[str, list[str]]:
    failed = [chk for chk in tier_result.checks if not chk.passed]
    if not failed:
        return tier_result.name, ["tier failed without check detail"]
    return failed[0].name, [f"{chk.name}: {chk.detail}" for chk in failed]


def run_launch_gate(
    campaign_name: str,
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    dry_run_epochs: int = 1,
) -> LaunchGateReport:
    """Run Tier 1 -> Tier 2 -> Tier 3 unconditionally; fail closed on any violation.

    There is deliberately NO bypass parameter, skip flag, or environment
    escape hatch. Every submission through ``scripts/campaign submit`` must
    clear all three tiers.
    """
    tiers: list[TierResult] = []

    t1 = run_tier1_manifest_gate(
        spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
    )
    tiers.append(t1)
    if not t1.passed:
        check_name, violations = _first_failure(t1)
        report = LaunchGateReport(campaign_name, block_name, False, tuple(tiers))
        raise LaunchGateError(tier=1, check=check_name, violations=violations, report=report)

    t15 = run_tier15_anticheat_gate(
        spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
    )
    tiers.append(t15)
    if not t15.passed:
        check_name, violations = _first_failure(t15)
        report = LaunchGateReport(campaign_name, block_name, False, tuple(tiers))
        raise LaunchGateError(tier=1.5, check=check_name, violations=violations, report=report)

    with _pinned_provenance_env(spec):
        t2 = run_tier2_preflight_gate(
            spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
        )
        tiers.append(t2)
        if not t2.passed:
            check_name, violations = _first_failure(t2)
            report = LaunchGateReport(campaign_name, block_name, False, tuple(tiers))
            raise LaunchGateError(tier=2, check=check_name, violations=violations, report=report)

        t3 = run_tier3_dryrun_gate(
            spec,
            block_name,
            campaign_dir=campaign_dir,
            repo_root=repo_root,
            dry_run_epochs=dry_run_epochs,
        )
        tiers.append(t3)
        if not t3.passed:
            check_name, violations = _first_failure(t3)
            report = LaunchGateReport(campaign_name, block_name, False, tuple(tiers))
            raise LaunchGateError(tier=3, check=check_name, violations=violations, report=report)

    return LaunchGateReport(campaign_name, block_name, True, tuple(tiers))
