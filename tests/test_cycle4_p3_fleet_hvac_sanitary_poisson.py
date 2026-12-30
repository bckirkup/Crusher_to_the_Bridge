"""Cycle 4 PR3 regression tests: fleet VSP sanitary, SOLAS hvac_zones, MERV, Poisson FWER.

Covers Gate IDs:
- ADV-045: Fleet-wide VSP §7.3.1 sanitary segregation (0 cross-role / isol+galley / dead heads).
- ADV-074: Fleet-wide SOLAS II-2 / ISO 7547 ``hvac_zones`` audit, ``AHU_Crew`` split, and
  deterministic CONTAM 1-h ``CrewMess -> Cabin_Corridor`` transfer < 1.0%.
- ADV-057: Numeric MERV-8 [0.0, 0.30] and MERV-13 [0.90, 0.99] filter-efficiency bounds.
- ADV-076 / ADV-015: Exact Poisson voyage-FWER (< 1.0% across 168 h) syndromic stoplights
  and rapid escalation sensitivity on >= 2%-3% VSP outbreaks across all 4 cruise hulls.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from crusher_labs.protocol_engine import compute_detection_escalation_stoplights
from crusher_labs.stoplight import (
    DEFAULT_NOISE_AMBER_FWER,
    DEFAULT_NOISE_RED_FWER,
    DEFAULT_VOYAGE_EPOCHS,
    effective_sick_call_thresholds,
    expected_syndromic_noise_per_epoch,
    poisson_fwer_threshold,
    poisson_upper_tail_probability,
    resolve_voyage_fwer_epochs,
    stoplight_from_rolling_sick_calls,
    stoplight_from_sick_call_count,
)
from engines.py_contam_bridge import ContamTransportEngine
from engines.sim_clock import SimClock
from orchestrator_init import (
    _effective_alert_sick_call_threshold,
    propose_escalation_level,
)
from simulation_utils.platform_complement import declared_total
from tools.sanity_checker import (
    AirFlowPaths,
    Report,
    SpatialLayout,
    _check_escalation_fwer_bounds,
    _check_hvac_params,
    check_solas_hvac_segregation,
    check_vsp_sanitary_topology,
    validate_fleet_hulls,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORMS_DIR = REPO_ROOT / "data" / "platforms"
SHIPPED_CONFIG_PATH = REPO_ROOT / "crusher_labs" / "config.yaml"

CRUISE_HULL_COMPLEMENTS: tuple[tuple[str, int], ...] = (
    ("expedition_cruise_450", declared_total("expedition_cruise_450")),
    ("classic_cruise_1900", declared_total("classic_cruise_1900")),
    ("diamond_princess", declared_total("diamond_princess")),
    ("explorer_seas_06", declared_total("explorer_seas_06")),
    ("mega_cruise_5000", declared_total("mega_cruise_5000")),
)

SPLIT_AHU_HULLS: tuple[str, ...] = (
    "classic_cruise_1900",
    "expedition_cruise_450",
    "greg_mortimer",
)


def _load_shipped_cfg() -> dict[str, Any]:
    return yaml.safe_load(SHIPPED_CONFIG_PATH.read_text(encoding="utf-8"))


def _active_cruise_dirs() -> list[Path]:
    active: list[Path] = []
    for pdir in sorted(PLATFORMS_DIR.iterdir()):
        if not pdir.is_dir():
            continue
        manifest = json.loads((pdir / "deck_manifest.json").read_text(encoding="utf-8"))
        if manifest.get("vessel_class") == "passenger_cruise" and not manifest.get(
            "superseded_by"
        ):
            active.append(pdir)
    return active


def _hourly_bg_prob(bg_rate_per_day: float) -> float:
    return 1.0 - (1.0 - bg_rate_per_day) ** (1.0 / 24.0)


def _sample_zone(
    zone_id: str,
    zone_type: str,
    zone_function: str | None = None,
    serves: list[str] | None = None,
) -> dict[str, Any]:
    z: dict[str, Any] = {
        "id": zone_id,
        "type": zone_type,
        "volume_m3": 100.0,
        "deck": "1",
        "display": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0},
    }
    if zone_function is not None:
        z["zone_function"] = zone_function
    if serves is not None:
        z["serves"] = serves
    return z


class TestADV045FleetVspSanitarySegregation:
    """Fleet-wide schema-driven VSP §7.3.1 sanitary segregation lints."""

    def test_all_83_hulls_pass_vsp_sanitary_topology_with_zero_dead_heads(self) -> None:
        platform_dirs = [p for p in sorted(PLATFORMS_DIR.iterdir()) if p.is_dir()]
        assert len(platform_dirs) == 83
        dead_sanitary_zones = 0
        errors_by_hull: dict[str, list[str]] = {}
        for pdir in platform_dirs:
            manifest = json.loads((pdir / "deck_manifest.json").read_text(encoding="utf-8"))
            vc = str(manifest.get("vessel_class") or "unknown")
            layout_raw = json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
            for zone in layout_raw.get("zones", []):
                if zone.get("type") == "Sanitary" and not zone.get("serves"):
                    dead_sanitary_zones += 1
            layout = SpatialLayout.model_validate(layout_raw)
            report = Report()
            check_vsp_sanitary_topology(layout, vc, report)
            if report.errors:
                errors_by_hull[pdir.name] = [str(e) for e in report.errors]
        assert dead_sanitary_zones == 0
        assert errors_by_hull == {}

    def test_all_7_active_cruise_hulls_have_zero_cross_role_sanitary_sharing(self) -> None:
        active = _active_cruise_dirs()
        assert len(active) == 7
        for pdir in active:
            layout = SpatialLayout.model_validate(
                json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
            )
            report = Report()
            check_vsp_sanitary_topology(layout, "passenger_cruise", report)
            assert report.errors == [], f"{pdir.name}: {report.errors}"

    def test_explorer_seas_and_greg_mortimer_heads_are_role_segregated(self) -> None:
        es_zones = {
            z["id"]: z
            for z in json.loads(
                (PLATFORMS_DIR / "explorer_seas_06" / "spatial_layout.json").read_text(
                    encoding="utf-8"
                )
            )["zones"]
        }
        for hid in ("HD_1S_M", "HD_1S_F"):
            serves = set(es_zones[hid]["serves"])
            assert serves == {"CrewMess"}
            assert es_zones[hid]["zone_function"] == "sanitary_crew"
        for hid in ("HD_4G_M", "HD_4G_F"):
            assert set(es_zones[hid]["serves"]) == {"MainGalley"}
            assert es_zones[hid]["zone_function"] == "sanitary_crew"
        for hid in ("HD_1M_M", "HD_1M_F"):
            assert set(es_zones[hid]["serves"]) == {"MedicalCenter", "IsolWard"}
            assert es_zones[hid]["zone_function"] == "sanitary_medical"

        gm_zones = {
            z["id"]: z
            for z in json.loads(
                (PLATFORMS_DIR / "greg_mortimer" / "spatial_layout.json").read_text(
                    encoding="utf-8"
                )
            )["zones"]
        }
        for hid in ("HD_2C_M", "HD_2C_F"):
            serves = set(gm_zones[hid]["serves"])
            assert "MainGalley" in serves
            assert "MedicalClinic" not in serves
            assert "Bridge" not in serves
        for hid in ("HD_3M_M", "HD_3M_F"):
            assert set(gm_zones[hid]["serves"]) == {"MedicalClinic"}
            assert gm_zones[hid]["zone_function"] == "sanitary_medical"
        assert set(gm_zones["HD_7B_M"]["serves"]) == {"Bridge"}

    def test_lint_rejects_isolation_galley_and_medical_crew_sharing(self) -> None:
        layout = SpatialLayout.model_validate(
            {
                "platform": "synthetic_cruise",
                "zones": [
                    _sample_zone("IsolWard", "Medical", "medical_isolation"),
                    _sample_zone("MainGalley", "Room", "galley"),
                    _sample_zone(
                        "HD_BAD",
                        "Sanitary",
                        "sanitary_crew",
                        serves=["IsolWard", "MainGalley"],
                    ),
                ],
            }
        )
        report = Report()
        check_vsp_sanitary_topology(layout, "passenger_cruise", report)
        rules = {f.rule for f in report.errors}
        assert "VSP_SANITARY_SEGREGATION" in rules
        assert len(report.errors) >= 2


class TestADV074AndADV057FleetHvacZonesAndMerv:
    """Fleet-wide SOLAS ``hvac_zones`` audit, ``AHU_Crew`` split, CONTAM transfer, MERV."""

    def test_validate_fleet_hulls_passes_all_83_platforms_with_zero_errors(self) -> None:
        report = validate_fleet_hulls(str(PLATFORMS_DIR))
        assert report.errors == []

    @pytest.mark.parametrize("platform_name", SPLIT_AHU_HULLS)
    def test_ahu_crew_is_split_from_crew_mess_and_commissioned_contam_updated(
        self, platform_name: str,
    ) -> None:
        pdir = PLATFORMS_DIR / platform_name
        airflow = json.loads((pdir / "air_flow_paths.json").read_text(encoding="utf-8"))
        by_id = {hz["id"]: hz for hz in airflow["hvac_zones"]}
        assert "AHU_Crew" in by_id
        assert "AHU_CrewMess" in by_id
        assert "CrewMess" not in by_id["AHU_Crew"]["rooms"]
        assert by_id["AHU_CrewMess"]["rooms"] == ["CrewMess"]
        prj_text = (pdir / "contam" / "platform.prj").read_text(encoding="utf-8")
        assert "AHU_CrewMess" in prj_text

    @pytest.mark.parametrize("platform_name", SPLIT_AHU_HULLS)
    def test_contam_1h_crew_mess_to_cabin_corridor_transfer_below_1_percent(
        self, platform_name: str,
    ) -> None:
        pdir = PLATFORMS_DIR / platform_name
        layout = json.loads((pdir / "spatial_layout.json").read_text(encoding="utf-8"))
        airflow = json.loads((pdir / "air_flow_paths.json").read_text(encoding="utf-8"))
        engine = ContamTransportEngine(
            layout, airflow, filter_efficiency=0.25, natural_decay_rate=0.0,
        )
        initial = {z: 0.0 for z in engine.zone_nodes}
        initial["CrewMess"] = 100.0
        for decay in (0.1, 0.0):
            after_1h = engine.transport_step(initial, natural_decay_rate=decay)
            cc_transfer_pct = sum(
                val for zid, val in after_1h.items() if zid.startswith("CC_")
            )
            assert cc_transfer_pct < 1.0, (
                f"{platform_name} (decay={decay}) CrewMess->CC_* = {cc_transfer_pct:.3f}%"
            )

    def test_solas_hvac_zones_lint_catches_mixed_ahu_and_avoids_comedy_club_fp(self) -> None:
        mixed_airflow = AirFlowPaths.model_validate(
            {
                "platform": "synthetic_cruise",
                "hvac_zones": [
                    {"id": "AHU_Crew", "rooms": ["CC_D1_F", "CrewMess"], "ach": 6.0},
                    {"id": "AHU_Ent", "rooms": ["ComedyClub", "MainLounge"], "ach": 6.0},
                ],
                "cross_zone_links": [],
                "adjacency": [],
            }
        )
        report = Report()
        check_solas_hvac_segregation(mixed_airflow, "passenger_cruise", report)
        assert len(report.errors) == 1
        assert "AHU_Crew" in report.errors[0].message
        assert "ComedyClub" not in report.errors[0].message

    def test_merv_numeric_filter_efficiency_bands(self) -> None:
        for ft, eff in (
            ("MERV-8 (pre-2020)", 0.25),
            ("MERV-8", 0.0),
            ("MERV-8", 0.30),
            ("MERV-13 (post-2020)", 0.90),
            ("MERV-13", 0.95),
            ("MERV-13", 0.99),
        ):
            report = Report()
            _check_hvac_params(
                {"hvac": {"filter_efficiency": eff, "filter_type": ft}}, report,
            )
            assert report.errors == [], f"Unexpected error for {ft} @ {eff}: {report.errors}"

        for ft, bad_eff in (
            ("MERV-8 (pre-2020)", 0.31),
            ("MERV-8", 0.85),
            ("MERV-13 (post-2020)", 0.25),
            ("MERV-13", 0.89),
            ("MERV-13", 0.995),
        ):
            report = Report()
            _check_hvac_params(
                {"hvac": {"filter_efficiency": bad_eff, "filter_type": ft}}, report,
            )
            assert len(report.errors) == 1
            assert report.errors[0].rule == "HVAC_PROVENANCE"


class TestADV076AndADV015ExactPoissonVoyageFwer:
    """Exact Poisson voyage-FWER (< 1.0%) stoplights & VSP outbreak sensitivity."""

    def test_exact_poisson_upper_tail_matches_scipy(self) -> None:
        scipy_stats = pytest.importorskip("scipy.stats")
        for lam in (0.153, 1.202, 2.399, 4.407, 28.86, 105.8):
            for k in (0, 1, max(1, int(lam)), int(lam) + 5, int(lam) + 15):
                got = poisson_upper_tail_probability(k, lam)
                expected = float(scipy_stats.poisson.sf(k - 1, lam)) if k > 0 else 1.0
                assert got == pytest.approx(expected, abs=1e-12)

    def test_poisson_fwer_threshold_validation(self) -> None:
        with pytest.raises(ValueError, match="alpha"):
            poisson_fwer_threshold(2.0, alpha=0.0)
        with pytest.raises(ValueError, match="voyage_epochs"):
            poisson_fwer_threshold(2.0, voyage_epochs=0)

    @pytest.mark.parametrize("rate_profile", ("shipped_categories", "benchmark_015_day"))
    @pytest.mark.parametrize(("hull_name", "complement"), CRUISE_HULL_COMPLEMENTS)
    def test_analytical_168h_pathogen_free_fwer_below_1_percent(
        self, hull_name: str, complement: int, rate_profile: str,
    ) -> None:
        cfg = _load_shipped_cfg()
        if rate_profile == "benchmark_015_day":
            cfg["fred_behavior"]["healthy_noise_categories"] = [
                {"reason": "background", "probability_per_day": 0.015},
            ]
        clock = SimClock.from_config(cfg)
        mu_hr = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        assert mu_hr is not None
        assert mu_hr > 0.0

        alert_k = _effective_alert_sick_call_threshold(
            cfg["escalation"], cfg, complement, clock=clock,
        )
        syn_cfg = cfg["escalation"]["detection_modes"]["syndromic"]
        voyage_ep = resolve_voyage_fwer_epochs(
            syn_cfg, fallback_mapping=cfg["escalation"], clock=clock, cfg=cfg,
        )
        assert voyage_ep == DEFAULT_VOYAGE_EPOCHS
        amber_k, red_k = effective_sick_call_thresholds(
            amber_threshold=int(syn_cfg["amber_sick_call_count"]),
            red_threshold=int(syn_cfg["red_sick_call_count"]),
            population_size=complement,
            expected_noise_count=mu_hr,
            noise_amber_fwer=float(syn_cfg["amber_noise_fwer"]),
            noise_red_fwer=float(syn_cfg["red_noise_fwer"]),
            voyage_epochs=voyage_ep,
        )
        for label, thresh in (("ALERT", alert_k), ("AMBER", amber_k), ("RED", red_k)):
            p_ep = poisson_upper_tail_probability(thresh, mu_hr)
            fwer_168 = 1.0 - (1.0 - p_ep) ** DEFAULT_VOYAGE_EPOCHS
            assert fwer_168 < 0.01, (
                f"{hull_name}/{rate_profile} {label} k={thresh} FWER={fwer_168:.4%}"
            )
        assert red_k >= amber_k

    @pytest.mark.parametrize("rate_profile", ("shipped_categories", "benchmark_015_day"))
    @pytest.mark.parametrize(("hull_name", "complement"), CRUISE_HULL_COMPLEMENTS)
    def test_simulated_168h_pathogen_free_fwer_below_1_percent(
        self, hull_name: str, complement: int, rate_profile: str,
    ) -> None:
        cfg = _load_shipped_cfg()
        if rate_profile == "benchmark_015_day":
            cfg["fred_behavior"]["healthy_noise_categories"] = [
                {"reason": "background", "probability_per_day": 0.015},
            ]
        clock = SimClock.from_config(cfg)
        mu_hr = expected_syndromic_noise_per_epoch(cfg, complement, clock=clock)
        assert mu_hr is not None
        p_hr = mu_hr / float(complement)
        n_voyages = 2000
        rng = np.random.default_rng(202604 + complement)
        draws = rng.binomial(complement, p_hr, size=(n_voyages, DEFAULT_VOYAGE_EPOCHS))

        alert_alarms = 0
        amber_alarms = 0
        red_alarms = 0
        mega_100_alert = 0
        mega_100_amber = 0
        mega_100_red = 0
        for voyage_idx in range(n_voyages):
            max_hourly = int(np.max(draws[voyage_idx]))
            proposed = propose_escalation_level(
                "BASELINE",
                {"sick_call_count": max_hourly, "population_size": complement},
                cfg,
                population_size=complement,
                clock=clock,
            )
            modes = compute_detection_escalation_stoplights(
                {},
                {"sick_call_count": max_hourly, "population_size": complement},
                None,
                cfg,
                population_size=complement,
            )
            if proposed != "BASELINE":
                alert_alarms += 1
                if voyage_idx < 100:
                    mega_100_alert += 1
            if modes["syndromic"] in ("AMBER", "RED"):
                amber_alarms += 1
                if voyage_idx < 100:
                    mega_100_amber += 1
            if modes["syndromic"] == "RED":
                red_alarms += 1
                if voyage_idx < 100:
                    mega_100_red += 1

        assert alert_alarms / n_voyages < 0.01, f"{hull_name}/{rate_profile}: {alert_alarms}/{n_voyages}"
        assert amber_alarms / n_voyages < 0.01, f"{hull_name}/{rate_profile}: {amber_alarms}/{n_voyages}"
        assert red_alarms / n_voyages < 0.01, f"{hull_name}/{rate_profile}: {red_alarms}/{n_voyages}"
        if hull_name == "mega_cruise_5000":
            assert mega_100_alert <= 1
            assert mega_100_amber <= 1
            assert mega_100_red <= 1

    @pytest.mark.parametrize(("hull_name", "complement"), CRUISE_HULL_COMPLEMENTS)
    def test_rapid_escalation_sensitivity_on_2_to_3_percent_vsp_outbreak(
        self, hull_name: str, complement: int,
    ) -> None:
        cfg = _load_shipped_cfg()
        bg_rate = float(cfg["syndromic"]["background_noise_rate"])
        p_hr = _hourly_bg_prob(bg_rate)
        mu_hr = complement * p_hr
        p_sym_hr = 1.0 - (1.0 - float(cfg["syndromic"]["sick_call_probability_per_day"])) ** (
            1.0 / 24.0
        )
        clock = SimClock.from_config(cfg)

        # 1) Rolling 24-h VSP infirmary window detects a 2% active outbreak (>= AMBER)
        #    and 3% outbreak (RED) immediately at expected outbreak load.
        expected_2pct_hr = round(mu_hr + 0.02 * complement * p_sym_hr)
        expected_3pct_hr = round(mu_hr + 0.03 * complement * p_sym_hr)
        light_2pct_24h = stoplight_from_rolling_sick_calls(
            [expected_2pct_hr] * 24,
            expected_noise_per_epoch=mu_hr,
            population_size=complement,
            noise_amber_fwer=DEFAULT_NOISE_AMBER_FWER,
            noise_red_fwer=DEFAULT_NOISE_RED_FWER,
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        light_3pct_24h = stoplight_from_rolling_sick_calls(
            [expected_3pct_hr] * 24,
            expected_noise_per_epoch=mu_hr,
            population_size=complement,
            noise_amber_fwer=DEFAULT_NOISE_AMBER_FWER,
            noise_red_fwer=DEFAULT_NOISE_RED_FWER,
            voyage_epochs=DEFAULT_VOYAGE_EPOCHS,
        )
        assert light_2pct_24h in ("AMBER", "RED"), f"{hull_name}: 2% 24h={light_2pct_24h}"
        assert light_3pct_24h == "RED", f"{hull_name}: 3% 24h={light_3pct_24h}"

        # 2) Hourly peak surge during a 3% VSP outbreak trips ALERT -> SUSPECTED -> CONFIRMED
        #    and RED stoplight without false-alarming at pathogen-free expected load.
        assert (
            stoplight_from_sick_call_count(
                math.floor(mu_hr),
                expected_noise_count=mu_hr,
                population_size=complement,
            )
            == "GREEN"
        )
        peak_3pct_calls = max(
            round(mu_hr + 0.03 * complement * 0.25),
            _effective_alert_sick_call_threshold(cfg["escalation"], cfg, complement, clock=clock),
        )
        s1 = propose_escalation_level(
            "BASELINE",
            {"sick_call_count": peak_3pct_calls, "population_size": complement},
            cfg,
            attack_rate=0.0,
            population_size=complement,
            clock=clock,
        )
        assert s1 == "ALERT"
        s2 = propose_escalation_level(
            s1,
            {"sick_call_count": peak_3pct_calls, "population_size": complement},
            cfg,
            attack_rate=0.02,
            population_size=complement,
            clock=clock,
        )
        assert s2 == "SUSPECTED"
        s3 = propose_escalation_level(
            s2,
            {"sick_call_count": peak_3pct_calls, "population_size": complement},
            cfg,
            attack_rate=0.03,
            population_size=complement,
            clock=clock,
        )
        assert s3 == "CONFIRMED"

        # 3) Decoupled cumulative VSP escalation (ADV-015): smooth 2% / 3% AR
        #    without any single-hour sick-call spike escalates directly out of BASELINE.
        assert (
            propose_escalation_level(
                "BASELINE",
                {"sick_call_count": 0, "population_size": complement},
                cfg,
                attack_rate=0.02,
                population_size=complement,
                clock=clock,
            )
            == "SUSPECTED"
        )
        assert (
            propose_escalation_level(
                "BASELINE",
                {"sick_call_count": 0, "population_size": complement},
                cfg,
                attack_rate=0.03,
                population_size=complement,
                clock=clock,
            )
            == "CONFIRMED"
        )


    def test_syndromic_noise_calibration_matches_healthy_noise_categories(self) -> None:
        cfg = _load_shipped_cfg()
        clock = SimClock.from_config(cfg)
        pop = 5000

        # 1) Shipped categories (0.0042, 0.0030, 0.0020/day) match independent per-epoch product.
        p_cats = [clock.probability_per_epoch(x) for x in (0.0042, 0.0030, 0.0020)]
        expected_shipped = pop * (1.0 - math.prod(1.0 - p for p in p_cats))
        got_shipped = expected_syndromic_noise_per_epoch(cfg, pop, clock=clock)
        assert got_shipped == pytest.approx(expected_shipped, rel=1e-12)

        # 2) Elevated categories raise both ALERT and AMBER/RED thresholds to stay < 1% FWER.
        cfg_high = _load_shipped_cfg()
        cfg_high["fred_behavior"]["healthy_noise_categories"] = [
            {"reason": "heavy_swell", "probability_per_day": 0.05},
        ]
        alert_shipped = _effective_alert_sick_call_threshold(
            cfg["escalation"], cfg, pop, clock=clock,
        )
        alert_high = _effective_alert_sick_call_threshold(
            cfg_high["escalation"], cfg_high, pop, clock=clock,
        )
        assert alert_high > alert_shipped
        mu_high = expected_syndromic_noise_per_epoch(cfg_high, pop, clock=clock)
        assert mu_high is not None
        p_high = poisson_upper_tail_probability(alert_high, mu_high)
        assert 1.0 - (1.0 - p_high) ** DEFAULT_VOYAGE_EPOCHS < 0.01

        # 3) Explicit empty healthy_noise_categories: [] disables noise inflation -> floor applies.
        cfg_empty = _load_shipped_cfg()
        cfg_empty["fred_behavior"]["healthy_noise_categories"] = []
        assert expected_syndromic_noise_per_epoch(cfg_empty, pop, clock=clock) == pytest.approx(0.0)
        assert (
            _effective_alert_sick_call_threshold(
                cfg_empty["escalation"], cfg_empty, pop, clock=clock,
            )
            == int(cfg_empty["escalation"]["alert_sick_call_threshold"])
        )
        modes_empty = compute_detection_escalation_stoplights(
            {}, {"sick_call_count": 2, "population_size": pop}, None, cfg_empty,
            population_size=pop,
        )
        assert modes_empty["syndromic"] == "AMBER"

        # 4) background_noise_rate <= 0 disables noise even with non-empty categories.
        cfg_off = _load_shipped_cfg()
        cfg_off["syndromic"]["background_noise_rate"] = 0.0
        assert expected_syndromic_noise_per_epoch(cfg_off, pop, clock=clock) is None

    def test_blank_fwer_yaml_values_rejected_by_preflight_and_safe_at_runtime(self) -> None:
        raw_yaml = """
