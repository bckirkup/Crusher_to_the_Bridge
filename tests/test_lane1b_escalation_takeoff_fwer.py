"""Lane 1B regression suite: escalation decoupling, diurnal takeoff & 5-hull FWER.

Closes:
- ADV-015: Decouple cumulative attack-rate escalation (SUSPECTED >= 2%,
  CONFIRMED >= 3%) in ``orchestrator_init.propose_escalation_level`` from the
  single-hour ALERT surge stair-step so smooth biological outbreaks and abiotic
  chemical toxic-ramps cannot deadlock in BASELINE, while preserving < 1%
  168-h pathogen-free FWER across all 5 active cruise hulls (including
  ``expedition_cruise_450``) with zero hull-specific hacks.
- ADV-098: Replace the unsmoothed single-hour ``Δ² >= 0`` takeoff classifier in
  ``simulation_utils.epidemic_labels.epidemic_took_off`` with a pre-registered,
  strictly causal, diurnal-invariant 24-h rolling-window growth rule.
"""

from __future__ import annotations

import inspect
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from crusher_labs.protocol_engine import (
    DETECTION_ESCALATION_INSTRUMENT,
    compute_stoplights,
)
from crusher_labs.stoplight import (
    DEFAULT_VOYAGE_EPOCHS,
    aggregate_stoplight_max,
    binomial_upper_tail_probability,
    effective_rdt_cluster_thresholds,
    effective_sick_call_thresholds,
    expected_rdt_false_positives_per_epoch,
    expected_syndromic_noise_per_epoch,
    joint_syndromic_rdt_voyage_fwer,
    poisson_upper_tail_probability,
)
from engines.environmental_hazards import (
    cumulative_toxicity_spec,
    merge_environmental_hazard_profiles,
)
from engines.infection_dynamics_bridge import KorkinAgent
from engines.sim_clock import SimClock
from engines.transmission_core import ContactTracingMatrix, TransmissionCore
from orchestrator_init import (
    _effective_alert_sick_call_threshold,
    check_escalation,
    propose_escalation_level,
    update_ever_reported_ids,
)
from orchestrator_types import (
    STATUS_BASELINE,
    STATUS_CONFIRMED,
    STATUS_LOCKDOWN,
    STATUS_RANK,
    STATUS_SUSPECTED,
)
from simulation_utils.epidemic_labels import (
    DEFAULT_TAKEOFF_WINDOW_EPOCHS,
    daily_incidence_growth,
    epidemic_took_off,
    incidence_second_difference,
)
from simulation_utils.platform_complement import declared_complement, declared_total

REPO_ROOT = Path(__file__).resolve().parents[1]
SHIPPED_CONFIG_PATH = REPO_ROOT / "crusher_labs" / "config.yaml"

ACTIVE_5_CRUISE_HULLS: tuple[tuple[str, int], ...] = (
    ("expedition_cruise_450", declared_total("expedition_cruise_450")),
    ("classic_cruise_1900", declared_total("classic_cruise_1900")),
    ("diamond_princess", declared_total("diamond_princess")),
    ("explorer_seas_06", declared_total("explorer_seas_06")),
    ("mega_cruise_5000", declared_total("mega_cruise_5000")),
)

EXTENDED_NON_HOLDOUT_CRUISE_HULLS: tuple[tuple[str, int], ...] = (
    *ACTIVE_5_CRUISE_HULLS,
    ("spirit_cruise_3000", declared_total("spirit_cruise_3000")),
)

# Sharp 24-h cruise ship diurnal activity/meal profile (zero overnight, peaks at
# breakfast 08:00, lunch 12:00, dinner 18:00).
_DIURNAL_24H_WEIGHTS: tuple[float, ...] = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
    0.4, 1.2, 3.0, 1.0, 0.8, 1.5,
    3.5, 1.2, 0.6, 0.8, 1.0, 2.0,
    4.0, 2.2, 1.0, 0.5, 0.2, 0.0,
)


def _load_shipped_cfg() -> dict[str, Any]:
    return yaml.safe_load(SHIPPED_CONFIG_PATH.read_text(encoding="utf-8"))


