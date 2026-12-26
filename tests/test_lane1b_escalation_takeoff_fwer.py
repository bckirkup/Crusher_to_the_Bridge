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
from engines.sim_clock import HOURS, LEGACY_EPOCH_DAY, SimClock
from engines.transmission_core import ContactTracingMatrix, TransmissionCore
from orchestrator_init import (
    _effective_alert_sick_call_threshold,
    apply_escalation_latency,
    check_escalation,
    propose_escalation_level,
    update_ever_reported_ids,
)
from orchestrator_types import (
    STATUS_ALERT,
    STATUS_BASELINE,
    STATUS_CONFIRMED,
    STATUS_LOCKDOWN,
    STATUS_RANK,
    STATUS_SUSPECTED,
)
from picard_framework.analysis.metrics import (
    build_run_summary_row,
)
from picard_framework.analysis.metrics import (
    compute_derived_metrics as analysis_compute_derived_metrics,
)
from picard_framework.runs.mega_cruise_campaign.campaign_execution import (
    compute_derived_metrics as campaign_compute_derived_metrics,
)
from simulation_utils.epidemic_labels import (
    DEFAULT_TAKEOFF_WINDOW_EPOCHS,
    VSP_PASSENGER_POSTING_THRESHOLD,
    daily_incidence_growth,
    epidemic_took_off,
    first_vsp_index,
    first_vsp_posting_index,
    incidence_second_difference,
    resolve_takeoff_window_epochs,
    rolling_window_incidence,
    sustained_transmission_at_onset,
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
    trigger_token: str = STATUS_CONFIRMED,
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


class TestDevinReviewRegressions:
    """Regression coverage for PR #1582 review findings (latency, lockdown timestamps,
    Day-2 overnight overlap ties, and clock-aware takeoff windows)."""

    def test_multi_crossing_latency_preserves_earlier_due_activations(self) -> None:
        """PRRT_kwDOSl6Rac7JGtUh: later higher-level proposal must not cancel/delay
        an earlier-due lower-level pending escalation."""
        cfg = {
            "escalation": {
                "alert_sick_call_threshold": 5,
                "suspect_attack_rate": 0.02,
                "confirm_attack_rate": 0.03,
                "lockdown_attack_rate": "never",
                "decision_latency": {
                    "alert_delay_hours": 2,
                    "suspected_delay_hours": 4,
                    "confirmed_delay_hours": 4,
                },
            },
        }
        clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
        status = STATUS_BASELINE
        pending = None
        transitions: list[tuple[int, str]] = []

        # Epoch 0: AR crosses 2% -> SUSPECTED queued (due epoch 4)
        # Epoch 2: AR crosses 3% -> CONFIRMED queued (due epoch 6); SUSPECTED stays due epoch 4
        ar_schedule = {0: 0.021, 1: 0.025, 2: 0.032, 3: 0.035, 4: 0.038, 5: 0.040, 6: 0.042}
        for ep in range(7):
            prev = status
            proposed = propose_escalation_level(
                status,
                {"sick_call_count": 0},
                cfg,
                attack_rate=ar_schedule[ep],
                clock=clock,
            )
            status, pending = apply_escalation_latency(
                status, proposed, ep, pending, cfg, clock=clock,
            )
            if status != prev:
                transitions.append((ep, status))

        assert transitions == [(4, STATUS_SUSPECTED), (6, STATUS_CONFIRMED)]
        assert pending is None

    def test_multi_crossing_three_levels_and_higher_level_supersedes_on_activation(self) -> None:
        """ALERT -> SUSPECTED -> CONFIRMED fire independently on schedule; if a higher
        level activates first (shorter or zero delay), lower pending levels are discarded."""
        cfg_chain = {
            "escalation": {
                "decision_latency": {
                    "alert_delay_hours": 2,
                    "suspected_delay_hours": 4,
                    "confirmed_delay_hours": 4,
                },
            },
        }
        clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
        status, pending = STATUS_BASELINE, None
        proposals = {
            0: STATUS_ALERT,       # due epoch 2
            1: STATUS_SUSPECTED,   # due epoch 5
            2: STATUS_SUSPECTED,
            3: STATUS_CONFIRMED,   # due epoch 7
            4: STATUS_CONFIRMED,
            5: STATUS_CONFIRMED,
            6: STATUS_CONFIRMED,
            7: STATUS_CONFIRMED,
        }
        fired: dict[int, str] = {}
        for ep in range(8):
            prev = status
            status, pending = apply_escalation_latency(
                status, proposals[ep], ep, pending, cfg_chain, clock=clock,
            )
            if status != prev:
                fired[ep] = status
        assert fired == {2: STATUS_ALERT, 5: STATUS_SUSPECTED, 7: STATUS_CONFIRMED}
        assert pending is None

        # Higher level with shorter delay activates first and discards lower pending
        cfg_fast_confirm = {
            "escalation": {
                "decision_latency": {
                    "suspected_delay_hours": 10,
                    "confirmed_delay_hours": 2,
                },
            },
        }
        st, pend = apply_escalation_latency(
            STATUS_BASELINE, STATUS_SUSPECTED, 0, None, cfg_fast_confirm, clock=clock,
        )
        assert st == STATUS_BASELINE
        st, pend = apply_escalation_latency(
            st, STATUS_CONFIRMED, 1, pend, cfg_fast_confirm, clock=clock,
        )
        assert st == STATUS_BASELINE
        st, pend = apply_escalation_latency(
            st, STATUS_CONFIRMED, 3, pend, cfg_fast_confirm, clock=clock,
        )
        assert st == STATUS_CONFIRMED
        assert pend is None

    def test_direct_lockdown_preserves_detection_and_confirmation_timestamps(self) -> None:
        """PRRT_kwDOSl6Rac7JGtVJ: BASELINE -> LOCKDOWN and SUSPECTED -> LOCKDOWN must
        stamp detection_epoch and confirmation_epoch in both campaign and analysis metrics."""
        def _make_ts(status_by_epoch: dict[int, str], length: int = 20) -> list[dict[str, Any]]:
            rows = []
            cur = STATUS_BASELINE
            for ep in range(length):
                if ep in status_by_epoch:
                    cur = status_by_epoch[ep]
                rows.append({
                    "epoch": ep,
                    "susceptible": 100 - ep,
                    "infected": ep,
                    "recovered": 0,
                    "new_infections": 1,
                    "quarantined": 0,
                    "trigger_status": cur,
                })
            return rows

        # Case A: Direct BASELINE -> LOCKDOWN at epoch 8 (e.g. T15 lockdown_ar == confirm_ar)
        ts_direct = _make_ts({8: STATUS_LOCKDOWN})
        for fn in (campaign_compute_derived_metrics, analysis_compute_derived_metrics):
            derived = fn(ts_direct, 100)
            assert derived["detection_epoch"] == 8
            assert derived["confirmation_epoch"] == 8

        # Case B: BASELINE -> SUSPECTED (e4) -> LOCKDOWN (e11)
        ts_step = _make_ts({4: STATUS_SUSPECTED, 11: STATUS_LOCKDOWN})
        for fn in (campaign_compute_derived_metrics, analysis_compute_derived_metrics):
            derived = fn(ts_step, 100)
            assert derived["detection_epoch"] == 4
            assert derived["confirmation_epoch"] == 11

        # Case C: BASELINE -> ALERT only -> neither detection nor confirmation stamped
        ts_alert = _make_ts({3: STATUS_ALERT})
        for fn in (campaign_compute_derived_metrics, analysis_compute_derived_metrics):
            derived = fn(ts_alert, 100)
            assert derived["detection_epoch"] is None
            assert derived["confirmation_epoch"] is None

    def test_day2_all_24_phases_distinguish_overlap_only_ties_from_active_ties(self) -> None:
        """PRRT_kwDOSl6Rac7JGtVq: on Day 2 (24 <= onset < 48), overnight zero-incidence
        overlap ties must NOT mislabel declining or dead-bolus outbreaks as takeoff, while
        genuine ties on matched active hours and growing phases remain takeoff."""
        # 1. Declining diurnal outbreak with overnight zeros (hours 0-5 = 0)
        r_decay = -math.log(2.0) / float(DEFAULT_TAKEOFF_WINDOW_EPOCHS)
        inc_decay = [
            int(round(80.0 * math.exp(r_decay * t) * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(72)
        ]
        for onset in range(DEFAULT_TAKEOFF_WINDOW_EPOCHS, 2 * DEFAULT_TAKEOFF_WINDOW_EPOCHS):
            assert epidemic_took_off(_series_from_incidence(inc_decay, onset)) is False, (
                f"Declining diurnal wave mislabeled as takeoff on Day 2 at onset={onset}"
            )

        # 2. Dead Day-1 bolus triggering overnight on Day 2 -> all 24 Day-2 phases False
        inc_bolus = [0] * 8 + [12, 10, 8, 6, 4, 2, 1, 0] + [0] * 56
        for onset in range(DEFAULT_TAKEOFF_WINDOW_EPOCHS, 2 * DEFAULT_TAKEOFF_WINDOW_EPOCHS):
            assert epidemic_took_off(_series_from_incidence(inc_bolus, onset)) is False

        # 3. Genuine tie on matched active hours (steady diurnal wave with overnight zeros):
        #    overnight hours 24..29 have matched_curr == matched_prev == 0 -> False,
        #    active hours 30..47 have matched_curr == matched_prev > 0 -> True.
        inc_steady_diurnal = [
            int(round(5.0 * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(72)
        ]
        for onset in range(DEFAULT_TAKEOFF_WINDOW_EPOCHS, DEFAULT_TAKEOFF_WINDOW_EPOCHS + 6):
            assert daily_incidence_growth(inc_steady_diurnal, onset) == (0, 0)
            assert epidemic_took_off(_series_from_incidence(inc_steady_diurnal, onset)) is False
        for onset in range(DEFAULT_TAKEOFF_WINDOW_EPOCHS + 6, 2 * DEFAULT_TAKEOFF_WINDOW_EPOCHS):
            growth = daily_incidence_growth(inc_steady_diurnal, onset)
            assert growth is not None
            assert growth[0] > 0
            assert growth[0] == growth[1]
            assert epidemic_took_off(_series_from_incidence(inc_steady_diurnal, onset)) is True

        # 4. Steady active outbreak with nonzero overnight floor: all 24 Day-2 phases True
        inc_steady_all = [2] * 72
        for onset in range(DEFAULT_TAKEOFF_WINDOW_EPOCHS, 2 * DEFAULT_TAKEOFF_WINDOW_EPOCHS):
            assert epidemic_took_off(_series_from_incidence(inc_steady_all, onset)) is True

        # 5. Growing diurnal outbreak with small positive overnight floor: all 24 Day-2 phases True
        r_grow = math.log(2.0) / float(DEFAULT_TAKEOFF_WINDOW_EPOCHS)
        inc_grow_pos = [
            max(1, int(round(3.0 * math.exp(r_grow * t) * (0.2 + _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))))
            for t in range(72)
        ]
        for onset in range(DEFAULT_TAKEOFF_WINDOW_EPOCHS, 2 * DEFAULT_TAKEOFF_WINDOW_EPOCHS):
            assert epidemic_took_off(_series_from_incidence(inc_grow_pos, onset)) is True

    def test_clock_aware_takeoff_window_non_hourly_grids_and_forwarding(self) -> None:
        """PRRT_kwDOSl6Rac7JGtWF: daily takeoff window scales with SimClock /
        epoch_duration_hours (e.g., 12 epochs for 2-h steps, 48 for 0.5-h steps,
        1 for legacy_epoch_day) and forwards cleanly through campaign and metrics."""
        clock_2h = SimClock(epoch_duration_hours=2.0, mode=HOURS)
        clock_half_h = SimClock(epoch_duration_hours=0.5, mode=HOURS)
        clock_legacy = SimClock(epoch_duration_hours=1.0, mode=LEGACY_EPOCH_DAY)

        assert resolve_takeoff_window_epochs() == DEFAULT_TAKEOFF_WINDOW_EPOCHS
        assert resolve_takeoff_window_epochs(clock=clock_2h) == 12
        assert resolve_takeoff_window_epochs(epoch_duration_hours=2.0) == 12
        assert resolve_takeoff_window_epochs(clock=clock_half_h) == 48
        assert resolve_takeoff_window_epochs(clock=clock_legacy) == 1

        # 2-hour diurnal weights (12 epochs/day = pairwise sum of 24-h meal profile)
        w_2h = [
            _DIURNAL_24H_WEIGHTS[2 * i] + _DIURNAL_24H_WEIGHTS[2 * i + 1]
            for i in range(12)
        ]
        r_grow_ep = math.log(2.0) / 18.0   # doubles every 36 h (18 two-hour epochs)
        r_decay_ep = -math.log(2.0) / 18.0
        inc_grow_2h = [int(round(4.0 * math.exp(r_grow_ep * t) * w_2h[t % 12])) for t in range(60)]
        inc_decay_2h = [int(round(60.0 * math.exp(r_decay_ep * t) * w_2h[t % 12])) for t in range(60)]

        # All 12 Day-3 phases on 2-h grid classify cleanly with clock_2h
        for onset in range(24, 36):
            ts_g = _series_from_incidence(inc_grow_2h, onset)
            ts_d = _series_from_incidence(inc_decay_2h, onset)
            assert epidemic_took_off(ts_g, clock=clock_2h) is True
            assert epidemic_took_off(ts_g, epoch_duration_hours=2.0) is True
            assert epidemic_took_off(ts_d, clock=clock_2h) is False
            assert epidemic_took_off(ts_d, epoch_duration_hours=2.0) is False

        # Verify forwarding through campaign_execution & analysis metrics & build_run_summary_row.
        # Construct a 2-h grid (W=12) Day-2 morning onset (epoch 15 = 06:00 on Day 2) where
        # Day-2 morning incidence doubles Day-1 morning (matched_curr > matched_prev on W=12),
        # while the wrong hourly default (W=24) treats epoch 15 as sub-daily Day 1 and mixes
        # Day-1 evening peak into prev_half vs Day-2 overnight lull into curr_half -> False.
        inc_clock_contrast = [
            0, 0, 0, 2, 10, 12, 8, 6, 4, 14, 10, 4,  # Day 1 (epochs 0..11)
            0, 0, 0, 5, 20, 24, 16, 12, 8, 28, 20, 8,  # Day 2 (epochs 12..23)
        ]
        ts_trough = _series_from_incidence(inc_clock_contrast, onset=15)
        assert epidemic_took_off(ts_trough) is False
        assert epidemic_took_off(ts_trough, clock=clock_2h) is True

        d_campaign = campaign_compute_derived_metrics(ts_trough, 1000, clock=clock_2h)
        d_analysis = analysis_compute_derived_metrics(ts_trough, 1000, clock=clock_2h)
        assert d_campaign["outbreak_occurred"] is True
        assert d_analysis["outbreak_occurred"] is True

        # Forwarding from saved run zip payload metadata in build_run_summary_row
        payload = {
            "run_id": "test_2h_grid_seed0",
            "summary": {
                "run_id": "test_2h_grid_seed0",
                "epoch_duration_hours": 2.0,
                "natural_history_clock": HOURS,
                "parameters": {"num_agents": 1000, "seed": 0},
            },
            "timeseries": ts_trough,
            "run_spec": {"num_agents": 1000},
        }
        row = build_run_summary_row(payload)
        assert row["outbreak_occurred"] is True

        # Without clock metadata in payload, preserves 24-epoch hourly default
        payload_default = {
            "run_id": "test_default_grid_seed0",
            "summary": {
                "run_id": "test_default_grid_seed0",
                "parameters": {"num_agents": 1000, "seed": 0},
            },
            "timeseries": ts_trough,
            "run_spec": {"num_agents": 1000},
        }
        row_default = build_run_summary_row(payload_default)
        assert row_default["outbreak_occurred"] is False


class TestADV109GateC3TakeoffCounterexamples:
    """Cycle 7 ADV-109 / C7-VSP-01 / RT-C7-04 Gate C3 takeoff label counterexamples."""

    def test_counterexample_1_non_posted_271pct_suspected_only_rejected(self) -> None:
        """Non-posted 2.71% AR SUSPECTED-only voyages (matching N20 s8120/s8105) -> False."""
        # Growing incidence trajectory reaching 120/4428 = 2.7119% pax AR, SUSPECTED only
        n_pax = 4428
        rows: list[dict[str, Any]] = []
        cum_pax = 0
        for ep in range(72):
            new_inf = 2 if ep < 40 else 3
            if ep >= 20 and cum_pax < 120:
                cum_pax = min(120, cum_pax + 3)
            pax_ar = cum_pax / n_pax
            rows.append(
                {
                    "epoch": ep,
                    "new_infections": new_inf,
                    "infected": new_inf,
                    "recovered": ep * 2,
                    "trigger_status": STATUS_SUSPECTED if pax_ar >= 0.02 else STATUS_BASELINE,
                    "summary": {
                        "reported_case_rate_passenger": pax_ar,
                        "reported_case_rate_crew": 0.005,
                    },
                }
            )
        assert rows[-1]["summary"]["reported_case_rate_passenger"] == pytest.approx(120 / 4428)
        assert rows[-1]["trigger_status"] == STATUS_SUSPECTED
        assert first_vsp_index(rows) is not None
        assert first_vsp_posting_index(rows) is None
        assert epidemic_took_off(rows) is False
        assert epidemic_took_off(rows, pax_reported_ar=0.027119) is False

        # Incidence-only SUSPECTED-only trajectory (no passenger rate columns) also rejected
        inc_only = _series_from_incidence([2] * 72, onset=48, trigger_token=STATUS_SUSPECTED)
        assert first_vsp_posting_index(inc_only) is None
        assert epidemic_took_off(inc_only) is False

    def test_counterexample_2_crew_only_clusters_rejected_on_expedition_450(self) -> None:
        """Crew-only 3/150 (2%) SUSPECTED or 5/150 (3.33%) CONFIRMED with 0% pax AR -> False."""
        for crew_cases, status in ((3, STATUS_SUSPECTED), (5, STATUS_CONFIRMED)):
            crew_ar = crew_cases / 150.0
            rows = [
                {
                    "epoch": ep,
                    "new_infections": 1 if ep >= 20 else 0,
                    "infected": 1,
                    "recovered": ep,
                    "trigger_status": status if ep >= 48 else STATUS_BASELINE,
                    "reported_case_rate_passenger": 0.0,
                    "reported_case_rate_crew": crew_ar if ep >= 48 else 0.0,
                }
                for ep in range(72)
            ]
            assert first_vsp_posting_index(rows) is None
            assert epidemic_took_off(rows) is False
            assert epidemic_took_off(rows, pax_reported_ar=0.0) is False

        # Count/complement telemetry fallback (0/300 pax, 5/150 crew) also rejects crew-only
        count_rows = [
            {
                "epoch": ep,
                "new_infections": 2,
                "trigger_status": STATUS_CONFIRMED if ep >= 48 else STATUS_BASELINE,
                "cumulative_reported_cases_passenger": 0,
                "passenger_complement": 300,
            }
            for ep in range(72)
        ]
        assert epidemic_took_off(count_rows) is False

    def test_counterexample_3_fast_lagged_5pct_confirmed_outbreak_retained(self) -> None:
        """Fast 5.0%-AR CONFIRMED outbreak with 36-h latent-to-reported lag -> True (0% drops)."""
        # Latent wave peaks sharply over h=0..35, then declines to 0 by h=72;
        # 36 h incubation + reporting lag pushes passenger reported AR to 3.0%..5.0% at h=60..84.
        latent_inc = [0] * 6 + [14] * 30 + [2] * 12 + [0] * 48
        rows: list[dict[str, Any]] = []
        for ep, new_inf in enumerate(latent_inc):
            if ep < 54:
                pax_ar, status = 0.005, STATUS_BASELINE
            elif ep < 66:
                pax_ar, status = 0.025, STATUS_SUSPECTED
            elif ep < 78:
                pax_ar, status = 0.036, STATUS_CONFIRMED
            else:
                pax_ar, status = 0.050, STATUS_CONFIRMED
            rows.append(
                {
                    "epoch": ep,
                    "new_infections": new_inf,
                    "infected": new_inf,
                    "recovered": sum(latent_inc[: ep + 1]),
                    "trigger_status": status,
                    "summary": {
                        "reported_case_rate_passenger": pax_ar,
                        "reported_case_rate_crew": 0.02,
                    },
                }
            )
        # Verify the old lagged-incidence diagnostic would have dropped this outbreak at h=66
        assert sustained_transmission_at_onset(rows, onset=66) is False
        # Primary Gate C3 takeoff aligns to passenger-channel VSP posting -> True (0% false drop)
        assert first_vsp_posting_index(rows) == 66
        assert epidemic_took_off(rows) is True
        assert epidemic_took_off(rows, pax_reported_ar=0.050) is True
        assert epidemic_took_off([], pax_reported_ar=VSP_PASSENGER_POSTING_THRESHOLD) is True
        assert epidemic_took_off([], pax_reported_ar=float("nan")) is False

    def test_counterexample_4_day1_h12_lunch_dip_and_deceleration(self) -> None:
        """Day-1 h=12 growing wave with 5 -> 2 lunch-hour dip -> True; decelerating wave -> False."""
        # Growing wave with single-hour 5 -> 2 lunch dip right at onset=12
        inc_lunch_dip = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 2, 3, 4]
        ts_dip = _series_from_incidence(inc_lunch_dip, onset=12)
        assert inc_lunch_dip[12] < inc_lunch_dip[11]
        assert sustained_transmission_at_onset(ts_dip, onset=12) is True
        assert epidemic_took_off(ts_dip) is True

        # Decelerating Day-1 wave triggering at h=12 -> False
        inc_decel = [0, 0, 8, 7, 6, 5, 4, 3, 2, 1, 1, 1, 1, 0, 0]
        ts_decel = _series_from_incidence(inc_decel, onset=12)
        assert sustained_transmission_at_onset(ts_decel, onset=12) is False
        assert epidemic_took_off(ts_decel) is False

    def test_counterexample_5_day2_h25_overnight_boundary_no_inversion(self) -> None:
        """Day-2 h=25: growing diurnal wave overnight -> True; 100 -> 1 collapse -> False."""
        # 5a. Growing diurnal wave with overnight zeros at h=0..5 and h=24..25
        inc_grow_overnight = [0] * 6 + list(range(1, 19)) + [0, 0] + [10] * 22
        ts_grow = _series_from_incidence(inc_grow_overnight, onset=25)
        assert daily_incidence_growth(inc_grow_overnight, 25) == (0, 0)
        assert sustained_transmission_at_onset(ts_grow, onset=25) is True
        assert epidemic_took_off(ts_grow) is True

        # Also verify exponential diurnal wave with 36-h doubling at h=25 overnight
        r_grow = math.log(2.0) / 36.0
        inc_exp_grow = [
            int(round(5.0 * math.exp(r_grow * t) * _DIURNAL_24H_WEIGHTS[t % DEFAULT_TAKEOFF_WINDOW_EPOCHS]))
            for t in range(48)
        ]
        assert daily_incidence_growth(inc_exp_grow, 25) == (0, 0)
        assert epidemic_took_off(_series_from_incidence(inc_exp_grow, onset=25)) is True

        # 5b. 100 -> 1 Day-1 peak collapse with stray single case at h=25 -> False
        inc_collapse = [0] * 6 + [100] + [0] * 17 + [0, 1] + [0] * 22
        ts_collapse = _series_from_incidence(inc_collapse, onset=25)
        assert daily_incidence_growth(inc_collapse, 25) == (1, 0)
        assert sustained_transmission_at_onset(ts_collapse, onset=25) is False
        assert epidemic_took_off(ts_collapse) is False

    def test_noro_cell_workers_forward_sim_engine_clock_and_helpers_cover_edge_cases(self) -> None:
        """Both Noro cell.py workers forward clock=sim.engine.clock; edge helpers stay fail-closed."""
        import ast

        for rel in (
            "campaigns/noro/c5_confirmatory_n20/cell.py",
            "campaigns/noro/p2_4_single_operating_point_reverify/cell.py",
        ):
            tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"), filename=rel)
            calls = [
                node
                for node in ast.walk(tree)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "epidemic_took_off"
            ]
            assert len(calls) >= 2, f"Expected epidemic_took_off calls in {rel}"
            for call in calls:
                kw_map = {kw.arg: kw.value for kw in call.keywords}
                assert "clock" in kw_map, f"Missing clock= forwarding in {rel}:{call.lineno}"
                assert ast.unparse(kw_map["clock"]) == "sim.engine.clock"
                assert "pax_reported_ar" in kw_map, (
                    f"Missing pax_reported_ar= forwarding in {rel}:{call.lineno}"
                )

        # Edge-case guards in epidemic_labels helpers
        clock_2h = SimClock(epoch_duration_hours=2.0, mode=HOURS)
        with pytest.raises(ValueError, match="disagrees"):
            resolve_takeoff_window_epochs(clock=clock_2h, epoch_duration_hours=1.0)
        assert rolling_window_incidence([1, 2, 3], 2, window_epochs=3) == 6
        assert rolling_window_incidence([1, 2, 3], 1, window_epochs=3) is None
        assert epidemic_took_off([]) is False
        assert epidemic_took_off([{"epoch": 0, "new_infections": 1, "trigger_status": STATUS_CONFIRMED}]) is False
        assert sustained_transmission_at_onset([], onset=0) is False
        # Zero-incidence and single-positive active span edge cases
        ts_zero = _series_from_incidence([0, 0, 0, 0, 0], onset=4)
        assert epidemic_took_off(ts_zero) is False
        ts_single = _series_from_incidence([0, 0, 0, 0, 5], onset=4)
        assert epidemic_took_off(ts_single) is False
        # Fallback delta-(I+R) incidence extraction when new_infections is absent
        ts_ir = [
            {"epoch": 0, "infected": 1, "recovered": 0, "trigger_status": STATUS_BASELINE},
            {"epoch": 1, "infected": 3, "recovered": 0, "trigger_status": STATUS_BASELINE},
            {"epoch": 2, "infected": 7, "recovered": 0, "trigger_status": STATUS_BASELINE},
            {"epoch": 3, "infected": 15, "recovered": 0, "trigger_status": STATUS_CONFIRMED},
        ]
        assert epidemic_took_off(ts_ir) is True

    def test_non_numeric_passenger_ar_falls_back_cleanly(self) -> None:
        """Non-numeric or boolean pax_reported_ar entries are ignored rather than crashing."""
        series = [
            {
                "epoch": h,
                "new_infections": 2 if h < 12 else 5,
                "trigger_status": STATUS_CONFIRMED if h >= 24 else STATUS_BASELINE,
                "reported_case_rate_passenger": "not-a-number",
            }
            for h in range(48)
        ]
        assert epidemic_took_off(series) is True
        assert epidemic_took_off(series, pax_reported_ar=float("nan")) is False

    def test_noro_cell_workers_build_flat_row_forwards_clock_and_pax_ar(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Runtime check: both Norovirus cell.py build_flat_row workers forward clock & pax_reported_ar."""
        import importlib.util
        import sys
        from types import SimpleNamespace

        repo_root = Path(__file__).resolve().parent.parent
        worker_paths = (
            ("c5_cell_adv109", repo_root / "campaigns" / "noro" / "c5_confirmatory_n20" / "cell.py"),
            ("p24_cell_adv109", repo_root / "campaigns" / "noro" / "p2_4_single_operating_point_reverify" / "cell.py"),
        )
        for mod_name, cell_path in worker_paths:
            with monkeypatch.context() as mp:
                mp.delitem(sys.modules, "design", raising=False)
                mp.syspath_prepend(str(cell_path.parent))
                spec = importlib.util.spec_from_file_location(mod_name, cell_path)
                assert spec is not None
                assert spec.loader is not None
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            cohort_type = "norovirus_seeded"
            recorded_calls: list[dict[str, Any]] = []
            orig_takeoff = mod.epidemic_took_off

            def _spy_takeoff(series: Any, **kwargs: Any) -> bool:
                recorded_calls.append(dict(kwargs))
                return orig_takeoff(series, **kwargs)

            monkeypatch.setattr(mod, "epidemic_took_off", _spy_takeoff)
            monkeypatch.setattr(
                mod,
                "_metrics_context",
                lambda *a, **kw: {
                    "onset_provenance": {"cases": []},
                    "censor_epoch": 168,
                    "cabin_clustering": {
                        "sar_and_multiplicity": {
                            "cabinmate_sar_strict_temporal": 0.0,
                            "cabinmate_sar_any_additional": 0.0,
                        },
                    },
                    "route_summary": {},
                    "dose_audit": {},
                    "emesis_summary": {},
                    "stoplight_summary": {},
                    "rdt_summary": {},
                },
            )
            monkeypatch.setattr(mod, "_gi_onset_counts", lambda cases: (0, 0))
            monkeypatch.setattr(mod, "_clinical_case_counts", lambda *a, **kw: (0, 0))
            monkeypatch.setattr(mod, "_reconciliation", lambda *a, **kw: {"reconciled": True})
            monkeypatch.setattr(mod, "_sukhrie_row", lambda *a, **kw: {})
            monkeypatch.setattr(mod, "_core_count_row", lambda *a, **kw: {})
            monkeypatch.setattr(mod, "_route_counts", lambda *a, **kw: {})
            monkeypatch.setattr(
                mod,
                "_resolved_config_witness",
                lambda *a, **kw: {
                    "surveillance_strategy": "standard_vsp",
                    "dose_adjustment": 1.0,
                    "vsp_lockdown_threshold": 0.03,
                    "sanitary_visit_mode": "none",
                    "dining_rotation_probability": 0.0,
                    "emesis_detectable_min_episodes": 1,
                    "prevalence_scale": 1.0,
                },
            )

            clock = SimClock(epoch_duration_hours=1.0)
            sim = SimpleNamespace(
                engine=SimpleNamespace(clock=clock, agents=[]),
                config={},
            )
            cell_dict = {
                "arm": {"arm_id": "arm_test"},
                "cohort_type": cohort_type,
                "hull": {
                    "hull_label": "mega_5000",
                    "platform_id": "mega_cruise_5000",
                    "provenance_badge": "test",
                    "passengers": 1000,
                    "crew": 150,
                },
                "seed": 8120,
            }
            # Counterexample #1: 27/1000 = 2.7% pax reported AR, SUSPECTED only -> takeoff must be False
            series = [
                {"epoch": h, "new_infections": 1, "trigger_status": STATUS_SUSPECTED if h >= 72 else STATUS_BASELINE}
                for h in range(96)
            ]
            payload = {
                "summary": {
                    "passenger_complement": 1000,
                    "crew_complement": 150,
                    "cumulative_ever_infected": 40,
                    "cumulative_ever_infected_passenger": 40,
                    "cumulative_ever_infected_crew": 0,
                    "cumulative_ever_ill": 30,
                    "cumulative_ever_ill_passenger": 30,
                    "cumulative_ever_ill_crew": 0,
                    "cumulative_reported_cases": 27,
                    "cumulative_reported_cases_passenger": 27,
                    "cumulative_reported_cases_crew": 0,
                },
                "timeseries": series,
            }
            result = SimpleNamespace(final_trigger_status="SUSPECTED", num_epochs=96)
            watch = mod.StoplightWatch()
            row, _ = mod.build_flat_row(
                cell_dict, {}, result, payload, sim, {}, set(), watch, 0.1,
            )
            assert row["epidemic_took_off"] is False
            assert row["outbreak_occurred"] is False
            assert len(recorded_calls) == 2
            for call_kw in recorded_calls:
                assert call_kw["clock"] is clock
                assert call_kw["pax_reported_ar"] == pytest.approx(0.027)
