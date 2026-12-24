"""Regression tests for C4 P2-5A COVID realized D0-15 generation time fixes (ADV-029, ADV-073).

Verifies the three mechanistic fixes in ``engines/transmission_core.py``:
  1. Direct-shedding passive attribution routes (``droplet``, ``hvac_airborne``,
     ``emesis_aerosol``, ``flush_aerosol``) resolve directly to the shedding host
     via ``direct_shedding=True`` instead of chasing stale
     ``hand_source_agent_by_pathogen`` chains, and pre-resolved
     ``source_weights`` never re-chase hand provenance.
  2. ``_hvac_zone_shedders`` and ``_legacy_fomite_deposits`` pass the loaded
     pathogen profile into ``_get_shedders`` so ``sars_cov2_resp`` enforces
     ``ONSET_PEAKED_VIABLE_DAILY`` (admitting presymptomatic viable hosts,
     excluding pre-eclipse ``< 1.7 d`` and post-viable ``dso >= 4`` hosts).
  3. ``_airborne_composition`` uses ``direct_shedding=True``, and both
     ``droplet_exposures`` and ``hvac_downstream_exposures`` attach
     shedding-weighted ``source_weights`` (combining pool/near and confined
     cabinmate addback doses when ``addback_dose > 0``).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.sim_clock import SimClock
from engines.transmission_core import (
    AIRBORNE_RESERVOIR,
    ContactTracingMatrix,
    TransmissionCore,
    _DropletUnitState,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PID = "sars_cov2_resp"


def _load_sars_cov2_profile() -> dict[str, Any]:
    payload = json.loads(
        (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"),
    )
    return next(p for p in payload["pathogens"] if p["pathogen_id"] == PID)


def _make_agent(
    agent_id: int,
    *,
    zone: str = "MainDining",
    cabin_mates: set[int] | frozenset[int] = frozenset(),
) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role="passenger",
        immune=False,
        home_zone=zone,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["home"] * 24,
    )
    agent.current_location = zone
    agent.cabin_mate_ids = frozenset(cabin_mates)
    return agent


def _seed_covid_infection(
    agent: KorkinAgent,
    profile: dict[str, Any],
    *,
    infection_age_days: float,
    incubation_days: float = 6.0,
    illness_status: IllnessStatus = IllnessStatus.NOT_ILL,
    force_occur: bool = True,
) -> None:
    """Attach a deterministic SARS-CoV-2 infection at a specific infection age."""
    clock = SimClock()
    epochs_inf = int(round(clock.epochs_for_days(infection_age_days)))
    agent.infection_status = InfectionStatus.INFECTED
    agent.illness_status = illness_status
    agent.time_infected = epochs_inf
    n_days = len(profile["emission_shape"]["daily"])
    # Uniform draws: 0.0 guarantees positive detection when detection_probability > 0;
    # burst draw 0.99 guarantees baseline (non-burst) multiplier for determinism.
    occ_draws = [0.0 if force_occur else 1.0] * n_days
    burst_draws = [0.99] * n_days
    inf_record: dict[str, Any] = {
        "status": InfectionStatus.INFECTED,
        "illness": illness_status,
        "time_infected": epochs_inf,
        "epochs_infected": epochs_inf,
        "incubation_days": float(incubation_days),
        "onset_epoch": int(round(clock.epochs_for_days(incubation_days))),
        "presented": illness_status == IllnessStatus.SYMPTOMATIC,
        "emission_shape_occurrence": occ_draws,
        "emission_shape_burst": burst_draws,
    }
    if illness_status == IllnessStatus.SYMPTOMATIC:
        inf_record["symptom_onset_epochs_infected"] = int(
            round(clock.epochs_for_days(incubation_days)),
        )
    agent.infections[PID] = inf_record


def _make_core(
    *,
    profile: dict[str, Any] | None = None,
    zone_volumes: dict[str, float] | None = None,
    zone_types: dict[str, str] | None = None,
    cfg: dict[str, Any] | None = None,
) -> TransmissionCore:
    prof = profile or _load_sars_cov2_profile()
    zvols = zone_volumes or {"MainDining": 500.0, "Atrium": 500.0}
    ztypes = zone_types or {z: "Public_Venue" for z in zvols}
    return TransmissionCore(
        rng=np.random.default_rng(12345),
        zone_volumes=zvols,
        zone_types=ztypes,
        pathogen_profiles={PID: prof},
        cfg=cfg or {},
    )


def _unit_route_profile() -> dict[str, Any]:
    prof = dict(_load_sars_cov2_profile())
    prof["route_efficiencies"] = {
        "direct_contact": 1.0,
        "droplet": 1.0,
        "hvac_airborne": 1.0,
        "fomite": 1.0,
        "emesis_aerosol": 1.0,
        "flush_aerosol": 1.0,
    }
    return prof


def test_passive_direct_routes_ignore_stale_hand_provenance() -> None:
    """Fix #1: direct airborne/droplet routes resolve to the shedding host, not hand_source."""
    profile = _unit_route_profile()
    core = _make_core(profile=profile)

    stale_ancestor = _make_agent(10)
    _seed_covid_infection(
        stale_ancestor, profile, infection_age_days=12.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )
    shedder = _make_agent(20)
    _seed_covid_infection(
        shedder, profile, infection_age_days=5.0,
        illness_status=IllnessStatus.NOT_ILL,
    )
    # Stale carried-hand contamination pointing back to an old ancestor.
    shedder.hand_source_agent_by_pathogen[PID] = stale_ancestor.agent_id
    target = _make_agent(30)
    core._agents_by_id = {
        a.agent_id: a for a in (stale_ancestor, shedder, target)
    }

    for route_name, attr_name, source_key in (
        ("droplet", "droplet_exposures", "source_ids"),
        ("hvac_airborne", "hvac_downstream_exposures", "source_agent_ids"),
        ("emesis_aerosol", "emesis_aerosol_exposures", "source_agent_ids"),
        ("flush_aerosol", "flush_aerosol_exposures", "source_agent_ids"),
    ):
        matrix = ContactTracingMatrix(epoch=120)
        entry: dict[str, Any] = {
            "target_id": target.agent_id,
            "pathogen_id": PID,
            "dose": 10.0,
            source_key: [shedder.agent_id],
        }
        getattr(matrix, attr_name).append(entry)
        weights = core._passive_source_weights(PID, target.agent_id, matrix)
        assert set(weights) == {shedder.agent_id}, (
            f"{route_name} hijacked by stale hand provenance: {weights}"
        )

    # Contrast: uninfected hand-carrier on direct_contact still traces hand provenance.
    carrier = _make_agent(25)
    carrier.hand_source_agent_by_pathogen[PID] = stale_ancestor.agent_id
    core._agents_by_id[carrier.agent_id] = carrier
    dc_matrix = ContactTracingMatrix(epoch=120)
    dc_matrix.shared_room_exposures.append({
        "target_id": target.agent_id,
        "source_ids": [carrier.agent_id],
        "pathogen_id": PID,
        "dose": 10.0,
    })
    dc_weights = core._passive_source_weights(PID, target.agent_id, dc_matrix)
    assert set(dc_weights) == {stale_ancestor.agent_id}


