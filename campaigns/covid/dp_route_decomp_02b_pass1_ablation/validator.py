#!/usr/bin/env python3
"""Pre-execution design, seed, manifest, and anti-goalpost validator."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_pass1_ablation import (  # noqa: E402
    ARM_CONTROLS,
    ARM_IDS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    EXPECTED_ARM_ECHO,
    INTERIOR_THETAS,
    NON_SERIALIZED_FROZEN_CONTROL_TOKENS,
    PATHOGEN_ID,
    SEEDS,
    STRATUM,
    TOTAL_CELLS,
    TRANSFER_CLASS_PASS,
    TRANSFER_CLASSES,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    verify_design_thresholds_against_dp_union_04,
)

DEFAULT_DESIGN_REL = "campaigns/covid/dp_route_decomp_02b_pass1_ablation/design.json"
DEFAULT_DESIGN = _REPO_ROOT / DEFAULT_DESIGN_REL
DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_pass1_ablation/campaign.json"
PRIOR_MANIFEST_RELS = {
    "v5": "campaigns/covid/dp_route_decomp_02b_v5/campaign.json",
    "v6": "campaigns/covid/dp_route_decomp_02b_v6/campaign.json",
    "v7": "campaigns/covid/dp_route_decomp_02b_v7/campaign.json",
    "theta_bracket_2030": "campaigns/covid/dp_route_decomp_02b_theta_bracket/campaign.json",
    "dp_union_04_reserve": "campaigns/covid/dp_union_04/campaign.json",
    "sealed_external_validation": "campaigns/covid/gm_blind_val_02/campaign.json",
}
CAMPAIGN_STATUSES = {"declared_pre_execution", "pre_registered_unexecuted", "completed"}
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
TREE_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def _values_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=1e-9)
    return left == right


def _collect_manifest_seeds(path: Path) -> set[int]:
    if not path.is_file():
        return set()
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {
        int(seed)
        for block in (doc.get("blocks") or {}).values()
        if isinstance(block, Mapping)
        for seed in block.get("seeds") or ()
    }


def verify_seed_disjointness(
    blocks: Mapping[str, Any],
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify exact fresh CRN seed reuse within this campaign and zero overlap outside it."""
    failures: list[str] = []
    all_seeds: set[int] = set()
    expected = tuple(int(seed) for seed in SEEDS)
    for block_name, block in blocks.items():
        seeds = tuple(int(seed) for seed in (block.get("seeds") or ()))
        if seeds != expected:
            failures.append(f"block {block_name!r} does not use the exact shared fresh seed list")
        all_seeds.update(seeds)
    overlap_report: dict[str, int] = {}
    for label, rel in PRIOR_MANIFEST_RELS.items():
        overlap = sorted(all_seeds & _collect_manifest_seeds(repo_root / rel))
        overlap_report[label] = len(overlap)
        if overlap:
            failures.append(f"fresh seeds overlap {label}: {overlap[:5]}")
    return {
        "disjoint_verified": not failures,
        "n_unique_fresh_seeds": len(all_seeds),
        "shared_seed_list_reused_across_blocks": True,
        "overlap_counts": overlap_report,
        "failures": failures,
    }


def _verify_design_identity(design: Mapping[str, Any], failures: list[str]) -> None:
    if design.get("campaign_id") != CAMPAIGN_ID:
        failures.append("design campaign_id mismatch")
    if design.get("status") != "declared_pre_execution":
        failures.append("design status must remain declared_pre_execution in Phase 1")
    coordinates = design.get("coordinates") or {}
    if list(coordinates.get("arms") or ()) != list(ARM_IDS):
        failures.append("design coordinate arms mismatch")
    if [float(x) for x in coordinates.get("interior_thetas") or ()] != list(INTERIOR_THETAS):
        failures.append("design interior theta grid mismatch")
    if coordinates.get("stratum") != STRATUM:
        failures.append("design stratum mismatch")
    seeds = coordinates.get("seeds") or {}
    if [int(x) for x in seeds.get("values") or ()] != list(SEEDS):
        failures.append("design fresh seed values mismatch")
    if int(coordinates.get("total_cells") or -1) != TOTAL_CELLS:
        failures.append("design total cell count mismatch")


