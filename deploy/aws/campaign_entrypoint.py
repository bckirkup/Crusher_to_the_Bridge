#!/usr/bin/env python3
"""Generic AWS Batch worker for campaigns declared under ``campaigns/``.

One entrypoint for every campaign: the jobdef command names the campaign
directory (``--campaign noro/hand_occupancy``), the block, the seed list and
the S3 prefix; the campaign's ``campaign.json`` supplies workers, manifest,
epochs and artifact names. Per-campaign ``entry.py`` hooks override argv
construction when a worker takes non-standard arguments.

Child ``i`` runs ``seeds[i]`` and uploads exactly its own artifact under
``<s3_prefix>/<block>/``. A Spot reclaim retries the child and a cell is
deterministic, so an existing S3 artifact means the cell is done rather
than that it must be redone. ``--index`` overrides
``AWS_BATCH_JOB_ARRAY_INDEX`` for single-job canaries (the env var is
reserved on Batch).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import inspect
import json
import os
import re
import subprocess  # noqa: S404 - fixed argv, no shell
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(
    0, str(_REPO_ROOT / "picard_framework" / "runs" / "mega_cruise_campaign"),
)

_BUCKET_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789.-")
_KEY_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._/-",
)

FAST_SKIP_PROVENANCE_KEYS: tuple[str, ...] = (
    "image_digest",
    "engine_git_sha",
    "runtime_tree_sha256",
    "design_sha256",
)
_IMAGE_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_ALL_ZERO_SHA40 = "0" * 40
_ALL_ZERO_SHA64 = "0" * 64


def _s3_uri(raw: str) -> tuple[str, str]:
    parsed = urlparse(raw)
    bucket = parsed.netloc
    key = parsed.path.lstrip("/")
    bad_bucket = any(char not in _BUCKET_CHARS for char in bucket)
    if parsed.scheme != "s3" or not bucket or bad_bucket:
        raise SystemExit(f"Invalid S3 URI: {raw!r}")
    if any(char not in _KEY_CHARS for char in key):
        raise SystemExit(f"Invalid S3 key: {key!r}")
    return bucket, key.rstrip("/")


def _s3_client() -> Any:
    try:
        import boto3
    except ImportError as exc:  # pragma: no cover - image always has boto3
        raise SystemExit("boto3 is required in the Batch image") from exc
    return boto3.client("s3")


def _array_index(explicit: int | None = None) -> int:
    """``--index`` (canary override) else the Batch array env var."""
    if explicit is not None:
        return int(explicit)
    raw = os.environ.get("AWS_BATCH_JOB_ARRAY_INDEX")
    if raw is None:
        raise SystemExit(
            "AWS_BATCH_JOB_ARRAY_INDEX is required (or pass --index)",
        )
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit("AWS_BATCH_JOB_ARRAY_INDEX must be an integer") from exc


def _normalize_image_digest(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if "@" in text:
        text = text.rsplit("@", 1)[1].strip()
    return text if _IMAGE_DIGEST_RE.fullmatch(text) else None


def _normalize_git_sha(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower()
    if not text or text == "unknown" or text == _ALL_ZERO_SHA40:
        return None
    return text if _GIT_SHA_RE.fullmatch(text) else None


def _normalize_hex64(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower()
    if not text or text == "unknown" or text == _ALL_ZERO_SHA64:
        return None
    return text if _HEX64_RE.fullmatch(text) else None


def _head_existing_object(client: Any, bucket: str, key: str) -> dict[str, Any] | None:
    """Return S3 HeadObject response dict if object exists, else None on 404."""
    try:
        response = client.head_object(Bucket=bucket, Key=key)
    except Exception as exc:  # noqa: BLE001 - boto3 raises per-client classes
        response = getattr(exc, "response", {}) or {}
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if status == 403:
            raise SystemExit(
                "S3 HeadObject returned 403: the block prefix must be under "
                "the job role's campaign/* scope",
            ) from exc
        if status not in (404, None):
            raise
        return None
    return response if isinstance(response, dict) else {}


def _resolve_aliased_field(
    source: dict[str, Any],
    canonical: str,
    aliases: tuple[str, ...],
    label: str,
) -> tuple[str | None, list[str]]:
    values: list[tuple[str, str]] = []
    for key in (canonical, *aliases):
        raw = source.get(key)
        if isinstance(raw, str) and raw.strip():
            values.append((key, raw.strip()))
    if not values:
        return None, []
    distinct = {val for _, val in values}
    if len(distinct) > 1:
        detail = ", ".join(f"{k}={v!r}" for k, v in values)
        return values[0][1], [f"conflicting {label} values for {canonical!r}: {detail}"]
    return values[0][1], []


def _extract_s3_metadata_provenance(
    head_response: dict[str, Any],
) -> tuple[dict[str, str | None], list[str]]:
    raw_meta = head_response.get("Metadata")
    norm: dict[str, str] = {}
    if isinstance(raw_meta, dict):
        for k, v in raw_meta.items():
            if isinstance(k, str) and isinstance(v, str) and v.strip():
                clean_k = k.strip().lower().removeprefix("x-amz-meta-").replace("-", "_")
                norm[clean_k] = v.strip()
    alias_map = (
        ("image_digest", ("campaign_image_digest",)),
        ("engine_git_sha", ()),
        ("runtime_tree_sha256", ("engine_tree_sha256",)),
        ("design_sha256", ()),
    )
    extracted: dict[str, str | None] = {}
    errors: list[str] = []
    for canonical, aliases in alias_map:
        val, errs = _resolve_aliased_field(norm, canonical, aliases, "S3 metadata")
        extracted[canonical] = val
        errors.extend(errs)
    return extracted, errors


def _read_s3_body_bytes(response: Any) -> bytes:
    body = response.get("Body") if isinstance(response, dict) else None
    if body is None:
        raise ValueError("S3 GetObject response missing Body")
    raw = body.read() if hasattr(body, "read") else body
    if isinstance(raw, str):
        return raw.encode("utf-8")
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    raise ValueError(f"unsupported S3 Body type: {type(raw).__name__}")


def _extract_json_design_sha256(payload: dict[str, Any], ep: dict[str, Any]) -> tuple[str | None, list[str]]:
    candidates: dict[str, Any] = {}
    if isinstance(ep.get("design_sha256"), str):
        candidates["execution_provenance.design_sha256"] = ep["design_sha256"]
    if isinstance(payload.get("design_sha256"), str):
        candidates["design_sha256"] = payload["design_sha256"]
    pf = payload.get("platform_fidelity")
    if isinstance(pf, dict) and isinstance(pf.get("input_hashes"), dict):
        nested = pf["input_hashes"].get("design_sha256")
        if isinstance(nested, str):
            candidates["platform_fidelity.input_hashes.design_sha256"] = nested
    keys = tuple(candidates)
    if not keys:
        return None, []
    return _resolve_aliased_field(candidates, keys[0], keys[1:], "JSON body")


def _extract_json_body_provenance(
    client: Any,
    bucket: str,
    key: str,
) -> tuple[dict[str, str | None], list[str]]:
    try:
        raw_bytes = _read_s3_body_bytes(client.get_object(Bucket=bucket, Key=key))
        payload = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - fail closed on unreadable/corrupt object
        return dict.fromkeys(FAST_SKIP_PROVENANCE_KEYS), [
            f"failed to read JSON completion marker provenance from s3://{bucket}/{key}: {exc}",
        ]
    if not isinstance(payload, dict):
        return dict.fromkeys(FAST_SKIP_PROVENANCE_KEYS), [
            f"JSON completion marker s3://{bucket}/{key} is not a JSON object",
        ]
    ep = payload.get("execution_provenance")
    ep_map = ep if isinstance(ep, dict) else {}
    extracted: dict[str, str | None] = {}
    errors: list[str] = []
    for canonical, aliases in (
        ("image_digest", ("campaign_image_digest",)),
        ("engine_git_sha", ()),
        ("runtime_tree_sha256", ("engine_tree_sha256",)),
    ):
        val, errs = _resolve_aliased_field(ep_map, canonical, aliases, "JSON execution_provenance")
        extracted[canonical] = val
        errors.extend(errs)
    design_val, design_errs = _extract_json_design_sha256(payload, ep_map)
    extracted["design_sha256"] = design_val
    errors.extend(design_errs)
    return extracted, errors


def _merge_remote_provenance(
    meta_prov: dict[str, str | None],
    body_prov: dict[str, str | None],
) -> tuple[dict[str, str | None], list[str]]:
    merged = dict(meta_prov)
    errors: list[str] = []
    for field in FAST_SKIP_PROVENANCE_KEYS:
        m_val = meta_prov.get(field)
        b_val = body_prov.get(field)
        if m_val and b_val and m_val != b_val:
            errors.append(
                f"remote provenance conflict on {field!r}: S3 Metadata={m_val!r} != JSON body={b_val!r}",
            )
        elif not m_val and b_val:
            merged[field] = b_val
    return merged, errors


def verify_fast_skip_provenance(
    client: Any,
    bucket: str,
    key: str,
    head_response: dict[str, Any],
    expected: dict[str, str | None],
) -> list[str]:
    """Assert exact 4-field provenance parity before honoring an S3 fast-skip (ADV-156 / Gate B-7)."""
    remote, errors = _extract_s3_metadata_provenance(head_response)
    missing_in_meta = any(not remote.get(field) for field in FAST_SKIP_PROVENANCE_KEYS)
    if missing_in_meta and key.endswith(".json") and hasattr(client, "get_object"):
        body_prov, body_errs = _extract_json_body_provenance(client, bucket, key)
        errors.extend(body_errs)
        remote, merge_errs = _merge_remote_provenance(remote, body_prov)
        errors.extend(merge_errs)

    for field in FAST_SKIP_PROVENANCE_KEYS:
        exp_val = expected.get(field)
        rem_val = remote.get(field)
        if not exp_val:
            errors.append(f"missing expected runtime provenance {field!r}")
        elif not rem_val:
            errors.append(f"missing remote S3 provenance metadata {field!r}")
        elif rem_val != exp_val:
            errors.append(
                f"provenance mismatch on {field!r}: remote={rem_val!r} != expected={exp_val!r}",
            )
    return errors


def _already_uploaded(
    client: Any,
    bucket: str,
    key: str,
    expected_provenance: dict[str, str | None] | None = None,
) -> bool:
    """Verify exact 4-field provenance parity before honoring an existing S3 completion marker (ADV-156)."""
    head_response = _head_existing_object(client, bucket, key)
    if head_response is None:
        return False
    if expected_provenance is None:
        raise SystemExit(
            f"ADV-156 fast-skip provenance verification failed for s3://{bucket}/{key}: "
            "expected_provenance is required before honoring an S3 fast-skip",
        )
    errors = verify_fast_skip_provenance(client, bucket, key, head_response, expected_provenance)
    if errors:
        raise SystemExit(
            f"ADV-156 fast-skip provenance verification failed for s3://{bucket}/{key}: "
            + "; ".join(errors),
        )
    return True


def _upload_file_accepts_extra_args(upload_fn: Any) -> bool:
    try:
        params = inspect.signature(upload_fn).parameters
    except (TypeError, ValueError):
        return True
    if "ExtraArgs" in params:
        return True
    return any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())


def _s3_upload_metadata(provenance: dict[str, str | None] | None) -> dict[str, str]:
    if not provenance:
        return {}
    return {
        field: value
        for field in FAST_SKIP_PROVENANCE_KEYS
        if isinstance((value := provenance.get(field)), str) and value.strip()
    }


def _upload_paths(
    client: Any,
    bucket: str,
    key_prefix: str,
    paths: list[Path],
    *,
    metadata: dict[str, str] | None = None,
) -> None:
    """Upload existing local artifacts under ``key_prefix`` (trailing slash OK)."""
    prefix = key_prefix if key_prefix.endswith("/") else f"{key_prefix}/"
    use_extra = bool(metadata) and _upload_file_accepts_extra_args(client.upload_file)
    for path in paths:
        upload_key = f"{prefix}{path.name}"
        if use_extra:
            client.upload_file(
                str(path),
                bucket,
                upload_key,
                ExtraArgs={"Metadata": dict(metadata or {})},
            )
        else:
            client.upload_file(str(path), bucket, upload_key)
        print(f"UPLOADED {path} -> s3://{bucket}/{upload_key}")


def _failure_upload_prefix(block_prefix: str) -> str:
    """Attempt-specific failure prefix; never the success completion key."""
    attempt = os.environ.get("AWS_BATCH_JOB_ATTEMPT", "1").strip() or "1"
    return f"{block_prefix}failed/attempt-{attempt}/"


def _campaign_dir(name: str) -> Path:
    directory = (_REPO_ROOT / "campaigns" / name).resolve()
    if not directory.is_dir():
        raise SystemExit(f"campaign directory not found: {directory}")
    if not directory.is_relative_to(_REPO_ROOT / "campaigns"):
        raise SystemExit(f"--campaign must stay under campaigns/: {name!r}")
    return directory


def _load_spec(directory: Path) -> dict[str, Any]:
    path = directory / "campaign.json"
    if not path.is_file():
        raise SystemExit(f"campaign spec not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _decode_block_args(encoded: str) -> dict[str, Any]:
    """Decode the launcher-supplied block ``args`` object."""
    try:
        payload = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")))
    except (ValueError, UnicodeEncodeError) as exc:
        raise SystemExit("invalid encoded campaign block args") from exc
    if not isinstance(payload, dict) or not all(
        isinstance(key, str) for key in payload
    ):
        raise SystemExit("encoded campaign block args must decode to an object")
    return payload


def _apply_block_args_override(
    block: dict[str, Any], encoded: str | None,
) -> dict[str, Any]:
    """Replace the image-baked block args with the submit-time frozen set."""
    if encoded is None:
        return block
    replaced = dict(block)
    replaced["args"] = _decode_block_args(encoded)
    return replaced


def _image_digest(image: str | None) -> str | None:
    """The immutable digest portion of a container image reference."""
    if not image or "@" not in image:
        return None
    digest = image.rsplit("@", 1)[1]
    return digest if digest.startswith("sha256:") else None


_WORKER_PRESERVED_HARDWARE_KEYS = frozenset({
    "cpu_architecture",
    "cpu_model",
    "cpu_flags_normalized_sorted_sha256",
    "instance_type",
    "instance_type_source",
})


EXPECTED_NPY_DISABLE_CPU_FEATURES = "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"


def _engine_tree_sha256() -> str | None:
    """Build-stamped runtime-tree digest, with env fallback for older images."""
    stamped = Path("/etc/crusher_engine_tree_sha256")
    try:
        value = stamped.read_text(encoding="ascii").strip()
    except OSError:
        value = ""
    return value or os.environ.get("RUNTIME_TREE_SHA256") or os.environ.get("ENGINE_TREE_SHA256")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _resolve_repo_candidate(raw_path: str) -> Path:
    candidate = Path(raw_path)
    return candidate if candidate.is_absolute() else (_REPO_ROOT / candidate)


def _extract_argv_design_path(command: list[str] | None) -> str | None:
    """Return the explicit ``--design`` path from a resolved worker argv, if any."""
    if not command:
        return None
    for idx, token in enumerate(command):
        if token == "--design" and idx + 1 < len(command):
            val = command[idx + 1].strip()
            return val or None
        if token.startswith("--design="):
            val = token.split("=", 1)[1].strip()
            return val or None
    return None


def _resolve_design_sha256(
    directory: Path,
    spec: dict[str, Any],
    block: dict[str, Any],
    *,
    manifest: str | None = None,
    command: list[str] | None = None,
) -> str | None:
    """Resolve deterministic SHA-256 of the active campaign design/manifest contract."""
    env_raw = os.environ.get("CAMPAIGN_DESIGN_SHA256")
    if env_raw is not None and env_raw.strip():
        return _normalize_hex64(env_raw)
    spec_sha = spec.get("design_sha256")
    if spec_sha is not None:
        return _normalize_hex64(spec_sha)

    argv_design = _extract_argv_design_path(command)
    block_args = block.get("args") if isinstance(block.get("args"), dict) else {}
    for explicit in (
        argv_design,
        block_args.get("design"),
        spec.get("design"),
        spec.get("readout_design"),
    ):
        if isinstance(explicit, str) and explicit.strip():
            resolved = _resolve_repo_candidate(explicit.strip())
            return _sha256_file(resolved) if resolved.is_file() else None

    fallbacks: list[Path] = [directory / "design.json", directory / "design.py"]
    if isinstance(manifest, str) and manifest.strip():
        fallbacks.append(_resolve_repo_candidate(manifest.strip()))
    fallbacks.append(directory / "campaign.json")
    for candidate in fallbacks:
        if candidate.is_file():
            return _sha256_file(candidate)
    return None


def _expected_fast_skip_provenance(
    directory: Path,
    spec: dict[str, Any],
    block: dict[str, Any],
    *,
    manifest: str | None = None,
    command: list[str] | None = None,
) -> dict[str, str | None]:
    """Expected 4-field execution provenance required to honor an S3 fast-skip (ADV-156)."""
    image_digest = (
        _normalize_image_digest(os.environ.get("CAMPAIGN_IMAGE"))
        or _normalize_image_digest(os.environ.get("CAMPAIGN_IMAGE_DIGEST"))
    )
    return {
        "image_digest": image_digest,
        "engine_git_sha": _normalize_git_sha(os.environ.get("ENGINE_GIT_SHA")),
        "runtime_tree_sha256": _normalize_hex64(_engine_tree_sha256()),
        "design_sha256": _resolve_design_sha256(
            directory, spec, block, manifest=manifest, command=command,
        ),
    }


def runtime_host_provenance(
    hardware: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Hardware and numerics identity needed to reproduce floating-point runs."""
    from simulation_utils.execution_provenance import host_hardware_provenance

    resolved = host_hardware_provenance() if hardware is None else hardware
    cpu_arch = resolved["cpu_architecture"]
    cpu_model = resolved["cpu_model"]
    imds_verified = resolved.get("instance_type_source") == "imds"
    return {
        "ec2_instance_type": resolved["instance_type"] if imds_verified else None,
        "instance_type_source": resolved.get("instance_type_source"),
        "cpu_architecture": None if cpu_arch == "unknown" else cpu_arch,
        "cpu_model": None if cpu_model == "unknown" else cpu_model,
        "openblas_coretype": os.environ.get("OPENBLAS_CORETYPE"),
        "openblas_num_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
        "npy_disable_cpu_features": os.environ.get("NPY_DISABLE_CPU_FEATURES"),
        "pythonhashseed": os.environ.get("PYTHONHASHSEED"),
        "engine_tree_sha256": _engine_tree_sha256(),
    }


