"""Regression tests for Cycle-4 P7 norovirus single-operating-point mechanics & artifacts.

Covers:
1. Optional ``emesis_detectable_min_episodes`` (K >= 1 vs shipped default K >= 3):
   bit-identity at default 3, uncensored titre draws for 1-2 episode hosts at K >= 1,
   and strict integer >= 1 validation in both ``draw_emesis_schedule`` and
   ``load_pathogen_profiles``.
2. Native ``galley_crew_cabin_deliveries`` and ``galley_crew_emesis_cleanups``
   counters in ``TransmissionCore.caregiver_telemetry``.
3. Row-level ``docs/norovirus/run_summary.csv`` schema compatibility with
   ``tools.reproducibility.adv020_cmdstan_verification.load_run_summary_input``
   and structural invariants (0 galley-crew deliveries/cleanups, 0 VSP 7.3.1
   violations, masked A5 on non-posted voyages, shipped config unchanged).
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest
import yaml

from engines.infection_dynamics_bridge import IllnessStatus, KorkinAgent
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE,
    EMESIS_DETECTABLE_MIN_EPISODES,
    EMESIS_TITRE_GEC_PER_ML_RANGE,
    TransmissionCore,
    draw_emesis_schedule,
)
from orchestrator_init import load_pathogen_profiles
from tools.reproducibility.adv020_cmdstan_verification import load_run_summary_input

REPO_ROOT = Path(__file__).resolve().parents[1]
PATHOGEN = "norwalk_gi"
ZONE = "Cabin_A"
_FREE_DAY_SCHEDULE = ["Free"] * 24  # clock-exempt: 24-hour daily schedule template


def _emesis_profile(**overrides: object) -> dict[str, object]:
    profile: dict[str, object] = {
        "symptom_onset_day": 0.0,
        "recovery_day": 5,
        "clinical_presentation": {
            "phases": [
                {
                    "name": "acute",
                    "dpi_min": 0,
                    "dpi_max": 2,
                    "features": ["vomiting"],
                },
            ],
        },
        "shedding_curve_log10": [11.0] * 12,
        "asymptomatic_shedding_log10": [11.0] * 12,
        "dose_response": {"model": "exponential", "k": 0.01},
    }
    profile.update(overrides)
    return profile


def _make_agent(agent_id: int = 1, role: str = "passenger", work_zone: str = ZONE) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=ZONE,
        dining_zone=ZONE,
        work_zone=work_zone,
        free_zone=ZONE,
        schedule=list(_FREE_DAY_SCHEDULE),
    )
    agent.current_location = ZONE
    agent.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=0)
    agent.infections[PATHOGEN]["onset_time_infected"] = 0
    agent.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    agent.infections[PATHOGEN]["symptom_axes"] = {
        "vomiting": True,
        "diarrhoea": True,
    }
    return agent


def test_emesis_detectable_min_episodes_default_bit_identical() -> None:
    """Omitting the key must be bit-identical to setting it to the shipped default (3)."""
    p_default = _emesis_profile()
    p_explicit = _emesis_profile(
        emesis_detectable_min_episodes=EMESIS_DETECTABLE_MIN_EPISODES,
    )
    for seed in range(25):
        a1 = _make_agent(agent_id=seed + 1)
        a2 = _make_agent(agent_id=seed + 1)
        draw_emesis_schedule(a1, PATHOGEN, p_default, np.random.default_rng(seed))
        draw_emesis_schedule(a2, PATHOGEN, p_explicit, np.random.default_rng(seed))
        assert a1.emesis_episode_schedule_by_pathogen == a2.emesis_episode_schedule_by_pathogen
        assert a1.emesis_titre_gec_per_ml_by_pathogen == a2.emesis_titre_gec_per_ml_by_pathogen


def test_emesis_detectable_min_episodes_k1_uncensors_low_count_hosts() -> None:
    """At K >= 1, 1- and 2-episode hosts draw from the uncensored titre range."""
    lo_unc, hi_unc = EMESIS_TITRE_GEC_PER_ML_RANGE
    lo_cen, hi_cen = EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE
    p_k3 = _emesis_profile(emesis_episodes_range=[1, 2], emesis_detectable_min_episodes=3)
    p_k1 = _emesis_profile(emesis_episodes_range=[1, 2], emesis_detectable_min_episodes=1)

    for seed in range(20):
        a3 = _make_agent(agent_id=seed + 100)
        a1 = _make_agent(agent_id=seed + 100)
        draw_emesis_schedule(a3, PATHOGEN, p_k3, np.random.default_rng(seed))
        draw_emesis_schedule(a1, PATHOGEN, p_k1, np.random.default_rng(seed))
        s3 = a3.emesis_episode_schedule_by_pathogen[PATHOGEN]
        s1 = a1.emesis_episode_schedule_by_pathogen[PATHOGEN]
        assert len(s3) in (1, 2)
        assert s1 == s3
        t3 = a3.emesis_titre_gec_per_ml_by_pathogen[PATHOGEN]
        t1 = a1.emesis_titre_gec_per_ml_by_pathogen[PATHOGEN]
        assert lo_cen <= t3 <= hi_cen
        assert lo_unc <= t1 <= hi_unc
        assert t1 > hi_cen


@pytest.mark.parametrize(
    "bad_value",
    [None, 0, 0.0, -1, -1.0, True, False, 1.5, float("nan"), float("inf"), float("-inf"), "2"],
)
def test_emesis_detectable_min_episodes_rejects_invalid_values(bad_value: object) -> None:
    """Both draw_emesis_schedule and load_pathogen_profiles reject blank, non-integer, or < 1 values."""
    agent = _make_agent()
    with pytest.raises(ValueError, match="emesis_detectable_min_episodes"):
        draw_emesis_schedule(
            agent,
            PATHOGEN,
            _emesis_profile(emesis_detectable_min_episodes=bad_value),
            np.random.default_rng(0),
        )

    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text())
    cfg.setdefault("transmission", {})["emesis_detectable_min_episodes"] = bad_value
    with pytest.raises(ValueError, match="emesis_detectable_min_episodes"):
        load_pathogen_profiles(cfg)


def test_emesis_detectable_min_episodes_accepts_schema_valid_whole_floats() -> None:
    """Schema-valid whole-valued floats (e.g. 3.0, 1.0) normalize cleanly to int without aborting."""
    for threshold in (1, 3):
        a_int = _make_agent(agent_id=200 + threshold)
        a_flt = _make_agent(agent_id=200 + threshold)
        draw_emesis_schedule(
            a_int,
            PATHOGEN,
            _emesis_profile(emesis_episodes_range=[1, 2], emesis_detectable_min_episodes=threshold),
            np.random.default_rng(threshold),
        )
        draw_emesis_schedule(
            a_flt,
            PATHOGEN,
            _emesis_profile(
                emesis_episodes_range=[1, 2],
                emesis_detectable_min_episodes=float(threshold),
            ),
            np.random.default_rng(threshold),
        )
        assert a_flt.emesis_episode_schedule_by_pathogen == a_int.emesis_episode_schedule_by_pathogen
        assert a_flt.emesis_titre_gec_per_ml_by_pathogen == a_int.emesis_titre_gec_per_ml_by_pathogen
        assert (
            a_flt.emesis_censored_below_lod_by_pathogen
            == a_int.emesis_censored_below_lod_by_pathogen
        )

    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text())
    cfg["multi_pathogen"] = {
        "resolved_profiles": {
            PATHOGEN: _emesis_profile(emesis_detectable_min_episodes=3.0),
        },
    }
    loaded = load_pathogen_profiles(cfg)
    assert loaded[PATHOGEN]["emesis_detectable_min_episodes"] == 3
    assert type(loaded[PATHOGEN]["emesis_detectable_min_episodes"]) is int


def test_load_pathogen_profiles_propagates_emesis_detectable_min_episodes() -> None:
    """Optional transmission.emesis_detectable_min_episodes propagates cleanly into loaded profiles."""
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text())
    cfg.setdefault("transmission", {})["emesis_detectable_min_episodes"] = 1.0
    profiles = load_pathogen_profiles(cfg)
    assert PATHOGEN in profiles
    assert profiles[PATHOGEN]["emesis_detectable_min_episodes"] == 1
    assert type(profiles[PATHOGEN]["emesis_detectable_min_episodes"]) is int


def test_caregiver_telemetry_tracks_galley_crew_separation() -> None:
    """TransmissionCore initializes and tracks galley-crew cabin-delivery/cleanup counters."""
    core = TransmissionCore(
        rng=np.random.default_rng(0),
        zone_volumes={ZONE: 50.0, "MainGalley": 500.0},
        pathogen_profiles={PATHOGEN: _emesis_profile()},
        zone_types={ZONE: "Cabin_Corridor", "MainGalley": "Dining"},
        clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
    )
    core.zone_metadata = {
        ZONE: {"zone_function": "cabin_passenger"},
        "MainGalley": {"zone_function": "galley"},
    }
    core.initialize_zones([ZONE, "MainGalley"])
    assert core.caregiver_telemetry["galley_crew_cabin_deliveries"] == 0
    assert core.caregiver_telemetry["galley_crew_emesis_cleanups"] == 0

    host = _make_agent(agent_id=1, role="passenger", work_zone=ZONE)
    galley_crew = KorkinAgent(
        agent_id=2, role="crew", immune=False,
        home_zone=ZONE, dining_zone=ZONE, work_zone="MainGalley",
        free_zone=ZONE, schedule=list(_FREE_DAY_SCHEDULE),
    )
    hotel_steward = KorkinAgent(
        agent_id=3, role="crew", immune=False,
        home_zone=ZONE, dining_zone=ZONE, work_zone=ZONE,
        free_zone=ZONE, schedule=list(_FREE_DAY_SCHEDULE),
    )
    assert core._is_galley_crew(galley_crew) is True
    assert core._is_galley_crew(hotel_steward) is False
    doses: dict[int, float] = {}
    pw_doses: dict[int, dict[str, float]] = {}
    core._deliver_confined_meal_service(
        host, hotel_steward, 1, PATHOGEN, _emesis_profile(), doses, pw_doses,
    )
    assert core.caregiver_telemetry["service_deliveries"] == 1
    assert core.caregiver_telemetry["galley_crew_cabin_deliveries"] == 0
    core._deliver_confined_meal_service(
        host, galley_crew, 1, PATHOGEN, _emesis_profile(), doses, pw_doses,
    )
    assert core.caregiver_telemetry["service_deliveries"] == 2
    assert core.caregiver_telemetry["galley_crew_cabin_deliveries"] == 1


def test_p7_run_summary_csv_schema_and_invariants(tmp_path: Path) -> None:
    """Committed P7 run_summary.csv passes ADV-020 CmdStan loader and structural invariants."""
    csv_path = REPO_ROOT / "docs" / "norovirus" / "run_summary.csv"
    assert csv_path.is_file()

    payload = load_run_summary_input(tmp_path, csv_path)
    assert payload["schema"] == "crusher/adv020-raw-run-summary-input/v2"
    assert payload["provenance"]["not_original_row_level_run_summary"] is False
    assert payload["provenance"]["reconstructed_from_aggregate"] is False
    assert payload["provenance"]["n_raw_rows"] == 400
    assert payload["provenance"]["n_norovirus_rows"] == 360
    assert payload["stan_data"]["N_runs"] == 360
    assert payload["stan_data"]["P"] == 4

    with csv_path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 400
    for row in rows:
        assert row["recon_ok"] == "True"
        assert int(row["galley_crew_cabin_deliveries"]) == 0
        assert int(row["galley_crew_emesis_cleanups"]) == 0
        assert int(row["vsp_731_violations"]) == 0
        if row["vsp_posted"] == "0":
            assert row["a5_posted"] == ""


def test_shipped_config_unchanged_after_failed_promotion_gate() -> None:
    """Zero arms cleared all four P7 criteria simultaneously; shipped config stays at none."""
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text())
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"
    assert "emesis_detectable_min_episodes" not in cfg["transmission"]
