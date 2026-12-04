#!/usr/bin/env python3
"""Trace the arithmetic chain behind aboard-sourced common-source pan mass.

The wrappers are read-only witnesses: every RNG call is delegated to the
original generator exactly once, and every engine method then runs unchanged.
They record the hand state after hygiene maintenance, the continuous-flow
depletion inside the epoch, and the contacts x transfer x hand product used
by the pan deposit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import engines.transmission_core as transmission_core  # noqa: E402
from engines.transmission_core import (  # noqa: E402
    _MIX_UNSET,
    HAND_TO_FOOD_TRANSFER_FRACTION_RANGE,
    TransmissionCore,
)
from simulation_utils.paths import validated_open  # noqa: E402
from tools.diag.noro_common_source_eligibility_trace import (  # noqa: E402
    PID,
    run_one,
)


def _rate_sum(edges: dict[tuple[int, str], float], agent_id: int) -> float:
    return float(sum(
        rate for (aid, _unit), rate in edges.items() if aid == agent_id
    ))


class _RecordingRngProxy:
    """Delegating RNG proxy that witnesses calls without consuming extras."""

    def __init__(self, target: Any, calls: list[dict[str, Any]]) -> None:
        self._target = target
        self._calls = calls

    def __getattr__(self, name: str) -> Any:
        return getattr(self._target, name)

    def uniform(self, *args: Any, **kwargs: Any) -> Any:
        value = self._target.uniform(*args, **kwargs)
        self._calls.append({
            "method": "uniform",
            "args": [float(x) for x in args],
            "value": float(value),
        })
        return value


def _hand_state(agent: Any, pathogen_id: str, profile: dict | None) -> dict[str, float]:
    return {
        "hand": float(agent.hand_load_by_pathogen.get(pathogen_id, 0.0)),
        "target": float(agent.get_pathogen_hand_target(pathogen_id, profile or {})),
        "protected": float(agent.hand_protected_load_by_pathogen.get(pathogen_id, 0.0)),
        "protected_pending": float(agent.hand_protected_pending_by_pathogen.get(pathogen_id, 0.0)),
        "self_pool": float(agent.hand_self_pool_by_pathogen.get(pathogen_id, 0.0)),
        "carriage_propensity": float(agent.hand_carriage_propensity_by_pathogen.get(pathogen_id, -1.0)),
        "wet_factor": float(agent.hand_wet_transfer_by_pathogen.get(pathogen_id, 1.0)),
    }


def _new_pan_recorder() -> dict[str, Any]:
    return {
        "pan_rows": [],
        "maintenance_rows": [],
        "flow_rows": [],
        "contact_transfer_rows": [],
        "_context": {},
        "_maintenance_context": {},
        "_flow_context": {},
    }


def _pan_context(rec: dict[str, Any]) -> dict[str, Any]:
    return dict(rec.get("_context") or {})


def _transfer_draw_from_rng_calls(rng_calls: list[dict[str, Any]]) -> float | None:
    expected_args = [float(x) for x in HAND_TO_FOOD_TRANSFER_FRACTION_RANGE]
    for row in rng_calls:
        if row["method"] == "uniform" and row["args"][:2] == expected_args:
            return float(row["value"])
    return None


def _pan_mass_row(
    rec: dict[str, Any],
    *,
    kind: str,
    agent: Any,
    before: dict[str, float],
    after: dict[str, float],
    contacts: float | None,
    transfer_draw: float | None,
    pan_servings: int,
    per_serving: float,
    pan_mass: float,
    lot_titre: Any,
) -> dict[str, Any]:
    effective_transfer = (
        transfer_draw * before["wet_factor"]
        if transfer_draw is not None else None
    )
    product = (
        contacts * effective_transfer * before["hand"]
        if contacts is not None and effective_transfer is not None else None
    )
    return {
        **_pan_context(rec),
        "source_kind": kind,
        "source_agent_id": agent.agent_id,
        "hand_before": before["hand"],
        "hand_after": after["hand"],
        "hand_target": before["target"],
        "hand_over_target": (
            before["hand"] / before["target"] if before["target"] > 0.0 else None
        ),
        "protected": before["protected"],
        "protected_pending": before["protected_pending"],
        "self_pool": before["self_pool"],
        "carriage_propensity": before["carriage_propensity"],
        "wet_factor": before["wet_factor"],
        "contacts": contacts,
        "transfer_draw": transfer_draw,
        "effective_transfer": effective_transfer,
        "contacts_times_transfer": (
            contacts * effective_transfer
            if contacts is not None and effective_transfer is not None else None
        ),
        "uncapped_product": product,
        "pan_servings": int(pan_servings),
        "pan_mass_exact": float(pan_mass),
        "pan_mass_witness_round6": round(float(pan_mass), 6),
        "per_serving_exact": float(per_serving),
        "deposit_equals_uncapped_product": (
            abs(float(pan_mass) - product) <= max(1e-15, abs(product) * 1e-12)
            if product is not None else None
        ),
        "capped_by_hand": bool(product is not None and product >= before["hand"] > 0.0),
        "lot_titre": lot_titre,
    }


def _make_fire_witness(rec: dict[str, Any], orig_fire: Any) -> Any:
    def witness(self, source, state, epoch, zone_name, token, members, pathogen_id, profile, matrix, obj=None):
        rec["_context"] = {
            "epoch": int(epoch),
            "zone": zone_name,
            "token": token,
            "window_start_epoch": state.get("start_epoch"),
            "window_end_epoch": state.get("end_epoch"),
            "object_id": obj.get("object_id") if obj is not None else None,
        }
        try:
            return orig_fire(
                self, source, state, epoch, zone_name, token, members,
                pathogen_id, profile, matrix, obj=obj,
            )
        finally:
            rec["_context"] = {}
    return witness


def _make_source_contacts_witness(rec: dict[str, Any], orig_source_contacts: Any) -> Any:
    def witness(self, kind, state, pathogen_id, cs_block):
        contacts = orig_source_contacts(self, kind, state, pathogen_id, cs_block)
        rec.setdefault("_last_source_contacts", []).append({
            **_pan_context(rec),
            "kind": kind,
            "contacts": float(contacts),
        })
        return contacts
    return witness


def _make_pan_deposit_witness(rec: dict[str, Any], orig_pan_deposit: Any) -> Any:
    def witness(self, source, state, pathogen_id, pan_servings, cs_block, mix=_MIX_UNSET):
        kind, agent = source
        if pathogen_id != PID or agent is None:
            return orig_pan_deposit(
                self, source, state, pathogen_id, pan_servings, cs_block, mix=mix,
            )
        before = _hand_state(agent, pathogen_id, self.pathogen_profiles.get(pathogen_id, {}))
        rng_calls: list[dict[str, Any]] = []
        original_rng = self._cs_rng
        contact_mark = len(rec.setdefault("_last_source_contacts", []))
        self._cs_rng = _RecordingRngProxy(original_rng, rng_calls)
        try:
            result = orig_pan_deposit(
                self, source, state, pathogen_id, pan_servings, cs_block, mix=mix,
            )
        finally:
            self._cs_rng = original_rng
        after = _hand_state(agent, pathogen_id, self.pathogen_profiles.get(pathogen_id, {}))
        contact_rows = rec["_last_source_contacts"][contact_mark:]
        contacts = float(contact_rows[-1]["contacts"]) if contact_rows else None
        per_serving, pan_mass, lot_titre, out_mix = result
        rec["pan_rows"].append(_pan_mass_row(
            rec,
            kind=kind,
            agent=agent,
            before=before,
            after=after,
            contacts=contacts,
            transfer_draw=_transfer_draw_from_rng_calls(rng_calls),
            pan_servings=pan_servings,
            per_serving=per_serving,
            pan_mass=pan_mass,
            lot_titre=lot_titre,
        ))
        return per_serving, pan_mass, lot_titre, out_mix
    return witness


def _make_maintenance_zone_witness(rec: dict[str, Any], orig_maintenance_zone: Any) -> Any:
    def witness(self, zone_name, occupants, pathogen_id, profile, epoch, agent_doses=None, agent_pathway_doses=None):
        rec["_maintenance_context"] = {"epoch": int(epoch), "zone": zone_name}
        try:
            return orig_maintenance_zone(
                self, zone_name, occupants, pathogen_id, profile, epoch,
                agent_doses, agent_pathway_doses,
            )
        finally:
            rec["_maintenance_context"] = {}
    return witness


def _make_stool_event_witness(rec: dict[str, Any], orig_stool_event: Any) -> Any:
    def witness(self, events_per_day):
        occurred = orig_stool_event(self, events_per_day)
        active = rec.get("_active_replenish")
        if active is not None:
            active["stool_event"] = bool(occurred)
            active["events_per_day"] = float(events_per_day)
        return occurred
    return witness


def _maintenance_row(rec: dict[str, Any], agent: Any, pathogen_id: str, profile: dict | None, before: dict[str, float]) -> dict[str, Any]:
    return {
        **dict(rec.get("_maintenance_context") or {}),
        "agent_id": agent.agent_id,
        "infected": bool(agent.is_infected_with(pathogen_id)),
        "shedding": float(agent.get_pathogen_shedding(pathogen_id, profile or {})),
        "hand_before_maintenance": before["hand"],
        "target": before["target"],
        "protected_before": before["protected"],
        "protected_pending_before": before["protected_pending"],
        "self_pool_before": before["self_pool"],
        "carriage_propensity": before["carriage_propensity"],
        "stool_event": None,
        "events_per_day": None,
    }


def _make_replenish_witness(rec: dict[str, Any], orig_replenish: Any) -> Any:
    def witness(self, agent, pathogen_id, profile, zone_name=None):
        if pathogen_id != PID:
            return orig_replenish(self, agent, pathogen_id, profile, zone_name)
        before = _hand_state(agent, pathogen_id, profile)
        row = _maintenance_row(rec, agent, pathogen_id, profile, before)
        rec["_active_replenish"] = row
        try:
            orig_replenish(self, agent, pathogen_id, profile, zone_name)
        finally:
            rec["_active_replenish"] = None
        after = _hand_state(agent, pathogen_id, profile)
        row.update({
            "hand_after_maintenance": after["hand"],
            "protected_after": after["protected"],
            "protected_pending_after": after["protected_pending"],
            "self_pool_after": after["self_pool"],
            "wet_factor_after": after["wet_factor"],
        })
        if row["infected"] or before["hand"] > 0.0 or after["hand"] > 0.0 or before["target"] > 0.0:
            rec["maintenance_rows"].append(row)
    return witness


def _make_flow_pathway_witness(rec: dict[str, Any], orig_flow_pathway: Any) -> Any:
    def witness(self, epoch, zone_occupants, agent_doses, matrix, agent_pathway_doses, pathogen_id, profile, ledger):
        rec["_flow_context"] = {"core": self, "epoch": int(epoch), "pathogen_id": pathogen_id}
        try:
            return orig_flow_pathway(
                self, epoch, zone_occupants, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, profile, ledger,
            )
        finally:
            rec["_flow_context"] = {}
    return witness


def _flow_row(ctx: dict[str, Any], kwargs: dict[str, Any], result: Any, agent: Any, agent_id: int, start: float, end: float) -> dict[str, Any]:
    return {
        "epoch": int(ctx["epoch"]),
        "agent_id": int(agent_id),
        "infected": bool(agent.is_infected_with(ctx["pathogen_id"])),
        "hand_flow_start": start,
        "hand_flow_end": end,
        "surface_deposit_rate_per_hour": _rate_sum(kwargs["surface_deposit"], agent_id),
        "surface_pickup_rate_per_hour": _rate_sum(kwargs["surface_pickup"], agent_id),
        "food_deposit_rate_per_hour": _rate_sum(kwargs["food_deposit"], agent_id),
        "mouth_rate_per_hour": float(kwargs["mouth_rate"].get(agent_id, 0.0)),
        "surface_pickup_mass": float(result.pickup_mass.get(agent_id, 0.0)),
        "mouth_dose_mass": float(result.mouth_dose.get(agent_id, 0.0)),
        "food_dose_mass": float(result.food_dose.get(agent_id, 0.0)),
    }


def _record_flow_rows(rec: dict[str, Any], kwargs: dict[str, Any], result: Any) -> None:
    ctx = rec.get("_flow_context") or {}
    core = ctx.get("core")
    pathogen_id = ctx.get("pathogen_id")
    if core is None or pathogen_id != PID:
        return
    for agent_id in kwargs["agent_ids"]:
        agent = core._agents_by_id.get(agent_id)
        if agent is None:
            continue
        start = float(kwargs["hand0"].get(agent_id, 0.0))
        end = float(result.hand.get(agent_id, 0.0))
        infected = bool(agent.is_infected_with(pathogen_id))
        if infected or start > 0.0 or end > 0.0:
            rec["flow_rows"].append(_flow_row(ctx, kwargs, result, agent, agent_id, start, end))


def _make_integrate_witness(rec: dict[str, Any], orig_integrate: Any) -> Any:
    def witness(**kwargs):
        result = orig_integrate(**kwargs)
        _record_flow_rows(rec, kwargs, result)
        return result
    return witness


def _make_contact_transfers_witness(rec: dict[str, Any], orig_contact_transfers: Any) -> Any:
    def witness(self, target, sampled_shedders, pathogen_id, cabin_confinement, epoch):
        before = {
            agent.agent_id: float(agent.hand_load_by_pathogen.get(pathogen_id, 0.0))
            for agent, _ in sampled_shedders
        }
        moved = orig_contact_transfers(
            self, target, sampled_shedders, pathogen_id, cabin_confinement, epoch,
        )
        if pathogen_id == PID:
            for donor, amount in moved:
                prior = before.get(donor.agent_id, 0.0)
                rec["contact_transfer_rows"].append({
                    "epoch": int(epoch),
                    "donor_agent_id": donor.agent_id,
                    "target_agent_id": target.agent_id,
                    "donor_hand_before": prior,
                    "amount": float(amount),
                    "fraction_of_hand": float(amount / prior) if prior > 0.0 else None,
                })
        return moved
    return witness


def install_pan_mass_wrappers(rec: dict[str, Any]) -> None:
    """Install draw-neutral arithmetic witnesses on TransmissionCore."""
    TransmissionCore._cs_fire = _make_fire_witness(rec, TransmissionCore._cs_fire)
    TransmissionCore._cs_pan_deposit = _make_pan_deposit_witness(rec, TransmissionCore._cs_pan_deposit)
    TransmissionCore._cs_source_contacts = _make_source_contacts_witness(rec, TransmissionCore._cs_source_contacts)
    TransmissionCore._fomite_hand_maintenance_zone = _make_maintenance_zone_witness(
        rec, TransmissionCore._fomite_hand_maintenance_zone,
    )
    TransmissionCore._replenish_hand = _make_replenish_witness(rec, TransmissionCore._replenish_hand)
    TransmissionCore._stool_event_occurs = _make_stool_event_witness(rec, TransmissionCore._stool_event_occurs)
    TransmissionCore._pathway_contamination_flow = _make_flow_pathway_witness(
        rec, TransmissionCore._pathway_contamination_flow,
    )
    TransmissionCore._hand_contact_transfers = _make_contact_transfers_witness(
        rec, TransmissionCore._hand_contact_transfers,
    )
    transmission_core.integrate_hand_flow = _make_integrate_witness(
        rec, transmission_core.integrate_hand_flow,
    )


def _strip_internal(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in rec.items() if not k.startswith("_")}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--tier", required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--explicit-crew-seed-count", type=int, default=0)
    args = parser.parse_args()
    with validated_open(
        args.manifest, "r", allowed_roots=(str(REPO_ROOT),), encoding="utf-8",
    ) as handle:
        manifest = json.load(handle)
    rec = _new_pan_recorder()
    install_pan_mass_wrappers(rec)
    payload = run_one(
        manifest,
        args.tier,
        args.index,
        explicit_crew_seed_count=args.explicit_crew_seed_count,
    )
    payload["pan_mass_arithmetic"] = _strip_internal(rec)
    with validated_open(
        args.out, "w", allowed_roots=(str(REPO_ROOT),), encoding="utf-8",
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
