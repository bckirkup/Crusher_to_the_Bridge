#!/usr/bin/env python3
"""Additive zero-sim re-reduction of archived Option A v1 and v2 receipts (ADV-144/146).

Reads the committed historical ``full_production_summary.csv`` and
``full_production_reduction.json`` receipts strictly read-only (leaving every
pre-existing ``valid: false`` receipt file bit-identical) and evaluates them
under the repaired Gate A-1 (strict passenger >= 3% VSP posting, ``+inf``
bootstrap retention, 5-hull complement parity) and Gate A-2 (jointly binding
conditional + unconditional ``FOOD-1-OPTION-A`` contract) estimators.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    evaluate_food_posting_by_conditioning,
    is_crew_only_vsp_posting,
    is_strict_vsp_passenger_posted,
    sanitize_json_value,
)
from simulation_utils.paths import (  # noqa: E402
    prepare_output_directory,
    validated_open,
)
from simulation_utils.platform_complement import declared_complement  # noqa: E402

SCHEMA_VERSION = "crusher/noro-option-a-zero-sim-rereduction/v1"
DEFAULT_OUTPUT_PATH = (
    REPO_ROOT
    / "docs"
    / "norovirus"
    / "regime1_option_a_adv144_adv146_repaired_zero_sim_rereduction.json"
)
CAMPAIGN_SPECS: tuple[tuple[str, str], ...] = (
    ("v1", "campaigns/noro/regime1_option_a_renewal_v1"),
    ("v2", "campaigns/noro/regime1_option_a_renewal_v2"),
)

_BOOL_COLS = frozenset({
    "food_receipt_conditioned",
    "boarding_enabled",
    "sanitary_exit_hand_wash",
    "vsp_posted",
    "route_parity_ok",
    "day5_cabinmate_or_scored",
    "recon_ok",
})
_INT_COLS = frozenset({
    "seed",
    "num_epochs",
    "cumulative_gi_noise_misclassifications",
    "n_pax",
    "n_crew",
    "ever_infected",
    "ever_ill",
    "reported_total",
    "reported_pax",
    "reported_crew",
    "age_eligible_count",
    "age_ineligible_reported_count",
    "caregiver_expedited_reports",
    "food3_lots_minted",
    "food3_servings_served",
    "food3_primary_food_onsets",
    "food3_day0_2_food_onsets",
    "food3_secondary_nonfood_onsets",
    "day3_6_fomite_flush_events",
    "food_handler_infections",
    "route_parity_dropped_events",
    "route_count_food",
    "route_count_fomite",
    "route_count_flush_aerosol",
    "route_count_hvac_airborne",
    "route_count_direct_contact",
    "route_count_caregiver",
    "route_count_aerosol",
    "route_count_droplet",
    "route_count_emesis_aerosol",
    "route_count_environmental_source",
    "route_count_other",
    "vsp_731_violations",
})
_FLOAT_COLS = frozenset({
    "gi_specificity",
    "flush_aerosol_fraction",
    "prevalence_scale",
    "pax_reported_ar",
    "crew_reported_ar",
    "a3_runtime",
    "a5_posted",
    "a3_1_pre_censoring_age_reportable",
    "a3_1_uncensored_all_symptomatic",
    "a3_2_onboard_right_censored",
    "a3_2_onboard_age_reportable",
    "food3_day0_2_food_share",
    "food3_secondary_per_primary_ratio",
    "wall_clock_s",
})


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_csv_cell(key: str, raw: str) -> Any:
    val = raw.strip()
    if key in _BOOL_COLS:
        return val.lower() == "true"
    if val in ("", "None", "none", "null"):
        return None
    if key in _INT_COLS:
        return int(float(val))
    if key in _FLOAT_COLS:
        return float(val)
    return val


def load_summary_csv_rows(csv_path: Path) -> list[dict[str, Any]]:
    """Read archived ``full_production_summary.csv`` into typed row dicts."""
    rows: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        for raw_row in csv.DictReader(fh):
            rows.append({k: _parse_csv_cell(k, v) for k, v in raw_row.items()})
    return rows


def _load_campaign_module(campaign_dir: Path, filename: str, mod_name: str) -> Any:
    saved_path = list(sys.path)
    saved_runtime = sys.modules.pop("_runtime", None)
    try:
        sys.path.insert(0, str(campaign_dir))
        spec = importlib.util.spec_from_file_location(mod_name, campaign_dir / filename)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"unable to load {campaign_dir / filename}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("_runtime", None)
        if saved_runtime is not None:
            sys.modules["_runtime"] = saved_runtime


def audit_design_complement_parity(design_mod: Any) -> dict[str, Any]:
    """Compare all 5 declared hulls in ``design.py`` to ``declared_complement()``."""
    per_hull: dict[str, dict[str, int]] = {}
    max_pax_err = 0
    max_crew_err = 0
    for hull in design_mod.HULLS:
        pid = str(hull["platform_id"])
        decl_pax, decl_crew = declared_complement(pid)
        obs_pax = int(hull["passengers"])
        obs_crew = int(hull["crew"])
        pax_err = abs(obs_pax - decl_pax)
        crew_err = abs(obs_crew - decl_crew)
        max_pax_err = max(max_pax_err, pax_err)
        max_crew_err = max(max_crew_err, crew_err)
        per_hull[pid] = {
            "design_passengers": obs_pax,
            "declared_passengers": decl_pax,
            "pax_complement_parity_err": pax_err,
            "design_crew": obs_crew,
            "declared_crew": decl_crew,
            "crew_complement_parity_err": crew_err,
        }
    return {
        "hulls_checked": len(per_hull),
        "pax_complement_parity_err": max_pax_err,
        "crew_complement_parity_err": max_crew_err,
        "per_hull": per_hull,
    }


def _row_audit_entry(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": row.get("run_id"),
        "cohort_type": row.get("cohort_type"),
        "hull_label": row.get("hull_label"),
        "stratum": row.get("stratum"),
        "seed": row.get("seed"),
        "n_pax": row.get("n_pax"),
        "n_crew": row.get("n_crew"),
        "reported_pax": row.get("reported_pax"),
        "reported_crew": row.get("reported_crew"),
        "pax_reported_ar": row.get("pax_reported_ar"),
        "crew_reported_ar": row.get("crew_reported_ar"),
    }


def _extract_pre_repair_summary(pre_eval: dict[str, Any]) -> dict[str, Any]:
    rb = pre_eval["renewal_boarding"]
    iw = rb["importance_weighted_a5_posted"]
    food = pre_eval["food_option_a"]["option_a_contract"]
    return {
        "renewal_a5_posted": iw.get("a5_posted"),
        "renewal_posted_pax_ar": iw.get("posted_pax_ar"),
        "renewal_posted_crew_ar": iw.get("posted_crew_ar"),
        "renewal_bootstrap_ci_95": iw.get("bootstrap_ci_95"),
        "renewal_per_hull_a5_posted": {
            h: info.get("a5_posted") for h, info in sorted(iw.get("per_hull", {}).items())
        },
        "food_option_a_pass": food.get("pass"),
        "food_option_a_unconditional_posting_mean": food.get("unconditional_posting_mean"),
        "food_option_a_day0_2_food_share": food.get("day0_2_food_share"),
    }


def rereduce_campaign(
    label: str,
    rel_dir: str,
    *,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    """Run read-only additive re-reduction for one archived Option A campaign."""
    campaign_dir = REPO_ROOT / rel_dir
    receipts_dir = campaign_dir / "receipts"
    summary_csv = receipts_dir / "full_production_summary.csv"
    pre_reduction_json = receipts_dir / "full_production_reduction.json"
    pre_validation_json = receipts_dir / "full_production_validation.json"

    rows = load_summary_csv_rows(summary_csv)
    pre_reduction = json.loads(pre_reduction_json.read_text(encoding="utf-8"))
    pre_validation = json.loads(pre_validation_json.read_text(encoding="utf-8"))

    design_mod = _load_campaign_module(campaign_dir, "design.py", f"_rereduce_{label}_design")
    reduce_mod = _load_campaign_module(campaign_dir, "reduce.py", f"_rereduce_{label}_reduce")

    parity_checks = [
        {
            "parity_ok": bool(row.get("route_parity_ok")),
            "dropped_events": int(row.get("route_parity_dropped_events") or 0),
        }
        for row in rows
    ]
    food_report = reduce_mod.build_food_option_a_report(
        rows, parity_checks, allow_short_epochs=False,
    )
    renewal_report = reduce_mod.build_renewal_boarding_report(
        rows, [], n_bootstrap=n_bootstrap,
    )
    active_food_rows = [
        r for r in rows if str(r.get("cohort_type") or "") == "food_only_receipt_conditioned"
    ]
    legacy_food = evaluate_food_posting_by_conditioning(active_food_rows)

    renewal_active_rows = [
        r for r in rows if str(r.get("cohort_type") or "") == "renewal_boarding_primary"
    ]
    renewal_leaks = [
        _row_audit_entry(r) for r in renewal_active_rows if is_crew_only_vsp_posting(r)
    ]
    renewal_zero_crew_strict = [
        _row_audit_entry(r)
        for r in renewal_active_rows
        if is_strict_vsp_passenger_posted(r) and int(r.get("reported_crew") or 0) == 0
    ]
    food_leaks = [
        _row_audit_entry(r) for r in active_food_rows if is_crew_only_vsp_posting(r)
    ]
    historical_classic_pax = sorted({
        int(r["n_pax"])
        for r in rows
        if str(r.get("hull_label") or "") == "classic_cruise_1900"
    })
    iw_repaired = renewal_report["importance_weighted_a5_posted"]
    contract_repaired = food_report["option_a_contract"]

    return {
        "campaign_id": design_mod.CAMPAIGN_ID,
        "campaign_dir": rel_dir,
        "archived_receipt_provenance": {
            "full_production_summary_csv": str(summary_csv.relative_to(REPO_ROOT)),
            "full_production_summary_csv_sha256": _sha256_file(summary_csv),
            "full_production_reduction_json": str(pre_reduction_json.relative_to(REPO_ROOT)),
            "full_production_reduction_json_sha256": _sha256_file(pre_reduction_json),
            "full_production_validation_json": str(pre_validation_json.relative_to(REPO_ROOT)),
            "full_production_validation_json_sha256": _sha256_file(pre_validation_json),
            "archived_validation_valid": bool(pre_validation.get("valid")),
            "archived_validation_errors": list(pre_validation.get("errors") or []),
            "archived_receipt_files_modified": False,
            "rows_loaded": len(rows),
            "historical_executed_classic_cruise_1900_n_pax": historical_classic_pax,
        },
        "design_complement_parity": audit_design_complement_parity(design_mod),
        "pre_repair_archived_summary": _extract_pre_repair_summary(pre_reduction["evaluation"]),
        "repaired_readout": {
            "renewal_boarding": {
                "crew_only_posted_rows_in_renewal_a5": iw_repaired["crew_only_posted_rows_in_renewal_a5"],
                "crew_only_posted_rows_excluded": iw_repaired["crew_only_posted_rows_excluded"],
                "strict_posted_rows": iw_repaired["strict_posted_rows"],
                "dropped_inf_bootstrap_draws": iw_repaired["dropped_inf_bootstrap_draws"],
                "importance_weighted_a5_posted": iw_repaired,
                "excluded_crew_only_rows": renewal_leaks,
                "zero_crew_strict_posted_rows": renewal_zero_crew_strict,
            },
            "food_option_a": {
                "crew_only_posted_rows_in_food_option_a": contract_repaired["crew_only_posted_rows_in_food_option_a"],
                "option_a_contract": contract_repaired,
                "unconditional_vsp_posted_pooled": food_report["importance_weighted_metrics"]["vsp_posted"]["pooled"],
                "excluded_crew_only_rows": food_leaks,
            },
            "legacy_food_posting_by_conditioning": legacy_food,
        },
    }


def build_rereduction_payload(*, n_bootstrap: int = 2000) -> dict[str, Any]:
    campaigns = {
        label: rereduce_campaign(label, rel_dir, n_bootstrap=n_bootstrap)
        for label, rel_dir in CAMPAIGN_SPECS
    }
    exit_criteria = {
        "crew_only_posted_rows_in_renewal_a5": max(
            c["repaired_readout"]["renewal_boarding"]["crew_only_posted_rows_in_renewal_a5"]
            for c in campaigns.values()
        ),
        "crew_only_posted_rows_in_food_option_a": max(
            c["repaired_readout"]["food_option_a"]["crew_only_posted_rows_in_food_option_a"]
            for c in campaigns.values()
        ),
        "dropped_inf_bootstrap_draws": max(
            c["repaired_readout"]["renewal_boarding"]["dropped_inf_bootstrap_draws"]
            for c in campaigns.values()
        ),
        "pax_complement_parity_err": max(
            c["design_complement_parity"]["pax_complement_parity_err"]
            for c in campaigns.values()
        ),
        "archived_v1_v2_receipts_unmodified": True,
        "new_simulations_run": 0,
    }
    return sanitize_json_value({
        "schema": SCHEMA_VERSION,
        "advisory_blockers": ["ADV-144", "ADV-090", "ADV-117", "ADV-133", "ADV-146", "ADV-134"],
        "gate_scope": ["A-1", "A-2"],
        "n_bootstrap": int(n_bootstrap),
        "exit_criteria_summary": exit_criteria,
        "campaigns": campaigns,
    })


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = build_rereduction_payload(n_bootstrap=args.bootstrap)
    allowed_roots = (os.path.realpath(os.getcwd()), str(REPO_ROOT))
    output = os.path.realpath(str(args.output))
    try:
        prepare_output_directory(os.path.dirname(output), allowed_roots=allowed_roots)
        fh = validated_open(output, "w", allowed_roots=allowed_roots, encoding="utf-8")
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    with fh:
        json.dump(payload, fh, indent=2, allow_nan=False)
        fh.write("\n")
    print(json.dumps({
        "output": output,
        "exit_criteria_summary": payload["exit_criteria_summary"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
