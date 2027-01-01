"""Fail-closed schema and semantic validator for docs/irreducible_model_limits_register.md (ADV-155 / Gate B-6)."""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from simulation_utils.launch_gate.models import (
    ALL_ZERO_GIT_SHA,
    REPO_ROOT,
    CheckResult,
    read_confined_json,
    read_confined_text,
)

IRREDUCIBLE_LIMITS_REGISTER_REL = "docs/irreducible_model_limits_register.md"
IRREDUCIBLE_LIMITS_SCHEMA_REL = "schemas/irreducible_model_limits_register.schema.json"
REGISTER_BLOCK_START = "<!-- IRREDUCIBLE_MODEL_LIMITS_REGISTER:START -->"
REGISTER_BLOCK_END = "<!-- IRREDUCIBLE_MODEL_LIMITS_REGISTER:END -->"
REQUIRED_BREACH_ACTION = "automatic_gated_hold"

MANDATORY_WAIVER_FIELDS: tuple[str, ...] = (
    "quantified_residual_and_anchor_scope",
    "non_tautological_mechanistic_attribution",
    "falsification_and_non_escalation_bound",
    "external_and_public_health_disclosure_clause",
    "owner_adjudication_and_provenance_pin",
)

AUTHORITATIVE_HOLDOUT_ANCHOR_IDS: frozenset[str] = frozenset({
    "covid.h1",
    "covid.h2",
    "covid.h5",
    "covid.t3",
    "gm-blind-val-01",
    "gm-blind-val-02",
    "gm_blind_val_01",
    "gm_blind_val_02",
    "flu.f1",
    "explorer_of_the_seas",
    "isakbaeva_2005",
    "chimonas_2008",
    "wikswo_2011",
    "park_2015",
})

_ALL_ZERO_SHA256 = "0" * 64
_JSON_FENCE_RE = re.compile(r"```json\s*(\{.*\})\s*```", re.DOTALL)
_STRICT_IDENTITY_TAUTOLOGY_RE = re.compile(
    r"\bstrict\s*(?:==|=|is)\s*1(?:\.0+)?\b",
    re.IGNORECASE,
)
_PROHIBITED_TAUTOLOGY_PHRASE_RE = re.compile(
    r"(?<!\bnot\s)(?<!\bnon-)(?<!\bwithout\s)(?<!\bno\s)"
    r"\b(?:algebraic\s+tautolog(?:y|ies|ical)|unanchored\s+parameter\s+rescaling"
    r"|post-hoc\s+(?:parameter\s+)?rescaling|scalar\s+rescaling\s+to\s+match"
    r"|tautological\s+attribution)\b",
    re.IGNORECASE,
)
_SEALED_HOLDOUT_ANCHOR_RE = re.compile(
    r"\b(?:gm[-_]?blind[-_]?val[-_]?0?[12]|greg[\s_-]+mortimer|covid\.(?:h[125]|t3)"
    r"|explorer[\s_-]+of[\s_-]+the[\s_-]+seas|isakbaeva|chimonas|wikswo"
    r"|park(?:\s+et\s+al\.?)?[\s,_-]*\(?2015\)?|flu\.f1)\b",
    re.IGNORECASE,
)
_GATED_HOLD_RE = re.compile(r"\bgated[\s_-]*hold\b", re.IGNORECASE)
_ADVISORY_HOLD_RE = re.compile(
    r"\b(?:review\s+whether|whether\s+gated[\s_-]*hold|consider\s+gated[\s_-]*hold"
    r"|optional|discretionary|may\s+trigger|might\s+trigger)\b",
    re.IGNORECASE,
)
_PLACEHOLDER_OWNER_NAMES: frozenset[str] = frozenset({
    "tbd",
    "todo",
    "unassigned",
    "none",
    "n/a",
    "na",
    "agent",
    "automated",
    "bot",
    "unknown",
    "pending",
    "human owner full name",
})
_SCHEMA_CACHE: dict[tuple[str, tuple[int, int] | None], dict[str, Any]] = {}


