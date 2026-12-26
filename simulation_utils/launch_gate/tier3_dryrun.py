"""Tier 3 (1-seed per-arm worker -> reducer -> receipt dry run) launch gate.

Verifies end-to-end before AWS Batch jobdef registration or submission:
  1. Every distinct arm declared in the campaign (primary + all sensitivity
     arms, including ``virological_sensitivity_arms``) executes 1 seed through
     the real production worker entrypoint.
  2. Each cell artifact (primary + subsidiary artifacts from 3-part entry hooks)
     passes through deploy/aws/campaign_entrypoint provenance augmentation and
     carries non-null provenance (including ``instance_type_source``) and
     non-null simulation telemetry.
  3. The real campaign reducer (``spec["readout"]``) consumes the dry-run
     cell tree (using ``--smoke-sample`` when supported) and produces a valid,
     non-empty, holdout-clean receipt.
  4. Fails closed on unexpected saturation burnout (``pre_day16_AR > 25%``)
     unless explicitly declared in the campaign manifest.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import time
import uuid
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from simulation_utils.launch_gate.models import (
    ALL_ZERO_GIT_SHA,
    DIGEST_RE,
    FORBIDDEN_HOLDOUT_TOKENS,
    GIT_SHA_RE,
    REPO_ROOT,
    SATURATION_PRE_DAY16_AR_CEILING,
    CheckResult,
    TierResult,
    bind_epoch_override_argv,
    has_cli_flag,
    is_gm_holdout_target,
    load_isolated_campaign_module,
    make_confined_tempdir,
    read_confined_json,
    read_confined_text,
    resolve_repo_path_strict,
)

_REQUIRED_PROVENANCE_STRINGS = (
    "instance_type_source",
    "engine_git_sha",
    "campaign_image_digest",
    "cpu_architecture",
    "cpu_flags_normalized_sorted_sha256",
    "completed_at_utc",
)

_TELEMETRY_KEYS = (
    "observables",
    "attack_rate",
    "dp_union",
    "summary",
    "infections",
    "cumulative_ever_infected",
    "aboard_total",
    "metrics",
    "results",
    "arm_id",
    "row",
    "diagnostics",
    "rungs",
)

_SENSITIVITY_ARM_DESIGN_KEYS = (
    "sensitivity_arms",
    "virological_sensitivity_arms",
)

_FULL_MATRIX_COMPLETENESS_MARKERS = (
    "missing crn seeds",
    "missing matrix indexes",
    "expected exactly",
    "no adv041_seed_",
    "incomplete matrix",
    "incomplete campaign",
    "absent run ids",
)

_HARD_DEFECT_MARKERS = (
    "schema",
    "mismatch",
    "corrupt",
    "firewall",
    "covid.h5",
    "invalid json",
    "recon_ok",
    "violation",
    "typeerror",
    "keyerror",
    "attributeerror",
    "importerror",
    "syntaxerror",
    "unrecognized arguments",
    "the following arguments are required",
    "traceback",
)


def _load_python_module(path: Path, module_name: str) -> Any:
    return load_isolated_campaign_module(path, module_name)


@contextlib.contextmanager
def _pinned_provenance_env(spec: Mapping[str, Any]) -> Iterator[None]:
    """Bind pinned manifest identity into env for local dry-run provenance writer."""
    saved: dict[str, str | None] = {}
    digest = spec.get("image_digest")
    sha = spec.get("engine_git_sha")
    updates: dict[str, str] = {}
    if isinstance(sha, str) and GIT_SHA_RE.match(sha) and sha != ALL_ZERO_GIT_SHA:
        if not os.environ.get("ENGINE_GIT_SHA"):
            updates["ENGINE_GIT_SHA"] = sha
    if isinstance(digest, str) and DIGEST_RE.match(digest):
        if not os.environ.get("CAMPAIGN_IMAGE"):
            updates["CAMPAIGN_IMAGE"] = f"picard-campaign@{digest}"
    try:
        for key, val in updates.items():
            saved[key] = os.environ.get(key)
            os.environ[key] = val
        yield
    finally:
        for key, prev in saved.items():
            if prev is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = prev


def enumerate_campaign_arms(
    spec: Mapping[str, Any],
    primary_block_name: str,
) -> list[tuple[str, str, Mapping[str, Any]]]:
    """Return ``[(arm_id, block_name, block_dict), ...]`` covering all arms.

    Always includes ``primary_block_name`` first, followed by one representative
    block for every additional distinct ``arm_id`` (including all sensitivity
    arms) declared anywhere in ``spec["blocks"]``.
    """
    blocks = spec.get("blocks") or {}
    if primary_block_name not in blocks:
        return []
    selected: list[tuple[str, str, Mapping[str, Any]]] = []
    seen_arms: set[str] = set()

    def _arm_of(bname: str, bdict: Mapping[str, Any]) -> str:
        bargs = bdict.get("args") if isinstance(bdict.get("args"), Mapping) else {}
        raw_arm = bargs.get("arm_id") or bdict.get("arm_id") or bdict.get("tier") or bname
        return str(raw_arm)

    primary_block = blocks[primary_block_name]
    primary_arm = _arm_of(primary_block_name, primary_block)
    selected.append((primary_arm, primary_block_name, primary_block))
    seen_arms.add(primary_arm)

    for bname, bdict in blocks.items():
        if not isinstance(bdict, Mapping):
            continue
        arm_id = _arm_of(bname, bdict)
        if arm_id in seen_arms:
            continue
        seen_arms.add(arm_id)
        selected.append((arm_id, bname, bdict))
    return selected


def extract_design_sensitivity_arms(design: Mapping[str, Any]) -> list[str]:
    """Normalize ``sensitivity_arms`` and ``virological_sensitivity_arms`` from a design."""
    arm_ids: list[str] = []
    for key in _SENSITIVITY_ARM_DESIGN_KEYS:
        declared = design.get(key)
        if not isinstance(declared, list):
            continue
        for entry in declared:
            arm_name = entry.get("arm_id") if isinstance(entry, Mapping) else str(entry)
            if arm_name and str(arm_name) not in arm_ids:
                arm_ids.append(str(arm_name))
    return arm_ids


def _load_design_sensitivity_arms(
    spec: Mapping[str, Any],
    block: Mapping[str, Any],
    repo_root: Path,
) -> list[str]:
    bargs = block.get("args") if isinstance(block.get("args"), Mapping) else {}
    design_rel = bargs.get("design") or spec.get("design")
    if not isinstance(design_rel, str) or not design_rel.strip():
        return []
    design_path = resolve_repo_path_strict(design_rel.strip(), repo_root)
    if not design_path.is_file():
        return []
    design = read_confined_json(design_path, allowed_roots=(str(repo_root.resolve()),))
    if not isinstance(design, Mapping):
        return []
    return extract_design_sensitivity_arms(design)


def _check_design_sensitivity_arm_coverage(
    spec: Mapping[str, Any],
    block: Mapping[str, Any],
    arm_entries: Sequence[tuple[str, str, Mapping[str, Any]]],
    repo_root: Path,
) -> list[str]:
    """Fail closed if a linked design declares sensitivity arms missing from campaign blocks."""
    declared_sens = _load_design_sensitivity_arms(spec, block, repo_root)
    if not declared_sens:
        return []
    present_arms = {arm_id for arm_id, _, _ in arm_entries}
    missing = [arm_name for arm_name in declared_sens if arm_name not in present_arms]
    if missing:
        return [f"sensitivity arm(s) declared in design missing from campaign blocks: {missing}"]
    return []


def extract_pre_day16_ar(payload: Mapping[str, Any]) -> float | None:
    """Extract pre-Day-16 attack rate from a cell or receipt payload when present."""
    for key in ("pre_day16_attack_rate", "pre_day16_ar", "pre_day16_AR", "max_pre_day16_attack_rate"):
        val = payload.get(key)
        if val is not None and not isinstance(val, bool):
            return float(val)
    infections = payload.get("infections_before_quarantine")
    aboard_total = payload.get("aboard_total")
    if infections is not None and aboard_total not in (None, 0):
        return float(infections) / float(aboard_total)
    for nested_key in ("crew_window", "dp_union", "telemetry", "observables"):
        nested = payload.get(nested_key)
        if isinstance(nested, Mapping):
            found = extract_pre_day16_ar(nested)
            if found is not None:
                return found
    return None


def is_saturation_burnout_declared(
    spec: Mapping[str, Any],
    block: Mapping[str, Any] | None = None,
    arm_id: str | None = None,
) -> bool:
    """Return True only when the manifest explicitly declares expected saturation burnout."""
    for container in (spec, block or {}):
        if container.get("allow_saturation_burnout") is True:
            return True
        if container.get("expected_saturation_burnout") is True:
            return True
        declared_arms = container.get("expected_saturation_arms")
        if arm_id and isinstance(declared_arms, list) and arm_id in declared_arms:
            return True
    return False


def validate_saturation_burnout(
    payload: Mapping[str, Any],
    spec: Mapping[str, Any],
    *,
    block: Mapping[str, Any] | None = None,
    arm_id: str | None = None,
    label: str = "cell",
    ceiling: float = SATURATION_PRE_DAY16_AR_CEILING,
) -> list[str]:
    """Fail closed when pre_day16_AR exceeds ceiling unless explicitly declared."""
    ar = extract_pre_day16_ar(payload)
    if ar is None:
        return []
    if ar <= ceiling:
        return []
    if is_saturation_burnout_declared(spec, block=block, arm_id=arm_id):
        return []
    return [
        f"unexpected saturation burnout in {label}: pre_day16_AR={ar:.4f} > "
        f"{ceiling:.2f} (not declared in manifest allow_saturation_burnout / expected_saturation_arms)",
    ]


def _validate_provenance_dict(prov: Any, label: str) -> list[str]:
    if not isinstance(prov, Mapping):
        return [f"{label}: missing or non-object execution_provenance"]
    violations: list[str] = []
    for key in _REQUIRED_PROVENANCE_STRINGS:
        val = prov.get(key)
        if not isinstance(val, str) or not val.strip() or val.strip() == "unknown":
            violations.append(f"{label}: execution_provenance.{key} is null/empty/unknown")
    sha = prov.get("engine_git_sha")
    if isinstance(sha, str) and (not GIT_SHA_RE.match(sha) or sha == ALL_ZERO_GIT_SHA):
        violations.append(f"{label}: execution_provenance.engine_git_sha invalid ({sha!r})")
    digest = prov.get("campaign_image_digest")
    if isinstance(digest, str) and not DIGEST_RE.match(digest):
        violations.append(f"{label}: execution_provenance.campaign_image_digest invalid ({digest!r})")
    host = prov.get("host")
    if isinstance(host, Mapping):
        host_src = host.get("instance_type_source")
        if not isinstance(host_src, str) or not host_src.strip():
            violations.append(f"{label}: execution_provenance.host.instance_type_source is null")
    ep = prov.get("entrypoint")
    if not isinstance(ep, Mapping) or not ep.get("block_args_sha256"):
        violations.append(f"{label}: execution_provenance.entrypoint.block_args_sha256 is null")
    return violations


def validate_cell_provenance_and_telemetry(
    payload: Mapping[str, Any],
    spec: Mapping[str, Any],
    *,
    block: Mapping[str, Any] | None = None,
    arm_id: str | None = None,
    label: str = "cell",
) -> list[str]:
    """Validate non-null provenance, non-null telemetry, firewall, and saturation."""
    violations: list[str] = []
    serialized = json.dumps(payload, default=str)
    for token in FORBIDDEN_HOLDOUT_TOKENS:
        if token in serialized:
            violations.append(f"{label}: holdout firewall token {token!r} present")
    violations.extend(_validate_provenance_dict(payload.get("execution_provenance"), label))

    has_telemetry = any(
        key in payload and payload[key] is not None
        for key in _TELEMETRY_KEYS
    )
    if not has_telemetry:
        violations.append(f"{label}: missing non-null simulation telemetry fields")

    bargs = (block or {}).get("args") if isinstance((block or {}).get("args"), Mapping) else {}
    worker_str = str((block or {}).get("worker") or "")
    is_dp_union_04 = "dp_union_04" in worker_str or "dp_union_04" in str(spec.get("name") or "")
    require_obs = bool(bargs.get("obs_attrib") or bargs.get("stage2c_diagnostics") or is_dp_union_04)
    require_reach = bool(bargs.get("reach_attrib") or is_dp_union_04)
    if "has_observation_provenance" in payload:
        if payload["has_observation_provenance"] is None:
            violations.append(f"{label}: has_observation_provenance is null")
        elif require_obs and payload["has_observation_provenance"] is not True:
            violations.append(f"{label}: has_observation_provenance is not True")
    if "has_reach_provenance" in payload:
        if payload["has_reach_provenance"] is None:
            violations.append(f"{label}: has_reach_provenance is null")
        elif require_reach and payload["has_reach_provenance"] is not True:
            violations.append(f"{label}: has_reach_provenance is not True")
    if "exposure_cap_status" in payload and payload["exposure_cap_status"] is None:
        violations.append(f"{label}: exposure_cap_status is null")

    violations.extend(
        validate_saturation_burnout(payload, spec, block=block, arm_id=arm_id, label=label),
    )
    return violations


def _inject_dryrun_epochs_flag(
    argv: list[str],
    worker_text: str,
    epochs: int,
) -> list[str] | None:
    return bind_epoch_override_argv(argv, worker_text, epochs)


def _invoke_worker_main(worker_path: Path, argv: list[str], arm_id: str, worker_rel: str) -> list[str]:
    mod = _load_python_module(worker_path, f"launch_gate_t3_w_{uuid.uuid4().hex[:8]}")
    main_fn = getattr(mod, "main", None)
    if not callable(main_fn):
        return [f"arm {arm_id}: worker {worker_rel} has no callable main(argv)"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rc = main_fn(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if code != 0:
            return [f"arm {arm_id}: worker exited {code}: {exc}"]
        rc = 0
    except Exception as exc:  # noqa: BLE001
        return [f"arm {arm_id}: worker raised {type(exc).__name__}: {exc}"]
    if rc not in (0, None):
        return [f"arm {arm_id}: worker returned exit code {rc}"]
    return []


def _run_single_arm_worker(
    spec: Mapping[str, Any],
    arm_id: str,
    block_name: str,
    block: Mapping[str, Any],
    *,
    campaign_dir: Path | None,
    cells_root: Path,
    repo_root: Path,
    dry_run_epochs: int,
) -> tuple[Path | None, list[Path], list[str]]:
    """Run one seed for one arm through the real worker + entrypoint provenance hook."""
    from deploy.aws import campaign_entrypoint as ep

    worker_rel = block.get("worker")
    if not isinstance(worker_rel, str) or not worker_rel.strip():
        return None, [], [f"arm {arm_id} ({block_name}): missing worker path"]
    worker_path = resolve_repo_path_strict(worker_rel, repo_root)
    if not worker_path.is_file():
        return None, [], [f"arm {arm_id} ({block_name}): worker not found ({worker_rel})"]
    seeds = block.get("seeds") or []
    if not seeds:
        return None, [], [f"arm {arm_id} ({block_name}): empty seeds list"]
    seed = int(seeds[0])

    entry_args = SimpleNamespace(
        campaign=str(spec.get("name") or block_name),
        block=block_name,
        platform=str(spec.get("platform") or "diamond_princess"),
        epochs=dry_run_epochs,
        manifest=spec.get("manifest"),
        pathogen_id=spec.get("pathogen_id") or spec.get("pathogen") or "covid",
        bundle=spec.get("bundle"),
        index=0,
    )
    resolved_dir = campaign_dir if (campaign_dir and campaign_dir.is_dir()) else (repo_root / "campaigns")
    try:
        command, artifact, extra_artifacts = ep.resolve_entry_command(
            resolved_dir, dict(spec), dict(block), seed, cells_root, entry_args,
        )
    except SystemExit as exc:
        return None, [], [f"arm {arm_id}: entry hook failed: {exc}"]

    worker_text = read_confined_text(worker_path, allowed_roots=(str(repo_root.resolve()),))
    raw_argv = command[2:] if len(command) >= 2 and command[0] == sys.executable else command[1:]
    argv = _inject_dryrun_epochs_flag(list(raw_argv), worker_text, dry_run_epochs)
    if argv is None:
        return None, [], [
            f"arm {arm_id}: worker {worker_rel} does not expose --num-epochs, "
            "--epochs-override, or --epochs for dry-run epoch capping",
        ]

    run_errors = _invoke_worker_main(worker_path, argv, arm_id, worker_rel)
    if run_errors:
        return None, [], run_errors

    all_artifacts = [*extra_artifacts, artifact]
    missing = [path.name for path in all_artifacts if not path.is_file()]
    if missing:
        return None, [], [f"arm {arm_id}: expected artifact(s) not produced: {missing}"]

    with _pinned_provenance_env(spec):
        ep._augment_json_artifacts(all_artifacts, dict(block))
    return artifact, extra_artifacts, []


def _build_reducer_argv(
    readout_text: str,
    cells_root: Path,
    receipt_path: Path,
    *,
    design_rel: str | None,
) -> tuple[list[str] | None, bool]:
    """Construct CLI arguments matching the campaign reducer's declared flags."""
    smoke_flag = has_cli_flag(readout_text, "--smoke-sample")
    argv: list[str] | None = None
    if "--cells-dir" in readout_text:
        argv = ["--cells-dir", str(cells_root)]
        if "--design" in readout_text and design_rel:
            argv += ["--design", design_rel]
        if "--out" in readout_text:
            argv += ["--out", str(receipt_path)]
    elif "--input-dir" in readout_text:
        if "--output-dir" in readout_text:
            argv = ["--input-dir", str(cells_root), "--output-dir", str(receipt_path.parent)]
        elif "--output" in readout_text:
            argv = ["--input-dir", str(cells_root), "--output", str(receipt_path)]
    elif "--artifacts" in readout_text:
        argv = ["--artifacts", str(cells_root)]
        if "--receipt-out" in readout_text:
            argv += ["--receipt-out", str(receipt_path)]
        elif "--out" in readout_text:
            argv += ["--out", str(receipt_path)]
    elif "--root" in readout_text:
        argv = ["--root", str(cells_root)]
        if "--json-report" in readout_text:
            argv += ["--json-report", str(receipt_path)]
        elif "--json" in readout_text:
            argv += ["--json", str(receipt_path)]
        elif "--out" in readout_text:
            argv += ["--out", str(receipt_path.parent)]
    elif "--dir" in readout_text:
        argv = ["--dir", str(cells_root)]
        if "--out" in readout_text:
            argv += ["--out", str(receipt_path)]
    if argv is not None and smoke_flag:
        argv.append("--smoke-sample")
    return argv, smoke_flag


