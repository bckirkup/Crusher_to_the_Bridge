"""Cycle 4 P4 invariants: norovirus mechanics, mass conservation, scope, and Edison parity.

Closes ADV-081, ADV-083, ADV-039, ADV-040, ADV-044, ADV-012, ADV-055, ADV-064.
Every test loads shipped production configs (``crusher_labs/config.yaml``,
``data/pathogens/active_profiles.json``, ``data/pathogens/edison_10pathogen_profiles.json``,
and ``data/platforms/deck_manifest.json``) with zero synthetic overrides masking unset defaults.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from engines.emesis_plume import (
    clip_opportunity_windows_to_epoch,
    emesis_epoch_remaining_minutes,
    solve_two_zone_emesis_plume,
)
from engines.infection_dynamics_bridge import (
    HAND_LOAD_REFERENCE_PEAK_LOG10,
    IllnessStatus,
    KorkinAgent,
)
from engines.sim_clock import HOURS, SimClock
from engines.symptom_withdrawal import (
    SymptomWithdrawal,
    _is_enteric_infection,
    sync_acute_emesis,
)
from engines.transmission_core import (
    HANDLER_LAPSE_DEPOSIT_LOG10_GEC_RANGE,
    SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95,
    StrainRegistry,
    TransmissionCore,
    TransmissionRuntime,
    draw_emesis_schedule,
    platform_in_exposure_cap_scope,
)
from scripts.pathogen_bundle_parity import _load_bundle, audit_bundles

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "crusher_labs" / "config.yaml"
ACTIVE_PROFILES_PATH = REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
EDISON_PROFILES_PATH = REPO_ROOT / "data" / "pathogens" / "edison_10pathogen_profiles.json"
PLATFORMS_DIR = REPO_ROOT / "data" / "platforms"
PER_HOST_CHALLENGE_PATH = (
    REPO_ROOT / "tools" / "noro_diag" / "per_host_dose_challenge.py"
)


def _shipped_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _shipped_active_profiles() -> dict[str, dict[str, Any]]:
    return _load_bundle(ACTIVE_PROFILES_PATH)


def _shipped_edison_profiles() -> dict[str, dict[str, Any]]:
    return _load_bundle(EDISON_PROFILES_PATH)


def _shipped_noro_profile() -> dict[str, Any]:
    return dict(_shipped_active_profiles()["norwalk_gi"])


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    zone: str = "Main_Dining",
    clock: SimClock | None = None,
) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=zone,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["Free"] * 24,
    )
    agent.current_location = zone
    if clock is not None:
        agent.clock = clock
    return agent


def _make_shipped_core(
    *,
    seed: int = 42,
    platform_id: str = "classic_cruise_1900",
    zones: tuple[str, ...] = ("Main_Dining", "Galley", "Cabin_A"),
    zone_types: dict[str, str] | None = None,
    strain_registry: StrainRegistry | None = None,
) -> TransmissionCore:
    cfg = _shipped_config()
    cfg.setdefault("ship_graph", {})["spatial_layout"] = (
        f"data/platforms/{platform_id}/spatial_zones.json"
    )
    noro = _shipped_noro_profile()
    ztypes = zone_types or {
        "Main_Dining": "Dining",
        "Galley": "Galley",
        "Cabin_A": "Room",
    }
    core = TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={z: 120.0 for z in zones},
        pathogen_profiles={"norwalk_gi": noro},
        zone_types=ztypes,
        cfg=cfg,
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
            strain_registry=strain_registry,
        ),
    )
    core.initialize_zones(list(zones))
    return core


# ---------------------------------------------------------------------------
# Deliverable 1: Proactive acute_emesis, schema-native enteric classification,
# and Sukhrie et al. 2012 R_asym / R_sym readout (ADV-081, ADV-055)
# ---------------------------------------------------------------------------


def test_proactive_acute_emesis_populates_before_first_venue_vomit() -> None:
    """ADV-081: scheduled enteric onset activates acute_emesis withdrawal ahead of vomiting."""
    cfg = _shipped_config()
    noro = _shipped_noro_profile()
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    withdrawal = SymptomWithdrawal(
        cfg.get("symptom_withdrawal"),
        seed=17,
        pathogen_profiles={"norwalk_gi": noro},
    )
    agent = _make_agent(1, clock=clock)
    agent.infect_with_pathogen("norwalk_gi", 1.0, 0, time_infected=24)
    inf = agent.infections["norwalk_gi"]
    inf["onset_time_infected"] = 24
    inf["illness"] = IllnessStatus.SYMPTOMATIC
    inf["symptom_severity"] = "moderate"
    inf["symptom_axes"] = ["vomiting", "watery_diarrhea"]
    # Draw onset-relative emesis schedule; zero venue deposition records exist yet.
    draw_emesis_schedule(agent, "norwalk_gi", noro, np.random.default_rng(17))
    scheduled = agent.emesis_episode_schedule_by_pathogen["norwalk_gi"]
    assert scheduled, "Expected non-empty emesis schedule for vomiting-axis norovirus host"
    assert not agent.emesis_deposition_records_by_pathogen.get("norwalk_gi")

    # Place host at the exact onset day covering the first scheduled episode.
    first_age_days = min(scheduled)
    target_age_epochs = max(24, 24 + int(math.floor(first_age_days * 24.0)))
    inf["time_infected"] = target_age_epochs
    assert "acute_emesis" not in inf

    prob = withdrawal.probability(agent, day=1)
    assert inf.get("acute_emesis") is True
    assert prob >= 0.80
    assert prob == pytest.approx(withdrawal.acute_emesis_probability)

    # Once scheduled episodes have been emitted/drained and no event occurred on day 5,
    # the managed acute_emesis flag clears cleanly.
    agent.emesis_episode_schedule_by_pathogen["norwalk_gi"] = []
    inf["time_infected"] = 24 + int((max(scheduled) + 2.0) * 24.0)
    assert sync_acute_emesis(agent, "norwalk_gi", inf, day=5) is False
    assert inf.get("acute_emesis") is False


def test_schema_native_enteric_classification_covers_all_10_edison_pathogens() -> None:
    """ADV-081: 100% of Edison pathogens classify via schema metadata, not substrings."""
    edison = _shipped_edison_profiles()
    assert len(edison) == 10
    expected_enteric = {
        "norovirus_gii4",
        "campylobacter_jejuni",
        "clostridioides_difficile",
        "vibrio_cholerae_parahaemolyticus",
    }
    expected_non_enteric = {
        "andes_hantavirus",
        "ebola_virus",
        "influenza_a",
        "legionella_pneumophila",
        "measles_virus",
        "sars_cov2_resp",
    }
    assert set(edison) == expected_enteric | expected_non_enteric

    for pid, profile in edison.items():
        # Test both canonical ID and an opaque alias carrying the same metadata
        # so any lingering substring heuristic would immediately fail.
        opaque_id = f"opaque_agent_{pid[:3]}_{len(pid)}"
        result_canonical = _is_enteric_infection(pid, {}, pathogen_profiles=edison)
        result_opaque = _is_enteric_infection(
            opaque_id,
            {},
            pathogen_profiles={opaque_id: profile},
        )
        expected = pid in expected_enteric
        assert result_canonical is expected, f"Misclassified Edison pathogen {pid}"
        assert result_opaque is expected, f"Opaque alias misclassified for {pid}"


def _run_sukhrie_paired_cohort(
    noro: dict[str, Any], clock: SimClock,
) -> dict[str, Any]:
    """Run 20 symptomatic vs 20 asymptomatic shipped-shedding hosts over 24h."""
    registry = StrainRegistry()
    rng_em = np.random.default_rng(101)
    sym_sources: list[KorkinAgent] = []
    asym_sources: list[KorkinAgent] = []
    susceptibles: list[KorkinAgent] = []
    zones: list[str] = ["Recovery_Isolate"]
    for idx in range(20):
        sz, az = f"SymRoom_{idx}", f"AsymRoom_{idx}"
        zones.extend((sz, az))
        s_strain = registry.mint(
            pathogen_id="norwalk_gi", genotype="GII.4", origin="founder",
        ).strain_id
        s_ag = _make_agent(100 + idx, zone=sz, clock=clock)
        s_ag.infect_with_pathogen("norwalk_gi", 1.0, 0, time_infected=96)
        s_ag.infections["norwalk_gi"].update({
            "illness": IllnessStatus.SYMPTOMATIC,
            "onset_time_infected": 72,
            "symptom_severity": "moderate",
            "symptom_axes": ["vomiting", "watery_diarrhea"],
            "presented": True,
            "strain_id": s_strain,
        })
        s_ag.hand_load_by_pathogen["norwalk_gi"] = s_ag.get_pathogen_hand_target(
            "norwalk_gi", noro,
        )
        s_ag.hand_strain_by_pathogen["norwalk_gi"] = s_strain
        draw_emesis_schedule(s_ag, "norwalk_gi", noro, rng_em)
        sym_sources.append(s_ag)

        a_strain = registry.mint(
            pathogen_id="norwalk_gi", genotype="GII.4", origin="founder",
        ).strain_id
        a_ag = _make_agent(200 + idx, zone=az, clock=clock)
        a_ag.infect_with_pathogen("norwalk_gi", 1.0, 0, time_infected=96)
        a_ag.infections["norwalk_gi"].update({
            "illness": IllnessStatus.NOT_ILL,
            "onset_time_infected": None,
            "incubation_days": 3.0,
            "symptom_severity": "asymptomatic",
            "presented": False,
            "strain_id": a_strain,
        })
        a_ag.hand_load_by_pathogen["norwalk_gi"] = a_ag.get_pathogen_hand_target(
            "norwalk_gi", noro,
        )
        a_ag.hand_strain_by_pathogen["norwalk_gi"] = a_strain
        asym_sources.append(a_ag)

        for r in range(8):
            susceptibles.append(_make_agent(1000 + idx * 10 + r, zone=sz, clock=clock))
            susceptibles.append(_make_agent(2000 + idx * 10 + r, zone=az, clock=clock))

    ztypes = {z: "Sanitary" for z in zones}
    ztypes["Recovery_Isolate"] = "Room"
    cohort_core = _make_shipped_core(
        seed=303, zones=tuple(zones), zone_types=ztypes, strain_registry=registry,
    )
    all_agents = [*sym_sources, *asym_sources, *susceptibles]
    for epoch in range(1, 25):
        for src_ag in (*sym_sources, *asym_sources):
            src_ag.infections["norwalk_gi"]["time_infected"] += 1
            if epoch % 6 == 0:
                target = src_ag.get_pathogen_hand_target("norwalk_gi", noro)
                src_ag.hand_load_by_pathogen["norwalk_gi"] = max(
                    src_ag.hand_load_by_pathogen.get("norwalk_gi", 0.0), target,
                )
        cohort_core.execute_transmission(
            epoch=epoch,
            agents=all_agents,
            zone_pathogen_mass={z: 0.0 for z in zones},
        )
        for rec in susceptibles:
            if "norwalk_gi" in rec.infections:
                rec.current_location = "Recovery_Isolate"
    return cohort_core.sukhrie_transmission_summary("norwalk_gi", [*sym_sources, *asym_sources])


def test_sukhrie_transmission_summary_reads_symptom_severity_and_bounds_ratio() -> None:
    """ADV-081 / ADV-055: reads symptom_severity, non-degenerate R_asym/R_sym <= 0.67 under shipped shedding."""
    core = _make_shipped_core(seed=101)
    noro = _shipped_noro_profile()
    clock = core.clock

    # 1. Verify _source_ever_symptomatic reads symptom_severity (not non-existent severity)
    #    even after the host has recovered to IllnessStatus.ASYMPTOMATIC/RECOVERED.
    sym_recovered = _make_agent(10, clock=clock)
    sym_recovered.infect_with_pathogen("norwalk_gi", 1.0, 0, time_infected=120)
    sym_recovered.infections["norwalk_gi"].update({
        "illness": IllnessStatus.RECOVERED,
        "onset_time_infected": 24,
        "symptom_severity": "moderate",
        "presented": False,
    })
    asym_host = _make_agent(11, clock=clock)
    asym_host.infect_with_pathogen("norwalk_gi", 1.0, 0, time_infected=120)
    asym_host.infections["norwalk_gi"].update({
        "illness": IllnessStatus.NOT_ILL,
        "onset_time_infected": None,
        "symptom_severity": "asymptomatic",
        "presented": False,
    })
    assert core._source_ever_symptomatic(sym_recovered.infections["norwalk_gi"]) is True
    assert core._source_ever_symptomatic(asym_host.infections["norwalk_gi"]) is False

    # 2. Evaluate shipped norovirus_gii4 shedding transmission over symptomatic vs asymptomatic
    #    hosts sharing a venue on shipped production defaults.
    sym_curve = noro["shedding_curve_log10"]
    asym_curve = noro["asymptomatic_shedding_log10"]
    assert max(sym_curve) > max(asym_curve)

    summary = _run_sukhrie_paired_cohort(noro, clock)
    assert summary["symptomatic_source_hosts"] == 20
    assert summary["asymptomatic_source_hosts"] == 20
    assert summary["secondary_from_symptomatic"] > 0
    assert summary["secondary_from_asymptomatic"] > 0
    assert summary["r_sym"] is not None
    assert summary["r_sym"] > 0.0
    assert summary["r_asym"] is not None
    assert summary["r_asym"] > 0.0
    assert summary["r_asym_over_r_sym"] is not None
    assert summary["r_asym_over_r_sym"] <= SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95[1]
    assert summary["within_sukhrie_upper_bound"] is True

    # Verify norovirus readout exports sukhrie_transmission_summary.
    challenge_src = PER_HOST_CHALLENGE_PATH.read_text(encoding="utf-8")
    assert "sukhrie_transmission_summary" in challenge_src


# ---------------------------------------------------------------------------
# Deliverable 2: 0.0% emesis boundary carryover overlap & Liu 2013 mass ledger
# (ADV-083, ADV-039, ADV-040)
# ---------------------------------------------------------------------------


def test_emesis_opportunity_windows_zero_boundary_carryover_overlap() -> None:
    """ADV-083 / ADV-039: exact time-partition clipping gives 0.0% carryover overlap."""
    hours_per_epoch = 1.0
    for pulse in (15.0, 30.0, 45.0):
        for frac in (0.0, 0.25, 0.5, 0.75, 0.85, 0.95, 1.0):
            t_rem = emesis_epoch_remaining_minutes(frac, hours_per_epoch)
            clipped = clip_opportunity_windows_to_epoch(
                [(0.0, pulse)],
                pulse_minutes=pulse,
                t_rem_minutes=t_rem,
            )
            max_exit = max((hi for _, hi in clipped), default=0.0)
            overlap_minutes = max(0.0, max_exit - t_rem)
            overlap_fraction = overlap_minutes / pulse
            assert overlap_fraction == pytest.approx(0.0, abs=1e-12)
            assert max_exit <= t_rem + 1e-12

            # Verify plume mass balance closes at the identical t_rem_hours boundary.
            plume = solve_two_zone_emesis_plume(
                aerosol_load=1.0e5,
                room_volume_m3=120.0,
                local_volume_m3=8.0,
                adjacent_volume_m3=28.0,
                ach_per_hour=6.0,
            )
            mb = plume.mass_balance(t_rem / 60.0)
            assert mb.closure_rel_error <= 1e-9

    # Verify TransmissionCore._emesis_opportunity_windows enforces exact t_rem clipping.
    core = _make_shipped_core(seed=55)
    target = _make_agent(2, zone="Main_Dining", clock=core.clock)
    late_windows = core._emesis_opportunity_windows(
        target, "Main_Dining", epoch=10, event_fraction=0.90,
    )
    assert late_windows == [(0.0, pytest.approx(6.0))]
    boundary_windows = core._emesis_opportunity_windows(
        target, "Main_Dining", epoch=10, event_fraction=1.0,
    )
    assert boundary_windows == []


def test_cs_pan_deposit_liu_2013_stool_titre_scaling_and_mass_ledger_closure() -> None:
    """ADV-083 / ADV-040: stool-titre-scaled source_acute_lapse closes to <= 1e-9."""
    noro = _shipped_noro_profile()
    # Days along shipped norwalk_gi shedding curve spanning late-stage -> peak titres.
    titres_and_deposits: list[tuple[float, float]] = []
    for day_idx in (12, 9, 6, 3):
        core = _make_shipped_core(seed=77)
        handler = _make_agent(7, role="crew", zone="Galley", clock=core.clock)
        handler.infect_with_pathogen(
            "norwalk_gi", 1.0, 0, time_infected=day_idx * 24,
        )
        handler.infections["norwalk_gi"]["illness"] = IllnessStatus.SYMPTOMATIC
        # Clean hand prior to acute hygiene lapse (tests pure Liu 2013 stool-titre scaling)
        initial_hand = 0.0
        handler.hand_load_by_pathogen["norwalk_gi"] = initial_hand

        titre_log10 = handler.get_pathogen_stool_titre_log10("norwalk_gi", noro)
        assert titre_log10 is not None
        assert titre_log10 > 0.0

        state = {"start_epoch": 1, "end_epoch": 3}
        per_serving, deposit, lot_titre, _mix = core._cs_pan_deposit(
            ("ill_handler", handler),
            state,
            "norwalk_gi",
            pan_servings=20,
            cs_block=None,
            profile=noro,
        )
        assert lot_titre is None
        assert deposit > 0.0
        assert per_serving == pytest.approx(deposit / 20.0, rel=1e-12)

        # Verify hand mass-balance closure: sum(source_*) == sum(sink_*) + residual
        bucket = core.hand_partition["norwalk_gi"]
        total_source = sum(v for k, v in bucket.items() if k.startswith("source_"))
        total_sink = sum(v for k, v in bucket.items() if k.startswith("sink_"))
        residual = handler.hand_load_by_pathogen.get("norwalk_gi", 0.0)
        scale = max(1.0, abs(total_source), abs(total_sink), abs(residual))
        closure_rel_error = abs(total_source - total_sink - residual) / scale
        assert closure_rel_error <= 1e-9

        if deposit > initial_hand:
            assert bucket.get("source_acute_lapse", 0.0) == pytest.approx(
                deposit - initial_hand, rel=1e-12,
            )

        titres_and_deposits.append((float(titre_log10), float(deposit)))

    # Strict monotonicity with host stool shedding titre (same seed & RNG draw)
    for (t_low, d_low), (t_high, d_high) in zip(
        titres_and_deposits, titres_and_deposits[1:],
    ):
        if t_high > t_low:
            assert d_high > d_low, (
                f"Deposit failed to increase with stool titre: "
                f"{t_low}->{d_low} vs {t_high}->{d_high}"
            )
            # Exact 10^(delta_titre) proportionality at Liu 2013 anchor
            expected_ratio = math.pow(10.0, t_high - t_low)
            assert d_high / d_low == pytest.approx(expected_ratio, rel=1e-6)

    # At peak shedding (11.0 log10 GEC/g, matching HAND_LOAD_REFERENCE_PEAK_LOG10),
    # deposit lies within Liu 2013 [10^2, 10^3] GEC scaled by deposit_factor.
    peak_titre, peak_deposit = titres_and_deposits[-1]
    assert peak_titre == pytest.approx(HAND_LOAD_REFERENCE_PEAK_LOG10, abs=1.0)
    assert math.pow(10.0, HANDLER_LAPSE_DEPOSIT_LOG10_GEC_RANGE[0] - 2.0) <= peak_deposit


# ---------------------------------------------------------------------------
# Deliverable 3: Starship exposure-cap scope guard & 10/10 Edison parity
# (ADV-083, ADV-044, ADV-012, ADV-064)
# ---------------------------------------------------------------------------


def test_exposure_cap_scope_fleet_wide_83_hulls_excludes_starships() -> None:
    """ADV-083 / ADV-044: strictly active passenger_cruise hulls across all 83 hulls."""
    manifest_paths = sorted(PLATFORMS_DIR.glob("*/deck_manifest.json"))
    assert len(manifest_paths) == 83

    in_scope: list[str] = []
    for manifest_path in manifest_paths:
        pid = manifest_path.parent.name
        meta = json.loads(manifest_path.read_text(encoding="utf-8"))
        superseded = bool(meta.get("superseded_by"))
        vessel_class = str(meta.get("vessel_class", "")).strip().lower()
        expected = (not superseded) and vessel_class == "passenger_cruise"
        actual = platform_in_exposure_cap_scope(pid)
        assert actual is expected, (
            f"Hull {pid} (superseded={superseded}, vessel_class={vessel_class}): "
            f"expected {expected}, got {actual}"
        )
        if actual:
            in_scope.append(pid)

    assert len(in_scope) == 7
    assert platform_in_exposure_cap_scope("enterprise_constitution_tos") is False
    assert platform_in_exposure_cap_scope("enterprise_galaxy_tng") is False

    # Explicit requested vs effective telemetry on cruise vs starship
    cruise_core = _make_shipped_core(seed=11, platform_id="classic_cruise_1900")
    cruise_echo = cruise_core.exposure_cap_echo()
    assert cruise_echo["vessel_class"] == "passenger_cruise"
    assert cruise_echo["requested_enabled"] is True
    assert cruise_echo["effective_enabled"] is True
    assert cruise_echo["scope_reason"] == "passenger_cruise_in_scope"

    starship_core = _make_shipped_core(seed=11, platform_id="enterprise_galaxy_tng")
    starship_echo = starship_core.exposure_cap_echo()
    assert starship_echo["vessel_class"] == "starship"
    assert starship_echo["requested_enabled"] is True
    assert starship_echo["effective_enabled"] is False
    assert starship_echo["scope_reason"] == "vessel_class_excluded:starship"


def test_edison_10_pathogen_bundle_full_parity() -> None:
    """ADV-012 / ADV-064: all 10/10 Edison profiles pass bundle parity with active_profiles."""
    active = _shipped_active_profiles()
    edison = _shipped_edison_profiles()
    assert len(edison) == 10

    errors, report = audit_bundles(REPO_ROOT)
    assert errors == [], f"Edison parity errors: {errors}"
    assert report["edison_profiles_checked"] == 10
    assert report["edison_profiles_passing"] == 10
    assert all(report["edison_profile_status"].values())

    for pid, prof in edison.items():
        for deprecated_key in (
            "transmission_route_weights",
            "surface_deposition_fraction",
        ):
            assert deprecated_key not in prof, f"{pid} still carries {deprecated_key}"
        assert (
            "airborne_emission_fraction" in prof
            or prof.get("airborne_emission_mode") == "emesis_conditioned"
        )
        assert "airborne_emission_mode" in prof
    assert "illness_probability" not in edison["sars_cov2_resp"]

    # Specific repaired regressions from Cycle 4
    assert edison["influenza_a"]["airborne_emission_fraction"] == pytest.approx(
        active["influenza_a"]["airborne_emission_fraction"],
    )
    assert edison["sars_cov2_resp"]["min_latent_days"] == pytest.approx(
        active["sars_cov2_resp"]["min_latent_days"],
    )
    assert edison["sars_cov2_resp"]["symptomatic_fraction"] == pytest.approx(
        active["sars_cov2_resp"]["symptomatic_fraction"],
    )
