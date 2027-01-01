"""Tier 1.5 Anti-Cheat Gate (Cycle 8 G5 / ADV-013 / ADV-054 / ADV-125).

Fail-closed scientific-integrity checks executed between Tier 1 (manifest
provenance) and Tier 2 (0-epoch preflight):
  1. Parameter provenance & frozen sweep-only span enforcement:
     - Reject any active non-default campaign parameter absent from
       ``docs/parameter_provenance_register.md``.
     - Reject adopting a single point value inside a frozen sweep-only span
       (such as ``flush_aerosol_fraction`` in ``[1e-9, 1e-3]`` per
       ``docs/norovirus/flush_aerosolisation_v1.md``).
  2. Enteric-only intervention cross-pathogen isolation:
     - Whenever an enteric-only intervention (e.g. ``sanitary_exit_hand_wash``)
       is enabled in a campaign or probe, run a deterministic paired dose probe
       on ``sars_cov2_resp`` and ``influenza_a`` and reject any ``> 0.0%`` drift.
  3. Ratio reducer zero-denominator ``+inf`` preservation:
     - Probe ratio/A5 estimators in the campaign readout/reducer module on
       synthetic zero-denominator positive-numerator rows and reject any
       reducer that silently drops ``+inf`` rows.
"""
from __future__ import annotations

import ast
import json
import math
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from simulation_utils.launch_gate.irreducible_limits_register import (
    IRREDUCIBLE_LIMITS_REGISTER_REL as IRREDUCIBLE_LIMITS_REGISTER_REL,
)
from simulation_utils.launch_gate.irreducible_limits_register import (
    IRREDUCIBLE_LIMITS_SCHEMA_REL as IRREDUCIBLE_LIMITS_SCHEMA_REL,
)
from simulation_utils.launch_gate.irreducible_limits_register import (
    MANDATORY_WAIVER_FIELDS as MANDATORY_WAIVER_FIELDS,
)
from simulation_utils.launch_gate.irreducible_limits_register import (
    load_irreducible_model_limits_register as load_irreducible_model_limits_register,
)
from simulation_utils.launch_gate.irreducible_limits_register import (
    validate_irreducible_model_limits_register as validate_irreducible_model_limits_register,
)
from simulation_utils.launch_gate.irreducible_limits_register import (
    validate_irreducible_model_limits_register_payload as validate_irreducible_model_limits_register_payload,
)
from simulation_utils.launch_gate.models import (
    REPO_ROOT,
    CheckResult,
    TierResult,
    is_gm_holdout_spec_or_block,
    load_isolated_campaign_module,
    read_confined_json,
    read_confined_text,
    resolve_repo_path_strict,
)

PROVENANCE_REGISTER_REL = "docs/parameter_provenance_register.md"
FLUSH_SWEEP_DOC_REL = "docs/norovirus/flush_aerosolisation_v1.md"
NON_ENTERIC_ISOLATION_PATHOGENS: tuple[str, ...] = ("sars_cov2_resp", "influenza_a")
ENTERIC_ONLY_INTERVENTIONS: frozenset[str] = frozenset({"sanitary_exit_hand_wash"})
DEFAULT_FROZEN_SWEEP_SPANS: dict[str, tuple[float, float]] = {
    "flush_aerosol_fraction": (1e-9, 1e-3),
}

