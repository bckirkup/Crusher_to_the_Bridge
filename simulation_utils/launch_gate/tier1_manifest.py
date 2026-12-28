"""Tier 1 (0 s) fail-closed manifest gate for scripts/campaign submit.

Validates:
1. Immutable pinned image_digest and pinned 40-char hex engine_git_sha.
2. Absence of inline base64+zlib bootstrap overrides or executable code payloads.
3. Explicit, existing, parseable protocols_path binding (mandatory on quarantine
   campaigns; no unbound/null paths).
4. Target cruise hull completeness across all 5 canonical cruise hulls
   (including expedition_cruise_450) in BOTH food_only_parity and
   pathogen_free_null strata, inspected from realized design.py MATRIX or JSON.
5. Explicit pre-registered statistical power >= 80% (or explicit
   campaign_class="exploratory_diagnostic" opt-out).
6. Nested Greg Mortimer holdout firewall across spec, block args, and design JSON.
"""
from __future__ import annotations

import ast
import base64
import math
import re
import time
import uuid
import zlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from simulation_utils.launch_gate.models import (
    ALL_ZERO_GIT_SHA,
    CANONICAL_FIVE_CRUISE_HULLS,
    DIGEST_RE,
    FORBIDDEN_HOLDOUT_TOKENS,
    GIT_SHA_RE,
    MIN_STATISTICAL_POWER,
    REPO_ROOT,
    REQUIRED_EXPEDITION_HULL,
    REQUIRED_STRATA_WITH_HULL_PARITY,
    CheckResult,
    LaunchGateError,
    TierResult,
    is_gm_holdout_spec_or_block,
    load_isolated_campaign_module,
    read_confined_json,
    read_confined_text,
    resolve_repo_path_strict,
)

_BOOTSTRAP_KEY_TOKENS = frozenset({
    "bootstrap_b64",
    "bootstrap_zlib",
    "inline_bootstrap",
    "bootstrap_script",
    "bootstrap_override",
    "command_b64",
    "payload_zlib",
    "b64_zlib",
    "zlib_b64",
})
_BOOTSTRAP_TEXT_PATTERNS = (
    re.compile(r"zlib\.decompress", re.IGNORECASE),
    re.compile(r"base64\s*\+\s*zlib|zlib\s*\+\s*base64|b64\s*\+\s*zlib", re.IGNORECASE),
    re.compile(r"(?:exec|eval)\s*\(.*(?:base64|b64decode|zlib)", re.IGNORECASE),
    re.compile(r"python3?\s+-c\s+.*(?:base64|b64decode|zlib)", re.IGNORECASE),
)
_ZLIB_HEADERS = frozenset({b"\x78\x01", b"\x78\x5e", b"\x78\x9c", b"\x78\xda"})
_B64_CANDIDATE_RE = re.compile(r"^[A-Za-z0-9+/_-]{16,}={0,2}$")
_CRUISE_HULL_PREFIXES = (
    "mega_cruise",
    "classic_cruise",
    "explorer_seas",
    "expedition_cruise",
    "isakbaeva",
    "diamond_princess",
)
_STRATUM_ALIASES = {
    "food_only": "food_only_parity",
    "food_only_parity": "food_only_parity",
    "food_only_minted8": "food_only_parity",
    "pathogen_free": "pathogen_free_null",
    "pathogen_free_null": "pathogen_free_null",
    "pathogen_free_fwer": "pathogen_free_null",
}
_QUARANTINE_SCENARIO_TOKENS = ("diamond_princess", "greg_mortimer", "grand_princess")
_EXPLORATORY_CLASS = "exploratory_diagnostic"


def _validate_image_digest_pin(spec: Mapping[str, Any]) -> list[str]:
    """Check immutable sha256 image_digest pinning."""
    violations: list[str] = []
    if "require_image_digest" in spec and spec.get("require_image_digest") is False:
        violations.append(
            "require_image_digest cannot be false; immutable sha256 digest is mandatory",
        )
    digest = spec.get("image_digest")
    image_tag = str(spec.get("image_tag") or "")
    if spec.get("require_image_digest") is True or digest is not None:
        if not isinstance(digest, str) or not DIGEST_RE.match(digest):
            violations.append(
                f"image_digest must be a pinned 'sha256:<64 hex>' digest (got {digest!r})",
            )
        return violations
    if "@" in image_tag:
        embedded = image_tag.rsplit("@", 1)[1]
        if not DIGEST_RE.match(embedded):
            violations.append(
                f"image_tag embedded digest must be 'sha256:<64 hex>' (got {embedded!r})",
            )
        return violations
    violations.append(
        "image_digest is null/missing; unpinned image tags are forbidden",
    )
    return violations


def validate_manifest_pins(spec: Mapping[str, Any]) -> list[str]:
    """Reject null, missing, or unpinned image_digest and engine_git_sha."""
    violations = _validate_image_digest_pin(spec)
    sha = spec.get("engine_git_sha")
    if not isinstance(sha, str) or not GIT_SHA_RE.match(sha) or sha == ALL_ZERO_GIT_SHA:
        violations.append(
            "engine_git_sha must be a pinned non-zero 40-char lowercase hex git SHA "
            f"(got {sha!r})",
        )
    return violations


