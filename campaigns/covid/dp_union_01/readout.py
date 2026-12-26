#!/usr/bin/env python3
"""DP-UNION-01 readout: the frozen joint contract over theta.

Applies the criteria frozen in ``docs/covid/covid_dp_union_01_design.md`` to
the cell artifacts of ``campaigns/covid/dp_union_01``. Every threshold is
read from the design JSON's ``joint_contract`` block; changing one after a
cell ran is a criterion change, not a readout fix.

``campaigns/covid/dp_union_02/readout.py`` is a shim onto this module. For
DP-UNION-02 and future selection profiles, this reducer applies the frozen
acquisition dead rule, removes the 712-960 H5-derived attack band without
inventing a replacement, keeps the production scoring block in place, shows
all-seed and predeclared conditional distributions side by side before any
representativeness rule is adopted, reports specimen-count side rules, and
keeps historical positive-count comparisons (634 / 691) diagnostic without
merging passive and campaign counts. Historical ``DP-UNION-01`` retains its
original scoring profile for provenance.

Usage:
    aws s3 sync s3://<bucket>/campaign/covid_dp_union_01/ out/dpunion/
    scripts/campaign readout covid/dp_union_01 -- --cells-dir out/dpunion \
        --out docs/covid/dp_union_01_readout.json
"""
from __future__ import annotations

import argparse
import functools
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_dp_union_01_design.json"
_ARM = "union_niid"
_PROTOCOLS = "data/config/protocols_covid_dp_dedicated.json"
_ORDER = "SOP-017-DEDQUARTER"
_DEDDEPT_ORDER = "SOP-017-DEDDEPT"
_PARENT_ORDER = "SOP-017-DEDICATED"
_EXEMPT = {"crew_general": 0.25}
_ESSENTIAL_DEPT_CLASSES = (
    "Hotel_Steward",
    "crew_galley",
    "crew_engineering",
    "crew_bridge",
    "crew_medical",
)
_EXEMPT_FRACTION_TOL = 0.05
_POSTABLE_CREW_ZONE_TYPES = frozenset({"Free", "Dining"})
_WAVE = "crew_wave"
_ACTIVATION_EPOCH = 391
_ONSET_DAY = 3.0
_ALPHA, _BETA = 0.18, 58.0
_LEGS = ("timing_ignition", "timing_before_share", "attack", "during",
         "capture", "t3", "onboard_table")
_FUTURE_SCORED_LEGS = (
    "timing_ignition", "timing_before_share", "during", "capture",
)
_DP_UNION03_SCORED_LEGS = (
    "timing_ignition", "timing_before_share", "during", "capture",
    "t3", "onboard_table",
)
_SIDE_BY_SIDE_METRICS = (
    "infections_total",
    "infections_during_window",
    "aboard_window_acquisitions",
    "recorded_onsets",
    "day_31_campaign_positives",
    "day_34_campaign_positives",
)
_ATTACK_BAND_REMOVAL_SITE = (
    "campaigns/covid/dp_union_01/readout.py _class_legs attack leg; "
    "stop reading joint_contract.attack_infections_band into the scored "
    "selector and leave covid.H5 in held_out_anchors"
)
DECISIONS_BEFORE_ANY_ROW_IS_SCORED = (
    "Inspect the side-by-side all-seed and predeclared conditional "
    "(founder, takeoff) distributions and approve a representativeness rule; "
    "neither the positive-count proxy nor the infection-based wording is "
    "adopted, and neither may change production scoring until the owner "
    "chooses.",
    "Keep the historical positive-count comparison (634 / 691) diagnostic "
    "until its reporting dates, population, and testing channels can be "
    "matched; do not merge passive and campaign counts to force agreement, "
    "and keep data/observation/covid_fit_targets.json unchanged.",
)


def scoring_profile(task_id: str | None) -> dict[str, Any]:
    """Which frozen text this shared reducer is allowed to apply."""
    if task_id not in (None, "DP-UNION-01"):
        contract_declared = task_id == "DP-UNION-03"
        return {
            "task_id": task_id,
            "historical_union01": False,
            "dead_rule": "no_aboard_window_acquisitions",
            "report_specimen_count_side_rules": True,
            "representativeness": (
                "contract_declared" if contract_declared
                else "pending_owner_approval"
            ),
            "representativeness_show_side_by_side": True,
            "score_attack_band": False,
            "attack_band_replacement": None,
            "score_historical_positive_counts": False,
            "merge_passive_and_campaign_counts": False,
            "scored_legs": (
                _DP_UNION03_SCORED_LEGS if task_id == "DP-UNION-03"
                else _FUTURE_SCORED_LEGS
            ),
            "flag_h5_attack_dependency": not contract_declared,
            "production_scoring_blocked": not contract_declared,
        }
    return {
        "task_id": task_id or "DP-UNION-01",
        "historical_union01": True,
        "dead_rule": "p31_equals_zero",
        "report_specimen_count_side_rules": False,
        "representativeness": "fit01_p31_report_only",
        "representativeness_show_side_by_side": False,
        "score_attack_band": True,
        "attack_band_replacement": None,
        "score_historical_positive_counts": True,
        "merge_passive_and_campaign_counts": False,
        "scored_legs": _LEGS,
        "flag_h5_attack_dependency": False,
        "production_scoring_blocked": False,
    }


