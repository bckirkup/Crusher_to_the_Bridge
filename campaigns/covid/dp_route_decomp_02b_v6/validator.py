#!/usr/bin/env python3
"""Automated design-JSON threshold, manifest, CRN-pairing, and anti-tuning validator for DECOMP-02b-v6."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v6 import (  # noqa: E402
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ARMS,
    PRIMARY_THETAS,
    SENSITIVITY_ARMS,
    SHARED_PARAMETER_TOKENS,
)
from simulation_utils.launch_gate.models import (  # noqa: E402
    FORBIDDEN_HOLDOUT_TOKENS,
    GM_HOLD_MARKERS,
)

DEFAULT_V6_DESIGN_REL = "campaigns/covid/dp_route_decomp_02b_v6/design.json"
DEFAULT_V6_CAMPAIGN_REL = "campaigns/covid/dp_route_decomp_02b_v6/campaign.json"
DEFAULT_DP_UNION_04_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
MIN_PRIMARY_SEEDS_PER_BLOCK = 20
MAX_SEEDS_PER_BLOCK = 24


def _float_list_close(lhs: Sequence[Any], rhs: Sequence[Any], tol: float = 1e-9) -> bool:
    if len(lhs) != len(rhs):
        return False
    return all(math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol) for a, b in zip(lhs, rhs))


def _check_scalar(
    name: str,
    observed: Any,
    expected: Any,
    failures: list[str],
    *,
    tol: float = 1e-9,
) -> dict[str, Any]:
    ok = (
        observed is not None
        and expected is not None
        and math.isclose(float(observed), float(expected), rel_tol=tol, abs_tol=tol)
    )
    if not ok:
        failures.append(f"{name} drift: v6={observed!r} != dp_union_04={expected!r}")
    return {"name": name, "v6": observed, "dp_union_04": expected, "matched": ok}


def _check_sequence(
    name: str,
    observed: Sequence[Any],
    expected: Sequence[Any],
    failures: list[str],
    *,
    numeric: bool = True,
) -> dict[str, Any]:
    ok = (
        _float_list_close(observed, expected)
        if numeric
        else list(observed) == list(expected)
    )
    if not ok:
        failures.append(f"{name} drift: v6={list(observed)!r} != dp_union_04={list(expected)!r}")
    return {"name": name, "v6": list(observed), "dp_union_04": list(expected), "matched": ok}


def verify_design_thresholds_against_dp_union_04(
    v6_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify DECOMP-02b-v6 carries zero goalpost shifts relative to frozen DP-UNION-04 thresholds."""
    v6_path = Path(v6_design_path) if v6_design_path is not None else repo_root / DEFAULT_V6_DESIGN_REL
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    v6_raw = v6_path.read_text(encoding="utf-8")
    v6 = json.loads(v6_raw)
    dp = json.loads(dp_path.read_text(encoding="utf-8"))

    failures: list[str] = []
    checks: list[dict[str, Any]] = []

    for token in FORBIDDEN_HOLDOUT_TOKENS:
        if token in v6_raw:
            failures.append(f"Holdout token {token!r} found in {v6_path.name}")
    for marker in GM_HOLD_MARKERS:
        if marker in v6_raw.lower():
            failures.append(f"GM holdout marker {marker!r} found in {v6_path.name}")

    th = v6.get("zero_goalpost_shift_thresholds") or {}
    jc = dp.get("joint_contract") or {}

    checks.append(_check_sequence(
        "scored_legs",
        th.get("scored_legs") or (),
        jc.get("scored_legs") or (),
        failures,
        numeric=False,
    ))
    checks.append(_check_scalar(
        "capture_serial_icc_floor",
        th.get("capture_serial_icc_floor"),
        (jc.get("conditioned_capture") or {}).get("floor"),
        failures,
    ))
    checks.append(_check_sequence(
        "during_passenger_window_days",
        th.get("during_passenger_window_days") or (),
        (jc.get("during_passenger") or {}).get("window_days") or (),
        failures,
    ))
    checks.append(_check_sequence(
        "during_passenger_band",
        th.get("during_passenger_band") or (),
        (jc.get("during_passenger") or {}).get("band") or (),
        failures,
    ))
    checks.append(_check_scalar(
        "before_share_record",
        th.get("before_share_record"),
        (jc.get("before_share") or {}).get("record"),
        failures,
    ))
    checks.append(_check_scalar(
        "before_share_tolerance",
        th.get("before_share_tolerance"),
        (jc.get("before_share") or {}).get("tolerance"),
        failures,
    ))
    checks.append(_check_sequence(
        "before_share_band",
        th.get("before_share_band") or (),
        (jc.get("before_share") or {}).get("band") or (),
        failures,
    ))
    checks.append(_check_scalar(
        "ignition_mass",
        th.get("ignition_mass"),
        (jc.get("ignition") or {}).get("mass"),
        failures,
    ))
    checks.append(_check_scalar(
        "ignition_day_max",
        th.get("ignition_day_max"),
        (jc.get("ignition") or {}).get("day_max"),
        failures,
    ))
    checks.append(_check_sequence(
        "crew_exemption_window",
        th.get("crew_exemption_window") or (),
        (jc.get("crew_exemption_window") or {}).get("realized_exempt_share_range") or (),
        failures,
    ))
    checks.append(_check_scalar(
        "founder_min_cells",
        th.get("founder_min_cells"),
        (jc.get("conditioning") or {}).get("min_class_cells"),
        failures,
    ))
    checks.append(_check_scalar(
        "founder_min_aboard_window_acquisitions",
        th.get("founder_min_aboard_window_acquisitions"),
        (jc.get("conditioning") or {}).get("founder_min_aboard_window_acquisitions"),
        failures,
    ))
    checks.append(_check_sequence(
        "kagoshima_ashore_share_range",
        th.get("kagoshima_ashore_share_range") or (),
        (dp.get("kagoshima_excursion_balance") or {}).get("target_ashore_share_range") or (),
        failures,
    ))

    t4_band = th.get("t4_mizumoto_day31_band") or ()
    t4_day_max = th.get("t4_through_day_max")
    if not _float_list_close(t4_band, [0.44, 0.50]) or t4_day_max != 31:
        failures.append(
            f"Mizumoto Day-31 T4 contract invalid: band={t4_band!r}, day_max={t4_day_max!r}",
        )
    exp_ar = th.get("sens_exponential_pre_day16_ar_max")
    if exp_ar is None or not math.isclose(float(exp_ar), 0.25, abs_tol=1e-9):
        failures.append(f"sens_exponential_pre_day16_ar_max must be 0.25, got {exp_ar!r}")

    bans = v6.get("anti_tuning_bans") or {}
    for ban_key in (
        "ban_day34_crew_wave_in_t4",
        "ban_lag_1d_primary_shift",
        "ban_index_onset_day_shift",
        "ban_serial_swab_icc_tuning",
    ):
        if bans.get(ban_key) is not True:
            failures.append(f"Required anti-tuning ban {ban_key!r} is not True")
    if bans.get("primary_reporting_lag_days") != 0:
        failures.append(f"primary_reporting_lag_days must be 0, got {bans.get('primary_reporting_lag_days')!r}")
    if not math.isclose(float(bans.get("index_onset_day_locked", -1.0)), 3.0, abs_tol=1e-9):
        failures.append(f"index_onset_day_locked must be 3.0, got {bans.get('index_onset_day_locked')!r}")

    return {
        "zero_goalpost_shifts_verified": len(failures) == 0,
        "n_checks": len(checks),
        "checks": checks,
        "failures": failures,
    }


