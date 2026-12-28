#!/usr/bin/env python3
"""Automated design-JSON threshold, manifest, CRN-pairing, seed-disjointness, and anti-tuning validator for DECOMP-02b-v7."""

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

from campaigns.covid.dp_route_decomp_02b_v7 import (  # noqa: E402
    ARM_DEFAULT_CONTROLS,
    ARM_SCHEDULE,
    ARMS,
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ATTRIBUTION_CONTRASTS,
    KAGOSHIMA_PAIRED_CONTRAST_ARM,
    KAGOSHIMA_PAIRED_CONTRAST_THETAS,
    RESERVED_PRIOR_SEED_POOLS,
    SEED_RANGES_BY_THETA,
    SEEDS_PER_BLOCK,
    SHARED_PARAMETER_TOKENS,
    THETA_LATTICE,
)
from simulation_utils.launch_gate.models import (  # noqa: E402
    FORBIDDEN_HOLDOUT_TOKENS,
    GM_HOLD_MARKERS,
)

DEFAULT_V7_DESIGN_REL = "campaigns/covid/dp_route_decomp_02b_v7/design.json"
DEFAULT_V7_CAMPAIGN_REL = "campaigns/covid/dp_route_decomp_02b_v7/campaign.json"
DEFAULT_DP_UNION_04_DESIGN_REL = "picard_framework/runs/covid_dp_union_04_design.json"
PRIOR_MANIFEST_RELS: dict[str, str] = {
    "v5_manifest": "campaigns/covid/dp_route_decomp_02b_v5/campaign.json",
    "v6_manifest": "campaigns/covid/dp_route_decomp_02b_v6/campaign.json",
    "dp_union_04_manifest": "campaigns/covid/dp_union_04/campaign.json",
}
EXPECTED_PROTOCOLS_PATH = "data/config/protocols_covid_dp_dedicated.json"
EXPECTED_SCHEDULED_PROTOCOL_ID = "SOP-017-DEDDEPT"
EXPECTED_S3_PREFIX = "campaign/covid_dp_route_decomp_02b_v7/"
EXPECTED_IMAGE_TAG = "dp-route-decomp-02b-v7"
EXPECTED_READOUT_REL = "campaigns/covid/dp_route_decomp_02b_v7/readout.py"
EXPECTED_N_BLOCKS = len(ARM_SCHEDULE)
EXPECTED_TOTAL_CELLS = EXPECTED_N_BLOCKS * SEEDS_PER_BLOCK
EXPECTED_UNIQUE_SEEDS = sum(hi - lo + 1 for lo, hi in SEED_RANGES_BY_THETA.values())


def _theta_tag(theta: float) -> str:
    return str(int(theta)) if float(theta) == int(theta) else str(theta)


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
        failures.append(f"{name} drift: v7={observed!r} != dp_union_04={expected!r}")
    return {"name": name, "v7": observed, "dp_union_04": expected, "matched": ok}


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
        failures.append(f"{name} drift: v7={list(observed)!r} != dp_union_04={list(expected)!r}")
    return {"name": name, "v7": list(observed), "dp_union_04": list(expected), "matched": ok}


def _resolve_path(path: Path | str | None, default_rel: str, repo_root: Path) -> Path:
    if path is None:
        return repo_root / default_rel
    p = Path(path)
    return p if p.is_absolute() else (repo_root / p)


