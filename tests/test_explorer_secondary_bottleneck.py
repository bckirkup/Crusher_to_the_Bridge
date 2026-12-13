from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from tools.noro_diag.explorer_secondary_bottleneck import (
    CarrierGateRecorder,
    archive_aggregate,
    archive_seed_row,
    paired_archive_rows,
    passenger_nonfood_onset_upper_bound,
)


def _archive_row(
    seed: int,
    *,
    routes: dict[str, int],
    aboard_passenger: int,
    aboard_crew: int,
) -> dict:
    return {
        "seed": seed,
        "run_id": f"run-{seed}",
        "engine_git_sha": "sha",
        "initial_infected_by_role": {"passenger": 0, "crew": 0},
        "initial_infected_total": 0,
        "boarding_composition": {"cleared": 1, "convalescent": 0},
        "final_infection_by_role": {"passenger": 0, "crew": 0},
        "onboard_acquisition_by_role": {"passenger": 0, "crew": 0},
        "onboard_acquisition_total": sum(routes.values()),
        "dominant_route_acquisitions_all_roles": routes,
        "food_acquisitions": routes.get("common_source_food", 0),
        "person_object_acquisitions": sum(
            routes.get(route, 0)
            for route in ("fomite", "caregiver", "emesis_aerosol", "direct_contact")
        ),
        "ever_ill_by_role": {"passenger": 0, "crew": 0},
        "reported_by_role": {"passenger": 0, "crew": 0},
        "clinical_cases_by_role": {"passenger": 0, "crew": 0},
        "unreported_clinical_by_role": {"passenger": 0, "crew": 0},
        "report_delay_epochs_by_role": {"passenger": [], "crew": []},
        "onsets_excluding_declared_by_role": {
            "passenger": aboard_passenger,
            "crew": aboard_crew,
        },
        "evaluable": aboard_passenger >= 20 and aboard_crew >= 5,
        "reported_cases_by_dominant_route": {"passenger": {}, "crew": {}},
        "reported_cases_by_channel": {"passenger": {}, "crew": {}},
        "protocols": {},
    }


def test_archive_aggregate_keeps_food_separate_from_person_object_routes() -> None:
    rows = [
        _archive_row(
            1,
            routes={"common_source_food": 7, "fomite": 2, "caregiver": 1},
            aboard_passenger=25,
            aboard_crew=6,
        ),
        _archive_row(
            2,
            routes={"fomite": 3, "emesis_aerosol": 1, "direct_contact": 1},
            aboard_passenger=2,
            aboard_crew=1,
        ),
    ]

    aggregate = archive_aggregate(rows)

    assert aggregate["route_acquisitions_all_roles"] == {
        "caregiver": 1,
        "common_source_food": 7,
        "direct_contact": 1,
        "emesis_aerosol": 1,
        "fomite": 5,
    }
    assert aggregate["food_zero_cells"] == 1
    assert aggregate["evaluable_seeds"] == [1]
    assert aggregate["person_object_positive_non_evaluable_cells"] == 1
    assert aggregate["person_object_non_evaluable_median"] == 5


def test_passenger_nonfood_onset_upper_bound_retains_all_non_food_reported_onsets() -> None:
    row = _archive_row(
        1,
        routes={"common_source_food": 30, "fomite": 2},
        aboard_passenger=25,
        aboard_crew=6,
    )
    row["reported_cases_by_dominant_route"]["passenger"] = {
        "common_source_food": 12,
        "imported": 3,
        "fomite": 1,
        "emesis_aerosol": 2,
    }
    row["unreported_clinical_by_role"]["passenger"] = 7

    assert passenger_nonfood_onset_upper_bound(row) == 13


def test_passenger_nonfood_onset_upper_bound_retains_non_sick_call_detections() -> None:
    """Wearable/non-sick-call line-list cases must not be dropped from the bound."""
    row = _archive_row(
        8164,
        routes={"common_source_food": 68, "fomite": 20, "caregiver": 15},
        aboard_passenger=49,
        aboard_crew=5,
    )
    row["clinical_cases_by_role"]["passenger"] = 54
    row["unreported_clinical_by_role"]["passenger"] = 10
    row["reported_cases_by_dominant_route"]["passenger"] = {
        "common_source_food": 27,
        "imported": 4,
        "fomite": 4,
    }

    # 49 scored passenger onsets minus 27 sick-call food reports = 22, retaining
    # the 9 non-sick-call (e.g., wearable) line-list detections that have a
    # populated report_epoch without appearing in reported_cases_by_dominant_route.
    assert passenger_nonfood_onset_upper_bound(row) == 22

    # Graded sensitivity: moving reported food count changes the bound 1-for-1,
    # while zero reported food returns the full scored onset count.
    bounds = []
    for food_rep in (0, 10, 27, 49):
        row["reported_cases_by_dominant_route"]["passenger"]["common_source_food"] = food_rep
        bounds.append(passenger_nonfood_onset_upper_bound(row))
    assert bounds == [49, 39, 22, 0]


