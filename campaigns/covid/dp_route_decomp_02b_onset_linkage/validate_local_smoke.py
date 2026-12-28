#!/usr/bin/env python3
"""Validate a local full-length smoke artifact before image build/submission."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_onset_linkage import CAMPAIGN_ID  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_onset_linkage.execution_audit import (  # noqa: E402
    REQUIRED_OUTPUT_KEYS,
    _check_controls,
    _check_coordinates,
    _check_onset_record_linkage,
)
from crusher_labs.onset_record_linkage import score_recorded_onset_t4_variants  # noqa: E402

DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/campaign.json"


def _invariance_cell_record(invariance: dict, seed: int) -> dict | None:
    for row in invariance.get("cell_records") or []:
        if isinstance(row, dict) and int(row.get("seed") or -1) == int(seed):
            return row
    return None


def validate_local_smoke(
    *,
    campaign_path: Path,
    artifact_path: Path,
    invariance_path: Path,
    block_name: str,
    seed: int,
    out_path: Path,
) -> dict:
    spec = json.loads(campaign_path.read_text(encoding="utf-8"))
    block = spec["blocks"][block_name]
    raw = artifact_path.read_bytes()
    artifact_sha256 = hashlib.sha256(raw).hexdigest()
    payload = json.loads(raw.decode("utf-8"))
    invariance = json.loads(invariance_path.read_text(encoding="utf-8"))

    errors: list[str] = []
    errors.extend(_check_coordinates(payload, block_name, block, int(seed)))
    errors.extend(_check_controls(payload, block))
    errors.extend(_check_onset_record_linkage(payload))
    missing_keys = [key for key in REQUIRED_OUTPUT_KEYS if key not in payload or payload[key] is None]
    if missing_keys:
        errors.append("required_output_keys_missing:" + ",".join(missing_keys))

    linkage = payload.get("onset_record_linkage") or {}
    counts = linkage.get("counts") or {}
    if int(counts.get("positive_specimen_rows") or 0) <= 0:
        errors.append("smoke_positive_specimen_rows_degenerate")
    if int(counts.get("dated_onset_records") or 0) <= 0:
        errors.append("smoke_dated_onset_records_degenerate")
    try:
        rescore = score_recorded_onset_t4_variants(linkage, through_day=31)
        if rescore.get("schema") != "crusher/recorded-onset-t4-contract-crosswalk-diagnostic/v1":
            errors.append("recorded_onset_rescore_schema_mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        rescore = {"error": f"{type(exc).__name__}: {exc}"}
        errors.append(f"recorded_onset_rescore_failed:{type(exc).__name__}")

    expected_filter = invariance.get("seed_filter") == [int(seed)]
    if invariance.get("valid") is not True or not expected_filter:
        errors.append("same_seed_behavioral_invariance_failed")
    invariance_cell = _invariance_cell_record(invariance, int(seed))
    receipt_artifact_sha256 = (
        invariance_cell.get("instrumented_artifact_sha256") if invariance_cell else None
    )
    if receipt_artifact_sha256 != artifact_sha256:
        errors.append("same_seed_behavioral_invariance_artifact_digest_mismatch")

    result = {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/local-smoke-validation/v1",
        "valid": not errors,
        "errors": errors,
        "campaign_id": CAMPAIGN_ID,
        "artifact_path": str(artifact_path),
        "artifact_sha256": artifact_sha256,
        "artifact_bytes": len(raw),
        "block": block_name,
        "seed": int(seed),
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "output_contract": {
            "required_top_level_keys_present": not missing_keys,
            "missing_keys": missing_keys,
            "positive_specimen_rows": counts.get("positive_specimen_rows"),
            "positive_specimen_hosts": counts.get("positive_specimen_hosts"),
            "dated_onset_records": counts.get("dated_onset_records"),
            "positive_hosts_without_dated_onset_record": counts.get(
                "positive_specimen_hosts_without_dated_onset_record",
            ),
        },
        "frozen_mizumoto_day31_t4_echo": payload.get("mizumoto_day31_t4"),
        "recorded_onset_rescore_evidence": rescore,
        "same_seed_behavioral_invariance": {
            "receipt_path": str(invariance_path),
            "valid": invariance.get("valid"),
            "cells_expected": invariance.get("cells_expected"),
            "exact_matches": invariance.get("exact_matches"),
            "mismatches": invariance.get("mismatches"),
            "missing": invariance.get("missing"),
            "stripped_top_level_keys": invariance.get("stripped_top_level_keys"),
            "matched_artifact_sha256": artifact_sha256,
            "receipt_instrumented_artifact_sha256": receipt_artifact_sha256,
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", default=str(DEFAULT_CAMPAIGN))
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--invariance", required=True)
    parser.add_argument("--block", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    result = validate_local_smoke(
        campaign_path=Path(args.campaign),
        artifact_path=Path(args.artifact),
        invariance_path=Path(args.invariance),
        block_name=args.block,
        seed=args.seed,
        out_path=Path(args.out),
    )
    print(f"WROTE {args.out} valid={result['valid']} errors={result['errors']}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
