#!/usr/bin/env python3
"""Executable worker for COVID-DP-ROUTE-DECOMP-02b-v6 orthogonal factorial & sensitivity cells."""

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

from campaigns.covid.dp_route_decomp_02b_v6 import (  # noqa: E402
    CAMPAIGN_ID,
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ARMS,
    SENSITIVITY_ARMS,
    SHARED_PARAMETER_TOKENS,
)
from campaigns.covid.dp_route_decomp_02b_v6.validator import (  # noqa: E402
    DEFAULT_DP_UNION_04_DESIGN_REL,
    DEFAULT_V6_DESIGN_REL,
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

ALL_V6_ARMS: tuple[str, ...] = (*FACTORIAL_ARMS, *SENSITIVITY_ARMS)

FACTORIAL_ARM_DEFAULT_CONTROLS: dict[str, dict[str, Any]] = {
    "arm_0_control": {},
    "arm_1a_subclinical": {
        "subclinical_predicate_mode": "clinical_only",
    },
    "arm_1b_dp_seam": {
        "dp_pass1_never_swabbed_only": True,
        "dp_feb19_21_disembarkation": True,
    },
    "arm_2_ct_pcr_tail": {
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
    },
    "arm_3_puhach_corr": {
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    },
}


def resolve_v6_arm_controls(
    arm_id: str,
    explicit_controls: Mapping[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Map a DECOMP-02b-v6 arm ID to ``(underlying_dp_union_04_arm_id, arm_controls)``."""
    if arm_id in FACTORIAL_ARM_DEFAULT_CONTROLS:
        merged = dict(FACTORIAL_ARM_DEFAULT_CONTROLS[arm_id])
        if explicit_controls:
            merged.update({k: v for k, v in explicit_controls.items() if v is not None})
        return PRIMARY_ARM_ID, merged
    if arm_id in SENSITIVITY_ARMS:
        merged = {k: v for k, v in (explicit_controls or {}).items() if v is not None}
        return arm_id, merged
    raise ValueError(f"Unknown DECOMP-02b-v6 arm_id {arm_id!r}; allowed: {ALL_V6_ARMS}")


def _factorial_runtime_controls(arm_id: str, controls: Mapping[str, Any]) -> dict[str, Any]:
    """Encode the frozen factorial legacy baseline explicitly for DP-UNION-04."""
    merged = dict(controls)
    if arm_id in FACTORIAL_ARM_DEFAULT_CONTROLS and "subclinical_predicate_mode" not in merged:
        merged["subclinical_predicate_mode"] = "legacy"
    return merged


def build_v6_run_spec(
    theta: float,
    seed: int,
    *,
    arm_id: str = "arm_0_control",
    explicit_controls: Mapping[str, Any] | None = None,
    dp_union_04_design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Build a verified ShipSimulation run spec for any DECOMP-02b-v6 factorial or sensitivity arm."""
    base_arm, controls = resolve_v6_arm_controls(arm_id, explicit_controls)
    raw = build_dp_union_04_run_spec(
        float(theta),
        int(seed),
        arm_id=base_arm,
        design_path=dp_union_04_design_path or (repo_root / DEFAULT_DP_UNION_04_DESIGN_REL),
        repo_root=repo_root,
        num_epochs=num_epochs,
        arm_controls=_factorial_runtime_controls(arm_id, controls),
    )
    raw["decomp_02b_v6_arm_id"] = arm_id
    return raw


def run_v6_single_cell(
    theta: float,
    seed: int,
    *,
    arm_id: str = "arm_0_control",
    kagoshima_stratum: str = "ashore",
    explicit_controls: Mapping[str, Any] | None = None,
    v6_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Execute one DECOMP-02b-v6 cell after verifying zero goalpost shift on design.json."""
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    v6_path = (
        Path(v6_design_path)
        if v6_design_path is not None
        else repo_root / DEFAULT_V6_DESIGN_REL
    )
    th_check = verify_design_thresholds_against_dp_union_04(
        v6_path, dp_path, repo_root=repo_root,
    )
    if not th_check["zero_goalpost_shifts_verified"]:
        raise ValueError(
            f"DECOMP-02b-v6 threshold verification failed: {th_check['failures']}",
        )
    base_arm, controls = resolve_v6_arm_controls(arm_id, explicit_controls)
    payload = run_single_cell(
        float(theta),
        int(seed),
        arm_id=base_arm,
        design_path=dp_path,
        repo_root=repo_root,
        num_epochs=num_epochs,
        kagoshima_stratum=kagoshima_stratum,
        arm_controls=_factorial_runtime_controls(arm_id, controls),
        output_arm_label=arm_id,
    )
    payload["campaign_id"] = CAMPAIGN_ID
    payload["decomp_02b_v6_arm_id"] = arm_id
    payload["dp_to_gm_transfer_class"] = DP_TO_GM_TRANSFER_MATRIX.get(
        arm_id, "sensitivity_comparator",
    )
    payload["biology_seed"] = int(seed)
    payload["crn_paired"] = True
    payload.setdefault("cell", {})["biology_seed"] = int(seed)
    payload["cell"]["crn_paired"] = True
    return payload


def _controls_from_args(args: argparse.Namespace) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for token in SHARED_PARAMETER_TOKENS:
        val = getattr(args, token, None)
        if val is None or val is False:
            continue
        out[token] = val
    return out


def load_v6_design(
    design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Load DECOMP-02b-v6 design.json from an explicit or default repo-relative path."""
    path = Path(design_path) if design_path is not None else repo_root / DEFAULT_V6_DESIGN_REL
    if not path.is_absolute():
        path = repo_root / path
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_preregistered_cohort_seeding(
    design: Mapping[str, Any],
    *,
    arm_id: str,
    theta: float,
    seed_base: int | None = None,
    n_pairs: int | None = None,
) -> dict[str, Any]:
    """Resolve paired-CRN seed_base and n_pairs from design.json, flagging custom overrides."""
    crn = design.get("crn_pairing") or {}
    theta_tag = format_theta_tag(theta)
    if arm_id in SENSITIVITY_ARMS:
        pool = [int(s) for s in (crn.get("sensitivity_biology_seeds") or ())]
    else:
        by_theta = crn.get("biology_seeds_by_theta") or {}
        pool = [int(s) for s in (by_theta.get(theta_tag) or ())]

    prereg_base = pool[0] if pool else None
    prereg_n = len(pool) if pool else None

    override_fields: list[str] = []
    if prereg_base is None or prereg_n is None:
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
        "preregistered_cohort_seeding": not is_custom,
        "custom_seeding_override": is_custom,
        "custom_override_fields": override_fields,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("single", "paired_crn"), default="single")
    parser.add_argument("--design", default=DEFAULT_V6_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", default="arm_0_control", choices=ALL_V6_ARMS)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--seed-base", type=int, default=None)
    parser.add_argument("--n-pairs", type=int, default=None)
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
    v6_design = Path(args.design)
    if not v6_design.is_absolute():
        v6_design = _REPO_ROOT / v6_design
    dp_design = Path(args.dp_union_04_design)
    if not dp_design.is_absolute():
        dp_design = _REPO_ROOT / dp_design

    if args.mode == "single":
        if args.seed is None:
            parser.error("--seed is required when --mode single")
        payload = run_v6_single_cell(
            args.theta,
            args.seed,
            arm_id=args.arm,
            kagoshima_stratum=args.kagoshima_stratum,
            explicit_controls=controls or None,
            v6_design_path=v6_design,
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

    design_data = load_v6_design(v6_design)
    seeding_cfg = resolve_preregistered_cohort_seeding(
        design_data,
        arm_id=args.arm,
        theta=args.theta,
        seed_base=args.seed_base,
        n_pairs=args.n_pairs,
    )
    cohort = run_paired_crn_seeding(
        theta=args.theta,
        cell_runner=lambda th, sd, arm, kagoshima_stratum="ashore": run_v6_single_cell(
            th,
            sd,
            arm_id=arm,
            kagoshima_stratum=kagoshima_stratum,
            explicit_controls=controls or None,
            v6_design_path=v6_design,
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
    summary["seeding_resolution"] = seeding_cfg
    summary_path = out_dir / f"cohort_{args.arm}_t{format_theta_tag(args.theta)}.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {summary_path} ({cohort['n_seeds_run']} cells, {cohort['n_founder']} founders)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
