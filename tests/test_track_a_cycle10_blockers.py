"""Track A Cycle 10 quantitative verification suite.

Pins all quantitative exit criteria across:
- ADV-147 (A-3): embarkation immunity & susceptibility-weighted founder draws
- ADV-148 / ADV-127 / ADV-157 (A-4): nested-coverage 3-compartment surface mass
  balance, post-deposition cleaning ordering, rising-edge single-pass metering,
  crew-labor coupling, 100% ADV-127 operational CSV telemetry across all 4
  Regime 1 Norovirus workers, and 0 galley->dining misclassifications
- ADV-145 (A-5): forward-only crusher/scientific-realization-nondegeneracy/v3
- ADV-149 (A-6): PR #1629 variable cabin occupancy wiring across Wave 0 hulls,
  Grade-B hvac_airborne/emesis_aerosol preservation, and audit deliverable.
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

from engines.infection_dynamics_bridge import (
    InfectionStatus,
    KorkinAgent,
)
from engines.initiation import (
    BoardingSpec,
    ExplicitSeed,
    _eligible,
    _host_susceptibility,
    _prevalence_boarding_eligible,
    _seed_pool,
    draw_boarding_cohort,
)
from engines.sim_clock import SimClock
from engines.transmission_core import (
    OUTBREAK_CLEANING_COVERAGE,
    TransmissionCore,
    TransmissionRuntime,
)
from orchestrator_init import (
    _pathogen_uses_genetic_nonsusceptibility,
    _seed_host_susceptibility,
)
from picard_framework.analysis.cabin_occupancy_wiring import (
    EMPIRICAL_DP_VARIABLE_PROFILE,
    LEGACY_FIXED_BERTH_PROFILE,
    apply_cabin_occupancy_wiring,
    realized_cabin_occupancy_witness,
)
from picard_framework.simulation.ship_simulation import ShipSimulation
from tools.diag.instrument_common import materialized_picard_spec
from simulation_utils.launch_gate.tier15_anticheat import (
    audit_parameter_register_integrity,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
NORWALK_PATH = REPO_ROOT / "data/pathogens/norwalk_only.json"

ADV127_COLUMNS: tuple[str, ...] = (
    "n_crew_bridge",
    "crew_duty_exclusion_enabled",
    "crew_duty_exclusion_excluded_hosts",
    "crew_duty_exclusion_food_hosts",
    "crew_duty_exclusion_nonfood_hosts",
    "crew_duty_exclusion_refused_events",
    "crew_duty_exclusion_released_events",
    "crew_duty_exclusion_off_duty_at_end",
    "steward_deliveries_per_steward_day",
    "steward_cleanups_per_steward_day",
    "steward_mlc_load_hours_per_steward_day",
    "steward_mlc_14h_utilization",
    "steward_mlc_14h_exceeded",
)

WAVE0_FLEET_HULLS: tuple[str, ...] = (
    "expedition_cruise_450",
    "classic_cruise_1900",
    "spirit_cruise_3000",
    "mega_cruise_5000",
    "explorer_seas_06",
)


def _load_module(rel_path: str, module_name: str) -> Any:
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


def _norwalk_profile() -> dict[str, Any]:
    raw = json.loads(NORWALK_PATH.read_text(encoding="utf-8"))
    pathogens = raw.get("pathogens", raw)
    if isinstance(pathogens, list):
        for entry in pathogens:
            if isinstance(entry, dict) and entry.get("pathogen_id") == "norwalk_gi":
                return copy.deepcopy(entry)
    if isinstance(pathogens, dict) and "norwalk_gi" in pathogens:
        return copy.deepcopy(pathogens["norwalk_gi"])
    raise KeyError("norwalk_gi profile not found in norwalk_only.json")


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    agent_class: str = "passenger_general",
    home_zone: str = "Cabin_1",
    immune: bool = False,
) -> KorkinAgent:
    return KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=immune,
        home_zone=home_zone,
        dining_zone="Dining_1",
        work_zone="Work_1",
        free_zone="Free_1",
        schedule={},
        agent_class=agent_class,
    )


# ===========================================================================
# Workstream 1: ADV-147 (A-3) — Embarkation Immunity & Founder Susceptibility
# ===========================================================================


class TestADV147EmbarkationSusceptibility:
    def test_no_sterile_fut2_double_counting_default_norwalk(self) -> None:
        profile = _norwalk_profile()
        assert _pathogen_uses_genetic_nonsusceptibility(profile) is True

        rng = np.random.default_rng(14701)
        n_hosts = 4000
        agents: list[KorkinAgent] = []
        for i in range(n_hosts):
            is_legacy_immune = (i % 5 == 0)
            agent = _make_agent(i, immune=is_legacy_immune)
            if is_legacy_immune:
                agent.infection_status = InfectionStatus.IMMUNE
            agents.append(agent)

        engine_stub = SimpleNamespace(agents=agents)
        _seed_host_susceptibility(
            engine_stub,
            {"norwalk_gi": profile},
            rng,
            cfg={},
        )

        # Zero sterile immunity layered on top of FUT2 when no explicit override
        sterile_noro = sum(
            1 for a in agents if a.is_embarkation_immune("norwalk_gi")
        )
        assert sterile_noro == 0

        # Effective mean susceptibility = 0.80 * 1.0 + 0.20 * 0.20 = 0.840
        eff_susc = [
            0.0 if a.is_embarkation_immune("norwalk_gi")
            else _host_susceptibility(a, "norwalk_gi", profile)
            for a in agents
        ]
        mean_susc = float(np.mean(eff_susc))
        assert mean_susc == pytest.approx(0.840, abs=0.015)

    def test_susceptibility_weighted_boarding_founder_nonsecretor_share(self) -> None:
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

        n_trials = 160
        total_founders = 0
        nonsec_founders = 0
        for trial in range(n_trials):
            rng = np.random.default_rng(20000 + trial)
            agents: list[KorkinAgent] = []
            for i in range(400):
                role = "passenger" if i < 300 else "crew"
                a = _make_agent(
                    i,
                    role=role,
                    agent_class="passenger_general" if role == "passenger" else "crew_general",
                    home_zone=f"Zone_{i % 20}",
                )
                is_nonsec = (i % 5 == 0)
                a.secretor_negative_by_pathogen["norwalk_gi"] = is_nonsec
                a.init_pathogen_susceptibility("norwalk_gi", 0.20 if is_nonsec else 1.0)
                a.set_pathogen_embarkation_immunity("norwalk_gi", False)
                agents.append(a)
            draw_boarding_cohort(spec, agents, profile, clock, rng)
            for a in agents:
                if "norwalk_gi" in a.infections:
                    total_founders += 1
                    if a.secretor_negative_by_pathogen.get("norwalk_gi", False):
                        nonsec_founders += 1

        assert total_founders >= 2000
        empirical_share = nonsec_founders / total_founders
        biological_target = (0.20 * 0.20) / (0.80 * 1.0 + 0.20 * 0.20)  # 4.7619%
        # Must land strictly within 1.2x of 4.7619% (vs. old unweighted 20.0%)
        assert empirical_share >= (biological_target / 1.2), (
            f"non-secretor founder share {empirical_share:.4%} below 1.2x band "
            f"around {biological_target:.4%}"
        )
        assert empirical_share <= (biological_target * 1.2), (
            f"non-secretor founder share {empirical_share:.4%} above 1.2x band "
            f"around {biological_target:.4%}"
        )

    def test_pathogen_scoped_immunity_zero_cross_pathogen_bleed(self) -> None:
        profile = _norwalk_profile()
        clock = SimClock(epoch_duration_hours=1.0, mode="hours")
        agent = _make_agent(42, home_zone="Cabin_42", immune=True)
        agent.infection_status = InfectionStatus.IMMUNE
        agent.set_pathogen_embarkation_immunity("norwalk_gi", True)
        agent.set_pathogen_embarkation_immunity("sars_cov2_resp", True)
        assert agent.is_embarkation_immune("norwalk_gi") is True
        assert agent.is_embarkation_immune("sars_cov2_resp") is True

        agent.clear_pathogen_embarkation_immunity("norwalk_gi")
        assert agent.is_embarkation_immune("norwalk_gi") is False
        assert agent.is_embarkation_immune("sars_cov2_resp") is True

        # Re-set norwalk_gi immunity, then board via draw_boarding_cohort -> zero bleed
        agent.set_pathogen_embarkation_immunity("norwalk_gi", True)
        spec = BoardingSpec(
            pathogen_id="norwalk_gi",
            passenger_prevalence=1.0,
            crew_prevalence=0.0,
            never_symptomatic_fraction=0.29,
            presymptomatic_share_of_presenting=0.04,
            age_draw="engine_window",
            rate_mode="prevalence",
            epoch=0,
            symptomatic_stream=False,
        )
        draw_boarding_cohort(spec, [agent], profile, clock, np.random.default_rng(7))
        assert "norwalk_gi" in agent.infections
        assert agent.is_embarkation_immune("norwalk_gi") is False
        assert agent.is_embarkation_immune("sars_cov2_resp") is True
        assert agent.immune is True

    def test_cross_mode_denominator_parity_equals_one(self) -> None:
        agents: list[KorkinAgent] = []
        for i in range(100):
            role = "passenger" if i < 70 else "crew"
            a = _make_agent(
                i,
                role=role,
                agent_class="passenger_general" if role == "passenger" else "crew_general",
                home_zone=f"Cabin_{i}",
            )
            if i % 4 == 0:
                a.set_pathogen_embarkation_immunity("norwalk_gi", True)
            agents.append(a)

        prev_eligible = [
            a.agent_id for a in agents if _prevalence_boarding_eligible(a, "norwalk_gi", "passenger")
        ]
        party_eligible = [
            a.agent_id for a in agents if _eligible(a, "norwalk_gi", "passenger")
        ]
        engine_stub = SimpleNamespace(agents=agents)
        seed_pool = [
            a.agent_id
            for a in _seed_pool(
                ExplicitSeed(
                    pathogen_id="norwalk_gi",
                    count=1,
                    role="passenger",
                    epoch=0,
                    infection_age_days=0.0,
                    dose=None,
                    strain_id=None,
                ),
                engine_stub,
            )
        ]

        assert len(prev_eligible) == 70
        assert prev_eligible == party_eligible
        assert prev_eligible == seed_pool
        parity_party = len(party_eligible) / len(prev_eligible)
        parity_seeds = len(seed_pool) / len(prev_eligible)
        assert parity_party == pytest.approx(1.0)
        assert parity_seeds == pytest.approx(1.0)


# ===========================================================================
# Workstream 2: ADV-148 / ADV-127 / ADV-157 — Disinfection, Telemetry & Zones
# ===========================================================================


class TestADV148DisinfectionAndTelemetry:
    @staticmethod
    def _make_core(
        *,
        hours_per_epoch: float = 1.0,
        cabin_events: float = 1.0,
        public_events: float = 24.0,
        outbreak_cov: float = OUTBREAK_CLEANING_COVERAGE,
    ) -> TransmissionCore:
        return TransmissionCore(
            rng=np.random.default_rng(148),
            pathogen_profiles={"norwalk_gi": {}},
            zone_types={"Cabin_1": "Room", "Lounge_1": "Work"},
            runtime=TransmissionRuntime(
                clock=SimClock(epoch_duration_hours=hours_per_epoch, mode="hours"),
            ),
            cfg={
                "transmission": {
                    "surface_cleaning": {
                        "enabled": True,
                        "routine": {
                            "coverage": 0.37,
                            "log10_reduction": 1.29,
                            "events_per_day": 1.0,
                        },
                        "outbreak_response": {
                            "coverage": outbreak_cov,
                            "log10_reduction": 4.29,
                            "events_per_day": public_events,
                            "by_zone_class": {
                                "cabin": {"events_per_day": cabin_events},
                            },
                        },
                    },
                },
            },
        )

    def test_24_static_outbreak_passes_preserve_refuge_fraction_ge_1_minus_cov(self) -> None:
        cov = 0.58
        core = self._make_core(hours_per_epoch=1.0, public_events=24.0, outbreak_cov=cov)
        core.initialize_zones(["Cabin_1", "Lounge_1"])
        initial_mass = 1.0e8
        core._deposit_surface_mass("norwalk_gi", "Lounge_1", initial_mass)

        for _ in range(24):
            core.set_outbreak_disinfection(4.29)

        surviving = core.surface_pools_by_pathogen["norwalk_gi"]["Lounge_1"]
        surviving_fraction = surviving / initial_mass
        assert core._outbreak_cleaning_event_counts["Lounge_1"] == 24
        assert surviving_fraction >= (1.0 - cov) - 1e-9, (
            f"Refuge eroded to {surviving_fraction:.6f} < {1.0 - cov:.6f}"
        )

    def test_rising_edge_single_pass_no_double_pass(self) -> None:
        core = self._make_core(hours_per_epoch=1.0, cabin_events=1.0, public_events=24.0)
        core.initialize_zones(["Cabin_1", "Lounge_1"])
        core._deposit_surface_mass("norwalk_gi", "Cabin_1", 1.0e7)
        core._deposit_surface_mass("norwalk_gi", "Lounge_1", 1.0e7)

        # Activation epoch: MUST fire exact 1 pass/zone, never 2
        core.set_outbreak_disinfection(4.29)
        assert core._outbreak_cleaning_event_counts["Cabin_1"] == 1
        assert core._outbreak_cleaning_event_counts["Lounge_1"] == 1

    def test_post_deposition_ordering_exposes_same_epoch_fomite(self) -> None:
        core = self._make_core(hours_per_epoch=1.0, public_events=24.0)
        core.initialize_zones(["Cabin_1", "Lounge_1"])

        # Arm deferred (as ShipSimulation does before deposition)
        core.set_outbreak_disinfection(4.29, defer_pass=True)
        assert core._outbreak_cleaning_event_counts.get("Lounge_1", 0) == 0

        # Same-epoch deposition occurs
        deposited = 1.0e7
        core._deposit_surface_mass("norwalk_gi", "Lounge_1", deposited)
        before_pass = core.surface_pools_by_pathogen["norwalk_gi"]["Lounge_1"]
        assert before_pass == pytest.approx(deposited)

        # Post-deposition pass executes on that same epoch
        core._step_outbreak_surface_cleaning()
        after_pass = core.surface_pools_by_pathogen["norwalk_gi"]["Lounge_1"]
        assert core._outbreak_cleaning_event_counts["Lounge_1"] == 1
        assert after_pass < before_pass
        assert after_pass / deposited >= 0.42 - 1e-9

    def test_monotonic_crew_labor_coupling(self) -> None:
        scales = [0.0, 0.25, 0.50, 0.75, 1.0]
        survivors: list[float] = []
        for scale in scales:
            core = self._make_core(hours_per_epoch=1.0, public_events=24.0)
            core.initialize_zones(["Cabin_1", "Lounge_1"])
            core._deposit_surface_mass("norwalk_gi", "Lounge_1", 1.0e7)
            core.cleaning_coverage_scale = scale
            core.set_outbreak_disinfection(4.29)
            survivors.append(core.surface_pools_by_pathogen["norwalk_gi"]["Lounge_1"])

        # Scale 0.0 -> zero removal; strictly decreasing surviving mass as labor grows
        assert survivors[0] == pytest.approx(1.0e7)
        for prev, curr in zip(survivors, survivors[1:]):
            assert curr < prev, f"Non-monotonic labor coupling: {list(zip(scales, survivors))}"

    def test_adv157_galley_zone_class_zero_misclassifications_across_all_hulls(self) -> None:
        layouts = sorted((REPO_ROOT / "data/platforms").glob("*/spatial_layout.json"))
        assert len(layouts) > 0
        misclassified: list[tuple[str, str, str]] = []
        galley_checked = 0
        for lp in layouts:
            # Skip sealed holdout platform directory by name without reading it
            if lp.parent.name == "greg_mortimer":
                continue
            data = json.loads(lp.read_text(encoding="utf-8"))
            zones = data.get("zones", data if isinstance(data, list) else [])
            if isinstance(zones, dict):
                iter_zones = list(zones.items())
            else:
                iter_zones = [
                    (z.get("name") or z.get("id") or "", z)
                    for z in zones
                    if isinstance(z, dict)
                ]
            zone_types_map = {
                zname: str(zmeta.get("type") or zmeta.get("zone_type") or "")
                for zname, zmeta in iter_zones
            }
            zone_funcs_map = {
                zname: str(zmeta.get("function") or zmeta.get("zone_function") or "")
                for zname, zmeta in iter_zones
                if zmeta.get("function") or zmeta.get("zone_function")
            }
            core = TransmissionCore(
                rng=np.random.default_rng(157),
                pathogen_profiles={"norwalk_gi": {}},
                zone_types=zone_types_map,
                runtime=TransmissionRuntime(
                    clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
                ),
            )
            core.zone_functions = zone_funcs_map
            for zname, zmeta in iter_zones:
                zfunc = str(zmeta.get("function") or zmeta.get("zone_function") or "")
                if "galley" in zname.lower() or "galley" in zfunc.lower():
                    galley_checked += 1
                    cls = core._fomite_zone_class(zname)
                    if cls != "galley":
                        misclassified.append((lp.parent.name, zname, cls))
        assert galley_checked > 0
        assert misclassified == [], f"ADV-157 galley misclassifications: {misclassified}"

    def test_adv127_all_four_regime1_workers_emit_complete_telemetry(
        self, tmp_path: Path,
    ) -> None:
        workers = [
            ("campaigns/noro/regime1_exploratory_v1", 0),
            ("campaigns/noro/regime1_post1646_receipt_diagnostic_v1", 0),
            ("campaigns/noro/regime1_option_a_renewal_v1", 63),
            ("campaigns/noro/regime1_option_a_renewal_v2", 63),
        ]
        for rel_dir, idx in workers:
            design = _load_module(f"{rel_dir}/design.py", f"t_adv127_design_{rel_dir.replace('/', '_')}")
            for col in ADV127_COLUMNS:
                assert col in design.WAVE1C_CSV_COLUMNS, f"{rel_dir}/design.py missing {col}"
            cell = _load_module(f"{rel_dir}/cell.py", f"t_adv127_cell_{rel_dir.replace('/', '_')}")
            out_dir = tmp_path / rel_dir.replace("/", "_")
            out_dir.mkdir(parents=True, exist_ok=True)
            json_path, _ = cell.run_cell(idx, out_dir, epochs_override=2)
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            row = payload["row"]
            for col in ADV127_COLUMNS:
                assert col in row, f"{rel_dir}/cell.py runtime row missing {col}"
                assert row[col] is not None, f"{rel_dir}/cell.py returned None for {col}"
            assert int(row["n_crew_bridge"]) >= 0
            assert "crew_duty_exclusion_telemetry" in payload["diagnostics"]
            assert "steward_mlc_load_telemetry" in payload["diagnostics"]


# ===========================================================================
# Workstream 3: ADV-145 (A-5) — nondegeneracy/v3 Contract
# ===========================================================================


class TestADV145NondegeneracyV3:
    def test_v3_separates_sparse_cleared_pigeonhole_collision_and_fails_closed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        cell_mod = _load_module(
            "campaigns/noro/regime1_option_a_renewal_v2/cell.py",
            "t_adv145_v2_cell",
        )
        val_mod = _load_module(
            "campaigns/noro/regime1_option_a_renewal_v2/validate.py",
            "t_adv145_v2_val",
        )
        out_dir = tmp_path / "adv145_v3"
        out_dir.mkdir()

        # Cell 87 (expedition asym_only_founder) draws 1 passenger who lands in
        # STATE_CLEARED (15 < age <= 28 d), giving ever_infected == 0.
        jp, _ = cell_mod.run_cell(87, out_dir, epochs_override=2)
        cell_a = json.loads(jp.read_text(encoding="utf-8"))
        b_a = cell_a["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
        reconc = b_a["cleared_reconciliation"]
        assert reconc["detectable_duration_days"] == pytest.approx(28.0)
        assert reconc["shedding_duration_days"] == pytest.approx(15.0)
        assert reconc["post_shedding_detectable_tail_days"] == pytest.approx(13.0)
        assert (
            reconc["admitted_infectious_total"]
            + reconc["cleared_post_shedding_total"]
            + reconc["screened_out_total"]
        ) == reconc["drawn_total"]
        assert len(b_a["host_draw_witness"]) == reconc["drawn_total"]
        assert isinstance(b_a["host_draws_sha256"], str)
        assert len(b_a["host_draws_sha256"]) == 64

        # Construct a genuinely distinct independent cleared realization with
        # identical aggregate v2 counts & zero outcomes (the v2 pigeonhole class).
        cell_b = copy.deepcopy(cell_a)
        cell_b["row"]["seed"] = int(cell_a["row"]["seed"]) + 101
        cell_b["row"]["run_id"] = f"{cell_a['row']['run_id']}-indep"
        b_b = cell_b["diagnostics"]["initiation_manifest"]["boarding"]["norwalk_gi"]
        b_b["host_draw_witness"][0]["agent_id"] = int(b_a["host_draw_witness"][0]["agent_id"]) + 7
        b_b["host_draw_witness"][0]["infection_age_days"] = 24.125
        b_b["host_draws_sha256"] = "1" * 64

        # Collides under v1 AND v2 (pigeonhole), separates cleanly under v3!
        assert val_mod._base._canonical_scientific_payload(cell_a) == val_mod._base._canonical_scientific_payload(cell_b)
        assert val_mod._base.canonical_scientific_payload_realization_v2(cell_a) == val_mod._base.canonical_scientific_payload_realization_v2(cell_b)
        assert val_mod._base.canonical_scientific_payload_realization_v3(cell_a) != val_mod._base.canonical_scientific_payload_realization_v3(cell_b)

        monkeypatch.setattr(val_mod._base, "validate_cell_payload", lambda *a, **kw: [])
        v3_res = val_mod._base.validate_cells(
            {87: cell_a, 88: cell_b},
            2,
            expected_indexes=(87, 88),
            operational_receipt=True,
            scientific_payload_canonicalizer=val_mod._base.canonical_scientific_payload_realization_v3,
        )
        assert v3_res["valid"] is True, v3_res["errors"]
        assert v3_res["scientific_payload_contract"] == "crusher/scientific-realization-nondegeneracy/v3"

        # Fail-closed check: copy cell_a and mutate ONLY execution identity
        dup = copy.deepcopy(cell_a)
        dup["row"]["seed"] = int(cell_a["row"]["seed"]) + 999
        dup["row"]["run_id"] = f"{cell_a['row']['run_id']}-replayed"
        dup["row"]["wall_clock_s"] = float(cell_a["row"]["wall_clock_s"]) + 5.0
        assert val_mod._base.canonical_scientific_payload_realization_v3(cell_a) == val_mod._base.canonical_scientific_payload_realization_v3(dup)

        dup_res = val_mod._base.validate_cells(
            {87: cell_a, 88: dup},
            2,
            expected_indexes=(87, 88),
            operational_receipt=True,
            scientific_payload_canonicalizer=val_mod._base.canonical_scientific_payload_realization_v3,
        )
        assert dup_res["valid"] is False
        assert "scientific payload hashes are duplicated across cells" in dup_res["errors"]

        # Unknown contract fails closed
        with pytest.raises((ValueError, RuntimeError)):
            val_mod._base.resolve_scientific_payload_canonicalizer(
                "crusher/scientific-realization-nondegeneracy/v999",
            )


# ===========================================================================
# Workstream 4: ADV-149 (A-6) — PR #1629 Occupancy Wiring & Grade-B Invariants
# ===========================================================================


class TestADV149OccupancyAndInvariants:
    @pytest.mark.parametrize("hull_id", WAVE0_FLEET_HULLS)
    def test_pr1629_occupancy_wiring_across_locked_wave0_hulls(
        self, hull_id: str,
    ) -> None:
        cfg_path = REPO_ROOT / "data/platforms" / hull_id / "ship_config.json"
        base_cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        agent_classes = copy.deepcopy(
            base_cfg.get("ship_graph", {}).get("agent_classes")
            or [
                {"class_id": "passenger_general", "role_group": "passenger", "count": 100},
                {"class_id": "crew_bridge", "role_group": "crew", "count": 6},
                {"class_id": "crew_medical", "role_group": "crew", "count": 4},
                {"class_id": "crew_general", "role_group": "crew", "count": 40},
            ],
        )

        # Legacy fixed-berth parity when omitted
        legacy_classes, legacy_meta = apply_cabin_occupancy_wiring(agent_classes)
        assert legacy_classes == agent_classes
        assert legacy_meta["cabin_occupancy_profile"] == LEGACY_FIXED_BERTH_PROFILE
        assert legacy_meta["variable_occupancy_enabled"] is False

        # PR #1629 variable occupancy wiring
        var_classes, var_meta = apply_cabin_occupancy_wiring(
            agent_classes,
            occupancy_profile=EMPIRICAL_DP_VARIABLE_PROFILE,
        )
        assert var_meta["cabin_occupancy_profile"] == EMPIRICAL_DP_VARIABLE_PROFILE
        assert var_meta["variable_occupancy_enabled"] is True
        for cls in var_classes:
            cid = str(cls.get("class_id") or cls.get("name") or "")
            rg = str(cls.get("role_group") or "")
            if rg == "passenger":
                assert cls["cabin_occupancy_distribution"]["2"] == pytest.approx(0.89702248)
            elif rg == "crew" and cid in ("crew_bridge", "crew_medical"):
                assert cls["cabin_occupancy_distribution"] == {"1": 1.0}
            elif rg == "crew":
                assert cls["cabin_occupancy_distribution"]["2"] == pytest.approx(0.76163894)

    def test_pr1629_live_sim_wiring_zero_solo_minor_cabins(self, tmp_path: Path) -> None:
        design_mod = _load_module(
            "campaigns/noro/regime1_option_a_renewal_v2/design.py",
            "t_adv149_v2_design",
        )
        cell_mod = _load_module(
            "campaigns/noro/regime1_option_a_renewal_v2/cell.py",
            "t_adv149_v2_cell",
        )
        out_dir = tmp_path / "occ_live"
        out_dir.mkdir()
        cell = copy.deepcopy(design_mod.MATRIX[35])
        spec = cell_mod.build_spec(
            cell,
            out_dir / "line_list.json",
            epochs_override=2,
            occupancy_profile=EMPIRICAL_DP_VARIABLE_PROFILE,
        )
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            occ = realized_cabin_occupancy_witness(sim)
        assert occ["variable_occupancy_declared"] is True
        assert occ["solo_minor_cabins_total"] == 0
        assert occ["passenger"]["n_cabins"] > 0
        assert occ["crew"]["n_cabins"] > 0

    def test_grade_b_route_efficiencies_and_register_integrity_preserved(self) -> None:
        profile = _norwalk_profile()
        rem = profile["route_efficiency_multipliers"]
        assert rem["hvac_airborne"] == pytest.approx(0.20)
        assert rem["emesis_aerosol"] == pytest.approx(0.20)
        assert rem["fomite"] == pytest.approx(1.0)

        chk = audit_parameter_register_integrity(REPO_ROOT)
        assert chk.passed, f"Parameter register integrity failed: {chk}"
        assert (REPO_ROOT / "docs/ledger/NORO-REGIME1-NONDEGENERACY-REALIZATION-V3-01.md").stat().st_size > 0
        assert (REPO_ROOT / "docs/norovirus/ADV149_FOMITE_EMESIS_AEROSOL_AUDIT.md").stat().st_size > 0
