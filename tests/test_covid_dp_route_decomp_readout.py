"""Coverage for the DP route-decomposition readout helpers."""

from tools.covid_dp_route_decomp_readout import (
    accumulate_rows,
    classify_infection,
    dominant_lifetime_route,
    pool_payloads,
    role_of,
    target_rows,
)


def _row(**overrides):
    row = {
        "agent_id": 10,
        "day": 20,
        "venue": "PC_D10_P_M",
        "unit": "PC_D10_P_M::cabin10",
        "lifetime_route": {"droplet": 2.0},
        "channel_dose_post": {"cabin_mate_ring": 1.0},
        "channel_shares": {"cabin_mate_ring": 1.0},
        "shedder_credit": {"11": 1.0},
    }
    row.update(overrides)
    return row


def test_role_order_and_dominant_route() -> None:
    assert role_of(2665) == "passenger"
    assert role_of(2666) == "crew"
    assert dominant_lifetime_route(
        _row(lifetime_route={"droplet:sars": 2.0, "hvac_airborne:sars": 3.0}),
    ) == "hvac_airborne"


def test_classification_precedence() -> None:
    assert classify_infection(_row()) == "cabinmate"
    assert classify_infection(_row(
        lifetime_route={"service_to_host": 1.0},
        shedder_credit={"11": 1.0},
    )) == "crew_mediated"
    assert classify_infection(_row(
        shedder_credit={"2666": 0.6, "11": 0.4},
    )) == "crew_mediated"
    assert classify_infection(_row(
        channel_dose_post={"hvac_airborne": 1.0},
        channel_shares={"hvac_airborne": 1.0},
    )) == "corridor_hvac_airborne"
    assert classify_infection(_row(
        channel_dose_post={"zone_pool": 1.0},
        channel_shares={"zone_pool": 1.0},
    )) == "corridor_hvac_airborne"
    assert classify_infection(_row(
        channel_dose_post={"contact": 1.0},
        channel_shares={"contact": 1.0},
    )) == "other_or_mixed"


def test_target_rows_filter_window_role_arm_and_theta() -> None:
    payload = {
        "cell": {"arm_id": "union_niid", "theta": 3160000.0},
        "onsets": [
            _row(agent_id=1, day=16),
            _row(agent_id=1, day=30),
            _row(agent_id=1, day=31),
            _row(agent_id=2666, day=20),
        ],
    }
    assert len(target_rows(payload)) == 2
    payload["cell"]["arm_id"] = "replay_baseline"
    assert target_rows(payload) == []


def test_accumulate_and_pool_counts_categories() -> None:
    rows = [
        _row(),
        _row(lifetime_route={"service_to_host": 1.0}),
    ]
    pooled = accumulate_rows(rows)
    assert pooled["target_passenger_infections"] == 2
    assert pooled["category_counts"]["cabinmate"] == 1
    assert pooled["category_counts"]["crew_mediated"] == 1

    payload = {
        "cell": {
            "arm_id": "union_niid",
            "theta": 3160000.0,
            "seed": 20200323,
        },
        "summary": {"mechanism": {"droplet_unattributed_onsets": 0}},
        "onsets": rows,
    }
    result = pool_payloads([payload])
    assert result["n_cells"] == 1
    assert result["target_passenger_infections_median"] == 2
    assert result["pooled"]["category_counts"]["crew_mediated"] == 1
    assert "ideal_single_swab_expected_capture" in result["pooled"]["capture_ceiling"]
