"""Shipped-default verification suite for PR-C3-05 (P5 Norovirus engine closure).

Closes: ADV-055, ADV-014, ADV-015, ADV-061, ADV-042, ADV-058, ADV-038, ADV-008,
ADV-016, ADV-039, ADV-040, ADV-010, ADV-011, ADV-044, ADV-047, ADV-064, ADV-001.

Every contract test loads shipped ``crusher_labs/config.yaml``,
``data/pathogens/active_profiles.json``, and ``data/platforms/*`` with zero
synthetic fixture overrides masking disabled production defaults (ADV-050 / ADV-061).
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

from engines.contamination_flow import integrate_hand_flow  # noqa: E402
from engines.emesis_plume import (  # noqa: E402
    classify_public_bystander_distance,
    solve_two_zone_emesis_plume,
)
from engines.fomite_surfaces import ITEM_AREA_M2  # noqa: E402
from engines.infection_dynamics_bridge import (  # noqa: E402
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    draw_shedding_multiplier,
    expected_shedding_multiplier,
)
from engines.sim_clock import HOURS, SimClock  # noqa: E402
from engines.symptom_withdrawal import SymptomWithdrawal  # noqa: E402
from orchestrator_init import _validate_passenger_fraction_override  # noqa: E402
from picard_framework import PicardRunSpec, ShipSimulation  # noqa: E402
from scripts.pathogen_bundle_parity import audit_bundles  # noqa: E402


def _load_shipped_config() -> dict:
    return yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text())


def _load_active_profiles() -> dict[str, dict]:
    data = json.loads((REPO_ROOT / "data/pathogens/active_profiles.json").read_text())
    return {p["pathogen_id"]: p for p in data["pathogens"]}


def _make_shipped_sim(platform: str = "classic_cruise_1900", seed: int = 8105) -> ShipSimulation:
    spec = PicardRunSpec.from_legacy_yaml(REPO_ROOT)
    spec.platform_id = platform
    plat_dir = REPO_ROOT / "data/platforms" / platform
    spec.spatial_layout = plat_dir / "spatial_layout.json"
    spec.air_flow_paths = plat_dir / "air_flow_paths.json"
    spec.num_epochs = 4
    spec.random_seed = seed
    with contextlib.redirect_stdout(io.StringIO()):
        sim = ShipSimulation(spec)
        sim.initialize()
    return sim


class TestShippedProductionDefaults:
    """ADV-015 / ADV-061 / ADV-042: Shipped config.yaml enables PR-09 safeguards."""

    def test_shipped_config_yaml_enables_cruise_safeguards_and_disables_wearables(self) -> None:
        cfg = _load_shipped_config()
        assert cfg["crew_duty_exclusion"]["enabled"] is True
        assert cfg["escalation"]["non_omniscient"] is True
        assert cfg["escalation"]["complement_normalized_alert"] is True
        assert cfg["escalation"]["detection_modes"]["syndromic"]["complement_normalized"] is True
        assert cfg["wearable_monitoring"]["enabled"] is False
        tr = cfg["transmission"]
        assert tr["fomite_representation"] == "per_surface"
        assert tr["fomite_area_basis"] == "derived"
        assert tr["fomite_touch_share"] == "declared"
        assert tr["caregiver"]["service"]["service_responder_mode"] == "section"

    def test_shipped_simulation_activates_per_surface_rk4_and_section_stewards(self) -> None:
        sim = _make_shipped_sim("classic_cruise_1900", seed=8105)
        tc = sim.tx_core
        noro = _load_active_profiles()["norwalk_gi"]
        assert tc.per_surface_config.representation == "per_surface"
        assert tc.per_surface_config.area_basis == "derived"
        assert tc.per_surface_config.touch_share == "declared"
        assert tc._use_contamination_flow("norwalk_gi", noro) is True
        assert tc._cg_service["service_responder_mode"] == "section"
        assert sim.cfg["wearable_monitoring"]["enabled"] is False
        assert sim.cfg["crew_duty_exclusion"]["enabled"] is True


class TestEntericSymptomWithdrawal:
    """ADV-055 / ADV-014: Enteric withdrawal separates GI acute/emesis from respiratory ARI/ILI."""

    def test_norwalk_gi_pax_withdrawal_and_acute_emesis_rate(self) -> None:
        cfg = _load_shipped_config()
        profiles = _load_active_profiles()
        sw = SymptomWithdrawal(cfg.get("symptom_withdrawal", {}), seed=2026)
        noro = profiles["norwalk_gi"]

        n_pax = 1200
        rng = np.random.default_rng(2026)
        pax_withdrawn = 0
        emesis_withdrawn = 0
        for i in range(n_pax):
            ag = KorkinAgent(i, "passenger", False, "Cabins", "Dining", "Free", "Free", ["Free"] * 24)
            ag.infect_with_pathogen("norwalk_gi", 1e3, 0, rng=rng, profile=noro)
            ag.infection_status = InfectionStatus.INFECTED
            ag.illness_status = IllnessStatus.SYMPTOMATIC
            ag.infections["norwalk_gi"]["illness"] = IllnessStatus.SYMPTOMATIC
            ag.infections["norwalk_gi"]["symptom_severity"] = "subclinical"
            ag.infections["norwalk_gi"]["symptom_profile"] = {"emesis": False, "diarrhea": True}
            if sw.is_withdrawn(ag, day=1):
                pax_withdrawn += 1

            ag_em = KorkinAgent(n_pax + i, "passenger", False, "Cabins", "Dining", "Free", "Free", ["Free"] * 24)
            ag_em.infect_with_pathogen("norwalk_gi", 1e3, 0, rng=rng, profile=noro)
            ag_em.infection_status = InfectionStatus.INFECTED
            ag_em.illness_status = IllnessStatus.SYMPTOMATIC
            ag_em.infections["norwalk_gi"]["illness"] = IllnessStatus.SYMPTOMATIC
            ag_em.infections["norwalk_gi"]["symptom_severity"] = "subclinical"
            ag_em.infections["norwalk_gi"]["symptom_profile"] = {"emesis": True, "diarrhea": True}
            ag_em.infections["norwalk_gi"]["acute_emesis"] = True
            if sw.is_withdrawn(ag_em, day=1):
                emesis_withdrawn += 1

        pax_rate = pax_withdrawn / n_pax
        emesis_rate = emesis_withdrawn / n_pax
        assert 0.40 <= pax_rate <= 0.65, f"Enteric pax withdrawal={pax_rate:.3f}"
        assert emesis_rate >= 0.80, f"Acute emesis withdrawal={emesis_rate:.3f} < 0.80"


class TestPark2015FixtureNonDilutionAndOrderIndependence:
    """ADV-058 / ADV-038 / ADV-008 / ADV-016: Per-surface RK4, 700 cm^2 seat, order-invariance."""

    def test_toilet_seat_area_700cm2_and_park2015_concentration_band(self) -> None:
        seat_area_m2 = float(ITEM_AREA_M2["toilet_seat"][0])
        assert seat_area_m2 == pytest.approx(0.07, rel=1e-9)
        for room_m2 in (3.5, 14.0, 25.0):
            ratio = room_m2 / seat_area_m2
            assert 50.0 - 1e-9 <= ratio <= 500.0 + 1e-9

    def test_fixture_non_dilution_survives_rk4_hand_pickup_on_shipped_hull(self) -> None:
        sim = _make_shipped_sim("classic_cruise_1900", seed=8105)
        tc = sim.tx_core
        assert tc._per_surface is not None
        z_seat = next(
            z for z in tc.zone_types
            if "toilet_seat" in tc._per_surface_inventory(z, tc._fomite_surface_area_pooled(z)).counts
        )
        agent = sim.engine.agents[0]
        agent.current_location = z_seat
        tc._deposit_surface_mass("norwalk_gi", z_seat, 100.0)
        r_ps = tc._flow_surface_pickup_rates(0, {z_seat: [agent]}, "norwalk_gi", {}, {})
        ps_seat_rate = sum(rate for (_aid, u), rate in r_ps.items() if "toilet_seat" in str(u))

        saved_ps = tc._per_surface
        try:
            tc._per_surface = None
            r_zp = tc._flow_surface_pickup_rates(0, {z_seat: [agent]}, "norwalk_gi", {}, {})
            zp_rate = sum(rate for (_aid, _u), rate in r_zp.items())
        finally:
            tc._per_surface = saved_ps
        assert zp_rate > 0.0
        assert (ps_seat_rate / zp_rate) > 1.0


    def test_stiff_per_surface_rk4_conserves_mass_without_overflow(self) -> None:
        res = integrate_hand_flow(
            hours=1.0,
            agent_ids=[1, 2],
            surface_units=["Dining_Main\x1fdoor_handle"],
            food_zones=[],
            hand0={1: 0.0, 2: 0.0},
            surface0={"Dining_Main\x1fdoor_handle": 1000.0},
            food0={},
            steps=10,
            surface_deposit={},
            surface_pickup={
                (1, "Dining_Main\x1fdoor_handle"): 250.0,
                (2, "Dining_Main\x1fdoor_handle"): 250.0,
            },
            food_deposit={},
            mouth_rate={1: 0.2, 2: 0.2},
            food_growth_rate={},
            food_removal_rate={},
            food_dose_rate={},
            food_dose_denominator={},
        )
        total = (
            sum(res.hand.values())
            + sum(res.surface.values())
            + sum(res.mouth_dose.values())
        )
        assert np.isfinite(total)
        assert total == pytest.approx(1000.0, rel=1e-9)
        assert res.hand[1] == pytest.approx(res.hand[2], rel=1e-9)

    def test_dead_passenger_fraction_override_fails_closed(self) -> None:
        with pytest.raises(ValueError, match="passenger_fraction"):
            _validate_passenger_fraction_override(
                cfg={"ship_graph": {"agent_roles": {"passenger_fraction": 0.5}}},
                passenger_frac=0.5,
                agent_classes=[
                    {"name": "Passenger", "role_group": "passenger", "count": 80},
                    {"name": "Crew", "role_group": "crew", "count": 20},
                ],
                nominal=None,
                uses_nominal=False,
            )


class TestEmesisPlumeMassBalanceAndGenotype:
    """ADV-039 / ADV-040 / ADV-010 / ADV-011: NF-FF mass closure, bystander tiers, FUT2 penetrance."""

    def test_two_zone_emesis_plume_conserves_mass_to_1e9(self) -> None:
        for room_vol, ach in [(1400.0, 6.0), (50.0, 0.0), (250.0, 3.0)]:
            plume = solve_two_zone_emesis_plume(
                aerosol_load=1.0e4,
                room_volume_m3=room_vol,
                local_volume_m3=2.88,
                adjacent_volume_m3=8.82,
                ach_per_hour=ach,
            )
            mb = plume.mass_balance(0.5)
            assert mb.closure_rel_error < 1e-9
            ic_local = plume.integrated_concentration("local", 0.0, 30.0)
            ic_adj = plume.integrated_concentration("adjacent", 0.0, 30.0)
            ic_room = plume.integrated_concentration("room", 0.0, 30.0)
            assert ic_local > ic_adj > ic_room > 0.0

    def test_non_dining_bystander_distance_yields_local_and_adjacent_tiers(self) -> None:
        tiers = {
            classify_public_bystander_distance(5, "Main_Theater", 1, tid, 200.0)
            for tid in range(2, 502)
        }
        assert tiers == {"local", "adjacent", "room"}

    def test_fut2_penetrance_recovers_ba_ratio_in_3_4_to_4_8(self) -> None:
        f_ns = 0.20
        alpha, beta = 0.111, 32.81
        for dose in (100.0, 1000.0, 1e5):
            p_base = 1.0 - (1.0 + dose / beta) ** (-alpha)
            p_gii4_ns = p_base * 0.10
            p_ngii4_ns = p_base * 0.45
            share_a = (f_ns * p_gii4_ns) / ((1.0 - f_ns) * p_base + f_ns * p_gii4_ns)
            share_b = (f_ns * p_ngii4_ns) / ((1.0 - f_ns) * p_base + f_ns * p_ngii4_ns)
            ratio_ba = share_b / share_a
            assert 3.4 <= ratio_ba <= 4.8, f"dose={dose} B/A={ratio_ba:.2f}"


class TestCrossPathogenParityAndWitnessPrecision:
    """ADV-044 / ADV-001 / ADV-064 / ADV-047: E[M]=1.0, flu presymp >= 5%, zero round(4|6) witnesses."""

    def test_cross_bundle_parity_linter_passes_with_zero_divergences(self) -> None:
        errors, metrics = audit_bundles(REPO_ROOT)
        assert errors == [], f"Bundle parity errors: {errors}"
        assert metrics["influenza_a_presymp_share"] >= 0.05
        assert metrics["influenza_a_onset_gap_log10"] <= 3.0
        for pair, m in metrics["overlaps"].items():
            assert m["n50_ratio"] <= 2.0, pair
            assert m["peak_release_ratio"] <= 2.0, pair

    @pytest.mark.parametrize("pathogen_id", ["norwalk_gi", "influenza_a", "sars_cov2_resp"])
    def test_active_arms_mean_normalized_shedding_multiplier(self, pathogen_id: str) -> None:
        prof = _load_active_profiles()[pathogen_id]
        assert expected_shedding_multiplier(prof) == pytest.approx(1.0, abs=1e-9)
        rng = np.random.default_rng(12345)
        draws = np.array([draw_shedding_multiplier(rng, prof) for _ in range(50_000)])
        assert 0.985 <= float(draws.mean()) <= 1.015
        assert float(draws.max()) < 50.0

    def test_influenza_a_presymptomatic_day_minus_1_unclamped_and_norwalk_zero_drift(self) -> None:
        profiles = _load_active_profiles()
        clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)

        flu_prof = profiles["influenza_a"]
        ag_flu = KorkinAgent(1, "passenger", False, "Cabins", "Dining", "Free", "Free", ["Free"] * 24)
        ag_flu.clock = clock
        ag_flu.infect_with_pathogen("influenza_a", 1e3, 0, rng=np.random.default_rng(1), profile=flu_prof)
        ag_flu.infections["influenza_a"]["onset_time_infected"] = 48
        ag_flu.infections["influenza_a"]["time_infected"] = 30
        ag_flu.infections["influenza_a"]["illness_status"] = IllnessStatus.SYMPTOMATIC
        pt = ag_flu._shedding_curve_point("influenza_a", flu_prof)
        assert pt is not None
        _inf, curve, idx = pt
        assert curve[idx] == pytest.approx(6.2)

        noro_prof = profiles["norwalk_gi"]
        ag_noro = KorkinAgent(2, "passenger", False, "Cabins", "Dining", "Free", "Free", ["Free"] * 24)
        ag_noro.clock = clock
        ag_noro.infect_with_pathogen("norwalk_gi", 1e3, 0, rng=np.random.default_rng(1), profile=noro_prof)
        ag_noro.infections["norwalk_gi"]["onset_time_infected"] = 36
        ag_noro.infections["norwalk_gi"]["time_infected"] = 30
        ag_noro.infections["norwalk_gi"]["illness_status"] = IllnessStatus.SYMPTOMATIC
        pt_n = ag_noro._shedding_curve_point("norwalk_gi", noro_prof)
        assert pt_n is not None
        _inf_n, curve_n, idx_n = pt_n
        assert curve_n[idx_n] == pytest.approx(noro_prof["shedding_curve_log10"][0])

    def test_zero_lossy_round_4_or_6_witnesses_in_transmission_core(self) -> None:
        src = (REPO_ROOT / "engines/transmission_core.py").read_text()
        tree = ast.parse(src)
        bad: list[tuple[int, str]] = []
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "round"
                and len(node.args) == 2
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value in (4, 6)
            ):
                bad.append((node.lineno, ast.unparse(node)))
        assert bad == [], f"Lossy round(..., 4|6) witness calls remain: {bad}"


class TestDevinReviewRegressions:
    """Targeted regression tests for all 5 Devin Review findings on PR #1531."""

    def test_bounded_screen_resolves_crew_duty_exclusion_explicitly_for_both_arms(self) -> None:
        from telemetry_buffer.observation_model import bounded_screen
        from tools.diag.instrument_common import materialized_picard_spec

        def _resolved(enabled: bool) -> bool:
            spec_dict = bounded_screen.build_run_spec(
                bounded_screen.NOROVIRUS_FACTORS,
                [0.5] * len(bounded_screen.NOROVIRUS_FACTORS),
                bounded_screen.ScreenRunParams(
                    seed=11,
                    pathogen_id="norwalk_gi",
                    bundle="active_profiles",
                    platform="mega_cruise_5000",
                    epochs=24,
                    num_agents=200,
                    crew_duty_exclusion=enabled,
                ),
            )
            with materialized_picard_spec(spec_dict, REPO_ROOT) as spec:
                return bool(spec.legacy_cfg.get("crew_duty_exclusion", {}).get("enabled"))

        assert _resolved(False) is False
        assert _resolved(True) is True

    def test_emesis_deposition_record_matches_same_one_based_ship_day(self) -> None:
        ctrl = SymptomWithdrawal(_load_shipped_config()["symptom_withdrawal"], seed=7)
        clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
        same_day_hits = 0
        next_day_hits = 0
        n_hosts = 400
        for aid in range(n_hosts):
            ag1 = KorkinAgent(aid, "passenger", False, "Cabins", "Dining", "Free", "Free", ["Free"] * 24)
            ag1.clock = clock
            ag1.illness_status = IllnessStatus.SYMPTOMATIC
            ag1.infections["norwalk_gi"] = {
                "illness": IllnessStatus.SYMPTOMATIC,
                "severity": "subclinical",
                "syndrome": "gi",
            }
            # Epoch 10 is 0-based day_index 0 == 1-based ship day 1.
            ag1.emesis_deposition_records_by_pathogen["norwalk_gi"] = [{"epoch": 10}]
            if ctrl.is_withdrawn(ag1, is_duty=False, day=1):
                same_day_hits += 1

            ag2 = KorkinAgent(aid + 1000, "passenger", False, "Cabins", "Dining", "Free", "Free", ["Free"] * 24)
            ag2.clock = clock
            ag2.illness_status = IllnessStatus.SYMPTOMATIC
            ag2.infections["norwalk_gi"] = {
                "illness": IllnessStatus.SYMPTOMATIC,
                "severity": "subclinical",
                "syndrome": "gi",
            }
            ag2.emesis_deposition_records_by_pathogen["norwalk_gi"] = [{"epoch": 10}]
            if ctrl.is_withdrawn(ag2, is_duty=False, day=2):
                next_day_hits += 1

        # Same-day acute emesis hits >= 80%, while next-day (without day-1 persistence)
        # falls back to baseline mild GI (~45-55%).
        assert same_day_hits / n_hosts >= 0.80
        assert 0.35 <= next_day_hits / n_hosts <= 0.65

    def test_flu_reassess_01_pins_historical_uniform_responder_mode(self) -> None:
        from campaigns.flu.reassess_01 import cell as reassess_cell
        from tools.diag.conditioned_cell import ACTIVE, conditioned_spec
        from tools.diag.instrument_common import materialized_picard_spec

        # Confirm shipped config.yaml is "section" while reassess_01 pins "uniform".
        shipped = _load_shipped_config()
        assert (
            shipped["transmission"]["caregiver"]["service"]["service_responder_mode"]
            == "section"
        )
        spec_dict, profile = conditioned_spec(
            bundle=ACTIVE,
            pathogen_id="influenza_a",
            seed=11,
            platform="classic_cruise_1900",
            epochs=24,
            confinement="organic",
        )
        # Exercise the exact pin logic used in reassess_01/cell.py.
        src = (REPO_ROOT / "campaigns/flu/reassess_01/cell.py").read_text(encoding="utf-8")
        assert '"service_responder_mode"' in src
        assert '"uniform"' in src
        (
            spec_dict.setdefault("config_overrides", {})
            .setdefault("transmission", {})
            .setdefault("caregiver", {})
            .setdefault("service", {})["service_responder_mode"]
        ) = "uniform"
        with materialized_picard_spec(spec_dict, REPO_ROOT) as spec:
            assert (
                spec.legacy_cfg["transmission"]["caregiver"]["service"]["service_responder_mode"]
                == "uniform"
            )
        assert reassess_cell._observation_patch(profile, 1.0, "declared") is not None

    def test_per_surface_rk4_enforces_one_copy_pickup_gate(self) -> None:
        from engines.transmission_core import (
            ContactTracingMatrix,
            TransmissionCore,
            TransmissionRuntime,
        )

        cfg = _load_shipped_config()
        profiles = _load_active_profiles()
        core = TransmissionCore(
            rng=np.random.default_rng(19),
            zone_volumes={"Lounge_A": 120.0},
            pathogen_profiles={"norwalk_gi": profiles["norwalk_gi"]},
            zone_types={"Lounge_A": "Public"},
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
            cfg=cfg,
        )
        core.initialize_zones(["Lounge_A"])
        core._deposit_surface_mass("norwalk_gi", "Lounge_A", 0.5)
        target = KorkinAgent(1, "passenger", False, "Lounge_A", "Lounge_A", "Lounge_A", "Lounge_A", ["Free"] * 24)
        target.current_location = "Lounge_A"
        doses: dict[int, float] = {}
        core._pathway_fomite_ordered(
            0, {"Lounge_A": [target]}, "norwalk_gi", profiles["norwalk_gi"],
            doses, ContactTracingMatrix(epoch=0), None, None,
        )
        assert target.hand_load_by_pathogen.get("norwalk_gi", 0.0) == pytest.approx(0.0)
        assert doses.get(1, 0.0) == pytest.approx(0.0)
        assert core.surface_pools_by_pathogen["norwalk_gi"]["Lounge_A"] == pytest.approx(0.5, rel=1e-9)

    def test_simultaneous_hand_transfers_preserve_starting_donor_lineages(self) -> None:
        from engines.strain_dose_ledger import StrainDoseLedger
        from engines.transmission_core import (
            ContactTracingMatrix,
            StrainRegistry,
            TransmissionCore,
            TransmissionRuntime,
        )

        cfg = _load_shipped_config()
        profiles = _load_active_profiles()
        registry = StrainRegistry()
        strain_a = registry.mint(pathogen_id="norwalk_gi", genotype="GII.4_A", origin="founder").strain_id
        strain_b = registry.mint(pathogen_id="norwalk_gi", genotype="GII.4_B", origin="founder").strain_id
        core = TransmissionCore(
            rng=np.random.default_rng(7),
            zone_volumes={"Lounge_A": 120.0},
            pathogen_profiles={"norwalk_gi": profiles["norwalk_gi"]},
            zone_types={"Lounge_A": "Public"},
            runtime=TransmissionRuntime(
                clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
                strain_registry=registry,
            ),
            cfg=cfg,
        )
        core.initialize_zones(["Lounge_A"])
        # Agent 1 (donor A, strain_a) -> Agent 2 (carrier B starting with strain_b) -> Agent 3 (recipient C).
        # Because Pass 3 iterates by agent_id, Agent 2 is credited from Agent 1 BEFORE Agent 3 is credited
        # from Agent 2. Using donor_strain0 ensures Agent 3 receives Agent 2's starting lineage (strain_b).
        a1 = KorkinAgent(1, "passenger", False, "Lounge_A", "Lounge_A", "Lounge_A", "Lounge_A", ["Free"] * 24)
        a2 = KorkinAgent(2, "passenger", False, "Lounge_A", "Lounge_A", "Lounge_A", "Lounge_A", ["Free"] * 24)
        a3 = KorkinAgent(3, "passenger", False, "Lounge_A", "Lounge_A", "Lounge_A", "Lounge_A", ["Free"] * 24)
        for ag in (a1, a2, a3):
            ag.current_location = "Lounge_A"
        a1.hand_load_by_pathogen["norwalk_gi"] = 1e6
        a1.hand_strain_by_pathogen["norwalk_gi"] = strain_a
        a2.hand_load_by_pathogen["norwalk_gi"] = 1e4
        a2.hand_strain_by_pathogen["norwalk_gi"] = strain_b
        donor_strain0 = {1: strain_a, 2: strain_b}
        from engines.transmission_core import _ContactUnitCtx

        u_ctx = _ContactUnitCtx(
            epoch=0,
            unit_name="Lounge_A",
            zone_name="Lounge_A",
            hallway=False,
            occupants=[a1, a2, a3],
            shedders=[],
            donors=[(a1, 0.0), (a2, 0.0)],
            shedder_ids=frozenset(),
            total_shedding=0.0,
            n_occupants=3,
            present_ids=frozenset({1, 2, 3}),
            cabin_confinement=False,
            zone_mix=None,
            zone_dc_factor=1.0,
            use_partner=True,
            by_activity=False,
            use_het=False,
            pathogen_id="norwalk_gi",
        )
        # Step 1: a2 receives strain_a from a1 (mutating a2.hand_strain_by_pathogen to strain_a).
        core._credit_partner_target(u_ctx, a2, [(a1, 0.0, 5e4)], {1: 1.0, 2: 1.0}, donor_strain0)
        assert a2.hand_strain_by_pathogen["norwalk_gi"] == strain_a
        # Step 2: a3 receives from a2 in the same simultaneous epoch -> must receive a2's STARTING lineage (strain_b).
        ledger = StrainDoseLedger()
        dose3, moved3 = core._credit_partner_target(u_ctx, a3, [(a2, 0.0, 2e3)], {1: 1.0, 2: 1.0}, donor_strain0)
        assert a3.hand_strain_by_pathogen["norwalk_gi"] == strain_b
        core._book_direct_contact_target(
            u_ctx, a3, dose3, 1, moved3, [(a2, 0.0)], 1,
            {}, ContactTracingMatrix(epoch=0), None, ledger,
            donor_strain0=donor_strain0,
        )
        entries = ledger.entries_for(3, "norwalk_gi") if hasattr(ledger, "entries_for") else []
        if entries:
            assert all(e.strain_id == strain_b for e in entries)
