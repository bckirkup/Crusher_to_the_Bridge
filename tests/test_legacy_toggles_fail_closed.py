"""PR-06 fail-closed contract: every deleted legacy toggle raises ValueError.

All 24 superseded pre-change mechanism toggles across natural_history,
syndromic surveillance, and transmission_core must reject their retired
legacy values (and unknown values) with ValueError referencing the archival
git tag ``pre-legacy-toggle-cleanup``.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from crusher_labs import build_modalities
from crusher_labs.modalities.syndromic import SyndromicSurveillance
from engines.natural_history import (
    InfectionStatus,
    advance_infections,
    presentation_probability,
    severity_probabilities,
)
from engines.transmission_core import (
    TransmissionCore,
    _age_band_multiplier,
    _parse_blackwater_plumbing,
    _parse_cabin_air_mode,
    _parse_cabin_confined_fomite,
    _parse_cabin_cooccupancy,
    _parse_contact_mode,
    _parse_droplet_emission_mode,
    _parse_droplet_field_split,
    _parse_emesis_event_plume,
    _parse_hand_donor_mode,
    _parse_hand_redeposit_mode,
    _parse_hand_reservoir_mode,
    _parse_hand_surface_pickup_scope,
    _parse_isolated_quarters_deposits,
    _parse_near_field_air,
    _parse_room_air_removal,
    build_zone_air_exchange_map,
)

TAG = "pre-legacy-toggle-cleanup"


# ---------------------------------------------------------------------------
# Stage A: engines/natural_history.py (3 retired toggles)
# ---------------------------------------------------------------------------


def test_natural_history_presentation_age_mode_flat_fails_closed() -> None:
    prof = {"presentation_age_mode": "flat", "symptomatic_fraction": 0.6}
    with pytest.raises(ValueError, match=TAG):
        presentation_probability({"acquired_particles": 10.0}, prof, "30_49")


def test_natural_history_severity_age_mode_flat_fails_closed() -> None:
    prof = {"severity_age_mode": "flat"}
    with pytest.raises(ValueError, match=TAG):
        severity_probabilities({}, "30_49", profile=prof)


def test_natural_history_presentation_draw_mode_daily_hazard_fails_closed() -> None:
    agent = SimpleNamespace(
        agent_id=1,
        age_band="30_49",
        infections={
            "p_test": {
                "status": InfectionStatus.INFECTED,
                "pathogen_id": "p_test",
                "infected_epoch": 0,
                "time_infected": 0,
                "acquired_particles": 10.0,
                "incubation_days": 1.0,
                "clearance_days": 5.0,
                "illness_duration_days": 3.0,
                "symptomatic": False,
                "symptom_severity": None,
                "presentation_drawn": False,
            },
        },
        immunity={},
        chronic_conditions=[],
    )
    profiles = {
        "p_test": {
            "presentation_draw_mode": "daily_hazard",
            "symptomatic_fraction": 0.5,
        },
    }
    rng = np.random.default_rng(0)
    with pytest.raises(ValueError, match=TAG):
        advance_infections(agent, profiles, rng)


def test_resolved_profile_presentation_draw_mode_fails_at_load() -> None:
    """Retired draw mode must fail on resolved profiles even with no infections."""
    from orchestrator_init import _validate_symptom_severity_profiles

    with pytest.raises(ValueError, match=TAG):
        _validate_symptom_severity_profiles({
            "p_test": {"presentation_draw_mode": "daily_hazard"},
        })


# ---------------------------------------------------------------------------
# Stage B: crusher_labs/modalities/syndromic.py & __init__.py (4 retired toggles)
# ---------------------------------------------------------------------------


def test_syndromic_sick_call_severity_mode_information_belief_fails_closed() -> None:
    with pytest.raises(ValueError, match=TAG):
        SyndromicSurveillance(sick_call_severity_mode="information_belief")


@pytest.mark.parametrize(
    "retired_key",
    ["compliance_delay_epochs", "compliance_delay_hours"],
)
def test_syndromic_compliance_delay_keys_fail_closed(retired_key: str) -> None:
    with pytest.raises(ValueError, match=TAG):
        SyndromicSurveillance(**{retired_key: 4})


@pytest.mark.parametrize(
    "retired_key",
    ["compliance_delay_epochs", "compliance_delay_hours"],
)
def test_syndromic_builder_compliance_delay_keys_fail_closed(
    retired_key: str,
) -> None:
    cfg = {"fred_behavior": {retired_key: 4}}
    with pytest.raises(ValueError, match=TAG):
        build_modalities(cfg)


def test_syndromic_reporting_belief_scaling_trust_medical_fails_closed() -> None:
    profiles = {
        "p_test": {
            "observation_model": {"reporting_belief_scaling": "trust_medical"},
        },
    }
    with pytest.raises(ValueError, match=TAG):
        SyndromicSurveillance(symptom_severity_profiles=profiles)


def test_syndromic_symptomatic_order_trigger_onset_fails_closed() -> None:
    with pytest.raises(ValueError, match=TAG):
        SyndromicSurveillance(symptomatic_order_trigger="onset")


# ---------------------------------------------------------------------------
# Stage C: engines/transmission_core.py (17 retired toggles)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("parser", "tx_payload"),
    [
        (_parse_droplet_emission_mode, {"droplet_emission_mode": "shipped_uniform"}),
        (_parse_emesis_event_plume, {"emesis_event_plume": {"mode": "compartment_average"}}),
        (_parse_cabin_air_mode, {"cabin_air_mode": "zone_pool"}),
        (_parse_room_air_removal, {"room_air_removal": {"mode": "sealed"}}),
        (_parse_room_air_removal, {"room_air_removal": {"map_arm": "ambient_off"}}),
        (_parse_near_field_air, {"near_field_air": {"mode": "off"}}),
        (_parse_droplet_field_split, {"droplet_field_split": {"mode": "off"}}),
        (_parse_cabin_cooccupancy, {"cabin_cooccupancy": {"mode": "off"}}),
        (_parse_cabin_confined_fomite, {"cabin_confined_fomite": {"mode": "off"}}),
        (_parse_isolated_quarters_deposits, {"isolated_quarters_deposits": {"mode": "off"}}),
        (_parse_blackwater_plumbing, {"blackwater_plumbing": False}),
        (_parse_blackwater_plumbing, {"blackwater_plumbing": {"enabled": False}}),
        (_parse_hand_reservoir_mode, {"hand_reservoir_mode": "wash_reuptake"}),
        (_parse_hand_reservoir_mode, {"hand_reservoir_mode": "spike_decay"}),
        (_parse_hand_surface_pickup_scope, {"hand_surface_pickup_scope": "challengeable_only"}),
        (_parse_hand_redeposit_mode, {"hand_redeposit_mode": "shedders_only"}),
        (_parse_hand_donor_mode, {"hand_donor_mode": "shedders_only"}),
        (_parse_contact_mode, {"contact_mode": "legacy"}),
    ],
)
def test_transmission_core_retired_parsers_fail_closed(
    parser,
    tx_payload: dict,
) -> None:
    with pytest.raises(ValueError, match=TAG):
        parser(tx_payload)


def test_transmission_core_susceptibility_age_mode_flat_fails_closed() -> None:
    prof = {"susceptibility_age_mode": "flat", "dose_response": {}}
    agent = SimpleNamespace(age_band="30_49")
    with pytest.raises(ValueError, match=TAG):
        _age_band_multiplier({}, agent, prof)


@pytest.mark.parametrize(
    "cs_override",
    [
        {"lot_mint_model": "fiat"},
        {"titre_draw_mode": "background"},
    ],
)
def test_transmission_core_common_source_retired_modes_fail_closed(
    cs_override: dict,
) -> None:
    stub = SimpleNamespace()
    with pytest.raises(ValueError, match=TAG):
        TransmissionCore._apply_common_source_mode_fields(stub, cs_override)


def test_build_zone_air_exchange_map_ambient_off_fails_closed() -> None:
    with pytest.raises(ValueError, match=TAG):
        build_zone_air_exchange_map({}, {}, map_arm="ambient_off")
