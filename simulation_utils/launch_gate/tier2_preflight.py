"""Tier 2 real-entrypoint 0-epoch + fault-injection launch gate.

Verifies before submission (fast < 0.5 s checks short-circuiting before
expensive 0-epoch worker & CONTAM initialization):
  1. Nested Greg Mortimer holdout firewall across spec, block args, and design JSON.
  2. Real 0-epoch ShipSimulation + orchestrator_epoch._order_exempt_ids crew-exemption
     inspection ([0.20, 0.30], zero closed nonessential decks, departmental viability,
     strict class_roster denominator, mandatory crew_berthing, fail-closed spatial_layout).
  3. Live constants_evidence parity against picard_framework.covid_theta_fit.
  4. Fast (< 1 s) VSP escalation (ADV-098) & 5-hull < 1% 168-h null FWER (ADV-088).
  5. Fault-injection self-checks (>= 9/9 probes: stale constants, crew Probes A–F,
     corrupt CONTAM emission, unpinned manifest/inline bootstrap, ADV-098 deadlock,
     ADV-088 5-hull FWER, ADV-101 Stan confirmation diagnostics, ADV-104 axis screen).
  6. Real production entrypoint instantiation at 0 epochs.
  7. CONTAM commissioning via tools.contam_commissioned_check + native HVAC parity.
  8. Fast (< 5 s) populated-backlog syndromic surveillance & campaign-roster smoke check.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import math
import shutil
import sys
import time
import uuid
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

from simulation_utils.launch_gate.models import (
    CLOSED_NONESSENTIAL_ZONE_FUNCTIONS,
    CONTAM_DEFAULT_TOLERANCE,
    CREW_EXEMPT_SHARE_RANGE,
    DEFAULT_CONTAM_PLATFORMS,
    FORBIDDEN_HOLDOUT_TOKENS,
    REPO_ROOT,
    CheckResult,
    TierResult,
    bind_epoch_override_argv,
    is_gm_holdout_spec_or_block,
    is_gm_holdout_target,
    load_isolated_campaign_module,
    make_confined_tempdir,
    read_confined_json,
    read_confined_text,
    resolve_repo_path_strict,
)
from simulation_utils.launch_gate.surveillance_smoke import verify_surveillance_backlog_smoke
from simulation_utils.launch_gate.tier1_manifest import (
    validate_manifest_pins,
    validate_no_inline_bootstrap,
)

_ESSENTIAL_DEPARTMENTS = (
    "function:galley",
    "function:engineering",
    "function:bridge",
    "function:medical",
)
_ESSENTIAL_CREW_CLASSES = (
    "Hotel_Steward",
    "crew_galley",
    "crew_engineering",
    "crew_bridge",
    "crew_medical",
)
_FIVE_HULL_COMPLEMENTS = (
    ("expedition_cruise_450", 450),
    ("classic_cruise_1900", 1910),
    ("isakbaeva_c1", 3306),
    ("explorer_seas_06", 4428),
    ("mega_cruise_5000", 7000),
)
_GT_ABS_TOL_DAYS = 0.05
_GROWTH_ABS_TOL = 0.015
_ISR_ABS_TOL = 0.015
_ZERO_EPOCH_CREW_CACHE: dict[
    tuple[str, str, str, tuple[int, int] | None, int],
    tuple[tuple[tuple[tuple[str, Any], ...], ...], dict[str, Any], dict[str, str]],
] = {}
_LIVE_COVID_CONSTANTS_CACHE: dict[tuple[str, tuple[int, int] | None], dict[str, float]] = {}
_DEFAULT_CRUSHER_CFG_CACHE: dict[tuple[str, tuple[int, int] | None], dict[str, Any]] = {}
_CONTAM_COMMISSIONING_CACHE: dict[tuple[Any, ...], tuple[str, ...]] = {}
_CONTAM_PATH_MAP_FILENAME = "path_map.json"
_VSP_OVERRIDE_CONTAINER_KEYS = (
    "config_overrides",
    "cfg_overrides",
    "crusher_config_overrides",
    "config_override",
)
_VSP_OVERRIDE_SECTION_KEYS = (
    "escalation",
    "clinical_rdt",
    "syndromic_noise",
    "vsp_surveillance",
)


def _file_stat_sig(path: Path) -> tuple[int, int] | None:
    """Return ``(mtime_ns, size)`` for *path* if it exists as a file, else ``None``."""
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def clear_tier2_caches() -> None:
    """Clear memoized Tier 2 immutable 0-epoch fixtures and invariant caches."""
    _ZERO_EPOCH_CREW_CACHE.clear()
    _LIVE_COVID_CONSTANTS_CACHE.clear()
    _DEFAULT_CRUSHER_CFG_CACHE.clear()
    _CONTAM_COMMISSIONING_CACHE.clear()


def _load_python_module(path: Path, module_name: str) -> Any:
    return load_isolated_campaign_module(path, module_name)


def _load_linked_json(raw_path: Any, repo_root: Path) -> dict[str, Any] | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    resolved = resolve_repo_path_strict(raw_path.strip(), repo_root)
    if not resolved.is_file():
        return None
    data = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    return data if isinstance(data, dict) else None


def _collect_linked_docs(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    repo_root: Path,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    block_args = (block or {}).get("args") or {}
    design_rel = block_args.get("design") or spec.get("design")
    manifest_rel = spec.get("manifest")
    design = _load_linked_json(design_rel, repo_root)
    manifest = _load_linked_json(manifest_rel, repo_root)
    return design, manifest


def _scan_holdout_firewall(payload: Any, label: str) -> list[str]:
    serialized = json.dumps(payload, default=str)
    violations: list[str] = []
    for token in FORBIDDEN_HOLDOUT_TOKENS:
        if token in serialized:
            violations.append(f"holdout firewall violation in {label}: token {token!r} found")
    return violations


def _build_entry_args(
    campaign_name: str,
    spec: Mapping[str, Any],
    block_name: str,
) -> SimpleNamespace:
    return SimpleNamespace(
        campaign=campaign_name,
        block=block_name,
        platform=str(spec.get("platform") or "diamond_princess"),
        epochs=0,
        manifest=spec.get("manifest"),
        pathogen_id=spec.get("pathogen_id") or spec.get("pathogen") or "covid",
        bundle=spec.get("bundle"),
        index=0,
    )


def _is_schema_min_one_epoch_rejection(violations: Sequence[str]) -> bool:
    """Return True when a worker's JSON schema enforces ``run/num_epochs >= 1``."""
    combined = " ".join(violations).lower()
    return "run/num_epochs" in combined and "minimum of 1" in combined


def _inject_zero_epochs_flag(argv: list[str], worker_text: str) -> list[str] | None:
    """Return a copy of argv pinned to 0 epochs when the worker CLI accepts it."""
    return bind_epoch_override_argv(argv, worker_text, 0)


def _run_zero_epoch_via_tier_manifest(
    manifest_path: Path,
    tier: str,
    seed: int,
    repo_root: Path,
) -> tuple[list[str], dict[str, Any]]:
    """Instantiate a tier-driven manifest run at 0 epochs through ShipSimulation."""
    mega_dir = str(repo_root / "picard_framework" / "runs" / "mega_cruise_campaign")
    if mega_dir not in sys.path:
        sys.path.insert(0, mega_dir)
    from campaign_runner import generate_tier_runs

    from picard_framework.run_spec import PicardRunSpec
    from picard_framework.simulation.ship_simulation import ShipSimulation

    manifest = read_confined_json(manifest_path, allowed_roots=(str(repo_root.resolve()),))
    matched_spec: dict[str, Any] | None = None
    for _run_id, raw_spec in generate_tier_runs(manifest, tier):
        if int(raw_spec["run"]["random_seed"]) == int(seed):
            matched_spec = raw_spec
            break
    if matched_spec is None:
        return [f"seed {seed} not found in manifest tier {tier!r}"], {}
    if is_gm_holdout_target(matched_spec.get("platform"), matched_spec.get("scenario_id")):
        return ["holdout firewall: refusing to instantiate Greg Mortimer simulation"], {}
    zero_spec = json.loads(json.dumps(matched_spec))
    zero_spec.setdefault("run", {})["num_epochs"] = 0
    run_spec = PicardRunSpec.from_picard_dict(str(repo_root), zero_spec)
    sim = ShipSimulation(run_spec)
    with contextlib.redirect_stdout(io.StringIO()):
        run_result = sim.run()
    return [], {"mode": "tier_zero_epoch", "result_type": type(run_result).__name__}


@contextlib.contextmanager
def _working_directory(cwd: Path | None) -> Iterator[None]:
    """Run a block with an explicit working directory when provided."""
    if cwd is None:
        yield
        return
    with contextlib.chdir(cwd):
        yield


