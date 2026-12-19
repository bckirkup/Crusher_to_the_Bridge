#!/usr/bin/env python3
"""DP-UNION-03 training readout and frozen operating-point selector.

This wrapper deliberately exposes only training observables during Phase 2:
the shared union reducer supplies the six scored legs, audit state, failure
flags, and report-only distributions; this module adds the frozen pilot
bracket, unique tie-breaker, and compact Stage-2C diagnostic summaries. It
contains no held-out target comparison.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SHARED_PATH = _REPO_ROOT / "campaigns/covid/dp_union_01/readout.py"
_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_dp_union_03_design.json"


def _load_shared():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "dp_union_shared_readout", _SHARED_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _median(values: list[Any]) -> float | None:
    kept = [float(value) for value in values if value is not None]
    return statistics.median(kept) if kept else None


def _fraction_true(values: list[Any]) -> float | None:
    kept = [bool(value) for value in values if value is not None]
    return sum(kept) / len(kept) if kept else None


def _diag(cell: dict[str, Any], *keys: str) -> Any:
    value: Any = (cell.get("dp_union") or {}).get("training_diagnostics") or {}
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _summed_share(
    cells: list[dict[str, Any]], numerator: tuple[str, ...],
    denominator: tuple[str, ...],
) -> float | None:
    numerators = [_diag(cell, *numerator) for cell in cells]
    denominators = [_diag(cell, *denominator) for cell in cells]
    if any(value is None for value in numerators + denominators):
        return None
    total = sum(int(value) for value in denominators)
    return sum(int(value) for value in numerators) / total if total else None


def _t4_summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
    positive = [_diag(cell, "covid_t4", "positive_specimens") for cell in cells]
    out: dict[str, Any] = {
        "positive_specimens_sum": (
            sum(int(value) for value in positive)
            if all(value is not None for value in positive) else None
        ),
    }
    for name in (
        "ever_symptomatic_by_specimen", "currently_symptomatic_at_specimen",
    ):
        symptomatic = [
            _diag(cell, "covid_t4", name, "symptomatic") for cell in cells
        ]
        shares = [
            _diag(cell, "covid_t4", name, "asymptomatic_share")
            for cell in cells
        ]
        pooled = None
        if all(
            value is not None for value in positive + symptomatic
        ) and sum(int(value) for value in positive):
            pooled = (
                sum(int(p) - int(s) for p, s in zip(positive, symptomatic))
                / sum(int(value) for value in positive)
            )
        out[name] = {
            "pooled_asymptomatic_share": pooled,
            "median_cell_asymptomatic_share": _median(shares),
        }
    return out


def _windowed_count_summary(
    cells: list[dict[str, Any]], block: str, window: str,
) -> dict[str, Any]:
    specimens = [_diag(c, block, window, "specimens") for c in cells]
    numerator_name = "retests" if block == "retest_churn" else "non_soc"
    share_name = "retest_share" if block == "retest_churn" else "non_soc_share"
    numerators = [_diag(c, block, window, numerator_name) for c in cells]
    shares = [_diag(c, block, window, share_name) for c in cells]
    pooled = None
    if all(
        value is not None for value in specimens + numerators
    ) and sum(int(value) for value in specimens):
        pooled = (
            sum(int(value) for value in numerators)
            / sum(int(value) for value in specimens)
        )
    return {
        "specimens_sum": (
            sum(int(value) for value in specimens)
            if all(value is not None for value in specimens) else None
        ),
        "count_sum": (
            sum(int(value) for value in numerators)
            if all(value is not None for value in numerators) else None
        ),
        "pooled_share": pooled,
        "median_cell_share": _median(shares),
    }


def _occupancy_summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
    bucket_names = sorted({
        name for cell in cells
        for name in (
            _diag(cell, "adv014_cabin_occupancy", "buckets") or {}
        )
    })
    buckets: dict[str, Any] = {}
    for name in bucket_names:
        rows = [
            _diag(cell, "adv014_cabin_occupancy", "buckets", name)
            for cell in cells
        ]
        present = [row for row in rows if row is not None]
        host_epochs = sum(int(row["host_epochs"]) for row in present)
        cabin_epochs = sum(int(row["cabin_host_epochs"]) for row in present)
        buckets[name] = {
            "cells_present": len(present),
            "host_epochs_sum": host_epochs,
            "cabin_host_epochs_sum": cabin_epochs,
            "pooled_cabin_share": (
                cabin_epochs / host_epochs if host_epochs else None
            ),
            "median_cell_cabin_share": _median([
                row.get("cabin_share") for row in present
            ]),
        }
    telemetry_keys = sorted({
        key for cell in cells
        for key in (
            _diag(cell, "adv014_cabin_occupancy", "withdrawal_telemetry") or {}
        )
    })
    telemetry = {
        key: _median([
            _diag(cell, "adv014_cabin_occupancy", "withdrawal_telemetry", key)
            for cell in cells
        ])
        for key in telemetry_keys
    }
    return {"buckets": buckets, "median_withdrawal_telemetry": telemetry}


def summarize_training_diagnostics(
    cells: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compact population-level diagnostic summary; every item report-only."""
    return {
        "n": len(cells),
        "covid_t1": {
            "median_recorded_onsets": _median([
                _diag(cell, "covid_t1", "recorded_onsets") for cell in cells
            ]),
            "median_before_share": _median([
                _diag(cell, "covid_t1", "before_share") for cell in cells
            ]),
        },
        "covid_t2": {
            "passenger_decrease_fraction": _fraction_true([
                _diag(cell, "covid_t2", "passenger_decrease") for cell in cells
            ]),
            "crew_persist_fraction": _fraction_true([
                _diag(cell, "covid_t2", "crew_persist") for cell in cells
            ]),
            "median_passenger_onsets_before": _median([
                _diag(cell, "covid_t2", "passenger_onsets_before")
                for cell in cells
            ]),
            "median_passenger_onsets_after": _median([
                _diag(cell, "covid_t2", "passenger_onsets_after")
                for cell in cells
            ]),
            "median_crew_onsets_before": _median([
                _diag(cell, "covid_t2", "crew_onsets_before") for cell in cells
            ]),
            "median_crew_onsets_after": _median([
                _diag(cell, "covid_t2", "crew_onsets_after") for cell in cells
            ]),
        },
        "covid_t4": _t4_summary(cells),
        "retest_churn": {
            window: _windowed_count_summary(
                cells, "retest_churn", window,
            )
            for window in ("pre_wave", "days_23_31")
        },
        "non_soc_share": {
            "pre_wave": _windowed_count_summary(
                cells, "non_soc_share", "pre_wave",
            ),
        },
        "pre_day5_burn": {
            "median_acquisitions": _median([
                _diag(cell, "pre_day5_burn", "acquisitions") for cell in cells
            ]),
            "median_share_of_voyage_acquisitions": _median([
                _diag(cell, "pre_day5_burn", "share_of_voyage_acquisitions")
                for cell in cells
            ]),
            "pooled_share_of_voyage_acquisitions": _summed_share(
                cells,
                ("pre_day5_burn", "acquisitions"),
                ("pre_day5_burn", "voyage_acquisitions"),
            ),
        },
        "adv014_cabin_occupancy": _occupancy_summary(cells),
    }


