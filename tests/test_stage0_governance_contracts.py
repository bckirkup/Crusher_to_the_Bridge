"""Stage-0 PR-01 + Cycle-3 governance, holdout-isolation, link-linter, and withdrawal-banner contracts."""

from __future__ import annotations

import json
import pytest
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

REQUIRED_BANNER_SUBSTRING = (
    "Research-Only / Open-Ledger Withdrawal Notice (`ADV-049`)"
)
BANNER_DOCS = (
    "README.md",
    "docs/OPERATORS_MANUAL_SHIP.md",
    "docs/OPERATORS_MANUAL.md",
    "docs/OPERATORS_MANUAL_GAME_THEORY.md",
    "picard_framework/runs/mega_cruise_campaign/README.md",
)
GOVERNANCE_LINK_DOCS = (
    "AGENTS.md",
    "docs/AGENTS.md",
    ".cursorrules",
    ".agents/skills/campaign-preflight/SKILL.md",
    *BANNER_DOCS,
)
AUTHORITATIVE_HOLDOUT_TOKENS = (
    "covid.H5",
    "Greg Mortimer",
    "Isakbaeva",
    "Chimonas",
    "Wikswo",
    "Park 2015",
    "flu.F1",
)
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def test_dp_union_02_design_physically_excludes_h5_attack_band() -> None:
    """ADV-033: held-out covid.H5 [712, 960] must not live in active design JSON."""
    design = json.loads(
        (REPO / "picard_framework/runs/covid_dp_union_02_design.json").read_text(
            encoding="utf-8",
        ),
    )
    joint_contract = design["joint_contract"]
    assert "attack_infections_band" not in joint_contract
    assert [712, 960] not in joint_contract.values()


def test_agents_md_and_preflight_skill_list_all_holdouts_and_cycle3_moratorium() -> None:
    """ADV-048 / ADV-061: AGENTS.md and campaign-preflight/SKILL.md list 100% of holdouts."""
    for rel in ("AGENTS.md", ".agents/skills/campaign-preflight/SKILL.md"):
        text = (REPO / rel).read_text(encoding="utf-8")
        for token in (
            *AUTHORITATIVE_HOLDOUT_TOKENS,
            "docs/norovirus/norovirus_open_ledger.md",
            "docs/covid/covid_open_ledger.md",
            "docs/flu/flu_open_ledger.md",
            "ADV-048",
        ):
            assert token in text, f"Missing required governance token {token!r} in {rel}"
    preflight = (REPO / ".agents/skills/campaign-preflight/SKILL.md").read_text(
        encoding="utf-8",
    )
    assert "index_onset_day == -1.0" not in preflight
    assert "index_onset_day = -1.0" not in preflight


def test_cursorrules_is_thin_pointer_to_agents_md() -> None:
    """ADV-048 / ADV-061: .cursorrules must be a thin standalone pointer to AGENTS.md."""
    cursorrules = REPO / ".cursorrules"
    assert cursorrules.is_file()
    assert not cursorrules.is_symlink(), ".cursorrules must not symlink to docs/AGENTS.md"
    text = cursorrules.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 45, ".cursorrules must stay a thin pointer"
    assert "AGENTS.md" in text
    assert "docs/AGENTS.md" in text
    assert ".agents/skills/campaign-preflight/SKILL.md" in text


def test_zero_broken_relative_markdown_links_across_governance_and_manuals() -> None:
    """ADV-048 / ADV-061: zero broken relative markdown links across governance docs & 5 manuals."""
    broken: list[str] = []
    for rel in GOVERNANCE_LINK_DOCS:
        doc = REPO / rel
        text = doc.read_text(encoding="utf-8")
        for match in _MD_LINK_RE.finditer(text):
            target = match.group(1).strip().split("#", 1)[0].strip()
            if (
                not target
                or target.startswith(("http://", "https://", "mailto:", "#"))
                or target.startswith("<")
            ):
                continue
            resolved = (doc.parent / target).resolve()
            if not resolved.exists():
                broken.append(f"{rel} -> {target}")
    assert not broken, f"Broken relative markdown links: {broken}"


def test_deleted_shedding_multiplier_mixture_removed_from_active_governance_docs() -> None:
    """ADV-061: deleted shedding_multiplier_mixture must not appear in governance/manual docs."""
    checked = (
        "AGENTS.md",
        "docs/AGENTS.md",
        ".cursorrules",
        ".agents/skills/campaign-preflight/SKILL.md",
        ".agents/skills/adding-new-pathogen/SKILL.md",
        "docs/SHEDDING_AND_CABINMATES.md",
        *BANNER_DOCS,
    )
    hits = [
        rel
        for rel in checked
        if "shedding_multiplier_mixture" in (REPO / rel).read_text(encoding="utf-8")
    ]
    assert not hits, f"Deleted shedding_multiplier_mixture referenced in: {hits}"


def test_adding_new_pathogen_skill_matches_active_norwalk_shedding_variance() -> None:
    """Documentation must agree with active_profiles.json on norwalk_gi variance."""
    profiles = json.loads(
        (REPO / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"),
    )
    norwalk = next(
        p for p in profiles["pathogens"] if p["pathogen_id"] == "norwalk_gi"
    )
    variance = norwalk["shedding_variance_log10"]
    skill_text = (
        REPO / ".agents/skills/adding-new-pathogen/SKILL.md"
    ).read_text(encoding="utf-8")
    assert f"`shedding_variance_log10`: {variance}" in skill_text


def test_research_only_withdrawal_banner_identical_across_all_five_manuals() -> None:
    """ADV-049 / ADV-061: all 5 public manuals carry the exact same synchronized banner."""
    extracted = []
    for rel in BANNER_DOCS:
        text = (REPO / rel).read_text(encoding="utf-8")
        banner_lines = [
            line for line in text.splitlines()
            if REQUIRED_BANNER_SUBSTRING in line
        ]
        assert len(banner_lines) == 1, f"Missing or duplicate banner in {rel}"
        banner = banner_lines[0]
        for required_token in (
            "DP-UNION-03",
            "NO-ADMISSIBLE",
            "norovirus_open_ledger.md",
            "covid_open_ledger.md",
            "flu_open_ledger.md",
            "config.yaml",
        ):
            assert required_token in banner, (
                f"Banner in {rel} missing required token {required_token!r}"
            )
        extracted.append(banner)
    assert len(set(extracted)) == 1, "Banners must be verbatim identical across all 5 manuals"


def test_operators_manual_merv16_efficiency_matches_shipped_protocol() -> None:
    """ADV-049: OPERATORS_MANUAL.md MERV-16 efficiency must match shipped SOP-001 (80%)."""
    protocols = json.loads(
        (REPO / "data/config/protocols.json").read_text(encoding="utf-8"),
    )
    sop001 = next(p for p in protocols["protocols"] if p["protocol_id"] == "SOP-001")
    eff = sop001["modifiers"]["hvac_filter_efficiency_override"]
    assert eff == pytest.approx(0.8)
    manual = (REPO / "docs/OPERATORS_MANUAL.md").read_text(encoding="utf-8")
    assert "MERV-16" in manual
    assert "MERV-16 (95%)" not in manual
