"""Tier 1 (0 s) fail-closed manifest gate for scripts/campaign submit.

Validates:
1. Immutable pinned image_digest and pinned 40-char hex engine_git_sha.
2. Absence of inline base64+zlib bootstrap overrides or executable code payloads.
3. Explicit, existing, parseable protocols_path binding (no unbound/null paths).
4. Target cruise hull completeness (including expedition_cruise_450) in
   food_only_parity and pathogen_free_null strata whenever applicable.
5. Exact statistical power >= 80% for every pre-registered hypothesis test.
"""
from __future__ import annotations

import ast
import base64
import math
import re
import time
import zlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from simulation_utils.launch_gate.models import (
    ALL_ZERO_GIT_SHA,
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


def _validate_image_digest_pin(spec: Mapping[str, Any]) -> list[str]:
    """Check immutable sha256 image_digest pinning."""
    violations: list[str] = []
    if "require_image_digest" in spec and spec.get("require_image_digest") is False:
        violations.append(
            "require_image_digest cannot be false; immutable sha256 digest is mandatory",
        )
    digest = spec.get("image_digest")
    image_tag = str(spec.get("image_tag") or "")
    if spec.get("require_image_digest") is True:
        if not isinstance(digest, str) or not DIGEST_RE.match(digest):
            violations.append(
                f"image_digest must be a pinned 'sha256:<64 hex>' digest (got {digest!r})",
            )
        return violations
    if digest is not None:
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
    for nested in ("catalog", "base_overrides", "args"):
        sub = mapping.get(nested)
        if isinstance(sub, Mapping) and "protocols_path" in sub:
            found.append((f"{prefix}.{nested}.protocols_path", sub.get("protocols_path")))
    return found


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


def validate_protocols_path_binding(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    *,
    repo_root: Path = REPO_ROOT,
    linked_design: Mapping[str, Any] | None = None,
    linked_manifest: Mapping[str, Any] | None = None,
) -> list[str]:
    """Reject null, missing-file, or unbound protocols_path declarations."""
    violations: list[str] = []
    declarations = _collect_protocol_declarations(spec, "campaign")
    if block is not None:
        declarations.extend(_collect_protocol_declarations(block, "block"))
    if linked_design is not None:
        declarations.extend(_collect_protocol_declarations(linked_design, "design"))
    if linked_manifest is not None:
        declarations.extend(_collect_protocol_declarations(linked_manifest, "manifest"))

    bound_paths: list[str] = []
    for label, value in declarations:
        if not isinstance(value, str) or not value.strip():
            violations.append(
                f"unbound protocols_path at {label}: must be a non-empty repo-relative path "
                f"(got {value!r})",
            )
            continue
        file_errors = _validate_protocol_file(value.strip(), label, repo_root)
        violations.extend(file_errors)
        if not file_errors:
            bound_paths.append(value.strip())

    if spec.get("require_protocols_path") is True and not bound_paths:
        violations.append(
            "campaign requires protocols_path binding (require_protocols_path=true) "
            "but none was bound",
        )

    scenario_id = (
        (linked_design or {}).get("scenario_id")
        or spec.get("scenario_id")
        or (linked_manifest or {}).get("scenario_id")
    )
    scenario_proto = _scenario_declared_protocols(
        str(scenario_id) if scenario_id else None,
        repo_root,
    )
    if scenario_proto:
        violations.extend(
            _validate_protocol_file(
                scenario_proto,
                f"scenario({scenario_id}).protocols_path",
                repo_root,
            ),
        )
    return violations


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
                strata.setdefault(str(stratum_name), set()).update(str(h) for h in hulls)
    matrix = doc.get("matrix")
    if isinstance(matrix, Sequence) and not isinstance(matrix, (str, bytes)):
        for row in matrix:
            if not isinstance(row, Mapping):
                continue
            cohort = row.get("cohort_type") or row.get("stratum")
            hull = row.get("hull") or row.get("platform_id") or row.get("platform")
            if cohort and hull:
                strata.setdefault(str(cohort), set()).add(str(hull))
    return strata


def _parse_string_sequence_constants(tree: ast.Module) -> dict[str, tuple[str, ...]]:
    """Extract top-level string tuple/list assignments from a design.py AST."""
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


def _extract_design_py_strata(
    campaign_dir: Path | None,
    repo_root: Path,
) -> tuple[dict[str, set[str]], set[str]]:
    """Statically parse design.py AST for food_only_parity / pathogen_free_null hull lists."""
    if campaign_dir is None:
        return {}, set()
    design_py = campaign_dir / "design.py"
    if not design_py.is_file():
        return {}, set()
    allowed = (str(repo_root.resolve()), str(campaign_dir.resolve()))
    try:
        source = read_confined_text(design_py, allowed_roots=allowed)
        tree = ast.parse(source, filename=str(design_py))
    except (OSError, ValueError, SyntaxError):
        return {}, set()

    constants = _parse_string_sequence_constants(tree)
    strata: dict[str, set[str]] = {}
    all_hulls: set[str] = set()
    for name, values in constants.items():
        upper = name.upper()
        if "HULL" not in upper:
            continue
        if not any(v.startswith(_CRUISE_HULL_PREFIXES) for v in values):
            continue
        all_hulls.update(values)
        if "FOOD_ONLY" in upper or "PARITY" in upper:
            strata.setdefault("food_only_parity", set()).update(values)
        elif "NULL" in upper:
            strata.setdefault("pathogen_free_null", set()).update(values)
    return strata, all_hulls


def validate_cruise_hull_strata(
    spec: Mapping[str, Any],
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    linked_design: Mapping[str, Any] | None = None,
    linked_manifest: Mapping[str, Any] | None = None,
) -> list[str]:
    """Require all target cruise hulls (including expedition_cruise_450) in parity/null strata."""
    strata: dict[str, set[str]] = {}
    explicit_targets: set[str] = set()
    for doc in (spec, linked_design, linked_manifest):
        if not isinstance(doc, Mapping):
            continue
        for stratum_name, hulls in _extract_strata_from_mapping(doc).items():
            strata.setdefault(stratum_name, set()).update(hulls)
        raw_targets = doc.get("target_cruise_hulls")
        if isinstance(raw_targets, Sequence) and not isinstance(raw_targets, (str, bytes)):
            explicit_targets.update(str(h) for h in raw_targets)

    py_strata, py_hulls = _extract_design_py_strata(campaign_dir, repo_root)
    for stratum_name, hulls in py_strata.items():
        strata.setdefault(stratum_name, set()).update(hulls)

    if not any(s in strata for s in REQUIRED_STRATA_WITH_HULL_PARITY):
        return []

    observed_hulls: set[str] = set(py_hulls)
    for hulls in strata.values():
        observed_hulls.update(hulls)
    if explicit_targets:
        target_hulls = set(explicit_targets) | {REQUIRED_EXPEDITION_HULL}
    else:
        cruise_observed = {
            h for h in observed_hulls
            if h.startswith(_CRUISE_HULL_PREFIXES) or "cruise" in h.lower() or "princess" in h.lower()
        }
        target_hulls = (cruise_observed | {REQUIRED_EXPEDITION_HULL}) if cruise_observed else {REQUIRED_EXPEDITION_HULL}

    violations: list[str] = []
    for stratum in REQUIRED_STRATA_WITH_HULL_PARITY:
        if stratum not in strata:
            continue
        missing = sorted(target_hulls - strata[stratum])
        if missing:
            violations.append(
                f"stratum {stratum!r} missing required target cruise hulls: {missing}",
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


def validate_preregistered_power(
    spec: Mapping[str, Any],
    *,
    linked_design: Mapping[str, Any] | None = None,
    linked_manifest: Mapping[str, Any] | None = None,
    min_power: float = MIN_STATISTICAL_POWER,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Fail closed if any pre-registered hypothesis test has exact statistical power < 80%."""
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

    violations: list[str] = []
    summaries: list[dict[str, Any]] = []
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


def _record_and_enforce(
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
    if violations:
        raise LaunchGateError(tier=1, check=name, violations=violations)


def run_tier1_manifest_gate(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> TierResult:
    """Execute Tier 1 (0 s) manifest gate; raise LaunchGateError on any violation."""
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

    _record_and_enforce(
        checks,
        name="manifest_pins",
        ok_detail="pinned image_digest and engine_git_sha verified",
        violations=validate_manifest_pins(spec),
    )
    _record_and_enforce(
        checks,
        name="no_inline_bootstrap",
        ok_detail="no inline base64+zlib bootstrap overrides",
        violations=validate_no_inline_bootstrap(spec, block, linked_docs=linked_docs),
    )
    _record_and_enforce(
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
    _record_and_enforce(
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
        linked_design=linked_design,
        linked_manifest=linked_manifest,
    )
    _record_and_enforce(
        checks,
        name="preregistered_power",
        ok_detail="all pre-registered tests meet >= 80% exact power",
        violations=power_errs,
        metrics={"tests": power_summaries},
    )

    return TierResult(
        tier=1,
        name="manifest_gate",
        passed=True,
        duration_seconds=time.monotonic() - started,
        checks=tuple(checks),
    )
