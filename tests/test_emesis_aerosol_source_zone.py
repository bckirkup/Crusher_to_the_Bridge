"""The emesis bolus doses the room it was expelled in.

Behaviour and invariant tests for the emesis-aerosol source-zone pathway:
an emesis event emits an aerosol fraction that used to reach only
HVAC-downstream zones (``_pathway_hvac_airborne`` skips
``target_zone == source_zone``) and only after the one-epoch drain lag.
The source-zone pathway doses the emitting zone's susceptible occupants in
the emission epoch, under its own ``emesis_aerosol`` route key, with no new
constant and no duct-attenuation scalar. No golden numbers: expectations
are positivity, ordering, bounds, and single-epoch persistence.
"""

from __future__ import annotations

import numpy as np
import pytest

from engines.infection_dynamics_bridge import IllnessStatus, KorkinAgent
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import TransmissionCore, TransmissionRuntime

PATHOGEN = "norwalk_gi"
ZONE = "Cabin_A"
DOWNSTREAM = "Cabin_B"

AEROSOL_RANGE = (7.2e-7, 2.67e-4)


def _profile(**overrides: object) -> dict:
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
                {
                    "name": "resolving",
                    "dpi_min": 3,
                    "dpi_max": None,
                    "features": ["watery_diarrhea"],
                },
            ],
        },
        "shedding_curve_log10": [11.0] * 12,
        "asymptomatic_shedding_log10": [11.0] * 12,
        "dose_response": {"model": "exponential", "k": 0.01},
        "airborne_emission_mode": "emesis_conditioned",
        "emesis_aerosol_fraction_range": list(AEROSOL_RANGE),
        "emesis_episodes_range": [1, 1],
    }
    profile.update(overrides)
    return profile


def _agent(aid: int, *, zone: str = ZONE, infected: bool = False) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=aid,
        role="passenger",
        immune=False,
        home_zone=zone,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["Free"] * 24,
    )
    agent.current_location = zone
    if infected:
        agent.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=0)
        agent.infections[PATHOGEN]["onset_time_infected"] = 0
        agent.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    return agent


def _core(
    profile: dict,
    *,
    seed: int = 11,
    volume: float = 50.0,
    tx_overrides: dict | None = None,
    rhythm_layer: object | None = None,
) -> TransmissionCore:
    tx: dict = {}
    tx.update(tx_overrides or {})
    core = TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={ZONE: volume, DOWNSTREAM: volume},
        pathogen_profiles={PATHOGEN: profile},
        zone_types={ZONE: "Room", DOWNSTREAM: "Room"},
        # Hold droplet on the pre-change uniform arm so the emesis switch
        # (presence of airborne_emission_mode) no longer also moves the
        # droplet share — the invariants below isolate the emesis route.
        # AERO-SPLIT-01: an emesis_conditioned arm has no near field and so
        # keeps the whole pool under the partition while a respiratory arm
        # carries only far_field_share — the route-separation invariant is
        # asserted on the labelled pre-change pool.
        cfg={"transmission": tx},
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
            rhythm_layer=rhythm_layer,
        ),
    )
    core.initialize_zones([ZONE, DOWNSTREAM])
    return core


def _emetic_shedder(core: TransmissionCore, *, event_age: float = 0.0) -> KorkinAgent:
    shedder = _agent(1, infected=True)
    shedder.clock = core.clock
    # Advance one epoch so event_age=0.0 sits at epoch start (event_fraction=0.0,
    # t_rem=60 min) rather than the exact closing boundary (t_rem=0.0 min).
    shedder.infections[PATHOGEN]["time_infected"] = 1
    shedder.emesis_episode_schedule_by_pathogen[PATHOGEN] = [event_age]
    return shedder


def _emesis_dose_rows(matrix: object) -> list[dict]:
    return list(matrix.emesis_aerosol_exposures)


