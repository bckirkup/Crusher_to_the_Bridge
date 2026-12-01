#!/usr/bin/env python3
"""Local contact/opportunity degeneracy probe for NORO-CONTACT-OPP-01.

The probe runs the tiers declared in
``noro_contact_opportunity_probe_v1_manifest.json`` in-process and writes one
CSV per declared probe axis.  It changes no engine or epidemiological constant:
its only instrumentation is a read-only wrapper that sums the epoch-local
``agent_pathway_doses`` map after the engine call returns, plus post-run reads
of cumulative witnesses already maintained by ``TransmissionCore`` (the hand
mass partition and room-air dose witness) and the standard derived campaign
outcomes.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engines import transmission_core as tc  # noqa: E402
from picard_framework.runs.mega_cruise_campaign import campaign_runner as cr  # noqa: E402
from picard_framework.runs.mega_cruise_campaign.campaign_execution import (  # noqa: E402
    compute_derived_metrics,
    extract_timeseries,
)
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from tools.diag.instrument_common import materialized_picard_spec  # noqa: E402

DEFAULT_MANIFEST = (
    REPO_ROOT
    / "picard_framework/runs/mega_cruise_campaign/noro_contact_opportunity_probe_v1_manifest.json"
)
DEFAULT_OUT = REPO_ROOT / "docs/norovirus"
PATHOGEN_ID = "norwalk_gi"
PATHWAY_KEYS = (
    "direct_contact",
    "droplet",
    "hvac_airborne",
    "emesis_aerosol",
    "flush_aerosol",
    "fomite",
    "caregiver",
    "service_to_host",
    "food",
    "common_source_food",
    "environmental",
)


class PathwayDoseRecorder:
    """Read-only cumulative witness of the epoch-local pathway dose map."""

    def __init__(self) -> None:
        self.totals: dict[str, float] = defaultdict(float)

    def install(self) -> Any:
        original = tc.TransmissionCore._execute_pathogen_pathways
        totals = self.totals

        def wrapped(
            core: Any,
            epoch: int,
            agents: list[Any],
            zone_occupants: dict[str, list[Any]],
            zone_pathogen_mass: dict[str, float],
            hvac_downstream_zones: dict[str, list[str]] | None,
            multi_pathogen_mass: dict[str, dict[str, float]] | None,
            pathogen_id: str,
            agent_doses: dict[int, float],
            agent_pathway_doses: dict[int, dict[str, float]],
            *args: Any,
            **kwargs: Any,
        ) -> None:
            original(
                core,
                epoch,
                agents,
                zone_occupants,
                zone_pathogen_mass,
                hvac_downstream_zones,
                multi_pathogen_mass,
                pathogen_id,
                agent_doses,
                agent_pathway_doses,
                *args,
                **kwargs,
            )
            if pathogen_id != PATHOGEN_ID:
                return
            for pathway_doses in agent_pathway_doses.values():
                for pathway, dose in pathway_doses.items():
                    totals[str(pathway)] += float(dose)

        tc.TransmissionCore._execute_pathogen_pathways = wrapped
        return original

    @staticmethod
    def restore(original: Any) -> None:
        tc.TransmissionCore._execute_pathogen_pathways = original


def _spec_num_agents(spec: dict[str, Any]) -> int:
    cfg = spec.get("config_overrides") or {}
    ship = cfg.get("ship_graph") or {}
    return int(ship.get("num_agents") or 0)


def _json_value(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _git_revision() -> str:
    try:
        head = subprocess.run(  # noqa: S603, S607
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = bool(subprocess.run(  # noqa: S603, S607
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{head}{'-dirty' if dirty else ''}"


def _witness_row(sim: Any, pathway_totals: dict[str, float]) -> dict[str, Any]:
    tx = getattr(sim, "tx_core", None)
    hand = (getattr(tx, "hand_partition", {}) or {}).get(PATHOGEN_ID, {})
    room = tx.room_air_witness() if hasattr(tx, "room_air_witness") else {}
    cap = getattr(tx, "cabin_cooccupancy", None)
    row = {
        "witness.hand.internal_host_transfer": float(
            hand.get("internal_host_transfer", 0.0),
        ),
        "witness.hand.internal_host_transfer_received": float(
            hand.get("internal_host_transfer_received", 0.0),
        ),
        "witness.hand.sink_mouth_pickup": float(hand.get("sink_mouth_pickup", 0.0)),
        "witness.room_air.airborne_dose_all_zones": float(
            room.get("airborne_dose_all_zones", 0.0),
        ),
        "witness.room_air.airborne_dose_changed_zones": float(
            room.get("airborne_dose_changed_zones", 0.0),
        ),
        "realized.activity_saturation_hours": _json_value(
            getattr(tx, "activity_saturation_hours", {}),
        ),
        "realized.dining_party_contact_share": float(
            getattr(tx, "dining_party_contact_share", -1.0),
        ),
        "realized.exposure_cap_active": str(
            bool(getattr(tx, "_exposure_cap_active", False)),
        ),
        "realized.exposure_cap_include_fixed_rings": str(
            bool(getattr(tx, "_exposure_cap_include_fixed_rings", False)),
        ),
        "realized.cabin_cooccupancy": _json_value(
            {
                "mode": getattr(cap, "mode", None),
                "sleep_plume_share": getattr(cap, "sleep_plume_share", None),
                "awake_plume_share": getattr(cap, "awake_plume_share", None),
                "confined_absence_hours_per_day": getattr(
                    cap, "confined_absence_hours_per_day", None,
                ),
                "asleep_contact_share": getattr(cap, "asleep_contact_share", None),
            },
        ),
    }
    normalized: dict[str, float] = defaultdict(float)
    for pathway, dose in pathway_totals.items():
        normalized[str(pathway).split(":", 1)[0]] += float(dose)
    for pathway in PATHWAY_KEYS:
        row[f"witness.pathway.{pathway}"] = float(normalized.get(pathway, 0.0))
    return row


def _run_one(
    run_id: str,
    spec: dict[str, Any],
    *,
    axis: str,
    rung: str,
    measured_at: str,
) -> dict[str, Any]:
    recorder = PathwayDoseRecorder()
    original = recorder.install()
    try:
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            result = sim.run()
    finally:
        recorder.restore(original)
    ts = extract_timeseries(result.history)
    derived = compute_derived_metrics(ts, _spec_num_agents(spec))
    row = {
        "run_id": run_id,
        "parameters.probe_axis": axis,
        "parameters.probe_rung": rung,
        "parameters.measured_at": measured_at,
    }
    for key, value in cr.parameters_from_spec(spec).items():
        if key in {"seed", "platform_id", "surveillance", "num_epochs", "num_agents"}:
            row[f"parameters.{key}"] = value
    row.update({f"derived.{key}": value for key, value in derived.items()})
    row.update(_witness_row(sim, recorder.totals))
    return row


def _axis_tiers(manifest: dict[str, Any]) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    axes: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for tier_id, tier in (manifest.get("tiers") or {}).items():
        axis = tier.get("probe_axis")
        if axis:
            axes.setdefault(str(axis), []).append((tier_id, tier))
    return axes


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _axis_rows(
    manifest: dict[str, Any],
    axis: str,
    tiers: list[tuple[str, dict[str, Any]]],
    *,
    measured_at: str,
    limit: int | None,
    executed: int,
) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    for tier_id, tier in tiers:
        for run_id, spec in cr.generate_tier_runs(manifest, tier_id):
            if limit is not None and executed >= limit:
                break
            rows.append(_run_one(
                run_id,
                spec,
                axis=axis,
                rung=str(tier["probe_rung"]),
                measured_at=measured_at,
            ))
            executed += 1
            print(f"{axis}/{tier['probe_rung']} {run_id} complete", flush=True)
    return rows, executed


def run_probe(
    *,
    manifest_path: Path,
    out_dir: Path,
    limit: int | None = None,
    only_axis: str | None = None,
) -> dict[str, Path]:
    manifest = cr.load_manifest(manifest_path)
    measured_at = _git_revision()
    written: dict[str, Path] = {}
    executed = 0
    for axis, tiers in _axis_tiers(manifest).items():
        if only_axis is not None and axis != only_axis:
            continue
        rows, executed = _axis_rows(
            manifest,
            axis,
            tiers,
            measured_at=measured_at,
            limit=limit,
            executed=executed,
        )
        if rows:
            suffix = "_partial" if limit is not None else ""
            path = out_dir / f"noro_contact_opportunity_probe_v1_{axis}{suffix}_summary.csv"
            _write_csv(path, rows)
            written[axis] = path
    return written


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Debug only: stop after this many voyages.",
    )
    parser.add_argument("--axis", default=None, help="Run only one probe axis.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    written = run_probe(
        manifest_path=args.manifest,
        out_dir=args.out_dir,
        limit=args.limit,
        only_axis=args.axis,
    )
    for axis, path in written.items():
        print(f"written {axis}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
