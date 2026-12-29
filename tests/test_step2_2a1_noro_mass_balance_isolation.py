"""Step 2 Track 2A-1 tests: Norovirus wet-unit mass balance, register governance,
emesis plume physics, and enteric-only hand-wash isolation (ADV-116, ADV-007, ADV-013, ADV-089).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from engines.emesis_plume import (
    EMESIS_ADJACENT_VOLUME_BRACKET_M3,
    EMESIS_LOCAL_VOLUME_BRACKET_M3,
    EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
    EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H,
    interzonal_exchange_beta_m3_per_h,
    near_field_clearance_time_seconds,
    solve_two_zone_emesis_plume,
)
from engines.fomite_surfaces import PerSurfaceFomiteState
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    KorkinAgent,
)
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    CABIN_WET_UNIT_EXHAUST_M3H,
    CABIN_WET_UNIT_VOLUME_M3,
    DEFAULT_FLUSH_AEROSOL_FRACTION,
    DEFAULT_FLUSH_CABIN_WET_UNIT_EXHAUST,
    DEFAULT_SANITARY_EXIT_DOOR_RECONTAMINATION_PROB,
    DIARRHOEA_AXIS,
    EMESIS_AEROSOL_FRACTION_RANGE,
    EMESIS_DETECTABLE_MIN_EPISODES,
    EMESIS_DETECTABLE_MIN_EPISODES_REGISTERED_RANGE,
    EMESIS_TITRE_GEC_PER_ML_RANGE,
    EMESIS_VOLUME_ML_RANGE,
    FLUSH_AEROSOL_FRACTION_BOUNDS,
    FLUSH_STOOL_MASS_G,
    FORMED_STOOL_BOWL_DISPERSION_FRACTION,
    FORMED_STOOL_BOWL_DISPERSION_FRACTION_RANGE,
    SANITARY_EXHAUST_M3H_PER_WC,
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
    cabin_wet_unit_mass_balance,
)
from simulation_utils.launch_gate.tier15_anticheat import (
    load_registered_parameter_tokens,
    validate_enteric_cross_pathogen_isolation,
    validate_parameter_provenance_and_frozen_sweeps,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PATHOGEN = "norwalk_gi"
HEAD = "Sanitary_Public_1"
THEATER = "Main_Theater"
CABIN_ZONE = "Cabin_Corridor_5"
COMPARTMENT = f"{CABIN_ZONE}::cabin1"


def _noro_profile() -> dict[str, object]:
    return {
        "category": "enteric",
        "shedding_curve_log10": [11.0] * 14,
        "stool_events_per_day": {"symptomatic": 5.63, "asymptomatic": 1.0},
        "airborne_emission_mode": "emesis_conditioned",
        "environmental_release_log10_per_day": -7.0,
        "route_efficiency_multipliers": {
            "emesis_aerosol": 0.20,
            "flush_aerosol": 0.20,
        },
        "dose_response": {"model": "beta_poisson", "alpha": 0.111, "beta": 32.81},
    }


def _resp_profile() -> dict[str, object]:
    return {
        "category": "respiratory",
        "shedding_curve_log10": [8.0] * 14,
    }


def _make_agent(aid: int, location: str = CABIN_ZONE) -> KorkinAgent:
    agent = KorkinAgent(
        aid,
        "passenger",
        False,
        CABIN_ZONE,
        "MainDining",
        THEATER,
        "Casino",
        ["Free"] * 24,
        gender="male",
    )
    agent.current_location = location
    agent.cabin_mate_ids = frozenset()
    return agent


def _make_core(
    tx_overrides: dict[str, object] | None = None,
    *,
    profiles: dict[str, dict[str, object]] | None = None,
    seed: int = 42,
    epoch_duration_hours: float = 1.0,
) -> TransmissionCore:
    tx: dict[str, object] = {"sanitary_visit_mode": "dwell_weighted"}
    if tx_overrides:
        tx.update(tx_overrides)
    return TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={HEAD: 18.63, THEATER: 1500.0, CABIN_ZONE: 800.0},
        zone_types={HEAD: "Sanitary", THEATER: "Free", CABIN_ZONE: "Cabin_Corridor"},
        zone_floor_areas={HEAD: 8.1, THEATER: 300.0},
        sanitary_zone_map={THEATER: {"male": HEAD}},
        pathogen_profiles=profiles if profiles is not None else {PATHOGEN: _noro_profile()},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=epoch_duration_hours, mode=HOURS)),
        cfg={"transmission": tx},
    )


# ---------------------------------------------------------------------------
# Goal 1: ADV-116 En-suite negative-pressure wet-unit exhaust mass balance
# ---------------------------------------------------------------------------


def test_adv116_cabin_wet_unit_abiotic_mass_balance_closure() -> None:
    """Abiotic wet-unit exhaust closes analytically to <1e-12 with 0 living-air dump."""
    assert DEFAULT_FLUSH_CABIN_WET_UNIT_EXHAUST is True
    assert CABIN_WET_UNIT_VOLUME_M3 == pytest.approx(4.5)
    assert CABIN_WET_UNIT_EXHAUST_M3H == pytest.approx(SANITARY_EXHAUST_M3H_PER_WC)

    for load in (0.0, 1.0e3, 2.14e7):
        mb = cabin_wet_unit_mass_balance(load, hours=1.0)
        assert mb["wet_unit_ach"] == pytest.approx(118.9 / 4.5, rel=1e-12)
        assert mb["living_air_dumped"] == 0.0
        assert mb["closure_rel_error"] < 1e-12
        assert (
            mb["exhausted_overboard"]
            + mb["residual_wet_unit_end"]
            + mb["living_air_dumped"]
        ) == pytest.approx(load, rel=1e-12)
        if load > 0.0:
            # At 26.42 ACH over 1 hour, >99.9999999% exits overboard.
            assert mb["exhausted_overboard"] / load > 0.999999999


def test_adv116_default_wet_unit_exhaust_zero_cabin_living_air_dump_and_hvac_drain() -> None:
    """Default flush_cabin_wet_unit_exhaust=True yields 0 sleeping-cabin living-air dose and 0 HVAC drain."""
    core = _make_core({"flush_aerosol_fraction": 1e-7}, seed=11)
    assert core.flush_cabin_wet_unit_exhaust is True

    shedder = _make_agent(1, CABIN_ZONE)
    shedder.clock = core.clock
    shedder.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=0)
    shedder.infections[PATHOGEN]["onset_time_infected"] = 0
    shedder.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    shedder.infections[PATHOGEN]["symptom_axes"] = {DIARRHOEA_AXIS: True}
    shedder.cabin_mate_ids = frozenset({2})

    mate = _make_agent(2, CABIN_ZONE)
    mate.cabin_mate_ids = frozenset({1})

    emitted = core._emit_flush(
        shedder, PATHOGEN, core.pathogen_profiles[PATHOGEN], COMPARTMENT,
    )
    assert emitted > 0.0
    # Cabin wet-unit flush vents overboard rather than entering inter-zone HVAC drain.
    assert core.drain_flush_aerosol(PATHOGEN) == {}

    matrix = ContactTracingMatrix(epoch=0)
    agent_doses: dict[int, float] = {}
    core._pathway_flush_aerosol(
        0,
        {CABIN_ZONE: [shedder, mate]},
        agent_doses,
        matrix,
        None,
        pathogen_id=PATHOGEN,
    )
    assert agent_doses.get(2, 0.0) == 0.0
    assert matrix.flush_aerosol_exposures == []
    assert core.sanitary_telemetry["cabin_living_air_aerosol_dumped"] == 0.0
    assert core.sanitary_telemetry["cabin_wet_unit_flush_events"] == 1
    expected_exh = cabin_wet_unit_mass_balance(emitted, hours=1.0)["exhausted_overboard"]
    assert core.sanitary_telemetry["cabin_wet_unit_aerosol_exhausted"] == pytest.approx(
        expected_exh, rel=1e-12,
    )


def test_adv116_wet_unit_exhaust_rejects_non_bool() -> None:
    for bad in (1, 0, "true", None):
        with pytest.raises(ValueError, match="flush_cabin_wet_unit_exhaust"):
            _make_core({"flush_cabin_wet_unit_exhaust": bad})


# ---------------------------------------------------------------------------
# Goal 2: ADV-013 / ADV-116 Parameter register, retirement & sibling tokens
# ---------------------------------------------------------------------------


def test_adv013_retired_unregistered_defaults_and_span_validation() -> None:
    """Verify 2e-6, 0.02, and k=1 are retired from active engine defaults."""
    assert DEFAULT_FLUSH_AEROSOL_FRACTION == 0.0
    assert FLUSH_AEROSOL_FRACTION_BOUNDS == (1e-9, 1e-3)
    assert FORMED_STOOL_BOWL_DISPERSION_FRACTION != pytest.approx(0.02, abs=1e-6)
    lo, hi = FORMED_STOOL_BOWL_DISPERSION_FRACTION_RANGE
    assert lo == pytest.approx(0.01, rel=1e-12)
    assert hi == pytest.approx(math.pow(10.0, -1.5), rel=1e-12)
    assert FORMED_STOOL_BOWL_DISPERSION_FRACTION == pytest.approx(
        math.pow(10.0, -1.75), rel=1e-12,
    )
    assert EMESIS_DETECTABLE_MIN_EPISODES == 3
    assert EMESIS_DETECTABLE_MIN_EPISODES_REGISTERED_RANGE == (2, 3)

    # Valid override inside registered Grade-B span propagates to _flush_dispersion_fraction.
    core_lo = _make_core({"formed_stool_bowl_dispersion_fraction": lo})
    core_hi = _make_core({"formed_stool_bowl_dispersion_fraction": hi})
    uninfected = _make_agent(99)
    assert core_lo._flush_dispersion_fraction(uninfected, PATHOGEN) == pytest.approx(lo)
    assert core_hi._flush_dispersion_fraction(uninfected, PATHOGEN) == pytest.approx(hi)

    for bad in (0.005, 0.05, True, float("nan")):
        with pytest.raises(ValueError, match="formed_stool_bowl_dispersion_fraction"):
            _make_core({"formed_stool_bowl_dispersion_fraction": bad})


def test_adv013_register_parses_all_step2_noro_and_covid_sibling_tokens() -> None:
    """Every Step 2 Noro and sibling 2B-2 COVID token parses via Tier 1.5 and Hilton prose is reconciled."""
    tokens = load_registered_parameter_tokens(REPO_ROOT)
    expected_noro = {
        "flush_cabin_wet_unit_exhaust",
        "formed_stool_bowl_dispersion_fraction",
        "flush_aerosol_fraction",
        "sanitary_exit_door_recontamination_prob",
        "emesis_detectable_min_episodes",
        "sanitary_exit_hand_wash",
        "flush_aerosol_exhaust_overboard",
        "air_speed_m_per_hour",
    }
    expected_covid_2b2 = {
        "pcr_sensitivity_mode",
        "pcr_ct_coupled",
        "post_day21_rna_clearance_tail",
        "puhach_viable_exponent",
        "within_host_correlation",
        "subclinical_predicate_mode",
        "dp_pass1_never_swabbed_only",
        "dp_feb19_21_disembarkation",
    }
    missing = sorted((expected_noro | expected_covid_2b2) - tokens)
    assert not missing, f"Missing Step 2 tokens in register: {missing}"

    # Verify Hilton 2025 prose contradiction is reconciled.
    reg_text = (REPO_ROOT / "docs/parameter_provenance_register.md").read_text(encoding="utf-8")
    hilton_lines = [line for line in reg_text.splitlines() if "Hilton" in line]
    assert hilton_lines, "Expected Hilton 2025 citations in register"
    for line in hilton_lines:
        assert "recorded, not adopted" not in line, line

    # Verify Tier 1.5 still bans single-point flush_aerosol_fraction=2e-6 and accepts sibling COVID tokens.
    res_ban = validate_parameter_provenance_and_frozen_sweeps(
        {"name": "ban_2e6", "arms": [{"arm_id": "a", "flush_aerosol_fraction": 2e-6}], "blocks": {"b": {}}},
        "b",
        repo_root=REPO_ROOT,
    )
    assert res_ban.passed is False

    res_covid = validate_parameter_provenance_and_frozen_sweeps(
        {
            "name": "covid_2b2_tokens",
            "parameter_overrides": {
                "pcr_sensitivity_mode": "ct_coupled_probit",
                "pcr_ct_coupled": True,
                "post_day21_rna_clearance_tail": True,
                "puhach_viable_exponent": 0.2403,
                "within_host_correlation": 0.5,
                "ct_coupled_residual_rho": 0.25,
                "subclinical_predicate_mode": "clinical_only",
                "dp_pass1_never_swabbed_only": True,
                "dp_feb19_21_disembarkation": True,
            },
            "blocks": {"b": {}},
        },
        "b",
        repo_root=REPO_ROOT,
    )
    assert res_covid.passed is True, res_covid.detail

    # ADV-141: phantom enum tokens and retired serial_swab_icc must fail closed.
    for bad_key, bad_val in (
        ("pcr_sensitivity_mode", "ct_coupled"),
        ("subclinical_predicate_mode", "parity_aligned"),
        ("serial_swab_icc", 0.825),
    ):
        res_bad = validate_parameter_provenance_and_frozen_sweeps(
            {
                "name": f"covid_bad_{bad_key}",
                "parameter_overrides": {bad_key: bad_val},
                "blocks": {"b": {}},
            },
            "b",
            repo_root=REPO_ROOT,
        )
        assert res_bad.passed is False, f"Expected fail-closed rejection for {bad_key}={bad_val!r}"


# ---------------------------------------------------------------------------
# Goal 3: ADV-007 Emesis plume quiescent residence & emesis > flush ordering
# ---------------------------------------------------------------------------


def test_adv007_quiescent_emesis_plume_residence_and_emesis_vs_flush_ordering() -> None:
    """Quiescent indoor NF exchange restores credible emesis residence and emesis > flush ordering."""
    beta_q = interzonal_exchange_beta_m3_per_h(2.88, EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H)
    tau_q = near_field_clearance_time_seconds(2.88, EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H)
    tau_legacy = near_field_clearance_time_seconds(2.88, EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H)

    # Quiescent seated dining/cabin NF exchange sits in Arnold et al. 2017 / Keil 2009 [18, 60] m^3/h.
    assert 18.0 <= beta_q <= 90.0
    assert tau_q == pytest.approx(10.0 * tau_legacy, rel=1e-12)
    assert 120.0 <= tau_q <= 300.0

    # Strict mass conservation (<1e-12) and [1.0, 2.88, 12.0] m^3 bracket monotonicity.
    local_ints: list[float] = []
    taus: list[float] = []
    for v_loc, v_adj in zip(
        EMESIS_LOCAL_VOLUME_BRACKET_M3, EMESIS_ADJACENT_VOLUME_BRACKET_M3, strict=True,
    ):
        plume = solve_two_zone_emesis_plume(
            aerosol_load=1000.0,
            room_volume_m3=1500.0,
            local_volume_m3=v_loc,
            adjacent_volume_m3=v_adj,
            ach_per_hour=6.0,
        )
        mb = plume.mass_balance(0.5)
        assert mb.closure_rel_error < 1e-12
        local_ints.append(plume.integrated_concentration("local", 0.0, 15.0))
        taus.append(plume.tau_nf_seconds)
    assert local_ints[0] > local_ints[1] > local_ints[2] > 0.0
    assert 0.0 < taus[0] < taus[1] < taus[2]

    # Exact expectation of log-uniform emesis aerosol load: E[V] * E[titre] * E[f_aero].
    def _log_unif_mean(lo: float, hi: float) -> float:
        return (hi - lo) / math.log(hi / lo)

    expected_emesis_load = (
        _log_unif_mean(*EMESIS_VOLUME_ML_RANGE)
        * _log_unif_mean(*EMESIS_TITRE_GEC_PER_ML_RANGE)
        * _log_unif_mean(*EMESIS_AEROSOL_FRACTION_RANGE)
    )
    dining_plume = solve_two_zone_emesis_plume(
        aerosol_load=expected_emesis_load,
        room_volume_m3=1500.0,
        local_volume_m3=2.88,
        adjacent_volume_m3=8.82,
        ach_per_hour=6.0,
    )
    # Effective dose to local dining bystander over 15 min (0.60 m^3/h breathing, 0.20 route efficiency).
    emesis_local_eff_dose = dining_plume.integrated_concentration("local", 0.0, 15.0) * 0.60 * 0.20

    # Compare against Johnson (2013) droplet-nuclei public-head flush (f = 3e-8, V = 18.63 m^3, 19.15 ACH, 155 s dwell)
    # and sleeping-cabin wet-unit flush (0.0 GEC).
    bowl_peak = (10.0 ** 11.0) * FLUSH_STOOL_MASS_G
    x_head = 19.15
    f_vent_head = (1.0 - math.exp(-x_head)) / x_head
    flush_public_johnson_eff_dose = (
        (bowl_peak * 3.0e-8 / 18.63) * f_vent_head * 0.60 * (155.0 / 3600.0) * 0.20
    )
    flush_cabin_wet_unit_eff_dose = cabin_wet_unit_mass_balance(bowl_peak * 3.0e-8)["living_air_dumped"]

    assert emesis_local_eff_dose > flush_public_johnson_eff_dose > flush_cabin_wet_unit_eff_dose == 0.0
    assert emesis_local_eff_dose > 5.0

    # Verify TransmissionCore propagates air_speed_m_per_hour config.
    core_q = _make_core()
    core_fast = _make_core(
        {"emesis_event_plume": {"mode": "event_pulse", "air_speed_m_per_hour": EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H}},
    )
    assert core_q.emesis_event_plume.air_speed_m_per_hour == pytest.approx(EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H)
    assert core_fast.emesis_event_plume.air_speed_m_per_hour == pytest.approx(EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H)


# ---------------------------------------------------------------------------
# Goal 4: ADV-089 Enteric-only hand-wash isolation & exit-door recontamination
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("resp_pid", ["sars_cov2_resp", "influenza_a"])
def test_adv089_sanitary_exit_hand_wash_zero_drift_on_respiratory_pathogens(resp_pid: str) -> None:
    """Enabling sanitary_exit_hand_wash produces exact 0.0% dose drift on respiratory pathogens."""
    for profiles in ({resp_pid: _resp_profile()}, {}):
        core_off = _make_core({"sanitary_exit_hand_wash": False}, profiles=profiles, seed=42)
        core_on = _make_core({"sanitary_exit_hand_wash": True}, profiles=profiles, seed=42)
        assert core_on._is_enteric_pathogen(resp_pid) is False

        agents_off = [_make_agent(i, HEAD) for i in range(1, 21)]
        agents_on = [_make_agent(i, HEAD) for i in range(1, 21)]
        doses_off: dict[int, float] = {}
        doses_on: dict[int, float] = {}
        core_off._deliver_sanitary_pooled_requests(
            [(a, 100.0, 0.05) for a in agents_off],
            HEAD, 1e6, 1.0, 1, doses_off, ContactTracingMatrix(epoch=1), None, resp_pid, None,
        )
        core_on._deliver_sanitary_pooled_requests(
            [(a, 100.0, 0.05) for a in agents_on],
            HEAD, 1e6, 1.0, 1, doses_on, ContactTracingMatrix(epoch=1), None, resp_pid, None,
        )
        assert sum(doses_off.values()) > 0.0
        assert doses_on == doses_off
        assert core_on.sanitary_telemetry["exit_wash_events"] == 0
        assert core_on.sanitary_telemetry["exit_door_recontamination_events"] == 0


def test_adv089_tier15_live_cross_pathogen_probe_passes_with_zero_drift() -> None:
    """Live Tier 1.5 enteric isolation gate passes with 0.0% drift on sars_cov2_resp and influenza_a."""
    res = validate_enteric_cross_pathogen_isolation(
        {"name": "noro_wash", "parameter_overrides": {"sanitary_exit_hand_wash": True}, "blocks": {"b": {}}},
        "b",
        repo_root=REPO_ROOT,
        force_probe=True,
    )
    assert res.passed is True, res.detail
    for pid in ("sars_cov2_resp", "influenza_a"):
        assert res.metrics["per_pathogen"][pid]["rel_drift_pct"] == pytest.approx(0.0)


def test_adv089_post_wash_exit_door_recontamination_ordering_and_mass_conservation() -> None:
    """Per-surface sanitary pickup washes pre-wash fixtures before adding post-wash door_lever pickup."""
    assert DEFAULT_SANITARY_EXIT_DOOR_RECONTAMINATION_PROB == 1.0

    def _run_case(wash_on: bool, door_prob: float) -> tuple[float, float, dict[str, float], dict[str, object], float]:
        core = _make_core(
            {
                "sanitary_exit_hand_wash": wash_on,
                "sanitary_exit_door_recontamination_prob": door_prob,
                "fomite_representation": "per_surface",
            },
            seed=42,
        )
        assert isinstance(core._per_surface, PerSurfaceFomiteState)
        core._per_surface.mass[(HEAD, PATHOGEN, "toilet_seat")] = 1.0e5
        core._per_surface.mass[(HEAD, PATHOGEN, "door_lever")] = 1.0e5
        core.surface_pools_by_pathogen[PATHOGEN] = {HEAD: 2.0e5}

        agents = [_make_agent(i, HEAD) for i in range(1, 31)]
        requests = [
            (a, {"toilet_seat": 400.0, "door_lever": 150.0}, 0.25)
            for a in agents
        ]
        doses: dict[int, float] = {}
        core._deliver_sanitary_requests_by_class(
            requests, HEAD, 10, doses, ContactTracingMatrix(epoch=10), None, PATHOGEN, None,
        )
        total_dose = sum(doses.values())
        residual_hand = sum(a.hand_load_by_pathogen.get(PATHOGEN, 0.0) for a in agents)
        remaining_surf = (
            core._per_surface.mass[(HEAD, PATHOGEN, "toilet_seat")]
            + core._per_surface.mass[(HEAD, PATHOGEN, "door_lever")]
        )
        return total_dose, residual_hand, dict(core.hand_partition[PATHOGEN]), dict(core.sanitary_telemetry), remaining_surf

    dose_no_wash, _, _, _, _ = _run_case(False, 1.0)
    dose_door_pull, hand_pull, part_pull, tel_pull, surf_pull = _run_case(True, 1.0)
    dose_hands_free, hand_hf, part_hf, tel_hf, surf_hf = _run_case(True, 0.0)

    # Ordering: hands-free (no exit-door recontamination) < pull-handle exit door < no handwash.
    assert 0.0 < dose_hands_free < dose_door_pull < dose_no_wash
    assert tel_pull["exit_wash_events"] > 5
    assert tel_pull["exit_door_recontamination_events"] == 30
    assert tel_pull["exit_door_recontamination_mass"] == pytest.approx(30 * 150.0, rel=1e-9)
    assert tel_hf["exit_door_recontamination_events"] == 0
    assert tel_hf["exit_door_recontamination_mass"] == 0.0

    # Exact EXTERNAL-SEQUESTER hand mass conservation AND surface pool conservation in both arms.
    for total_dose, res_hand, part, tel, rem_surf, expected_taken in (
        (dose_door_pull, hand_pull, part_pull, tel_pull, surf_pull, 30 * (400.0 + 150.0)),
        (dose_hands_free, hand_hf, part_hf, tel_hf, surf_hf, 30 * 400.0),
    ):
        assert part["source_delivered"] == pytest.approx(expected_taken, rel=1e-9)
        assert part["sink_wash_epoch"] == pytest.approx(tel["exit_wash_mass_removed"], rel=1e-9)
        assert part["sink_mouth_pickup"] == pytest.approx(total_dose, rel=1e-9)
        assert res_hand == pytest.approx(
            part["source_delivered"] - part["sink_wash_epoch"] - part["sink_mouth_pickup"],
            rel=1e-9,
        )
        assert rem_surf == pytest.approx(2.0e5 - expected_taken, rel=1e-9)

    for bad in (-0.1, 1.1, True, float("nan")):
        with pytest.raises(ValueError, match="sanitary_exit_door_recontamination_prob"):
            _make_core({"sanitary_exit_door_recontamination_prob": bad})


# ---------------------------------------------------------------------------
# PR #1601 review regressions (ADV-116 & ADV-089)
# ---------------------------------------------------------------------------


def test_adv116_multi_epoch_wet_unit_residual_carryover_and_closure() -> None:
    """PRRT_kwDOSl6Rac7JYzKA: wet-unit residual carries across short epochs and drains overboard with zero living-air/HVAC leak."""
    dt_h = 0.05  # 3-min short epoch -> exp(-26.4222 * 0.05) ~= 0.2668 residual after 1 epoch
    core = _make_core(
        {"flush_aerosol_fraction": 1e-6},
        seed=19,
        epoch_duration_hours=dt_h,
    )
    shedder = _make_agent(1, CABIN_ZONE)
    shedder.clock = core.clock
    shedder.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=0)
    shedder.infections[PATHOGEN]["onset_time_infected"] = 0
    shedder.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    shedder.infections[PATHOGEN]["symptom_axes"] = {DIARRHOEA_AXIS: True}
    shedder.cabin_mate_ids = frozenset({2})

    mate = _make_agent(2, CABIN_ZONE)
    mate.cabin_mate_ids = frozenset({1})

    ach = CABIN_WET_UNIT_EXHAUST_M3H / CABIN_WET_UNIT_VOLUME_M3
    decay = math.exp(-ach * dt_h)

    # Epoch 0: flush emits M0; >25% residual stays in wet-unit-only state.
    m0 = core._emit_flush(
        shedder, PATHOGEN, core.pathogen_profiles[PATHOGEN], COMPARTMENT,
    )
    assert m0 > 0.0
    doses0: dict[int, float] = {}
    core._pathway_flush_aerosol(
        0, {CABIN_ZONE: [shedder, mate]}, doses0, ContactTracingMatrix(epoch=0),
        None, pathogen_id=PATHOGEN,
    )
    r0 = core.cabin_wet_unit_residual_mass(PATHOGEN, COMPARTMENT)
    assert r0 == pytest.approx(m0 * decay, rel=1e-12)
    assert r0 > 0.25 * m0
    assert (
        core.sanitary_telemetry["cabin_wet_unit_aerosol_exhausted"] + r0
    ) == pytest.approx(m0, rel=1e-12)
    assert core.sanitary_telemetry["cabin_wet_unit_flush_events"] == 1
    assert core.sanitary_telemetry["cabin_living_air_aerosol_dumped"] == 0.0
    assert doses0.get(2, 0.0) == 0.0
    assert core.drain_flush_aerosol(PATHOGEN) == {}

    # Epoch 1: zero new flushes -> residual continues exhausting overboard.
    doses1: dict[int, float] = {}
    core._pathway_flush_aerosol(
        1, {CABIN_ZONE: [shedder, mate]}, doses1, ContactTracingMatrix(epoch=1),
        None, pathogen_id=PATHOGEN,
    )
    r1 = core.cabin_wet_unit_residual_mass(PATHOGEN, COMPARTMENT)
    assert 0.0 < r1 < r0
    assert r1 == pytest.approx(r0 * decay, rel=1e-12)
    assert (
        core.sanitary_telemetry["cabin_wet_unit_aerosol_exhausted"] + r1
    ) == pytest.approx(m0, rel=1e-12)
    assert core.sanitary_telemetry["cabin_wet_unit_flush_events"] == 1
    assert core.sanitary_telemetry["cabin_living_air_aerosol_dumped"] == 0.0
    assert doses1.get(2, 0.0) == 0.0
    assert core.drain_flush_aerosol(PATHOGEN) == {}

    # Epoch 2: second flush M2 combines with residual R1; exact closure holds.
    m2 = core._emit_flush(
        shedder, PATHOGEN, core.pathogen_profiles[PATHOGEN], COMPARTMENT,
    )
    assert m2 > 0.0
    doses2: dict[int, float] = {}
    core._pathway_flush_aerosol(
        2, {CABIN_ZONE: [shedder, mate]}, doses2, ContactTracingMatrix(epoch=2),
        None, pathogen_id=PATHOGEN,
    )
    r2 = core.cabin_wet_unit_residual_mass(PATHOGEN, COMPARTMENT)
    assert r2 == pytest.approx((r1 + m2) * decay, rel=1e-12)
    assert (
        core.sanitary_telemetry["cabin_wet_unit_aerosol_exhausted"] + r2
    ) == pytest.approx(m0 + m2, rel=1e-12)
    assert core.sanitary_telemetry["cabin_wet_unit_flush_events"] == 2
    assert core.sanitary_telemetry["cabin_living_air_aerosol_dumped"] == 0.0
    assert doses2.get(2, 0.0) == 0.0
    assert core.drain_flush_aerosol(PATHOGEN) == {}

    # Epochs 3-7: zero new flushes -> wet-unit residual monotonically drains overboard.
    prev_r = r2
    for ep in range(3, 8):
        doses_ep: dict[int, float] = {}
        core._pathway_flush_aerosol(
            ep, {CABIN_ZONE: [shedder, mate]}, doses_ep, ContactTracingMatrix(epoch=ep),
            None, pathogen_id=PATHOGEN,
        )
        cur_r = core.cabin_wet_unit_residual_mass(PATHOGEN, COMPARTMENT)
        assert cur_r < prev_r
        assert (
            core.sanitary_telemetry["cabin_wet_unit_aerosol_exhausted"] + cur_r
        ) == pytest.approx(m0 + m2, rel=1e-12)
        assert core.sanitary_telemetry["cabin_living_air_aerosol_dumped"] == 0.0
        assert doses_ep.get(2, 0.0) == 0.0
        assert core.drain_flush_aerosol(PATHOGEN) == {}
        prev_r = cur_r


def test_adv089_pooled_surfaces_reject_explicit_exit_door_recontamination_prob() -> None:
    """PRRT_kwDOSl6Rac7JYzKw: explicit door-recontamination prob fails closed on pooled sanitary surfaces."""
    for prob in (0.0, 0.5, 1.0):
        with pytest.raises(ValueError, match="fixture-level sanitary surfaces"):
            _make_core({
                "fomite_representation": "pooled",
                "sanitary_exit_hand_wash": True,
                "sanitary_exit_door_recontamination_prob": prob,
            })

    # Pooled surfaces without explicit door-recontamination prob stay valid.
    core_pooled = _make_core({
        "fomite_representation": "pooled",
        "sanitary_exit_hand_wash": True,
    })
    assert core_pooled.fomite_representation == "pooled"
    assert core_pooled._per_surface is None
    assert core_pooled.sanitary_exit_hand_wash is True

    # Fixture-level representations accept explicit door-recontamination prob cleanly.
    for rep in ("per_surface", "item_instances"):
        core_fix = _make_core({
            "fomite_representation": rep,
            "sanitary_exit_hand_wash": True,
            "sanitary_exit_door_recontamination_prob": 0.0,
        })
        assert core_fix.fomite_representation == rep
        assert core_fix.sanitary_exit_door_recontamination_prob == 0.0


@pytest.mark.parametrize("representation", ["per_surface", "item_instances"])
def test_adv089_zero_pickup_hands_free_visit_still_washes_existing_hand_load(
    representation: str,
) -> None:
    """PRRT_kwDOSl6Rac7JYzLL: hands-free exit still washes existing hand load without recording a spurious transfer."""
    core = _make_core(
        {
            "fomite_representation": representation,
            "sanitary_exit_hand_wash": True,
            "sanitary_exit_door_recontamination_prob": 0.0,
        },
        seed=53,
    )
    assert core._per_surface is not None
    visitor = _make_agent(10, THEATER)
    initial_hand = 1000.0
    visitor.hand_load_by_pathogen[PATHOGEN] = initial_hand
    # Force deterministic compliance so wash always fires on this single visitor.
    core._sanitary_exit_wash_compliance[visitor.agent_id] = 1.0

    door_mass = 5000.0
    core.surface_pools_by_pathogen[PATHOGEN] = {HEAD: door_mass}
    matrix = ContactTracingMatrix(epoch=4)
    doses: dict[int, float] = {}

    if representation == "per_surface":
        core._per_surface.mass[(HEAD, PATHOGEN, "door_lever")] = door_mass
        requests = [(visitor, {"door_lever": 250.0}, 155.0 / 3600.0)]
        core._deliver_sanitary_requests_by_class(
            requests, HEAD, 4, doses, matrix, None, PATHOGEN, None,
        )
        rem_door = core._per_surface.mass[(HEAD, PATHOGEN, "door_lever")]
    else:
        door_key = (HEAD, PATHOGEN, "door_lever", 0)
        core._per_surface.mass[door_key] = door_mass
        requests = [(visitor, {door_key: 250.0}, 155.0 / 3600.0)]
        core._deliver_sanitary_requests_by_instance(
            requests, HEAD, 4, doses, matrix, None, PATHOGEN, None,
        )
        rem_door = core._per_surface.mass[door_key]

    post_hand = visitor.hand_load_by_pathogen[PATHOGEN]
    # Hilton 2025 field LRV [0.45, 0.55] applied to existing 1000 GEC hand load.
    assert initial_hand * math.pow(10.0, -0.55) <= post_hand <= initial_hand * math.pow(10.0, -0.45)
    washed = initial_hand - post_hand
    assert core.sanitary_telemetry["exit_wash_events"] == 1
    assert core.sanitary_telemetry["exit_wash_mass_removed"] == pytest.approx(washed, rel=1e-12)
    assert core.hand_partition[PATHOGEN]["sink_wash_epoch"] == pytest.approx(washed, rel=1e-12)
    # No spurious surface transfer or mouth pickup recorded, and door_lever untouched.
    assert core.hand_partition[PATHOGEN].get("source_delivered", 0.0) == 0.0
    assert core.hand_partition[PATHOGEN].get("sink_mouth_pickup", 0.0) == 0.0
    assert doses == {}
    assert matrix.environmental_exposures == []
    assert matrix.fomite_trailing_exposures == []
    assert core.sanitary_telemetry["recipients"] == 0
    assert core.sanitary_telemetry["exit_door_recontamination_events"] == 0
    assert rem_door == pytest.approx(door_mass, rel=1e-12)


@pytest.mark.parametrize("representation", ["per_surface", "item_instances"])
@pytest.mark.parametrize("resp_pathogen", ["sars_cov2_resp", "influenza_a"])
def test_adv089_mixed_enteric_respiratory_zero_drift_under_fixture_hands_free_exit(
    representation: str,
    resp_pathogen: str,
) -> None:
    """PRRT_kwDOSl6Rac7JYzLo: mixed enteric + respiratory run has exact 0.0% respiratory drift across wash/hands-free arms."""
    def _run_mixed_arm(hand_wash: bool, door_prob: float | None) -> tuple[float, dict[int, float]]:
        tx: dict[str, object] = {
            "fomite_representation": representation,
            "sanitary_exit_hand_wash": hand_wash,
        }
        if door_prob is not None:
            tx["sanitary_exit_door_recontamination_prob"] = door_prob
        # Enteric profile FIRST, respiratory profile SECOND — exact order where
        # skipped enteric draws on a shared RNG would perturb respiratory doses.
        core = _make_core(
            tx,
            profiles={PATHOGEN: _noro_profile(), resp_pathogen: _resp_profile()},
            seed=97,
        )
        assert core._per_surface is not None

        noro_visitors = [_make_agent(i, THEATER) for i in range(1, 9)]
        resp_visitors = [_make_agent(i, THEATER) for i in range(101, 109)]

        noro_door_mass = 2.0e5
        resp_surf_mass = 2.0e5
        core.surface_pools_by_pathogen[PATHOGEN] = {HEAD: noro_door_mass}
        core.surface_pools_by_pathogen[resp_pathogen] = {HEAD: resp_surf_mass}

        noro_doses: dict[int, float] = {}
        resp_doses: dict[int, float] = {}
        matrix = ContactTracingMatrix(epoch=6)
        share = 155.0 / 3600.0

        if representation == "per_surface":
            # Noro contaminates ONLY door_lever -> hands-free suppresses every visitor's only pickup.
            core._per_surface.mass[(HEAD, PATHOGEN, "door_lever")] = noro_door_mass
            core._per_surface.mass[(HEAD, resp_pathogen, "toilet_seat")] = resp_surf_mass * 0.5
            core._per_surface.mass[(HEAD, resp_pathogen, "door_lever")] = resp_surf_mass * 0.5
            noro_reqs = [(a, {"door_lever": 300.0}, share) for a in noro_visitors]
            resp_reqs = [(a, {"toilet_seat": 200.0, "door_lever": 150.0}, share) for a in resp_visitors]
            core._deliver_sanitary_requests_by_class(
                noro_reqs, HEAD, 6, noro_doses, matrix, None, PATHOGEN, None,
            )
            core._deliver_sanitary_requests_by_class(
                resp_reqs, HEAD, 6, resp_doses, matrix, None, resp_pathogen, None,
            )
        else:
            noro_key = (HEAD, PATHOGEN, "door_lever", 0)
            resp_seat_key = (HEAD, resp_pathogen, "toilet_seat", 0)
            resp_door_key = (HEAD, resp_pathogen, "door_lever", 0)
            core._per_surface.mass[noro_key] = noro_door_mass
            core._per_surface.mass[resp_seat_key] = resp_surf_mass * 0.5
            core._per_surface.mass[resp_door_key] = resp_surf_mass * 0.5
            noro_reqs = [(a, {noro_key: 300.0}, share) for a in noro_visitors]
            resp_reqs = [(a, {resp_seat_key: 200.0, resp_door_key: 150.0}, share) for a in resp_visitors]
            core._deliver_sanitary_requests_by_instance(
                noro_reqs, HEAD, 6, noro_doses, matrix, None, PATHOGEN, None,
            )
            core._deliver_sanitary_requests_by_instance(
                resp_reqs, HEAD, 6, resp_doses, matrix, None, resp_pathogen, None,
            )
        return sum(noro_doses.values()), resp_doses

    noro_off, resp_off = _run_mixed_arm(False, None)
    noro_pull, resp_pull = _run_mixed_arm(True, 1.0)
    noro_hf, resp_hf = _run_mixed_arm(True, 0.0)

    # Enteric hands-free arm genuinely suppressed door_lever pickup/dose.
    assert noro_off > 0.0
    assert noro_pull > 0.0
    assert noro_hf == 0.0

    # Downstream respiratory doses must be nonzero and bit-identical (0.0% drift) across all 3 arms.
    assert sum(resp_off.values()) > 0.0
    assert resp_pull == resp_off
    assert resp_hf == resp_off
