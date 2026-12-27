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
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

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
_RATIO_ROW_FN_RE = re.compile(r"^_?(?:row_a5_value|.*_a5_value|compute_a5_row)$")
_RATIO_GATE_FN_RE = re.compile(r"^_?(?:a5_gate|evaluate_a5_gate|compute_a5_gate)$")

_STRUCTURAL_OVERRIDE_KEYS: frozenset[str] = frozenset({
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
    "num_agents",
    "payload",
    "platform",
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
    "voyage_overrides",
    "worker",
})
_NESTED_PARAM_CONTAINER_KEYS: frozenset[str] = frozenset({
    "parameter_overrides",
    "engine_overrides",
    "transmission_overrides",
    "pathogen_overrides",
    "overrides",
})
_DEFAULT_ZERO_PARAMS: frozenset[str] = frozenset({
    "dining_rotation_probability",
    "flush_aerosol_fraction",
})
_INACTIVE_STRINGS: frozenset[str] = frozenset({"", "none", "off", "default", "false"})

_REGISTER_CACHE: dict[tuple[str, tuple[int, int] | None], frozenset[str]] = {}
_FROZEN_SPAN_CACHE: dict[tuple[str, tuple[int, int] | None], dict[str, tuple[float, float]]] = {}


def _stat_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def load_registered_parameter_tokens(repo_root: Path = REPO_ROOT) -> frozenset[str]:
    """Parse registered parameter identifiers from ``docs/parameter_provenance_register.md``."""
    reg_path = repo_root / PROVENANCE_REGISTER_REL
    sig = _stat_sig(reg_path)
    if sig is None:
        raise FileNotFoundError(f"parameter provenance register not found: {PROVENANCE_REGISTER_REL}")
    cache_key = (str(repo_root.resolve()), sig)
    cached = _REGISTER_CACHE.get(cache_key)
    if cached is not None:
        return cached
    text = read_confined_text(reg_path, allowed_roots=(str(repo_root.resolve()),))
    tokens: set[str] = set()
    for match in _BACKTICK_TOKEN_RE.findall(text):
        low = match.strip().lower()
        if not low:
            continue
        tokens.add(low)
        if "." in low:
            tokens.add(low.rsplit(".", 1)[-1])
    frozen = frozenset(tokens)
    _REGISTER_CACHE[cache_key] = frozen
    return frozen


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
        if param_key.lower() in _DEFAULT_ZERO_PARAMS and float(value) == 0.0:
            return True
    if isinstance(value, Mapping):
        if not value:
            return True
        if value.get("enabled") is False:
            return True
    return False


def _record_override_mapping(
    mapping: Mapping[str, Any],
    out: dict[str, list[Any]],
    *,
    allow_structural_skip: bool = True,
) -> None:
    for raw_key, val in mapping.items():
        key = str(raw_key).strip()
        if not key:
            continue
        low = key.lower()
        if low in _NESTED_PARAM_CONTAINER_KEYS:
            if isinstance(val, Mapping):
                _record_override_mapping(val, out, allow_structural_skip=True)
            continue
        if allow_structural_skip and low in _STRUCTURAL_OVERRIDE_KEYS:
            continue
        if isinstance(val, Mapping) and low == "transmission":
            _record_override_mapping(val, out, allow_structural_skip=True)
            continue
        out.setdefault(key, []).append(val)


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


def _collect_design_py_arm_params(design_py: Path, repo_root: Path, out: dict[str, list[Any]]) -> None:
    if not design_py.is_file():
        return
    try:
        src = read_confined_text(design_py, allowed_roots=(str(repo_root.resolve()),))
        tree = ast.parse(src, filename=str(design_py))
    except (OSError, SyntaxError, ValueError):
        return
    for node in tree.body:
        targets: list[str] = []
        val_node: ast.AST | None = None
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            val_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target.id]
            val_node = node.value
        if val_node is None or not any(t in ("ARMS", "ARM_SPECS", "OVERRIDES") for t in targets):
            continue
        try:
            literal = ast.literal_eval(val_node)
        except (ValueError, SyntaxError):
            continue
        if isinstance(literal, Mapping):
            _record_override_mapping(literal, out)
        elif isinstance(literal, (list, tuple)):
            for item in literal:
                if isinstance(item, Mapping):
                    _record_override_mapping(item, out)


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
    target_arm_id = None
    if isinstance(block, Mapping) and isinstance(block.get("args"), Mapping):
        raw_arm = block["args"].get("arm_id")
        if isinstance(raw_arm, str) and raw_arm.strip():
            target_arm_id = raw_arm.strip()
    arms = design_doc.get("arms")
    if not isinstance(arms, Sequence) or isinstance(arms, (str, bytes)):
        return
    for arm in arms:
        if not isinstance(arm, Mapping):
            continue
        if target_arm_id and str(arm.get("arm_id") or "") != target_arm_id:
            continue
        ov = arm.get("overrides")
        if isinstance(ov, Mapping):
            _record_override_mapping(ov, out)


