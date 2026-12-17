"""The host natural-history module owns the course of an infection.

Ownership tests: the transitions live in ``engines.natural_history`` and
nowhere else, so a later change to the timeline (A2–A5 in
``docs/proposals/defect_resolution_plan.md``) lands in one module.
Invariant tests: the ordering of the timeline holds for any profile, without
pinning a golden value.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import engines.initiation as initiation
import orchestrator_epoch
from engines import natural_history
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.natural_history import (
    advance_infections,
    clearance_days,
    incubation_days,
    onset_day,
    project_legacy_illness,
    severity_on_day,
)
from engines.sim_clock import HOURS, SimClock

REPO_ROOT = Path(__file__).resolve().parent.parent
PATHOGEN = "norwalk_gi"
ZONE = "Deck_1"

_OWNED = (
    "incubation_days",
    "onset_day",
    "presentation_probability",
    "draw_symptom_onset",
    "draw_symptom_severity",
    "clearance_days",
    "advance_infections",
    "project_legacy_illness",
    "record_cleared_immunity",
    "severity_on_day",
)

_STATES = [
    "asymptomatic", "subclinical", "mild", "moderate", "severe_critical",
]


def _defined_functions(module: object) -> set[str]:
    tree = ast.parse(Path(inspect.getfile(module)).read_text(encoding="utf-8"))
    return {
        node.name for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }


def _agent(clock: SimClock, dose: float = 1e4) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=1,
        role="passenger",
        immune=False,
        home_zone=ZONE,
        dining_zone=ZONE,
        work_zone=ZONE,
        free_zone=ZONE,
        schedule=["Free"] * 4,
    )
    agent.clock = clock
    agent.current_location = ZONE
    agent.infect_with_pathogen(PATHOGEN, dose, 0)
    return agent


def _profile(**overrides: Any) -> dict[str, Any]:
    profile: dict[str, Any] = {
        "recovery_day": 3,
        "shedding_duration_days": 6,
        "symptom_onset_day": 1.0,
        "symptomatic_fraction": 1.0,
    }
    profile.update(overrides)
    return profile


class TestOwnership:
    def test_every_transition_is_defined_on_the_owner(self) -> None:
        defined = _defined_functions(natural_history)
        assert set(_OWNED) <= defined
        assert set(natural_history.__all__) >= set(_OWNED)

    @pytest.mark.parametrize("module", [orchestrator_epoch, initiation])
    def test_former_writers_define_no_transition_of_their_own(
        self, module: object,
    ) -> None:
        legacy = set(_OWNED) | {f"_{name}" for name in _OWNED} | {
            "_advance_agent_pathogen_infections",
        }
        assert not (_defined_functions(module) & legacy)

    def test_no_module_reaches_into_orchestrator_epoch_for_the_timeline(
        self,
    ) -> None:
        offenders = []
        for path in (REPO_ROOT / "engines").rglob("*.py"):
            if "from orchestrator_epoch import" in path.read_text(encoding="utf-8"):
                offenders.append(path.name)
        assert offenders == []


class TestTimelineInvariants:
    @pytest.mark.parametrize("hours", [1.0, 6.0, 24.0])
    @pytest.mark.parametrize("recovery_day,shedding_days", [(3, 6), (5, 5), (7, 2)])
    def test_shedding_never_clears_before_illness(
        self, hours: float, recovery_day: int, shedding_days: int,
    ) -> None:
        clock = SimClock(epoch_duration_hours=hours, mode=HOURS)
        agent = _agent(clock)
        profile = _profile(
            recovery_day=recovery_day, shedding_duration_days=shedding_days,
        )
        inf = agent.infections[PATHOGEN]
        onset = onset_day(agent, PATHOGEN, inf, profile, np.random.default_rng(0))
        illness_end, shedding_end = clearance_days(
            agent, PATHOGEN, inf, profile, onset,
        )
        assert onset <= illness_end <= shedding_end
        assert illness_end == pytest.approx(onset + recovery_day)

    @pytest.mark.parametrize("hours", [1.0, 6.0, 24.0])
    def test_states_move_in_order_and_never_back(self, hours: float) -> None:
        clock = SimClock(epoch_duration_hours=hours, mode=HOURS)
        agent = _agent(clock)
        profile = _profile()
        rng = np.random.default_rng(3)
        order = {
            (InfectionStatus.INFECTED, IllnessStatus.NOT_ILL): 0,
            (InfectionStatus.INFECTED, IllnessStatus.SYMPTOMATIC): 1,
            (InfectionStatus.INFECTED, IllnessStatus.RECOVERED): 2,
            (InfectionStatus.RECOVERED, IllnessStatus.RECOVERED): 3,
        }
        seen = [0]
        for _ in range(int(clock.epochs_for_days(12))):
            advance_infections(agent, {PATHOGEN: profile}, rng)
            project_legacy_illness(agent)
            inf = agent.infections[PATHOGEN]
            rank = order[(inf["status"], inf["illness"])]
            assert rank >= seen[-1]
            seen.append(rank)
            assert agent.infection_status == inf["status"]
        assert seen[-1] == 3
        assert set(seen) == {0, 1, 2, 3}

    def test_incubation_is_drawn_once_per_infection(self) -> None:
        clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
        agent = _agent(clock)
        profile = _profile(
            incubation={"median_days": 1.2, "distribution": "lognormal"},
        )
        rng = np.random.default_rng(11)
        inf = agent.infections[PATHOGEN]
        first = incubation_days(agent, PATHOGEN, inf, profile, rng)
        assert inf["incubation_days"] == first
        for _ in range(4):
            assert incubation_days(agent, PATHOGEN, inf, profile, rng) == first

    def test_a_host_that_never_presents_still_clears(self) -> None:
        clock = SimClock(epoch_duration_hours=6.0, mode=HOURS)
        agent = _agent(clock)
        profile = _profile(symptomatic_fraction=0.0)
        rng = np.random.default_rng(5)
        for _ in range(int(clock.epochs_for_days(10))):
            advance_infections(agent, {PATHOGEN: profile}, rng)
        inf = agent.infections[PATHOGEN]
        assert inf["symptom_severity"] == "asymptomatic"
        assert inf.get("presented") is None
        assert inf["status"] == InfectionStatus.RECOVERED


def _severity_profile(offsets: list[int] | None = None, **overrides: Any) -> dict:
    severity: dict[str, Any] = {
        "states": _STATES,
        "base_probabilities": [0.0, 0.0, 0.0, 0.0, 1.0],
    }
    if offsets is not None:
        severity["trajectory_ladder_offsets_by_day"] = offsets
    return _profile(recovery_day=5, severity_model=severity, **overrides)


def _course(hours: float, profile: dict[str, Any]) -> list[tuple[int, str]]:
    """Visible severity on each illness day of one host's whole course."""
    clock = SimClock(epoch_duration_hours=hours, mode=HOURS)
    agent = _agent(clock)
    rng = np.random.default_rng(7)
    seen: list[tuple[int, str]] = []
    for _ in range(int(clock.epochs_for_days(10))):
        advance_infections(agent, {PATHOGEN: profile}, rng)
        inf = agent.infections[PATHOGEN]
        if inf["illness"] != IllnessStatus.SYMPTOMATIC:
            continue
        onset = int(inf["onset_time_infected"])
        day = clock.day_index(max(0, (inf["time_infected"] or 0) - onset))
        entry = (day, str(inf["symptom_severity"]))
        if entry not in seen:
            seen.append(entry)
    return seen


