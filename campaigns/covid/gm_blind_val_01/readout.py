#!/usr/bin/env python3
"""[DEPRECATED — superseded by GM-BLIND-VAL-02 (ADV-056, ADV-071)] Legacy GM-BLIND-VAL-01 readout.

This program is Phase-3-only. It is the first reducer in the campaign flow
allowed to compare against held-out anchors, and it does so only at the exact
locked theta passed on the command line or recorded in the GM design's
``theta_lock``. It performs no selection and has no tuning output.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from pathlib import Path
from typing import Any

DEPRECATED = True
DEPRECATED_SUPERSEDED_BY = "GM-BLIND-VAL-02"
DEPRECATION_REASON = (
    "GM-BLIND-VAL-01 is deprecated and superseded by sealed GM-BLIND-VAL-02 "
    "(ADV-056, ADV-071): unreachable Wang-2022 H2 gate, infection_age_days=0.0 "
    "n=0 ascertainment class, and unreachable H1 > 256 ceiling."
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools import covid_gm_rescore_readout as _gm_audit  # noqa: E402
from tools.covid_screen_readout_common import quantile  # noqa: E402

_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_01_design.json"
_IMPORTS3_DESIGN = (
    _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_01_imports3_design.json"
)
_DP_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_dp_union_03_design.json"
TAKEOFF_MIN_ONSETS = 10
FOUNDER_MIN_ACQUISITIONS = 10
H5_BAND = (712.0, 960.0)
H1_TARGET = 128.0
H1_BAND = (64.0, 256.0)
H2_BAND = (0.7125, 0.9125)
WILLEBRAND_MEDIAN = 0.002
WILLEBRAND_IQR = (0.0003, 0.015)
EXPECTED_GM_SEEDS = [20200205 + i for i in range(50)]


def _distribution(values: list[float], band: tuple[float, float] | None = None) -> dict[str, Any]:
    """Nearest-order-statistic distribution summary used by prior GM rescores."""
    out: dict[str, Any] = {
        "n": len(values),
        "median": quantile(values, 0.5),
        "q05": quantile(values, 0.05),
        "q25": quantile(values, 0.25),
        "q75": quantile(values, 0.75),
        "q95": quantile(values, 0.95),
        "values": sorted(float(value) for value in values),
    }
    if band is not None:
        low, high = band
        out["fraction_inside_band"] = (
            sum(1 for value in values if low <= value <= high) / len(values)
            if values else None
        )
    return out


def _close(theta: float, locked: float) -> bool:
    return math.isclose(float(theta), float(locked), rel_tol=1e-12)


def _load_filtered_cells(
    root: Path, *, design_id: str, theta: float, imports: int | None,
    arm_id: str = "hygiene_cycle",
) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Load exact locked-theta cells from a flat or block-prefix tree."""
    payloads: dict[int, dict[str, Any]] = {}
    errors: list[str] = []
    for path in sorted(root.rglob("cell_*.json")):
        if "failed" in path.parts:
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path}: invalid JSON: {exc}")
            continue
        if payload.get("design_id") != design_id:
            continue
        cell = payload.get("cell") or {}
        try:
            cell_theta = float(cell.get("theta", math.nan))
            cell_imports = int(cell.get("imports") or -1)
            seed = int(cell.get("seed"))
        except (TypeError, ValueError):
            errors.append(f"{path}: malformed theta/imports/seed")
            continue
        if not _close(cell_theta, theta):
            continue
        if imports is not None and cell_imports != imports:
            continue
        if cell.get("arm_id") != arm_id:
            errors.append(f"{path}: unexpected arm {cell.get('arm_id')!r}")
            continue
        if seed in payloads:
            errors.append(f"{path}: duplicate seed {seed}")
            continue
        payloads[seed] = payload
    return payloads, errors


def _populations_dp(payloads: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        "all": payloads,
        "founder": [
            payload for payload in payloads
            if int((payload.get("seed_ring") or {}).get(
                "aboard_window_acquisitions",
            ) or 0) >= FOUNDER_MIN_ACQUISITIONS
        ],
        "takeoff": [
            payload for payload in payloads
            if int((payload.get("observables") or {}).get(
                "recorded_onsets",
            ) or 0) >= TAKEOFF_MIN_ONSETS
        ],
    }


