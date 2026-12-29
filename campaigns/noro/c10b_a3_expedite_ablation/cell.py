#!/usr/bin/env python3
"""Run one C10b Norovirus Option A1-expedite 3-hull ablation cell."""

from __future__ import annotations

import argparse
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
_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from design import CELL_SCHEMA, PATHOGEN_ID, cell_for_index, run_id_for_cell  # noqa: E402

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


def _load_c10_cell() -> Any:
    target_dir = _REPO_ROOT / "campaigns" / "noro" / "c10_a3_expedite_ablation"
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(target_dir))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location("_c10_cell_shared_for_c10b", target_dir / "cell.py")
        if spec is None or spec.loader is None:
            raise RuntimeError(f"failed to load sibling C10 cell module from {target_dir}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


_C10 = _load_c10_cell()
_C5 = _C10._C5
_C7 = _C10._C7


def build_spec(
    cell: dict[str, Any], line_list_path: Path, epochs_override: int | None = None,
) -> dict[str, Any]:
    return _C10.build_spec(cell, line_list_path, epochs_override=epochs_override)


def run_cell(
    index: int,
    out_dir: Path,
    epochs_override: int | None = None,
    evidence_artifact: Path | None = None,
) -> tuple[Path, Path]:
    cell = cell_for_index(index)
    run_id = run_id_for_cell(cell)
    json_path = Path(resolve_child_path(str(out_dir), f"c10b_cell_{index:03d}.json"))
    out_resolved = out_dir.resolve()
    repo_resolved = _REPO_ROOT.resolve()
    if out_resolved == repo_resolved or repo_resolved in out_resolved.parents:
        line_list_dir = out_resolved
        cleanup_dir = None
    else:
        cleanup_dir = tempfile.TemporaryDirectory(dir=repo_resolved, prefix=".c10b_ll_")
        line_list_dir = Path(cleanup_dir.name)
    try:
        line_list_path = Path(
            resolve_child_path(str(line_list_dir), f"c10b_cell_{index:03d}.line_list.json"),
        )
        spec = build_spec(cell, line_list_path, epochs_override)
        watch = _C5.StoplightWatch()
        started = time.perf_counter()
        with materialized_picard_spec(spec, _REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            prevalent_ids = _C7._validate_c7_initial_state(sim, cell)
            witness = _C10._resolved_config_witness(sim, cell)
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
    row["arm_group"] = str(cell["arm"]["group"])
    row["flush_aerosol_fraction"] = float(cell["arm"]["flush_aerosol_fraction"])
    row["flush_aerosol_exhaust_overboard"] = bool(cell["arm"]["flush_aerosol_exhaust_overboard"])
    row["flush_cabin_wet_unit_exhaust"] = bool(cell["arm"]["flush_cabin_wet_unit_exhaust"])
    row["sanitary_exit_hand_wash"] = bool(cell["arm"]["sanitary_exit_hand_wash"])
    row["day5_cabinmate_or_scored"] = False
    row.update(a3_telemetry)
    excl_telemetry, mlc_telemetry = _C7.enrich_operational_telemetry(
        row, sim, float(context["n_days"]),
    )

    exec_prov = execution_provenance()
    exec_prov["engine_git_sha"] = _C10.engine_git_sha()
    artifact = {
        "schema": CELL_SCHEMA,
        "matrix_index": int(index),
        "engine_git_sha": exec_prov["engine_git_sha"],
        "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "execution_provenance": exec_prov,
        "cell": {
            "cohort_type": str(cell["cohort_type"]),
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
            "censor_epoch": context["censor_epoch"],
            "onset_provenance_summary": context["onset_provenance"]["summary"],
            "cabin_clustering": context["cabin_clustering"]["sar_and_multiplicity"],
            "common_source_telemetry": sim.tx_core.common_source_telemetry,
            "caregiver_telemetry": sim.tx_core.caregiver_telemetry,
            "a3_expedite_telemetry": a3_telemetry,
            "crew_duty_exclusion_telemetry": excl_telemetry,
            "steward_mlc_load_telemetry": mlc_telemetry,
            "sanitary_telemetry": dict(getattr(sim.tx_core, "sanitary_telemetry", {}) or {}),
            "secondary_fomite_cascade_telemetry": dict(
                getattr(sim.tx_core, "secondary_fomite_cascade_telemetry", {}) or {},
            ),
            "dual_a3_estimands": compute_dual_a3_estimands(
                line_list, voyage_days=float(context["voyage_days_exact"]),
            ),
            "food3_telemetry": compute_food3_telemetry(
                sim.tx_core.common_source_telemetry,
                getattr(sim.tx_core, "secondary_fomite_cascade_telemetry", None),
                line_list,
                lots_minted_by_item_line=getattr(
                    sim.tx_core, "common_source_lots_by_item_line", None,
                ),
            ),
            "gi_specificity": float((sim.cfg.get("syndromic") or {}).get("gi_specificity", 1.0)),
            "cumulative_gi_noise_misclassifications": int(
                payload["summary"].get("cumulative_gi_noise_misclassifications", 0),
            ),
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
    zip_path = write_run_zip(
        out_dir,
        "c10b",
        run_id,
        payload,
        _C5._evidence_zip_members(spec, payload, line_list, context),
    )
    if evidence_artifact is not None:
        evidence_artifact.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(zip_path, evidence_artifact)
        zip_path = evidence_artifact
    return json_path, zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for one C10b worker cell (declared locally for Launch Gate preflight)."""
    parser = argparse.ArgumentParser(description="Execute one C10b Norovirus A3-expedite cell.")
    parser.add_argument("--matrix-index", type=int, required=True, help="0-based C10b matrix index.")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for cell artifacts.")
    parser.add_argument(
        "--epochs-override", "--epochs", dest="epochs_override", type=int, default=None,
        help="Optional epoch cap used by Launch Gate preflight and smoke dry-runs.",
    )
    parser.add_argument("--evidence-artifact", type=Path, default=None, help="Optional evidence zip path.")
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
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    row = payload["row"]
    print(
        f"index {args.matrix_index}: cohort={row['cohort_type']} arm={row['arm_id']} "
        f"hull={row['hull_label']} infected={row['ever_infected']} "
        f"reported={row['reported_total']} a3={row['a3_runtime']} "
        f"cs_objs={row['cs_objects_count']} "
        f"inelig_rep={row['age_ineligible_reported_count']} "
        f"posted={row['vsp_posted']} recon={row['recon_ok']} -> {json_path} {zip_path}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
