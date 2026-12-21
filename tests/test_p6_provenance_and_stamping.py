"""Regression guards for PR-C3-06 historical stamping, §3 provenance triage, and post-ADV-014 readout."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTER_PATH = REPO_ROOT / "docs" / "parameter_provenance_register.md"


def _iter_section3_ten_col_rows() -> list[tuple[int, list[str]]]:
    """Return (line_no, cells) for every 10-column table data row in §3."""
    lines = REGISTER_PATH.read_text(encoding="utf-8").splitlines()
    cur_sec = ""
    cur_sub = ""
    rows: list[tuple[int, list[str]]] = []
    for line_no, line in enumerate(lines, start=1):
        if line.startswith("#### "):
            cur_sub = line.strip()
        elif line.startswith("## ") or line.startswith("### "):
            cur_sec = line.strip()
            cur_sub = ""
        if (
            cur_sec.startswith("### 3.")
            and not cur_sub
            and cur_sec[:7] not in ("### 3.4", "### 3.5")
            and line.startswith("|")
        ):
            cells = re.split(r"(?<!\\)\|", line.strip())
            rows.append((line_no, cells))
    return rows


def test_provenance_register_has_zero_untriaged_section3_rows() -> None:
    """ADV-013: every §3.1–§3.12 10-column table row is aligned and has no L? leverage rank."""
    rows = _iter_section3_ten_col_rows()
    assert len(rows) > 100
    bad_cols = [(ln, len(cells) - 2) for ln, cells in rows if len(cells) != 12]
    assert bad_cols == [], f"Misaligned §3 table rows: {bad_cols}"
    untriaged = [
        (ln, cells[1].strip()[:60])
        for ln, cells in rows
        if cells[8].strip() == "L?"
    ]
    assert untriaged == [], f"Untriaged L? rows remain in §3: {untriaged}"


def test_provenance_register_includes_all_cycle3_knobs_and_retired_axes() -> None:
    """ADV-013 / ADV-041 / ADV-054: Cycle-3 knobs and retired dead axes are registered."""
    text = REGISTER_PATH.read_text(encoding="utf-8")
    required_entries = [
        "prevalence_scale",
        "dose_adjustment_reference",
        "crew_duty_exclusion",
        "transmission.fomite_representation",
        "transmission.fomite_area_basis",
        "transmission.fomite_touch_share",
        "transmission.sanitary_visit_mode",
        "transmission.caregiver.service.service_responder_mode",
        "hvac.filter_efficiency",
        "MERV-8",
        "symptom_withdrawal",
        "transmission.cabin_sleep_plume_share",
        "transmission.exposure_cap.enabled",
    ]
    missing = [token for token in required_entries if token not in text]
    assert missing == [], f"Missing Cycle-3 provenance register tokens: {missing}"


def test_historical_stage2a_docs_carry_pre_adv014_banners_and_explorer_badges() -> None:
    """ADV-054 / ADV-043: Stage 2A ledger and report carry top-of-page invalidation banners."""
    for rel in (
        "docs/ledger/NORO-STAGE2A-REFIT-VAL-01.md",
        "docs/norovirus/stage2a_noro_fleet_refit_and_external_validation_2026_12_17.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        top = "\n".join(text.splitlines()[:20])
        assert "HISTORICAL PRE-`ADV-014` DIAGNOSTIC" in top, f"Missing banner in {rel}"
        assert "[In-Sample Diagnostic]" in top, f"Missing Explorer provenance badge in {rel}"
        assert "ADV-054" in top


def test_contact_opp_ledgers_carry_subcritical_non_falsifying_banners() -> None:
    """ADV-041: NORO-CONTACT-OPP-01 and probe carry subcritical non-falsifying stamps."""
    for rel in (
        "docs/ledger/NORO-CONTACT-OPP-01.md",
        "docs/ledger/NORO-CONTACT-OPP-PROBE-01.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        top = "\n".join(text.splitlines()[:15])
        assert "SUBCRITICAL NON-FALSIFYING" in top, f"Missing subcritical banner in {rel}"
        assert "ADV-041" in top
        assert "0/144" in top


def test_post_adv014_readout_and_ledger_carry_sha_stamps_and_provenance_separation() -> None:
    """ADV-054 / ADV-041 / ADV-043: Readout and ledger carry commit + ENGINE_TREE_SHA256 stamps."""
    expected_tokens = [
        "bd1e65c586965818913199440795d3622234fe81",
        "40b48cdf9efab6200b93dd5b05c90b4100c5e35213a2c194cc210918dfde9c64",
        "2820b70428f2d93366b3b27644691cc5a8f5de70e36064968d7eae5e41aa84ca",
        "9e204d62ad95decd4488524a5043e1a03e9e33c2",
        "7ee7c6ee1f92c7a9e882ad761e37dc1f89495d8f9e07f97fb5a0988122d01013",
        "[In-Sample Diagnostic]",
        "[Untouched Holdout]",
        "strictly unscored",
        "cabin_sleep_plume_share",
        "0.637",
    ]
    for rel in (
        "docs/norovirus/post_adv014_noro_counterfactual_and_axis_screen_2026_12_20.md",
        "docs/ledger/NORO-POST-ADV014-COUNTERFACTUAL-01.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        missing = [tok for tok in expected_tokens if tok not in text]
        assert missing == [], f"Missing expected tokens in {rel}: {missing}"
