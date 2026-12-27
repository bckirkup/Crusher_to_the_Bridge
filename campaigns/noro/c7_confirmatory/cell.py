#!/usr/bin/env python3
"""Run one powered Stage B C7 Norovirus confirmatory cell."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import shutil
import sys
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

from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.execution_provenance import execution_provenance  # noqa: E402
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402
from tools.diag.readout_common import write_run_zip  # noqa: E402
from tools.noro_diag.per_host_dose_challenge import _attach_voyage_blocks  # noqa: E402


def _load_c5_cell_helpers() -> Any:
    """Import stateless helper functions from c5_confirmatory_n20/cell.py without modifying C5."""
    c5_dir = _REPO_ROOT / "campaigns" / "noro" / "c5_confirmatory_n20"
    saved_sys_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(c5_dir))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location("_c5_cell_helpers", c5_dir / "cell.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_sys_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


_C5 = _load_c5_cell_helpers()


def build_spec(
    cell: dict[str, Any], line_list_path: Path, epochs_override: int | None = None,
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
    overrides = {
        "ship_graph": {
            "num_agents": total,
            "agent_classes": _C5._exact_agent_classes(passengers, crew),
        },
        "initiation": initiation,
        "transmission": {
            "sanitary_visit_mode": arm["sanitary_visit_mode"],
            "emesis_detectable_min_episodes": int(arm["emesis_detectable_min_episodes"]),
            "flush_aerosol_fraction": float(arm["flush_aerosol_fraction"]),
            "flush_aerosol_exhaust_overboard": bool(arm["flush_aerosol_exhaust_overboard"]),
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


def _resolved_config_witness(sim: Any, cell: dict[str, Any]) -> dict[str, Any]:
    witness = _C5._resolved_config_witness(sim, cell)
    tx = sim.cfg.get("transmission") or {}
    witness["flush_aerosol_fraction"] = float(tx.get("flush_aerosol_fraction", 0.0))
    witness["flush_aerosol_exhaust_overboard"] = bool(
        tx.get("flush_aerosol_exhaust_overboard", False),
    )
    witness["sanitary_exit_hand_wash"] = bool(tx.get("sanitary_exit_hand_wash", False))
    witness["expected"]["flush_aerosol_fraction"] = float(cell["arm"]["flush_aerosol_fraction"])
    witness["expected"]["flush_aerosol_exhaust_overboard"] = bool(
        cell["arm"]["flush_aerosol_exhaust_overboard"],
    )
    witness["expected"]["sanitary_exit_hand_wash"] = bool(cell["arm"]["sanitary_exit_hand_wash"])
    return witness


def run_cell(
    index: int,
    out_dir: Path,
    epochs_override: int | None = None,
    evidence_artifact: Path | None = None,
) -> tuple[Path, Path]:
    cell = cell_for_index(index)
    run_id = run_id_for_cell(cell)
    json_path = Path(resolve_child_path(str(out_dir), f"c7_cell_{index:03d}.json"))
    line_list_path = Path(resolve_child_path(str(out_dir), f"c7_cell_{index:03d}.line_list.json"))
    spec = build_spec(cell, line_list_path, epochs_override)
    watch = _C5.StoplightWatch()
    started = time.perf_counter()
    with materialized_picard_spec(spec, _REPO_ROOT) as picard_spec:
        sim = ShipSimulation(picard_spec, display=False)
        sim.initialize()
        prevalent_ids = _C5._validate_initial_state(sim, cell)
        witness = _resolved_config_witness(sim, cell)
        _C5._validate_witness(witness)
        sim.epoch_observer = watch.observe
        result = sim.run()
    wall_clock_s = time.perf_counter() - started
    line_list = json.loads(line_list_path.read_text(encoding="utf-8"))
    line_list_path.unlink()
    payload: dict[str, Any] = {}
    _attach_voyage_blocks(
        payload, spec, result, int(cell["hull"]["passengers"]) + int(cell["hull"]["crew"]),
    )
    row, context = _C5.build_flat_row(
        cell, spec, result, payload, sim, line_list, prevalent_ids, watch, wall_clock_s,
    )
    row["flush_aerosol_fraction"] = float(cell["arm"]["flush_aerosol_fraction"])
    row["flush_aerosol_exhaust_overboard"] = bool(cell["arm"]["flush_aerosol_exhaust_overboard"])
    row["sanitary_exit_hand_wash"] = bool(cell["arm"]["sanitary_exit_hand_wash"])
    row["day5_cabinmate_or_scored"] = False

    exec_prov = execution_provenance()
    exec_prov["engine_git_sha"] = engine_git_sha()
    artifact = {
        "schema": CELL_SCHEMA,
        "matrix_index": int(index),
        "engine_git_sha": exec_prov["engine_git_sha"],
        "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "execution_provenance": exec_prov,
        "cell": {
            "cohort_type": cell["cohort_type"],
            "seed": int(cell["seed"]),
            "arm_id": cell["arm"]["arm_id"],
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
    zip_path = write_run_zip(
        out_dir,
        "c7",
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-index", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs-override", type=int, default=None)
    parser.add_argument("--evidence-artifact", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if argv is None:
        _C5.pin_hash_seed()
    out_dir = Path(prepare_output_directory(
        str(args.out), allowed_roots=(str(_REPO_ROOT),),
    ))
    json_path, zip_path = run_cell(
        args.matrix_index, out_dir, args.epochs_override, args.evidence_artifact,
    )
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    row = payload["row"]
    print(
        f"index {args.matrix_index}: infected={row['ever_infected']} "
        f"reported={row['reported_total']} posted={row['vsp_posted']} "
        f"recon={row['recon_ok']} wall={row['wall_clock_s']}s -> {json_path} {zip_path}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
