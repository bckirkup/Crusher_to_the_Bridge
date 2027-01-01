#!/usr/bin/env python3
"""Run one Regime 1 multi-hull Norovirus exploratory cell (Wave 1C)."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_RUNNER_DIR = _REPO_ROOT / "picard_framework" / "runs" / "mega_cruise_campaign"
if str(_RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(_RUNNER_DIR))
_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from campaign_runner import engine_git_sha, make_picard_spec  # noqa: E402
from design import BUNDLE_ID, CELL_SCHEMA, PATHOGEN_ID, cell_for_index, run_id_for_cell  # noqa: E402

from picard_framework.analysis.cabin_occupancy_wiring import (  # noqa: E402
    apply_cabin_occupancy_wiring,
    realized_cabin_occupancy_witness,
)
from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    compute_dual_a3_estimands,
    compute_food3_telemetry,
)
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.execution_provenance import execution_provenance  # noqa: E402
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402
from tools.diag.readout_common import write_run_zip  # noqa: E402
from tools.noro_diag.per_host_dose_challenge import _attach_voyage_blocks  # noqa: E402


def _load_isolated(rel_dir: str, mod_name: str) -> Any:
    target_dir = _REPO_ROOT / rel_dir
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(target_dir))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location(mod_name, target_dir / "cell.py")
        if spec is None or spec.loader is None:
            raise RuntimeError(f"failed to load sibling helper from {target_dir}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


_C10 = _load_isolated("campaigns/noro/c10_a3_expedite_ablation", "_c10_helpers_for_r1noro")
_C5 = _C10._C5
_C7 = _C10._C7


def build_spec(
    cell: dict[str, Any],
    line_list_path: Path,
    epochs_override: int | None = None,
    *,
    occupancy_profile: str | None = None,
) -> dict[str, Any]:
    hull = cell["hull"]
    arm = cell["arm"]
    passengers = int(hull["passengers"])
    crew = int(hull["crew"])
    total = passengers + crew
    epochs = int(hull["epochs"] if epochs_override is None else epochs_override)
    initiation: dict[str, Any] = {"boarding": {"enabled": False}}
    if cell["explicit_seeds"]:
        initiation["explicit_seeds"] = copy.deepcopy(cell["explicit_seeds"])
    occ_profile = (
        occupancy_profile
        if occupancy_profile is not None
        else cell.get("cabin_occupancy_profile")
    )
    agent_classes, _ = apply_cabin_occupancy_wiring(
        _C5._exact_agent_classes(passengers, crew),
        occupancy_profile=occ_profile,
        passenger_distribution=cell.get("cabin_occupancy_distribution"),
        crew_distribution=cell.get("crew_cabin_occupancy_distribution"),
    )
    overrides = {
        "ship_graph": {
            "num_agents": total,
            "agent_classes": agent_classes,
        },
        "initiation": initiation,
        "syndromic": {
            "gi_specificity": float(arm.get("gi_specificity", 1.0)),
        },
        "transmission": {
            "sanitary_visit_mode": arm["sanitary_visit_mode"],
            "emesis_detectable_min_episodes": int(arm["emesis_detectable_min_episodes"]),
            "flush_aerosol_fraction": float(arm["flush_aerosol_fraction"]),
            "flush_aerosol_exhaust_overboard": bool(arm["flush_aerosol_exhaust_overboard"]),
            "flush_cabin_wet_unit_exhaust": bool(arm["flush_cabin_wet_unit_exhaust"]),
            "sanitary_exit_hand_wash": bool(arm["sanitary_exit_hand_wash"]),
            "common_source": {
                "provisioned_source": {
                    "prevalence_scale": float(cell["prevalence_scale"]),
                },
            },
        },
        "agent_behavior": {
            "dining_rotation_probability": float(arm["dining_rotation_probability"]),
        },
    }
    run_id = run_id_for_cell(cell)
    spec = make_picard_spec(
        run_id,
        platform=hull["platform_id"],
        bundle=BUNDLE_ID,
        pathogen_overrides=None,
        config_overrides=overrides,
        seed=int(cell["seed"]),
        epochs=epochs,
        num_agents=total,
        history_retention="compact",
    )
    spec["run"]["sentinel_line_list"] = os.path.relpath(line_list_path, _REPO_ROOT)
    return spec


def _resolved_witness(sim: Any, cell: dict[str, Any]) -> dict[str, Any]:
    witness = _C10._resolved_config_witness(sim, cell)
    synd_cfg = sim.cfg.get("syndromic") or {}
    witness["gi_specificity"] = float(synd_cfg.get("gi_specificity", 1.0))
    witness["expected"]["gi_specificity"] = float(cell["arm"].get("gi_specificity", 1.0))
    return witness


def run_cell(
    index: int,
    out_dir: Path,
    epochs_override: int | None = None,
    evidence_artifact: Path | None = None,
) -> tuple[Path, Path]:
    cell = cell_for_index(index)
    run_id = run_id_for_cell(cell)
    json_path = Path(resolve_child_path(str(out_dir), f"r1noro_cell_{index:03d}.json"))
    out_resolved = out_dir.resolve()
    repo_resolved = _REPO_ROOT.resolve()
    if out_resolved == repo_resolved or repo_resolved in out_resolved.parents:
        line_list_dir = out_resolved
        cleanup_dir = None
    else:
        cleanup_dir = tempfile.TemporaryDirectory(dir=repo_resolved, prefix=".r1noro_ll_")
        line_list_dir = Path(cleanup_dir.name)
    try:
        line_list_path = Path(
            resolve_child_path(str(line_list_dir), f"r1noro_cell_{index:03d}.line_list.json"),
        )
        spec = build_spec(cell, line_list_path, epochs_override)
        watch = _C5.StoplightWatch()
        started = time.perf_counter()
        with materialized_picard_spec(spec, _REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            prevalent_ids = _C7._validate_c7_initial_state(sim, cell)
            witness = _resolved_witness(sim, cell)
            _C5._validate_witness(witness)
            sim.epoch_observer = watch.observe
            result = sim.run()
        wall_clock_s = time.perf_counter() - started
        line_list = json.loads(line_list_path.read_text(encoding="utf-8"))
        line_list_path.unlink(missing_ok=True)
    finally:
        if cleanup_dir is not None:
            cleanup_dir.cleanup()

    payload: dict[str, Any] = {}
    _attach_voyage_blocks(
        payload, spec, result, int(cell["hull"]["passengers"]) + int(cell["hull"]["crew"]),
    )
    row, context = _C5.build_flat_row(
        cell, spec, result, payload, sim, line_list, prevalent_ids, watch, wall_clock_s,
    )
    a3_telemetry = _C10._extract_a3_expedite_telemetry(sim)
    dual_a3 = compute_dual_a3_estimands(
        line_list, voyage_days=float(context["voyage_days_exact"]),
    )
    sf_tel = dict(getattr(sim.tx_core, "secondary_fomite_cascade_telemetry", {}) or {})
    food3 = compute_food3_telemetry(
        sim.tx_core.common_source_telemetry,
        sf_tel,
        line_list,
        lots_minted_by_item_line=getattr(
            sim.tx_core, "common_source_lots_by_item_line", None,
        ),
    )

    row["run_id"] = run_id
    row["arm_group"] = str(cell["arm"]["group"])
    row["food_receipt_conditioned"] = bool(cell["food_receipt_conditioned"])
    row["gi_specificity"] = float(cell["arm"].get("gi_specificity", 1.0))
    row["cumulative_gi_noise_misclassifications"] = int(
        payload["summary"].get("cumulative_gi_noise_misclassifications", 0),
    )
    row["flush_aerosol_fraction"] = float(cell["arm"]["flush_aerosol_fraction"])
    row["sanitary_exit_hand_wash"] = bool(cell["arm"]["sanitary_exit_hand_wash"])
    row["day5_cabinmate_or_scored"] = False
    row.update(a3_telemetry)
    row["a3_1_pre_censoring_age_reportable"] = dual_a3["a3_1_pre_censoring_age_reportable"]
    row["a3_1_uncensored_all_symptomatic"] = dual_a3["a3_1_uncensored_all_symptomatic"]
    row["a3_2_onboard_right_censored"] = dual_a3["a3_2_onboard_right_censored"]
    row["a3_2_onboard_age_reportable"] = dual_a3["a3_2_onboard_age_reportable"]
    row["food3_lots_minted"] = food3["lots_minted"]
    row["food3_servings_served"] = food3["servings_served"]
    row["food3_primary_food_onsets"] = food3["primary_food_onsets"]
    row["food3_day0_2_food_onsets"] = food3["day0_2_food_onsets"]
    row["food3_day0_2_food_share"] = food3["day0_2_food_share"]
    row["food3_secondary_nonfood_onsets"] = food3["secondary_nonfood_onsets"]
    row["food3_secondary_per_primary_ratio"] = food3["secondary_per_primary_ratio"]
    row["day3_6_fomite_flush_events"] = food3["secondary_fomite_cascade"][
        "day3_6_fomite_flush_events"
    ]
    excl_telemetry, mlc_telemetry = _C7.enrich_operational_telemetry(
        row, sim, float(context["voyage_days_exact"]),
    )
    occupancy_witness = realized_cabin_occupancy_witness(sim)

    exec_prov = execution_provenance()
    exec_prov["engine_git_sha"] = engine_git_sha()
    artifact = {
        "schema": CELL_SCHEMA,
        "matrix_index": int(index),
        "engine_git_sha": exec_prov["engine_git_sha"],
        "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "execution_provenance": exec_prov,
        "cell": {
            "cohort_type": str(cell["cohort_type"]),
            "food_receipt_conditioned": bool(cell["food_receipt_conditioned"]),
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
            "arm_group": cell["arm"]["group"],
            "hull_label": cell["hull"]["hull_label"],
        },
        "config_witness": witness,
        "row": row,
        "reconciliation": _C5._reconciliation(
            line_list,
            payload["summary"],
            {
                role: int(payload["summary"].get(f"preboarding_declared_cases_{role}", 0))
                for role in ("passenger", "crew")
            },
        ),
        "diagnostics": {
            "dual_a3_estimands": dual_a3,
            "food3_telemetry": food3,
            "common_source_telemetry": sim.tx_core.common_source_telemetry,
            "common_source_receipt_planner_witness": dict(
                getattr(sim.tx_core, "common_source_receipt_planner_witness", {}) or {},
            ),
            "secondary_fomite_cascade_telemetry": sf_tel,
            "crew_duty_exclusion_telemetry": excl_telemetry,
            "steward_mlc_load_telemetry": mlc_telemetry,
            "cabin_occupancy_witness": occupancy_witness,
            "caregiver_telemetry": sim.tx_core.caregiver_telemetry,
            "a3_expedite_telemetry": a3_telemetry,
            "sanitary_telemetry": dict(getattr(sim.tx_core, "sanitary_telemetry", {}) or {}),
            "sukhrie_summary": sim.tx_core.sukhrie_transmission_summary(
                PATHOGEN_ID, sim.engine.agents,
            ),
            "vsp_731_audit": {
                "audit_epochs": int(watch.sanitary_audit_epochs),
                "violations": int(watch.vsp_731_violations),
                "sample_events": list(watch.vsp_731_violation_events),
            },
        },
    }
    json_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    zip_members = _C5._evidence_zip_members(spec, payload, line_list, context)
    zip_members["receipt_planner_witness.json"] = json.dumps(
        dict(
            getattr(sim.tx_core, "common_source_receipt_planner_witness", {}) or {},
        ),
        indent=2,
    )
    zip_path = write_run_zip(
        out_dir,
        "r1noro",
        run_id,
        payload,
        zip_members,
    )
    if evidence_artifact is not None:
        evidence_artifact.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(zip_path, evidence_artifact)
        zip_path = evidence_artifact
    return json_path, zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one Regime 1 Norovirus exploratory cell.")
    parser.add_argument("--matrix-index", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs-override", "--epochs", dest="epochs_override", type=int, default=None)
    parser.add_argument("--evidence-artifact", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if argv is None:
        _C5.pin_hash_seed()
    out_dir = Path(
        prepare_output_directory(
            str(args.out), allowed_roots=(str(_REPO_ROOT), tempfile.gettempdir()),
        ),
    )
    json_path, zip_path = run_cell(
        args.matrix_index,
        out_dir,
        epochs_override=args.epochs_override,
        evidence_artifact=args.evidence_artifact,
    )
    print(f"index {args.matrix_index} -> {json_path} {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