def _is_zlib_base64_blob(text: str) -> bool:
    """Return True if text decodes as base64 into a valid zlib stream."""
    stripped = text.strip()
    if len(stripped) < 16 or not _B64_CANDIDATE_RE.match(stripped):
        return False
    padded = stripped + ("=" * ((4 - len(stripped) % 4) % 4))
    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            raw = decoder(padded.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            continue
        if len(raw) >= 2 and raw[:2] in _ZLIB_HEADERS:
            try:
                decompressed = zlib.decompress(raw)
            except zlib.error:
                continue
            if decompressed:
                return True
    return False


def _scan_string_bootstrap(text: str, path: str, violations: list[str]) -> None:
    for pattern in _BOOTSTRAP_TEXT_PATTERNS:
        if pattern.search(text):
            violations.append(
                f"inline base64+zlib bootstrap expression forbidden at {path!r}",
            )
            return
    if _is_zlib_base64_blob(text):
        violations.append(
            f"inline zlib-compressed base64 payload forbidden at {path!r}",
        )


def _scan_inline_bootstrap(obj: Any, path: str, violations: list[str]) -> None:
    """Recursively scan JSON structures for inline base64+zlib bootstrap overrides."""
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            key_str = str(key)
            child_path = f"{path}.{key_str}" if path else key_str
            if key_str.lower() in _BOOTSTRAP_KEY_TOKENS and value not in (None, "", False):
                violations.append(
                    f"inline bootstrap override key forbidden at {child_path!r}",
                )
            _scan_inline_bootstrap(value, child_path, violations)
        return
    if isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _scan_inline_bootstrap(item, f"{path}[{idx}]", violations)
        return
    if isinstance(obj, str):
        _scan_string_bootstrap(obj, path, violations)


def validate_no_inline_bootstrap(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None = None,
    linked_docs: Sequence[Mapping[str, Any]] = (),
) -> list[str]:
    """Reject inline base64+zlib bootstrap overrides across spec, block, and linked docs."""
    violations: list[str] = []
    _scan_inline_bootstrap(spec, "campaign", violations)
    if block is not None:
        _scan_inline_bootstrap(block, "block", violations)
    for idx, doc in enumerate(linked_docs):
        _scan_inline_bootstrap(doc, f"linked_doc[{idx}]", violations)
    return violations


def _collect_protocol_declarations(
    mapping: Mapping[str, Any],
    prefix: str,
) -> list[tuple[str, Any]]:
    """Collect explicit protocols_path fields from top-level, catalog, args, and overrides."""
    found: list[tuple[str, Any]] = []
    if "protocols_path" in mapping:
        found.append((f"{prefix}.protocols_path", mapping.get("protocols_path")))
    for nested in ("catalog", "base_overrides", "args", "overrides"):
        sub = mapping.get(nested)
        if isinstance(sub, Mapping) and "protocols_path" in sub:
            found.append((f"{prefix}.{nested}.protocols_path", sub.get("protocols_path")))
    return found


def _collect_design_arm_protocol_declarations(
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
) -> list[tuple[str, Any]]:
    """Collect arm-level overrides.protocols_path for the targeted arm in linked_design."""
    if not isinstance(linked_design, Mapping):
        return []
    arms = linked_design.get("arms")
    if not isinstance(arms, Sequence) or isinstance(arms, (str, bytes)):
        return []
    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    target_arm = str(bargs.get("arm_id") or (block or {}).get("arm_id") or "")
    found: list[tuple[str, Any]] = []
    for arm in arms:
        if not isinstance(arm, Mapping):
            continue
        arm_id = str(arm.get("arm_id") or "")
        if target_arm and arm_id != target_arm:
            continue
        overrides = arm.get("overrides")
        if isinstance(overrides, Mapping) and "protocols_path" in overrides:
            found.append((f"design.arms[{arm_id}].overrides.protocols_path", overrides.get("protocols_path")))
    return found


def _is_quarantine_campaign(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
) -> bool:
    """Return True if the campaign involves COVID or SOP-017 quarantine/confinement."""
    pathogen = str(spec.get("pathogen") or spec.get("pathogen_id") or "").lower()
    if "covid" in pathogen or "sars" in pathogen:
        return True
    docs = (spec, block or {}, linked_design or {}, linked_manifest or {})
    for doc in docs:
        scenario = str(doc.get("scenario_id") or "").lower()
        if any(tok in scenario for tok in _QUARANTINE_SCENARIO_TOKENS):
            return True
        if doc.get("scheduled_protocol_id") or doc.get("scheduled_protocol_window"):
            return True
        if doc.get("quarantine_enforced") is True or doc.get("confine_all_to_quarters") is True:
            return True
        bargs = doc.get("args") if isinstance(doc.get("args"), Mapping) else {}
        if bargs.get("scheduled_protocol_id") or bargs.get("quarantine") is True:
            return True
    return False


def _nonempty_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            return stripped
    return None


def _extract_entry_protocol_id(entry: Any) -> str | None:
    if not isinstance(entry, Mapping):
        return None
    return _nonempty_str(entry.get("protocol_id") or entry.get("id"))


def _extract_ids_from_protocol_list(protocols: Sequence[Any]) -> set[str]:
    ids: set[str] = set()
    for entry in protocols:
        pid = _extract_entry_protocol_id(entry)
        if pid is not None:
            ids.add(pid)
    return ids


def _extract_ids_from_protocol_mapping(protocols: Mapping[Any, Any]) -> set[str]:
    ids: set[str] = set()
    for key, entry in protocols.items():
        key_str = _nonempty_str(key)
        if key_str is not None:
            ids.add(key_str)
        pid = _extract_entry_protocol_id(entry)
        if pid is not None:
            ids.add(pid)
    return ids


def _extract_protocol_ids_from_payload(payload: Any) -> set[str]:
    """Return all protocol_id strings present in a parsed protocols JSON payload."""
    protocols = payload.get("protocols") if isinstance(payload, Mapping) else payload
    if isinstance(protocols, list):
        return _extract_ids_from_protocol_list(protocols)
    if isinstance(protocols, Mapping):
        return _extract_ids_from_protocol_mapping(protocols)
    return set()


def _read_protocol_ids(raw_path: str, repo_root: Path) -> set[str]:
    resolved = resolve_repo_path_strict(raw_path, repo_root)
    payload = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    return _extract_protocol_ids_from_payload(payload)


def _extract_nonempty_str_seq(raw: Any) -> list[str]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    return [val for item in raw if (val := _nonempty_str(item)) is not None]


def _extract_sop_ids_from_mapping(doc: Mapping[str, Any]) -> list[str]:
    found: list[str] = []
    for key in ("scheduled_protocol_id", "protocol_id"):
        val = _nonempty_str(doc.get(key))
        if val is not None:
            found.append(val)
    for key in ("protocol_ids", "required_protocol_ids"):
        found.extend(_extract_nonempty_str_seq(doc.get(key)))
    return found


def _extract_sop_ids_from_cli(seq: Sequence[Any]) -> list[str]:
    found: list[str] = []
    tokens = [item for item in seq if isinstance(item, str)]
    for idx, tok in enumerate(tokens):
        stripped = tok.strip()
        if stripped in ("--scheduled-protocol-id", "--protocol-id") and idx + 1 < len(tokens):
            nxt = tokens[idx + 1].strip()
            if nxt:
                found.append(nxt)
        elif stripped.startswith(("--scheduled-protocol-id=", "--protocol-id=")):
            val = stripped.split("=", 1)[1].strip()
            if val:
                found.append(val)
    return found


def _extract_sop_ids_from_doc(doc: Mapping[str, Any] | None) -> list[str]:
    if not isinstance(doc, Mapping):
        return []
    found = _extract_sop_ids_from_mapping(doc)
    for nested in ("args", "overrides", "base_overrides"):
        sub = doc.get(nested)
        if isinstance(sub, Mapping):
            found.extend(_extract_sop_ids_from_mapping(sub))
        elif isinstance(sub, (list, tuple)):
            found.extend(_extract_sop_ids_from_cli(sub))
    cmd = doc.get("command")
    if isinstance(cmd, (list, tuple)):
        found.extend(_extract_sop_ids_from_cli(cmd))
    return found


def _extract_target_arm_id(block: Mapping[str, Any] | None) -> str:
    if not isinstance(block, Mapping):
        return ""
    bargs = block.get("args") if isinstance(block.get("args"), Mapping) else {}
    return str(bargs.get("arm_id") or block.get("arm_id") or "").strip()


def _select_design_arms(
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
) -> list[Mapping[str, Any]]:
    if not isinstance(linked_design, Mapping):
        return []
    arms = linked_design.get("arms")
    if not isinstance(arms, Sequence) or isinstance(arms, (str, bytes)):
        return []
    target_arm = _extract_target_arm_id(block)
    selected: list[Mapping[str, Any]] = []
    for arm in arms:
        if not isinstance(arm, Mapping):
            continue
        if target_arm and str(arm.get("arm_id") or "") != target_arm:
            continue
        selected.append(arm)
    return selected


def _collect_shared_required_protocol_ids(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
) -> list[str]:
    found: list[str] = []
    for doc in (spec, block, linked_design, linked_manifest):
        found.extend(_extract_sop_ids_from_doc(doc))
    return list(dict.fromkeys(found))


def _collect_required_protocol_ids(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
) -> list[str]:
    """Collect required/scheduled SOP protocol IDs referenced across spec, block, and linked docs."""
    found = _collect_shared_required_protocol_ids(spec, block, linked_design, linked_manifest)
    for arm in _select_design_arms(block, linked_design):
        ov = arm.get("overrides")
        if isinstance(ov, Mapping):
            found.extend(_extract_sop_ids_from_mapping(ov))
    return list(dict.fromkeys(found))


def _resolve_doc_protocols_path(doc: Mapping[str, Any] | None) -> str | None:
    """Return the highest-precedence protocols_path declared within a single mapping."""
    if not isinstance(doc, Mapping):
        return None
    for nested in ("args", "overrides", "base_overrides", "catalog"):
        sub = doc.get(nested)
        if isinstance(sub, Mapping):
            val = _nonempty_str(sub.get("protocols_path"))
            if val is not None:
                return val
    return _nonempty_str(doc.get("protocols_path"))


def _resolve_base_effective_protocols_path(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
    valid_scenario_proto: str | None,
    valid_paths: set[str],
) -> str | None:
    """Resolve effective protocols_path by run-spec precedence: block > spec > design > manifest > scenario."""
    for doc in (block, spec, linked_design, linked_manifest):
        cand = _resolve_doc_protocols_path(doc)
        if cand is not None and cand in valid_paths:
            return cand
    if valid_scenario_proto and valid_scenario_proto in valid_paths:
        return valid_scenario_proto
    return None


def _build_effective_protocol_scopes(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
    base_effective_path: str | None,
    valid_paths: set[str],
) -> list[tuple[str, str, list[str]]]:
    """Build (scope_label, effective_protocols_path, required_sop_ids) tuples per selected arm or base scope."""
    shared_ids = _collect_shared_required_protocol_ids(spec, block, linked_design, linked_manifest)
    selected_arms = _select_design_arms(block, linked_design)
    if not selected_arms:
        if base_effective_path and shared_ids:
            return [("campaign", base_effective_path, shared_ids)]
        return []
    scopes: list[tuple[str, str, list[str]]] = []
    for arm in selected_arms:
        arm_id = str(arm.get("arm_id") or "unnamed")
        ov = arm.get("overrides") if isinstance(arm.get("overrides"), Mapping) else {}
        arm_proto = _nonempty_str(ov.get("protocols_path"))
        effective_path = arm_proto if (arm_proto and arm_proto in valid_paths) else base_effective_path
        arm_ids = list(dict.fromkeys([*shared_ids, *_extract_sop_ids_from_mapping(ov)]))
        if effective_path and arm_ids:
            scopes.append((f"design.arms[{arm_id}]", effective_path, arm_ids))
    return scopes


def _validate_effective_scope_sops(
    scopes: Sequence[tuple[str, str, list[str]]],
    repo_root: Path,
) -> list[str]:
    violations: list[str] = []
    catalog_cache: dict[str, set[str]] = {}
    for scope_label, effective_path, required_ids in scopes:
        if effective_path not in catalog_cache:
            catalog_cache[effective_path] = _read_protocol_ids(effective_path, repo_root)
        available_ids = catalog_cache[effective_path]
        for sop_id in required_ids:
            if sop_id not in available_ids:
                violations.append(
                    f"required protocol_id {sop_id!r} not found in effective protocols_path "
                    f"{effective_path!r} for {scope_label}",
                )
    return violations


def _validate_protocol_file(raw_path: str, label: str, repo_root: Path) -> list[str]:
    """Verify a protocols_path resolves inside repo_root to valid protocol JSON."""
    try:
        resolved = resolve_repo_path_strict(raw_path, repo_root)
    except ValueError as exc:
        return [f"{label} escapes repository root: {exc}"]
    if not resolved.is_file():
        return [f"{label} points to missing file: {raw_path!r}"]
    try:
        payload = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError) as exc:
        return [f"{label} unreadable or invalid JSON ({raw_path!r}): {exc}"]
    protocols = payload.get("protocols") if isinstance(payload, Mapping) else payload
    if not isinstance(protocols, list) or not protocols:
        return [f"{label} ({raw_path!r}) must contain a non-empty protocols list"]
    return []