def _success_cell_paths(cells_dir: Path) -> list[Path]:
    """Successful cell JSONs; attempt-specific failure evidence is not a cell."""
    return [
        path for path in sorted(cells_dir.rglob("cell_*.json"))
        if "failed" not in path.parts
    ]


def _load_cells(cells_dir: Path, design_id: str) -> dict[float, dict[int, dict[str, Any]]]:
    """Every successful ``cell_<seed>.json`` keyed theta -> seed."""
    cells: dict[float, dict[int, dict[str, Any]]] = {}
    for path in _success_cell_paths(cells_dir):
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


@functools.lru_cache(maxsize=4)
def _protocol_modifiers(
    protocols_rel: str = _PROTOCOLS,
) -> dict[str, dict[str, Any]]:
    """Load shipped protocol modifiers from a repo-confined JSON catalog."""
    path = (_REPO_ROOT / protocols_rel).resolve()
    if not path.is_relative_to(_REPO_ROOT) or not path.is_file():
        return {}
    catalog = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(proto["protocol_id"]): dict(proto.get("modifiers") or {})
        for proto in catalog.get("protocols", ())
        if proto.get("protocol_id")
    }


@functools.lru_cache(maxsize=8)
def _platform_zones(platform_id: str) -> tuple[dict[str, Any], ...]:
    """Load real hull zones from ``data/platforms/<id>/spatial_layout.json``."""
    if (
        not platform_id
        or "/" in platform_id
        or "\\" in platform_id
        or ".." in platform_id
    ):
        return ()
    path = (
        _REPO_ROOT / "data/platforms" / platform_id / "spatial_layout.json"
    ).resolve()
    if not path.is_relative_to(_REPO_ROOT) or not path.is_file():
        return ()
    layout = json.loads(path.read_text(encoding="utf-8"))
    return tuple(layout.get("zones") or ())


def _resolve_exempt_work_zones_for_hull(
    zone_specs: Any,
    platform_id: str | None,
) -> tuple[frozenset[str], frozenset[str], tuple[dict[str, Any], ...]]:
    """Resolve literal/semantic ``exempt_work_zones`` against the hull layout.

    Combines canonical ``spatial_layout.json`` resolution (preserving explicit
    ``zone_function`` tags) with the runtime ``ShipSimulation`` projection
    (where ``engine.zones`` omits ``zone_function`` and relies on
    ``resolve_exempt_work_zones`` keyword fallback) while validating that every
    declared selector matches the canonical hull layout.
    """
    if not zone_specs:
        return frozenset(), frozenset(), ()
    hull_zones = _platform_zones(str(platform_id or ""))
    if not hull_zones:
        return frozenset(), frozenset(str(z) for z in zone_specs), ()
    from crusher_labs.protocol_engine import resolve_exempt_work_zones

    matched_layout, unmatched = resolve_exempt_work_zones(zone_specs, hull_zones)
    projected_zones = tuple(
        {k: v for k, v in z.items() if k != "zone_function"}
        for z in hull_zones
    )
    matched_runtime, _ = resolve_exempt_work_zones(zone_specs, projected_zones)
    return matched_layout | matched_runtime, unmatched, hull_zones


def _explicit_eligible_crew_general(
    crew: dict[str, Any],
    at_activation: dict[str, Any],
) -> int | None:
    """Extract observed per-cell essential-eligible ``crew_general`` count."""
    by_class = at_activation.get("eligible_crew_by_class")
    if isinstance(by_class, dict) and "crew_general" in by_class:
        val = by_class["crew_general"]
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            return val
    for mapping, key in (
        (at_activation, "eligible_crew_general"),
        (at_activation, "exempt_work_zones_eligible_crew"),
        (crew, "exempt_work_zones_eligible_crew"),
    ):
        val = mapping.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            return val
    return None


