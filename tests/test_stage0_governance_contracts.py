"""Stage-0 PR-01 governance, holdout-isolation, and withdrawal-banner contracts."""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

REQUIRED_BANNER_SUBSTRING = (
    "Research-Only / Open-Ledger Withdrawal Notice (`ADV-049`)"
)
BANNER_DOCS = (
    "README.md",
    "docs/OPERATORS_MANUAL_SHIP.md",
    "docs/OPERATORS_MANUAL.md",
)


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


def test_agents_md_names_held_out_anchors_and_stage0_moratorium() -> None:
    """ADV-048: root AGENTS.md must surface held-out anchors and moratorium."""
    text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    for token in (
        "covid.H5",
        "Greg Mortimer",
        "docs/norovirus/norovirus_open_ledger.md",
        "ADV-048",
    ):
        assert token in text, f"Missing required governance token {token!r} in AGENTS.md"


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


def test_research_only_withdrawal_banner_identical_across_entrypoints() -> None:
    """ADV-049: README and both Operator Manuals carry the same withdrawal banner."""
    extracted = []
    for rel in BANNER_DOCS:
        text = (REPO / rel).read_text(encoding="utf-8")
        banner_lines = [
            line for line in text.splitlines()
            if REQUIRED_BANNER_SUBSTRING in line
        ]
        assert len(banner_lines) == 1, f"Missing or duplicate banner in {rel}"
        assert "docs/norovirus/norovirus_open_ledger.md" in banner_lines[0]
        extracted.append(banner_lines[0])
    assert len(set(extracted)) == 1, "Banners must be verbatim identical across docs"
