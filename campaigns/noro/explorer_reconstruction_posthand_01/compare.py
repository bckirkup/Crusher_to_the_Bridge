#!/usr/bin/env python3
"""Seed-label comparison for the post-hand-correction Explorer canary.

Reads pre- and post-correction cell archives and evaluates only the criteria
predeclared in DESIGN.md: evaluable fraction, passenger/crew onset attack-rate
distributions, conditional peak/lag among evaluable cells, and reported/onset
capture ratios. It performs no selection beyond the declared seed labels and
never tunes inputs.
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from typing import Any

import sys

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from readout import ROLES, cell_metrics, quantile  # noqa: E402

MIN_CANARY_SEEDS = 20


def load_cells(results: Path) -> dict[int, dict[str, Any]]:
    """Seed -> cell metrics for one result directory."""
    cells: dict[int, dict[str, Any]] = {}
    for zip_path in sorted(results.rglob("*.zip")):
        with zipfile.ZipFile(zip_path) as archive:
            payload = json.loads(archive.read("summary.json"))
        metrics = cell_metrics(payload)
        seed = int(metrics["seed"])
        if seed in cells:
            raise SystemExit(f"duplicate seed {seed} under {results}")
        cells[seed] = metrics
    return cells


def capture_ratio_mode(cell: dict[str, Any]) -> str:
    """Return which population-matched numerator/denominator pair is available."""
    if (
        cell.get("reported_infirmary_excluding_declared") is not None
        and cell.get("latent_total_aboard_censored") is not None
    ):
        return "censored_infirmary_excluding_declared"
    return "legacy_reported_onboard_over_all_onsets"


def _legacy_capture_ratio(cell: dict[str, Any], role: str) -> float | None:
    """Legacy capture: onboard reported / all line-list onsets."""
    onsets = int(cell["onset_total"][role])
    onboard_rep = cell.get("reported_onboard_excluding_preboarding")
    reported = int(
        onboard_rep[role]
        if onboard_rep is not None
        else cell["reported_final"][role]
    )
    if onsets <= 0:
        return None
    return reported / onsets


def _censored_capture_ratio(cell: dict[str, Any], role: str) -> float | None:
    """Day-7 censored infirmary capture, excluding declared seeds."""
    onsets = int(cell["latent_total_aboard_censored"][role])
    reported = int(cell["reported_infirmary_excluding_declared"][role])
    if onsets <= 0:
        return None
    return reported / onsets


def capture_ratio(
    cell: dict[str, Any],
    role: str,
    *,
    mode: str | None = None,
) -> float | None:
    """Population-matched infirmary capture ratio (strictly <= 1.0).

    Fixes the ADV-042 3.0000 denominator bug where ``reported_final`` (which
    included declared boarding seeds and preboarding crew declarations) was
    divided by ``onset_total_aboard`` (which excluded declared seeds).

    - When Day-7 right-censored infirmary counts are present, divides
      ``reported_infirmary_excluding_declared[role]`` by
      ``latent_total_aboard_censored[role]`` (matched subset/superset).
    - On legacy archives lacking censored infirmary counts, divides
      ``reported_onboard_excluding_preboarding[role]`` (or ``reported_final``)
      by ``onset_total[role]`` (all line-list onsets including declared seeds).

    Pass ``mode`` to force one definition on both arms of a paired comparison.
    """
    chosen = capture_ratio_mode(cell) if mode is None else mode
    if chosen == "censored_infirmary_excluding_declared":
        if (
            cell.get("reported_infirmary_excluding_declared") is None
            or cell.get("latent_total_aboard_censored") is None
        ):
            return None
        return _censored_capture_ratio(cell, role)
    return _legacy_capture_ratio(cell, role)


def paired_capture_ratio_mode(
    pre: dict[int, dict[str, Any]], post: dict[int, dict[str, Any]],
) -> str:
    """Shared capture definition for a pre/post pair.

    Censored counts are used only when every paired cell carries them.
    Otherwise both arms use the shared legacy definition so a measurement
    change is not reported as a capture change.
    """
    cells = [pre[seed] for seed in pre] + [post[seed] for seed in post]
    if cells and all(
        capture_ratio_mode(cell) == "censored_infirmary_excluding_declared"
        for cell in cells
    ):
        return "censored_infirmary_excluding_declared"
    return "legacy_reported_onboard_over_all_onsets"


def interval(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "median": quantile(values, 0.5),
        "q05": quantile(values, 0.05),
        "q95": quantile(values, 0.95),
    }


def role_metrics(cells: list[dict[str, Any]]) -> dict[str, Any]:
    evaluable = [cell for cell in cells if cell["evaluable"]]
    out: dict[str, Any] = {}
    for role in ("passenger", "crew"):
        nonzero_capture = [
            ratio for ratio in (capture_ratio(cell, role) for cell in cells)
            if ratio is not None
        ]
        evaluable_capture = [
            ratio for ratio in (capture_ratio(cell, role) for cell in evaluable)
            if ratio is not None
        ]
        out[role] = {
            "onset_attack_rate_all_cells": interval([
                float(cell["onset_attack_rate"][role]) for cell in cells
            ]),
            "peak_day_evaluable": interval([
                float(cell["peak_day"][role]) for cell in evaluable
                if cell["peak_day"][role] is not None
            ]),
            "capture_ratio_nonzero_onset": interval(nonzero_capture),
            "capture_ratio_evaluable": interval(evaluable_capture),
        }
    return out


def arm_summary(cells_by_seed: dict[int, dict[str, Any]]) -> dict[str, Any]:
    cells = [cells_by_seed[seed] for seed in sorted(cells_by_seed)]
    evaluable = [cell for cell in cells if cell["evaluable"]]
    lags = [
        float(cell["lag_days"]) for cell in evaluable
        if cell["lag_days"] is not None
    ]
    modes = sorted({capture_ratio_mode(c) for c in cells})
    return {
        "cells": len(cells),
        "capture_ratio_modes": modes,
        "seeds": sorted(cells_by_seed),
        "evaluable_fraction": len(evaluable) / len(cells) if cells else None,
        "evaluable_seeds": sorted(cell["seed"] for cell in evaluable),
        "lag_days_evaluable": interval(lags),
        **role_metrics(cells),
    }


def paired_summary(
    pre: dict[int, dict[str, Any]], post: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    seeds = sorted(set(pre) & set(post)
)
    pairs = [(pre[seed], post[seed]) for seed in seeds]
    transitions = {
        "neither_evaluable": 0,
        "pre_only_evaluable": 0,
        "post_only_evaluable": 0,
        "both_evaluable": 0,
    }
    for before, after in pairs:
        key = (
            ("both" if before["evaluable"] else "neither")
            if before["evaluable"] == after["evaluable"]
            else ("post_only" if after["evaluable"] else "pre_only")
        ) + "_evaluable"
        transitions[key] += 1
    capture_mode = paired_capture_ratio_mode(pre, post)
    out: dict[str, Any] = {
        "paired_seed_labels": seeds,
        "pairs": len(pairs),
        "evaluable_transitions": transitions,
        "capture_ratio_mode": capture_mode,
    }
    for role in ROLES:
        out[role] = {
            "post_minus_pre_onset_attack_rate": interval([
                after["onset_attack_rate"][role] - before["onset_attack_rate"][role]
                for before, after in pairs
            ]),
            "post_minus_pre_capture_ratio_where_both_defined": interval([
                after_ratio - before_ratio
                for before, after in pairs
                if (before_ratio := capture_ratio(before, role, mode=capture_mode))
                is not None
                and (after_ratio := capture_ratio(after, role, mode=capture_mode))
                is not None
            ]),
        }
    return out


def build_comparison(
    pre: dict[int, dict[str, Any]], post: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "criterion": (
            "same seed labels 8105-8204; evaluable fraction; passenger/crew "
            "onset attack-rate distributions; conditional peak/lag among "
            "evaluable cells; reported/onset capture ratios; no post hoc selection"
        ),
        "canary_interpretation": (
            "20 seeds are a canary, not a distributional measurement"
            if len(post) < 100
            else "100/100 seed labels are the full predeclared tier measurement"
        ),
        "pre_correction": arm_summary(pre),
        "post_correction": arm_summary(post),
        "paired": paired_summary(pre, post),
    }


def fmt_interval(block: dict[str, Any], digits: int = 4) -> str:
    if block["n"] == 0:
        return "n/a"
    return (
        f"{block['median']:.{digits}f} "
        f"[{block['q05']:.{digits}f}, {block['q95']:.{digits}f}] "
        f"(n={block['n']})"
    )


def build_markdown(comparison: dict[str, Any]) -> str:
    pre = comparison["pre_correction"]
    post = comparison["post_correction"]
    lines = [
        "# Post-hand-correction Explorer seed-label comparison",
        "",
        comparison["canary_interpretation"] + ".",
        "",
        "| Arm | Cells | Evaluable | Pax onset AR | Crew onset AR | Pax capture, nonzero onset | Crew capture, nonzero onset |",
        "|---|---:|---:|---|---|---|---|",
    ]
    for label, arm in (("pre-correction", pre), ("post-correction", post)):
        lines.append(
            f"| {label} | {arm['cells']} | "
            f"{arm['evaluable_fraction']:.2%} | "
            f"{fmt_interval(arm['passenger']['onset_attack_rate_all_cells'])} | "
            f"{fmt_interval(arm['crew']['onset_attack_rate_all_cells'])} | "
            f"{fmt_interval(arm['passenger']['capture_ratio_nonzero_onset'])} | "
            f"{fmt_interval(arm['crew']['capture_ratio_nonzero_onset'])} |",
        )
    lines += [
        "",
        "Conditional timing is summarized only among evaluable cells; see `comparison.json` for peak-day and lag intervals. Paired differences use identical seed labels and are seed-label pairing, not common-random-number pairing.",
        (
            "Paired capture ratios use one shared definition on both arms "
            f"(`{comparison['paired']['capture_ratio_mode']}`). Arm-level "
            "capture columns may still report each arm's best available "
            "definition; censored post-correction capture is not differenced "
            "against a legacy pre-correction ratio."
        ),
    ]
    return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pre-results", type=Path,
        default=Path("out/noro/explorer_reconstruction_prehand_seedmatch"),
    )
    parser.add_argument(
        "--post-results", type=Path,
        default=Path("out/noro/explorer_reconstruction_posthand_01"),
    )
    parser.add_argument(
        "--out", type=Path,
        default=Path("telemetry_buffer/noro_explorer_reconstruction_posthand_01"),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pre = load_cells(args.pre_results)
    post = load_cells(args.post_results)
    if len(post) < MIN_CANARY_SEEDS:
        raise SystemExit(
            f"post-correction canary has {len(post)} cells; "
            f"{MIN_CANARY_SEEDS} required",
        )
    missing_pre = sorted(set(post) - set(pre))
    if missing_pre:
        raise SystemExit(f"pre-correction seed-label archives missing: {missing_pre}")
    comparison = build_comparison(
        {seed: pre[seed] for seed in sorted(set(pre) & set(post))},
        post,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "comparison.json").write_text(
        json.dumps(comparison, indent=1) + "\n", encoding="utf-8",
    )
    markdown = build_markdown(comparison)
    (args.out / "comparison.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