def _invoke_worker_zero_epoch(
    worker_path: Path,
    argv: list[str],
    expected_artifact: Path,
    extra_artifacts: Sequence[Path] = (),
    *,
    cwd: Path | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Invoke a real production worker main() in-process at 0 epochs."""
    mod_name = f"launch_gate_t2_{uuid.uuid4().hex[:8]}"
    with _working_directory(cwd):
        module = _load_python_module(worker_path, mod_name)
    main_fn = getattr(module, "main", None)
    if not callable(main_fn):
        return [f"worker {worker_path.name} has no callable main(argv)"], {}
    buf = io.StringIO()
    try:
        with _working_directory(cwd), contextlib.redirect_stdout(buf):
            rc = main_fn(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if code != 0:
            return [f"0-epoch worker exited non-zero ({code}): {exc}"], {}
        rc = 0
    except Exception as exc:  # noqa: BLE001
        return [f"0-epoch worker raised {type(exc).__name__}: {exc}"], {}
    if rc not in (0, None):
        return [f"0-epoch worker returned non-zero exit code {rc}"], {}
    metrics: dict[str, Any] = {
        "mode": "worker_zero_epoch",
        "artifact": expected_artifact.name,
        "extra_artifacts": [path.name for path in extra_artifacts],
    }
    if expected_artifact.is_file() and expected_artifact.suffix == ".json":
        payload = read_confined_json(
            expected_artifact,
            allowed_roots=(str(expected_artifact.parent.resolve()),),
        )
        violations = _scan_holdout_firewall(payload, expected_artifact.name)
        if violations:
            return violations, metrics
        metrics["artifact_keys"] = len(payload) if isinstance(payload, dict) else 0
    return [], metrics


def _resolve_t2_worker_target(
    spec: Mapping[str, Any],
    block_name: str,
    repo_root: Path,
) -> tuple[Mapping[str, Any] | None, Path | None, int | None, CheckResult | None]:
    block = (spec.get("blocks") or {}).get(block_name)
    if not isinstance(block, Mapping):
        return None, None, None, CheckResult(
            "real_entrypoint_zero_epoch", False, f"missing block {block_name!r}",
        )
    if is_gm_holdout_spec_or_block(spec, block_name, block, repo_root=repo_root):
        return None, None, None, CheckResult(
            "real_entrypoint_zero_epoch",
            False,
            "holdout firewall: Greg Mortimer execution blocked in launch gate",
        )
    worker_rel = block.get("worker")
    if not isinstance(worker_rel, str) or not worker_rel.strip():
        return None, None, None, CheckResult(
            "real_entrypoint_zero_epoch", False, f"block {block_name!r} missing worker",
        )
    worker_path = resolve_repo_path_strict(worker_rel, repo_root)
    if not worker_path.is_file():
        return None, None, None, CheckResult(
            "real_entrypoint_zero_epoch", False, f"worker not found: {worker_rel}",
        )
    seeds = block.get("seeds") or []
    if not seeds:
        return None, None, None, CheckResult(
            "real_entrypoint_zero_epoch", False, f"block {block_name!r} has empty seeds",
        )
    return block, worker_path, int(seeds[0]), None


def verify_real_entrypoint_zero_epoch(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> CheckResult:
    """Invoke the real production campaign entrypoint at 0 epochs (no proxy builders)."""
    block, worker_path, first_seed, err = _resolve_t2_worker_target(spec, block_name, repo_root)
    if err is not None or block is None or worker_path is None or first_seed is None:
        return err or CheckResult("real_entrypoint_zero_epoch", False, "invalid worker target")

    resolved_repo_root = Path(repo_root).resolve()

    if block.get("tier") and spec.get("manifest"):
        manifest_path = resolve_repo_path_strict(str(spec["manifest"]), resolved_repo_root)
        with _working_directory(resolved_repo_root):
            violations, metrics = _run_zero_epoch_via_tier_manifest(
                manifest_path, str(block["tier"]), first_seed, resolved_repo_root,
            )
        return CheckResult(
            "real_entrypoint_zero_epoch",
            not violations,
            "0-epoch tier instantiation verified" if not violations else "; ".join(violations),
            metrics,
        )

    from deploy.aws import campaign_entrypoint as ep

    resolved_dir = campaign_dir or (resolved_repo_root / "campaigns")
    entry_args = _build_entry_args(str(spec.get("name") or block_name), spec, block_name)
    worker_text = read_confined_text(worker_path, allowed_roots=(str(resolved_repo_root),))

    with make_confined_tempdir(resolved_repo_root, "launch_gate_t2_") as tmp_path:
        try:
            with _working_directory(resolved_repo_root):
                command, artifact, extra_artifacts = ep.resolve_entry_command(
                    resolved_dir, dict(spec), dict(block), first_seed, tmp_path, entry_args,
                )
        except SystemExit as exc:
            return CheckResult(
                "real_entrypoint_zero_epoch",
                False,
                f"entry hook failed for {block_name!r}: {exc}",
            )
        raw_argv = command[2:] if len(command) >= 2 and command[0] == sys.executable else command[1:]
        zero_argv = _inject_zero_epochs_flag(list(raw_argv), worker_text)
        if zero_argv is None:
            return CheckResult(
                "real_entrypoint_zero_epoch",
                False,
                f"worker {block.get('worker')} does not expose --num-epochs, --epochs-override, "
                "or --epochs for 0-epoch preflight",
            )
        violations, metrics = _invoke_worker_zero_epoch(
            worker_path,
            zero_argv,
            artifact,
            extra_artifacts=extra_artifacts,
            cwd=resolved_repo_root,
        )
        if violations and _is_schema_min_one_epoch_rejection(violations):
            one_argv = bind_epoch_override_argv(list(raw_argv), worker_text, 1)
            if one_argv is not None:
                violations, metrics = _invoke_worker_zero_epoch(
                    worker_path,
                    one_argv,
                    artifact,
                    extra_artifacts=extra_artifacts,
                    cwd=resolved_repo_root,
                )
                if not violations:
                    metrics["mode"] = "worker_schema_min_epoch"
                    metrics["preflight_epochs"] = 1
    return CheckResult(
        "real_entrypoint_zero_epoch",
        not violations,
        "real production entrypoint 0-epoch verified" if not violations else "; ".join(violations),
        metrics,
    )


def _select_protocol_candidates(
    protocols_data: Mapping[str, Any],
    target_protocol_ids: Sequence[str] | None,
) -> tuple[list[Any], list[str]]:
    protocols = protocols_data.get("protocols")
    if isinstance(protocols, Mapping):
        candidates: list[Any] = list(protocols.values())
    elif isinstance(protocols, list):
        candidates = list(protocols)
    else:
        return [protocols_data], []
    if not target_protocol_ids:
        return candidates, []
    wanted = {str(pid) for pid in target_protocol_ids if pid}
    selected = [
        item for item in candidates
        if isinstance(item, Mapping) and str(item.get("protocol_id") or "") in wanted
    ]
    found_ids = {
        str(item.get("protocol_id"))
        for item in selected
        if isinstance(item, Mapping)
    }
    missing = sorted(wanted - found_ids)
    violations = (
        [f"scheduled_protocol_id not found in protocols file: {missing}"]
        if missing
        else []
    )
    return selected, violations


def _extract_sop017_rules(
    protocols_data: Mapping[str, Any],
    *,
    target_protocol_ids: Sequence[str] | None = None,
) -> tuple[list[Mapping[str, Any]], list[str]]:
    candidates, missing_errors = _select_protocol_candidates(protocols_data, target_protocol_ids)
    rules: list[Mapping[str, Any]] = []
    for item in candidates:
        if not isinstance(item, Mapping):
            continue
        if isinstance(item.get("modifiers"), Mapping):
            params = item["modifiers"]
        elif isinstance(item.get("parameters"), Mapping):
            params = item["parameters"]
        else:
            params = item
        has_exempt = (
            "exempt_work_zones" in params
            or "exempt_crew_fraction" in params
            or "exempt_fraction" in params
            or "exempt_fraction_denominator" in params
            or params.get("confine_all_to_quarters") is True
        )
        if has_exempt:
            rules.append(params)
    return rules, missing_errors


def _scenario_entry_from_catalog(
    scenario_id: str | None,
    repo_root: Path,
) -> Mapping[str, Any] | None:
    if not scenario_id:
        return None
    scenarios_path = repo_root / "data" / "scenarios" / "covid_hull_scenarios.json"
    if not scenarios_path.is_file():
        return None
    data = read_confined_json(scenarios_path, allowed_roots=(str(repo_root.resolve()),))
    for entry in data.get("scenarios") or ():
        if isinstance(entry, Mapping) and entry.get("scenario_id") == scenario_id:
            return entry
    return None


def _matching_design_arm_overrides(
    block: Mapping[str, Any] | None,
    design: Mapping[str, Any] | None,
) -> Mapping[str, Any]:
    if not isinstance(design, Mapping):
        return {}
    arms = design.get("arms")
    if not isinstance(arms, list):
        return {}
    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    target_arm = str(bargs.get("arm_id") or "")
    for arm in arms:
        if isinstance(arm, Mapping) and target_arm and arm.get("arm_id") == target_arm:
            ov = arm.get("overrides")
            if isinstance(ov, Mapping):
                return ov
    return {}


def _resolve_platform_for_protocols(
    spec: Mapping[str, Any],
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
    repo_root: Path,
    *,
    block: Mapping[str, Any] | None = None,
) -> Path | None:
    candidates: list[str] = []
    arm_ov = _matching_design_arm_overrides(block, design)
    for doc in (arm_ov, spec, design or {}, manifest or {}):
        for key in ("platform_id", "platform"):
            plat = doc.get(key)
            if isinstance(plat, str) and plat.strip():
                candidates.append(plat.strip())
        scenario = str(doc.get("scenario_id") or "")
        entry = _scenario_entry_from_catalog(scenario or None, repo_root)
        if entry and entry.get("platform_id"):
            candidates.append(str(entry["platform_id"]))
        if "diamond_princess" in scenario:
            candidates.extend(("diamond_princess_dedicated", "diamond_princess"))
        if "greg_mortimer" in scenario:
            candidates.append("greg_mortimer")
    for name in dict.fromkeys(candidates):
        candidate_dir = repo_root / "data" / "platforms" / name
        if (candidate_dir / "spatial_layout.json").is_file():
            return candidate_dir
    return None


def _crew_counts_from_scenario(
    scenario_id: str | None,
    repo_root: Path,
) -> dict[str, int] | None:
    """Load authoritative crew role-class counts from covid_hull_scenarios.json."""
    entry = _scenario_entry_from_catalog(scenario_id, repo_root)
    if entry is None:
        return None
    counts = {
        str(role["class_id"]): int(role["count"])
        for role in (entry.get("role_classes") or ())
        if isinstance(role, Mapping)
        and role.get("role_group") == "crew"
        and role.get("class_id")
        and int(role.get("count") or 0) > 0
    }
    return counts or None


def _resolve_crew_class_counts(
    spec: Mapping[str, Any],
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
    repo_root: Path,
) -> dict[str, int] | None:
    for doc in (spec, design or {}, manifest or {}):
        raw = doc.get("crew_class_counts")
        if isinstance(raw, Mapping) and raw:
            return {str(k): int(v) for k, v in raw.items() if int(v) > 0}
    scenario_id = (
        (design or {}).get("scenario_id")
        or spec.get("scenario_id")
        or (manifest or {}).get("scenario_id")
    )
    return _crew_counts_from_scenario(str(scenario_id) if scenario_id else None, repo_root)


def _resolve_target_protocol_ids(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
) -> list[str]:
    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    arm_ov = _matching_design_arm_overrides(block, design)
    found: list[str] = []
    for container in (spec, block or {}, bargs, arm_ov, design or {}, manifest or {}):
        if not isinstance(container, Mapping):
            continue
        pid = container.get("scheduled_protocol_id")
        if isinstance(pid, str) and pid.strip() and pid.strip() not in found:
            found.append(pid.strip())
    return found


def _estimate_assigned_exempt_share(
    rule: Mapping[str, Any],
    resolved_zones: set[str],
    spatial_layout: Mapping[str, Any] | None,
    crew_class_counts: Mapping[str, int] | None = None,
) -> float | None:
    raw_frac = rule.get("exempt_crew_fraction", rule.get("exempt_fraction"))
    if raw_frac is None:
        return None
    if isinstance(raw_frac, Mapping):
        if not crew_class_counts:
            return None
        total_crew = sum(int(v) for v in crew_class_counts.values())
        if total_crew <= 0:
            return None
        exempt_classes = rule.get("exempt_classes") or list(raw_frac.keys())
        exempt_est = sum(
            int(crew_class_counts.get(str(cls), 0)) * float(raw_frac.get(str(cls), 1.0))
            for cls in exempt_classes
        )
        return exempt_est / total_crew
    frac = float(raw_frac)
    denom = str(rule.get("exempt_fraction_denominator") or "class_roster").strip().lower()
    if denom == "class_roster" or spatial_layout is None:
        return frac
    total_zones = len(spatial_layout.get("zones") or [])
    if total_zones <= 0:
        return None
    return frac * (len(resolved_zones) / total_zones)


def _check_closed_nonessential_zones(
    idx: int,
    spec_tokens: Sequence[str],
    matched: set[str],
    zones: Sequence[Any],
) -> list[str]:
    violations: list[str] = []
    for tok in spec_tokens:
        lowered = tok.strip().lower()
        if lowered.startswith("function:"):
            fn = lowered.split(":", 1)[1].strip()
            if fn in CLOSED_NONESSENTIAL_ZONE_FUNCTIONS:
                violations.append(
                    f"protocol rule[{idx}] exempt_work_zones includes closed nonessential function {tok!r}",
                )
    zone_funcs = {
        str(z.get("id")): str(z.get("function") or "").strip().lower()
        for z in zones
        if isinstance(z, Mapping) and z.get("id")
    }
    bad_funcs = sorted({
        zone_funcs[zid]
        for zid in matched
        if zone_funcs.get(zid) in CLOSED_NONESSENTIAL_ZONE_FUNCTIONS
    })
    if bad_funcs:
        violations.append(
            f"protocol rule[{idx}] exempt_work_zones resolved closed nonessential deck functions: {bad_funcs}",
        )
    return violations


def _validate_rule_work_zones(
    idx: int,
    rule: Mapping[str, Any],
    zones: list[Any],
) -> tuple[set[str], list[str], dict[str, Any]]:
    from crusher_labs.protocol_engine import resolve_exempt_work_zones

    zone_specs = rule.get("exempt_work_zones")
    if zone_specs is None:
        return set(), [], {}
    if not zones:
        return set(), [
            f"protocol rule[{idx}] declares exempt_work_zones but spatial_layout/zones is empty or unresolved",
        ], {"resolved_zones": 0}
    matched_set, unmatched_set = resolve_exempt_work_zones(zone_specs, zones)
    matched = set(matched_set)
    violations: list[str] = []
    if not matched:
        violations.append(f"protocol rule[{idx}] exempt_work_zones resolved to 0 zones")
    if unmatched_set:
        violations.append(
            f"protocol rule[{idx}] unmatched exempt_work_zones: {sorted(unmatched_set)}",
        )
    spec_tokens = [str(z) for z in zone_specs] if isinstance(zone_specs, list) else []
    violations.extend(_check_closed_nonessential_zones(idx, spec_tokens, matched, zones))
    for dept in _ESSENTIAL_DEPARTMENTS:
        if dept in spec_tokens:
            dept_matched, _ = resolve_exempt_work_zones([dept], zones)
            if not dept_matched:
                violations.append(
                    f"protocol rule[{idx}] essential department {dept!r} resolved to 0 zones",
                )
    return matched, violations, {"resolved_zones": len(matched)}


def _validate_rule_denominator_and_berthing(
    idx: int,
    rule: Mapping[str, Any],
    raw_frac: Any,
) -> list[str]:
    violations: list[str] = []
    has_work_zones = rule.get("exempt_work_zones") is not None
    raw_denom = rule.get("exempt_fraction_denominator")
    denom_norm = str(raw_denom or "").strip().lower()
    if has_work_zones and raw_frac is not None:
        if isinstance(raw_frac, Mapping) and denom_norm != "class_roster":
            violations.append(
                f"protocol rule[{idx}] pairs dict exempt_fraction with exempt_work_zones "
                f"without exempt_fraction_denominator='class_roster' (got {raw_denom!r}; double-thinning risk)",
            )
        elif not isinstance(raw_frac, Mapping) and denom_norm not in {"class_roster", "work_zones"}:
            violations.append(
                f"protocol rule[{idx}] pairs scalar exempt_fraction with exempt_work_zones "
                f"without valid exempt_fraction_denominator (got {raw_denom!r})",
            )
    if rule.get("confine_all_to_quarters") is True:
        berthing = rule.get("crew_berthing")
        if not isinstance(berthing, Mapping) or not str(berthing.get("mode") or "").strip():
            violations.append(
                f"protocol rule[{idx}] confinement rule missing required crew_berthing.mode (got {berthing!r})",
            )
    return violations


def _check_single_protocol_rule(
    idx: int,
    rule: Mapping[str, Any],
    zones: list[Any],
    spatial_layout: Mapping[str, Any] | None,
    crew_class_counts: Mapping[str, int] | None,
    band: tuple[float, float],
    *,
    realized_exempt_share: float | None = None,
) -> tuple[list[str], dict[str, Any]]:
    lo, hi = band
    matched, violations, info = _validate_rule_work_zones(idx, rule, zones)
    raw_frac = rule.get("exempt_crew_fraction", rule.get("exempt_fraction"))
    violations.extend(_validate_rule_denominator_and_berthing(idx, rule, raw_frac))
    if isinstance(raw_frac, Mapping):
        for cls_name, val in raw_frac.items():
            fval = float(val)
            if not (0.0 <= fval <= 1.0):
                violations.append(
                    f"protocol rule[{idx}] exempt_fraction[{cls_name!r}]={fval} outside [0, 1]",
                )
    est_share = _estimate_assigned_exempt_share(rule, matched, spatial_layout, crew_class_counts)
    if est_share is not None:
        info["estimated_share"] = round(est_share, 6)
        if not (lo <= est_share <= hi):
            violations.append(
                f"protocol rule[{idx}] crew exemption share {est_share:.4f} "
                f"outside required band [{lo:.2f}, {hi:.2f}]",
            )
    elif isinstance(raw_frac, Mapping) and realized_exempt_share is None:
        violations.append(
            f"protocol rule[{idx}] declares per-class exempt_fraction but cannot evaluate "
            "crew exemption band without authoritative crew_class_counts or realized_exempt_share",
        )
    return violations, info


def check_crew_exemption_from_protocols(
    protocols_data: Mapping[str, Any],
    spatial_layout: Mapping[str, Any] | None = None,
    *,
    expected_band: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    realized_exempt_share: float | None = None,
    crew_class_counts: Mapping[str, int] | None = None,
    target_protocol_ids: Sequence[str] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Validate crew exemption band ([0.20, 0.30]), denominators, closed decks, and berthing."""
    lo, hi = float(expected_band[0]), float(expected_band[1])
    violations: list[str] = []
    metrics: dict[str, Any] = {"band": [lo, hi]}

    if realized_exempt_share is not None:
        share = float(realized_exempt_share)
        metrics["realized_exempt_share"] = round(share, 6)
        if not (lo <= share <= hi):
            violations.append(
                f"realized_exempt_share={share:.4f} outside required band [{lo:.2f}, {hi:.2f}]",
            )

    rules, select_errors = _extract_sop017_rules(
        protocols_data, target_protocol_ids=target_protocol_ids,
    )
    violations.extend(select_errors)
    metrics["rules_checked"] = len(rules)
    zones = list((spatial_layout or {}).get("zones") or [])
    for idx, rule in enumerate(rules):
        rule_errs, rule_info = _check_single_protocol_rule(
            idx,
            rule,
            zones,
            spatial_layout,
            crew_class_counts,
            (lo, hi),
            realized_exempt_share=realized_exempt_share,
        )
        violations.extend(rule_errs)
        metrics[f"rule_{idx}"] = rule_info
    return violations, metrics


def _resolve_fixture_cache_identity(
    scenario_id: str,
    platform_id: str | None,
    protocols_path: str | Path | None,
    repo_root: Path,
) -> tuple[str, str, tuple[int, int] | None]:
    """Resolve canonical ``(platform_id, protocols_path, stat_sig)`` for 0-epoch fixture caching."""
    entry = _scenario_entry_from_catalog(scenario_id, repo_root) or {}
    resolved_platform = str(platform_id or entry.get("platform_id") or scenario_id)
    raw_proto = str(protocols_path) if protocols_path is not None else str(entry.get("protocols_path") or "")
    proto_sig: tuple[int, int] | None = None
    if raw_proto:
        try:
            proto_sig = _file_stat_sig(resolve_repo_path_strict(raw_proto, repo_root))
        except ValueError:
            proto_sig = None
    return resolved_platform, raw_proto, proto_sig


def _thaw_cached_snapshot(
    cached: tuple[tuple[tuple[tuple[str, Any], ...], ...], dict[str, Any], dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, str]]:
    frozen_agents, spatial, zone_types = cached
    return [dict(items) for items in frozen_agents], copy.deepcopy(spatial), dict(zone_types)


def _align_zero_epoch_schedule_protocol_ids(
    raw: dict[str, Any],
    protocols_rel: str,
    repo_root: Path,
) -> None:
    """Align base scenario_schedule protocol_id entries with a dedicated protocols_path for 0-epoch init."""
    try:
        proto_file = resolve_repo_path_strict(protocols_rel, repo_root)
        proto_doc = read_confined_json(proto_file, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError):
        return
    valid_ids = [
        str(entry["protocol_id"])
        for entry in (proto_doc.get("protocols") or ())
        if isinstance(entry, Mapping) and entry.get("protocol_id")
    ]
    if not valid_ids:
        return
    valid_set = set(valid_ids)
    fallback_id = valid_ids[0]
    sched = (raw.get("config_overrides") or {}).get("scenario_schedule")
    if isinstance(sched, Mapping):
        for entry in sched.get("protocols") or ():
            if isinstance(entry, dict) and entry.get("protocol_id") and entry["protocol_id"] not in valid_set:
                entry["protocol_id"] = fallback_id


def _get_zero_epoch_crew_snapshot(
    scenario_id: str,
    *,
    platform_id: str | None = None,
    protocols_path: str | Path | None = None,
    seed: int = 42,
    repo_root: Path = REPO_ROOT,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, str]]:
    """Initialize a real 0-epoch ShipSimulation (sim.epoch <= 0; ZERO epochs stepped) and cache immutable fixture."""
    resolved_platform, resolved_proto, proto_sig = _resolve_fixture_cache_identity(
        scenario_id, platform_id, protocols_path, repo_root,
    )
    cache_key = (str(repo_root.resolve()), resolved_platform, resolved_proto, proto_sig, int(seed))
    cached = _ZERO_EPOCH_CREW_CACHE.get(cache_key)
    if cached is not None:
        return _thaw_cached_snapshot(cached)

    from picard_framework.covid_theta_fit import build_fit_run_spec
    from picard_framework.run_spec import PicardRunSpec
    from picard_framework.simulation.ship_simulation import ShipSimulation

    raw = build_fit_run_spec(
        scenario_id,
        1.0,
        seed=int(seed),
        repo_root=str(repo_root),
        **({"protocols_path": resolved_proto} if protocols_path is not None else {}),
    )
    if protocols_path is not None and resolved_proto:
        _align_zero_epoch_schedule_protocol_ids(raw, resolved_proto, repo_root)
    if platform_id:
        raw.setdefault("catalog", {})["platform_id"] = platform_id
    actual_platform = str(raw.get("catalog", {}).get("platform_id") or resolved_platform)
    run_spec = PicardRunSpec.from_picard_dict(str(repo_root), raw)
    with contextlib.redirect_stdout(io.StringIO()):
        sim = ShipSimulation(run_spec)
        sim.initialize()
    if getattr(sim, "epoch", 0) > 0:
        raise RuntimeError(f"0-epoch crew inspection stepped epochs: sim.epoch={sim.epoch}")

    frozen_agents = tuple(
        (
            ("agent_id", a.agent_id),
            ("agent_class", a.agent_class),
            ("work_zone", a.work_zone),
            ("role", getattr(a, "role", "")),
        )
        for a in sim.engine.agents
    )
    spatial_path = repo_root / "data" / "platforms" / actual_platform / "spatial_layout.json"
    spatial = read_confined_json(spatial_path, allowed_roots=(str(repo_root.resolve()),))
    zone_types = {str(z["id"]): str(z.get("type") or "") for z in spatial.get("zones") or ()}
    entry_val = (frozen_agents, spatial, zone_types)
    _ZERO_EPOCH_CREW_CACHE[cache_key] = entry_val
    return _thaw_cached_snapshot(entry_val)