class TestSeverityTrajectory:
    """Severity is a course, not a single draw held for the whole illness."""

    @pytest.mark.parametrize("hours", [1.0, 6.0, 24.0])
    def test_a_profile_with_no_trajectory_holds_the_state_it_drew(
        self, hours: float,
    ) -> None:
        seen = _course(hours, _severity_profile())
        assert seen, "the host never became symptomatic"
        assert {severity for _, severity in seen} == {"severe_critical"}

    @pytest.mark.parametrize("hours", [1.0, 6.0, 24.0])
    def test_the_declared_ladder_is_what_an_observer_sees_day_by_day(
        self, hours: float,
    ) -> None:
        """One entry per illness day, read off the peak, last entry held.

        Timestep-invariant: the path is read from the peak and the day, so
        cutting time more finely does not move it.
        """
        profile = _severity_profile([0, 0, -1, -2])
        by_day = dict(_course(hours, profile))
        assert by_day[0] == "severe_critical"
        assert by_day[1] == "severe_critical"
        assert by_day[2] == "moderate"
        assert by_day[3] == "mild"
        assert by_day[max(by_day)] == "mild"

    @pytest.mark.parametrize(
        "offsets,expected",
        [
            ([0], "severe_critical"),
            ([-1], "moderate"),
            ([-2], "mild"),
            ([-3], "subclinical"),
            ([-9], "subclinical"),
        ],
    )
    def test_a_deeper_ladder_reads_a_milder_state_and_floors_at_subclinical(
        self, offsets: list[int], expected: str,
    ) -> None:
        """Graded: distinct depths give distinct states until the floor.

        The floor is subclinical, never asymptomatic: that rung means the host
        never presented, which the presentation draw owns and a day of the
        course cannot undo.
        """
        seen = _course(6.0, _severity_profile(offsets))
        assert {severity for _, severity in seen} == {expected}

    @pytest.mark.parametrize("peak", _STATES[1:])
    @pytest.mark.parametrize("offsets", [[0], [-1, -2], [0, -1, -4]])
    def test_no_day_of_any_course_exceeds_the_peak_or_leaves_the_ladder(
        self, peak: str, offsets: list[int],
    ) -> None:
        profile = _severity_profile(offsets)
        peak_index = _STATES.index(peak)
        for day in range(12):
            state = severity_on_day(profile, peak, day)
            assert state in _STATES[1:]
            assert 1 <= _STATES.index(state) <= peak_index

    def test_an_asymptomatic_host_is_not_moved_onto_the_ladder(self) -> None:
        profile = _severity_profile([0, -1], symptomatic_fraction=0.0)
        clock = SimClock(epoch_duration_hours=6.0, mode=HOURS)
        agent = _agent(clock)
        rng = np.random.default_rng(5)
        for _ in range(int(clock.epochs_for_days(10))):
            advance_infections(agent, {PATHOGEN: profile}, rng)
            inf = agent.infections[PATHOGEN]
            assert inf.get("symptom_severity", "asymptomatic") == "asymptomatic"
            assert "symptom_severity_peak" not in inf

    def test_a_record_written_before_the_seam_existed_still_resolves(self) -> None:
        """No peak on the record means no trajectory to read: hold the state."""
        profile = _severity_profile([0, -2])
        assert severity_on_day(profile, "moderate", 1) == "subclinical"
        legacy = _profile(severity_model={"states": _STATES})
        assert severity_on_day(legacy, "moderate", 5) == "moderate"