def _eligible_crew_general_denominator(
    crew: dict[str, Any],
    resolved_zones: frozenset[str],
    hull_zones: tuple[dict[str, Any], ...],
) -> float | None:
    """Essential-eligible ``crew_general`` denominator matching runtime gating."""
    at_activation = crew.get("at_activation") or {}
    explicit = _explicit_eligible_crew_general(crew, at_activation)
    if explicit is not None:
        return float(explicit)
    total = at_activation.get("total_crew")
    if total is None or isinstance(total, bool) or total < 0:
        return None
    if not crew.get("exempt_work_zones"):
        return float(total)
    postable = [
        str(z.get("name") or z.get("id"))
        for z in hull_zones
        if z.get("type") in _POSTABLE_CREW_ZONE_TYPES
        and (z.get("name") or z.get("id"))
    ]
    if not postable:
        return None
    matched_postable = sum(1 for name in postable if name in resolved_zones)
    return float(total) * (matched_postable / len(postable))


def _expected_exempt_crew(
    crew: dict[str, Any],
    *,
    platform_id: str | None = None,
    target_fraction: float | None = None,
) -> tuple[int | None, float | None]:
    """Expected exempt ``crew_general`` count and its eligible denominator.

    Matches ``orchestrator_epoch._order_exempt_ids`` intersection semantics:
    - fraction-only: ``int(f * total_crew + 0.5)`` over all ``crew_general``;
    - zones-only: ``int(eligible + 0.5)`` over essential-eligible crew;
    - intersected: ``int(f * eligible + 0.5)`` over essential-eligible
      ``crew_general``.
    """
    zone_specs = crew.get("exempt_work_zones") or ()
    resolved_zones, unmatched, hull_zones = _resolve_exempt_work_zones_for_hull(
        zone_specs, platform_id,
    )
    if zone_specs and (unmatched or not resolved_zones):
        return None, None
    eligible = _eligible_crew_general_denominator(
        crew, resolved_zones, hull_zones,
    )
    if eligible is None:
        return None, None
    frac = target_fraction
    if frac is None:
        frac_map = crew.get("exempt_fraction") or {}
        if "crew_general" in frac_map:
            frac = float(frac_map["crew_general"])
    if frac is not None:
        return int(frac * eligible + 0.5), eligible
    return int(eligible + 0.5), eligible


def _declared_deddept_exempt() -> dict[str, float] | None:
    """Return the declared SOP-017-DEDDEPT per-department exempt_fraction map."""
    mods = _protocol_modifiers().get(_DEDDEPT_ORDER) or _protocol_modifiers().get(_ORDER) or {}
    raw = mods.get("exempt_fraction")
    if isinstance(raw, dict) and raw and set(raw) != set(_EXEMPT):
        return {str(k): float(v) for k, v in raw.items()}
    return None


def _is_deddept_echo(exempt_fraction: Any) -> bool:
    """True when ``exempt_fraction`` matches the retired/aliased DEDDEPT schedule."""
    declared = _declared_deddept_exempt()
    if declared is None or not isinstance(exempt_fraction, dict):
        return False
    if set(exempt_fraction) != set(declared):
        return False
    return all(
        not isinstance(exempt_fraction[k], bool)
        and isinstance(exempt_fraction[k], (int, float))
        and math.isclose(float(exempt_fraction[k]), v, rel_tol=0.0, abs_tol=1e-9)
        for k, v in declared.items()
    )


def _audit_exempt_echo(
    crew: dict[str, Any],
    platform_id: str | None,
) -> bool:
    """Validate declared ``exempt_fraction`` and (when active) ``exempt_work_zones``.

    Accepts both archived single-class ``{"crew_general": 0.25}`` cells and
    fresh replays using the retired/aliased ``SOP-017-DEDDEPT`` departmental
    ``class_roster`` contract.
    """
    frac = crew.get("exempt_fraction")
    if frac != _EXEMPT and not _is_deddept_echo(frac):
        return False
    zone_specs = crew.get("exempt_work_zones")
    if not zone_specs:
        return True
    if not isinstance(zone_specs, list):
        return False
    mods = _protocol_modifiers()
    declared = (
        (mods.get(_ORDER) or {}).get("exempt_work_zones")
        or (mods.get(_DEDDEPT_ORDER) or {}).get("exempt_work_zones")
        or ()
    )
    if not declared or set(zone_specs) != set(declared):
        return False
    resolved, unmatched, _ = _resolve_exempt_work_zones_for_hull(
        zone_specs, platform_id,
    )
    return bool(resolved) and not unmatched


def _working_zones_within_exempt(
    crew: dict[str, Any],
    resolved_zones: frozenset[str],
) -> bool:
    """Verify zero working crew are posted outside resolved essential zones."""
    working_by_zone = (crew.get("at_activation") or {}).get(
        "working_crew_by_posted_zone",
    )
    if not working_by_zone:
        return True
    if not isinstance(working_by_zone, dict):
        return False
    for zone, count in working_by_zone.items():
        if isinstance(count, bool) or not isinstance(count, (int, float)) or count < 0:
            return False
        if count > 0 and zone not in resolved_zones:
            return False
    return True