def _normalize_zero_epoch_rule(
    rule: Mapping[str, Any],
    crew_agents: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Normalize ``exempt_crew_fraction`` and scalar fractions for ``_order_exempt_ids``."""
    normalized = dict(rule)
    raw_frac = normalized.get("exempt_fraction")
    if raw_frac is None and normalized.get("exempt_crew_fraction") is not None:
        raw_frac = normalized.get("exempt_crew_fraction")
    if isinstance(raw_frac, Mapping):
        normalized["exempt_fraction"] = dict(raw_frac)
        if not normalized.get("exempt_classes"):
            normalized["exempt_classes"] = list(raw_frac.keys())
    elif isinstance(raw_frac, (int, float)) and not isinstance(raw_frac, bool):
        target_classes = list(normalized.get("exempt_classes") or ())
        if not target_classes:
            target_classes = sorted({
                str(a.get("agent_class"))
                for a in crew_agents
                if a.get("agent_class")
            })
            normalized["exempt_classes"] = target_classes
        normalized["exempt_fraction"] = {cls: float(raw_frac) for cls in target_classes}
    return normalized


def _check_zero_epoch_class_thinning(
    idx: int,
    rule: Mapping[str, Any],
    crew_agents: Sequence[Mapping[str, Any]],
    exempt_crew: set[int],
    agent_by_id: Mapping[int, Mapping[str, Any]],
) -> list[str]:
    """Detect per-class double-thinning at 0-epoch for exempt_fraction / exempt_crew_fraction."""
    raw_frac = rule.get("exempt_fraction")
    if raw_frac is None:
        raw_frac = rule.get("exempt_crew_fraction")
    if not isinstance(raw_frac, Mapping):
        return []
    violations: list[str] = []
    for cls, frac in raw_frac.items():
        if not isinstance(frac, (int, float)) or isinstance(frac, bool) or float(frac) <= 0.0:
            continue
        roster_n = sum(1 for a in crew_agents if a.get("agent_class") == cls)
        expected = round(roster_n * float(frac))
        if expected < 2:
            continue
        realized = sum(1 for aid in exempt_crew if agent_by_id[aid].get("agent_class") == cls)
        if realized < max(1, int(expected * 0.75)):
            violations.append(
                f"0-epoch real crew rule[{idx}] class {cls!r} double-thinned to "
                f"{realized}/{roster_n} (expected ~{expected} from frac={float(frac):.2f})",
            )
    return violations


def _evaluate_zero_epoch_single_rule(
    idx: int,
    rule: Mapping[str, Any],
    *,
    agents: list[dict[str, Any]],
    crew_agents: Sequence[Mapping[str, Any]],
    crew_ids: set[int],
    agent_by_id: Mapping[int, Mapping[str, Any]],
    zone_types: dict[str, str],
    zones: list[dict[str, Any]],
    zone_funcs: Mapping[str, str],
    band: tuple[float, float],
    seed: int,
) -> tuple[list[str], dict[str, Any]]:
    import orchestrator_epoch as oe

    lo, hi = band
    norm_rule = _normalize_zero_epoch_rule(rule, crew_agents)
    exempt_set = oe._order_exempt_ids(
        agents,
        norm_rule,
        SimpleNamespace(exempt_fraction_draws={}),
        f"t2_0epoch_rule_{idx}",
        int(seed),
        zone_types=zone_types,
        zones=zones,
    )
    if exempt_set is None:
        exempt_classes = set(norm_rule.get("exempt_classes") or ())
        exempt_crew = {int(a["agent_id"]) for a in crew_agents if a.get("agent_class") in exempt_classes}
    else:
        exempt_crew = {aid for aid in exempt_set if aid in crew_ids}

    share = len(exempt_crew) / max(1, len(crew_ids))
    closed_deck_workers = sum(
        1 for aid in exempt_crew
        if zone_funcs.get(str(agent_by_id[aid].get("work_zone") or "")) in CLOSED_NONESSENTIAL_ZONE_FUNCTIONS
    )
    present_depts = {
        cls for cls in _ESSENTIAL_CREW_CLASSES
        if any(a.get("agent_class") == cls for a in crew_agents)
    }
    dept_counts = {
        cls: sum(1 for aid in exempt_crew if agent_by_id[aid].get("agent_class") == cls)
        for cls in sorted(present_depts)
    }
    empty_depts = [cls for cls, cnt in dept_counts.items() if cnt == 0]
    violations: list[str] = []
    if not (lo <= share <= hi):
        violations.append(
            f"0-epoch real crew rule[{idx}] realized share {len(exempt_crew)}/{len(crew_ids)} "
            f"({share:.4f}) outside [{lo:.2f}, {hi:.2f}]",
        )
    if closed_deck_workers > 0:
        violations.append(
            f"0-epoch real crew rule[{idx}] left {closed_deck_workers} exempt crew on closed nonessential decks",
        )
    if empty_depts:
        violations.append(
            f"0-epoch real crew rule[{idx}] starved essential departments: {empty_depts}",
        )
    violations.extend(_check_zero_epoch_class_thinning(idx, norm_rule, crew_agents, exempt_crew, agent_by_id))
    return violations, {
        "exempt_crew": len(exempt_crew),
        "total_crew": len(crew_ids),
        "realized_share": round(share, 6),
        "closed_deck_workers": closed_deck_workers,
        "dept_counts": dept_counts,
    }


def verify_zero_epoch_crew_exemption(
    scenario_id: str,
    protocols_data: Mapping[str, Any],
    *,
    platform_id: str | None = None,
    protocols_path: str | Path | None = None,
    target_protocol_ids: Sequence[str] | None = None,
    seed: int = 42,
    repo_root: Path = REPO_ROOT,
    expected_band: tuple[float, float] = CREW_EXEMPT_SHARE_RANGE,
    override_agents: Sequence[dict[str, Any]] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Run real 0-epoch ShipSimulation + orchestrator_epoch._order_exempt_ids crew inspection (ADV-106/ADV-125)."""
    adicts, spatial, zone_types = _get_zero_epoch_crew_snapshot(
        scenario_id,
        platform_id=platform_id,
        protocols_path=protocols_path,
        seed=seed,
        repo_root=repo_root,
    )
    agents = list(override_agents) if override_agents is not None else adicts
    zones = list(spatial.get("zones") or [])
    zone_funcs = {
        str(z.get("id")): str(z.get("function") or "").strip().lower()
        for z in zones
        if isinstance(z, Mapping) and z.get("id")
    }
    crew_agents = [
        a for a in agents
        if a.get("role") == "crew" or str(a.get("agent_class") or "").startswith("crew") or a.get("agent_class") == "Hotel_Steward"
    ]
    crew_ids = {int(a["agent_id"]) for a in crew_agents}
    agent_by_id = {int(a["agent_id"]): a for a in crew_agents}
    band = (float(expected_band[0]), float(expected_band[1]))

    rules, select_errors = _extract_sop017_rules(
        protocols_data, target_protocol_ids=target_protocol_ids,
    )
    violations: list[str] = list(select_errors)
    per_rule: list[dict[str, Any]] = []
    for idx, rule in enumerate(rules):
        rule_errs, rule_summary = _evaluate_zero_epoch_single_rule(
            idx,
            rule,
            agents=agents,
            crew_agents=crew_agents,
            crew_ids=crew_ids,
            agent_by_id=agent_by_id,
            zone_types=zone_types,
            zones=zones,
            zone_funcs=zone_funcs,
            band=band,
            seed=seed,
        )
        violations.extend(rule_errs)
        per_rule.append(rule_summary)
    return violations, {
        "scenario_id": scenario_id,
        "zero_epoch_verified": True,
        "sim_epochs_stepped": 0,
        "rules": per_rule,
    }


def _find_protocol_paths(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
) -> list[str]:
    found: list[str] = []
    arm_ov = _matching_design_arm_overrides(block, design)
    containers = (
        spec,
        block or {},
        (block or {}).get("args") or {},
        arm_ov,
        design or {},
        manifest or {},
    )
    for doc in containers:
        if not isinstance(doc, Mapping):
            continue
        raw = doc.get("protocols_path")
        if isinstance(raw, str) and raw.strip() and raw.strip() not in found:
            found.append(raw.strip())
    return found


def verify_crew_exemption_band(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    repo_root: Path = REPO_ROOT,
    run_zero_epoch: bool = True,
) -> CheckResult:
    """Verify crew exemption bands, closed decks, berthing, and real 0-epoch crew counts."""
    block = (spec.get("blocks") or {}).get(block_name)
    design, manifest = _collect_linked_docs(spec, block, repo_root)
    proto_paths = _find_protocol_paths(spec, block, design, manifest)
    scenario_id = str(
        (design or {}).get("scenario_id")
        or spec.get("scenario_id")
        or (manifest or {}).get("scenario_id")
        or ""
    )
    if not proto_paths and "diamond_princess" in scenario_id:
        default_rel = "data/config/protocols_covid_dp_dedicated.json"
        if (repo_root / default_rel).is_file():
            proto_paths = [default_rel]
    if not proto_paths:
        return CheckResult(
            "crew_exemption_band",
            True,
            "no SOP-017/protocols_path declared for this campaign",
            {"protocols_checked": 0},
        )
    plat_dir = _resolve_platform_for_protocols(spec, design, manifest, repo_root, block=block)
    spatial: dict[str, Any] | None = None
    if plat_dir is not None:
        spatial = read_confined_json(
            plat_dir / "spatial_layout.json",
            allowed_roots=(str(repo_root.resolve()),),
        )
    crew_counts = _resolve_crew_class_counts(spec, design, manifest, repo_root)
    target_proto_ids = _resolve_target_protocol_ids(spec, block, design, manifest)
    realized = spec.get("realized_exempt_share")
    all_violations: list[str] = []
    all_metrics: dict[str, Any] = {
        "protocols_checked": len(proto_paths),
        "crew_roster_total": sum(crew_counts.values()) if crew_counts else None,
        "target_protocol_ids": target_proto_ids,
        "platform_resolved": plat_dir.name if plat_dir else None,
    }
    has_scenario_entry = _scenario_entry_from_catalog(scenario_id or None, repo_root) is not None
    for rel in proto_paths:
        resolved = resolve_repo_path_strict(rel, repo_root)
        if not resolved.is_file():
            all_violations.append(f"protocols_path not found: {rel}")
            continue
        proto_data = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
        violations, metrics = check_crew_exemption_from_protocols(
            proto_data,
            spatial,
            realized_exempt_share=float(realized) if realized is not None else None,
            crew_class_counts=crew_counts,
            target_protocol_ids=target_proto_ids or None,
        )
        all_violations.extend(f"{rel}: {v}" for v in violations)
        if run_zero_epoch and has_scenario_entry and not violations:
            z_errs, z_metrics = verify_zero_epoch_crew_exemption(
                scenario_id,
                proto_data,
                platform_id=plat_dir.name if plat_dir else None,
                protocols_path=rel,
                target_protocol_ids=target_proto_ids or None,
                repo_root=repo_root,
            )
            all_violations.extend(f"{rel} (0-epoch): {v}" for v in z_errs)
            metrics["zero_epoch"] = z_metrics
        all_metrics[rel] = metrics
    return CheckResult(
        "crew_exemption_band",
        not all_violations,
        "crew exemption band [0.20, 0.30], closed decks, berthing, and 0-epoch roster verified"
        if not all_violations
        else "; ".join(all_violations),
        all_metrics,
    )


def compute_live_covid_constants(repo_root: Path = REPO_ROOT) -> dict[str, float]:
    """Compute live COVID intrinsic GT, Lotka-Euler growth rate, and senior ISR (memoized by profile stat)."""
    from picard_framework.covid_theta_fit import (
        compute_intrinsic_gt_and_growth_rate,
        load_covid_profile,
        profile_path,
    )

    prof_sig = _file_stat_sig(Path(profile_path(str(repo_root))))
    cache_key = (str(repo_root.resolve()), prof_sig)
    cached = _LIVE_COVID_CONSTANTS_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)

    profile = load_covid_profile(str(repo_root))
    gt_25 = compute_intrinsic_gt_and_growth_rate(profile, r0=2.5)
    gt_30 = compute_intrinsic_gt_and_growth_rate(profile, r0=3.0)
    sev = (profile.get("severity_model") or {}).get("base_probabilities_by_age_band") or {}
    senior = sev.get("senior") or []
    if len(senior) < 5:
        raise ValueError("live COVID profile missing 5-band senior severity_model")
    senior_non_mod_sev = 1.0 - (float(senior[3]) + float(senior[4]))
    computed = {
        "intrinsic_gt_mean_days": float(gt_25["intrinsic_gt_mean_days"]),
        "intrinsic_gt_sd_days": float(gt_25["intrinsic_gt_sd_days"]),
        "lotka_euler_r_per_day_r0_2_5": float(gt_25["lotka_euler_r_per_day"]),
        "lotka_euler_r_per_day_r0_3_0": float(gt_30["lotka_euler_r_per_day"]),
        "senior_non_moderate_severe_isr": float(senior_non_mod_sev),
    }
    _LIVE_COVID_CONSTANTS_CACHE[cache_key] = computed
    return dict(computed)


