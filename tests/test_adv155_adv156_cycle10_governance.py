"""Unit and fault-injection tests for Cycle 10 blockers ADV-155 (Gate B-6) and ADV-156 (Gate B-7).

ADV-155 / B-6: Versioned, schema-backed Irreducible Model-Limits Register
  (docs/irreducible_model_limits_register.md) wired fail-closed into Tier 1.5
  and Tier 2 preflight fault-injection checks.

ADV-156 / B-7: Hardened S3 fast-skip 4-field provenance verification
  (image_digest, engine_git_sha, runtime_tree_sha256, design_sha256) in
  deploy/aws/campaign_entrypoint.py.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from deploy.aws import campaign_entrypoint as ep  # noqa: E402
from simulation_utils.launch_gate import (  # noqa: E402
    IRREDUCIBLE_LIMITS_REGISTER_REL,
    IRREDUCIBLE_LIMITS_SCHEMA_REL,
    MANDATORY_WAIVER_FIELDS,
    LaunchGateError,
    load_irreducible_model_limits_register,
    run_launch_gate,
    run_tier15_anticheat_gate,
    validate_irreducible_model_limits_register,
    validate_irreducible_model_limits_register_payload,
    verify_tier2_fault_injections,
)
from simulation_utils.launch_gate import gate as gate_mod  # noqa: E402
from simulation_utils.launch_gate.irreducible_limits_register import (  # noqa: E402
    REGISTER_BLOCK_END,
    REGISTER_BLOCK_START,
)

VALID_IMAGE_DIGEST = "sha256:" + "a" * 64
ALT_IMAGE_DIGEST = "sha256:" + "1" * 64
VALID_GIT_SHA = "b" * 40
ALT_GIT_SHA = "2" * 40
VALID_TREE_SHA = "c" * 64
ALT_TREE_SHA = "3" * 64
VALID_RECEIPT_SHA = "d" * 64
ALT_DESIGN_SHA = "4" * 64


def _valid_waiver_entry() -> dict[str, Any]:
    return {
        "waiver_id": "IML-NORO-ZONE-RES-01",
        "pathogen_id": "norwalk_gi",
        "status": "active",
        "quantified_residual_and_anchor_scope": {
            "operational_metric": "Posted passenger-to-crew reported AR ratio across 7-day fleet cohort",
            "empirical_anchor_interval": {
                "anchor_id": "vsp_fleet_empirical_ratio_band",
                "lower": 2.5,
                "upper": 4.5,
                "units_or_scale": "dimensionless ratio",
                "citation": "CDC VSP Public Cruise Outbreak Archive 2010-2019",
            },
            "observed_across_rungs": {
                "median": 4.85,
                "iqr": [4.40, 5.20],
                "tail_summary": "p05=3.90, p95=5.80 across 40 seeds",
                "rungs_evaluated": ["rung_low", "rung_mid", "rung_high"],
            },
            "pax_crew_stratification": {
                "passengers": "median reported AR 0.082 (IQR 0.071-0.094)",
                "crew": "median reported AR 0.017 (IQR 0.014-0.020)",
            },
        },
        "non_tautological_mechanistic_attribution": {
            "mechanism_statement": (
                "Lumped public-venue contact kernels omit sub-room table clustering and "
                "cabin-steward shift handoff micro-contacts across deck zones."
            ),
            "structural_cause_category": "spatial_resolution",
            "falsified_alternative_hypotheses": [
                "Shedding duration misspecification ruled out by paired duration ablation receipt",
                "Surface-swab ascertainment bias ruled out by zero-censoring sensitivity arm",
            ],
            "tautology_audit_confirmed": True,
        },
        "falsification_and_non_escalation_bound": {
            "metric_name": "median_pax_crew_ratio_abs_gap",
            "ceiling_value": 0.60,
            "comparison_operator": "<=",
            "gated_hold_retrigger_action": (
                "Automatic Gated-Hold re-triggered if median residual gap exceeds 0.60; "
                "blocks config promotion until Owner re-adjudication."
            ),
            "monitoring_cadence": "Every confirmatory norovirus campaign",
        },
        "external_and_public_health_disclosure_clause": {
            "disclosure_text": (
                "Passenger-to-crew attack-rate ratios carry a documented spatial-resolution "
                "residual limit and remain research-only outputs."
            ),
            "prohibited_claims": [
                "Operational VSP prediction accuracy claim prohibited while limit is active",
            ],
            "required_surfaces": [
                "docs/norovirus/norovirus_open_ledger.md",
                "manuscript limitations section",
            ],
        },
        "owner_adjudication_and_provenance_pin": {
            "owner_name": "Dr. Principal Investigator",
            "adjudication_date_utc": "2027-01-01",
            "commit_sha": VALID_GIT_SHA,
            "campaign_receipt_sha256": VALID_RECEIPT_SHA,
            "linked_adv_ids": ["ADV-155"],
        },
    }


def _valid_register_payload(waivers: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "register_id": "irreducible_model_limits_register",
        "governance_basis": "Strategy Playbook v3 / ADV-155 (Gate B-6)",
        "active_waivers": [] if waivers is None else waivers,
    }


def _render_register_markdown(
    payload: dict[str, Any],
    *,
    summary_rows: list[str] | None = None,
) -> str:
    rows = summary_rows or [
        "| *(None — zero active waivers populated; ready for Wave 2 evidence.)* | — | — | — | — | — | — | — |",
    ]
    return "\n".join([
        "# Irreducible Model-Limits Register",
        "",
        "## 3. Active Waivers Summary",
        "",
        "| Waiver ID | Pathogen | Status | Anchor ID | Residual Metric | Gated-Hold Ceiling | Owner Sign-Off Date | Linked `ADV-*` |",
        "|---|---|---|---|---|---|---|---|",
        *rows,
        "",
        "## 4. Canonical Machine-Readable Register",
        "",
        REGISTER_BLOCK_START,
        "```json",
        json.dumps(payload, indent=2),
        "```",
        REGISTER_BLOCK_END,
        "",
    ])


def _stage_synthetic_repo(tmp_path: Path, register_markdown: str) -> Path:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "irreducible_model_limits_register.md").write_text(register_markdown, encoding="utf-8")
    shutil.copy2(
        REPO_ROOT / "docs" / "parameter_provenance_register.md",
        docs_dir / "parameter_provenance_register.md",
    )
    schemas_dir = tmp_path / "schemas"
    schemas_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        REPO_ROOT / IRREDUCIBLE_LIMITS_SCHEMA_REL,
        schemas_dir / "irreducible_model_limits_register.schema.json",
    )
    return tmp_path


# ── ADV-155 / Gate B-6 Tests ─────────────────────────────────────────────


def test_adv155_committed_register_exists_with_zero_active_waivers() -> None:
    """Committed docs/irreducible_model_limits_register.md passes schema check with 0 active waivers."""
    assert (REPO_ROOT / IRREDUCIBLE_LIMITS_REGISTER_REL).is_file()
    assert (REPO_ROOT / IRREDUCIBLE_LIMITS_SCHEMA_REL).is_file()

    payload = load_irreducible_model_limits_register(REPO_ROOT)
    assert payload["schema_version"] == "1.0.0"
    assert payload["register_id"] == "irreducible_model_limits_register"
    assert payload["active_waivers"] == []

    check = validate_irreducible_model_limits_register(REPO_ROOT)
    assert check.passed is True, check.detail
    assert check.metrics["entry_count"] == 0
    assert check.metrics["active_waiver_count"] == 0


def test_adv155_valid_five_of_five_entry_passes_tier15(tmp_path: Path) -> None:
    """A complete 5/5 register entry passes both standalone validation and Tier 1.5 gate."""
    entry = _valid_waiver_entry()
    payload = _valid_register_payload([entry])
    md = _render_register_markdown(
        payload,
        summary_rows=[
            f"| `{entry['waiver_id']}` | `norwalk_gi` | `active` | `vsp_fleet_empirical_ratio_band` | ratio | <= 0.60 | 2027-01-01 | `ADV-155` |",
        ],
    )
    repo = _stage_synthetic_repo(tmp_path, md)

    check = validate_irreducible_model_limits_register(repo)
    assert check.passed is True, check.detail
    assert check.metrics["entry_count"] == 1
    assert check.metrics["active_waiver_count"] == 1

    spec = {"name": "clean_probe", "blocks": {"b": {"seeds": [1]}}}
    t15 = run_tier15_anticheat_gate(spec, "b", repo_root=repo)
    assert t15.passed is True
    names = {c.name for c in t15.checks}
    assert "tier15_irreducible_model_limits_register" in names


@pytest.mark.parametrize("missing_field", MANDATORY_WAIVER_FIELDS)
def test_adv155_incomplete_entry_missing_mandatory_field_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing_field: str,
) -> None:
    """Omitting ANY of the 5 mandatory fields fails Tier 1.5 and run_launch_gate before Tier 2."""
    entry = _valid_waiver_entry()
    entry.pop(missing_field)
    md = _render_register_markdown(_valid_register_payload([entry]))
    repo = _stage_synthetic_repo(tmp_path, md)

    check = validate_irreducible_model_limits_register(repo)
    assert check.passed is False
    assert missing_field in check.detail

    def _must_not_run(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Tier 2 must not execute when Tier 1.5 register check fails")

    monkeypatch.setattr(gate_mod, "run_tier2_preflight_gate", _must_not_run)
    spec = {
        "name": "diag_register_missing",
        "campaign_class": "exploratory_diagnostic",
        "image_digest": VALID_IMAGE_DIGEST,
        "engine_git_sha": VALID_GIT_SHA,
        "blocks": {"b": {"worker": "w.py", "seeds": [1]}},
    }
    with pytest.raises(LaunchGateError) as exc_info:
        run_launch_gate("diag/reg", spec, "b", campaign_dir=repo, repo_root=repo)
    assert exc_info.value.tier == pytest.approx(1.5)
    assert exc_info.value.check == "tier15_irreducible_model_limits_register"


def test_adv155_rejects_tautology_unanchored_rescaling_and_semantic_defects(tmp_path: Path) -> None:
    """Reject algebraic tautologies (strict == 1.0000), unanchored rescaling, holdout anchors, and bad pins."""
    base = _valid_register_payload([_valid_waiver_entry()])
    assert validate_irreducible_model_limits_register_payload(base, repo_root=REPO_ROOT) == []

    # 1. Algebraic tautology (strict == 1.0000)
    taut = copy.deepcopy(base)
    taut["active_waivers"][0]["non_tautological_mechanistic_attribution"]["mechanism_statement"] = (
        "Observed residual follows directly from strict == 1.0000 across every rung."
    )
    taut_errs = validate_irreducible_model_limits_register_payload(taut, repo_root=REPO_ROOT)
    assert any("tautology" in err for err in taut_errs)

    # 2. Unanchored parameter rescaling
    rescale = copy.deepcopy(base)
    rescale["active_waivers"][0]["non_tautological_mechanistic_attribution"]["mechanism_statement"] = (
        "Residual absorbed via unanchored parameter rescaling of transmission efficiency."
    )
    rescale_errs = validate_irreducible_model_limits_register_payload(rescale, repo_root=REPO_ROOT)
    assert any("tautology" in err or "rescaling" in err for err in rescale_errs)

    # 3. Missing automatic Gated-Hold re-trigger
    no_hold = copy.deepcopy(base)
    no_hold["active_waivers"][0]["falsification_and_non_escalation_bound"]["gated_hold_retrigger_action"] = (
        "Log an informational warning in Slack and proceed with promotion."
    )
    no_hold_errs = validate_irreducible_model_limits_register_payload(no_hold, repo_root=REPO_ROOT)
    assert any("Gated-Hold" in err for err in no_hold_errs)

    # 4. Placeholder owner sign-off & all-zero provenance pins
    bad_owner = copy.deepcopy(base)
    pin = bad_owner["active_waivers"][0]["owner_adjudication_and_provenance_pin"]
    pin["owner_name"] = "TBD"
    pin["commit_sha"] = "0" * 40
    pin["campaign_receipt_sha256"] = "0" * 64
    owner_errs = validate_irreducible_model_limits_register_payload(bad_owner, repo_root=REPO_ROOT)
    assert any("owner_name" in err for err in owner_errs)
    assert any("commit_sha" in err for err in owner_errs)
    assert any("campaign_receipt_sha256" in err for err in owner_errs)

    # 5. Unbacked prose/summary-table waiver outside JSON block
    sneaky_md = _render_register_markdown(
        _valid_register_payload([]),
        summary_rows=[
            "| `IML-SNEAKY-PROSE-01` | `norwalk_gi` | `active` | `anchor` | metric | <= 0.1 | 2027-01-01 | `ADV-155` |",
        ],
    )
    repo = _stage_synthetic_repo(tmp_path, sneaky_md)
    sneaky_check = validate_irreducible_model_limits_register(repo)
    assert sneaky_check.passed is False
    assert "IML-SNEAKY-PROSE-01" in sneaky_check.detail


def test_adv155_tier2_fault_injection_probe10_passes() -> None:
    """Tier 2 preflight fault-injection suite executes Probe 10 (ADV-155) cleanly."""
    fi = verify_tier2_fault_injections(repo_root=REPO_ROOT)
    assert fi.passed is True, fi.detail
    assert fi.metrics["probes"] >= 10
    assert fi.metrics["failures"] == 0


# ── ADV-156 / Gate B-7 Tests ─────────────────────────────────────────────


def _expected_design_sha_for_elig_expand() -> str:
    design_path = REPO_ROOT / "picard_framework" / "runs" / "covid_dp_union_02_elig_expand_01_design.json"
    return hashlib.sha256(design_path.read_bytes()).hexdigest()


def _bind_runtime_provenance_env(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    design_sha = _expected_design_sha_for_elig_expand()
    monkeypatch.setenv(
        "CAMPAIGN_IMAGE",
        f"994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@{VALID_IMAGE_DIGEST}",
    )
    monkeypatch.setenv("ENGINE_GIT_SHA", VALID_GIT_SHA)
    monkeypatch.setenv("ENGINE_TREE_SHA256", VALID_TREE_SHA)
    monkeypatch.delenv("RUNTIME_TREE_SHA256", raising=False)
    monkeypatch.delenv("CAMPAIGN_DESIGN_SHA256", raising=False)
    return {
        "image_digest": VALID_IMAGE_DIGEST,
        "engine_git_sha": VALID_GIT_SHA,
        "runtime_tree_sha256": VALID_TREE_SHA,
        "design_sha256": design_sha,
    }


def _entrypoint_cli_args(out_dir: Path) -> list[str]:
    return [
        "--campaign",
        "covid/dp_union_02_elig_expand_01",
        "--block",
        "validation_t1e9_s20200208_c6i",
        "--seeds",
        "20200208",
        "--s3-prefix",
        "s3://bucket/campaign/covid_dp_union_02_elig_expand_01/",
        "--index",
        "0",
        "--out",
        str(out_dir),
    ]


def test_adv156_s3_fast_skip_exact_match_passes_without_running_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exact 4/4 provenance match on S3 completion marker honors fast-skip and returns 0."""
    expected = _bind_runtime_provenance_env(monkeypatch)
    worker_calls: list[list[str]] = []

    class ExactMatchS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"ContentLength": 128, "Metadata": dict(expected)}

    def _forbid_worker(command: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
        del check
        worker_calls.append(command)
        raise AssertionError("worker must not execute when exact-match fast-skip is verified")

    monkeypatch.setattr(ep, "_s3_client", lambda: ExactMatchS3())
    monkeypatch.setattr(ep.subprocess, "run", _forbid_worker)

    rc = ep.main(_entrypoint_cli_args(tmp_path))
    assert rc == 0
    assert worker_calls == []


@pytest.mark.parametrize(
    ("fault_field", "bad_value"),
    [
        ("image_digest", ALT_IMAGE_DIGEST),
        ("engine_git_sha", ALT_GIT_SHA),
        ("runtime_tree_sha256", ALT_TREE_SHA),
        ("design_sha256", ALT_DESIGN_SHA),
    ],
)
def test_adv156_s3_fast_skip_provenance_mismatch_fails_closed_all_four_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault_field: str,
    bad_value: str,
) -> None:
    """All 4 provenance-mismatch fault-injection modes fail closed (non-zero SystemExit, zero silent skips)."""
    expected = _bind_runtime_provenance_env(monkeypatch)
    tampered_meta = dict(expected)
    tampered_meta[fault_field] = bad_value
    worker_calls: list[list[str]] = []

    class MismatchedS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"ContentLength": 128, "Metadata": tampered_meta}

    def _record_worker(command: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
        del check
        worker_calls.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(ep, "_s3_client", lambda: MismatchedS3())
    monkeypatch.setattr(ep.subprocess, "run", _record_worker)

    with pytest.raises(SystemExit) as exc_info:
        ep.main(_entrypoint_cli_args(tmp_path))
    msg = str(exc_info.value)
    assert "ADV-156" in msg
    assert fault_field in msg
    assert "mismatch" in msg
    assert worker_calls == []


@pytest.mark.parametrize("missing_field", ep.FAST_SKIP_PROVENANCE_KEYS)
def test_adv156_s3_fast_skip_missing_remote_metadata_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing_field: str,
) -> None:
    """Missing any of the 4 provenance fields in S3 metadata fails closed without silent skip."""
    expected = _bind_runtime_provenance_env(monkeypatch)
    incomplete_meta = dict(expected)
    incomplete_meta.pop(missing_field)

    class IncompleteMetaS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"ContentLength": 128, "Metadata": incomplete_meta}

    monkeypatch.setattr(ep, "_s3_client", lambda: IncompleteMetaS3())

    with pytest.raises(SystemExit) as exc_info:
        ep.main(_entrypoint_cli_args(tmp_path))
    msg = str(exc_info.value)
    assert "ADV-156" in msg
    assert missing_field in msg


