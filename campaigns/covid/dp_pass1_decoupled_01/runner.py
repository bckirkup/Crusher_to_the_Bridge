#!/usr/bin/env python3
"""Single-cell runner for the decoupled Arm 2+3 Pass-1 mechanism contrasts."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_pass1_decoupled_01 import (  # noqa: E402
    ARM_2_3_CONTROLS,
    ARM_IDS,
    ARM_MECHANISM_TOKENS,
    CAMPAIGN_ID,
    CONTROL_ARM_ID,
    CREW_EXCLUSION_TOKEN,
    FORBIDDEN_TREATMENT_OVERRIDES,
    RETEST_DEFERRAL_TOKEN,
    SEEDS,
    STRATUM,
    TRANSFER_CLASSES,
    TREATMENT_ARM_IDS,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    verify_design_thresholds_against_dp_union_04,
)
from campaigns.covid.dp_union_04.readout import PRIMARY_ARM_ID  # noqa: E402
from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    build_dp_union_04_run_spec,
    cell_artifact_name,
    run_single_cell,
)

DEFAULT_DECOUPLED_DESIGN_REL = "campaigns/covid/dp_pass1_decoupled_01/design.json"
DEFAULT_V7_DESIGN_REL = "campaigns/covid/dp_route_decomp_02b_v7/design.json"
DEFAULT_DP_UNION_04_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
THETA_MATCH_ABS_TOL = 1e-9


def load_decoupled_design(
    design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Load the frozen decoupled-Pass-1 pre-registration design."""
    path = Path(design_path) if design_path is not None else repo_root / DEFAULT_DECOUPLED_DESIGN_REL
    if not path.is_absolute():
        path = repo_root / path
    return json.loads(path.read_text(encoding="utf-8"))


def bracket_artifact_name(arm_id: str, theta: float, stratum: str, seed: int) -> str:
    """Return the canonical cell artifact name for one coordinate."""
    return cell_artifact_name(arm_id, theta, seed, kagoshima_stratum=stratum)


def _registered_theta(design: Mapping[str, Any], theta: float) -> float | None:
    for raw in (design.get("coordinates") or {}).get("interior_thetas") or ():
        val = float(raw)
        if math.isclose(val, float(theta), rel_tol=0.0, abs_tol=THETA_MATCH_ABS_TOL):
            return val
    return None


def validate_decoupled_coordinate(
    design: Mapping[str, Any],
    *,
    theta: float,
    stratum: str,
    seed: int,
) -> None:
    """Fail closed unless the coordinate is exactly in the frozen design."""
    coordinates = design.get("coordinates") or {}
    if _registered_theta(design, theta) is None:
        raise ValueError(f"theta {theta!r} is not pre-registered for {CAMPAIGN_ID}")
    if str(stratum) != str(coordinates.get("stratum", STRATUM)):
        raise ValueError(f"stratum {stratum!r} is not pre-registered for {CAMPAIGN_ID}")
    seed_values = {int(s) for s in (coordinates.get("seeds") or {}).get("values") or SEEDS}
    if int(seed) not in seed_values:
        raise ValueError(f"seed {seed!r} is not pre-registered for {CAMPAIGN_ID}")