def _voyage_fwer(p_epoch: float, epochs: int = DEFAULT_VOYAGE_EPOCHS) -> float:
    if p_epoch <= 0.0:
        return 0.0
    if p_epoch >= 1.0:
        return 1.0
    return -math.expm1(epochs * math.log1p(-p_epoch))


def _make_chemical_hazard(
    pid: str = "voc_slow_ramp",
    zone: str = "Engine_Room",
    haber_ct_threshold: float = 10.0,
) -> dict[str, Any]:
    return {
        "pathogen_id": pid,
        "name": "VOC slow toxic ramp (declared)",
        "category": "chemical",
        "transmission_routes": ["hvac_airborne"],
        "initial_infected": 0,
        "introduction_epoch": 0,
        "dose_response": {
            "model": "cumulative_toxicity",
            "haber_ct_threshold": haber_ct_threshold,
            "symptomatic": True,
        },
        "environmental_contamination": {
            "enabled": True,
            "source_type": "machinery_space_leak",
            "source_zones": [zone],
            "baseline_environmental_load": 1.0,
            "base_emission_rate_per_day": 24.0,
            "exposure_probability_per_day": 24.0,
            "spore_decay_rate_per_day": 0.0,
            "colonization_rate_per_day": 0.0,
            "person_to_person": False,
        },
    }


