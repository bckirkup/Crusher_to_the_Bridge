"""Stage 1A/1B (C5-1B1) positive & negative control tests for norovirus aerosol,
emesis plume bracket, sanitary dwell-share fomite coupling, Sukhrie 100% edge
conservation, right-censoring-adjusted resolved_a2_clinical_fraction, explicit
enteric withdrawal config, and 83-hull fleet generality.

Covers Gate IDs: ADV-089, ADV-094, ADV-039, ADV-040, ADV-083, ADV-011.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
P2_4_DIR = REPO_ROOT / "campaigns" / "noro" / "p2_4_single_operating_point_reverify"
if str(P2_4_DIR) not in sys.path:
    sys.path.insert(0, str(P2_4_DIR))

import cell as p2_4_cell  # noqa: E402
import design as p2_4_design  # noqa: E402
import reduce as p2_4_reduce  # noqa: E402
from engines.emesis_plume import (  # noqa: E402
    EMESIS_ADJACENT_VOLUME_BRACKET_M3,
    EMESIS_LOCAL_VOLUME_BRACKET_M3,
    EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H,
    clip_opportunity_windows_to_epoch,
    emesis_epoch_remaining_minutes,
    interzonal_exchange_beta_m3_per_h,
    near_field_clearance_time_seconds,
    solve_two_zone_emesis_plume,
)
from engines.infection_dynamics_bridge import (  # noqa: E402
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.sim_clock import HOURS, SimClock  # noqa: E402
from engines.symptom_withdrawal import (  # noqa: E402
    DEFAULT_ACUTE_EMESIS_WITHDRAWAL_PROBABILITY,
    DEFAULT_ENTERIC_WITHDRAWAL_BY_SEVERITY,
    SymptomWithdrawal,
)
from engines.transmission_core import (  # noqa: E402
    SANITARY_DWELL_SECONDS,
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
    platform_in_exposure_cap_scope,
)

PATHOGEN = "norwalk_gi"
_FREE_DAY = ["Free"] * 24  # clock-exempt: 24-hour daily template
_MEAL_DAY = ["Meal"] * 24  # clock-exempt: 24-hour daily template


def _make_agent(
    agent_id: int,
    *,
    zone: str = "TheaterLng",
    schedule: list[str] | None = None,
    gender: str = "male",
) -> KorkinAgent:
    ag = KorkinAgent(
        agent_id=agent_id,
        role="passenger",
        immune=False,
        home_zone="PC_D5_P_F",
        dining_zone="MainDining",
        work_zone=zone,
        free_zone=zone,
        schedule=list(schedule or _FREE_DAY),
        gender=gender,
    )
    ag.current_location = zone
    ag.current_activity = (schedule or _FREE_DAY)[0]
    ag.cabin_mate_ids = frozenset()
    return ag


def _make_sanitary_core(
    *,
    mode: str = "dwell_weighted",
    seed: int = 17,
) -> TransmissionCore:
    return TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={
            "TheaterLng": 4000.0,
            "MainDining": 3000.0,
            "PC_D5_P_F": 800.0,
            "HD_5T_M": 62.1,
            "HD_5T_F": 62.1,
        },
        zone_types={
            "TheaterLng": "Free",
            "MainDining": "Dining",
            "PC_D5_P_F": "Cabin_Corridor",
            "HD_5T_M": "Sanitary",
            "HD_5T_F": "Sanitary",
        },
        zone_floor_areas={"HD_5T_M": 27.0, "HD_5T_F": 27.0},
        sanitary_zone_map={
            "TheaterLng": {"male": "HD_5T_M", "female": "HD_5T_F"},
            "MainDining": {"male": "HD_5T_M", "female": "HD_5T_F"},
        },
        runtime=TransmissionRuntime(clock=SimClock(mode=HOURS)),
        cfg={"transmission": {"sanitary_visit_mode": mode}},
    )


# ---------------------------------------------------------------------------
# 1. ADV-039 / ADV-040 / ADV-083 / ADV-089: Emesis plume near-field bounds,
#    mass closure < 1e-9, 0.0% carryover overlap, and [1.0, 2.88, 12.0] m^3
#    monotonicity.
# ---------------------------------------------------------------------------


def test_emesis_plume_nicas_beta_tau_nf_mass_closure_and_bracket_monotonicity() -> None:
    """Verify exact Nicas (1996) beta, tau_NF, <1e-9 closure, and [1.0, 2.88, 12.0] monotonicity."""
    assert EMESIS_LOCAL_VOLUME_BRACKET_M3 == (1.0, 2.88, 12.0)
    assert EMESIS_ADJACENT_VOLUME_BRACKET_M3 == (3.0, 8.82, 36.0)

    # Exact Nicas (1996) / Keil et al. (2009) check at nominal V_N = 2.88 m^3
    beta_nom = interzonal_exchange_beta_m3_per_h(2.88, EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H)
    tau_nom = near_field_clearance_time_seconds(2.88, EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H)
    assert beta_nom == pytest.approx(699.27, abs=0.05)
    assert tau_nom == pytest.approx(14.83, abs=0.05)
    assert math.isinf(near_field_clearance_time_seconds(2.88, 0.0))

    int_local_vals: list[float] = []
    tau_vals: list[float] = []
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
        assert mb.closure_rel_error < 1e-9
        assert mb.tau_nf_seconds == pytest.approx(plume.tau_nf_seconds, rel=1e-12)
        assert mb.as_dict()["tau_nf_seconds"] == pytest.approx(mb.tau_nf_seconds, rel=1e-12)
        int_local_vals.append(plume.integrated_concentration("local", 0.0, 0.25))
        tau_vals.append(plume.tau_nf_seconds)

    # Strictly monotonic: larger receiving volume -> lower integrated NF concentration, longer tau_NF.
    assert int_local_vals[0] > int_local_vals[1] > int_local_vals[2] > 0.0
    assert 0.0 < tau_vals[0] < tau_vals[1] < tau_vals[2]

    # 0.0% temporal carryover overlap past t_drain (ADV-039 / ADV-083):
    t_rem_min = emesis_epoch_remaining_minutes(0.75, 1.0)
    assert t_rem_min == pytest.approx(15.0)
    clipped = clip_opportunity_windows_to_epoch(
        [(0.0, 10.0), (12.0, 25.0), (16.0, 30.0)],
        pulse_minutes=20.0,
        t_rem_minutes=t_rem_min,
    )
    assert clipped == [(0.0, 10.0), (12.0, 15.0)]
    assert all(hi <= t_rem_min for _lo, hi in clipped)
    # Negative control: event at epoch boundary leaves zero in-epoch window.
    assert clip_opportunity_windows_to_epoch(
        [(0.0, 10.0)], pulse_minutes=15.0, t_rem_minutes=emesis_epoch_remaining_minutes(1.0, 1.0),
    ) == []


# ---------------------------------------------------------------------------
# 2. ADV-089: flush_aerosol in AEROSOL_ROUTES & sanitary dwell-share hand->mouth
# ---------------------------------------------------------------------------


def test_flush_aerosol_classified_in_aerosol_routes_positive_and_negative() -> None:
    """flush_aerosol must be included in AEROSOL_ROUTES and routed to aerosol_dominant_infections."""
    assert "flush_aerosol" in p2_4_cell.AEROSOL_ROUTES
    assert "emesis_aerosol" in p2_4_cell.AEROSOL_ROUTES
    assert "fomite" not in p2_4_cell.AEROSOL_ROUTES

    summary_pos = {
        "infections_by_dominant_route": {
            "flush_aerosol": 4,
            "emesis_aerosol": 2,
            "fomite": 10,
            "direct_contact": 3,
        },
    }
    routed_pos = p2_4_cell._route_counts(summary_pos)
    assert routed_pos["aerosol_dominant_infections"] == 6
    assert routed_pos["fomite_dominant_infections"] == 10
    assert routed_pos["direct_contact_dominant_infections"] == 3

    # Negative control: non-aerosol routes do not leak into aerosol_dominant_infections.
    summary_neg = {"infections_by_dominant_route": {"fomite": 7, "direct_contact": 5}}
    routed_neg = p2_4_cell._route_counts(summary_neg)
    assert routed_neg["aerosol_dominant_infections"] == 0


def test_sanitary_hand_to_mouth_scales_by_dwell_share_and_disallows_eating_rate() -> None:
    """ADV-089: Restroom visit mouth contacts scale by dwell share and never use eating rate."""
    core_san = _make_sanitary_core(seed=41)
    core_full = _make_sanitary_core(seed=41)

    diner_san = _make_agent(10, zone="MainDining", schedule=_MEAL_DAY, gender="male")
    diner_full = _make_agent(10, zone="MainDining", schedule=_MEAL_DAY, gender="male")

    share = SANITARY_DWELL_SECONDS / 3600.0
    san_draws = [
        core_san._fomite_mouth_contacts(
            diner_san, 0, contact_scale=share, allow_eating_rate=False,
        )
        for _ in range(300)
    ]
    full_draws = [
        core_full._fomite_mouth_contacts(
            diner_full, 0, contact_scale=1.0, allow_eating_rate=True,
        )
        for _ in range(300)
    ]
    mean_san = float(np.mean(san_draws))
    mean_full = float(np.mean(full_draws))
    # Full eating rate (~7.7/h) vs sanitary dwell-scaled non-eating rate (~2.9 * 155/3600 = 0.125)
    assert mean_full > 6.5
    assert 0.05 < mean_san < 0.25
    assert mean_san < 0.05 * mean_full

    # End-to-end sanitary delivery across a 40-agent cohort (both pooled and per-surface paths):
    # immediate ingestion during a 155 s visit stays <5% of picked-up mass (preserving >95% on hands).
    for use_per_surface in (False, True):
        core_deliv = _make_sanitary_core(seed=7)
        cohort = [_make_agent(20 + i, zone="MainDining", schedule=_MEAL_DAY, gender="male") for i in range(40)]
        core_deliv._get_susceptible = lambda occ, pid, _c=cohort: list(_c)
        core_deliv._get_shedders = lambda occ, pid, prof: []
        if use_per_surface:
            assert core_deliv._per_surface is not None
            core_deliv._deposit_surface_mass("_default", "HD_5T_M", 1.0e7)
        else:
            core_deliv._per_surface = None
            core_deliv.surface_pools["HD_5T_M"] = 1.0e7
            core_deliv.surface_pools_by_pathogen.setdefault("_default", {})["HD_5T_M"] = 1.0e7
        records = {(ag.agent_id, "HD_5T_M"): 1 for ag in cohort}
        agents = {ag.agent_id: ag for ag in cohort}
        doses: dict[int, float] = {}
        core_deliv._sanitary_fomite_exposure_records(
            records, agents, 0, doses, ContactTracingMatrix(epoch=0), {}, "_default", None, None,
        )
        total_ingested = sum(doses.get(ag.agent_id, 0.0) for ag in cohort)
        total_hand = sum(ag.hand_load_by_pathogen.get("_default", 0.0) for ag in cohort)
        assert total_ingested > 0.0
        assert total_hand > 0.0
        assert total_ingested / (total_ingested + total_hand) < 0.05


# ---------------------------------------------------------------------------
# 3. ADV-094: 100% Sukhrie secondary-edge conservation & resolved_a2_clinical_fraction
# ---------------------------------------------------------------------------


def test_sukhrie_secondary_conservation_with_incubating_source_positive_and_negative() -> None:
    """ADV-094: 100% of human secondaries conserved with zero silently dropped incubating edges."""
    core = _make_sanitary_core(mode="none", seed=55)

    sym_ag = _make_agent(1)
    sym_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
    sym_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.SYMPTOMATIC,
        "onset_time_infected": 24,
        "symptom_severity": "moderate",
        "presented": True,
    })

    asym_ag = _make_agent(2)
    asym_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=96)
    asym_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.NOT_ILL,
        "onset_time_infected": None,
        "presentation_drawn": True,
        "symptom_severity": "asymptomatic",
        "status": InfectionStatus.RECOVERED,
    })

    inc_ag = _make_agent(3)
    inc_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=8)
    inc_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.NOT_ILL,
        "onset_time_infected": None,
        "presentation_drawn": False,
    })

    core._agents_by_id = {1: sym_ag, 2: asym_ag, 3: inc_ag}

    # Negative control (no incubating-source transmission):
    core._record_sukhrie_source_attribution(PATHOGEN, 1)
    core._record_sukhrie_source_attribution(PATHOGEN, 1)
    core._record_sukhrie_source_attribution(PATHOGEN, 2)
    summary_neg = core.sukhrie_transmission_summary(PATHOGEN, [sym_ag, asym_ag, inc_ag])
    assert summary_neg["secondary_from_incubating_source"] == 0
    assert summary_neg["incubating_source_hosts"] == 1
    assert summary_neg["total_human_secondaries"] == 3
    assert (
        summary_neg["secondary_from_symptomatic"]
        + summary_neg["secondary_from_asymptomatic"]
        + summary_neg["secondary_from_incubating_source"]
        + summary_neg["secondary_from_unknown"]
        == summary_neg["total_human_secondaries"]
    )

    # Positive control: inject 2 secondary infections from the still-incubating host (agent 3)
    # plus 1 unmapped orphan source ID (agent 999 not in agents list).
    core._record_sukhrie_source_attribution(PATHOGEN, 3)
    core._record_sukhrie_source_attribution(PATHOGEN, 3)
    core._secondary_counts_by_source[PATHOGEN][999] = 1
    summary_pos = core.sukhrie_transmission_summary(PATHOGEN, [sym_ag, asym_ag, inc_ag])
    assert summary_pos["secondary_from_symptomatic"] == 2
    assert summary_pos["secondary_from_asymptomatic"] == 1
    assert summary_pos["secondary_from_incubating_source"] == 2
    assert summary_pos["secondary_from_unknown"] == 1
    assert summary_pos["total_human_secondaries"] == 6
    assert (
        summary_pos["secondary_from_symptomatic"]
        + summary_pos["secondary_from_asymptomatic"]
        + summary_pos["secondary_from_incubating_source"]
        + summary_pos["secondary_from_unknown"]
        == summary_pos["total_human_secondaries"]
    )


def test_resolved_a2_clinical_fraction_under_right_censoring_positive_and_negative() -> None:
    """ADV-094: resolved_a2 excludes still-incubating hosts while raw a2 retains full denominator."""
    core = _make_sanitary_core(mode="none", seed=61)
    agents: list[KorkinAgent] = []

    # 3 ever-symptomatic hosts
    for i in range(1, 4):
        ag = _make_agent(i)
        ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
        ag.infections[PATHOGEN].update({
            "illness": IllnessStatus.SYMPTOMATIC,
            "onset_time_infected": 24,
            "symptom_severity": "mild",
            "presented": True,
        })
        agents.append(ag)

    # 1 resolved-asymptomatic host -> true resolved clinical fraction = 3 / (3 + 1) = 0.75
    asym = _make_agent(4)
    asym.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=72)
    asym.infections[PATHOGEN].update({
        "illness": IllnessStatus.NOT_ILL,
        "presentation_drawn": True,
        "symptom_severity": "asymptomatic",
    })
    agents.append(asym)

    # Negative control: zero right-censored hosts -> resolved_a2 == raw_a2 == 0.75
    s_no_censor = core.sukhrie_transmission_summary(PATHOGEN, agents)
    raw_no_censor = 3 / len(agents)
    assert s_no_censor["incubating_source_hosts"] == 0
    assert s_no_censor["resolved_a2_clinical_fraction"] == pytest.approx(0.75)
    assert s_no_censor["resolved_a2_clinical_fraction"] == pytest.approx(raw_no_censor)

    # Positive control: add 2 still-incubating hosts at disembarkation -> raw_a2 drops to 3/6 = 0.50,
    # while resolved_a2_clinical_fraction stays exact at 3/4 = 0.75.
    for i in (5, 6):
        inc = _make_agent(i)
        inc.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=4)
        inc.infections[PATHOGEN].update({
            "illness": IllnessStatus.NOT_ILL,
            "onset_time_infected": None,
            "presentation_drawn": False,
        })
        agents.append(inc)

    s_censored = core.sukhrie_transmission_summary(PATHOGEN, agents)
    raw_censored = 3 / len(agents)
    assert raw_censored == pytest.approx(0.50)
    assert s_censored["incubating_source_hosts"] == 2
    assert s_censored["resolved_a2_clinical_fraction"] == pytest.approx(0.75)
    assert s_censored["resolved_a2_clinical_fraction"] > raw_censored

    # Reducer fallback computes exact resolved_a2 even on legacy 79-column rows.
    legacy_row = {"sukhrie_sym_hosts": 75, "sukhrie_asym_hosts": 25}
    assert p2_4_reduce._resolved_a2_value(legacy_row) == pytest.approx(0.75)
    explicit_row = {"resolved_a2_clinical_fraction": 0.78, "sukhrie_sym_hosts": 75, "sukhrie_asym_hosts": 25}
    assert p2_4_reduce._resolved_a2_value(explicit_row) == pytest.approx(0.78)


# ---------------------------------------------------------------------------
# 4. ADV-011 / Config Lock: explicit enteric withdrawal probabilities with
#    sanitary_visit_mode == "none" preserved.
# ---------------------------------------------------------------------------


def test_config_exposes_enteric_withdrawal_and_preserves_sanitary_lock() -> None:
    """ADV-011: Explicit enteric_probability_by_severity & acute_emesis_probability; sanitary locked."""
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text(encoding="utf-8"))
    sw_cfg = cfg["symptom_withdrawal"]
    assert "enteric_probability_by_severity" in sw_cfg
    assert "acute_emesis_probability" in sw_cfg
    assert sw_cfg["enteric_probability_by_severity"] == DEFAULT_ENTERIC_WITHDRAWAL_BY_SEVERITY
    assert sw_cfg["acute_emesis_probability"] == pytest.approx(
        DEFAULT_ACUTE_EMESIS_WITHDRAWAL_PROBABILITY,
    )

    # Confirm SymptomWithdrawal parses the explicit config identically to defaults.
    sw = SymptomWithdrawal(sw_cfg, seed=0)
    assert sw.enteric_probability_by_severity == DEFAULT_ENTERIC_WITHDRAWAL_BY_SEVERITY
    assert sw.acute_emesis_probability == pytest.approx(DEFAULT_ACUTE_EMESIS_WITHDRAWAL_PROBABILITY)

    # Config lock invariants:
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"
    assert "emesis_detectable_min_episodes" not in cfg["transmission"]


# ---------------------------------------------------------------------------
# 5. 83-Hull Fleet Generality & expedition_cruise_450 Wave 3 Readiness
# ---------------------------------------------------------------------------


def test_83_hull_fleet_generality_and_expedition_cruise_450_readiness() -> None:
    """Verify fleet-wide 83-hull scope gating uses vessel_class (no ship-name whitelist)."""
    manifests = sorted((REPO_ROOT / "data" / "platforms").glob("*/deck_manifest.json"))
    assert len(manifests) == 83

    cruise_hulls: list[str] = []
    non_cruise_hulls: list[str] = []
    for manifest_path in manifests:
        pid = manifest_path.parent.name
        data: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        vclass = str(data.get("vessel_class") or "").strip().lower()
        in_scope = platform_in_exposure_cap_scope(pid)
        is_superseded = bool(data.get("superseded_by"))
        if vclass == "passenger_cruise" and not is_superseded:
            assert in_scope is True, f"{pid} is active passenger_cruise but not in scope"
            cruise_hulls.append(pid)
        else:
            assert in_scope is False, (
                f"{pid} (vessel_class={vclass!r}, superseded_by={data.get('superseded_by')!r}) "
                "unexpectedly in scope"
            )
            non_cruise_hulls.append(pid)

    assert len(cruise_hulls) >= 7
    assert "expedition_cruise_450" in cruise_hulls
    assert len(non_cruise_hulls) == len(manifests) - len(cruise_hulls)

    # Verify EXPEDITION_CONFIRMATORY_HULL matches platform files.
    exp = p2_4_design.EXPEDITION_CONFIRMATORY_HULL
    assert exp["platform_id"] == "expedition_cruise_450"
    exp_dir = REPO_ROOT / "data" / "platforms" / "expedition_cruise_450"
    for required in ("deck_manifest.json", "spatial_layout.json", "air_flow_paths.json", "voyage_config.json"):
        assert (exp_dir / required).is_file()
    spatial = json.loads((exp_dir / "spatial_layout.json").read_text(encoding="utf-8"))
    sanitary_heads = [z for z in spatial["zones"] if z.get("type") == "Sanitary"]
    assert len(sanitary_heads) == 13


def test_reducer_incubating_source_totals_distinguish_legacy_mixed_and_measured_zero() -> None:
    """ADV-094 / Devin Review: legacy and mixed groups return None (no false zero), preserving genuine zeros."""
    from campaigns.noro.p2_4_single_operating_point_reverify import reduce as p2_4_reduce

    def _row(
        run_id: str,
        arm_id: str,
        cohort: str,
        hull: str,
        inc_sec: int | None,
    ) -> dict[str, Any]:
        row: dict[str, Any] = {
            "run_id": run_id,
            "arm_id": arm_id,
            "cohort_type": cohort,
            "hull_label": hull,
            "vsp_posted": False,
            "pax_reported_ar": 0.01,
            "crew_reported_ar": 0.005,
            "epidemic_took_off": False,
            "sukhrie_r_asym_over_r_sym": 0.25,
            "sukhrie_sec_unknown": 0,
            "galley_crew_cabin_deliveries": 0,
            "galley_crew_emesis_cleanups": 0,
            "vsp_731_violations": 0,
            "recon_ok": True,
        }
        if inc_sec is not None:
            row["sukhrie_sec_incubating_source"] = inc_sec
        return row

    cells: dict[int, dict[str, Any]] = {
        0: {"row": _row("r0", "arm_legacy", "nonfood_explicit5", "mega_cruise_5000", None), "vsp_731_audit": {"violations": 0}},
        1: {"row": _row("r1", "arm_legacy", "nonfood_explicit5", "mega_cruise_5000", None), "vsp_731_audit": {"violations": 0}},
        2: {"row": _row("r2", "arm_mixed", "nonfood_explicit5", "mega_cruise_5000", 3), "vsp_731_audit": {"violations": 0}},
        3: {"row": _row("r3", "arm_mixed", "nonfood_explicit5", "mega_cruise_5000", None), "vsp_731_audit": {"violations": 0}},
        4: {"row": _row("r4", "arm_zero", "nonfood_explicit5", "mega_cruise_5000", 0), "vsp_731_audit": {"violations": 0}},
        5: {"row": _row("r5", "arm_zero", "nonfood_explicit5", "mega_cruise_5000", 0), "vsp_731_audit": {"violations": 0}},
        6: {"row": _row("r6", "arm_pos", "nonfood_explicit5", "mega_cruise_5000", 3), "vsp_731_audit": {"violations": 0}},
        7: {"row": _row("r7", "arm_pos", "nonfood_explicit5", "mega_cruise_5000", 4), "vsp_731_audit": {"violations": 0}},
    }

    gates = p2_4_reduce.evaluate_gates(cells)["arms"]
    assert gates["arm_legacy"]["c5_sukhrie"]["sec_incubating_source_total"] is None
    assert gates["arm_legacy"]["c5_sukhrie"]["sec_incubating_source_recorded_rows"] == 0
    assert gates["arm_mixed"]["c5_sukhrie"]["sec_incubating_source_total"] is None
    assert gates["arm_mixed"]["c5_sukhrie"]["sec_incubating_source_recorded_rows"] == 1
    assert gates["arm_zero"]["c5_sukhrie"]["sec_incubating_source_total"] == 0
    assert gates["arm_zero"]["c5_sukhrie"]["sec_incubating_source_recorded_rows"] == 2
    assert gates["arm_pos"]["c5_sukhrie"]["sec_incubating_source_total"] == 7
    assert gates["arm_pos"]["c5_sukhrie"]["sec_incubating_source_recorded_rows"] == 2

    table = {
        entry["arm_id"]: entry
        for entry in p2_4_reduce.arm_hull_table(cells)
        if entry["cohort_type"] == "nonfood_explicit5"
    }
    assert table["arm_legacy"]["sukhrie_incubating_source_total"] is None
    assert table["arm_legacy"]["sukhrie_incubating_source_recorded_rows"] == 0
    assert table["arm_mixed"]["sukhrie_incubating_source_total"] is None
    assert table["arm_mixed"]["sukhrie_incubating_source_recorded_rows"] == 1
    assert table["arm_zero"]["sukhrie_incubating_source_total"] == 0
    assert table["arm_zero"]["sukhrie_incubating_source_recorded_rows"] == 2
    assert table["arm_pos"]["sukhrie_incubating_source_total"] == 7
    assert table["arm_pos"]["sukhrie_incubating_source_recorded_rows"] == 2