def resolve_decoupled_arm_controls(
    arm_id: str,
    explicit_controls: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve Arm 2+3 controls plus at most the one isolated mechanism token."""
    if arm_id not in ARM_IDS:
        raise ValueError(f"unknown decoupled Pass-1 arm {arm_id!r}")
    merged = dict(ARM_2_3_CONTROLS)
    explicit = dict(explicit_controls or {})
    forbidden_present = sorted(set(explicit) & set(FORBIDDEN_TREATMENT_OVERRIDES))
    if forbidden_present:
        raise ValueError(
            "confounding override(s) forbidden in the decoupled Pass-1 arms: "
            f"{forbidden_present}",
        )
    allowed = set(ARM_2_3_CONTROLS) | {RETEST_DEFERRAL_TOKEN, CREW_EXCLUSION_TOKEN}
    unknown = sorted(set(explicit) - allowed - set(FORBIDDEN_TREATMENT_OVERRIDES))
    if unknown:
        raise ValueError(f"unknown decoupled Pass-1 control token(s): {unknown}")
    for key, expected in ARM_2_3_CONTROLS.items():
        if key in explicit and explicit[key] != expected:
            raise ValueError(f"{key} drift: {explicit[key]!r} != frozen {expected!r}")
    for arm, token in ARM_MECHANISM_TOKENS.items():
        if explicit.get(token) is True and arm != arm_id:
            raise ValueError(f"{token} is not the isolated mechanism for {arm_id}")
        if explicit.get(token) is True:
            merged[token] = True
    return merged


def build_decoupled_run_spec(
    theta: float,
    seed: int,
    *,
    arm_id: str = CONTROL_ARM_ID,
    explicit_controls: Mapping[str, Any] | None = None,
    decoupled_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Build a verified run spec without executing it (used by null-path tests)."""
    design = load_decoupled_design(decoupled_design_path, repo_root=repo_root)
    validate_decoupled_coordinate(design, theta=theta, stratum=STRATUM, seed=seed)
    controls = resolve_decoupled_arm_controls(arm_id, explicit_controls)
    token = ARM_MECHANISM_TOKENS.get(arm_id)
    expects_treatment = bool(token and controls.get(token) is True)
    if (arm_id in TREATMENT_ARM_IDS) != expects_treatment:
        raise ValueError(
            f"arm label {arm_id!r} inconsistent with isolated mechanism activation={expects_treatment}",
        )
    raw = build_dp_union_04_run_spec(
        float(theta),
        int(seed),
        arm_id=PRIMARY_ARM_ID,
        design_path=dp_union_04_design_path or (repo_root / DEFAULT_DP_UNION_04_DESIGN_REL),
        repo_root=repo_root,
        num_epochs=num_epochs,
        arm_controls=controls,
    )
    raw["pass1_decoupled_arm_id"] = arm_id
    return raw


def _stamp_payload(
    payload: dict[str, Any],
    *,
    arm_id: str,
    theta: float,
    seed: int,
    stratum: str,
    design: Mapping[str, Any],
) -> dict[str, Any]:
    """Attach unambiguous campaign identity and coordinate metadata."""
    payload["campaign_id"] = CAMPAIGN_ID
    payload["pass1_decoupled_arm_id"] = arm_id
    payload["decomp_02b_v7_arm_id"] = arm_id
    payload["decomp_02b_v7_control_arm_id"] = CONTROL_ARM_ID
    payload["dp_to_gm_transfer_class"] = TRANSFER_CLASSES.get(arm_id, "ship_agnostic")
    payload["biology_seed"] = int(seed)
    payload["crn_paired"] = True
    cell = payload.setdefault("cell", {})
    cell["biology_seed"] = int(seed)
    cell["crn_paired"] = True
    cell["prestratified_kagoshima_stratum"] = stratum
    payload["pass1_decoupled_design"] = {
        "design_id": design.get("design_id"),
        "campaign_id": design.get("campaign_id"),
        "theta": float(theta),
        "stratum": stratum,
        "seed": int(seed),
        "treatment_arm_ids": list(TREATMENT_ARM_IDS),
        "control_arm_id": CONTROL_ARM_ID,
        "mechanism_token": ARM_MECHANISM_TOKENS.get(arm_id),
    }
    return payload


def run_decoupled_single_cell(
    theta: float,
    seed: int,
    *,
    arm_id: str,
    kagoshima_stratum: str = STRATUM,
    explicit_controls: Mapping[str, Any] | None = None,
    decoupled_design_path: Path | str | None = None,
    v7_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    """Execute one pre-registered cell after threshold and coordinate validation."""
    if arm_id not in ARM_IDS:
        raise ValueError(f"unknown decoupled Pass-1 output arm label {arm_id!r}")
    design = load_decoupled_design(decoupled_design_path, repo_root=repo_root)
    validate_decoupled_coordinate(design, theta=theta, stratum=kagoshima_stratum, seed=seed)
    dp_path = Path(dp_union_04_design_path or (repo_root / DEFAULT_DP_UNION_04_DESIGN_REL))
    v7_path = Path(v7_design_path or (repo_root / DEFAULT_V7_DESIGN_REL))
    th_check = verify_design_thresholds_against_dp_union_04(
        v7_path,
        dp_path,
        repo_root=repo_root,
    )
    if not th_check["zero_goalpost_shifts_verified"]:
        raise ValueError(f"frozen threshold verification failed: {th_check['failures']}")
    controls = resolve_decoupled_arm_controls(arm_id, explicit_controls)
    token = ARM_MECHANISM_TOKENS.get(arm_id)
    expects_treatment = bool(token and controls.get(token) is True)
    if (arm_id in TREATMENT_ARM_IDS) != expects_treatment:
        raise ValueError(
            f"arm label {arm_id!r} inconsistent with isolated mechanism activation={expects_treatment}",
        )
    payload = run_single_cell(
        float(theta),
        int(seed),
        arm_id=PRIMARY_ARM_ID,
        design_path=dp_path,
        repo_root=repo_root,
        num_epochs=num_epochs,
        kagoshima_stratum=kagoshima_stratum,
        arm_controls=controls,
        output_arm_label=arm_id,
    )
    return _stamp_payload(
        payload,
        arm_id=arm_id,
        theta=theta,
        seed=seed,
        stratum=kagoshima_stratum,
        design=design,
    )


def _controls_from_args(args: argparse.Namespace) -> dict[str, Any]:
    controls: dict[str, Any] = {}
    if getattr(args, "pcr_sensitivity_mode", None) is not None:
        controls["pcr_sensitivity_mode"] = str(args.pcr_sensitivity_mode)
    if getattr(args, "pcr_ct_coupled", False):
        controls["pcr_ct_coupled"] = True
    if getattr(args, "post_day21_rna_clearance_tail", False):
        controls["post_day21_rna_clearance_tail"] = True
    if getattr(args, "puhach_viable_exponent", None) is not None:
        controls["puhach_viable_exponent"] = float(args.puhach_viable_exponent)
    if getattr(args, "within_host_correlation", None) is not None:
        controls["within_host_correlation"] = float(args.within_host_correlation)
    if getattr(args, "dp_pass1_retest_deferral_only", False):
        controls[RETEST_DEFERRAL_TOKEN] = True
    if getattr(args, "dp_pass1_crew_tier_exclusion_only", False):
        controls[CREW_EXCLUSION_TOKEN] = True
    return controls


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decoupled-design", default=DEFAULT_DECOUPLED_DESIGN_REL)
    parser.add_argument("--design", default=DEFAULT_V7_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", required=True, choices=ARM_IDS)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--kagoshima-stratum", choices=(STRATUM,), default=STRATUM)
    parser.add_argument("--dp-pass1-retest-deferral-only", action="store_true")
    parser.add_argument("--dp-pass1-crew-tier-exclusion-only", action="store_true")
    parser.add_argument("--pcr-sensitivity-mode", default=None)
    parser.add_argument("--pcr-ct-coupled", action="store_true")
    parser.add_argument("--post-day21-rna-clearance-tail", action="store_true")
    parser.add_argument("--puhach-viable-exponent", type=float, default=None)
    parser.add_argument("--within-host-correlation", type=float, default=None)
    parser.add_argument("--out", required=True)
    parser.add_argument("--num-epochs", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = run_decoupled_single_cell(
        args.theta,
        args.seed,
        arm_id=args.arm,
        kagoshima_stratum=args.kagoshima_stratum,
        explicit_controls=_controls_from_args(args),
        decoupled_design_path=args.decoupled_design,
        v7_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        num_epochs=args.num_epochs,
    )
    target = out_dir / bracket_artifact_name(args.arm, args.theta, args.kagoshima_stratum, args.seed)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
