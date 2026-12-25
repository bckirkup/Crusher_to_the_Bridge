#!/usr/bin/env python3
"""Run one ADV-041 CRN seed's nine same-host voyage evaluations.

Each invocation is one Batch child for one seed. It runs baseline first and
then the eight canonical perturbations sequentially in fresh simulation
objects, writing exactly one seed-bundle artifact.
"""

from __future__ import annotations

import argparse
import copy
import gc
import importlib.util
import json
import math
import os
import platform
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

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from campaign_runner import make_picard_spec  # noqa: E402


def _load_design() -> Any:
    path = _CAMPAIGN_DIR / "design.py"
    spec = importlib.util.spec_from_file_location("adv041_campaign_design", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load ADV-041 design module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_DESIGN = _load_design()
BUNDLE_ID = _DESIGN.BUNDLE_ID
EXPLICIT_SEED = _DESIGN.EXPLICIT_SEED
HULL = _DESIGN.HULL
OPERATING_POINT = _DESIGN.OPERATING_POINT
PATHOGEN_ID = _DESIGN.PATHOGEN_ID
axis_execution_overrides = _DESIGN.axis_execution_overrides
canonical_rungs = _DESIGN.canonical_rungs
canonical_seed_index = _DESIGN.canonical_seed_index
rung_identity = _DESIGN.rung_identity

from picard_framework.analysis.sentinel.line_list import reconcile_line_list_channels  # noqa: E402
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.execution_provenance import (  # noqa: E402
    batch_env_provenance,
    host_hardware_provenance,
)
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402
from simulation_utils.platform_complement import allocate_nominal_agent_classes  # noqa: E402
from telemetry_buffer.observation_model.score_anchors import (  # noqa: E402
    passes_vsp_passenger_posting_rule,
)
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402
from tools.noro_diag.per_host_dose_challenge import _attach_voyage_blocks  # noqa: E402
from tools.reproducibility.noro_supercritical_axis_screen import (  # noqa: E402
    ARTIFACT_SCHEMA_VERSION,
    CAMPAIGN_NAME,
    DEFAULT_BASELINE_DOSE_ADJ,
    AxisRungSpec,
    expected_resolved_config_values,
    host_pairing_key_sha256,
    lambda_definition,
    scalar_matches,
)

HASH_SEED = "1"


def pin_hash_seed() -> None:
    if os.environ.get("PYTHONHASHSEED") == HASH_SEED:
        return
    env = {**os.environ, "PYTHONHASHSEED": HASH_SEED}
    os.execve(sys.executable, [sys.executable, *sys.argv], env)


def _merge_dict(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_dict(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _exact_agent_classes(passengers: int, crew: int) -> list[dict[str, Any]]:
    cfg = yaml.safe_load((_REPO_ROOT / "crusher_labs" / "config.yaml").read_text())
    classes = copy.deepcopy(cfg["ship_graph"]["agent_classes"])
    return allocate_nominal_agent_classes(classes, passengers=passengers, crew=crew)


def _base_config_overrides() -> dict[str, Any]:
    passengers = int(HULL["passengers"])
    crew = int(HULL["crew"])
    return {
        "ship_graph": {
            "num_agents": passengers + crew,
            "agent_classes": _exact_agent_classes(passengers, crew),
        },
        "initiation": {
            "boarding": {"enabled": False},
            "explicit_seeds": [copy.deepcopy(EXPLICIT_SEED)],
        },
        "transmission": {
            "sanitary_visit_mode": "none",
            "high_touch_area_scale": 1.0,
            "fomite_touch_share": "declared",
            "caregiver": {"service": {"service_responder_mode": "section"}},
            "common_source": {
                "provisioned_source": {"prevalence_scale": 0.0},
            },
        },
        "symptom_withdrawal": {"enabled": True},
        "crew_duty_exclusion": {"enabled": True},
        "wearable_monitoring": {"enabled": False},
        "diagnostic_cascade": {"enabled": False},
    }


def _pathogen_overrides(axis_spec: AxisRungSpec | None) -> dict[str, Any]:
    overrides: dict[str, Any] = {
        PATHOGEN_ID: {"dose_adjustment": DEFAULT_BASELINE_DOSE_ADJ},
    }
    _, axis_patch = axis_execution_overrides(axis_spec)
    if axis_patch is not None:
        overrides = _merge_dict(overrides, axis_patch)
    return overrides


def build_rung_spec(
    seed: int,
    axis_spec: AxisRungSpec | None,
    canonical_order: int,
    line_list_path: Path,
    epochs_override: int | None = None,
) -> dict[str, Any]:
    """Build one fresh Picard spec for one baseline/perturbed voyage."""
    axis_config, _ = axis_execution_overrides(axis_spec)
    overrides = _merge_dict(_base_config_overrides(), axis_config)
    identity = rung_identity(axis_spec)
    run_id = f"adv041_seed{seed}_r{canonical_order:02d}_{identity['axis_id']}"
    passengers = int(HULL["passengers"])
    crew = int(HULL["crew"])
    spec = make_picard_spec(
        run_id,
        platform=HULL["platform_id"],
        bundle=BUNDLE_ID,
        pathogen_overrides=_pathogen_overrides(axis_spec),
        config_overrides=overrides,
        seed=int(seed),
        epochs=int(HULL["epochs"] if epochs_override is None else epochs_override),
        num_agents=passengers + crew,
        history_retention="compact",
    )
    spec["run"]["sentinel_line_list"] = os.path.relpath(line_list_path, _REPO_ROOT)
    return spec


def _initially_infected(sim: Any) -> dict[int, dict[str, Any]]:
    infected: dict[int, dict[str, Any]] = {}
    for agent in sim.engine.agents:
        for record in (getattr(agent, "infections", None) or {}).values():
            status = (record or {}).get("status")
            if getattr(status, "name", status) == "INFECTED":
                illness = (record or {}).get("illness")
                infected[int(agent.agent_id)] = {
                    "role": str(agent.role),
                    "symptomatic": getattr(illness, "name", illness) == "SYMPTOMATIC",
                    "infection_age_epochs": int((record or {}).get("time_infected")),
                    "days_since_onset_at_boarding": float(
                        (record or {}).get("days_since_onset_at_boarding"),
                    ),
                }
                break
    return infected


def _validate_initial_state(sim: Any) -> dict[str, Any]:
    passengers = sum(str(agent.role) == "passenger" for agent in sim.engine.agents)
    crew = sum(str(agent.role) == "crew" for agent in sim.engine.agents)
    if passengers != int(HULL["passengers"]) or crew != int(HULL["crew"]):
        raise RuntimeError(f"complement mismatch: passengers={passengers}, crew={crew}")
    infected = _initially_infected(sim)
    expected_count = int(EXPLICIT_SEED["count"])
    if len(infected) != expected_count:
        raise RuntimeError(f"initial introductions {len(infected)} != {expected_count}")
    passenger_count = sum(entry["role"] == "passenger" for entry in infected.values())
    if passenger_count != expected_count:
        raise RuntimeError(f"initial introductions are not exactly passengers: {infected}")
    symptomatic_count = sum(entry["symptomatic"] for entry in infected.values())
    if symptomatic_count != expected_count:
        raise RuntimeError(f"initial introductions are not exactly symptomatic: {infected}")
    expected_infection_age = round(
        sim.clock.epochs_for_days(float(EXPLICIT_SEED["infection_age_days"])),
    )
    infection_ages = {entry["infection_age_epochs"] for entry in infected.values()}
    if infection_ages != {expected_infection_age}:
        raise RuntimeError(f"initial introduction infection ages differ from the frozen pattern: {infected}")
    expected_days_since_onset = abs(float(EXPLICIT_SEED["onset_day"]))
    onset_ages = {entry["days_since_onset_at_boarding"] for entry in infected.values()}
    if onset_ages != {expected_days_since_onset}:
        raise RuntimeError(f"initial introduction onset state differs from the frozen pattern: {infected}")
    return {
        "passenger_complement": passengers,
        "crew_complement": crew,
        "introduction_count": len(infected),
        "passenger_introduction_count": passenger_count,
        "symptomatic_introduction_count": symptomatic_count,
        "introduction_infection_age_epochs": expected_infection_age,
        "introduction_days_since_onset_at_boarding": expected_days_since_onset,
        "exact_frozen_introductions": True,
    }


def resolved_config_values(sim: Any) -> dict[str, Any]:
    """Read the engine-resolved values whose exact resolution is witnessed."""
    cfg = sim.cfg
    profile = sim.tx_core.pathogen_profiles[PATHOGEN_ID]
    initiation = cfg.get("initiation") or {}
    boarding = initiation.get("boarding") or {}
    transmission = cfg.get("transmission") or {}
    common_source = transmission.get("common_source") or {}
    provisioned = common_source.get("provisioned_source") or {}
    return {
        "norwalk_gi.dose_adjustment": profile.get("dose_adjustment"),
        "norwalk_gi.dose_adjustment_reference": profile.get("dose_adjustment_reference"),
        "transmission.sanitary_visit_mode": sim.tx_core.sanitary_visit_mode,
        "symptom_withdrawal.enabled": (cfg.get("symptom_withdrawal") or {}).get("enabled"),
        "transmission.high_touch_area_scale": float(sim.tx_core.high_touch_area_scale),
        "transmission.fomite_touch_share": sim.tx_core.per_surface_config.touch_share,
        "transmission.caregiver.service.service_responder_mode": sim.tx_core._cg_service.get(
            "service_responder_mode",
        ),
        "crew_duty_exclusion.enabled": (cfg.get("crew_duty_exclusion") or {}).get("enabled"),
        "initiation.boarding.enabled": boarding.get("enabled"),
        "transmission.common_source.provisioned_source.prevalence_scale": provisioned.get(
            "prevalence_scale",
        ),
        "wearable_monitoring.enabled": (cfg.get("wearable_monitoring") or {}).get("enabled"),
        "diagnostic_cascade.enabled": (cfg.get("diagnostic_cascade") or {}).get("enabled"),
    }


def _axis_value(axis_spec: AxisRungSpec | None, resolved: dict[str, Any]) -> Any:
    if axis_spec is None:
        return None
    return resolved.get(axis_spec.parameter_path)


def config_witness(sim: Any, axis_spec: AxisRungSpec | None) -> dict[str, Any]:
    """Exact resolved witness, failing before the voyage if a patch is dropped."""
    resolved = resolved_config_values(sim)
    expected = expected_resolved_config_values(axis_spec)
    mismatches = sorted(
        key for key, expected_value in expected.items()
        if not scalar_matches(expected_value, resolved.get(key))
    )
    if mismatches:
        details = {key: (expected[key], resolved.get(key)) for key in mismatches}
        raise RuntimeError(f"resolved config witness mismatch: {details}")
    identity = rung_identity(axis_spec)
    axis_expected = axis_spec.perturbed_value if axis_spec is not None else None
    return {
        "axis": {
            **identity,
            "expected_value": axis_expected,
            "resolved_value": _axis_value(axis_spec, resolved),
            "resolution_ok": True,
        },
        "expected": expected,
        "resolved": resolved,
    }


def runtime_host() -> dict[str, Any]:
    host = host_hardware_provenance()
    host.update({
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "worker_process_id": os.getpid(),
    })
    return host


def _reconciliation(line_list: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    reported = {
        "passenger": int(summary.get("cumulative_reported_cases_passenger", 0)),
        "crew": int(summary.get("cumulative_reported_cases_crew", 0)),
    }
    preboarding = {
        role: int(summary.get(f"preboarding_declared_cases_{role}", 0))
        for role in ("passenger", "crew")
    }
    return reconcile_line_list_channels(
        line_list.get("clinical_cases") or [],
        reported_totals_by_role=reported,
        preboarding_declared_by_role=preboarding,
        strict=False,
    )


def _reporting_outcome(summary: dict[str, Any]) -> dict[str, Any]:
    passengers = int(HULL["passengers"])
    crew = int(HULL["crew"])
    reported_pax = int(summary.get("cumulative_reported_cases_passenger", 0))
    reported_crew = int(summary.get("cumulative_reported_cases_crew", 0))
    pax_rate = float(reported_pax) / float(passengers)
    crew_rate = float(reported_crew) / float(crew)
    pax_posted = passes_vsp_passenger_posting_rule(
        {"reported_case_attack_rate_passenger": pax_rate},
    )
    return {
        "reported_passenger_cases": reported_pax,
        "reported_crew_cases": reported_crew,
        "passenger_reported_attack_rate": pax_rate,
        "crew_reported_attack_rate": crew_rate,
        "vsp_passenger_posting_rule": bool(pax_posted),
        "vsp_crew_threshold_met": crew_rate >= 0.03,
        "vsp_posted": bool(pax_posted or crew_rate >= 0.03),
    }


def run_single_rung(
    seed: int,
    axis_spec: AxisRungSpec | None,
    canonical_order: int,
    out_dir: Path,
    epochs_override: int | None = None,
    host: dict[str, Any] | None = None,
    batch: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one fresh same-seed voyage and return its artifact rung."""
    identity = rung_identity(axis_spec)
    line_list_name = f"adv041_seed{seed}_r{canonical_order:02d}.line_list.json"
    line_list_path = Path(resolve_child_path(str(out_dir), line_list_name))
    spec = build_rung_spec(seed, axis_spec, canonical_order, line_list_path, epochs_override)
    resolved_host = runtime_host() if host is None else host
    resolved_batch = batch_env_provenance() if batch is None else batch
    pairing_key = host_pairing_key_sha256(resolved_host, resolved_batch)
    started = time.perf_counter()
    with materialized_picard_spec(spec, _REPO_ROOT) as picard_spec:
        sim = ShipSimulation(picard_spec, display=False)
        sim.initialize()
        initial_state = _validate_initial_state(sim)
        witness = config_witness(sim, axis_spec)
        result = sim.run()
    wall_clock_s = time.perf_counter() - started
    line_list = json.loads(line_list_path.read_text(encoding="utf-8"))
    line_list_path.unlink()
    payload: dict[str, Any] = {}
    total = int(HULL["passengers"]) + int(HULL["crew"])
    _attach_voyage_blocks(payload, spec, result, total)
    summary = payload["summary"]
    reconciliation = _reconciliation(line_list, summary)
    outcome = _reporting_outcome(summary)
    lambda_totals = getattr(sim.tx_core, "lambda_total_by_pathogen", None)
    lambda_counts = getattr(sim.tx_core, "lambda_challenge_count_by_pathogen", None)
    if not isinstance(lambda_totals, dict) or not isinstance(lambda_counts, dict):
        raise RuntimeError("ADV-041 Lambda_total instrumentation is missing from transmission core")
    lambda_total = float(lambda_totals.get(PATHOGEN_ID, 0.0))
    if not math.isfinite(lambda_total) or lambda_total < 0.0:
        raise RuntimeError(f"ADV-041 Lambda_total is not finite and non-negative: {lambda_total}")
    lambda_challenges = int(lambda_counts.get(PATHOGEN_ID, 0))
    rung = {
        "rung_type": "baseline" if axis_spec is None else "perturbed",
        "canonical_order": int(canonical_order),
        **identity,
        "seed": int(seed),
        "num_epochs": int(sim.num_epochs),
        "clock_hours_per_epoch": float(sim.clock.hours_per_epoch),
        "clock_mode": str(sim.clock.mode),
        "lambda_total": lambda_total,
        "lambda_challenges": lambda_challenges,
        "vsp_posted": bool(outcome["vsp_posted"]),
        "ever_infected": int(summary.get("cumulative_ever_infected", 0)),
        "channel_reconciliation_ok": bool(reconciliation.get("reconciled", False)),
        "wall_clock_s": round(float(wall_clock_s), 3),
        "config_witness": witness,
        "initial_state_witness": initial_state,
        "host": copy.deepcopy(resolved_host),
        "batch": copy.deepcopy(resolved_batch),
        "pairing_key_sha256": pairing_key,
        "outcome": outcome,
        "channel_reconciliation": reconciliation,
    }
    del sim, result, payload, line_list, summary
    gc.collect()
    return rung


def run_seed(
    seed: int,
    out_dir: Path,
    epochs_override: int | None = None,
    artifact_name: str | None = None,
) -> Path:
    """Run baseline plus eight axes for one seed on this one host."""
    seed_index = canonical_seed_index(seed)
    host = runtime_host()
    batch = batch_env_provenance()
    rungs = [
        run_single_rung(seed, axis_spec, order, out_dir, epochs_override, host, batch)
        for order, axis_spec in enumerate(canonical_rungs())
    ]
    keys = {rung["pairing_key_sha256"] for rung in rungs}
    if len(keys) != 1:
        raise RuntimeError("same-host pairing key differs across one seed bundle")
    artifact = {
        "schema": ARTIFACT_SCHEMA_VERSION,
        "artifact_kind": "noro_adv041_seed_axis_bundle",
        "campaign_name": CAMPAIGN_NAME,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "seed": int(seed),
        "seed_index": seed_index,
        "lambda_definition": lambda_definition(),
        "operating_point": copy.deepcopy(OPERATING_POINT),
        "host_pairing": {
            "strategy": "same_host_one_batch_child_per_seed",
            "pairing_key_sha256": next(iter(keys)),
            "rung_count": len(rungs),
            "voyage_evaluation_count": len(rungs),
            "all_rungs_same_host": True,
            "cross_host_stitching_detected": False,
        },
        "rungs": rungs,
        "execution_provenance": {},
    }
    resolved_artifact_name = artifact_name or f"adv041_seed_{seed}.json"
    artifact_path = Path(resolve_child_path(str(out_dir), resolved_artifact_name))
    temporary = artifact_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, artifact_path)
    return artifact_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--epochs-override",
        type=int,
        default=None,
        help="machinery wiring only; the frozen execution design is 168 epochs",
    )
    parser.add_argument(
        "--artifact-name",
        default=None,
        help="single JSON artifact basename selected by the Batch entry hook",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if argv is None:
        pin_hash_seed()
    out_dir = Path(prepare_output_directory(
        str(args.out), allowed_roots=(str(_REPO_ROOT),),
    ))
    artifact = run_seed(args.seed, out_dir, args.epochs_override, args.artifact_name)
    print(f"ADV041 seed {args.seed}: wrote {artifact}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
