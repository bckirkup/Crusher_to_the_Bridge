"""Frozen CPU-stratified observation-loss reduction for DP-UNION-02-OBS-ATTRIB-02."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from campaigns.covid.dp_union_02_obs_attrib_01 import readout as base

READOUT_ID = "DP-UNION-02-OBS-ATTRIB-02"
REPLICA_CPU_FAMILY = {0: "c6i", 1: "c7i", 2: "c7a"}
CPU_COMPUTE_ENVIRONMENT = {
    "c6i": "picard-obsattrib-c6i-od",
    "c7i": "picard-obsattrib-c7i-od",
    "c7a": "picard-obsattrib-c7a-od",
}
CPU_JOB_QUEUE = {
    "c6i": "picard-obsattrib-c6i-queue",
    "c7i": "picard-obsattrib-c7i-queue",
    "c7a": "picard-obsattrib-c7a-queue",
}
CPU_MODEL_MARKERS = {
    "c6i": ("8375C",),
    "c7i": ("8488C",),
    "c7a": ("EPYC 9R14",),
}
FROZEN_THETAS = [10000000.0, 1000000000.0]
FROZEN_SEEDS = list(base.FROZEN_SEEDS)
CELL_NAME_RE = re.compile(
    r"^cell_t(?P<theta>[^_]+)_s(?P<seed>\d+)_r(?P<replica>[012])_"
    r"(?P<cpu>c6i|c7i|c7a)\.json$",
)


def _theta_label(theta: Any) -> str:
    label = f"{float(theta):.0e}"
    return label.replace("e+0", "e").replace("e+", "e").replace("e-0", "e-")


def _identity(theta: float, seed: int, replica: int) -> str:
    family = REPLICA_CPU_FAMILY[replica]
    return f"t{_theta_label(theta)}/s{seed}/r{replica}/{family}"


def _expected_identities() -> list[str]:
    return [
        _identity(theta, seed, replica)
        for theta in FROZEN_THETAS
        for seed in FROZEN_SEEDS
        for replica in sorted(REPLICA_CPU_FAMILY)
    ]


def _canonical_stripped_sha256(payload: dict[str, Any]) -> str:
    stripped = dict(payload)
    stripped.pop("execution_provenance", None)
    encoded = json.dumps(stripped, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _family_from_model(cpu_model: str | None) -> str | None:
    text = str(cpu_model or "")
    matches = [
        family for family, markers in CPU_MODEL_MARKERS.items()
        if any(marker in text for marker in markers)
    ]
    return matches[0] if len(matches) == 1 else None


def _family_from_instance_type(instance_type: str | None) -> str | None:
    family = str(instance_type or "").partition(".")[0]
    return family if family in REPLICA_CPU_FAMILY.values() else None


def _observed_cpu_family(row: dict[str, Any]) -> tuple[str | None, bool]:
    by_model = _family_from_model(row.get("cpu_model"))
    by_instance = _family_from_instance_type(row.get("instance_type"))
    conflict = bool(by_model and by_instance and by_model != by_instance)
    return by_model or by_instance, conflict


def _name_parts(path: Path) -> dict[str, Any] | None:
    match = CELL_NAME_RE.fullmatch(path.name)
    if match is None:
        return None
    parts: dict[str, Any] = match.groupdict()
    parts["seed"] = int(parts["seed"])
    parts["replica"] = int(parts["replica"])
    return parts


def _placement_failures(
    path: Path,
    row: dict[str, Any],
    payload: dict[str, Any],
) -> tuple[list[str], str | None, str | None]:
    failures: list[str] = []
    parts = _name_parts(path)
    replica = row.get("replica_index")
    expected = REPLICA_CPU_FAMILY.get(replica) if isinstance(replica, int) else None
    if parts is None:
        failures.append("artifact_name_identity_mismatch")
    else:
        if parts["theta"] != _theta_label(row.get("theta")):
            failures.append("artifact_theta_identity_mismatch")
        if parts["seed"] != row.get("seed"):
            failures.append("artifact_seed_identity_mismatch")
        if parts["replica"] != replica:
            failures.append("artifact_replica_identity_mismatch")
        if expected is not None and parts["cpu"] != expected:
            failures.append("artifact_cpu_family_mismatch")
    if expected is None:
        failures.append("execution_replica_not_in_frozen_assignment")
        return sorted(set(failures)), expected, None

    execution = payload.get("execution_provenance") or {}
    declared = execution.get("expected_cpu_family")
    if declared != expected:
        failures.append(
            "execution_missing_expected_cpu_family" if declared is None
            else "expected_cpu_family_mismatch",
        )
    batch = row.get("batch") or {}
    if batch.get("compute_environment") != CPU_COMPUTE_ENVIRONMENT[expected]:
        failures.append("cpu_compute_environment_mismatch")
    if batch.get("job_queue") != CPU_JOB_QUEUE[expected]:
        failures.append("cpu_job_queue_mismatch")
    cpu_model_text = str(row.get("cpu_model") or "").strip().lower()
    if not cpu_model_text or cpu_model_text == "unknown":
        failures.append("cpu_model_unverified")
    observed, conflict = _observed_cpu_family(row)
    if conflict:
        failures.append("cpu_family_evidence_conflict")
    elif observed != expected:
        failures.append(
            "cpu_family_unverified" if observed is None
            else "cpu_family_model_mismatch",
        )
    instance_type = row.get("instance_type")
    if instance_type and not str(instance_type).startswith(f"{expected}."):
        failures.append("cpu_family_instance_type_mismatch")
    return sorted(set(failures)), expected, observed


def _augmented_row(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    row = base.waterfall(payload)
    row["artifact"] = str(path)
    placement, expected, observed = _placement_failures(path, row, payload)
    failures = sorted(set(row["reconciliation"]["failures"]) | set(placement))
    row["reconciliation"] = {"passed": not failures, "failures": failures}
    row["cpu_family_expected"] = expected
    row["cpu_family_observed"] = observed
    row["canonical_stripped_sha256"] = _canonical_stripped_sha256(payload)
    return row


def _invalid_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "artifact": row["artifact"],
            "theta": row["theta"],
            "seed": row["seed"],
            "replica_index": row["replica_index"],
            "cpu_family_expected": row.get("cpu_family_expected"),
            "cpu_family_observed": row.get("cpu_family_observed"),
            "failures": row["reconciliation"]["failures"],
        }
        for row in rows if not row["reconciliation"]["passed"]
    ]


def _cell_identity(row: dict[str, Any]) -> str | None:
    replica = row.get("replica_index")
    if not isinstance(replica, int) or replica not in REPLICA_CPU_FAMILY:
        return None
    try:
        return _identity(float(row["theta"]), int(row["seed"]), replica)
    except (TypeError, ValueError):
        return None


def _identity_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    observed = [_cell_identity(row) for row in rows]
    observed = [identity for identity in observed if identity is not None]
    counts = Counter(observed)
    expected = set(_expected_identities())
    return {
        "expected_cell_count": len(expected),
        "observed_cell_count": len(rows),
        "missing_cell_identities": sorted(expected - set(observed)),
        "unexpected_cell_identities": sorted(set(observed) - expected),
        "duplicate_cell_identities": sorted(
            identity for identity, count in counts.items() if count > 1
        ),
        "identity_reconciled": (
            len(rows) == len(expected)
            and set(observed) == expected
            and all(count == 1 for count in counts.values())
        ),
    }


def _annotate_seed_robustness(seed_reduction: dict[str, Any]) -> None:
    replicates = seed_reduction.get("replicates") or []
    votes = {
        str(row.get("cpu_family_expected")): row.get("plurality_vote")
        for row in replicates
    }
    hashes = {
        str(row.get("cpu_family_expected")): row.get("canonical_stripped_sha256")
        for row in replicates
    }
    majority = seed_reduction.get("majority_vote")
    supporting_families = sorted(
        str(row.get("cpu_family_expected"))
        for row in replicates
        if row.get("plurality_vote") == majority and row.get("cpu_family_expected")
    )
    seed_reduction["cpu_family_votes"] = votes
    seed_reduction["canonical_stripped_sha256_by_cpu_family"] = hashes
    seed_reduction["canonical_distinct_hash_count"] = len({
        value for value in hashes.values() if value
    })
    seed_reduction["canonical_bit_identical_across_replicas"] = (
        len(replicates) == 3
        and len({value for value in hashes.values() if value}) == 1
    )
    seed_reduction["cpu_support_families"] = supporting_families


def _annotate_reduction(reduction: dict[str, Any], rows_by_artifact: dict[str, dict[str, Any]]) -> None:
    for theta_reduction in (reduction.get("theta") or {}).values():
        for seed_reduction in (theta_reduction.get("seeds") or {}).values():
            for row in seed_reduction.get("replicates") or []:
                augmented = rows_by_artifact.get(str(row.get("artifact"))) or {}
                for key in (
                    "cpu_family_expected",
                    "cpu_family_observed",
                    "canonical_stripped_sha256",
                ):
                    row[key] = augmented.get(key)
            _annotate_seed_robustness(seed_reduction)


def _cpu_family_summary(
    rows: list[dict[str, Any]], admissible_artifacts: set[str],
) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for replica, family in sorted(REPLICA_CPU_FAMILY.items()):
        family_rows = [row for row in rows if row.get("cpu_family_expected") == family]
        valid = [
            row for row in family_rows
            if row["reconciliation"]["passed"] and str(row["artifact"]) in admissible_artifacts
        ]
        by_theta: dict[str, Any] = {}
        for theta in FROZEN_THETAS:
            theta_rows = [row for row in family_rows if row.get("theta") == theta]
            theta_valid = [
                row for row in theta_rows
                if row["reconciliation"]["passed"]
                and str(row["artifact"]) in admissible_artifacts
            ]
            by_theta[str(theta)] = {
                "cell_count": len(theta_rows),
                "valid_cell_count": len(theta_valid),
                "plurality_votes": dict(Counter(
                    str(row.get("plurality_vote")) for row in theta_valid
                )),
            }
        summary[family] = {
            "assigned_replica_index": replica,
            "compute_environment": CPU_COMPUTE_ENVIRONMENT[family],
            "job_queue": CPU_JOB_QUEUE[family],
            "cell_count": len(family_rows),
            "valid_cell_count": len(valid),
            "wrongly_placed_or_unverified_cell_count": sum(
                1 for row in family_rows
                if any(failure.startswith("cpu_") or failure.startswith("expected_cpu_")
                       for failure in row["reconciliation"]["failures"])
            ),
            "cpu_models": sorted({
                str(row.get("cpu_model")) for row in family_rows if row.get("cpu_model")
            }),
            "instance_types": sorted({
                str(row.get("instance_type")) for row in family_rows if row.get("instance_type")
            }),
            "by_theta": by_theta,
        }
    return summary


def _empty_theta_reduction(theta: float) -> dict[str, Any]:
    categories = {
        category: {
            "median_share_all_across_seeds": None,
            "range_share_all_across_seeds": [None, None],
            "median_share_nonpositive_across_seeds": None,
            "range_across_seeds": [None, None],
            "majority_vote_seed_count": 0,
        }
        for category in base.CATEGORIES
    }
    return {
        "seeds": {},
        "complete_seed_count": 0,
        "measurement_complete": False,
        "categories": categories,
        "dominant_loss_modes": [],
        "dominant_loss_mode": "measurement incomplete",
        "historical_equivalence_scalars": {},
        "canonical_pilot": base.CANONICAL_PILOT.get(str(theta)) or {},
    }


def _ensure_frozen_theta_entries(reduction: dict[str, Any]) -> None:
    theta_reductions = reduction.setdefault("theta", {})
    for theta in FROZEN_THETAS:
        theta_reductions.setdefault(str(theta), _empty_theta_reduction(theta))


def reduce_cells(paths: list[Path]) -> dict[str, Any]:
    """Reduce exactly the frozen artifacts after CPU-placement reconciliation."""
    rows = [_augmented_row(path) for path in paths]
    rows_by_artifact = {str(row["artifact"]): row for row in rows}
    identities = [_cell_identity(row) for row in rows]
    identity_counts = Counter(identity for identity in identities if identity)
    expected = set(_expected_identities())
    valid_paths = [
        Path(str(row["artifact"]))
        for row, identity in zip(rows, identities, strict=True)
        if row["reconciliation"]["passed"]
        and identity in expected
        and identity_counts[identity] == 1
    ]
    reduction = base.reduce_cells(valid_paths)
    _ensure_frozen_theta_entries(reduction)
    _annotate_reduction(reduction, rows_by_artifact)
    reduction["readout_id"] = READOUT_ID
    reduction["cell_count"] = len(rows)
    reduction["valid_cell_count"] = len(valid_paths)
    reduction["invalid_cells"] = _invalid_rows(rows)
    reduction["cpu_family_assignment"] = {
        str(replica): family for replica, family in sorted(REPLICA_CPU_FAMILY.items())
    }
    reduction["cpu_family_summary"] = _cpu_family_summary(
        rows, {str(path) for path in valid_paths},
    )
    reduction["artifact_identity"] = _identity_audit(rows)
    return reduction


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    paths = sorted(args.artifacts.rglob("cell_t*_s*_r*_*.json"))
    reduction = reduce_cells(paths)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(reduction, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} cells={reduction['cell_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
