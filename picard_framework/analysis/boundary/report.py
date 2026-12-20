"""Narrative report for boundary decision-model runs."""

from __future__ import annotations

import math
import os
from typing import Any

from picard_framework.analysis._io import allowed_roots, ensure_out_dir
from picard_framework.analysis.boundary.screening import (
    P3_MAX_FP_PER_TP,
    evaluate_p3_disqualification,
)
from simulation_utils.calibration_status import (
    RESEARCH_ONLY_BANNER,
    SYNTHETIC_FIXTURE_BANNER,
    active_git_sha,
    check_baseline_not_withdrawn,
    extract_calibration_status,
)
from simulation_utils.paths import validated_open


def _fmt(x: Any, digits: int = 4) -> str:
    if x is None:
        return "—"
    try:
        return f"{float(x):.{digits}g}"
    except (TypeError, ValueError):
        return str(x)


def _fmt_interval(lo: Any, hi: Any, digits: int = 4) -> str:
    if lo is None or hi is None:
        return "—"
    return f"{_fmt(lo, digits)}–{_fmt(hi, digits)}"


def _assert_report_inputs_not_withdrawn(
    rows: list[dict[str, Any]],
    meta: dict[str, Any],
    *,
    allow_withdrawn: bool,
) -> None:
    check_baseline_not_withdrawn(
        meta,
        context="boundary report metadata",
        allow_withdrawn=allow_withdrawn,
    )
    for row in rows:
        sid = row.get("scenario_id", "<unnamed>")
        check_baseline_not_withdrawn(
            row,
            context=f"boundary report scenario {sid}",
            allow_withdrawn=allow_withdrawn,
        )


def _is_synthetic_run(meta: dict[str, Any], cal_status: str) -> bool:
    surface_source = str(meta.get("surface_source") or "")
    provenance = meta.get("provenance") if isinstance(meta.get("provenance"), dict) else {}
    return (
        surface_source.startswith("fixture:")
        or cal_status == "synthetic_fixture"
        or bool(provenance.get("synthetic_fixture"))
    )


def _p3_gate_label(policy: str, row: dict[str, Any]) -> str:
    """Resolve P3 disqualification label without substituting zero for missing legacy counts."""
    if policy != "P3":
        return "n/a"
    disq: bool | None = row.get("p3_disqualified")
    if disq is None:
        saved_ratio = row.get("false_positives_per_true_positive")
        if saved_ratio is not None:
            try:
                ratio_val = float(saved_ratio)
            except (TypeError, ValueError):
                ratio_val = float("nan")
            if not math.isnan(ratio_val):
                disq = ratio_val > P3_MAX_FP_PER_TP
        elif row.get("expected_n_fp") is not None and row.get("expected_n_tp") is not None:
            disq, _ = evaluate_p3_disqualification(
                policy,
                float(row["expected_n_fp"]),
                float(row["expected_n_tp"]),
            )
    if disq is True:
        return "DISQUALIFIED (FP/TP>10)"
    if disq is False:
        return "PASS"
    return "UNKNOWN (recompute required)"


