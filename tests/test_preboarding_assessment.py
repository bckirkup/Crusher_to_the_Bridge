"""The VSP 4.1.1.2 pre-boarding assessment: declaration screen, two arms.

The derivation of record is docs/norovirus/preboarding_assessment.md. These
tests pin the arm's shape — graded sensitivity over the declaration and
denial coordinates, the count invariants, and default-off inertness
parity — not a fitted outcome.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pytest

from engines.infection_dynamics_bridge import KorkinAgent
from engines.initiation import (
    BoardingSpec,
    PreboardingAssessment,
    PreboardingRoleSpec,
    _assess_boarder,
    _PreboardingTallies,
    draw_boarding_cohort,
    preboarding_reportable_ids,
    record_boarding_reports,
    resolve_initiation_plan,
)
from engines.sim_clock import HOURS, SimClock
from orchestrator_epoch import step_mid_cruise_introductions
from orchestrator_init import init_multi_pathogen
from orchestrator_types import SimulationState

PATHOGEN = "norwalk_gi"
ZONE = "Cabin_A"
PASSENGERS = 120
CREW = 60
ONSET_DAYS = 1.0
RECOVERY_DAYS = 3
SHEDDING_DAYS = 15.0
PRESYMPTOMATIC_DAYS = 0.5
CHRONIC_FRACTION = 0.0
CHRONIC_SPEC = {"duration_log10_mean": 0.0, "duration_log10_sd": 0.0}


def _clock() -> SimClock:
    return SimClock(epoch_duration_hours=1.0, mode=HOURS)


def _agent(agent_id: int, role: str = "passenger") -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=ZONE,
        dining_zone=ZONE,
        work_zone=ZONE,
        free_zone=ZONE,
        schedule=["Free"] * 4,
    )
    agent.clock = _clock()
    agent.current_location = ZONE
    return agent


class _FakeEngine:
    """Minimal engine surface used by the initiation entry points."""

    def __init__(
        self, passengers: int = PASSENGERS, crew: int = CREW,
    ) -> None:
        self.agents = [_agent(index, "passenger") for index in range(passengers)]
        self.agents += [
            _agent(passengers + index, "crew") for index in range(crew)
        ]
        self.clock = _clock()
        self.initiation_manifest: dict[str, Any] = {"mode": "legacy"}

    def initialize_pathogen(self, _pid: str) -> None:
        return None


def _profile(**overrides: Any) -> dict[str, Any]:
    """A boarding-eligible profile: no fiat index case, full clocks."""
    profile: dict[str, Any] = {
        "base_susceptibility": 1.0,
        "introduction_epoch": 0,
        "symptom_onset_day": ONSET_DAYS,
        "recovery_day": RECOVERY_DAYS,
        "shedding_duration_days": SHEDDING_DAYS,
        "presymptomatic_shedding_days": PRESYMPTOMATIC_DAYS,
        "severity_model": {
            "states": [
                "asymptomatic", "subclinical", "mild", "moderate",
                "severe_critical",
            ],
            "base_probabilities": [0.25, 0.55, 0.19, 0.009, 0.001],
        },
        "chronic_shedder_fraction": CHRONIC_FRACTION,
        "chronic_shedding_duration_days": dict(CHRONIC_SPEC),
        "clinical_presentation": {
            "symptom_axis_probabilities": {
                "vomiting": 1.0,
                "diarrhoea_given_vomiting": 1.0,
            },
            "phases": [
                {
                    "name": "acute",
                    "features": ["vomiting"],
                    "dpi_min": 0,
                    "dpi_max": 2,
                },
            ],
        },
        "emesis_episodes_range": [2, 4],
        "emesis_titre_gec_per_ml_range": [1e5, 1e5],
        "emesis_censored_titre_gec_per_ml_range": [1e4, 1e4],
    }
    profile.update(overrides)
    return profile


def _role(**overrides: Any) -> dict[str, Any]:
    block = {
        "enabled": True,
        "declaration_compliance": 1.0,
        "recall_halflife_days": None,
        "reportable": False,
        "denial_probability": 0.0,
    }
    block.update(overrides)
    return block


def _cfg(
    preboarding: dict[str, Any] | None,
    passenger: float = 0.5,
    crew: float = 0.5,
    **overrides: Any,
) -> dict[str, Any]:
    block: dict[str, Any] = {
        "state_split": {
            "never_symptomatic_fraction": 0.20,
            "presymptomatic_share_of_presenting": 0.04,
        },
    }
    if overrides.get("rate_mode") != "renewal":
        block["prevalence"] = {"passenger": passenger, "crew": crew}
    elif "symptomatic_stream" not in overrides:
        # ATTRIBUTED MOVE (realism-default flip): an unstated stream under
        # renewal is now ON. These fixtures mean "off", so they state it.
        block["symptomatic_stream"] = {"enabled": False}
    block.update(overrides)
    if preboarding is not None:
        block["preboarding_assessment"] = preboarding
    return {"initiation": {"boarding": {"enabled": True, PATHOGEN: block}}}


def _resolve(
    preboarding: dict[str, Any] | None,
    profile: dict[str, Any] | None = None,
    **overrides: Any,
) -> BoardingSpec:
    profiles = {PATHOGEN: profile or _profile()}
    plan = resolve_initiation_plan(_cfg(preboarding, **overrides), profiles)
    (spec,) = plan.boarding
    return spec


def _assessment(**overrides: Any) -> dict[str, Any]:
    block: dict[str, Any] = {
        "lookback_days": 30,
        "crew": _role(reportable=True),
        "passenger": _role(declaration_compliance=0.5, reportable=False),
        "notes": "test fixture",
    }
    block.update(overrides)
    return block


def _role_spec(enabled: bool = True, **overrides: Any) -> PreboardingRoleSpec:
    fields = {
        "enabled": enabled,
        "declaration_compliance": 1.0,
        "recall_halflife_days": None,
        "reportable": False,
        "denial_probability": 0.0,
    }
    fields.update(overrides)
    return PreboardingRoleSpec(**fields)


def _draw_assessments(
    role_spec: PreboardingRoleSpec,
    onset_age: float,
    n: int,
    seed: int,
    lookback: float = 30.0,
) -> tuple[int, int, int]:
    """(eligible, declared, screened_out) over n hosts at one onset age."""
    assessment = PreboardingAssessment(
        lookback_days=lookback,
        crew=role_spec,
        passenger=_role_spec(enabled=False),
    )
    tallies = _PreboardingTallies.empty()
    rng = np.random.default_rng(seed)
    for index in range(n):
        _assess_boarder(
            assessment, tallies, _agent(index, "crew"), "crew",
            onset_age, rng,
        )
    return (
        tallies.eligible["crew"],
        tallies.declared["crew"],
        tallies.screened_out["crew"],
    )


class TestDeclarationSensitivity:
    """Graded sensitivity over the declaration form c * 2 ** (-a / h)."""

    def test_compliance_scales_declared(self) -> None:
        declared = [
            _draw_assessments(
                _role_spec(declaration_compliance=c), 1.0, 400, 7,
            )[1]
            for c in (0.0, 0.25, 0.5, 1.0)
        ]
        assert declared[0] == 0
        assert declared[-1] == 400
        assert declared == sorted(declared)
        assert declared[1] < declared[2]

    def test_perfect_recall_declares_at_compliance(self) -> None:
        # h = null means no decay: p = c whatever the onset age.
        eligible, declared, _ = _draw_assessments(
            _role_spec(declaration_compliance=1.0), 2.5, 100, 11,
        )
        assert eligible == 100
        assert declared == 100

    def test_halflife_decays_in_onset_age(self) -> None:
        declared = [
            _draw_assessments(
                _role_spec(
                    declaration_compliance=1.0, recall_halflife_days=1.0,
                ),
                age, 400, 13,
            )[1]
            for age in (0.0, 1.0, 2.0, 3.0)
        ]
        assert declared[0] == 400
        assert declared == sorted(declared, reverse=True)
        assert declared[0] > declared[1] > declared[2] > declared[3]

    def test_denial_moves_declared_to_screened_out(self) -> None:
        _, declared, screened = _draw_assessments(
            _role_spec(denial_probability=0.0), 1.0, 200, 17,
        )
        assert declared == 200
        assert screened == 0
        _, declared, screened = _draw_assessments(
            _role_spec(denial_probability=1.0), 1.0, 200, 17,
        )
        assert declared == 200
        assert screened == 200

    def test_a_denied_host_is_never_reportable(self) -> None:
        assessment = PreboardingAssessment(
            lookback_days=30.0,
            crew=_role_spec(reportable=True, denial_probability=1.0),
            passenger=_role_spec(enabled=False),
        )
        tallies = _PreboardingTallies.empty()
        rng = np.random.default_rng(19)
        for index in range(100):
            admitted = _assess_boarder(
                assessment, tallies, _agent(index, "crew"), "crew", 1.0, rng,
            )
            assert not admitted
        assert tallies.screened_out["crew"] == 100
        assert not tallies.reportable["crew"]

    def test_onset_outside_the_lookback_consumes_no_draw(self) -> None:
        assessment = PreboardingAssessment(
            lookback_days=3.0,
            crew=_role_spec(reportable=True),
            passenger=_role_spec(enabled=False),
        )
        tallies = _PreboardingTallies.empty()
        rng = np.random.default_rng(23)
        _assess_boarder(
            assessment, tallies, _agent(0, "crew"), "crew", 5.0, rng,
        )
        assert tallies.eligible["crew"] == 0
        # No declaration draw was consumed.
        assert rng.random() == pytest.approx(
            np.random.default_rng(23).random(),
        )

    def test_a_disabled_role_consumes_no_draw(self) -> None:
        assessment = PreboardingAssessment(
            lookback_days=30.0,
            crew=_role_spec(enabled=False),
            passenger=_role_spec(enabled=False),
        )
        tallies = _PreboardingTallies.empty()
        rng = np.random.default_rng(29)
        admitted = _assess_boarder(
            assessment, tallies, _agent(0, "crew"), "crew", 1.0, rng,
        )
        assert admitted
        assert tallies.eligible["crew"] == 0


class TestResolution:
    """The block validates like the rest of the boarding block."""

    def test_absent_block_is_inert(self) -> None:
        # Under screening prevalence an unstated block is still the
        # historical None; under renewal it resolves to the reference
        # crew clause (the realism-default flip).
        assert _resolve(None).preboarding is None
        spec = _resolve(None, rate_mode="renewal", renewal={
            "case_incidence_per_1000_py": {
                "passenger": 39.0, "crew": 39.0,
            },
            "detectable_duration_days": 28.0,
        })
        assert spec.preboarding is not None
        assert spec.preboarding.lookback_days == pytest.approx(3.0)
        assert spec.preboarding.crew.enabled is True
        assert spec.preboarding.crew.reportable is True
        assert spec.preboarding.passenger.enabled is False

    def test_shipped_shape_resolves(self) -> None:
        spec = _resolve(_assessment())
        assert spec.preboarding is not None
        assert spec.preboarding.lookback_days == pytest.approx(30.0)
        assert spec.preboarding.crew.reportable is True
        assert spec.preboarding.passenger.reportable is False

    def test_disabled_roles_still_resolve(self) -> None:
        spec = _resolve({
            "lookback_days": 3,
            "crew": {"enabled": False},
            "passenger": {"enabled": False},
            "notes": "off",
        })
        assert spec.preboarding is not None
        assert not spec.preboarding.crew.enabled

    def test_passenger_reportable_is_a_load_error(self) -> None:
        block = _assessment(passenger=_role(reportable=True))
        with pytest.raises(ValueError, match="crew-only"):
            _resolve(block)

    @pytest.mark.parametrize(
        ("role_block", "match"),
        [
            (_role(declaration_compliance=1.5), "outside"),
            (_role(declaration_compliance=-0.1), "outside"),
            (_role(recall_halflife_days=0), "positive"),
            (_role(recall_halflife_days=-1), "positive"),
            (_role(denial_probability=1.5), "outside"),
            (_role(denial_probability=-0.1), "outside"),
        ],
    )
    def test_role_coordinates_are_bounded(
        self, role_block: dict[str, Any], match: str,
    ) -> None:
        block = _assessment(crew=role_block)
        with pytest.raises(ValueError, match=match):
            _resolve(block)

    def test_negative_lookback_is_refused(self) -> None:
        block = _assessment(lookback_days=-1)
        with pytest.raises(ValueError, match="negative"):
            _resolve(block)

    def test_unknown_keys_are_refused(self) -> None:
        block = _assessment(lookback_years=3)
        with pytest.raises(ValueError, match="unknown keys"):
            _resolve(block)
        block = _assessment(crew=_role(declaration_rate=1.0))
        with pytest.raises(ValueError, match="unknown keys"):
            _resolve(block)

    def test_a_non_mapping_block_is_refused(self) -> None:
        with pytest.raises(ValueError, match="must be a mapping"):
            _resolve("yes")


class TestCohortDraw:
    """The arm over a whole draw: invariants and the screened-out sink."""

    def _draw(
        self,
        preboarding: dict[str, Any] | None,
        seed: int = 41,
        **overrides: Any,
    ) -> Any:
        spec = _resolve(preboarding, **overrides)
        agents = [_agent(i) for i in range(200)] + [
            _agent(400 + i, "crew") for i in range(100)
        ]
        return draw_boarding_cohort(
            spec, agents, _profile(), _clock(),
            np.random.default_rng(seed),
        ), agents

    def test_off_path_reports_no_preboarding(self) -> None:
        report, _ = self._draw(None)
        assert report.preboarding is None
        assert report.preboarding_reportable_ids == ()

    def test_declared_leq_eligible_and_screened_leq_declared(self) -> None:
        report, _ = self._draw(_assessment())
        for role in ("passenger", "crew"):
            arm = report.preboarding[role]
            assert 0 <= arm["declared"] <= arm["eligible"]
            assert 0 <= arm["screened_out"] <= arm["declared"]
            assert arm["preboarding_reportable"] <= (
                arm["declared"] - arm["screened_out"]
            )

    def test_denial_one_removes_the_eligible_cohort(self) -> None:
        report, agents = self._draw(_assessment(
            crew=_role(reportable=True, denial_probability=1.0),
            passenger=_role(
                declaration_compliance=1.0, denial_probability=1.0,
            ),
        ))
        arm_crew = report.preboarding["crew"]
        arm_pax = report.preboarding["passenger"]
        assert arm_crew["screened_out"] == arm_crew["declared"]
        assert arm_pax["screened_out"] == arm_pax["declared"]
        # Every screened-out host left the drawn cohort and holds no record.
        boarded = {
            agent.agent_id
            for agent in agents
            if PATHOGEN in agent.infections
        }
        assert len(boarded) == sum(report.drawn_by_role.values())
        assert "screened_out" not in report.composition

    def test_reportable_crew_ids_are_recorded(self) -> None:
        report, agents = self._draw(_assessment(
            passenger=_role(declaration_compliance=0.0),
        ))
        ids = set(report.preboarding_reportable_ids)
        crew_arm = report.preboarding["crew"]
        assert len(ids) == crew_arm["preboarding_reportable"]
        assert crew_arm["eligible"] > 0
        # Reportable ids all belong to crew who actually boarded infected.
        boarded_crew = {
            a.agent_id for a in agents
            if PATHOGEN in a.infections and a.role == "crew"
        }
        assert ids <= boarded_crew
        # Passengers are never reportable: the clause is crew-only.
        assert report.preboarding["passenger"]["preboarding_reportable"] == 0

    def test_reportable_off_records_no_ids(self) -> None:
        report, _ = self._draw(_assessment(
            crew=_role(reportable=False),
            passenger=_role(declaration_compliance=0.0),
        ))
        assert report.preboarding["crew"]["declared"] > 0
        assert report.preboarding_reportable_ids == ()


class TestManifestAndWiring:
    """The readout carries the arm; preboarding ids stay separate from onboard ever_reported_ids."""

    def test_manifest_carries_the_assessment(self) -> None:
        engine = _FakeEngine()
        profiles = {PATHOGEN: _profile()}
        cfg = _cfg(_assessment())
        init_multi_pathogen(
            engine, profiles, cfg, np.random.default_rng(43),
        )
        entry = engine.initiation_manifest["boarding"][PATHOGEN]
        arm = entry["preboarding_assessment"]
        assert arm["lookback_days"] == 30
        assert set(arm["crew"]) >= {
            "eligible", "declared", "screened_out", "preboarding_reportable",
            "declaration_compliance", "recall_halflife_days",
            "reportable", "denial_probability",
        }
        assert len(engine.preboarding_reportable_ids) == (
            arm["crew"]["preboarding_reportable"]
        )

    def test_epoch_zero_ids_reach_preboarding_declared_ids_not_ever_reported(self) -> None:
        engine = _FakeEngine()
        profiles = {PATHOGEN: _profile()}
        cfg = _cfg(_assessment(
            passenger=_role(declaration_compliance=0.0),
        ))
        init_multi_pathogen(
            engine, profiles, cfg, np.random.default_rng(47),
        )
        ids = preboarding_reportable_ids(engine)
        assert ids
        state = SimulationState(preboarding_declared_ids=set(ids))
        assert ids <= state.preboarding_declared_ids
        assert not (ids & state.ever_reported_ids)
        assert len(state.preboarding_declared_ids) == len(ids)

    def test_a_later_port_call_unions_into_preboarding_declared_ids(self) -> None:
        engine = _FakeEngine()
        profiles = {
            PATHOGEN: _profile(
                introduction_epoch=6,
                boarding={
                    "enabled": True,
                    "prevalence": {"passenger": 0.5, "crew": 0.5},
                    "state_split": {
                        "never_symptomatic_fraction": 0.20,
                        "presymptomatic_share_of_presenting": 0.04,
                    },
                    "preboarding_assessment": _assessment(
                        passenger=_role(declaration_compliance=0.0),
                    ),
                },
            ),
        }
        init_multi_pathogen(
            engine, profiles,
            {"initiation": {"boarding": {"enabled": True}}},
            np.random.default_rng(53),
        )
        assert not preboarding_reportable_ids(engine)
        state = SimulationState()
        step_mid_cruise_introductions(
            6, engine, profiles, np.random.default_rng(59), state=state,
        )
        ids = preboarding_reportable_ids(engine)
        assert ids
        assert ids <= state.preboarding_declared_ids
        assert not (ids & state.ever_reported_ids)


class TestDefaultInertness:
    """Disabled preboarding consumes zero RNG draws and alters zero agents.

    Inertness and determinism are verified by paired same-seed comparison
    (disabled block vs ``preboarding=None`` spec and same-seed replay) plus
    cohort conservation invariants, rather than a hardcoded SHA-256 hash or
    RNG cursor float.
    """

    _DISABLED_BLOCK: dict[str, Any] = {
        "lookback_days": 3,
        "crew": {"enabled": False},
        "passenger": {"enabled": False},
        "notes": "off",
    }

    _SURVIVAL_BLOCK: dict[str, Any] = {
        "draw": "empirical_survival",
        "unit": "days",
        "survival": [
            {"day": 0, "probability": 1.0},
            {"day": 1, "probability": 0.63},
            {"day": 2, "probability": 0.355},
            {"day": 3, "probability": 0.22},
            {"day": 4, "probability": 0.13},
            {"day": 5, "probability": 0.079},
            {"day": 6, "probability": 0.057},
            {"day": 7, "probability": 0.03},
            {"day": 8, "probability": 0.023},
            {"day": 9, "probability": 0.019},
            {"day": 13, "probability": 0.0},
        ],
    }

    def _run_spec(
        self, spec: BoardingSpec,
    ) -> tuple[dict[str, Any], float, Any]:
        rng = np.random.default_rng(123)
        agents = [_agent(i) for i in range(200)] + [
            _agent(200 + i, "crew") for i in range(100)
        ]
        report = draw_boarding_cohort(
            spec,
            agents,
            _profile(illness_duration=self._SURVIVAL_BLOCK),
            _clock(),
            rng,
        )
        records = sorted(
            (
                agent.agent_id,
                agent.infections[PATHOGEN]["boarding_state"],
                agent.infections[PATHOGEN]["time_infected"],
            )
            for agent in agents
            if PATHOGEN in agent.infections
        )
        payload = {
            "records": records,
            "drawn": report.drawn_by_role,
            "composition": {
                state: count
                for state, count in report.composition.items()
                if count
            },
        }
        return payload, float(rng.random()), report

    def _run(
        self,
        preboarding: dict[str, Any] | None,
        *,
        incidence: float = 39.0,
    ) -> tuple[dict[str, Any], float, Any]:
        spec = _resolve(preboarding, rate_mode="renewal", renewal={
            "case_incidence_per_1000_py": {
                "passenger": incidence,
                "crew": incidence,
            },
            "detectable_duration_days": 28.0,
        })
        return self._run_spec(spec)

    def test_same_seed_replay_is_deterministic_and_conserves_cohort(self) -> None:
        payload_a, rng_a, report_a = self._run(None)
        payload_b, rng_b, _ = self._run(None)
        assert payload_a == payload_b
        assert rng_a == pytest.approx(rng_b, abs=1e-15)
        total_drawn = sum(payload_a["drawn"].values())
        assert total_drawn == sum(payload_a["composition"].values())
        assert total_drawn == len(payload_a["records"])
        assert 0 <= payload_a["drawn"]["passenger"] <= 200
        assert 0 <= payload_a["drawn"]["crew"] <= 100
        assert report_a.preboarding["crew"]["screened_out"] == 0

    def test_the_disabled_block_matches_no_preboarding_and_consumes_no_rng(
        self,
    ) -> None:
        disabled_spec = _resolve(
            self._DISABLED_BLOCK,
            rate_mode="renewal",
            renewal={
                "case_incidence_per_1000_py": {"passenger": 39.0, "crew": 39.0},
                "detectable_duration_days": 28.0,
            },
        )
        no_preboarding_spec = BoardingSpec(
            pathogen_id=disabled_spec.pathogen_id,
            passenger_prevalence=disabled_spec.passenger_prevalence,
            crew_prevalence=disabled_spec.crew_prevalence,
            never_symptomatic_fraction=disabled_spec.never_symptomatic_fraction,
            presymptomatic_share_of_presenting=(
                disabled_spec.presymptomatic_share_of_presenting
            ),
            rate_mode=disabled_spec.rate_mode,
            age_draw=disabled_spec.age_draw,
            detectable_duration_days=disabled_spec.detectable_duration_days,
            symptomatic_stream=disabled_spec.symptomatic_stream,
            preboarding=None,
        )
        disabled_payload, disabled_rng, disabled_report = self._run_spec(
            disabled_spec,
        )
        absent_payload, absent_rng, absent_report = self._run_spec(
            no_preboarding_spec,
        )
        assert disabled_payload == absent_payload
        assert disabled_rng == pytest.approx(absent_rng, abs=1e-15)
        assert disabled_report.preboarding_reportable_ids == ()
        assert absent_report.preboarding_reportable_ids == ()

    def test_the_absent_block_matches_disabled_when_no_crew_host_is_eligible(
        self,
    ) -> None:
        # At the reference arm's sourced 3-day lookback, no convalescent boarder
        # with recovery_day=3 is eligible, so the default arm draws nothing and
        # stays bit-identical to the explicitly disabled arm.
        default_payload, default_rng, default_report = self._run(None)
        disabled_payload, disabled_rng, _ = self._run(self._DISABLED_BLOCK)
        assert default_payload == disabled_payload
        assert default_rng == pytest.approx(disabled_rng, abs=1e-15)
        assert default_report.preboarding["crew"]["eligible"] == 0
        assert default_report.preboarding["crew"]["screened_out"] == 0

    def test_zero_incidence_draws_zero_boarders_and_screened(self) -> None:
        payload, _, report = self._run(None, incidence=0.0)
        assert payload["records"] == []
        assert payload["drawn"] == {"passenger": 0, "crew": 0}
        assert payload["composition"] == {}
        assert report.preboarding["crew"]["eligible"] == 0
        assert report.preboarding["crew"]["screened_out"] == 0


class TestSymptomaticDenial:
    """A declared symptomatic-stream host denied boarding holds no record."""

    def test_a_denied_symptomatic_crew_host_leaves_the_cohort(self) -> None:
        spec = BoardingSpec(
            pathogen_id=PATHOGEN,
            passenger_prevalence=0.0,
            crew_prevalence=0.0,
            never_symptomatic_fraction=0.20,
            presymptomatic_share_of_presenting=0.04,
            rate_mode="renewal",
            symptomatic_stream=True,
            symptomatic_passenger_prevalence=0.0,
            symptomatic_crew_prevalence=1.0,
            mean_illness_duration_days=3.0,
            preboarding=PreboardingAssessment(
                lookback_days=30.0,
                crew=_role_spec(reportable=True, denial_probability=1.0),
                passenger=_role_spec(enabled=False),
            ),
        )
        agents = [_agent(600 + i, "crew") for i in range(20)]
        report = draw_boarding_cohort(
            spec, agents, _profile(), _clock(), np.random.default_rng(67),
        )
        arm = report.preboarding["crew"]
        assert arm["eligible"] == 20
        assert arm["declared"] == 20
        assert arm["screened_out"] == 20
        assert report.drawn_by_role["crew"] == 0
        assert not any(PATHOGEN in a.infections for a in agents)
        assert report.preboarding_reportable_ids == ()


class TestReportFolding:
    """record_boarding_reports is the single stamping path for the ids."""

    def test_it_stamps_ids_and_the_manifest_entry(self) -> None:
        engine = _FakeEngine()
        engine.initiation_manifest = {"mode": "boarding"}
        report = draw_boarding_cohort(
            _resolve(_assessment(
                passenger=_role(declaration_compliance=0.0),
            )),
            engine.agents, _profile(), _clock(), np.random.default_rng(71),
        )
        record_boarding_reports(engine, [report])
        entry = engine.initiation_manifest["boarding"][PATHOGEN]
        assert entry["preboarding_assessment"]["crew"]["preboarding_reportable"] > 0
        assert engine.preboarding_reportable_ids == set(
            report.preboarding_reportable_ids,
        )
        assert engine.preboarding_reportable_ids


class TestRoleBlockValidation:
    def test_a_non_mapping_role_block_is_refused(self) -> None:
        block = _assessment(crew="yes")
        with pytest.raises(ValueError, match="must be a mapping"):
            _resolve(block)


class TestCampaignAxis:
    """The sweep coordinates: tier keys, tags, factors, the written block."""

    _NORO_ONLY = {"remove": [
        "sapovirus", "campylobacter_jejuni", "influenza_a", "sars_cov2_resp",
    ]}

    def _axis(self, tier: dict[str, Any]) -> Any:
        from picard_framework.runs.mega_cruise_campaign.boarding_axis import (
            IndexCaseAxis,
        )
        return IndexCaseAxis.for_tier(tier, PATHOGEN)

    def test_unswept_leaves_no_trace(self) -> None:
        from picard_framework.runs.mega_cruise_campaign import boarding_axis
        axis = self._axis({})
        (point,) = axis.points
        assert axis.tags(point) == []
        assert not any("preboarding" in k for k in axis.factors(point))
        block = boarding_axis.initiation_override(
            "active_profiles", self._NORO_ONLY, axis.factors(point),
        )["initiation"]["boarding"]
        assert "preboarding_assessment" not in block["norwalk_gi"]

    def test_the_swept_tier_tags_factors_and_block(self) -> None:
        from picard_framework.runs.mega_cruise_campaign import boarding_axis
        tier = {
            "preboarding_crew_points": [
                {"compliance": 1.0, "recall_halflife_days": None,
                 "denial_probability": 0.5},
            ],
            "preboarding_passenger_points": [
                {"compliance": 0.3, "recall_halflife_days": 2.0,
                 "denial_probability": 0.0},
            ],
            "preboarding_crew_reportable_values": [True],
        }
        axis = self._axis(tier)
        point = axis.points[0]
        # CHANGE DETECTOR: the run-id tag shape is the contract the campaign
        # post-process reads.
        assert axis.tags(point) == [
            "pbc1000hinfd500", "pbp300h200d0", "rep1",
        ]
        factors = axis.factors(point)
        assert factors["preboarding_crew_declaration_compliance"] == pytest.approx(1.0)
        assert factors["preboarding_crew_denial_probability"] == pytest.approx(0.5)
        assert factors["preboarding_passenger_recall_halflife_days"] == pytest.approx(2.0)
        assert factors["preboarding_crew_reportable"] is True
        block = boarding_axis.initiation_override(
            "active_profiles", self._NORO_ONLY, factors,
        )["initiation"]["boarding"]["norwalk_gi"]
        assessment = block["preboarding_assessment"]
        assert assessment["crew"] == {
            "enabled": True,
            "declaration_compliance": 1.0,
            "recall_halflife_days": None,
            "denial_probability": 0.5,
            "reportable": True,
        }
        assert assessment["passenger"]["declaration_compliance"] == pytest.approx(0.3)
        recorded = boarding_axis.recorded_factors(
            "active_profiles", self._NORO_ONLY, factors,
        )
        assert recorded["preboarding_crew_reportable"] is True

    def test_reportable_alone_enables_the_crew_clause(self) -> None:
        from picard_framework.runs.mega_cruise_campaign import boarding_axis
        axis = self._axis({"preboarding_crew_reportable_values": [True, False]})
        assert [axis.tags(p) for p in axis.points] == [["rep1"], ["rep0"]]
        block = boarding_axis.initiation_override(
            "active_profiles", self._NORO_ONLY, axis.factors(axis.points[0]),
        )["initiation"]["boarding"]["norwalk_gi"]
        assert block["preboarding_assessment"]["crew"] == {
            "enabled": True, "reportable": True,
        }

    def test_party_mode_pathogens_do_not_take_the_axis(self) -> None:
        axis = self._axis({
            "preboarding_crew_points": [
                {"compliance": 1.0, "recall_halflife_days": None,
                 "denial_probability": 0.5},
            ],
        })
        # norwalk_gi is prevalence-mode here; the party-mode pathogens of the
        # edison bundle are not crossed against the screen.
        for point in axis.points:
            assert point.preboarding_crew is not None

    def test_point_validation(self) -> None:
        from picard_framework.runs.mega_cruise_campaign import boarding_axis
        with pytest.raises(ValueError, match="must be a mapping"):
            boarding_axis.preboarding_points(
                {"preboarding_crew_points": [0.5]},
                "preboarding_crew_points", "pbc",
            )
        with pytest.raises(ValueError, match="empty"):
            boarding_axis.preboarding_points(
                {"preboarding_crew_points": []},
                "preboarding_crew_points", "pbc",
            )
        with pytest.raises(ValueError, match="collapses"):
            boarding_axis.preboarding_points(
                {"preboarding_crew_points": [
                    {"compliance": 1.0, "denial_probability": 0.0},
                    {"compliance": 1.0, "denial_probability": 0.0},
                ]},
                "preboarding_crew_points", "pbc",
            )
        with pytest.raises(ValueError, match="empty"):
            boarding_axis.preboarding_crew_reportable_values(
                {"preboarding_crew_reportable_values": []},
            )
        with pytest.raises(ValueError, match="collapses"):
            boarding_axis.preboarding_crew_reportable_values(
                {"preboarding_crew_reportable_values": [True, True]},
            )
        assert boarding_axis.preboarding_points(
            {}, "preboarding_crew_points", "pbc",
        ) == [None]
        assert boarding_axis.preboarding_crew_reportable_values({}) == [None]
        assert not boarding_axis.sweeps_preboarding({})
        assert boarding_axis.sweeps_preboarding(
            {"preboarding_passenger_points": []},
        )


class TestAbsentRoleBlocks:
    def test_a_block_without_role_keys_disables_both(self) -> None:
        spec = _resolve(_assessment(
            crew=None, passenger=None,
        ))
        assert spec.preboarding.crew.enabled is False
        assert spec.preboarding.passenger.enabled is False


class TestScreenStreamIsolation:
    """The declaration/denial draws ride a dedicated stream.

    Before the split they drew from the shared boarding stream, so a screen
    with c>0 rebased every downstream draw even at d=0 — the campaign's
    identical-import pairing diagnostic caught it. These tests pin the
    isolation: the shared generator's consumption is unchanged by the
    screen, which is why a compliance sweep compares distributions rather
    than reseeded voyages.
    """

    def _spec(self, compliance: float, denial: float) -> BoardingSpec:
        # The symptomatic stream on, every crew host symptomatic at
        # boarding, lookback 30 so every one is eligible.
        return BoardingSpec(
            pathogen_id=PATHOGEN,
            passenger_prevalence=0.0,
            crew_prevalence=0.0,
            never_symptomatic_fraction=0.20,
            presymptomatic_share_of_presenting=0.04,
            rate_mode="renewal",
            symptomatic_stream=True,
            symptomatic_passenger_prevalence=0.0,
            symptomatic_crew_prevalence=1.0,
            mean_illness_duration_days=3.0,
            preboarding=PreboardingAssessment(
                lookback_days=30.0,
                crew=_role_spec(
                    reportable=True, declaration_compliance=compliance,
                    denial_probability=denial,
                ),
                passenger=_role_spec(enabled=False),
            ),
        )

    def _draw(
        self, compliance: float, denial: float, seed: int = 67,
    ) -> tuple[Any, str]:
        agents = [_agent(600 + i, "crew") for i in range(20)]
        report = draw_boarding_cohort(
            self._spec(compliance, denial), agents, _profile(),
            _clock(), np.random.default_rng(seed),
        )
        records = sorted(
            (
                agent.agent_id,
                agent.infections[PATHOGEN]["boarding_state"],
                agent.infections[PATHOGEN]["time_infected"],
                agent.infections[PATHOGEN]["incubation_days"],
            )
            for agent in agents
            if PATHOGEN in agent.infections
        )
        payload = json.dumps(
            {
                "records": records,
                "drawn": report.drawn_by_role,
                "composition": report.composition,
            },
            sort_keys=True, default=str,
        )
        return report, payload

    def test_compliance_alone_does_not_rebase_the_boarding_draw(self) -> None:
        # c=0 vs c=1 at d=0 screens nobody out, so the only difference the
        # arm may show is the tallies — composition and the infection
        # records are byte-identical because the boarding stream never fed
        # the screen.
        report_off, payload_off = self._draw(0.0, 0.0)
        report_on, payload_on = self._draw(1.0, 0.0)
        arm = report_on.preboarding["crew"]
        assert arm["eligible"] == 20
        assert arm["declared"] == 20
        assert arm["screened_out"] == 0
        assert payload_on == payload_off

    def test_denial_orders_screened_out_and_boarded_crew(self) -> None:
        # At c=1 every eligible crew host declares; sweeping d then moves
        # them monotonically into screened_out and out of the boarded
        # cohort. All 20 hosts are eligible on this fixture, so the
        # ordering is a single-seed fact, not a seed search.
        screened = []
        boarded = []
        for denial in (0.0, 0.5, 1.0):
            report, _ = self._draw(1.0, denial)
            arm = report.preboarding["crew"]
            assert arm["eligible"] == 20
            assert arm["declared"] == 20
            screened.append(arm["screened_out"])
            boarded.append(report.drawn_by_role["crew"])
        assert screened == sorted(screened)
        assert boarded == sorted(boarded, reverse=True)
        assert screened[0] == 0 < screened[-1] == 20
        assert boarded[0] == 20 > boarded[-1] == 0

    def test_the_screen_reproduces_seed_for_seed(self) -> None:
        a, _ = self._draw(0.5, 0.5, seed=71)
        b, _ = self._draw(0.5, 0.5, seed=71)
        assert a.preboarding == b.preboarding
        assert a.preboarding_reportable_ids == b.preboarding_reportable_ids
        # A different seed draws a different screen stream; the ids it
        # makes reportable need not coincide.
        c, _ = self._draw(0.5, 0.5, seed=73)
        assert (
            c.preboarding["crew"]["screened_out"]
            != a.preboarding["crew"]["screened_out"]
            or c.preboarding_reportable_ids != a.preboarding_reportable_ids
        )
