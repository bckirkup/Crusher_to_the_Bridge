"""Focused tests for the frozen CPU-stratified OBS-ATTRIB-02 design."""
from __future__ import annotations

import json
from argparse import Namespace
from pathlib import Path

import pytest

from campaigns.covid.dp_union_01.execution_provenance import execution_provenance
from campaigns.covid.dp_union_02_obs_attrib_02 import entry, readout, validate
from crusher_labs.specimen_provenance import SPECIMEN_TUPLE_SCHEMA

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/dp_union_02_obs_attrib_02"
CPU_MODELS = {
    "c6i": "Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz",
    "c7i": "Intel(R) Xeon(R) Platinum 8488C",
    "c7a": "AMD EPYC 9R14",
}


def _payload(replica: int, *, cpu_family: str | None = None) -> dict:
    family = cpu_family or readout.REPLICA_CPU_FAMILY[replica]
    return {
        "acquisition_curve": {"total_by_day": {"0": 3, "32": 1}},
        "infections_total": 4,
        "dp_union": {
            "theta": 10000000.0,
            "seed": 20200208,
            "t3": {"by_day": {}, "positives_through_day": 0},
            "capture": {"conditioned_capture": 0.25},
        },
        "observation_provenance": {
            "tuple_schema": SPECIMEN_TUPLE_SCHEMA,
            "specimens": [],
            "roster_days": [],
        },
        "execution_provenance": {
            "replica_index": replica,
            "expected_cpu_family": family,
            "cpu_model": CPU_MODELS[family],
            "cpu_flags_normalized_sorted_sha256": family,
            "batch": {
                "compute_environment": readout.CPU_COMPUTE_ENVIRONMENT[family],
                "job_id": "test-job",
                "job_queue": readout.CPU_JOB_QUEUE[family],
            },
        },
    }


def _write_cell(directory: Path, replica: int, payload: dict, *, cpu_override: str | None = None) -> Path:
    family = cpu_override or readout.REPLICA_CPU_FAMILY[replica]
    path = directory / f"cell_t1e7_s20200208_r{replica}_{family}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_campaign_freezes_exact_thirty_cpu_stratified_cells() -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    measurement = {
        name: block for name, block in spec["blocks"].items() if name.startswith("obs_")
    }
    assert len(measurement) == 6
    assert sum(len(block["seeds"]) for block in measurement.values()) == 30
    assert spec["s3_prefix"] == "campaign/covid_dp_union_02_obs_attrib_02/"
    for block in measurement.values():
        replica = block["args"]["replica_index"]
        assert block["args"]["cpu_family"] == readout.REPLICA_CPU_FAMILY[replica]
        assert block["artifact"] == "cell_t{theta_label}_s{seed}_r{replica}_{cpu_family}.json"
        assert block["seeds"] == readout.FROZEN_SEEDS
    validation = [
        block for name, block in spec["blocks"].items() if name.startswith("validation_")
    ]
    assert len(validation) == 3
    assert {block["args"]["theta"] for block in validation} == {1e6, 1e7, 1e9}
    assert {block["args"]["cpu_family"] for block in validation} == {"c6i", "c7i", "c7a"}


def test_entrypoint_artifact_and_argv_preserve_exact_cell_identity(tmp_path) -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    block = spec["blocks"]["obs_t1e7_r1_c7i"]
    args = Namespace(block="obs_t1e7_r1_c7i", platform="diamond_princess")
    command, artifact = entry.build_argv(args, block, 20200320, tmp_path)

    assert artifact.name == "cell_t1e7_s20200320_r1_c7i.json"
    assert "--cpu-family" in command
    assert command[command.index("--cpu-family") + 1] == "c7i"
    assert command[command.index("--replica-index") + 1] == "1"


def test_execution_provenance_records_expected_cpu_family() -> None:
    provenance = execution_provenance(1, expected_cpu_family="c7i")
    assert provenance["expected_cpu_family"] == "c7i"


def test_correct_cpu_strata_reduce_as_cross_silicon(tmp_path) -> None:
    paths = [
        _write_cell(tmp_path, replica, _payload(replica))
        for replica in range(3)
    ]
    reduced = readout.reduce_cells(paths)
    seed = reduced["theta"]["10000000.0"]["seeds"]["20200208"]

    assert reduced["valid_cell_count"] == 3
    assert reduced["invalid_cells"] == []
    assert seed["complete_replica_set"] is True
    assert seed["robustness_label"] == "cross_silicon_robust"
    assert seed["cpu_support_families"] == ["c6i", "c7a", "c7i"]
    assert seed["canonical_distinct_hash_count"] == 1
    assert seed["canonical_bit_identical_across_replicas"] is True


def test_wrong_cpu_model_invalidates_only_the_wrongly_placed_replica(tmp_path) -> None:
    wrong = _payload(1, cpu_family="c6i")
    paths = [
        _write_cell(tmp_path, 0, _payload(0)),
        _write_cell(tmp_path, 1, wrong),
        _write_cell(tmp_path, 2, _payload(2)),
    ]
    reduced = readout.reduce_cells(paths)
    invalid = reduced["invalid_cells"]
    seed = reduced["theta"]["10000000.0"]["seeds"]["20200208"]

    assert reduced["valid_cell_count"] == 2
    assert len(invalid) == 1
    assert invalid[0]["replica_index"] == 1
    assert "cpu_family_model_mismatch" in invalid[0]["failures"]
    assert seed["complete_replica_set"] is False
    assert seed["within_sample_numerically_robust"] is False


