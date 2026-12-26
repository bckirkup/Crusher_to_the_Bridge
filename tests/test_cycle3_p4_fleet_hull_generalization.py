"""Cycle 3 PR-C3-04 shipped-default fleet-wide hull generalization verification suite.

Covers all ten Cycle 3 Advisory Board gates closed by PR-C3-04:
- ADV-057: SOLAS II-2 / ISO 7547 fleet-wide HVAC exhaust segregation (83 hulls)
- ADV-017: Pre-2020 MERV-8 filter default, unified airborne emission budget,
           mass-conserving continuous ODE residence factor & additive balcony ACH
- ADV-045: VSP §7.3.1 fleet-wide sanitary topology, zero stranded heads,
           zero unmapped Isol* zones, Chung 2009 6.5 voids/day normalization
- ADV-051: Hull-generic in_compartment exposure-cap exemption (1.00 +/- 0.05)
           and schema-native vessel_class scope (legacy whitelist deleted)
- ADV-012: HVAC attribution invariance to ASCII zone renaming/reordering and
           O(S) shedder scaling
- ADV-052: Attribute-driven weather-deck wind dilution (>= 10x vs indoor) and
           fractional deck-local transit dwell
- ADV-018: Semantic zone_function roles (0 unmatched SOP selectors across all
           cruise hulls) and registered explorer_seas_06 / greg_mortimer catalogs
- ADV-040: Full-dict dining_service_type / self-serve metadata lookup and
           validated role-based rhythm fallback
- ADV-060: Essential-department confinement staffing (0 blind 25% lotteries,
           0 crew on closed exercise decks, non-degenerate Hotel_Steward
           service_to_host exposure) + quarantine_berthed DAY_TYPE
- ADV-037: Individual-Identity & Case-Privacy Governance Rule documentation

Shipped-Default CI Parity (ADV-050 / ADV-061): all configuration, pathogen,
protocol, and platform tests load shipped repository files directly with zero
synthetic fixture overrides masking unset defaults.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

import engines.transmission_core as tc
from crusher_labs.protocol_engine import resolve_exempt_work_zones
from engines.infection_dynamics_bridge import IllnessStatus, KorkinAgent
from engines.rhythm_layer import RhythmLayer, _Commitment, platform_has_rhythm_catalog
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR,
    DEFAULT_NEAR_FIELD_INTERZONAL_AIRFLOW_M3_PER_HOUR,
    TransmissionCore,
    TransmissionRuntime,
    platform_in_exposure_cap_scope,
    resolve_dining_service_type,
)
from engines.voyage_itinerary import (
    DAY_TYPES,
    QUARANTINE_DAY_TYPES,
    resolve_epoch_state,
)
from picard_framework.simulation.ship_simulation import _sanitary_zone_map
from tools.sanity_checker import (
    AirFlowPaths,
    Report,
    SpatialLayout,
    check_solas_hvac_segregation,
    check_vsp_sanitary_topology,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORMS_DIR = REPO_ROOT / "data" / "platforms"
SHIPPED_CONFIG_PATH = REPO_ROOT / "crusher_labs" / "config.yaml"
SHIPPED_PATHOGENS_PATH = REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
SHIPPED_CATALOGS_PATH = REPO_ROOT / "data" / "rhythm" / "event_catalogs.json"
SARS_NAME = "SARS-CoV-2 (Respiratory)"
FLU_NAME = "Influenza A (pooled)"
PROTOCOL_FILES = (
    REPO_ROOT / "data" / "config" / "protocols.json",
    REPO_ROOT / "data" / "config" / "protocols_covid_dp_dedicated.json",
    REPO_ROOT / "data" / "config" / "protocols_covid_pf_dp.json",
    REPO_ROOT / "data" / "config" / "protocols_covid_pf_dp_01b.json",
)


def _all_platform_dirs() -> list[Path]:
    return sorted(p for p in PLATFORMS_DIR.iterdir() if p.is_dir())


def _active_cruise_hulls() -> list[str]:
    hulls: list[str] = []
    for pdir in _all_platform_dirs():
        manifest = json.loads((pdir / "deck_manifest.json").read_text(encoding="utf-8"))
        if manifest.get("vessel_class") == "passenger_cruise" and not manifest.get("superseded_by"):
            hulls.append(pdir.name)
    return hulls


def _shipped_cfg(hull: str | None = None) -> dict[str, Any]:
    cfg = yaml.safe_load(SHIPPED_CONFIG_PATH.read_text(encoding="utf-8"))
    if hull is not None:
        cfg.setdefault("ship_graph", {})["spatial_layout"] = (
            f"data/platforms/{hull}/spatial_layout.json"
        )
    return cfg


def _shipped_profiles() -> dict[str, dict[str, Any]]:
    data = json.loads(SHIPPED_PATHOGENS_PATH.read_text(encoding="utf-8"))
    raw = data["pathogens"] if isinstance(data, dict) and "pathogens" in data else data
    if isinstance(raw, list):
        return {
            str(rec["name"]): dict(rec)
            for rec in raw
            if isinstance(rec, dict) and rec.get("name")
        }
    return {str(k): dict(v) for k, v in raw.items()}


def _make_agent(
    agent_id: int,
    location: str,
    *,
    role: str = "passenger",
    agent_class: str = "",
    home_zone: str | None = None,
    schedule: list[str] | None = None,
    infected: bool = False,
    cabin_mates: frozenset[int] = frozenset(),
    pathogen: str = SARS_NAME,
) -> KorkinAgent:
    home = home_zone or location
    agent = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home,
        dining_zone=home,
        work_zone=home,
        free_zone=home,
        schedule=schedule or ["Free"] * 24,
        agent_class=agent_class,
    )
    agent.clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    agent.current_location = location
    agent.cabin_mate_ids = cabin_mates
    if infected:
        agent.infect_with_pathogen(pathogen, 1.0, 0, time_infected=72)
        inf = agent.infections[pathogen]
        inf["illness"] = IllnessStatus.SYMPTOMATIC
        inf["onset_time_infected"] = 0
        # Deterministic positive-emission day draw (strictly below day-3 detection_probability=0.05)
        inf["emission_shape_occurrence"] = [0.01] * 19
        inf["emission_shape_burst"] = [0.5] * 19
    return agent


class TestADV057FleetHvacExhaustSegregation:
    """SOLAS II-2 / ISO 7547 exhaust segregation across all 83 platform hulls."""

    def test_all_83_hulls_declare_vessel_class_and_pass_solas_hvac_lint(self) -> None:
        platform_dirs = _all_platform_dirs()
        assert len(platform_dirs) == 83
        violations: dict[str, list[str]] = {}
        missing_vessel_class: list[str] = []
        for pdir in platform_dirs:
            manifest = json.loads((pdir / "deck_manifest.json").read_text(encoding="utf-8"))
            vessel_class = str(manifest.get("vessel_class") or "")
            if not vessel_class:
                missing_vessel_class.append(pdir.name)
            spatial_raw = json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
            layout = SpatialLayout.model_validate(spatial_raw)
            airflow_raw = json.loads((pdir / "air_flow_paths.json").read_text(encoding="utf-8"))
            airflow = AirFlowPaths.model_validate(airflow_raw)
            superseded = bool(manifest.get("superseded_by"))
            report = Report()
            check_solas_hvac_segregation(
                airflow, vessel_class, report, layout=layout, superseded=superseded,
            )
            if report.errors:
                violations[pdir.name] = [str(e) for e in report.errors]
        assert missing_vessel_class == []
        assert violations == {}

    def test_diamond_princess_has_zero_cabin_or_medical_to_public_ahu_ducts(self) -> None:
        airflow = json.loads(
            (PLATFORMS_DIR / "diamond_princess" / "air_flow_paths.json").read_text(encoding="utf-8")
        )
        for link in airflow.get("cross_zone_links", []):
            src = str(link.get("from", ""))
            dst = str(link.get("to", ""))
            path = str(link.get("path", ""))
            assert not path.startswith("Cabin_Relief")
            if src in ("IsolWard", "MedicalCenter"):
                assert dst != "AHU_Public_Mid"
                assert link.get("direction") != "bidirectional"


class TestADV017AirborneMassBalanceAndFilterDefault:
    """Literature-grounded filter default, unified airborne budget, and continuous ODE."""

    def test_shipped_config_filter_efficiency_and_provenance_registration(self) -> None:
        cfg = _shipped_cfg()
        hvac = cfg["hvac"]
        eff = float(hvac["filter_efficiency"])
        assert 0.0 <= eff <= 0.30
        assert "MERV-8" in str(hvac.get("filter_type", ""))
        reg = (REPO_ROOT / "docs" / "parameter_provenance_register.md").read_text(encoding="utf-8")
        assert "hvac.filter_efficiency" in reg
        assert "MERV-8" in reg

    def test_droplet_and_hvac_share_single_airborne_emission_budget(self) -> None:
        cfg = _shipped_cfg()
        profiles = _shipped_profiles()
        core = TransmissionCore(
            rng=np.random.default_rng(7),
            zone_volumes={"Z1": 100.0},
            pathogen_profiles=profiles,
            cfg=cfg,
        )
        sars = profiles[SARS_NAME]
        flu = profiles[FLU_NAME]
        assert core._droplet_emission_fraction(sars) == pytest.approx(
            float(sars["airborne_emission_fraction"])
        )
        assert core._droplet_emission_fraction(flu) == pytest.approx(
            float(flu["airborne_emission_fraction"])
        )
        assert 0.0 < core._droplet_emission_fraction(sars) <= 1.0
        assert 0.0 < core._droplet_emission_fraction(flu) <= 1.0

    @pytest.mark.parametrize("ach", [0.0, 0.5, 3.0, 6.0, 12.0])
    def test_continuous_ode_residence_factor_matches_analytical_solution(self, ach: float) -> None:
        cfg = _shipped_cfg()
        core = TransmissionCore(
            rng=np.random.default_rng(13),
            zone_volumes={"Room": 50.0},
            cfg=cfg,
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        )
        core.zone_air_exchange_per_hour = {"Room": ach}
        observed = core._room_air_residence_factor("Room", continuous=True)
        exact = 0.5 if ach == 0.0 else (ach + math.expm1(-ach)) / (ach * ach)
        assert observed == pytest.approx(exact, rel=1e-6)

    def test_balcony_uses_additive_outdoor_air_exchange_without_half_stacking(self) -> None:
        cfg = _shipped_cfg()
        core = TransmissionCore(
            rng=np.random.default_rng(19),
            zone_volumes={"Deck": 500.0},
            zone_ventilation={"Deck": "balcony_partial"},
            cfg=cfg,
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        )
        core.zone_air_exchange_per_hour = {"Deck": 3.0}
        assert BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR > 0.0
        total_ach = 3.0 + BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR
        expected = (total_ach + math.expm1(-total_ach)) / (total_ach * total_ach)
        assert core._room_air_residence_factor("Deck", continuous=True) == pytest.approx(
            expected, rel=1e-6
        )


class TestADV045FleetSanitaryTopologyAndVoidNorm:
    """VSP §7.3.1 crew/pax sanitary segregation, zero dead heads, and Chung 2009 voids."""

    def test_all_83_hulls_pass_vsp_sanitary_lint_with_zero_dead_heads_and_unmapped_isol(self) -> None:
        platform_dirs = _all_platform_dirs()
        assert len(platform_dirs) == 83
        lint_errors: dict[str, list[str]] = {}
        dead_by_hull: dict[str, list[str]] = {}
        unmapped_isol_by_hull: dict[str, list[str]] = {}
        for pdir in platform_dirs:
            manifest = json.loads((pdir / "deck_manifest.json").read_text(encoding="utf-8"))
            vessel_class = str(manifest.get("vessel_class") or "")
            spatial_raw = json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
            layout = SpatialLayout.model_validate(spatial_raw)
            report = Report()
            check_vsp_sanitary_topology(layout, vessel_class, report)
            if report.errors:
                lint_errors[pdir.name] = [str(e) for e in report.errors]
            zones = spatial_raw.get("zones", [])
            smap = _sanitary_zone_map(spatial_raw)
            sanitary_ids = {
                str(z["id"]) for z in zones
                if z.get("is_sanitary") or str(z.get("type") or "") == "Sanitary"
            }
            reachable = {
                h
                for by_sex in smap.values()
                for heads in by_sex.values()
                for h in heads
            }
            dead = sorted(sanitary_ids - reachable)
            if dead:
                dead_by_hull[pdir.name] = dead
            if sanitary_ids:
                unmapped = sorted(
                    str(z["id"]) for z in zones
                    if str(z["id"]).startswith("Isol") and str(z["id"]) not in smap
                )
                if unmapped:
                    unmapped_isol_by_hull[pdir.name] = unmapped
        assert lint_errors == {}
        assert dead_by_hull == {}
        assert unmapped_isol_by_hull == {}

    @pytest.mark.parametrize(
        ("epoch_hours", "sleep_hours"),
        [(0.5, 8), (1.0, 8), (1.0, 6), (2.0, 8)],
    )
    def test_chung_2009_daily_void_normalization_matches_6p5_per_day(
        self, epoch_hours: float, sleep_hours: int,
    ) -> None:
        cfg = _shipped_cfg()
        core = TransmissionCore(
            rng=np.random.default_rng(23),
            zone_volumes={"Deck": 500.0},
            cfg=cfg,
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=epoch_hours, mode=HOURS)),
        )
        sched = ["Sleep"] * sleep_hours + ["Leisure"] * (24 - sleep_hours)
        agent = _make_agent(1, "Deck", schedule=sched)
        n_epochs = int(round(24.0 / epoch_hours))
        total_voids = 0.0
        for epoch in range(n_epochs):
            hour = int((epoch * epoch_hours) % 24)
            agent.current_activity = agent.schedule[hour]
            total_voids += core._sanitary_epoch_expected_voids(agent)
        assert total_voids == pytest.approx(6.5, rel=0.01)


class TestADV051AndADV012ExposureCapAndHvacDeterminism:
    """Hull-generic in_compartment exemption, schema-native cap scope, and HVAC invariants."""

    def test_legacy_uncatalogued_whitelist_deleted_and_scope_is_schema_native(self) -> None:
        assert not hasattr(tc, "_EXPOSURE_CAP_UNCATALOGUED_CRUISE_PLATFORMS")
        active_cruise = _active_cruise_hulls()
        assert len(active_cruise) == 7
        for hull in active_cruise:
            assert platform_in_exposure_cap_scope(hull)
        assert not platform_in_exposure_cap_scope("destroyer_baseline")
        assert not platform_in_exposure_cap_scope("expedition_cruise_300")
        assert not platform_in_exposure_cap_scope("messy_cruise_500")

    @pytest.mark.parametrize("hull", _active_cruise_hulls())
    def test_in_compartment_cabinmate_far_field_ratio_is_unity_across_all_active_cruise_hulls(
        self, hull: str,
    ) -> None:
        cfg = _shipped_cfg(hull)
        profiles = _shipped_profiles()
        spatial = json.loads((PLATFORMS_DIR / hull / "spatial_layout.json").read_text(encoding="utf-8"))
        cabin_zone = next(
            z for z in spatial["zones"]
            if str(z.get("type") or "") == "Cabin_Corridor"
        )
        zid = str(cabin_zone["id"])
        vol = float(cabin_zone["volume_m3"])

        def _run_cabin_pair(*, confined: bool) -> float:
            core = TransmissionCore(
                rng=np.random.default_rng(101),
                zone_volumes={zid: vol},
                zone_types={zid: "Cabin_Corridor"},
                pathogen_profiles=profiles,
                cfg=cfg,
                runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
            )
            core.set_zone_metadata(spatial["zones"])
            core.initialize_zones([zid])
            echo = core.exposure_cap_echo()
            assert echo["active"] is True
            assert echo["platform_in_scope"] is True
            assert echo["stateroom_exempt"] is True
            sleep_sched = ["Sleep"] * 8 + ["Free"] * 16
            shedder = _make_agent(
                1, zid, schedule=sleep_sched, infected=True, cabin_mates=frozenset({2}),
            )
            mate = _make_agent(
                2, zid, schedule=sleep_sched, infected=False, cabin_mates=frozenset({1}),
            )
            bystanders = [
                _make_agent(
                    aid,
                    zid,
                    schedule=sleep_sched,
                    infected=False,
                    cabin_mates=frozenset({aid + 100}),
                )
                for aid in range(3, 33)
            ]
            agents = [shedder, mate, *bystanders]
            core.register_cabin_berths(agents)
            q_ids = {a.agent_id for a in agents} if confined else set()
            matrix, _ = core.execute_transmission(
                epoch=50,  # hour 2 (Sleep token: unit cabin co-presence)
                agents=agents,
                zone_pathogen_mass={zid: 0.0},
                quarantined_ids=q_ids,
            )
            mate_far_field = [
                float(row["dose"]) - float(row.get("near_field_dose", 0.0))
                for row in matrix.droplet_exposures
                if row.get("target_id") == 2 and row.get("pathogen_id") == SARS_NAME
            ]
            return sum(mate_far_field)

        unconfined = _run_cabin_pair(confined=False)
        confined = _run_cabin_pair(confined=True)
        assert unconfined > 0.0
        assert confined / unconfined == pytest.approx(1.0, abs=0.05)

    def test_hvac_attribution_is_invariant_to_ascii_zone_renaming_and_scales_linearly(self) -> None:
        cfg = _shipped_cfg("diamond_princess")
        profiles = _shipped_profiles()

        def _hvac_dose(zone_a: str, zone_b: str, n_shedders: int) -> float:
            core = TransmissionCore(
                rng=np.random.default_rng(77),
                zone_volumes={zone_a: 500.0, zone_b: 500.0},
                zone_types={zone_a: "Public", zone_b: "Public"},
                pathogen_profiles=profiles,
                cfg=cfg,
                runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
            )
            core.initialize_zones([zone_a, zone_b])
            shedders = [
                _make_agent(i, zone_a, infected=True)
                for i in range(1, n_shedders + 1)
            ]
            target = _make_agent(100, zone_b, infected=False)
            agents = [*shedders, target]
            mass = {zone_a: 1e4 * n_shedders, zone_b: 1e4 * n_shedders}
            matrix, _ = core.execute_transmission(
                epoch=48,
                agents=agents,
                zone_pathogen_mass=mass,
                hvac_downstream_zones={zone_a: [zone_b]},
            )
            return sum(
                float(row["dose"]) for row in matrix.hvac_downstream_exposures
                if row.get("target_id") == 100 and row.get("pathogen_id") == SARS_NAME
            )

        dose_ab = _hvac_dose("Alpha_Zone", "Zeta_Zone", 1)
        dose_ba = _hvac_dose("Zeta_Zone", "Alpha_Zone", 1)
        assert dose_ab > 0.0
        assert dose_ab == pytest.approx(dose_ba, rel=1e-9)

        dose_1 = _hvac_dose("Zone_Src", "Zone_Dst", 1)
        dose_4 = _hvac_dose("Zone_Src", "Zone_Dst", 4)
        dose_8 = _hvac_dose("Zone_Src", "Zone_Dst", 8)
        assert dose_4 == pytest.approx(dose_1 * 4.0, rel=1e-6)
        assert dose_8 == pytest.approx(dose_1 * 8.0, rel=1e-6)


class TestADV052WeatherDeckWindDilutionAndFractionalTransit:
    """Attribute-driven outdoor wind dilution (>= 10x) and fractional deck-local transit."""

    @pytest.mark.parametrize("hull", _active_cruise_hulls())
    def test_weather_decks_dilute_at_least_10x_without_name_hardcoding(self, hull: str) -> None:
        cfg = _shipped_cfg(hull)
        spatial = json.loads((PLATFORMS_DIR / hull / "spatial_layout.json").read_text(encoding="utf-8"))
        weather_zones = [z for z in spatial["zones"] if z.get("exposure") == "weather"]
        assert weather_zones, f"{hull} has no exposure==weather zones"
        core = TransmissionCore(
            rng=np.random.default_rng(31),
            zone_volumes={str(z["id"]): float(z["volume_m3"]) for z in spatial["zones"]},
            cfg=cfg,
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        )
        core.set_zone_metadata(spatial["zones"])
        for wz in weather_zones:
            zid = str(wz["id"])
            q_eff = core._near_field_flushed_volume(zid)
            assert q_eff / DEFAULT_NEAR_FIELD_INTERZONAL_AIRFLOW_M3_PER_HOUR >= 10.0

        renamed = copy.deepcopy(weather_zones[0])
        renamed["id"] = "Renamed_Deck_X"
        renamed["name"] = "Renamed_Deck_X"
        core2 = TransmissionCore(
            rng=np.random.default_rng(31),
            zone_volumes={"Renamed_Deck_X": float(renamed["volume_m3"])},
            cfg=cfg,
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        )
        core2.set_zone_metadata([renamed])
        assert (
            core2._near_field_flushed_volume("Renamed_Deck_X")
            / DEFAULT_NEAR_FIELD_INTERZONAL_AIRFLOW_M3_PER_HOUR
            >= 10.0
        )

    def test_fractional_deck_local_transit_replaces_integer_hour_rounding(self) -> None:
        cfg = _shipped_cfg("diamond_princess")
        spatial = json.loads(
            (PLATFORMS_DIR / "diamond_princess" / "spatial_layout.json").read_text(encoding="utf-8")
        )
        zones = [dict(z, name=str(z["id"])) for z in spatial["zones"]]
        clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
        rhythm_cfg = {**dict(cfg.get("rhythm") or {}), "catalog": "diamond"}
        rhythm = RhythmLayer.from_platform(
            "diamond_princess",
            zones,
            seed=42,
            clock=clock,
            config=rhythm_cfg,
        )
        assert rhythm is not None
        pax = _make_agent(1, "PC_D8_P_F", role="passenger")
        local = rhythm._deck_local_transit_zone(pax, "HorizonCourt")
        assert local != "GrandPlaza"
        assert local == "PC_D8_P_F"

        a_full = _make_agent(1, "PC_D8_P_F")
        a_transit = _make_agent(2, "PC_D8_P_F")
        rhythm._commitments[2] = [
            _Commitment(
                priority=1,
                start_min=10 * 60,
                end_min=10 * 60 + 10,
                zone="PC_D8_P_F",
                event_id="ex_1",
                event_class="exercise_transit",
                egress_min=None,
                corridor_zone=None,
                is_meal=False,
                port_span=None,
                dwell_fraction=10.0 / 60.0,
            )
        ]
        core = TransmissionCore(
            rng=np.random.default_rng(42),
            zone_volumes={"PC_D8_P_F": 1200.0},
            cfg=cfg,
            runtime=TransmissionRuntime(clock=clock, rhythm_layer=rhythm),
        )
        assert core._epoch_dwell_fraction(a_full, 10) == pytest.approx(1.0)
        assert core._epoch_dwell_fraction(a_transit, 10) == pytest.approx(5.0 / 6.0)
        assert core._transit_egress_fraction(a_transit, 10) == pytest.approx(1.0 / 6.0)
        assert (
            core._epoch_dwell_fraction(a_transit, 10)
            + core._transit_egress_fraction(a_transit, 10)
        ) == pytest.approx(1.0)


class TestADV018ADV040ADV060ADV037RolesConfinementAndGovernance:
    """Semantic zone roles, full-dict self-serve, confinement crew, DAY_TYPE, privacy."""

    def test_zero_unmatched_semantic_sop_selectors_and_zero_recreation_overlap(self) -> None:
        closed_functions = {
            "outdoor_recreation",
            "fitness",
            "public_entertainment",
            "public_atrium",
        }
        active_cruise = _active_cruise_hulls()
        for pfile in PROTOCOL_FILES:
            catalog = json.loads(pfile.read_text(encoding="utf-8"))
            for proto in catalog.get("protocols", []):
                mods = proto.get("modifiers") or {}
                selectors = mods.get("exempt_work_zones")
                if not selectors:
                    continue
                for hull in active_cruise:
                    spatial = json.loads(
                        (PLATFORMS_DIR / hull / "spatial_layout.json").read_text(encoding="utf-8")
                    )
                    zones = spatial["zones"]
                    zfunc = {str(z["id"]): str(z.get("zone_function") or "") for z in zones}
                    matched, unmatched = resolve_exempt_work_zones(selectors, zones)
                    assert matched, f"{proto['protocol_id']} matched 0 zones on {hull}"
                    assert unmatched == frozenset(), (
                        f"{proto['protocol_id']} unmatched {unmatched} on {hull}"
                    )
                    overlap = [z for z in matched if zfunc.get(z) in closed_functions]
                    assert overlap == [], f"{proto['protocol_id']} on {hull}: {overlap}"

    def test_blind_quarter_lottery_removed_and_hotel_steward_delivers_service_to_host(self) -> None:
        for pfile in PROTOCOL_FILES:
            catalog = json.loads(pfile.read_text(encoding="utf-8"))
            for proto in catalog.get("protocols", []):
                pid = str(proto.get("protocol_id", ""))
                mods = proto.get("modifiers") or {}
                if pid == "SOP-017-DEDQUARTER":
                    assert proto.get("retired") is True
                    assert proto.get("superseded_by") == "SOP-017-DEDDEPT"
                    assert mods.get("exempt_fraction_denominator") == "class_roster"
                    assert mods.get("exempt_work_zones")
                    assert "Hotel_Steward" in (mods.get("exempt_classes") or [])
                    assert "crew_bridge" in (mods.get("exempt_classes") or [])
                elif pid in ("SOP-017-QUARTER", "SOP-017-QUARTERMB"):
                    assert "exempt_fraction" not in mods
                    assert mods.get("exempt_work_zones")
                    assert "Hotel_Steward" in (mods.get("exempt_classes") or [])

        cfg = _shipped_cfg("diamond_princess")
        profiles = _shipped_profiles()
        core = TransmissionCore(
            rng=np.random.default_rng(55),
            zone_volumes={"PC_D8_P_F": 1200.0},
            zone_types={"PC_D8_P_F": "Cabin_Corridor"},
            pathogen_profiles=profiles,
            cfg=cfg,
            runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        )
        assert core._cg_service["direction"] == "both"
        host = _make_agent(
            1,
            "Isolated_In_Quarters",
            role="passenger",
            home_zone="PC_D8_P_F",
            schedule=["Meal:Main"] * 24,
        )
        steward = _make_agent(
            9,
            "PC_D8_P_F",
            role="crew",
            agent_class="Hotel_Steward",
            infected=True,
        )
        core._agents_by_id = {1: host, 9: steward}
        doses: dict[int, float] = {}
        pw: dict[int, dict[str, float]] = {}
        core._caregiver_pathogen_epoch(48, SARS_NAME, profiles[SARS_NAME], doses, pw)
        assert core.caregiver_telemetry["service_deliveries"] >= 1
        assert core.caregiver_telemetry["service_dose_to_host_delivered"] > 0.0
        assert pw.get(1, {}).get("service_to_host", 0.0) > 0.0
        assert doses.get(1, 0.0) > 0.0

    def test_full_dict_dining_service_type_and_catalog_registration(self) -> None:
        rec = {
            "id": "Venue_Alpha_42",
            "name": "Venue_Alpha_42",
            "dining_service_type": "buffet",
            "zone_function": "dining_buffet",
        }
        assert resolve_dining_service_type(rec) == "buffet"
        core = TransmissionCore(
            rng=np.random.default_rng(7),
            zone_volumes={"Venue_Alpha_42": 400.0},
            cfg=_shipped_cfg(),
        )
        core.set_zone_metadata([rec])
        assert core._dining_service_type("Venue_Alpha_42") == "buffet"

        catalogs = json.loads(SHIPPED_CATALOGS_PATH.read_text(encoding="utf-8"))
        ship_cats = catalogs["ship_class_catalogs"]
        for hull in ("explorer_seas_06", "greg_mortimer"):
            assert platform_has_rhythm_catalog(hull)
            assert hull in ship_cats
            spatial = json.loads(
                (PLATFORMS_DIR / hull / "spatial_layout.json").read_text(encoding="utf-8")
            )
            valid_ids = {str(z["id"]) for z in spatial["zones"]}
            for _role, targets in (ship_cats[hull].get("venue_map") or {}).items():
                for zid in targets:
                    if zid == "Cabin_Corridor":
                        continue
                    assert zid in valid_ids, f"{hull} venue_map target {zid} not in spatial_layout"

        spatial_exp = json.loads(
            (PLATFORMS_DIR / "expedition_cruise_450" / "spatial_layout.json").read_text(encoding="utf-8")
        )
        synthesized = RhythmLayer._role_based_cruise_fallback(
            "expedition_cruise_450", spatial_exp["zones"],
        )
        assert synthesized is not None
        assert "mdr" in synthesized["venue_map"]
        assert "pool_deck" in synthesized["venue_map"]

    def test_quarantine_berthed_day_type_and_adv037_privacy_governance_rule(self) -> None:
        assert "quarantine_berthed" in DAY_TYPES
        assert "quarantine_berthed" in QUARANTINE_DAY_TYPES
        voyage_cfg = {
            "voyage": {
                "effects_enabled": True,
                "itinerary": [
                    {"day": 1, "type": "embarkation"},
                    {"day": 2, "type": "sea_day"},
                    {"day": 3, "type": "quarantine_berthed"},
                ],
            }
        }
        state_d2 = resolve_epoch_state(voyage_cfg, epoch=30, epoch_duration_hours=1.0)
        state_d3 = resolve_epoch_state(voyage_cfg, epoch=54, epoch_duration_hours=1.0)
        assert state_d2.day_type == "sea_day"
        assert state_d3.day_type == "quarantine_berthed"
        schema = json.loads(
            (REPO_ROOT / "schemas" / "voyage_config.schema.json").read_text(encoding="utf-8")
        )
        assert "quarantine_berthed" in json.dumps(schema)

        security_md = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
        sourcing_md = (REPO_ROOT / "docs" / "sourcing_protocol.md").read_text(encoding="utf-8")
        assert "ADV-037" in security_md
        assert "ADV-037" in sourcing_md
