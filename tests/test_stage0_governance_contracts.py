"""Stage-0 PR-01 + Cycle-3 governance, holdout-isolation, link-linter, and withdrawal-banner contracts."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import numpy as np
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
    r"`[0-9a-f]{7,40}`|Morris|Sobol|ledger/|10\.\d{4}/|PR\s*#\d+)",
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
    "dining_rotation_probability",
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


ADV043_PROVENANCE_BADGES = (
    "[Untouched Holdout]",
    "[In-Sample Diagnostic]",
    "[Context-Only]",
)


def test_all_norovirus_readouts_carry_adv043_provenance_tier_badge() -> None:
    """ADV-043 / ADV-096: every docs/norovirus/*readout*.md must carry an explicit 3-tier badge."""
    readouts = sorted((REPO / "docs/norovirus").glob("*readout*.md"))
    assert len(readouts) >= 30, f"Expected >= 30 norovirus readouts, found {len(readouts)}"

    missing_badge: list[str] = []
    missing_holdout_tier: list[str] = []
    missing_explorer_tier: list[str] = []
    for path in readouts:
        text = path.read_text(encoding="utf-8")
        if not any(badge in text for badge in ADV043_PROVENANCE_BADGES):
            missing_badge.append(path.name)
        if "isakbaeva_c1" in text and "[Untouched Holdout]" not in text:
            missing_holdout_tier.append(path.name)
        if "explorer_seas_06" in text and "[In-Sample Diagnostic]" not in text:
            missing_explorer_tier.append(path.name)

    assert not missing_badge, (
        f"Norovirus readouts missing ADV-043 provenance tier badge ({len(missing_badge)}): {missing_badge}"
    )
    assert not missing_holdout_tier, (
        f"Readouts referencing isakbaeva_c1 without [Untouched Holdout]: {missing_holdout_tier}"
    )
    assert not missing_explorer_tier, (
        f"Readouts referencing explorer_seas_06 without [In-Sample Diagnostic]: {missing_explorer_tier}"
    )


def test_adv020_v5_and_adv041_closure_indexed_in_norovirus_ledger_and_agents_md() -> None:
    """ADV-041 / ADV-096 / ADV-104: ADV020-V5 and NORO-ADV041-AXIS-SCREEN-01 closure synced."""
    open_ledger = (REPO / "docs/norovirus/norovirus_open_ledger.md").read_text(encoding="utf-8")
    for token in (
        "ADV020-CMDSTAN-VERIFICATION-V5",
        "4bb585cdb7065221071c7a17cdaeb3806b331d2e",
        "f0dccaa7-9253-4ad0-b865-9fbb982d0338",
        "45/45",
        "9/9",
        "NORO-ADV041-AXIS-SCREEN-01",
        "formally closed",
    ):
        assert token in open_ledger, f"norovirus_open_ledger.md missing {token!r}"

    adv041_ledger = (REPO / "docs/ledger/NORO-ADV041-AXIS-SCREEN-01.md").read_text(encoding="utf-8")
    assert "**Status:** closed" in adv041_ledger
    assert "Formal closure" in adv041_ledger

    agents_md = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    for token in (
        "ADV020-CMDSTAN-VERIFICATION-V5",
        "NORO-ADV041-AXIS-SCREEN-01",
        "formally closed",
        "scripts/pathogen_bundle_parity.py",
    ):
        assert token in agents_md, f"AGENTS.md missing {token!r}"


def test_pathogen_bundle_parity_fails_closed_on_legacy_routes_none_duration_or_uncapped_shedding() -> None:
    """ADV-044 / ADV-095: pathogen_bundle_parity passes 10/10 shipped and rejects corrupted profiles."""
    import copy
    from scripts import pathogen_bundle_parity as parity

    errors, metrics = parity.audit_bundles(REPO)
    assert errors == [], f"Shipped pathogen bundle parity failed: {errors}"
    assert metrics["edison_profiles_checked"] == 10
    assert metrics["edison_profiles_passing"] == 10

    edison = parity._load_bundle(REPO / "data/pathogens/edison_10pathogen_profiles.json")
    baseline = edison["measles_virus"]
    assert parity._check_profile_invariants("test", "measles_virus", baseline, strict_schema=True) == []

    # 1. Legacy sum-to-1 route dict must fail closed
    legacy_routes = copy.deepcopy(baseline)
    legacy_routes["route_efficiency_multipliers"] = {
        "aerosol_hvac": 0.6,
        "close_contact": 0.3,
        "fomite": 0.1,
        "food_contamination": 0.0,
    }
    errs_routes = parity._check_profile_invariants("test", "measles_virus", legacy_routes, strict_schema=True)
    assert any("sum-to-1" in e or "reference portal" in e for e in errs_routes), errs_routes

    # 2. shedding_duration_days = None must fail closed
    none_dur = copy.deepcopy(baseline)
    none_dur["shedding_duration_days"] = None
    errs_dur = parity._check_profile_invariants("test", "measles_virus", none_dur, strict_schema=True)
    assert any("shedding_duration_days" in e for e in errs_dur), errs_dur

    # 3. Uncapped positive shedding_variance_log10 must fail closed
    uncapped = copy.deepcopy(baseline)
    uncapped["shedding_variance_log10"] = 1.0
    uncapped.pop("shedding_multiplier_cap_sigma", None)
    errs_cap = parity._check_profile_invariants("test", "measles_virus", uncapped, strict_schema=True)
    assert any("shedding_multiplier_cap_sigma" in e for e in errs_cap), errs_cap

    # 4. Non-positive shedding_duration_days and duration < recovery_day fail closed
    zero_dur = copy.deepcopy(baseline)
    zero_dur["shedding_duration_days"] = 0
    errs_zero_dur = parity._check_profile_invariants("test", "measles_virus", zero_dur, strict_schema=True)
    assert any("non-positive shedding_duration_days" in e for e in errs_zero_dur), errs_zero_dur

    short_dur = copy.deepcopy(baseline)
    short_dur["shedding_duration_days"] = 1
    short_dur["recovery_day"] = 5
    errs_short_dur = parity._check_profile_invariants("test", "measles_virus", short_dur, strict_schema=True)
    assert any("recovery_day" in e for e in errs_short_dur), errs_short_dur

    # 5. Zero active routes and missing route_efficiency_multipliers_notes fail closed
    zero_routes = copy.deepcopy(baseline)
    zero_routes["route_efficiency_multipliers"] = {
        "aerosol_hvac": 0.0,
        "close_contact": 0.0,
        "fomite": 0.0,
        "food_contamination": 0.0,
    }
    errs_zero_routes = parity._check_profile_invariants("test", "measles_virus", zero_routes, strict_schema=True)
    assert any("zero active routes" in e for e in errs_zero_routes), errs_zero_routes

    no_notes = copy.deepcopy(baseline)
    no_notes["route_efficiency_multipliers_notes"] = "   "
    errs_notes = parity._check_profile_invariants("test", "measles_virus", no_notes, strict_schema=True)
    assert any("route_efficiency_multipliers_notes" in e for e in errs_notes), errs_notes


def _decimal_round_calls_in_source(source: str, filename: str) -> list[tuple[str, int]]:
    """Return (enclosing_function, lineno) for every 2-arg decimal round() call in source."""
    tree = ast.parse(source, filename=filename)
    hits: list[tuple[str, int]] = []

    def _walk(node: ast.AST, fn_name: str) -> None:
        current = node.name if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn_name
        if isinstance(node, ast.Call):
            is_round = isinstance(node.func, ast.Name) and node.func.id == "round"
            is_np_round = isinstance(node.func, ast.Attribute) and node.func.attr in {"round", "around"}
            if (is_round or is_np_round) and (len(node.args) >= 2 or node.keywords):
                hits.append((current, node.lineno))
        for child in ast.iter_child_nodes(node):
            _walk(child, current)

    _walk(tree, "<module>")
    return hits


def test_zero_mid_pipeline_decimal_round_in_chemical_sensor_and_wearable_scorer() -> None:
    """ADV-096: chemical_sensor.py and wearable_anomaly_scorer.py keep unrounded float64 outputs."""
    from crusher_labs.modalities.chemical_sensor import (
        ChemicalAirSensor,
        ChemicalSurfaceSensor,
    )
    from engines.wearable_anomaly_scorer import WearableAnomalyScorer

    for rel in (
        "crusher_labs/modalities/chemical_sensor.py",
        "engines/wearable_anomaly_scorer.py",
    ):
        src_path = REPO / rel
        calls = _decimal_round_calls_in_source(
            src_path.read_text(encoding="utf-8"),
            str(src_path),
        )
        assert calls == [], f"Unexpected mid-pipeline decimal round() in {rel}: {calls}"

    air_sensor = ChemicalAirSensor(
        lod_mass_per_m3=1e-12,
        noise_sigma_log=0.0,
        rng=np.random.default_rng(1),
    )
    precise_mass = 1.23456789123456e-5
    precise_vol = 333.333333333333
    air_out = air_sensor.sample("Engine_Room", precise_mass, precise_vol)
    expected_conc = precise_mass / precise_vol
    assert air_out["airborne_mass"] == pytest.approx(precise_mass, rel=1e-15, abs=0.0)
    assert air_out["concentration_per_m3"] == pytest.approx(expected_conc, rel=1e-15, abs=0.0)
    assert air_out["measured_concentration_per_m3"] == pytest.approx(expected_conc, rel=1e-15, abs=0.0)
    assert abs(air_out["concentration_per_m3"] - round(air_out["concentration_per_m3"], 8)) > 0.0

    surf_sensor = ChemicalSurfaceSensor(
        lod_mass_per_cm2=1e-12,
        noise_sigma_log=0.0,
        rng=np.random.default_rng(1),
    )
    precise_density = 1.23456789123456e-7
    surf_out = surf_sensor.sample("Engine_Room", precise_density)
    assert surf_out["surface_density_mass_per_cm2"] == pytest.approx(
        precise_density, rel=1e-15, abs=0.0,
    )
    assert surf_out["measured_density_mass_per_cm2"] == pytest.approx(
        precise_density, rel=1e-15, abs=0.0,
    )
    assert abs(
        surf_out["measured_density_mass_per_cm2"]
        - round(surf_out["measured_density_mass_per_cm2"], 8),
    ) > 0.0

    scorer = WearableAnomalyScorer(
        channel_weights={"body_temp": 0.3333333333333333},
        confounder_templates={},
    )
    score, matched = scorer.score_agent(
        {"body_temp": {"z_score": 2.718281828459045, "signed_z_score": 2.718281828459045, "anomaly": True}},
        {},
    )
    expected_score = 2.718281828459045 * 0.3333333333333333
    assert matched == []
    assert score == pytest.approx(expected_score, rel=1e-15, abs=0.0)
    assert abs(score - round(score, 3)) > 0.0


def test_adv112_edison_controls_curve_length_airborne_clinical_parity_and_doc_sync() -> None:
    """ADV-112: Edison measles airborne bound, >=duration curve lengths, noro clinical parity, and doc sync."""
    import copy
    from scripts import pathogen_bundle_parity as parity

    active = parity._load_bundle(REPO / "data/pathogens/active_profiles.json")
    edison = parity._load_bundle(REPO / "data/pathogens/edison_10pathogen_profiles.json")

    # 1. Shipped measles airborne_emission_fraction is literature-grounded (0.76 >= 0.1)
    assert edison["measles_virus"]["airborne_emission_fraction"] == pytest.approx(0.76)
    bad_measles = copy.deepcopy(edison["measles_virus"])
    bad_measles["airborne_emission_fraction"] = 1e-5
    errs_measles = parity._check_profile_invariants("test", "measles_virus", bad_measles, strict_schema=True)
    assert any("primary airborne respiratory" in e for e in errs_measles), errs_measles

    # 2. Curve length >= shedding_duration_days on Campylobacter (29 d) & Ebola (20 d), fail-closed if shorter
    assert len(edison["campylobacter_jejuni"]["shedding_curve_log10"]) == 29
    assert len(edison["campylobacter_jejuni"]["asymptomatic_shedding_log10"]) == 29
    assert len(edison["ebola_virus"]["shedding_curve_log10"]) == 20
    assert len(edison["ebola_virus"]["asymptomatic_shedding_log10"]) == 20

    short_curve = copy.deepcopy(edison["campylobacter_jejuni"])
    short_curve["shedding_curve_log10"] = short_curve["shedding_curve_log10"][:15]
    errs_curve = parity._check_profile_invariants("test", "campylobacter_jejuni", short_curve, strict_schema=True)
    assert any("len(shedding_curve_log10)" in e for e in errs_curve), errs_curve

    # 3. Edison norovirus_gii4 clinical & FUT2 secretor schema parity fails closed on legacy Hill/innate drift
    bad_edison = copy.deepcopy(edison)
    bad_edison["norovirus_gii4"].pop("symptomatic_fraction")
    bad_edison["norovirus_gii4"]["illness_probability"] = {"eta": 0.508, "gamma": 0.095}
    bad_edison["norovirus_gii4"]["innate_nonsusceptible_fraction"] = 0.2
    bad_edison["norovirus_gii4"]["nonsusceptible_mechanism"] = "FUT2_nonsecretor"
    bad_edison["norovirus_gii4"].pop("secretor_negative_fraction")
    overlap_errs: list[str] = []
    parity._check_overlap_pair(active, bad_edison, "norwalk_gi", "norovirus_gii4", overlap_errs)
    assert any("illness_probability" in e for e in overlap_errs), overlap_errs
    assert any("symptomatic_fraction" in e for e in overlap_errs), overlap_errs
    assert any("innate_nonsusceptible_fraction" in e for e in overlap_errs), overlap_errs
    assert any("secretor_negative_fraction" in e for e in overlap_errs), overlap_errs
    assert any("nonsusceptible_mechanism" in e for e in overlap_errs), overlap_errs

    # 4. docs/SHEDDING_AND_CABINMATES.md matches ADV-044 arithmetic-mean semantics and noro sigma=1.0
    shed_doc = (REPO / "docs/SHEDDING_AND_CABINMATES.md").read_text(encoding="utf-8")
    assert "A multiplier of 1.0 (the median)" not in shed_doc
    assert "arithmetic mean" in shed_doc
    assert "| norovirus_gii4 | 1.5 |" not in shed_doc
    assert "| norovirus_gii4 / norwalk_gi | 1.0" in shed_doc

    # 5. Provenance register records all ADV-112 primary literature citations
    ppr = (REPO / "docs/parameter_provenance_register.md").read_text(encoding="utf-8")
    for token in (
        "ADV-112",
        "10.21203/rs.3.rs-16529/v1",
        "10.1073/pnas.1716561115",
        "10.1128/spectrum.00227-25",
        "10.1371/journal.pntd.0004475",
        "10.3390/v11040373",
        "10.1093/infdis/jis514",
    ):
        assert token in ppr, f"Missing ADV-112 provenance citation {token!r}"


def test_adv115_agents_and_ledger_prose_synchronized_to_decomp_02b_v4_and_cycle7() -> None:
    """ADV-115: AGENTS.md, docs/ledger/README.md, and NORO-ADV041-AXIS-SCREEN-01.md have no stale Cycle 3-5/v3 prose."""
    agents_md = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "DECOMP-02b-v4" in agents_md
    assert "e1aea01a" in agents_md
    assert "Advisory Board Cycle 3–5" not in agents_md
    assert "until Cycle 5 prerequisites close" not in agents_md

    ledger_readme = (REPO / "docs/ledger/README.md").read_text(encoding="utf-8")
    assert "DECOMP-02b-v4" in ledger_readme
    assert "e1aea01a" in ledger_readme

    adv041 = (REPO / "docs/ledger/NORO-ADV041-AXIS-SCREEN-01.md").read_text(encoding="utf-8")
    assert "The entry remains `Status: declared`" not in adv041
    assert "Status: closed" in adv041


def test_adv112_pathogen_bundle_parity_rejects_short_curves_low_airborne_and_hill_asymmetry() -> None:
    """ADV-112 negative contract: parity linter rejects truncated curves, 1e-5 measles, and Hill schema drift."""
    import copy

    import scripts.pathogen_bundle_parity as parity

    edison = parity._load_bundle(REPO / "data" / "pathogens" / "edison_10pathogen_profiles.json")
    active = parity._load_bundle(REPO / "data" / "pathogens" / "active_profiles.json")

    # 1. Truncated shedding curve (< shedding_duration_days)
    bad_campy = copy.deepcopy(edison["campylobacter_jejuni"])
    bad_campy["shedding_curve_log10"] = bad_campy["shedding_curve_log10"][:15]
    errs_curve: list[str] = []
    parity._check_profile_shedding_controls("test:campy", bad_campy, errs_curve)
    assert any("shedding_curve_log10" in e for e in errs_curve)
    assert any("ADV-112" in e for e in errs_curve)

    # 2. Placeholder airborne_emission_fraction on primary airborne respiratory pathogen
    bad_measles = copy.deepcopy(edison["measles_virus"])
    bad_measles["airborne_emission_fraction"] = 1e-5
    errs_air: list[str] = []
    parity._check_profile_airborne_schema("test:measles", bad_measles, errs_air)
    assert any("primary airborne respiratory" in e for e in errs_air)
    assert any("ADV-112" in e for e in errs_air)

    # 3. Clinical schema / FUT2 secretor asymmetry between active norwalk_gi and Edison norovirus_gii4
    bad_noro = copy.deepcopy(edison["norovirus_gii4"])
    bad_noro.pop("symptomatic_fraction", None)
    bad_noro["illness_probability"] = {"eta": 0.508, "gamma": 0.095}
    bad_noro["innate_nonsusceptible_fraction"] = 0.2
    bad_noro["nonsusceptible_mechanism"] = "FUT2_nonsecretor"
    errs_clin: list[str] = []
    parity._check_overlap_clinical_schema(
        "norwalk_gi", "norovirus_gii4", active["norwalk_gi"], bad_noro, errs_clin,
    )
    assert any("illness_probability" in e for e in errs_clin)
    assert any("symptomatic_fraction" in e for e in errs_clin)
    assert any("innate_nonsusceptible_fraction" in e for e in errs_clin)
    assert any("nonsusceptible_mechanism" in e for e in errs_clin)


def test_adv141_parameter_provenance_register_1to1_separation_and_runtime_parity() -> None:
    """ADV-141: register separates within_host_correlation/serial_swab_icc/ct_coupled_residual_rho with runtime parity."""
    from simulation_utils.launch_gate.tier15_anticheat import (
        audit_parameter_register_integrity,
        load_registered_parameter_rows,
    )

    audit = audit_parameter_register_integrity(REPO)
    assert audit.passed is True, audit.detail

    rows = load_registered_parameter_rows(REPO)
    sec7 = {row.tokens[0]: row for row in rows if row.section.startswith("7") and len(row.tokens) == 1}
    assert "within_host_correlation" in sec7
    assert "serial_swab_icc" in sec7
    assert "ct_coupled_residual_rho" in sec7
    assert sec7["serial_swab_icc"].retired is True
    assert sec7["within_host_correlation"].retired is False
    assert sec7["ct_coupled_residual_rho"].retired is False
    assert sec7["pcr_sensitivity_mode"].allowed_enums == frozenset({"legacy_beta_binomial", "ct_coupled_probit"})
    assert sec7["subclinical_predicate_mode"].allowed_enums == frozenset({"legacy", "clinical_only", "include_subclinical"})
