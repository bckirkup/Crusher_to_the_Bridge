"""Stage-0 PR-01 + Cycle-3 governance, holdout-isolation, link-linter, and withdrawal-banner contracts."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

REQUIRED_BANNER_SUBSTRING = (
    "Research-Only / Open-Ledger Withdrawal Notice (`ADV-049`)"
)
BANNER_DOCS = (
    "README.md",
    "docs/README.md",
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
_STALE_FILTER_EFF_RE = re.compile(r"filter_efficiency:\s*0\.50?\b")
_IMMUTABLE_HEAD_SHA_RE = re.compile(r"Head commit of record.*`[0-9a-f]{40}`")
_PIPE_SPLIT_RE = re.compile(r"(?<!\\)\|")
_L0_EMPIRICAL_CITE_RE = re.compile(
    r"(?:LEVERAGE-\d+|NORO-[A-Z0-9-]+|COVID-[A-Z0-9-]+|FLU-[A-Z0-9-]+|"
    r"DP-[A-Z0-9-]+|GM-[A-Z0-9-]+|EXPO-CAP-\d+|SHIP-FUNC-\d+|@[0-9a-f]{7,40}|"
    r"`[0-9a-f]{7,40}`|Morris|Sobol|ledger/|10\.\d{4}/|PR\s*#\d+|"
    r"default-off|observation-only|inactive under shipped)",
    re.IGNORECASE,
)
REQUIRED_CYCLE34_REGISTER_MECHANISMS = (
    "emesis_plume",
    "shedding_multiplier_cap_sigma",
    "min_latent_days",
    "episodic_burst",
    "viable_envelope",
    "zhou2023",
    "hakki2022",
    "presymptomatic_curve_log10",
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


def test_manuals_match_shipped_merv8_filter_efficiency_and_no_biodefense_title() -> None:
    """ADV-077 / ADV-049: README and OPERATORS_MANUAL reflect shipped MERV-8 (0.25) and drop Biodefense Digital Twin."""
    config_text = (REPO / "crusher_labs/config.yaml").read_text(encoding="utf-8")
    assert "filter_efficiency: 0.25" in config_text
    for rel in ("README.md", "docs/OPERATORS_MANUAL.md"):
        text = (REPO / rel).read_text(encoding="utf-8")
        assert _STALE_FILTER_EFF_RE.search(text) is None, (
            f"Stale filter_efficiency: 0.50 found in {rel}"
        )
        assert "filter_efficiency: 0.25" in text, (
            f"Missing shipped MERV-8 filter_efficiency: 0.25 in {rel}"
        )
    manual = (REPO / "docs/OPERATORS_MANUAL.md").read_text(encoding="utf-8")
    assert "Biodefense Digital Twin" not in manual


def test_mega_cruise_readme_and_historical_ledgers_synchronized() -> None:
    """ADV-077: mega_cruise README wearable default, STAGE2C superseded stamp, and immutable flu ledger SHA."""
    mega_readme = (
        REPO / "picard_framework/runs/mega_cruise_campaign/README.md"
    ).read_text(encoding="utf-8")
    assert "wearable_monitoring.enabled: false" in mega_readme

    stage2c_head = "\n".join(
        (REPO / "docs/ledger/STAGE2C-ADV002-ADV003-ADV014.md")
        .read_text(encoding="utf-8")
        .splitlines()[:20]
    )
    assert "superseded" in stage2c_head.lower()
    assert "HISTORICAL" in stage2c_head

    flu_ledger = (REPO / "docs/flu/flu_open_ledger.md").read_text(encoding="utf-8")
    assert _IMMUTABLE_HEAD_SHA_RE.search(flu_ledger) is not None
    assert "ee39d64d" not in flu_ledger
    assert "c3/p5-noro-engine-closure" not in flu_ledger


def _iter_section3_register_rows(text: str) -> list[tuple[int, list[str]]]:
    """Extract 10-column parameter rows from §3 of docs/parameter_provenance_register.md."""
    rows: list[tuple[int, list[str]]] = []
    in_s3 = False
    skip_sub = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.startswith("## 3."):
            in_s3 = True
            skip_sub = False
            continue
        if in_s3 and line.startswith("## ") and not line.startswith("## 3."):
            break
        if not in_s3:
            continue
        if line.startswith(("### 3.4", "### 3.5")):
            skip_sub = True
            continue
        if line.startswith("### 3."):
            skip_sub = False
            continue
        if skip_sub:
            continue
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        parts = [cell.strip() for cell in _PIPE_SPLIT_RE.split(stripped)]
        if len(parts) != 12 or parts[1] in ("Quantity", "") or set(parts[1]) <= {"-", ":"}:
            continue
        rows.append((lineno, parts[1:-1]))
    return rows


def test_parameter_provenance_register_l0_citations_and_cycle34_mechanisms() -> None:
    """ADV-013 / ADV-077: 100% of §3 L0 rows carry empirical/perturbation citations and all 8 Cycle 3/4 mechanisms are registered."""
    text = (REPO / "docs/parameter_provenance_register.md").read_text(encoding="utf-8")
    rows = _iter_section3_register_rows(text)
    assert rows, "No §3 register rows parsed from docs/parameter_provenance_register.md"

    l0_rows = [
        (lineno, cols) for lineno, cols in rows if cols[7].strip("* ") == "L0"
    ]
    assert len(l0_rows) >= 110
    uncited = [
        f"L{lineno} ({cols[0][:50]})"
        for lineno, cols in l0_rows
        if _L0_EMPIRICAL_CITE_RE.search(f"{cols[8]} {cols[9]}") is None
    ]
    assert not uncited, f"Uncited §3 L0 rows ({len(uncited)}): {uncited[:10]}"

    section3_blob = "\n".join(" ".join(cols) for _, cols in rows)
    missing_mechanisms = [
        mech
        for mech in REQUIRED_CYCLE34_REGISTER_MECHANISMS
        if mech not in section3_blob
    ]
    assert not missing_mechanisms, (
        f"Missing Cycle 3/4 mechanisms in §3 register: {missing_mechanisms}"
    )