def _collect_campaign_active_parameters(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, list[Any]]:
    """Collect active campaign parameter values from spec, block, design JSON, and design.py."""
    collected: dict[str, list[Any]] = {}
    block = (spec.get("blocks") or {}).get(block_name)
    block_map = block if isinstance(block, Mapping) else None

    for doc in (spec, block_map):
        if not isinstance(doc, Mapping):
            continue
        for container in _NESTED_PARAM_CONTAINER_KEYS:
            sub = doc.get(container)
            if isinstance(sub, Mapping):
                _record_override_mapping(sub, collected)
        arms = doc.get("arms")
        if isinstance(arms, Sequence) and not isinstance(arms, (str, bytes)):
            for arm in arms:
                if isinstance(arm, Mapping):
                    _record_override_mapping(arm, collected)
    if block_map is not None and isinstance(block_map.get("args"), Mapping):
        _record_override_mapping(block_map["args"], collected)

    design_ref = spec.get("design")
    if block_map is not None and isinstance(block_map.get("args"), Mapping):
        design_ref = block_map["args"].get("design") or design_ref
    design_doc = _load_json_if_exists(design_ref, repo_root)
    _collect_design_json_params(design_doc, block_map, collected)

    search_dirs: list[Path] = []
    if campaign_dir is not None:
        search_dirs.append(campaign_dir)
    if block_map is not None and isinstance(block_map.get("worker"), str):
        try:
            worker_path = resolve_repo_path_strict(block_map["worker"], repo_root)
            if worker_path.parent not in search_dirs:
                search_dirs.append(worker_path.parent)
        except ValueError:
            # Worker paths outside repo_root are rejected separately by Tier 1/2 path confinement.
            worker_path = None
    for directory in search_dirs:
        _collect_design_py_arm_params(directory / "design.py", repo_root, collected)
    return collected


def _check_frozen_sweep_parameter(
    param_name: str,
    active_values: Sequence[Any],
    bounds: tuple[float, float],
) -> list[str]:
    lo, hi = bounds
    numeric_vals: list[float] = []
    violations: list[str] = []
    for raw in active_values:
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            val = float(raw)
            if not math.isfinite(val):
                violations.append(f"frozen sweep-only parameter {param_name!r} has non-finite value {raw!r}")
                continue
            numeric_vals.append(val)
        else:
            violations.append(f"frozen sweep-only parameter {param_name!r} has non-numeric active value {raw!r}")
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


