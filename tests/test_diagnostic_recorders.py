"""Synthetic checks for observation counts and archive joins."""

from types import SimpleNamespace
from unittest.mock import Mock, create_autospec

from tools.diag import noro_common_source_eligibility_trace as trace
from tools.noro_diag import hand_cascade_witness as witness
from tools.noro_diag import meal_secondary_probe, per_host_dose_challenge, secondary_chain_probe


def test_flow_witness_accepts_both_call_styles_and_forwards_once():
    original = create_autospec(witness.tc.TransmissionCore._apply_contamination_flow)

    class TestCore(witness.tc.TransmissionCore):
        _apply_contamination_flow = original

    rec = per_host_dose_challenge.Recorder(pathogen_id="test", current_pathogen="test")
    per_host_dose_challenge._wrap_fomite(TestCore, rec)
    result = SimpleNamespace(mouth_dose={1: 0.5}, pickup_mass={1: 2.0})
    core = object()
    prefix = (core, "test", {}, None, {}, None, None)
    surface = {"a": 3.0}
    TestCore._apply_contamination_flow(*prefix, result, {}, {}, {}, surface, {}, {})
    original.assert_called_once_with(*prefix, result, {}, {}, {}, surface, {}, {})
    measured = dict(rec.fomite)
    assert measured["deliver_calls"] == 1
    assert measured["surface_mass_offered_gec"] == 3.0
    assert measured["flow_mouth_dose_gec"] == 0.5
    rec.fomite.clear()
    TestCore._apply_contamination_flow(
        *prefix, result=result, agents_by_id={}, primary_unit={}, primary_food_zone={},
        surface0=surface, food0={}, food_zone_occupants={},
    )
    assert original.call_count == 2
    assert rec.fomite == measured


def test_carrier_witness_counts_distinct_candidates_and_preserves_returns(monkeypatch):
    carrier = SimpleNamespace(agent_id=1, hand_load_by_pathogen={"test": 4.0})
    other = SimpleNamespace(agent_id=2)
    candidates = [(carrier, 0), (other, 1), (carrier, 0)]
    deposits = [(carrier, 1.0), (other, 2.0), (carrier, 0.5)]
    original = Mock(return_value=deposits)
    monkeypatch.setattr(witness.tc.TransmissionCore, "_shedder_surface_deposits", original)
    rec = witness.CascadeRecorder("test")
    surface = rec.wrappers()["_shedder_surface_deposits"]
    core = object()
    assert surface(core, "zone", candidates, 0, "other", {}) is deposits
    assert rec.surface_carrier_candidates == 0
    assert surface(core, "zone", candidates, 1, "test", {}) is deposits
    assert original.call_count == 2
    original.assert_called_with(core, "zone", candidates, 1, "test", {})
    assert rec.surface_carrier_candidates == 1
    assert rec.surface_carrier_hand_gec == 4.0
    assert rec.surface_deposit_gec == 1.5
    assert rec.surface_deposit_calls == 2


def test_repeated_eligibility_calls_keep_one_host_and_first_example(monkeypatch):
    original = Mock(return_value=("station", True))
    monkeypatch.setattr(trace.TransmissionCore, "_cs_span_eligibility", original)
    rec = trace._new_recorder()
    span = trace._span_wrapper(rec)
    core = SimpleNamespace(
        _cs_venue_self_serve=Mock(return_value=True),
        _quarantined_ids=set(),
        _cabin_confinement_active=Mock(return_value=False),
        _cs_source_eligible=Mock(return_value=True),
    )
    agent = SimpleNamespace(
        agent_id=5, role="test", work_zone=None, dining_zone="station",
        is_infected_with=Mock(return_value=True),
        get_pathogen_shedding=Mock(return_value=1),
    )
    for epoch in (3, 4):
        assert span(core, agent, "test", epoch, trace.PID, {}) == original.return_value
    assert span(core, agent, "test", 5, "other", {}) == original.return_value
    bucket = rec["span"]["test"]
    assert original.call_count == 3
    assert bucket["calls"] == 2
    assert sum(bucket["combos"].values()) == bucket["calls"]
    assert bucket["ever_eligible_ids"] == {5}
    assert bucket["ever_both_structural_shedding_ids"] == {5}
    assert bucket["examples"]["eligible"]["epoch"] == 3


def test_archive_join_includes_endpoints_and_preserves_unmatched_rows():
    path = secondary_chain_probe.CS_PATHWAY
    rows = [
        {"agent_id": 1, "epoch": epoch, "dominant_pathway": path}
        for epoch in (6, 3, 5, 2)
    ]
    event = {
        "event_id": 17, "object_id": "a", "source_kind": "provisioned_lot",
        "start_epoch": 3, "end_epoch": 5, "taker_ids": [1],
    }
    summary = secondary_chain_probe.summarise_secondary_chain({
        "acquisitions": rows,
        "common_source": {"events": [event], "objects": [{"object_id": "a", "end_reason": "test"}]},
    })
    detail = summary["acquisitions_detail"]
    assert [row["cs_match"] for row in detail] == ["none", "window", "window", "none"]
    assert detail[1]["cs_object_end_reason"] == "test"
    assert summary["cs_acq_unmatched"] == 2
    assert sum(summary["cs_acq_kind_counts"].values()) == len(rows)
    assert summary["cs_acq_source_class_counts"] == {"supply_chain": 2}
    indexed, first = meal_secondary_probe._index_acquisitions(rows)
    assert first == {1: 2}
    assert len(indexed) == len(rows)
