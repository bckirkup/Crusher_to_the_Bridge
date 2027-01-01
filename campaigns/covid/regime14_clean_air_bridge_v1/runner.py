#!/usr/bin/env python3
"""Worker for the Regime 1.4 COVID clean-air 5-theta bridge campaign.

Executes one CRN-paired cell on the locked Wave 0 Diamond Princess hull and
Wave 1 Track B stack (``clinical_only``, ``empirical_dp_variable``,
``sop017_deddept_end_day = 34``, ``dp_feb19_21_disembarkation = True``,
promoted Puhach defaults ``0.5 / 0.2403``, repaired ``ADV-151`` clean-air
removal, and repaired ``ADV-154`` ``_onset_relative_day()``).

Emits role-stratified Day-31 summaries, realized backward (``d0_15``) and
cohort-forward (``d0_5``, ``d6_10``, ``gen_1``) GT telemetry, and exact
``design_sha256`` provenance for ``ADV-156`` S3 fast-skip parity. Deliberately
omits retired tautological ``recorded_onset_t4_crosswalk_day31`` bounds.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    DEFAULT_DESIGN_REL as DEFAULT_DP_UNION_04_DESIGN_REL,
)
from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    DEFAULT_KAGOSHIMA_VOYAGE_DAY,
    PRIMARY_ARM_ID,
    _configure_kagoshima_before_run,
    _finalize_cell_payload,
    _KagoshimaExcursionObserver,
    apply_arm_controls_to_run_spec,
    load_dp_union_04_raw,
    preassigned_kagoshima_stratum_for_seed,
)
from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    OCCUPANCY_MODES,
    RETIRED_PASS1_LEVERS,
)
from campaigns.covid.regime1_exploratory_v1.runner import (  # noqa: E402
    _collect_regime1_witness,
    _covid_infection_truth,
    _emission_arm_control_witness,
    _expected_occupancy_profile,
    _summarize_cabin_berthing,
    apply_regime1_structural_overrides,
    regime1_artifact_name,
)
from campaigns.covid.regime14_clean_air_bridge_v1 import (  # noqa: E402
    ARM_ID,
    BASE_ARM_CONTROLS,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    CORE_FEASIBILITY_CONTRACT,
    EPOCH_DURATION_HOURS,
    LOCKED_DISEMBARKATION,
    LOCKED_PUHACH_VIABLE_EXPONENT,
    LOCKED_SOP_END_DAY,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    LOCKED_WITHIN_HOST_CORRELATION,
    PATHOGEN_ID,
    PRODUCTION_NUM_EPOCHS,
    PROTOCOLS_PATH,
    RETIRED_SUBCLINICAL_PREDICATE_MODES,
    SATURATION_CANARY_AGGREGATION_CONTRACT,
    SCHEDULED_PROTOCOL_ID,
    SEED_BASE,
    STRATUM,
    THETA_GRID,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from engines.scenario_schedule import apply_scheduled_protocol_end_day  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    extract_cell_cohort_forward_generation_time,
    extract_cell_realized_generation_time,
    extract_cell_role_stratified_day31,
)
from picard_framework.covid_boarding_screen import (  # noqa: E402
    QuarantineAttributionLedger,
    ScreenCell,
    cell_payload,
    load_design,
    prepare_cell_run_spec,
    run_cell,
    run_fit_spec,
)
from picard_framework.covid_theta_fit import load_covid_profile  # noqa: E402
from picard_framework.run_spec import validate_picard_run_spec_top_level_keys  # noqa: E402

DEFAULT_REGIME14_DESIGN_REL = "campaigns/covid/regime14_clean_air_bridge_v1/design.json"
_RUNTIME_SCALAR_CASTERS = {
    "theta": float,
    "dp_feb19_21_disembarkation": bool,
    "sop017_deddept_end_day": int,
    "subclinical_predicate_mode": str,
    "occupancy_mode": str,
    "cabin_occupancy_profile": str,
    "kagoshima_stratum": str,
}


def _resolve_repo_path(path: Path | str, repo_root: Path = _REPO_ROOT) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else repo_root / resolved


def load_regime14_design(path: Path | str = DEFAULT_REGIME14_DESIGN_REL) -> dict[str, Any]:
    design_path = _resolve_repo_path(path)
    payload = strict_json_loads(design_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"regime14 design is not a JSON object: {design_path}")
    return payload


def regime14_design_sha256(path: Path | str = DEFAULT_REGIME14_DESIGN_REL) -> str:
    return hashlib.sha256(_resolve_repo_path(path).read_bytes()).hexdigest()


def validate_regime14_design_constants(design: Mapping[str, Any]) -> None:
    """Fail closed when design.json drifts from frozen Regime 1.4 constants."""
    checks = {
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "pathogen_id": PATHOGEN_ID,
        "arm_id": ARM_ID,
        "stratum": STRATUM,
        "platform_id": "diamond_princess",
        "scenario_id": "diamond_princess_2020",
        "scheduled_protocol_id": SCHEDULED_PROTOCOL_ID,
        "production_horizon_hours": PRODUCTION_NUM_EPOCHS,
    }
    errors = [
        f"{k}: {design.get(k)!r} != {v!r}"
        for k, v in checks.items()
        if design.get(k) != v
    ]
    if not math.isclose(float(design.get("epoch_duration_hours", 0.0)), EPOCH_DURATION_HOURS):
        errors.append("epoch_duration_hours mismatch")
    if [float(t) for t in (design.get("theta_grid") or [])] != list(THETA_GRID):
        errors.append("theta_grid mismatch")
    if dict(design.get("base_arm_controls") or {}) != BASE_ARM_CONTROLS:
        errors.append("base_arm_controls mismatch")
    if dict(design.get("blocks") or {}) != copy.deepcopy(BLOCK_SPECS):
        errors.append("blocks differ from frozen Regime 1.4 module constants")
    if list(design.get("retired_pass1_levers_excluded") or []) != list(RETIRED_PASS1_LEVERS):
        errors.append("retired_pass1_levers_excluded mismatch")
    if list(design.get("retired_subclinical_predicate_modes") or []) != list(
        RETIRED_SUBCLINICAL_PREDICATE_MODES,
    ):
        errors.append("retired_subclinical_predicate_modes mismatch")
    if (design.get("protocol_binding") or {}).get("protocols_path") != PROTOCOLS_PATH:
        errors.append("protocol_binding.protocols_path mismatch")
    if design.get("saturation_canary_aggregation") != SATURATION_CANARY_AGGREGATION_CONTRACT:
        errors.append("saturation_canary_aggregation mismatch")
    if design.get("core_feasibility_gates") != CORE_FEASIBILITY_CONTRACT:
        errors.append("core_feasibility_gates mismatch")
    if errors:
        raise ValueError("frozen Regime 1.4 design constants mismatch: " + "; ".join(errors))


def _validate_runtime_scalar_args(
    spec: Mapping[str, Any],
    runtime_args: Mapping[str, Any] | None,
) -> None:
    args = dict(runtime_args or {})
    unknown = sorted(set(args) - set(_RUNTIME_SCALAR_CASTERS))
    if unknown:
        raise ValueError(f"Unknown Regime 1.4 runtime scalar args: {unknown}")
    for key, caster in _RUNTIME_SCALAR_CASTERS.items():
        if key not in args or spec.get(key) is None:
            continue
        expected = spec[key]
        val = args[key]
        if caster is bool:
            ok = isinstance(val, bool) and val is bool(expected)
        elif caster is float:
            ok = math.isclose(float(val), float(expected), rel_tol=0.0, abs_tol=1e-12)
        else:
            ok = caster(val) == caster(expected)
        if not ok:
            raise ValueError(f"runtime arg {key!r} value {val!r} != frozen {expected!r}")


def resolve_regime14_block_spec(
    block_id: str,
    seed: int,
    *,
    design: Mapping[str, Any],
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and return the frozen Regime 1.4 block spec for ``(block_id, seed)``."""
    blocks = design.get("blocks") or {}
    if block_id not in blocks:
        raise ValueError(f"Unknown Regime 1.4 COVID block_id {block_id!r}; allowed: {sorted(blocks)}")
    spec = copy.deepcopy(dict(blocks[block_id]))
    for retired in RETIRED_PASS1_LEVERS:
        if bool(spec.get(retired)):
            raise ValueError(f"Forbidden Pass-1 lever {retired!r} in {CAMPAIGN_ID}")
    if str(spec.get("subclinical_predicate_mode")) != LOCKED_SUBCLINICAL_PREDICATE_MODE:
        raise ValueError(
            f"{CAMPAIGN_ID} locks subclinical_predicate_mode={LOCKED_SUBCLINICAL_PREDICATE_MODE!r}",
        )
    if int(spec.get("sop017_deddept_end_day", -1)) != LOCKED_SOP_END_DAY:
        raise ValueError(f"{CAMPAIGN_ID} locks sop017_deddept_end_day={LOCKED_SOP_END_DAY}")
    if bool(spec.get("dp_feb19_21_disembarkation")) is not LOCKED_DISEMBARKATION:
        raise ValueError(
            f"{CAMPAIGN_ID} locks dp_feb19_21_disembarkation={LOCKED_DISEMBARKATION}",
        )
    occ_mode = str(spec.get("occupancy_mode", ""))
    if occ_mode not in OCCUPANCY_MODES or occ_mode != "empirical_dp_variable":
        raise ValueError(f"{CAMPAIGN_ID} requires empirical_dp_variable occupancy")
    if str(spec.get("cabin_occupancy_profile")) != _expected_occupancy_profile(occ_mode):
        raise ValueError("cabin_occupancy_profile mismatch")
    if int(seed) not in [int(s) for s in (spec.get("seeds") or [])]:
        raise ValueError(f"seed={seed!r} is not in pre-registered seed list for {block_id!r}")
    _validate_runtime_scalar_args(spec, runtime_args)
    spec["kagoshima_stratum_mode"] = STRATUM
    spec["resolved_kagoshima_stratum"] = preassigned_kagoshima_stratum_for_seed(
        int(seed), seed_base=SEED_BASE,
    )
    return spec


