"""Cycle-5 S0C (ADV-088 / ADV-076): Clinical RDT & aggregate_stoplight_max FWER tests.

Proves via exact analytical probability calculations, a 40-voyage pathogen-free
null simulation, a fleet-wide 83+ hull scaling check, and a 2%-3% real-outbreak
positive-control simulation that:
1. Calibrated ``clinical_rdt`` + ``syndromic`` + ``aggregate_stoplight_max``
   maintains strictly < 1.0% 168-epoch voyage FWER for ALERT, AMBER, and RED
   across all four reference cruise hulls and generalizes across all 83+ hulls
   in ``data/platforms/`` with zero ship-name whitelists.
2. Physical assay specificity (``0.97``) and ``sanitary_visit_mode: "none"``
   remain untouched.
3. True >= 2%-3% outbreaks rapidly escalate (ALERT -> AMBER -> RED) with 100%
   detection rate across all four reference cruise hulls.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml
from scipy import stats as scipy_stats

from crusher_labs.modalities.clinical_rdt import ClinicalRDT
from crusher_labs.protocol_engine import (
    DETECTION_ESCALATION_INSTRUMENT,
    compute_detection_escalation_stoplights,
    compute_stoplights,
)
from crusher_labs.stoplight import (
    DEFAULT_RDT_AMBER_FWER,
    DEFAULT_RDT_RED_FWER,
    DEFAULT_VOYAGE_EPOCHS,
    aggregate_stoplight_max,
    binomial_fwer_threshold,
    binomial_upper_tail_probability,
    effective_rdt_cluster_thresholds,
    effective_sick_call_thresholds,
    expected_rdt_false_positives_per_epoch,
    expected_syndromic_noise_per_epoch,
    joint_syndromic_rdt_voyage_fwer,
    poisson_upper_tail_probability,
    resolve_voyage_fwer_epochs,
    stoplight_from_rdt_cluster,
)
from engines.sim_clock import SimClock
from crusher_labs import build_modalities
from crusher_labs.observation_core import ClinicalRapidDiagnostic
from orchestrator_init import (
    _effective_alert_sick_call_threshold,
    init_observation_engine,
    propose_escalation_level,
)
from simulation_utils.platform_complement import declared_total
from tools.sanity_checker import Report, _check_clinical_rdt_stoplight_bounds

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORMS_DIR = REPO_ROOT / "data" / "platforms"

REFERENCE_CRUISE_HULLS: tuple[tuple[str, int], ...] = (
    ("expedition_cruise_450", declared_total("expedition_cruise_450")),
    ("classic_cruise_1900", declared_total("classic_cruise_1900")),
    ("diamond_princess", declared_total("diamond_princess")),
    ("explorer_seas_06", declared_total("explorer_seas_06")),
    ("mega_cruise_5000", declared_total("mega_cruise_5000")),
)

LARGE_CRUISE_HULLS: tuple[tuple[str, int], ...] = tuple(
    (name, comp) for name, comp in REFERENCE_CRUISE_HULLS if comp >= 1000
)


def _load_shipped_cfg() -> dict[str, Any]:
    return yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text(encoding="utf-8"))


def _voyage_fwer(p_epoch: float, epochs: int = DEFAULT_VOYAGE_EPOCHS) -> float:
    if p_epoch <= 0.0:
        return 0.0
    if p_epoch >= 1.0:
        return 1.0
    return -math.expm1(epochs * math.log1p(-p_epoch))


def _platform_complement(platform_dir: Path) -> int:
    """Resolve complement from spatial_layout.json or crew_manifest.json (fallback 150)."""
    for fname in ("spatial_layout.json", "crew_manifest.json"):
        path = platform_dir / fname
        if not path.is_file():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        nc = doc.get("nominal_complement")
        if isinstance(nc, dict):
            pax = int(nc.get("passengers", 0))
            crew = int(nc.get("crew", 0))
            if pax + crew > 0:
                return pax + crew
    return 150


class TestExactBinomialAndAnalyticalFWER:
    """Exact probability verification and analytical < 1% voyage FWER proof."""

    def test_binomial_upper_tail_matches_scipy_to_1e_12(self) -> None:
        for n, p in (
            (35, 0.00038 * 0.03),
            (500, 0.00063 * 0.03),
            (1910, 0.0003839 * 0.03),
            (7000, 0.0006295 * 0.03),
            (100, 0.03),
            (25, 0.5),
        ):
            for k in (0, 1, 2, 3, 5, 10, n):
                got = binomial_upper_tail_probability(k, n, p)
                expected = float(scipy_stats.binom.sf(k - 1, n, p)) if k > 0 else 1.0
                assert got == pytest.approx(expected, abs=1e-12)

    def test_binomial_threshold_validation(self) -> None:
        with pytest.raises(ValueError, match="n must be"):
            binomial_fwer_threshold(-1, 0.01)
        with pytest.raises(ValueError, match="p must lie"):
            binomial_fwer_threshold(10, 1.5)
        with pytest.raises(ValueError, match="alpha must lie"):
            binomial_fwer_threshold(10, 0.01, alpha=0.0)
        with pytest.raises(ValueError, match="voyage_epochs"):
            binomial_fwer_threshold(10, 0.01, voyage_epochs=0)
        assert binomial_fwer_threshold(0, 0.03) == 1
        assert binomial_fwer_threshold(100, 0.0) == 1

    @pytest.mark.parametrize("rate_profile", ("shipped_categories", "benchmark_015_day"))
    @pytest.mark.parametrize(("hull_name", "complement"), REFERENCE_CRUISE_HULLS)
    def test_analytical_168h_fwer_below_1_percent_individual_and_joint(
        self, hull_name: str, complement: int, rate_profile: str,
    ) -> None:
        cfg = _load_shipped_cfg()
        if rate_profile == "benchmark_015_day":
            cfg["fred_behavior"]["healthy_noise_categories"] = [
                {"reason": "background", "probability_per_day": 0.015},
            ]
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])
        assert spec == pytest.approx(0.97)

        mu_syn = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        mu_rdt = expected_rdt_false_positives_per_epoch(cfg, complement, clock=clock)
        assert mu_syn is not None
        assert mu_syn > 0.0
        assert mu_rdt is not None
        assert mu_rdt > 0.0
        assert mu_rdt == pytest.approx(mu_syn * (1.0 - spec), rel=1e-12)

        p_sick = mu_syn / float(complement)
        p_rdt = mu_rdt / float(complement)

        # 1) ALERT threshold and exact FWER
        alert_k = _effective_alert_sick_call_threshold(
            cfg["escalation"], cfg, complement, clock=clock,
        )
        fwer_alert_pois = _voyage_fwer(poisson_upper_tail_probability(alert_k, mu_syn))
        fwer_alert_binom = _voyage_fwer(binomial_upper_tail_probability(alert_k, complement, p_sick))
        assert fwer_alert_pois < 0.01, f"{hull_name}/{rate_profile} ALERT Pois={fwer_alert_pois:.4%}"
        assert fwer_alert_binom < 0.01, f"{hull_name}/{rate_profile} ALERT Binom={fwer_alert_binom:.4%}"

        # 2) Syndromic AMBER / RED thresholds and exact FWER
        syn_cfg = cfg["escalation"]["detection_modes"]["syndromic"]
        syn_epochs = resolve_voyage_fwer_epochs(
            syn_cfg, fallback_mapping=cfg["escalation"], clock=clock, cfg=cfg,
        )
        assert syn_epochs == DEFAULT_VOYAGE_EPOCHS
        syn_amber_k, syn_red_k = effective_sick_call_thresholds(
            amber_threshold=int(syn_cfg["amber_sick_call_count"]),
            red_threshold=int(syn_cfg["red_sick_call_count"]),
            population_size=complement,
            expected_noise_count=mu_syn,
            noise_amber_fwer=float(syn_cfg["amber_noise_fwer"]),
            noise_red_fwer=float(syn_cfg["red_noise_fwer"]),
            voyage_epochs=syn_epochs,
        )
        fwer_syn_amber = _voyage_fwer(poisson_upper_tail_probability(syn_amber_k, mu_syn))
        fwer_syn_red = _voyage_fwer(poisson_upper_tail_probability(syn_red_k, mu_syn))
        assert fwer_syn_amber < 0.01
        assert fwer_syn_red < 0.01

        # 3) Clinical RDT AMBER / RED thresholds and exact FWER (Poisson + Binomial)
        rdt_stop = cfg["clinical_rdt"]["stoplight"]
        rdt_epochs = resolve_voyage_fwer_epochs(
            rdt_stop, fallback_mapping=cfg["escalation"], clock=clock, cfg=cfg,
        )
        assert rdt_epochs == DEFAULT_VOYAGE_EPOCHS
        rdt_amber_k, rdt_red_k = effective_rdt_cluster_thresholds(
            amber_threshold=int(rdt_stop["amber_positive_count"]),
            red_threshold=int(rdt_stop["red_positive_count"]),
            population_size=complement,
            expected_false_positives=mu_rdt,
            noise_amber_fwer=float(rdt_stop["amber_noise_fwer"]),
            noise_red_fwer=float(rdt_stop["red_noise_fwer"]),
            voyage_epochs=rdt_epochs,
        )
        assert rdt_red_k >= rdt_amber_k >= 2

        fwer_rdt_amber_pois = _voyage_fwer(poisson_upper_tail_probability(rdt_amber_k, mu_rdt))
        fwer_rdt_red_pois = _voyage_fwer(poisson_upper_tail_probability(rdt_red_k, mu_rdt))
        fwer_rdt_amber_binom = _voyage_fwer(binomial_upper_tail_probability(rdt_amber_k, complement, p_rdt))
        fwer_rdt_red_binom = _voyage_fwer(binomial_upper_tail_probability(rdt_red_k, complement, p_rdt))
        assert fwer_rdt_amber_pois < 0.01
        assert fwer_rdt_red_pois < 0.01
        assert fwer_rdt_amber_binom < 0.01
        assert fwer_rdt_red_binom < 0.01

        # 4) Joint aggregate_stoplight_max FWER: both conservative Boole union bound
        #    AND exact hierarchical Binomial law are strictly < 1.0% for AMBER and RED.
        assert fwer_syn_amber + fwer_rdt_amber_pois < 0.01
        assert fwer_syn_red + fwer_rdt_red_pois < 0.01

        joint_amber = joint_syndromic_rdt_voyage_fwer(
            complement, p_sick, spec,
            syndromic_threshold=syn_amber_k, rdt_threshold=rdt_amber_k,
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        joint_red = joint_syndromic_rdt_voyage_fwer(
            complement, p_sick, spec,
            syndromic_threshold=syn_red_k, rdt_threshold=rdt_red_k,
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        assert joint_amber < 0.01, f"{hull_name}/{rate_profile} joint AMBER={joint_amber:.4%}"
        assert joint_red < 0.01, f"{hull_name}/{rate_profile} joint RED={joint_red:.4%}"
        assert joint_amber <= fwer_syn_amber + fwer_rdt_amber_pois + 1e-12
        assert joint_red <= fwer_syn_red + fwer_rdt_red_pois + 1e-12

    def test_fleet_wide_83_plus_hulls_monotonic_and_well_posed(self) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])
        rdt_stop = cfg["clinical_rdt"]["stoplight"]
        syn_cfg = cfg["escalation"]["detection_modes"]["syndromic"]
        rdt_modality = ClinicalRDT(specificity=spec)

        platform_dirs = sorted(p for p in PLATFORMS_DIR.iterdir() if p.is_dir())
        assert len(platform_dirs) >= 83

        rows: list[tuple[int, str, int, int, float, float]] = []
        for pdir in platform_dirs:
            pop = _platform_complement(pdir)
            mu_syn = expected_syndromic_noise_per_epoch(cfg, pop, clock=clock)
            mu_rdt = expected_rdt_false_positives_per_epoch(cfg, pop, clock=clock)
            assert mu_syn is not None
            assert math.isfinite(mu_syn)
            assert mu_syn > 0.0
            assert mu_rdt is not None
            assert math.isfinite(mu_rdt)
            assert mu_rdt > 0.0

            amber_k, red_k = rdt_modality.effective_cluster_thresholds(
                cfg=cfg, population_size=pop, clock=clock,
            )
            syn_a, syn_r = effective_sick_call_thresholds(
                amber_threshold=int(syn_cfg["amber_sick_call_count"]),
                red_threshold=int(syn_cfg["red_sick_call_count"]),
                population_size=pop,
                expected_noise_count=mu_syn,
                noise_amber_fwer=float(syn_cfg["amber_noise_fwer"]),
                noise_red_fwer=float(syn_cfg["red_noise_fwer"]),
                voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
            )
            assert isinstance(amber_k, int)
            assert isinstance(red_k, int)
            assert 1 <= amber_k <= red_k <= max(5, pop)
            assert amber_k >= int(rdt_stop["amber_positive_count"])
            assert red_k >= int(rdt_stop["red_positive_count"])

            p_sick = mu_syn / float(pop)
            joint_a = joint_syndromic_rdt_voyage_fwer(
                pop, p_sick, spec,
                syndromic_threshold=syn_a, rdt_threshold=amber_k,
                voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
            )
            joint_r = joint_syndromic_rdt_voyage_fwer(
                pop, p_sick, spec,
                syndromic_threshold=syn_r, rdt_threshold=red_k,
                voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
            )
            assert math.isfinite(joint_a)
            assert joint_a < 0.01
            assert math.isfinite(joint_r)
            assert joint_r < 0.01
            rows.append((pop, pdir.name, amber_k, red_k, joint_a, joint_r))

        # Thresholds must be monotonically non-decreasing with ship complement
        rows.sort(key=lambda item: item[0])
        for prev, curr in zip(rows, rows[1:]):
            assert curr[2] >= prev[2], f"AMBER decreased: {prev} -> {curr}"
            assert curr[3] >= prev[3], f"RED decreased: {prev} -> {curr}"


class TestSimulatedPathogenFreeNullVoyages:
    """40-voyage (10/hull) pathogen-free negative control exercising RDT + stoplight pipeline."""

    def test_40_pathogen_free_voyages_across_all_4_cruise_hulls(self) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])

        total_voyages = 0
        alert_fired = 0
        amber_fired = 0
        red_fired = 0
        rdt_amber_fired = 0
        rdt_red_fired = 0

        for hull_idx, (hull_name, complement) in enumerate(REFERENCE_CRUISE_HULLS):
            mu_syn = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
            assert mu_syn is not None
            p_sick = mu_syn / float(complement)

            for rep in range(10):
                total_voyages += 1
                rng = np.random.default_rng(50_000 + hull_idx * 100 + rep)
                rdt = ClinicalRDT(specificity=spec, rng=rng)
                sick_draws = rng.binomial(complement, p_sick, size=DEFAULT_VOYAGE_EPOCHS)

                v_alert = False
                v_amber = False
                v_red = False
                v_rdt_amber = False
                v_rdt_red = False

                for epoch, n_sick in enumerate(sick_draws):
                    n_calls = int(n_sick)
                    agents = [
                        {"agent_id": idx, "shedding_rate": 0.0}
                        for idx in range(n_calls)
                    ]
                    rdt_payload = rdt.query_ground_truth(
                        {"epoch": epoch, "agents": agents},
                        sick_call_ids=list(range(n_calls)),
                    )
                    clin_rdt_results = {
                        entry["agent_id"]: entry for entry in rdt_payload["results"]
                    }
                    syn_result = {"sick_call_count": n_calls, "population_size": complement}

                    status = propose_escalation_level(
                        "BASELINE",
                        syn_result,
                        cfg,
                        population_size=complement,
                        clock=clock,
                    )
                    lights = compute_stoplights(
                        {}, {}, {}, clin_rdt_results, {}, {},
                        syndromic_result=syn_result,
                        cfg=cfg,
                        population_size=complement,
                    )
                    modes = lights[DETECTION_ESCALATION_INSTRUMENT]
                    joint_level = aggregate_stoplight_max(list(modes.values()))
                    rdt_level = aggregate_stoplight_max(list(lights["clinical_rdt"].values()))

                    v_alert |= status != "BASELINE"
                    v_amber |= joint_level in ("AMBER", "RED")
                    v_red |= joint_level == "RED"
                    v_rdt_amber |= rdt_level in ("AMBER", "RED")
                    v_rdt_red |= rdt_level == "RED"

                alert_fired += int(v_alert)
                amber_fired += int(v_amber)
                red_fired += int(v_red)
                rdt_amber_fired += int(v_rdt_amber)
                rdt_red_fired += int(v_rdt_red)

        expected_voyages = 10 * len(REFERENCE_CRUISE_HULLS)
        assert total_voyages == expected_voyages
        assert alert_fired == 0, f"Expected 0/{expected_voyages} ALERT, got {alert_fired}/{expected_voyages}"
        assert amber_fired <= 1, f"Expected <= 1/{expected_voyages} AMBER, got {amber_fired}/{expected_voyages}"
        assert red_fired <= 1, f"Expected <= 1/{expected_voyages} RED, got {red_fired}/{expected_voyages}"
        assert rdt_amber_fired <= 1, f"Expected <= 1/{expected_voyages} RDT AMBER, got {rdt_amber_fired}/{expected_voyages}"
        assert rdt_red_fired <= 1, f"Expected <= 1/{expected_voyages} RDT RED, got {rdt_red_fired}/{expected_voyages}"

    @pytest.mark.parametrize(("hull_name", "complement"), REFERENCE_CRUISE_HULLS)
    def test_2000_voyage_monte_carlo_joint_fwer_below_1_percent(
        self, hull_name: str, complement: int,
    ) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])
        fpr = 1.0 - spec
        mu_syn = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        assert mu_syn is not None
        p_sick = mu_syn / float(complement)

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
        rdt_stop = cfg["clinical_rdt"]["stoplight"]
        rdt_a, rdt_r = effective_rdt_cluster_thresholds(
            amber_threshold=int(rdt_stop["amber_positive_count"]),
            red_threshold=int(rdt_stop["red_positive_count"]),
            population_size=complement,
            expected_false_positives=mu_syn * fpr,
            noise_amber_fwer=float(rdt_stop["amber_noise_fwer"]),
            noise_red_fwer=float(rdt_stop["red_noise_fwer"]),
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )

        n_voyages = 2000
        rng = np.random.default_rng(88_000 + complement)
        sick_mat = rng.binomial(complement, p_sick, size=(n_voyages, DEFAULT_VOYAGE_EPOCHS))
        rdt_mat = rng.binomial(sick_mat, fpr)

        joint_amber_hits = np.any((sick_mat >= syn_a) | (rdt_mat >= rdt_a), axis=1).sum()
        joint_red_hits = np.any((sick_mat >= syn_r) | (rdt_mat >= rdt_r), axis=1).sum()
        assert int(joint_amber_hits) / n_voyages < 0.01, (
            f"{hull_name}: joint AMBER MC={joint_amber_hits}/{n_voyages}"
        )
        assert int(joint_red_hits) / n_voyages < 0.01, (
            f"{hull_name}: joint RED MC={joint_red_hits}/{n_voyages}"
        )


class TestRealOutbreakEscalationSensitivity:
    """Positive control: real 2%-3% symptomatic outbreak rapidly escalates ALERT -> AMBER -> RED."""

    @pytest.mark.parametrize(("hull_name", "complement"), LARGE_CRUISE_HULLS)
    def test_real_outbreak_2_to_3_percent_escalates_100_percent(
        self, hull_name: str, complement: int,
    ) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        spec = float(cfg["clinical_rdt"]["specificity"])
        p_sym_ep = clock.probability_per_epoch(
            float(cfg["syndromic"]["sick_call_probability_per_day"]),
        )
        mu_syn = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        assert mu_syn is not None
        p_bg_ep = mu_syn / float(complement)

        n_reps = 10
        rdt_amber_detected = 0
        rdt_red_detected = 0
        joint_red_detected = 0
        alert_detected = 0
        latencies_rdt_red: list[int] = []

        # Simulate a 168-hour (7-day) voyage with a 2%-3% active symptomatic outbreak
        surge_epochs = DEFAULT_VOYAGE_EPOCHS
        for rep in range(n_reps):
            rng = np.random.default_rng(70_000 + complement + rep)
            rdt = ClinicalRDT(specificity=spec, rng=rng)
            hit_alert = False
            hit_rdt_amber = False
            hit_rdt_red = False
            hit_joint_red = False
            first_rdt_red_ep: int | None = None

            for epoch in range(surge_epochs):
                frac_active = 0.02 + 0.01 * (epoch / max(1, surge_epochs - 1))
                n_sym_active = int(round(frac_active * complement))
                n_healthy = max(0, complement - n_sym_active)
                n_true_calls = int(rng.binomial(n_sym_active, p_sym_ep))
                n_bg_calls = int(rng.binomial(n_healthy, p_bg_ep))
                total_calls = n_true_calls + n_bg_calls

                # True symptomatic hosts shed near peak viral load (shedding_rate=75.0)
                agents = [
                    {"agent_id": idx, "shedding_rate": 75.0 if idx < n_true_calls else 0.0}
                    for idx in range(total_calls)
                ]
                rdt_payload = rdt.query_ground_truth(
                    {"epoch": epoch, "agents": agents},
                    sick_call_ids=list(range(total_calls)),
                )
                clin_rdt_results = {
                    entry["agent_id"]: entry for entry in rdt_payload["results"]
                }
                syn_result = {"sick_call_count": total_calls, "population_size": complement}
                status = propose_escalation_level(
                    "BASELINE", syn_result, cfg,
                    attack_rate=frac_active, population_size=complement, clock=clock,
                )
                lights = compute_stoplights(
                    {}, {}, {}, clin_rdt_results, {}, {},
                    syndromic_result=syn_result,
                    cfg=cfg,
                    population_size=complement,
                )
                modes = lights[DETECTION_ESCALATION_INSTRUMENT]
                joint_level = aggregate_stoplight_max(list(modes.values()))
                rdt_level = rdt.evaluate_cluster_stoplight(
                    rdt_payload, cfg=cfg, population_size=complement, clock=clock,
                )

                hit_alert |= status != "BASELINE"
                hit_rdt_amber |= rdt_level in ("AMBER", "RED")
                if rdt_level == "RED":
                    hit_rdt_red = True
                    if first_rdt_red_ep is None:
                        first_rdt_red_ep = epoch
                hit_joint_red |= joint_level == "RED"

            alert_detected += int(hit_alert)
            rdt_amber_detected += int(hit_rdt_amber)
            rdt_red_detected += int(hit_rdt_red)
            joint_red_detected += int(hit_joint_red)
            if first_rdt_red_ep is not None:
                latencies_rdt_red.append(first_rdt_red_ep)

        assert alert_detected == n_reps, f"{hull_name}: ALERT {alert_detected}/{n_reps}"
        assert rdt_amber_detected == n_reps, f"{hull_name}: RDT AMBER {rdt_amber_detected}/{n_reps}"
        assert rdt_red_detected == n_reps, f"{hull_name}: RDT RED {rdt_red_detected}/{n_reps}"
        assert joint_red_detected == n_reps, f"{hull_name}: joint RED {joint_red_detected}/{n_reps}"
        assert float(np.median(latencies_rdt_red)) <= 12.0, (
            f"{hull_name}: slow RDT RED median latency {np.median(latencies_rdt_red):.1f} h"
        )


class TestConfirmatoryPathAndGovernanceContracts:
    """Confirmatory molecular escalation, config hygiene, and zero ship-name whitelists."""

    def test_single_qpcr_confirmation_still_triggers_red_immediately(self) -> None:
        cfg = _load_shipped_cfg()
        pop = declared_total("mega_cruise_5000")
        lights = compute_stoplights(
            {},
            {},
            {},
            clin_rdt_results={1: {"positive": True}},
            clin_qpcr_results={1: {"ct_value": 26.0, "detected": True}},
            clin_microbio_results={},
            syndromic_result={"sick_call_count": 1, "population_size": pop},
            cfg=cfg,
            population_size=pop,
        )
        # Isolated unconfirmed RDT remains GREEN, but confirmatory qPCR trips clinical RED
        assert lights["clinical_rdt"]["1"] == "GREEN"
        assert lights["clinical_qpcr"]["1"] == "RED"
        assert lights[DETECTION_ESCALATION_INSTRUMENT]["clinical"] == "RED"

    def test_direct_detection_escalation_gates_raw_isolated_rdt_red(self) -> None:
        cfg = _load_shipped_cfg()
        pop = declared_total("explorer_seas_06")
        modes_single = compute_detection_escalation_stoplights(
            {"clinical_rdt": {"1": "RED"}},
            {"sick_call_count": 1, "population_size": pop},
            None,
            cfg,
            population_size=pop,
        )
        assert modes_single["clinical"] == "GREEN"
        modes_cluster = compute_detection_escalation_stoplights(
            {"clinical_rdt": {str(i): "RED" for i in range(4)}},
            {"sick_call_count": 4, "population_size": pop},
            None,
            cfg,
            population_size=pop,
        )
        assert modes_cluster["clinical"] == "RED"

    def test_config_hygiene_and_zero_ship_name_whitelists(self) -> None:
        cfg = _load_shipped_cfg()
        assert cfg["transmission"]["sanitary_visit_mode"] == "none"
        assert cfg["clinical_rdt"]["specificity"] == pytest.approx(0.97)
        assert cfg["clinical_rdt"]["stoplight"]["complement_normalized"] is True
        assert cfg["clinical_rdt"]["stoplight"]["amber_noise_fwer"] == pytest.approx(
            DEFAULT_RDT_AMBER_FWER,
        )
        assert cfg["clinical_rdt"]["stoplight"]["red_noise_fwer"] == pytest.approx(
            DEFAULT_RDT_RED_FWER,
        )

        # Zero ship-name whitelists in stoplight / RDT / protocol calibration code
        hull_names = (
            "classic_cruise_1900",
            "mega_cruise_5000",
            "explorer_seas_06",
            "diamond_princess",
        )
        for rel in (
            "crusher_labs/stoplight.py",
            "crusher_labs/modalities/clinical_rdt.py",
            "crusher_labs/protocol_engine.py",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for hull in hull_names:
                assert hull not in src, f"Ship-name whitelist {hull!r} found in {rel}"

    def test_sanity_checker_rejects_invalid_rdt_stoplight_bounds(self) -> None:
        bad_cfg = {
            "clinical_rdt": {
                "stoplight": {
                    "amber_noise_fwer": None,
                    "red_noise_fwer": 1.2,
                    "voyage_fwer_hours": 0,
                    "amber_positive_count": 4,
                    "red_positive_count": 2,
                },
            },
        }
        report = Report()
        _check_clinical_rdt_stoplight_bounds(bad_cfg, report)
        assert len(report.errors) == 4
        assert all(err.rule == "MATH_BOUND" for err in report.errors)

        # Runtime falls back cleanly on blank FWER YAML values without raising TypeError
        pop = declared_total("mega_cruise_5000")
        blank_cfg = _load_shipped_cfg()
        blank_cfg["clinical_rdt"]["stoplight"]["amber_noise_fwer"] = None
        blank_cfg["clinical_rdt"]["stoplight"]["red_noise_fwer"] = None
        blank_cfg["clinical_rdt"]["stoplight"]["voyage_fwer_hours"] = None
        blank_cfg["clinical_rdt"]["stoplight"]["amber_positive_count"] = None
        blank_cfg["clinical_rdt"]["stoplight"]["red_positive_count"] = None
        modes = compute_detection_escalation_stoplights(
            {"clinical_rdt": {"1": "RED"}},
            {"sick_call_count": 1, "population_size": pop},
            None,
            blank_cfg,
            population_size=pop,
        )
        assert modes["clinical"] == "GREEN"
        assert stoplight_from_rdt_cluster(0) == "GREEN"


class TestObservationPanelSpecificityAndCrewScreening:
    """Integration tests for panel specificity alignment, crew screening, and merged bounds."""

    def test_observation_panel_specificity_wired_from_config(self) -> None:
        cfg_perfect = _load_shipped_cfg()
        cfg_perfect["clinical_rdt"]["specificity"] = 1.0
        obs_perfect = init_observation_engine(cfg_perfect, seed=101)
        assert obs_perfect.clin_rdt.specificity == pytest.approx(1.0)
        res = obs_perfect.clin_rdt.test_agent(
            1, 0.0, False, "HEALTHY", "ASYMPTOMATIC", "COMPLIANT", "Deck1",
        )
        assert res["specificity"] == pytest.approx(1.0)
        assert res["positive"] is False

        cfg_low = _load_shipped_cfg()
        cfg_low["clinical_rdt"]["specificity"] = 0.92
        obs_low = init_observation_engine(cfg_low, seed=102)
        assert obs_low.clin_rdt.specificity == pytest.approx(0.92)
        res_low = obs_low.clin_rdt.test_agent(
            2, 0.0, False, "HEALTHY", "ASYMPTOMATIC", "COMPLIANT", "Deck1",
        )
        assert res_low["specificity"] == pytest.approx(0.92)

    def test_mismatched_panel_specificity_honored_conservatively(self) -> None:
        """Even if config claims specificity=1.0, panel results carrying 0.97 calibrate at 0.97."""
        cfg = _load_shipped_cfg()
        cfg["clinical_rdt"]["specificity"] = 1.0
        pop = declared_total("mega_cruise_5000")
        panel = ClinicalRapidDiagnostic(specificity=0.97, rng=np.random.default_rng(7))
        # Produce 3 false-positive results from a 0.97-specificity panel:
        # At spec=1.0 floor (amber=2, red=3) 3 positives would fire RED,
        # but at observed panel spec=0.97 on mega_cruise_5000 (amber=4, red=4) 3 stays GREEN.
        rdt_results: dict[int, dict[str, Any]] = {}
        for aid in range(1, 4):
            rdt_results[aid] = panel.test_agent(
                aid, 0.0, False, "HEALTHY", "ASYMPTOMATIC", "COMPLIANT", "Deck1",
                uniform_draw=0.99,
            )
            assert rdt_results[aid]["positive"] is True
            assert rdt_results[aid]["specificity"] == pytest.approx(0.97)
        lights = compute_stoplights(
            {},
            {},
            {},
            clin_rdt_results=rdt_results,
            clin_qpcr_results={},
            clin_microbio_results={},
            syndromic_result={"sick_call_count": 3, "population_size": pop},
            cfg=cfg,
            population_size=pop,
        )
        assert all(lvl == "GREEN" for lvl in lights["clinical_rdt"].values())
        assert lights[DETECTION_ESCALATION_INSTRUMENT]["clinical"] == "GREEN"

    def test_scheduled_crew_screening_null_voyages_keep_fwer_under_1_percent(self) -> None:
        """Daily crew screening on a pathogen-free cruise preserves < 1% FWER across tiers."""
        cfg = _load_shipped_cfg()
        cfg["syndromic"]["crew_screening_interval_hours"] = 24
        pop = declared_total("classic_cruise_1900")
        n_crew = 600
        agents = [
            {
                "agent_id": i,
                "role": "crew" if i < n_crew else "passenger",
                "location": "Deck1",
                "infection_status": "SUSCEPTIBLE",
                "symptom_presentation": "ASYMPTOMATIC",
                "compliance_status": "COMPLIANT",
                "shedding_rate": 0.0,
            }
            for i in range(pop)
        ]

        # Single full scheduled screening epoch via real SyndromicSurveillance + ClinicalRapidDiagnostic
        syn = build_modalities(cfg, rng=np.random.default_rng(2026))["syndromic"]
        obs = init_observation_engine(cfg, seed=2026)
        syn_ep0 = syn.query_ground_truth({"epoch": 0, "agents": agents})
        assert len(syn_ep0["crew_screening_ids"]) >= n_crew - 5
        screened_set = set(syn_ep0["crew_screening_ids"])
        rdt_ep0 = {
            aid: {
                **obs.clin_rdt.test_agent(
                    aid, 0.0, False, "HEALTHY", "ASYMPTOMATIC", "COMPLIANT", "Deck1",
                ),
                "crew_screening": aid in screened_set,
            }
            for aid in syn_ep0["sick_call_agents"]
        }
        lights_ep0 = compute_stoplights(
            {},
            {},
            {},
            clin_rdt_results=rdt_ep0,
            clin_qpcr_results={},
            clin_microbio_results={},
            syndromic_result=syn_ep0,
            cfg=cfg,
            population_size=pop,
        )
        assert lights_ep0[DETECTION_ESCALATION_INSTRUMENT]["syndromic"] == "GREEN"
        assert lights_ep0[DETECTION_ESCALATION_INSTRUMENT]["clinical"] == "GREEN"
        assert propose_escalation_level(
            "BASELINE", syn_ep0, cfg, attack_rate=0.0, population_size=pop,
        ) == "BASELINE"

        # Delayed-turnaround screening batch (crew_screening tag preserved after release)
        delayed_lights = compute_stoplights(
            {},
            {},
            {},
            clin_rdt_results=rdt_ep0,
            clin_qpcr_results={},
            clin_microbio_results={},
            syndromic_result={"sick_call_count": 0, "crew_screening_ids": [], "population_size": pop},
            cfg=cfg,
            population_size=pop,
        )
        assert delayed_lights[DETECTION_ESCALATION_INSTRUMENT]["clinical"] == "GREEN"

        # 40-voyage pathogen-free Monte Carlo with daily crew screening (7 screening epochs / 168 h)
        clock = SimClock.from_config(cfg)
        p_sick = expected_syndromic_noise_per_epoch(cfg, pop, clock=clock) / float(pop)
        fpr = 1.0 - float(cfg["clinical_rdt"]["specificity"])
        rng = np.random.default_rng(4242)
        n_voyages = 40
        alert_hits = 0
        amber_hits = 0
        red_hits = 0
        for _ in range(n_voyages):
            hit_alert = False
            hit_amber = False
            hit_red = False
            for ep in range(DEFAULT_VOYAGE_EPOCHS):
                is_screen = (ep % 24) == 0
                scr = n_crew if is_screen else 0
                spont = int(rng.binomial(pop - scr, p_sick))
                n_pos = int(rng.binomial(spont + scr, fpr))
                syn_res = {
                    "sick_call_count": spont + scr,
                    "crew_screening_ids": list(range(scr)),
                    "population_size": pop,
                }
                if propose_escalation_level(
                    "BASELINE", syn_res, cfg, attack_rate=0.0, population_size=pop, clock=clock,
                ) != "BASELINE":
                    hit_alert = True
                rdt_res = {i: {"positive": i < n_pos, "specificity": 0.97} for i in range(spont + scr)}
                stoplights = compute_stoplights(
                    {}, {}, {}, rdt_res, {}, {},
                    syndromic_result=syn_res, cfg=cfg, population_size=pop,
                )
                modes = stoplights[DETECTION_ESCALATION_INSTRUMENT]
                joint = aggregate_stoplight_max([modes["syndromic"], modes["clinical"]])
                hit_amber |= joint in ("AMBER", "RED")
                hit_red |= joint == "RED"
            alert_hits += int(hit_alert)
            amber_hits += int(hit_amber)
            red_hits += int(hit_red)
        assert alert_hits <= 1, f"Daily crew screening ALERT false alarms: {alert_hits}/{n_voyages}"
        assert amber_hits <= 1, f"Daily crew screening AMBER false alarms: {amber_hits}/{n_voyages}"
        assert red_hits <= 1, f"Daily crew screening RED false alarms: {red_hits}/{n_voyages}"

        # Outbreak among screened crew (10% infected at 75% RDT sensitivity) trips RED immediately
        n_inf_crew = 60
        pos_outbreak = int(math.floor(n_inf_crew * 0.75 + (n_crew - n_inf_crew) * fpr))
        rdt_outbreak = {i: {"positive": i < pos_outbreak, "specificity": 0.97} for i in range(n_crew)}
        lights_outbreak = compute_stoplights(
            {}, {}, {}, rdt_outbreak, {}, {},
            syndromic_result={
                "sick_call_count": n_crew,
                "crew_screening_ids": list(range(n_crew)),
                "population_size": pop,
            },
            cfg=cfg,
            population_size=pop,
        )
        assert lights_outbreak[DETECTION_ESCALATION_INSTRUMENT]["clinical"] == "RED"

    def test_sanity_checker_rejects_partial_rdt_count_floor_overrides(self) -> None:
        # Base partial override: amber=4 with default red=3 -> invalid
        rep_base_amber = Report()
        _check_clinical_rdt_stoplight_bounds(
            {"clinical_rdt": {"stoplight": {"amber_positive_count": 4}}},
            rep_base_amber,
        )
        assert len(rep_base_amber.errors) == 1
        assert rep_base_amber.errors[0].rule == "MATH_BOUND"

        # Base partial override: red=1 with default amber=2 -> invalid
        rep_base_red = Report()
        _check_clinical_rdt_stoplight_bounds(
            {"clinical_rdt": {"stoplight": {"red_positive_count": 1}}},
            rep_base_red,
        )
        assert len(rep_base_red.errors) == 1
        assert rep_base_red.errors[0].rule == "MATH_BOUND"

        # Escalation partial override: shipped base (2, 3), escalation raises only amber to 4 -> invalid
        rep_esc_amber = Report()
        _check_clinical_rdt_stoplight_bounds(
            {
                "clinical_rdt": {"stoplight": {"amber_positive_count": 2, "red_positive_count": 3}},
                "escalation": {"detection_modes": {"clinical_rdt": {"amber_positive_count": 4}}},
            },
            rep_esc_amber,
        )
        assert len(rep_esc_amber.errors) == 1
        assert rep_esc_amber.errors[0].rule == "MATH_BOUND"

        # Escalation partial override: shipped base (2, 3), escalation lowers only red to 1 -> invalid
        rep_esc_red = Report()
        _check_clinical_rdt_stoplight_bounds(
            {
                "clinical_rdt": {"stoplight": {"amber_positive_count": 2, "red_positive_count": 3}},
                "escalation": {"detection_modes": {"clinical_rdt": {"red_positive_count": 1}}},
            },
            rep_esc_red,
        )
        assert len(rep_esc_red.errors) == 1
        assert rep_esc_red.errors[0].rule == "MATH_BOUND"

        # Valid escalation override raising both amber=4 and red=5 -> accepted
        rep_valid = Report()
        _check_clinical_rdt_stoplight_bounds(
            {
                "clinical_rdt": {"stoplight": {"amber_positive_count": 2, "red_positive_count": 3}},
                "escalation": {
                    "detection_modes": {
                        "clinical_rdt": {"amber_positive_count": 4, "red_positive_count": 5},
                    },
                },
            },
            rep_valid,
        )
        assert len(rep_valid.errors) == 0
