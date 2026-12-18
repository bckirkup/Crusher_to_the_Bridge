"""Security contract tests for the API authentication boundary."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("fastapi")
from starlette.testclient import TestClient

from api.app import create_app

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_malformed_unicode_bearer_token_is_rejected_without_server_error() -> None:
    client = TestClient(create_app(repo_root=REPO_ROOT, auth_token="s3cret"))
    response = client.get(
        "/v1/catalog", headers=[(b"authorization", "Bearer é".encode("utf-8"))],
    )
    assert response.status_code == 401


def test_correct_bearer_token_is_accepted() -> None:
    client = TestClient(create_app(repo_root=REPO_ROOT, auth_token="s3cret"))
    response = client.get("/v1/catalog", headers={"Authorization": "Bearer s3cret"})
    assert response.status_code == 200
