#!/usr/bin/env python3
"""Bounded mechanistic witness readout for COVID-DP-ROUTE-DECOMP-02b-v5.

Evaluates the 105-cell Stage B unified-container witness (5 primary theta rungs
x 20 pre-stratified balanced seeds [10 ashore + 10 aboard] + 5 sensitivity arms)
with live constants_evidence (ADV-079), artifact-level emission_shape and
dose_response_resolved checks (ADV-066 / ADV-099), crew exemption checks
(ADV-084), founder-class capture/T4/onset/Kagoshima audits (ADV-086), and
execution-provenance verification (ADV-065 / ADV-073). Strictly read-only on
training observables: zero reads of covid.H5, covid.T3, or Greg Mortimer.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FORBIDDEN_TARGETS,
    PRIMARY_ARM_ID,
    audit_sensitivity_arm_evidence,
    evaluate_rung,
    extract_arm_id,
)
from simulation_utils.launch_gate.tier2_preflight import (  # noqa: E402
    compute_live_covid_constants,
)

PRIMARY_THETAS: tuple[float, ...] = (1000.0, 1780.0, 3160.0, 5620.0, 10000.0)


def _audit_provenance(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    n_cells = len(cells)
    n_with_source = 0
    sources: set[str] = set()
    instance_types: set[str] = set()
    for cell in cells:
        ep = cell.get("execution_provenance")
        if isinstance(ep, Mapping) and ep.get("instance_type_source"):
            n_with_source += 1
            sources.add(str(ep["instance_type_source"]))
            if ep.get("instance_type"):
                instance_types.add(str(ep["instance_type"]))
    return {
        "n_cells": n_cells,
        "n_with_instance_type_source": n_with_source,
        "instance_type_sources": sorted(sources),
        "instance_types": sorted(instance_types),
        "complete": n_cells > 0 and n_with_source == n_cells,
    }


def evaluate_decomp_02b_v5(
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Evaluate all 105 cells of COVID-DP-ROUTE-DECOMP-02b-v5."""
    primary_by_theta: dict[float, list[Mapping[str, Any]]] = defaultdict(list)
    sens_by_arm: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for cell in cells:
        arm_id = extract_arm_id(cell)
        theta = float((cell.get("cell") or {}).get("theta", cell.get("theta", 0.0)))
        if arm_id == PRIMARY_ARM_ID:
            primary_by_theta[theta].append(cell)
        else:
            sens_by_arm[arm_id].append(cell)

    primary_rungs: list[dict[str, Any]] = []
    for theta in sorted(primary_by_theta):
        row = evaluate_rung(
            theta,
            primary_by_theta[theta],
            founder_min_cells=1,
            require_kagoshima_balance=True,
            require_crew_exemption_window=True,
            arm_id=PRIMARY_ARM_ID,
        )
        primary_rungs.append({k: v for k, v in row.items() if k != "_samples"})

    sensitivity_audit = {
        arm_id: audit_sensitivity_arm_evidence(arm_cells)
        for arm_id, arm_cells in sorted(sens_by_arm.items())
    }
    return {
        "campaign_id": "COVID-DP-ROUTE-DECOMP-02b-v5",
        "campaign_class": "exploratory_diagnostic",
        "theta_selection_performed": False,
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_targets": sorted(FORBIDDEN_TARGETS),
        },
        "constants_evidence": compute_live_covid_constants(),
        "provenance_audit": _audit_provenance(cells),
        "n_total_cells": len(cells),
        "n_primary_cells": sum(len(v) for v in primary_by_theta.values()),
        "n_sensitivity_cells": sum(len(v) for v in sens_by_arm.values()),
        "primary_rungs": primary_rungs,
        "sensitivity_evidence_audit": sensitivity_audit,
    }


def _load_all_cells(cells_dir: Path) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for path in sorted(cells_dir.rglob("cell_*.json")):
        payloads.append(json.loads(path.read_text(encoding="utf-8")))
    return payloads


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    cells = _load_all_cells(Path(args.cells_dir))
    result = evaluate_decomp_02b_v5(cells)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path} ({result['n_total_cells']} cells)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
