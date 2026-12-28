#!/usr/bin/env python3
"""Worker for the paired COVID onset-record linkage instrumentation rerun."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_onset_linkage import (  # noqa: E402
    ARM_CONTROLS,
    ARM_ID,
    CAMPAIGN_ID,
    STRATUM,
)
from campaigns.covid.dp_route_decomp_02b_v7.runner import (  # noqa: E402
    format_lossless_theta_tag,
    run_v7_single_cell,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    DEFAULT_DP_UNION_04_DESIGN_REL,
    DEFAULT_V7_DESIGN_REL,
)

DEFAULT_BRACKET_DESIGN_REL = "campaigns/covid/dp_route_decomp_02b_onset_linkage/design.json"
THETA_ABS_TOL = 1e-9


def bracket_artifact_name(arm_id: str, theta: float, stratum: str, seed: int) -> str:
    """Canonical per-cell artifact name inside one bracket block prefix."""
    return (
        f"cell_{arm_id}_t{format_lossless_theta_tag(theta)}_"
        f"{stratum}_{int(seed)}.json"
    )


def load_bracket_design(path: Path | str) -> dict[str, Any]:
    design_path = Path(path)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    payload = json.loads(design_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"bracket design is not a JSON object: {design_path}")
    return payload


def bracket_design_sha256(path: Path | str) -> str:
    design_path = Path(path)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    return hashlib.sha256(design_path.read_bytes()).hexdigest()


def validate_bracket_coordinate(
    design: dict[str, Any],
    *,
    arm_id: str,
    theta: float,
    seed: int,
    stratum: str,
) -> None:
    """Fail closed unless the exact coordinate is pre-registered in this bracket design."""
    if arm_id != str(design.get("arm_id")):
        raise ValueError(f"arm {arm_id!r} is not bracket arm {design.get('arm_id')!r}")
    if stratum != str(design.get("stratum")):
        raise ValueError(f"stratum {stratum!r} is not bracket stratum {design.get('stratum')!r}")
    registered = [float(x) for x in (design.get("interior_thetas") or [])]
    if not any(math.isclose(float(theta), val, rel_tol=0.0, abs_tol=THETA_ABS_TOL) for val in registered):
        raise ValueError(f"theta={theta!r} is not in the pre-registered interior bracket {registered!r}")
    seed_rows = design.get("seeds") or {}
    seed_values = [int(s) for s in (seed_rows.get("values") or [])]
    if int(seed) not in seed_values:
        raise ValueError(f"seed={seed!r} is not in the pre-registered paired seed list")


def run_bracket_single_cell(
    theta: float,
    seed: int,
    *,
    arm_id: str = ARM_ID,
    stratum: str = STRATUM,
    explicit_controls: dict[str, Any] | None = None,
    bracket_design_path: Path | str = DEFAULT_BRACKET_DESIGN_REL,
    v7_design_path: Path | str = DEFAULT_V7_DESIGN_REL,
    dp_union_04_design_path: Path | str = DEFAULT_DP_UNION_04_DESIGN_REL,
    num_epochs: int | None = None,
) -> dict[str, Any]:
    bracket_design = load_bracket_design(bracket_design_path)
    validate_bracket_coordinate(
        bracket_design,
        arm_id=arm_id,
        theta=theta,
        seed=seed,
        stratum=stratum,
    )
    payload = run_v7_single_cell(
        float(theta),
        int(seed),
        arm_id=arm_id,
        kagoshima_stratum=stratum,
        explicit_controls=explicit_controls or dict(ARM_CONTROLS),
        v7_design_path=v7_design_path,
        dp_union_04_design_path=dp_union_04_design_path,
        num_epochs=num_epochs,
    )
    payload["campaign_id"] = CAMPAIGN_ID
    payload["theta_bracket_id"] = CAMPAIGN_ID
    payload["theta_bracket_preregistered"] = True
    payload["theta_bracket_role"] = "interior"
    payload["theta_bracket_design_sha256"] = bracket_design_sha256(bracket_design_path)
    payload["crn_paired"] = True
    payload["crn_pairing_scope"] = "same_seed_list_reused_across_all_theta_points_within_bracket"
    payload.setdefault("cell", {})["crn_paired"] = True
    payload["cell"]["theta_bracket_role"] = "interior"
    return payload


def _controls_from_args(args: argparse.Namespace) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for token in ARM_CONTROLS:
        val = getattr(args, token, None)
        if val is None or val is False:
            continue
        out[token] = val
    return out


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bracket-design", default=DEFAULT_BRACKET_DESIGN_REL)
    parser.add_argument("--design", default=DEFAULT_V7_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", default=ARM_ID)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--kagoshima-stratum", choices=("ashore", "aboard"), default=STRATUM)
    parser.add_argument("--pcr-sensitivity-mode", default=None)
    parser.add_argument("--pcr-ct-coupled", action="store_true")
    parser.add_argument("--post-day21-rna-clearance-tail", action="store_true")
    parser.add_argument("--puhach-viable-exponent", type=float, default=None)
    parser.add_argument("--within-host-correlation", type=float, default=None)
    parser.add_argument("--num-epochs", type=int, default=None)
    parser.add_argument("--out", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    controls = _controls_from_args(args) or dict(ARM_CONTROLS)
    payload = run_bracket_single_cell(
        args.theta,
        args.seed,
        arm_id=args.arm,
        stratum=args.kagoshima_stratum,
        explicit_controls=controls,
        bracket_design_path=args.bracket_design,
        v7_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        num_epochs=args.num_epochs,
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / bracket_artifact_name(
        args.arm,
        args.theta,
        args.kagoshima_stratum,
        args.seed,
    )
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