class TestAgeGradedPresentation:
    """``symptomatic_fraction_by_age_band`` conditions the presentation draw.

    The band map is an exact-label lookup like the severity ladder: a host
    whose band the profile does not name — or one carrying no band — reads the
    flat ``symptomatic_fraction``, so unarmed profiles are unchanged.
    """

    def test_named_band_reads_its_own_fraction(self) -> None:
        profile = _profile(
            symptomatic_fraction=0.69,
            symptomatic_fraction_by_age_band={"5-17": 0.64, "75+": 0.88},
        )
        inf: dict[str, Any] = {"acquired_particles": 1.0}
        assert natural_history.presentation_probability(inf, profile, "5-17") == pytest.approx(0.64)
        assert natural_history.presentation_probability(inf, profile, "75+") == pytest.approx(0.88)

    def test_unnamed_band_falls_back_to_the_flat_fraction(self) -> None:
        profile = _profile(
            symptomatic_fraction=0.69,
            symptomatic_fraction_by_age_band={"5-17": 0.64},
        )
        inf: dict[str, Any] = {"acquired_particles": 1.0}
        assert natural_history.presentation_probability(inf, profile, "35-49") == pytest.approx(0.69)
        assert natural_history.presentation_probability(inf, profile, "") == pytest.approx(0.69)

    def test_the_draw_honours_the_host_band(self) -> None:
        clock = SimClock(epoch_duration_hours=6.0, mode=HOURS)
        agent = _agent(clock)
        agent.age_band = "5-17"
        profile = _profile(
            symptomatic_fraction=1.0,
            symptomatic_fraction_by_age_band={"5-17": 0.0},
        )
        rng = np.random.default_rng(5)
        inf = agent.infections[PATHOGEN]
        natural_history.draw_symptom_onset(agent, PATHOGEN, inf, profile, rng)
        assert inf["symptom_severity"] == "asymptomatic"
        assert inf.get("presented") is None

    def test_a_band_free_profile_draws_as_before(self) -> None:
        clock = SimClock(epoch_duration_hours=6.0, mode=HOURS)
        agent = _agent(clock)
        agent.age_band = "65-74"
        profile = _profile(symptomatic_fraction=1.0)
        rng = np.random.default_rng(5)
        inf = agent.infections[PATHOGEN]
        natural_history.draw_symptom_onset(agent, PATHOGEN, inf, profile, rng)
        assert inf["presented"] is True


