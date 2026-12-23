"""Supply-chain security floors for locked dependencies and CI bootstrap."""

from __future__ import annotations

import tomllib
from pathlib import Path

from packaging.version import Version

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
ACTIONS = REPO_ROOT / ".github" / "actions"
PINNED_SETUP_UV = "astral-sh/setup-uv@d4b2f3b6ecc6e67c4457f6d3e41ec42d3d0fcb86"
PINNED_UV_VERSION = "0.14.0"
PINNED_UV_INSTALLER_SHA256 = (
    "1cf969be5fcc047c827961e3d01261692caa370a456a3c422cdb1e8baed247f3"
)

SECURITY_FLOORS = {
    "anyio": Version("4.14.2"),
    "certifi": Version("2026.10.18"),
    "pillow": Version("13.0.0"),
    "urllib3": Version("2.8.0"),
}


def _github_yaml_files() -> list[Path]:
    return sorted(WORKFLOWS.glob("*.yml")) + sorted(ACTIONS.glob("*/action.yml"))


def _locked_versions() -> dict[str, Version]:
    with (REPO_ROOT / "uv.lock").open("rb") as handle:
        lock = tomllib.load(handle)
    return {
        package["name"]: Version(package["version"])
        for package in lock["package"]
    }


def test_locked_dependencies_meet_dependabot_security_floors() -> None:
    versions = _locked_versions()
    for package, floor in SECURITY_FLOORS.items():
        assert versions[package] >= floor


def test_vulnerable_gitpython_transitive_dependency_stays_removed() -> None:
    assert "gitpython" not in _locked_versions()


def test_pyproject_enforces_direct_security_floors() -> None:
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "Pillow>=13.0" in text
    assert "streamlit>=1.68" in text


def test_workflows_never_pipe_uv_installer_directly_into_a_shell() -> None:
    offenders = [
        path.name
        for path in _github_yaml_files()
        if "install.sh |" in path.read_text(encoding="utf-8")
    ]
    assert not offenders


def test_uv_fallback_installer_is_sha256_verified_before_execution() -> None:
    installer_url = f"https://astral.sh/uv/{PINNED_UV_VERSION}/install.sh"
    found = False
    for path in _github_yaml_files():
        text = path.read_text(encoding="utf-8")
        if installer_url in text:
            found = True
            assert PINNED_UV_INSTALLER_SHA256 in text, path.name
            assert "sha256sum -c -" in text, path.name
    assert found


def test_campaign_workflows_use_pinned_uv_action() -> None:
    for name in ("campaign_inventory.yml", "campaign_pilot.yml"):
        text = (WORKFLOWS / name).read_text(encoding="utf-8")
        assert PINNED_SETUP_UV in text
        assert f'version: "{PINNED_UV_VERSION}"' in text


def test_ci_runs_zizmor_on_every_workflow() -> None:
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    assert "for workflow in .github/workflows/*.yml" in text
    assert "for action in .github/actions/*/action.yml" in text