def _scenario_declared_protocols(
    scenario_id: str | None,
    repo_root: Path,
) -> str | None:
    """Return scenario-level protocols_path from data/scenarios/covid_hull_scenarios.json if any."""
    if not scenario_id:
        return None
    scenarios_file = repo_root / "data" / "scenarios" / "covid_hull_scenarios.json"
    if not scenarios_file.is_file():
        return None
    try:
        data = read_confined_json(scenarios_file, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError):
        return None
    for entry in data.get("scenarios") or ():
        if isinstance(entry, Mapping) and entry.get("scenario_id") == scenario_id:
            proto = entry.get("protocols_path")
            if proto is None and isinstance(entry.get("catalog"), Mapping):
                proto = entry["catalog"].get("protocols_path")
            return str(proto) if proto else None
    return None


def _collect_all_protocol_declarations(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
) -> list[tuple[str, Any]]:
    declarations = _collect_protocol_declarations(spec, "campaign")
    if block is not None:
        declarations.extend(_collect_protocol_declarations(block, "block"))
    if linked_design is not None:
        declarations.extend(_collect_protocol_declarations(linked_design, "design"))
        declarations.extend(_collect_design_arm_protocol_declarations(block, linked_design))
    if linked_manifest is not None:
        declarations.extend(_collect_protocol_declarations(linked_manifest, "manifest"))
    return declarations