def test_archive_aggregate_reports_evaluable_nonfood_upper_bounds() -> None:
    row = _archive_row(
        1,
        routes={"common_source_food": 30},
        aboard_passenger=25,
        aboard_crew=6,
    )
    row["reported_cases_by_dominant_route"]["passenger"] = {
        "common_source_food": 12,
        "imported": 3,
        "fomite": 1,
    }
    row["unreported_clinical_by_role"]["passenger"] = 7

    aggregate = archive_aggregate([row])

    # 25 scored onsets - 12 food reports = 13 (retains the 2 non-sick-call cases).
    assert aggregate["evaluable_passenger_nonfood_onset_upper_bounds"] == {"1": 13}
    assert aggregate["evaluable_passenger_nonfood_onset_upper_bound_max"] == 13


def test_committed_archive_cascade_matches_population_consistent_upper_bounds() -> None:
    artifact_dir = (
        Path(__file__).resolve().parents[1]
        / "telemetry_buffer"
        / "explorer_secondary_bottleneck"
    )
    payload = json.loads((artifact_dir / "archive_cascade.json").read_text(encoding="utf-8"))
    synthesis = json.loads((artifact_dir / "probe_synthesis.json").read_text(encoding="utf-8"))

    for section in ("post", "pre"):
        recomputed = archive_aggregate(payload[section]["seeds"])
        assert payload[section]["aggregate"] == recomputed
        assert synthesis["archive"][section]["aggregate"] == recomputed

    post_bounds = payload["post"]["aggregate"]["evaluable_passenger_nonfood_onset_upper_bounds"]
    assert post_bounds == {
        "8152": 12,
        "8164": 22,
        "8165": 14,
        "8175": 20,
        "8181": 13,
    }
    assert payload["post"]["aggregate"]["evaluable_passenger_nonfood_onset_upper_bound_max"] == 22


def test_paired_rows_are_seed_label_transitions_not_crn_pairs() -> None:
    pre = [
        _archive_row(1, routes={}, aboard_passenger=25, aboard_crew=5),
        _archive_row(2, routes={}, aboard_passenger=0, aboard_crew=0),
    ]
    post = [
        _archive_row(1, routes={}, aboard_passenger=25, aboard_crew=5),
        _archive_row(2, routes={}, aboard_passenger=20, aboard_crew=5),
    ]

    paired = paired_archive_rows(pre, post)

    assert paired["paired_seed_labels"] == 2
    assert paired["evaluable_transitions"] == {
        "both_evaluable": 1,
        "post_only_evaluable": 1,
    }
    assert "matched seed labels" in paired["pairing_limitation"]


def test_archive_seed_row_reads_compact_zip_shape(tmp_path: Path) -> None:
    summary = {
        "seed": 42,
        "run_id": "run-42",
        "engine_git_sha": "sha",
        "introduction": {
            "initiation_manifest": {
                "seeds": [{"seeded": 5}],
                "boarding": {
                    "norwalk_gi": {
                        "drawn_by_role": {"passenger": 1, "crew": 2},
                        "composition": {"cleared": 1},
                    },
                },
            },
        },
        "initially_infected_agent_ids": list(range(8)),
        "summary": {
            "cumulative_ever_infected_passenger": 10,
            "cumulative_ever_infected_crew": 4,
            "cumulative_ever_ill_passenger": 3,
            "cumulative_ever_ill_crew": 2,
            "cumulative_reported_cases_passenger": 2,
            "cumulative_reported_cases_crew": 2,
            "infections_by_dominant_route": {"fomite": 2},
            "reported_cases_by_dominant_route": {"passenger": {}, "crew": {}},
            "reported_cases_by_channel": {"passenger": {}, "crew": {}},
        },
        "onsets_by_day": {
            "excluding_declared_seeds": {
                "passenger": [1],
                "crew": [1],
            },
        },
    }
    line_list = {
        "clinical_cases": [
            {
                "person_id": "1",
                "crew": False,
                "onset_epoch": 2,
                "report_epoch": 5,
            },
        ],
    }
    zip_path = tmp_path / "run-42.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("summary.json", json.dumps(summary))
        archive.writestr("sentinel_line_list.json", json.dumps(line_list))

    row = archive_seed_row(zip_path)

    assert row["seed"] == 42
    assert row["initial_infected_by_role"] == {"passenger": 6, "crew": 2}
    assert row["onboard_acquisition_by_role"] == {"passenger": 4, "crew": 2}
    assert row["person_object_acquisitions"] == 2
    assert row["food_acquisitions"] == 0
    assert row["report_delay_epochs_by_role"]["passenger"] == [3]


