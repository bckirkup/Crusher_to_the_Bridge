"""Cycle 10 housekeeping & hygiene invariants (ADV-157)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_PRE_EXECUTION_LABELS = {
    "pre_registered_unexecuted",
    "declared_pre_execution",
    "pre_registered_image_frozen_unexecuted",
}

_SEALED_HOLDOUT_CAMPAIGNS = {
    "campaigns/covid/gm_blind_val_02/campaign.json",
}

_REPO_SCRATCH_RE = re.compile(r"^\.repo_scratch_pid(\d+)_")


def _pid_is_live(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _live_repo_scratch(path: Path) -> bool:
    match = _REPO_SCRATCH_RE.match(path.name)
    return match is not None and _pid_is_live(int(match.group(1)))

_REGIME1_PRODUCTION_LEDGERS = (
    "docs/ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md",
    "docs/ledger/COVID-ITERATION12-PAIRED-PRODUCTION-01.md",
    "docs/ledger/COVID-REGIME13-CLINICAL-ONLY-PRODUCTION-01.md",
    "docs/ledger/NORO-REGIME1-EXPLORATORY-PRODUCTION-01.md",
    "docs/ledger/NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01.md",
    "docs/ledger/NORO-REGIME1-OPTION-A-PRODUCTION-01.md",
    "docs/ledger/NORO-REGIME1-OPTION-A-RENEWAL-V2-PRODUCTION-01.md",
)


def test_adv157_zero_executed_campaigns_carry_pre_execution_labels() -> None:
    """ADV-157: 0 executed campaign manifests may remain marked pre_registered/declared_pre_execution."""
    mislabeled: list[str] = []
    for manifest_path in sorted((REPO_ROOT / "campaigns").rglob("campaign.json")):
        rel = manifest_path.relative_to(REPO_ROOT).as_posix()
        if rel in _SEALED_HOLDOUT_CAMPAIGNS:
            continue
        receipts_dir = manifest_path.parent / "receipts"
        has_receipts = receipts_dir.is_dir() and any(p.is_file() for p in receipts_dir.iterdir())
        if not has_receipts:
            continue
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        status = data.get("status")
        lifecycle = data.get("lifecycle_status")
        if status in _PRE_EXECUTION_LABELS or lifecycle in _PRE_EXECUTION_LABELS:
            mislabeled.append(f"{rel} (status={status!r}, lifecycle_status={lifecycle!r})")
    assert mislabeled == [], f"Executed campaigns still carrying pre-execution labels: {mislabeled}"


def test_adv157_repo_scratch_owner_classification() -> None:
    """Repo scratch entries are exempt only while their encoded owner pid is live."""
    pid_max_path = Path("/proc/sys/kernel/pid_max")
    dead_pid = int(pid_max_path.read_text()) + 1 if pid_max_path.exists() else 2**31 - 1
    assert _live_repo_scratch(Path(f".repo_scratch_pid{os.getpid()}_active"))
    assert not _live_repo_scratch(Path(f".repo_scratch_pid{dead_pid}_stale"))
    assert not _live_repo_scratch(Path(".repo_scratch_unowned"))


def test_adv157_zero_stray_repo_root_tmp_artifacts() -> None:
    """ADV-157: 0 stray repo-root tmp* files or directories (tracked or untracked)."""
    stray = [p.name for p in REPO_ROOT.glob("tmp*")]
    stray.extend(
        p.name for p in REPO_ROOT.glob(".repo_scratch_*")
        if not _live_repo_scratch(p)
    )
    stray_fs = sorted(stray)
    assert stray_fs == [], f"Stray repo-root tmp* entries found: {stray_fs}"
    if (REPO_ROOT / ".git").exists():
        tracked = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "ls-files", "tmp*"],
            text=True,
        ).strip()
        assert tracked == "", f"Tracked repo-root tmp* paths found: {tracked}"


def test_adv157_agents_and_ledger_readme_and_banners_synced() -> None:
    """ADV-157: AGENTS.md includes Wave 0 PRs #1673-#1674; ledger README & Fujimoto banners synced."""
    agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for token in ("#1673", "#1674", "c42d56ea", "8149a901", "ADV-157", "ADV-159"):
        assert token in agents, f"AGENTS.md missing {token!r}"

    ledger_readme = (REPO_ROOT / "docs/ledger/README.md").read_text(encoding="utf-8")
    assert (
        "[COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01](COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01.md) — open measured defect"
        not in ledger_readme
    )
    assert (
        "[COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01](COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01.md) — closed measured defect"
        in ledger_readme
    )

    fuj = (REPO_ROOT / "docs/proposals/fujimoto_2026_demographics_occupancy_rhythm_design.md").read_text(
        encoding="utf-8",
    )
    assert "once this PR merges" not in fuj
    assert "PR #1674" in fuj


def test_adv157_crew_head_audit_matches_live_locked_spatial_layouts() -> None:
    """ADV-157: crew head audit §3.3 maintains 100% parity with live locked spatial_layout.json heads."""
    audit_txt = (REPO_ROOT / "docs/norovirus/adv114_adv117_noise_and_crew_head_layout_audit.md").read_text(
        encoding="utf-8",
    )
    expected_hulls = (
        "expedition_cruise_450",
        "classic_cruise_1900",
        "spirit_cruise_3000",
        "explorer_seas_06",
        "mega_cruise_5000",
        "diamond_princess",
    )
    for hull in expected_hulls:
        layout = json.loads(
            (REPO_ROOT / "data/platforms" / hull / "spatial_layout.json").read_text(encoding="utf-8"),
        )
        crew_heads = [z for z in layout["zones"] if z.get("zone_function") == "sanitary_crew"]
        pax_heads = [z for z in layout["zones"] if z.get("zone_function") == "sanitary_passenger"]
        c_wcs = round(sum(float(z["floor_area_m2"]) for z in crew_heads) / 2.7)
        p_wcs = round(sum(float(z["floor_area_m2"]) for z in pax_heads) / 2.7)
        assert f"| `{hull}` |" in audit_txt
        assert f"| **{len(crew_heads)}** (" in audit_txt
        assert f"| {c_wcs} |" in audit_txt
        assert f"| {p_wcs} |" in audit_txt


def test_adv157_regime1_production_ledgers_carry_cost_and_billing_query_notes() -> None:
    """ADV-157: all Regime 1 production ledgers attach cost references and AWS Cost Explorer queries."""
    for rel in _REGIME1_PRODUCTION_LEDGERS:
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "aws ce get-cost-and-usage" in txt, f"{rel} missing AWS Cost Explorer query note"
        assert "$" in txt, f"{rel} missing reference dollar cost estimate"
