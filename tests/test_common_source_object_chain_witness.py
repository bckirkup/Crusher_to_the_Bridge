"""FOOD-3 object-chain counters and receipt-planner witness contracts."""

from __future__ import annotations

from engines.transmission_core import ContactTracingMatrix
from picard_framework.analysis.norovirus_a3_food import compute_food3_telemetry
from tests.test_common_source_events import PATHOGEN, _core, _diner
from tests.test_common_source_lot_objects import _object_cfg, _step_objects


def test_object_mint_and_exposure_counters_complete_the_chain() -> None:
    agents = [_diner(i) for i in range(1, 40)]
    core = _core(cfg_cs=_object_cfg())
    _events, exposures, _objects, _doses = _step_objects(core, agents)
    telemetry = core.common_source_telemetry
    assert telemetry["objects_provisioned_lot"] == 1
    assert telemetry["objects_minted"] == (
        telemetry["objects_provisioned_lot"]
        + telemetry["objects_ill_handler"]
        + telemetry["objects_ill_diner"]
    )
    assert telemetry["exposures"] == len(exposures)
    assert telemetry["exposures"] == telemetry["takers_served"]
    assert telemetry["exposures"] > 0
    food3 = compute_food3_telemetry(telemetry, {}, {"clinical_cases": []})
    assert food3["objects_minted"] == telemetry["objects_minted"]
    assert food3["objects_provisioned_lot"] == telemetry["objects_provisioned_lot"]
    assert food3["exposures"] == telemetry["exposures"]
    assert food3["infections"] == telemetry["infections"]


def test_receipt_planner_witness_records_positive_execution_compactly() -> None:
    core = _core(cfg_cs=_object_cfg())
    _step_objects(core, [_diner(i) for i in range(1, 40)])
    witness = core.common_source_receipt_planner_witness[PATHOGEN]
    assert witness["planner_executed"] is True
    assert witness["lot_layer_mode"] == "single_line_receipt"
    assert witness["rng_stream_key"] == "0xf00d"
    assert witness["n_receipts"] == 7
    assert witness["n_positive_receipts"] == 1
    assert witness["n_negative_receipts"] == 6
    assert witness["positive_item_lines"] == ["shellfish"]
    assert witness["first_canonical_positive_item_line"] == "shellfish"
    assert witness["n_lots_realized"] == 1
    for key in (
        "receipt_rows_sha256",
        "positive_receipt_rows_sha256",
        "negative_receipt_rows_sha256",
        "planner_draws_sha256",
    ):
        assert len(witness[key]) == 64
    assert witness["positive_receipt_rows_sha256"] != witness["negative_receipt_rows_sha256"]
    assert all(
        "contamination_draw_uniform" in row
        for row in core._cs_receipt_log
    )


def test_receipt_planner_witness_directly_witnesses_a_null_plan() -> None:
    cfg = _object_cfg(provisioned_source={
        "lot_layer_mode": "single_line_receipt",
        "q_source_by_item_line": {
            "shellfish": {"prevalence": 0.0, "implicated_share": 1.0},
        },
    })
    core = _core(cfg_cs=cfg)
    events, exposures, objects, _doses = _step_objects(
        core,
        [_diner(i) for i in range(1, 40)],
    )
    assert events == []
    assert exposures == []
    assert objects == []
    witness = core.common_source_receipt_planner_witness[PATHOGEN]
    assert witness["planner_executed"] is True
    assert witness["n_receipts"] == 7
    assert witness["n_positive_receipts"] == 0
    assert witness["n_negative_receipts"] == 7
    assert witness["positive_item_lines"] == []
    assert witness["first_canonical_positive_item_line"] is None
    assert witness["n_lots_realized"] == 0
    assert len(witness["negative_receipt_rows_sha256"]) == 64
    assert core.common_source_telemetry["objects_minted"] == 0
    assert core.common_source_telemetry["exposures"] == 0
    assert core.common_source_telemetry["infections"] == 0


def test_food3_infection_counter_counts_only_new_common_source_infections() -> None:
    core = _core(cfg_cs=_object_cfg())
    agent = _diner(1)
    matrix = ContactTracingMatrix(epoch=0)
    events = []
    core._record_infection_with_passive_tree(
        0,
        agent,
        PATHOGEN,
        1.0,
        False,
        "",
        None,
        {"common_source_food": 1.0},
        1.0,
        {"common_source_food": 1.0},
        matrix,
        events,
    )
    assert core.common_source_telemetry["infections"] == 1
    food3 = compute_food3_telemetry(
        core.common_source_telemetry,
        {},
        {"clinical_cases": []},
    )
    assert food3["infections"] == 1

    core._record_infection_with_passive_tree(
        1,
        agent,
        PATHOGEN,
        1.0,
        True,
        "",
        None,
        {"common_source_food": 1.0},
        1.0,
        {"common_source_food": 1.0},
        matrix,
        events,
    )
    assert core.common_source_telemetry["infections"] == 1

    core._record_infection_with_passive_tree(
        2,
        agent,
        PATHOGEN,
        1.0,
        False,
        "",
        None,
        {"food": 1.0},
        0.0,
        {"food": 1.0},
        matrix,
        events,
    )
    assert core.common_source_telemetry["infections"] == 1
