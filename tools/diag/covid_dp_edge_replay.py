#!/usr/bin/env python3
"""Stream-neutral generation-edge replay CLI for DP-UNION-02 (COVID-LATENT-BURST-01).

Runs declared (seed, theta) cells on the ``union_niid`` arm and passively
records exact ``infector -> infectee`` generation edges, route, zone class,
episodic burst vs baseline state, and index Kagoshima ashore presence without
touching any simulation RNG stream.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engines.infection_dynamics_bridge import (  # noqa: E402
    KorkinAgent,
    episodic_burst_multiplier,
)
from picard_framework.covid_boarding_screen import (  # noqa: E402
    enumerate_cells,
    load_design,
    prepare_cell_run_spec,
)
from picard_framework.run_spec import PicardRunSpec  # noqa: E402
from picard_framework.simulation.ship_simulation import ShipSimulation  # noqa: E402
from simulation_utils.paths import (  # noqa: E402
    confine_to_base,
    prepare_output_directory,
    resolve_child_path,
    resolve_repo_path,
    validated_open,
)

PATHOGEN_ID = "sars_cov2_resp"
_ALLOWED_ROOTS = (str(REPO_ROOT),)
_OUTDOOR_ZONES = frozenset({
    "OceanFront", "TerracePool", "OpenAirCinema", "NeptunePool",
    "HorizonTerrace", "SportsCourt", "CenterCourt", "CalypsoPool",
})
_CORRIDOR_ZONES = frozenset({
    "GrandPlaza", "PromGalleria", "GuestServices", "Stairs",
})
_EXACT_ROUTE_FIELDS = (
    ("droplet", "droplet_exposures", "source_ids", "exact_droplet_matrix"),
    ("direct_contact", "shared_room_exposures", "source_ids", "exact_direct_matrix"),
    ("hvac_airborne", "hvac_downstream_exposures", "source_agent_ids", "exact_hvac_matrix"),
)


def _confined_cli_path(path: str) -> str:
    """Canonicalize a CLI path and require it to stay inside the repository."""
    return confine_to_base(str(REPO_ROOT), path)


def _prepare_out_dir(raw: str) -> str:
    """Create ``--out-dir`` under the repository after containment checks."""
    return prepare_output_directory(
        _confined_cli_path(raw), allowed_roots=_ALLOWED_ROOTS,
    )


def _write_json(path: str, payload: dict[str, Any]) -> None:
    with validated_open(
        path, "w", allowed_roots=_ALLOWED_ROOTS, encoding="utf-8",
    ) as handle:
        json.dump(payload, handle, indent=2)


def _write_edges_csv(path: str, edges: list[dict[str, Any]]) -> None:
    with validated_open(
        path, "w", allowed_roots=_ALLOWED_ROOTS, encoding="utf-8", newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(edges[0].keys()))
        writer.writeheader()
        writer.writerows(edges)


def load_zone_types(repo_root: Path = REPO_ROOT) -> dict[str, str]:
    layout_path = resolve_repo_path(
        str(repo_root),
        "data/platforms/diamond_princess/spatial_layout.json",
    )
    with validated_open(
        layout_path, "r", allowed_roots=(str(repo_root),), encoding="utf-8",
    ) as handle:
        layout = json.load(handle)
    return {str(z["id"]): str(z.get("type", "Unknown")) for z in layout["zones"]}


def classify_zone(
    zone: str,
    zone_types: dict[str, str],
    target_home: str,
    target_role: str,
) -> str:
    if zone == "Ashore":
        return "ashore"
    if zone == "Isolated_In_Quarters":
        return "isolated"
    ztype = zone_types.get(zone, "Unknown")
    if ztype == "Cabin_Corridor":
        if zone.startswith("CC_") or (target_role == "crew" and zone == target_home):
            return "cabin_crew"
        return "cabin_pax" if zone == target_home else "cabin_other_or_corridor"
    direct_map = {"Dining": "dining", "Sanitary": "sanitary", "Medical": "medical"}
    if ztype in direct_map:
        return direct_map[ztype]
    if zone in _OUTDOOR_ZONES:
        return "outdoor"
    if zone in _CORRIDOR_ZONES:
        return "corridor"
    return "indoor_free" if ztype == "Free" else f"other:{ztype}"


def emitter_class_of(mult: float) -> str:
    return "high" if mult > 1.0 else "low"


def strip_route(pathway: str) -> str:
    return pathway.split(":", 1)[0] if ":" in pathway else pathway


def _collect_matrix_weights(
    records: list[dict[str, Any]],
    source_key: str,
    live_emit: dict[int, float],
) -> dict[int, float]:
    weights: dict[int, float] = defaultdict(float)
    for rec in records:
        for sid in rec.get(source_key) or ():
            w = live_emit.get(int(sid), 0.0)
            if w > 0.0:
                weights[int(sid)] += w
    return dict(weights)


class EdgeAttributionObserver:
    """Passive, stream-neutral observer recording generation edges and burn metrics."""

    def __init__(
        self,
        sim: ShipSimulation,
        seed: int,
        theta: float,
        zone_types: dict[str, str],
    ) -> None:
        self.seed = seed
        self.theta = theta
        self.zone_types = zone_types
        self.clock = sim.clock
        self.shadow_rng = np.random.default_rng(
            np.random.SeedSequence([int(seed), int(round(np.log10(theta) * 100)), 0x5A17E])
        )
        self.profile = dict((sim.pathogen_profiles or {}).get(PATHOGEN_ID, {}))
        self.shape = dict(self.profile.get("emission_shape") or {})
        self.has_episodic_burst = bool(self.shape.get("episodic_burst"))
        self.emitter_mode = "episodic_burst" if self.has_episodic_burst else "uniform_host"

        self.agent_by_id = {int(a.agent_id): a for a in sim.engine.agents}
        self.generation: dict[int, int] = {}
        self.expected_gen: dict[int, float] = {}
        self.infector_of: dict[int, int] = {}
        self.infection_epoch_of: dict[int, int] = {}
        self.emitter_class: dict[int, str] = {}
        self.shed_mult: dict[int, float] = {}
        self.index_ids: list[int] = []
        self._init_index_hosts(sim)

        self.zone_recent_shedders: dict[str, dict[int, float]] = defaultdict(dict)
        self.surface_recent_shedders: dict[str, dict[int, float]] = defaultdict(dict)
        self.edges: list[dict[str, Any]] = []
        self.index_trace: list[dict[str, Any]] = []
        self.epoch_series: list[dict[str, Any]] = []

    def _init_index_hosts(self, sim: ShipSimulation) -> None:
        for agent in sim.engine.agents:
            aid = int(agent.agent_id)
            inf = agent.infections.get(PATHOGEN_ID)
            if inf is None or not agent.is_infected:
                continue
            mult = self._effective_emitter_mult(agent)
            self.index_ids.append(aid)
            self.generation[aid] = 0
            self.expected_gen[aid] = 0.0
            self.infector_of[aid] = -1
            self.infection_epoch_of[aid] = -int(inf.get("time_infected", 0))
            self.emitter_class[aid] = emitter_class_of(mult)
            self.shed_mult[aid] = mult

        self.index_id = self.index_ids[0] if self.index_ids else -1
        idx_agent = self.agent_by_id.get(self.index_id)
        idx_inf = (idx_agent.infections.get(PATHOGEN_ID) or {}) if idx_agent else {}
        self.index_meta = {
            "agent_id": self.index_id,
            "role": getattr(idx_agent, "role", None),
            "age_band": getattr(idx_agent, "age_band", None),
            "home_zone": getattr(idx_agent, "home_zone", None),
            "shedding_multiplier": float(self.shed_mult.get(self.index_id, 0.0)),
            "emitter_class": self.emitter_class.get(self.index_id, "unknown"),
            "emitter_mode": self.emitter_mode,
            "incubation_days": float(idx_inf.get("incubation_days", 0.0)),
            "time_infected_ep0": int(idx_inf.get("time_infected", 0)),
        }

    def _effective_emitter_mult(self, agent: Any) -> float:
        inf = agent.infections.get(PATHOGEN_ID) or {}
        host_mult = float(inf.get("shedding_multiplier", getattr(agent, "shedding_multiplier", 1.0)))
        if not self.has_episodic_burst:
            return host_mult
        epochs_infected = inf.get("time_infected")
        if epochs_infected is None or epochs_infected < 0:
            return host_mult
        days_since_onset, _ = KorkinAgent._shedding_age(
            int(epochs_infected), inf, self.profile, agent.clock,
        )
        row_match = KorkinAgent._shape_row_for_age(self.shape, days_since_onset)
        if row_match is None:
            return host_mult
        row_index, _ = row_match
        burst_rows = inf.get("emission_shape_burst")
        if not isinstance(burst_rows, list) or row_index >= len(burst_rows):
            n_rows = len(self.shape.get("daily") or ())
            _, burst_rows = agent._shape_daily_uniforms(PATHOGEN_ID, inf, n_rows)
        return host_mult * episodic_burst_multiplier(self.shape, float(burst_rows[row_index]))

    def _live_emission(self, sim: ShipSimulation, agent: Any) -> float:
        sv = float(agent.get_pathogen_shedding(PATHOGEN_ID, self.profile))
        if sv <= 0.0:
            return 0.0
        return sv * float(sim.tx_core.confinement_emission_factor(agent))

    @staticmethod
    def _index_tracing_matrix(tm: Any) -> dict[str, dict[int, list[dict[str, Any]]]]:
        indexed: dict[str, dict[int, list[dict[str, Any]]]] = {
            "droplet_exposures": defaultdict(list),
            "shared_room_exposures": defaultdict(list),
            "hvac_downstream_exposures": defaultdict(list),
            "fomite_trailing_exposures": defaultdict(list),
        }
        if tm is None:
            return indexed
        for attr, bucket in indexed.items():
            for rec in getattr(tm, attr, ()) or ():
                if rec.get("pathogen_id") == PATHOGEN_ID and rec.get("target_id") is not None:
                    bucket[int(rec["target_id"])].append(rec)
        return indexed

    def _fomite_weights(
        self,
        records: list[dict[str, Any]],
        zone: str,
        live_emit: dict[int, float],
    ) -> dict[int, float]:
        weights: dict[int, float] = defaultdict(float)
        for rec in records:
            for sid in rec.get("prev_shedder_ids") or ():
                sid_i = int(sid)
                w = live_emit.get(sid_i, 0.0) or self.shed_mult.get(sid_i, 1.0)
                weights[sid_i] += w
            if not weights:
                unit = str(rec.get("unit") or rec.get("zone") or zone)
                for sid_i, w in self.surface_recent_shedders.get(unit, {}).items():
                    if w > 0.0:
                        weights[sid_i] += w
        return dict(weights)

    def _candidate_weights(
        self,
        route: str,
        target_id: int,
        zone: str,
        tm_idx: dict[str, dict[int, list[dict[str, Any]]]],
        live_emit: dict[int, float],
        zone_live_shedders: dict[str, dict[int, float]],
    ) -> tuple[dict[int, float], str]:
        for rname, attr, skey, method in _EXACT_ROUTE_FIELDS:
            if route == rname:
                weights = _collect_matrix_weights(tm_idx[attr].get(target_id, ()), skey, live_emit)
                if weights:
                    return weights, method
        if route == "fomite":
            weights = self._fomite_weights(
                tm_idx["fomite_trailing_exposures"].get(target_id, ()), zone, live_emit,
            )
            if weights:
                return weights, "exact_fomite_matrix"

        cross: dict[int, float] = defaultdict(float)
        for _, attr, skey, _ in _EXACT_ROUTE_FIELDS:
            for sid, w in _collect_matrix_weights(tm_idx[attr].get(target_id, ()), skey, live_emit).items():
                cross[sid] += w
        if cross:
            return dict(cross), "cross_route_matrix_fallback"
        if zone_live_shedders.get(zone):
            return dict(zone_live_shedders[zone]), "zone_live_shedders_fallback"
        if self.zone_recent_shedders.get(zone):
            return dict(self.zone_recent_shedders[zone]), "zone_carryover_fallback"
        return {}, "unresolved"

    def _collect_live_shedders(
        self,
        sim: ShipSimulation,
    ) -> tuple[dict[int, float], dict[str, dict[int, float]], int, int]:
        live_emit: dict[int, float] = {}
        zone_live: dict[str, dict[int, float]] = defaultdict(dict)
        n_high = 0
        n_low = 0
        for agent in sim.engine.agents:
            if not agent.is_infected:
                continue
            em = self._live_emission(sim, agent)
            if em <= 0.0:
                continue
            aid = int(agent.agent_id)
            live_emit[aid] = em
            zone_live[str(getattr(agent, "current_location", ""))][aid] = em
            mult = self._effective_emitter_mult(agent)
            ec = emitter_class_of(mult)
            self.emitter_class[aid] = ec
            self.shed_mult[aid] = mult
            if ec == "high":
                n_high += 1
            else:
                n_low += 1
        return live_emit, zone_live, n_high, n_low

    def _update_carryover(self, zone_live: dict[str, dict[int, float]]) -> None:
        for z in list(self.zone_recent_shedders.keys()):
            decayed = {k: v * 0.53 for k, v in self.zone_recent_shedders[z].items() if v * 0.53 > 1e-12}
            if decayed:
                self.zone_recent_shedders[z] = decayed
            else:
                del self.zone_recent_shedders[z]
        for z, shed_map in zone_live.items():
            dst = self.zone_recent_shedders[z]
            s_dst = self.surface_recent_shedders[z]
            for sid, w in shed_map.items():
                dst[sid] = dst.get(sid, 0.0) + w
                s_dst[sid] = s_dst.get(sid, 0.0) * 0.90 + w

    def _attribute_event(
        self,
        ev: Any,
        epoch: int,
        day: int,
        hour: int,
        tm_idx: dict[str, dict[int, list[dict[str, Any]]]],
        live_emit: dict[int, float],
        zone_live: dict[str, dict[int, float]],
    ) -> dict[str, Any]:
        target_id = int(ev.target_agent_id)
        target = self.agent_by_id[target_id]
        t_mult = self._effective_emitter_mult(target)
        t_ec = emitter_class_of(t_mult)
        self.emitter_class[target_id] = t_ec
        self.shed_mult[target_id] = t_mult

        route = strip_route(str(ev.pathway))
        zone = str(ev.zone or getattr(target, "current_location", ""))
        zclass = classify_zone(
            zone, self.zone_types,
            str(getattr(target, "home_zone", "")),
            str(getattr(target, "role", "")),
        )
        weights, method = self._candidate_weights(route, target_id, zone, tm_idx, live_emit, zone_live)
        weights.pop(target_id, None)

        chosen = self._sample_infector(weights, epoch)
        if target_id not in self.generation:
            self.generation[target_id] = chosen["tgt_gen"]
            self.expected_gen[target_id] = chosen["exp_tgt_gen"]
            self.infector_of[target_id] = chosen["infector_id"]
            self.infection_epoch_of[target_id] = epoch

        route_doses = dict(ev.acquired_particles_by_route or {})
        return {
            "epoch": epoch,
            "day": day,
            "hour": hour,
            "infector_id": chosen["infector_id"],
            "infectee_id": target_id,
            "infector_gen": chosen["inf_gen"],
            "infectee_gen": chosen["tgt_gen"],
            "expected_gen": round(chosen["exp_tgt_gen"], 4),
            "infector_infection_epoch": chosen["inf_acq_ep"],
            "generation_interval_epochs": chosen["gen_interval_ep"],
            "infector_is_index": chosen["infector_id"] == self.index_id,
            "frac_from_index": round(chosen["frac_index"], 6),
            "infector_role": chosen["inf_role"],
            "infectee_role": str(getattr(target, "role", "unknown")),
            "infectee_age_band": str(getattr(target, "age_band", "unknown")),
            "infector_emitter_class": chosen["inf_ec"],
            "infector_shed_mult": round(chosen["inf_mult"], 6),
            "infectee_emitter_class": t_ec,
            "infectee_shed_mult": round(t_mult, 6),
            "frac_from_high_emitter": round(chosen["frac_high"], 6),
            "frac_from_low_emitter": round(chosen["frac_low"], 6),
            "route": route,
            "zone": zone,
            "zone_class": zclass,
            "total_dose": float(sum(route_doses.values())) if route_doses else float(ev.dose),
            "dose_droplet": float(route_doses.get("droplet", 0.0)),
            "dose_direct": float(route_doses.get("direct_contact", 0.0)),
            "dose_hvac": float(route_doses.get("hvac_airborne", 0.0)),
            "dose_fomite": float(route_doses.get("fomite", 0.0)),
            "candidate_sources": chosen["n_candidates"],
            "attribution_method": method,
        }

    def _sample_infector(self, weights: dict[int, float], epoch: int) -> dict[str, Any]:
        if not weights:
            return {
                "infector_id": -1, "inf_role": "unresolved", "inf_ec": "unresolved",
                "inf_mult": 0.0, "inf_gen": -1, "tgt_gen": -1, "inf_acq_ep": -999,
                "gen_interval_ep": -1, "frac_index": 0.0, "frac_high": 0.0,
                "frac_low": 0.0, "exp_tgt_gen": -1.0, "n_candidates": 0,
            }
        sids = sorted(weights.keys())
        w_arr = np.array([weights[s] for s in sids], dtype=float)
        w_sum = float(w_arr.sum())
        infector_id = int(sids[int(self.shadow_rng.choice(len(sids), p=w_arr / w_sum))])
        inf_gen = int(self.generation.get(infector_id, -1))
        inf_acq = self.infection_epoch_of.get(infector_id)
        return {
            "infector_id": infector_id,
            "inf_role": str(getattr(self.agent_by_id.get(infector_id), "role", "unknown")),
            "inf_ec": self.emitter_class.get(infector_id, "unknown"),
            "inf_mult": float(self.shed_mult.get(infector_id, 0.0)),
            "inf_gen": inf_gen,
            "tgt_gen": inf_gen + 1 if inf_gen >= 0 else -1,
            "inf_acq_ep": -999 if inf_acq is None else int(inf_acq),
            "gen_interval_ep": (epoch - inf_acq) if inf_acq is not None else -1,
            "frac_index": float(weights.get(self.index_id, 0.0) / w_sum),
            "frac_high": float(sum(weights[s] for s in sids if self.emitter_class.get(s) == "high") / w_sum),
            "frac_low": float(sum(weights[s] for s in sids if self.emitter_class.get(s) == "low") / w_sum),
            "exp_tgt_gen": float(sum(weights[s] * self.expected_gen.get(s, 0.0) for s in sids) / w_sum) + 1.0,
            "n_candidates": len(sids),
        }

    def observe(self, sim: ShipSimulation, work: Any) -> None:
        epoch = int(work.epoch)
        day = int(self.clock.day_index(epoch))
        ep_per_day = int(round(self.clock.epochs_per_day))
        hour = epoch % ep_per_day if ep_per_day > 0 else 0

        live_emit, zone_live, n_high, n_low = self._collect_live_shedders(sim)
        self._update_carryover(zone_live)

        trace_cutoff = int(round(self.clock.epochs_for_days(5.0))) + 4
        if epoch <= trace_cutoff and self.index_id in self.agent_by_id:
            idx_a = self.agent_by_id[self.index_id]
            loc = str(getattr(idx_a, "current_location", ""))
            self.index_trace.append({
                "epoch": epoch,
                "day": day,
                "hour": hour,
                "location": loc,
                "zone_class": classify_zone(
                    loc, self.zone_types,
                    str(getattr(idx_a, "home_zone", "")),
                    str(getattr(idx_a, "role", "")),
                ),
                "is_ashore": loc == "Ashore",
                "live_emission": live_emit.get(self.index_id, 0.0),
                "emitter_class": self.emitter_class.get(self.index_id, "unknown"),
                "is_infected": bool(idx_a.is_infected),
            })

        tx_events = work.tx_events or ()
        tm_idx = self._index_tracing_matrix(work.tracing_matrix) if tx_events else {}
        n_new = 0
        for ev in tx_events:
            if PATHOGEN_ID not in str(ev.pathway):
                continue
            self.edges.append(self._attribute_event(ev, epoch, day, hour, tm_idx, live_emit, zone_live))
            n_new += 1

        self.epoch_series.append({
            "epoch": epoch,
            "day": day,
            "new_tx": n_new,
            "active_shedders": n_high + n_low,
            "active_high_shedders": n_high,
            "active_low_shedders": n_low,
        })

    def _bucket_stats(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        if not rows:
            return {"n": 0}
        gen_counts = Counter(e["infectee_gen"] for e in rows)
        return {
            "n": len(rows),
            "gen1_realized": gen_counts.get(1, 0),
            "gen2_realized": gen_counts.get(2, 0),
            "gen3_realized": gen_counts.get(3, 0),
            "gen4plus_realized": sum(v for k, v in gen_counts.items() if k >= 4),
            "gen_unresolved": gen_counts.get(-1, 0),
            "gen_hist": {str(k): v for k, v in sorted(gen_counts.items())},
            "expected_from_index": round(sum(e["frac_from_index"] for e in rows), 3),
            "expected_from_high_emitter": round(sum(e["frac_from_high_emitter"] for e in rows), 3),
            "expected_from_low_emitter": round(sum(e["frac_from_low_emitter"] for e in rows), 3),
            "by_route": dict(Counter(e["route"] for e in rows)),
            "by_zone_class": dict(Counter(e["zone_class"] for e in rows)),
            "by_infector_emitter_class": dict(Counter(e["infector_emitter_class"] for e in rows)),
            "by_attribution_method": dict(Counter(e["attribution_method"] for e in rows)),
        }

    def summarize(self, elapsed_s: float) -> dict[str, Any]:
        pre_cutoff = int(round(self.clock.epochs_for_days(5.0)))
        pre_d5 = [e for e in self.edges if e["epoch"] < pre_cutoff]
        d5_15 = [e for e in self.edges if e["epoch"] >= pre_cutoff]
        kag_ashore_eps = [r["epoch"] for r in self.index_trace if r["day"] == 2 and r["is_ashore"]]
        return {
            "seed": self.seed,
            "theta": self.theta,
            "elapsed_seconds": round(elapsed_s, 2),
            "index": self.index_meta,
            "kagoshima": {
                "index_ashore_epochs": kag_ashore_eps,
                "index_went_ashore": bool(kag_ashore_eps),
            },
            "first_tx_epoch": self.edges[0]["epoch"] if self.edges else None,
            "total_tx_days_0_15": len(self.edges),
            "pre_day5_tx": len(pre_d5),
            "pre_day5_share_of_d0_15": round(len(pre_d5) / len(self.edges), 6) if self.edges else 0.0,
            "pre_day5": self._bucket_stats(pre_d5),
            "days_5_15": self._bucket_stats(d5_15),
            "days_0_15": self._bucket_stats(self.edges),
        }


def run_cell(
    design: dict[str, Any],
    arm_id: str,
    seed: int,
    theta: float,
    num_epochs: int,
    zone_types: dict[str, str],
    out_dir: str,
) -> dict[str, Any]:
    matches = [
        c for c in enumerate_cells(design)
        if c.arm_id == arm_id and int(c.seed) == int(seed) and abs(float(c.theta) - float(theta)) < 1.0
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected 1 cell for arm={arm_id} seed={seed} theta={theta}, got {len(matches)}")
    raw = prepare_cell_run_spec(design, matches[0], num_epochs=num_epochs, repo_root=str(REPO_ROOT))
    spec = PicardRunSpec.from_picard_dict(str(REPO_ROOT), raw)

    t0 = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        sim = ShipSimulation(spec, display=False)
        sim.initialize()
    obs = EdgeAttributionObserver(sim, seed=seed, theta=theta, zone_types=zone_types)
    sim.epoch_observer = obs.observe
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(num_epochs):
            sim.step()
    summary = obs.summarize(time.perf_counter() - t0)

    tag = f"s{int(seed)}_t{int(round(theta))}"
    _write_json(resolve_child_path(out_dir, f"summary_{tag}.json"), summary)
    if obs.edges:
        _write_edges_csv(resolve_child_path(out_dir, f"edges_{tag}.csv"), obs.edges)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Stream-neutral DP-UNION-02 generation-edge replay.")
    parser.add_argument("--design", default="picard_framework/runs/covid_dp_union_02_design.json")
    parser.add_argument("--arm", default="union_niid")
    parser.add_argument("--seeds", default="20200208,20200213,20200302,20200320,20200321")
    parser.add_argument("--thetas", default="1e6,1e7,1e8")
    parser.add_argument("--epochs", type=int, default=384)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    out_dir = _prepare_out_dir(args.out_dir)
    design = load_design(resolve_repo_path(str(REPO_ROOT), args.design))
    zone_types = load_zone_types()
    pieces = [
        (int(sd), float(th))
        for th in args.thetas.split(",")
        for sd in args.seeds.split(",")
    ]
    idx = int(os.environ.get("VMPARALLEL_INSTANCE_INDEX", "0"))
    total = int(os.environ.get("VMPARALLEL_TOTAL_INSTANCES", "1"))
    mine = pieces[idx * len(pieces) // total : (idx + 1) * len(pieces) // total]
    for seed, theta in mine:
        summary = run_cell(design, args.arm, seed, theta, args.epochs, zone_types, out_dir)
        print(json.dumps({
            "seed": summary["seed"],
            "theta": summary["theta"],
            "pre_day5_tx": summary["pre_day5_tx"],
            "total_tx_days_0_15": summary["total_tx_days_0_15"],
            "pre_day5_share": summary["pre_day5_share_of_d0_15"],
            "gen1_pre_d5": summary["pre_day5"].get("gen1_realized", 0),
        }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