def _check_constants_block(
    evidence: Mapping[str, Any],
    live: Mapping[str, float],
    label: str,
) -> list[str]:
    violations: list[str] = []
    comparisons = (
        (("intrinsic_gt_mean_days", "d0_15_intrinsic_generation_time_mean_days"),
         "intrinsic_gt_mean_days", _GT_ABS_TOL_DAYS),
        (("intrinsic_gt_sd_days", "d0_15_intrinsic_generation_time_sd_days"),
         "intrinsic_gt_sd_days", _GT_ABS_TOL_DAYS),
        (("lotka_euler_r_per_day", "lotka_euler_r_per_day_r0_2_5"),
         "lotka_euler_r_per_day_r0_2_5", _GROWTH_ABS_TOL),
        (("lotka_euler_r_per_day_r0_3_0",),
         "lotka_euler_r_per_day_r0_3_0", _GROWTH_ABS_TOL),
        (("senior_non_moderate_severe_isr", "d0_16_senior_non_moderate_severe_isr"),
         "senior_non_moderate_severe_isr", _ISR_ABS_TOL),
    )
    for aliases, live_key, tol in comparisons:
        for alias in aliases:
            if alias not in evidence:
                continue
            raw_val = evidence[alias]
            if raw_val is None or isinstance(raw_val, bool):
                violations.append(f"{label}.{alias} is null/non-numeric (stale or uncomputed)")
                continue
            claimed = float(raw_val)
            actual = float(live[live_key])
            if abs(claimed - actual) > tol:
                violations.append(
                    f"stale constants_evidence {label}.{alias}={claimed:.6f} "
                    f"!= live {actual:.6f} (tol={tol})",
                )
    return violations


def _collect_constants_evidence_blocks(
    spec: Mapping[str, Any],
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
    repo_root: Path,
) -> tuple[list[tuple[str, Mapping[str, Any]]], list[str]]:
    blocks: list[tuple[str, Mapping[str, Any]]] = []
    violations: list[str] = []
    for label, doc in (("spec", spec), ("design", design or {}), ("manifest", manifest or {})):
        ce = doc.get("constants_evidence")
        if isinstance(ce, Mapping):
            blocks.append((f"{label}.constants_evidence", ce))
        elif ce is not None:
            violations.append(f"{label}.constants_evidence must be a JSON object")
        ce_path = doc.get("constants_evidence_path")
        if isinstance(ce_path, str) and ce_path.strip():
            resolved = resolve_repo_path_strict(ce_path.strip(), repo_root)
            if not resolved.is_file():
                violations.append(f"{label}.constants_evidence_path not found: {ce_path}")
            else:
                loaded = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
                nested = loaded.get("constants_evidence") if isinstance(loaded, Mapping) else None
                target = nested if isinstance(nested, Mapping) else loaded
                if isinstance(target, Mapping):
                    blocks.append((ce_path.strip(), target))
    return blocks, violations


def verify_live_constants_evidence(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    repo_root: Path = REPO_ROOT,
    live_constants: Mapping[str, float] | None = None,
) -> CheckResult:
    """Verify live COVID constants computation and parity with any declared constants_evidence."""
    block = (spec.get("blocks") or {}).get(block_name)
    design, manifest = _collect_linked_docs(spec, block, repo_root)
    blocks, violations = _collect_constants_evidence_blocks(spec, design, manifest, repo_root)
    pathogen = str(spec.get("pathogen") or spec.get("pathogen_id") or "").lower()
    if "covid" not in pathogen and "sars" not in pathogen and not blocks:
        return CheckResult(
            "live_constants_evidence",
            True,
            "non-COVID campaign with no declared constants_evidence",
            {"blocks_checked": 0},
        )
    live = dict(live_constants) if live_constants is not None else compute_live_covid_constants(repo_root)
    for key, val in live.items():
        if not math.isfinite(val) or val <= 0.0:
            violations.append(f"live constant {key} is non-positive/non-finite: {val}")
    for label, ce_block in blocks:
        violations.extend(_check_constants_block(ce_block, live, label))
    return CheckResult(
        "live_constants_evidence",
        not violations,
        "live constants_evidence parity verified" if not violations else "; ".join(violations),
        {"blocks_checked": len(blocks), "live": {k: round(v, 6) for k, v in live.items()}},
    )