def test_adv156_s3_fast_skip_missing_runtime_env_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If runtime container provenance env is missing, existing S3 marker cannot silently fast-skip."""
    expected = _bind_runtime_provenance_env(monkeypatch)
    monkeypatch.delenv("CAMPAIGN_IMAGE", raising=False)
    monkeypatch.delenv("CAMPAIGN_IMAGE_DIGEST", raising=False)

    class RemoteS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"ContentLength": 128, "Metadata": dict(expected)}

    monkeypatch.setattr(ep, "_s3_client", lambda: RemoteS3())

    with pytest.raises(SystemExit) as exc_info:
        ep.main(_entrypoint_cli_args(tmp_path))
    msg = str(exc_info.value)
    assert "missing expected runtime provenance" in msg
    assert "image_digest" in msg


def test_adv156_s3_fast_skip_json_body_verification_and_conflict_rejection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When S3 Metadata is absent on a .json marker, verify JSON body provenance and reject conflicts."""
    expected = _bind_runtime_provenance_env(monkeypatch)
    good_body = json.dumps({
        "execution_provenance": {
            "campaign_image_digest": expected["image_digest"],
            "engine_git_sha": expected["engine_git_sha"],
            "runtime_tree_sha256": expected["runtime_tree_sha256"],
            "design_sha256": expected["design_sha256"],
        },
    }).encode("utf-8")

    class JsonBodyMatchS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"ContentLength": len(good_body), "Metadata": {}}

        def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"Body": io.BytesIO(good_body)}

    monkeypatch.setattr(ep, "_s3_client", lambda: JsonBodyMatchS3())
    assert ep.main(_entrypoint_cli_args(tmp_path)) == 0

    # Conflicting S3 Metadata vs JSON body must fail closed even if body matches
    class ConflictingS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {
                "ContentLength": len(good_body),
                "Metadata": {"engine_git_sha": ALT_GIT_SHA},
            }

        def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"Body": io.BytesIO(good_body)}

    monkeypatch.setattr(ep, "_s3_client", lambda: ConflictingS3())
    with pytest.raises(SystemExit) as exc_info:
        ep.main(_entrypoint_cli_args(tmp_path))
    assert "conflict" in str(exc_info.value)