def _validate_protocol_declarations(
    declarations: Sequence[tuple[str, Any]],
    repo_root: Path,
) -> tuple[list[str], list[str]]:
    violations: list[str] = []
    bound_paths: list[str] = []
    for label, value in declarations:
        cleaned = _nonempty_str(value)
        if cleaned is None:
            violations.append(
                f"unbound protocols_path at {label}: must be a non-empty repo-relative path "
                f"(got {value!r})",
            )
            continue
        file_errors = _validate_protocol_file(cleaned, label, repo_root)
        violations.extend(file_errors)
        if not file_errors:
            bound_paths.append(cleaned)
    return violations, bound_paths


def _validate_scenario_protocols_fallback(
    spec: Mapping[str, Any],
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
    repo_root: Path,
) -> tuple[str | None, str | None, list[str]]:
    scenario_id = (
        (linked_design or {}).get("scenario_id")
        or spec.get("scenario_id")
        or (linked_manifest or {}).get("scenario_id")
    )
    scenario_proto = _scenario_declared_protocols(str(scenario_id) if scenario_id else None, repo_root)
    if not scenario_proto:
        return None, None, []
    scen_errors = _validate_protocol_file(
        scenario_proto,
        f"scenario({scenario_id}).protocols_path",
        repo_root,
    )
    return scenario_proto, (None if scen_errors else scenario_proto), scen_errors


def validate_protocols_path_binding(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    *,
    repo_root: Path = REPO_ROOT,
    linked_design: Mapping[str, Any] | None = None,
    linked_manifest: Mapping[str, Any] | None = None,
) -> list[str]:
    """Reject null, missing-file, or unbound protocols_path declarations (mandatory on quarantine)."""
    declarations = _collect_all_protocol_declarations(spec, block, linked_design, linked_manifest)
    violations, bound_paths = _validate_protocol_declarations(declarations, repo_root)
    scenario_proto, valid_scenario_proto, scen_errors = _validate_scenario_protocols_fallback(
        spec, linked_design, linked_manifest, repo_root,
    )
    violations.extend(scen_errors)

    if spec.get("require_protocols_path") is True and not bound_paths:
        violations.append(
            "campaign requires protocols_path binding (require_protocols_path=true) "
            "but none was bound",
        )
    elif _is_quarantine_campaign(spec, block, linked_design, linked_manifest) and not bound_paths and not scenario_proto:
        violations.append(
            "quarantine/confinement campaign requires explicit protocols_path binding "
            "(none declared in campaign, block, arm overrides, design, or scenario)",
        )

    valid_paths = set(bound_paths)
    if valid_scenario_proto:
        valid_paths.add(valid_scenario_proto)
    base_effective = _resolve_base_effective_protocols_path(
        spec, block, linked_design, linked_manifest, valid_scenario_proto, valid_paths,
    )
    scopes = _build_effective_protocol_scopes(
        spec, block, linked_design, linked_manifest, base_effective, valid_paths,
    )
    violations.extend(_validate_effective_scope_sops(scopes, repo_root))
    return violations


def _normalize_stratum_name(raw: Any) -> str:
    text = str(raw or "").strip()
    return _STRATUM_ALIASES.get(text.lower(), text)