def _verify_native_hvac_calibration_parity(repo_root: Path) -> list[str]:
    """Verify destroyer_baseline native HVAC star matches ContamX AHS synth."""
    from engines.contamx_ahs_bridge import (
        ahs_plenum_id,
        synthesize_ahs_recirculation_paths,
    )
    from engines.py_contam_bridge import (
        PATH_TYPE_HVAC_RETURN,
        PATH_TYPE_HVAC_SUPPLY,
        ContamTransportEngine,
    )

    plat_dir = repo_root / "data" / "platforms" / "destroyer_baseline"
    roots = (str(repo_root.resolve()),)
    spatial = read_confined_json(plat_dir / "spatial_layout.json", allowed_roots=roots)
    airflow = read_confined_json(plat_dir / "air_flow_paths.json", allowed_roots=roots)
    path_map = read_confined_json(plat_dir / "contam" / _CONTAM_PATH_MAP_FILENAME, allowed_roots=roots)

    errors: list[str] = []
    if not math.isclose(float(airflow.get("oa_fraction", -1.0)), 0.2, rel_tol=1e-6):
        errors.append(f"destroyer_baseline oa_fraction={airflow.get('oa_fraction')} != 0.2")
    if not math.isclose(float(airflow.get("hvac_duty", -1.0)), 0.5, rel_tol=1e-6):
        errors.append(f"destroyer_baseline hvac_duty={airflow.get('hvac_duty')} != 0.5")

    native = ContamTransportEngine(spatial, airflow)
    native_ret = {
        p.from_zone: p.flow_rate_m3h
        for p in native.airflow_paths
        if p.path_type == PATH_TYPE_HVAC_RETURN
    }
    native_sup = {
        p.to_zone: p.flow_rate_m3h
        for p in native.airflow_paths
        if p.path_type == PATH_TYPE_HVAC_SUPPLY
    }
    expected_native = {
        "Engine_Room": (1000.0, 800.0),
        "Berthing": (750.0, 600.0),
        "MedBay": (180.0, 144.0),
        "Bridge": (240.0, 192.0),
    }
    for room, (want_ret, want_sup) in expected_native.items():
        if not math.isclose(native_ret.get(room, -1.0), want_ret, rel_tol=1e-6):
            errors.append(f"native_ret[{room}]={native_ret.get(room)} != {want_ret}")
        if not math.isclose(native_sup.get(room, -1.0), want_sup, rel_tol=1e-6):
            errors.append(f"native_sup[{room}]={native_sup.get(room)} != {want_sup}")

    flows = {
        int(e["path_nr"]): 200.0
        for e in path_map
        if e.get("kind") in ("ahs_return", "ahs_supply")
    }
    zones = {z["id"] for z in spatial["zones"]}
    synth = synthesize_ahs_recirculation_paths(path_map, flows, zones, oa_fraction=0.2)
    synth_ret = {p.from_zone: p.flow_rate_m3h for p in synth if p.path_type == PATH_TYPE_HVAC_RETURN}
    synth_sup = {p.to_zone: p.flow_rate_m3h for p in synth if p.path_type == PATH_TYPE_HVAC_SUPPLY}
    if set(synth_ret) != set(synth_sup):
        errors.append("ContamX AHS synth return/supply room sets differ")
    plenums = {ahs_plenum_id(n) for n in (1, 2, 3)}
    if not any(p.to_zone in plenums or p.from_zone in plenums for p in synth):
        errors.append("ContamX AHS synth produced no AHS plenum paths")
    for room, ret_val in synth_ret.items():
        if room.startswith("HD_"):
            continue
        if room not in native_ret:
            errors.append(f"synth room {room!r} absent from native HVAC star")
            continue
        sup_val = synth_sup.get(room, -1.0)
        if not math.isclose(sup_val, 0.8 * ret_val, rel_tol=0.02):
            errors.append(f"synth supply/return ratio mismatch for {room}: {sup_val} vs {0.8 * ret_val}")
    return errors


def verify_contam_commissioning(
    spec: Mapping[str, Any],
    *,
    repo_root: Path = REPO_ROOT,
    platforms: Sequence[str] = DEFAULT_CONTAM_PLATFORMS,
    tolerance: float = CONTAM_DEFAULT_TOLERANCE,
) -> CheckResult:
    """Verify CONTAM commissioning (contam_commissioned_check + native HVAC calibration)."""
    from engines.contamx_runner import find_contamx
    from tools import contam_commissioned_check as ccc

    contam_binary = find_contamx()
    requires_solver = (
        str(spec.get("pathogen") or "").lower() == "contam"
        or spec.get("requires_contamx") is True
    )
    if requires_solver and contam_binary is None:
        return CheckResult(
            "contam_commissioning",
            False,
            "CONTAM campaign requires ContamX binary (CONTAMX_BINARY / third_party/contamx not found)",
            {"contamx_available": False, "requires_contamx": True},
        )

    solve = contam_binary is not None
    plat_tuple = tuple(platforms)
    dest_dir = repo_root / "data" / "platforms" / "destroyer_baseline"
    file_sigs = (
        _file_stat_sig(dest_dir / "spatial_layout.json"),
        _file_stat_sig(dest_dir / "air_flow_paths.json"),
        _file_stat_sig(dest_dir / "contam" / _CONTAM_PATH_MAP_FILENAME),
        tuple(
            _file_stat_sig(repo_root / "data" / "platforms" / p / "contam" / _CONTAM_PATH_MAP_FILENAME)
            for p in plat_tuple
        ),
    )
    cache_key = (
        str(repo_root.resolve()),
        str(contam_binary or ""),
        plat_tuple,
        float(tolerance),
        id(ccc.check_platform),
        file_sigs,
    )
    cached_errors = _CONTAM_COMMISSIONING_CACHE.get(cache_key)
    if cached_errors is not None:
        errors = list(cached_errors)
    else:
        workdir = repo_root / "telemetry_buffer" / f"launch_gate_contam_{uuid.uuid4().hex[:8]}"
        workdir.mkdir(parents=True, exist_ok=True)
        errors = []
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                for platform in plat_tuple:
                    errors.extend(
                        ccc.check_platform(
                            platform,
                            str(workdir),
                            tolerance=tolerance,
                            solve=solve,
                        ),
                    )
            errors.extend(_verify_native_hvac_calibration_parity(repo_root))
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        _CONTAM_COMMISSIONING_CACHE[cache_key] = tuple(errors)

    mode = "full_solve" if solve else "emit_and_native_calibration"
    return CheckResult(
        "contam_commissioning",
        not errors,
        f"CONTAM commissioning verified ({mode})" if not errors else "; ".join(errors),
        {
            "mode": mode,
            "contamx_available": solve,
            "platforms": list(platforms),
            "tolerance": tolerance,
        },
    )


def _load_default_crusher_config(repo_root: Path) -> dict[str, Any]:
    cfg_path = repo_root / "crusher_labs" / "config.yaml"
    cache_key = (str(repo_root.resolve()), _file_stat_sig(cfg_path))
    cached = _DEFAULT_CRUSHER_CFG_CACHE.get(cache_key)
    if cached is not None:
        return copy.deepcopy(cached)
    text = read_confined_text(cfg_path, allowed_roots=(str(repo_root.resolve()),))
    loaded = yaml.safe_load(text)
    result = loaded if isinstance(loaded, dict) else {}
    _DEFAULT_CRUSHER_CFG_CACHE[cache_key] = copy.deepcopy(result)
    return result