def test_passive_source_weights_do_not_rechase_hand_provenance() -> None:
    """Fix #1: already-resolved source_weights must never re-follow hand_source_agent_by_pathogen."""
    profile = _unit_route_profile()
    core = _make_core(profile=profile)

    stale_ancestor = _make_agent(10)
    _seed_covid_infection(stale_ancestor, profile, infection_age_days=14.0)
    depositor = _make_agent(20)
    _seed_covid_infection(depositor, profile, infection_age_days=5.0)
    depositor.hand_source_agent_by_pathogen[PID] = stale_ancestor.agent_id
    target = _make_agent(30)
    core._agents_by_id = {
        a.agent_id: a for a in (stale_ancestor, depositor, target)
    }

    matrix = ContactTracingMatrix(epoch=120)
    matrix.fomite_trailing_exposures.append({
        "target_id": target.agent_id,
        "pathogen_id": PID,
        "dose": 5.0,
        "prev_shedder_ids": [depositor.agent_id],
        "source_weights": {depositor.agent_id: 5.0},
    })
    weights = core._passive_source_weights(PID, target.agent_id, matrix)
    assert set(weights) == {depositor.agent_id}
    assert weights[depositor.agent_id] == pytest.approx(5.0)


def test_hvac_zone_shedders_enforces_profile_viable_envelope() -> None:
    """Fix #2: _hvac_zone_shedders passes pathogen profile to _get_shedders.

    With ONSET_PEAKED_VIABLE_DAILY (min_latent_days=1.7, presymp=5.0, max_viable_day=3):
      - Pre-eclipse host (age 1.0 d, dso -5.0 d) must be excluded.
      - Presymptomatic peak host (age 5.0 d, dso -1.0 d) must be included.
      - Post-viable symptomatic host (age 12.0 d, dso +6.0 d) must be excluded.
    """
    profile = _load_sars_cov2_profile()
    core = _make_core(profile=profile)

    pre_eclipse = _make_agent(1, zone="MainDining")
    _seed_covid_infection(
        pre_eclipse, profile, infection_age_days=1.0, incubation_days=6.0,
        illness_status=IllnessStatus.NOT_ILL,
    )
    presymp_peak = _make_agent(2, zone="MainDining")
    _seed_covid_infection(
        presymp_peak, profile, infection_age_days=5.0, incubation_days=6.0,
        illness_status=IllnessStatus.NOT_ILL,
    )
    post_viable = _make_agent(3, zone="MainDining")
    _seed_covid_infection(
        post_viable, profile, infection_age_days=15.0, incubation_days=6.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )

    zone_shedders = core._hvac_zone_shedders(
        {"MainDining": [pre_eclipse, presymp_peak, post_viable]},
        PID,
    )
    assert "MainDining" in zone_shedders
    returned_ids = [agent.agent_id for agent, rate in zone_shedders["MainDining"] if rate > 0.0]
    assert returned_ids == [presymp_peak.agent_id]