escalation:
  complement_normalized_alert: true
  alert_sick_call_threshold: 3
  alert_noise_fwer:
  voyage_fwer_hours:
  detection_modes:
    syndromic:
      complement_normalized: true
      amber_sick_call_count: 2
      red_sick_call_count: 5
      amber_noise_fwer:
      red_noise_fwer:
      voyage_fwer_hours:
syndromic:
  background_noise_rate: 0.015
"""
        parsed = yaml.safe_load(raw_yaml)
        report = Report()
        _check_escalation_fwer_bounds(parsed["escalation"], report)
        assert len(report.errors) == 5
        assert all(err.rule == "MATH_BOUND" for err in report.errors)

        # Runtime falls back cleanly to defaults rather than raising TypeError.
        modes = compute_detection_escalation_stoplights(
            {}, {"sick_call_count": 3, "population_size": 5000}, None, parsed,
            population_size=5000,
        )
        assert modes["syndromic"] == "GREEN"
        proposed = propose_escalation_level(
            "BASELINE",
            {"sick_call_count": 3, "population_size": 5000},
            parsed,
            population_size=5000,
        )
        assert proposed == "BASELINE"

    def test_cruise_recipe_regeneration_segregates_medical_isolation_and_galley_heads(self) -> None:
        import sys

        scripts_dir = str(REPO_ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from cruise_platform_recipes import EXPLORER_SEAS_06, RECIPES
        from generate_cruise_platform_layout import (
            build_air_flow_paths,
            build_spatial_layout,
        )

        # 1) Explorer regeneration puts IsolWard on HD_1M_M/F, MainGalley on HD_1S_M/F,
        #    and keeps MainGalley off passenger heads HD_4P_*.
        exp_layout = build_spatial_layout(EXPLORER_SEAS_06)
        exp_heads = {
            z["id"]: z for z in exp_layout["zones"] if z["type"] == "Sanitary"
        }
        assert set(exp_heads["HD_1M_M"]["serves"]) == {"MedicalCenter", "IsolWard"}
        assert set(exp_heads["HD_1M_F"]["serves"]) == {"MedicalCenter", "IsolWard"}
        assert "MainGalley" in exp_heads["HD_1S_M"]["serves"]
        assert "MainGalley" in exp_heads["HD_1S_F"]["serves"]
        assert "IsolWard" not in exp_heads["HD_1S_M"]["serves"]
        assert "MainGalley" not in exp_heads["HD_4P_M"]["serves"]
        assert "MainGalley" not in exp_heads["HD_4P_F_1"]["serves"]

        exp_af = build_air_flow_paths(
            EXPLORER_SEAS_06, {z["id"] for z in exp_layout["zones"]},
        )
        makeup_src = {
            link["to"]: link["from"]
            for link in exp_af["cross_zone_links"]
            if link.get("path") == "Sanitary_Makeup"
        }
        assert makeup_src["AHU_HD_1M_M"] == "AHU_Medical"
        assert makeup_src["AHU_HD_1M_F"] == "AHU_Medical"

        # 2) Every cruise recipe in RECIPES regenerates cleanly with 0 VSP topology errors.
        for rid, recipe in sorted(RECIPES.items()):
            layout = build_spatial_layout(recipe)
            rep = Report()
            check_vsp_sanitary_topology(
                SpatialLayout.model_validate(layout), "passenger_cruise", rep,
            )
            assert rep.errors == [], f"{rid} recipe VSP errors: {rep.errors}"
