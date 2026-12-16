"""Focused grammar and provenance tests for DP-UNION-02-ELIG-EXPAND-01."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from campaigns.covid.dp_union_02_elig_expand_01 import entry
from crusher_labs.canonical_json import canonical_json_bytes, strict_json_loads
from crusher_labs.specimen_provenance import roster_day_counters
from crusher_labs.testing_campaign import (
    CAMPAIGN_DAY_TUPLE_SCHEMA,
    PUBLISHED_LADDER_TIER_IDS,
    load_campaigns,
)
from picard_framework.covid_boarding_screen import load_design

REPO = Path(__file__).resolve().parents[1]
DESIGN = "picard_framework/runs/covid_dp_union_02_elig_expand_01_design.json"
CAMPAIGN_ID = "diamond_princess_2020"
START_DAY = 16
ARM_IDS = (
    "record_control",
    "elig_all_pubcap",
    "pubtier_cap_ceiling",
    "elig_all_cap_ceiling",
)


def _campaign(eligibility="published", capacity="published"):
    return load_campaigns(
        campaign_ids=[CAMPAIGN_ID],
        start_days={CAMPAIGN_ID: START_DAY},
        waves=["crew_wave"],
        eligibility_mode=eligibility,
        capacity_mode=capacity,
    )[CAMPAIGN_ID]


def test_expansion_exactly_early_positive_days() -> None:
    published = _campaign()
    expanded = _campaign(eligibility="expanded_all_published_tiers")
    assert [day.tiers for day in published.days[:6]] == [
        PUBLISHED_LADDER_TIER_IDS[:2]
    ] * 6
    assert [day.tiers for day in expanded.days[:6]] == [
        PUBLISHED_LADDER_TIER_IDS
    ] * 6
    assert [day.tests for day in expanded.days] == [
        day.tests for day in published.days
    ]
    assert [day.tiers for day in expanded.days[6:]] == [
        day.tiers for day in published.days[6:]
    ]
    assert all(not day.retest_tiers for day in expanded.days[:6])


def test_provenance_exact_19_rows_nulls_and_crew_wave() -> None:
    block = _campaign(
        eligibility="expanded_all_published_tiers",
        capacity="nonbinding_diagnostic",
    ).intervention_provenance("elig_all_cap_ceiling")
    assert block["schema_version"] == "dp_union_02_elig_expand_01_v1"
    assert block["campaign_day_tuple_schema"] == CAMPAIGN_DAY_TUPLE_SCHEMA
    rows = block["campaign_day_rows"]
    assert len(rows) == 19
    assert [row[1] for row in rows] == list(range(19))
    for row in rows:
        assert isinstance(row[0], str)
        assert isinstance(row[1], int)
        assert isinstance(row[2], str)
        assert row[3] is None or isinstance(row[3], int)
        assert isinstance(row[6], bool)
        assert len(row[7]) == len(set(row[7]))
        assert len(row[8]) == len(set(row[8]))
    assert all(rows[offset][3] is None for offset in (6, 9, 16, 17))
    assert rows[18][2] == "crew_wave"
    assert rows[18][3] == 831
    assert rows[18][7] == ["crew"]
    assert rows[18][8] == ["crew"]
    assert rows[0][7] == list(PUBLISHED_LADDER_TIER_IDS)
    assert rows[0][8] == []
    assert rows[0][6] is True
    assert rows[6][6] is False


def test_control_provenance_reproduces_published_rows() -> None:
    source = json.loads(
        (REPO / "data/observation/covid_testing_campaigns.json").read_text(),
    )
    entry_row = next(
        item for item in source["campaigns"] if item["campaign_id"] == CAMPAIGN_ID
    )
    block = _campaign().intervention_provenance("record_control")
    assert block["counterfactual"] is False
    assert block["historical_record"] is True
    for row, published in zip(
        block["campaign_day_rows"], entry_row["days"], strict=True,
    ):
        assert row[0] == published["date"]
        assert row[1] == published["day_offset"]
        assert row[2] == (published.get("wave") or "")
        assert row[3] == published.get("tests")
        assert row[7] == published["tiers"]
        assert row[8] == published.get("retest_tiers", [])


def _crew_agents(count: int) -> list[dict]:
    return [
        {"agent_id": index, "role": "crew", "pathogen_infections": {}}
        for index in range(count)
    ]


def test_nonbinding_diagnostic_removes_capacity_stop_not_distinctness() -> None:
    agents = _crew_agents(40)
    kwargs = {"eligibility": "expanded_all_published_tiers"}
    published = _campaign(**kwargs)
    nonbinding = _campaign(capacity="nonbinding_diagnostic", **kwargs)
    assert len(published.specimen_roster(
        agents, START_DAY, rng=np.random.default_rng(2),
    )) == 31
    roster = nonbinding.specimen_roster(
        agents, START_DAY, rng=np.random.default_rng(2),
    )
    assert len(roster) == 40
    assert len(set(roster)) == 40


def test_nonbinding_roster_counters_reconcile() -> None:
    agents = _crew_agents(5)
    campaign = _campaign(
        eligibility="expanded_all_published_tiers",
        capacity="nonbinding_diagnostic",
    )
    trace = {}
    roster = campaign.specimen_roster(
        agents, START_DAY, rng=np.random.default_rng(3), trace=trace,
    )
    counters = roster_day_counters(
        agents=agents,
        pathogen_id=campaign.pathogen_id,
        day=START_DAY,
        wave="",
        capacity=trace["capacity"],
        capacity_nonbinding=trace["capacity_nonbinding"],
        tier_members=trace["tier_members"],
        reopened_by_tier=trace["reopened_by_tier"],
        indication_reopened_by_tier=trace["indication_reopened_by_tier"],
        sweep_reopened_by_tier=trace["sweep_reopened_by_tier"],
        roster=roster,
        confirmed_ids=set(),
        already_sampled=set(),
    )
    assert counters["capacity_nonbinding"] is True
    assert counters["unspent_capacity"] is None
    assert counters["capacity_reconciled"] is True
    assert counters["candidate_reconciled"] is True


def test_contradictory_intervention_configuration_rejected() -> None:
    with pytest.raises(ValueError, match="eligibility_mode"):
        _campaign(eligibility="not-a-mode")
    with pytest.raises(ValueError, match="capacity_mode"):
        _campaign(capacity="finite_multiplier")


def test_frozen_design_four_arms_and_five_seeds() -> None:
    design = load_design(DESIGN)
    assert design.arm_ids == ARM_IDS
    assert design.seed_values == (20200208, 20200213, 20200302, 20200320, 20200321)
    assert design.thetas == (1000000000.0,)
    modes = {}
    for arm_id in ARM_IDS:
        observation = design.arm_overrides(arm_id)["observation_overrides"]
        modes[arm_id] = (
            observation["campaign_eligibility_mode"],
            observation["campaign_capacity_mode"],
        )
    assert modes == {
        "record_control": ("published", "published"),
        "elig_all_pubcap": ("expanded_all_published_tiers", "published"),
        "pubtier_cap_ceiling": ("published", "nonbinding_diagnostic"),
        "elig_all_cap_ceiling": ("expanded_all_published_tiers", "nonbinding_diagnostic"),
    }


def test_campaign_matrix_exactly_twelve_arrays_and_sixty_cells() -> None:
    spec = json.loads(
        (REPO / "campaigns/covid/dp_union_02_elig_expand_01/campaign.json").read_text(),
    )
    measure = {
        name: block for name, block in spec["blocks"].items()
        if name.startswith("measure_")
    }
    validation = {
        name: block for name, block in spec["blocks"].items()
        if name.startswith("validation_")
    }
    assert len(measure) == 12
    assert len(validation) == 3
    assert sum(len(block["seeds"]) for block in measure.values()) == 60
    assert {tuple(block["seeds"]) for block in measure.values()} == {
        (20200208, 20200213, 20200302, 20200320, 20200321),
    }
    assert spec["resources"] == {"vcpu": "1", "memory": "4096"}


def test_entry_measurement_and_validation_identities(tmp_path) -> None:
    spec = json.loads(
        (REPO / "campaigns/covid/dp_union_02_elig_expand_01/campaign.json").read_text(),
    )
    args = SimpleNamespace(block="measure_t1e9_r0_c6i_elig_all_pubcap", platform="x")
    command, artifact = entry.build_argv(
        args, spec["blocks"][args.block], 20200208, tmp_path,
    )
    assert artifact.name == "cell_t1e9_s20200208_r0_c6i_elig_all_pubcap.json"
    assert "--obs-attrib" in command
    assert "--reach-attrib" in command
    assert command[command.index("--arm") + 1] == "elig_all_pubcap"

    vargs = SimpleNamespace(block="validation_t1e9_s20200208_c6i", platform="x")
    command, report, extras = entry.build_argv(
        vargs, spec["blocks"][vargs.block], 20200208, tmp_path,
    )
    assert report.name == "validation_t1e9_s20200208_c6i_report.json"
    assert [path.name for path in extras] == [
        f"validation_t1e9_s20200208_c6i_{arm}.json" for arm in ARM_IDS
    ]
    assert "validate.py" in command[1]


def test_canonical_json_strictness_and_numeric_type_distinction() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        strict_json_loads('{"a":1,"a":2}')
    with pytest.raises(ValueError, match="non-finite"):
        strict_json_loads('{"a":NaN}')
    assert canonical_json_bytes({"x": 1}) != canonical_json_bytes({"x": 1.0})
    assert canonical_json_bytes({"b": 1, "a": 2}) == b'{"a":2,"b":1}'


def test_validation_harness_runs_four_independent_subprocesses(tmp_path, monkeypatch) -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import validate

    calls = []

    def fake_run(command, capture_output, text, check):
        calls.append(list(command))
        out = Path(command[command.index("--out") + 1])
        name = command[command.index("--artifact-name") + 1]
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_text("{}")
        return validate.subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(validate.subprocess, "run", fake_run)
    monkeypatch.setattr(
        validate, "_validate_control_oracle",
        lambda *_args, **_kwargs: {"passed": True, "failures": []},
    )
    rc = validate.main([
        "--design", DESIGN,
        "--theta", "1000000000",
        "--seed", "20200208",
        "--out", str(tmp_path),
        "--cpu-family", "c6i",
        "--artifact-name", "validation_t1e9_s20200208_c6i_report.json",
        "--num-epochs", "1",
    ])
    assert rc == 1  # Fail-closed: empty '{}' stub artifacts fail downstream gates
    assert len(calls) == 4
    assert [call[call.index("--arm") + 1] for call in calls] == list(ARM_IDS)
    assert len({id(call) for call in calls}) == 4
    report = json.loads((tmp_path / "validation_t1e9_s20200208_c6i_report.json").read_text())
    assert report["artifact_names"] == {
        arm: f"validation_t1e9_s20200208_c6i_{arm}.json" for arm in ARM_IDS
    }
    assert report["gates"]["worker_completion"]["passed"] is True


def test_validation_uploads_arm_artifacts_before_report_completion_marker(tmp_path, monkeypatch) -> None:
    import importlib.util

    module_path = REPO / "deploy/aws/campaign_entrypoint.py"
    spec = importlib.util.spec_from_file_location("test_campaign_entrypoint", module_path)
    entrypoint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entrypoint)

    uploads = []

    class NotFound(Exception):
        response = {"ResponseMetadata": {"HTTPStatusCode": 404}}

    class FakeS3:
        def head_object(self, Bucket, Key):
            raise NotFound()

        def upload_file(self, filename, bucket, key):
            uploads.append((Path(filename).name, bucket, key))

    def fake_run(command, check=False):
        out = Path(command[command.index("--out") + 1])
        report_name = command[command.index("--artifact-name") + 1]
        cpu = command[command.index("--cpu-family") + 1]
        seed = command[command.index("--seed") + 1]
        out.mkdir(parents=True, exist_ok=True)
        for arm in ARM_IDS:
            (out / f"validation_t1e9_s{seed}_{cpu}_{arm}.json").write_text("{}")
        (out / report_name).write_text("{}")
        import subprocess

        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(entrypoint, "_s3_client", lambda: FakeS3())
    monkeypatch.setattr(entrypoint.subprocess, "run", fake_run)
    rc = entrypoint.main([
        "--campaign", "covid/dp_union_02_elig_expand_01",
        "--block", "validation_t1e9_s20200208_c6i",
        "--seeds", "20200208",
        "--s3-prefix", "s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/",
        "--index", "0",
        "--out", str(tmp_path),
    ])
    assert rc == 0
    assert [name for name, _bucket, _key in uploads] == [
        *(f"validation_t1e9_s20200208_c6i_{arm}.json" for arm in ARM_IDS),
        "validation_t1e9_s20200208_c6i_report.json",
    ]
    assert all(key.startswith(
        "campaign/covid_dp_union_02_elig_expand_01/validation_t1e9_s20200208_c6i/",
    ) for _name, _bucket, key in uploads)


def test_reduction_classification_requires_complete_five_seed_measurement() -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import readout

    result = readout._classification({})
    assert result["classification"] == "inconclusive_or_incomplete"
    assert result["measurement_complete"] is False
    assert result["across_seed_scalar_summary"]["operational_eligibility_effect"]["complete_seed_count"] == 0


def test_reduction_exact_frozen_contrast_signatures() -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import readout

    assert readout.CONTRASTS == {
        "operational_eligibility_effect": ("elig_all_pubcap", "record_control"),
        "capacity_only_effect": ("pubtier_cap_ceiling", "record_control"),
        "eligibility_when_capacity_nonbinding": ("elig_all_cap_ceiling", "pubtier_cap_ceiling"),
        "joint_effect": ("elig_all_cap_ceiling", "record_control"),
        "capacity_attenuation_of_expanded_eligibility": ("elig_all_cap_ceiling", "elig_all_pubcap"),
    }
    assert len(readout._expected_identities()) == 60


def test_positive_unit_counts_separate_retest_and_first_specimen() -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import readout

    rows = [
        {
            "host_id": 1, "simulated_day": 20, "channel": "campaign",
            "assay_positive": True, "prior_negative_specimen": False,
        },
        {
            "host_id": 1, "simulated_day": 22, "channel": "campaign",
            "assay_positive": True, "prior_negative_specimen": True,
        },
        {
            "host_id": 2, "simulated_day": 22, "channel": "passive",
            "assay_positive": True, "prior_negative_specimen": True,
        },
    ]
    counts = readout._positive_unit_counts(rows, 31)
    assert counts["retest"] == {"positive_specimens": 2, "distinct_positive_hosts": 2}
    assert counts["first_specimen"] == {"positive_specimens": 1, "distinct_positive_hosts": 1}
    assert counts["first_positive_specimen"] == {"positive_specimens": 2, "distinct_positive_hosts": 2}


def test_cohort_roster_dispositions_report_host_day_and_distinct_host_counts(monkeypatch) -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import readout

    monkeypatch.setattr(readout, "_infected_hosts", lambda _payload: {
        7: {"acquisition_epoch": 100},
    })
    monkeypatch.setattr(readout, "_host_days", lambda _payload: [
        {
            "host_id": 7, "infection_acquisition_epoch": 100, "simulated_day": 20,
            "disposition": "unreached_capacity_exhausted",
        },
        {
            "host_id": 7, "infection_acquisition_epoch": 100, "simulated_day": 21,
            "disposition": "unreported_capacity_day",
        },
        {
            "host_id": 7, "infection_acquisition_epoch": 100, "simulated_day": 22,
            "disposition": "never_rostered",
        },
    ])
    summary = readout._cohort_roster_disposition_summary({}, [7])
    assert summary["host_day_counts"] == {
        "never_rostered": 1,
        "unreached_capacity_exhausted": 1,
        "unreported_capacity_day": 1,
    }
    assert summary["distinct_hosts_ever"] == {
        "never_rostered": 1,
        "unreached_capacity_exhausted": 1,
        "unreported_capacity_day": 1,
    }
    assert summary["distinct_hosts_first_reported"] == {"unreached_capacity_exhausted": 1}
    assert summary["distinct_hosts_last_reported"] == {"never_rostered": 1}


def test_intervention_witness_matches_published_source_rows() -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import validate

    control = _campaign().intervention_provenance("record_control")
    expanded = _campaign(
        eligibility="expanded_all_published_tiers",
    ).intervention_provenance("elig_all_pubcap")
    assert validate._validate_intervention_one(
        "record_control", {"intervention_provenance": control},
    ) == []
    assert validate._validate_intervention_one(
        "elig_all_pubcap", {"intervention_provenance": expanded},
    ) == []


def test_reduction_failure_classes_are_exact_and_deterministic() -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import readout

    assert readout.FAILURE_CLASSES == (
        "ok", "infrastructure_retry_then_ok", "oom", "timeout", "worker_error",
        "artifact_missing", "artifact_identity_failure", "wrong_or_unverified_stratum",
        "trajectory_divergence", "control_oracle_mismatch", "reconciliation_invalid",
        "other_infrastructure_failure",
    )
    assert readout._failure_class([]) == "ok"
    assert readout._failure_class(["physical_trajectory_mismatch:x"]) == "trajectory_divergence"
    assert readout._failure_class(["cpu_instance_type_mismatch"]) == "wrong_or_unverified_stratum"
    assert readout._failure_class(["artifact_not_compact_json"]) == "reconciliation_invalid"


def test_validation_audit_existing_does_not_run_workers(tmp_path, monkeypatch) -> None:
    from campaigns.covid.dp_union_02_elig_expand_01 import validate

    for arm in ARM_IDS:
        (tmp_path / f"validation_t1e9_s20200208_c6i_{arm}.json").write_text("{}")
    monkeypatch.setattr(
        validate.subprocess, "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("worker ran")),
    )
    rc = validate.main([
        "--design", DESIGN,
        "--theta", "1000000000",
        "--seed", "20200208",
        "--out", str(tmp_path),
        "--cpu-family", "c6i",
        "--artifact-name", "audit_report.json",
        "--audit-existing",
    ])
    assert rc == 1  # Fail-closed: empty '{}' stub artifacts fail downstream gates
    report = json.loads((tmp_path / "audit_report.json").read_text())
    assert report["audit_existing"] is True
    assert report["runs"] == []