def _verify_transfer_matrix(v6: Mapping[str, Any], failures: list[str]) -> None:
    matrix = v6.get("dp_to_gm_transfer_matrix") or {}
    for arm_id, expected_class in DP_TO_GM_TRANSFER_MATRIX.items():
        entry = matrix.get(arm_id)
        if not isinstance(entry, Mapping):
            failures.append(f"Missing dp_to_gm_transfer_matrix entry for {arm_id!r}")
            continue
        if entry.get("transfer_class") != expected_class:
            failures.append(
                f"{arm_id} transfer_class={entry.get('transfer_class')!r} != {expected_class!r}",
            )
        expected_transfer = expected_class == "ship_agnostic"
        if bool(entry.get("transfers_to_external_validation")) is not expected_transfer:
            failures.append(
                f"{arm_id} transfers_to_external_validation={entry.get('transfers_to_external_validation')!r} != {expected_transfer!r}",
            )


def _verify_paired_blocks(
    blocks: Mapping[str, Any],
    failures: list[str],
) -> dict[str, int]:
    primary_cells = 0
    sens_cells = 0
    t3160_seed_sets: list[tuple[int, ...]] = []
    t5620_seed_sets: list[tuple[int, ...]] = []
    sens_seed_sets: list[tuple[int, ...]] = []

    for arm_id in FACTORIAL_ARMS:
        for theta_tag in ("3160", "5620"):
            ash = blocks.get(f"{arm_id}_t{theta_tag}_ashore")
            abo = blocks.get(f"{arm_id}_t{theta_tag}_aboard")
            if not isinstance(ash, Mapping) or not isinstance(abo, Mapping):
                failures.append(f"Missing paired CRN blocks for {arm_id} at theta={theta_tag}")
                continue
            s_ash = tuple(int(s) for s in ash.get("seeds") or ())
            s_abo = tuple(int(s) for s in abo.get("seeds") or ())
            if s_ash != s_abo or len(s_ash) < MIN_PRIMARY_SEEDS_PER_BLOCK:
                failures.append(
                    f"CRN seed mismatch or <{MIN_PRIMARY_SEEDS_PER_BLOCK} pairs in {arm_id} t{theta_tag}",
                )
            if len(s_ash) > MAX_SEEDS_PER_BLOCK or len(s_abo) > MAX_SEEDS_PER_BLOCK:
                failures.append(
                    f"Block exceeds {MAX_SEEDS_PER_BLOCK}-seed ceiling in {arm_id} t{theta_tag} "
                    f"(ashore={len(s_ash)}, aboard={len(s_abo)})",
                )
            if (ash.get("args") or {}).get("kagoshima_stratum") != "ashore":
                failures.append(f"{arm_id}_t{theta_tag}_ashore has wrong kagoshima_stratum")
            if (abo.get("args") or {}).get("kagoshima_stratum") != "aboard":
                failures.append(f"{arm_id}_t{theta_tag}_aboard has wrong kagoshima_stratum")
            primary_cells += len(s_ash) + len(s_abo)
            if theta_tag == "3160":
                t3160_seed_sets.append(s_ash)
            else:
                t5620_seed_sets.append(s_ash)

    for sarm_id in SENSITIVITY_ARMS:
        theta_tag = "100000" if sarm_id == "sens_zhou_mask_rna" else "3160"
        ash = blocks.get(f"{sarm_id}_t{theta_tag}_ashore")
        abo = blocks.get(f"{sarm_id}_t{theta_tag}_aboard")
        if not isinstance(ash, Mapping) or not isinstance(abo, Mapping):
            failures.append(f"Missing paired CRN sensitivity blocks for {sarm_id}")
            continue
        s_ash = tuple(int(s) for s in ash.get("seeds") or ())
        s_abo = tuple(int(s) for s in abo.get("seeds") or ())
        if s_ash != s_abo or len(s_ash) < 1:
            failures.append(f"CRN seed mismatch in sensitivity arm {sarm_id}")
        if len(s_ash) > MAX_SEEDS_PER_BLOCK or len(s_abo) > MAX_SEEDS_PER_BLOCK:
            failures.append(
                f"Sensitivity block exceeds {MAX_SEEDS_PER_BLOCK}-seed ceiling in {sarm_id}",
            )
        sens_cells += len(s_ash) + len(s_abo)
        sens_seed_sets.append(s_ash)

    if t3160_seed_sets and len(set(t3160_seed_sets)) != 1:
        failures.append("Primary arms do not share identical CRN biology seeds at theta=3160")
    if t5620_seed_sets and len(set(t5620_seed_sets)) != 1:
        failures.append("Primary arms do not share identical CRN biology seeds at theta=5620")
    if t3160_seed_sets and t5620_seed_sets and (set(t3160_seed_sets[0]) & set(t5620_seed_sets[0])):
        failures.append("theta=3160 and theta=5620 biology seed pools overlap")
    if t3160_seed_sets and sens_seed_sets and (set(t3160_seed_sets[0]) & set(sens_seed_sets[0])):
        failures.append("Sensitivity biology seeds overlap with theta=3160 seeds")
    if t5620_seed_sets and sens_seed_sets and (set(t5620_seed_sets[0]) & set(sens_seed_sets[0])):
        failures.append("Sensitivity biology seeds overlap with theta=5620 seeds")

    return {
        "n_blocks": len(blocks),
        "primary_cells": primary_cells,
        "sensitivity_cells": sens_cells,
        "total_cells": primary_cells + sens_cells,
    }