def _audit_deddept_drawn(
    crew: dict[str, Any],
    drawn: dict[str, Any],
    platform_id: str | None,
) -> bool:
    """Validate departmental ``SOP-017-DEDDEPT`` draws against total crew & zones."""
    declared = _declared_deddept_exempt()
    if declared is None or set(drawn) != set(declared):
        return False
    for count in drawn.values():
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            return False
    zone_specs = crew.get("exempt_work_zones") or ()
    if zone_specs:
        resolved_zones, unmatched, _ = _resolve_exempt_work_zones_for_hull(
            zone_specs, platform_id,
        )
        if unmatched or not resolved_zones or not _working_zones_within_exempt(crew, resolved_zones):
            return False
    total_crew = (crew.get("at_activation") or {}).get("total_crew")
    if not isinstance(total_crew, int) or isinstance(total_crew, bool) or total_crew < 0:
        return False
    total_drawn = sum(drawn.values())
    if total_crew == 0:
        return total_drawn == 0
    if any(drawn.get(cls, 0) <= 0 for cls in _ESSENTIAL_DEPT_CLASSES):
        return False
    target_share = float(_EXEMPT["crew_general"])
    return abs((total_drawn / total_crew) - target_share) <= _EXEMPT_FRACTION_TOL + 1e-12


def _audit_exempt_drawn(
    crew: dict[str, Any],
    platform_id: str | None,
) -> bool:
    """Validate realized ``exempt_fraction_drawn`` against the eligible denominator."""
    drawn_map = crew.get("exempt_fraction_drawn") or {}
    drawn = drawn_map.get(_ORDER) or drawn_map.get(_DEDDEPT_ORDER) or {}
    if _is_deddept_echo(crew.get("exempt_fraction")):
        return _audit_deddept_drawn(crew, drawn, platform_id)
    if set(drawn) != set(_EXEMPT):
        return False
    drawn_count = drawn.get("crew_general")
    if (
        not isinstance(drawn_count, int)
        or isinstance(drawn_count, bool)
        or drawn_count < 0
    ):
        return False
    zone_specs = crew.get("exempt_work_zones") or ()
    target_frac = float(_EXEMPT["crew_general"])
    expected, eligible = _expected_exempt_crew(
        crew, platform_id=platform_id, target_fraction=target_frac,
    )
    if expected is None or eligible is None:
        return False
    if not zone_specs:
        return drawn_count == expected
    resolved_zones, unmatched, _ = _resolve_exempt_work_zones_for_hull(
        zone_specs, platform_id,
    )
    if unmatched or not _working_zones_within_exempt(crew, resolved_zones):
        return False
    if eligible <= 0:
        return drawn_count == 0
    return (
        drawn_count == expected
        or abs((drawn_count / eligible) - target_frac)
        <= _EXEMPT_FRACTION_TOL + 1e-12
    )


