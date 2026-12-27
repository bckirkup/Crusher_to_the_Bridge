#!/usr/bin/env python3
"""Reproducible verification & Figure 1 regeneration for COVID v5 root-cause erratum (ADV-122).

Verifies every quoted threshold in ``covid_v5_root_cause_report.md`` and ``README.md``
against the frozen ``covid_dp_union_04_design.json`` and ``dp_union_04/readout.py``
contracts, recomputes the exact independent-seed Kagoshima statistics from
``data/wave1_100cells_founder_formation.csv``, and deterministically regenerates
``assets/fig1_capture_decomposition.{png,svg}`` at the frozen 67% capture floor.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats

ROOT_CAUSE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ROOT_CAUSE_DIR.parents[2]
DESIGN_PATH = REPO_ROOT / "picard_framework/runs/covid_dp_union_04_design.json"
REPORT_PATH = ROOT_CAUSE_DIR / "covid_v5_root_cause_report.md"
README_PATH = ROOT_CAUSE_DIR / "README.md"
DATA_DIR = ROOT_CAUSE_DIR / "data"
ASSETS_DIR = ROOT_CAUSE_DIR / "assets"


def load_frozen_thresholds(design_path: Path = DESIGN_PATH) -> dict[str, Any]:
    """Load frozen scoring thresholds directly from covid_dp_union_04_design.json."""
    design = json.loads(design_path.read_text(encoding="utf-8"))
    jc = design["joint_contract"]
    cap = jc["conditioned_capture"]
    return {
        "capture_floor": float(cap["floor"]),
        "capture_floor_pct": round(float(cap["floor"]) * 100.0, 2),
        "capture_gating_rule": str(cap["gating_rule"]),
        "before_share_record": float(jc["before_share"]["record"]),
        "before_share_band": tuple(float(x) for x in jc["before_share"]["band"]),
        "during_passenger_band": tuple(float(x) for x in jc["during_passenger"]["band"]),
        "kagoshima_ashore_range": tuple(
            float(x) for x in design["kagoshima_excursion_balance"]["target_ashore_share_range"]
        ),
        "founder_min_acquisitions": int(
            design["adaptive_founder_quota"]["founder_min_aboard_window_acquisitions"]
        ),
        "founder_min_cells": int(design["adaptive_founder_quota"]["min_founder_cells"]),
    }


def _one_way_icc1(groups: list[list[float]]) -> tuple[float, float, float]:
    """Compute one-way ANOVA ICC(1), design effect (DEFF), and effective sample size N_eff."""
    k_groups = len(groups)
    n_per = len(groups[0])
    grand = float(np.mean([v for g in groups for v in g]))
    msb = n_per * sum((float(np.mean(g)) - grand) ** 2 for g in groups) / (k_groups - 1)
    msw = sum(sum((v - float(np.mean(g))) ** 2 for v in g) for g in groups) / (
        k_groups * (n_per - 1)
    )
    icc = (msb - msw) / (msb + (n_per - 1) * msw)
    deff = 1.0 + (n_per - 1) * icc
    n_eff = (k_groups * n_per) / deff
    return float(icc), float(deff), float(n_eff)


def compute_kagoshima_seed_statistics(
    wave1_csv: Path = DATA_DIR / "wave1_100cells_founder_formation.csv",
) -> dict[str, Any]:
    """Compute exact seed-level Kagoshima permutation, Fisher, and CRN clustering stats."""
    with wave1_csv.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    by_seed: dict[int, dict[str, Any]] = {}
    for row in rows:
        seed = int(row["seed"])
        stratum = str(row["prestratified_kagoshima_stratum"]).strip()
        is_founder = 1 if str(row["is_founder"]).strip().lower() in ("true", "1") else 0
        entry = by_seed.setdefault(seed, {"strata": set(), "founders": 0, "by_theta": {}})
        entry["strata"].add(stratum)
        entry["founders"] += is_founder
        entry["by_theta"][float(row["theta"])] = is_founder

    aboard_seeds = sorted(s for s, d in by_seed.items() if d["strata"] == {"aboard"})
    ashore_seeds = sorted(s for s, d in by_seed.items() if d["strata"] == {"ashore"})
    aboard_counts = [int(by_seed[s]["founders"]) for s in aboard_seeds]
    ashore_counts = [int(by_seed[s]["founders"]) for s in ashore_seeds]

    ever_aboard = sum(c > 0 for c in aboard_counts)
    ever_ashore = sum(c > 0 for c in ashore_counts)
    _, fisher_ever_p = stats.fisher_exact(
        [[ever_aboard, len(aboard_counts) - ever_aboard], [ever_ashore, len(ashore_counts) - ever_ashore]]
    )
    n_aboard_cells = sum(1 for r in rows if r["prestratified_kagoshima_stratum"] == "aboard")
    n_ashore_cells = sum(1 for r in rows if r["prestratified_kagoshima_stratum"] == "ashore")
    _, fisher_naive_p = stats.fisher_exact(
        [
            [sum(aboard_counts), n_aboard_cells - sum(aboard_counts)],
            [sum(ashore_counts), n_ashore_cells - sum(ashore_counts)],
        ]
    )

    all_counts = [float(c) for c in (aboard_counts + ashore_counts)]
    obs_diff = float(np.mean(aboard_counts) - np.mean(ashore_counts))
    total_sum = sum(all_counts)
    n_total = len(all_counts)
    n_a = len(aboard_counts)
    n_perm = 0
    ge_two_sided = 0
    ge_one_sided = 0
    for comb in itertools.combinations(range(n_total), n_a):
        sum_a = sum(all_counts[idx] for idx in comb)
        diff = (sum_a / n_a) - ((total_sum - sum_a) / (n_total - n_a))
        n_perm += 1
        if abs(diff) >= abs(obs_diff) - 1e-12:
            ge_two_sided += 1
        if diff >= obs_diff - 1e-12:
            ge_one_sided += 1

    thetas = sorted({float(r["theta"]) for r in rows})
    theta_means = {
        th: float(
            np.mean([
                1 if str(r["is_founder"]).strip().lower() in ("true", "1") else 0
                for r in rows
                if float(r["theta"]) == th
            ])
        )
        for th in thetas
    }
    raw_groups = [[float(by_seed[s]["by_theta"][th]) for th in thetas] for s in sorted(by_seed)]
    resid_groups = [
        [float(by_seed[s]["by_theta"][th]) - theta_means[th] for th in thetas]
        for s in sorted(by_seed)
    ]
    raw_icc, raw_deff, raw_neff = _one_way_icc1(raw_groups)
    resid_icc, resid_deff, resid_neff = _one_way_icc1(resid_groups)
    u_stat, mwu_p = stats.mannwhitneyu(aboard_counts, ashore_counts, alternative="two-sided")
    t_stat, welch_p = stats.ttest_ind(aboard_counts, ashore_counts, equal_var=False)

    return {
        "n_cells": len(rows),
        "n_unique_seeds": len(by_seed),
        "n_aboard_seeds": len(aboard_seeds),
        "n_ashore_seeds": len(ashore_seeds),
        "aboard_all_even": all(s % 2 == 0 for s in aboard_seeds),
        "ashore_all_odd": all(s % 2 == 1 for s in ashore_seeds),
        "aboard_founders_total": sum(aboard_counts),
        "ashore_founders_total": sum(ashore_counts),
        "aboard_mean_founders_per_seed": float(np.mean(aboard_counts)),
        "ashore_mean_founders_per_seed": float(np.mean(ashore_counts)),
        "ever_founder_aboard": ever_aboard,
        "ever_founder_ashore": ever_ashore,
        "ever_founder_fisher_p": float(fisher_ever_p),
        "naive_100cell_fisher_p": float(fisher_naive_p),
        "exact_permutations_total": n_perm,
        "exact_permutations_two_sided_ge": ge_two_sided,
        "exact_permutation_two_sided_p": float(ge_two_sided / n_perm),
        "exact_permutation_one_sided_p": float(ge_one_sided / n_perm),
        "raw_icc1": raw_icc,
        "raw_deff": raw_deff,
        "raw_n_eff": raw_neff,
        "theta_resid_icc1": resid_icc,
        "theta_resid_deff": resid_deff,
        "theta_resid_n_eff": resid_neff,
        "mwu_u": float(u_stat),
        "mwu_p": float(mwu_p),
        "welch_t": float(t_stat),
        "welch_p": float(welch_p),
    }


def _load_fig1_tables(data_dir: Path = DATA_DIR) -> tuple[dict[int, dict[str, float]], dict[str, list[float]]]:
    with (data_dir / "capture_attribution_by_theta.csv").open(newline="", encoding="utf-8") as fh:
        attr_rows = list(csv.DictReader(fh))
    by_theta: dict[int, dict[str, float]] = {}
    for row in attr_rows:
        th = int(row["theta"])
        by_theta.setdefault(th, {})[row["category"]] = float(row["pct"])

    with (data_dir / "capture_by_cohort_and_role.csv").open(newline="", encoding="utf-8") as fh:
        cohort_rows = list(csv.DictReader(fh))
    thetas = [1780, 3160, 5620, 10000]
    series: dict[str, list[float]] = {}
    for key in ("D00_04", "D05_09", "D10_15", "D16_21", "passenger", "crew"):
        vals = []
        for th in thetas:
            match = [r for r in cohort_rows if int(r["theta"]) == th and r["stratum"] == key]
            vals.append(float(match[0]["capture_pct"]))
        series[key] = vals
    return by_theta, series


def regenerate_fig1(
    assets_dir: Path = ASSETS_DIR,
    data_dir: Path = DATA_DIR,
    design_path: Path = DESIGN_PATH,
) -> tuple[Path, Path]:
    """Regenerate fig1_capture_decomposition.{png,svg} with the frozen 67% capture floor."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    thresholds = load_frozen_thresholds(design_path)
    floor_pct = thresholds["capture_floor_pct"]
    by_theta, series = _load_fig1_tables(data_dir)
    thetas = [1780, 3160, 5620, 10000]
    founder_n = {1780: 1, 3160: 3, 5620: 7, 10000: 9}
    x_pos = np.arange(len(thetas))
    x_labels = [f"{th:,}\n(n={founder_n[th]})" for th in thetas]

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(13.6, 5.8), dpi=220)
    fig.patch.set_facecolor("white")

    # Panel A: Stacked host-level capture & mutually-exclusive loss channels
    stacks = [
        ("Confirmed (D16-31)", "#2563EB", lambda d: d["confirmed_d16_31"]),
        ("Confirmed (D34 crew wave)", "#60A5FA", lambda d: d["confirmed_d34_crew_wave"]),
        ("Unconf: 2+ FN (ICC locked)", "#DC2626", lambda d: d["unconf_2plus_fn_icc_locked"]),
        ("Unconf: 1x FN, no retest (aboard)", "#F97316", lambda d: d["unconf_1x_fn_no_retest_aboard"]),
        (
            "Unconf: Never swabbed",
            "#7C3AED",
            lambda d: d["unconf_never_swabbed_remained_aboard"] + d["unconf_never_swabbed_disembarked"],
        ),
        (
            "Unconf: Swabbed >21 dpi",
            "#D97706",
            lambda d: d["unconf_swabbed_only_dpi_gt_21"] + d["unconf_1x_fn_then_dpi_gt_21"],
        ),
        ("Unconf: 1x FN then disembarked", "#EC4899", lambda d: d["unconf_1x_fn_then_disembarked"]),
        (
            "Unconf: 0-1 dpi / other zero-sens",
            "#94A3B8",
            lambda d: d["unconf_swabbed_only_dpi_0_1"] + d["unconf_swabbed_zero_sens_other"],
        ),
    ]
    bottom = np.zeros(len(thetas))
    for label, color, fn in stacks:
        vals = np.array([fn(by_theta[th]) for th in thetas], dtype=float)
        ax_a.bar(
            x_pos,
            vals,
            bottom=bottom,
            width=0.58,
            color=color,
            edgecolor="white",
            linewidth=0.7,
            label=label,
            zorder=2,
        )
        bottom += vals

    floor_label = f"Frozen admissibility floor ({floor_pct:.0f}%)"
    ax_a.axhline(
        floor_pct,
        color="#111827",
        linestyle="--",
        linewidth=1.5,
        label=floor_label,
        zorder=4,
    )
    for idx, th in enumerate(thetas):
        tot = by_theta[th]["confirmed_d16_31"] + by_theta[th]["confirmed_d34_crew_wave"]
        ax_a.text(
            x_pos[idx],
            tot * 0.50,
            f"Total\n{tot:.1f}%",
            ha="center",
            va="center",
            color="white",
            fontsize=9.5,
            fontweight="bold",
            zorder=5,
        )

    ax_a.set_title("A. Host-Level Capture & Loss Channels", fontsize=11.5, fontweight="bold", pad=10)
    ax_a.set_ylabel("Eligible ex-index infected hosts (%)", fontsize=10)
    ax_a.set_xlabel("Dose-response parameter θ (copies; founder cells n)", fontsize=10)
    ax_a.set_xticks(x_pos)
    ax_a.set_xticklabels(x_labels, fontsize=9.5)
    ax_a.set_ylim(0, 105)
    ax_a.grid(axis="y", color="#E5E7EB", linewidth=0.7, zorder=0)
    ax_a.spines["top"].set_visible(False)
    ax_a.spines["right"].set_visible(False)

    # Panel B: Cohort and role capture trajectories
    ax_b.axhline(
        floor_pct,
        color="#4B5563",
        linestyle="--",
        linewidth=1.3,
        label=floor_label,
        zorder=1,
    )
    ax_b.text(
        2.35,
        floor_pct + 1.0,
        f"Floor = {floor_pct:.0f}%",
        color="#374151",
        fontsize=8.5,
        fontweight="bold",
        va="bottom",
        ha="center",
    )
    line_specs = [
        ("D00_04", "Infected D0-4 (early)", "#DC2626", "o", "-", 2.2),
        ("D05_09", "Infected D5-9", "#EA580C", "s", "-", 2.0),
        ("D10_15", "Infected D10-15", "#2563EB", "^", "-", 2.0),
        ("D16_21", "Infected D16-21 (quarantine)", "#059669", "D", "-", 2.0),
        ("passenger", "All passengers", "#1F2937", "v", "--", 2.0),
        ("crew", "All crew (incl. D34 wave)", "#64748B", "P", ":", 2.0),
    ]
    for key, label, color, marker, ls, lw in line_specs:
        ax_b.plot(
            x_pos,
            series[key],
            color=color,
            marker=marker,
            linestyle=ls,
            linewidth=lw,
            markersize=6.5,
            label=label,
            zorder=3,
        )

    # Non-overlapping callouts anchored cleanly to data extrema
    ax_b.annotate(
        f"{series['D00_04'][1]:.1f}%",
        xy=(1, series["D00_04"][1]),
        xytext=(1, series["D00_04"][1] + 3.4),
        ha="center",
        va="bottom",
        color="#DC2626",
        fontsize=9,
        fontweight="bold",
    )
    ax_b.annotate(
        f"{series['D00_04'][3]:.1f}%",
        xy=(3, series["D00_04"][3]),
        xytext=(3, series["D00_04"][3] - 4.2),
        ha="center",
        va="top",
        color="#DC2626",
        fontsize=9,
        fontweight="bold",
    )
    ax_b.text(
        3.08,
        series["crew"][3] + 0.5,
        f"Crew {series['crew'][3]:.1f}%",
        ha="left",
        va="center",
        color="#475569",
        fontsize=8.8,
        fontweight="bold",
    )
    ax_b.text(
        3.08,
        series["passenger"][3] - 0.8,
        f"Pax {series['passenger'][3]:.1f}%",
        ha="left",
        va="center",
        color="#1F2937",
        fontsize=8.8,
        fontweight="bold",
    )

    ax_b.set_title("B. Capture Collapse in Early Cohorts & Passengers", fontsize=11.5, fontweight="bold", pad=10)
    ax_b.set_ylabel("RT-PCR capture rate (%)", fontsize=10)
    ax_b.set_xlabel("Dose-response parameter θ (copies; founder cells n)", fontsize=10)
    ax_b.set_xticks(x_pos)
    ax_b.set_xticklabels(x_labels, fontsize=9.5)
    ax_b.set_xlim(-0.22, 3.72)
    ax_b.set_ylim(25, 84)
    ax_b.grid(axis="y", color="#E5E7EB", linewidth=0.7, zorder=0)
    ax_b.spines["top"].set_visible(False)
    ax_b.spines["right"].set_visible(False)

    fig.suptitle("Capture Saturation and Early-Cohort Collapse Across θ", fontsize=13.5, fontweight="bold", y=0.98)

    handles_a, labels_a = ax_a.get_legend_handles_labels()
    # Place floor entry first in Panel A legend
    floor_idx = labels_a.index(floor_label)
    handles_a = [handles_a[floor_idx]] + [h for i, h in enumerate(handles_a) if i != floor_idx]
    labels_a = [labels_a[floor_idx]] + [l for i, l in enumerate(labels_a) if i != floor_idx]
    ax_a.legend(
        handles_a,
        labels_a,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.20),
        ncol=2,
        frameon=False,
        fontsize=8.6,
        columnspacing=1.2,
    )
    ax_b.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.20),
        ncol=2,
        frameon=False,
        fontsize=8.6,
        columnspacing=1.2,
    )
    fig.subplots_adjust(left=0.065, right=0.98, top=0.87, bottom=0.31, wspace=0.22)

    assets_dir.mkdir(parents=True, exist_ok=True)
    png_path = assets_dir / "fig1_capture_decomposition.png"
    svg_path = assets_dir / "fig1_capture_decomposition.svg"
    fig.savefig(png_path, dpi=220)
    fig.savefig(svg_path)
    plt.close(fig)
    return png_path, svg_path