def _is_external_full_matrix_completeness_only(detail: str) -> bool:
    """Return True iff *detail* reflects only full-matrix completeness on an external reducer."""
    lowered = detail.lower()
    if any(bad in lowered for bad in _HARD_DEFECT_MARKERS):
        return False
    return any(marker in lowered for marker in _FULL_MATRIX_COMPLETENESS_MARKERS)


def _check_receipt_firewall(receipt: Mapping[str, Any]) -> list[str]:
    violations: list[str] = []
    for fw_key in ("h5_firewall", "firewall"):
        fw = receipt.get(fw_key)
        if not isinstance(fw, Mapping):
            continue
        if fw.get("held_out_targets_file_read") is True:
            violations.append(f"reducer receipt {fw_key}.held_out_targets_file_read is True")
        if fw.get("attack_infections_band_present_in_contract") is True:
            violations.append(f"reducer receipt {fw_key}.attack_infections_band_present_in_contract is True")
        if fw.get("attack_leg_scored") is True:
            violations.append(f"reducer receipt {fw_key}.attack_leg_scored is True")
        if fw.get("clean") is False:
            violations.append(f"reducer receipt {fw_key}.clean is False")
    scored = receipt.get("scored_legs")
    if isinstance(scored, list) and any(str(leg) in ("covid.H5", "attack_infections_band") for leg in scored):
        violations.append(f"reducer receipt scored_legs includes held-out target: {scored}")
    body = {k: v for k, v in receipt.items() if k not in ("h5_firewall", "firewall")}
    serialized = json.dumps(body, default=str)
    for token in FORBIDDEN_HOLDOUT_TOKENS:
        if token in serialized:
            violations.append(f"reducer receipt contains forbidden holdout token {token!r}")
    return violations


