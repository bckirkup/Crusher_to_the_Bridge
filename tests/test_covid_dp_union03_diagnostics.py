"""Unit contracts for the compact DP-UNION-03 Stage-2C diagnostics."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from engines.sim_clock import HOURS, SimClock

REPO = Path(__file__).resolve().parent.parent
MODULE_PATH = REPO / "campaigns/covid/dp_union_01/stage2c_diagnostics.py"
spec = importlib.util.spec_from_file_location("stage2c_diagnostics", MODULE_PATH)
diag = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(diag)


def _agent(
    agent_id: int,
    role: str,
    location: str,
    *,
    symptomatic: bool = False,
) -> SimpleNamespace:
    infection = {}
    if symptomatic:
        infection = {"covid": {"illness": "SYMPTOMATIC", "symptom_severity": "mild"}}
    return SimpleNamespace(
        agent_id=agent_id,
        role=role,
        home_zone=f"Home_{role}_{agent_id}",
        current_location=location,
        infections=infection,
        is_symptomatic=symptomatic,
        symptom_severity="mild" if symptomatic else "",
    )


def _observe(ledger, agents: list[SimpleNamespace], epoch: int) -> None:
    sim = SimpleNamespace(
        clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
        engine=SimpleNamespace(agents=agents, _symptom_withdrawal=None),
    )
    ledger.observe(sim, SimpleNamespace(epoch=epoch))


def test_cabin_occupancy_buckets_separate_role_symptom_and_daypart() -> None:
    ledger = diag.CabinOccupancyLedger()
    p_sym = _agent(1, "passenger", "Home_passenger_1", symptomatic=True)
    p_well = _agent(2, "passenger", "Lido")
    c_sym = _agent(3, "crew", diag.ISOLATED_IN_QUARTERS, symptomatic=True)
    c_well = _agent(4, "crew", "Galley")
    # Day 10, 10:00: pre-quarantine daytime.
    _observe(ledger, [p_sym, p_well, c_sym, c_well], 10 * 24 + 10)

    rows = ledger.as_dict()["buckets"]
    assert rows["passenger_pre_quarantine_symptomatic_day"] == {
        "host_epochs": 1,
        "cabin_host_epochs": 1,
        "cabin_share": pytest.approx(1.0),
        "voluntary_cabin_host_epochs": 1,
        "voluntary_cabin_share": pytest.approx(1.0),
        "formal_quarantined_home_epochs": 0,
        "formal_quarantined_home_share": pytest.approx(0.0),
        "formal_isolated_epochs": 0,
        "formal_isolated_share": pytest.approx(0.0),
    }
    assert rows["crew_pre_quarantine_symptomatic_day"]["formal_isolated_share"] == pytest.approx(1.0)
    assert rows["crew_pre_quarantine_symptomatic_day"]["voluntary_cabin_share"] == pytest.approx(0.0)
    assert rows["passenger_pre_quarantine_non_symptomatic_day"]["cabin_share"] == pytest.approx(0.0)
    assert rows["crew_pre_quarantine_symptomatic_day"]["cabin_share"] == pytest.approx(1.0)
    assert rows["crew_pre_quarantine_non_symptomatic_day"]["cabin_share"] == pytest.approx(0.0)


def test_cabin_occupancy_ignores_transition_hours_and_post_quarantine_days() -> None:
    ledger = diag.CabinOccupancyLedger()
    agent = _agent(1, "passenger", "Home_passenger_1", symptomatic=True)
    _observe(ledger, [agent], 10 * 24 + 7)  # transition hour
    _observe(ledger, [agent], 31 * 24 + 10)  # after the frozen occupancy windows
    assert ledger.as_dict()["buckets"] == {}


def test_specimen_diagnostics_keep_channels_and_windows_separate() -> None:
    log = [
        {"day": 16, "positive": True, "retest": False,
         "ever_symptomatic_by_specimen": False,
         "currently_symptomatic_at_specimen": False},
        {"day": 23, "positive": True, "retest": True,
         "ever_symptomatic_by_specimen": True,
         "currently_symptomatic_at_specimen": False},
        {"day": 31, "positive": False, "retest": True,
         "ever_symptomatic_by_specimen": False,
         "currently_symptomatic_at_specimen": False},
        {"day": 34, "positive": True, "retest": True,
         "ever_symptomatic_by_specimen": False,
         "currently_symptomatic_at_specimen": True},
    ]
    t4 = diag.t4_block(log)
    assert t4["positive_specimens"] == 2
    assert t4["ever_symptomatic_by_specimen"]["asymptomatic_share"] == pytest.approx(0.5)
    assert t4["currently_symptomatic_at_specimen"]["asymptomatic_share"] == pytest.approx(1.0)

    churn = diag.retest_churn_block(log)
    assert churn["pre_wave"]["specimens"] == 3
    assert churn["pre_wave"]["retest_share"] == pytest.approx(2 / 3)
    assert churn["days_23_31"]["specimens"] == 2
    assert churn["days_23_31"]["retest_share"] == pytest.approx(1.0)


def test_non_soc_share_uses_capacity_counted_pre_wave_campaign_rows_only() -> None:
    schema = [
        "simulated_day", "channel", "wave", "tier", "indication", "host_id",
        "host_role", "infection_acquisition_day_or_uninfected",
        "days_since_infection_at_draw", "declared_assay_sensitivity_at_age",
        "assay_positive", "already_laboratory_confirmed",
        "prior_negative_specimen", "counted_in_published_capacity",
        "infection_status",
    ]

    def row(day, channel, tier, counted):
        return [
            day, channel, "", tier, "", 1, "passenger", "uninfected", None,
            None, False, False, False, counted, "uninfected",
        ]

    provenance = {
        "tuple_schema": schema,
        "specimens": [
            row(16, "campaign", "symptomatic_or_contact", True),
            row(17, "campaign", "crew", True),
            row(18, "campaign", "crew", False),
            row(34, "campaign", "crew", True),
            row(17, "passive", "crew", True),
        ],
    }
    block = diag.non_soc_share_block(provenance)
    assert block["pre_wave"]["specimens"] == 2
    assert block["pre_wave"]["non_soc"] == 1
    assert block["pre_wave"]["non_soc_share"] == pytest.approx(0.5)


def test_pre_day5_burn_counts_secondary_acquisitions_through_day4() -> None:
    block = diag.pre_day5_burn_block({"0": 2, "4": 3, "5": 7, "20": 8})
    assert block["acquisitions"] == 5
    assert block["share_of_voyage_acquisitions"] == pytest.approx(0.25)