def test_carrier_gate_records_only_loaded_non_shedding_non_donors() -> None:
    class Agent:
        def __init__(self, agent_id: int, load: float) -> None:
            self.agent_id = agent_id
            self.hand_load_by_pathogen = {"norwalk_gi": load}

    recorder = CarrierGateRecorder("norwalk_gi")
    admitted_agent = Agent(1, 10.0)
    carrier = Agent(2, 10.0)
    shedding_non_donor = Agent(3, 10.0)
    clean = Agent(4, 0.0)
    agents = [admitted_agent, carrier, shedding_non_donor, clean]

    recorder._record(
        "direct_hand_donor",
        agents,
        [(admitted_agent, 1.0)],
        shedding_ids={1, 3},
    )

    row = recorder.as_dict()["direct_hand_donor"]
    assert row["excluded_encounters"] == 1
    assert row["unique_agent_ids"] == [2]
    assert row["excluded_load_gec"] == pytest.approx(10.0)
    assert row["max_load_gec"] == pytest.approx(10.0)


def test_probe_synthesis_extracts_hazard_routes_and_carrier_gate(tmp_path: Path) -> None:
    import gzip

    from tools.noro_diag.explorer_secondary_bottleneck import probe_synthesis

    probe = {
        "seed": 8182,
        "run_id": "run-8182",
        "engine_git_sha": "sha",
        "reconciliation": {
            "sum_evaluated_hazard": 0.25,
            "sum_credited_scaled_gec": 10.0,
            "sum_dose_read_at_challenge_gec": 10.0,
            "sum_effective_dose_evaluated_gec": 9.0,
        },
        "joint": {
            "hosts_credited_any_dose": 2,
            "hosts_with_evaluated_challenge": 2,
            "hosts_credited_but_never_evaluated": 0,
            "challenge_exit_reasons": {"evaluated": 4},
        },
        "naive_hazard": {"naive_hazard_engine_frailty_hosts": 0.2},
        "transmission": {
            "route_attribution": {
                "recomputed": {
                    "infections_by_dominant_route": {"fomite": 1},
                },
            },
        },
        "acquisition_outcomes": [
            {
                "agent_id": 7,
                "epoch": 3,
                "dominant_route": "fomite",
                "role": "passenger",
                "became_clinical": True,
                "report_epoch": 8,
            },
        ],
        "carrier_gate": {
            "direct_hand_donor": {"excluded_encounters": 2, "unique_agents": 1},
        },
        "common_source": {"telemetry": {}, "object_log": [], "event_log": []},
        "archive_shape": {},
    }
    path = tmp_path / "explorer_bottleneck_seed8182.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(probe, handle)

    synthesis = probe_synthesis(path)

    assert synthesis["seed"] == 8182
    assert synthesis["hazard"]["sum_evaluated_hazard"] == pytest.approx(0.25)
    assert synthesis["hazard"]["observed_onboard_acquisitions"] == 1
    assert synthesis["hazard"]["poisson_zero_probability_from_summed_hazard"] == pytest.approx(
        0.7788007830714049,
    )
    assert synthesis["clinical_conversion"]["acquisitions_by_route_role"] == {
        "fomite|passenger": 1,
    }
    assert synthesis["clinical_conversion"]["clinical_fraction"] == pytest.approx(1.0)
    assert synthesis["route_epochs"]["fomite"]["first_epoch"] == 3
    assert synthesis["carrier_gate"]["direct_hand_donor"]["excluded_encounters"] == 2