def _run_epoch(
    core: TransmissionCore,
    agents: list[KorkinAgent],
    epoch: int,
    **kwargs: object,
):
    return core.execute_transmission(
        epoch=epoch,
        agents=agents,
        zone_pathogen_mass={ZONE: 0.0, DOWNSTREAM: 0.0},
        **kwargs,
    )


class TestSensitivity:
    def test_emitting_zone_occupant_is_dosed_in_the_event_epoch(self) -> None:
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        rows = _emesis_dose_rows(matrix)
        assert len(rows) == 1
        assert rows[0]["target_id"] == 2
        assert rows[0]["source_agent_ids"] == [1]
        assert rows[0]["dose"] > 0.0
        route = core._last_pathogen_route_doses[PATHOGEN][2]
        assert route["emesis_aerosol"] > 0.0

    def test_dose_grows_with_the_aerosol_fraction(self) -> None:
        """Same seed, same emitted episode: a higher aerosol fraction moves
        more of the bolus to air, and the source-zone dose follows."""
        doses = []
        for fraction_range in (
            [7.2e-9, 2.67e-6],
            [7.2e-7, 2.67e-4],
            [7.2e-5, 2.67e-2],
        ):
            core = _core(
                _profile(emesis_aerosol_fraction_range=fraction_range),
            )
            shedder = _emetic_shedder(core)
            target = _agent(2)
            matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
            doses.append(_emesis_dose_rows(matrix)[0]["dose"])
        assert all(d > 0.0 for d in doses)
        assert doses[0] < doses[1] < doses[2]

    def test_dose_dilutes_with_zone_volume(self) -> None:
        doses = []
        for volume in (25.0, 50.0, 200.0):
            core = _core(_profile(), volume=volume)
            shedder = _emetic_shedder(core)
            target = _agent(2)
            matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
            doses.append(_emesis_dose_rows(matrix)[0]["dose"])
        assert doses[0] > doses[1] > doses[2]

    def test_cabin_compartment_doses_through_the_parent_zones_ventilation(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """An emesis event under a ``deck::cabinN`` compartment key doses the
        compartment's occupants, and the ventilation lookup resolves the
        compartment's parent zone — a cabin sits on its corridor's HVAC
        branch. Patching the balcony reduction gives a monotone-down sweep;
        a ventilation entry on the compartment key itself must do nothing."""
        import engines.transmission_core as tc

        deck = "Cabin_Deck"

        def compartment_dose(extra_ach: float) -> float:
            monkeypatch.setattr(tc, "BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR", extra_ach)
            core = TransmissionCore(
                rng=np.random.default_rng(11),
                zone_volumes={deck: 500.0},
                pathogen_profiles={PATHOGEN: _profile()},
                zone_types={deck: "Cabin_Corridor"},
                zone_ventilation={deck: "balcony_partial"},
                runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
            )
            core.initialize_zones([deck])
            shedder = _emetic_shedder(core)
            shedder.current_location = deck
            shedder.cabin_mate_ids = frozenset({2})
            target = _agent(2, zone=deck)
            target.cabin_mate_ids = frozenset({1})
            matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
            rows = _emesis_dose_rows(matrix)
            assert len(rows) == 1
            assert rows[0]["target_zone"] == f"{deck}::cabin1"
            return rows[0]["dose"]

        doses = [compartment_dose(ach) for ach in (0.0, 4.0, 20.0)]
        assert all(d > 0.0 for d in doses)
        assert doses[0] > doses[1] > doses[2]

    def test_no_emesis_no_source_zone_dose(self) -> None:
        core = _core(_profile())
        shedder = _agent(1, infected=True)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        assert _emesis_dose_rows(matrix) == []
        assert "emesis_aerosol" not in core._last_pathogen_route_doses.get(
            PATHOGEN, {},
        ).get(2, {})

    def test_non_emetic_profile_yields_no_source_zone_dose(self) -> None:
        profile = _profile()
        del profile["airborne_emission_mode"]
        del profile["emesis_aerosol_fraction_range"]
        core = _core(profile)
        shedder = _emetic_shedder(core)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        assert _emesis_dose_rows(matrix) == []

    def test_the_accumulator_does_not_persist(self) -> None:
        """An epoch with no new emesis event delivers no source-zone dose."""
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        assert _emesis_dose_rows(matrix)
        shedder.infections[PATHOGEN]["time_infected"] += 24
        matrix2, _ = _run_epoch(core, [shedder, target], epoch=2)
        assert _emesis_dose_rows(matrix2) == []


class TestInvariants:
    def test_the_pending_dict_still_drains_once(self) -> None:
        """The same emitted mass is transport, not a second emission: the
        production drain still returns it once and empties."""
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        target = _agent(2)
        _run_epoch(core, [shedder, target], epoch=1)
        drained = core.drain_emesis_aerosol(PATHOGEN)
        assert drained.get(ZONE, 0.0) > 0.0
        assert core.drain_emesis_aerosol(PATHOGEN) == {}

    def test_dose_is_bounded_by_the_emitted_mass(self) -> None:
        """dose <= episode_load x aerosol_high / volume x inhaled volume."""
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        row = _emesis_dose_rows(matrix)[0]
        record = shedder.emesis_deposition_records_by_pathogen[PATHOGEN][0]
        upper = (
            record["episode_load"] * AEROSOL_RANGE[1]
            / 50.0 * core.inhaled_air_volume_m3_per_epoch
        )
        assert np.isfinite(row["dose"])
        assert 0.0 <= row["dose"] <= upper

    def test_route_separation(self) -> None:
        """Emesis-on doses land under emesis_aerosol only; droplet and
        hvac_airborne totals are unchanged at the same seed."""
        core_off = _core(_profile(airborne_emission_mode=None))
        core_off.pathogen_profiles[PATHOGEN].pop("airborne_emission_mode")
        core_on = _core(_profile())
        rows = {}
        for label, core in (("off", core_off), ("on", core_on)):
            shedder = _emetic_shedder(core)
            target = _agent(2)
            matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
            rows[label] = core._last_pathogen_route_doses[PATHOGEN].get(2, {})
        off = rows["off"]
        on = rows["on"]
        assert on.get("emesis_aerosol", 0.0) > 0.0
        assert "emesis_aerosol" not in off
        # Under the sole active emesis_conditioned droplet mode, an emetic
        # pathogen emits no continuous respiratory droplet dose, while the
        # non-emetic profile uses the respiratory droplet channel.
        assert on.get("droplet", 0.0) == pytest.approx(0.0)
        assert off.get("droplet", 0.0) > 0.0
        assert on.get("hvac_airborne", 0.0) == pytest.approx(
            off.get("hvac_airborne", 0.0), rel=1e-12,
        )

    def test_downstream_dose_survives_at_the_next_epoch(self) -> None:
        """The drained mass still reaches an HVAC-downstream zone one epoch
        later — the transport lag this change deliberately keeps."""
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        target = _agent(2)
        _run_epoch(core, [shedder, target], epoch=1)
        drained = core.drain_emesis_aerosol(PATHOGEN)
        # A fresh susceptible arrives in the downstream zone: the epoch-1
        # target is already infected by its own route doses.
        downstream_target = _agent(3, zone=DOWNSTREAM)
        shedder.infections[PATHOGEN]["time_infected"] += 24
        matrix2, _ = core.execute_transmission(
            epoch=2,
            agents=[shedder, downstream_target],
            zone_pathogen_mass={ZONE: 0.0, DOWNSTREAM: drained[ZONE]},
            hvac_downstream_zones={ZONE: [DOWNSTREAM]},
        )
        downstream = [
            r for r in matrix2.hvac_downstream_exposures
            if r["target_zone"] == DOWNSTREAM
        ]
        assert downstream
        assert downstream[0]["dose"] > 0.0


class _WindowSchedule:
    def __init__(self, windows: list | None) -> None:
        self.windows = windows

    def presence_overlap_window(self, *_args: object) -> list | None:
        return self.windows


class TestEventPulseExposure:
    def _single_dose(
        self,
        *,
        tx_overrides: dict | None = None,
        rhythm_layer: object | None = None,
    ) -> tuple[float, dict]:
        core = _core(
            _profile(),
            tx_overrides=tx_overrides,
            rhythm_layer=rhythm_layer,
        )
        shedder = _emetic_shedder(core)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        rows = _emesis_dose_rows(matrix)
        assert len(rows) == 1
        return rows[0]["dose"], rows[0]

    def test_pulse_duration_scales_event_exposure_time(self) -> None:
        short, _ = self._single_dose(tx_overrides={
            "emesis_event_plume": {"pulse_minutes": 15.0},
        })
        long, row = self._single_dose(tx_overrides={
            "emesis_event_plume": {"pulse_minutes": 30.0},
        })
        # ADV-039: under the two-zone NF-FF ODE with respirable settling,
        # doubling pulse duration increases dose monotonically but sublinearly.
        assert short < long < short * 2.0
        assert row["opportunity_minutes"] == pytest.approx(30.0)

    def test_declared_removal_reduces_time_integrated_exposure(self) -> None:
        def dose_at_ach(ach: float) -> float:
            core = _core(_profile(), tx_overrides={
                "room_air_removal": {"mode": "first_order"},
            })
            core.zone_air_exchange_per_hour[ZONE] = ach
            shedder = _emetic_shedder(core)
            target = _agent(2)
            matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
            rows = _emesis_dose_rows(matrix)
            assert len(rows) == 1
            return rows[0]["dose"]

        assert dose_at_ach(4.0) < dose_at_ach(2.0)

    def test_minute_resolution_recipient_window_is_the_inhaled_time(self) -> None:
        full, _ = self._single_dose()
        sub, row = self._single_dose(
            rhythm_layer=_WindowSchedule([(5.0, 10.0)]),
        )
        # ADV-039: sub-window [5, 10] min receives a strictly smaller NF-FF
        # integral than the full [0, 15] min pulse, with exact 5-min duration.
        assert 0.0 < sub < full
        assert row["opportunity_windows"] == [[5.0, 10.0]]
        assert row["exposure_hours"] == pytest.approx(5.0 / 60.0, rel=1e-4)

    def test_compartment_average_fails_closed(self) -> None:
        with pytest.raises(ValueError, match="pre-legacy-toggle-cleanup"):
            self._single_dose(tx_overrides={
                "emesis_event_plume": {"mode": "compartment_average"},
            })

    def test_coarse_table_distance_classes_order_by_receiving_volume(self) -> None:
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        shedder.dining_party_ids = frozenset({1})
        shedder.dining_table_index = 0
        targets = []
        for aid, table_index in ((2, 0), (3, 1), (4, 3)):
            target = _agent(aid)
            target.dining_party_ids = frozenset({aid})
            target.dining_table_index = table_index
            targets.append(target)
        matrix, _ = _run_epoch(core, [shedder, *targets], epoch=1)
        rows = {
            row["target_id"]: row for row in _emesis_dose_rows(matrix)
        }
        assert rows[2]["distance_class"] == "local"
        assert rows[3]["distance_class"] == "adjacent"
        assert rows[4]["distance_class"] == "room"
        assert rows[2]["dose"] > rows[3]["dose"] > rows[4]["dose"]
        assert rows[2]["receiving_volume_m3"] < rows[3]["receiving_volume_m3"]
        assert rows[3]["receiving_volume_m3"] < rows[4]["receiving_volume_m3"]

    def test_table_numbers_do_not_join_different_sittings(self) -> None:
        core = _core(_profile())
        shedder = _emetic_shedder(core)
        shedder.dining_party_ids = frozenset({1})
        shedder.dining_table_index = 0
        shedder.meal_seating = 0
        target = _agent(2)
        target.dining_party_ids = frozenset({2})
        target.dining_table_index = 0
        target.meal_seating = 1
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        rows = _emesis_dose_rows(matrix)
        assert len(rows) == 1
        assert rows[0]["distance_class"] == "room"


def test_event_fraction_comes_from_infection_age_not_absolute_epoch() -> None:
    core = _core(_profile())
    shedder = _emetic_shedder(core, event_age=1.0 / 48.0)
    shedder.infections[PATHOGEN]["time_infected"] = 1
    target = _agent(2)
    matrix, _ = _run_epoch(core, [shedder, target], epoch=20)
    rows = _emesis_dose_rows(matrix)
    assert len(rows) == 1
    assert rows[0]["event_epoch_fraction"] == pytest.approx(0.5)


def test_rhythm_committed_pre_egress_candidate_is_dosed() -> None:
    core = _core(
        _profile(),
        rhythm_layer=_WindowSchedule([(0.0, 10.0)]),
    )
    shedder = _emetic_shedder(core)
    target = _agent(2)
    target.current_location = "Corridor"
    matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
    rows = _emesis_dose_rows(matrix)
    assert [row["target_id"] for row in rows] == [2]
    assert rows[0]["opportunity_minutes"] == pytest.approx(10.0)


def test_uncommitted_nonoccupant_is_not_a_schedule_candidate() -> None:
    core = _core(
        _profile(),
        rhythm_layer=_WindowSchedule(None),
    )
    shedder = _emetic_shedder(core)
    target = _agent(2)
    target.current_location = "Corridor"
    matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
    assert _emesis_dose_rows(matrix) == []


def test_confinement_override_does_not_use_an_unused_booking() -> None:
    core = _core(
        _profile(),
        rhythm_layer=_WindowSchedule([(0.0, 10.0)]),
    )
    shedder = _emetic_shedder(core)
    target = _agent(2)
    target.current_location = "Corridor"
    target._rhythm_confinement_overrode = True
    matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
    assert _emesis_dose_rows(matrix) == []


def test_per_meal_table_deal_ignores_fixed_sitting_labels() -> None:
    core = _core(_profile())
    shedder = _emetic_shedder(core)
    target = _agent(2)
    shedder.meal_seating = 0
    target.meal_seating = 1
    core._meal_tables[(ZONE, 1)] = {
        1: (0, frozenset({2})),
        2: (0, frozenset({1})),
    }
    matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
    rows = _emesis_dose_rows(matrix)
    assert len(rows) == 1
    assert rows[0]["distance_class"] == "local"


def test_disjoint_repeated_visits_sum_both_exposure_segments() -> None:
    full_core = _core(_profile(), rhythm_layer=_WindowSchedule([(0.0, 15.0)]))
    split_core = _core(
        _profile(),
        rhythm_layer=_WindowSchedule([(0.0, 5.0), (10.0, 15.0)]),
    )
    mid_core = _core(_profile(), rhythm_layer=_WindowSchedule([(5.0, 10.0)]))
    doses = []
    rows = []
    for core in (full_core, split_core, mid_core):
        shedder = _emetic_shedder(core)
        target = _agent(2)
        matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
        found = _emesis_dose_rows(matrix)
        assert len(found) == 1
        doses.append(found[0]["dose"])
        rows.append(found[0])
    # ADV-039: exact additivity of disjoint NF-FF ODE integrals over [0, 15] min.
    assert doses[1] + doses[2] == pytest.approx(doses[0], rel=1e-9)
    assert rows[1]["opportunity_windows"] == [[0.0, 5.0], [10.0, 15.0]]
    assert rows[1]["opportunity_minutes"] == pytest.approx(10.0)


def test_bedside_caregiver_booking_does_not_create_venue_exposure() -> None:
    core = _core(
        _profile(),
        rhythm_layer=_WindowSchedule([(0.0, 10.0)]),
    )
    shedder = _emetic_shedder(core)
    target = _agent(2)
    target.current_location = "Corridor"
    core._cg_absorbed_ids.add(target.agent_id)
    matrix, _ = _run_epoch(core, [shedder, target], epoch=1)
    assert _emesis_dose_rows(matrix) == []
