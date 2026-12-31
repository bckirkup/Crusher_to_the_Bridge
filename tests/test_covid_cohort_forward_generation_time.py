"""Analytic regression tests for the cohort-forward realized generation-time diagnostic."""

from __future__ import annotations

import copy
import math
from typing import Any

import pytest

from engines.sim_clock import SimClock
from picard_framework.analysis.generation_time import (
    aggregate_cohort_forward_generation_time,
    extract_cell_cohort_forward_generation_time,
    extract_cell_realized_generation_time,
)


def _synthetic_forward_cell() -> dict[str, Any]:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")

    def ep(day: float) -> int:
        return int(clock.epochs_for_days(day))

    tree = [
        # Imported seed cohort: three direct gen-1 edges.
        {"epoch": ep(4), "source_agent_id": 1, "target_agent_id": 2, "generation": 1, "superinfection": False},
        {"epoch": ep(6), "source_agent_id": 1, "target_agent_id": 3, "generation": 1, "superinfection": False},
        {"epoch": ep(10), "source_agent_id": 1, "target_agent_id": 10, "generation": 1, "superinfection": False},
        # D0-5 source cohort: agent 2 contributes two included edges and one censored edge.
        {"epoch": ep(9), "source_agent_id": 2, "target_agent_id": 4, "generation": 2, "superinfection": False},
        {"epoch": ep(20), "source_agent_id": 2, "target_agent_id": 6, "generation": 2, "superinfection": False},
        {"epoch": ep(26), "source_agent_id": 2, "target_agent_id": 7, "generation": 2, "superinfection": False},
        # D6-10 source cohort: agents 3 and 4 contribute; agent 10 is a zero-edge source.
        {"epoch": ep(13), "source_agent_id": 3, "target_agent_id": 5, "generation": 2, "superinfection": False},
        {"epoch": ep(11), "source_agent_id": 4, "target_agent_id": 8, "generation": 3, "superinfection": False},
        # A source infected after Day 10 is outside every declared cohort.
        {"epoch": ep(15), "source_agent_id": 8, "target_agent_id": 9, "generation": 4, "superinfection": False},
        # Superinfection rows never replace first-acquisition attribution.
        {"epoch": ep(12), "source_agent_id": 3, "target_agent_id": 4, "generation": 2, "superinfection": True},
    ]
    return {
        "seed_ring": {
            "seeded_hosts": [{"agent_id": 1, "infection_epoch": 0}],
            "seed_spec": {"infection_age_days": 0.0},
        },
        "passive_transmission_tree": copy.deepcopy(tree),
        "infection_truth": {
            "incubation_days_by_agent": {
                "1": 6.0,
                "2": 2.0,
                "3": 3.0,
                "4": 5.0,
                "10": 2.0,
            },
        },
    }


def test_cohort_forward_exact_windows_censoring_generations_and_zero_edge_sources() -> None:
    """Synthetic tree resolves the declared forward estimand exactly."""
    cell = _synthetic_forward_cell()
    fwd = extract_cell_cohort_forward_generation_time(cell, include_samples=True)

    assert fwd["schema"] == "crusher/cohort-forward-generation-time/v1"
    assert fwd["tree_present"] is True
    assert fwd["n_selected_sources"] == 5
    assert fwd["n_selected_edges"] == 7
    assert fwd["n_post_cutoff_edges_excluded"] == 1
    assert fwd["n_unselected_source_edges"] == 1
    assert fwd["n_unresolved_source_edges"] == 0
    assert fwd["overall"]["mean_days"] == pytest.approx(50.0 / 7.0)
    assert fwd["by_target_generation"]["gen_1"]["mean_days"] == pytest.approx(20.0 / 3.0)
    assert fwd["by_target_generation"]["gen_2_plus"]["mean_days"] == pytest.approx(30.0 / 4.0)

    imported = fwd["by_source_cohort"]["imported_seed"]
    assert imported["n_sources"] == 1
    assert imported["overall"]["mean_days"] == pytest.approx(20.0 / 3.0)

    d0 = fwd["by_source_cohort"]["d0_5"]
    assert d0["n_sources"] == 1
    assert d0["overall"]["mean_days"] == pytest.approx(10.5)
    assert d0["mean_secondary_edges_per_source"] == pytest.approx(2.0)
    assert d0["n_post_cutoff_edges_excluded"] == 1

    d6 = fwd["by_source_cohort"]["d6_10"]
    assert d6["n_sources"] == 3
    assert d6["n_sources_with_edges"] == 2
    assert d6["n_sources_with_zero_edges"] == 1
    assert d6["mean_secondary_edges_per_source"] == pytest.approx(2.0 / 3.0)
    assert d6["overall"]["mean_days"] == pytest.approx(4.5)

    assert len(fwd["samples_days"]["overall"]) == 7
    assert len(fwd["samples_days"]["by_source_cohort"]["d0_5"]) == 2