def validate_parameter_provenance_and_frozen_sweeps(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    frozen_sweep_spans: Mapping[str, tuple[float, float]] | None = None,
) -> CheckResult:
    """Tier 1.5(a): reject unregistered active parameters and single-point frozen-sweep adoption."""
    try:
        registered = load_registered_parameter_tokens(repo_root)
    except (FileNotFoundError, OSError, ValueError) as exc:
        return CheckResult("tier15_parameter_provenance", False, str(exc), {})

    spans = dict(frozen_sweep_spans) if frozen_sweep_spans is not None else load_frozen_sweep_spans(repo_root)
    spans_lower = {k.lower(): v for k, v in spans.items()}
    collected = _collect_campaign_active_parameters(
        spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
    )

    violations: list[str] = []
    active_checked: dict[str, list[Any]] = {}
    for param_name, values in sorted(collected.items()):
        active_vals = [v for v in values if not _is_inactive_default(param_name, v)]
        if not active_vals:
            continue
        active_checked[param_name] = active_vals
        low = param_name.lower()
        leaf = low.rsplit(".", 1)[-1]
        span = spans_lower.get(low) or spans_lower.get(leaf)
        if span is not None:
            violations.extend(_check_frozen_sweep_parameter(param_name, active_vals, span))
            continue
        if low not in registered and leaf not in registered:
            violations.append(
                f"active non-default campaign parameter {param_name!r}={active_vals[0]!r} "
                f"absent from {PROVENANCE_REGISTER_REL}",
            )

    return CheckResult(
        "tier15_parameter_provenance",
        not violations,
        f"all {len(active_checked)} active non-default campaign parameters verified against provenance register"
        if not violations
        else "; ".join(violations),
        {
            "active_parameters_checked": sorted(active_checked.keys()),
            "frozen_sweep_spans": {k: list(v) for k, v in spans.items()},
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
    agents = [
        KorkinAgent(
            agent_id=i,
            role="passenger",
            immune=False,
            home_zone="Cab_1",
            dining_zone="Cab_1",
            work_zone="Cab_1",
            free_zone="Cab_1",
            schedule=["Free"] * 24,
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
    violations: list[str] = []
    per_pathogen: dict[str, dict[str, float]] = {}
    for pathogen_id in NON_ENTERIC_ISOLATION_PATHOGENS:
        dose_off = float(evaluator(pathogen_id, False))
        dose_on = float(evaluator(pathogen_id, True))
        abs_diff = abs(dose_on - dose_off)
        if not (math.isfinite(dose_off) and math.isfinite(dose_on)):
            violations.append(
                f"enteric-only intervention {active_interventions or ['sanitary_exit_hand_wash']} "
                f"produced non-finite dose on {pathogen_id}: off={dose_off}, on={dose_on}",
            )
            continue
        rel_drift_pct = (
            (abs_diff / abs(dose_off)) * 100.0
            if abs(dose_off) > 0.0
            else (100.0 if abs_diff > 0.0 else 0.0)
        )
        per_pathogen[pathogen_id] = {
            "dose_off": round(dose_off, 8),
            "dose_on": round(dose_on, 8),
            "rel_drift_pct": round(rel_drift_pct, 6),
        }
        if abs_diff > 0.0 or rel_drift_pct > 0.0:
            violations.append(
                f"enteric-only intervention {active_interventions or ['sanitary_exit_hand_wash']} "
                f"caused {rel_drift_pct:.4f}% (> 0.0%) dose drift on {pathogen_id} "
                f"(off={dose_off:.6f}, on={dose_on:.6f})",
            )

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


def _resolve_reducer_path(
    spec: Mapping[str, Any],
    block_name: str,
    campaign_dir: Path | None,
    repo_root: Path,
    reducer_path: Path | str | None,
) -> tuple[Path | None, list[str]]:
    raw_ref: Any = reducer_path
    if raw_ref is None:
        block = (spec.get("blocks") or {}).get(block_name)
        if isinstance(block, Mapping):
            raw_ref = block.get("readout") or block.get("reducer")
    if raw_ref is None:
        raw_ref = spec.get("readout") or spec.get("reducer")
    if isinstance(raw_ref, Path):
        if raw_ref.is_file():
            return raw_ref, []
        return None, [f"declared ratio reducer not found: {raw_ref}"]
    if isinstance(raw_ref, str) and raw_ref.strip():
        try:
            resolved = resolve_repo_path_strict(raw_ref.strip(), repo_root)
        except ValueError as exc:
            return None, [f"invalid reducer path {raw_ref!r}: {exc}"]
        if not resolved.is_file():
            return None, [f"declared ratio reducer not found: {raw_ref}"]
        return resolved, []
    if campaign_dir is not None:
        candidate = campaign_dir / "reduce.py"
        if candidate.is_file():
            return candidate, []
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
        if not (isinstance(val, (int, float)) and not isinstance(val, bool) and math.isinf(float(val)) and float(val) > 0.0):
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
    mod = reducer_module
    resolved_path: Path | None = None
    if mod is None:
        resolved_path, path_errs = _resolve_reducer_path(
            spec, block_name, campaign_dir, repo_root, reducer_path,
        )
        if path_errs:
            return CheckResult("tier15_ratio_reducer_inf_guard", False, "; ".join(path_errs), {"probed": False})
        if resolved_path is None:
            return CheckResult(
                "tier15_ratio_reducer_inf_guard",
                True,
                "no campaign reducer declared",
                {"probed": False},
            )
        try:
            mod = load_isolated_campaign_module(resolved_path, "launch_gate_t15_reducer")
        except Exception as exc:
            return CheckResult(
                "tier15_ratio_reducer_inf_guard",
                False,
                f"failed to load reducer {resolved_path}: {exc}",
                {"probed": False, "reducer_path": str(resolved_path)},
            )

    row_fns = [
        (name, getattr(mod, name))
        for name in sorted(dir(mod))
        if _RATIO_ROW_FN_RE.match(name) and callable(getattr(mod, name))
    ]
    gate_fns = [
        (name, getattr(mod, name))
        for name in sorted(dir(mod))
        if _RATIO_GATE_FN_RE.match(name) and callable(getattr(mod, name))
    ]
    if not row_fns and not gate_fns:
        return CheckResult(
            "tier15_ratio_reducer_inf_guard",
            True,
            "readout module defines no A5/ratio estimator",
            {"probed": False, "reducer_path": str(resolved_path) if resolved_path else None},
        )

    violations: list[str] = []
    for name, fn in row_fns:
        violations.extend(_probe_row_ratio_callable(name, fn))
    for name, fn in gate_fns:
        violations.extend(_probe_gate_ratio_callable(name, fn))

    return CheckResult(
        "tier15_ratio_reducer_inf_guard",
        not violations,
        "ratio reducer preserves zero-denominator +inf rows"
        if not violations
        else "; ".join(violations),
        {
            "probed": True,
            "reducer_path": str(resolved_path) if resolved_path else None,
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
    )
    return TierResult(
        tier=1.5,
        name="tier15_scientific_anticheat_gate",
        passed=all(chk.passed for chk in checks),
        duration_seconds=time.monotonic() - start,
        checks=checks,
    )