def test_legacy_fomite_deposits_enforces_profile_viable_envelope() -> None:
    """Fix #2: _legacy_fomite_deposits passes pathogen profile to _get_shedders."""
    profile = _load_sars_cov2_profile()
    core = _make_core(profile=profile)

    pre_eclipse = _make_agent(1, zone="MainDining")
    _seed_covid_infection(pre_eclipse, profile, infection_age_days=1.0, incubation_days=6.0)
    post_viable = _make_agent(2, zone="MainDining")
    _seed_covid_infection(
        post_viable, profile, infection_age_days=15.0, incubation_days=6.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )
    core._legacy_fomite_deposits(120, {"MainDining": [pre_eclipse, post_viable]}, PID)
    assert core.surface_pools_by_pathogen.get(PID, {}).get("MainDining", 0.0) == pytest.approx(0.0)

    presymp_peak = _make_agent(3, zone="MainDining")
    _seed_covid_infection(presymp_peak, profile, infection_age_days=5.0, incubation_days=6.0)
    core._legacy_fomite_deposits(120, {"MainDining": [presymp_peak]}, PID)
    assert core.surface_pools_by_pathogen.get(PID, {}).get("MainDining", 0.0) > 0.0


def test_droplet_exposure_attaches_shedding_weighted_source_weights() -> None:
    """Fix #3: droplet_exposures carries shedding-weighted source_weights proportional to emission."""
    profile = _load_sars_cov2_profile()
    core = _make_core(profile=profile)

    # Peak day -1 (rel=1.0) vs tail day +6 (rel=0.03) -> > 30x emission ratio.
    peak_shedder = _make_agent(1, zone="MainDining")
    _seed_covid_infection(peak_shedder, profile, infection_age_days=5.0, incubation_days=6.0)
    tail_shedder = _make_agent(2, zone="MainDining")
    _seed_covid_infection(
        tail_shedder, profile, infection_age_days=12.0, incubation_days=6.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )
    target = _make_agent(3, zone="MainDining")

    rate_peak = peak_shedder.get_pathogen_shedding(PID, profile)
    rate_tail = tail_shedder.get_pathogen_shedding(PID, profile)
    assert rate_peak > 10.0 * rate_tail > 0.0

    matrix = ContactTracingMatrix(epoch=120)
    core._droplet_unit_doses(
        120,
        "MainDining",
        [(peak_shedder, rate_peak), (tail_shedder, rate_tail)],
        [target],
        {},
        matrix,
        {},
        PID,
        None,
        near_field_on=False,
        emission_fraction=0.85,
        occupants=[peak_shedder, tail_shedder, target],
    )
    assert len(matrix.droplet_exposures) == 1
    sw = matrix.droplet_exposures[0].get("source_weights")
    assert isinstance(sw, dict)
    assert set(sw) == {peak_shedder.agent_id, tail_shedder.agent_id}
    assert sw[peak_shedder.agent_id] / sw[tail_shedder.agent_id] == pytest.approx(
        rate_peak / rate_tail, rel=1e-6,
    )