def _verify_design_arms(design: Mapping[str, Any], failures: list[str]) -> None:
    arms = {
        str(row.get("arm_id")): row
        for row in design.get("arms") or ()
        if isinstance(row, Mapping)
    }
    if set(arms) != set(ARM_IDS):
        failures.append("design arms do not exactly match the three orthogonal arms")
        return
    for arm_id in ARM_IDS:
        row = arms[arm_id]
        overrides = row.get("overrides") or {}
        for token, expected in EXPECTED_ARM_ECHO[arm_id].items():
            if not _values_equal(overrides.get(token), expected):
                failures.append(f"{arm_id} override {token} mismatch")
        if row.get("transfer_class") != TRANSFER_CLASSES[arm_id]:
            failures.append(f"{arm_id} transfer class mismatch")
        if row.get("transfers_to_external_validation") is not TRANSFER_CLASS_PASS[arm_id]:
            failures.append(f"{arm_id} external-validation transfer boolean mismatch")
    matrix = design.get("dp_to_gm_transfer_matrix") or {}
    for arm_id in ARM_IDS:
        entry = matrix.get(arm_id) or {}
        if entry.get("transfer_class") != TRANSFER_CLASSES[arm_id]:
            failures.append(f"transfer matrix {arm_id} class mismatch")