def _runtime_execution_provenance(
    block: dict[str, Any],
    *,
    design_sha256: str | None = None,
) -> dict[str, Any]:
    """Execution identity available to the Batch entrypoint wrapper (ADV-046 / ADV-065 / ADV-156)."""
    from simulation_utils.execution_provenance import (
        batch_env_provenance,
        host_hardware_provenance,
    )

    image = os.environ.get("CAMPAIGN_IMAGE")
    tree_sha = _engine_tree_sha256()
    canonical_args = json.dumps(
        block.get("args") or {}, sort_keys=True, separators=(",", ":"),
    )
    hardware = host_hardware_provenance()
    provenance: dict[str, Any] = {
        "engine_git_sha": os.environ.get("ENGINE_GIT_SHA"),
        "engine_tree_sha256": tree_sha,
        "runtime_tree_sha256": tree_sha,
        "overlay_tree_sha256": os.environ.get("OVERLAY_TREE_SHA256"),
        "overlay_unpinned": os.environ.get("ALLOW_UNPINNED_OVERLAY") == "1",
        "campaign_image": image,
        "campaign_image_digest": _image_digest(image),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "cpu_architecture": hardware["cpu_architecture"],
        "cpu_model": hardware["cpu_model"],
        "cpu_flags_normalized_sorted_sha256": hardware[
            "cpu_flags_normalized_sorted_sha256"
        ],
        "instance_type": hardware["instance_type"],
        "instance_type_source": hardware["instance_type_source"],
        "batch": batch_env_provenance(),
        "host": runtime_host_provenance(hardware),
        "entrypoint": {
            "path": "deploy/aws/campaign_entrypoint.py",
            "block_args_sha256": hashlib.sha256(
                canonical_args.encode("utf-8"),
            ).hexdigest(),
        },
    }
    if design_sha256 is not None:
        provenance["design_sha256"] = design_sha256
    return provenance