def test_droplet_source_weights_preserves_confined_cabinmate_addback() -> None:
    """Fix #3 edge case: per-source pool, addback, and near-field doses combine cleanly."""
    confined_mate = _make_agent(1, zone="PC_D6", cabin_mates={3})
    unconfined_stranger = _make_agent(2, zone="PC_D6")
    target = _make_agent(3, zone="PC_D6", cabin_mates={1})

    st = _DropletUnitState(
        epoch=400,
        unit_name="PC_D6",
        zone_name="PC_D6",
        shedders=[(confined_mate, 100.0), (unconfined_stranger, 50.0)],
        emitted_shedders=[(confined_mate, 0.0), (unconfined_stranger, 50.0)],
        shedder_ids=[1, 2],
        pathogen_id=PID,
        n_occupants=3,
        volume=1200.0,
        concentration=0.1,
        total_aerosol=120.0,
        vent_factor=1.0,
        residence=1.0,
        mix=None,
        emission_fraction=0.85,
        pool_share=1.0,
        near_field_on=False,
        in_compartment=False,
        pool_recipients=None,
        pool_aerosol_by_target=None,
        shedder_weights={2: 50.0},
    )
    weights = TransmissionCore._droplet_source_weights(
        st, target, pool_dose=1.0, addback_sources={1: 9.0}, near_sources={},
    )
    assert weights[1] == pytest.approx(9.0)
    assert weights[2] == pytest.approx(1.0)
    # Zero total dose yields empty weights so non-contributing hosts are never credited.
    zero_weights = TransmissionCore._droplet_source_weights(
        st, target, pool_dose=0.0, addback_sources={}, near_sources={},
    )
    assert zero_weights == {}


def test_hvac_downstream_exposure_attaches_shedding_weighted_source_weights() -> None:
    """Fix #3: hvac_downstream_exposures carries shedding-weighted source_weights."""
    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"Upstream": 400.0, "Downstream": 400.0},
        zone_types={"Upstream": "Public_Venue", "Downstream": "Public_Venue"},
    )

    peak_shedder = _make_agent(1, zone="Upstream")
    _seed_covid_infection(peak_shedder, profile, infection_age_days=5.0, incubation_days=6.0)
    tail_shedder = _make_agent(2, zone="Upstream")
    _seed_covid_infection(
        tail_shedder, profile, infection_age_days=12.0, incubation_days=6.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )
    target = _make_agent(3, zone="Downstream")

    rate_peak = peak_shedder.get_pathogen_shedding(PID, profile)
    rate_tail = tail_shedder.get_pathogen_shedding(PID, profile)
    assert rate_peak > 10.0 * rate_tail > 0.0

    matrix = ContactTracingMatrix(epoch=120)
    core._pathway_hvac_airborne(
        120,
        {"Upstream": [peak_shedder, tail_shedder], "Downstream": [target]},
        {"Downstream": 5000.0},
        {"Upstream": ["Downstream"]},
        {},
        matrix,
        [],
        agent_pathway_doses={},
        pathogen_id=PID,
    )
    assert len(matrix.hvac_downstream_exposures) == 1
    sw = matrix.hvac_downstream_exposures[0].get("source_weights")
    assert isinstance(sw, dict)
    assert set(sw) == {peak_shedder.agent_id, tail_shedder.agent_id}
    assert sw[peak_shedder.agent_id] / sw[tail_shedder.agent_id] == pytest.approx(
        rate_peak / rate_tail, rel=1e-6,
    )


def test_airborne_composition_uses_direct_shedding_attribution() -> None:
    """Fix #3: _airborne_composition credits shedder directly, ignoring stale hand provenance."""
    profile = _load_sars_cov2_profile()
    core = _make_core(profile=profile)

    recorded_calls: list[tuple[str, str, str, list[tuple[KorkinAgent, float]], bool]] = []

    def _capture_deposit(
        reservoir_type: str,
        pathogen_id: str,
        zone_name: str,
        shedders: list[tuple[KorkinAgent, float]],
        *,
        direct_shedding: bool = False,
    ) -> None:
        recorded_calls.append(
            (reservoir_type, pathogen_id, zone_name, shedders, direct_shedding),
        )

    core.strain_registry = object()  # Non-None activates airborne composition tracking.
    core._deposit_reservoir_strains = _capture_deposit  # type: ignore[method-assign]

    shedder = _make_agent(20, zone="MainDining")
    _seed_covid_infection(shedder, profile, infection_age_days=5.0, incubation_days=6.0)
    shedder.hand_source_agent_by_pathogen[PID] = 10

    core._airborne_composition(PID, {"MainDining": [(shedder, 100.0)]})
    assert len(recorded_calls) == 1
    res_type, pid, zone, shedders, direct_flag = recorded_calls[0]
    assert res_type == AIRBORNE_RESERVOIR
    assert pid == PID
    assert zone == "MainDining"
    assert [a.agent_id for a, _ in shedders] == [shedder.agent_id]
    assert direct_flag is True


