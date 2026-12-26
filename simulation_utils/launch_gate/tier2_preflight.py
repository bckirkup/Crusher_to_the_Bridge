"""Tier 2 (<15 s) real-entrypoint 0-epoch + fault-injection launch gate.

Verifies before submission:
  1. Real production entrypoint instantiation at 0 epochs (no proxy builders,
     strict Greg Mortimer holdout firewall: 0 GM simulation epochs and zero
     covid.H5 reads).
  2. Crew exemption bands ([0.20, 0.30] + departmental viability via
     crusher_labs.protocol_engine.resolve_exempt_work_zones) grounded in
     authoritative scenario crew rosters (failing closed if unevaluable).
  3. Live constants_evidence parity against picard_framework.covid_theta_fit
     (rejecting stale cached generation time, growth rate, or senior ISR).
  4. CONTAM commissioning via tools.contam_commissioned_check + committed
     path_map / native HVAC star calibration parity (mirroring
     tests/test_native_hvac_contam_calibrate.py).
  5. Fault-injection self-checks confirming the gate's own detectors fire on
     injected defects.
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import shutil
import sys
import time
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from simulation_utils.launch_gate.models import (
    CONTAM_DEFAULT_TOLERANCE,
    CREW_EXEMPT_SHARE_RANGE,
    DEFAULT_CONTAM_PLATFORMS,
    FORBIDDEN_HOLDOUT_TOKENS,
    REPO_ROOT,
    CheckResult,
    TierResult,
    bind_epoch_override_argv,
    is_gm_holdout_target,
    load_isolated_campaign_module,
    make_confined_tempdir,
    read_confined_json,
    read_confined_text,
    resolve_repo_path_strict,
)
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
_GT_ABS_TOL_DAYS = 0.05
_GROWTH_ABS_TOL = 0.015
_ISR_ABS_TOL = 0.015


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


def _invoke_worker_zero_epoch(
    worker_path: Path,
    argv: list[str],
    expected_artifact: Path,
    extra_artifacts: Sequence[Path] = (),
) -> tuple[list[str], dict[str, Any]]:
    """Invoke a real production worker main() in-process at 0 epochs."""
    mod_name = f"launch_gate_t2_{uuid.uuid4().hex[:8]}"
    module = _load_python_module(worker_path, mod_name)
    main_fn = getattr(module, "main", None)
    if not callable(main_fn):
        return [f"worker {worker_path.name} has no callable main(argv)"], {}
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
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
    if is_gm_holdout_target(spec.get("name"), block_name, spec.get("design"), block.get("worker")):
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

    if block.get("tier") and spec.get("manifest"):
        manifest_path = resolve_repo_path_strict(str(spec["manifest"]), repo_root)
        violations, metrics = _run_zero_epoch_via_tier_manifest(
            manifest_path, str(block["tier"]), first_seed, repo_root,
        )
        return CheckResult(
            "real_entrypoint_zero_epoch",
            not violations,
            "0-epoch tier instantiation verified" if not violations else "; ".join(violations),
            metrics,
        )

    from deploy.aws import campaign_entrypoint as ep

    resolved_dir = campaign_dir or (repo_root / "campaigns")
    entry_args = _build_entry_args(str(spec.get("name") or block_name), spec, block_name)
    worker_text = read_confined_text(worker_path, allowed_roots=(str(repo_root.resolve()),))

    with make_confined_tempdir(repo_root, "launch_gate_t2_") as tmp_path:
        try:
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
            worker_path, zero_argv, artifact, extra_artifacts=extra_artifacts,
        )
        if violations and _is_schema_min_one_epoch_rejection(violations):
            one_argv = bind_epoch_override_argv(list(raw_argv), worker_text, 1)
            if one_argv is not None:
                violations, metrics = _invoke_worker_zero_epoch(
                    worker_path, one_argv, artifact, extra_artifacts=extra_artifacts,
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
        )
        if has_exempt:
            rules.append(params)
    return rules, missing_errors


def _resolve_platform_for_protocols(
    spec: Mapping[str, Any],
    design: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
    repo_root: Path,
) -> Path | None:
    candidates: list[str] = []
    for doc in (spec, design or {}, manifest or {}):
        plat = doc.get("platform")
        if isinstance(plat, str) and plat.strip():
            candidates.append(plat.strip())
        scenario = str(doc.get("scenario_id") or "")
        if "diamond_princess" in scenario:
            candidates.append("diamond_princess_dedicated")
            candidates.append("diamond_princess")
    for name in candidates:
        candidate_dir = repo_root / "data" / "platforms" / name
        if (candidate_dir / "spatial_layout.json").is_file():
            return candidate_dir
    return None


def _crew_counts_from_scenario(
    scenario_id: str | None,
    repo_root: Path,
) -> dict[str, int] | None:
    """Load authoritative crew role-class counts from covid_hull_scenarios.json."""
    if not scenario_id:
        return None
    scenarios_path = repo_root / "data" / "scenarios" / "covid_hull_scenarios.json"
    if not scenarios_path.is_file():
        return None
    data = read_confined_json(scenarios_path, allowed_roots=(str(repo_root.resolve()),))
    for entry in data.get("scenarios") or ():
        if not isinstance(entry, Mapping) or entry.get("scenario_id") != scenario_id:
            continue
        counts = {
            str(role["class_id"]): int(role["count"])
            for role in (entry.get("role_classes") or ())
            if isinstance(role, Mapping)
            and role.get("role_group") == "crew"
            and role.get("class_id")
            and int(role.get("count") or 0) > 0
        }
        return counts or None
    return None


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


def _validate_rule_work_zones(
    idx: int,
    rule: Mapping[str, Any],
    zones: list[Any],
) -> tuple[set[str], list[str], dict[str, Any]]:
    from crusher_labs.protocol_engine import resolve_exempt_work_zones

    zone_specs = rule.get("exempt_work_zones")
    if zone_specs is None or not zones:
        return set(), [], {}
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
    for dept in _ESSENTIAL_DEPARTMENTS:
        if dept in spec_tokens:
            dept_matched, _ = resolve_exempt_work_zones([dept], zones)
            if not dept_matched:
                violations.append(
                    f"protocol rule[{idx}] essential department {dept!r} resolved to 0 zones",
                )
    return matched, violations, {"resolved_zones": len(matched)}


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
    """Validate crew exemption band ([0.20, 0.30]) and departmental zone resolution."""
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
) -> CheckResult:
    """Verify crew exemption bands and departmental viability for campaign protocols."""
    block = (spec.get("blocks") or {}).get(block_name)
    design, manifest = _collect_linked_docs(spec, block, repo_root)
    proto_paths = _find_protocol_paths(spec, block, design, manifest)
    if not proto_paths:
        scenario = str((design or {}).get("scenario_id") or spec.get("scenario_id") or "")
        if "diamond_princess" in scenario:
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
    plat_dir = _resolve_platform_for_protocols(spec, design, manifest, repo_root)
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
    }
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
        all_metrics[rel] = metrics
    return CheckResult(
        "crew_exemption_band",
        not all_violations,
        "crew exemption band [0.20, 0.30] and departments verified"
        if not all_violations
        else "; ".join(all_violations),
        all_metrics,
    )


def compute_live_covid_constants(repo_root: Path = REPO_ROOT) -> dict[str, float]:
    """Compute live COVID intrinsic GT, Lotka-Euler growth rate, and senior ISR."""
    from picard_framework.covid_theta_fit import (
        compute_intrinsic_gt_and_growth_rate,
        load_covid_profile,
    )

    profile = load_covid_profile(str(repo_root))
    gt_25 = compute_intrinsic_gt_and_growth_rate(profile, r0=2.5)
    gt_30 = compute_intrinsic_gt_and_growth_rate(profile, r0=3.0)
    sev = (profile.get("severity_model") or {}).get("base_probabilities_by_age_band") or {}
    senior = sev.get("senior") or []
    if len(senior) < 5:
        raise ValueError("live COVID profile missing 5-band senior severity_model")
    senior_non_mod_sev = 1.0 - (float(senior[3]) + float(senior[4]))
    return {
        "intrinsic_gt_mean_days": float(gt_25["intrinsic_gt_mean_days"]),
        "intrinsic_gt_sd_days": float(gt_25["intrinsic_gt_sd_days"]),
        "lotka_euler_r_per_day_r0_2_5": float(gt_25["lotka_euler_r_per_day"]),
        "lotka_euler_r_per_day_r0_3_0": float(gt_30["lotka_euler_r_per_day"]),
        "senior_non_moderate_severe_isr": float(senior_non_mod_sev),
    }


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
    path_map = read_confined_json(plat_dir / "contam" / "path_map.json", allowed_roots=roots)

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
    workdir = repo_root / "telemetry_buffer" / f"launch_gate_contam_{uuid.uuid4().hex[:8]}"
    workdir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            for platform in platforms:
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


def verify_tier2_fault_injections(
    *,
    repo_root: Path = REPO_ROOT,
    live_constants: Mapping[str, float] | None = None,
) -> CheckResult:
    """Run negative-control fault injections proving each launch-gate detector fires."""
    from tools import contam_commissioned_check as ccc

    failures: list[str] = []

    stale_spec = {
        "pathogen": "covid",
        "blocks": {"b": {}},
        "constants_evidence": {
            "d0_15_intrinsic_generation_time_mean_days": 5.974851302941963,
        },
    }
    stale_check = verify_live_constants_evidence(
        stale_spec, "b", repo_root=repo_root, live_constants=live_constants,
    )
    if stale_check.passed:
        failures.append("fault_injection[stale_constants_evidence] failed to reject stale GT")

    thin_violations, _ = check_crew_exemption_from_protocols(
        {"exempt_crew_fraction": 0.035, "exempt_fraction_denominator": "class_roster"},
        realized_exempt_share=0.035,
    )
    if not thin_violations:
        failures.append("fault_injection[double_thinned_crew_exempt] failed to reject 0.035 share")

    fake_declared = {(1, "RoomA"): {"supply": 100.0, "return": 100.0}}
    corrupt_map = [{"path_nr": 1, "ahs_nr": 1, "kind": "ahs_supply", "to_zone": "RoomA", "declared_flow_m3h": 5.0}]
    if not ccc._check_emission(corrupt_map, fake_declared):
        failures.append("fault_injection[corrupt_contam_emission] failed to reject flow mismatch")

    pin_errs = validate_manifest_pins({"image_digest": None, "engine_git_sha": "0" * 40})
    if len(pin_errs) < 2:
        failures.append("fault_injection[unpinned_manifest] failed to reject null digest + zero SHA")
    boot_errs = validate_no_inline_bootstrap({"bootstrap": "python3 -c 'import zlib,base64; exec(zlib.decompress(base64.b64decode(x)))'"})
    if not boot_errs:
        failures.append("fault_injection[inline_bootstrap] failed to reject base64+zlib payload")

    return CheckResult(
        "fault_injection_self_check",
        not failures,
        "all 4 fault-injection probes triggered fail-closed rejection"
        if not failures
        else "; ".join(failures),
        {"probes": 4, "failures": len(failures)},
    )


def run_tier2_preflight_gate(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> TierResult:
    """Execute all Tier 2 (<15 s) real-entrypoint 0-epoch and fault-injection checks."""
    start = time.monotonic()
    live_constants = compute_live_covid_constants(repo_root)
    checks = (
        verify_real_entrypoint_zero_epoch(
            spec, block_name, campaign_dir=campaign_dir, repo_root=repo_root,
        ),
        verify_crew_exemption_band(spec, block_name, repo_root=repo_root),
        verify_live_constants_evidence(
            spec, block_name, repo_root=repo_root, live_constants=live_constants,
        ),
        verify_contam_commissioning(spec, repo_root=repo_root),
        verify_tier2_fault_injections(repo_root=repo_root, live_constants=live_constants),
    )
    elapsed = time.monotonic() - start
    passed = all(chk.passed for chk in checks)
    return TierResult(
        tier=2,
        name="real_entrypoint_0epoch_and_fault_injection",
        passed=passed,
        duration_seconds=elapsed,
        checks=checks,
    )