def _deep_merge_config(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge nested campaign/probe config overrides into a copy of *base*."""
    merged = copy.deepcopy(dict(base))
    for key, val in override.items():
        if isinstance(val, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge_config(merged[key], val)
        else:
            merged[key] = copy.deepcopy(val)
    return merged


def _extract_vsp_override_layer(doc: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(doc, Mapping):
        return {}
    merged: dict[str, Any] = {}
    for container_key in _VSP_OVERRIDE_CONTAINER_KEYS:
        sub = doc.get(container_key)
        if isinstance(sub, Mapping):
            merged = _deep_merge_config(merged, sub)
    for sec_key in _VSP_OVERRIDE_SECTION_KEYS:
        sec_val = doc.get(sec_key)
        if isinstance(sec_val, Mapping):
            merged = _deep_merge_config(merged, {sec_key: sec_val})
    return merged


def _collect_campaign_vsp_overrides(
    spec: Mapping[str, Any] | None,
    block_name: str | None,
    repo_root: Path,
) -> dict[str, Any]:
    """Collect campaign/block/design/manifest VSP escalation & stoplight overrides."""
    if not isinstance(spec, Mapping):
        return {}
    block = (spec.get("blocks") or {}).get(block_name) if block_name else None
    design, manifest = _collect_linked_docs(spec, block, repo_root)
    merged: dict[str, Any] = {}
    for doc in (manifest, design, spec, block if isinstance(block, Mapping) else None):
        layer = _extract_vsp_override_layer(doc)
        if layer:
            merged = _deep_merge_config(merged, layer)
    if isinstance(block, Mapping) and isinstance(block.get("args"), Mapping):
        args_layer = _extract_vsp_override_layer(block["args"])
        if args_layer:
            merged = _deep_merge_config(merged, args_layer)
    arm_layer = _extract_vsp_override_layer(_matching_design_arm_overrides(block, design))
    if arm_layer:
        merged = _deep_merge_config(merged, arm_layer)
    return merged


def _resolve_stoplight_thresholds_for_hull(
    cfg: Mapping[str, Any],
    pop_size: int,
    mu_sick: float,
    rdt_spec: float,
) -> tuple[tuple[int, int], tuple[int, int], int]:
    """Resolve syndromic & RDT stoplight thresholds honoring campaign config overrides."""
    from crusher_labs import stoplight as sl

    esc_cfg = cfg.get("escalation") or {}
    syn_cfg = ((esc_cfg.get("detection_modes") or {}).get("syndromic")) or {}
    syn_norm = bool(syn_cfg.get("complement_normalized", True))
    voyage_epochs = sl.resolve_voyage_fwer_epochs(syn_cfg, cfg=cfg)
    syn_a, syn_r = sl.effective_sick_call_thresholds(
        amber_threshold=int(syn_cfg.get("amber_sick_call_count", 2)),
        red_threshold=int(syn_cfg.get("red_sick_call_count", 5)),
        population_size=pop_size if syn_norm else None,
        expected_noise_count=mu_sick if syn_norm else None,
        noise_amber_fwer=sl.resolve_fwer_alpha(syn_cfg, "amber_noise_fwer", sl.DEFAULT_NOISE_AMBER_FWER),
        noise_red_fwer=sl.resolve_fwer_alpha(syn_cfg, "red_noise_fwer", sl.DEFAULT_NOISE_RED_FWER),
        voyage_epochs=voyage_epochs,
    )
    rdt_cfg = (cfg.get("clinical_rdt") or {}).get("stoplight") or {}
    rdt_norm = bool(rdt_cfg.get("complement_normalized", True))
    rdt_voyage = sl.resolve_voyage_fwer_epochs(rdt_cfg, cfg=cfg)
    mu_rdt = mu_sick * max(0.0, 1.0 - rdt_spec)
    rdt_a, rdt_r = sl.effective_rdt_cluster_thresholds(
        amber_threshold=int(rdt_cfg.get("amber_positive_count", sl.DEFAULT_RDT_AMBER_POSITIVE_COUNT)),
        red_threshold=int(rdt_cfg.get("red_positive_count", sl.DEFAULT_RDT_RED_POSITIVE_COUNT)),
        population_size=pop_size if rdt_norm else None,
        expected_false_positives=mu_rdt if rdt_norm else None,
        noise_amber_fwer=sl.resolve_fwer_alpha(rdt_cfg, "amber_noise_fwer", sl.DEFAULT_RDT_AMBER_FWER),
        noise_red_fwer=sl.resolve_fwer_alpha(rdt_cfg, "red_noise_fwer", sl.DEFAULT_RDT_RED_FWER),
        voyage_epochs=rdt_voyage,
    )
    return (syn_a, syn_r), (rdt_a, rdt_r), max(voyage_epochs, rdt_voyage)


def verify_vsp_escalation_and_null_fwer(
    *,
    repo_root: Path = REPO_ROOT,
    cfg_override: Mapping[str, Any] | None = None,
    spec: Mapping[str, Any] | None = None,
    block_name: str | None = None,
) -> CheckResult:
    """Fast (<1 s) check of ADV-098 smooth 5%-AR VSP escalation and 5-hull <1% 168-h null FWER."""
    from crusher_labs import stoplight as sl
    from engines.sim_clock import SimClock
    from orchestrator_init import _effective_alert_sick_call_threshold, propose_escalation_level

    cfg = _load_default_crusher_config(repo_root)
    campaign_overrides = _collect_campaign_vsp_overrides(spec, block_name, repo_root)
    if campaign_overrides:
        cfg = _deep_merge_config(cfg, campaign_overrides)
    if isinstance(cfg_override, Mapping) and cfg_override:
        cfg = _deep_merge_config(cfg, cfg_override)

    esc_cfg = cfg.get("escalation") or {}
    sim_clock = SimClock.from_config(cfg)
    seven_day_epochs = max(1, int(sim_clock.epochs_for_hours(sl.DEFAULT_VOYAGE_FWER_HOURS)))
    violations: list[str] = []
    per_hull: dict[str, dict[str, Any]] = {}
    rdt_spec = sl.resolve_rdt_specificity(cfg)

    for hull_label, pop_size in _FIVE_HULL_COMPLEMENTS:
        proposed = propose_escalation_level(
            "BASELINE",
            {"sick_call_count": 0},
            cfg,
            attack_rate=0.05,
            population_size=pop_size,
        )
        if proposed not in {"CONFIRMED", "LOCKDOWN"}:
            violations.append(
                f"ADV-098 deadlock on {hull_label} (N={pop_size}): smooth 5%-AR proposed {proposed!r}",
            )
        mu_sick = sl.expected_syndromic_noise_per_epoch(cfg, pop_size) or 0.0
        p_sick = min(1.0, mu_sick / float(pop_size))
        alert_k = _effective_alert_sick_call_threshold(esc_cfg, cfg, pop_size)
        p_alert_ep = sl.binomial_upper_tail_probability(alert_k, pop_size, p_sick)
        alert_fwer = (
            -math.expm1(seven_day_epochs * math.log1p(-p_alert_ep))
            if 0.0 < p_alert_ep < 1.0
            else p_alert_ep
        )

        (syn_a, syn_r), (rdt_a, rdt_r), _ = _resolve_stoplight_thresholds_for_hull(
            cfg, pop_size, mu_sick, rdt_spec,
        )
        amber_fwer = sl.joint_syndromic_rdt_voyage_fwer(
            pop_size,
            p_sick,
            rdt_spec,
            syndromic_threshold=syn_a,
            rdt_threshold=rdt_a,
            voyage_epochs=seven_day_epochs,
        )
        red_fwer = sl.joint_syndromic_rdt_voyage_fwer(
            pop_size,
            p_sick,
            rdt_spec,
            syndromic_threshold=syn_r,
            rdt_threshold=rdt_r,
            voyage_epochs=seven_day_epochs,
        )
        if max(alert_fwer, amber_fwer, red_fwer) >= 0.01:
            violations.append(
                f"ADV-088 null FWER >= 1% on {hull_label} (168-h window, {seven_day_epochs} epochs): "
                f"alert={alert_fwer:.5f}, amber={amber_fwer:.5f}, red={red_fwer:.5f}",
            )
        per_hull[hull_label] = {
            "proposed_5pct_ar": proposed,
            "alert_fwer": round(alert_fwer, 6),
            "joint_amber_fwer": round(amber_fwer, 6),
            "joint_red_fwer": round(red_fwer, 6),
        }

    return CheckResult(
        "vsp_escalation_and_null_fwer",
        not violations,
        "ADV-098 smooth 5%-AR escalation (0% BASELINE deadlock) and 5-hull <1% 168-h null FWER verified"
        if not violations
        else "; ".join(violations),
        {
            "hulls_checked": len(per_hull),
            "evaluation_window_epochs": seven_day_epochs,
            "overrides_applied": bool(campaign_overrides or cfg_override),
            "per_hull": per_hull,
        },
    )


def run_crew_exemption_probes_a_to_f(
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, bool]:
    """Execute negative-control crew-exemption Probes A–F (ADV-106); True means defect rejected."""
    gm_proto = read_confined_json(
        repo_root / "data" / "config" / "protocols_covid_pf_gm.json",
        allowed_roots=(str(repo_root.resolve()),),
    )
    dp_proto = read_confined_json(
        repo_root / "data" / "config" / "protocols_covid_dp_dedicated.json",
        allowed_roots=(str(repo_root.resolve()),),
    )
    gm_spatial = read_confined_json(
        repo_root / "data" / "platforms" / "greg_mortimer" / "spatial_layout.json",
        allowed_roots=(str(repo_root.resolve()),),
    )
    dp_spatial = read_confined_json(
        repo_root / "data" / "platforms" / "diamond_princess" / "spatial_layout.json",
        allowed_roots=(str(repo_root.resolve()),),
    )
    gm_counts = _crew_counts_from_scenario("greg_mortimer_2020", repo_root)
    dp_counts = _crew_counts_from_scenario("diamond_princess_2020", repo_root)

    # Probe A: GM Cycle 6 ADV-097 defect (95 crew_general, dict denom=None -> 16/95 = 16.84%)
    probe_a_proto = copy.deepcopy(gm_proto)
    probe_a_mods = probe_a_proto["protocols"][0]["modifiers"]
    probe_a_mods["exempt_fraction_denominator"] = None
    probe_a_mods["exempt_fraction"] = {"crew_general": 0.25}
    gm_proto_rel = "data/config/protocols_covid_pf_gm.json"
    dp_proto_rel = "data/config/protocols_covid_dp_dedicated.json"
    gm_agents, _, _ = _get_zero_epoch_crew_snapshot(
        "greg_mortimer_2020", protocols_path=gm_proto_rel, repo_root=repo_root,
    )
    gm_all_general = [
        {**a, "agent_class": "crew_general"} if a.get("role") == "crew" else a
        for a in gm_agents
    ]
    a_static, _ = check_crew_exemption_from_protocols(
        probe_a_proto, gm_spatial, crew_class_counts={"crew_general": 95}, target_protocol_ids=["SOP-017"],
    )
    a_zero, _ = verify_zero_epoch_crew_exemption(
        "greg_mortimer_2020", probe_a_proto, protocols_path=gm_proto_rel,
        target_protocol_ids=["SOP-017"], repo_root=repo_root, override_agents=gm_all_general,
    )

    # Probe B: GM SOP-017 + closed deck function:public_entertainment
    probe_b_proto = copy.deepcopy(gm_proto)
    probe_b_proto["protocols"][0]["modifiers"]["exempt_work_zones"].append("function:public_entertainment")
    b_errs, _ = check_crew_exemption_from_protocols(
        probe_b_proto, gm_spatial, crew_class_counts=gm_counts, target_protocol_ids=["SOP-017"],
    )

    # Probe C: GM NONEXISTENT_ZONE_123 with spatial_layout=None
    probe_c_proto = copy.deepcopy(gm_proto)
    probe_c_proto["protocols"][0]["modifiers"]["exempt_work_zones"] = ["NONEXISTENT_ZONE_123"]
    c_errs, _ = check_crew_exemption_from_protocols(
        probe_c_proto, None, crew_class_counts=gm_counts, target_protocol_ids=["SOP-017"],
    )

    # Probe D: DP SOP-017-DEDDEPT with exempt_fraction_denominator=None stripped (real 0-epoch collapse ~15.79%)
    probe_d_proto = copy.deepcopy(dp_proto)
    for item in probe_d_proto["protocols"]:
        if item.get("protocol_id") == "SOP-017-DEDDEPT":
            item["modifiers"]["exempt_fraction_denominator"] = None
    d_static, _ = check_crew_exemption_from_protocols(
        probe_d_proto, dp_spatial, crew_class_counts=dp_counts, target_protocol_ids=["SOP-017-DEDDEPT"],
    )
    d_zero, _ = verify_zero_epoch_crew_exemption(
        "diamond_princess_2020", probe_d_proto, platform_id="diamond_princess",
        protocols_path=dp_proto_rel, target_protocol_ids=["SOP-017-DEDDEPT"], repo_root=repo_root,
    )

    # Probe E: DP Cycle 5 ADV-084 defect (1045 crew_general, dict denom=None -> ~12.44%)
    probe_e_proto = copy.deepcopy(dp_proto)
    for item in probe_e_proto["protocols"]:
        if item.get("protocol_id") == "SOP-017-DEDDEPT":
            item["modifiers"]["exempt_fraction_denominator"] = None
            item["modifiers"]["exempt_fraction"] = {"crew_general": 0.25}
    dp_agents, _, _ = _get_zero_epoch_crew_snapshot(
        "diamond_princess_2020", platform_id="diamond_princess",
        protocols_path=dp_proto_rel, repo_root=repo_root,
    )
    dp_all_general = [
        {**a, "agent_class": "crew_general"} if a.get("role") == "crew" else a
        for a in dp_agents
    ]
    e_static, _ = check_crew_exemption_from_protocols(
        probe_e_proto, dp_spatial, crew_class_counts={"crew_general": 1045}, target_protocol_ids=["SOP-017-DEDDEPT"],
    )
    e_zero, _ = verify_zero_epoch_crew_exemption(
        "diamond_princess_2020", probe_e_proto, platform_id="diamond_princess",
        protocols_path=dp_proto_rel, target_protocol_ids=["SOP-017-DEDDEPT"],
        repo_root=repo_root, override_agents=dp_all_general,
    )

    # Probe F: GM SOP-017 with crew_berthing stripped (None)
    probe_f_proto = copy.deepcopy(gm_proto)
    probe_f_proto["protocols"][0]["modifiers"]["crew_berthing"] = None
    f_errs, _ = check_crew_exemption_from_protocols(
        probe_f_proto, gm_spatial, crew_class_counts=gm_counts, target_protocol_ids=["SOP-017"],
    )

    return {
        "probe_A_gm_adv097_dict_denom_none": bool(a_static and a_zero),
        "probe_B_gm_closed_public_entertainment": bool(b_errs),
        "probe_C_gm_nonexistent_zone_no_layout": bool(c_errs),
        "probe_D_dp_deddept_denom_stripped": bool(d_static and d_zero),
        "probe_E_dp_adv084_all_general_collapse": bool(e_static and e_zero),
        "probe_F_gm_crew_berthing_stripped": bool(f_errs),
    }


def _probe_stan_confirmation_diagnostics() -> bool:
    """ADV-101 fault probe: confirm corrupted Stan confirmation diagnostics fail closed."""
    from tools.reproducibility import adv020_cmdstan_verification as stan_ver

    clean = {
        "total_divergences": 0,
        "nonfinite_diagnostic_replicates": 0,
        "max_rhat": 1.004,
        "min_ess_bulk": 850.0,
    }
    if not stan_ver._confirmation_diagnostics_clean(clean):
        return False
    corrupted_cases = (
        {**clean, "max_rhat": 1.05},
        {**clean, "min_ess_bulk": 250.0},
        {**clean, "total_divergences": 6},
        {**clean, "nonfinite_diagnostic_replicates": 1},
    )
    return all(not stan_ver._confirmation_diagnostics_clean(case) for case in corrupted_cases)


def _probe_axis_screen_mass_balance_and_sanitary() -> bool:
    """ADV-104 fault probe: confirm fomite mass-balance sign=-1 and dormant sanitary rejections."""
    from tools.reproducibility import noro_supercritical_axis_screen as axis_mod

    by_id = {ax.axis_id: ax for ax in axis_mod.CANONICAL_SUPERCRITICAL_AXES}
    if by_id["high_touch_area_scale_2x"].expected_sign != -1:
        return False
    if by_id["fomite_touch_share_areal"].expected_sign != -1:
        return False
    if axis_mod._paired_ci95_direction_ok(-1, 0.01, 0.05, 0.05):
        return False

    dormant_same = axis_mod.AxisRungSpec(
        axis_id="bad_dormant",
        parameter_path="transmission.sanitary_visit_mode",
        baseline_value="none",
        perturbed_value="none",
        expected_sign=1,
        rung_order=1,
    )
    secondary_dormant = axis_mod.AxisRungSpec(
        axis_id="bad_secondary",
        parameter_path="transmission.sanitary_wash_efficacy",
        baseline_value=0.0,
        perturbed_value=0.5,
        expected_sign=-1,
        rung_order=1,
    )
    rejected = 0
    for bad_axis in (dormant_same, secondary_dormant):
        try:
            axis_mod.validate_sanitary_mode_axes([bad_axis], baseline_sanitary_visit_mode="none")
        except ValueError:
            rejected += 1
    return rejected == 2




def _collect_disembarkation_containers(
    roots: Sequence[Any],
) -> list[Mapping[str, Any]]:
    containers: list[Mapping[str, Any]] = []
    for cand in roots:
        if not isinstance(cand, Mapping):
            continue
        containers.append(cand)
        for sub_key in ("config_overrides", "parameter_overrides", "overrides", "voyage", "voyage_overrides"):
            sub = cand.get(sub_key)
            if isinstance(sub, Mapping):
                containers.append(sub)
    return containers


def _extract_disembarkation_declaration(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
) -> tuple[bool, Mapping[str, Any] | None]:
    """Detect whether a block declares ``dp_feb19_21_disembarkation`` or a ``disembarkation_schedule``."""
    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    arm_ov = _matching_design_arm_overrides(block, design)
    level1 = _collect_disembarkation_containers((spec, block, bargs, arm_ov, design, manifest))
    containers = _collect_disembarkation_containers(level1)

    feb19_21 = any(bool(c.get("dp_feb19_21_disembarkation")) for c in containers)
    explicit_sched: Mapping[str, Any] | None = None
    for container in containers:
        sched = container.get("disembarkation_schedule")
        if isinstance(sched, Mapping):
            explicit_sched = sched
    return feb19_21, explicit_sched


def _resolve_linked_design_path(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    repo_root: Path,
) -> Path | None:
    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    design_rel = bargs.get("design") or spec.get("design")
    if not isinstance(design_rel, str) or not design_rel.strip():
        return None
    resolved = resolve_repo_path_strict(design_rel.strip(), repo_root)
    return resolved if resolved.is_file() else None


def _build_worker_design_disembarkation_cfg(
    block: Mapping[str, Any] | None,
    design: Mapping[str, Any],
    design_path: Path,
    repo_root: Path,
    *,
    feb19_21: bool,
) -> dict[str, Any]:
    """Materialize effective runtime config through the worker's boarding-screen setup path."""
    from engines.scenario_schedule import apply_dp_feb19_21_disembarkation_schedule
    from picard_framework.covid_boarding_screen import (
        ScreenCell,
        load_design,
        prepare_cell_run_spec,
    )

    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    worker_rel = str((block or {}).get("worker") or "")
    has_local_assets = (repo_root / "data").is_dir()
    asset_root = repo_root if has_local_assets else REPO_ROOT
    thetas = design.get("thetas") or [3160.0]
    theta = float(bargs.get("theta", thetas[0]))
    seeds = (block or {}).get("seeds") or [int(design.get("seed_base", 20200205))]
    seed = int(seeds[0])

    is_dp_union_04 = worker_rel.endswith("dp_union_04/runner.py") or design.get("task_id") == "DP-UNION-04"
    if is_dp_union_04 and has_local_assets:
        from campaigns.covid.dp_union_04.runner import (
            ALL_ARM_IDS,
            PRIMARY_ARM_ID,
            build_dp_union_04_run_spec,
        )

        raw_arm = str(bargs.get("arm_id") or PRIMARY_ARM_ID)
        arm_id = raw_arm if raw_arm in ALL_ARM_IDS else PRIMARY_ARM_ID
        arm_controls = {"dp_feb19_21_disembarkation": True} if feb19_21 else None
        raw = build_dp_union_04_run_spec(
            theta=theta,
            seed=seed,
            arm_id=arm_id,
            design_path=design_path,
            repo_root=repo_root,
            num_epochs=0,
            arm_controls=arm_controls,
        )
        return copy.deepcopy(raw.get("config_overrides") or {})

    loaded = load_design(str(design_path), repo_root=str(repo_root))
    if is_dp_union_04:
        from campaigns.covid.dp_union_04.runner import PRIMARY_ARM_ID

        arm_id: str | None = PRIMARY_ARM_ID
    else:
        arm_id = str(bargs.get("arm_id")) if bargs.get("arm_id") else (loaded.arms[0].arm_id if loaded.arms else None)
    cell = ScreenCell(
        index=0,
        scenario_id=loaded.scenario_id,
        theta=theta,
        infection_age_days=float(loaded.infection_age_days[0]),
        imports=int(loaded.imports[0]),
        seed=seed,
        arm_id=arm_id,
    )
    raw = prepare_cell_run_spec(loaded, cell, repo_root=str(asset_root), num_epochs=0)
    cfg = copy.deepcopy(raw.get("config_overrides") or {})
    if feb19_21:
        cfg = apply_dp_feb19_21_disembarkation_schedule(cfg, enabled=True)
    return cfg


def _extract_runtime_disembarkation_cfg(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None,
    design: Mapping[str, Any] | None,
    repo_root: Path,
    *,
    feb19_21: bool,
) -> tuple[dict[str, Any], str]:
    """Build effective runtime config without falling back to raw top-level design summaries."""
    from engines.scenario_schedule import apply_dp_feb19_21_disembarkation_schedule

    design_path = _resolve_linked_design_path(spec, block, repo_root)
    if (
        design_path is not None
        and isinstance(design, Mapping)
        and design.get("scenario_id")
        and isinstance(design.get("arms"), list)
    ):
        return (
            _build_worker_design_disembarkation_cfg(
                block, design, design_path, repo_root, feb19_21=feb19_21,
            ),
            "worker_setup_path",
        )

    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    arm_ov = _matching_design_arm_overrides(block, design)
    runtime_level1 = _collect_disembarkation_containers((spec, block, bargs, arm_ov))
    runtime_containers = _collect_disembarkation_containers(runtime_level1)

    runtime_sched: Mapping[str, Any] | None = None
    for container in runtime_containers:
        sched = container.get("disembarkation_schedule")
        if isinstance(sched, Mapping):
            runtime_sched = sched
    runtime_feb19_21 = any(bool(c.get("dp_feb19_21_disembarkation")) for c in runtime_containers)

    cfg: dict[str, Any] = {"voyage": {}}
    if runtime_sched is not None:
        cfg["voyage"]["disembarkation_schedule"] = copy.deepcopy(dict(runtime_sched))
    if runtime_feb19_21:
        cfg = apply_dp_feb19_21_disembarkation_schedule(cfg, enabled=True)
    return cfg, "runtime_overrides"


def _build_synthetic_disembark_complement(n_pax: int = 2666, n_crew: int = 1045) -> list[Any]:
    agents: list[Any] = []
    for aid in range(1, n_pax + 1):
        agents.append(SimpleNamespace(agent_id=aid, role="passenger", agent_class="passenger", departure_epoch=None))
    for offset in range(1, n_crew + 1):
        agents.append(SimpleNamespace(agent_id=n_pax + offset, role="crew", agent_class="crew_general", departure_epoch=None))
    return agents


def _run_disembarkation_schedule_witness(
    cfg: Mapping[str, Any],
    *,
    expect_feb19_21_days: bool = False,
) -> tuple[list[str], dict[str, Any]]:
    """Run fast deterministic DisembarkationController witness verifying realized departures > 0."""
    from picard_framework.simulation.disembarkation import DisembarkationController

    ctrl = DisembarkationController.from_config(cfg, seed=42)
    if ctrl is None:
        return ["declared disembarkation schedule failed to arm DisembarkationController"], {"armed": False}
    if not ctrl.milestones:
        return ["declared disembarkation schedule produced 0 milestones"], {"armed": True, "milestones": 0}

    declared_days = [m.voyage_day for m in ctrl.milestones]
    violations: list[str] = []
    if expect_feb19_21_days:
        missing_days = sorted({30, 31, 32} - set(declared_days))
        if missing_days:
            violations.append(
                f"dp_feb19_21_disembarkation=True missing milestone day(s) {missing_days} (got {declared_days})",
            )

    from engines.sim_clock import SimClock

    agents = _build_synthetic_disembark_complement()
    clock = SimClock.from_config(cfg)
    for day in sorted(set(declared_days)):
        ctrl.apply_epoch(day * clock.epochs_per_day, clock, agents, syndromic=None)

    telem = ctrl.telemetry()
    fired_days = [int(entry["voyage_day"]) for entry in telem["milestones_fired"]]
    unfired = sorted(set(declared_days) - set(fired_days))
    if unfired:
        violations.append(f"disembarkation milestone day(s) failed to fire: {unfired}")
    if int(telem["milestone_disembarked"]) <= 0:
        violations.append(
            f"declared disembarkation schedule yielded 0 realized departures across days {declared_days} "
            "(silent-drop or unfireable milestone cap)",
        )
    for entry in telem["milestones_fired"]:
        if int(entry["aboard_after"]) > int(entry["target_aboard_ex_index"]):
            violations.append(
                f"milestone day {entry['voyage_day']} left aboard_after={entry['aboard_after']} "
                f"> target_aboard_ex_index={entry['target_aboard_ex_index']}",
            )
    return violations, {
        "armed": True,
        "declared_days": declared_days,
        "fired_days": fired_days,
        "milestone_disembarked": int(telem["milestone_disembarked"]),
    }


def verify_realized_disembarkation_schedule(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    repo_root: Path = REPO_ROOT,
) -> CheckResult:
    """ADV-140: verify declared disembarkation schedules materialize and fire >0 realized departures."""
    block = (spec.get("blocks") or {}).get(block_name)
    block_map = block if isinstance(block, Mapping) else None
    try:
        design, manifest = _collect_linked_docs(spec, block_map, repo_root)
    except (OSError, ValueError):
        design, manifest = None, None

    feb19_21, explicit_sched = _extract_disembarkation_declaration(spec, block_map, design, manifest)
    if not feb19_21 and explicit_sched is None:
        return CheckResult(
            "realized_disembarkation_schedule",
            True,
            "no disembarkation schedule declared for block",
            {"schedule_declared": False},
        )

    try:
        cfg, resolution_mode = _extract_runtime_disembarkation_cfg(
            spec, block_map, design, repo_root, feb19_21=feb19_21,
        )
    except (OSError, ValueError) as exc:
        return CheckResult(
            "realized_disembarkation_schedule",
            False,
            f"failed to materialize worker disembarkation config: {exc}",
            {"schedule_declared": True, "dp_feb19_21_disembarkation": feb19_21},
        )

    violations, metrics = _run_disembarkation_schedule_witness(cfg, expect_feb19_21_days=feb19_21)
    metrics["schedule_declared"] = True
    metrics["dp_feb19_21_disembarkation"] = feb19_21
    metrics["resolution_mode"] = resolution_mode
    return CheckResult(
        "realized_disembarkation_schedule",
        not violations,
        f"verified realized disembarkation schedule across days {metrics.get('fired_days')} "
        f"({metrics.get('milestone_disembarked', 0)} departures)"
        if not violations
        else "; ".join(violations),
        metrics,
    )


def _probe_realized_disembarkation_and_silent_override(repo_root: Path = REPO_ROOT) -> bool:
    """ADV-140 / ADV-141 fault probe: reject silent-drop top-level overrides, phantom enums, and inert schedules."""
    from picard_framework.run_spec import validate_picard_run_spec_top_level_keys
    from simulation_utils.launch_gate.tier15_anticheat import (
        validate_parameter_provenance_and_frozen_sweeps,
    )

    # 1. PicardRunSpec top-level allowlist rejects both voyage_overrides and unknown typo keys
    rejected_top = 0
    for bad_key in ("voyage_overrides", "voyage_override"):
        try:
            validate_picard_run_spec_top_level_keys({"catalog": {}, "run": {}, bad_key: {"enabled": True}})
        except ValueError:
            rejected_top += 1
    if rejected_top != 2:
        return False

    # 2. Tier 1.5 rejects top-level voyage_overrides AND phantom enum tokens
    vo_res = validate_parameter_provenance_and_frozen_sweeps(
        {"name": "probe9_vo", "voyage_overrides": {"effects_enabled": True}, "blocks": {"b": {}}},
        "b",
        repo_root=repo_root,
    )
    enum_res = validate_parameter_provenance_and_frozen_sweeps(
        {
            "name": "probe9_phantom_enum",
            "parameter_overrides": {"pcr_sensitivity_mode": "ct_coupled"},
            "blocks": {"b": {}},
        },
        "b",
        repo_root=repo_root,
    )
    if vo_res.passed or enum_res.passed:
        return False

    # 3. Realized schedule witness passes active Feb 19-21 schedule and rejects inert 0-departure schedule
    ok_res = verify_realized_disembarkation_schedule(
        {"name": "probe9_sched_ok", "blocks": {"b": {"args": {"dp_feb19_21_disembarkation": True}}}},
        "b",
        repo_root=repo_root,
    )
    inert_res = verify_realized_disembarkation_schedule(
        {
            "name": "probe9_sched_inert",
            "config_overrides": {
                "voyage": {
                    "disembarkation_schedule": {
                        "enabled": True,
                        "milestones": [{"voyage_day": 30, "aboard_ex_index": 99999}],
                    },
                },
            },
            "blocks": {"b": {}},
        },
        "b",
        repo_root=repo_root,
    )
    return ok_res.passed and (not inert_res.passed)


def _probe_irreducible_model_limits_register_fail_closed(
    *,
    repo_root: Path = REPO_ROOT,
) -> bool:
    """ADV-155: prove register validator passes baseline & valid 5/5 entries and rejects incomplete/tautological ones."""
    from simulation_utils.launch_gate.irreducible_limits_register import (
        validate_irreducible_model_limits_register,
        validate_irreducible_model_limits_register_payload,
    )

    live_check = validate_irreducible_model_limits_register(repo_root=repo_root)
    if not live_check.passed:
        return False

    valid_entry = {
        "waiver_id": "IML-PROBE10-SYNTH-01",
        "pathogen_id": "norwalk_gi",
        "status": "active",
        "quantified_residual_and_anchor_scope": {
            "operational_metric": "Synthetic preflight probe residual metric",
            "empirical_anchor_interval": {
                "anchor_id": "synthetic_non_holdout_anchor",
                "lower": 0.10,
                "upper": 0.20,
                "units_or_scale": "proportion",
                "citation": "Synthetic Probe Reference 2026",
            },
            "observed_across_rungs": {
                "median": 0.24,
                "iqr": [0.21, 0.27],
                "tail_summary": "p05=0.19, p95=0.30 across 20 seeds",
                "rungs_evaluated": ["rung_a", "rung_b"],
            },
            "pax_crew_stratification": {
                "passengers": "median 0.25 (IQR 0.22-0.28)",
                "crew": "median 0.08 (IQR 0.06-0.10)",
            },
        },
        "non_tautological_mechanistic_attribution": {
            "mechanism_statement": "Lumped public-zone geometry omits fine-scale seating cluster heterogeneity.",
            "structural_cause_category": "spatial_resolution",
            "falsified_alternative_hypotheses": [
                "Shedding duration misspecification ruled out by paired sensitivity sweep",
            ],
            "tautology_audit_confirmed": True,
        },
        "falsification_and_non_escalation_bound": {
            "metric_name": "median_residual_abs_gap",
            "ceiling_value": 0.08,
            "comparison_operator": "<=",
            "breach_action": "automatic_gated_hold",
            "gated_hold_retrigger_action": "Automatic Gated-Hold re-triggered if residual exceeds 0.08.",
            "monitoring_cadence": "Every confirmatory campaign",
        },
        "external_and_public_health_disclosure_clause": {
            "disclosure_text": "Outputs carry a documented spatial-resolution residual limit and are research-only.",
            "prohibited_claims": ["Clinical or operational clearance claim prohibited"],
            "required_surfaces": ["open ledger", "manuscript limitations"],
        },
        "owner_adjudication_and_provenance_pin": {
            "owner_name": "Dr. Jane Doe",
            "adjudication_date_utc": "2027-01-01",
            "commit_sha": "a" * 40,
            "campaign_receipt_sha256": "b" * 64,
            "linked_adv_ids": ["ADV-155"],
        },
    }
    base_payload = {
        "schema_version": "1.0.0",
        "register_id": "irreducible_model_limits_register",
        "governance_basis": "Strategy Playbook v3 / ADV-155 (Gate B-6)",
        "active_waivers": [valid_entry],
    }
    if validate_irreducible_model_limits_register_payload(base_payload, repo_root=repo_root):
        return False

    incomplete = copy.deepcopy(base_payload)
    incomplete["active_waivers"][0].pop("owner_adjudication_and_provenance_pin")
    if not validate_irreducible_model_limits_register_payload(incomplete, repo_root=repo_root):
        return False

    tautology = copy.deepcopy(base_payload)
    tautology["active_waivers"][0]["non_tautological_mechanistic_attribution"]["mechanism_statement"] = (
        "Residual holds by strict == 1.0000 algebraic identity across rungs."
    )
    return bool(validate_irreducible_model_limits_register_payload(tautology, repo_root=repo_root))


def verify_tier2_fault_injections(
    *,
    repo_root: Path = REPO_ROOT,
    live_constants: Mapping[str, float] | None = None,
) -> CheckResult:
    """Run 8 negative-control fault-injection probes proving every launch-gate detector fires."""
    from tools import contam_commissioned_check as ccc

    failures: list[str] = []

    # Probe 1: Stale constants_evidence
    stale_spec = {
        "pathogen": "covid",
        "blocks": {"b": {}},
        "constants_evidence": {
            "d0_15_intrinsic_generation_time_mean_days": 5.974851302941963,
        },
    }
    if verify_live_constants_evidence(stale_spec, "b", repo_root=repo_root, live_constants=live_constants).passed:
        failures.append("fault_injection[stale_constants_evidence] failed to reject stale GT")

    # Probe 2: Real 0-epoch + static Crew Exemption Probes A–F (6/6 rejected)
    crew_probes = run_crew_exemption_probes_a_to_f(repo_root=repo_root)
    failed_crew = [name for name, ok in crew_probes.items() if not ok]
    if failed_crew:
        failures.append(f"fault_injection[crew_exemption_probes_a_to_f] failed: {failed_crew}")

    # Probe 3: Corrupt CONTAM emission
    fake_declared = {(1, "RoomA"): {"supply": 100.0, "return": 100.0}}
    corrupt_map = [{"path_nr": 1, "ahs_nr": 1, "kind": "ahs_supply", "to_zone": "RoomA", "declared_flow_m3h": 5.0}]
    if not ccc._check_emission(corrupt_map, fake_declared):
        failures.append("fault_injection[corrupt_contam_emission] failed to reject flow mismatch")

    # Probe 4: Unpinned manifest + inline base64+zlib bootstrap
    pin_errs = validate_manifest_pins({"image_digest": None, "engine_git_sha": "0" * 40})
    boot_errs = validate_no_inline_bootstrap(
        {"bootstrap": "python3 -c 'import zlib,base64; exec(zlib.decompress(base64.b64decode(x)))'"},
    )
    if len(pin_errs) < 2 or not boot_errs:
        failures.append("fault_injection[unpinned_manifest_and_bootstrap] failed to reject defects")

    # Probe 5: ADV-098 injected-deadlock negative control (must reject smooth 5%-AR deadlock)
    deadlock_res = verify_vsp_escalation_and_null_fwer(
        repo_root=repo_root,
        cfg_override={
            "escalation": {
                "suspect_attack_rate": 0.20,
                "confirm_attack_rate": 0.25,
                "lockdown_attack_rate": "never",
            },
        },
    )
    deadlock_hulls = deadlock_res.metrics.get("per_hull") or {}
    if (
        deadlock_res.passed
        or "ADV-098 deadlock" not in deadlock_res.detail
        or deadlock_hulls.get("expedition_cruise_450", {}).get("proposed_5pct_ar") != "BASELINE"
    ):
        failures.append(
            f"fault_injection[adv098_vsp_escalation] failed to reject injected deadlock: {deadlock_res.detail}",
        )

    # Probe 6: ADV-088 5-hull null FWER breach routed through real 5-hull validator (incl. expedition_cruise_450)
    fwer_breach_res = verify_vsp_escalation_and_null_fwer(
        repo_root=repo_root,
        cfg_override={
            "escalation": {
                "complement_normalized_alert": False,
                "alert_sick_call_threshold": 1,
                "detection_modes": {
                    "syndromic": {
                        "complement_normalized": False,
                        "amber_sick_call_count": 1,
                        "red_sick_call_count": 1,
                    },
                },
            },
            "clinical_rdt": {
                "stoplight": {
                    "complement_normalized": False,
                    "amber_positive_count": 1,
                    "red_positive_count": 1,
                },
            },
        },
    )
    breach_hulls = fwer_breach_res.metrics.get("per_hull") or {}
    exp_row = breach_hulls.get("expedition_cruise_450") or {}
    exp_max_fwer = max(
        float(exp_row.get("alert_fwer", 0.0)),
        float(exp_row.get("joint_amber_fwer", 0.0)),
        float(exp_row.get("joint_red_fwer", 0.0)),
    )
    if (
        fwer_breach_res.passed
        or fwer_breach_res.metrics.get("hulls_checked") != 5
        or "expedition_cruise_450" not in fwer_breach_res.detail
        or exp_max_fwer < 0.01
    ):
        failures.append(
            "fault_injection[adv088_null_fwer_breach] failed to reject 5-hull FWER breach "
            f"(expedition_cruise_450 max_fwer={exp_max_fwer:.5f})",
        )

    # Probe 7: ADV-101 corrupted Stan confirmation diagnostics
    if not _probe_stan_confirmation_diagnostics():
        failures.append("fault_injection[adv101_stan_confirmation_diagnostics] failed to reject corrupted diagnostics")

    # Probe 8: ADV-104 axis-screen mass-balance sign & dormant sanitary guard
    if not _probe_axis_screen_mass_balance_and_sanitary():
        failures.append("fault_injection[adv104_axis_screen_mass_balance_sanitary] failed to reject defects")

    # Probe 9: ADV-140 / ADV-141 anti-silent-drop overrides, phantom enums, and realized disembarkation witness
    if not _probe_realized_disembarkation_and_silent_override(repo_root=repo_root):
        failures.append(
            "fault_injection[adv140_silent_override_and_realized_disembarkation] failed to reject defects",
        )

    # Probe 10: ADV-155 Irreducible Model-Limits Register fail-closed schema & anti-tautology gate
    if not _probe_irreducible_model_limits_register_fail_closed(repo_root=repo_root):
        failures.append(
            "fault_injection[adv155_irreducible_model_limits_register] failed to reject defective register entries",
        )

    total_probes = 10
    return CheckResult(
        "fault_injection_self_check",
        not failures,
        f"all {total_probes}/{total_probes} fault-injection probes (incl. 6/6 crew Probes A-F) passed"
        if not failures
        else "; ".join(failures),
        {
            "probes": total_probes,
            "failures": len(failures),
            "crew_probes": crew_probes,
        },
    )


def run_tier2_preflight_gate(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> TierResult:
    """Execute Tier 2 with fast-fail static/fault checks BEFORE expensive 0-epoch init (ADV-110)."""
    start = time.monotonic()
    block = (spec.get("blocks") or {}).get(block_name)
    if is_gm_holdout_spec_or_block(spec, block_name, block, repo_root=repo_root):
        chk = CheckResult(
            "tier2_holdout_firewall",
            False,
            "holdout firewall: Greg Mortimer execution blocked in Tier 2 preflight",
        )
        return TierResult(
            tier=2,
            name="real_entrypoint_0epoch_and_fault_injection",
            passed=False,
            duration_seconds=time.monotonic() - start,
            checks=(chk,),
        )

    live_constants = compute_live_covid_constants(repo_root)
    static_crew = verify_crew_exemption_band(
        spec, block_name, repo_root=repo_root, run_zero_epoch=False,
    )
    static_checks = (
        static_crew,
        verify_live_constants_evidence(
            spec, block_name, repo_root=repo_root, live_constants=live_constants,
        ),
        verify_vsp_escalation_and_null_fwer(repo_root=repo_root, spec=spec, block_name=block_name),
        verify_surveillance_backlog_smoke(
            spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
        ),
        verify_realized_disembarkation_schedule(
            spec, block_name, repo_root=repo_root,
        ),
    )
    if not all(chk.passed for chk in static_checks):
        return TierResult(
            tier=2,
            name="real_entrypoint_0epoch_and_fault_injection",
            passed=False,
            duration_seconds=time.monotonic() - start,
            checks=static_checks,
        )

    crew_check = verify_crew_exemption_band(
        spec, block_name, repo_root=repo_root, run_zero_epoch=True,
    )
    fault_check = verify_tier2_fault_injections(repo_root=repo_root, live_constants=live_constants)
    mid_checks = (crew_check, *static_checks[1:], fault_check)
    if not all(chk.passed for chk in mid_checks):
        return TierResult(
            tier=2,
            name="real_entrypoint_0epoch_and_fault_injection",
            passed=False,
            duration_seconds=time.monotonic() - start,
            checks=mid_checks,
        )

    slow_checks = (
        verify_real_entrypoint_zero_epoch(
            spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
        ),
        verify_contam_commissioning(spec, repo_root=repo_root),
    )
    checks = (*mid_checks, *slow_checks)
    return TierResult(
        tier=2,
        name="real_entrypoint_0epoch_and_fault_injection",
        passed=all(chk.passed for chk in checks),
        duration_seconds=time.monotonic() - start,
        checks=checks,
    )
