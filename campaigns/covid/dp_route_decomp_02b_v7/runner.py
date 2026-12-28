#!/usr/bin/env python3
"""Executable worker for COVID-DP-ROUTE-DECOMP-02b-v7 ship-agnostic combination factorial cells."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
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
        arm_controls=controls or None,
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
        arm_controls=controls or None,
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
    theta_tag: str,
) -> tuple[str, ...]:
    """Return registered strata for ``(arm_id, theta_tag)`` from design.json (fallback ARM_SCHEDULE)."""
    arms = design.get("arms")
    if isinstance(arms, list) and arms:
        for entry in arms:
            if isinstance(entry, Mapping) and entry.get("arm_id") == arm_id:
                by_theta = entry.get("strata_by_theta") or {}
                raw_strata = by_theta.get(theta_tag) or ()
                return tuple(dict.fromkeys(str(s) for s in raw_strata))
        return ()
    return tuple(
        dict.fromkeys(
            stratum
            for sched_arm, sched_theta, stratum in ARM_SCHEDULE
            if sched_arm == arm_id and format_theta_tag(sched_theta) == theta_tag
        ),
    )


def resolve_preregistered_cohort_seeding(
    design: Mapping[str, Any],
    *,
    arm_id: str,
    theta: float,
    seed_base: int | None = None,
    n_pairs: int | None = None,
    allow_custom_paired: bool = False,
) -> dict[str, Any]:
    """Resolve paired ashore+aboard CRN seeding, rejecting unscheduled paired coordinates by default."""
    crn = design.get("crn_pairing") or {}
    theta_tag = format_theta_tag(theta)
    registered_strata = _registered_strata_for_coordinate(design, arm_id, theta_tag)
    paired_registered = {"ashore", "aboard"}.issubset(registered_strata)

    if not paired_registered and not allow_custom_paired:
        raise ValueError(
            f"Paired CRN coordinate (arm_id={arm_id!r}, theta={theta_tag!r}) is not pre-registered "
            f"for both ashore and aboard strata in v7 schedule "
            f"(registered_strata={list(registered_strata)!r}); pass allow_custom_paired=True / "
            f"--allow-custom-paired to opt in as a custom run",
        )

    by_theta = crn.get("biology_seeds_by_theta") or {}
    pool = [int(s) for s in (by_theta.get(theta_tag) or ())]
    prereg_base = pool[0] if (paired_registered and pool) else None
    prereg_n = len(pool) if (paired_registered and pool) else None

    override_fields: list[str] = []
    if not paired_registered:
        override_fields.append("unscheduled_paired_coordinate")
        if not pool and (seed_base is None or n_pairs is None):
            raise ValueError(
                f"No pre-registered biology seed pool in design.json for custom paired run "
                f"arm={arm_id!r}, theta={theta_tag!r}; pass explicit --seed-base and --n-pairs",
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
                f"theta={theta_tag!r}; pass explicit --seed-base and --n-pairs for custom runs",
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

    is_custom = len(override_fields) > 0
    return {
        "seed_base": resolved_base,
        "n_pairs": resolved_n,
        "preregistered_seed_base": prereg_base,
        "preregistered_n_pairs": prereg_n,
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
        help="Explicit opt-in to run paired_crn on an unscheduled (arm, theta) coordinate (marks receipt preregistered=False).",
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

    if args.mode == "single":
        if args.seed is None:
            parser.error("--seed is required when --mode single")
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
        target = out_dir / cell_artifact_name(
            args.arm,
            args.theta,
            args.seed,
            kagoshima_stratum=args.kagoshima_stratum,
        )
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE {target}")
        return 0

    design_data = load_v7_design(v7_design)
    seeding_cfg = resolve_preregistered_cohort_seeding(
        design_data,
        arm_id=args.arm,
        theta=args.theta,
        seed_base=args.seed_base,
        n_pairs=args.n_pairs,
        allow_custom_paired=bool(args.allow_custom_paired),
    )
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
    )
    for cell_data in cohort["cells"]:
        seed = int(cell_data["cell"]["seed"])
        stratum = str(cell_data["cell"]["prestratified_kagoshima_stratum"])
        target = out_dir / cell_artifact_name(
            args.arm, args.theta, seed, kagoshima_stratum=stratum,
        )
        target.write_text(json.dumps(cell_data, indent=2) + "\n", encoding="utf-8")
    summary = {k: v for k, v in cohort.items() if k != "cells"}
    summary["preregistered"] = bool(seeding_cfg["preregistered"])
    summary["custom_run"] = bool(seeding_cfg["custom_run"])
    summary["seeding_resolution"] = seeding_cfg
    summary_path = out_dir / f"cohort_{args.arm}_t{format_theta_tag(args.theta)}.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {summary_path} ({cohort['n_seeds_run']} cells, {cohort['n_founder']} founders)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
