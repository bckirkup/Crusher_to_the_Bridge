"""Guard tests for the ADV-020 reproducibility runner."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError

from tools.reproducibility.adv020_cmdstan_verification import (
    cli_workspace_path,
    parse_args,
    upload_artifacts,
    verification_checks,
)

REPO = Path(__file__).resolve().parent.parent
RECEIPT = REPO / "docs/norovirus/adv020_cmdstan_verification_receipt.json"


class FakeS3Client:
    def __init__(self, existing: set[str]) -> None:
        self.existing = existing
        self.puts = []

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"

        class Paginator:
            def __init__(self, existing: set[str]) -> None:
                self.existing = existing

            def paginate(self, **kwargs):
                return [{"Contents": [{"Key": key} for key in sorted(self.existing)]}]

        return Paginator(self.existing)

    def put_object(self, **kwargs):
        if kwargs["Key"] in self.existing:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.puts.append(kwargs)
        return {}


def _patch_s3(monkeypatch, existing: set[str]) -> FakeS3Client:
    client = FakeS3Client(existing)
    monkeypatch.setattr(boto3, "client", lambda service: client)
    return client


def test_upload_artifacts_uses_no_overwrite_precondition(monkeypatch, tmp_path: Path) -> None:
    client = _patch_s3(monkeypatch, set())
    artifact = tmp_path / "receipt.json"
    artifact.write_text("{}\n")

    uploaded = upload_artifacts(tmp_path, "s3://evidence-bucket/prefix", [artifact])

    assert uploaded[0]["s3_uri"] == "s3://evidence-bucket/prefix/receipt.json"
    assert client.puts[0]["IfNoneMatch"] == "*"
    assert client.puts[0]["Key"] == "prefix/receipt.json"


def test_upload_artifacts_refuses_to_replace_existing_evidence(monkeypatch, tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "receipt.json"
    first.write_text("{}\n")
    second.write_text("{}\n")
    client = _patch_s3(monkeypatch, {"prefix/receipt.json"})

    with pytest.raises(FileExistsError, match="refusing to overwrite evidence object"):
        upload_artifacts(tmp_path, "s3://evidence-bucket/prefix", [first, second])
    assert client.puts == []


def test_cli_workspace_path_rejects_invocation_directory_escape(monkeypatch, tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)

    assert cli_workspace_path("artifacts") == workspace / "artifacts"
    with pytest.raises(ValueError, match="outside the invocation directory"):
        cli_workspace_path(tmp_path / "outside")


def test_cli_workspace_path_handles_filesystem_root(monkeypatch) -> None:
    monkeypatch.chdir("/")

    assert cli_workspace_path(".adv020-cmdstan-verification") == Path("/.adv020-cmdstan-verification")


def test_output_directory_defaults_to_invocation_workspace() -> None:
    assert parse_args([]).out_dir == ".adv020-cmdstan-verification"


def test_sbc_replicate_gate_has_fixed_protocol_floor() -> None:
    receipt = copy.deepcopy(json.loads(RECEIPT.read_text()))
    assert receipt["results"]["sbc"]["n_replicates"] == 100
    # Historical 100-rep receipt fails the Cycle-4 >= 200 replicate protocol floor
    checks_hist = verification_checks(receipt)
    assert checks_hist["sbc_replicate_count_met"] is False
    assert checks_hist["sbc_max_rhat_at_most_1_01"] is False
    assert checks_hist["sbc_min_ess_bulk_at_least_400"] is False
    assert checks_hist["prior_shift_non_vacuous_alpha_move"] is False
    assert checks_hist["raw_run_summary_input"] is False

    receipt["results"]["sbc"]["n_replicates"] = 200
    assert verification_checks(receipt)["sbc_replicate_count_met"] is True
    receipt["results"]["sbc"]["n_replicates"] = 199
    assert verification_checks(receipt)["sbc_replicate_count_met"] is False