def _stat_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _reject_nonfinite_json(token: str) -> Any:
    raise ValueError(f"non-finite JSON constant not allowed: {token!r}")


def _parse_finite_json_float(token: str) -> float:
    val = float(token)
    if not math.isfinite(val):
        raise ValueError(f"non-finite JSON float overflow not allowed: {token!r}")
    return val


def _load_register_schema(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    candidate = repo_root / IRREDUCIBLE_LIMITS_SCHEMA_REL
    schema_path = candidate if candidate.is_file() else REPO_ROOT / IRREDUCIBLE_LIMITS_SCHEMA_REL
    if not schema_path.is_file():
        raise FileNotFoundError(f"register schema not found: {IRREDUCIBLE_LIMITS_SCHEMA_REL}")
    sig = _stat_sig(schema_path)
    cache_key = (str(schema_path.resolve()), sig)
    cached = _SCHEMA_CACHE.get(cache_key)
    if cached is not None:
        return cached
    allowed_roots = (str(repo_root.resolve()), str(REPO_ROOT.resolve()))
    data = read_confined_json(schema_path, allowed_roots=allowed_roots)
    if not isinstance(data, dict):
        raise ValueError(f"{IRREDUCIBLE_LIMITS_SCHEMA_REL} must be a JSON object")
    _SCHEMA_CACHE[cache_key] = data
    return data


def _extract_register_json_block(text: str) -> tuple[dict[str, Any] | None, list[str]]:
    start_count = text.count(REGISTER_BLOCK_START)
    end_count = text.count(REGISTER_BLOCK_END)
    if start_count != 1 or end_count != 1:
        return None, [
            f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: must contain exactly one "
            f"{REGISTER_BLOCK_START} ... {REGISTER_BLOCK_END} block "
            f"(found start={start_count}, end={end_count})",
        ]
    start_idx = text.index(REGISTER_BLOCK_START) + len(REGISTER_BLOCK_START)
    end_idx = text.index(REGISTER_BLOCK_END)
    if end_idx <= start_idx:
        return None, [f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: register END marker precedes START marker"]
    block_body = text[start_idx:end_idx]
    match = _JSON_FENCE_RE.search(block_body)
    if match is None:
        return None, [f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: missing fenced ```json payload inside register markers"]
    try:
        payload = json.loads(
            match.group(1),
            parse_constant=_reject_nonfinite_json,
            parse_float=_parse_finite_json_float,
        )
    except ValueError as exc:
        return None, [f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: invalid JSON payload: {exc}"]
    if not isinstance(payload, dict):
        return None, [f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: register payload must be a JSON object"]
    return payload, []


def _format_schema_error(err: Any) -> str:
    path_str = ".".join(str(part) for part in err.absolute_path) or "<root>"
    return f"{path_str}: {err.message}"


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _check_anchor_interval(prefix: str, anchor: Mapping[str, Any], op_metric: str) -> list[str]:
    violations: list[str] = []
    lo = anchor.get("lower")
    hi = anchor.get("upper")
    lo_ok = _is_finite_number(lo)
    hi_ok = _is_finite_number(hi)
    if not lo_ok:
        violations.append(f"{prefix}.lower: must be a finite number (got {lo!r})")
    if not hi_ok:
        violations.append(f"{prefix}.upper: must be a finite number (got {hi!r})")
    if lo_ok and hi_ok and float(lo) > float(hi):
        violations.append(f"{prefix}: lower ({lo}) > upper ({hi})")

    raw_id = str(anchor.get("anchor_id") or "").strip().lower()
    anchor_text = f"{anchor.get('anchor_id', '')} {anchor.get('citation', '')} {op_metric}"
    if raw_id in AUTHORITATIVE_HOLDOUT_ANCHOR_IDS or _SEALED_HOLDOUT_ANCHOR_RE.search(anchor_text):
        violations.append(f"{prefix}: sealed/held-out anchor prohibited in register waivers")
    return violations


def _check_observed_rungs(prefix: str, obs: Mapping[str, Any]) -> list[str]:
    violations: list[str] = []
    med = obs.get("median")
    if not _is_finite_number(med):
        violations.append(f"{prefix}.median: must be a finite number (got {med!r})")
    iqr = obs.get("iqr")
    if isinstance(iqr, Sequence) and not isinstance(iqr, (str, bytes)) and len(iqr) == 2:
        q25_ok = _is_finite_number(iqr[0])
        q75_ok = _is_finite_number(iqr[1])
        if not q25_ok:
            violations.append(f"{prefix}.iqr[0]: must be a finite number (got {iqr[0]!r})")
        if not q75_ok:
            violations.append(f"{prefix}.iqr[1]: must be a finite number (got {iqr[1]!r})")
        if q25_ok and q75_ok and float(iqr[0]) > float(iqr[1]):
            violations.append(f"{prefix}.iqr: q25 ({iqr[0]}) > q75 ({iqr[1]})")
    return violations


def _check_residual_and_anchor(prefix: str, field: Mapping[str, Any]) -> list[str]:
    violations: list[str] = []
    op_metric = str(field.get("operational_metric") or "")
    anchor = field.get("empirical_anchor_interval")
    if isinstance(anchor, Mapping):
        violations.extend(
            _check_anchor_interval(f"{prefix}.empirical_anchor_interval", anchor, op_metric),
        )
    obs = field.get("observed_across_rungs")
    if isinstance(obs, Mapping):
        violations.extend(_check_observed_rungs(f"{prefix}.observed_across_rungs", obs))
    return violations


def _check_mechanistic_attribution(prefix: str, field: Mapping[str, Any]) -> list[str]:
    violations: list[str] = []
    for subkey in ("mechanism_statement", "structural_cause_category"):
        raw = field.get(subkey)
        if not isinstance(raw, str):
            continue
        if _STRICT_IDENTITY_TAUTOLOGY_RE.search(raw) or _PROHIBITED_TAUTOLOGY_PHRASE_RE.search(raw):
            violations.append(
                f"{prefix}.{subkey}: prohibited algebraic tautology or unanchored parameter rescaling detected",
            )
    return violations


def _check_falsification_bound(prefix: str, field: Mapping[str, Any]) -> list[str]:
    violations: list[str] = []
    ceiling = field.get("ceiling_value")
    if not _is_finite_number(ceiling):
        violations.append(f"{prefix}.ceiling_value: must be a finite number")
    if field.get("breach_action") != REQUIRED_BREACH_ACTION:
        violations.append(
            f"{prefix}.breach_action: must equal {REQUIRED_BREACH_ACTION!r} "
            f"(got {field.get('breach_action')!r})",
        )
    action = field.get("gated_hold_retrigger_action")
    if isinstance(action, str):
        if not _GATED_HOLD_RE.search(action):
            violations.append(
                f"{prefix}.gated_hold_retrigger_action: must explicitly mandate automatic Gated-Hold re-trigger",
            )
        elif _ADVISORY_HOLD_RE.search(action):
            violations.append(
                f"{prefix}.gated_hold_retrigger_action: advisory/discretionary Gated-Hold language prohibited",
            )
    return violations


def _check_owner_adjudication(prefix: str, field: Mapping[str, Any]) -> list[str]:
    violations: list[str] = []
    owner = str(field.get("owner_name") or "").strip()
    if owner.lower() in _PLACEHOLDER_OWNER_NAMES or len(owner) < 2:
        violations.append(f"{prefix}.owner_name: requires named human Owner sign-off (got {owner!r})")
    date_str = field.get("adjudication_date_utc")
    if isinstance(date_str, str):
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            violations.append(f"{prefix}.adjudication_date_utc: invalid calendar date {date_str!r}")
    if field.get("commit_sha") == ALL_ZERO_GIT_SHA:
        violations.append(f"{prefix}.commit_sha: all-zero placeholder SHA rejected")
    if field.get("campaign_receipt_sha256") == _ALL_ZERO_SHA256:
        violations.append(f"{prefix}.campaign_receipt_sha256: all-zero placeholder SHA-256 rejected")
    return violations


def _check_waiver_entry_semantics(idx: int, entry: Mapping[str, Any]) -> list[str]:
    prefix = f"active_waivers[{idx}]"
    violations: list[str] = []
    for field_name in MANDATORY_WAIVER_FIELDS:
        if field_name not in entry or not isinstance(entry.get(field_name), Mapping):
            violations.append(f"{prefix}: missing required mandatory field {field_name!r}")
    residual = entry.get("quantified_residual_and_anchor_scope")
    if isinstance(residual, Mapping):
        violations.extend(_check_residual_and_anchor(f"{prefix}.quantified_residual_and_anchor_scope", residual))
    mech = entry.get("non_tautological_mechanistic_attribution")
    if isinstance(mech, Mapping):
        violations.extend(_check_mechanistic_attribution(f"{prefix}.non_tautological_mechanistic_attribution", mech))
    bound = entry.get("falsification_and_non_escalation_bound")
    if isinstance(bound, Mapping):
        violations.extend(_check_falsification_bound(f"{prefix}.falsification_and_non_escalation_bound", bound))
    owner = entry.get("owner_adjudication_and_provenance_pin")
    if isinstance(owner, Mapping):
        violations.extend(_check_owner_adjudication(f"{prefix}.owner_adjudication_and_provenance_pin", owner))
    return violations


def _extract_summary_row(cells: Sequence[str], status_col: int) -> tuple[str, str] | None:
    if not cells:
        return None
    if all(set(c.replace(" ", "")) <= {"-", ":"} and "-" in c for c in cells):
        return None
    first = cells[0].strip("`*_ ")
    low = first.lower()
    if not first or low.startswith(("(none", "none")) or first == "—":
        return None
    status = cells[status_col].strip("`*_ ").lower() if status_col < len(cells) else ""
    return first, status


def _parse_summary_table_rows(text: str) -> list[tuple[str, str]]:
    """Extract non-placeholder (waiver_id, status) rows from the Active Waivers Summary table."""
    in_summary = False
    in_table = False
    status_col = 2
    rows: list[tuple[str, str]] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            in_summary = "active waivers summary" in stripped.lower()
            in_table = False
            continue
        if not in_summary or not stripped.startswith("|"):
            in_table = False
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not in_table:
            if cells and cells[0].lower() == "waiver id":
                in_table = True
                lowered = [c.lower() for c in cells]
                status_col = lowered.index("status") if "status" in lowered else 2
            continue
        parsed = _extract_summary_row(cells, status_col)
        if parsed is not None:
            rows.append(parsed)
    return rows


def _check_summary_table_parity(
    text: str,
    waivers: Sequence[Any],
) -> list[str]:
    """Verify exact ID and status parity between Active Waivers Summary table and JSON block."""
    json_status_by_id: dict[str, str] = {}
    for entry in waivers:
        if isinstance(entry, Mapping) and entry.get("waiver_id"):
            json_status_by_id[str(entry["waiver_id"])] = str(entry.get("status") or "").strip().lower()

    violations: list[str] = []
    seen_summary_ids: set[str] = set()
    for table_id, table_status in _parse_summary_table_rows(text):
        if table_id in seen_summary_ids:
            violations.append(
                f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: duplicate summary table row for waiver {table_id!r}",
            )
            continue
        seen_summary_ids.add(table_id)
        if table_id not in json_status_by_id:
            violations.append(
                f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: summary table lists unbacked waiver {table_id!r} "
                "absent from schema-validated JSON block",
            )
            continue
        expected_status = json_status_by_id[table_id]
        if table_status != expected_status:
            violations.append(
                f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: summary table status mismatch for {table_id!r}: "
                f"table={table_status!r} != json={expected_status!r}",
            )

    for waiver_id, status in sorted(json_status_by_id.items()):
        if status == "active" and waiver_id not in seen_summary_ids:
            violations.append(
                f"{IRREDUCIBLE_LIMITS_REGISTER_REL}: active waiver {waiver_id!r} missing from Active Waivers Summary table",
            )
    return violations


def validate_irreducible_model_limits_register_payload(
    payload: Mapping[str, Any],
    *,
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    """Validate a parsed register payload against the JSON schema and semantic invariants."""
    schema = _load_register_schema(repo_root)
    validator = Draft202012Validator(schema)
    schema_errors = sorted(validator.iter_errors(dict(payload)), key=lambda e: list(e.absolute_path))
    violations = [_format_schema_error(err) for err in schema_errors]

    waivers = payload.get("active_waivers")
    if not isinstance(waivers, list):
        return violations

    seen_ids: set[str] = set()
    for idx, entry in enumerate(waivers):
        if not isinstance(entry, Mapping):
            continue
        waiver_id = entry.get("waiver_id")
        if isinstance(waiver_id, str) and waiver_id:
            if waiver_id in seen_ids:
                violations.append(f"active_waivers[{idx}]: duplicate waiver_id {waiver_id!r}")
            seen_ids.add(waiver_id)
        violations.extend(_check_waiver_entry_semantics(idx, entry))
    return violations


def load_irreducible_model_limits_register(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Load and parse the canonical JSON register embedded in docs/irreducible_model_limits_register.md."""
    reg_path = repo_root / IRREDUCIBLE_LIMITS_REGISTER_REL
    if not reg_path.is_file():
        raise FileNotFoundError(f"irreducible model-limits register not found: {IRREDUCIBLE_LIMITS_REGISTER_REL}")
    text = read_confined_text(reg_path, allowed_roots=(str(repo_root.resolve()),))
    payload, parse_errors = _extract_register_json_block(text)
    if parse_errors or payload is None:
        raise ValueError("; ".join(parse_errors))
    return payload


def validate_irreducible_model_limits_register(
    repo_root: Path = REPO_ROOT,
) -> CheckResult:
    """Tier 1.5(d): fail closed on missing/malformed Irreducible Model-Limits Register entries."""
    reg_path = repo_root / IRREDUCIBLE_LIMITS_REGISTER_REL
    if not reg_path.is_file():
        return CheckResult(
            "tier15_irreducible_model_limits_register",
            False,
            f"missing required governance register: {IRREDUCIBLE_LIMITS_REGISTER_REL}",
            {"entry_count": 0, "active_waiver_count": 0, "violation_count": 1},
        )
    try:
        text = read_confined_text(reg_path, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError) as exc:
        return CheckResult(
            "tier15_irreducible_model_limits_register",
            False,
            str(exc),
            {"entry_count": 0, "active_waiver_count": 0, "violation_count": 1},
        )

    payload, parse_errors = _extract_register_json_block(text)
    if parse_errors or payload is None:
        return CheckResult(
            "tier15_irreducible_model_limits_register",
            False,
            "; ".join(parse_errors),
            {"entry_count": 0, "active_waiver_count": 0, "violation_count": len(parse_errors) or 1},
        )

    try:
        violations = validate_irreducible_model_limits_register_payload(payload, repo_root=repo_root)
    except (OSError, ValueError) as exc:
        return CheckResult(
            "tier15_irreducible_model_limits_register",
            False,
            str(exc),
            {"entry_count": 0, "active_waiver_count": 0, "violation_count": 1},
        )

    waivers = payload.get("active_waivers") if isinstance(payload.get("active_waivers"), list) else []
    violations.extend(_check_summary_table_parity(text, waivers))

    active_count = sum(
        1 for entry in waivers if isinstance(entry, Mapping) and entry.get("status") == "active"
    )
    return CheckResult(
        "tier15_irreducible_model_limits_register",
        not violations,
        (
            f"verified {IRREDUCIBLE_LIMITS_REGISTER_REL} "
            f"(schema_version={payload.get('schema_version')}, entries={len(waivers)}, active={active_count})"
            if not violations
            else "; ".join(violations)
        ),
        {
            "schema_version": payload.get("schema_version"),
            "entry_count": len(waivers),
            "active_waiver_count": active_count,
            "violation_count": len(violations),
        },
    )