def _has_informative_hardware_value(value: Any) -> bool:
    return value is not None and value != "" and value != "unknown"


def _merge_execution_provenance(
    payload: dict[str, Any], fresh: dict[str, Any],
) -> None:
    """Merge wrapper identity without discarding worker-supplied provenance."""
    existing = payload.setdefault("execution_provenance", {})
    if not isinstance(existing, dict):
        raise SystemExit("artifact execution_provenance is not an object")
    batch = existing.get("batch") if isinstance(existing.get("batch"), dict) else {}
    for key, value in fresh["batch"].items():
        if value is not None or key not in batch:
            batch[key] = value
    for key, value in fresh.items():
        if key == "batch":
            continue
        if (
            key in _WORKER_PRESERVED_HARDWARE_KEYS
            and _has_informative_hardware_value(existing.get(key))
        ):
            continue
        existing[key] = value
    existing["batch"] = batch


def _augment_json_artifact_provenance(
    artifact: Path,
    block: dict[str, Any],
    *,
    design_sha256: str | None = None,
) -> None:
    """Write wrapper provenance into a per-cell JSON artifact when possible."""
    if artifact.suffix != ".json":
        return
    try:
        payload = json.loads(artifact.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"artifact {artifact} is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise SystemExit(f"artifact {artifact} is not a JSON object")
    _merge_execution_provenance(
        payload, _runtime_execution_provenance(block, design_sha256=design_sha256),
    )
    artifact.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _augment_json_artifacts(
    artifacts: list[Path],
    block: dict[str, Any],
    *,
    design_sha256: str | None = None,
) -> None:
    for artifact in artifacts:
        _augment_json_artifact_provenance(artifact, block, design_sha256=design_sha256)


def _load_entry_hook(directory: Path) -> Any:
    """The campaign's ``entry.py`` argv builder, when it ships one."""
    path = directory / "entry.py"
    if not path.is_file():
        return None
    module_name = "campaign_entry_" + "_".join(directory.parts[-2:])
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, "build_argv", None)