def _series_from_incidence(
    incidence: list[int],
    onset: int | None,
    *,
    trigger_token: str = STATUS_SUSPECTED,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cum = 0
    for epoch, new_inf in enumerate(incidence):
        cum += int(new_inf)
        status = (
            trigger_token
            if onset is not None and epoch >= onset
            else STATUS_BASELINE
        )
        rows.append(
            {
                "epoch": epoch,
                "new_infections": int(new_inf),
                "infected": int(new_inf),
                "recovered": max(0, cum - int(new_inf)),
                "trigger_status": status,
            }
        )
    return rows


class TestADV015DecoupledCumulativeEscalation:
    """Cumulative AR escalation is decoupled from single-hour ALERT and hull-general."""

    def test_baseline_escalates_directly_on_cumulative_ar_without_alert_spike(self) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        pop = declared_total("mega_cruise_5000")
        zero_syn = {"sick_call_count": 0, "population_size": pop}

        assert (
            propose_escalation_level(
                STATUS_BASELINE, zero_syn, cfg,
                attack_rate=0.019, population_size=pop, clock=clock,
            )
            == STATUS_BASELINE
        )
        assert (
            propose_escalation_level(
                STATUS_BASELINE, zero_syn, cfg,
                attack_rate=0.02, population_size=pop, clock=clock,
            )
            == STATUS_SUSPECTED
        )
        assert (
            propose_escalation_level(
                STATUS_BASELINE, zero_syn, cfg,
                attack_rate=0.03, population_size=pop, clock=clock,
            )
            == STATUS_CONFIRMED
        )
        # Shipped config sets lockdown_attack_rate: never -> remains CONFIRMED at 5% AR
        assert (
            propose_escalation_level(
                STATUS_BASELINE, zero_syn, cfg,
                attack_rate=0.05, population_size=pop, clock=clock,
            )
            == STATUS_CONFIRMED
        )

        # Campaign config with lockdown_attack_rate: 0.05 reaches LOCKDOWN at 5% AR
        cfg_lock = _load_shipped_cfg()
        cfg_lock["escalation"]["lockdown_attack_rate"] = 0.05
        assert (
            propose_escalation_level(
                STATUS_BASELINE, zero_syn, cfg_lock,
                attack_rate=0.05, population_size=pop, clock=clock,
            )
            == STATUS_LOCKDOWN
        )

    def test_respiratory_override_monotonicity_and_t15_guard(self) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        zero_syn = {"sick_call_count": 0, "population_size": 1910}

        # Respiratory mode: 1% AR reaches SUSPECTED directly from BASELINE
        assert (
            propose_escalation_level(
                STATUS_BASELINE, zero_syn, cfg,
                attack_rate=0.01, respiratory_mode=True,
                population_size=1910, clock=clock,
            )
            == STATUS_SUSPECTED
        )
        # Monotonicity: never downgrades from CONFIRMED when signal drops to zero
        assert (
            propose_escalation_level(
                STATUS_CONFIRMED, zero_syn, cfg,
                attack_rate=0.0, population_size=1910, clock=clock,
            )
            == STATUS_CONFIRMED
        )
        # T15 sweep guard: raising suspect_attack_rate above confirm_attack_rate
        # must not jump straight from BASELINE to CONFIRMED before suspect_attack_rate.
        t15_cfg = {
            "escalation": {
                "suspect_attack_rate": 0.05,
                "confirm_attack_rate": 0.03,
                "lockdown_attack_rate": 0.10,
            }
        }
        assert (
            propose_escalation_level(
                STATUS_BASELINE, {"sick_call_count": 0}, t15_cfg,
                attack_rate=0.04,
            )
            == STATUS_BASELINE
        )
        assert (
            propose_escalation_level(
                STATUS_BASELINE, {"sick_call_count": 0}, t15_cfg,
                attack_rate=0.05,
            )
            == STATUS_CONFIRMED
        )

    def test_escalation_logic_contains_no_hardcoded_hull_names(self) -> None:
        src = (
            inspect.getsource(propose_escalation_level)
            + "\n"
            + inspect.getsource(_effective_alert_sick_call_threshold)
        )
        forbidden = (
            "expedition_cruise_450",
            "classic_cruise_1900",
            "spirit_cruise_3000",
            "diamond_princess",
            "explorer_seas_06",
            "mega_cruise_5000",
            "greg_mortimer",
        )
        for hull_id in forbidden:
            assert hull_id not in src


class TestPositiveControlsZeroBaselineDeadlock:
    """Positive controls: smooth 5%-AR outbreaks & chemical toxic-ramps reach CONFIRMED."""

    @pytest.mark.parametrize(("hull_name", "complement"), EXTENDED_NON_HOLDOUT_CRUISE_HULLS)
    def test_smooth_5pct_outbreak_without_hourly_spike_reaches_confirmed_all_hulls(
        self, hull_name: str, complement: int,
    ) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        n_pax, n_crew = declared_complement(hull_name)
        assert n_pax + n_crew == complement

        alert_k = _effective_alert_sick_call_threshold(
            cfg["escalation"], cfg, complement, clock=clock,
        )
        assert alert_k >= 5

        agents: list[dict[str, Any]] = [
            {
                "agent_id": i,
                "role": "passenger" if i < n_pax else "crew",
                "infection_state": "susceptible",
                "symptom_presentation": "asymptomatic",
            }
            for i in range(complement)
        ]

        # Target 5% of passengers smoothly over <= 168 h with strictly < alert_k
        # sick calls in every single hour (zero single-hour ALERT spikes).
        target_cases = math.ceil(0.05 * n_pax)
        max_per_hour = alert_k - 1
        assert target_cases <= max_per_hour * DEFAULT_VOYAGE_EPOCHS

        status = STATUS_BASELINE
        pending = None
        ever_reported: set[int] = set()
        ever_noise: set[int] = set()
        next_case_idx = 0
        reached_suspected_epoch: int | None = None
        reached_confirmed_epoch: int | None = None
        max_hourly_calls = 0

        for epoch in range(DEFAULT_VOYAGE_EPOCHS):
            remaining_cases = target_cases - next_case_idx
            remaining_hours = DEFAULT_VOYAGE_EPOCHS - epoch
            n_new = min(max_per_hour, math.ceil(remaining_cases / remaining_hours))
            new_ids: list[int] = []
            for _ in range(n_new):
                aid = next_case_idx
                next_case_idx += 1
                agents[aid]["infection_state"] = "infected"
                agents[aid]["symptom_presentation"] = "symptomatic"
                new_ids.append(aid)

            max_hourly_calls = max(max_hourly_calls, len(new_ids))
            assert len(new_ids) < alert_k

            syn_res = {
                "sick_call_count": len(new_ids),
                "true_positive_ids": new_ids,
                "noise_ids": [],
                "population_size": complement,
            }
            update_ever_reported_ids(agents, syn_res, ever_reported, ever_noise)
            status, pending, rates = check_escalation(
                status,
                syn_res,
                None,
                cfg,
                agents=agents,
                ever_reported_ids=ever_reported,
                epoch=epoch,
                escalation_pending=pending,
                clock=clock,
            )
            if reached_suspected_epoch is None and STATUS_RANK[status] >= STATUS_RANK[STATUS_SUSPECTED]:
                reached_suspected_epoch = epoch
            if reached_confirmed_epoch is None and status == STATUS_CONFIRMED:
                reached_confirmed_epoch = epoch

        assert max_hourly_calls < alert_k
        assert len(ever_reported) == target_cases
        assert rates["passenger"] >= 0.05
        assert reached_suspected_epoch is not None
        assert reached_confirmed_epoch is not None
        assert status == STATUS_CONFIRMED

    @pytest.mark.parametrize("hull_name", ("expedition_cruise_450", "classic_cruise_1900"))
    def test_abiotic_chemical_toxic_ramp_reaches_confirmed_with_zero_infections(
        self, hull_name: str,
    ) -> None:
        """Abiotic Haber c*t toxic-ramp via engines/environmental_hazards.py
        must escalate cleanly to CONFIRMED without any single-hour ALERT spike
        or biological infection."""
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        n_pax, n_crew = declared_complement(hull_name)
        complement = n_pax + n_crew
        zone = "Engine_Room"
        pid = "voc_slow_ramp"
        hazard = _make_chemical_hazard(pid=pid, zone=zone, haber_ct_threshold=10.0)

        # Verify hazard merges through the official environmental_hazards gate.
        profiles = merge_environmental_hazard_profiles(
            {},
            {"environmental_hazards": {"enabled": True, "hazards": [hazard]}},
        )
        assert pid in profiles
        spec = cumulative_toxicity_spec(profiles[pid])
        assert spec is not None
        assert spec["symptomatic"] is True

        core = TransmissionCore(
            rng=np.random.default_rng(12345),
            zone_volumes={zone: 200.0},
            zone_types={zone: "Free"},
            pathogen_profiles=profiles,
        )
        core.initialize_zones([zone])

        alert_k = _effective_alert_sick_call_threshold(
            cfg["escalation"], cfg, complement, clock=clock,
        )
        # Expose enough crew smoothly over the voyage so crew cumulative AR hits >= 5%
        # while <= (alert_k - 1) newly symptomatic crew cross the Haber threshold per hour.
        target_crew_cases = math.ceil(0.05 * n_crew)
        per_epoch_step = min(alert_k - 1, max(1, math.ceil(target_crew_cases / 60)))
        assert per_epoch_step < alert_k

        # Build real KorkinAgent objects for crew (exposed to toxic ramp) plus
        # passenger schema dicts (unexposed denominator).
        crew_agents = [
            KorkinAgent(
                agent_id=n_pax + i,
                role="crew",
                immune=False,
                home_zone=zone,
                dining_zone="Galley",
                work_zone=zone,
                free_zone="Bridge",
                schedule=["home"] * DEFAULT_TAKEOFF_WINDOW_EPOCHS,
            )
            for i in range(n_crew)
        ]
        for ag in crew_agents:
            ag.current_location = zone

        pax_dicts = [
            {
                "agent_id": i,
                "role": "passenger",
                "infection_state": "susceptible",
                "symptom_presentation": "asymptomatic",
            }
            for i in range(n_pax)
        ]

        # Assign staggered arrival hours so each cohort of <= per_epoch_step crew
        # accumulates 5 * 2.0 = 10.0 Haber c*t dose and crosses threshold smoothly.
        ramp_epochs = 5
        cohort_start: dict[int, int] = {}
        for idx in range(target_crew_cases):
            cohort_start[idx] = (idx // per_epoch_step) * 2

        status = STATUS_BASELINE
        pending = None
        ever_reported: set[int] = set()
        ever_noise: set[int] = set()
        previously_symptomatic: set[int] = set()
        max_hourly_calls = 0

        for epoch in range(DEFAULT_VOYAGE_EPOCHS):
            newly_symptomatic_ids: list[int] = []
            for idx, start_ep in cohort_start.items():
                if start_ep <= epoch < start_ep + ramp_epochs:
                    ag = crew_agents[idx]
                    core._resolve_pathogen_challenge(  # noqa: SLF001
                        epoch,
                        ag,
                        pid,
                        {ag.agent_id: {pid: 2.0}},
                        {},
                        ContactTracingMatrix(epoch),
                        [],
                    )
                    if ag.hazard_symptomatic_active and ag.agent_id not in previously_symptomatic:
                        previously_symptomatic.add(ag.agent_id)
                        newly_symptomatic_ids.append(ag.agent_id)

            max_hourly_calls = max(max_hourly_calls, len(newly_symptomatic_ids))
            assert len(newly_symptomatic_ids) < alert_k

            exported_crew = [ag.to_schema_dict() for ag in crew_agents]
            all_agents = pax_dicts + exported_crew
            syn_res = {
                "sick_call_count": len(newly_symptomatic_ids),
                "true_positive_ids": newly_symptomatic_ids,
                "noise_ids": [],
                "population_size": complement,
            }
            update_ever_reported_ids(all_agents, syn_res, ever_reported, ever_noise)
            status, pending, rates = check_escalation(
                status,
                syn_res,
                None,
                cfg,
                agents=all_agents,
                ever_reported_ids=ever_reported,
                epoch=epoch,
                escalation_pending=pending,
                clock=clock,
            )

        # Zero biological infections or shedding anywhere on the ship
        assert all(not ag.is_infected_with(pid) for ag in crew_agents)
        assert all(ag.get_pathogen_shedding(pid, profiles[pid]) == pytest.approx(0.0) for ag in crew_agents)
        assert all(ag.to_schema_dict()["infection_state"] == "susceptible" for ag in crew_agents)
        # Smooth abiotic ramp never spiked ALERT, yet reached CONFIRMED (0% trapped in BASELINE)
        assert max_hourly_calls < alert_k
        assert len(ever_reported) == target_crew_cases
        assert rates["crew"] >= 0.05
        assert status == STATUS_CONFIRMED


class TestADV098DiurnalInvariantTakeoffClassifier:
    """Pre-registered 24-h diurnal-invariant takeoff classifier tests (ADV-098)."""

    def test_growing_diurnal_outbreak_classified_takeoff_at_all_24_onset_phases(self) -> None:
        # Exponentially growing wave (~2x every 48 h) modulated by strong 24-h meal cycle
        r = math.log(2.0) / 48.0
        incidence = [
            int(round(4.0 * math.exp(r * t) * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(DEFAULT_VOYAGE_EPOCHS)
        ]

        legacy_false_negatives = 0
        for onset in range(48, 72):
            d2 = incidence_second_difference(incidence, onset)
            if d2 is not None and d2 < 0:
                legacy_false_negatives += 1
            series = _series_from_incidence(incidence, onset)
            assert epidemic_took_off(series) is True, f"Missed takeoff at onset={onset}"
            growth = daily_incidence_growth(incidence, onset)
            assert growth is not None
            assert growth[0] > growth[1]

        # Confirm the old single-hour Δ² rule actually failed on multiple phases here
        assert legacy_false_negatives >= 3

    def test_decaying_diurnal_fizzle_classified_fizzle_at_all_24_onset_phases(self) -> None:
        # Decaying wave (halving every 36 h) modulated by the same 24-h meal cycle
        r = -math.log(2.0) / 36.0
        incidence = [
            int(round(60.0 * math.exp(r * t) * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(DEFAULT_VOYAGE_EPOCHS)
        ]

        legacy_false_positives = 0
        for onset in range(48, 72):
            d2 = incidence_second_difference(incidence, onset)
            if d2 is not None and d2 >= 0:
                legacy_false_positives += 1
            series = _series_from_incidence(incidence, onset)
            assert epidemic_took_off(series) is False, f"False takeoff on fizzle at onset={onset}"
            growth = daily_incidence_growth(incidence, onset)
            assert growth is not None
            assert growth[0] < growth[1]

        # Confirm the old single-hour Δ² rule falsely fired on meal-uptick phases
        assert legacy_false_positives >= 6

    def test_day2_early_onset_diurnal_phase_cancellation(self) -> None:
        r_grow = math.log(2.0) / 36.0
        inc_grow = [
            int(round(5.0 * math.exp(r_grow * t) * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(72)
        ]
        for onset in range(30, 47):
            assert epidemic_took_off(_series_from_incidence(inc_grow, onset)) is True

        r_decay = -math.log(2.0) / float(DEFAULT_TAKEOFF_WINDOW_EPOCHS)
        inc_decay = [
            int(round(80.0 * math.exp(r_decay * t) * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(72)
        ]
        for onset in range(32, 47):
            assert epidemic_took_off(_series_from_incidence(inc_decay, onset)) is False

    def test_smooth_constant_5pct_outbreak_and_strict_causality(self) -> None:
        # Smooth constant-rate outbreak (2 cases/hour for 168 h -> 336 cases)
        smooth_inc = [2] * DEFAULT_VOYAGE_EPOCHS
        series = _series_from_incidence(smooth_inc, onset=60)
        assert epidemic_took_off(series) is True

        # Strict causality: instant post-VSP quarantine crushing post-onset
        # incidence to zero must never flip takeoff status.
        crushed_inc = [2 if t <= 60 else 0 for t in range(DEFAULT_VOYAGE_EPOCHS)]
        crushed_series = _series_from_incidence(crushed_inc, onset=60)
        assert epidemic_took_off(crushed_series) is True

        # Early bolus that already died to zero before delayed VSP -> fizzle
        dead_bolus = [30 if t < 10 else 0 for t in range(DEFAULT_VOYAGE_EPOCHS)]
        assert epidemic_took_off(_series_from_incidence(dead_bolus, onset=60)) is False

        # No VSP trigger -> fizzle
        assert epidemic_took_off(_series_from_incidence(smooth_inc, onset=None)) is False

        # Invalid window raises
        with pytest.raises(ValueError, match="window_epochs"):
            epidemic_took_off(series, window_epochs=0)


class TestFiveActiveCruiseHullsPathogenFreeFWER:
    """Negative control: < 1% 168-h pathogen-free FWER across all 5 active cruise hulls."""

    @pytest.mark.parametrize("rate_profile", ("shipped_categories", "benchmark_015_day"))
    @pytest.mark.parametrize(("hull_name", "complement"), EXTENDED_NON_HOLDOUT_CRUISE_HULLS)
    def test_analytical_168h_fwer_below_1_percent_across_all_active_cruise_hulls(
        self, hull_name: str, complement: int, rate_profile: str,
    ) -> None:
        cfg = _load_shipped_cfg()
        if rate_profile == "benchmark_015_day":
            cfg["fred_behavior"]["healthy_noise_categories"] = [
                {"reason": "background", "probability_per_day": 0.015},
            ]
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])
        mu_syn = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        mu_rdt = expected_rdt_false_positives_per_epoch(cfg, complement, clock=clock)
        assert mu_syn is not None
        assert mu_rdt is not None
        p_sick = mu_syn / float(complement)

        alert_k = _effective_alert_sick_call_threshold(
            cfg["escalation"], cfg, complement, clock=clock,
        )
        syn_cfg = cfg["escalation"]["detection_modes"]["syndromic"]
        syn_a, syn_r = effective_sick_call_thresholds(
            amber_threshold=int(syn_cfg["amber_sick_call_count"]),
            red_threshold=int(syn_cfg["red_sick_call_count"]),
            population_size=complement,
            expected_noise_count=mu_syn,
            noise_amber_fwer=float(syn_cfg["amber_noise_fwer"]),
            noise_red_fwer=float(syn_cfg["red_noise_fwer"]),
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        rdt_cfg = cfg["clinical_rdt"]["stoplight"]
        rdt_a, rdt_r = effective_rdt_cluster_thresholds(
            amber_threshold=int(rdt_cfg["amber_positive_count"]),
            red_threshold=int(rdt_cfg["red_positive_count"]),
            population_size=complement,
            expected_false_positives=mu_rdt,
            noise_amber_fwer=float(rdt_cfg["amber_noise_fwer"]),
            noise_red_fwer=float(rdt_cfg["red_noise_fwer"]),
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )

        fwer_alert_pois = _voyage_fwer(poisson_upper_tail_probability(alert_k, mu_syn))
        fwer_alert_binom = _voyage_fwer(binomial_upper_tail_probability(alert_k, complement, p_sick))
        fwer_amber_joint = joint_syndromic_rdt_voyage_fwer(
            complement, p_sick, spec,
            syndromic_threshold=syn_a, rdt_threshold=rdt_a,
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        fwer_red_joint = joint_syndromic_rdt_voyage_fwer(
            complement, p_sick, spec,
            syndromic_threshold=syn_r, rdt_threshold=rdt_r,
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        assert fwer_alert_pois < 0.01, f"{hull_name}/{rate_profile} ALERT Pois={fwer_alert_pois:.4%}"
        assert fwer_alert_binom < 0.01, f"{hull_name}/{rate_profile} ALERT Binom={fwer_alert_binom:.4%}"
        assert fwer_amber_joint < 0.01, f"{hull_name}/{rate_profile} Joint AMBER={fwer_amber_joint:.4%}"
        assert fwer_red_joint < 0.01, f"{hull_name}/{rate_profile} Joint RED={fwer_red_joint:.4%}"

    @pytest.mark.parametrize(("hull_name", "complement"), ACTIVE_5_CRUISE_HULLS)
    def test_2000_voyage_pathogen_free_fwer_and_zero_vsp_escalation_leak(
        self, hull_name: str, complement: int,
    ) -> None:
        """2,000-voyage Monte Carlo 168-h pathogen-free check per hull:
        < 1% FWER for ALERT/AMBER/RED and 0 false SUSPECTED/CONFIRMED escalations
        under the decoupled cumulative escalation rule."""
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])
        fpr = 1.0 - spec
        mu_syn = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        assert mu_syn is not None
        p_sick = mu_syn / float(complement)

        n_voyages = 2000
        rng = np.random.default_rng(91_000 + complement)
        sick_mat = rng.binomial(complement, p_sick, size=(n_voyages, DEFAULT_VOYAGE_EPOCHS))
        rdt_mat = rng.binomial(sick_mat, fpr)

        alert_hits = 0
        vsp_hits = 0
        amber_hits = 0
        red_hits = 0
        for v_idx in range(n_voyages):
            max_sick = int(np.max(sick_mat[v_idx]))
            max_rdt = int(np.max(rdt_mat[v_idx]))
            syn_res = {"sick_call_count": max_sick, "population_size": complement}
            proposed = propose_escalation_level(
                STATUS_BASELINE,
                syn_res,
                cfg,
                attack_rate=0.0,
                population_size=complement,
                clock=clock,
            )
            if proposed != STATUS_BASELINE:
                alert_hits += 1
            if STATUS_RANK[proposed] >= STATUS_RANK[STATUS_SUSPECTED]:
                vsp_hits += 1

            # Evaluate stoplights at the worst single hour of each channel
            # (strict upper bound on voyage joint FWER; exact single-hour check when either spikes).
            rdt_dict = {
                i: {"positive": i < max_rdt, "specificity": spec}
                for i in range(max(max_sick, max_rdt))
            }
            lights = compute_stoplights(
                {}, {}, {}, rdt_dict, {}, {},
                syndromic_result=syn_res,
                cfg=cfg,
                population_size=complement,
            )
            joint = aggregate_stoplight_max(
                list(lights[DETECTION_ESCALATION_INSTRUMENT].values()),
            )
            if joint in ("AMBER", "RED"):
                amber_hits += 1
            if joint == "RED":
                red_hits += 1

        assert vsp_hits == 0, f"{hull_name}: false VSP escalation {vsp_hits}/{n_voyages}"
        assert alert_hits / n_voyages < 0.01, f"{hull_name}: ALERT FWER {alert_hits}/{n_voyages}"
        assert amber_hits / n_voyages < 0.01, f"{hull_name}: AMBER FWER {amber_hits}/{n_voyages}"
        assert red_hits / n_voyages < 0.01, f"{hull_name}: RED FWER {red_hits}/{n_voyages}"