def _arm_controls_for_block(block_spec: Mapping[str, Any]) -> dict[str, Any]:
    controls = dict(BASE_ARM_CONTROLS)
    controls["subclinical_predicate_mode"] = LOCKED_SUBCLINICAL_PREDICATE_MODE
    controls["dp_feb19_21_disembarkation"] = bool(block_spec["dp_feb19_21_disembarkation"])
    controls["within_host_correlation"] = LOCKED_WITHIN_HOST_CORRELATION
    controls["puhach_viable_exponent"] = LOCKED_PUHACH_VIABLE_EXPONENT
    return controls


def _apply_locked_sop_end_day(raw: dict[str, Any], block_spec: Mapping[str, Any]) -> None:
    cfg_ov = raw.setdefault("config_overrides", {})
    raw["config_overrides"] = apply_scheduled_protocol_end_day(
        cfg_ov,
        protocol_id=SCHEDULED_PROTOCOL_ID,
        end_day=int(block_spec["sop017_deddept_end_day"]),
    )


def build_regime14_covid_run_spec(
    block_id: str,
    seed: int,
    *,
    regime14_design_path: Path | str = DEFAULT_REGIME14_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a verified ShipSimulation run spec for one Regime 1.4 cell."""
    design14 = load_regime14_design(regime14_design_path)
    validate_regime14_design_constants(design14)
    block_spec = resolve_regime14_block_spec(
        block_id, int(seed), design=design14, runtime_args=runtime_args,
    )
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    load_dp_union_04_raw(dp_path, repo_root=repo_root)
    design = load_design(str(dp_path), repo_root=str(repo_root))
    cell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=float(block_spec["theta"]),
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=int(seed),
        arm_id=PRIMARY_ARM_ID,
    )
    raw = prepare_cell_run_spec(
        design, cell, repo_root=str(repo_root), num_epochs=num_epochs,
    )
    profile = load_covid_profile(repo_root=str(repo_root))
    apply_arm_controls_to_run_spec(
        raw, profile, float(block_spec["theta"]), _arm_controls_for_block(block_spec),
    )
    apply_regime1_structural_overrides(raw, block_spec)
    _apply_locked_sop_end_day(raw, block_spec)
    raw.setdefault("campaign_parameters", {}).update({
        "campaign_id": CAMPAIGN_ID,
        "block_id": block_id,
        "arm_label": block_spec["arm_label"],
        "arm_id": ARM_ID,
        "subclinical_predicate_mode": LOCKED_SUBCLINICAL_PREDICATE_MODE,
        "sop017_deddept_end_day": int(block_spec["sop017_deddept_end_day"]),
        "occupancy_mode": block_spec["occupancy_mode"],
        "cabin_occupancy_profile": block_spec["cabin_occupancy_profile"],
        "dp_feb19_21_disembarkation": bool(block_spec["dp_feb19_21_disembarkation"]),
        "dp_pass1_never_swabbed_only": False,
        "within_host_correlation": LOCKED_WITHIN_HOST_CORRELATION,
        "puhach_viable_exponent": LOCKED_PUHACH_VIABLE_EXPONENT,
    })
    validate_picard_run_spec_top_level_keys(raw)
    return raw


def _attach_regime14_metadata(
    payload: dict[str, Any],
    *,
    block_id: str,
    block_spec: Mapping[str, Any],
    seed: int,
    stratum: str,
    design_sha: str,
) -> dict[str, Any]:
    payload["campaign_id"] = CAMPAIGN_ID
    payload["block_id"] = block_id
    payload["contrast_id"] = block_spec["contrast_id"]
    payload["arm_label"] = block_spec["arm_label"]
    payload["arm_id"] = ARM_ID
    payload["biology_seed"] = int(seed)
    payload["crn_paired"] = True
    # Exact SHA-256 of campaigns/covid/regime14_clean_air_bridge_v1/design.json for
    # conflict-free ADV-156 4-field S3 fast-skip JSON body provenance parity.
    payload["design_sha256"] = design_sha
    payload["regime14_design_sha256"] = design_sha
    payload.setdefault("cell", {}).update({
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "arm_id": ARM_ID,
        "biology_seed": int(seed),
        "crn_paired": True,
        "prestratified_kagoshima_stratum": stratum,
        "kagoshima_stratum_verified": bool(payload.get("kagoshima_stratum_verified")),
    })
    role_day31 = extract_cell_role_stratified_day31(payload)
    if role_day31 is not None:
        payload["role_stratified_day31"] = role_day31
    payload["realized_generation_time_d0_15"] = extract_cell_realized_generation_time(payload)
    payload["cohort_forward_generation_time"] = extract_cell_cohort_forward_generation_time(payload)
    # Cycle 10 ADV-150: retired tautological recorded_onset_t4_crosswalk_day31 bounds are NOT emitted.
    payload.pop("recorded_onset_t4_crosswalk_day31", None)
    return payload


def run_regime14_covid_cell(
    block_id: str,
    seed: int,
    *,
    regime14_design_path: Path | str = DEFAULT_REGIME14_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one Regime 1.4 COVID clean-air bridge cell through ShipSimulation."""
    design14 = load_regime14_design(regime14_design_path)
    validate_regime14_design_constants(design14)
    block_spec = resolve_regime14_block_spec(
        block_id, int(seed), design=design14, runtime_args=runtime_args,
    )
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    raw_dp_design = load_dp_union_04_raw(dp_path, repo_root=repo_root)
    kag_cfg = raw_dp_design.get("kagoshima_excursion_balance") or {}
    kagoshima_day = int(kag_cfg.get("voyage_day", DEFAULT_KAGOSHIMA_VOYAGE_DAY))
    design = load_design(str(dp_path), repo_root=str(repo_root))
    theta = float(block_spec["theta"])
    stratum = str(block_spec["resolved_kagoshima_stratum"])
    cell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=theta,
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=int(seed),
        arm_id=PRIMARY_ARM_ID,
    )
    profile = load_covid_profile(repo_root=str(repo_root))
    controls = _arm_controls_for_block(block_spec)
    initial_berthing_holder: dict[str, Any] = {}

    def _capture_before_run(sim: Any) -> None:
        initial_berthing_holder.clear()
        initial_berthing_holder.update(_summarize_cabin_berthing(sim))
        _configure_kagoshima_before_run(sim, stratum, kagoshima_day)

    def _runner(des: Any, scell: ScreenCell) -> dict[str, Any]:
        raw = prepare_cell_run_spec(
            des, scell, num_epochs=num_epochs, repo_root=str(repo_root),
        )
        apply_arm_controls_to_run_spec(raw, profile, theta, controls)
        apply_regime1_structural_overrides(raw, block_spec)
        _apply_locked_sop_end_day(raw, block_spec)
        ledger = QuarantineAttributionLedger()
        observer = _KagoshimaExcursionObserver(ledger, kagoshima_voyage_day=kagoshima_day)
        sim = run_fit_spec(
            raw,
            repo_root=str(repo_root),
            epoch_observer=observer.observe,
            before_run=_capture_before_run,
        )
        out = cell_payload(des, scell, sim, ledger, raw)
        finalized = _finalize_cell_payload(
            out,
            sim=sim,
            ledger=ledger,
            observer=observer,
            raw=raw,
            profile=profile,
            theta=theta,
            seed=int(seed),
            resolved_stratum=stratum,
        )
        finalized["num_epochs"] = int(
            getattr(sim, "num_epochs", (raw.get("run") or {}).get("num_epochs")),
        )
        finalized["epoch_duration_hours"] = float(sim.clock.hours_per_epoch)
        finalized["infection_truth"] = _covid_infection_truth(sim)
        witness = _collect_regime1_witness(
            sim,
            block_spec,
            raw,
            kagoshima_day=kagoshima_day,
            initial_berthing=initial_berthing_holder,
        )
        witness["realized_emission_controls"] = _emission_arm_control_witness(finalized)
        finalized["regime1_witness"] = witness
        return finalized

    payload = run_cell(design, cell, runner=_runner)
    return _attach_regime14_metadata(
        payload,
        block_id=block_id,
        block_spec=block_spec,
        seed=int(seed),
        stratum=stratum,
        design_sha=regime14_design_sha256(regime14_design_path),
    )


