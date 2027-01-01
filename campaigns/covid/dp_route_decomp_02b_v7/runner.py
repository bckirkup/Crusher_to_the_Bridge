#!/usr/bin/env python3
"""Executable worker for COVID-DP-ROUTE-DECOMP-02b-v7 ship-agnostic combination factorial cells."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v7 import (  # noqa: E402
    ARM_DEFAULT_CONTROLS,
    ARM_SCHEDULE,
    ARMS,
    CAMPAIGN_ID,
    DP_TO_GM_TRANSFER_MATRIX,
    SHARED_PARAMETER_TOKENS,
    THETA_LATTICE,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    DEFAULT_DP_UNION_04_DESIGN_REL,
    DEFAULT_V7_DESIGN_REL,
    verify_design_thresholds_against_dp_union_04,
)
from campaigns.covid.dp_union_04.readout import PRIMARY_ARM_ID  # noqa: E402
from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    build_dp_union_04_run_spec,
    cell_artifact_name,
    format_theta_tag,
    run_paired_crn_seeding,
    run_single_cell,
)

THETA_MATCH_ABS_TOL = 1e-9
CONTROL_FLOAT_ABS_TOL = 1e-9
CUSTOM_OFFGRID_NAMESPACE = "custom_offgrid"
CUSTOM_RUN_NAMESPACE = "custom_runs"
DEFAULT_UNREGISTERED_PAIR_BUDGET_CAP = 60


def _registered_numeric_thetas(design: Mapping[str, Any]) -> tuple[float, ...]:
    raw = design.get("thetas")
    if isinstance(raw, (list, tuple)) and raw:
        return tuple(float(t) for t in raw)
    return THETA_LATTICE


def match_registered_theta(
    design: Mapping[str, Any],
    theta: float,
    *,
    abs_tol: float = THETA_MATCH_ABS_TOL,
) -> tuple[float | None, str | None]:
    """Compare numeric ``theta`` against the registered numeric schedule (never display tags)."""
    val = float(theta)
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"theta must be a finite positive number, got {theta!r}")
    for reg in _registered_numeric_thetas(design):
        if math.isclose(val, reg, rel_tol=0.0, abs_tol=abs_tol):
            return reg, format_theta_tag(reg)
    return None, None


def format_lossless_theta_tag(theta: float) -> str:
    """Lossless filesystem-safe numeric tag that never rounds off-grid values like 1780.001 to 1780."""
    val = float(theta)
    if not math.isfinite(val):
        raise ValueError(f"theta must be finite, got {theta!r}")
    dec = Decimal(str(val)).normalize()
    text = format(dec, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace("+", "").replace("-", "m").replace(".", "p")


def _custom_artifact_namespace(
    registered_theta: float | None,
    custom_run: bool,
) -> str | None:
    """Return isolated namespace for off-grid or custom-override runs, else None."""
    if registered_theta is None:
        return CUSTOM_OFFGRID_NAMESPACE
    if custom_run:
        return CUSTOM_RUN_NAMESPACE
    return None


def v7_cell_artifact_path(
    out_dir: Path,
    arm_id: str,
    theta: float,
    seed: int,
    *,
    kagoshima_stratum: str | None = None,
    registered_theta: float | None = None,
    custom_run: bool = False,
) -> Path:
    """Resolve collision-free cell artifact path; isolate custom/off-grid runs from registered names."""
    ns = _custom_artifact_namespace(registered_theta, custom_run)
    if ns is None and registered_theta is not None:
        return out_dir / cell_artifact_name(
            arm_id,
            registered_theta,
            seed,
            kagoshima_stratum=kagoshima_stratum,
        )
    theta_tag = (
        format_theta_tag(registered_theta)
        if registered_theta is not None
        else format_lossless_theta_tag(theta)
    )
    if kagoshima_stratum in ("ashore", "aboard"):
        fname = f"custom_cell_{arm_id}_t{theta_tag}_{kagoshima_stratum}_{int(seed)}.json"
    else:
        fname = f"custom_cell_{arm_id}_t{theta_tag}_{int(seed)}.json"
    return out_dir / (ns or CUSTOM_OFFGRID_NAMESPACE) / fname


def v7_cohort_artifact_path(
    out_dir: Path,
    arm_id: str,
    theta: float,
    *,
    registered_theta: float | None = None,
    custom_run: bool = False,
) -> Path:
    """Resolve collision-free cohort receipt path; isolate custom/off-grid runs from registered names."""
    ns = _custom_artifact_namespace(registered_theta, custom_run)
    if ns is None and registered_theta is not None:
        return out_dir / f"cohort_{arm_id}_t{format_theta_tag(registered_theta)}.json"
    theta_tag = (
        format_theta_tag(registered_theta)
        if registered_theta is not None
        else format_lossless_theta_tag(theta)
    )
    return out_dir / (ns or CUSTOM_OFFGRID_NAMESPACE) / f"custom_cohort_{arm_id}_t{theta_tag}.json"


def resolve_v7_arm_controls(
    arm_id: str,
    explicit_controls: Mapping[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Map a DECOMP-02b-v7 arm ID to ``(underlying_dp_union_04_arm_id, arm_controls)``."""
    if arm_id not in ARM_DEFAULT_CONTROLS:
        raise ValueError(f"Unknown DECOMP-02b-v7 arm_id {arm_id!r}; allowed: {ARMS}")
    merged = dict(ARM_DEFAULT_CONTROLS[arm_id])
    if explicit_controls:
        unknown = sorted(set(explicit_controls) - set(SHARED_PARAMETER_TOKENS))
        if unknown:
            raise ValueError(
                f"Unknown DECOMP-02b-v7 control token(s) {unknown}; allowed: {SHARED_PARAMETER_TOKENS}",
            )
        merged.update({k: v for k, v in explicit_controls.items() if v is not None})
    return PRIMARY_ARM_ID, merged