def _extract_hull_from_row(row: Mapping[str, Any]) -> str | None:
    hull = row.get("hull")
    if isinstance(hull, Mapping):
        val = hull.get("hull_label") or hull.get("platform_id") or hull.get("platform")
        return str(val) if val else None
    val = hull or row.get("hull_label") or row.get("platform_id") or row.get("platform")
    return str(val) if val else None


def _extract_strata_from_mapping(doc: Mapping[str, Any]) -> dict[str, set[str]]:
    """Extract stratum -> hull-set mappings from strata, cohort_hulls, or matrix rows."""
    strata: dict[str, set[str]] = {}
    for key in ("strata", "cohort_hulls"):
        raw_map = doc.get(key)
        if not isinstance(raw_map, Mapping):
            continue
        for stratum_name, entry in raw_map.items():
            if isinstance(entry, Mapping):
                hulls = entry.get("hulls") if entry.get("hulls") is not None else entry.get("platforms")
            else:
                hulls = entry
            if isinstance(hulls, Sequence) and not isinstance(hulls, (str, bytes)):
                norm = _normalize_stratum_name(stratum_name)
                strata.setdefault(norm, set()).update(str(h) for h in hulls)
    matrix = doc.get("matrix")
    if isinstance(matrix, Sequence) and not isinstance(matrix, (str, bytes)):
        for row in matrix:
            if not isinstance(row, Mapping):
                continue
            cohort = row.get("cohort_type") or row.get("stratum")
            hull = _extract_hull_from_row(row)
            if cohort and hull:
                strata.setdefault(_normalize_stratum_name(cohort), set()).add(hull)
    return strata


def _parse_string_sequence_constants(tree: ast.Module) -> dict[str, tuple[str, ...]]:
    """Extract top-level string tuple/list assignments from a synthetic design.py AST."""
    constants: dict[str, tuple[str, ...]] = {}
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1):
            continue
        target = node.targets[0]
        if not (isinstance(target, ast.Name) and isinstance(node.value, (ast.Tuple, ast.List))):
            continue
        items = [
            elt.value
            for elt in node.value.elts
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
        ]
        if items and len(items) == len(node.value.elts):
            constants[target.id] = tuple(items)
    return constants


def _extract_strata_from_ast(
    design_py: Path,
    allowed_roots: tuple[str, ...],
) -> tuple[dict[str, set[str]], set[str]]:
    try:
        source = read_confined_text(design_py, allowed_roots=allowed_roots)
        tree = ast.parse(source, filename=str(design_py))
    except (OSError, ValueError, SyntaxError):
        return {}, set()
    constants = _parse_string_sequence_constants(tree)
    strata: dict[str, set[str]] = {}
    all_hulls: set[str] = set()
    for name, values in constants.items():
        upper = name.upper()
        if "HULL" not in upper or not any(v.startswith(_CRUISE_HULL_PREFIXES) for v in values):
            continue
        all_hulls.update(values)
        if "FOOD_ONLY" in upper or "PARITY" in upper:
            strata.setdefault("food_only_parity", set()).update(values)
        elif "NULL" in upper:
            strata.setdefault("pathogen_free_null", set()).update(values)
    return strata, all_hulls


def _extract_hulls_from_module_attr(raw_hulls: Any) -> set[str]:
    found: set[str] = set()
    if not isinstance(raw_hulls, Sequence) or isinstance(raw_hulls, (str, bytes)):
        return found
    for item in raw_hulls:
        if isinstance(item, Mapping):
            label = item.get("hull_label") or item.get("platform_id")
            if label:
                found.add(str(label))
        elif isinstance(item, str) and item.strip():
            found.add(item.strip())
    return found


def _extract_design_py_strata(
    campaign_dir: Path | None,
    repo_root: Path,
) -> tuple[dict[str, set[str]], set[str], bool]:
    """Inspect realized design.py MATRIX (with AST fallback for synthetic modules)."""
    if campaign_dir is None:
        return {}, set(), False
    design_py = campaign_dir / "design.py"
    if not design_py.is_file():
        return {}, set(), False

    try:
        module = load_isolated_campaign_module(
            design_py,
            f"launch_gate_t1_design_{uuid.uuid4().hex[:8]}",
        )
    except Exception:  # noqa: BLE001
        module = None

    if module is not None:
        matrix = getattr(module, "MATRIX", None)
        if isinstance(matrix, Sequence) and not isinstance(matrix, (str, bytes)) and matrix:
            strata: dict[str, set[str]] = {}
            all_hulls = _extract_hulls_from_module_attr(getattr(module, "HULLS", None))
            for row in matrix:
                if not isinstance(row, Mapping):
                    continue
                cohort = row.get("cohort_type") or row.get("stratum")
                hull = _extract_hull_from_row(row)
                if cohort and hull:
                    strata.setdefault(_normalize_stratum_name(cohort), set()).add(hull)
                    all_hulls.add(hull)
            if strata:
                return strata, all_hulls, True

    allowed = (str(repo_root.resolve()), str(campaign_dir.resolve()))
    ast_strata, ast_hulls = _extract_strata_from_ast(design_py, allowed)
    return ast_strata, ast_hulls, False


def _is_cruise_hull_name(name: str) -> bool:
    lowered = name.lower()
    return (
        name.startswith(_CRUISE_HULL_PREFIXES)
        or "cruise" in lowered
        or "princess" in lowered
    )