class TestAgeFactoredHill:
    """``illness_probability.age_factor_by_age_band`` scales the Hill per band.

    The dose-conditional pair is the measured quantity, so a named band's
    factor multiplies its output rather than replacing it; a band the map
    does not name multiplies 1.0 and reads the reference.
    """

    def test_named_band_scales_the_dose_conditional_share(self) -> None:
        profile = _profile(
            symptomatic_fraction=None,
            illness_probability={
                "eta": 0.508,
                "gamma": 0.095,
                "age_factor_by_age_band": {"child": 0.5},
            },
        )
        inf: dict[str, Any] = {"acquired_particles": 100.0}
        reference = 1.0 - (1.0 + 0.508 * 100.0) ** -0.095
        assert natural_history.presentation_probability(
            inf, profile, "child",
        ) == pytest.approx(0.5 * reference)

    def test_an_unnamed_band_reads_the_hill_unscaled(self) -> None:
        profile = _profile(
            symptomatic_fraction=None,
            illness_probability={
                "eta": 0.508,
                "gamma": 0.095,
                "age_factor_by_age_band": {"child": 0.5},
            },
        )
        inf: dict[str, Any] = {"acquired_particles": 100.0}
        reference = 1.0 - (1.0 + 0.508 * 100.0) ** -0.095
        assert natural_history.presentation_probability(
            inf, profile, "senior",
        ) == pytest.approx(reference)
        assert natural_history.presentation_probability(
            inf, profile, "",
        ) == pytest.approx(reference)

    def test_the_draw_honours_the_factor(self) -> None:
        clock = SimClock(epoch_duration_hours=6.0, mode=HOURS)
        agent = _agent(clock)
        agent.age_band = "child"
        profile = _profile(
            symptomatic_fraction=None,
            illness_probability={
                "eta": 0.508,
                "gamma": 0.095,
                "age_factor_by_age_band": {"child": 0.0},
            },
        )
        rng = np.random.default_rng(5)
        inf = agent.infections[PATHOGEN]
        natural_history.draw_symptom_onset(agent, PATHOGEN, inf, profile, rng)
        assert inf["symptom_severity"] == "asymptomatic"
        assert inf.get("presented") is None


class TestFlatPresentationBaseline:
    """``presentation_age_mode: "flat"`` is the labelled baseline.

    Every host reads the pooled share — both age terms are ignored, which is
    the behaviour before age structure shipped. ``"by_age_band"`` is the
    default, so the mode only ever names the baseline.
    """

    def test_flat_mode_fails_closed(self) -> None:
        profile = _profile(
            symptomatic_fraction=0.69,
            symptomatic_fraction_by_age_band={"5-17": 0.64},
            presentation_age_mode="flat",
        )
        inf: dict[str, Any] = {"acquired_particles": 1.0}
        with pytest.raises(ValueError, match="presentation_age_mode"):
            natural_history.presentation_probability(inf, profile, "5-17")

    def test_by_age_band_is_the_unstated_default(self) -> None:
        profile = _profile(
            symptomatic_fraction=0.69,
            symptomatic_fraction_by_age_band={"5-17": 0.64},
            presentation_age_mode="by_age_band",
        )
        inf: dict[str, Any] = {"acquired_particles": 1.0}
        assert natural_history.presentation_probability(
            inf, profile, "5-17",
        ) == pytest.approx(0.64)


_SEVERITY_STATES = [
    "asymptomatic",
    "subclinical",
    "mild",
    "moderate",
    "severe_critical",
]


class TestFlatSeverityBaseline:
    """``severity_age_mode: "flat"`` is the labelled severity baseline.

    Every band reads the pooled ``base_probabilities`` vector — the behaviour
    before ``base_probabilities_by_age_band`` shipped. An unstated mode (or
    ``"by_age_band"``) applies the declared map, and a band the map does not
    name always reads the reference vector.
    """

    def _severity_profile(self, **overrides: Any) -> dict[str, Any]:
        return _profile(
            severity_model={
                "states": _SEVERITY_STATES,
                "base_probabilities": [0.2, 0.1, 0.5, 0.19, 0.01],
                "base_probabilities_by_age_band": {
                    "senior": [0.2, 0.1, 0.3, 0.3, 0.1],
                },
            },
            **overrides,
        )

    def test_named_band_reads_its_own_vector(self) -> None:
        profile = self._severity_profile()
        severity = profile["severity_model"]
        assert natural_history.severity_probabilities(
            severity, "senior", profile,
        ) == pytest.approx([0.2, 0.1, 0.3, 0.3, 0.1])

    def test_unnamed_band_reads_the_reference_vector(self) -> None:
        profile = self._severity_profile()
        severity = profile["severity_model"]
        assert natural_history.severity_probabilities(
            severity, "child", profile,
        ) == pytest.approx([0.2, 0.1, 0.5, 0.19, 0.01])
        assert natural_history.severity_probabilities(
            severity, "", profile,
        ) == pytest.approx([0.2, 0.1, 0.5, 0.19, 0.01])

    def test_flat_mode_fails_closed(self) -> None:
        profile = self._severity_profile(severity_age_mode="flat")
        severity = profile["severity_model"]
        with pytest.raises(ValueError, match="severity_age_mode"):
            natural_history.severity_probabilities(severity, "senior", profile)

    def test_the_draw_uses_age_band_and_rejects_flat(self) -> None:
        rng = np.random.default_rng(7)
        profile = _profile(
            severity_model={
                "states": _SEVERITY_STATES,
                "base_probabilities": [0.2, 0.0, 0.8, 0.0, 0.0],
                "base_probabilities_by_age_band": {
                    "senior": [0.2, 0.0, 0.0, 0.0, 0.8],
                },
            },
        )
        drawn = {
            natural_history.draw_symptom_severity(profile, rng, "senior")
            for _ in range(20)
        }
        assert drawn == {"severe_critical"}

        flat = dict(profile, severity_age_mode="flat")
        with pytest.raises(ValueError, match="severity_age_mode"):
            natural_history.draw_symptom_severity(flat, rng, "senior")


