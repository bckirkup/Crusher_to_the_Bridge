#!/usr/bin/env python3
"""Same-seed behavioral-invariance audit against archived theta-bracket cells."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_onset_linkage import CAMPAIGN_ID  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_onset_linkage.execution_audit import (  # noqa: E402
    _artifact_name,
)

DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/campaign.json"
BUCKET = "crusherbucket-994254241749-us-east-1-an"
ARCHIVED_PREFIX = "campaign/covid_dp_route_decomp_02b_theta_bracket/"
STRIPPED_TOP_LEVEL_KEYS = frozenset({
    "onset_record_linkage",
    "execution_provenance",
    "campaign_id",
    "theta_bracket_id",
    "theta_bracket_design_sha256",
})
MAX_DIFF_PATHS = 20


def _canonical_json(payload: Any) -> str:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=True,
    )


def _canonical_sha256(payload: Any) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _strip_identity_fields(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        str(key): value
        for key, value in payload.items()
        if str(key) not in STRIPPED_TOP_LEVEL_KEYS
    }


def _both_missing(value: Any, other: Any) -> bool:
    return value is MISSING and other is MISSING


MISSING = object()


def _scalar_equal(left: Any, right: Any) -> bool:
    if isinstance(left, float) and isinstance(right, float):
        if math.isnan(left) and math.isnan(right):
            return True
        return left == right and math.copysign(1.0, left) == math.copysign(1.0, right)
    return type(left) is type(right) and left == right


def _append_diff(
    diff_paths: list[dict[str, Any]],
    path: str,
    left: Any,
    right: Any,
) -> None:
    if len(diff_paths) >= MAX_DIFF_PATHS:
        return
    diff_paths.append({
        "path": path or "$",
        "archived_type": type(left).__name__,
        "instrumented_type": type(right).__name__,
    })


def _diff_values(left: Any, right: Any, path: str, diff_paths: list[dict[str, Any]]) -> None:
    """Record the first differing key paths without printing payload values."""
    if len(diff_paths) >= MAX_DIFF_PATHS:
        return
    if _both_missing(left, right):
        return
    if left is MISSING or right is MISSING:
        _append_diff(diff_paths, path, left, right)
        return
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        for key in sorted(set(left) | set(right), key=str):
            _diff_values(
                left.get(key, MISSING),
                right.get(key, MISSING),
                f"{path}.{key}" if path else str(key),
                diff_paths,
            )
            if len(diff_paths) >= MAX_DIFF_PATHS:
                return
        return
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            _append_diff(diff_paths, f"{path}.length" if path else "length", left, right)
            return
        for index, (lval, rval) in enumerate(zip(left, right, strict=True)):
            _diff_values(lval, rval, f"{path}[{index}]", diff_paths)
            if len(diff_paths) >= MAX_DIFF_PATHS:
                return
        return
    if not _scalar_equal(left, right):
        _append_diff(diff_paths, path, left, right)


def _aws_session(profile: str | None, region: str) -> boto3.session.Session:
    kwargs: dict[str, Any] = {"region_name": region}
    if profile:
        kwargs["profile_name"] = profile
    return boto3.session.Session(**kwargs)


def _load_json_bytes(raw: bytes) -> Any:
    return json.loads(raw.decode("utf-8"))


def _fetch_s3_json(s3: Any, key: str) -> tuple[bytes, Any]:
    response = s3.get_object(Bucket=BUCKET, Key=key)
    raw = response["Body"].read()
    return raw, _load_json_bytes(raw)


def _new_artifact_path(cells_dir: Path, artifact_name: str) -> Path | None:
    matches = sorted(cells_dir.rglob(artifact_name))
    return matches[0] if len(matches) == 1 else None


def _compare_pair(
    *,
    archived_payload: Mapping[str, Any],
    instrumented_payload: Mapping[str, Any],
) -> tuple[bool, str, str, list[dict[str, Any]]]:
    archived_behavioral = _strip_identity_fields(archived_payload)
    instrumented_behavioral = _strip_identity_fields(instrumented_payload)
    archived_hash = _canonical_sha256(archived_behavioral)
    instrumented_hash = _canonical_sha256(instrumented_behavioral)
    if archived_hash == instrumented_hash:
        return True, archived_hash, instrumented_hash, []
    diff_paths: list[dict[str, Any]] = []
    _diff_values(archived_behavioral, instrumented_behavioral, "", diff_paths)
    return False, archived_hash, instrumented_hash, diff_paths


def _empty_pair_record(block_name: str, seed: int, artifact_name: str) -> dict[str, Any]:
    return {
        "block": block_name,
        "seed": int(seed),
        "artifact_name": artifact_name,
        "status": "missing",
        "exact_match": False,
        "errors": [],
        "first_difference_paths": [],
    }


def _audit_one_coordinate(
    *,
    s3: Any,
    cells_dir: Path,
    block_name: str,
    block: Mapping[str, Any],
    seed: int,
) -> dict[str, Any]:
    artifact_name = _artifact_name(block, int(seed))
    record = _empty_pair_record(block_name, seed, artifact_name)
    archived_key = f"{ARCHIVED_PREFIX}{block_name}/{artifact_name}"
    record["archived_s3_key"] = archived_key
    new_path = _new_artifact_path(cells_dir, artifact_name)
    if new_path is None:
        record["errors"].append("instrumented_artifact_missing_or_duplicate")
        return record
    record["instrumented_path"] = str(new_path)
    try:
        archived_raw, archived_payload = _fetch_s3_json(s3, archived_key)
    except Exception as exc:  # noqa: BLE001 - receipt must preserve the failure class
        record["errors"].append(f"archived_fetch_failed:{type(exc).__name__}")
        return record
    try:
        instrumented_raw = new_path.read_bytes()
        instrumented_payload = _load_json_bytes(instrumented_raw)
    except (OSError, json.JSONDecodeError) as exc:
        record["errors"].append(f"instrumented_read_failed:{type(exc).__name__}")
        return record
    record["archived_artifact_sha256"] = hashlib.sha256(archived_raw).hexdigest()
    record["instrumented_artifact_sha256"] = hashlib.sha256(instrumented_raw).hexdigest()
    exact, archived_behavioral_hash, instrumented_behavioral_hash, diffs = _compare_pair(
        archived_payload=archived_payload,
        instrumented_payload=instrumented_payload,
    )
    record.update({
        "status": "exact_match" if exact else "mismatch",
        "exact_match": exact,
        "archived_behavioral_sha256": archived_behavioral_hash,
        "instrumented_behavioral_sha256": instrumented_behavioral_hash,
        "first_difference_paths": diffs,
    })
    if not exact:
        record["errors"].append("behavioral_payload_drift")
    return record


def audit_same_seed_invariance(
    *,
    cells_dir: Path,
    spec: Mapping[str, Any],
    block_name: str | None = None,
    seeds_per_block: int | None = None,
    seed_filter: set[int] | None = None,
    profile: str | None = "picard",
    region: str = "us-east-1",
) -> dict[str, Any]:
    """Compare instrumented local cells with archived same-seed S3 cells."""
    session = _aws_session(profile, region)
    s3 = session.client("s3")
    records: list[dict[str, Any]] = []
    expected = 0
    for name, block in sorted((spec.get("blocks") or {}).items()):
        if block_name is not None and name != block_name:
            continue
        seeds = [int(seed) for seed in block.get("seeds") or ()]
        if seeds_per_block is not None:
            seeds = seeds[: int(seeds_per_block)]
        if seed_filter is not None:
            seeds = [seed for seed in seeds if seed in seed_filter]
        expected += len(seeds)
        for seed in seeds:
            records.append(_audit_one_coordinate(
                s3=s3,
                cells_dir=cells_dir,
                block_name=name,
                block=block,
                seed=seed,
            ))
    exact = sum(1 for row in records if row["exact_match"])
    mismatches = [row for row in records if row["status"] == "mismatch"]
    missing = [row for row in records if row["status"] == "missing"]
    valid = bool(records) and exact == expected and not mismatches and not missing
    return {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/same-seed-behavioral-invariance/v1",
        "valid": valid,
        "campaign_id": CAMPAIGN_ID,
        "comparison_source": "COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01",
        "comparison_rule": (
            "exact behavioral payload equality after removing only predeclared "
            "additive instrumentation and execution/provenance identity fields"
        ),
        "stripped_top_level_keys": sorted(STRIPPED_TOP_LEVEL_KEYS),
        "archived_s3_prefix": f"s3://{BUCKET}/{ARCHIVED_PREFIX}",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "block_filter": block_name,
        "seeds_per_block": seeds_per_block,
        "seed_filter": sorted(seed_filter) if seed_filter is not None else None,
        "cells_expected": expected,
        "cells_compared": len(records),
        "exact_matches": exact,
        "mismatches": len(mismatches),
        "missing": len(missing),
        "mismatch_cells": [
            {
                "block": row["block"],
                "seed": row["seed"],
                "first_difference_paths": row["first_difference_paths"],
            }
            for row in mismatches[:50]
        ],
        "missing_cells": [
            {"block": row["block"], "seed": row["seed"], "errors": row["errors"]}
            for row in missing[:50]
        ],
        "cell_records": records,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--campaign", default=str(DEFAULT_CAMPAIGN))
    parser.add_argument("--block", default=None)
    parser.add_argument("--seeds-per-block", type=int, default=None)
    parser.add_argument(
        "--seeds",
        default=None,
        help="optional comma-separated exact seed filter within the selected block(s)",
    )
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--out", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    spec = json.loads(Path(args.campaign).read_text(encoding="utf-8"))
    seed_filter = (
        {int(token) for token in args.seeds.split(",") if token.strip()}
        if args.seeds
        else None
    )
    result = audit_same_seed_invariance(
        cells_dir=Path(args.cells_dir),
        spec=spec,
        block_name=args.block,
        seeds_per_block=args.seeds_per_block,
        seed_filter=seed_filter,
        profile=args.profile,
        region=args.region,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"WROTE {out} ({result['exact_matches']}/{result['cells_expected']} exact; "
        f"valid={result['valid']})",
    )
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