def _collect_cruise_strata_and_targets(
    docs: Sequence[Mapping[str, Any] | None],
    campaign_dir: Path | None,
    repo_root: Path,
) -> tuple[dict[str, set[str]], set[str], set[str], bool]:
    strata: dict[str, set[str]] = {}
    explicit_targets: set[str] = set()
    for doc in docs:
        if not isinstance(doc, Mapping):
            continue
        for stratum_name, hulls in _extract_strata_from_mapping(doc).items():
            strata.setdefault(stratum_name, set()).update(hulls)
        raw_targets = doc.get("target_cruise_hulls")
        if isinstance(raw_targets, Sequence) and not isinstance(raw_targets, (str, bytes)):
            explicit_targets.update(str(h) for h in raw_targets)

    py_strata, py_hulls, from_realized_matrix = _extract_design_py_strata(campaign_dir, repo_root)
    for stratum_name, hulls in py_strata.items():
        strata.setdefault(stratum_name, set()).update(hulls)

    observed_hulls: set[str] = set(py_hulls)
    for hulls in strata.values():
        observed_hulls.update(hulls)
    cruise_observed = {h for h in observed_hulls if _is_cruise_hull_name(h)}
    return strata, explicit_targets, cruise_observed, from_realized_matrix


def _confirmatory_hull_strata_violations(
    strata: Mapping[str, set[str]],
    target_hulls: set[str],
) -> list[str]:
    violations: list[str] = []
    for stratum in REQUIRED_STRATA_WITH_HULL_PARITY:
        if stratum not in strata:
            violations.append(
                f"stratum {stratum!r} absent; missing required target cruise hulls: "
                f"{sorted(target_hulls)}",
            )
            continue
        missing = sorted(target_hulls - strata[stratum])
        if missing:
            violations.append(
                f"stratum {stratum!r} missing required target cruise hulls: {missing}",
            )
    return violations


def validate_cruise_hull_strata(
    spec: Mapping[str, Any],
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    linked_design: Mapping[str, Any] | None = None,
    linked_manifest: Mapping[str, Any] | None = None,
) -> list[str]:
    """Require all 5 canonical cruise hulls (incl. expedition_cruise_450) in parity & null strata."""
    strata, explicit_targets, cruise_observed, from_realized_matrix = (
        _collect_cruise_strata_and_targets(
            (spec, linked_design, linked_manifest), campaign_dir, repo_root,
        )
    )
    has_parity_or_null = any(s in strata for s in REQUIRED_STRATA_WITH_HULL_PARITY)
    if not has_parity_or_null and not explicit_targets and not (from_realized_matrix and len(cruise_observed) >= 2):
        return []

    is_exploratory = (
        _resolve_campaign_class(spec, linked_design, linked_manifest) == _EXPLORATORY_CLASS
        and not _is_confirmatory_campaign(spec, campaign_dir, linked_design, linked_manifest)
    )
    if is_exploratory:
        return _exploratory_hull_strata_violations(strata, explicit_targets | cruise_observed)

    target_hulls = set(CANONICAL_FIVE_CRUISE_HULLS) | explicit_targets | cruise_observed | {REQUIRED_EXPEDITION_HULL}
    return _confirmatory_hull_strata_violations(strata, target_hulls)


def _exploratory_hull_strata_violations(
    strata: Mapping[str, set[str]],
    declared_hulls: set[str],
) -> list[str]:
    """For non-confirmatory exploratory_diagnostic campaigns, enforce parity across declared hulls."""
    violations: list[str] = []
    for stratum in REQUIRED_STRATA_WITH_HULL_PARITY:
        if stratum not in strata:
            continue
        missing = sorted(declared_hulls - strata[stratum])
        if missing:
            violations.append(
                f"exploratory stratum {stratum!r} missing declared campaign cruise hulls: {missing}",
            )
    return violations


def _binom_pmf(k: int, n: int, p: float) -> float:
    """Exact binomial probability mass P(Bin(n, p) = k)."""
    if k < 0 or k > n:
        return 0.0
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    return math.comb(n, k) * (p ** k) * ((1.0 - p) ** (n - k))


def _binom_upper_tail(k: int, n: int, p: float) -> float:
    return sum(_binom_pmf(j, n, p) for j in range(k, n + 1))


def _binom_lower_tail(k: int, n: int, p: float) -> float:
    return sum(_binom_pmf(j, n, p) for j in range(0, k + 1))