def test_hvac_standing_pool_persists_after_last_upstream_shedder_stops() -> None:
    """Standing downstream HVAC pool stays inhalable after upstream profile shedding hits zero."""
    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"Upstream": 400.0, "Downstream": 400.0},
        zone_types={"Upstream": "Public_Venue", "Downstream": "Public_Venue"},
    )

    shedder = _make_agent(1, zone="Upstream")
    _seed_covid_infection(
        shedder, profile, infection_age_days=9.0, incubation_days=6.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )
    target = _make_agent(2, zone="Downstream")
    assert shedder.get_pathogen_shedding(PID, profile) > 0.0

    # Epoch 1: active shedding populates decaying airborne provenance for Upstream.
    matrix1 = ContactTracingMatrix(epoch=216)
    core._pathway_hvac_airborne(
        216,
        {"Upstream": [shedder], "Downstream": [target]},
        {"Downstream": 4000.0},
        {"Upstream": ["Downstream"]},
        {},
        matrix1,
        [],
        agent_pathway_doses={},
        pathogen_id=PID,
    )
    assert len(matrix1.hvac_downstream_exposures) == 1
    assert matrix1.hvac_downstream_exposures[0]["dose"] > 0.0

    # Epoch 2: upstream host crosses day +9 (profile shedding == 0 past max_viable_day=8),
    # while previously transported aerosol remains standing in Downstream.
    _seed_covid_infection(
        shedder, profile, infection_age_days=15.0, incubation_days=6.0,
        illness_status=IllnessStatus.SYMPTOMATIC,
    )
    assert shedder.get_pathogen_shedding(PID, profile) == pytest.approx(0.0)
    assert core._hvac_zone_shedders({"Upstream": [shedder]}, PID) == {}

    matrix2 = ContactTracingMatrix(epoch=217)
    doses2: dict[int, float] = {}
    core._pathway_hvac_airborne(
        217,
        {"Upstream": [shedder], "Downstream": [target]},
        {"Downstream": 2500.0},
        {"Upstream": ["Downstream"]},
        doses2,
        matrix2,
        [],
        agent_pathway_doses={},
        pathogen_id=PID,
    )
    assert len(matrix2.hvac_downstream_exposures) == 1
    exp2 = matrix2.hvac_downstream_exposures[0]
    assert exp2["dose"] > 0.0
    assert doses2[target.agent_id] == pytest.approx(exp2["dose"])
    assert exp2["source_agent_ids"] == [shedder.agent_id]
    assert set(exp2["source_weights"]) == {shedder.agent_id}

    # Epoch 3: once standing downstream mass clears to zero, no exposure is emitted.
    matrix3 = ContactTracingMatrix(epoch=218)
    core._pathway_hvac_airborne(
        218,
        {"Upstream": [shedder], "Downstream": [target]},
        {"Downstream": 0.0},
        {"Upstream": ["Downstream"]},
        {},
        matrix3,
        [],
        agent_pathway_doses={},
        pathogen_id=PID,
    )
    assert matrix3.hvac_downstream_exposures == []