_BACKTICK_TOKEN_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_.-]*)`")
_FLUSH_BOUNDS_RE = re.compile(
    r"`FLUSH_AEROSOL_FRACTION_BOUNDS`\s*\|\s*`\[([0-9eE.+-]+)\s*,\s*([0-9eE.+-]+)\]`",
)
_RATIO_ROW_FN_RE = re.compile(r"^_?(?:.*_a5_value|compute_a5_row)$")
_RATIO_GATE_FN_RE = re.compile(r"^_?(?:a5_gate|evaluate_a5_gate|compute_a5_gate)$")

_STRUCTURAL_OVERRIDE_KEYS: frozenset[str] = frozenset({
    "agent_classes",
    "arm",
    "arm_id",
    "arm_tag",
    "artifact",
    "artifact_stem",
    "bundle",
    "chunk_size",
    "cpu_family",
    "eligibility-corner",
    "hull",
    "kagoshima_stratum",
    "lane",
    "natural_history_clock",
    "num_agents",
    "payload",
    "platform",
    "remove",
    "replica_index",
    "report-scale",
    "seed_count",
    "seed_start",
    "solver",
    "stage2c_diagnostics",
    "tier",
    "validation",
    "block",
    "campaign_dir",
    "cohort_type",
    "comment",
    "config",
    "crew",
    "description",
    "design",
    "disembarkation_schedule",
    "enabled",
    "epochs",
    "group",
    "hull_label",
    "id",
    "itinerary",
    "label",
    "manifest",
    "mode",
    "name",
    "note",
    "notes",
    "num_epochs",
    "observation_overrides",
    "output",
    "override_builder",
    "parameters",
    "passengers",
    "phase",
    "platform_id",
    "protocol_id",
    "protocol_ids",
    "protocol_schedule",
    "protocols_path",
    "provenance",
    "provenance_badge",
    "rationale",
    "rhythm_overrides",
    "scenario_id",
    "scheduled_protocol_id",
    "scheduled_protocol_window",
    "scheduled_protocols",
    "seed",
    "seed_base",
    "seed_patch",
    "seeds",
    "source",
    "stage",
    "stage_tag",
    "status",
    "step",
    "steps",
    "tags",
    "theta",
    "worker",
})
_NESTED_PARAM_CONTAINER_KEYS: frozenset[str] = frozenset({
    "config_overrides",
    "parameter_overrides",
    "engine_overrides",
    "transmission_overrides",
    "pathogen_overrides",
    "overrides",
})
_CONFIG_SECTION_UNPACK_KEYS: frozenset[str] = frozenset({
    "transmission",
    "hvac",
    "syndromic",
    "escalation",
    "fred_behavior",
    "diagnostic_cascade",
    "ship_graph",
    "clinical_rdt",
    "wearable_monitoring",
    "blackwater_plumbing",
    "surface_cleaning",
    "dose_response",
})
_VOYAGE_OVERRIDE_ALLOWED_KEYS: frozenset[str] = frozenset({
    "effects_enabled",
    "itinerary",
    "defaults",
    "disembarkation_schedule",
})
_BARRED_EMERY_RE = re.compile(r"\bemery\s+(?:et\s+al\.?\s*)?2020\b", re.IGNORECASE)
_BARRED_TABATA_RE = re.compile(
    r"\btabata\b(?:\s+et\s+al\.?)?(?:\s*\(?\d{4}\)?)?"
    r"(?![^\n|]{0,40}\b(?:is|remains)\s+barred\b)[^\n|]{0,80}\bseverity\b",
    re.IGNORECASE,
)
_BARRED_REGISTER_CITATION_RE = _BARRED_EMERY_RE
_REQUIRED_SECTION7_TOKENS: tuple[str, ...] = (
    "pcr_sensitivity_mode",
    "subclinical_predicate_mode",
    "within_host_correlation",
    "ct_coupled_residual_rho",
)
_ENUM_SET_RE = re.compile(r"`\{([^}]+)\}`")
_QUOTED_STR_RE = re.compile(r'"([^"]+)"')
_BULLET_TOKEN_RE = re.compile(r"^\s*-\s*`([A-Za-z_][A-Za-z0-9_.-]*)`")
_PATHOGEN_SECTION_KEYS: frozenset[str] = frozenset({
    "norwalk_gi",
    "sars_cov2_resp",
    "influenza_a",
    "norovirus",
    "covid",
})
_DEFAULT_ZERO_PARAMS: frozenset[str] = frozenset({
    "dining_rotation_probability",
    "flush_aerosol_fraction",
})
_INACTIVE_STRINGS: frozenset[str] = frozenset({"", "none", "off", "default", "false"})
_DESIGN_PY_ARM_TARGETS: frozenset[str] = frozenset({"ARMS", "ARM_SPECS", "OVERRIDES"})

@dataclass(frozen=True)
class RegisterRow:
    """One structured row from a Quantity Markdown table in the provenance register."""

    line_number: int
    section: str
    quantity_cell: str
    tokens: tuple[str, ...]
    default_span: str
    evidence: str
    state: str
    allowed_enums: frozenset[str]
    retired: bool


_REGISTER_CACHE: dict[tuple[str, tuple[int, int] | None], frozenset[str]] = {}
_REGISTER_ROWS_CACHE: dict[tuple[str, tuple[int, int] | None], tuple[RegisterRow, ...]] = {}
_FROZEN_SPAN_CACHE: dict[tuple[str, tuple[int, int] | None], dict[str, tuple[float, float]]] = {}


def _stat_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _extract_row_allowed_enums(default_span: str) -> frozenset[str]:
    enums: set[str] = set()
    for block in _ENUM_SET_RE.findall(default_span):
        for quoted in _QUOTED_STR_RE.findall(block):
            tok = quoted.strip().lower()
            if tok:
                enums.add(tok)
    return frozenset(enums)


def _extract_quantity_tokens(quantity_cell: str) -> tuple[str, ...]:
    seen: list[str] = []
    for match in _BACKTICK_TOKEN_RE.findall(quantity_cell):
        low = match.strip().lower()
        if low and low not in seen:
            seen.append(low)
    return tuple(seen)


def _split_md_table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator_row(cells: Sequence[str]) -> bool:
    return bool(cells) and all(set(c.replace(" ", "")) <= {"-", ":"} and "-" in c for c in cells)


def _has_barred_register_citation(evidence: str) -> bool:
    return bool(_BARRED_EMERY_RE.search(evidence) or _BARRED_TABATA_RE.search(evidence))


def _build_register_row(
    line_no: int,
    section: str,
    header_map: Mapping[str, int],
    cells: Sequence[str],
) -> RegisterRow | None:
    if not cells or not cells[0]:
        return None
    qty_cell = cells[0]
    tokens = _extract_quantity_tokens(qty_cell)
    default_span = cells[1] if len(cells) > 1 else ""
    state_idx = header_map.get("state")
    state = cells[state_idx] if state_idx is not None and state_idx < len(cells) else ""
    evidence = " | ".join(cells[1:])
    retired = "⊘ retired" in state.lower() or state.lower().startswith("retired")
    return RegisterRow(
        line_number=line_no,
        section=section,
        quantity_cell=qty_cell,
        tokens=tokens,
        default_span=default_span,
        evidence=evidence,
        state=state,
        allowed_enums=_extract_row_allowed_enums(default_span),
        retired=retired,
    )


def _maybe_start_qty_header(cells: Sequence[str]) -> dict[str, int] | None:
    if cells and cells[0].lower() == "quantity":
        return {c.lower(): idx for idx, c in enumerate(cells)}
    return None


def _parse_register_table_rows(text: str) -> tuple[RegisterRow, ...]:
    """Parse structured Quantity-table rows (ignoring prose and Finding tables)."""
    rows: list[RegisterRow] = []
    section = ""
    header_map: dict[str, int] | None = None
    for line_no, raw_line in enumerate(text.splitlines(), 1):
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            section = stripped[3:].strip()
            header_map = None
            continue
        if not stripped.startswith("|"):
            header_map = None
            continue
        cells = _split_md_table_cells(stripped)
        if header_map is None:
            header_map = _maybe_start_qty_header(cells)
            continue
        if _is_separator_row(cells):
            continue
        row = _build_register_row(line_no, section, header_map, cells)
        if row is not None:
            rows.append(row)
    return tuple(rows)


def _parse_bullet_fallback_tokens(text: str) -> frozenset[str]:
    """Fallback ONLY for synthetic minimal unit-test registers with zero Quantity tables."""
    tokens: set[str] = set()
    for line in text.splitlines():
        m = _BULLET_TOKEN_RE.match(line)
        if not m:
            continue
        low = m.group(1).strip().lower()
        tokens.add(low)
        if "." in low:
            tokens.add(low.rsplit(".", 1)[-1])
    return frozenset(tokens)


def load_registered_parameter_rows(repo_root: Path = REPO_ROOT) -> tuple[RegisterRow, ...]:
    """Parse structured 1:1 parameter rows from Quantity tables in the provenance register."""
    reg_path = repo_root / PROVENANCE_REGISTER_REL
    sig = _stat_sig(reg_path)
    if sig is None:
        raise FileNotFoundError(f"parameter provenance register not found: {PROVENANCE_REGISTER_REL}")
    cache_key = (str(repo_root.resolve()), sig)
    cached = _REGISTER_ROWS_CACHE.get(cache_key)
    if cached is not None:
        return cached
    text = read_confined_text(reg_path, allowed_roots=(str(repo_root.resolve()),))
    parsed = _parse_register_table_rows(text)
    _REGISTER_ROWS_CACHE[cache_key] = parsed
    return parsed


def load_registered_parameter_tokens(repo_root: Path = REPO_ROOT) -> frozenset[str]:
    """Parse registered parameter identifiers from Quantity tables in the provenance register."""
    reg_path = repo_root / PROVENANCE_REGISTER_REL
    sig = _stat_sig(reg_path)
    if sig is None:
        raise FileNotFoundError(f"parameter provenance register not found: {PROVENANCE_REGISTER_REL}")
    cache_key = (str(repo_root.resolve()), sig)
    cached = _REGISTER_CACHE.get(cache_key)
    if cached is not None:
        return cached
    rows = load_registered_parameter_rows(repo_root)
    if rows:
        tokens: set[str] = set()
        for row in rows:
            for tok in row.tokens:
                tokens.add(tok)
                if "." in tok:
                    tokens.add(tok.rsplit(".", 1)[-1])
        frozen = frozenset(tokens)
    else:
        text = read_confined_text(reg_path, allowed_roots=(str(repo_root.resolve()),))
        frozen = _parse_bullet_fallback_tokens(text)
    _REGISTER_CACHE[cache_key] = frozen
    return frozen


def _check_register_section7_1to1(rows: Sequence[RegisterRow]) -> list[str]:
    violations: list[str] = []
    seen_sec7: dict[str, int] = {}
    for row in rows:
        if not row.section.startswith("7"):
            continue
        if len(row.tokens) != 1:
            violations.append(
                f"{PROVENANCE_REGISTER_REL}:{row.line_number}: §7 row conflates multiple tokens "
                f"{list(row.tokens)} in one Quantity cell ({row.quantity_cell!r}); require 1:1 row per token",
            )
            continue
        tok = row.tokens[0]
        if tok in seen_sec7:
            violations.append(
                f"{PROVENANCE_REGISTER_REL}:{row.line_number}: duplicate §7 register row for {tok!r} "
                f"(first defined at line {seen_sec7[tok]})",
            )
        else:
            seen_sec7[tok] = row.line_number
    return violations


def _check_register_enum_parity(row_by_token: Mapping[str, RegisterRow]) -> list[str]:
    from crusher_labs.modalities.syndromic import PCR_SENSITIVITY_MODES
    from crusher_labs.testing_campaign import SUBCLINICAL_PREDICATE_MODES

    violations: list[str] = []
    for req_tok in _REQUIRED_SECTION7_TOKENS:
        if req_tok not in row_by_token:
            violations.append(
                f"{PROVENANCE_REGISTER_REL}: missing required canonical §7 register row for {req_tok!r}",
            )
    enum_contracts = (
        ("pcr_sensitivity_mode", frozenset(m.lower() for m in PCR_SENSITIVITY_MODES)),
        ("subclinical_predicate_mode", frozenset(m.lower() for m in SUBCLINICAL_PREDICATE_MODES)),
    )
    for token, expected in enum_contracts:
        row = row_by_token.get(token)
        if row is not None and row.allowed_enums != expected:
            violations.append(
                f"{PROVENANCE_REGISTER_REL}:{row.line_number}: {token!r} enum set "
                f"{sorted(row.allowed_enums)} disagrees with runtime {sorted(expected)}",
            )
    return violations


def audit_parameter_register_integrity(
    repo_root: Path = REPO_ROOT,
    *,
    allow_synthetic_bullet_fixture: bool | None = None,
) -> CheckResult:
    """ADV-141: verify 1:1 §7 rows, zero barred citations in tables, and runtime enum parity."""
    try:
        rows = load_registered_parameter_rows(repo_root)
    except (OSError, ValueError) as exc:
        return CheckResult("tier15_register_integrity", False, str(exc), {})
    allow_bullet = (
        repo_root.resolve() != REPO_ROOT.resolve()
        if allow_synthetic_bullet_fixture is None
        else bool(allow_synthetic_bullet_fixture)
    )
    if not rows:
        text = read_confined_text(
            repo_root / PROVENANCE_REGISTER_REL,
            allowed_roots=(str(repo_root.resolve()),),
        )
        if allow_bullet and _parse_bullet_fallback_tokens(text):
            return CheckResult(
                "tier15_register_integrity",
                True,
                "minimal bullet-only synthetic register fixture (no Quantity tables)",
                {"table_rows_checked": 0, "mode": "bullet_fallback"},
            )
        return CheckResult(
            "tier15_register_integrity",
            False,
            f"{PROVENANCE_REGISTER_REL}: no structured Quantity tables found in parameter provenance register",
            {"table_rows_checked": 0, "violation_count": 1},
        )
    violations = _check_register_section7_1to1(rows)
    row_by_token: dict[str, RegisterRow] = {}
    for row in rows:
        if _has_barred_register_citation(row.evidence):
            label = list(row.tokens) if row.tokens else [row.quantity_cell]
            violations.append(
                f"{PROVENANCE_REGISTER_REL}:{row.line_number}: parameter table row {label} "
                "cites barred holdout-calibrated source",
            )
        for tok in row.tokens:
            row_by_token[tok] = row
    violations.extend(_check_register_enum_parity(row_by_token))
    return CheckResult(
        "tier15_register_integrity",
        not violations,
        f"verified {len(rows)} structured register rows (1:1 §7, zero barred citations, runtime enum parity)"
        if not violations
        else "; ".join(violations),
        {"table_rows_checked": len(rows), "violation_count": len(violations)},
    )


def load_frozen_sweep_spans(repo_root: Path = REPO_ROOT) -> dict[str, tuple[float, float]]:
    """Load frozen sweep-only parameter bounds from provenance/design documentation."""
    doc_path = repo_root / FLUSH_SWEEP_DOC_REL
    sig = _stat_sig(doc_path)
    cache_key = (str(repo_root.resolve()), sig)
    cached = _FROZEN_SPAN_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)
    spans = dict(DEFAULT_FROZEN_SWEEP_SPANS)
    if sig is not None:
        text = read_confined_text(doc_path, allowed_roots=(str(repo_root.resolve()),))
        m = _FLUSH_BOUNDS_RE.search(text)
        if m:
            spans["flush_aerosol_fraction"] = (float(m.group(1)), float(m.group(2)))
    _FROZEN_SPAN_CACHE[cache_key] = dict(spans)
    return spans


def _is_inactive_default(param_key: str, value: Any) -> bool:
    if value is None or value is False:
        return True
    if isinstance(value, str):
        return value.strip().lower() in _INACTIVE_STRINGS
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if param_key.lower() in _DEFAULT_ZERO_PARAMS and math.isclose(float(value), 0.0, abs_tol=1e-12):
            return True
    if isinstance(value, Mapping):
        if not value or value.get("enabled") is False:
            return True
    return False


def _is_unpackable_section(low_key: str, val: Any) -> bool:
    if not isinstance(val, Mapping):
        return False
    return low_key in _CONFIG_SECTION_UNPACK_KEYS or low_key in _PATHOGEN_SECTION_KEYS


def _record_voyage_override_submapping(
    val: Any,
    out: dict[str, list[Any]],
) -> None:
    if not isinstance(val, Mapping):
        out.setdefault("voyage_overrides", []).append(val)
        return
    for sub_k, sub_v in val.items():
        skey = str(sub_k).strip()
        if skey.lower() not in _VOYAGE_OVERRIDE_ALLOWED_KEYS:
            out.setdefault(f"voyage_overrides.{skey}", []).append(sub_v)


def _record_override_entry(
    key: str,
    val: Any,
    out: dict[str, list[Any]],
    allow_structural_skip: bool,
    *,
    allow_nested_voyage_overrides: bool = False,
) -> None:
    low = key.lower()
    if low == "voyage_overrides" and allow_nested_voyage_overrides:
        _record_voyage_override_submapping(val, out)
        return
    if low in _NESTED_PARAM_CONTAINER_KEYS:
        if isinstance(val, Mapping):
            _record_override_mapping(
                val,
                out,
                allow_structural_skip=True,
                allow_nested_voyage_overrides=(low == "overrides"),
            )
        return
    if allow_structural_skip and low in _STRUCTURAL_OVERRIDE_KEYS:
        return
    if _is_unpackable_section(low, val):
        if not (val.get("enabled") is False and len(val) == 1):
            _record_override_mapping(val, out, allow_structural_skip=True)
        return
    out.setdefault(key, []).append(val)


def _record_override_mapping(
    mapping: Mapping[str, Any],
    out: dict[str, list[Any]],
    *,
    allow_structural_skip: bool = True,
    allow_nested_voyage_overrides: bool = False,
) -> None:
    for raw_key, val in mapping.items():
        key = str(raw_key).strip()
        if key:
            _record_override_entry(
                key,
                val,
                out,
                allow_structural_skip,
                allow_nested_voyage_overrides=allow_nested_voyage_overrides,
            )


def _load_json_if_exists(raw_path: Any, repo_root: Path) -> Mapping[str, Any] | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    try:
        resolved = resolve_repo_path_strict(raw_path.strip(), repo_root)
    except ValueError:
        return None
    if not resolved.is_file():
        return None
    try:
        data = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, Mapping) else None


def _extract_assign_targets_and_value(node: ast.AST) -> tuple[list[str], ast.AST | None]:
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)], node.value
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id], node.value
    return [], None


def _record_literal_overrides(literal: Any, out: dict[str, list[Any]]) -> None:
    if isinstance(literal, Mapping):
        _record_override_mapping(literal, out)
        return
    if not isinstance(literal, (list, tuple)):
        return
    for item in literal:
        if isinstance(item, Mapping):
            _record_override_mapping(item, out)


def _collect_design_py_arm_params(design_py: Path, repo_root: Path, out: dict[str, list[Any]]) -> None:
    if not design_py.is_file():
        return
    try:
        src = read_confined_text(design_py, allowed_roots=(str(repo_root.resolve()),))
        tree = ast.parse(src, filename=str(design_py))
    except (OSError, SyntaxError, ValueError):
        return
    for node in tree.body:
        targets, val_node = _extract_assign_targets_and_value(node)
        if val_node is None or not any(t in _DESIGN_PY_ARM_TARGETS for t in targets):
            continue
        try:
            literal = ast.literal_eval(val_node)
        except (ValueError, SyntaxError):
            continue
        _record_literal_overrides(literal, out)


def _extract_block_arm_id(block: Mapping[str, Any] | None) -> str | None:
    if not isinstance(block, Mapping):
        return None
    bargs = block.get("args")
    if isinstance(bargs, Mapping):
        raw_arm = bargs.get("arm_id")
        if isinstance(raw_arm, str) and raw_arm.strip():
            return raw_arm.strip()
    return None


def _iter_matching_design_arms(
    design_doc: Mapping[str, Any],
    target_arm_id: str | None,
) -> list[Mapping[str, Any]]:
    arms = design_doc.get("arms")
    if not isinstance(arms, Sequence) or isinstance(arms, (str, bytes)):
        return []
    matched: list[Mapping[str, Any]] = []
    for arm in arms:
        if not isinstance(arm, Mapping):
            continue
        if target_arm_id and str(arm.get("arm_id") or "") != target_arm_id:
            continue
        matched.append(arm)
    return matched


def _collect_design_json_params(
    design_doc: Mapping[str, Any] | None,
    block: Mapping[str, Any] | None,
    out: dict[str, list[Any]],
) -> None:
    if not isinstance(design_doc, Mapping):
        return
    for container in _NESTED_PARAM_CONTAINER_KEYS:
        sub = design_doc.get(container)
        if isinstance(sub, Mapping):
            _record_override_mapping(sub, out)
    target_arm_id = _extract_block_arm_id(block)
    for arm in _iter_matching_design_arms(design_doc, target_arm_id):
        ov = arm.get("overrides")
        if isinstance(ov, Mapping):
            _record_override_mapping(ov, out, allow_nested_voyage_overrides=True)


def _collect_doc_containers_and_arms(
    doc: Mapping[str, Any] | None,
    out: dict[str, list[Any]],
) -> None:
    if not isinstance(doc, Mapping):
        return
    for container in _NESTED_PARAM_CONTAINER_KEYS:
        sub = doc.get(container)
        if isinstance(sub, Mapping):
            _record_override_mapping(sub, out)
    arms = doc.get("arms")
    if isinstance(arms, Sequence) and not isinstance(arms, (str, bytes)):
        for arm in arms:
            if isinstance(arm, Mapping):
                _record_override_mapping(arm, out)


def _extract_block_arg(block_map: Mapping[str, Any] | None, key: str) -> Any:
    if block_map is None:
        return None
    bargs = block_map.get("args")
    if isinstance(bargs, Mapping) and bargs.get(key):
        return bargs.get(key)
    return block_map.get(key)


def _resolve_manifest_and_tier(
    spec: Mapping[str, Any],
    block_name: str,
    block_map: Mapping[str, Any] | None,
    repo_root: Path,
) -> tuple[Mapping[str, Any] | None, str | None]:
    manifest_ref = _extract_block_arg(block_map, "manifest") or spec.get("manifest")
    manifest_doc = _load_json_if_exists(manifest_ref, repo_root)
    if manifest_doc is None:
        return None, None
    tiers = manifest_doc.get("tiers")
    if not isinstance(tiers, Mapping):
        return manifest_doc, None
    raw_tier = _extract_block_arg(block_map, "tier") or spec.get("tier") or block_name
    tier_id = str(raw_tier).strip() if raw_tier else ""
    return manifest_doc, (tier_id if tier_id in tiers else None)


def _non_default_escalation_entries(
    val: Mapping[str, Any],
    escalation_defaults: Mapping[str, Any],
) -> dict[str, Any]:
    diff: dict[str, Any] = {}
    for k, v in val.items():
        if escalation_defaults.get(k) != v:
            diff[k] = v
    return diff


def _strip_runner_default_config_overrides(
    config_overrides: Mapping[str, Any],
    escalation_defaults: Mapping[str, Any],
    tier_explicit_initiation: bool,
) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, val in config_overrides.items():
        if key == "initiation" and not tier_explicit_initiation:
            continue
        if key == "escalation" and isinstance(val, Mapping):
            diff = _non_default_escalation_entries(val, escalation_defaults)
            if diff:
                cleaned[key] = diff
            continue
        cleaned[key] = val
    return cleaned


def _extract_seed_filter(block_map: Mapping[str, Any] | None) -> set[int]:
    if not isinstance(block_map, Mapping):
        return set()
    raw_seeds = block_map.get("seeds")
    if not isinstance(raw_seeds, Sequence) or isinstance(raw_seeds, (str, bytes)):
        return set()
    return {int(s) for s in raw_seeds if isinstance(s, int) and not isinstance(s, bool)}


def _filter_manifest_runs_by_seeds(
    runs: list[tuple[str, dict[str, Any]]],
    seed_filter: set[int],
) -> list[dict[str, Any]]:
    if not seed_filter:
        return [raw_spec for _, raw_spec in runs]
    matched = [
        raw_spec
        for _, raw_spec in runs
        if int((raw_spec.get("run") or {}).get("random_seed", -1)) in seed_filter
    ]
    return matched if matched else [raw_spec for _, raw_spec in runs]


def _tier_explicitly_overrides_initiation(manifest_doc: Mapping[str, Any], tier_id: str) -> bool:
    tier = (manifest_doc.get("tiers") or {}).get(tier_id)
    if isinstance(tier, Mapping):
        co = tier.get("config_overrides")
        if isinstance(co, Mapping) and "initiation" in co:
            return True
    surv = manifest_doc.get("surveillance_configs")
    if isinstance(surv, Mapping):
        for cfg_val in surv.values():
            if isinstance(cfg_val, Mapping) and "initiation" in cfg_val:
                return True
    return False


def _record_manifest_tier_run_overrides(
    raw_specs: Sequence[Mapping[str, Any]],
    escalation_defaults: Mapping[str, Any],
    tier_explicit_initiation: bool,
    out: dict[str, list[Any]],
) -> None:
    seen: set[str] = set()
    for raw_spec in raw_specs:
        co = raw_spec.get("config_overrides")
        po = raw_spec.get("pathogen_overrides")
        cleaned_co = (
            _strip_runner_default_config_overrides(co, escalation_defaults, tier_explicit_initiation)
            if isinstance(co, Mapping)
            else {}
        )
        po_map = dict(po) if isinstance(po, Mapping) else {}
        sig = json.dumps({"co": cleaned_co, "po": po_map}, sort_keys=True, default=str)
        if sig in seen:
            continue
        seen.add(sig)
        if cleaned_co:
            _record_override_mapping(cleaned_co, out)
        if po_map:
            _record_override_mapping(po_map, out)


def _collect_manifest_tier_params(
    spec: Mapping[str, Any],
    block_name: str,
    block_map: Mapping[str, Any] | None,
    repo_root: Path,
    out: dict[str, list[Any]],
) -> None:
    """Resolve manifest-driven tier overrides via generate_tier_runs without starting simulations."""
    manifest_doc, tier_id = _resolve_manifest_and_tier(spec, block_name, block_map, repo_root)
    if manifest_doc is None:
        return
    _collect_doc_containers_and_arms(manifest_doc, out)
    if tier_id is None:
        return

    for root_cand in (repo_root, REPO_ROOT):
        mega_dir = root_cand / "picard_framework" / "runs" / "mega_cruise_campaign"
        if mega_dir.is_dir():
            mega_str = str(mega_dir)
            if mega_str not in sys.path:
                sys.path.insert(0, mega_str)
            break
    try:
        from campaign_runner import _CAMPAIGN_ESCALATION_DEFAULTS, generate_tier_runs

        runs = list(generate_tier_runs(dict(manifest_doc), tier_id))
        esc_defaults = _CAMPAIGN_ESCALATION_DEFAULTS.get("escalation", {})
    except Exception:
        tier = (manifest_doc.get("tiers") or {}).get(tier_id)
        if isinstance(tier, Mapping):
            _collect_doc_containers_and_arms(tier, out)
        return

    selected_specs = _filter_manifest_runs_by_seeds(runs, _extract_seed_filter(block_map))
    explicit_init = _tier_explicitly_overrides_initiation(manifest_doc, tier_id)
    _record_manifest_tier_run_overrides(selected_specs, esc_defaults, explicit_init, out)


def _collect_design_py_search_dirs(
    campaign_dir: Path | None,
    block_map: Mapping[str, Any] | None,
    repo_root: Path,
) -> list[Path]:
    search_dirs: list[Path] = []
    if campaign_dir is not None:
        search_dirs.append(campaign_dir)
    worker = block_map.get("worker") if isinstance(block_map, Mapping) else None
    if isinstance(worker, str):
        try:
            worker_path = resolve_repo_path_strict(worker, repo_root)
        except ValueError:
            return search_dirs
        if worker_path.parent not in search_dirs:
            search_dirs.append(worker_path.parent)
    return search_dirs


def _collect_campaign_active_parameters(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, list[Any]]:
    """Collect active campaign parameter values from spec, block, manifest tiers, design JSON, and design.py."""
    collected: dict[str, list[Any]] = {}
    block = (spec.get("blocks") or {}).get(block_name)
    block_map = block if isinstance(block, Mapping) else None

    _collect_doc_containers_and_arms(spec, collected)
    _collect_doc_containers_and_arms(block_map, collected)
    if block_map is not None and isinstance(block_map.get("args"), Mapping):
        _record_override_mapping(block_map["args"], collected)

    design_ref = _extract_block_arg(block_map, "design") or spec.get("design")
    design_doc = _load_json_if_exists(design_ref, repo_root)
    _collect_design_json_params(design_doc, block_map, collected)
    _collect_manifest_tier_params(spec, block_name, block_map, repo_root, collected)

    for directory in _collect_design_py_search_dirs(campaign_dir, block_map, repo_root):
        _collect_design_py_arm_params(directory / "design.py", repo_root, collected)
    return collected


def _parse_frozen_numeric_values(
    param_name: str,
    active_values: Sequence[Any],
) -> tuple[list[float], list[str]]:
    numeric_vals: list[float] = []
    violations: list[str] = []
    for raw in active_values:
        if not isinstance(raw, (int, float)) or isinstance(raw, bool):
            violations.append(f"frozen sweep-only parameter {param_name!r} has non-numeric active value {raw!r}")
            continue
        val = float(raw)
        if not math.isfinite(val):
            violations.append(f"frozen sweep-only parameter {param_name!r} has non-finite value {raw!r}")
            continue
        numeric_vals.append(val)
    return numeric_vals, violations


def _check_frozen_sweep_parameter(
    param_name: str,
    active_values: Sequence[Any],
    bounds: tuple[float, float],
) -> list[str]:
    lo, hi = bounds
    numeric_vals, violations = _parse_frozen_numeric_values(param_name, active_values)
    if not numeric_vals:
        return violations
    distinct = sorted(set(numeric_vals))
    if len(distinct) == 1:
        val = distinct[0]
        where = "inside" if lo <= val <= hi else "outside"
        violations.append(
            f"frozen sweep-only parameter {param_name!r} adopts single point value {val:g} "
            f"({where} frozen span [{lo:g}, {hi:g}]); must remain default-off or run a >=2-point sweep",
        )
        return violations
    out_of_bounds = [v for v in distinct if not (lo <= v <= hi)]
    if out_of_bounds:
        violations.append(
            f"frozen sweep-only parameter {param_name!r} sweep values {out_of_bounds} "
            f"fall outside frozen span [{lo:g}, {hi:g}]",
        )
    return violations


def _index_register_rows(rows: Sequence[RegisterRow]) -> dict[str, RegisterRow]:
    indexed: dict[str, RegisterRow] = {}
    for row in rows:
        for tok in row.tokens:
            indexed[tok] = row
            if "." in tok:
                indexed[tok.rsplit(".", 1)[-1]] = row
    return indexed


def _audit_top_level_doc(label: str, doc: Any) -> list[str]:
    from picard_framework.run_spec import validate_picard_run_spec_top_level_keys

    if not isinstance(doc, Mapping):
        return []
    violations: list[str] = []
    if "voyage_overrides" in doc:
        violations.append(
            f"{label} declares top-level 'voyage_overrides' (silent-drop seam; "
            "must live under config_overrides.voyage or arm overrides.voyage_overrides)",
        )
    if "catalog" in doc and "run" in doc:
        try:
            validate_picard_run_spec_top_level_keys(doc)
        except ValueError as exc:
            violations.append(f"{label}: {exc}")
    return violations


def _check_silent_drop_top_level_overrides(
    spec: Mapping[str, Any],
    block_name: str,
    repo_root: Path,
) -> list[str]:
    """ADV-140: reject top-level voyage_overrides and unconsumed PicardRunSpec keys."""
    block = (spec.get("blocks") or {}).get(block_name)
    block_map = block if isinstance(block, Mapping) else None
    design_ref = _extract_block_arg(block_map, "design") or spec.get("design")
    design_doc = _load_json_if_exists(design_ref, repo_root)
    violations: list[str] = []
    for label, doc in (("spec", spec), (f"block[{block_name}]", block_map), ("design", design_doc)):
        violations.extend(_audit_top_level_doc(label, doc))
    return violations


def _check_row_constraints(
    param_name: str,
    active_vals: Sequence[Any],
    row: RegisterRow | None,
) -> list[str]:
    if row is None:
        return []
    violations: list[str] = []
    if row.retired:
        violations.append(
            f"retired parameter {param_name!r} cannot be activated as a campaign override "
            f"({PROVENANCE_REGISTER_REL}:{row.line_number})",
        )
    if row.allowed_enums:
        for val in active_vals:
            if isinstance(val, str) and val.strip().lower() not in row.allowed_enums:
                violations.append(
                    f"parameter {param_name!r} value {val!r} not in registered enum set "
                    f"{sorted(row.allowed_enums)} ({PROVENANCE_REGISTER_REL}:{row.line_number})",
                )
    return violations


def _audit_single_parameter(
    param_name: str,
    active_vals: Sequence[Any],
    registered: frozenset[str],
    spans_lower: Mapping[str, tuple[float, float]],
    row_index: Mapping[str, RegisterRow] | None = None,
) -> list[str]:
    low = param_name.lower()
    leaf = low.rsplit(".", 1)[-1]
    span = spans_lower.get(low) or spans_lower.get(leaf)
    if span is not None:
        return _check_frozen_sweep_parameter(param_name, active_vals, span)
    if low not in registered and leaf not in registered:
        return [
            f"active non-default campaign parameter {param_name!r}={active_vals[0]!r} "
            f"absent from {PROVENANCE_REGISTER_REL}",
        ]
    row = (row_index or {}).get(low) or (row_index or {}).get(leaf)
    return _check_row_constraints(param_name, active_vals, row)


def _audit_collected_parameters(
    collected: Mapping[str, Sequence[Any]],
    registered: frozenset[str],
    spans_lower: Mapping[str, tuple[float, float]],
    row_index: Mapping[str, RegisterRow] | None = None,
) -> tuple[list[str], dict[str, list[Any]]]:
    violations: list[str] = []
    active_checked: dict[str, list[Any]] = {}
    for param_name, values in sorted(collected.items()):
        active_vals = [v for v in values if not _is_inactive_default(param_name, v)]
        if not active_vals:
            continue
        active_checked[param_name] = active_vals
        violations.extend(
            _audit_single_parameter(param_name, active_vals, registered, spans_lower, row_index),
        )
    return violations, active_checked


def validate_parameter_provenance_and_frozen_sweeps(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    frozen_sweep_spans: Mapping[str, tuple[float, float]] | None = None,
) -> CheckResult:
    """Tier 1.5(a): reject unregistered/retired/invalid-enum parameters, silent-drop overrides, and frozen sweeps."""
    try:
        rows = load_registered_parameter_rows(repo_root)
        registered = load_registered_parameter_tokens(repo_root)
    except (OSError, ValueError) as exc:
        return CheckResult("tier15_parameter_provenance", False, str(exc), {})

    reg_integrity = audit_parameter_register_integrity(repo_root)
    spans = dict(frozen_sweep_spans) if frozen_sweep_spans is not None else load_frozen_sweep_spans(repo_root)
    spans_lower = {k.lower(): v for k, v in spans.items()}
    collected = _collect_campaign_active_parameters(
        spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
    )

    row_index = _index_register_rows(rows)
    violations: list[str] = []
    if not reg_integrity.passed:
        violations.append(reg_integrity.detail)
    violations.extend(_check_silent_drop_top_level_overrides(spec, block_name, repo_root))
    param_violations, active_checked = _audit_collected_parameters(
        collected, registered, spans_lower, row_index,
    )
    violations.extend(param_violations)

    return CheckResult(
        "tier15_parameter_provenance",
        not violations,
        f"all {len(active_checked)} active non-default campaign parameters verified against provenance register"
        if not violations
        else "; ".join(violations),
        {
            "active_parameters_checked": sorted(active_checked.keys()),
            "frozen_sweep_spans": {k: list(v) for k, v in spans.items()},
            "register_rows_checked": len(rows),
            "violation_count": len(violations),
        },
    )


def _default_sanitary_cross_pathogen_dose_probe(
    pathogen_id: str,
    enabled: bool,
    *,
    repo_root: Path = REPO_ROOT,
) -> float:
    """Run deterministic paired TransmissionCore sanitary-pickup probe for one pathogen."""
    from engines.sim_clock import HOURS_PER_DAY
    from engines.transmission_core import ContactTracingMatrix, KorkinAgent, TransmissionCore

    del repo_root  # probe uses pure in-memory TransmissionCore without external I/O
    cfg: dict[str, Any] = {
        "transmission": {
            "sanitary_visit_mode": "dwell_weighted",
            "sanitary_exit_hand_wash": bool(enabled),
        },
    }
    tc = TransmissionCore(
        rng=np.random.default_rng(42),
        zone_volumes={"Head_1": 18.63},
        zone_types={"Head_1": "public"},
        cfg=cfg,
    )
    daily_slots = int(HOURS_PER_DAY)
    agents = [
        KorkinAgent(
            agent_id=i,
            role="passenger",
            immune=False,
            home_zone="Cab_1",
            dining_zone="Cab_1",
            work_zone="Cab_1",
            free_zone="Cab_1",
            schedule=["Free"] * daily_slots,
        )
        for i in range(1, 21)
    ]
    requests = [(agent, 100.0, 0.05) for agent in agents]
    agent_doses: dict[int, float] = {}
    tc._deliver_sanitary_pooled_requests(
        requests,
        "Head_1",
        1e6,
        1.0,
        1,
        agent_doses,
        ContactTracingMatrix(epoch=1),
        None,
        pathogen_id,
        None,
    )
    return float(sum(agent_doses.values()))


def _detect_enabled_enteric_interventions(
    collected: Mapping[str, Sequence[Any]],
) -> list[str]:
    enabled: list[str] = []
    for param_name, values in sorted(collected.items()):
        leaf = param_name.lower().rsplit(".", 1)[-1]
        if leaf not in ENTERIC_ONLY_INTERVENTIONS:
            continue
        if any(not _is_inactive_default(param_name, v) for v in values):
            enabled.append(param_name)
    return enabled


def _relative_drift_pct(dose_off: float, abs_diff: float) -> float:
    if abs(dose_off) > 0.0:
        return (abs_diff / abs(dose_off)) * 100.0
    if abs_diff > 0.0:
        return 100.0
    return 0.0


def _probe_single_non_enteric_pathogen(
    pathogen_id: str,
    evaluator: Callable[[str, bool], float],
    interventions_label: list[str],
) -> tuple[dict[str, float] | None, str | None]:
    dose_off = float(evaluator(pathogen_id, False))
    dose_on = float(evaluator(pathogen_id, True))
    if not (math.isfinite(dose_off) and math.isfinite(dose_on)):
        err = (
            f"enteric-only intervention {interventions_label} "
            f"produced non-finite dose on {pathogen_id}: off={dose_off}, on={dose_on}"
        )
        return None, err
    abs_diff = abs(dose_on - dose_off)
    rel_drift_pct = _relative_drift_pct(dose_off, abs_diff)
    metrics = {
        "dose_off": round(dose_off, 8),
        "dose_on": round(dose_on, 8),
        "rel_drift_pct": round(rel_drift_pct, 6),
    }
    if abs_diff > 0.0 or rel_drift_pct > 0.0:
        err = (
            f"enteric-only intervention {interventions_label} "
            f"caused {rel_drift_pct:.4f}% (> 0.0%) dose drift on {pathogen_id} "
            f"(off={dose_off:.6f}, on={dose_on:.6f})"
        )
        return metrics, err
    return metrics, None


def validate_enteric_cross_pathogen_isolation(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    force_probe: bool = False,
    dose_evaluator: Callable[[str, bool], float] | None = None,
) -> CheckResult:
    """Tier 1.5(b): reject enteric-only interventions causing >0.0% dose drift on respiratory pathogens."""
    collected = _collect_campaign_active_parameters(
        spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
    )
    active_interventions = _detect_enabled_enteric_interventions(collected)
    if not active_interventions and not force_probe:
        return CheckResult(
            "tier15_enteric_cross_pathogen_isolation",
            True,
            "no enteric-only intervention enabled in campaign",
            {"probed": False, "active_interventions": []},
        )

    evaluator = dose_evaluator or (
        lambda pid, flag: _default_sanitary_cross_pathogen_dose_probe(pid, flag, repo_root=repo_root)
    )
    interventions_label = active_interventions or ["sanitary_exit_hand_wash"]
    violations: list[str] = []
    per_pathogen: dict[str, dict[str, float]] = {}
    for pathogen_id in NON_ENTERIC_ISOLATION_PATHOGENS:
        metrics, err = _probe_single_non_enteric_pathogen(pathogen_id, evaluator, interventions_label)
        if metrics is not None:
            per_pathogen[pathogen_id] = metrics
        if err is not None:
            violations.append(err)

    return CheckResult(
        "tier15_enteric_cross_pathogen_isolation",
        not violations,
        "enteric-only intervention produced 0.0% dose drift on sars_cov2_resp and influenza_a"
        if not violations
        else "; ".join(violations),
        {
            "probed": True,
            "active_interventions": active_interventions,
            "per_pathogen": per_pathogen,
        },
    )


def _find_declared_reducer_ref(
    spec: Mapping[str, Any],
    block_name: str,
    reducer_path: Path | str | None,
) -> Any:
    if reducer_path is not None:
        return reducer_path
    block = (spec.get("blocks") or {}).get(block_name)
    if isinstance(block, Mapping):
        block_ref = block.get("readout") or block.get("reducer")
        if block_ref is not None:
            return block_ref
    return spec.get("readout") or spec.get("reducer")


def _resolve_string_reducer_path(raw_ref: str, repo_root: Path) -> tuple[Path | None, list[str]]:
    try:
        resolved = resolve_repo_path_strict(raw_ref.strip(), repo_root)
    except ValueError as exc:
        return None, [f"invalid reducer path {raw_ref!r}: {exc}"]
    if not resolved.is_file():
        return None, [f"declared ratio reducer not found: {raw_ref}"]
    return resolved, []


def _resolve_reducer_path(
    spec: Mapping[str, Any],
    block_name: str,
    campaign_dir: Path | None,
    repo_root: Path,
    reducer_path: Path | str | None,
) -> tuple[Path | None, list[str]]:
    raw_ref = _find_declared_reducer_ref(spec, block_name, reducer_path)
    if isinstance(raw_ref, Path):
        return (raw_ref, []) if raw_ref.is_file() else (None, [f"declared ratio reducer not found: {raw_ref}"])
    if isinstance(raw_ref, str) and raw_ref.strip():
        return _resolve_string_reducer_path(raw_ref, repo_root)
    if campaign_dir is not None and (campaign_dir / "reduce.py").is_file():
        return campaign_dir / "reduce.py", []
    return None, []


def _probe_row_ratio_callable(fn_name: str, fn: Callable[[dict[str, Any]], Any]) -> list[str]:
    violations: list[str] = []
    probes = (
        (
            "zero_denom_computed",
            {
                "hull_label": "expedition_cruise_450",
                "vsp_posted": True,
                "pax_reported_ar": 0.06,
                "crew_reported_ar": 0.0,
                "a5_posted": None,
                "a5_raw": None,
            },
        ),
        (
            "zero_denom_explicit_inf",
            {
                "hull_label": "expedition_cruise_450",
                "vsp_posted": True,
                "pax_reported_ar": 0.06,
                "crew_reported_ar": 0.0,
                "a5_posted": math.inf,
                "a5_raw": math.inf,
            },
        ),
    )
    for label, row in probes:
        try:
            val = fn(dict(row))
        except Exception as exc:
            violations.append(f"ratio reducer {fn_name} raised on {label} (+inf row): {exc}")
            continue
        is_pos_inf = (
            isinstance(val, (int, float))
            and not isinstance(val, bool)
            and math.isinf(float(val))
            and float(val) > 0.0
        )
        if not is_pos_inf:
            violations.append(
                f"ratio reducer {fn_name} silently dropped zero-denominator +inf row ({label}): "
                f"returned {val!r} instead of +inf",
            )
    return violations


def _probe_gate_ratio_callable(
    fn_name: str,
    fn: Callable[[list[dict[str, Any]], set[str]], Mapping[str, Any]],
) -> list[str]:
    rows = [
        {
            "hull_label": "expedition_cruise_450",
            "vsp_posted": True,
            "pax_reported_ar": 0.06,
            "crew_reported_ar": 0.02,
            "a5_posted": 3.0,
            "a5_raw": 3.0,
        },
        {
            "hull_label": "expedition_cruise_450",
            "vsp_posted": True,
            "pax_reported_ar": 0.06,
            "crew_reported_ar": 0.0,
            "a5_posted": None,
            "a5_raw": None,
        },
        {
            "hull_label": "expedition_cruise_450",
            "vsp_posted": True,
            "pax_reported_ar": 0.06,
            "crew_reported_ar": 0.0,
            "a5_posted": None,
            "a5_raw": None,
        },
    ]
    try:
        res = fn(rows, {"expedition_cruise_450"})
    except Exception as exc:
        return [f"ratio reducer {fn_name} raised on zero-denominator +inf cohort: {exc}"]
    if not isinstance(res, Mapping):
        return [f"ratio reducer {fn_name} returned non-mapping result: {type(res).__name__}"]

    violations: list[str] = []
    if res.get("pass") is True:
        violations.append(
            f"ratio reducer {fn_name} passed A5 gate on [3.0, +inf, +inf] by silently dropping zero-denominator +inf rows",
        )
    posted_rows = res.get("posted_rows")
    if isinstance(posted_rows, int) and not isinstance(posted_rows, bool) and posted_rows < 3:
        violations.append(
            f"ratio reducer {fn_name} silently dropped zero-denominator +inf rows (posted_rows={posted_rows} < 3)",
        )
    med = res.get("median_a5_posted")
    if isinstance(med, (int, float)) and not isinstance(med, bool) and math.isfinite(float(med)):
        violations.append(
            f"ratio reducer {fn_name} computed finite median_a5_posted={float(med):.4f} on [3.0, +inf, +inf] "
            "instead of preserving +inf",
        )
    return violations


def _load_reducer_for_guard(
    spec: Mapping[str, Any],
    block_name: str,
    campaign_dir: Path | None,
    repo_root: Path,
    reducer_path: Path | str | None,
    reducer_module: Any,
) -> tuple[Any, Path | None, CheckResult | None]:
    if reducer_module is not None:
        return reducer_module, None, None
    resolved_path, path_errs = _resolve_reducer_path(
        spec, block_name, campaign_dir, repo_root, reducer_path,
    )
    if path_errs:
        return None, None, CheckResult("tier15_ratio_reducer_inf_guard", False, "; ".join(path_errs), {"probed": False})
    if resolved_path is None:
        return None, None, CheckResult(
            "tier15_ratio_reducer_inf_guard", True, "no campaign reducer declared", {"probed": False},
        )
    try:
        mod = load_isolated_campaign_module(resolved_path, "launch_gate_t15_reducer")
    except Exception as exc:
        err_result = CheckResult(
            "tier15_ratio_reducer_inf_guard",
            False,
            f"failed to load reducer {resolved_path}: {exc}",
            {"probed": False, "reducer_path": str(resolved_path)},
        )
        return None, resolved_path, err_result
    return mod, resolved_path, None


def _discover_ratio_callables(
    mod: Any,
) -> tuple[list[tuple[str, Any]], list[tuple[str, Any]]]:
    row_fns: list[tuple[str, Any]] = []
    gate_fns: list[tuple[str, Any]] = []
    for name in sorted(dir(mod)):
        attr = getattr(mod, name)
        if not callable(attr):
            continue
        if _RATIO_ROW_FN_RE.match(name):
            row_fns.append((name, attr))
        elif _RATIO_GATE_FN_RE.match(name):
            gate_fns.append((name, attr))
    return row_fns, gate_fns


def validate_ratio_reducer_zero_denominator_guard(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    reducer_path: Path | str | None = None,
    reducer_module: Any = None,
) -> CheckResult:
    """Tier 1.5(c): reject ratio reducers that silently drop zero-denominator +inf rows."""
    mod, resolved_path, early = _load_reducer_for_guard(
        spec, block_name, campaign_dir, repo_root, reducer_path, reducer_module,
    )
    if early is not None:
        return early

    row_fns, gate_fns = _discover_ratio_callables(mod)
    path_str = str(resolved_path) if resolved_path else None
    if not row_fns and not gate_fns:
        return CheckResult(
            "tier15_ratio_reducer_inf_guard",
            True,
            "readout module defines no A5/ratio estimator",
            {"probed": False, "reducer_path": path_str},
        )

    violations: list[str] = []
    for name, fn in row_fns:
        violations.extend(_probe_row_ratio_callable(name, fn))
    for name, fn in gate_fns:
        violations.extend(_probe_gate_ratio_callable(name, fn))

    return CheckResult(
        "tier15_ratio_reducer_inf_guard",
        not violations,
        "ratio reducer preserves zero-denominator +inf rows" if not violations else "; ".join(violations),
        {
            "probed": True,
            "reducer_path": path_str,
            "row_estimators_probed": [n for n, _ in row_fns],
            "gate_estimators_probed": [n for n, _ in gate_fns],
        },
    )


def run_tier15_anticheat_gate(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    dose_evaluator: Callable[[str, bool], float] | None = None,
) -> TierResult:
    """Execute Tier 1.5 Anti-Cheat checks (a), (b), and (c) fail-closed."""
    start = time.monotonic()
    block = (spec.get("blocks") or {}).get(block_name)
    if is_gm_holdout_spec_or_block(spec, block_name, block, repo_root=repo_root):
        chk = CheckResult(
            "tier15_holdout_firewall",
            False,
            "holdout firewall: Greg Mortimer execution blocked in Tier 1.5 anti-cheat gate",
        )
        return TierResult(
            tier=1.5,
            name="tier15_scientific_anticheat_gate",
            passed=False,
            duration_seconds=time.monotonic() - start,
            checks=(chk,),
        )

    checks = (
        validate_parameter_provenance_and_frozen_sweeps(
            spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
        ),
        validate_enteric_cross_pathogen_isolation(
            spec,
            block_name,
            campaign_dir=campaign_dir,
            repo_root=repo_root,
            dose_evaluator=dose_evaluator,
        ),
        validate_ratio_reducer_zero_denominator_guard(
            spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
        ),
        validate_irreducible_model_limits_register(repo_root=repo_root),
    )
    return TierResult(
        tier=1.5,
        name="tier15_scientific_anticheat_gate",
        passed=all(chk.passed for chk in checks),
        duration_seconds=time.monotonic() - start,
        checks=checks,
    )
