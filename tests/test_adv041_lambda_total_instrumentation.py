#!/usr/bin/env python3
"""Focused non-evidence tests for the ADV-041 Lambda_total accumulator."""

from __future__ import annotations

import math

import numpy as np
import pytest

from engines.infection_dynamics_bridge import KorkinAgent
from engines.transmission_core import ContactTracingMatrix, TransmissionCore

PATHOGEN_ID = "norwalk_gi"


class ControlledChallengeRng:
    """RNG facade that makes the infection miss and counts challenge draws."""

    def __init__(self) -> None:
        self.beta_calls = 0
        self.random_calls = 0

    def beta(self, alpha: float, beta: float) -> float:
        del alpha, beta
        self.beta_calls += 1
        return 0.25

    def random(self) -> float:
        self.random_calls += 1
        return 1.0


def _agent(agent_id: int = 1) -> KorkinAgent:
    return KorkinAgent(
        agent_id=agent_id,
        role="passenger",
        immune=False,
        home_zone="cabin",
        dining_zone="dining",
        work_zone="work",
        free_zone="free",
        schedule=[],
    )


def _core(seed: int = 9101) -> TransmissionCore:
    return TransmissionCore(
        np.random.default_rng(seed),
        pathogen_profiles={
            PATHOGEN_ID: {
                "dose_adjustment": 6.57,
                "dose_adjustment_reference": 7.57,
                "dose_response": {
                    "model": "beta_poisson",
                    "alpha": 0.111,
                    "beta": 32.81,
                },
            },
        },
        cfg={},
    )


def _challenge(
    core: TransmissionCore,
    agent: KorkinAgent,
    dose: float = 1e-7,
    epoch: int = 0,
) -> list:
    events: list = []
    matrix = ContactTracingMatrix(epoch=epoch)
    core._resolve_pathogen_challenge(
        epoch,
        agent,
        PATHOGEN_ID,
        {agent.agent_id: {PATHOGEN_ID: dose}},
        {agent.agent_id: {}},
        matrix,
        events,
        agent_coop_doses={},
    )
    return events


def test_lambda_total_accumulates_final_pre_draw_probability_exactly() -> None:
    core = _core()
    controlled = ControlledChallengeRng()
    core.rng = controlled  # type: ignore[assignment]
    agent = _agent()
    core._challenge_secretor_penetrance[(agent.agent_id, PATHOGEN_ID)] = 0.5

    events = _challenge(core, agent)

    assert events == []
    assert controlled.beta_calls == 1
    assert controlled.random_calls == 1
    effective_dose = 1e-7 * 10.0
    expected = -math.expm1(-0.25 * effective_dose) * 0.5
    assert core.lambda_total_by_pathogen[PATHOGEN_ID] == pytest.approx(
        expected, rel=1e-12, abs=1e-15,
    )
    assert core.lambda_challenge_count_by_pathogen[PATHOGEN_ID] == 1

    _challenge(core, agent)
    assert controlled.beta_calls == 1
    assert controlled.random_calls == 2
    assert core.lambda_total_by_pathogen[PATHOGEN_ID] == pytest.approx(
        2.0 * expected, rel=1e-12, abs=1e-15,
    )
    assert core.lambda_challenge_count_by_pathogen[PATHOGEN_ID] == 2


def test_complete_protection_skips_accumulation_and_infection_draw() -> None:
    core = _core()
    controlled = ControlledChallengeRng()
    core.rng = controlled  # type: ignore[assignment]
    agent = _agent()
    agent.immune = True

    _challenge(core, agent)

    assert PATHOGEN_ID not in core.lambda_total_by_pathogen
    assert PATHOGEN_ID not in core.lambda_challenge_count_by_pathogen
    assert controlled.random_calls == 0


def test_closed_superinfection_skips_accumulation_and_infection_draw() -> None:
    core = _core()
    controlled = ControlledChallengeRng()
    core.rng = controlled  # type: ignore[assignment]
    agent = _agent()
    agent.infect_with_pathogen(PATHOGEN_ID, 0.1, 0)

    _challenge(core, agent)

    assert PATHOGEN_ID not in core.lambda_total_by_pathogen
    assert PATHOGEN_ID not in core.lambda_challenge_count_by_pathogen
    assert controlled.random_calls == 0


def _scripted_replay(seed: int) -> tuple:
    core = _core(seed)
    agent = _agent()
    all_events = []
    for epoch in range(3):
        all_events.extend(_challenge(core, agent, dose=2e-7, epoch=epoch))
    return (
        core.lambda_total_by_pathogen.get(PATHOGEN_ID),
        core.lambda_challenge_count_by_pathogen.get(PATHOGEN_ID),
        agent.cumulative_exposure.get(PATHOGEN_ID),
        agent.is_infected_with(PATHOGEN_ID),
        len(all_events),
        float(core.rng.random()),
    )


def test_same_seed_replay_is_deterministic_for_trajectory_relevant_outputs() -> None:
    first = _scripted_replay(9101)
    second = _scripted_replay(9101)
    assert first == second