def test_adv156_fresh_upload_stamps_all_four_provenance_metadata_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fresh upload stamps all 4 provenance keys into S3 ExtraArgs Metadata and JSON execution_provenance."""
    expected = _bind_runtime_provenance_env(monkeypatch)
    uploaded: list[tuple[str, dict[str, str]]] = []

    class NotFound(Exception):
        response = {"ResponseMetadata": {"HTTPStatusCode": 404}}

    class RecordingS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            raise NotFound()

        def upload_file(
            self,
            filename: str,
            bucket: str,
            key: str,
            ExtraArgs: dict[str, Any] | None = None,  # noqa: N803 - boto3 signature
        ) -> None:
            del bucket, key
            meta = dict((ExtraArgs or {}).get("Metadata") or {})
            uploaded.append((Path(filename).name, meta))

    def _fake_worker(command: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
        del check
        out = Path(command[command.index("--out") + 1])
        report_name = command[command.index("--artifact-name") + 1]
        out.mkdir(parents=True, exist_ok=True)
        for arm in (
            "record_control",
            "elig_all_pubcap",
            "pubtier_cap_ceiling",
            "elig_all_cap_ceiling",
        ):
            (out / f"validation_t1e9_s20200208_c6i_{arm}.json").write_text("{}", encoding="utf-8")
        (out / report_name).write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(ep, "_s3_client", lambda: RecordingS3())
    monkeypatch.setattr(ep.subprocess, "run", _fake_worker)

    rc = ep.main(_entrypoint_cli_args(tmp_path))
    assert rc == 0
    assert len(uploaded) == 5
    for _name, meta in uploaded:
        assert meta == expected

    report_path = (
        tmp_path
        / "validation_t1e9_s20200208_c6i"
        / "validation_t1e9_s20200208_c6i_report.json"
    )
    report_payload = json.loads(report_path.read_text(encoding="utf-8"))
    prov = report_payload["execution_provenance"]
    assert prov["campaign_image_digest"] == expected["image_digest"]
    assert prov["engine_git_sha"] == expected["engine_git_sha"]
    assert prov["runtime_tree_sha256"] == expected["runtime_tree_sha256"]
    assert prov["design_sha256"] == expected["design_sha256"]


def test_adv155_edge_cases_missing_file_bounds_holdouts_and_duplicates(tmp_path: Path) -> None:
    """Cover missing register, malformed markers, inverted intervals, holdout anchors, bad date, duplicates."""
    missing_check = validate_irreducible_model_limits_register(tmp_path)
    assert missing_check.passed is False
    assert "missing required governance register" in missing_check.detail

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    reg_file = docs_dir / "irreducible_model_limits_register.md"
    reg_file.write_text("# No markers here\n", encoding="utf-8")
    no_markers = validate_irreducible_model_limits_register(tmp_path)
    assert no_markers.passed is False
    assert "START" in no_markers.detail

    reg_file.write_text(f"{REGISTER_BLOCK_START}\n```json\n{{bad json}}\n```\n{REGISTER_BLOCK_END}\n", encoding="utf-8")
    bad_json = validate_irreducible_model_limits_register(tmp_path)
    assert bad_json.passed is False
    assert "invalid JSON" in bad_json.detail

    entry1 = _valid_waiver_entry()
    entry1["quantified_residual_and_anchor_scope"]["empirical_anchor_interval"]["lower"] = 5.0
    entry1["quantified_residual_and_anchor_scope"]["empirical_anchor_interval"]["upper"] = 2.0
    entry1["quantified_residual_and_anchor_scope"]["empirical_anchor_interval"]["anchor_id"] = "covid.H5"
    entry1["quantified_residual_and_anchor_scope"]["observed_across_rungs"]["iqr"] = [5.5, 4.0]
    entry1["owner_adjudication_and_provenance_pin"]["adjudication_date_utc"] = "2027-02-30"
    entry2 = copy.deepcopy(_valid_waiver_entry())
    payload = _valid_register_payload([entry1, entry2])
    errs = validate_irreducible_model_limits_register_payload(payload, repo_root=REPO_ROOT)
    assert any("lower" in e for e in errs)
    assert any("sealed/held-out" in e for e in errs)
    assert any("iqr" in e for e in errs)
    assert any("calendar date" in e for e in errs)
    assert any("duplicate waiver_id" in e for e in errs)


def test_adv156_edge_cases_normalizers_json_errors_and_design_resolution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover normalizers, aliased-field conflicts, corrupt JSON body, missing expected_provenance, and design resolution."""
    assert ep._normalize_image_digest(None) is None
    assert ep._normalize_image_digest("bad") is None
    assert ep._normalize_git_sha("unknown") is None
    assert ep._normalize_git_sha("0" * 40) is None
    assert ep._normalize_hex64("0" * 64) is None

    _, conflict_errs = ep._resolve_aliased_field(
        {"image_digest": VALID_IMAGE_DIGEST, "campaign_image_digest": ALT_IMAGE_DIGEST},
        "image_digest",
        ("campaign_image_digest",),
        "S3 metadata",
    )
    assert conflict_errs

    class ExistsS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"Metadata": {}}

        def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            del Bucket, Key
            return {"Body": b"not-valid-json"}

    with pytest.raises(SystemExit, match="expected_provenance is required"):
        ep._already_uploaded(ExistsS3(), "bucket", "k.json", None)

    expected = _bind_runtime_provenance_env(monkeypatch)
    errs = ep.verify_fast_skip_provenance(ExistsS3(), "bucket", "k.json", {"Metadata": {}}, expected)
    assert any("failed to read JSON" in e for e in errs)

    # Design resolution priority: env override, spec pin, local design.json fallback
    monkeypatch.setenv("CAMPAIGN_DESIGN_SHA256", ALT_DESIGN_SHA)
    assert ep._resolve_design_sha256(tmp_path, {}, {}) == ALT_DESIGN_SHA
    monkeypatch.delenv("CAMPAIGN_DESIGN_SHA256", raising=False)
    assert ep._resolve_design_sha256(tmp_path, {"design_sha256": ALT_DESIGN_SHA}, {}) == ALT_DESIGN_SHA
    local_design = tmp_path / "design.json"
    local_design.write_text('{"id": "demo"}\n', encoding="utf-8")
    assert ep._resolve_design_sha256(tmp_path, {}, {}) == hashlib.sha256(local_design.read_bytes()).hexdigest()