class TestAgeModeValidation:
    """A typo'd age mode is a load error, not a silent default."""

    @pytest.mark.parametrize(
        "mode_key",
        [
            "presentation_age_mode",
            "severity_age_mode",
            "susceptibility_age_mode",
        ],
    )
    def test_an_unknown_mode_is_rejected(self, mode_key: str) -> None:
        from orchestrator_init import _validate_age_graded_terms

        with pytest.raises(ValueError, match=mode_key):
            _validate_age_graded_terms("norwalk_gi", {mode_key: "bogus"})


class TestNorwalkGII4PresentationAndSheddingContract:
    """ADV-006 / ADV-011: norwalk_gi uses GII.4 clinical presentation & valid shedding."""

    @pytest.mark.parametrize("bundle", ["active_profiles.json", "norwalk_only.json"])
    def test_norwalk_gi_replaces_hill_with_gii4_presentation_kinetics(
        self, bundle: str,
    ) -> None:
        import json

        data = json.loads(
            (Path(__file__).resolve().parent.parent / "data" / "pathogens" / bundle)
            .read_text(encoding="utf-8"),
        )
        profile = next(
            p for p in data["pathogens"] if p["pathogen_id"] == "norwalk_gi"
        )
        assert "illness_probability" not in profile
        assert profile["symptomatic_fraction"] == pytest.approx(0.75)
        assert "Frenck" in profile["symptomatic_fraction_notes"]
        assert "Grade B" in profile["symptomatic_fraction_notes"]
        assert profile["symptomatic_fraction_by_age_band"] == {
            "0-4": 0.412,
            "5-17": 0.412,
            "child": 0.412,
        }
        assert "Baker" in profile["symptomatic_fraction_by_age_band_notes"]

        low_dose = {"acquired_particles": 1.0}
        high_dose = {"acquired_particles": 1.0e6}
        assert natural_history.presentation_probability(
            low_dose, profile, "adult",
        ) == pytest.approx(0.75)
        assert natural_history.presentation_probability(
            high_dose, profile, "adult",
        ) == pytest.approx(0.75)
        assert natural_history.presentation_probability(
            low_dose, profile, "senior",
        ) == pytest.approx(0.75)
        assert natural_history.presentation_probability(
            low_dose, profile, "child",
        ) == pytest.approx(0.412)
        assert natural_history.presentation_probability(
            low_dose, profile, "0-4",
        ) == pytest.approx(0.412)

    @pytest.mark.parametrize("bundle", ["active_profiles.json", "norwalk_only.json"])
    def test_norwalk_gi_asymptomatic_shedding_never_exceeds_symptomatic(
        self, bundle: str,
    ) -> None:
        import json

        data = json.loads(
            (Path(__file__).resolve().parent.parent / "data" / "pathogens" / bundle)
            .read_text(encoding="utf-8"),
        )
        profile = next(
            p for p in data["pathogens"] if p["pathogen_id"] == "norwalk_gi"
        )
        sym = profile["shedding_curve_log10"]
        asym = profile["asymptomatic_shedding_log10"]
        assert len(asym) == len(sym)
        for day, (a_val, s_val) in enumerate(zip(asym, sym)):
            assert a_val <= s_val, f"day {day}: asym {a_val} > sym {s_val}"
        assert "ADV-011" in profile["asymptomatic_shedding_notes"]