def verify_design_thresholds_against_dp_union_04(
    v7_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify DECOMP-02b-v7 carries zero goalpost shifts relative to frozen DP-UNION-04 thresholds."""
    v7_path = _resolve_path(v7_design_path, DEFAULT_V7_DESIGN_REL, repo_root)
    dp_path = _resolve_path(dp_union_04_design_path, DEFAULT_DP_UNION_04_DESIGN_REL, repo_root)
    v7_raw = v7_path.read_text(encoding="utf-8")
    v7 = json.loads(v7_raw)
    dp = json.loads(dp_path.read_text(encoding="utf-8"))

    failures: list[str] = []
    checks: list[dict[str, Any]] = []

    for token in FORBIDDEN_HOLDOUT_TOKENS:
        if token in v7_raw:
            failures.append(f"Holdout token {token!r} found in {v7_path.name}")
    for marker in GM_HOLD_MARKERS:
        if marker in v7_raw.lower():
            failures.append(f"GM holdout marker {marker!r} found in {v7_path.name}")

    th = v7.get("zero_goalpost_shift_thresholds") or {}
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

    bans = v7.get("anti_tuning_bans") or {}
    for ban_key in (
        "ban_day34_crew_wave_in_t4",
        "ban_lag_1d_primary_shift",
        "ban_index_onset_day_shift",
        "ban_serial_swab_icc_tuning",
    ):
        if bans.get(ban_key) is not True:
            failures.append(f"Required anti-tuning ban {ban_key!r} is not True")
    if bans.get("primary_reporting_lag_days") != 0:
        failures.append(
            f"primary_reporting_lag_days must be 0, got {bans.get('primary_reporting_lag_days')!r}",
        )
    if not math.isclose(float(bans.get("index_onset_day_locked", -1.0)), 3.0, abs_tol=1e-9):
        failures.append(
            f"index_onset_day_locked must be 3.0, got {bans.get('index_onset_day_locked')!r}",
        )

    return {
        "zero_goalpost_shifts_verified": len(failures) == 0,
        "n_checks": len(checks),
        "checks": checks,
        "failures": failures,
    }


def _collect_manifest_seeds(manifest_path: Path) -> set[int]:
    if not manifest_path.is_file():
        return set()
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    out: set[int] = set()
    for block in (doc.get("blocks") or {}).values():
        if isinstance(block, Mapping):
            for s in block.get("seeds") or ():
                out.add(int(s))
    return out


def verify_seed_disjointness(
    blocks: Mapping[str, Any],
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify v7 seeds are pairwise disjoint across theta rungs and disjoint from v5/v6/DP-UNION-04/GM."""
    failures: list[str] = []
    by_theta: dict[str, list[tuple[str, tuple[int, ...]]]] = {}
    all_v7_seeds: set[int] = set()

    for bname, block in blocks.items():
        if not isinstance(block, Mapping):
            continue
        bargs = block.get("args") or {}
        t_tag = _theta_tag(float(bargs.get("theta", 0.0)))
        seeds = tuple(int(s) for s in (block.get("seeds") or ()))
        by_theta.setdefault(t_tag, []).append((bname, seeds))
        all_v7_seeds.update(seeds)

    expected_pools = {
        t_tag: tuple(range(lo, hi + 1))
        for t_tag, (lo, hi) in SEED_RANGES_BY_THETA.items()
    }
    for t_tag, expected_seeds in expected_pools.items():
        entries = by_theta.get(t_tag) or []
        if not entries:
            failures.append(f"No blocks found for theta={t_tag}")
            continue
        for bname, seeds in entries:
            if seeds != expected_seeds:
                failures.append(
                    f"Block {bname} seeds mismatch expected theta={t_tag} range "
                    f"[{expected_seeds[0]}..{expected_seeds[-1]}] (len={len(seeds)})",
                )

    theta_tags = sorted(expected_pools, key=lambda x: float(x))
    for i, ta in enumerate(theta_tags):
        sa = set(expected_pools[ta])
        for tb in theta_tags[i + 1 :]:
            sb = set(expected_pools[tb])
            ov = sorted(sa & sb)
            if ov:
                failures.append(f"Seed overlap between theta={ta} and theta={tb}: {ov[:5]}")

    overlap_report: dict[str, int] = {}
    for pool_name, reserved in RESERVED_PRIOR_SEED_POOLS.items():
        ov = sorted(all_v7_seeds & reserved)
        overlap_report[pool_name] = len(ov)
        if ov:
            failures.append(f"v7 seeds overlap reserved pool {pool_name!r}: {ov[:5]}")

    for label, rel in PRIOR_MANIFEST_RELS.items():
        prior_seeds = _collect_manifest_seeds(repo_root / rel)
        ov = sorted(all_v7_seeds & prior_seeds)
        overlap_report[label] = len(ov)
        if ov:
            failures.append(f"v7 seeds overlap live manifest {rel!r}: {ov[:5]}")

    return {
        "disjoint_verified": len(failures) == 0,
        "n_unique_v7_seeds": len(all_v7_seeds),
        "overlap_counts": overlap_report,
        "failures": failures,
    }


def _verify_transfer_matrix(v7: Mapping[str, Any], failures: list[str]) -> None:
    matrix = v7.get("dp_to_gm_transfer_matrix") or {}
    if set(matrix.keys()) != set(ARMS):
        failures.append(
            f"dp_to_gm_transfer_matrix arms mismatch: got={sorted(matrix)} expected={sorted(ARMS)}",
        )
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


def _numeric_theta_set(raw_values: Any) -> tuple[set[float], bool]:
    """Parse finite positive numeric thetas and flag duplicates or invalid entries."""
    parsed: set[float] = set()
    if not isinstance(raw_values, (list, tuple)) or not raw_values:
        return parsed, False
    for val in raw_values:
        if isinstance(val, bool):
            return parsed, False
        try:
            num = float(val)
        except (TypeError, ValueError):
            return parsed, False
        if not math.isfinite(num) or num <= 0.0:
            return parsed, False
        if any(math.isclose(num, prev, rel_tol=0.0, abs_tol=1e-9) for prev in parsed):
            return parsed, False
        parsed.add(num)
    return parsed, True


def _collect_arm_strata_coords(
    arm_id: str,
    by_theta: Any,
    observed_coords: set[tuple[str, float, str]],
) -> None:
    if not isinstance(by_theta, Mapping):
        return
    for t_key, strata in by_theta.items():
        for stratum in strata or ():
            observed_coords.add((arm_id, float(t_key), str(stratum)))


def _verify_single_arm_schedule(
    arm_entry: Mapping[str, Any],
    expected_thetas_by_arm: Mapping[str, set[float]],
    observed_coords: set[tuple[str, float, str]],
    failures: list[str],
) -> None:
    arm_id = str(arm_entry.get("arm_id", ""))
    arm_thetas, thetas_valid = _numeric_theta_set(arm_entry.get("thetas"))
    if not thetas_valid:
        failures.append(f"design.arms[{arm_id!r}].thetas must be a non-empty list of unique positive numbers")
    by_theta = arm_entry.get("strata_by_theta")
    strata_keys = list(by_theta.keys()) if isinstance(by_theta, Mapping) else []
    strata_thetas, strata_keys_valid = _numeric_theta_set(strata_keys)
    if not strata_keys_valid:
        failures.append(f"design.arms[{arm_id!r}].strata_by_theta must map unique positive thetas to strata")
    if thetas_valid and strata_keys_valid and arm_thetas != strata_thetas:
        failures.append(
            f"design.arms[{arm_id!r}].thetas ({sorted(arm_thetas)}) disagrees with "
            f"strata_by_theta keys ({sorted(strata_thetas)})",
        )
    expected_arm_thetas = expected_thetas_by_arm.get(arm_id, set())
    if thetas_valid and arm_thetas != expected_arm_thetas:
        failures.append(
            f"design.arms[{arm_id!r}].thetas ({sorted(arm_thetas)}) does not match canonical "
            f"ARM_SCHEDULE thetas ({sorted(expected_arm_thetas)})",
        )
    if strata_keys_valid:
        _collect_arm_strata_coords(arm_id, by_theta, observed_coords)


def _verify_arm_thetas_and_strata(v7: Mapping[str, Any], failures: list[str]) -> None:
    expected_coords = set(ARM_SCHEDULE)
    expected_thetas_by_arm: dict[str, set[float]] = {}
    for arm_id, theta, _stratum in ARM_SCHEDULE:
        expected_thetas_by_arm.setdefault(arm_id, set()).add(float(theta))
    observed_coords: set[tuple[str, float, str]] = set()
    for arm_entry in v7.get("arms") or ():
        if isinstance(arm_entry, Mapping):
            _verify_single_arm_schedule(
                arm_entry, expected_thetas_by_arm, observed_coords, failures,
            )
    if observed_coords != expected_coords:
        failures.append("design.arms strata_by_theta schedule does not match canonical ARM_SCHEDULE")


def _verify_design_schedule_and_contrasts(v7: Mapping[str, Any], failures: list[str]) -> None:
    crn = v7.get("crn_pairing") or {}
    if int(crn.get("seeds_per_block", -1)) != SEEDS_PER_BLOCK:
        failures.append(f"design.crn_pairing.seeds_per_block must be {SEEDS_PER_BLOCK}")
    if int(crn.get("n_blocks", -1)) != EXPECTED_N_BLOCKS:
        failures.append(f"design.crn_pairing.n_blocks must be {EXPECTED_N_BLOCKS}")
    if int(crn.get("n_unique_biology_seeds", -1)) != EXPECTED_UNIQUE_SEEDS:
        failures.append(
            f"design.crn_pairing.n_unique_biology_seeds must be {EXPECTED_UNIQUE_SEEDS}",
        )

    _verify_arm_thetas_and_strata(v7, failures)

    mt = v7.get("multiple_testing") or {}
    raw_contrasts = mt.get("factorial_attribution_contrasts") or ()
    expected_contrasts = [
        (cid, treat, ref, tuple(float(t) for t in thetas), stratum)
        for cid, treat, ref, thetas, stratum in FACTORIAL_ATTRIBUTION_CONTRASTS
    ]
    observed_contrasts = [
        (
            str(c.get("contrast_id")),
            str(c.get("treatment_arm")),
            str(c.get("reference_arm")),
            tuple(float(t) for t in (c.get("thetas") or ())),
            str(c.get("stratum")),
        )
        for c in raw_contrasts
        if isinstance(c, Mapping)
    ]
    if observed_contrasts != expected_contrasts:
        failures.append(
            "design.multiple_testing.factorial_attribution_contrasts does not match canonical FACTORIAL_ATTRIBUTION_CONTRASTS",
        )


def _verify_kagoshima_pooled_family(
    mt: Mapping[str, Any],
    prim: Any,
    failures: list[str],
) -> None:
    _verify_kagoshima_pooled_family(mt, prim, failures)


def _verify_governance_and_inference(v7: Mapping[str, Any], failures: list[str]) -> None:
    waiver = (v7.get("governance") or {}).get("adv048_waiver")
    if not isinstance(waiver, Mapping):
        failures.append("design.governance.adv048_waiver record is missing")
    else:
        if waiver.get("waiver_granted") is not True:
            failures.append("design.governance.adv048_waiver.waiver_granted must be True")
        if waiver.get("authorized_by") != "bckirkup":
            failures.append(
                f"design.governance.adv048_waiver.authorized_by={waiver.get('authorized_by')!r} != 'bckirkup'",
            )
        if int(waiver.get("authorized_seeds_per_block", -1)) != SEEDS_PER_BLOCK:
            failures.append(
                f"design.governance.adv048_waiver.authorized_seeds_per_block != {SEEDS_PER_BLOCK}",
            )
        if int(waiver.get("authorized_n_blocks", -1)) != EXPECTED_N_BLOCKS:
            failures.append(
                f"design.governance.adv048_waiver.authorized_n_blocks must be {EXPECTED_N_BLOCKS}",
            )
        if int(waiver.get("default_seed_cap_per_block", -1)) != 24:
            failures.append("design.governance.adv048_waiver.default_seed_cap_per_block must be 24")
        if int(waiver.get("authorized_total_cells", -1)) != EXPECTED_TOTAL_CELLS:
            failures.append(
                f"design.governance.adv048_waiver.authorized_total_cells must be {EXPECTED_TOTAL_CELLS}",
            )

    mt = v7.get("multiple_testing") or {}
    prim = mt.get("primary_inference")
    if not isinstance(prim, Mapping) or prim.get("test_type") != "two_sided_sign_test":
        failures.append("design.multiple_testing.primary_inference must designate two_sided_sign_test")
    elif int(prim.get("holm_bonferroni_family_size", -1)) != 6:
        failures.append("design.multiple_testing.primary_inference.holm_bonferroni_family_size must be 6")
    kag_cfg = mt.get("kagoshima_paired_contrast")
    if not isinstance(kag_cfg, Mapping) or int(kag_cfg.get("pooled_family_size", -1)) != 2:
        failures.append("design.multiple_testing.kagoshima_paired_contrast.pooled_family_size must be 2")
    if isinstance(prim, Mapping) and int(prim.get("kagoshima_pooled_holm_bonferroni_family_size", -1)) != 2:
        failures.append(
            "design.multiple_testing.primary_inference.kagoshima_pooled_holm_bonferroni_family_size must be 2",
        )


def _verify_scheduled_blocks(
    blocks: Mapping[str, Any],
    failures: list[str],
) -> dict[str, Any]:
    expected_block_names: set[str] = set()
    total_cells = 0
    cells_by_arm: dict[str, int] = {arm: 0 for arm in ARMS}
    blocks_by_arm: dict[str, int] = {arm: 0 for arm in ARMS}

    for arm_id, theta, stratum in ARM_SCHEDULE:
        t_tag = _theta_tag(theta)
        bname = f"{arm_id}_t{t_tag}_{stratum}"
        expected_block_names.add(bname)
        block = blocks.get(bname)
        if not isinstance(block, Mapping):
            failures.append(f"Missing scheduled block {bname!r}")
            continue
        seeds = tuple(int(s) for s in (block.get("seeds") or ()))
        if len(seeds) != SEEDS_PER_BLOCK:
            failures.append(
                f"Block {bname} has {len(seeds)} seeds; expected exactly {SEEDS_PER_BLOCK}",
            )
        if len(set(seeds)) != len(seeds):
            failures.append(f"Block {bname} contains duplicate seeds")
        bargs = block.get("args") or {}
        if bargs.get("arm_id") != arm_id:
            failures.append(f"Block {bname} args.arm_id={bargs.get('arm_id')!r} != {arm_id!r}")
        if not math.isclose(float(bargs.get("theta", -1.0)), float(theta), abs_tol=1e-9):
            failures.append(f"Block {bname} args.theta={bargs.get('theta')!r} != {theta!r}")
        if bargs.get("kagoshima_stratum") != stratum:
            failures.append(
                f"Block {bname} args.kagoshima_stratum={bargs.get('kagoshima_stratum')!r} != {stratum!r}",
            )
        if bargs.get("protocols_path") != EXPECTED_PROTOCOLS_PATH:
            failures.append(f"Block {bname} protocols_path mismatch: {bargs.get('protocols_path')!r}")
        expected_base = SEED_RANGES_BY_THETA[t_tag][0]
        if int(bargs.get("seed_base", -1)) != expected_base:
            failures.append(
                f"Block {bname} seed_base={bargs.get('seed_base')!r} != {expected_base}",
            )
        expected_ctrl = ARM_DEFAULT_CONTROLS[arm_id]
        structural_keys = {"theta", "arm_id", "design", "protocols_path", "kagoshima_stratum", "seed_base"}
        actual_ctrl = {k: v for k, v in bargs.items() if k not in structural_keys}
        if actual_ctrl != expected_ctrl:
            failures.append(
                f"Block {bname} control tokens {actual_ctrl!r} != expected {expected_ctrl!r}",
            )
        extra_unregistered = set(actual_ctrl) - set(SHARED_PARAMETER_TOKENS)
        if extra_unregistered:
            failures.append(f"Block {bname} uses unregistered tokens: {sorted(extra_unregistered)}")

        total_cells += len(seeds)
        cells_by_arm[arm_id] += len(seeds)
        blocks_by_arm[arm_id] += 1

    extra_blocks = sorted(set(blocks.keys()) - expected_block_names)
    if extra_blocks:
        failures.append(f"Unexpected extra blocks in campaign.json: {extra_blocks}")

    for theta in KAGOSHIMA_PAIRED_CONTRAST_THETAS:
        t_tag = _theta_tag(theta)
        ash = blocks.get(f"{KAGOSHIMA_PAIRED_CONTRAST_ARM}_t{t_tag}_ashore")
        abo = blocks.get(f"{KAGOSHIMA_PAIRED_CONTRAST_ARM}_t{t_tag}_aboard")
        if isinstance(ash, Mapping) and isinstance(abo, Mapping):
            if tuple(ash.get("seeds") or ()) != tuple(abo.get("seeds") or ()):
                failures.append(
                    f"Kagoshima CRN seed mismatch on {KAGOSHIMA_PAIRED_CONTRAST_ARM} at theta={t_tag}",
                )

    return {
        "n_blocks": len(blocks),
        "n_arms": len(ARMS),
        "total_cells": total_cells,
        "blocks_by_arm": blocks_by_arm,
        "cells_by_arm": cells_by_arm,
    }


def verify_campaign_manifest(
    campaign_path: Path | str | None = None,
    design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify DECOMP-02b-v7 campaign.json & design.json structural, CRN, disjoint-seed, firewall, and token invariants."""
    c_path = _resolve_path(campaign_path, DEFAULT_V7_CAMPAIGN_REL, repo_root)
    d_path = _resolve_path(design_path, DEFAULT_V7_DESIGN_REL, repo_root)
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

    if campaign.get("protocols_path") != EXPECTED_PROTOCOLS_PATH:
        failures.append(f"campaign.protocols_path must be {EXPECTED_PROTOCOLS_PATH!r}")
    if design.get("protocols_path") != EXPECTED_PROTOCOLS_PATH:
        failures.append(f"design.protocols_path must be {EXPECTED_PROTOCOLS_PATH!r}")
    if design.get("scheduled_protocol_id") != EXPECTED_SCHEDULED_PROTOCOL_ID:
        failures.append(f"design.scheduled_protocol_id must be {EXPECTED_SCHEDULED_PROTOCOL_ID!r}")
    if campaign.get("s3_prefix") != EXPECTED_S3_PREFIX:
        failures.append(f"campaign.s3_prefix must be {EXPECTED_S3_PREFIX!r}")
    if campaign.get("image_tag") != EXPECTED_IMAGE_TAG:
        failures.append(f"campaign.image_tag must be {EXPECTED_IMAGE_TAG!r}")
    if campaign.get("readout") != EXPECTED_READOUT_REL:
        failures.append(f"campaign.readout must be {EXPECTED_READOUT_REL!r}")
    if campaign.get("require_image_digest") is not True:
        failures.append("campaign.require_image_digest must be True")

    if sorted(float(t) for t in design.get("thetas") or ()) != sorted(THETA_LATTICE):
        failures.append(f"design.thetas must equal {list(THETA_LATTICE)}")
    if tuple(design.get("shared_parameter_tokens") or ()) != SHARED_PARAMETER_TOKENS:
        failures.append("design.shared_parameter_tokens does not match canonical 8 Grade-A/B tokens")

    _verify_transfer_matrix(design, failures)
    _verify_design_schedule_and_contrasts(design, failures)
    _verify_governance_and_inference(design, failures)
    blocks = campaign.get("blocks") or {}
    counts = _verify_scheduled_blocks(blocks, failures)
    disjoint = verify_seed_disjointness(blocks, repo_root=repo_root)
    failures.extend(disjoint["failures"])

    expected_total = int((design.get("crn_pairing") or {}).get("total_cells", 0))
    if counts["total_cells"] != expected_total or counts["total_cells"] != EXPECTED_TOTAL_CELLS:
        failures.append(
            f"Manifest total_cells={counts['total_cells']} != expected {EXPECTED_TOTAL_CELLS} (design={expected_total})",
        )
    if counts["n_blocks"] != EXPECTED_N_BLOCKS:
        failures.append(f"Manifest n_blocks={counts['n_blocks']} != expected {EXPECTED_N_BLOCKS}")
    if disjoint["n_unique_v7_seeds"] != EXPECTED_UNIQUE_SEEDS:
        failures.append(
            f"Manifest n_unique_v7_seeds={disjoint['n_unique_v7_seeds']} != expected {EXPECTED_UNIQUE_SEEDS}",
        )

    return {
        "manifest_verified": len(failures) == 0,
        "counts": counts,
        "seed_disjointness": disjoint,
        "failures": failures,
    }


def verify_all(
    campaign_path: Path | str | None = None,
    design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Run threshold zero-drift, manifest/CRN/token/firewall, and seed-disjointness verification."""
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
    parser.add_argument("--campaign", default=DEFAULT_V7_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_V7_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    args = parser.parse_args(argv)
    report = verify_all(args.campaign, args.design, args.dp_union_04_design)
    print(json.dumps(report, indent=2))
    return 0 if report["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
