"""Automated real-port identifiability gate for Sentinel outputs (ADV-027).

Suppresses named real-world port hazard rankings to synthetic port codes
(``PORT_01``, ``PORT_02``, ...) whenever a Sentinel fit fails identifiability
or calibration gates (reference walker, fleet-time confounding, inadequate port
resolution, rank deficiency, or failed power gate). Already-synthetic port
identifiers (e.g., ``PORT_01``, ``SYNTH_*``, ``FED_*``) pass through unchanged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from picard_framework.analysis.sentinel.artifacts import (
    SentinelArtifacts,
    as_bool,
)

_SYNTHETIC_PORT_RE = re.compile(
    r"^(?:PORT|SYNTH|FED|TEST|SIM|MOCK)[_-]?\d+[A-Z0-9_-]*$",
    re.IGNORECASE,
)


def is_synthetic_port_id(port_id: str) -> bool:
    """Return True when *port_id* is already an anonymized/synthetic port code."""
    cleaned = str(port_id or "").strip()
    if not cleaned:
        return True
    return bool(_SYNTHETIC_PORT_RE.match(cleaned))


@dataclass(frozen=True)
class PortIdentifiabilityVerdict:
    """Result of the automated Sentinel port identifiability gate."""

    passed: bool
    reasons: tuple[str, ...]
    n_ports: int
    n_confounded: int
    n_inadequate_resolution: int
    design_rank: int | None = None
    identified_rank: int | None = None
    real_ports_redacted: bool = False


def assess_port_identifiability(
    artifacts: SentinelArtifacts,
) -> PortIdentifiabilityVerdict:
    """Evaluate whether named real-world port hazard rankings are identifiable."""
    reasons: list[str] = []
    if artifacts.is_reference_walker:
        reasons.append(f"uncalibrated sampler ({artifacts.engine!r}, not NUTS)")

    rows = artifacts.port_rows
    n_ports = len(rows)
    n_confounded = sum(1 for r in rows if as_bool(r.get("fleet_time_confounded")))
    if n_confounded > 0:
        reasons.append(f"{n_confounded}/{n_ports} port(s) fleet-time confounded")

    n_inadequate = sum(
        1
        for r in rows
        if r.get("port_resolution_adequate") not in (None, "")
        and not as_bool(r.get("port_resolution_adequate"))
    )
    if n_inadequate > 0:
        reasons.append(f"{n_inadequate}/{n_ports} port(s) lack adequate resolution")

    meta = artifacts.meta or {}
    design_rank = meta.get("design_rank")
    identified_rank = meta.get("identified_rank")
    excess_def = meta.get("excess_rank_deficiency")
    if meta.get("identifiability_rank_passed") is False:
        reasons.append("identifiability rank gate failed")
    elif excess_def is not None and int(excess_def) > 0:
        reasons.append(f"excess rank deficiency ({int(excess_def)})")
    elif (
        design_rank is not None
        and identified_rank is not None
        and int(design_rank) < int(identified_rank)
    ):
        reasons.append(f"rank deficient ({int(design_rank)}/{int(identified_rank)})")

    if meta.get("power_gate_passed") is False:
        reasons.append("identifiability power gate failed")

    return PortIdentifiabilityVerdict(
        passed=len(reasons) == 0,
        reasons=tuple(reasons),
        n_ports=n_ports,
        n_confounded=n_confounded,
        n_inadequate_resolution=n_inadequate,
        design_rank=int(design_rank) if design_rank is not None else None,
        identified_rank=int(identified_rank) if identified_rank is not None else None,
        real_ports_redacted=False,
    )


def _build_redaction_map(artifacts: SentinelArtifacts) -> dict[str, str]:
    raw_ports = sorted({
        str(r.get("port_id") or "")
        for r in (*artifacts.port_rows, *artifacts.visit_rows)
        if r.get("port_id")
    })
    mapping: dict[str, str] = {}
    counter = 1
    for pid in raw_ports:
        if is_synthetic_port_id(pid):
            mapping[pid] = pid
        else:
            mapping[pid] = f"PORT_{counter:02d}"
            counter += 1
    return mapping


def _redact_visit_key(visit_key: Any, raw_port: str, mapped_port: str) -> Any:
    if not isinstance(visit_key, str) or raw_port == mapped_port:
        return visit_key
    if visit_key.startswith(f"{raw_port}@"):
        return f"{mapped_port}{visit_key[len(raw_port):]}"
    return visit_key.replace(raw_port, mapped_port, 1)


def apply_port_identifiability_gate(
    artifacts: SentinelArtifacts,
) -> tuple[
    PortIdentifiabilityVerdict,
    dict[str, str],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Gate real-world port names when identifiability fails (fail-closed ADV-027)."""
    verdict = assess_port_identifiability(artifacts)
    if verdict.passed:
        identity = {
            str(r.get("port_id") or ""): str(r.get("port_id") or "")
            for r in (*artifacts.port_rows, *artifacts.visit_rows)
            if r.get("port_id")
        }
        return verdict, identity, list(artifacts.port_rows), list(artifacts.visit_rows)

    mapping = _build_redaction_map(artifacts)
    any_redacted = any(k != v for k, v in mapping.items())
    redacted_ports: list[dict[str, Any]] = []
    for row in artifacts.port_rows:
        raw_pid = str(row.get("port_id") or "")
        new_row = dict(row)
        if raw_pid in mapping:
            new_row["port_id"] = mapping[raw_pid]
        redacted_ports.append(new_row)

    redacted_visits: list[dict[str, Any]] = []
    for row in artifacts.visit_rows:
        raw_pid = str(row.get("port_id") or "")
        new_row = dict(row)
        if raw_pid in mapping:
            mapped = mapping[raw_pid]
            new_row["port_id"] = mapped
            if "visit_key" in new_row:
                new_row["visit_key"] = _redact_visit_key(
                    new_row["visit_key"], raw_pid, mapped,
                )
        redacted_visits.append(new_row)

    final_verdict = PortIdentifiabilityVerdict(
        passed=False,
        reasons=verdict.reasons,
        n_ports=verdict.n_ports,
        n_confounded=verdict.n_confounded,
        n_inadequate_resolution=verdict.n_inadequate_resolution,
        design_rank=verdict.design_rank,
        identified_rank=verdict.identified_rank,
        real_ports_redacted=any_redacted,
    )
    return final_verdict, mapping, redacted_ports, redacted_visits
