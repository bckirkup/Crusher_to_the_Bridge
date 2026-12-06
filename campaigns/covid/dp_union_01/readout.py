#!/usr/bin/env python3
"""DP-UNION-01 readout: the frozen joint contract over theta.

Applies the criteria frozen in ``docs/covid/covid_dp_union_01_design.md`` to
the cell artifacts of ``campaigns/covid/dp_union_01``. Every threshold is
read from the design JSON's ``joint_contract`` block; changing one after a
cell ran is a criterion change, not a readout fix.

``campaigns/covid/dp_union_02/readout.py`` is a shim onto this module. The
DP-UNION-02 profile applies the frozen acquisition dead rule and reports
specimen-count side rules. It does not adopt a representativeness rule, and
it does not replace the attack band shared with held-out ``covid.H5``.

Usage:
    aws s3 sync s3://<bucket>/campaign/covid_dp_union_01/ out/dpunion/
    scripts/campaign readout covid/dp_union_01 -- --cells-dir out/dpunion \
        --out docs/covid/dp_union_01_readout.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_dp_union_01_design.json"
_ARM = "union_niid"
_PROTOCOLS = "data/config/protocols_covid_dp_dedicated.json"
_ORDER = "SOP-017-DEDQUARTER"
_PARENT_ORDER = "SOP-017-DEDICATED"
_EXEMPT = {"crew_general": 0.25}
_WAVE = "crew_wave"
_ACTIVATION_EPOCH = 391
_ONSET_DAY = 3.0
_ALPHA, _BETA = 0.18, 58.0
_LEGS = ("timing_ignition", "timing_before_share", "attack", "during",
         "capture", "t3", "onboard_table")
_FIT_TARGETS = _REPO_ROOT / "data/observation/covid_fit_targets.json"
_ATTACK_BAND_REMOVAL_SITE = (
    "campaigns/covid/dp_union_01/readout.py _class_legs attack leg; "
    "stop reading joint_contract.attack_infections_band into the scored "
    "selector and leave covid.H5 in held_out_anchors"
)
DECISIONS_BEFORE_ANY_ROW_IS_SCORED = (
    "Approve a representativeness rule. The positive-count proxy and the "
    "infection-based wording are both unadopted; neither may change "
    "consistent until the owner chooses.",
    "Remove the joint attack selector's dependence on the covid.H5 "
    "[712, 960] band at the named removal site. Do not substitute a new "
    "band or call the current band independent validation.",
    "Keep data/observation/covid_fit_targets.json unchanged until Devin's "
    "historical observation crosswalk.",
)


def scoring_profile(task_id: str | None) -> dict[str, Any]:
    """Which frozen text this shared reducer is allowed to apply."""
    if task_id == "DP-UNION-02":
        return {
            "task_id": task_id,
            "dead_rule": "no_aboard_window_acquisitions",
            "report_specimen_count_side_rules": True,
            "representativeness": "pending_owner_approval",
            "flag_h5_attack_dependency": True,
        }
    return {
        "task_id": task_id or "DP-UNION-01",
        "dead_rule": "p31_equals_zero",
        "report_specimen_count_side_rules": False,
        "representativeness": "fit01_p31_report_only",
        "flag_h5_attack_dependency": False,
    }


def _load_cells(cells_dir: Path, design_id: str) -> dict[float, dict[int, dict[str, Any]]]:
    """Every ``cell_<seed>.json`` under ``cells_dir``, keyed theta -> seed."""
    cells: dict[float, dict[int, dict[str, Any]]] = {}
    for path in sorted(cells_dir.rglob("cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        block = payload.get("dp_union") or {}
        if payload.get("design_id") != design_id:
            continue
        if block.get("arm_id") != _ARM or block.get("smoke_num_epochs") is not None:
            continue
        by_seed = cells.setdefault(float(block["theta"]), {})
        if int(block["seed"]) in by_seed:
            raise SystemExit(f"duplicate cell for {path}")
        by_seed[int(block["seed"])] = payload
    return cells


def _audit_inherited(cell: dict[str, Any], theta: float) -> dict[str, bool]:
    """The DP-THETA-FIT-01 invariants that carry over unchanged."""
    block = cell["dp_union"]
    witness = cell.get("quarantine_witness") or {}
    fidelity = cell.get("platform_fidelity") or {}
    scale = (cell.get("dose_response") or {}).get("susceptibility_scale")
    return {
        "platform": fidelity.get("resolved_platform_id") == "diamond_princess",
        "index_onset_day": math.isclose(
            float(cell.get("index_onset_day") or math.nan), _ONSET_DAY,
            rel_tol=0.0, abs_tol=1e-9,
        ),
        "index_shedding_at_day0": cell.get("index_shedding_at_day0") is True,
        "susceptibility_scale": scale is not None and math.isclose(
            scale, theta * (_ALPHA + _BETA) / _ALPHA, rel_tol=1e-9,
        ),
        "quarantine_activation": (
            bool(witness.get("activated"))
            and witness.get("activation_epoch") == _ACTIVATION_EPOCH
        ),
        "close_zones": not fidelity.get("close_zones_fired_flag"),
        "testing_ran": block["t3"]["specimens_through_day"] > 0,
        "observable_agrees": (
            block["onboard_table"]["positives_through_day"]
            == cell["observables"]["campaign_positives"]
        ),
    }


def _audit_wave(
    cell: dict[str, Any], contract: dict[str, Any],
) -> dict[str, bool]:
    """The armed crew wave: day 34 only, wave-tagged, within its test count."""
    table = cell["dp_union"]["onboard_table"]
    t3_day = int(contract["t3"]["through_day_index"])
    wave_day = int(contract["onboard_table"]["through_day_index"])
    late_days = {int(d) for d in table["by_day"] if int(d) > t3_day}
    late = sum(
        row["specimens"] for day, row in table["by_day"].items()
        if int(day) > t3_day
    )
    tagged = table["specimens_by_wave"]
    return {
        "no_specimen_after_wave_day": (
            table["last_specimen_day"] is not None
            and table["last_specimen_day"] <= wave_day
        ),
        "late_specimens_are_the_wave": (
            late_days <= {wave_day}
            and set(tagged) <= {_WAVE}
            and late == tagged.get(_WAVE, 0)
        ),
        "wave_ran": (
            0 < tagged.get(_WAVE, 0)
            <= int(contract["onboard_table"]["wave_tests"])
        ),
    }


def _audit_arming(cell: dict[str, Any]) -> dict[str, bool]:
    """The union's three arming keys, echoed as resolved by the engine."""
    fidelity = cell.get("platform_fidelity") or {}
    fired = set(fidelity.get("fired_protocol_ids") or ())
    crew = cell.get("crew_window") or {}
    total = (crew.get("at_activation") or {}).get("total_crew")
    drawn = (crew.get("exempt_fraction_drawn") or {}).get(_ORDER) or {}
    duty = (cell.get("crew_duty_exclusion") or {}).get("resolved") or {}
    channel = cell.get("specimen_channel") or {}
    capture = cell["dp_union"]["capture"]
    return {
        "protocols_path": fidelity.get("protocols_path") == _PROTOCOLS,
        "quarter_order_fired": _ORDER in fired and _PARENT_ORDER not in fired,
        "exempt_fraction_echo": (
            crew.get("exempt_fraction") == _EXEMPT
            and not crew.get("exempt_work_zones")
        ),
        "exempt_fraction_drawn": (
            total is not None
            and drawn == {"crew_general": int(_EXEMPT["crew_general"] * total + 0.5)}
        ),
        "crew_duty_exclusion": duty.get("enabled") is True,
        "retest_sweeps_armed": channel.get("retest_negatives_on_sweep") is True,
        "campaign_waves_armed": channel.get("campaign_waves") == [_WAVE],
        "funnel_present": (
            capture["infections_funnel"] > 0 or cell["infections_total"] == 0
        ),
    }


