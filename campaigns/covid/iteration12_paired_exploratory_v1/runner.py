#!/usr/bin/env python3
"""Worker for the paired Iteration 1.2 COVID exploratory campaign."""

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
from campaigns.covid.iteration12_paired_exploratory_v1 import (  # noqa: E402
    ARM_ID,
    BASE_ARM_CONTROLS,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    EPOCH_DURATION_HOURS,
    PATHOGEN_ID,
    PRIMARY_TESTS,
    PRODUCTION_NUM_EPOCHS,
    PROTOCOLS_PATH,
    REFERENCE_THETA,
    SCHEDULED_PROTOCOL_ID,
    SEED_BASE,
    STRATUM,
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

DEFAULT_ITERATION12_DESIGN_REL = "campaigns/covid/iteration12_paired_exploratory_v1/design.json"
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


def load_iteration12_design(path: Path | str = DEFAULT_ITERATION12_DESIGN_REL) -> dict[str, Any]:
    """Load the pre-registered Iteration 1.2 design JSON."""
    design_path = _resolve_repo_path(path)
    payload = strict_json_loads(design_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"iteration12 design is not a JSON object: {design_path}")
    return payload


def iteration12_design_sha256(path: Path | str = DEFAULT_ITERATION12_DESIGN_REL) -> str:
    """SHA-256 digest of the pre-registered Iteration 1.2 design JSON."""
    return hashlib.sha256(_resolve_repo_path(path).read_bytes()).hexdigest()


def _float_design_value(design: Mapping[str, Any], key: str) -> float:
    try:
        return float(design.get(key))
    except (TypeError, ValueError):
        return float("nan")


def _design_scalar_errors(design: Mapping[str, Any]) -> list[str]:
    scalar_expectations = {
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "pathogen_id": PATHOGEN_ID,
        "arm_id": ARM_ID,
        "stratum": STRATUM,
        "platform_id": "diamond_princess",
        "scenario_id": "diamond_princess_2020",
        "scheduled_protocol_id": SCHEDULED_PROTOCOL_ID,
        "production_num_epochs": PRODUCTION_NUM_EPOCHS,
    }
    errors = [
        f"{key}: {design.get(key)!r} != {expected!r}"
        for key, expected in scalar_expectations.items()
        if design.get(key) != expected
    ]
    epoch_hours = _float_design_value(design, "epoch_duration_hours")
    if not math.isclose(epoch_hours, EPOCH_DURATION_HOURS, rel_tol=0.0, abs_tol=1e-12):
        errors.append("epoch_duration_hours mismatch")
    reference_theta = _float_design_value(design, "reference_theta")
    if not math.isclose(reference_theta, REFERENCE_THETA, rel_tol=0.0, abs_tol=1e-12):
        errors.append("reference_theta mismatch")
    if design.get("require_multiday_canary_saturation") is not True:
        errors.append("require_multiday_canary_saturation must be true")
    if design.get("saturation_canary_min_days") != 16:
        errors.append("saturation_canary_min_days is not 16")
    return errors


def _design_binding_errors(design: Mapping[str, Any]) -> list[str]:
    errors = []
    execution_inheritance = design.get("execution_inheritance") or {}
    if execution_inheritance.get("campaign_arm_context") != ARM_ID:
        errors.append("execution_inheritance.campaign_arm_context mismatch")
    if execution_inheritance.get("dp_union04_executable_arm_id") != PRIMARY_ARM_ID:
        errors.append("execution_inheritance.dp_union04_executable_arm_id mismatch")
    protocol_binding = design.get("protocol_binding") or {}
    if protocol_binding.get("protocols_path") != PROTOCOLS_PATH:
        errors.append("protocol_binding.protocols_path mismatch")
    if protocol_binding.get("scheduled_protocol_id") != SCHEDULED_PROTOCOL_ID:
        errors.append("protocol_binding.scheduled_protocol_id mismatch")
    seed_schedule = design.get("seed_schedule") or {}
    if seed_schedule.get("seed_base") != SEED_BASE:
        errors.append("seed_schedule.seed_base mismatch")
    prestrat = seed_schedule.get("kagoshima_prestratification") or {}
    if prestrat.get("mode") != STRATUM:
        errors.append("seed_schedule.kagoshima_prestratification.mode mismatch")
    if dict(design.get("base_arm_controls") or {}) != BASE_ARM_CONTROLS:
        errors.append("base_arm_controls differ from the exact Iteration 1.2 control bundle")
    return errors


def _expected_design_contrasts() -> dict[str, dict[str, Any]]:
    return {
        "subclinical_predicate_mode": {
            "blocks": [
                "subclin_legacy_empirical_t2320",
                "subclin_clinical_only_empirical_t2320",
            ],
            "direction": "clinical_only minus legacy",
        },
        "c1_symmetric_sop_end34": {
            "blocks": [
                "c1sym_disembark_off_end34_empirical_t2320",
                "c1sym_disembark_on_end34_empirical_t2320",
            ],
            "direction": "disembarkation on minus off",
        },
    }


def _design_contrast_errors(design: Mapping[str, Any]) -> list[str]:
    expected_contrasts = _expected_design_contrasts()
    contrasts = design.get("contrasts") or {}
    if set(contrasts) != set(expected_contrasts):
        return ["contrasts keys differ from frozen Iteration 1.2 contrasts"]
    return [
        f"contrasts.{contrast_id}.{key} mismatch"
        for contrast_id, expected in expected_contrasts.items()
        for key, expected_value in expected.items()
        if (contrasts.get(contrast_id) or {}).get(key) != expected_value
    ]


def _design_block_errors(design: Mapping[str, Any]) -> list[str]:
    errors = []
    if list(design.get("retired_pass1_levers_excluded") or []) != list(RETIRED_PASS1_LEVERS):
        errors.append("retired Pass-1 lever exclusion list mismatch")
    if dict(design.get("blocks") or {}) != copy.deepcopy(BLOCK_SPECS):
        errors.append("blocks differ from frozen Iteration 1.2 module constants")
    reporting = design.get("frozen_reporting_contract") or {}
    if reporting.get("primary_family_size") != len(PRIMARY_TESTS):
        errors.append("frozen_reporting_contract.primary_family_size mismatch")
    return errors


def _power_test_row_errors(index: int, actual: Any, expected: Mapping[str, Any]) -> list[str]:
    if not isinstance(actual, Mapping):
        return [f"power_analysis.tests[{index}] malformed"]
    return [
        f"power_analysis.tests[{index}].{key} mismatch"
        for key in ("id", "contrast_id", "endpoint", "estimand")
        if actual.get(key) != expected[key]
    ]


def _design_power_errors(design: Mapping[str, Any]) -> list[str]:
    power_tests = (design.get("power_analysis") or {}).get("tests") or []
    if len(power_tests) != len(PRIMARY_TESTS):
        return ["power_analysis.tests length mismatch"]
    errors = []
    for index, (actual, expected) in enumerate(zip(power_tests, PRIMARY_TESTS, strict=True)):
        errors.extend(_power_test_row_errors(index, actual, expected))
    return errors


_EXPECTED_EVIDENCE_CONTRACT_KEYS = {
    "scalar_only_block_args",
    "canonical_receipt_compatibility",
    "role_key_consistency",
    "nondegeneracy_criteria",
    "platform_realization_checks",
    "fail_closed_reduction",
}
_EXPECTED_FAILURE_TAXONOMY_KEYS = {
    "admissible_cell",
    "scientifically_inadmissible_cell",
    "batch_or_worker_failure",
    "duplicate_or_unfrozen_evidence",
    "zero_infection_cell",
    "nonfounder_cell",
    "undefined_endpoint",
    "degenerate_canary",
    "saturation_burnout",
    "operational_receipt_failure",
    "analysis_outcome_not_failure",
}


def _design_evidence_contract_errors(design: Mapping[str, Any]) -> list[str]:
    errors = []
    evidence_contract = design.get("evidence_contract")
    if not isinstance(evidence_contract, Mapping):
        errors.append("evidence_contract missing or malformed")
    elif set(evidence_contract) != _EXPECTED_EVIDENCE_CONTRACT_KEYS:
        errors.append("evidence_contract keys differ from the frozen Iteration 1.2 evidence contract")
    taxonomy = design.get("admissibility_failure_taxonomy")
    if not isinstance(taxonomy, Mapping):
        errors.append("admissibility_failure_taxonomy missing or malformed")
    elif set(taxonomy) != _EXPECTED_FAILURE_TAXONOMY_KEYS:
        errors.append("admissibility_failure_taxonomy keys differ from the frozen Iteration 1.2 taxonomy")
    return errors


def validate_iteration12_design_constants(design: Mapping[str, Any]) -> None:
    """Fail closed when the linked frozen design drifts from campaign constants."""
    errors = []
    errors.extend(_design_scalar_errors(design))
    errors.extend(_design_binding_errors(design))
    errors.extend(_design_contrast_errors(design))
    errors.extend(_design_block_errors(design))
    errors.extend(_design_power_errors(design))
    errors.extend(_design_evidence_contract_errors(design))
    if errors:
        raise ValueError("frozen Iteration 1.2 design constants mismatch: " + "; ".join(errors))


def _validate_runtime_values(spec: Mapping[str, Any], runtime_args: Mapping[str, Any]) -> None:
    for key, caster in _RUNTIME_SCALAR_CASTERS.items():
        expected = spec.get(key)
        value = runtime_args.get(key)
        if expected is None or value is None:
            continue
        if caster is bool:
            matches = isinstance(value, bool) and value is bool(expected)
        elif caster is float:
            matches = math.isclose(float(value), float(expected), rel_tol=0.0, abs_tol=1e-12)
        else:
            matches = caster(value) == caster(expected)
        if not matches:
            raise ValueError(f"runtime arg {key!r} value {value!r} != frozen {expected!r}")


def _validate_runtime_scalar_args(
    spec: Mapping[str, Any],
    runtime_args: Mapping[str, Any] | None,
) -> None:
    runtime_args = dict(runtime_args or {})
    unknown = sorted(set(runtime_args) - set(_RUNTIME_SCALAR_CASTERS))
    if unknown:
        raise ValueError(f"Unknown Iteration 1.2 runtime scalar args: {unknown}")
    missing_required = sorted(
        key for key in _RUNTIME_SCALAR_CASTERS
        if spec.get(key) is not None and key not in runtime_args
    )
    if missing_required:
        raise ValueError(f"Missing required Iteration 1.2 runtime scalar args: {missing_required}")
    _validate_runtime_values(spec, runtime_args)


def resolve_iteration12_block_spec(
    block_id: str,
    seed: int,
    *,
    design: Mapping[str, Any],
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and return the pre-registered block spec for ``(block_id, seed)``."""
    blocks = design.get("blocks") or {}
    if block_id not in blocks:
        raise ValueError(
            f"Unknown Iteration 1.2 COVID block_id {block_id!r}; allowed: {sorted(blocks)}",
        )
    spec = copy.deepcopy(dict(blocks[block_id]))
    for retired in RETIRED_PASS1_LEVERS:
        if bool(spec.get(retired)):
            raise ValueError(f"Forbidden Pass-1 lever {retired!r} is forbidden in {CAMPAIGN_ID}")
    occ_mode = str(spec.get("occupancy_mode", ""))
    if occ_mode not in OCCUPANCY_MODES or occ_mode != "empirical_dp_variable":
        raise ValueError(f"Iteration 1.2 requires empirical_dp_variable occupancy, got {occ_mode!r}")
    expected_profile = _expected_occupancy_profile(occ_mode)
    if str(spec.get("cabin_occupancy_profile")) != expected_profile:
        raise ValueError(
            f"cabin_occupancy_profile must be {expected_profile!r} for occupancy_mode {occ_mode!r}",
        )
    allowed_seeds = [int(s) for s in (spec.get("seeds") or [])]
    if int(seed) not in allowed_seeds:
        raise ValueError(
            f"seed={seed!r} is not in the pre-registered seed list for block {block_id!r}",
        )
    _validate_runtime_scalar_args(spec, runtime_args)
    mode = str(spec.get("kagoshima_stratum") or "")
    if mode != STRATUM:
        raise ValueError(f"kagoshima_stratum must be frozen mode {STRATUM!r}, got {mode!r}")
    spec["kagoshima_stratum_mode"] = mode
    spec["resolved_kagoshima_stratum"] = preassigned_kagoshima_stratum_for_seed(
        int(seed),
        seed_base=SEED_BASE,
    )
    return spec


def _arm_controls_for_block(block_spec: Mapping[str, Any]) -> dict[str, Any]:
    controls = dict(BASE_ARM_CONTROLS)
    for retired in RETIRED_PASS1_LEVERS:
        if bool(controls.get(retired)):
            raise ValueError(f"Forbidden Pass-1 lever {retired!r} is forbidden in {CAMPAIGN_ID}")
    controls["subclinical_predicate_mode"] = str(block_spec["subclinical_predicate_mode"])
    controls["dp_feb19_21_disembarkation"] = bool(block_spec["dp_feb19_21_disembarkation"])
    return controls


def _apply_symmetric_sop_end_day(raw: dict[str, Any], block_spec: Mapping[str, Any]) -> None:
    cfg_ov = raw.setdefault("config_overrides", {})
    raw["config_overrides"] = apply_scheduled_protocol_end_day(
        cfg_ov,
        protocol_id=SCHEDULED_PROTOCOL_ID,
        end_day=int(block_spec["sop017_deddept_end_day"]),
    )


def build_iteration12_covid_run_spec(
    block_id: str,
    seed: int,
    *,
    iteration12_design_path: Path | str = DEFAULT_ITERATION12_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a verified ShipSimulation run spec for one Iteration 1.2 cell."""
    design12 = load_iteration12_design(iteration12_design_path)
    validate_iteration12_design_constants(design12)
    block_spec = resolve_iteration12_block_spec(
        block_id, int(seed), design=design12, runtime_args=runtime_args,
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
    _apply_symmetric_sop_end_day(raw, block_spec)
    raw.setdefault("campaign_parameters", {}).update({
        "campaign_id": CAMPAIGN_ID,
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "arm_id": ARM_ID,
        "subclinical_predicate_mode": block_spec["subclinical_predicate_mode"],
        "sop017_deddept_end_day": int(block_spec["sop017_deddept_end_day"]),
        "occupancy_mode": block_spec["occupancy_mode"],
        "cabin_occupancy_profile": block_spec["cabin_occupancy_profile"],
        "oa_fraction": block_spec["oa_fraction"],
        "balcony_ach": block_spec["balcony_ach"],
        "dp_feb19_21_disembarkation": bool(block_spec["dp_feb19_21_disembarkation"]),
        "dp_pass1_never_swabbed_only": False,
    })
    validate_picard_run_spec_top_level_keys(raw)
    return raw


def run_iteration12_covid_cell(
    block_id: str,
    seed: int,
    *,
    iteration12_design_path: Path | str = DEFAULT_ITERATION12_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one Iteration 1.2 COVID cell through ShipSimulation."""
    design12 = load_iteration12_design(iteration12_design_path)
    validate_iteration12_design_constants(design12)
    block_spec = resolve_iteration12_block_spec(
        block_id, int(seed), design=design12, runtime_args=runtime_args,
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

    def _capture_initial_berthing_before_run(sim: Any) -> None:
        initial_berthing_holder.clear()
        initial_berthing_holder.update(_summarize_cabin_berthing(sim))
        _configure_kagoshima_before_run(sim, stratum, kagoshima_day)

    def _runner(des: Any, scell: ScreenCell) -> dict[str, Any]:
        raw = prepare_cell_run_spec(
            des, scell, num_epochs=num_epochs, repo_root=str(repo_root),
        )
        apply_arm_controls_to_run_spec(raw, profile, theta, controls)
        apply_regime1_structural_overrides(raw, block_spec)
        _apply_symmetric_sop_end_day(raw, block_spec)
        ledger = QuarantineAttributionLedger()
        observer = _KagoshimaExcursionObserver(ledger, kagoshima_voyage_day=kagoshima_day)
        sim = run_fit_spec(
            raw,
            repo_root=str(repo_root),
            epoch_observer=observer.observe,
            before_run=_capture_initial_berthing_before_run,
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
    payload["campaign_id"] = CAMPAIGN_ID
    payload["block_id"] = block_id
    payload["contrast_id"] = block_spec["contrast_id"]
    payload["arm_label"] = block_spec["arm_label"]
    payload["arm_id"] = ARM_ID
    payload["biology_seed"] = int(seed)
    payload["crn_paired"] = True
    payload["iteration12_design_sha256"] = iteration12_design_sha256(iteration12_design_path)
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
    return payload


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
    parser.add_argument("--block", required=True, help="Pre-registered Iteration 1.2 block ID")
    parser.add_argument("--seed", required=True, type=int, help="Pre-registered seed")
    parser.add_argument("--out", required=True, help="Output directory for cell JSON")
    parser.add_argument("--design", default=DEFAULT_ITERATION12_DESIGN_REL)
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


def write_iteration12_cell_payload(
    payload: Mapping[str, Any],
    out_dir: Path | str,
    block_id: str,
    seed: int,
) -> Path:
    """Write one per-cell artifact using the canonical entrypoint JSON shape."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    target = out_path / regime1_artifact_name(block_id, seed)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    payload = run_iteration12_covid_cell(
        args.block,
        args.seed,
        iteration12_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        num_epochs=args.num_epochs,
        runtime_args=_runtime_args_from_namespace(args),
    )
    target = write_iteration12_cell_payload(payload, args.out, args.block, args.seed)
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