def exact_binomial_power(
    n: int,
    p0: float,
    p1: float,
    alpha: float = 0.05,
    *,
    alternative: str = "greater",
    holm_family_size: int = 1,
) -> float:
    """Exact binomial power under Holm step-1 threshold alpha / holm_family_size."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"n must be a positive integer (got {n!r})")
    if isinstance(holm_family_size, bool) or not isinstance(holm_family_size, int) or holm_family_size < 1:
        raise ValueError(f"holm_family_size must be >= 1 (got {holm_family_size!r})")
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must be in (0, 1) (got {alpha!r})")
    if not (0.0 <= p0 <= 1.0 and 0.0 <= p1 <= 1.0):
        raise ValueError(f"p0 and p1 must lie in [0, 1] (got p0={p0!r}, p1={p1!r})")

    alpha_eff = float(alpha) / float(holm_family_size)
    alt = alternative.strip().lower()
    if alt not in {"greater", "less", "two-sided"}:
        raise ValueError(f"unsupported alternative {alternative!r}")

    power = 0.0
    for k in range(n + 1):
        if alt == "greater":
            p_val = _binom_upper_tail(k, n, p0)
        elif alt == "less":
            p_val = _binom_lower_tail(k, n, p0)
        else:
            p_val = min(1.0, 2.0 * min(_binom_lower_tail(k, n, p0), _binom_upper_tail(k, n, p0)))
        if p_val <= alpha_eff + 1e-15:
            power += _binom_pmf(k, n, p1)
    return float(power)


def _evaluate_single_preregistered_test(
    test: Mapping[str, Any],
    *,
    min_power: float,
) -> tuple[str | None, dict[str, Any]]:
    """Compute exact power for one pre-registered test dict; return violation or None."""
    name = str(test.get("name") or test.get("id") or "unnamed_test")
    test_type = str(test.get("test_type") or "exact_binomial").strip().lower()
    if test_type not in {"exact_binomial", "binomial", "two_sided_sign_test", "sign_test"}:
        return (
            f"pre-registered test {name!r} has unsupported test_type {test_type!r}",
            {"name": name, "test_type": test_type},
        )
    n = test.get("n")
    p0 = 0.5 if "sign_test" in test_type and "p0" not in test else test.get("p0")
    p1 = test.get("p1")
    alpha = float(test.get("alpha", 0.05))
    default_alt = "two-sided" if "two_sided" in test_type else "greater"
    alternative = str(test.get("alternative", default_alt))
    holm_m = int(test.get("holm_family_size", test.get("m", 1)))
    if n is None or p0 is None or p1 is None:
        return (
            f"pre-registered test {name!r} missing required parameters (n, p0, p1)",
            {"name": name, "power": None},
        )
    try:
        power = exact_binomial_power(
            int(n),
            float(p0),
            float(p1),
            alpha=alpha,
            alternative=alternative,
            holm_family_size=holm_m,
        )
    except ValueError as exc:
        return (f"pre-registered test {name!r} invalid parameters: {exc}", {"name": name})
    info = {
        "name": name,
        "test_type": test_type,
        "n": int(n),
        "p0": float(p0),
        "p1": float(p1),
        "alpha": alpha,
        "holm_family_size": holm_m,
        "exact_power": round(power, 6),
    }
    if power < min_power:
        return (
            f"pre-registered test {name!r} exact power {power:.4f} ({power:.2%}) "
            f"< required {min_power:.0%} (n={n}, p0={p0}, p1={p1}, "
            f"alpha={alpha}, holm_m={holm_m}, alt={alternative})",
            info,
        )
    return None, info


def _resolve_campaign_class(
    spec: Mapping[str, Any],
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
) -> str:
    for doc in (spec, linked_design, linked_manifest):
        if isinstance(doc, Mapping) and doc.get("campaign_class"):
            return str(doc["campaign_class"]).strip().lower()
    return ""


def _is_confirmatory_campaign(
    spec: Mapping[str, Any],
    campaign_dir: Path | None,
    linked_design: Mapping[str, Any] | None,
    linked_manifest: Mapping[str, Any] | None,
) -> bool:
    """Return True if campaign identity/name/dir marks this as a CONFIRMATORY campaign."""
    candidates: list[Any] = [campaign_dir.name if campaign_dir is not None else None]
    for doc in (spec, linked_design, linked_manifest):
        if not isinstance(doc, Mapping):
            continue
        for key in ("name", "campaign_id", "design_id", "manifest_id", "design", "manifest"):
            candidates.append(doc.get(key))
    return any("confirmatory" in str(val).lower() for val in candidates if val)


def _infer_design_py_power_tests(
    campaign_dir: Path | None,
    repo_root: Path,
) -> list[dict[str, Any]]:
    """Infer implicit confirmatory C3 binomial test from design.py + reduce.py when JSON omits power."""
    if campaign_dir is None:
        return []
    design_py = campaign_dir / "design.py"
    if not design_py.is_file():
        return []
    try:
        design_mod = load_isolated_campaign_module(
            design_py,
            f"launch_gate_t1_pwr_design_{uuid.uuid4().hex[:8]}",
        )
    except Exception:  # noqa: BLE001
        return []

    nonfood_seeds = getattr(design_mod, "NONFOOD_SEEDS", None)
    arms = getattr(design_mod, "ARMS", None)
    if not (isinstance(nonfood_seeds, Sequence) and len(nonfood_seeds) > 0):
        return []
    if not (isinstance(arms, Sequence) and len(arms) > 0):
        return []

    p0 = 0.25
    alpha = 0.05
    reduce_py = campaign_dir / "reduce.py"
    if reduce_py.is_file():
        allowed = (str(repo_root.resolve()), str(campaign_dir.resolve()))
        try:
            source = read_confined_text(reduce_py, allowed_roots=allowed)
            p0_match = re.search(r"EXPLORER_TAKEOFF_P0\s*=\s*([0-9.]+)", source)
            alpha_match = re.search(r"^ALPHA\s*=\s*([0-9.]+)", source, re.MULTILINE)
            if p0_match:
                p0 = float(p0_match.group(1))
            if alpha_match:
                alpha = float(alpha_match.group(1))
        except (OSError, ValueError):
            # Optional reduce.py constants; retain conservative defaults on read/parse error.
            pass

    return [{
        "id": "inferred_c3_explorer_takeoff",
        "test_type": "exact_binomial",
        "n": len(nonfood_seeds),
        "p0": p0,
        "p1": 0.40,
        "alpha": alpha,
        "alternative": "greater",
        "holm_family_size": len(arms),
    }]


def validate_preregistered_power(
    spec: Mapping[str, Any],
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    linked_design: Mapping[str, Any] | None = None,
    linked_manifest: Mapping[str, Any] | None = None,
    min_power: float = MIN_STATISTICAL_POWER,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Require explicit pre-registered power >= 80% or explicit exploratory_diagnostic opt-out."""
    tests: list[Mapping[str, Any]] = []
    for doc in (spec, linked_design, linked_manifest):
        if not isinstance(doc, Mapping):
            continue
        for key in ("preregistered_tests", "hypothesis_tests"):
            raw = doc.get(key)
            if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
                tests.extend(item for item in raw if isinstance(item, Mapping))
        pa = doc.get("power_analysis")
        if isinstance(pa, Mapping) and isinstance(pa.get("tests"), Sequence):
            tests.extend(item for item in pa["tests"] if isinstance(item, Mapping))

    if not tests:
        is_exploratory = _resolve_campaign_class(spec, linked_design, linked_manifest) == _EXPLORATORY_CLASS
        is_confirmatory = _is_confirmatory_campaign(spec, campaign_dir, linked_design, linked_manifest)
        if is_exploratory and not is_confirmatory:
            return [], [{"campaign_class": _EXPLORATORY_CLASS, "opt_out": True}]
        inferred = _infer_design_py_power_tests(campaign_dir, repo_root)
        if is_exploratory and is_confirmatory:
            violations = [
                "exploratory_diagnostic power opt-out forbidden on CONFIRMATORY campaign "
                "(declare explicit preregistered_tests with >= 80% exact power)",
            ]
        else:
            violations = [
                "missing explicit preregistered_tests (declare preregistered_tests with >= 80% "
                "exact power or set campaign_class='exploratory_diagnostic')",
            ]
        summaries: list[dict[str, Any]] = []
        for test in inferred:
            err, info = _evaluate_single_preregistered_test(test, min_power=min_power)
            summaries.append(info)
            if err is not None:
                violations.append(err)
        return violations, summaries

    violations = []
    summaries = []
    for test in tests:
        err, info = _evaluate_single_preregistered_test(test, min_power=min_power)
        summaries.append(info)
        if err is not None:
            violations.append(err)
    return violations, summaries


