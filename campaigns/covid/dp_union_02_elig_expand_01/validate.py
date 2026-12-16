#!/usr/bin/env python3
"""Frozen four-arm validation harness for DP-UNION-02-ELIG-EXPAND-01."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_02_reach_01 import readout as reach_readout  # noqa: E402
from crusher_labs.canonical_json import (  # noqa: E402
    canonical_json_bytes,
    canonical_json_sha256,
    strict_json_loads,
)

ARM_IDS = (
    "record_control",
    "elig_all_pubcap",
    "pubtier_cap_ceiling",
    "elig_all_cap_ceiling",
)
ARM_MODES = {
    "record_control": ("published", "published"),
    "elig_all_pubcap": ("expanded_all_published_tiers", "published"),
    "pubtier_cap_ceiling": ("published", "nonbinding_diagnostic"),
    "elig_all_cap_ceiling": ("expanded_all_published_tiers", "nonbinding_diagnostic"),
}
CPU_REPLICA = {"c6i": 0, "c7i": 1, "c7a": 2}
CPU_QUEUE = {
    "c6i": "picard-obsattrib-c6i-queue",
    "c7i": "picard-obsattrib-c7i-queue",
    "c7a": "picard-obsattrib-c7a-queue",
}
CPU_ENVIRONMENT = {
    "c6i": "picard-obsattrib-c6i-od",
    "c7i": "picard-obsattrib-c7i-od",
    "c7a": "picard-obsattrib-c7a-od",
}
CPU_INSTANCE = {"c6i": "c6i.4xlarge", "c7i": "c7i.4xlarge", "c7a": "c7a.4xlarge"}
CPU_MARKER = {"c6i": "8375C", "c7i": "8488C", "c7a": "EPYC 9R14"}
ORACLE_SHA256 = {
    "c6i": "8dee6ba0075e4b5341c9221a7dcdb009f72797c2e58ff788c5215e9912153c88",
    "c7i": "bd80b67fa06dd95053d1278f7a43682822f0bc591a205b6dba0debcda07b8f92",
    "c7a": "619c3567873cd8fa0474a9932375a0ca07d77e941fd3a3708d058cd568aa5811",
}
ORACLE_KEYS = {
    "c6i": "measure_t1e9_r0_c6i/cell_t1e9_s20200208_r0_c6i.json",
    "c7i": "measure_t1e9_r1_c7i/cell_t1e9_s20200208_r1_c7i.json",
    "c7a": "measure_t1e9_r2_c7a/cell_t1e9_s20200208_r2_c7a.json",
}
EXPECTED_ORACLE_CANONICAL_SHA256 = (
    "81a894da45689889de77c1cd2000dfc40df0cd4a7373c7da03b34f0639458bfe"
)
REACH_PREFIX = (
    "s3://crusherbucket-994254241749-us-east-1-an/"
    "campaign/covid_dp_union_02_reach_01/"
)
MAX_ARTIFACT_BYTES = 20 * 1024 * 1024
NORMALIZED_METADATA_PATHS = (
    ("arm_id",),
    ("design_id",),
    ("cell", "index"),
    ("cell", "arm_id"),
    ("cell", "key"),
    ("dp_union", "arm_id"),
    ("platform_fidelity", "input_hashes", "design_sha256"),
    ("platform_fidelity", "input_hashes", "run_spec_canonical_sha256"),
)
FIXED_TIERS = [
    "symptomatic_or_contact",
    "age_75_plus_or_comorbid",
    "age_65_74",
    "other_passengers",
    "crew",
]
NULL_OFFSETS = {6, 9, 16, 17}
INTERVENTION_FIELDS = {
    "schema_version", "arm_id", "eligibility_mode", "capacity_mode",
    "counterfactual", "historical_record", "comparator_scope",
    "campaign_source_sha256", "resolved_campaign_sha256",
    "campaign_day_tuple_schema", "campaign_day_rows",
}
CAMPAIGN_DAY_SCHEMA = [
    "date", "day_offset", "wave_or_empty", "published_tests_or_null",
    "eligibility_mode", "capacity_mode", "capacity_nonbinding",
    "active_tier_ids", "retest_tier_ids",
]

PHYSICAL_TOP_LEVEL = {
    "aboard_total", "acquisition_curve", "attack_rate",
    "confined_passenger_infections_during_quarantine",
    "confined_passenger_infections_during_window", "crew_duty_exclusion",
    "crew_window", "delivery", "dose_response",
    "during_quarantine_by_age_band", "during_quarantine_by_role",
    "during_quarantine_by_route", "during_quarantine_by_zone_class",
    "during_window_by_age_band", "during_window_by_role",
    "during_window_by_route", "during_window_by_zone_class",
    "exposure_cap_active", "exposure_cap_include_fixed_rings",
    "frailty_draw", "index_departed_epoch", "index_onset_day",
    "index_shedding_at_day0", "infections_after_quarantine",
    "infections_before_quarantine", "infections_by_age_band",
    "infections_during_quarantine", "infections_during_window",
    "infections_total", "info_suppression", "propensity_draw",
    "quarantine_witness", "sanitary_activity", "sanitary_visit_mode",
    "secretor_negative", "seed_ring", "ship_graph_immune",
    "susceptibility_draw",
}
OBSERVATION_TOP_LEVEL = {
    "dated_onsets_by_age_band", "first_onset_day", "lab_confirmed_by_role",
    "lab_confirmed_total", "observables", "observation_provenance",
    "onset_curve", "onset_eligibility_by_severity", "onset_recording",
    "recorded_onsets_by_severity", "specimen_channel",
    "vsp_reported_case_fraction_max",
}
METADATA_TOP_LEVEL = {
    "arm_id", "design_id", "execution_provenance", "intervention_provenance",
}
MIXED_TOP_LEVEL = {"cell", "dp_union", "platform_fidelity", "reach_provenance"}
FIXED_PATHS = (
    ("cell", "scenario_id"), ("cell", "theta"), ("cell", "infection_age_days"),
    ("cell", "imports"), ("cell", "seed"), ("dp_union", "theta"),
    ("dp_union", "seed"), ("dp_union", "smoke_num_epochs"),
)
PHYSICAL_NESTED_PATHS = (
    ("dp_union", "timing"),
    ("platform_fidelity", "resolved_platform_id"),
    ("platform_fidelity", "scenario_declared_platform_id"),
    ("platform_fidelity", "protocols_path"),
    ("platform_fidelity", "input_hashes", "scenario_record_sha256"),
    ("platform_fidelity", "input_hashes", "protocols_sha256"),
    ("platform_fidelity", "input_hashes", "platform_spatial_layout_sha256"),
    ("platform_fidelity", "input_hashes", "platform_air_flow_sha256"),
    ("platform_fidelity", "input_hashes", "pathogen_bundle_sha256"),
    ("platform_fidelity", "input_hashes", "agent_profile_bundle_sha256"),
    ("platform_fidelity", "fired_protocol_ids"),
    ("platform_fidelity", "close_zones_fired"),
    ("platform_fidelity", "close_zones_fired_flag"),
    ("reach_provenance", "pathogen_id"),
    ("reach_provenance", "infected_host_tuple_schema"),
    ("reach_provenance", "infected_hosts"),
    ("reach_provenance", "infected_roster_host_day_tuple_schema"),
)


def _path_get(obj: dict[str, Any], path: tuple[str, ...]) -> Any:
    value: Any = obj
    for key in path:
        if not isinstance(value, dict) or key not in value:
            raise KeyError(".".join(path))
        value = value[key]
    return value


def _canonical_value(value: Any) -> bytes:
    return canonical_json_bytes(value)


def _normalize_control(payload: dict[str, Any], *, candidate: bool) -> dict[str, Any]:
    obj = copy.deepcopy(payload)
    obj.pop("execution_provenance", None)
    if candidate:
        obj.pop("intervention_provenance", None)
    for path in NORMALIZED_METADATA_PATHS:
        target = obj
        for key in path[:-1]:
            if key not in target:
                raise ValueError(f"missing normalization path {'.'.join(path)}")
            target = target[key]
        if path[-1] not in target:
            raise ValueError(f"missing normalization path {'.'.join(path)}")
        target[path[-1]] = "<normalized-experiment-metadata>"
    return obj


def _oracle_object(raw: bytes) -> dict[str, Any]:
    digest = hashlib.sha256(raw).hexdigest()
    return {
        "raw_sha256": digest,
        "object": _normalize_control(strict_json_loads(raw), candidate=False),
    }


def _download_oracle(cpu_family: str, oracle_dir: Path) -> bytes:
    oracle_dir.mkdir(parents=True, exist_ok=True)
    key = ORACLE_KEYS[cpu_family]
    destination = oracle_dir / Path(key).name
    if not destination.exists():
        import boto3  # type: ignore[import-not-found]

        boto3.client("s3").download_file(
            "crusherbucket-994254241749-us-east-1-an",
            f"campaign/covid_dp_union_02_reach_01/{key}",
            str(destination),
        )
    return destination.read_bytes()


def _validate_control_oracle(
    control: dict[str, Any], cpu_family: str, oracle_dir: Path,
) -> dict[str, Any]:
    failures: list[str] = []
    try:
        raw = _download_oracle(cpu_family, oracle_dir)
        oracle = _oracle_object(raw)
        oracle_hash = canonical_json_sha256(oracle["object"])
        if oracle["raw_sha256"] != ORACLE_SHA256[cpu_family]:
            failures.append("oracle_raw_sha256_mismatch")
        if oracle_hash != EXPECTED_ORACLE_CANONICAL_SHA256:
            failures.append("oracle_canonical_sha256_mismatch")
        candidate = _normalize_control(control, candidate=True)
        candidate_hash = canonical_json_sha256(candidate)
        if canonical_json_bytes(candidate) != canonical_json_bytes(oracle["object"]):
            failures.append("control_oracle_candidate_mismatch")
        return {
            "passed": not failures,
            "failures": failures,
            "oracle_raw_sha256": oracle["raw_sha256"],
            "oracle_canonical_sha256": oracle_hash,
            "candidate_canonical_sha256": candidate_hash,
        }
    except Exception as exc:  # noqa: BLE001 - validation report must carry gate failure
        return {
            "passed": False,
            "failures": [f"control_oracle_error:{type(exc).__name__}:{exc}"],
        }


def _validate_top_level_accounting(payload: dict[str, Any]) -> list[str]:
    keys = set(payload)
    expected = (
        PHYSICAL_TOP_LEVEL | OBSERVATION_TOP_LEVEL | METADATA_TOP_LEVEL | MIXED_TOP_LEVEL
    )
    failures = []
    missing = sorted(expected - keys)
    unexpected = sorted(keys - expected)
    if missing:
        failures.append(f"physical_manifest_missing_top_level:{','.join(missing)}")
    if unexpected:
        failures.append(f"physical_manifest_unexpected_top_level:{','.join(unexpected)}")
    return failures


def _validate_mixed_keysets(payload: dict[str, Any]) -> list[str]:
    expectations = {
        "cell": {
            "index", "scenario_id", "theta", "infection_age_days", "imports",
            "seed", "arm_id", "key",
        },
        "dp_union": {
            "smoke_num_epochs", "theta", "arm_id", "seed", "timing", "t3",
            "onboard_table", "capture",
        },
        "platform_fidelity": {
            "resolved_platform_id", "scenario_declared_platform_id",
            "protocols_path", "input_hashes", "fired_protocol_ids",
            "close_zones_fired", "close_zones_fired_flag",
        },
        "reach_provenance": {
            "pathogen_id", "infected_host_tuple_schema", "infected_hosts",
            "infected_roster_host_day_tuple_schema", "infected_roster_host_days",
        },
    }
    failures = []
    for key, expected in expectations.items():
        actual = set((payload.get(key) or {}).keys())
        if actual != expected:
            failures.append(f"{key}_keyset_mismatch:{sorted(actual ^ expected)}")
    hashes = set(((payload.get("platform_fidelity") or {}).get("input_hashes") or {}).keys())
    expected_hashes = {
        "design_sha256", "run_spec_canonical_sha256", "scenario_record_sha256",
        "protocols_sha256", "platform_spatial_layout_sha256",
        "platform_air_flow_sha256", "pathogen_bundle_sha256",
        "agent_profile_bundle_sha256",
    }
    if hashes != expected_hashes:
        failures.append(f"input_hashes_keyset_mismatch:{sorted(hashes ^ expected_hashes)}")
    return failures


def _validate_physical_equality(payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    failures: list[str] = []
    for arm_id, payload in payloads.items():
        for failure in _validate_top_level_accounting(payload):
            failures.append(f"{arm_id}:{failure}")
        for failure in _validate_mixed_keysets(payload):
            failures.append(f"{arm_id}:{failure}")
    reference = payloads[ARM_IDS[0]]
    paths = (
        [(key,) for key in sorted(PHYSICAL_TOP_LEVEL)]
        + list(FIXED_PATHS)
        + list(PHYSICAL_NESTED_PATHS)
    )
    mismatches: list[str] = []
    for path in paths:
        try:
            expected = _canonical_value(_path_get(reference, path))
        except KeyError:
            failures.append(f"missing_required_path:{'.'.join(path)}")
            continue
        for arm_id in ARM_IDS[1:]:
            try:
                actual = _canonical_value(_path_get(payloads[arm_id], path))
            except KeyError:
                failures.append(f"{arm_id}:missing_required_path:{'.'.join(path)}")
                continue
            if actual != expected:
                mismatches.append(f"{arm_id}:{'.'.join(path)}")
    if mismatches:
        failures.append("physical_trajectory_mismatch:" + ",".join(mismatches[:50]))
    return {"passed": not failures, "failures": failures, "compared_path_count": len(paths)}


def _row_is_valid(row: Any, offset: int) -> bool:
    if not isinstance(row, list) or len(row) != len(CAMPAIGN_DAY_SCHEMA):
        return False
    date, row_offset, wave, tests, elig, cap, nonbinding, tiers, retests = row
    return (
        isinstance(date, str) and len(date) == 10
        and row_offset == offset and isinstance(wave, str)
        and (tests is None or isinstance(tests, int))
        and isinstance(elig, str) and isinstance(cap, str)
        and isinstance(nonbinding, bool)
        and isinstance(tiers, list) and len(tiers) == len(set(tiers))
        and all(tier in FIXED_TIERS for tier in tiers)
        and isinstance(retests, list) and len(retests) == len(set(retests))
        and all(tier in FIXED_TIERS for tier in retests)
    )


def _published_campaign_rows() -> list[dict[str, Any]]:
    source = json.loads(
        (_REPO_ROOT / "data/observation/covid_testing_campaigns.json").read_text(),
    )
    entry = next(
        item for item in source["campaigns"]
        if item["campaign_id"] == "diamond_princess_2020"
    )
    return list(entry["days"])


def _validate_against_published_rows(arm_id: str, rows: list[Any]) -> list[str]:
    failures = []
    if len(rows) != 19:
        return failures
    published_rows = _published_campaign_rows()
    if len(published_rows) != 19:
        return ["published_campaign_source_not_19_rows"]
    expanded = "elig_all" in arm_id
    for row, published in zip(rows, published_rows, strict=True):
        offset = int(published["day_offset"])
        expected_tiers = (
            FIXED_TIERS if expanded and offset in {0, 1, 2, 3, 4, 5}
            else published["tiers"]
        )
        exact = [
            (row[0] == published["date"], "date"),
            (row[1] == offset, "day_offset"),
            (row[2] == (published.get("wave") or ""), "wave"),
            (row[3] == published.get("tests"), "published_tests"),
            (row[7] == expected_tiers, "active_tier_ids"),
            (row[8] == published.get("retest_tiers", []), "retest_tier_ids"),
        ]
        failures.extend(
            f"published_campaign_day_{offset}_{name}_mismatch"
            for matches, name in exact if not matches
        )
    return failures


def _validate_intervention_one(arm_id: str, payload: dict[str, Any]) -> list[str]:
    block = payload.get("intervention_provenance")
    if not isinstance(block, dict):
        return ["intervention_provenance_missing"]
    failures = []
    if set(block) != INTERVENTION_FIELDS:
        failures.append("intervention_provenance_field_set_mismatch")
    elig, cap = ARM_MODES[arm_id]
    checks = [
        ("schema_version", "dp_union_02_elig_expand_01_v1"),
        ("arm_id", arm_id),
        ("eligibility_mode", elig),
        ("capacity_mode", cap),
        ("counterfactual", arm_id != "record_control"),
        ("historical_record", arm_id == "record_control"),
        ("comparator_scope", "within_model_observation_only"),
    ]
    for key, expected in checks:
        if block.get(key) != expected:
            failures.append(f"intervention_{key}_mismatch")
    if block.get("campaign_day_tuple_schema") != CAMPAIGN_DAY_SCHEMA:
        failures.append("campaign_day_tuple_schema_mismatch")
    rows = block.get("campaign_day_rows")
    if not isinstance(rows, list) or len(rows) != 19:
        failures.append("campaign_day_rows_not_19")
        rows = []
    elif any(not _row_is_valid(row, offset) for offset, row in enumerate(rows)):
        failures.append("campaign_day_row_type_or_order_mismatch")
    return (
        failures
        + _validate_intervention_rows(arm_id, cap, rows)
        + _validate_against_published_rows(arm_id, rows)
    )


def _validate_intervention_rows(arm_id: str, cap: str, rows: list[Any]) -> list[str]:
    failures = []
    if len(rows) != 19:
        return failures
    for offset, row in enumerate(rows):
        tests = row[3]
        tiers = row[7]
        retests = row[8]
        nonbinding = row[6]
        if offset in NULL_OFFSETS and tests is not None:
            failures.append(f"null_day_{offset}_not_null")
        if offset in {0, 1, 2, 3, 4, 5}:
            expected = FIXED_TIERS if "elig_all" in arm_id else FIXED_TIERS[:2]
            if tiers != expected:
                failures.append(f"expanded_day_{offset}_tiers_mismatch")
        elif offset == 18:
            if tiers != ["crew"] or retests != ["crew"] or row[2] != "crew_wave":
                failures.append("crew_wave_row_mismatch")
        elif tiers != FIXED_TIERS:
            failures.append(f"published_later_day_{offset}_tiers_mismatch")
        expected_nonbinding = cap == "nonbinding_diagnostic" and isinstance(tests, int) and tests > 0
        if nonbinding != expected_nonbinding:
            failures.append(f"capacity_nonbinding_day_{offset}_mismatch")
    return failures


def _validate_interventions(payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    failures = []
    for arm_id, payload in payloads.items():
        failures.extend(
            f"{arm_id}:{failure}"
            for failure in _validate_intervention_one(arm_id, payload)
        )
    reference = payloads[ARM_IDS[0]]
    fixed_paths = (
        ("onset_eligibility_by_severity",), ("onset_recording",),
        ("specimen_channel", "retest_negatives_on_indication"),
        ("specimen_channel", "retest_negatives_on_sweep"),
        ("specimen_channel", "campaign_waves"),
    )
    for path in fixed_paths:
        expected = _canonical_value(_path_get(reference, path))
        for arm_id in ARM_IDS[1:]:
            if _canonical_value(_path_get(payloads[arm_id], path)) != expected:
                failures.append(f"fixed_observation_config_mismatch:{arm_id}:{'.'.join(path)}")
    return {"passed": not failures, "failures": failures}


def _validate_schema_reconciliation(payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    failures = []
    direct_starved = None
    obs_residual = None
    for arm_id, payload in payloads.items():
        reduced = reach_readout.reduce_cell_payload(payload)
        for failure in reduced["reconciliation"]["failures"]:
            failures.append(f"{arm_id}:{failure}")
        if arm_id == "record_control":
            direct_starved = reduced["direct_waterfall"]["direct_starved_count"]
            obs_residual = reduced["obs_attrib_residual_starved_count"]
    if direct_starved != obs_residual:
        failures.append("control_starved_obs_residual_mismatch")
    return {
        "passed": not failures,
        "failures": sorted(set(failures)),
        "control_direct_starved_count": direct_starved,
        "control_obs_residual": obs_residual,
        "control_reconciliation_discrepancy": (
            None if direct_starved is None or obs_residual is None
            else direct_starved - obs_residual
        ),
    }


def _validate_cpu(payloads: dict[str, dict[str, Any]], cpu_family: str) -> dict[str, Any]:
    failures = []
    for arm_id, payload in payloads.items():
        execution = payload.get("execution_provenance") or {}
        batch = execution.get("batch") or {}
        exact_ce = batch.get("compute_environment") == CPU_ENVIRONMENT[cpu_family]
        expected = [
            (execution.get("expected_cpu_family") == cpu_family, "expected_cpu_family"),
            (CPU_MARKER[cpu_family] in str(execution.get("cpu_model")), "cpu_model"),
            (execution.get("instance_type") == CPU_INSTANCE[cpu_family], "instance_type"),
            (exact_ce, "compute_environment"),
            (batch.get("job_queue") == CPU_QUEUE[cpu_family], "job_queue"),
        ]
        failures.extend(
            f"{arm_id}:cpu_{name}_mismatch" for ok, name in expected if not ok
        )
    return {"passed": not failures, "failures": failures}


def _validate_compactness(paths: dict[str, Path]) -> dict[str, Any]:
    failures = []
    byte_counts = {}
    for arm_id, path in paths.items():
        size = path.stat().st_size
        byte_counts[arm_id] = size
        raw = path.read_bytes()
        try:
            parsed = strict_json_loads(raw)
            compact = json.dumps(parsed, separators=(",", ":")).encode("utf-8") + b"\n"
        except ValueError:
            failures.append(f"{arm_id}:artifact_not_strict_json")
            continue
        if raw != compact:
            failures.append(f"{arm_id}:artifact_not_compact_json")
        if size > MAX_ARTIFACT_BYTES:
            failures.append(f"{arm_id}:artifact_over_20mib")
    return {"passed": not failures, "failures": failures, "artifact_bytes": byte_counts}


def _artifact_name(seed: int, cpu_family: str, arm_id: str) -> str:
    return f"validation_t1e9_s{seed}_{cpu_family}_{arm_id}.json"


def _run_arm(args: argparse.Namespace, arm_id: str, artifact: Path) -> dict[str, Any]:
    command = [
        sys.executable,
        str(_REPO_ROOT / "campaigns/covid/dp_union_02_elig_expand_01/cell.py"),
        "--design", args.design,
        "--theta", str(args.theta),
        "--arm", arm_id,
        "--seed", str(args.seed),
        "--out", str(artifact.parent),
        "--cpu-family", args.cpu_family,
        "--obs-attrib",
        "--reach-attrib",
        "--replica-index", str(CPU_REPLICA[args.cpu_family]),
        "--artifact-name", artifact.name,
    ]
    if args.num_epochs is not None:
        command += ["--num-epochs", str(args.num_epochs)]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    return {
        "arm_id": arm_id,
        "returncode": completed.returncode,
        "stdout_tail": completed.stdout[-2000:],
        "stderr_tail": completed.stderr[-2000:],
    }


def _safe_gate(name: str, evaluate: Any) -> dict[str, Any]:
    try:
        return evaluate()
    except Exception as exc:  # noqa: BLE001 - hard-gate failure must reach the report
        return {
            "passed": False,
            "failures": [f"{name}_error:{type(exc).__name__}:{exc}"],
        }


def _write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"WROTE {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", required=True)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", default="record_control")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--out", required=True)
    parser.add_argument("--cpu-family", required=True, choices=sorted(CPU_REPLICA))
    parser.add_argument("--artifact-name", required=True)
    parser.add_argument("--num-epochs", type=int, default=None)
    parser.add_argument("--oracle-dir", default=None)
    parser.add_argument(
        "--audit-existing", action="store_true",
        help="load existing four arm artifacts instead of rerunning the workers",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.out)
    artifact_paths = {
        arm_id: out_dir / _artifact_name(args.seed, args.cpu_family, arm_id)
        for arm_id in ARM_IDS
    }
    runs = []
    payloads: dict[str, dict[str, Any]] = {}
    load_failures = []
    for arm_id in ARM_IDS:
        if not args.audit_existing:
            runs.append(_run_arm(args, arm_id, artifact_paths[arm_id]))
        try:
            payloads[arm_id] = strict_json_loads(artifact_paths[arm_id].read_bytes())
        except Exception as exc:  # noqa: BLE001 - report instead of losing evidence
            load_failures.append(f"{arm_id}:artifact_load_error:{type(exc).__name__}:{exc}")

    gates: dict[str, Any] = {}
    gates["worker_completion"] = {
        "passed": not load_failures and all(run["returncode"] == 0 for run in runs),
        "failures": load_failures + [
            f"{run['arm_id']}:worker_returncode_{run['returncode']}"
            for run in runs if run["returncode"] != 0
        ],
    }
    if len(payloads) == len(ARM_IDS):
        gates["artifact_compactness"] = _safe_gate(
            "artifact_compactness", lambda: _validate_compactness(artifact_paths),
        )
        gates["control_oracle"] = _safe_gate(
            "control_oracle",
            lambda: _validate_control_oracle(
                payloads["record_control"], args.cpu_family,
                Path(args.oracle_dir) if args.oracle_dir else out_dir / "oracle",
            ),
        )
        gates["physical_trajectory_equality"] = _safe_gate(
            "physical_trajectory_equality",
            lambda: _validate_physical_equality(payloads),
        )
        gates["intervention_perturbation_witness"] = _safe_gate(
            "intervention_perturbation_witness",
            lambda: _validate_interventions(payloads),
        )
        gates["schema_reconciliation"] = _safe_gate(
            "schema_reconciliation", lambda: _validate_schema_reconciliation(payloads),
        )
        gates["cpu_pinning_evidence"] = _safe_gate(
            "cpu_pinning_evidence", lambda: _validate_cpu(payloads, args.cpu_family),
        )
    report = {
        "validation_id": "dp_union_02_elig_expand_01_v1",
        "seed": args.seed,
        "theta": args.theta,
        "cpu_family": args.cpu_family,
        "arm_ids": list(ARM_IDS),
        "artifact_names": {arm: path.name for arm, path in artifact_paths.items()},
        "runs": runs,
        "audit_existing": bool(args.audit_existing),
        "gates": gates,
        "all_gates_passed": bool(gates) and all(
            gate.get("passed") is True for gate in gates.values()
        ),
    }
    _write_report(out_dir / args.artifact_name, report)
    return 0 if report["all_gates_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