def _audit_cell(
    cell: dict[str, Any], theta: float, contract: dict[str, Any],
) -> list[str]:
    """Audit-invariant deviations of one cell (empty list = clean)."""
    checks = {
        **_audit_inherited(cell, theta),
        **_audit_wave(cell, contract),
        **_audit_arming(cell),
    }
    return sorted(name for name, ok in checks.items() if not ok)


def _median(values: list[Any]) -> float | None:
    kept = [v for v in values if v is not None]
    return statistics.median(kept) if kept else None


def _path(cell: dict[str, Any], *keys: str) -> Any:
    value: Any = cell
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _side(counts: list[int], target: int, fraction: float) -> dict[str, Any]:
    """FIT-01's side rule on the scored class (18 of 24 as a fraction)."""
    need = math.ceil(fraction * len(counts))
    above = sum(1 for c in counts if c > target)
    below = sum(1 for c in counts if c < target)
    side = "compatible"
    if above >= need:
        side = "above"
    elif below >= need:
        side = "below"
    return {
        "target": target,
        "median": statistics.median(counts),
        "seeds_above_target": above,
        "seeds_below_target": below,
        "seeds_needed_to_exclude": need,
        "side": side,
        "ok": side == "compatible",
    }


def _before_share(cell: dict[str, Any]) -> float | None:
    onsets = _path(cell, "observables", "recorded_onsets") or 0
    before = _path(cell, "observables", "onsets_before_split_day") or 0
    return before / onsets if onsets > 0 else None