def test_droplet_exposure_cap_credits_only_selecting_shedder() -> None:
    """Exposure-capped far-field droplet source_weights exclude non-selecting hosts."""
    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"MainDining": 600.0},
        zone_types={"MainDining": "Dining"},
        cfg={
            "ship": {"platform_id": "diamond_princess"},
            "transmission": {
                "droplet_field_split": {"far_field_share": 1.0},
                "exposure_cap": {"enabled": True, "default_rate_per_hour": 1.0},
            },
        },
    )
    core._exposure_cap_active = True
    core._exposure_cap_rng = np.random.default_rng(7)
    shedder_a = _make_agent(1, zone="MainDining")
    shedder_b = _make_agent(2, zone="MainDining")
    for s in (shedder_a, shedder_b):
        _seed_covid_infection(s, profile, infection_age_days=5.0, incubation_days=6.0)
    target = _make_agent(3, zone="MainDining")

    # Exhaust shedder_b's exposure budget before the epoch so only shedder_a selects target.
    core._exposure_budget_epoch = 120
    core._exposure_budgets[(120, PID, shedder_a.agent_id)] = 1
    core._exposure_budgets[(120, PID, shedder_b.agent_id)] = 0

    matrix = ContactTracingMatrix(epoch=120)
    core._droplet_unit_doses(
        120,
        "MainDining",
        [
            (shedder_a, shedder_a.get_pathogen_shedding(PID, profile)),
            (shedder_b, shedder_b.get_pathogen_shedding(PID, profile)),
        ],
        [target],
        {},
        matrix,
        {},
        PID,
        None,
        near_field_on=False,
        emission_fraction=0.85,
        occupants=[shedder_a, shedder_b, target],
    )
    assert len(matrix.droplet_exposures) == 1
    exp = matrix.droplet_exposures[0]
    assert exp["dose"] > 0.0
    assert set(exp["source_weights"]) == {shedder_a.agent_id}
    assert shedder_b.agent_id not in exp["source_weights"]


def test_droplet_near_field_credits_only_proximate_shedder() -> None:
    """Near-field droplet attribution excludes hosts outside target proximity."""
    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"MainDining": 600.0},
        zone_types={"MainDining": "Dining"},
        cfg={
            "transmission": {
                "droplet_field_split": {"far_field_share": 0.0},
                "near_field_air": {"enabled": True},
            },
        },
    )
    near_shedder = _make_agent(1, zone="MainDining")
    distant_shedder = _make_agent(2, zone="MainDining")
    for s in (near_shedder, distant_shedder):
        _seed_covid_infection(s, profile, infection_age_days=5.0, incubation_days=6.0)
    target = _make_agent(3, zone="MainDining")

    near_sources: dict[int, float] = {}
    emitted = [
        (near_shedder, near_shedder.get_pathogen_shedding(PID, profile)),
        (distant_shedder, distant_shedder.get_pathogen_shedding(PID, profile)),
    ]
    dose = core._near_field_droplet_dose(
        "MainDining",
        target,
        emitted,
        600.0,
        1.0,
        0.85,
        120,
        proximity_ids=frozenset({near_shedder.agent_id}),
        near_share=1.0,
        source_doses=near_sources,
    )
    assert dose > 0.0
    assert set(near_sources) == {near_shedder.agent_id}
    assert near_sources[near_shedder.agent_id] == pytest.approx(dose)


def test_cabinmate_addback_credits_only_confined_cabinmate() -> None:
    """Multi-berth cabin addback credits only confined cabinmates who supply restored dose."""
    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"PC_D6": 120.0},
        zone_types={"PC_D6": "Cabin_Corridor"},
        cfg={
            "transmission": {
                "droplet_field_split": {"far_field_share": 1.0},
            },
        },
    )
    core.confinement_isolation_factor = 0.1
    confined_mate = _make_agent(1, zone="PC_D6", cabin_mates={2, 3})
    unconfined_mate = _make_agent(2, zone="PC_D6", cabin_mates={1, 3})
    target = _make_agent(3, zone="PC_D6", cabin_mates={1, 2})
    for s in (confined_mate, unconfined_mate):
        _seed_covid_infection(s, profile, infection_age_days=5.0, incubation_days=6.0)
    core._quarantined_ids = {confined_mate.agent_id}

    shedders = [
        (confined_mate, confined_mate.get_pathogen_shedding(PID, profile)),
        (unconfined_mate, unconfined_mate.get_pathogen_shedding(PID, profile)),
    ]
    addback_sources: dict[int, float] = {}
    vent_factor = core._aerosol_ventilation_factor("PC_D6")
    residence = core._room_air_residence_factor("PC_D6")
    addback = core._cabin_mate_droplet_addback(
        target, shedders, 120.0, vent_factor, 1.0, 0.85, 120, residence,
        source_doses=addback_sources,
    )
    assert addback > 0.0
    assert set(addback_sources) == {confined_mate.agent_id}
    assert unconfined_mate.agent_id not in addback_sources

    # End-to-end droplet unit dose: unconfined_mate gets only its pool share (zero addback),
    # while confined_mate gets its attenuated pool share plus the exact addback term.
    matrix = ContactTracingMatrix(epoch=120)
    core._droplet_unit_doses(
        120,
        "PC_D6",
        shedders,
        [target],
        {},
        matrix,
        {},
        PID,
        None,
        near_field_on=False,
        emission_fraction=0.85,
        occupants=[confined_mate, unconfined_mate, target],
    )
    assert len(matrix.droplet_exposures) == 1
    exp = matrix.droplet_exposures[0]
    sw = exp["source_weights"]
    assert set(sw) == {confined_mate.agent_id, unconfined_mate.agent_id}
    pool_dose = exp["dose"] - addback
    assert sw[confined_mate.agent_id] == pytest.approx(
        pool_dose * (0.1 / 1.1) + addback, rel=1e-6,
    )
    assert sw[unconfined_mate.agent_id] == pytest.approx(
        pool_dose * (1.0 / 1.1), rel=1e-6,
    )
    assert sw[confined_mate.agent_id] + sw[unconfined_mate.agent_id] == pytest.approx(
        exp["dose"], rel=1e-6,
    )


