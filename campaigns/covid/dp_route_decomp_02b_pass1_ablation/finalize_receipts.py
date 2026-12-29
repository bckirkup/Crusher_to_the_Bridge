#!/usr/bin/env python3
"""Write compact git receipts and upload bulky Pass-1 ablation evidence to S3."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import boto3

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_pass1_ablation.write_firewall_receipt import (  # noqa: E402
    build_receipt as build_firewall_receipt,
)

CAMPAIGN_DIR = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_pass1_ablation"
DEFAULT_RECEIPTS_DIR = CAMPAIGN_DIR / "receipts"
DEFAULT_S3_URI = (
    "s3://crusherbucket-994254241749-us-east-1-an/"
    "campaign/covid_dp_route_decomp_02b_pass1_ablation/analysis/final_receipts/"
)
READOUT_SCALAR_KEYS = (
    "schema",
    "valid",
    "campaign_id",
    "campaign_class",
    "mode",
    "expected_total_cells",
    "n_total_cells",
    "theta_selection_performed",
    "primary_reporting_lag",
    "design_validation",
    "firewall",
    "inference_hierarchy",
    "adv123_telemetry_audit",
    "t4_mizumoto_day31_audit",
    "completeness",
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {path}")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _s3_parts(s3_uri: str) -> tuple[str, str]:
    parsed = urlparse(s3_uri)
    if parsed.scheme != "s3" or not parsed.netloc:
        raise ValueError(f"invalid S3 URI: {s3_uri}")
    return parsed.netloc, parsed.path.lstrip("/").rstrip("/")


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(_REPO_ROOT))
    except ValueError:
        return str(resolved)


def _upload_evidence(
    path: Path,
    *,
    name: str,
    s3_uri: str,
    profile: str,
    region: str,
    skip_upload: bool,
) -> dict[str, Any]:
    bucket, prefix = _s3_parts(s3_uri)
    sha256 = _sha256(path)
    stem, suffix = os.path.splitext(name)
    archive_name = f"{stem}.sha256-{sha256}{suffix}"
    key = f"{prefix}/{archive_name}" if prefix else archive_name
    ref = {
        "local_filename": path.name,
        "archive_filename": archive_name,
        "bytes": path.stat().st_size,
        "sha256": sha256,
        "s3_uri": f"s3://{bucket}/{key}",
        "uploaded": not skip_upload,
    }
    if not skip_upload:
        session = boto3.session.Session(profile_name=profile, region_name=region)
        session.client("s3").upload_file(str(path), bucket, key)
        print(f"UPLOADED {path} -> {ref['s3_uri']}")
    return ref


def _strip_paired_seed_deltas(contrasts: dict[str, Any]) -> None:
    for contrast in contrasts.values():
        for theta_row in (contrast.get("by_theta") or {}).values():
            for metric_row in (theta_row.get("metrics") or {}).values():
                deltas = metric_row.pop("paired_seed_deltas", None)
                metric_row["paired_seed_deltas_location"] = "full_readout_s3"
                metric_row["paired_seed_delta_count"] = len(deltas or {})


def compact_readout(readout: dict[str, Any], full_ref: dict[str, Any]) -> dict[str, Any]:
    """Retain aggregate scientific readout while pointing seed-level deltas at S3."""
    out = {key: copy.deepcopy(readout.get(key)) for key in READOUT_SCALAR_KEYS}
    out["schema"] = "crusher/covid-dp-route-decomp-02b-pass1-ablation/readout-summary/v1"
    out["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    out["full_readout_evidence"] = full_ref
    out["formal_joint_admissibility"] = copy.deepcopy(readout["formal_joint_admissibility"])
    contrasts = copy.deepcopy(readout["paired_crn_contrasts"])
    _strip_paired_seed_deltas(contrasts)
    out["paired_crn_contrasts"] = contrasts
    out["swab_allocation_diagnostics"] = copy.deepcopy(readout["swab_allocation_diagnostics"])
    return out


def _list_summary(values: list[Any], *, limit: int = 20) -> dict[str, Any]:
    return {"count": len(values), "examples": values[:limit]}


def compact_execution_audit(audit: dict[str, Any], full_ref: dict[str, Any]) -> dict[str, Any]:
    """Retain exact coverage/provenance/mechanism gates without per-cell rows."""
    records = audit.get("cell_records") or []
    return {
        "schema": "crusher/covid-dp-pass1-ablation/execution-validation-summary/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "valid": audit.get("valid"),
        "errors": audit.get("errors"),
        "campaign_id": audit.get("campaign_id"),
        "campaign_name": audit.get("campaign_name"),
        "campaign_image_digest": audit.get("campaign_image_digest"),
        "campaign_engine_git_sha": audit.get("campaign_engine_git_sha"),
        "campaign_engine_tree_sha256": audit.get("campaign_engine_tree_sha256"),
        "campaign_queue": audit.get("campaign_queue"),
        "campaign_s3_prefix": audit.get("campaign_s3_prefix"),
        "cells_expected": audit.get("cells_expected"),
        "cells_present": audit.get("cells_present"),
        "cells_validated": audit.get("cells_validated"),
        "canary_cells_validated": audit.get("canary_cells_validated"),
        "canary_nondegenerate": audit.get("canary_nondegenerate"),
        "missing_artifacts": _list_summary(audit.get("missing_artifacts") or []),
        "unexpected_artifacts": _list_summary(audit.get("unexpected_artifacts") or []),
        "duplicate_artifact_names": _list_summary(audit.get("duplicate_artifact_names") or []),
        "failed_attempt_artifacts_excluded": _list_summary(
            audit.get("failed_attempt_artifacts_excluded") or [],
        ),
        "n_failed_attempt_artifacts_excluded": audit.get("n_failed_attempt_artifacts_excluded"),
        "parity_counts": audit.get("parity_counts"),
        "per_block_validated": audit.get("per_block_validated"),
        "unique_batch_job_count": len(audit.get("unique_batch_job_ids") or []),
        "instance_types": audit.get("instance_types"),
        "nondegeneracy_evidence": audit.get("nondegeneracy_evidence"),
        "mechanism_resolution": audit.get("mechanism_resolution"),
        "cell_record_count": len(records),
        "cell_records_location": "full_execution_audit_s3",
        "full_execution_audit_evidence": full_ref,
    }


def _compact_job(job: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "job_id",
        "job_name",
        "status",
        "status_reason",
        "job_definition",
        "array_index",
        "created_at_utc",
        "started_at_utc",
        "stopped_at_utc",
        "queue_wait_seconds",
        "runtime_seconds",
        "attempt_count",
        "container_exit_code",
    )
    return {key: job.get(key) for key in keys}


def _compact_array(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "block": entry.get("block"),
        "size": entry.get("size"),
        "submission_role": entry.get("submission_role"),
        "job_name": entry.get("job_name"),
        "job_definition": entry.get("job_definition"),
        "array_job_id": entry.get("array_job_id"),
        "parent": _compact_job(entry.get("parent") or {}),
        "child_status_counts": entry.get("child_status_counts"),
        "child_details_location": "batch_execution_manifest_s3",
    }


def compact_manifest(manifest: dict[str, Any], full_ref: dict[str, Any]) -> dict[str, Any]:
    """Retain fleet-level Batch evidence while pointing child rows at S3."""
    arrays = [
        _compact_array(manifest.get("validated_prereceipt_canary20") or {}),
        *[_compact_array(entry) for entry in manifest.get("production_blocks") or []],
    ]
    jobdef_parity = copy.deepcopy(manifest.get("job_definition_image_parity") or {})
    return {
        "schema": "crusher/covid-dp-pass1-ablation/batch-execution-manifest-summary/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "aws_account": manifest.get("aws_account"),
        "region": manifest.get("region"),
        "queue": manifest.get("queue"),
        "campaign_name": manifest.get("campaign_name"),
        "campaign_id": manifest.get("campaign_id"),
        "image_digest": manifest.get("image_digest"),
        "engine_git_sha": manifest.get("engine_git_sha"),
        "engine_tree_sha256": manifest.get("engine_tree_sha256"),
        "overlay_tree_sha256": manifest.get("overlay_tree_sha256"),
        "s3_prefix_uri": manifest.get("s3_prefix_uri"),
        "submission_evidence": manifest.get("submission_evidence"),
        "operational_canary": {
            "validation_receipt": (manifest.get("operational_canary") or {}).get("validation_receipt"),
            "job": _compact_job((manifest.get("operational_canary") or {}).get("job") or {}),
        },
        "arrays": arrays,
        "job_definition_image_parity": jobdef_parity,
        "s3_cell_inventory": manifest.get("s3_cell_inventory"),
        "totals": manifest.get("totals"),
        "production_totals": manifest.get("production_totals"),
        "validated_prereceipt_canary_totals": manifest.get("validated_prereceipt_canary_totals"),
        "totals_note": manifest.get("totals_note"),
        "parent_status_counts": manifest.get("parent_status_counts"),
        "completion_marker_reuse_note": manifest.get("completion_marker_reuse_note"),
        "full_batch_execution_manifest_evidence": full_ref,
    }


def finalize(args: argparse.Namespace) -> int:
    readout_path = Path(args.readout)
    audit_path = Path(args.execution_audit)
    manifest_path = Path(args.manifest)
    receipts_dir = Path(args.receipts_dir)
    refs = {
        "full_readout": _upload_evidence(
            readout_path,
            name="full_readout_1440.json",
            s3_uri=args.s3_uri,
            profile=args.profile,
            region=args.region,
            skip_upload=args.skip_upload,
        ),
        "full_execution_audit": _upload_evidence(
            audit_path,
            name="execution_audit_1440.json",
            s3_uri=args.s3_uri,
            profile=args.profile,
            region=args.region,
            skip_upload=args.skip_upload,
        ),
        "batch_execution_manifest": _upload_evidence(
            manifest_path,
            name="batch_execution_manifest.json",
            s3_uri=args.s3_uri,
            profile=args.profile,
            region=args.region,
            skip_upload=args.skip_upload,
        ),
    }
    readout_summary = compact_readout(_load_json(readout_path), refs["full_readout"])
    audit_summary = compact_execution_audit(_load_json(audit_path), refs["full_execution_audit"])
    manifest_summary = compact_manifest(_load_json(manifest_path), refs["batch_execution_manifest"])
    readout_summary_path = receipts_dir / "full_readout_1440_summary.json"
    audit_summary_path = receipts_dir / "execution_validation_1440_summary.json"
    manifest_summary_path = receipts_dir / "batch_execution_manifest_summary.json"
    _write_json(readout_summary_path, readout_summary)
    _write_json(audit_summary_path, audit_summary)
    _write_json(manifest_summary_path, manifest_summary)
    firewall = build_firewall_receipt(readout_summary_path)
    firewall_path = receipts_dir / "firewall_immutability_locks.json"
    _write_json(firewall_path, firewall)
    seam_execution = (
        (audit_summary.get("mechanism_resolution") or {}).get("feb19_21_disembarkation_execution") or {}
    )
    index = {
        "schema": "crusher/covid-dp-pass1-ablation/receipt-artifact-index/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "receipt_validity_scope": (
            "artifact, provenance, completeness, mechanism-echo, and firewall validation; "
            "scientific interpretability of the disembarkation contrast is separately gated by "
            "intended_intervention_execution_complete"
        ),
        "intended_intervention_execution_complete": bool(seam_execution.get("operative_seam_exercised")),
        "compact_receipts": {
            "readout_summary": _display_path(readout_summary_path),
            "execution_validation_summary": _display_path(audit_summary_path),
            "batch_execution_manifest_summary": _display_path(manifest_summary_path),
            "firewall_immutability_locks": _display_path(firewall_path),
        },
        "s3_evidence": refs,
        "all_compact_receipts_valid": bool(
            readout_summary.get("valid")
            and audit_summary.get("valid")
            and firewall.get("all_locks_clean"),
        ),
    }
    _write_json(receipts_dir / "receipt_artifact_index.json", index)
    return 0 if index["all_compact_receipts_valid"] else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readout", required=True)
    parser.add_argument("--execution-audit", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--receipts-dir", type=Path, default=DEFAULT_RECEIPTS_DIR)
    parser.add_argument("--s3-uri", default=DEFAULT_S3_URI)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--skip-upload", action="store_true")
    args = parser.parse_args()
    return finalize(args)


if __name__ == "__main__":
    raise SystemExit(main())