def attach_training_summaries(
    rows: list[dict[str, Any]], classes_by_theta: dict[float, dict[str, Any]],
) -> None:
    """Attach all/founder/takeoff diagnostic summaries to each row in place."""
    for row in rows:
        classes = classes_by_theta.get(float(row["theta"])) or {}
        row["training_diagnostics"] = {
            name: summarize_training_diagnostics(classes.get(name) or [])
            for name in ("all", "founder", "takeoff")
        }


def _lattice_snap(value: float, lattice: list[float]) -> float | None:
    for theta in lattice:
        if math.isclose(value, theta, rel_tol=1e-9, abs_tol=1e-6):
            return theta
    return None


def audit_input_cohort(cells_dir: Path, design: dict[str, Any]) -> list[str]:
    """Fail closed before reduction if artifacts leave the frozen cohort."""
    errors: list[str] = []
    frozen_seeds = {int(seed) for seed in design["seed_values"]}
    lattice = [float(theta) for theta in design["thetas"]]
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if "failed" in path.parts:
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path}: invalid JSON: {exc}")
            continue
        if payload.get("design_id") != design["design_id"]:
            continue
        block = payload.get("dp_union") or {}
        if block.get("arm_id") != "union_niid" or block.get("smoke_num_epochs") is not None:
            continue
        try:
            seed = int(block["seed"])
            theta = float(block["theta"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"{path}: malformed dp_union seed/theta")
            continue
        if seed not in frozen_seeds:
            errors.append(f"{path}: seed {seed} outside frozen cohort")
        if _lattice_snap(theta, lattice) is None:
            errors.append(f"{path}: theta {theta} outside declared lattice")
    return errors


def pilot_bracket(
    pilot_rows: list[dict[str, Any]], lattice: list[float],
    expected_thetas: list[float] | None = None,
    expected_n: int = 5,
) -> dict[str, Any]:
    """Apply the frozen cross-decade bracket stop gate."""
    rows = sorted(
        (row for row in pilot_rows if row.get("median_p31") is not None),
        key=lambda row: float(row["theta"]),
    )
    target = 634
    expected = [float(theta) for theta in (expected_thetas or [])]
    if not expected:
        expected = [float(row["theta"]) for row in rows]
    present = [float(row["theta"]) for row in rows]
    missing = [
        theta for theta in expected
        if not any(math.isclose(theta, seen, rel_tol=1e-12) for seen in present)
    ]
    incomplete = {
        str(row["theta"]): int(row.get("n") or 0)
        for row in pilot_rows if int(row.get("n") or 0) != expected_n
    }
    base = {
        "target_p31": target,
        "expected_pilot_n": expected_n,
        "missing_pilot_thetas": missing,
        "incomplete_pilot_thetas": incomplete,
        "pilot_rows": [
            {"theta": row["theta"], "median_p31": row["median_p31"], "n": row["n"]}
            for row in rows
        ],
    }
    if missing or incomplete:
        return {"status": "STOP_PILOT_INCOMPLETE", **base}
    reaching = [row for row in rows if float(row["median_p31"]) >= target]
    if not reaching:
        return {"status": "STOP_NO_PILOT_DECADE_REACHES_T3", **base}
    high = reaching[0]
    high_index = rows.index(high)
    if high_index == 0:
        return {
            "status": "STOP_LOWEST_PILOT_DECADE_ALREADY_REACHES_T3",
            "theta_hi": high["theta"],
            **base,
        }
    low = rows[high_index - 1]
    raw_values = [
        float(low["theta"]), 3.16 * float(low["theta"]),
        float(high["theta"]), 3.16 * float(high["theta"]),
    ]
    lattice_max = max(float(theta) for theta in lattice)
    scored = []
    for value in raw_values:
        snapped = _lattice_snap(value, [float(theta) for theta in lattice])
        if (
            snapped is not None and snapped <= lattice_max
            and not any(math.isclose(snapped, old, rel_tol=1e-12) for old in scored)
        ):
            scored.append(snapped)
    canary = _lattice_snap(
        3.16 * float(low["theta"]), [float(theta) for theta in lattice],
    )
    return {
        "status": "READY_FOR_CANARY" if canary is not None else "STOP_CANARY_OFF_LATTICE",
        "theta_lo": low["theta"],
        "theta_hi": high["theta"],
        "scored_thetas": scored,
        "canary_theta": canary,
        **base,
    }


def _founder_p31_median(row: dict[str, Any]) -> float | None:
    diagnostics = (
        row.get("reported_only", {})
        .get("historical_positive_count_diagnostics", {})
        .get("by_population", {})
        .get("founder", {})
        .get("t3_campaign_only")
        or {}
    )
    return diagnostics.get("median")


def theta_selection(
    rows: list[dict[str, Any]], expected_seeds: int, contract: dict[str, Any],
    required_thetas: list[float] | None = None,
) -> dict[str, Any]:
    """Choose the unique operating point by the frozen lexicographic rule."""
    candidates = []
    for row in rows:
        complete = int(row.get("n") or 0) == expected_seeds
        if not complete or row.get("consistent") is not True:
            continue
        before = (row.get("legs", {}).get("timing_before_share") or {}).get("median")
        p31 = _founder_p31_median(row)
        if before is None or p31 is None:
            continue
        candidates.append({
            "theta": float(row["theta"]),
            "before_share_median": float(before),
            "p31_median": float(p31),
            "before_share_key": abs(float(before) - 0.173),
            "p31_key": (
                abs(math.log2(float(p31) / 634.0)) if float(p31) > 0 else math.inf
            ),
        })
    candidates.sort(
        key=lambda row: (
            row["before_share_key"], row["p31_key"], row["theta"],
        ),
    )
    for rank, row in enumerate(candidates, start=1):
        row["rank"] = rank
    missing_required: list[float] = []
    incomplete_required: dict[str, int] = {}
    if required_thetas is not None:
        for theta in required_thetas:
            match = next(
                (
                    row for row in rows
                    if math.isclose(float(row["theta"]), float(theta), rel_tol=1e-12)
                ),
                None,
            )
            if match is None:
                missing_required.append(float(theta))
                continue
            n = int(match.get("n") or 0)
            if n != expected_seeds:
                incomplete_required[str(float(theta))] = n
    required_complete = not missing_required and not incomplete_required
    if required_thetas is not None and not required_complete:
        status = "INCOMPLETE"
        theta_star = None
    else:
        status = "LOCKED" if candidates else "NO-ADMISSIBLE"
        theta_star = candidates[0]["theta"] if candidates else None
    return {
        "status": status,
        "theta_star": theta_star,
        "candidate_count": len(candidates),
        "ranked_candidates": candidates,
        "required_thetas": (
            [float(theta) for theta in required_thetas]
            if required_thetas is not None else None
        ),
        "missing_required_thetas": missing_required,
        "incomplete_required_thetas": incomplete_required,
        "rule_echo": contract.get("tie_breaker"),
        "uses_only_training_observables": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True,
                        help="local directory holding the synced cell artifacts")
    parser.add_argument("--design", default=str(_DESIGN),
                        help="DP-UNION-03 design JSON")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    shared = _load_shared()
    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    design = json.loads(design_path.read_text(encoding="utf-8"))
    contract = design["joint_contract"]
    expected = int(design["seeds"])
    profile = shared.scoring_profile(design.get("task_id"))
    cohort_errors = audit_input_cohort(Path(args.cells_dir), design)
    if cohort_errors:
        raise SystemExit(
            "DP-UNION-03 input cohort invalid:\n" + "\n".join(cohort_errors),
        )
    cells = shared._load_cells(Path(args.cells_dir), design["design_id"])
    rows = []
    classes_by_theta = {}
    for theta in sorted(cells):
        by_seed = cells[theta]
        ordered = [by_seed[seed] for seed in sorted(by_seed)]
        classes_by_theta[theta] = shared._classes(ordered, contract)
        rows.append(shared._theta_row(
            theta, by_seed, contract, expected, profile,
        ))
    attach_training_summaries(rows, classes_by_theta)
    complete = [row for row in rows if row["n"] == expected]
    grid = design.get("theta_grid") or {}
    pilot_rows = shared._pilot(rows, grid, contract)
    bracket = pilot_bracket(
        pilot_rows, design["thetas"],
        expected_thetas=(grid.get("pilot") or {}).get("thetas") or [],
        expected_n=len((grid.get("pilot") or {}).get("seeds") or []),
    )
    # The design file is immutable once cells run, so its ``scored_thetas``
    # remains null; the executable grid is re-derived here by the frozen pilot
    # rule rather than written back into the input-design hash.
    scored = grid.get("scored_thetas") or bracket.get("scored_thetas") or []
    selection_rows = [
        row for row in rows
        if any(math.isclose(row["theta"], t, rel_tol=1e-12) for t in scored)
    ]
    scored_rows = [row for row in complete if row in selection_rows]
    selection = theta_selection(
        selection_rows, expected, contract, required_thetas=scored,
    )
    readout = {
        "task_id": design.get("task_id"),
        "design_id": design["design_id"],
        "firewall": {
            "held_out_targets_read": False,
            "scored_training_legs": list(contract.get("scored_legs") or []),
            "tie_breaker_inputs": ["covid.T1", "covid.T3"],
            "note": "no held-out comparison is computed by this training readout",
        },
        "joint_contract": contract,
        "declared_thetas": design["thetas"],
        "complete_thetas": [row["theta"] for row in complete],
        "incomplete_thetas": {
            str(row["theta"]): row["n"] for row in rows if row["n"] != expected
        },
        "theta_grid": grid,
        "pilot": pilot_rows,
        "pilot_bracket": bracket,
        "joint": (
            shared._joint(scored_rows)
            if scored and len(scored_rows) == len(scored) else None
        ),
        "theta_selection": selection,
        "rows": rows,
        "scored_legs": list(contract.get("scored_legs") or profile["scored_legs"]),
        "h5_firewall": {
            "held_out_targets_file_read": False,
            "attack_infections_band_present_in_contract": (
                "attack_infections_band" in contract
            ),
            "attack_leg_scored": False,
        },
        "historical_positive_count_status": (
            "positive_side_rules_scored_campaign_channel_separate"
        ),
        "row_may_be_scored": shared._production_scoring_allowed(
            profile, contract,
        ),
    }
    text = json.dumps(readout, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"WROTE {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