def normalize_entry_hook_result(
    built: Any,
) -> tuple[list[str], Path, list[Path]]:
    """Normalize 2-part or 3-part campaign ``entry.py`` hook return values."""
    if not isinstance(built, tuple) or len(built) not in (2, 3):
        raise SystemExit(
            "campaign entry hook must return (command, artifact) or "
            "(command, artifact, extra_artifacts)",
        )
    if len(built) == 3:
        command, artifact, raw_extra = built
        extra_artifacts = [Path(path) for path in raw_extra]
    else:
        command, artifact = built
        extra_artifacts = []
    primary = Path(artifact)
    artifacts = [*extra_artifacts, primary]
    if len({path.name for path in artifacts}) != len(artifacts):
        raise SystemExit("campaign entry hook returned duplicate artifact basenames")
    return list(command), primary, extra_artifacts


def resolve_entry_command(
    directory: Path,
    spec: dict[str, Any],
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
    args: argparse.Namespace,
) -> tuple[list[str], Path, list[Path]]:
    """Resolve worker command, primary artifact, and subsidiary artifacts."""
    build = _load_entry_hook(directory)
    if build is not None:
        return normalize_entry_hook_result(build(args, block, seed, out_dir))
    command, artifact = _default_argv(spec, block, seed, out_dir, args)
    return list(command), Path(artifact), []