def _factorial_runtime_controls(controls: Mapping[str, Any]) -> dict[str, Any]:
    """Encode the frozen factorial legacy baseline explicitly for DP-UNION-04."""
    merged = dict(controls)
    if "subclinical_predicate_mode" not in merged:
        merged["subclinical_predicate_mode"] = "legacy"
    return merged


def _registered_controls_for_arm(
    arm_id: str,
    design: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if design is not None and isinstance(design.get("arms"), list):
        for entry in design["arms"]:
            if isinstance(entry, Mapping) and entry.get("arm_id") == arm_id:
                overrides = entry.get("overrides") or {}
                return {
                    token: overrides[token]
                    for token in SHARED_PARAMETER_TOKENS
                    if token in overrides and overrides[token] is not None
                }
    return dict(ARM_DEFAULT_CONTROLS[arm_id])


def _control_values_match(lhs: Any, rhs: Any) -> bool:
    if isinstance(lhs, bool) or isinstance(rhs, bool):
        return type(lhs) is type(rhs) and lhs == rhs
    if isinstance(lhs, (int, float)) and isinstance(rhs, (int, float)):
        return math.isclose(float(lhs), float(rhs), rel_tol=0.0, abs_tol=CONTROL_FLOAT_ABS_TOL)
    return lhs == rhs


def evaluate_execution_control_overrides(
    arm_id: str,
    explicit_controls: Mapping[str, Any] | None = None,
    *,
    num_epochs: int | None = None,
    design: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare resolved execution controls and epoch budget against the registered arm specification."""
    registered = _registered_controls_for_arm(arm_id, design=design)
    _, resolved = resolve_v7_arm_controls(arm_id, explicit_controls)
    modified_tokens: list[str] = []
    override_reasons: list[str] = []

    for token in sorted(set(registered) | set(resolved)):
        in_reg = token in registered
        in_res = token in resolved
        if in_reg != in_res or not _control_values_match(registered.get(token), resolved.get(token)):
            modified_tokens.append(token)
            override_reasons.append(f"arm_control:{token}")

    num_epochs_override = num_epochs is not None
    if num_epochs_override:
        override_reasons.append("num_epochs")

    is_custom = len(override_reasons) > 0
    return {
        "arm_id": arm_id,
        "registered_controls": registered,
        "resolved_controls": resolved,
        "modified_control_tokens": modified_tokens,
        "num_epochs": num_epochs,
        "num_epochs_override": num_epochs_override,
        "execution_controls_preregistered": not is_custom,
        "custom_execution_override": is_custom,
        "override_reasons": override_reasons,
    }


def build_v7_run_spec(
    theta: float,
    seed: int,
    *,
    arm_id: str = "arm_0_control",
    explicit_controls: Mapping[str, Any] | None = None,
    dp_union_04_design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Build a verified ShipSimulation run spec for any DECOMP-02b-v7 arm."""
    base_arm, controls = resolve_v7_arm_controls(arm_id, explicit_controls)
    raw = build_dp_union_04_run_spec(
        float(theta),
        int(seed),
        arm_id=base_arm,
        design_path=dp_union_04_design_path or (repo_root / DEFAULT_DP_UNION_04_DESIGN_REL),
        repo_root=repo_root,
        num_epochs=num_epochs,
        arm_controls=_factorial_runtime_controls(controls),
    )
    raw["decomp_02b_v7_arm_id"] = arm_id
    return raw


def run_v7_single_cell(
    theta: float,
    seed: int,
    *,
    arm_id: str = "arm_0_control",
    kagoshima_stratum: str = "ashore",
    explicit_controls: Mapping[str, Any] | None = None,
    v7_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Execute one DECOMP-02b-v7 cell after verifying zero goalpost shift on design.json."""
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    v7_path = (
        Path(v7_design_path)
        if v7_design_path is not None
        else repo_root / DEFAULT_V7_DESIGN_REL
    )
    th_check = verify_design_thresholds_against_dp_union_04(
        v7_path, dp_path, repo_root=repo_root,
    )
    if not th_check["zero_goalpost_shifts_verified"]:
        raise ValueError(
            f"DECOMP-02b-v7 threshold verification failed: {th_check['failures']}",
        )
    base_arm, controls = resolve_v7_arm_controls(arm_id, explicit_controls)
    payload = run_single_cell(
        float(theta),
        int(seed),
        arm_id=base_arm,
        design_path=dp_path,
        repo_root=repo_root,
        num_epochs=num_epochs,
        kagoshima_stratum=kagoshima_stratum,
        arm_controls=_factorial_runtime_controls(controls),
        output_arm_label=arm_id,
    )
    payload["campaign_id"] = CAMPAIGN_ID
    payload["decomp_02b_v7_arm_id"] = arm_id
    payload["dp_to_gm_transfer_class"] = DP_TO_GM_TRANSFER_MATRIX[arm_id]
    payload["biology_seed"] = int(seed)
    payload["crn_paired"] = True
    payload.setdefault("cell", {})["biology_seed"] = int(seed)
    payload["cell"]["crn_paired"] = True
    payload["cell"]["prestratified_kagoshima_stratum"] = kagoshima_stratum
    return payload


def _controls_from_args(args: argparse.Namespace) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for token in SHARED_PARAMETER_TOKENS:
        val = getattr(args, token, None)
        if val is None or val is False:
            continue
        out[token] = val
    return out


def load_v7_design(
    design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Load DECOMP-02b-v7 design.json from an explicit or default repo-relative path."""
    path = Path(design_path) if design_path is not None else repo_root / DEFAULT_V7_DESIGN_REL
    if not path.is_absolute():
        path = repo_root / path
    return json.loads(path.read_text(encoding="utf-8"))


def _registered_strata_for_coordinate(
    design: Mapping[str, Any],
    arm_id: str,
    theta: float,
) -> tuple[str, ...]:
    """Return registered strata for numeric ``(arm_id, theta)`` from design.json (fallback ARM_SCHEDULE)."""
    matched_theta, _ = match_registered_theta(design, theta)
    if matched_theta is None:
        return ()
    arms = design.get("arms")
    if isinstance(arms, list) and arms:
        for entry in arms:
            if not (isinstance(entry, Mapping) and entry.get("arm_id") == arm_id):
                continue
            arm_thetas = entry.get("thetas")
            if isinstance(arm_thetas, list) and not any(
                math.isclose(float(t), matched_theta, rel_tol=0.0, abs_tol=THETA_MATCH_ABS_TOL)
                for t in arm_thetas
            ):
                return ()
            by_theta = entry.get("strata_by_theta") or {}
            matched_strata: list[str] = []
            for key, raw_strata in by_theta.items():
                if math.isclose(float(key), matched_theta, rel_tol=0.0, abs_tol=THETA_MATCH_ABS_TOL):
                    matched_strata.extend(str(s) for s in (raw_strata or ()))
            return tuple(dict.fromkeys(matched_strata))
        return ()
    return tuple(
        dict.fromkeys(
            stratum
            for sched_arm, sched_theta, stratum in ARM_SCHEDULE
            if sched_arm == arm_id
            and math.isclose(float(sched_theta), matched_theta, rel_tol=0.0, abs_tol=THETA_MATCH_ABS_TOL)
        ),
    )


def _lookup_registered_seed_pool(
    design: Mapping[str, Any],
    matched_theta: float | None,
) -> list[int]:
    """Return registered biology seed pool ONLY for a numerically matched registered theta."""
    if matched_theta is None:
        return []
    crn = design.get("crn_pairing") or {}
    by_theta = crn.get("biology_seeds_by_theta") or {}
    for key, raw_pool in by_theta.items():
        if math.isclose(float(key), matched_theta, rel_tol=0.0, abs_tol=THETA_MATCH_ABS_TOL):
            return [int(s) for s in (raw_pool or ())]
    return []


def _resolve_validated_pair_budget(
    *,
    paired_registered: bool,
    prereg_n: int | None,
    resolved_n: int,
    arm_id: str,
    requested_theta: float,
) -> tuple[int, int]:
    """Return (max_pairs, validated_seed_budget_cap) and enforce resolved_n within bounds."""
    max_pairs, validated_seed_budget_cap = _resolve_validated_pair_budget(
        paired_registered=paired_registered,
        prereg_n=prereg_n,
        resolved_n=resolved_n,
        arm_id=arm_id,
        requested_theta=requested_theta,
    )
    return max_pairs, validated_seed_budget_cap


def resolve_preregistered_cohort_seeding(
    design: Mapping[str, Any],
    *,
    arm_id: str,
    theta: float,
    seed_base: int | None = None,
    n_pairs: int | None = None,
    allow_custom_paired: bool = False,
) -> dict[str, Any]:
    """Resolve paired ashore+aboard CRN seeding, rejecting off-grid or unscheduled coordinates by default."""
    requested_theta = float(theta)
    matched_theta, canonical_tag = match_registered_theta(design, requested_theta)
    on_grid = matched_theta is not None
    registered_strata = _registered_strata_for_coordinate(design, arm_id, requested_theta)
    paired_registered = on_grid and {"ashore", "aboard"}.issubset(registered_strata)

    if not on_grid and not allow_custom_paired:
        raise ValueError(
            f"Requested theta={requested_theta!r} is off-grid (not in registered numeric schedule "
            f"{list(_registered_numeric_thetas(design))!r}); pass allow_custom_paired=True / "
            f"--allow-custom-paired with explicit --seed-base and --n-pairs for custom off-grid runs",
        )
    if not paired_registered and not allow_custom_paired:
        raise ValueError(
            f"Paired CRN coordinate (arm_id={arm_id!r}, theta={canonical_tag!r}) is not pre-registered "
            f"for both ashore and aboard strata in v7 schedule "
            f"(registered_strata={list(registered_strata)!r}); pass allow_custom_paired=True / "
            f"--allow-custom-paired to opt in as a custom run",
        )

    pool = _lookup_registered_seed_pool(design, matched_theta)
    prereg_base = pool[0] if (paired_registered and pool) else None
    prereg_n = len(pool) if (paired_registered and pool) else None

    override_fields: list[str] = []
    if not on_grid:
        override_fields.append("off_grid_theta")
    if not paired_registered:
        override_fields.append("unscheduled_paired_coordinate")
        if not pool and (seed_base is None or n_pairs is None):
            raise ValueError(
                f"No pre-registered biology seed pool in design.json for custom paired run "
                f"arm={arm_id!r}, theta={requested_theta!r}; pass explicit --seed-base and --n-pairs",
            )
        resolved_base = int(seed_base) if seed_base is not None else pool[0]
        resolved_n = int(n_pairs) if n_pairs is not None else len(pool)
        if seed_base is not None:
            override_fields.append("seed_base")
        if n_pairs is not None:
            override_fields.append("n_pairs")
    elif prereg_base is None or prereg_n is None:
        if seed_base is None or n_pairs is None:
            raise ValueError(
                f"No pre-registered biology seed pool in design.json for arm={arm_id!r}, "
                f"theta={canonical_tag!r}; pass explicit --seed-base and --n-pairs for custom runs",
            )
        resolved_base = int(seed_base)
        resolved_n = int(n_pairs)
        override_fields.extend(["unregistered_cohort", "seed_base", "n_pairs"])
    else:
        resolved_base = prereg_base if seed_base is None else int(seed_base)
        resolved_n = prereg_n if n_pairs is None else int(n_pairs)
        if resolved_base != prereg_base:
            override_fields.append("seed_base")
        if resolved_n != prereg_n:
            override_fields.append("n_pairs")

    max_pairs = (
        int(prereg_n)
        if (paired_registered and prereg_n is not None)
        else DEFAULT_UNREGISTERED_PAIR_BUDGET_CAP
    )
    validated_seed_budget_cap = 2 * max_pairs
    if resolved_n < 1:
        raise ValueError(f"n_pairs must be >= 1, got {resolved_n}")
    if resolved_n > max_pairs:
        raise ValueError(
            f"Requested n_pairs={resolved_n} exceeds validated paired execution budget cap "
            f"({max_pairs} pairs / {validated_seed_budget_cap} cells) for "
            f"(arm_id={arm_id!r}, theta={requested_theta!r})",
        )

    is_custom = len(override_fields) > 0
    artifact_tag = (
        canonical_tag
        if canonical_tag is not None
        else f"custom_{format_lossless_theta_tag(requested_theta)}"
    )
    artifact_ns = _custom_artifact_namespace(matched_theta, is_custom)
    return {
        "requested_theta": requested_theta,
        "matched_registered_theta": matched_theta,
        "on_registered_theta_grid": on_grid,
        "artifact_theta_tag": artifact_tag,
        "artifact_namespace": artifact_ns,
        "seed_base": resolved_base,
        "n_pairs": resolved_n,
        "preregistered_seed_base": prereg_base,
        "preregistered_n_pairs": prereg_n,
        "validated_pair_budget_cap": max_pairs,
        "validated_seed_budget_cap": validated_seed_budget_cap,
        "registered_strata": list(registered_strata),
        "paired_coordinate_registered": paired_registered,
        "preregistered": not is_custom,
        "preregistered_cohort_seeding": not is_custom,
        "custom_run": is_custom,
        "custom_seeding_override": is_custom,
        "custom_override_fields": override_fields,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("single", "paired_crn"), default="single")
    parser.add_argument("--design", default=DEFAULT_V7_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", default="arm_0_control", choices=ARMS)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--seed-base", type=int, default=None)
    parser.add_argument("--n-pairs", type=int, default=None)
    parser.add_argument(
        "--allow-custom-paired",
        action="store_true",
        help="Explicit opt-in for off-grid theta or unscheduled paired_crn coordinates (marks receipt preregistered=False and isolates off-grid artifacts).",
    )
    parser.add_argument(
        "--kagoshima-stratum",
        choices=("ashore", "aboard"),
        default="ashore",
    )
    parser.add_argument("--subclinical-predicate-mode", default=None)
    parser.add_argument("--dp-pass1-never-swabbed-only", action="store_true")
    parser.add_argument("--dp-feb19-21-disembarkation", action="store_true")
    parser.add_argument("--pcr-sensitivity-mode", default=None)
    parser.add_argument("--pcr-ct-coupled", action="store_true")
    parser.add_argument("--post-day21-rna-clearance-tail", action="store_true")
    parser.add_argument("--puhach-viable-exponent", type=float, default=None)
    parser.add_argument("--within-host-correlation", type=float, default=None)
    parser.add_argument("--out", required=True)
    parser.add_argument("--num-epochs", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    controls = _controls_from_args(args)
    v7_design = Path(args.design)
    if not v7_design.is_absolute():
        v7_design = _REPO_ROOT / v7_design
    dp_design = Path(args.dp_union_04_design)
    if not dp_design.is_absolute():
        dp_design = _REPO_ROOT / dp_design
    design_data = load_v7_design(v7_design)

    if args.mode == "single":
        if args.seed is None:
            parser.error("--seed is required when --mode single")
        matched_theta, _ = match_registered_theta(design_data, args.theta)
        if matched_theta is None and not args.allow_custom_paired:
            raise ValueError(
                f"Requested theta={float(args.theta)!r} is off-grid (not in registered numeric "
                f"schedule {list(_registered_numeric_thetas(design_data))!r}); pass "
                f"--allow-custom-paired to opt in as a custom off-grid run",
            )
        payload = run_v7_single_cell(
            args.theta,
            args.seed,
            arm_id=args.arm,
            kagoshima_stratum=args.kagoshima_stratum,
            explicit_controls=controls or None,
            v7_design_path=v7_design,
            dp_union_04_design_path=dp_design,
            num_epochs=args.num_epochs,
        )
        target = v7_cell_artifact_path(
            out_dir,
            args.arm,
            args.theta,
            args.seed,
            kagoshima_stratum=args.kagoshima_stratum,
            registered_theta=matched_theta,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE {target}")
        return 0

    seeding_cfg = resolve_preregistered_cohort_seeding(
        design_data,
        arm_id=args.arm,
        theta=args.theta,
        seed_base=args.seed_base,
        n_pairs=args.n_pairs,
        allow_custom_paired=bool(args.allow_custom_paired),
    )
    exec_audit = evaluate_execution_control_overrides(
        args.arm,
        controls or None,
        num_epochs=args.num_epochs,
        design=design_data,
    )
    matched_theta = seeding_cfg["matched_registered_theta"]
    top_preregistered = bool(seeding_cfg["preregistered"]) and bool(
        exec_audit["execution_controls_preregistered"],
    )
    top_custom_run = not top_preregistered
    top_artifact_ns = _custom_artifact_namespace(matched_theta, top_custom_run)
    cohort = run_paired_crn_seeding(
        theta=args.theta,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="ashore": run_v7_single_cell(
            th,
            sd,
            arm_id=arm,
            kagoshima_stratum=kagoshima_stratum,
            explicit_controls=controls or None,
            v7_design_path=v7_design,
            dp_union_04_design_path=dp_design,
            num_epochs=args.num_epochs,
        ),
        arm_id=args.arm,
        n_pairs=seeding_cfg["n_pairs"],
        seed_base=seeding_cfg["seed_base"],
        seed_budget_cap=int(seeding_cfg["validated_seed_budget_cap"]),
    )
    for cell_data in cohort["cells"]:
        seed = int(cell_data["cell"]["seed"])
        stratum = str(cell_data["cell"]["prestratified_kagoshima_stratum"])
        target = v7_cell_artifact_path(
            out_dir,
            args.arm,
            args.theta,
            seed,
            kagoshima_stratum=stratum,
            registered_theta=matched_theta,
            custom_run=top_custom_run,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(cell_data, indent=2) + "\n", encoding="utf-8")

    summary = {k: v for k, v in cohort.items() if k != "cells"}
    summary["preregistered"] = top_preregistered
    summary["custom_run"] = top_custom_run
    summary["artifact_theta_tag"] = seeding_cfg["artifact_theta_tag"]
    summary["artifact_namespace"] = top_artifact_ns
    summary["custom_run_reasons"] = list(
        dict.fromkeys(
            list(seeding_cfg["custom_override_fields"])
            + list(exec_audit["override_reasons"]),
        ),
    )
    summary["seeding_resolution"] = seeding_cfg
    summary["execution_control_audit"] = exec_audit

    summary_path = v7_cohort_artifact_path(
        out_dir,
        args.arm,
        args.theta,
        registered_theta=matched_theta,
        custom_run=top_custom_run,
    )
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {summary_path} ({cohort['n_seeds_run']} cells, {cohort['n_founder']} founders)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