def _banded(values: list[Any], low: float, high: float) -> dict[str, Any]:
    """A median leg that passes inside the closed interval [low, high]."""
    median = _median(values)
    return {
        "median": median,
        "band": [low, high],
        "ok": median is not None and low <= median <= high,
    }


def _ignition(cells: list[dict[str, Any]], day_max: int) -> dict[str, Any]:
    """Median ignition day; a cell that never ignites counts as +inf."""
    days = [
        math.inf if (day := c["dp_union"]["timing"]["ignition_day"]) is None
        else day
        for c in cells
    ]
    median = statistics.median(days) if days else None
    return {
        "median": None if median in (None, math.inf) else median,
        "never_ignited": sum(1 for d in days if d == math.inf),
        "day_max": day_max,
        "ok": median is not None and median <= day_max,
    }


def _class_legs(
    cells: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Every leg of the joint contract on one conditioning class."""
    enough = len(cells) >= int(contract["conditioning"]["min_class_cells"])
    if not cells:
        return {
            name: {"median": None, "pass": False,
                   "verdict": "insufficient class mass"}
            for name in _LEGS
        }
    share = contract["before_share"]
    fraction = float(contract["side_fraction"])
    legs = {
        "timing_ignition": _ignition(
            cells, int(contract["ignition"]["day_max"]),
        ),
        "timing_before_share": _banded(
            [_before_share(c) for c in cells],
            share["record"] - share["tolerance"],
            share["record"] + share["tolerance"],
        ),
        # Removal site for the H5 dependence. This scored interval is
        # joint_contract.attack_infections_band, the same [712, 960] band as
        # held-out covid.H5. Do not write a replacement band here.
        "attack": _banded(
            [c["infections_total"] for c in cells],
            *contract["attack_infections_band"],
        ),
        "during": _banded(
            [c.get("infections_during_window") for c in cells],
            *contract["during_quarantine_band"],
        ),
        "capture": _banded(
            [c["dp_union"]["capture"]["conditioned_capture"] for c in cells],
            float(contract["conditioned_capture"]["floor"]), 1.0,
        ),
        "t3": _side(
            [c["dp_union"]["t3"]["positives_through_day"] for c in cells],
            int(contract["t3"]["cumulative_positives"]), fraction,
        ),
        "onboard_table": _side(
            [c["dp_union"]["onboard_table"]["positives_through_day"]
             for c in cells],
            int(contract["onboard_table"]["positives"]), fraction,
        ),
    }
    for leg in legs.values():
        leg["pass"] = bool(enough and leg.pop("ok"))
        leg["verdict"] = None if enough else "insufficient class mass"
    return legs


def _classes(
    cells: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    """The founder class (scored) and the takeoff class (reported)."""
    cond = contract["conditioning"]
    founders = int(cond["founder_min_aboard_window_acquisitions"])
    onsets = int(cond["takeoff_min_recorded_onsets"])
    return {
        "founder": [
            c for c in cells
            if (_path(c, "seed_ring", "aboard_window_acquisitions") or 0)
            >= founders
        ],
        "takeoff": [
            c for c in cells
            if (_path(c, "observables", "recorded_onsets") or 0) >= onsets
        ],
        "all": cells,
    }


def _median_by_day(cells: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Per specimen day, the median specimens and positives over cells."""
    tables = [cell["dp_union"]["onboard_table"]["by_day"] for cell in cells]
    days = sorted({day for table in tables for day in table}, key=int)
    return {
        day: {
            field: statistics.median(
                table.get(day, {}).get(field, 0) for table in tables
            )
            for field in ("specimens", "positives")
        }
        for day in days
    }


def _crew_share(cell: dict[str, Any]) -> float | None:
    by_role = cell.get("during_window_by_role") or {}
    crew = float(by_role.get("crew") or 0)
    total = crew + float(by_role.get("passenger") or 0)
    return crew / total if total > 0 else None


def _reported_only(
    seeds: list[int], cells: list[dict[str, Any]], taken: list[dict[str, Any]],
) -> dict[str, Any]:
    """Quantities the design reports and never scores."""
    secondaries = [c["infections_total"] for c in cells]
    capture = [c["dp_union"]["capture"] for c in cells]

    def _med(*keys: str) -> float | None:
        return _median([_path(c, *keys) for c in cells])

    return {
        "p31_per_seed": {
            str(s): c["dp_union"]["t3"]["positives_through_day"]
            for s, c in zip(seeds, cells)
        },
        "p34_per_seed": {
            str(s): c["dp_union"]["onboard_table"]["positives_through_day"]
            for s, c in zip(seeds, cells)
        },
        "secondaries_per_seed": dict(zip(map(str, seeds), secondaries)),
        "extinct_seeds": sum(1 for s in secondaries if s == 0),
        "median_secondaries": statistics.median(secondaries),
        "median_attack_rate": _med("attack_rate"),
        "median_specimens_through_31": _med(
            "dp_union", "t3", "specimens_through_day"),
        "median_specimens_through_34": _med(
            "dp_union", "onboard_table", "specimens_through_day"),
        "median_wave_positives": _median([
            c["dp_union"]["onboard_table"]["positives_through_day"]
            - c["dp_union"]["t3"]["positives_through_day"] for c in cells
        ]),
        "median_recorded_onsets": _med("observables", "recorded_onsets"),
        "median_lab_confirmed_total": _med("lab_confirmed_total"),
        "median_infections_before_quarantine": _med(
            "infections_before_quarantine"),
        "median_infections_during_window_all_seeds": _med(
            "infections_during_window"),
        "median_infections_after_quarantine": _med(
            "infections_after_quarantine"),
        "median_crew_share_during_takeoff": _median(
            [_crew_share(c) for c in taken]),
        "median_unconditioned_capture": _median([
            b["confirmed_funnel"] / b["infections_funnel"]
            for b in capture if b["infections_funnel"]
        ]),
        "median_infections_reachable": _median(
            [b["infections_reachable"] for b in capture]),
        "median_duty_excluded_hosts": _med(
            "crew_duty_exclusion", "excluded_hosts"),
        "duty_excluded_zero_on_takeoff_seeds": sum(
            1 for c in taken
            if not _path(c, "crew_duty_exclusion", "excluded_hosts")
        ),
        "median_realized_exempt_share": _med(
            "crew_window", "at_activation", "realized_exempt_share"),
        "median_founder_yield": _med(
            "seed_ring", "aboard_window_acquisitions"),
        "founder_yield_per_seed": {
            str(s): _path(c, "seed_ring", "aboard_window_acquisitions")
            for s, c in zip(seeds, cells)
        },
        "ignition_day_per_seed": {
            str(s): c["dp_union"]["timing"]["ignition_day"]
            for s, c in zip(seeds, cells)
        },
        "machinery_gap_seeds": [
            s for s, c in zip(seeds, cells)
            if c["dp_union"]["capture"]["infections_reachable"] > 0
            and c["dp_union"]["onboard_table"]["positives_through_day"] == 0
        ],
        "median_by_day": _median_by_day(cells),
    }


def _held_out_h5_band() -> list[int]:
    """Read covid.H5's admissible band. Does not write the targets file."""
    payload = json.loads(_FIT_TARGETS.read_text(encoding="utf-8"))
    for anchor in payload["anchors"]:
        if anchor["anchor_id"] == "covid.H5":
            return [int(edge) for edge in anchor["values"]["admissible_band"]]
    raise RuntimeError("covid.H5 admissible_band missing")


def attack_selector_h5_dependency(contract: dict[str, Any]) -> dict[str, Any]:
    """Flag the scored attack band. This is not a substitute interval."""
    band = [int(edge) for edge in contract["attack_infections_band"]]
    h5_band = _held_out_h5_band()
    return {
        "selector": "joint attack leg",
        "removal_site": _ATTACK_BAND_REMOVAL_SITE,
        "attack_infections_band": band,
        "h5_anchor_id": "covid.H5",
        "h5_admissible_band": h5_band,
        "same_band_as_h5": band == h5_band,
        "h5_remains_post_hoc": True,
        "independent_validation": False,
        "substitute_band": None,
        "historical_observation_mapping": {
            "path": "data/observation/covid_fit_targets.json",
            "status": "unchanged_pending_devin_crosswalk",
        },
    }


def _acquisition_counts(cells: list[dict[str, Any]]) -> tuple[int, int]:
    zeros = 0
    missing = 0
    for cell in cells:
        value = _path(cell, "seed_ring", "aboard_window_acquisitions")
        if value is None:
            missing += 1
        elif value == 0:
            zeros += 1
    return zeros, missing


def _p31_zero_count(cells: list[dict[str, Any]]) -> int:
    return sum(
        1 for cell in cells
        if cell["dp_union"]["t3"]["positives_through_day"] == 0
    )


def _row_dead(
    cells: list[dict[str, Any]], contract: dict[str, Any],
    profile: dict[str, Any], *, complete: bool,
) -> dict[str, Any]:
    """Dead flag. UNION-02 complete rows use acquisitions, not P31."""
    need = int(contract["dead_seeds"])
    p31_zeros = _p31_zero_count(cells)
    if profile["dead_rule"] != "no_aboard_window_acquisitions":
        return {"dead": p31_zeros >= need}
    acq_zeros, acq_missing = _acquisition_counts(cells)
    shared = {
        "dead_rule": "no_aboard_window_acquisitions",
        "p31_zero_seeds": p31_zeros,
        "zero_aboard_window_acquisition_seeds": acq_zeros,
        "missing_aboard_window_acquisition_seeds": acq_missing,
    }
    if not complete:
        return {
            "dead": None,
            "full_row_verdict": False,
            "dead_provenance": (
                "null: a pilot or incomplete row cannot receive the frozen "
                "20-of-24 aboard-window-acquisition verdict"
            ),
            **shared,
        }
    return {
        "dead": acq_zeros >= need,
        "full_row_verdict": True,
        "dead_provenance": (
            "complete row uses aboard_window_acquisitions == 0; "
            "P31 == 0 is a different state and is not the dead rule"
        ),
        **shared,
    }


def _is_saturated(
    cells: list[dict[str, Any]], secondaries: list[Any],
    contract: dict[str, Any],
) -> bool:
    threshold = (
        float(contract["saturation_fraction"]) * (cells[0]["aboard_total"] - 1)
    )
    return statistics.median(secondaries) >= threshold


def _base_consistent(
    provisional: bool, legs: dict[str, dict[str, Any]], dead: bool | None,
    saturated: bool, audit_failed: bool,
) -> bool | None:
    if provisional or dead is None:
        return None
    passed = all(legs[name]["pass"] for name in _LEGS)
    return bool(passed and not dead and not saturated and not audit_failed)


def _positive_count_proxy(
    cells: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, Any]:
    """FIT-01 report-only flag: P31 inside [0.5, 2.0] times the T3 target."""
    low, high = (
        int(contract["t3"]["cumulative_positives"]) * factor
        for factor in contract["representative_band"]
    )
    positives = [
        cell["dp_union"]["t3"]["positives_through_day"] for cell in cells
    ]
    minimum = int(contract["representative_min_seeds"])
    in_band = sum(1 for value in positives if low <= value <= high)
    return {
        "name": "positive_count_proxy",
        "status": "not_adopted",
        "statistic": "day_31_campaign_positives",
        "population": "all_seeds_in_row",
        "band": [low, high],
        "eligible_denominator": len(cells),
        "in_band_count": in_band,
        "minimum_in_band": minimum,
        "not_representative": in_band < minimum,
        "scored": False,
        "would_force_consistent_false": False,
    }


def _infection_unresolved(eligible: int, minimum: int) -> dict[str, Any]:
    return {
        "name": "infection_based_wording",
        "status": "not_adopted",
        "formula_exact": False,
        "population": "founder",
        "eligible_denominator": eligible,
        "in_band_count": 0,
        "minimum_in_band": minimum,
        "not_representative": True,
        "would_force_consistent_false": True,
        "reason": "missing_founder_attack",
        "scored": False,
    }


def _infection_based_wording(
    founders: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, Any]:
    """One unadopted reading of the frozen attack-dispersion sentence."""
    minimum = int(contract["representative_min_seeds"])
    low_factor, high_factor = (
        float(value) for value in contract["representative_band"]
    )
    attacks = [cell.get("infections_total") for cell in founders]
    if not attacks or any(attack is None for attack in attacks):
        return _infection_unresolved(len(attacks), minimum)
    mean = statistics.fmean(attacks)
    low, high = low_factor * mean, high_factor * mean
    in_band = sum(1 for attack in attacks if low <= attack <= high)
    median = statistics.median(attacks)
    median_outside = median < low or median > high
    fewer = in_band < minimum
    not_representative = median_outside or fewer
    return {
        "name": "infection_based_wording",
        "status": "not_adopted",
        "formula_exact": False,
        "candidate_reading": (
            "founder-class infections_total; not representative if the median "
            "lies outside [0.5, 2.0] times the founder-class mean or fewer "
            "than representative_min_seeds founder cells lie inside that "
            "band. Both clauses are reported because the frozen sentence is "
            "not an exact formula."
        ),
        "population": "founder",
        "per_seed_mean": mean,
        "median_attack": median,
        "band": [low, high],
        "eligible_denominator": len(attacks),
        "in_band_count": in_band,
        "minimum_in_band": minimum,
        "median_outside_mean_scaled_band": median_outside,
        "fewer_than_min_seeds_inside_band": fewer,
        "not_representative": not_representative,
        "would_force_consistent_false": not_representative,
        "scored": False,
    }


def _consistency_effects(
    base: bool | None, infection: dict[str, Any],
) -> tuple[bool | None, bool | None]:
    if base is None:
        return None, None
    if infection["would_force_consistent_false"]:
        return base, False
    return base, base


def _pending_representativeness(
    cells: list[dict[str, Any]], founders: list[dict[str, Any]],
    contract: dict[str, Any], base: bool | None,
) -> dict[str, Any]:
    proxy = _positive_count_proxy(cells, contract)
    infection = _infection_based_wording(founders, contract)
    proxy_consistent, infection_consistent = _consistency_effects(
        base, infection,
    )
    return {
        "production_choice": "pending_owner_approval",
        "adopted_interpretation": None,
        "affects_production_consistent": False,
        "positive_count_proxy": proxy,
        "infection_based_wording": infection,
        "interpretations_disagree": (
            proxy["not_representative"] != infection["not_representative"]
        ),
        "consistency_under_positive_count_proxy": proxy_consistent,
        "consistency_under_infection_wording": infection_consistent,
        "consistency_effects_disagree": (
            proxy_consistent != infection_consistent
        ),
    }


def _specimen_count_rule(
    counts: list[int | None], target: int, fraction: float,
) -> dict[str, Any]:
    """At least ``fraction`` of counts inside ±50% of ``target``."""
    low = 0.5 * target
    high = 1.5 * target
    eligible = len(counts)
    in_band = sum(
        1 for count in counts
        if count is not None and low <= count <= high
    )
    needed = math.ceil(fraction * eligible) if eligible else 0
    result = "pass" if eligible and in_band >= needed else "fail"
    return {
        "target_specimens": target,
        "band": [low, high],
        "eligible_denominator": eligible,
        "in_band_count": in_band,
        "seeds_needed": needed,
        "fraction": fraction,
        "result": result,
    }


def _specimen_through(
    cell: dict[str, Any], block_name: str,
) -> int | None:
    value = _path(cell, "dp_union", block_name, "specimens_through_day")
    if value is None:
        return None
    return int(value)


def _specimen_count_side_rules(
    founders: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, Any]:
    fraction = float(contract["side_fraction"])
    return {
        "reported_only": True,
        "enters_selection": False,
        "enters_consistent": False,
        "population": "founder",
        "day_31": _specimen_count_rule(
            [_specimen_through(cell, "t3") for cell in founders],
            int(contract["t3"]["cumulative_tests"]),
            fraction,
        ),
        "day_34": _specimen_count_rule(
            [_specimen_through(cell, "onboard_table") for cell in founders],
            int(contract["onboard_table"]["tests"]),
            fraction,
        ),
    }


def _union02_reports(
    profile: dict[str, Any], cells: list[dict[str, Any]],
    founders: list[dict[str, Any]], contract: dict[str, Any],
    base: bool | None, reported: dict[str, Any],
) -> dict[str, Any] | None:
    if profile["task_id"] != "DP-UNION-02":
        return None
    representativeness = _pending_representativeness(
        cells, founders, contract, base,
    )
    consistent = base
    if representativeness["consistency_effects_disagree"]:
        consistent = None
    if profile["report_specimen_count_side_rules"]:
        reported["specimen_count_side_rules"] = _specimen_count_side_rules(
            founders, contract,
        )
    extra = {
        "consistent": consistent,
        "representativeness": representativeness,
        "row_may_be_scored": False,
        "decisions_before_scoring": list(DECISIONS_BEFORE_ANY_ROW_IS_SCORED),
    }
    if profile["flag_h5_attack_dependency"]:
        extra["h5_attack_dependency"] = attack_selector_h5_dependency(
            contract,
        )
    return extra


def _theta_row(
    theta: float, by_seed: dict[int, dict[str, Any]],
    contract: dict[str, Any], expected_seeds: int,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Per-theta summary: the legs per class, edge flags, audits."""
    profile = profile or scoring_profile(None)
    seeds = sorted(by_seed)
    cells = [by_seed[seed] for seed in seeds]
    # ``infections_total`` already excludes the seeded index host.
    secondaries = [cell["infections_total"] for cell in cells]
    classes = _classes(cells, contract)
    scored = contract["conditioning"]["scored_class"]
    legs = _class_legs(classes[scored], contract)
    provisional = len(seeds) != expected_seeds
    dead_block = _row_dead(
        cells, contract, profile, complete=not provisional,
    )
    saturated = _is_saturated(cells, secondaries, contract)
    audits = {
        str(seed): found
        for seed, cell in zip(seeds, cells)
        if (found := _audit_cell(cell, theta, contract))
    }
    base = _base_consistent(
        provisional, legs, dead_block["dead"], saturated, bool(audits),
    )
    proxy = _positive_count_proxy(cells, contract)
    reported = {
        "legs_on_takeoff_class": _class_legs(classes["takeoff"], contract),
        "legs_on_all_seeds": _class_legs(classes["all"], contract),
        **_reported_only(seeds, cells, classes["takeoff"]),
    }
    extra = _union02_reports(
        profile, cells, classes["founder"], contract, base, reported,
    )
    consistent = base
    median_flag: bool | None = proxy["not_representative"]
    if extra is not None:
        consistent = extra.pop("consistent")
        median_flag = None
    return {
        "theta": theta,
        "n": len(seeds),
        "provisional": provisional,
        "scored_class": scored,
        "class_n": {name: len(members) for name, members in classes.items()},
        "legs": legs,
        "passing_legs": [name for name in _LEGS if legs[name]["pass"]],
        "failing_legs": [name for name in _LEGS if not legs[name]["pass"]],
        **dead_block,
        "saturated": saturated,
        "aboard_total": cells[0]["aboard_total"],
        "consistent": consistent,
        "seeds_in_band": proxy["in_band_count"],
        "median_not_representative": median_flag,
        "audit_deviations": audits,
        "audit_clean": not audits,
        "reported_only": reported,
        **(extra or {}),
    }


def _row_is_scorable(row: dict[str, Any]) -> bool:
    """DP-UNION-02 rows stay out of the joint verdict until the owner decisions."""
    return row.get("row_may_be_scored", True) is not False


def _joint(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The joint verdict over complete rows, including the split verdict."""
    rows = [row for row in rows if _row_is_scorable(row)]
    live = [
        r for r in rows
        if not r["dead"] and not r["saturated"] and not r["audit_deviations"]
    ]
    passes_at = {
        name: [r["theta"] for r in live if r["legs"][name]["pass"]]
        for name in _LEGS
    }
    consistent = [r["theta"] for r in rows if r["consistent"]]
    never = [name for name in _LEGS if live and not passes_at[name]]
    disjoint = [
        [first, second]
        for i, first in enumerate(_LEGS) for second in _LEGS[i + 1:]
        if passes_at[first] and passes_at[second]
        and not set(passes_at[first]) & set(passes_at[second])
    ]
    return {
        "consistent_thetas": consistent,
        "leg_pass_thetas": passes_at,
        "legs_failing_at_every_theta": never,
        "split_verdict": bool(not consistent and not never and live),
        "disjoint_leg_pairs": disjoint,
        "dead_thetas": [r["theta"] for r in rows if r["dead"]],
        "saturated_thetas": [r["theta"] for r in rows if r["saturated"]],
        "audit_deviation_thetas": [
            r["theta"] for r in rows if r["audit_deviations"]
        ],
        "not_representative_thetas": [
            r["theta"] for r in rows
            if r["consistent"] and r["median_not_representative"]
        ],
    }


def _pilot(
    rows: list[dict[str, Any]], grid: dict[str, Any], contract: dict[str, Any],
) -> list[dict[str, Any]]:
    """T3 side of each pilot decade: median P31 over the pilot seeds only.

    Locates the bracket for the grid's selection rule; no leg is scored.
    """
    pilot = grid.get("pilot") or {}
    seeds = [str(s) for s in pilot.get("seeds", [])]
    target = int(contract["t3"]["cumulative_positives"])
    out = []
    for row in rows:
        if not any(
            math.isclose(row["theta"], t, rel_tol=1e-12)
            for t in pilot.get("thetas", [])
        ):
            continue
        reported = row["reported_only"]
        per_seed = reported["p31_per_seed"]
        p31 = [per_seed[s] for s in seeds if s in per_seed]
        median = statistics.median(p31) if p31 else None
        secondaries_per_seed = reported["secondaries_per_seed"]
        pilot_secondaries = [
            secondaries_per_seed[s] for s in seeds if s in secondaries_per_seed
        ]
        median_secondaries = (
            statistics.median(pilot_secondaries) if pilot_secondaries else None
        )
        saturation_threshold = (
            float(contract["saturation_fraction"]) * (row["aboard_total"] - 1)
        )
        saturated = (
            None if median_secondaries is None
            else median_secondaries >= saturation_threshold
        )
        out.append({
            "theta": row["theta"],
            "n": len(p31),
            "p31": p31,
            "median_p31": median,
            "at_or_above_t3": None if median is None else median >= target,
            "dead": None,
            "dead_provenance": (
                "null: the frozen 20-of-24 dead-row rule cannot be measured "
                "on pilot cells"
            ),
            "full_row_verdict": False,
            "consistent": None,
            "saturated": saturated,
            "saturation_diagnostic": {
                "provisional": True,
                "cohort": "pilot_seeds",
                "n": len(pilot_secondaries),
                "median_secondaries": median_secondaries,
                "threshold_secondaries": saturation_threshold,
            },
            "provenance": (
                "pilot-seed slice of artifacts present in cells-dir; "
                "does not establish whether a separate pilot ran"
            ),
        })
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True,
                        help="local directory holding the synced cell artifacts")
    parser.add_argument("--design", default=str(_DESIGN),
                        help="design JSON; defaults to the DP-UNION-01 design")
    parser.add_argument("--task-id", default=None,
                        help="readout task id; defaults to the design's task_id")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    design = json.loads(design_path.read_text(encoding="utf-8"))
    contract = design["joint_contract"]
    expected = int(design["seeds"])
    profile = scoring_profile(design.get("task_id"))
    cells = _load_cells(Path(args.cells_dir), design["design_id"])
    rows = [
        _theta_row(theta, cells[theta], contract, expected, profile)
        for theta in sorted(cells)
    ]
    complete = [row for row in rows if row["n"] == expected]
    grid = design.get("theta_grid") or {}
    scored = grid.get("scored_thetas") or []
    scored_rows = [
        row for row in complete
        if any(math.isclose(row["theta"], t, rel_tol=1e-12) for t in scored)
    ]
    readout = {
        "task_id": args.task_id or design.get("task_id", "DP-UNION-01"),
        "design_id": design["design_id"],
        "joint_contract": contract,
        "declared_thetas": design["thetas"],
        "complete_thetas": [row["theta"] for row in complete],
        "incomplete_thetas": {
            str(row["theta"]): row["n"] for row in rows if row["n"] != expected
        },
        "theta_grid": grid,
        "pilot": _pilot(rows, grid, contract),
        "joint": (
            _joint(scored_rows)
            if scored and len(scored_rows) == len(scored) else None
        ),
        "rows": rows,
    }
    if profile["task_id"] == "DP-UNION-02":
        readout["h5_attack_dependency"] = attack_selector_h5_dependency(
            contract,
        )
        readout["decisions_before_any_row_is_scored"] = list(
            DECISIONS_BEFORE_ANY_ROW_IS_SCORED
        )
        readout["row_may_be_scored"] = False
    text = json.dumps(readout, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"WROTE {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