def _seed_run_index(
    manifest_path: Path, tier: str, seed: int,
) -> tuple[int, str]:
    """The (index-in-tier, run_id) whose spec carries ``seed``."""
    from campaign_runner import generate_tier_runs

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for index, (run_id, spec) in enumerate(
        generate_tier_runs(manifest, tier),
    ):
        if int(spec["run"]["random_seed"]) == seed:
            return index, run_id
    raise SystemExit(f"seed {seed} not in tier {tier}")


def _default_argv(
    spec: dict[str, Any],
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
    args: argparse.Namespace,
) -> tuple[list[str], Path]:
    """Argv for the two stock worker shapes.

    ``tier`` workers take (manifest, tier, index-in-tier); ``seeds``
    workers take (platform, epochs, seeds). Anything else needs the
    campaign's ``entry.py``.
    """
    worker = block["worker"]
    if block.get("tier"):
        index_in_tier, run_id = _seed_run_index(
            (_REPO_ROOT / args.manifest).resolve(), block["tier"], seed,
        )
        command = [
            sys.executable, worker,
            "--manifest", str(args.manifest),
            "--tier", block["tier"],
            "--index", str(index_in_tier),
            "--pathogen-id", args.pathogen_id,
            "--out", str(out_dir),
        ]
        artifact = out_dir / block["tier"] / f"{run_id}.zip"
    else:
        command = [
            sys.executable, worker,
            "--platform", args.platform,
            "--epochs", str(args.epochs),
            "--seeds", str(seed),
            "--pathogen-id", args.pathogen_id,
            "--out", str(out_dir),
        ]
        if args.bundle:
            command += ["--bundle", args.bundle]
        artifact = out_dir / block["artifact"].format(
            seed=seed, platform=args.platform,
        )
    for key, value in (block.get("args") or {}).items():
        command += [f"--{key.replace('_', '-')}", str(value)]
    return command, artifact


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", required=True,
                        help="campaign dir under campaigns/, e.g. noro/hand_occupancy")
    parser.add_argument("--block", required=True)
    parser.add_argument("--s3-prefix", default=None,
                        help="required unless --local")
    parser.add_argument(
        "--seeds", required=True, type=str, nargs="+",
        help="seed list; accepts comma-joined tokens and/or bare tokens "
             "(--container-overrides splits commas into separate argv "
             "items, and jobdef Ref:: substitution joins them back)",
    )
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--pathogen-id", default=None)
    parser.add_argument("--platform", default="classic_cruise_1900")
    parser.add_argument("--bundle", default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--block-args-b64", default=None,
                        help="urlsafe-base64 JSON object replacing block.args")
    parser.add_argument("--index", type=int, default=None)
    parser.add_argument("--local", action="store_true",
                        help="run the worker and verify the artifact locally; "
                             "no S3 upload (scripts/campaign run)")
    parser.add_argument("--out", default=None,
                        help="local output dir; defaults to out/<campaign>")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run this array child's cell and upload exactly its own artifact."""
    args = parse_args(argv)
    directory = _campaign_dir(args.campaign)
    spec = _load_spec(directory)
    block = spec["blocks"].get(args.block)
    if block is None:
        raise SystemExit(
            f"block {args.block!r} not in campaign.json "
            f"({', '.join(spec['blocks'])})",
        )
    block = _apply_block_args_override(block, args.block_args_b64)
    args.manifest = args.manifest or spec.get("manifest")
    args.pathogen_id = args.pathogen_id or spec.get("pathogen_id")
    args.epochs = args.epochs or spec.get("epochs") or 288

    index = _array_index(args.index)
    seeds = [
        int(v) for item in args.seeds for v in item.split(",") if v.strip()
    ]
    if index >= len(seeds):
        raise SystemExit(f"array index {index} outside 0..{len(seeds) - 1}")
    seed = seeds[index]

    bucket, prefix = (None, "")
    client = None
    if not args.local:
        if not args.s3_prefix:
            raise SystemExit("--s3-prefix is required unless --local")
        bucket, prefix = _s3_uri(args.s3_prefix)
        if prefix:
            prefix += "/"
        client = _s3_client()

    out_dir = Path(args.out or f"out/{args.campaign}")
    out_dir.mkdir(parents=True, exist_ok=True)

    command, artifact, extra_artifacts = resolve_entry_command(
        directory, spec, block, seed, out_dir, args,
    )
    # Upload subsidiaries before the primary completion marker. If a retry is
    # interrupted mid-upload, the missing primary still triggers the same frozen
    # cell identity. When the marker is absent, subsidiaries from this attempt
    # are uploaded unconditionally (overwrite) so Spot retries cannot leave a
    # mixed-attempt set under the success prefix.
    artifacts = [*extra_artifacts, artifact]

    expected_provenance = _expected_fast_skip_provenance(
        directory, spec, block, manifest=args.manifest, command=command,
    )
    design_sha256 = expected_provenance["design_sha256"]

    print(f"RUN {' '.join(command)}")
    if args.local:
        result = subprocess.run(command, check=False)
        missing = [str(path) for path in artifacts if not path.is_file()]
        if result.returncode != 0:
            print(f"LOCAL FAIL {artifact} rc={result.returncode}")
            return int(result.returncode)
        if missing:
            raise SystemExit(f"worker did not produce {missing}")
        _augment_json_artifacts(artifacts, block, design_sha256=design_sha256)
        print(f"LOCAL {artifact}")
        return 0

    block_prefix = f"{prefix}{args.block}/"
    key = f"{block_prefix}{artifact.name}"
    if _already_uploaded(client, bucket, key, expected_provenance):
        print(f"SKIP {key} already uploaded (provenance verified)")
        return 0

    result = subprocess.run(command, check=False)
    existing = [path for path in artifacts if path.is_file()]
    missing = [str(path) for path in artifacts if not path.is_file()]
    upload_meta = _s3_upload_metadata(expected_provenance)
    if result.returncode != 0:
        # Fail-closed validators write reports before exiting nonzero. Publish
        # whatever exists under an attempt-specific failure prefix so operators
        # keep gate evidence, but never write the success completion marker.
        fail_prefix = _failure_upload_prefix(block_prefix)
        _upload_paths(client, bucket, fail_prefix, existing, metadata=upload_meta)
        if missing:
            print(f"WARNING: worker failed and did not produce {missing}")
        return int(result.returncode)
    if missing:
        raise SystemExit(f"worker did not produce {missing}")
    _augment_json_artifacts(artifacts, block, design_sha256=design_sha256)
    # Completion marker was absent before the worker ran: upload every artifact
    # from this attempt unconditionally before writing the marker last.
    _upload_paths(client, bucket, block_prefix, artifacts, metadata=upload_meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
