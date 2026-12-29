#!/usr/bin/env python3
"""Validate one AWS Batch operational-canary Pass-1 cell and write its receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_pass1_hygiene_01 import CAMPAIGN_ID  # noqa: E402
from campaigns.covid.dp_pass1_hygiene_01.execution_audit import (  # noqa: E402
    _artifact_name,
    _check_coordinates,
    _check_output_contract,
    _check_provenance,
)
from campaigns.covid.dp_pass1_hygiene_01.mechanism_validation import (  # noqa: E402
    validate_treatment_mechanism_cell,
)
from campaigns.covid.dp_route_decomp_02b_onset_linkage.execution_audit import (  # noqa: E402
    REQUIRED_OUTPUT_KEYS,
)
from crusher_labs.onset_record_linkage import score_recorded_onset_t4_variants  # noqa: E402

DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_pass1_hygiene_01/campaign.json"
BUCKET = "crusherbucket-994254241749-us-east-1-an"


def _aws_session(profile: str | None, region: str) -> boto3.session.Session:
    kwargs: dict[str, Any] = {"region_name": region}
    if profile:
        kwargs["profile_name"] = profile
    return boto3.session.Session(**kwargs)


def _job_facts(batch: Any, job_id: str) -> dict[str, Any]:
    jobs = batch.describe_jobs(jobs=[job_id]).get("jobs") or []
    if len(jobs) != 1:
        raise ValueError(f"expected exactly one Batch job for {job_id}, got {len(jobs)}")
    job = jobs[0]
    attempts = job.get("attempts") or []
    last = attempts[-1] if attempts else {}
    container = last.get("container") or job.get("container") or {}
    created = int(job.get("createdAt") or 0)
    started = int(job.get("startedAt") or 0)
    stopped = int(job.get("stoppedAt") or 0)
    return {
        "aws_batch_status": job.get("status"),
        "job_definition": job.get("jobDefinition"),
        "job_created_at_epoch_ms": created,
        "job_started_at_epoch_ms": started,
        "job_stopped_at_epoch_ms": stopped,
        "queue_wait_seconds": ((started - created) / 1000.0) if created and started else None,
        "runtime_seconds": ((stopped - started) / 1000.0) if started and stopped else None,
        "attempts": len(attempts),
        "exit_code": container.get("exitCode"),
        "status_reason": job.get("statusReason"),
    }


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _artifact_identity_errors(
    provenance: dict[str, Any],
    job_id: str,
    facts: dict[str, Any],
) -> list[str]:
    provenance = provenance if isinstance(provenance, dict) else {}
    batch = provenance.get("batch") if isinstance(provenance.get("batch"), dict) else {}
    errors: list[str] = []
    artifact_job = batch.get("job_id")
    if artifact_job != job_id:
        errors.append("artifact_batch_job_id_mismatch")
    attempts = int(facts.get("attempts") or 0)
    artifact_attempt = batch.get("job_attempt")
    artifact_attempt_int = _int_or_none(artifact_attempt)
    if artifact_attempt is None:
        errors.append("artifact_batch_job_attempt_missing")
    elif artifact_attempt_int is None:
        errors.append("artifact_batch_job_attempt_malformed")
    elif attempts and artifact_attempt_int != attempts:
        errors.append("artifact_batch_job_attempt_mismatch")
    return errors


def _validation_errors(
    payload: dict[str, Any],
    spec: dict[str, Any],
    block_name: str,
    block: dict[str, Any],
    seed: int,
    mechanism: dict[str, Any],
    facts: dict[str, Any],
    job_id: str,
) -> tuple[list[str], list[str]]:
    errors = []
    errors.extend(_check_coordinates(payload, block_name, block, int(seed)))
    errors.extend(_check_provenance(payload, spec))
    errors.extend(_artifact_identity_errors(payload.get("execution_provenance") or {}, job_id, facts))
    errors.extend(_check_output_contract(payload))
    errors.extend(f"mechanism:{err}" for err in mechanism["errors"])
    missing_keys = [k for k in REQUIRED_OUTPUT_KEYS if k not in payload or payload[k] is None]
    if missing_keys:
        errors.append("required_output_keys_missing:" + ",".join(missing_keys))
    if facts["aws_batch_status"] != "SUCCEEDED":
        errors.append(f"batch_status_{facts['aws_batch_status']}")
    if facts["exit_code"] != 0:
        errors.append(f"exit_code_{facts['exit_code']}")
    return errors, missing_keys


def _rescore_linkage(linkage: dict[str, Any]) -> tuple[dict[str, Any], bool, str | None]:
    try:
        rescore = score_recorded_onset_t4_variants(linkage, through_day=31)
    except (KeyError, TypeError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}, False, f"recorded_onset_rescore_failed:{type(exc).__name__}"
    possible = rescore.get("schema") == "crusher/recorded-onset-t4-contract-crosswalk-diagnostic/v1"
    return rescore, possible, None


def _positive_count(log: Any) -> int:
    if not isinstance(log, list):
        return 0
    return sum(1 for row in log if isinstance(row, dict) and row.get("positive"))


def _nondegenerate(payload: dict[str, Any], positives: int) -> bool:
    tree = payload.get("transmission_tree")
    return bool(
        int(payload.get("infections_total") or 0) > 0
        and positives > 0
        and isinstance(tree, list)
        and len(tree) > 0
    )


def _operational_provenance_validation(
    prov: dict[str, Any],
    host: dict[str, Any],
    spec: dict[str, Any],
    job_id: str,
    facts: dict[str, Any],
) -> dict[str, Any]:
    prov = prov if isinstance(prov, dict) else {}
    host = host if isinstance(host, dict) else {}
    batch = prov.get("batch") if isinstance(prov.get("batch"), dict) else {}
    artifact_attempt = batch.get("job_attempt")
    return {
        "image_digest_match": prov.get("campaign_image_digest") == spec["image_digest"],
        "engine_git_sha_match": prov.get("engine_git_sha") == spec["engine_git_sha"],
        "engine_tree_sha256_match": prov.get("engine_tree_sha256") == spec["engine_tree_sha256"],
        "npy_disable_cpu_features": host.get("npy_disable_cpu_features"),
        "npy_flags_match": host.get("npy_disable_cpu_features") == "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR",
        "openblas_coretype": host.get("openblas_coretype"),
        "instance_type": prov.get("instance_type"),
        "instance_type_source": prov.get("instance_type_source"),
        "batch": prov.get("batch"),
        "artifact_batch_job_id_match": batch.get("job_id") == job_id,
        "artifact_batch_job_attempt": artifact_attempt,
        "artifact_batch_job_attempt_match": (
            _int_or_none(artifact_attempt) is not None
            and _int_or_none(artifact_attempt) == int(facts.get("attempts") or 0)
        ),
    }


def _operational_output_validation(
    payload: dict[str, Any],
    log: Any,
    tree: Any,
    t4: dict[str, Any],
    linkage: dict[str, Any],
    linkage_counts: dict[str, Any],
    missing_keys: list[str],
    rescore_possible: bool,
) -> dict[str, Any]:
    return {
        "required_top_level_keys_present": not missing_keys,
        "missing_keys": missing_keys,
        "n_funnel_hosts": len(payload.get("funnel_hosts") or {}),
        "n_campaign_specimens": len(log) if isinstance(log, list) else 0,
        "n_transmission_tree_events": len(tree) if isinstance(tree, list) else 0,
        "t4_day31_present": bool(t4),
        "t4_through_day": t4.get("through_day"),
        "t4_crew_wave_excluded": t4.get("crew_wave_excluded"),
        "onset_linkage_schema": linkage.get("schema"),
        "dated_onset_records_serialized": linkage_counts.get("dated_onset_records"),
        "linked_positive_specimen_rows": linkage_counts.get("positive_specimen_rows"),
        "positive_hosts_without_dated_onset_record": linkage_counts.get("positive_specimen_hosts_without_dated_onset_record"),
        "recorded_onset_rescore_possible": rescore_possible,
    }


def _operational_nondegeneracy_evidence(
    payload: dict[str, Any],
    seed_ring: dict[str, Any],
    observables: dict[str, Any],
    log: Any,
    tree: Any,
    positives: int,
) -> dict[str, Any]:
    return {
        "aboard_window_acquisitions": seed_ring.get("aboard_window_acquisitions"),
        "founder_threshold_acquisitions": 10,
        "is_founder_by_readout_rule": int(seed_ring.get("aboard_window_acquisitions") or 0) >= 10,
        "infections_total": payload.get("infections_total"),
        "attack_rate": payload.get("attack_rate"),
        "recorded_onsets": observables.get("recorded_onsets"),
        "campaign_specimens": len(log) if isinstance(log, list) else 0,
        "campaign_positives": positives,
        "transmission_tree_events": len(tree) if isinstance(tree, list) else 0,
        "first_onset_day": payload.get("first_onset_day"),
    }


def validate_operational_canary(
    *,
    campaign_path: Path,
    job_id: str,
    job_name: str,
    block_name: str,
    seed: int,
    download_dir: Path,
    out_path: Path,
    profile: str | None = None,
    region: str = "us-east-1",
) -> dict[str, Any]:
    """Download, audit, and receipt one operational cell."""
    spec = json.loads(campaign_path.read_text(encoding="utf-8"))
    block = spec["blocks"][block_name]
    artifact_name = _artifact_name(block, int(seed))
    prefix = str(spec["s3_prefix"]).lstrip("/")
    key = f"{prefix}{block_name}/{artifact_name}"

    session = _aws_session(profile, region)
    batch = session.client("batch")
    s3 = session.client("s3")
    facts = _job_facts(batch, job_id)

    download_dir.mkdir(parents=True, exist_ok=True)
    local_path = download_dir / artifact_name
    s3.download_file(BUCKET, key, str(local_path))
    raw = local_path.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    mechanism = validate_treatment_mechanism_cell(payload, require_exercised=True)
    errors, missing_keys = _validation_errors(
        payload, spec, block_name, block, int(seed), mechanism, facts, job_id,
    )

    tree = payload.get("transmission_tree")
    log = payload.get("campaign_specimen_log")
    observables = payload.get("observables") or {}
    seed_ring = payload.get("seed_ring") or {}
    t4 = payload.get("mizumoto_day31_t4") or {}
    linkage = payload.get("onset_record_linkage") or {}
    linkage_counts = linkage.get("counts") or {}
    positives = _positive_count(log)
    rescore, rescore_possible, rescore_error = _rescore_linkage(linkage)
    if rescore_error is not None:
        errors.append(rescore_error)
    nondegenerate = _nondegenerate(payload, positives)
    prov = payload.get("execution_provenance") or {}
    prov = prov if isinstance(prov, dict) else {}
    host = prov.get("host") or {}
    result = {
        "schema": "crusher/covid-dp-pass1-hygiene/operational-canary-validation/v1",
        "valid": not errors,
        "errors": errors,
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": spec["name"],
        "canary_block": block_name,
        "canary_type": "single_child_operational",
        "campaign_queue": "picard-campaign-queue",
        "campaign_s3_prefix": prefix,
        "campaign_image_digest": spec["image_digest"],
        "campaign_engine_git_sha": spec["engine_git_sha"],
        "campaign_engine_tree_sha256": spec["engine_tree_sha256"],
        "image_digest": spec["image_digest"],
        "engine_git_sha": spec["engine_git_sha"],
        "engine_tree_sha256": spec["engine_tree_sha256"],
        "overlay_tree_sha256": prov.get("overlay_tree_sha256"),
        "job_id": job_id,
        "job_name": job_name,
        "seed": int(seed),
        "artifact_key": key,
        "artifact_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_bytes": len(raw),
        "cells_present": 1,
        "canary_cells_validated": 1 if not errors else 0,
        "canary_nondegenerate": nondegenerate,
        "canary_duration_days": 35,
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        **facts,
        "coordinate_validation": {
            "campaign_id": payload.get("campaign_id"),
            "arm_id": payload.get("arm_id"),
            "theta": (payload.get("cell") or {}).get("theta"),
            "biology_seed": payload.get("biology_seed"),
            "stratum": payload.get("prestratified_kagoshima_stratum"),
            "kagoshima_stratum_verified": payload.get("kagoshima_stratum_verified"),
            "crn_paired": payload.get("crn_paired"),
            "all_match": not any(e.endswith("mismatch") for e in errors),
        },
        "provenance_validation": _operational_provenance_validation(prov, host, spec, job_id, facts),
        "output_contract_validation": _operational_output_validation(
            payload, log, tree, t4, linkage, linkage_counts, missing_keys, rescore_possible,
        ),
        "recorded_onset_rescore_evidence": rescore,
        "nondegeneracy_evidence": _operational_nondegeneracy_evidence(
            payload, seed_ring, observables, log, tree, positives,
        ),
        "mechanism_resolution": mechanism,
        "mechanism_configuration_echo": payload.get("arm_controls") or {},
        "campaign_s3_uri": f"s3://{BUCKET}/{prefix}",
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", default=str(DEFAULT_CAMPAIGN))
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--job-name", required=True)
    parser.add_argument("--block", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--download-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    result = validate_operational_canary(
        campaign_path=Path(args.campaign),
        job_id=args.job_id,
        job_name=args.job_name,
        block_name=args.block,
        seed=args.seed,
        download_dir=Path(args.download_dir),
        out_path=Path(args.out),
        profile=args.profile,
        region=args.region,
    )
    print(f"WROTE {args.out} valid={result['valid']} errors={result['errors']}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