def _role_equity_section(rows: list[dict[str, Any]]) -> list[str]:
    """Render role-stratified FP/PPV equity table and P3 disqualification flags (ADV-026)."""
    lines = [
        "",
        "## Role-Stratified False-Positive Equity, PPV & P3 Disqualification (`ADV-026`)",
        "",
        "Unconfirmed wearable-only boarding denial (**P3**) is **disqualified** whenever",
        "false positives exceed 10 per true positive (`FP/TP > 10`). Exploratory economic",
        "scenarios do not model crew wage-loss coercion under maritime employment contracts,",
        "informed consent/opt-out rights, or optical-sensor skin-tone/age specificity",
        "disparities (`Sp_w_crew` sensitivity); see `docs/preboarding_wearable_decision_model_spec.md`.",
        "",
        "| scenario_id | policy | π_inf | E[FP_pax] | E[FP_crew] | PPV | PPV_pax | PPV_crew | FP/TP | P3 gate |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        policy = str(r.get("policy") or "")
        p3_label = _p3_gate_label(policy, r)
        lines.append(
            "| {sid} | {pol} | {pi} | {fp_p} | {fp_c} | {ppv} | {ppv_p} | {ppv_c} | {fptp} | {gate} |".format(
                sid=r.get("scenario_id"),
                pol=policy,
                pi=_fmt(r.get("pi_inf")),
                fp_p=_fmt(r.get("expected_n_fp_pax")),
                fp_c=_fmt(r.get("expected_n_fp_crew")),
                ppv=_fmt(r.get("ppv")),
                ppv_p=_fmt(r.get("ppv_pax")),
                ppv_c=_fmt(r.get("ppv_crew")),
                fptp=_fmt(r.get("false_positives_per_true_positive")),
                gate=p3_label,
            )
        )
    return lines


def write_report(
    out_dir: str,
    rows: list[dict[str, Any]],
    *,
    meta: dict[str, Any] | None = None,
    figure_paths: list[str] | None = None,
    allow_withdrawn: bool = False,
) -> str:
    """Write report.md summarizing policy comparison.

    Fails closed with :class:`WithdrawnBaselineError` if *meta* or any row in
    *rows* references a withdrawn calibration/baseline (ADV-025). Always embeds
    the ADV-049 research-only banner, active commit SHA, calibration status,
    synthetic-fixture disclosure (when applicable), and Monte Carlo quantiles.
    """
    meta = meta or {}
    _assert_report_inputs_not_withdrawn(rows, meta, allow_withdrawn=allow_withdrawn)

    cal_status = extract_calibration_status(meta)
    git_sha = str(meta.get("git_sha") or active_git_sha())
    synthetic = _is_synthetic_run(meta, cal_status)

    out = ensure_out_dir(out_dir)
    path = os.path.join(out, "report.md")
    lines: list[str] = [
        "# Pre-Boarding Wearable Decision Model Report",
        "",
        f"> **{RESEARCH_ONLY_BANNER}**",
        "",
    ]
    if synthetic:
        lines.extend([
            f"> **{SYNTHETIC_FIXTURE_BANNER}**",
            "",
        ])

    lines.extend([
        "This ancillary analysis estimates ROI of voluntary pre-boarding wearable",
        "data sharing. Mid-voyage wearables add little once VSP response exists;",
        "pre-boarding value comes from preventing infectious introductions.",
        "",
        "## Run metadata",
        "",
        f"- Scenarios completed: {meta.get('n_completed', len(rows))}",
        f"- Monte Carlo draws per scenario: {meta.get('n_mc', '—')}",
        f"- Seed: {meta.get('seed', '—')}",
        f"- Outbreak surface: `{meta.get('surface_source', '—')}`",
        f"- Calibration status: `{cal_status}`",
        f"- Economic cost basis: `{meta.get('economic_basis', 'ROM_unanchored')}` (rough-order-of-magnitude proxies; not audited commercial accounting)",
        f"- Active commit SHA: `{git_sha}`",
        "",
        "## Policy comparison (means and Monte Carlo 5th–95th percentiles)",
        "",
        "| scenario_id | policy | π_inf | E[K_board] | P(VSP) | E[cost] | Cost p05–p95 | VoI/pax |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for r in rows:
        lines.append(
            "| {sid} | {pol} | {pi} | {kb} | {pv} | {cost} | {qcost} | {voi} |".format(
                sid=r.get("scenario_id"),
                pol=r.get("policy"),
                pi=_fmt(r.get("pi_inf")),
                kb=_fmt(r.get("expected_K_board")),
                pv=_fmt(r.get("expected_P_trigger")),
                cost=_fmt(r.get("expected_total_cost"), 6),
                qcost=_fmt_interval(r.get("total_cost_p05"), r.get("total_cost_p95"), 6),
                voi=_fmt(r.get("value_of_information_per_pax")),
            )
        )

    lines.extend(_role_equity_section(rows))
    lines.extend([
        "",
        "## Interpretation",
        "",
        "- Compare **P2/P3/P4/P5** against **P0** on expected cost and P(VSP).",
        "- Positive VoI per passenger indicates the policy beats no pre-boarding sharing.",
        "- False-positive burden matters: see `false_positives_per_vsp_avoided`.",
        "- Uncertainty intervals show Monte Carlo 5th–95th percentiles (`total_cost_p05`–`total_cost_p95`).",
        "",
    ])
    if figure_paths:
        lines.append("## Figures")
        lines.append("")
        for fp in figure_paths:
            rel = os.path.relpath(fp, out)
            lines.append(f"- `{rel}`")
        lines.append("")

    text = "\n".join(lines)
    with validated_open(path, "w", allowed_roots=allowed_roots(), encoding="utf-8") as fh:
        fh.write(text)
    return path