def verify_design(
    design_path: Path = DEFAULT_DESIGN,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify the frozen pre-registration structure and zero-goalpost declarations."""
    failures: list[str] = []
    design = json.loads(design_path.read_text(encoding="utf-8"))
    _verify_design_identity(design, failures)
    _verify_design_arms(design, failures)
    thresholds = verify_design_thresholds_against_dp_union_04(
        design_path,
        repo_root / "picard_framework/runs/covid_dp_union_04_design.json",
        repo_root=repo_root,
    )
    failures.extend(thresholds["failures"])
    waiver = (design.get("governance") or {}).get("adv048_waiver") or {}
    if waiver.get("waiver_granted") is not True:
        failures.append("structured ADV-048 waiver missing")
    if int(waiver.get("authorized_total_cells") or -1) != TOTAL_CELLS:
        failures.append("ADV-048 waiver total cell count mismatch")
    if int(waiver.get("authorized_n_unique_biology_seeds") or -1) != len(SEEDS):
        failures.append("ADV-048 waiver unique seed count mismatch")
    return {
        "valid": not failures,
        "failures": failures,
        "zero_goalpost": thresholds,
        "campaign_id": CAMPAIGN_ID,
    }


def _verify_campaign_pinning(spec: Mapping[str, Any], status: str, failures: list[str]) -> None:
    pin_fields = ("image_digest", "engine_git_sha", "engine_tree_sha256")
    if status == "declared_pre_execution":
        if any(spec.get(field) is not None for field in pin_fields):
            failures.append("Phase-1 campaign must remain unpinned")
        return
    if not isinstance(spec.get("image_digest"), str) or not DIGEST_RE.match(str(spec.get("image_digest"))):
        failures.append("pinned image_digest must be sha256:<64 lowercase hex>")
    if not isinstance(spec.get("engine_git_sha"), str) or not GIT_SHA_RE.match(str(spec.get("engine_git_sha"))):
        failures.append("pinned engine_git_sha must be a 40-character lowercase hex SHA")
    if not isinstance(spec.get("engine_tree_sha256"), str) or not TREE_SHA_RE.match(str(spec.get("engine_tree_sha256"))):
        failures.append("pinned engine_tree_sha256 must be 64 lowercase hex characters")


def _verify_campaign_identity(spec: Mapping[str, Any], failures: list[str]) -> None:
    if spec.get("name") != CAMPAIGN_NAME:
        failures.append("campaign name mismatch")
    status = str(spec.get("status") or "")
    if status not in CAMPAIGN_STATUSES:
        failures.append("campaign status must be declared_pre_execution, pre_registered_unexecuted, or completed")
    else:
        _verify_campaign_pinning(spec, status, failures)
    if spec.get("require_image_digest") is not True:
        failures.append("require_image_digest must be true")
    if spec.get("runtime_block_args") is not True:
        failures.append("runtime_block_args must be true")
    if spec.get("readout_design") != DEFAULT_DESIGN_REL:
        failures.append("readout_design must be the frozen ablation design")
    if spec.get("pathogen_id") != PATHOGEN_ID:
        failures.append("campaign pathogen_id mismatch")
    firewall = spec.get("firewall") or {}
    if firewall.get("gm_blind_val_02_sealed") is not True:
        failures.append("external validation seal firewall missing")
    if firewall.get("theta_selection_performed") is not False:
        failures.append("theta selection firewall must be false")


def _verify_campaign_blocks(spec: Mapping[str, Any], failures: list[str]) -> None:
    blocks = spec.get("blocks") or {}
    expected_names = {
        f"{arm}_t{int(theta)}_{STRATUM}"
        for arm in ARM_IDS
        for theta in INTERIOR_THETAS
    }
    if set(blocks) != expected_names:
        failures.append("campaign block coordinate set mismatch")
        return
    for arm in ARM_IDS:
        for theta in INTERIOR_THETAS:
            name = f"{arm}_t{int(theta)}_{STRATUM}"
            block = blocks[name]
            args = block.get("args") or {}
            if not _values_equal(args.get("theta"), theta):
                failures.append(f"{name} theta mismatch")
            if args.get("arm_id") != arm or args.get("kagoshima_stratum") != STRATUM:
                failures.append(f"{name} arm/stratum mismatch")
            for token, expected in ARM_CONTROLS[arm].items():
                if token in NON_SERIALIZED_FROZEN_CONTROL_TOKENS:
                    continue
                if not _values_equal(args.get(token), expected):
                    failures.append(f"{name} arg {token} mismatch")
            for token in ("dp_pass1_never_swabbed_only", "dp_feb19_21_disembarkation"):
                expected = EXPECTED_ARM_ECHO[arm][token]
                if not _values_equal(args.get(token), expected):
                    failures.append(f"{name} arg {token} mismatch")
            if "subclinical_predicate_mode" in args:
                failures.append(f"{name} forbidden Arm-1a triage token present")
            if block.get("artifact") != f"cell_{name}_{{seed}}.json":
                failures.append(f"{name} artifact template mismatch")
    if sum(len(block.get("seeds") or ()) for block in blocks.values()) != TOTAL_CELLS:
        failures.append("campaign total cell count mismatch")


def verify_campaign(
    campaign_path: Path = DEFAULT_CAMPAIGN,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Verify executable-manifest coordinates and fresh-seed disjointness."""
    failures: list[str] = []
    spec = json.loads(campaign_path.read_text(encoding="utf-8"))
    _verify_campaign_identity(spec, failures)
    _verify_campaign_blocks(spec, failures)
    seeds = verify_seed_disjointness(spec.get("blocks") or {}, repo_root=repo_root)
    failures.extend(seeds["failures"])
    canary = (spec.get("blocks") or {}).get("arm_2_3_pass1_only_t2320_ashore") or {}
    if canary.get("prereceipt_canary_sizes") != [20]:
        failures.append("theta-2320 Pass-1 canary must declare prereceipt size 20")
    return {
        "valid": not failures,
        "failures": failures,
        "seed_disjointness": seeds,
        "campaign_name": spec.get("name"),
    }


def validate_all(
    design_path: Path = DEFAULT_DESIGN,
    campaign_path: Path = DEFAULT_CAMPAIGN,
    *,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    design = verify_design(design_path, repo_root=repo_root)
    campaign = verify_campaign(campaign_path, repo_root=repo_root)
    failures = design["failures"] + campaign["failures"]
    return {
        "schema": "crusher/covid-dp-pass1-ablation/design-validation/v1",
        "valid": not failures,
        "failures": failures,
        "design": design,
        "campaign": campaign,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", default=str(DEFAULT_DESIGN))
    parser.add_argument("--campaign", default=str(DEFAULT_CAMPAIGN))
    parser.add_argument("--out", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    result = validate_all(Path(args.design), Path(args.campaign))
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"WROTE {out}")
    else:
        print(text, end="")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