def _runtime_args_from_namespace(args: argparse.Namespace) -> dict[str, Any]:
    runtime: dict[str, Any] = {
        "theta": args.theta,
        "sop017_deddept_end_day": args.sop017_deddept_end_day,
        "subclinical_predicate_mode": args.subclinical_predicate_mode,
        "occupancy_mode": args.occupancy_mode,
        "cabin_occupancy_profile": args.cabin_occupancy_profile,
        "kagoshima_stratum": args.kagoshima_stratum,
    }
    if args.dp_feb19_21_disembarkation is not None:
        runtime["dp_feb19_21_disembarkation"] = args.dp_feb19_21_disembarkation == "true"
    return {key: value for key, value in runtime.items() if value is not None}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--block", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--out", required=True)
    parser.add_argument("--design", default=DEFAULT_REGIME14_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--num-epochs", type=int, default=None)
    parser.add_argument("--theta", type=float, default=None)
    parser.add_argument("--dp-feb19-21-disembarkation", choices=("true", "false"), default=None)
    parser.add_argument("--sop017-deddept-end-day", type=int, default=None)
    parser.add_argument("--subclinical-predicate-mode", default=None)
    parser.add_argument("--occupancy-mode", default=None)
    parser.add_argument("--cabin-occupancy-profile", default=None)
    parser.add_argument("--kagoshima-stratum", default=None)
    return parser


def write_regime14_cell_payload(
    payload: Mapping[str, Any],
    out_dir: Path | str,
    block_id: str,
    seed: int,
) -> Path:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    target = out_path / regime1_artifact_name(block_id, seed)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    payload = run_regime14_covid_cell(
        args.block,
        args.seed,
        regime14_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        num_epochs=args.num_epochs,
        runtime_args=_runtime_args_from_namespace(args),
    )
    target = write_regime14_cell_payload(payload, args.out, args.block, args.seed)
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