def verify_campaign_manifest(
    campaign_path: Path | str | None = None,
    design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify DECOMP-02b-v6 campaign.json & design.json structural, CRN, firewall, and token invariants."""
    c_path = Path(campaign_path) if campaign_path is not None else repo_root / DEFAULT_V6_CAMPAIGN_REL
    d_path = Path(design_path) if design_path is not None else repo_root / DEFAULT_V6_DESIGN_REL
    campaign = json.loads(c_path.read_text(encoding="utf-8"))
    design = json.loads(d_path.read_text(encoding="utf-8"))

    failures: list[str] = []
    firewall = campaign.get("firewall") or {}
    if firewall.get("gm_blind_val_02_sealed") is not True:
        failures.append("firewall.gm_blind_val_02_sealed must be True")
    if firewall.get("theta_selection_performed") is not False:
        failures.append("firewall.theta_selection_performed must be False")
    if set(firewall.get("forbidden_targets") or ()) != {"covid.H5", "covid.T3"}:
        failures.append("firewall.forbidden_targets must equal ['covid.H5', 'covid.T3']")

    if sorted(float(t) for t in design.get("thetas") or ()) != sorted(PRIMARY_THETAS):
        failures.append(f"design.thetas must equal {list(PRIMARY_THETAS)}")
    if tuple(design.get("shared_parameter_tokens") or ()) != SHARED_PARAMETER_TOKENS:
        failures.append("design.shared_parameter_tokens does not match canonical Child 2A-1 token set")

    _verify_transfer_matrix(design, failures)
    counts = _verify_paired_blocks(campaign.get("blocks") or {}, failures)
    expected_total = int((design.get("crn_pairing") or {}).get("total_cells", 0))
    if counts["total_cells"] != expected_total:
        failures.append(
            f"Manifest total_cells={counts['total_cells']} != design.crn_pairing.total_cells={expected_total}",
        )

    return {
        "manifest_verified": len(failures) == 0,
        "counts": counts,
        "failures": failures,
    }


def verify_all(
    campaign_path: Path | str | None = None,
    design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Run both threshold zero-drift verification and manifest/CRN/firewall verification."""
    th = verify_design_thresholds_against_dp_union_04(
        design_path,
        dp_union_04_design_path,
        repo_root=repo_root,
    )
    mf = verify_campaign_manifest(campaign_path, design_path, repo_root=repo_root)
    all_failures = list(th["failures"]) + list(mf["failures"])
    return {
        "verified": len(all_failures) == 0,
        "threshold_verification": th,
        "manifest_verification": mf,
        "failures": all_failures,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", default=DEFAULT_V6_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_V6_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    args = parser.parse_args(argv)
    report = verify_all(args.campaign, args.design, args.dp_union_04_design)
    print(json.dumps(report, indent=2))
    return 0 if report["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
