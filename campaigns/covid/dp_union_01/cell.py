#!/usr/bin/env python3
"""DP-UNION-01 cell worker: run one (theta, arm_id, seed) union-arm cell.

The Suite-1 union arm of ``docs/covid/covid_theta_unification_plan.md``:
``replay_niid`` plus the quarter-exempt confinement order, symptomatic-crew
removal and the record's armed testing structure, on the scenario's full
declared voyage. The run is PLATFORM-FIDELITY-02's ``run_pf_cell`` and the
``covid.T3`` reduction is DP-THETA-FIT-01's ``t3_block``, both loaded from
their campaign directories rather than copied. This worker adds the
``dp_union`` block the joint contract of
``docs/covid/covid_dp_union_01_design.md`` is scored on, then drops the
per-host echoes so a cell artifact stays small.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_FIT_CELL = _REPO_ROOT / "campaigns/covid/dp_theta_fit_01/cell.py"
_STAGE2C_DIAGNOSTICS = (
    _REPO_ROOT / "campaigns/covid/dp_union_01/stage2c_diagnostics.py"
)
_DROPPED_ECHOES = ("campaign_specimen_log", "funnel_hosts")


def _load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_fit_cell() -> Any:
    """DP-THETA-FIT-01's worker module (``t3_block`` and the PF-02 loader)."""
    spec = importlib.util.spec_from_file_location("dp_fit_cell", _FIT_CELL)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {_FIT_CELL}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def capture_block(
    funnel_hosts: dict[str, dict[str, Any]], reachable_day_max: int,
) -> dict[str, Any]:
    """Conditioned capture (COVID-CAPTURE-01): confirmed / reachable.

    A host is reachable when its infection day is at most
    ``reachable_day_max`` (five days before the last armed campaign day).
    The unconditioned pair is reported beside it.
    """
    infected = [
        entry for entry in funnel_hosts.values()
        if entry.get("infection_day") is not None
    ]
    reachable = [
        entry for entry in infected
        if int(entry["infection_day"]) <= reachable_day_max
    ]

    def _confirmed(entries: list[dict[str, Any]]) -> int:
        return sum(1 for e in entries if e.get("confirmed_day") is not None)

    return {
        "reachable_infection_day_max": reachable_day_max,
        "infections_funnel": len(infected),
        "confirmed_funnel": _confirmed(infected),
        "infections_reachable": len(reachable),
        "confirmed_reachable": _confirmed(reachable),
        "conditioned_capture": (
            _confirmed(reachable) / len(reachable) if reachable else None
        ),
    }


def timing_block(
    total_by_day: dict[str, int], ignition_mass: int,
) -> dict[str, Any]:
    """Acquisitions by day and the ignition day (COVID-IGNITION-01).

    Reads ``acquisition_curve.total_by_day``, which excludes the seeded
    index as that readout does. Ignition day is the first day cumulative
    acquisitions reach ``ignition_mass``; ``None`` when the cell never does.
    """
    by_day = {int(day): int(count) for day, count in total_by_day.items()}
    ignition_day = None
    running = 0
    for day in sorted(by_day):
        running += by_day[day]
        if running >= ignition_mass:
            ignition_day = day
            break
    return {
        "ignition_mass": ignition_mass,
        "ignition_day": ignition_day,
        "infections_by_day": {str(day): by_day[day] for day in sorted(by_day)},
    }


def union_block(
    run: dict[str, Any], contract: dict[str, Any], t3_block: Any,
) -> dict[str, Any]:
    """The per-cell quantities the joint contract reads."""
    log = run["campaign_specimen_log"]
    hosts = run.get("funnel_hosts") or {}
    return {
        "timing": timing_block(
            run["acquisition_curve"]["total_by_day"],
            int(contract["ignition"]["mass"]),
        ),
        "t3": t3_block(log, int(contract["t3"]["through_day_index"])),
        "onboard_table": t3_block(
            log, int(contract["onboard_table"]["through_day_index"]),
        ),
        "capture": capture_block(
            hosts,
            int(contract["conditioned_capture"]["reachable_infection_day_max"]),
        ),
    }


_SEMANTIC_PREFIXES = ("type:", "function:", "role:", "tag:")


def _resolve_active_exempt_zones(
    sim: Any, whole_body: list[dict[str, Any]],
) -> frozenset[str] | None:
    """Resolve active whole-body order work-zone exemptions against the hull."""
    with_frac = [
        e for e in whole_body if (e.get("modifiers") or {}).get("exempt_fraction")
    ]
    orders = with_frac or whole_body
    raw_zones: list[str] = []
    raw_types: list[str] = []
    raw_funcs: list[str] = []
    for entry in orders:
        mods = entry.get("modifiers") or {}
        raw_zones.extend(str(z) for z in (mods.get("exempt_work_zones") or ()))
        raw_types.extend(str(t) for t in (mods.get("exempt_work_zone_types") or ()))
        raw_funcs.extend(str(f) for f in (mods.get("exempt_work_zone_functions") or ()))
    if not raw_zones and not raw_types and not raw_funcs:
        return None
    has_semantic = bool(raw_types or raw_funcs) or any(
        z.lower().startswith(_SEMANTIC_PREFIXES) for z in raw_zones
    )
    if not has_semantic:
        return frozenset(raw_zones)
    from crusher_labs.protocol_engine import resolve_exempt_work_zones

    engine_zones = getattr(getattr(sim, "engine", None), "zones", None) or ()
    matched, _ = resolve_exempt_work_zones(
        raw_zones,
        zones=engine_zones,
        extra_zone_types=raw_types,
        extra_zone_functions=raw_funcs,
    )
    return matched