def test_cohort_forward_short_incubation_is_source_contributor_share() -> None:
    """inc < 3.5 d is attributed to the transmitting source, not the target."""
    fwd = extract_cell_cohort_forward_generation_time(_synthetic_forward_cell())

    overall = fwd["short_incubation_source"]
    assert overall["coverage"] == "complete"
    assert overall["n_short_incubation_source_edges"] == 3
    assert overall["contributor_share"] == pytest.approx(3.0 / 7.0)
    by_generation = fwd["short_incubation_source_by_target_generation"]
    assert by_generation["gen_1"]["contributor_share"] == pytest.approx(0.0)
    assert by_generation["gen_2_plus"]["contributor_share"] == pytest.approx(0.75)
    assert fwd["by_source_cohort"]["d0_5"]["short_incubation_source"]["contributor_share"] == pytest.approx(1.0)
    assert fwd["by_source_cohort"]["d6_10"]["short_incubation_source"]["contributor_share"] == pytest.approx(0.5)


def test_cohort_forward_missing_incubation_truth_is_explicitly_unavailable() -> None:
    """Archived cells without per-source incubation truth still yield GT but no invented share."""
    cell = _synthetic_forward_cell()
    del cell["infection_truth"]
    fwd = extract_cell_cohort_forward_generation_time(cell)

    assert fwd["overall"]["mean_days"] == pytest.approx(50.0 / 7.0)
    short = fwd["short_incubation_source"]
    assert short["coverage"] == "unavailable"
    assert short["contributor_share"] is None
    assert short["n_edges_missing_source_incubation"] == 7


def test_cohort_forward_aggregate_preserves_zero_source_denominators() -> None:
    """Aggregation pools edges but keeps zero-secondary source denominators visible."""
    cell_a = _synthetic_forward_cell()
    cell_b = _synthetic_forward_cell()
    agg = aggregate_cohort_forward_generation_time([cell_a, cell_b])

    assert agg["n_cells_with_tree"] == 2
    assert agg["n_selected_sources_total"] == 10
    assert agg["n_selected_edges_total"] == 14
    assert agg["mean_secondary_edges_per_source_pooled"] == pytest.approx(1.4)
    assert agg["overall"]["edge_weighted_mean_days"] == pytest.approx(50.0 / 7.0)
    d6 = agg["by_source_cohort"]["d6_10"]
    assert d6["n_sources_total"] == 6
    assert d6["n_sources_with_zero_edges_total"] == 2
    assert d6["mean_secondary_edges_per_source_pooled"] == pytest.approx(4.0 / 6.0)
    assert d6["overall"]["edge_weighted_mean_days"] == pytest.approx(4.5)


def test_cohort_forward_no_tree_and_backward_estimand_preserved() -> None:
    """Empty forward output is null-valued, while backward ADV-138 remains unchanged."""
    empty = extract_cell_cohort_forward_generation_time({})
    assert empty["tree_present"] is False
    assert empty["overall"]["n_edges"] == 0
    assert empty["overall"]["mean_days"] is None
    assert empty["short_incubation_source"]["coverage"] == "no_edges"

    backward = extract_cell_realized_generation_time(_synthetic_forward_cell(), max_day=15)
    assert backward["n_window_edges"] == 7
    assert backward["n_resolved_edges"] == 7
    assert backward["overall"]["mean_days"] == pytest.approx(38.0 / 7.0)
    assert backward["gen_1"]["mean_days"] == pytest.approx(20.0 / 3.0)
    assert backward["gen_2_plus"]["mean_days"] == pytest.approx(4.5)
    assert math.isfinite(float(backward["overall"]["mean_days"]))


