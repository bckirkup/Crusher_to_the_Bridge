"""Guard tests for the ADV-020 reproducibility runner."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError

from tools.reproducibility.adv020_cmdstan_verification import upload_artifacts, verification_checks

REPO = Path(__file__).resolve().parent.parent
RECEIPT = REPO / "docs/norovirus/adv020_cmdstan_verification_receipt.json"


class FakeS3Client:
    def __init__(self, existing: set[str]) -> None:
        self.existing = existing
        self.puts = []

    def head_object(self, *, Bucket: str, Key: str, ExpectedBucketOwner: str):
        if Key in self.existing:
            return {"ContentLength": 1}
        raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def put_object(self, **kwargs):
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
    client = _patch_s3(monkeypatch, {"prefix/receipt.json"})
    artifact = tmp_path / "receipt.json"
    artifact.write_text("{}\n")

    with pytest.raises(FileExistsError, match="refusing to overwrite evidence object"):
        upload_artifacts(tmp_path, "s3://evidence-bucket/prefix", [artifact])
    assert client.puts == []


def test_sbc_replicate_gate_has_fixed_protocol_floor() -> None:
    receipt = copy.deepcopy(json.loads(RECEIPT.read_text()))
    assert receipt["results"]["sbc"]["n_replicates"] == 100
    assert verification_checks(receipt)["sbc_replicate_count_met"] is True

    receipt["results"]["sbc"]["n_replicates"] = 50
    assert verification_checks(receipt)["sbc_replicate_count_met"] is False