def _eligible_crew_counts(
    sim: Any, whole_body: list[dict[str, Any]],
) -> dict[str, int]:
    """Count crew per ``agent_class`` eligible under active ``exempt_work_zones``."""
    resolved_zones = _resolve_active_exempt_zones(sim, whole_body)
    counts: dict[str, int] = {}
    for agent in getattr(getattr(sim, "engine", None), "agents", ()) or ():
        if str(getattr(agent, "role", "")) != "crew":
            continue
        if (
            resolved_zones is not None
            and getattr(agent, "work_zone", None) not in resolved_zones
        ):
            continue
        cls = str(getattr(agent, "agent_class", "") or "")
        if cls:
            counts[cls] = counts.get(cls, 0) + 1
    return dict(sorted(counts.items()))


class _EligibleCrewObserver:
    """Read-only observer recording essential-eligible crew counts at activation."""

    def __init__(self, inner: Any | None = None) -> None:
        self._inner = inner
        self.eligible_by_class: dict[str, int] | None = None

    def observe(self, sim: Any, work: Any) -> None:
        if self._inner is not None:
            self._inner.observe(sim, work)
        if self.eligible_by_class is not None:
            return
        whole_body = [
            e for e in (getattr(work, "active_mods", None) or ())
            if (e.get("modifiers") or {}).get("confine_all_to_quarters")
        ]
        if not whole_body:
            return
        self.eligible_by_class = _eligible_crew_counts(sim, whole_body)


def _attach_eligible_crew(
    run: dict[str, Any],
    eligible_by_class: dict[str, int] | None,
) -> None:
    """Record observed essential-eligible crew counts on ``at_activation``."""
    at_activation = (run.get("crew_window") or {}).get("at_activation")
    if eligible_by_class is None or not isinstance(at_activation, dict):
        return
    at_activation["eligible_crew_by_class"] = dict(eligible_by_class)
    if "crew_general" in eligible_by_class:
        at_activation["eligible_crew_general"] = eligible_by_class["crew_general"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", required=True,
                        help="repo-relative boarding-screen design JSON")
    parser.add_argument("--theta", required=True, type=float)
    parser.add_argument("--arm", required=True, help="design arm_id")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--out", required=True,
                        help="directory the cell artifact is written to")
    parser.add_argument("--num-epochs", type=int, default=None,
                        help="smoke cap only; declared blocks run the full voyage")
    parser.add_argument("--obs-attrib", action="store_true",
                        help="arm read-only specimen/provenance instrumentation")
    parser.add_argument("--reach-attrib", action="store_true",
                        help="arm read-only reach shadow attribution; requires --obs-attrib")
    parser.add_argument("--stage2c-diagnostics", action="store_true",
                        help="retain compact ADV-002/ADV-014 training diagnostics")
    parser.add_argument("--replica-index", type=int, default=None,
                        help="numerical robustness replica identity")
    parser.add_argument("--cpu-family", default=None,
                        help="expected AWS CPU-family stratum, when assigned")
    parser.add_argument("--artifact-name", default=None,
                        help="artifact filename inside --out")
    args = parser.parse_args(argv)
    if args.reach_attrib and not args.obs_attrib:
        parser.error("--reach-attrib requires --obs-attrib")

    fit = _load_fit_cell()
    pf02 = fit._load_pf02_cell()
    design, raw_design, design_path = pf02._load_design_with_base(args.design)
    cell = fit._match_cell(design, args.theta, args.arm, args.seed)
    diagnostics = None
    occupancy = None
    if args.stage2c_diagnostics:
        diagnostics = _load_module(_STAGE2C_DIAGNOSTICS, "dp_stage2c_diagnostics")
        occupancy = diagnostics.CabinOccupancyLedger()
    eligible_observer = _EligibleCrewObserver(inner=occupancy)
    run = pf02.run_pf_cell(
        design, cell,
        raw_design=raw_design,
        design_path=design_path,
        num_epochs=args.num_epochs,
        specimen_provenance=args.obs_attrib or args.stage2c_diagnostics,
        reach_provenance=args.reach_attrib,
        extra_epoch_observer=eligible_observer,
    )
    _attach_eligible_crew(run, eligible_observer.eligible_by_class)
    block = {
        "smoke_num_epochs": args.num_epochs,
        "theta": cell.theta,
        "arm_id": cell.arm_id,
        "seed": cell.seed,
        **union_block(run, raw_design["joint_contract"], fit.t3_block),
    }
    if diagnostics is not None:
        block["training_diagnostics"] = diagnostics.training_diagnostics(
            run, occupancy,
        )
        if not args.obs_attrib:
            run.pop("observation_provenance", None)
    for key in _DROPPED_ECHOES:
        run.pop(key, None)
    payload = {
        "design_id": design.design_id,
        "sanitary_visit_mode": design.sanitary_visit_mode,
        "cell": cell.as_dict(),
        **run,
        "dp_union": block,
    }
    if args.obs_attrib:
        from simulation_utils.execution_provenance import execution_provenance

        payload["execution_provenance"] = execution_provenance(
            args.replica_index,
            expected_cpu_family=args.cpu_family,
        )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    artifact = out_dir / (args.artifact_name or f"cell_{args.seed}.json")
    if args.reach_attrib:
        rendered = json.dumps(payload, separators=(",", ":"))
    else:
        rendered = json.dumps(payload, indent=2)
    artifact.write_text(rendered + "\n", encoding="utf-8")
    print(f"WROTE {artifact}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