def test_filename_cpu_identity_mismatch_invalidates_the_cell(tmp_path) -> None:
    path = _write_cell(tmp_path, 1, _payload(1), cpu_override="c6i")
    reduced = readout.reduce_cells([path])

    assert reduced["valid_cell_count"] == 0
    assert "artifact_cpu_family_mismatch" in reduced["invalid_cells"][0]["failures"]


def test_missing_frozen_cells_are_reported_without_substitution(tmp_path) -> None:
    paths = [
        _write_cell(tmp_path, replica, _payload(replica))
        for replica in range(3)
    ]
    reduced = readout.reduce_cells(paths)
    audit = reduced["artifact_identity"]

    assert audit["observed_cell_count"] == 3
    assert audit["identity_reconciled"] is False
    assert len(audit["missing_cell_identities"]) == 27
    assert audit["unexpected_cell_identities"] == []


def test_validation_report_embeds_instrumented_execution_provenance(tmp_path, monkeypatch) -> None:
    def fake_run(args, instrumented: bool) -> Path:
        payload = {"fixed": 1}
        if instrumented:
            payload["observation_provenance"] = {"specimens": []}
            payload["execution_provenance"] = {
                "cpu_model": CPU_MODELS["c7i"],
                "batch": {"job_queue": readout.CPU_JOB_QUEUE["c7i"]},
            }
        path = tmp_path / ("instrumented.json" if instrumented else "control.json")
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    monkeypatch.setattr(validate, "_run_worker", fake_run)
    assert validate.main([
        "--design", "design.json", "--theta", "10000000", "--arm", "union_niid",
        "--seed", "20200208", "--out", str(tmp_path),
        "--artifact-name", "validation.json", "--cpu-family", "c7i",
    ]) == 0
    report = json.loads((tmp_path / "validation.json").read_text(encoding="utf-8"))
    assert report["artifacts_equal"] is True
    assert report["instrumented_execution_provenance"]["cpu_model"] == CPU_MODELS["c7i"]
    assert report["instrumented_execution_provenance"]["batch"]["job_queue"] == readout.CPU_JOB_QUEUE["c7i"]


def test_duplicate_identity_excludes_all_duplicate_rows_from_completion(tmp_path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    paths = [
        _write_cell(first, 0, _payload(0)),
        _write_cell(second, 0, _payload(0)),
        _write_cell(tmp_path, 1, _payload(1)),
        _write_cell(tmp_path, 2, _payload(2)),
    ]
    reduced = readout.reduce_cells(paths)
    seed = reduced["theta"]["10000000.0"]["seeds"]["20200208"]

    assert reduced["valid_cell_count"] == 2
    assert seed["complete_replica_set"] is False
    assert reduced["artifact_identity"]["duplicate_cell_identities"] == ["t1e7/s20200208/r0/c6i"]
    assert reduced["cpu_family_summary"]["c6i"]["valid_cell_count"] == 0
    assert reduced["cpu_family_summary"]["c7i"]["valid_cell_count"] == 1
    assert reduced["cpu_family_summary"]["c7a"]["valid_cell_count"] == 1


def test_theta_with_no_valid_cells_still_gets_incomplete_verdict() -> None:
    reduced = readout.reduce_cells([])

    assert set(reduced["theta"]) == {"10000000.0", "1000000000.0"}
    for theta in reduced["theta"].values():
        assert theta["measurement_complete"] is False
        assert theta["dominant_loss_mode"] == "measurement incomplete"


def test_unknown_cpu_model_cannot_supply_cross_silicon_evidence(tmp_path) -> None:
    unknown = _payload(1)
    unknown["execution_provenance"]["cpu_model"] = "unknown"
    unknown["execution_provenance"]["instance_type"] = "c7i.4xlarge"
    paths = [
        _write_cell(tmp_path, 0, _payload(0)),
        _write_cell(tmp_path, 1, unknown),
        _write_cell(tmp_path, 2, _payload(2)),
    ]
    reduced = readout.reduce_cells(paths)

    assert reduced["valid_cell_count"] == 2
    assert "cpu_model_unverified" in reduced["invalid_cells"][0]["failures"]
    seed = reduced["theta"]["10000000.0"]["seeds"]["20200208"]
    assert seed["robustness_label"] == "unstable"


@pytest.mark.parametrize("replica,family", [(0, "c6i"), (1, "c7i"), (2, "c7a")])
def test_frozen_replica_cpu_assignment(replica: int, family: str) -> None:
    assert readout.REPLICA_CPU_FAMILY[replica] == family
    assert readout.CPU_COMPUTE_ENVIRONMENT[family] == f"picard-obsattrib-{family}-od"
    assert readout.CPU_JOB_QUEUE[family] == f"picard-obsattrib-{family}-queue"