def evaluate_h5(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """The blind DP total-infection comparison at the locked theta."""
    populations = _populations_dp(payloads)
    distributions = {
        name: _distribution(
            [float(payload["infections_total"]) for payload in members],
            H5_BAND,
        )
        for name, members in populations.items()
    }
    founder_median = distributions["founder"]["median"]
    passed = (
        founder_median is not None
        and H5_BAND[0] <= founder_median <= H5_BAND[1]
    )
    return {
        "anchor_id": "covid.H5",
        "verdict": "PASS" if passed else "FAIL",
        "primary_population": "founder",
        "pass_rule": "founder median infections_total inside [712, 960]",
        "target_point": 840.0,
        "band": list(H5_BAND),
        "distributions": distributions,
    }


def _positive_distribution(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    return _distribution([
        float((payload.get("observables") or {}).get("campaign_positives") or 0)
        for payload in payloads
    ])


H2_PRIMARY_DEFINITION = "never_symptomatic_through_day28"
H2_SPECIMEN_DAY = 20
H2_SECONDARY_DEFINITIONS = (
    "ever_symptomatic_by_specimen",
    "currently_symptomatic_at_specimen",
)


def _day20_positive_hosts(payload: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
    """Positive day-20 specimen rows grouped by the patient they came from."""
    hosts: dict[int, list[dict[str, Any]]] = {}
    for entry in payload.get("campaign_specimen_log") or []:
        if not entry.get("positive"):
            continue
        if int(entry.get("day", -1)) != H2_SPECIMEN_DAY:
            continue
        try:
            agent_id = int(entry["agent_id"])
        except (KeyError, TypeError, ValueError):
            continue
        hosts.setdefault(agent_id, []).append(entry)
    return hosts


def _h2_cell_counts(payload: dict[str, Any]) -> dict[str, int] | None:
    """Patient-level H2 symptom counts for one cell; None when undefined."""
    hosts = _day20_positive_hosts(payload)
    if not hosts:
        return None
    funnel_hosts = payload.get("funnel_hosts") or {}
    counts = {
        "positive_patients": 0,
        "missing_funnel_hosts": 0,
        "symptomatic_never_symptomatic_through_day28": 0,
        "symptomatic_ever_symptomatic_by_specimen": 0,
        "symptomatic_currently_symptomatic_at_specimen": 0,
    }
    for agent_id, entries in hosts.items():
        counts["positive_patients"] += 1
        if any(entry.get("ever_symptomatic_by_specimen") for entry in entries):
            counts["symptomatic_ever_symptomatic_by_specimen"] += 1
        if any(entry.get("currently_symptomatic_at_specimen") for entry in entries):
            counts["symptomatic_currently_symptomatic_at_specimen"] += 1
        funnel = funnel_hosts.get(str(agent_id))
        if not isinstance(funnel, dict) or "presented_day" not in funnel:
            counts["missing_funnel_hosts"] += 1
        elif funnel.get("presented_day") is not None:
            counts["symptomatic_never_symptomatic_through_day28"] += 1
    return counts


def _h2_definition_blocks(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    pooled = {
        "positive_patients": 0,
        "missing_funnel_hosts": 0,
        "symptomatic_never_symptomatic_through_day28": 0,
        "symptomatic_ever_symptomatic_by_specimen": 0,
        "symptomatic_currently_symptomatic_at_specimen": 0,
    }
    for payload in payloads:
        counts = _h2_cell_counts(payload)
        if counts is None:
            continue
        rows.append(counts)
        for key in pooled:
            pooled[key] += counts[key]
    blocks = {}
    for definition in (H2_PRIMARY_DEFINITION, *H2_SECONDARY_DEFINITIONS):
        symptomatic_key = f"symptomatic_{definition}"
        shares = [
            1.0 - row[symptomatic_key] / row["positive_patients"]
            for row in rows
        ]
        blocks[definition] = {
            "median_cell_share": quantile(shares, 0.5),
            "q05": quantile(shares, 0.05),
            "q95": quantile(shares, 0.95),
            "n_defined_cells": len(shares),
            "positive_patients": pooled["positive_patients"],
            "symptomatic_patients": pooled[symptomatic_key],
            "pooled_share": (
                1.0 - pooled[symptomatic_key] / pooled["positive_patients"]
                if pooled["positive_patients"] else None
            ),
        }
    blocks["definition_notes"] = {
        H2_PRIMARY_DEFINITION: (
            "patient-level; symptomatic iff funnel_hosts.presented_day is "
            "non-null anywhere in the full 28-day declared voyage"
        ),
        "missing_funnel_hosts": pooled["missing_funnel_hosts"],
        "specimen_day": H2_SPECIMEN_DAY,
    }
    return blocks


def _h2_block(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    blocks = _h2_definition_blocks(payloads)
    primary = blocks[H2_PRIMARY_DEFINITION]["median_cell_share"]
    passed = primary is not None and H2_BAND[0] <= primary <= H2_BAND[1]
    return {
        "anchor_id": "covid.H2",
        "verdict": "PASS" if passed else "FAIL",
        "primary_definition": H2_PRIMARY_DEFINITION,
        "pass_rule": "primary median cell asymptomatic share inside [0.7125, 0.9125]",
        "target_share": 0.8125,
        "band": list(H2_BAND),
        "definitions": blocks,
    }


def _takeoff(payload: dict[str, Any]) -> bool:
    return int((payload.get("observables") or {}).get("recorded_onsets") or 0) >= (
        TAKEOFF_MIN_ONSETS
    )


def _gm_populations(payloads: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        "all": payloads,
        "takeoff": [payload for payload in payloads if _takeoff(payload)],
        "ascertainment_conditioned": [
            payload for payload in payloads
            if payload.get("index_shedding_at_day0") is True
        ],
    }


def _h3_block(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    recorded = [
        float((payload.get("observables") or {}).get("recorded_onsets") or 0)
        / float(payload.get("aboard_total") or 1)
        for payload in payloads
    ]
    truth = [
        float(payload.get("infections_total") or 0)
        / max(1.0, float(payload.get("aboard_total") or 1) - 1.0)
        for payload in payloads
    ]
    median = quantile(recorded, 0.5)
    return {
        "anchor_id": "covid.H3",
        "role": "placement_diagnostic_only",
        "recorded_attack_share": _distribution(recorded),
        "truth_attack_share_secondary": _distribution(truth),
        "willebrand": {
            "median_attack_rate": WILLEBRAND_MEDIAN,
            "iqr_attack_rate": list(WILLEBRAND_IQR),
        },
        "placement": {
            "median_above_iqr_high": (
                median is not None and median > WILLEBRAND_IQR[1]
            ),
            "median_inside_iqr": (
                median is not None and WILLEBRAND_IQR[0] <= median <= WILLEBRAND_IQR[1]
            ),
            "median_below_iqr_low": (
                median is not None and median < WILLEBRAND_IQR[0]
            ),
        },
    }


def _gm_verdict(
    positive_stats: dict[str, Any], p_takeoff: float | None, h2_passed: bool,
) -> str:
    median = positive_stats["median"]
    if median is not None and median < H1_BAND[0]:
        return "under_fires"
    if p_takeoff is not None and p_takeoff < 0.5:
        return "under_fires"
    if median is not None and median > H1_BAND[1]:
        return "over_fires"
    h1_lands = (
        median is not None and H1_BAND[0] <= median <= H1_BAND[1]
        and positive_stats["q05"] is not None
        and positive_stats["q95"] is not None
        and positive_stats["q05"] <= H1_TARGET <= positive_stats["q95"]
    )
    if h1_lands and h2_passed:
        return "replays"
    return "mixed"


def evaluate_gm(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """The blind GM primary imports=1 comparison at the locked theta."""
    populations = _gm_populations(payloads)
    positive_all = _positive_distribution(populations["all"])
    p_takeoff = (
        len(populations["takeoff"]) / len(payloads) if payloads else None
    )
    h1_lands = (
        positive_all["median"] is not None
        and H1_BAND[0] <= positive_all["median"] <= H1_BAND[1]
        and positive_all["q05"] is not None
        and positive_all["q95"] is not None
        and positive_all["q05"] <= H1_TARGET <= positive_all["q95"]
    )
    h2 = _h2_block(payloads)
    ascertainment_true = sum(
        1 for payload in payloads if payload.get("index_shedding_at_day0") is True
    )
    result = {
        "n": len(payloads),
        "p_takeoff": p_takeoff,
        "takeoff_n": len(populations["takeoff"]),
        "index_shedding_at_day0_rate": (
            ascertainment_true / len(payloads) if payloads else None
        ),
        "covid_h1": {
            "anchor_id": "covid.H1",
            "verdict": "PASS" if h1_lands else "FAIL",
            "pass_rule": "median inside [64, 256] AND q05-q95 contains 128",
            "target_positives": H1_TARGET,
            "target_tested": 217,
            "target_share": 0.5899,
            "median_band": list(H1_BAND),
            "campaign_positive_distributions": {
                name: _positive_distribution(members)
                for name, members in populations.items()
            },
            "lands_h1": h1_lands,
        },
        "covid_h2": h2,
        "covid_h3": _h3_block(payloads),
    }
    result["gm_verdict"] = _gm_verdict(
        positive_all, p_takeoff, h2["verdict"] == "PASS",
    )
    result["verdict_rule_echo"] = {
        "replays": "lands_h1 AND primary H2 passes",
        "under_fires": "positive median <64 OR P(takeoff)<0.5",
        "over_fires": "positive median >256",
        "mixed": "all remaining outcomes",
    }
    return result


def _imports3_diagnostic(
    primary: dict[int, dict[str, Any]], diagnostic: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    paired = sorted(set(primary) & set(diagnostic))
    rescued = [
        seed for seed in paired
        if not _takeoff(primary[seed]) and _takeoff(diagnostic[seed])
    ]
    values = list(diagnostic.values())
    return {
        "role": "ignition_tail_diagnostic_only_never_overrides_primary",
        "n": len(values),
        "p_takeoff": (
            sum(1 for payload in values if _takeoff(payload)) / len(values)
            if values else None
        ),
        "campaign_positives": _positive_distribution(values),
        "paired_seeds": len(paired),
        "primary_fizzle_rescued_count": len(rescued),
        "primary_fizzle_rescued_seeds": rescued,
    }


def audit_gm_payloads(
    payloads: dict[int, dict[str, Any]], *, expected_imports: int,
    design_id: str,
) -> dict[str, list[str]]:
    """Audit the exact GM machinery echoes on every payload."""
    failures: dict[str, list[str]] = {}
    declared = {"hand_reservoir_mode": "hygiene_cycle"}
    for seed, payload in sorted(payloads.items()):
        theta = float((payload.get("cell") or {}).get("theta") or 0.0)
        found = _gm_audit.audit_cell(payload, declared, theta)
        delivery = payload.get("delivery") or {}
        runtime = payload.get("runtime_provenance") or {}
        if payload.get("design_id") != design_id:
            found.append("design_id mismatch")
        if int((payload.get("cell") or {}).get("imports") or -1) != expected_imports:
            found.append("cell imports mismatch")
        if delivery.get("presentation_draw_mode") != "once_per_course":
            found.append("presentation_draw_mode is not once_per_course")
        if not isinstance(delivery.get("caregiver"), dict):
            found.append("caregiver resolved block missing")
        if runtime.get("declared_num_epochs") != 672:
            found.append("declared_num_epochs is not 672")
        if runtime.get("full_declared_voyage") is not True:
            found.append("artifact is not a full declared voyage")
        positive_hosts = _day20_positive_hosts(payload)
        positive_rows = sum(len(entries) for entries in positive_hosts.values())
        if any(len(entries) != 1 for entries in positive_hosts.values()):
            found.append("duplicate positive day-20 specimens for one host")
        observed_positive = int(
            (payload.get("observables") or {}).get("campaign_positives") or 0
        )
        if positive_rows != observed_positive:
            found.append(
                "day-20 positive specimen rows do not match campaign_positives",
            )
        h2_counts = _h2_cell_counts(payload)
        if observed_positive and (
            h2_counts is None or h2_counts["missing_funnel_hosts"]
        ):
            found.append("positive day-20 host missing funnel presented_day echo")
        if found:
            failures[str(seed)] = found
    return failures


def main(argv: list[str] | None = None) -> int:
    warnings.warn(DEPRECATION_REASON, DeprecationWarning, stacklevel=2)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dp-cells-dir", type=Path, default=None)
    parser.add_argument("--gm-cells-dir", type=Path, required=True)
    parser.add_argument("--gm-imports3-cells-dir", type=Path, default=None)
    parser.add_argument("--design", default=str(_DESIGN))
    parser.add_argument("--imports3-design", default=str(_IMPORTS3_DESIGN))
    parser.add_argument("--theta", type=float, default=None)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    design = json.loads(design_path.read_text(encoding="utf-8"))
    design_locked = (design.get("theta_lock") or {}).get("theta")
    if (
        args.theta is not None and design_locked is not None
        and float(args.theta) != float(design_locked)
    ):
        raise SystemExit("--theta does not match the design theta_lock")
    locked = args.theta if design_locked is None else design_locked
    if locked is None:
        raise SystemExit("theta is locked neither in the design nor --theta")
    locked = float(locked)

    gm, gm_errors = _load_filtered_cells(
        args.gm_cells_dir, design_id=design["design_id"], theta=locked, imports=1,
    )
    if not args.allow_partial:
        missing = sorted(set(EXPECTED_GM_SEEDS) - set(gm))
        if missing:
            gm_errors.append(f"missing primary GM seeds {missing}")
    extra_gm = sorted(set(gm) - set(EXPECTED_GM_SEEDS))
    if extra_gm:
        gm_errors.append(f"primary GM seeds outside frozen cohort {extra_gm}")
    if gm_errors:
        raise SystemExit("GM cell loading failed:\n" + "\n".join(gm_errors))

    report: dict[str, Any] = {
        "status": "BLIND_OUT_OF_SAMPLE_READOUT",
        "theta_star": locked,
        "no_retuning": True,
        "gm_primary": evaluate_gm(list(gm.values())),
        "gm_primary_audit_failures": audit_gm_payloads(
            gm, expected_imports=1, design_id=design["design_id"],
        ),
    }
    if args.dp_cells_dir is not None:
        dp_design_id = "covid-dp-union-03"
        dp, dp_errors = _load_filtered_cells(
            args.dp_cells_dir, design_id=dp_design_id, theta=locked,
            imports=None, arm_id="union_niid",
        )
        if dp_errors:
            raise SystemExit("DP cell loading failed:\n" + "\n".join(dp_errors))
        dp_design = json.loads(_DP_DESIGN.read_text(encoding="utf-8"))
        expected_dp = {int(seed) for seed in dp_design["seed_values"]}
        extra_dp = sorted(set(dp) - expected_dp)
        missing_dp = sorted(expected_dp - set(dp))
        cohort_errors = []
        if extra_dp:
            cohort_errors.append(f"DP seeds outside frozen cohort {extra_dp}")
        if missing_dp and not args.allow_partial:
            cohort_errors.append(f"missing locked-theta DP seeds {missing_dp}")
        if cohort_errors:
            raise SystemExit("DP cell cohort incomplete:\n" + "\n".join(cohort_errors))
        report["covid_h5"] = evaluate_h5(list(dp.values()))
        report["dp_cells_at_locked_theta"] = len(dp)
    if args.gm_imports3_cells_dir is not None:
        imports3_path = Path(args.imports3_design)
        if not imports3_path.is_absolute():
            imports3_path = _REPO_ROOT / imports3_path
        imports3_design = json.loads(imports3_path.read_text(encoding="utf-8"))
        diag, diag_errors = _load_filtered_cells(
            args.gm_imports3_cells_dir, design_id=imports3_design["design_id"],
            theta=locked, imports=3,
        )
        if diag_errors:
            raise SystemExit(
                "GM imports3 cell loading failed:\n" + "\n".join(diag_errors),
            )
        extra_diag = sorted(set(diag) - set(EXPECTED_GM_SEEDS))
        missing_diag = sorted(set(EXPECTED_GM_SEEDS) - set(diag))
        diag_cohort_errors = []
        if extra_diag:
            diag_cohort_errors.append(
                f"imports3 seeds outside frozen cohort {extra_diag}",
            )
        if missing_diag and not args.allow_partial:
            diag_cohort_errors.append(f"missing imports3 GM seeds {missing_diag}")
        if diag_cohort_errors:
            raise SystemExit(
                "GM imports3 cohort incomplete:\n" + "\n".join(diag_cohort_errors),
            )
        report["gm_imports3_diagnostic"] = _imports3_diagnostic(gm, diag)
        report["gm_imports3_audit_failures"] = audit_gm_payloads(
            diag, expected_imports=3, design_id=imports3_design["design_id"],
        )

    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"WROTE {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