def _audit_arming(cell: dict[str, Any]) -> dict[str, bool]:
    """The union's three arming keys, echoed as resolved by the engine."""
    fidelity = cell.get("platform_fidelity") or {}
    fired = set(fidelity.get("fired_protocol_ids") or ())
    platform_id = fidelity.get("resolved_platform_id")
    crew = cell.get("crew_window") or {}
    duty = (cell.get("crew_duty_exclusion") or {}).get("resolved") or {}
    channel = cell.get("specimen_channel") or {}
    capture = cell["dp_union"]["capture"]
    return {
        "protocols_path": fidelity.get("protocols_path") == _PROTOCOLS,
        "quarter_order_fired": (
            (_ORDER in fired or _DEDDEPT_ORDER in fired)
            and _PARENT_ORDER not in fired
        ),
        "exempt_fraction_echo": _audit_exempt_echo(crew, platform_id),
        "exempt_fraction_drawn": _audit_exempt_drawn(crew, platform_id),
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


def _build_leg(
    name: str, cells: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, Any]:
    """Build one leg summary before class-mass gating."""
    share = contract["before_share"]
    fraction = float(contract["side_fraction"])
    builders = {
        "timing_ignition": lambda: _ignition(
            cells, int(contract["ignition"]["day_max"]),
        ),
        "timing_before_share": lambda: _banded(
            [_before_share(c) for c in cells],
            share["record"] - share["tolerance"],
            share["record"] + share["tolerance"],
        ),
        # Historical DP-UNION-01 only. Future selection profiles omit
        # "attack" from scored_legs so joint_contract.attack_infections_band
        # ([712, 960], shared with held-out covid.H5) is never read into
        # selection and no replacement band is invented.
        "attack": lambda: _banded(
            [c["infections_total"] for c in cells],
            *contract["attack_infections_band"],
        ),
        "during": lambda: _banded(
            [c.get("infections_during_window") for c in cells],
            *contract["during_quarantine_band"],
        ),
        "capture": lambda: _banded(
            [c["dp_union"]["capture"]["conditioned_capture"] for c in cells],
            float(contract["conditioned_capture"]["floor"]), 1.0,
        ),
        "t3": lambda: _side(
            [c["dp_union"]["t3"]["positives_through_day"] for c in cells],
            int(contract["t3"]["cumulative_positives"]), fraction,
        ),
        "onboard_table": lambda: _side(
            [c["dp_union"]["onboard_table"]["positives_through_day"]
             for c in cells],
            int(contract["onboard_table"]["positives"]), fraction,
        ),
    }
    return builders[name]()


def _class_legs(
    cells: list[dict[str, Any]], contract: dict[str, Any],
    scored_legs: tuple[str, ...] = _LEGS,
) -> dict[str, dict[str, Any]]:
    """Every active scored leg of the joint contract on one conditioning class."""
    enough = len(cells) >= int(contract["conditioning"]["min_class_cells"])
    if not cells:
        return {
            name: {"median": None, "pass": False,
                   "verdict": "insufficient class mass"}
            for name in scored_legs
        }
    legs = {name: _build_leg(name, cells, contract) for name in scored_legs}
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


def attack_selector_h5_dependency(contract: dict[str, Any]) -> dict[str, Any]:
    """Record removal of the H5-derived band without reading held-out targets.

    ADV-033 / holdout firewall: training readouts must never open
    ``data/observation/covid_fit_targets.json`` or read ``covid.H5``.
    """
    raw_band = contract.get("attack_infections_band")
    frozen_band = (
        [int(edge) for edge in raw_band] if raw_band is not None else None
    )
    return {
        "selector": "joint attack leg",
        "status": "removed_from_selection",
        "removed_from_selection": True,
        "removal_site": _ATTACK_BAND_REMOVAL_SITE,
        "band_used_in_selection": None,
        "substitute_band": None,
        "frozen_design_attack_infections_band": frozen_band,
        "h5_anchor_id": "covid.H5",
        "h5_admissible_band": None,
        "held_out_targets_read": False,
        "same_band_as_h5": False if frozen_band is None else None,
        "h5_remains_held_out": True,
        "h5_remains_post_hoc": True,
        "independent_validation": False,
        "historical_observation_mapping": {
            "path": "data/observation/covid_fit_targets.json",
            "status": "unchanged_diagnostic_until_matched",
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
    scored_legs: tuple[str, ...] = _LEGS,
) -> bool | None:
    if provisional or dead is None:
        return None
    passed = all(legs[name]["pass"] for name in scored_legs)
    return bool(passed and not dead and not saturated and not audit_failed)


def _quantile(sorted_values: list[float], prob: float) -> float:
    """Linear-interpolated quantile (type 7) on a non-empty sorted list."""
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = prob * (len(sorted_values) - 1)
    lower = math.floor(pos)
    upper = math.ceil(pos)
    weight = pos - lower
    return float(
        sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight
    )


def _distribution_summary(values: list[Any]) -> dict[str, Any]:
    """Empirical distribution summary without applying any scoring band."""
    kept = sorted(float(v) for v in values if v is not None)
    if not kept:
        return {
            "n": 0,
            "missing": len(values),
            "zero_count": 0,
            "min": None,
            "q05": None,
            "q25": None,
            "median": None,
            "q75": None,
            "q95": None,
            "max": None,
            "mean": None,
            "median_to_mean_ratio": None,
            "values": [],
        }
    mean = statistics.fmean(kept)
    median = statistics.median(kept)
    return {
        "n": len(kept),
        "missing": len(values) - len(kept),
        "zero_count": sum(1 for v in values if v == 0),
        "min": kept[0],
        "q05": _quantile(kept, 0.05),
        "q25": _quantile(kept, 0.25),
        "median": median,
        "q75": _quantile(kept, 0.75),
        "q95": _quantile(kept, 0.95),
        "max": kept[-1],
        "mean": mean,
        "median_to_mean_ratio": median / mean if mean > 0 else None,
        "values": kept,
    }


def _metric_values(cells: list[dict[str, Any]], metric: str) -> list[Any]:
    """Extract one metric series across cells without merging channels."""
    extractors = {
        "infections_total": lambda c: c.get("infections_total"),
        "infections_during_window": lambda c: c.get(
            "infections_during_window",
        ),
        "aboard_window_acquisitions": lambda c: _path(
            c, "seed_ring", "aboard_window_acquisitions",
        ),
        "recorded_onsets": lambda c: _path(
            c, "observables", "recorded_onsets",
        ),
        "day_31_campaign_positives": lambda c: _path(
            c, "dp_union", "t3", "positives_through_day",
        ),
        "day_34_campaign_positives": lambda c: _path(
            c, "dp_union", "onboard_table", "positives_through_day",
        ),
    }
    getter = extractors[metric]
    return [getter(cell) for cell in cells]


def _side_by_side_representativeness_distributions(
    classes: dict[str, list[dict[str, Any]]], contract: dict[str, Any],
    *, rule_adopted: bool = False,
) -> dict[str, Any]:
    """All-seed and predeclared conditional distributions side by side."""
    cond = contract["conditioning"]
    total = len(classes["all"])
    population_specs = (
        ("all", "all_seeds", "all seeds present in the theta row"),
        (
            "founder",
            "predeclared_conditional",
            "seed_ring.aboard_window_acquisitions >= "
            f"{int(cond['founder_min_aboard_window_acquisitions'])}",
        ),
        (
            "takeoff",
            "predeclared_conditional",
            "observables.recorded_onsets >= "
            f"{int(cond['takeoff_min_recorded_onsets'])}",
        ),
    )
    populations: dict[str, dict[str, Any]] = {}
    for name, kind, definition in population_specs:
        members = classes[name]
        metrics = {
            metric: _distribution_summary(_metric_values(members, metric))
            for metric in _SIDE_BY_SIDE_METRICS
        }
        populations[name] = {
            "kind": kind,
            "definition": definition,
            "n": len(members),
            "share_of_row": len(members) / total if total else None,
            "seeds": [int(c["dp_union"]["seed"]) for c in members],
            "metrics": metrics,
        }
    side_by_side = {
        metric: {
            name: populations[name]["metrics"][metric]
            for name, _, _ in population_specs
        }
        for metric in _SIDE_BY_SIDE_METRICS
    }
    return {
        "status": (
            "diagnostic_with_rule_adopted" if rule_adopted
            else "diagnostic_before_rule_adoption"
        ),
        "rule_adopted": rule_adopted,
        "populations": populations,
        "metrics_side_by_side": side_by_side,
    }


def _positive_count_proxy(
    cells: list[dict[str, Any]], contract: dict[str, Any],
) -> dict[str, Any]:
    """FIT-01 report-only flag: campaign P31 inside [0.5, 2.0] times T3 target."""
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
        "diagnostic_only": True,
        "channel": "campaign_only",
        "passive_merged": False,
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
    classes: dict[str, list[dict[str, Any]]],
    contract: dict[str, Any], base: bool | None,
) -> dict[str, Any]:
    proxy = _positive_count_proxy(classes["all"], contract)
    infection = _infection_based_wording(classes["founder"], contract)
    proxy_consistent, infection_consistent = _consistency_effects(
        base, infection,
    )
    return {
        "production_choice": "pending_owner_approval",
        "adopted_interpretation": None,
        "affects_production_consistent": False,
        "side_by_side_distributions": (
            _side_by_side_representativeness_distributions(classes, contract)
        ),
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


_ADOPTED_REPRESENTATIVENESS_CHOICES = frozenset({
    "positive_count_proxy_report_only",
    "scored_attack_dispersion",
})


def _representativeness_choice(contract: dict[str, Any]) -> str:
    """The production rule the frozen design contract itself declares."""
    rule = contract.get("representativeness_rule") or {}
    return str(rule.get("production_choice") or "pending_owner_approval")


def _production_scoring_allowed(
    profile: dict[str, Any], contract: dict[str, Any],
) -> bool:
    """A frozen design may score only after it exactifies this decision."""
    if profile["production_scoring_blocked"]:
        return False
    return _representativeness_choice(contract) in (
        _ADOPTED_REPRESENTATIVENESS_CHOICES
    )


def _shared_representativeness_fields(
    classes: dict[str, list[dict[str, Any]]], contract: dict[str, Any],
    base: bool | None, *, rule_adopted: bool,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    proxy = _positive_count_proxy(classes["all"], contract)
    infection = _infection_based_wording(classes["founder"], contract)
    side_by_side = _side_by_side_representativeness_distributions(
        classes, contract, rule_adopted=rule_adopted,
    )
    return proxy, infection, side_by_side


def _adopted_positive_count_proxy(
    classes: dict[str, list[dict[str, Any]]],
    contract: dict[str, Any], base: bool | None,
) -> dict[str, Any]:
    """Adopt the P31 representativeness proxy as report-only, never scored."""
    proxy, infection, side_by_side = _shared_representativeness_fields(
        classes, contract, base, rule_adopted=True,
    )
    proxy["status"] = "adopted_report_only"
    infection["status"] = "not_adopted"
    proxy_consistent, infection_consistent = _consistency_effects(
        base, infection,
    )
    return {
        "production_choice": "positive_count_proxy_report_only",
        "adopted_interpretation": "positive_count_proxy",
        "affects_production_consistent": False,
        "production_consistent": base,
        "side_by_side_distributions": side_by_side,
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


def _adopted_attack_dispersion(
    classes: dict[str, list[dict[str, Any]]],
    contract: dict[str, Any], base: bool | None,
) -> dict[str, Any]:
    """Adopt the exact two-clause infection-dispersion reading as scored."""
    proxy, infection, side_by_side = _shared_representativeness_fields(
        classes, contract, base, rule_adopted=True,
    )
    infection["status"] = "adopted_scored"
    infection["formula_exact"] = True
    infection["scored"] = True
    proxy["status"] = "not_adopted"
    production_consistent = (
        None if base is None
        else bool(base and not infection["not_representative"])
    )
    proxy_consistent, infection_consistent = _consistency_effects(
        base, infection,
    )
    return {
        "production_choice": "scored_attack_dispersion",
        "adopted_interpretation": "infection_based_wording",
        "affects_production_consistent": True,
        "production_consistent": production_consistent,
        "side_by_side_distributions": side_by_side,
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


def _contract_representativeness(
    classes: dict[str, list[dict[str, Any]]],
    contract: dict[str, Any], base: bool | None,
) -> dict[str, Any]:
    choice = _representativeness_choice(contract)
    if choice == "positive_count_proxy_report_only":
        return _adopted_positive_count_proxy(classes, contract, base)
    if choice == "scored_attack_dispersion":
        return _adopted_attack_dispersion(classes, contract, base)
    if choice != "pending_owner_approval":
        raise SystemExit(f"unknown representativeness production choice: {choice}")
    return _pending_representativeness(classes, contract, base)


def _historical_positive_count_diagnostics(
    classes: dict[str, list[dict[str, Any]]], contract: dict[str, Any],
) -> dict[str, Any]:
    """Campaign-only comparison against historical 634/691, diagnostic only.

    Passive / total lab confirmations are reported separately and are never
    merged into campaign counts to force agreement with 634 or 691.
    """
    fraction = float(contract["side_fraction"])
    t3_target = int(contract["t3"]["cumulative_positives"])
    onboard_target = int(contract["onboard_table"]["positives"])
    by_population: dict[str, dict[str, Any]] = {}
    for name in ("all", "founder", "takeoff"):
        members = classes[name]
        p31 = [c["dp_union"]["t3"]["positives_through_day"] for c in members]
        p34 = [
            c["dp_union"]["onboard_table"]["positives_through_day"]
            for c in members
        ]
        lab_total = [c.get("lab_confirmed_total") for c in members]
        by_population[name] = {
            "n": len(members),
            "t3_campaign_only": (
                _side(p31, t3_target, fraction) if p31 else None
            ),
            "onboard_table_campaign_only": (
                _side(p34, onboard_target, fraction) if p34 else None
            ),
            "lab_confirmed_total_separate": _distribution_summary(lab_total),
        }
    positive_side_rules_scored = {"t3", "onboard_table"} <= set(
        contract.get("scored_legs") or ()
    )
    selection_note = (
        "t3/onboard_table positive-count side rules are scored as joint "
        "legs; this block's median also supplies the frozen T3 tie-breaker "
        "input, while passive/lab-confirmed diagnostics never enter selection"
        if positive_side_rules_scored else
        "every comparison in this block is diagnostic only and never enters selection"
    )
    return {
        "status": (
            "positive_side_rules_scored_as_joint_legs"
            if positive_side_rules_scored else "diagnostic_only"
        ),
        "diagnostic_only": not positive_side_rules_scored,
        "enters_selection": positive_side_rules_scored,
        "selection_entry": selection_note,
        "enters_consistent": positive_side_rules_scored,
        "channel": "campaign_only",
        "passive_merged": False,
        "blocked_until_matched": [
            "reporting_dates",
            "population",
            "testing_channels",
        ],
        "targets": {
            "t3_day_31_positives": t3_target,
            "t3_day_31_tests": int(contract["t3"]["cumulative_tests"]),
            "onboard_table_day_34_positives": onboard_target,
            "onboard_table_day_34_tests": int(
                contract["onboard_table"]["tests"],
            ),
        },
        "historical_observation_mapping": {
            "path": "data/observation/covid_fit_targets.json",
            "status": "unchanged",
        },
        "channel_separation_note": (
            "Campaign positives (t3 and onboard_table) read the campaign "
            "specimen log only. Passive / total lab_confirmed_total counts "
            "are reported separately and are never merged into campaign "
            "counts to force agreement with 634 or 691."
        ),
        "by_population": by_population,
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
    profile: dict[str, Any], classes: dict[str, list[dict[str, Any]]],
    contract: dict[str, Any], base: bool | None, reported: dict[str, Any],
) -> dict[str, Any] | None:
    if profile["historical_union01"]:
        return None
    representativeness = _contract_representativeness(
        classes, contract, base,
    )
    if "production_consistent" in representativeness:
        consistent = representativeness["production_consistent"]
    else:
        consistent = base
        if representativeness["consistency_effects_disagree"]:
            consistent = None
    if profile["report_specimen_count_side_rules"]:
        reported["specimen_count_side_rules"] = _specimen_count_side_rules(
            classes["founder"], contract,
        )
    if not profile["score_historical_positive_counts"]:
        reported["historical_positive_count_diagnostics"] = (
            _historical_positive_count_diagnostics(classes, contract)
        )
    scoring_allowed = _production_scoring_allowed(profile, contract)
    extra: dict[str, Any] = {
        "consistent": consistent,
        "scored_legs": list(profile["scored_legs"]),
        "representativeness": representativeness,
        "row_may_be_scored": scoring_allowed,
        "decisions_before_scoring": (
            [] if scoring_allowed else list(DECISIONS_BEFORE_ANY_ROW_IS_SCORED)
        ),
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
    if profile["task_id"] == "DP-UNION-03" and contract.get("scored_legs"):
        profile = {
            **profile,
            "scored_legs": tuple(contract["scored_legs"]),
        }
    scored_legs = tuple(
        name for name in profile["scored_legs"]
        if name != "attack" or "attack_infections_band" in contract
    )
    seeds = sorted(by_seed)
    cells = [by_seed[seed] for seed in seeds]
    # ``infections_total`` already excludes the seeded index host.
    secondaries = [cell["infections_total"] for cell in cells]
    classes = _classes(cells, contract)
    scored = contract["conditioning"]["scored_class"]
    legs = _class_legs(classes[scored], contract, scored_legs=scored_legs)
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
        scored_legs=scored_legs,
    )
    proxy = _positive_count_proxy(cells, contract)
    reported = {
        "legs_on_takeoff_class": _class_legs(
            classes["takeoff"], contract, scored_legs=scored_legs,
        ),
        "legs_on_all_seeds": _class_legs(
            classes["all"], contract, scored_legs=scored_legs,
        ),
        **_reported_only(seeds, cells, classes["takeoff"]),
    }
    extra = _union02_reports(
        profile, classes, contract, base, reported,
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
        "passing_legs": [name for name in scored_legs if legs[name]["pass"]],
        "failing_legs": [
            name for name in scored_legs if not legs[name]["pass"]
        ],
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
    """Future rows stay out of the joint verdict until the owner decisions."""
    return row.get("row_may_be_scored", True) is not False


def _joint_leg_names(rows: list[dict[str, Any]]) -> tuple[str, ...]:
    for row in rows:
        if row.get("scored_legs"):
            return tuple(row["scored_legs"])
    return _LEGS


def _joint(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The joint verdict over complete rows, including the split verdict."""
    leg_names = _joint_leg_names(rows)
    rows = [row for row in rows if _row_is_scorable(row)]
    live = [
        r for r in rows
        if not r["dead"] and not r["saturated"] and not r["audit_deviations"]
    ]
    passes_at = {
        name: [r["theta"] for r in live if r["legs"][name]["pass"]]
        for name in leg_names
    }
    consistent = [r["theta"] for r in rows if r["consistent"]]
    never = [name for name in leg_names if live and not passes_at[name]]
    disjoint = [
        [first, second]
        for i, first in enumerate(leg_names)
        for second in leg_names[i + 1:]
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
    task_id = args.task_id or design.get("task_id")
    profile = scoring_profile(task_id)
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
        "task_id": task_id or "DP-UNION-01",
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
    if not profile["historical_union01"]:
        readout["scored_legs"] = list(profile["scored_legs"])
        readout["h5_attack_dependency"] = attack_selector_h5_dependency(
            contract,
        )
        readout["historical_positive_count_status"] = (
            "diagnostic_only_campaign_channel_separate"
        )
        readout["decisions_before_any_row_is_scored"] = list(
            DECISIONS_BEFORE_ANY_ROW_IS_SCORED
        )
        readout["row_may_be_scored"] = _production_scoring_allowed(
            profile, contract,
        )
    text = json.dumps(readout, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"WROTE {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