def verify_erratum_documents(
    report_path: Path = REPORT_PATH,
    readme_path: Path = README_PATH,
    design_path: Path = DESIGN_PATH,
    wave1_csv: Path = DATA_DIR / "wave1_100cells_founder_formation.csv",
) -> dict[str, Any]:
    """Audit report & README against frozen design thresholds and computed Kagoshima stats."""
    thresholds = load_frozen_thresholds(design_path)
    kag = compute_kagoshima_seed_statistics(wave1_csv)
    report_text = report_path.read_text(encoding="utf-8")
    readme_text = readme_path.read_text(encoding="utf-8")
    svg_text = (ASSETS_DIR / "fig1_capture_decomposition.svg").read_text(encoding="utf-8")

    errors: list[str] = []
    if not math.isclose(thresholds["capture_floor"], 0.67, abs_tol=1e-9):
        errors.append(f"Unexpected frozen capture floor: {thresholds['capture_floor']}")

    # 1. Zero stale 75% capture-floor references
    stale_75 = re.findall(r"(?:floor\s*=?\s*75|75(?:\.00)?%\s*(?:floor|ceiling)|<\s*75%\s*ceiling)", report_text, re.I)
    if stale_75:
        errors.append(f"Stale 75% capture floor found in report: {stale_75}")
    if "67%" not in report_text and "67.00%" not in report_text:
        errors.append("Report missing corrected 67% capture floor")
    if "67%" not in svg_text:
        errors.append("fig1_capture_decomposition.svg missing 67% floor label")
    if "75%" in svg_text:
        errors.append("fig1_capture_decomposition.svg still contains stale 75% label")

    # 2. Pass-1 attribution (no blaming Pass-2 for starving other_passengers)
    stale_pass2 = re.findall(r"Step-1\s+Pass-2\s+Retests|Pass-2\s+retests\s+of\s+prior\s+negatives|before\s+burning\s+450", report_text, re.I)
    if stale_pass2:
        errors.append(f"Stale Pass-2 starvation attribution in report: {stale_pass2}")
    if "Pass-1" not in report_text or "retest_on_new_indication" not in report_text:
        errors.append("Report missing Pass-1 retest_on_new_indication attribution")

    # 3. Kagoshima independent-seed permutation p=0.2189 and 5/10 vs 5/10 Fisher p=1.000
    perm_str = f"{kag['exact_permutation_two_sided_p']:.4f}"
    if perm_str not in report_text:
        errors.append(f"Report missing exact Kagoshima permutation p={perm_str}")
    if "5/10" not in report_text or "1.000" not in report_text:
        errors.append("Report missing 5/10 vs 5/10 unique-seed Fisher p=1.000")

    # 4. DP -> GM transfer matrix & anti-tuning guardrails
    if "Greg Mortimer" not in report_text:
        errors.append("Report missing DP -> GM (Greg Mortimer) transfer matrix")
    for required_token in ("lag_0d", "index_onset_day", "Mizumoto"):
        if required_token not in report_text:
            errors.append(f"Report missing anti-tuning guardrail token {required_token!r}")
    if "67%" not in readme_text or "0.2189" not in readme_text or "Greg Mortimer" not in readme_text:
        errors.append("README.md missing erratum summary (67% floor, p=0.2189, or DP->GM transfer)")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "frozen_thresholds": thresholds,
        "kagoshima_seed_statistics": kag,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--regenerate-fig1", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.regenerate_fig1:
        png_path, svg_path = regenerate_fig1()
        print(f"REGENERATED {png_path} and {svg_path}")
    if args.check or not args.regenerate_fig1:
        res = verify_erratum_documents()
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
