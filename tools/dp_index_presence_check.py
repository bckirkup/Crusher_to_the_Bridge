#!/usr/bin/env python3
"""Diamond Princess index presence trace without disease dynamics.

Runs a resolved Diamond Princess configuration long enough to cover the
quarantine activation boundary, retains the explicit-seed host identity and
permanent-departure coordinate, then clears initialization-time infection
state before the first step. No infection transmission, progression, or
symptom-driven isolation can run; the trace isolates the voyage/rhythm
placement state.

The CSV is one row per elapsed-hour epoch. Dates are naive ship-calendar
coordinates derived from scenario ``day_zero``; the configuration carries no
timezone or ship-clock adjustment layer.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from engines.infection_dynamics_bridge import (  # noqa: E402
    IllnessStatus,
    InfectionStatus,
)
from engines.sim_clock import HOURS_PER_DAY  # noqa: E402
from engines.voyage_itinerary import LOCATION_ASHORE, LOCATION_DEPARTED  # noqa: E402
from picard_framework.covid_boarding_screen import (  # noqa: E402
    enumerate_cells,
    load_design,
    prepare_cell_run_spec,
)
from tools.dp_replay_acceptance import (  # noqa: E402
    build_sim,
    resolve_arg_paths,
    write_json,
)

_PRESENCE_STATES = (
    "not_yet_boarded",
    "aboard",
    "temporarily_ashore",
    "permanently_departed",
)


def _scenario_day_zero(scenario_id: str) -> datetime:
    path = _REPO_ROOT / "data/scenarios/covid_hull_scenarios.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for scenario in data.get("scenarios", ()):
        if scenario.get("scenario_id") == scenario_id:
            return datetime.fromisoformat(str(scenario["day_zero"]))
    raise ValueError(f"scenario not found: {scenario_id}")


def _presence_state(agent: Any, epoch: int, seed_epoch: int) -> str:
    if epoch < seed_epoch:
        return "not_yet_boarded"
    if agent.has_departed(epoch) or agent.current_location == LOCATION_DEPARTED:
        return "permanently_departed"
    if agent.current_location == LOCATION_ASHORE:
        return "temporarily_ashore"
    return "aboard"


_TRANSIENT_HOST_PATHOGEN_MAPS = (
    "cumulative_exposure",
    "cumulative_exposure_by_route",
    "cumulative_supply_exposure",
    "hand_load_by_pathogen",
    "hand_strain_by_pathogen",
    "hand_protected_load_by_pathogen",
    "hand_protected_pending_by_pathogen",
    "hand_self_pool_by_pathogen",
    "emesis_episode_schedule_by_pathogen",
    "emesis_titre_gec_per_ml_by_pathogen",
    "emesis_censored_below_lod_by_pathogen",
    "emesis_deposition_records_by_pathogen",
)


def _clear_initial_infection_state(engine: Any, seed_agent_id: int) -> None:
    """Remove initialization-time infection while preserving host identity.

    ``infections`` is only the per-pathogen record. The legacy agent-level
    status, illness clock, dose, and shedding multiplier are separate fields;
    leaving them in place would let fallback natural history continue despite
    an empty infection map.
    """
    carriers = [
        host for host in engine.agents
        if host.infections
        or host.infection_status not in (
            InfectionStatus.SUSCEPTIBLE, InfectionStatus.IMMUNE,
        )
        or host.illness_status != IllnessStatus.NOT_ILL
    ]
    carrier_ids = sorted(int(host.agent_id) for host in carriers)
    if carrier_ids != [int(seed_agent_id)]:
        raise SystemExit(
            "presence check expects the explicit seed to be the only initial "
            f"infection carrier, got {carrier_ids}",
        )
    for host in carriers:
        host.infections.clear()
        host.infection_status = (
            InfectionStatus.IMMUNE if host.immune else InfectionStatus.SUSCEPTIBLE
        )
        host.illness_status = IllnessStatus.NOT_ILL
        host.time_infected = None
        host.acquired_particles = 0.0
        host.shedding_multiplier = 1.0
        for name in _TRANSIENT_HOST_PATHOGEN_MAPS:
            value = getattr(host, name, None)
            if hasattr(value, "clear"):
                value.clear()


def _active_rows(active_mods: Any) -> tuple[list[str], list[str]]:
    mods = active_mods or []
    active = sorted(str(m.get("protocol_id", "")) for m in mods)
    newly = sorted(
        str(m.get("protocol_id", ""))
        for m in mods
        if m.get("newly_activated")
    )
    return active, newly


class PresenceLedger:
    """Epoch observer writing one categorical presence row per epoch."""

    def __init__(
        self,
        agent: Any,
        seed_epoch: int,
        day_zero: datetime,
        quarantine_protocol_id: str,
    ):
        self.agent = agent
        self.seed_epoch = seed_epoch
        self.day_zero = day_zero
        self.quarantine_protocol_id = quarantine_protocol_id
        self.rows: list[dict[str, Any]] = []

    def observe(self, sim: Any, work: Any) -> None:
        epoch = int(work.epoch)
        state = work.epoch_voyage
        active, newly = _active_rows(work.active_mods)
        start = self.day_zero + timedelta(hours=epoch)
        self.rows.append({
            "epoch": epoch,
            "interval_start": start.strftime("%Y-%m-%d %H:%M"),
            "zero_based_elapsed_day": int(sim.clock.day_index(epoch)),
            "hour_of_day": int(sim.clock.hour_of_day(epoch)),
            "itinerary_voyage_day": int(state.voyage_day),
            "itinerary_day_type": str(state.day_type),
            "itinerary_port": str(state.port),
            "in_embarkation_window": bool(state.in_embarkation_window),
            "in_disembark_window": bool(state.in_disembark_window),
            "between_ashore_windows": bool(state.between_ashore_windows),
            "in_reembark_window": bool(state.in_reembark_window),
            "index_location": str(self.agent.current_location),
            "index_presence": _presence_state(self.agent, epoch, self.seed_epoch),
            "quarantine_active": self.quarantine_protocol_id in active,
            "active_protocols": "|".join(active),
            "newly_activated_protocols": "|".join(newly),
        })


def _csv_text(rows: list[dict[str, Any]]) -> str:
    if not rows:
        raise ValueError("no presence rows recorded")
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _validate_presence_stage_rows(rows: list[dict[str, Any]]) -> None:
    """Require individual presence and the reported itinerary stage to agree."""
    errors = []
    for row in rows:
        epoch = int(row["epoch"])
        presence = str(row["index_presence"])
        location = str(row["index_location"])
        if presence == "temporarily_ashore" and not (
            location == LOCATION_ASHORE
            and row["itinerary_day_type"] == "port_day"
            and bool(row["between_ashore_windows"])
        ):
            errors.append(f"{epoch}: ashore outside a port between-window")
        if presence == "permanently_departed" and location != LOCATION_DEPARTED:
            errors.append(f"{epoch}: departed presence without departed location")
        if presence == "aboard" and location in (LOCATION_ASHORE, LOCATION_DEPARTED):
            errors.append(f"{epoch}: aboard presence in {location}")
    if errors:
        raise SystemExit(
            "presence/stage disagreement: " + "; ".join(errors[:5]),
        )


def _transition_epochs(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_state: dict[str, list[int]] = {state: [] for state in _PRESENCE_STATES}
    for row in rows:
        by_state[str(row["index_presence"])].append(int(row["epoch"]))

    def contiguous(epochs: list[int]) -> list[str]:
        if not epochs:
            return []
        spans = []
        start = prev = epochs[0]
        for epoch in epochs[1:]:
            if epoch != prev + 1:
                spans.append(f"{start}" if start == prev else f"{start}-{prev}")
                start = epoch
            prev = epoch
        spans.append(f"{start}" if start == prev else f"{start}-{prev}")
        return spans

    return {
        state: contiguous(epochs) for state, epochs in by_state.items()
    }


def _activation_epoch(schedule_entry: dict[str, Any], clock: Any) -> int:
    start_hour = schedule_entry.get("start_hour_of_day")
    hour = 0.0 if start_hour is None else float(start_hour)
    return int(round(clock.epochs_for_days(
        int(schedule_entry["start_day"]) + hour / HOURS_PER_DAY,
    )))


def _verify_schedule_activation(
    rows: list[dict[str, Any]],
    activation_epoch: int,
    protocol_id: str,
    day_zero: datetime,
) -> None:
    """Fail unless the schedule is inactive immediately before and active on time."""
    by_epoch = {int(row["epoch"]): row for row in rows}
    if (
        activation_epoch <= 0
        or activation_epoch not in by_epoch
        or activation_epoch - 1 not in by_epoch
    ):
        raise SystemExit(
            f"trace does not cover activation boundary epoch {activation_epoch}",
        )
    before = by_epoch[activation_epoch - 1]
    current = by_epoch[activation_epoch]
    expected_start = (day_zero + timedelta(hours=activation_epoch)).strftime(
        "%Y-%m-%d %H:%M",
    )
    newly = current["newly_activated_protocols"].split("|")
    if before["quarantine_active"]:
        raise SystemExit(f"{protocol_id} active before epoch {activation_epoch}")
    if not current["quarantine_active"] or protocol_id not in newly:
        raise SystemExit(f"{protocol_id} did not activate at epoch {activation_epoch}")
    if current["interval_start"] != expected_start:
        raise SystemExit(
            f"activation calendar mismatch: {current['interval_start']} != {expected_start}",
        )


def _theta_matches(cell_theta: Any, requested_theta: float | None) -> bool:
    if requested_theta is None:
        return True
    return math.isclose(float(cell_theta), float(requested_theta))


def _prepare(args: argparse.Namespace) -> tuple[Any, dict[str, Any]]:
    design = load_design(str(args.design_path))
    matches = [
        c for c in enumerate_cells(design)
        if c.arm_id == args.arm
        and c.seed == args.seed
        and _theta_matches(c.theta, getattr(args, "theta", None))
    ]
    if len(matches) != 1:
        raise SystemExit(
            f"{len(matches)} cells match arm={args.arm} "
            f"seed={args.seed} theta={getattr(args, 'theta', None)}",
        )
    raw = prepare_cell_run_spec(
        design, matches[0], num_epochs=args.num_epochs, repo_root=str(_REPO_ROOT),
    )
    return design, raw


def run_check(args: argparse.Namespace) -> dict[str, Any]:
    design, raw = _prepare(args)
    sim = build_sim(raw)
    if not math.isclose(float(sim.clock.hours_per_epoch), 1.0):
        raise SystemExit(
            f"hourly presence trace requires hourly epochs, got {sim.clock.hours_per_epoch}",
        )
    engine = sim.engine
    seeded_ids = list(getattr(engine, "explicit_seed_agent_ids", ()))
    if len(seeded_ids) != 1:
        raise SystemExit(f"expected one explicit seed host, got {seeded_ids}")
    agent = next(
        a for a in engine.agents if int(a.agent_id) == int(seeded_ids[0])
    )
    seed_cfg = raw["config_overrides"]["initiation"]["explicit_seeds"][0]
    seed_epoch = int(seed_cfg.get("epoch", 0))
    seeded_pathogens = sorted(agent.infections)
    _clear_initial_infection_state(engine, int(agent.agent_id))

    day_zero = _scenario_day_zero(str(design.scenario_id))
    schedule_entries = (
        raw["config_overrides"].get("scenario_schedule", {}).get("protocols", ())
    )
    if not schedule_entries:
        raise SystemExit("resolved configuration has no scheduled quarantine protocol")
    quarantine_protocol_id = str(schedule_entries[0]["protocol_id"])
    ledger = PresenceLedger(agent, seed_epoch, day_zero, quarantine_protocol_id)
    sim.epoch_observer = ledger.observe
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(sim.num_epochs):
            sim.step()

    infected_at_end = sum(
        bool(host.infections) or host.infection_status == InfectionStatus.INFECTED
        for host in engine.agents
    )
    if infected_at_end:
        raise SystemExit(
            f"disease dynamics re-entered the check: {infected_at_end} infected hosts",
        )
    aggregate_mass = sum(
        float(v) for v in engine.zone_pathogen_mass.values()
    )
    per_pathogen_mass = sum(
        float(v)
        for masses in engine.multi_pathogen_mass.values()
        for v in masses.values()
    )
    if aggregate_mass or per_pathogen_mass:
        raise SystemExit(
            "pathogen environmental mass is nonzero: "
            f"aggregate={aggregate_mass}, per-pathogen total={per_pathogen_mass}",
        )
    rows = ledger.rows
    if len(rows) != sim.num_epochs:
        raise SystemExit(f"observer recorded {len(rows)} of {sim.num_epochs} epochs")
    _validate_presence_stage_rows(rows)
    schedule_entry = schedule_entries[0]
    activation_epoch = _activation_epoch(schedule_entry, sim.clock)
    activation_verified = False
    if not getattr(args, "no_activation_check", False):
        _verify_schedule_activation(
            rows, activation_epoch, quarantine_protocol_id, day_zero,
        )
        activation_verified = True
    active391 = next((r for r in rows if r["epoch"] == 391), None)
    activation_row = next((r for r in rows if r["epoch"] == activation_epoch), None)
    summary = {
        "design": str(args.design),
        "arm": args.arm,
        "seed": args.seed,
        "theta": getattr(args, "theta", None),
        "seeded_agent_id": int(agent.agent_id),
        "seeded_agent_role": str(getattr(agent, "role", "")),
        "seeded_agent_class": str(getattr(agent, "agent_class", "")),
        "seeded_agent_gender": str(getattr(agent, "gender", "")),
        "seeded_agent_age_band": str(getattr(agent, "age_band", "")),
        "seeded_pathogens_before_clearing": seeded_pathogens,
        "seed_epoch": seed_epoch,
        "departure_epoch": agent.departure_epoch,
        "epochs": len(rows),
        "first_epoch": rows[0]["epoch"],
        "last_epoch": rows[-1]["epoch"],
        "trace_start": rows[0]["interval_start"],
        "trace_end_interval_start": rows[-1]["interval_start"],
        "presence_state_spans": _transition_epochs(rows),
        "activation_epoch": activation_epoch,
        "activation_row": activation_row,
        "activation_verified": activation_verified,
        "epoch391": active391,
        "disease_dynamics": (
            "disabled after initialization by clearing infection records and agent-level "
            "infection state before the first step; explicit-seed identity and "
            "departure_epoch retained"
        ),
        "calendar_convention": (
            "interval_start is a naive ship-calendar coordinate: scenario day_zero "
            "plus elapsed hours; no timezone or ship-clock adjustment is represented"
        ),
    }
    return {"rows": rows, "summary": summary}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--design",
        default="picard_framework/runs/covid_dp_replay_01_design.json",
    )
    parser.add_argument("--arm", default="replay_niid")
    parser.add_argument("--seed", type=int, default=20200205)
    parser.add_argument(
        "--theta", type=float, default=None,
        help="optional theta cell coordinate when the design sweeps theta",
    )
    parser.add_argument(
        "--no-activation-check", action="store_true",
        help="permit a short trace that does not cover the schedule boundary",
    )
    parser.add_argument(
        "--num-epochs", type=int, default=408,
        help="epochs to simulate; 408 covers epochs 0-407 through 2020-02-05 23:00",
    )
    parser.add_argument("--out", required=True, help="CSV output path under repo or temp")
    args = parser.parse_args()
    args.design_path, out_path = resolve_arg_paths(args)

    result = run_check(args)
    write_json(out_path, _csv_text(result["rows"]))
    summary_path = out_path.with_suffix(".summary.json")
    write_json(summary_path, json.dumps(result["summary"], indent=1) + "\n")
    print(json.dumps(result["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
