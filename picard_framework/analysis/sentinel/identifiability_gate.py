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
    r"^(?:PORT|SYNTH|FED|TEST|SIM|MOCK)[_-]?\d[A-Z0-9_-]*$",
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


def _pair_from_visit_row(row: dict[str, Any]) -> tuple[str, str] | None:
    pid = str(row.get("port_id") or "").strip()
    wk = str(row.get("week") or row.get("week_id") or "").strip()
    if (not pid or not wk) and isinstance(row.get("visit_key"), str) and "@" in row["visit_key"]:
        p_part, w_part = row["visit_key"].split("@", 1)
        pid = pid or p_part.strip()
        wk = wk or w_part.strip()
    return (pid, wk) if (pid and wk) else None


def _pair_from_meta_visit(
    entry: dict[str, Any],
    port_ids_meta: list[Any],
    week_ids_meta: list[Any],
) -> tuple[str, str] | None:
    pid = str(entry.get("port_id") or "").strip()
    wk = str(entry.get("week") or entry.get("week_id") or "").strip()
    if not pid and entry.get("port_idx") is not None and port_ids_meta:
        idx = int(entry["port_idx"]) - 1
        if 0 <= idx < len(port_ids_meta):
            pid = str(port_ids_meta[idx])
    if not wk and entry.get("week_idx") is not None and week_ids_meta:
        idx = int(entry["week_idx"]) - 1
        if 0 <= idx < len(week_ids_meta):
            wk = str(week_ids_meta[idx])
    return (pid, wk) if (pid and wk) else None


def _extract_port_week_pairs(artifacts: SentinelArtifacts) -> list[tuple[str, str]]:
    """Extract (port_id, week) pairs from visit_rows or stan_data_meta visits."""
    pairs = [p for row in artifacts.visit_rows if (p := _pair_from_visit_row(row)) is not None]
    if pairs:
        return pairs

    meta = artifacts.meta or {}
    raw_visits = meta.get("visits")
    if not isinstance(raw_visits, list):
        return []
    port_ids_meta = meta.get("port_ids") or meta.get("ports") or []
    week_ids_meta = meta.get("week_ids") or meta.get("weeks") or []
    if not isinstance(port_ids_meta, list):
        port_ids_meta = []
    if not isinstance(week_ids_meta, list):
        week_ids_meta = []
    return [
        p
        for entry in raw_visits
        if isinstance(entry, dict)
        and (p := _pair_from_meta_visit(entry, port_ids_meta, week_ids_meta)) is not None
    ]


def _bipartite_connected_components(pairs: list[tuple[str, str]]) -> int:
    """Count connected components in the bipartite port-week visit graph."""
    adj: dict[str, set[str]] = {}
    for p, w in pairs:
        p_node = f"P:{p}"
        w_node = f"W:{w}"
        adj.setdefault(p_node, set()).add(w_node)
        adj.setdefault(w_node, set()).add(p_node)
    visited: set[str] = set()
    components = 0
    for start in adj:
        if start in visited:
            continue
        components += 1
        stack = [start]
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            stack.extend(adj[node] - visited)
    return components


def _compute_fleet_visit_rank(
    artifacts: SentinelArtifacts,
) -> tuple[int | None, int | None, int | None]:
    """Compute additive (port + week) design rank from saved fleet visits (ADV-027)."""
    if artifacts.mode != "fleet":
        return None, None, None
    pairs = _extract_port_week_pairs(artifacts)
    if not pairs:
        return None, None, None
    all_ports = {str(r.get("port_id") or "").strip() for r in artifacts.port_rows if r.get("port_id")}
    visited_ports = {p for p, _ in pairs}
    all_ports |= visited_ports
    visited_weeks = {w for _, w in pairs}
    if not all_ports or not visited_weeks:
        return None, None, None
    n_comp = _bipartite_connected_components(pairs)
    design_rank = len(visited_ports) + len(visited_weeks) - n_comp
    identified_rank = len(all_ports) + len(visited_weeks) - 1
    excess = max(0, identified_rank - design_rank)
    return design_rank, identified_rank, excess


def _resolve_rank_metrics(
    artifacts: SentinelArtifacts,
    meta: dict[str, Any],
) -> tuple[int | None, int | None, int | None]:
    computed_rank, computed_id_rank, computed_excess = _compute_fleet_visit_rank(artifacts)
    raw_rank = meta.get("design_rank")
    raw_id_rank = meta.get("identified_rank")
    raw_excess = meta.get("excess_rank_deficiency")
    design_rank = computed_rank if raw_rank is None else int(raw_rank)
    identified_rank = computed_id_rank if raw_id_rank is None else int(raw_id_rank)
    excess_def = computed_excess if raw_excess is None else int(raw_excess)
    return design_rank, identified_rank, excess_def


def _rank_failure_reason(
    artifacts: SentinelArtifacts,
    meta: dict[str, Any],
    n_ports: int,
    design_rank: int | None,
    identified_rank: int | None,
    excess_def: int | None,
) -> str | None:
    if meta.get("identifiability_rank_passed") is False:
        return "identifiability rank gate failed"
    if excess_def is not None and excess_def > 0:
        return f"excess rank deficiency ({excess_def})"
    if design_rank is not None and identified_rank is not None and design_rank < identified_rank:
        return f"rank deficient ({design_rank}/{identified_rank})"
    if (
        artifacts.mode == "fleet"
        and n_ports >= 2
        and design_rank is None
        and meta.get("identifiability_rank_passed") is not True
    ):
        return "fleet port-week visit design rank unavailable (fail-closed)"
    return None


def _is_inadequate_resolution(row: dict[str, Any]) -> bool:
    val = row.get("port_resolution_adequate")
    return val not in (None, "") and not as_bool(val)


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

    n_inadequate = sum(1 for r in rows if _is_inadequate_resolution(r))
    if n_inadequate > 0:
        reasons.append(f"{n_inadequate}/{n_ports} port(s) lack adequate resolution")

    meta = artifacts.meta or {}
    design_rank, identified_rank, excess_def = _resolve_rank_metrics(artifacts, meta)
    rank_reason = _rank_failure_reason(
        artifacts, meta, n_ports, design_rank, identified_rank, excess_def,
    )
    if rank_reason is not None:
        reasons.append(rank_reason)
    if meta.get("power_gate_passed") is False:
        reasons.append("identifiability power gate failed")

    return PortIdentifiabilityVerdict(
        passed=len(reasons) == 0,
        reasons=tuple(reasons),
        n_ports=n_ports,
        n_confounded=n_confounded,
        n_inadequate_resolution=n_inadequate,
        design_rank=design_rank,
        identified_rank=identified_rank,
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