def _load_linked_json(
    raw_path: Any,
    repo_root: Path,
) -> tuple[dict[str, Any] | None, list[str]]:
    """Load a linked design or manifest JSON strictly inside repo_root and check holdout firewall."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, []
    try:
        resolved = resolve_repo_path_strict(raw_path.strip(), repo_root)
    except ValueError as exc:
        return None, [f"linked path escapes repo root ({raw_path!r}): {exc}"]
    if not resolved.is_file():
        return None, [f"linked file not found: {raw_path!r}"]
    try:
        text = read_confined_text(resolved, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError) as exc:
        return None, [f"linked file unreadable ({raw_path!r}): {exc}"]
    for token in FORBIDDEN_HOLDOUT_TOKENS:
        if token in text:
            return None, [f"holdout firewall breach: {token!r} found in {raw_path!r}"]
    try:
        parsed = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError) as exc:
        return None, [f"linked file invalid JSON ({raw_path!r}): {exc}"]
    return (parsed if isinstance(parsed, dict) else None), []


def _record_check(
    checks: list[CheckResult],
    *,
    name: str,
    ok_detail: str,
    violations: list[str],
    metrics: dict[str, Any] | None = None,
) -> None:
    checks.append(
        CheckResult(
            name=name,
            passed=not violations,
            detail=ok_detail if not violations else "; ".join(violations),
            metrics=metrics or {},
        ),
    )


def run_tier1_manifest_gate(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> TierResult:
    """Execute Tier 1 (0 s) manifest gate, reporting all manifest-level violations."""
    started = time.monotonic()
    blocks = spec.get("blocks")
    block = blocks.get(block_name) if isinstance(blocks, Mapping) else None
    if not isinstance(block, Mapping):
        raise LaunchGateError(
            tier=1,
            check="block_resolution",
            violations=[f"block {block_name!r} missing from campaign spec"],
        )

    block_args = block.get("args") if isinstance(block.get("args"), Mapping) else {}
    linked_design, design_errs = _load_linked_json(block_args.get("design"), repo_root)
    linked_manifest, manifest_errs = _load_linked_json(spec.get("manifest"), repo_root)
    link_errors = design_errs + manifest_errs
    if link_errors:
        raise LaunchGateError(tier=1, check="linked_documents", violations=link_errors)

    linked_docs = [doc for doc in (linked_design, linked_manifest) if doc is not None]
    checks: list[CheckResult] = []

    _record_check(
        checks,
        name="manifest_pins",
        ok_detail="pinned image_digest and engine_git_sha verified",
        violations=validate_manifest_pins(spec),
    )
    _record_check(
        checks,
        name="no_inline_bootstrap",
        ok_detail="no inline base64+zlib bootstrap overrides",
        violations=validate_no_inline_bootstrap(spec, block, linked_docs=linked_docs),
    )
    _record_check(
        checks,
        name="protocols_path_binding",
        ok_detail="protocols_path bindings verified",
        violations=validate_protocols_path_binding(
            spec,
            block,
            repo_root=repo_root,
            linked_design=linked_design,
            linked_manifest=linked_manifest,
        ),
    )
    _record_check(
        checks,
        name="cruise_hull_strata",
        ok_detail="target cruise hull strata verified",
        violations=validate_cruise_hull_strata(
            spec,
            campaign_dir=campaign_dir,
            repo_root=repo_root,
            linked_design=linked_design,
            linked_manifest=linked_manifest,
        ),
    )
    power_errs, power_summaries = validate_preregistered_power(
        spec,
        campaign_dir=campaign_dir,
        repo_root=repo_root,
        linked_design=linked_design,
        linked_manifest=linked_manifest,
    )
    is_opt_out = bool(power_summaries) and all(s.get("opt_out") is True for s in power_summaries)
    power_ok_detail = (
        "exploratory_diagnostic power opt-out explicitly declared (non-confirmatory campaign)"
        if is_opt_out
        else "all pre-registered tests meet >= 80% exact power"
    )
    _record_check(
        checks,
        name="preregistered_power",
        ok_detail=power_ok_detail,
        violations=power_errs,
        metrics={"tests": power_summaries},
    )
    gm_blocked = is_gm_holdout_spec_or_block(
        spec,
        block_name,
        block,
        repo_root=repo_root,
        linked_design=linked_design,
    )
    _record_check(
        checks,
        name="holdout_firewall",
        ok_detail="no Greg Mortimer holdout target referenced",
        violations=(
            ["holdout firewall: Greg Mortimer target blocked in Tier 1 manifest gate"]
            if gm_blocked
            else []
        ),
    )

    return TierResult(
        tier=1,
        name="manifest_gate",
        passed=all(chk.passed for chk in checks),
        duration_seconds=time.monotonic() - started,
        checks=tuple(checks),
    )