def test_offline_extractor_preserves_backward_and_forward_side_by_side() -> None:
    """The offline extractor adds cohort-forward output without changing backward ADV-138."""
    from scripts.extract_realized_generation_time import summarize_cells

    cell = _synthetic_forward_cell()
    cell["arm_id"] = "arm_2_3_agnostic"
    cell["cell"] = {"theta": 2320.0, "arm_id": "arm_2_3_agnostic"}
    cell["seed_ring"]["aboard_window_acquisitions"] = 10
    summary = summarize_cells([cell], founders_only=True)

    assert summary["schema"] == "crusher/realized-generation-time-d0-15-with-cohort-forward/v1"
    assert summary["forward_follow_through_day"] == 25
    assert summary["short_incubation_threshold_days"] == pytest.approx(3.5)
    assert summary["overall"]["n_cells_with_tree"] == 1
    forward = summary["cohort_forward_generation_time"]
    assert forward["n_selected_edges_total"] == 7
    assert forward["overall"]["edge_weighted_mean_days"] == pytest.approx(50.0 / 7.0)
    assert forward["short_incubation_source"]["coverage"] == "complete"
    assert summary["by_arm_theta"][0]["cohort_forward_generation_time"]["n_selected_edges_total"] == 7

def test_cohort_forward_multi_episode_source_incubation_is_not_misattributed() -> None:
    """A surviving later-episode incubation value is censored for the first-infection estimand."""
    cell = _synthetic_forward_cell()
    truth = cell["infection_truth"]
    truth["episode_count_by_agent"] = {
        "1": 1,
        "2": 2,
        "3": 1,
        "4": 1,
        "10": 1,
    }
    fwd = extract_cell_cohort_forward_generation_time(cell)

    short = fwd["short_incubation_source"]
    assert short["coverage"] == "partial"
    assert short["n_edges_with_known_source_incubation"] == 5
    assert short["n_edges_missing_source_incubation"] == 2
    assert short["n_short_incubation_source_edges"] == 1
    assert short["contributor_share"] == pytest.approx(0.2)
    d0 = fwd["by_source_cohort"]["d0_5"]["short_incubation_source"]
    assert d0["coverage"] == "unavailable"
    assert d0["contributor_share"] is None


def test_cohort_forward_missing_episode_metadata_is_censored_when_census_is_present() -> None:
    """A present episode census makes missing per-host episode metadata unknown, not single-episode."""
    cell = _synthetic_forward_cell()
    truth = cell["infection_truth"]
    truth["episode_count_by_agent"] = {
        "1": 1,
        "2": 1,
        "4": 1,
        "10": 1,
    }
    fwd = extract_cell_cohort_forward_generation_time(cell)

    short = fwd["short_incubation_source"]
    assert short["coverage"] == "partial"
    assert short["n_edges_with_known_source_incubation"] == 6
    assert short["n_edges_missing_source_incubation"] == 1
    assert short["n_short_incubation_source_edges"] == 2
    assert short["contributor_share"] == pytest.approx(2.0 / 6.0)


def test_cohort_forward_follow_through_day_is_calendar_floor_inclusive() -> None:
    """A target acquired anywhere within calendar Day 25 is included; Day 26 is censored."""
    cell = {
        "seed_ring": {
            "seeded_hosts": [{"agent_id": 1, "infection_epoch": 0}],
            "seed_spec": {"infection_age_days": 0.0},
        },
        "passive_transmission_tree": [
            {"epoch": 4 * 24, "source_agent_id": 1, "target_agent_id": 2, "generation": 1, "superinfection": False},
            {"epoch": 25 * 24, "source_agent_id": 2, "target_agent_id": 3, "generation": 2, "superinfection": False},
            {"epoch": 26 * 24, "source_agent_id": 2, "target_agent_id": 4, "generation": 2, "superinfection": False},
        ],
    }
    fwd = extract_cell_cohort_forward_generation_time(cell)

    assert fwd["n_selected_edges"] == 2
    assert fwd["n_post_cutoff_edges_excluded"] == 1
    assert fwd["overall"]["mean_days"] == pytest.approx((4.0 + 21.0) / 2.0)