def test_hvac_source_weights_attenuate_confined_upstream_hosts() -> None:
    """Confined upstream hosts receive confinement-attenuated HVAC credit in both branches."""
    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"PC_D6_A": 400.0, "PC_D6_B": 400.0},
        zone_types={"PC_D6_A": "Cabin_Corridor", "PC_D6_B": "Cabin_Corridor"},
    )
    core.confinement_isolation_factor = 0.1
    confined = _make_agent(1, zone="PC_D6_A")
    unconfined = _make_agent(2, zone="PC_D6_A")
    for s in (confined, unconfined):
        _seed_covid_infection(s, profile, infection_age_days=5.0, incubation_days=6.0)
    target = _make_agent(3, zone="PC_D6_B")
    core._quarantined_ids = {confined.agent_id}

    matrix = ContactTracingMatrix(epoch=120)
    core._pathway_hvac_airborne(
        120,
        {"PC_D6_A": [confined, unconfined], "PC_D6_B": [target]},
        {"PC_D6_B": 5000.0},
        {"PC_D6_A": ["PC_D6_B"]},
        {},
        matrix,
        [],
        agent_pathway_doses={},
        pathogen_id=PID,
    )
    assert len(matrix.hvac_downstream_exposures) == 1
    sw = matrix.hvac_downstream_exposures[0]["source_weights"]
    assert set(sw) == {confined.agent_id, unconfined.agent_id}
    assert sw[unconfined.agent_id] / sw[confined.agent_id] == pytest.approx(
        10.0, rel=1e-6,
    )

    # Corridor egress branch applies the same confinement attenuation via _hvac_source_weights.
    corridor_sw = core._hvac_source_weights(
        PID,
        "PC_D6_B",
        ["PC_D6_A"],
        [
            (confined, confined.get_pathogen_shedding(PID, profile)),
            (unconfined, unconfined.get_pathogen_shedding(PID, profile)),
        ],
    )
    assert corridor_sw[unconfined.agent_id] / corridor_sw[confined.agent_id] == pytest.approx(
        10.0, rel=1e-6,
    )


def test_airborne_upstream_mix_with_strain_registry() -> None:
    """_airborne_upstream_mix builds an EmissionMix from decayed upstream provenance."""
    from engines.strain_state import StrainRegistry

    profile = _load_sars_cov2_profile()
    core = _make_core(
        profile=profile,
        zone_volumes={"Upstream": 400.0},
        zone_types={"Upstream": "Public_Venue"},
    )
    registry = StrainRegistry()
    strain = registry.mint(PID)
    core.strain_registry = registry

    host = _make_agent(41, zone="Upstream")
    host.infect_with_pathogen(PID, 1e4, 0, time_infected=120)
    host.assign_strain(PID, strain.strain_id)

    core._airborne_composition(PID, {"Upstream": [(host, 5.0)]})
    # Next epoch: host stopped shedding, but decayed mass remains in Upstream.
    core._airborne_composition(PID, {})

    mix = core._airborne_upstream_mix(PID, ["Upstream"])
    assert mix is not None
    assert mix.shares == {(strain.strain_id, 41): pytest.approx(1.0)}
