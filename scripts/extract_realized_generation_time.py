#!/usr/bin/env python3
"""Offline extractor for backward ADV-138 and cohort-forward generation time.

Reads archived COVID campaign cell JSONs (e.g. ``dp_route_decomp_02b_theta_bracket``
1,920-cell S3 archive or local ``--cells-dir``) and reports the unchanged D0-15
backward estimand plus the separate cohort-forward diagnostic stratified by
``(arm_id, theta)``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from picard_framework.analysis.generation_time import (  # noqa: E402
    DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY,
    DEFAULT_REALIZED_GT_MAX_DAY,
    DEFAULT_SHORT_INCUBATION_THRESHOLD_DAYS,
    aggregate_cohort_forward_generation_time,
    aggregate_realized_generation_time,
    extract_cell_cohort_forward_generation_time,
    extract_cell_realized_generation_time,
    is_founder_cell,
)

_SUMMARY_SCHEMA = "crusher/realized-generation-time-d0-15-with-cohort-forward/v1"
_EXPECTED_ARCHIVE_BUCKET_OWNER = "994254241749"
_CELL_PAYLOAD_MARKERS: frozenset[str] = frozenset({
    "passive_transmission_tree",
    "transmission_tree",
    "realized_generation_time_d0_15",
    "seed_ring",
    "observables",
    "cell",
    "is_founder",
    "aboard_window_acquisitions",
    "cumulative_ever_infected",
})


def _is_founder_cell(cell: Mapping[str, Any]) -> bool:
    return is_founder_cell(cell)


def _is_cell_artifact_name(name_or_key: str) -> bool:
    base = Path(name_or_key).name
    return base.startswith("cell_") and base.endswith(".json")


def _is_cell_payload(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    if raw.get("schema") == _SUMMARY_SCHEMA or "by_arm_theta" in raw:
        return False
    return any(key in raw for key in _CELL_PAYLOAD_MARKERS)


def _cell_group_key(cell: Mapping[str, Any]) -> tuple[str, float]:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    arm_id = str(cell.get("arm_id") or meta.get("arm_id") or "default")
    theta = float(meta.get("theta", cell.get("theta", 0.0)) or 0.0)
    return arm_id, theta


def _iter_local_cells(
    cells_dir: Path,
    *,
    exclude_path: Path | None = None,
) -> Iterable[dict[str, Any]]:
    excluded = exclude_path.resolve() if exclude_path is not None else None
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if excluded is not None and path.resolve() == excluded:
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        if _is_cell_payload(raw):
            yield raw


def _parse_s3_uri(uri: str) -> tuple[str, str]:
    if not uri.startswith("s3://"):
        raise ValueError(f"--s3-prefix must start with s3://, got {uri!r}")
    rest = uri[len("s3://") :]
    bucket, _, prefix = rest.partition("/")
    if not bucket:
        raise ValueError(f"Missing S3 bucket in {uri!r}")
    return bucket, prefix


def _iter_s3_cells(
    s3_prefix: str,
    *,
    expected_bucket_owner: str = _EXPECTED_ARCHIVE_BUCKET_OWNER,
) -> Iterable[dict[str, Any]]:
    import boto3  # Lazy import so offline local execution needs no AWS SDK.

    bucket, prefix = _parse_s3_uri(s3_prefix)
    client = boto3.client("s3")
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(
        Bucket=bucket,
        Prefix=prefix,
        ExpectedBucketOwner=expected_bucket_owner,
    ):
        for obj in page.get("Contents") or ():
            key = str(obj.get("Key") or "")
            if not _is_cell_artifact_name(key):
                continue
            body = client.get_object(
                Bucket=bucket,
                Key=key,
                ExpectedBucketOwner=expected_bucket_owner,
            )["Body"].read()
            raw = json.loads(body.decode("utf-8"))
            if _is_cell_payload(raw):
                yield raw


def summarize_cells(
    cells: Iterable[Mapping[str, Any]],
    *,
    max_day: int = DEFAULT_REALIZED_GT_MAX_DAY,
    founders_only: bool = True,
    forward_follow_through_day: int = DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY,
    short_incubation_threshold_days: float = DEFAULT_SHORT_INCUBATION_THRESHOLD_DAYS,
) -> dict[str, Any]:
    """Compute stratified backward ADV-138 plus cohort-forward GT summaries."""
    grouped: dict[tuple[str, float], list[dict[str, Any]]] = defaultdict(list)
    all_projected: list[dict[str, Any]] = []
    n_total = 0
    for cell in cells:
        n_total += 1
        if founders_only and not _is_founder_cell(cell):
            continue
        gt = extract_cell_realized_generation_time(cell, max_day=max_day, include_samples=False)
        forward_gt = extract_cell_cohort_forward_generation_time(
            cell,
            follow_through_day=forward_follow_through_day,
            short_incubation_threshold_days=short_incubation_threshold_days,
            include_samples=False,
        )
        compact = {
            "arm_id": _cell_group_key(cell)[0],
            "theta": _cell_group_key(cell)[1],
            "realized_generation_time_d0_15": gt,
            "cohort_forward_generation_time": forward_gt,
        }
        grouped[(compact["arm_id"], compact["theta"])].append(compact)
        all_projected.append(compact)

    strata = [
        {
            "arm_id": arm_id,
            "theta": theta,
            "realized_generation_time_d0_15": aggregate_realized_generation_time(
                group, max_day=max_day,
            ),
            "cohort_forward_generation_time": aggregate_cohort_forward_generation_time(
                group,
                follow_through_day=forward_follow_through_day,
                short_incubation_threshold_days=short_incubation_threshold_days,
            ),
        }
        for (arm_id, theta), group in sorted(grouped.items())
    ]
    return {
        "schema": _SUMMARY_SCHEMA,
        "max_day": int(max_day),
        "forward_follow_through_day": int(forward_follow_through_day),
        "short_incubation_threshold_days": float(short_incubation_threshold_days),
        "founders_only": bool(founders_only),
        "n_cells_scanned": n_total,
        "n_cells_included": len(all_projected),
        "overall": aggregate_realized_generation_time(all_projected, max_day=max_day),
        "cohort_forward_generation_time": aggregate_cohort_forward_generation_time(
            all_projected,
            follow_through_day=forward_follow_through_day,
            short_incubation_threshold_days=short_incubation_threshold_days,
        ),
        "by_arm_theta": strata,
    }


def _fmt(val: float | None) -> str:
    return "n/a" if val is None else f"{val:.3f}"


def render_markdown_table(summary: Mapping[str, Any]) -> str:
    """Format stratified backward and cohort-forward generation-time metrics as Markdown."""
    lines = [
        "| Arm | Theta | Founder Cells | Backward Overall Mean / Med (d) | Backward Gen-1 Mean / Med (d) | Backward Gen-2+ Mean / Med (d) | Forward Overall Mean / Med (d) | Forward D0-5 Mean / Med (d) | Forward D6-10 Mean / Med (d) | Short-Incubation Source Share |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary.get("by_arm_theta") or ():
        gt = row["realized_generation_time_d0_15"]
        ov = gt["overall"]
        g1 = gt["gen_1"]
        g2 = gt["gen_2_plus"]
        fwd = row["cohort_forward_generation_time"]
        fwd_ov = fwd["overall"]
        fwd_d0 = fwd["by_source_cohort"]["d0_5"]["overall"]
        fwd_d6 = fwd["by_source_cohort"]["d6_10"]["overall"]
        short_share = fwd["short_incubation_source"]["contributor_share"]
        lines.append(
            f"| {row['arm_id']} | {row['theta']:.1f} | {gt['n_cells_with_tree']} | "
            f"{_fmt(ov['edge_weighted_mean_days'])} / {_fmt(ov['cell_median_median_days'])} | "
            f"{_fmt(g1['edge_weighted_mean_days'])} / {_fmt(g1['cell_median_median_days'])} | "
            f"{_fmt(g2['edge_weighted_mean_days'])} / {_fmt(g2['cell_median_median_days'])} | "
            f"{_fmt(fwd_ov['edge_weighted_mean_days'])} / {_fmt(fwd_ov['cell_median_median_days'])} | "
            f"{_fmt(fwd_d0['edge_weighted_mean_days'])} / {_fmt(fwd_d0['cell_median_median_days'])} | "
            f"{_fmt(fwd_d6['edge_weighted_mean_days'])} / {_fmt(fwd_d6['cell_median_median_days'])} | "
            f"{_fmt(short_share)} |"
        )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--cells-dir", type=Path, help="Local directory of cell JSON files.")
    src.add_argument("--s3-prefix", type=str, help="S3 URI prefix (s3://bucket/prefix).")
    parser.add_argument("--expected-bucket-owner", default=_EXPECTED_ARCHIVE_BUCKET_OWNER)
    parser.add_argument("--max-day", type=int, default=DEFAULT_REALIZED_GT_MAX_DAY)
    parser.add_argument("--forward-follow-through-day", type=int, default=DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY)
    parser.add_argument("--short-incubation-threshold-days", type=float, default=DEFAULT_SHORT_INCUBATION_THRESHOLD_DAYS)
    parser.add_argument("--include-non-founders", action="store_true")
    parser.add_argument("--out-json", type=Path, default=None)
    parser.add_argument("--out-md", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    cells = (
        _iter_local_cells(args.cells_dir, exclude_path=args.out_json)
        if args.cells_dir is not None
        else _iter_s3_cells(args.s3_prefix, expected_bucket_owner=args.expected_bucket_owner)
    )
    summary = summarize_cells(
        cells,
        max_day=args.max_day,
        founders_only=not args.include_non_founders,
        forward_follow_through_day=args.forward_follow_through_day,
        short_incubation_threshold_days=args.short_incubation_threshold_days,
    )
    md = render_markdown_table(summary)
    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if args.out_md is not None:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md + "\n", encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
