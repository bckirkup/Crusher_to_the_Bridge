"""Cycle 11 Wave A Track A zero-sim gate tests (ADV-161, ADV-164, ADV-165).

Covers:
- ADV-161 (ADV-148): float64 unity-refuge elimination across pooled,
  per-surface, item-instance, and split-flow ODE surface disinfection paths.
- ADV-164 (ADV-147): _host_draw_record secretor_negative_by_pathogen lookup
  and susceptibility-weighted host selection on party & explicit_seeds.
- ADV-165 (ADV-149): locked MLC 2006 crew berthing preservation across all 5
  Norovirus cruise hulls under variable passenger cabin occupancy.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from engines.fomite_surfaces import (
    ItemInstanceFomiteState,
    PerSurfaceConfig,
    PerSurfaceFomiteState,
    UnitInventory,
)
from engines.infection_dynamics_bridge import KorkinAgent
from engines.initiation import (
    BoardingParty,
    BoardingSpec,
    apply_explicit_seeds,
    draw_boarding_cohort,
    resolve_initiation_plan,
)
from engines.sim_clock import SimClock
from engines.transmission_core import (
    SURFACE_COMPARTMENT_UNCLEANED_REFUGE,
    TransmissionCore,
    TransmissionRuntime,
)
from picard_framework.analysis.cabin_occupancy_wiring import (
    EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE,
    EMPIRICAL_DP_VARIABLE_PROFILE,
    apply_cabin_occupancy_wiring,
    realized_cabin_occupancy_witness,
)
from picard_framework.simulation.ship_simulation import ShipSimulation
from tools.diag.instrument_common import materialized_picard_spec

REPO_ROOT = Path(__file__).resolve().parents[1]
NORWALK_PATH = REPO_ROOT / "data" / "pathogens" / "norwalk_only.json"

# ADV-160 attribution: the locked means are class-mix-weighted geometric
# expectations. Reconciling crew_medical from 16.67% to 25/1045 = 2.392% of
# crew reduces the share of class-pinned two-person medical cabins, moving the
# affected means from 2.700/2.533 to the values below. They are strict change
# detectors for the current shipped class mix, not fitted simulation goldens.
LOCKED_NORO_HULL_CREW_MEANS: dict[str, float] = {
    "expedition_cruise_450": 2.167,
    "classic_cruise_1900": 2.843,
    "spirit_cruise_3000": 2.676,
    "explorer_seas_06": 2.676,
    "mega_cruise_5000": 2.676,
}


def _norwalk_profile() -> dict[str, Any]:
    raw = json.loads(NORWALK_PATH.read_text(encoding="utf-8"))
    pathogens = raw.get("pathogens", raw)
    if isinstance(pathogens, list):
        for entry in pathogens:
            if isinstance(entry, dict) and entry.get("pathogen_id") == "norwalk_gi":
                return copy.deepcopy(entry)
    if isinstance(pathogens, dict) and "norwalk_gi" in pathogens:
        return copy.deepcopy(pathogens["norwalk_gi"])
    raise KeyError("norwalk_gi profile not found")


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    home_zone: str = "Cabin_1",
) -> KorkinAgent:
    return KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home_zone,
        dining_zone="Dining_1",
        work_zone="Work_1",
        free_zone="Free_1",
        schedule={},
        agent_class="passenger_general" if role == "passenger" else "crew_general",
    )


def _load_campaign_module(rel_path: str, module_name: str) -> Any:
    path = REPO_ROOT / rel_path
    campaign_dir = str(path.parent)
    saved_path = list(sys.path)
    saved_mods = {
        k: sys.modules.pop(k)
        for k in ("design", "cell", "validate", "_runtime", "execution_evidence")
        if k in sys.modules
    }
    try:
        sys.path.insert(0, campaign_dir)
        spec = importlib.util.spec_from_file_location(module_name, str(path))
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for k in ("design", "cell", "validate", "_runtime", "execution_evidence"):
            sys.modules.pop(k, None)
        sys.modules.update(saved_mods)


def _make_unity_core(*, per_surface: bool = False) -> TransmissionCore:
    tx_cfg: dict[str, Any] = {
        "surface_cleaning": {
            "enabled": True,
            "routine": {
                "coverage": 1.0,
                "log10_reduction": 1.29,
                "events_per_day": 24.0,
            },
            "outbreak_response": {
                "coverage": 1.0,
                "log10_reduction": 4.29,
                "events_per_day": 24.0,
            },
        },
        "diagnostic_ablations": {
            "non_operating_unity_disinfection_zero_refuge": True,
        },
    }
    if per_surface:
        tx_cfg["fomite_surface_representation"] = "per_surface"
    return TransmissionCore(
        rng=np.random.default_rng(161),
        pathogen_profiles={"norwalk_gi": {}},
        zone_types={"Lounge_1": "Work", "Cabin_1": "Room"},
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        ),
        cfg={"transmission": tx_cfg},
    )


class TestADV161Float64UnityRefuge:
    def test_nested_disinfection_factors_unity_boundary_kills_refuge(self) -> None:
        k = 10.0 ** -4.29
        clean_f, extra_f, refuge_f = TransmissionCore._nested_disinfection_factors_3comp(
            routine_coverage=1.0,
            nominal_outbreak_coverage=1.0,
            coverage=1.0,
            kill_multiplier=k,
        )
        assert clean_f == pytest.approx(k, rel=0.0, abs=0.0)
        assert extra_f == pytest.approx(k, rel=0.0, abs=0.0)
        assert refuge_f == pytest.approx(k, rel=0.0, abs=0.0)

        # Also check partial routine + unity outbreak coverage (w_u == 0.0)
        c2, e2, r2 = TransmissionCore._nested_disinfection_factors_3comp(
            routine_coverage=0.37,
            nominal_outbreak_coverage=1.0,
            coverage=1.0,
            kill_multiplier=k,
        )
        assert c2 == pytest.approx(k, rel=0.0, abs=0.0)
        assert e2 == pytest.approx(k, rel=0.0, abs=0.0)
        assert r2 == pytest.approx(k, rel=0.0, abs=0.0)

    @pytest.mark.parametrize("per_surface", [False, True])
    def test_24_pass_unity_stress_zero_refuge_mass(self, per_surface: bool) -> None:
        core = _make_unity_core(per_surface=per_surface)
        core.initialize_zones(["Lounge_1", "Cabin_1"])
        core._deposit_surface_mass("norwalk_gi", "Lounge_1", 1.0e12)

        # 24 routine passes at log10_reduction=1.29 + 4 outbreak 4-log passes
        for _ in range(24):
            core._routine_cleaning_event("Lounge_1")
            _, _, m_ref = core._surface_key_compartment_masses("norwalk_gi", "Lounge_1")
            assert m_ref == 0.0
        for _ in range(4):
            core.set_outbreak_disinfection(4.0)
            _, _, m_ref = core._surface_key_compartment_masses("norwalk_gi", "Lounge_1")
            assert m_ref == 0.0

        # Re-deposit at unity and confirm zero refuge in compartment shares
        core._deposit_surface_mass("norwalk_gi", "Lounge_1", 1.0e9)
        shares = core._surface_unit_compartment_shares("norwalk_gi", "Lounge_1")
        assert shares[SURFACE_COMPARTMENT_UNCLEANED_REFUGE] == 0.0

    def test_per_surface_and_item_instance_24_pass_unity_stress(self) -> None:
        inv = UnitInventory(
            zone_class="public",
            counts={"table": 4.0, "handle": 2.0},
            area_each_m2={"table": 0.8, "handle": 0.05},
            total_area_m2=3.3,
            touch_share={"table": 0.65, "handle": 0.35},
            coverage={"table": 1.0, "handle": 1.0},
            mean_coverage=1.0,
        )
        cfg = PerSurfaceConfig(representation="per_surface")
        state = PerSurfaceFomiteState(cfg)
        state.deposit("Lounge_1", "norwalk_gi", 1.0e11, inv, outbreak_coverage=1.0)
        mult = 10.0 ** -1.29
        for _ in range(28):
            state.routine_clean("Lounge_1", "norwalk_gi", mult)
            for item_class in inv.counts:
                key = ("Lounge_1", "norwalk_gi", item_class)
                ref = state.mass.get(key, 0.0) - state.cleanable.get(key, 0.0) - state.outbreak_extra.get(key, 0.0)
                assert ref <= 0.0

        # Consume + flow update at unity must never manufacture refuge
        state.deposit("Lounge_1", "norwalk_gi", 5.0e8, inv, outbreak_coverage=1.0)
        state.consume("Lounge_1", "norwalk_gi", {"table": 1.2345e7, "handle": 9.8765e6})
        state.apply_flow_update(
            "Lounge_1",
            "norwalk_gi",
            {"table": (1.0e8, 1.37e8), "handle": (5.0e7, 2.13e7)},
            inv,
            outbreak_coverage=1.0,
        )
        for item_class in inv.counts:
            key = ("Lounge_1", "norwalk_gi", item_class)
            ref = state.mass.get(key, 0.0) - state.cleanable.get(key, 0.0) - state.outbreak_extra.get(key, 0.0)
            assert ref == 0.0

        # ItemInstanceFomiteState unity stress
        inst_cfg = PerSurfaceConfig(representation="item_instances")
        inst = ItemInstanceFomiteState(inst_cfg)
        inst.deposit_instances(
            "Lounge_1", "norwalk_gi", 1.0e10, inv, 12.0, np.random.default_rng(7),
            outbreak_coverage=1.0,
        )
        for _ in range(24):
            inst.routine_clean("Lounge_1", "norwalk_gi", mult)
        assert inst.total("Lounge_1", "norwalk_gi") - inst.cleanable_total("Lounge_1", "norwalk_gi") <= 0.0

    def test_split_flow_ode_at_unity_zero_refuge_mass_and_dose_weight(self) -> None:
        core = _make_unity_core(per_surface=False)
        core.initialize_zones(["Lounge_1"])
        core._deposit_surface_mass("norwalk_gi", "Lounge_1", 1.0e8)
        core.set_outbreak_disinfection(4.0, defer_pass=True)

        ode_units, ode_surface0, ode_dep, ode_pick, ode_rem, split_keys = (
            core._prepare_outbreak_split_flow(
                "norwalk_gi",
                ["Lounge_1"],
                {"Lounge_1": 1.0e8},
                {(1, "Lounge_1"): 1.0e5},
                {(2, "Lounge_1"): 0.25},
            )
        )
        ckey, rkey = split_keys["Lounge_1"]
        assert ckey in ode_units
        assert rkey in ode_units
        assert ode_surface0[ckey] == pytest.approx(1.0e8, rel=0.0, abs=0.0)
        assert ode_surface0[rkey] == 0.0
        assert ode_dep[(1, rkey)] == 0.0
        assert ode_rem[rkey] == pytest.approx(ode_rem[ckey], rel=0.0, abs=0.0)

        shares_by_agent = core._compute_flow_pickup_compartment_shares(
            "norwalk_gi",
            ode_pick,
            ode_surface0,
            {ckey: 1.0e6, rkey: 0.0},
            split_keys,
        )
        assert shares_by_agent[2][SURFACE_COMPARTMENT_UNCLEANED_REFUGE] == 0.0


class TestADV164HostDrawWitnessAndSusceptibilityWeighting:
    def test_host_draw_record_reports_susceptibility_weighted_nonsecretor_share(self) -> None:
        profile = _norwalk_profile()
        clock = SimClock(epoch_duration_hours=1.0, mode="hours")
        spec = BoardingSpec(
            pathogen_id="norwalk_gi",
            passenger_prevalence=0.05,
            crew_prevalence=0.05,
            never_symptomatic_fraction=0.29,
            presymptomatic_share_of_presenting=0.04,
            age_draw="engine_window",
            rate_mode="prevalence",
            epoch=0,
            symptomatic_stream=False,
        )

        total_records = 0
        witness_nonsec = 0
        for trial in range(120):
            rng = np.random.default_rng(16400 + trial)
            agents: list[KorkinAgent] = []
            for i in range(400):
                role = "passenger" if i < 300 else "crew"
                a = _make_agent(i, role=role, home_zone=f"Cabin_{i % 20}")
                is_nonsec = (i % 5 == 0)
                a.secretor_negative_by_pathogen["norwalk_gi"] = is_nonsec
                a.init_pathogen_susceptibility("norwalk_gi", 0.20 if is_nonsec else 1.0)
                a.set_pathogen_embarkation_immunity("norwalk_gi", False)
                agents.append(a)
            report = draw_boarding_cohort(spec, agents, profile, clock, rng)
            for rec in report.host_draw_witness:
                total_records += 1
                if rec["secretor_negative"]:
                    witness_nonsec += 1

        assert total_records >= 1500
        share = witness_nonsec / total_records
        target = (0.20 * 0.20) / (0.80 * 1.0 + 0.20 * 0.20)  # 4.7619%
        assert share > 0.0
        assert share == pytest.approx(target, abs=0.012)

    def test_party_and_explicit_seeds_weight_by_susceptibility(self) -> None:
        profile = _norwalk_profile()
        clock = SimClock(epoch_duration_hours=1.0, mode="hours")
        party_spec = BoardingSpec(
            pathogen_id="norwalk_gi",
            passenger_prevalence=0.0,
            crew_prevalence=0.0,
            never_symptomatic_fraction=0.29,
            presymptomatic_share_of_presenting=0.04,
            age_draw="engine_window",
            rate_mode="prevalence",
            epoch=0,
            symptomatic_stream=False,
            party=BoardingParty(probability=1.0, size=3, role="passenger"),
        )
        seed_plan = resolve_initiation_plan(
            {
                "initiation": {
                    "explicit_seeds": [
                        {
                            "pathogen": "norwalk_gi",
                            "count": 4,
                            "role": "passenger",
                            "epoch": 0,
                        },
                    ],
                },
            },
            {"norwalk_gi": profile},
        )

        party_drawn = 0
        party_nonsec = 0
        seed_drawn = 0
        seed_nonsec = 0
        for trial in range(180):
            rng_p = np.random.default_rng(26400 + trial)
            agents_p = []
            for i in range(200):
                a = _make_agent(i, role="passenger", home_zone=f"Cabin_{i // 4}")
                is_nonsec = (i % 5 == 0)
                a.secretor_negative_by_pathogen["norwalk_gi"] = is_nonsec
                a.init_pathogen_susceptibility("norwalk_gi", 0.20 if is_nonsec else 1.0)
                a.set_pathogen_embarkation_immunity("norwalk_gi", False)
                agents_p.append(a)
            rep = draw_boarding_cohort(party_spec, agents_p, profile, clock, rng_p)
            for rec in rep.host_draw_witness:
                party_drawn += 1
                if rec["secretor_negative"]:
                    party_nonsec += 1

            rng_s = np.random.default_rng(36400 + trial)
            agents_s = []
            for i in range(200):
                a = _make_agent(i, role="passenger", home_zone=f"Cabin_{i // 4}")
                is_nonsec = (i % 5 == 0)
                a.secretor_negative_by_pathogen["norwalk_gi"] = is_nonsec
                a.init_pathogen_susceptibility("norwalk_gi", 0.20 if is_nonsec else 1.0)
                a.set_pathogen_embarkation_immunity("norwalk_gi", False)
                agents_s.append(a)
            engine_stub = SimpleNamespace(agents=agents_s, clock=clock)
            seed_recs = apply_explicit_seeds(
                seed_plan, engine_stub, 0, rng_s, {"norwalk_gi": profile},
            )
            assert seed_recs[0]["susceptibility_weighted"] is True
            seed_drawn += int(seed_recs[0]["seeded"])
            seed_nonsec += int(seed_recs[0]["secretor_negative_count"])

        target = (0.20 * 0.20) / (0.80 * 1.0 + 0.20 * 0.20)
        assert party_drawn >= 500
        assert seed_drawn >= 700
        assert (party_nonsec / party_drawn) == pytest.approx(target, abs=0.025)
        assert (seed_nonsec / seed_drawn) == pytest.approx(target, abs=0.025)


class TestADV165LockedMLC2006CrewBerthing:
    def test_locked_crew_profile_and_completed_campaign_immutability(self) -> None:
        # Completed pinned campaigns must keep their historical profile intact
        # rather than mutating executed records in place; successor campaigns
        # opt into EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE.
        v3_design = _load_campaign_module(
            "campaigns/noro/regime1_prec11_v3_v1/design.py",
            "t_adv165_v3_design",
        )
        ab_design = _load_campaign_module(
            "campaigns/noro/regime1_prec11_v3_ablation_v1/design.py",
            "t_adv165_ab_design",
        )
        assert v3_design.CABIN_OCCUPANCY_PROFILE == EMPIRICAL_DP_VARIABLE_PROFILE
        assert ab_design.CABIN_OCCUPANCY_PROFILE == EMPIRICAL_DP_VARIABLE_PROFILE

        sample_classes = [
            {"class_id": "passenger_general", "role_group": "passenger", "count": 100},
            {"class_id": "crew_bridge", "role_group": "crew", "count": 5},
            {"class_id": "crew_general", "role_group": "crew", "count": 40},
        ]
        wired_profile, meta_profile = apply_cabin_occupancy_wiring(
            sample_classes,
            occupancy_profile=EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE,
        )
        assert meta_profile["cabin_occupancy_profile"] == EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE
        assert meta_profile["crew_berthing_preserved_from_hull"] is True
        assert meta_profile["non_officer_crew_occupancy_distribution"] is None
        for cls in wired_profile:
            if cls["role_group"] == "crew":
                assert "cabin_occupancy_distribution" not in cls
            else:
                assert "cabin_occupancy_distribution" in cls

        wired_flag, meta_flag = apply_cabin_occupancy_wiring(
            sample_classes,
            occupancy_profile=EMPIRICAL_DP_VARIABLE_PROFILE,
            preserve_locked_crew_berthing=True,
        )
        assert meta_flag["crew_berthing_preserved_from_hull"] is True
        for cls in wired_flag:
            if cls["role_group"] == "crew":
                assert "cabin_occupancy_distribution" not in cls
            else:
                assert "cabin_occupancy_distribution" in cls

    @pytest.mark.parametrize(
        ("hull_id", "locked_mean"),
        list(LOCKED_NORO_HULL_CREW_MEANS.items()),
    )
    def test_zero_epoch_crew_berthing_audit_across_5_noro_hulls(
        self,
        tmp_path: Path,
        hull_id: str,
        locked_mean: float,
    ) -> None:
        v3_design = _load_campaign_module(
            "campaigns/noro/regime1_prec11_v3_v1/design.py",
            "t_adv165_audit_design",
        )
        v3_cell = _load_campaign_module(
            "campaigns/noro/regime1_prec11_v3_v1/cell.py",
            "t_adv165_audit_cell",
        )
        cell = next(
            copy.deepcopy(c)
            for c in v3_design.MATRIX
            if c["hull"]["platform_id"] == hull_id
        )
        spec = v3_cell.build_spec(
            cell,
            tmp_path / f"{hull_id}_line_list.json",
            epochs_override=1,
            occupancy_profile=EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE,
        )
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            occ = realized_cabin_occupancy_witness(sim)

        assert occ["variable_occupancy_declared"] is True
        assert occ["solo_minor_cabins_total"] == 0
        realized_crew_mean = float(occ["crew"]["person_weighted_mean_cabin_size"])
        assert abs(realized_crew_mean - locked_mean) <= 0.10, (
            f"{hull_id}: realized crew cabin mean {realized_crew_mean:.4f} "
            f"diverged from locked MLC 2006 mean {locked_mean:.3f}"
        )