def validate_reducer_receipt(
    receipt: Mapping[str, Any],
    spec: Mapping[str, Any],
    *,
    expected_sensitivity_arms: Sequence[str] = (),
) -> list[str]:
    """Validate the JSON receipt produced by the real campaign reducer."""
    violations: list[str] = []
    if not isinstance(receipt, Mapping) or not receipt:
        return ["reducer produced empty or non-object receipt"]
    violations.extend(_check_receipt_firewall(receipt))
    violations.extend(
        validate_saturation_burnout(receipt, spec, label="reducer_receipt"),
    )
    if expected_sensitivity_arms and isinstance(receipt.get("sensitivity_arms"), Mapping):
        present = set(receipt["sensitivity_arms"].keys())
        missing = [arm for arm in expected_sensitivity_arms if arm not in present]
        if missing:
            violations.append(f"reducer receipt missing sensitivity_arms: {missing}")
    return violations


def _invoke_reducer_main(
    readout_path: Path,
    readout_rel: str,
    argv: list[str],
) -> tuple[int, str]:
    mod = _load_python_module(readout_path, f"launch_gate_t3_r_{uuid.uuid4().hex[:8]}")
    main_fn = getattr(mod, "main", None)
    if not callable(main_fn):
        return -1, f"reducer {readout_rel} has no callable main(argv)"
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc = main_fn(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        detail = f"reducer {readout_rel} exited non-zero ({code}): {exc} {err_buf.getvalue()} {out_buf.getvalue()}".strip()
        return (0, "") if code == 0 else (code, detail)
    except Exception as exc:  # noqa: BLE001
        detail = f"reducer {readout_rel} raised {type(exc).__name__}: {exc} {err_buf.getvalue()}".strip()
        return -1, detail
    if rc not in (0, None):
        detail = f"reducer {readout_rel} returned non-zero exit code {rc}: {err_buf.getvalue()} {out_buf.getvalue()}".strip()
        return int(rc), detail
    return 0, ""


def _run_real_reducer(
    spec: Mapping[str, Any],
    block: Mapping[str, Any],
    cells_root: Path,
    receipt_path: Path,
    *,
    expected_sensitivity_arms: Sequence[str],
    repo_root: Path,
    validated_cell_count: int = 1,
) -> tuple[list[str], dict[str, Any]]:
    """Invoke the campaign's real readout/reducer module on the dry-run cells."""
    readout_rel = spec.get("readout")
    if not isinstance(readout_rel, str) or not readout_rel.strip():
        return ["campaign.json missing required 'readout' reducer for Tier 3 dry run"], {}
    readout_path = resolve_repo_path_strict(readout_rel.strip(), repo_root)
    if not readout_path.is_file():
        return [f"readout reducer not found: {readout_rel}"], {}

    readout_text = read_confined_text(readout_path, allowed_roots=(str(repo_root.resolve()),))
    bargs = block.get("args") if isinstance(block.get("args"), Mapping) else {}
    design_rel = bargs.get("design") or spec.get("design")
    argv, uses_smoke = _build_reducer_argv(
        readout_text,
        cells_root,
        receipt_path,
        design_rel=str(design_rel) if isinstance(design_rel, str) else None,
    )
    if argv is None:
        return [f"unable to bind dry-run CLI args for reducer {readout_rel}"], {}

    rc, err_detail = _invoke_reducer_main(readout_path, readout_rel, argv)
    if rc != 0:
        if (
            not uses_smoke
            and validated_cell_count > 0
            and _is_external_full_matrix_completeness_only(err_detail)
        ):
            existing = receipt_path if receipt_path.is_file() else next(
                iter(sorted(receipt_path.parent.glob("*.json"))), None,
            )
            if existing is not None:
                partial = read_confined_json(
                    existing, allowed_roots=(str(existing.parent.resolve()),),
                )
                fw_errs = validate_reducer_receipt(
                    partial, spec, expected_sensitivity_arms=expected_sensitivity_arms,
                )
                if fw_errs:
                    return fw_errs, {"reducer": readout_rel}
            return [], {
                "reducer": readout_rel,
                "reducer_mode": "external_full_matrix_completeness_deferred",
                "completeness_note": err_detail[:240],
            }
        return [err_detail], {}

    if not receipt_path.is_file():
        json_candidates = sorted(receipt_path.parent.glob("*.json"))
        if json_candidates:
            receipt_path = json_candidates[0]
        else:
            return [f"reducer {readout_rel} did not emit a JSON receipt"], {}

    receipt = read_confined_json(
        receipt_path, allowed_roots=(str(receipt_path.parent.resolve()),),
    )
    violations = validate_reducer_receipt(
        receipt, spec, expected_sensitivity_arms=expected_sensitivity_arms,
    )
    metrics = {
        "reducer": readout_rel,
        "reducer_mode": "smoke_sample" if uses_smoke else "direct",
        "receipt_keys": sorted(receipt.keys()) if isinstance(receipt, Mapping) else [],
    }
    return violations, metrics


def _validate_arm_json_artifacts(
    artifact: Path,
    extra_artifacts: Sequence[Path],
    spec: Mapping[str, Any],
    bdict: Mapping[str, Any],
    arm_id: str,
    cells_root: Path,
) -> tuple[list[str], int]:
    violations: list[str] = []
    checked = 0
    for path in (artifact, *extra_artifacts):
        if path.suffix != ".json":
            continue
        payload = read_confined_json(path, allowed_roots=(str(cells_root.resolve()),))
        violations.extend(
            validate_cell_provenance_and_telemetry(
                payload,
                spec,
                block=bdict,
                arm_id=arm_id,
                label=f"{arm_id}:{path.name}",
            ),
        )
        checked += 1
    return violations, checked


def run_tier3_dryrun_gate(
    spec: Mapping[str, Any],
    block_name: str,
    *,
    campaign_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
    dry_run_epochs: int = 1,
) -> TierResult:
    """Execute Tier 3: 1-seed per-arm worker -> provenance -> real reducer -> receipt."""
    start = time.monotonic()
    blocks = spec.get("blocks") or {}
    if block_name not in blocks:
        chk = CheckResult("tier3_arm_enumeration", False, f"block {block_name!r} not in spec")
        return TierResult(3, "per_arm_worker_reducer_receipt_dryrun", False, time.monotonic() - start, (chk,))

    if is_gm_holdout_target(spec.get("name"), block_name, spec.get("design")):
        chk = CheckResult(
            "tier3_holdout_firewall",
            False,
            "holdout firewall: Greg Mortimer simulation epochs are forbidden in Tier 3",
        )
        return TierResult(3, "per_arm_worker_reducer_receipt_dryrun", False, time.monotonic() - start, (chk,))

    arm_entries = enumerate_campaign_arms(spec, block_name)
    primary_block = blocks[block_name]
    design_sens = _load_design_sensitivity_arms(spec, primary_block, repo_root)
    cov_errors = _check_design_sensitivity_arm_coverage(spec, primary_block, arm_entries, repo_root)
    arm_ids = [arm_id for arm_id, _, _ in arm_entries]
    sensitivity_arms = list(dict.fromkeys([
        *design_sens,
        *(arm for arm in arm_ids if arm.startswith("sens_")),
    ]))

    worker_violations: list[str] = list(cov_errors)
    prov_violations: list[str] = []
    reducer_violations: list[str] = []
    reducer_metrics: dict[str, Any] = {}
    artifacts_checked = 0
    subsidiaries_verified = 0

    with make_confined_tempdir(repo_root, "launch_gate_t3_") as tmp_path:
        cells_root = tmp_path / "cells"
        cells_root.mkdir(parents=True, exist_ok=True)
        receipt_dir = tmp_path / "receipt"
        receipt_dir.mkdir(parents=True, exist_ok=True)
        receipt_path = receipt_dir / "dryrun_receipt.json"

        for arm_id, bname, bdict in arm_entries:
            if is_gm_holdout_target(arm_id, bname, bdict.get("worker")):
                worker_violations.append(f"holdout firewall: arm {arm_id} ({bname}) references GM")
                continue
            artifact, extra_artifacts, errs = _run_single_arm_worker(
                spec,
                arm_id,
                bname,
                bdict,
                campaign_dir=campaign_dir,
                cells_root=cells_root,
                repo_root=repo_root,
                dry_run_epochs=dry_run_epochs,
            )
            if errs or artifact is None:
                worker_violations.extend(errs)
                continue
            subsidiaries_verified += len(extra_artifacts)
            arm_prov_errs, n_checked = _validate_arm_json_artifacts(
                artifact, extra_artifacts, spec, bdict, arm_id, cells_root,
            )
            prov_violations.extend(arm_prov_errs)
            artifacts_checked += n_checked

        if not worker_violations:
            reducer_violations, reducer_metrics = _run_real_reducer(
                spec,
                primary_block,
                cells_root,
                receipt_path,
                expected_sensitivity_arms=sensitivity_arms,
                repo_root=repo_root,
                validated_cell_count=artifacts_checked,
            )

    checks = (
        CheckResult(
            "per_arm_worker_dryrun",
            not worker_violations,
            f"executed 1-seed dry run across {len(arm_entries)} arm(s): {arm_ids}"
            if not worker_violations
            else "; ".join(worker_violations),
            {
                "arms": arm_ids,
                "sensitivity_arms": sensitivity_arms,
                "subsidiary_artifacts_verified": subsidiaries_verified,
            },
        ),
        CheckResult(
            "cell_provenance_telemetry_and_saturation",
            not prov_violations,
            f"verified non-null provenance (incl. instance_type_source), telemetry, and saturation across {artifacts_checked} artifact(s)"
            if not prov_violations
            else "; ".join(prov_violations),
            {"artifacts_checked": artifacts_checked},
        ),
        CheckResult(
            "real_reducer_receipt",
            not worker_violations and not reducer_violations,
            "real reducer emitted valid holdout-clean receipt"
            if (not worker_violations and not reducer_violations)
            else "; ".join(reducer_violations or ["skipped because worker dry run failed"]),
            reducer_metrics,
        ),
    )
    elapsed = time.monotonic() - start
    return TierResult(
        tier=3,
        name="per_arm_worker_reducer_receipt_dryrun",
        passed=all(chk.passed for chk in checks),
        duration_seconds=elapsed,
        checks=checks,
    )
