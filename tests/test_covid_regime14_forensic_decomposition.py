from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest

from campaigns.covid.regime14_clean_air_bridge_v1 import forensic_decomposition as fd


def _artifact(block: str, seed: int, theta: int, prefix: str) -> dict:
    return {
        "block_id": block,
        "biology_seed": seed,
        "cell": {"block_id": block, "theta": theta, "biology_seed": seed, "seed": seed},
        "aboard_total": 100,
        "infections_before_quarantine": 20 if theta == 1944 else 30,
        "infections_total": 40,
        "attack_rate": 0.4,
        "before_share": 0.2 + (theta - 1944) / 10000.0,
        "during_passenger": 140.0 + (theta - 1944) / 20.0,
        "lab_confirmed_total": 10,
        "cumulative_ever_infected": 41,
        "role_stratified_day31": {
            "passenger": {"t4_asymptomatic_share": 0.4},
            "crew": {"t4_asymptomatic_share": 0.5},
        },
        "first_onset_day": 10.0,
        "acquisition_curve": {"total_by_day": {str(day): 2 if day < 10 else 0 for day in range(16)}},
        "transmission_tree": [
            {"epoch": 24, "dominant_pathway": f"{prefix}:x", "zone": "C1"},
            {"epoch": 48, "dominant_pathway": "hvac_airborne", "zone": "r"},
            {"epoch": 384, "dominant_pathway": "droplet", "zone": "C3"},
        ],
        "funnel_hosts": {},
        "realized_generation_time_d0_15": {
            "overall": {"n_edges": 2, "mean_days": 5.0, "median_days": 5.0},
            "gen_1": {"n_edges": 1, "mean_days": 5.0, "median_days": 5.0},
        },
        "cohort_forward_generation_time": {
            "by_source_cohort": {
                "d0_5": {"overall": {"n_edges": 1, "mean_days": 4.0, "median_days": 4.0}, "n_sources": 1},
                "d6_10": {"overall": {"n_edges": 1, "mean_days": 6.0, "median_days": 6.0}, "n_sources": 1},
            },
            "by_target_generation": {"gen_1": {"n_edges": 1, "mean_days": 5.0, "median_days": 5.0}},
        },
        "campaign_specimen_log": [],
        "info_suppression": {"self_isolated_count": 0},
        "seed_ring": {
            "aboard_window_acquisitions": 10,
            "yield_per_seeded_host": 10.0,
            "aboard_window_by_route": {"droplet": 5, "hvac_airborne": 5},
        },
        "arm_controls": {"pcr_sensitivity_mode": "puhach", "puhach_viable_exponent": 2.86},
        "delivery": {"room_air_removal": "clean_air", "pathogen_pool_transport": True},
        "emission_shape": {"shape": "test", "notes": "metadata only"},
        "dose_response_resolved": {"theta": theta, "susceptibility_scale": float(theta)},
        "execution_provenance": {
            "engine_git_sha": "engine",
            "runtime_tree_sha256": "runtime",
            "campaign_image_digest": "image",
            "design_sha256": "design",
        },
    }


def _write_cell(root: Path, block: str, seed: int, theta: int, prefix: str) -> Path:
    path = root / block / f"cell_{block}_{seed}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_artifact(block, seed, theta, prefix)), encoding="utf-8")
    return path


def _static_inputs(tmp_path: Path) -> dict[str, Path]:
    layout13 = tmp_path / "layout13.json"
    layout14 = tmp_path / "layout14.json"
    air13 = tmp_path / "air13.json"
    air14 = tmp_path / "air14.json"
    layout13.write_text(json.dumps({"zones": [{"id": "wc", "zone_function": "sanitary_crew", "description": "1 water closet"}]}), encoding="utf-8")
    layout14.write_text(json.dumps({"zones": [{"id": "wc", "zone_function": "sanitary_crew", "description": "2 water closets"}]}), encoding="utf-8")
    air = {"hvac_duty": 0.5, "oa_fraction": 0.2, "hvac_zones": [{"id": "z", "rooms": ["r"], "ach": 6.0, "hvac_duty": 0.5, "oa_fraction": 0.2}]}
    air13.write_text(json.dumps(air), encoding="utf-8")
    air14.write_text(json.dumps(air), encoding="utf-8")
    return {"layout13": layout13, "layout14": layout14, "air13": air13, "air14": air14}


def test_quantile_rows_accepts_single_pass_iterables() -> None:
    out = fd.quantile_rows(float(value) for value in range(10))
    assert out["n"] == 10
    assert out["p25"] is not None
    assert out["p75"] is not None
    assert out["p90"] is not None


def test_route_normalization_and_pre_day16_contract() -> None:
    payload = _artifact("b", 1, 1, "droplet")
    payload["transmission_tree"].insert(0, {"epoch": 0, "dominant_pathway": "droplet", "zone": "C0"})
    row = fd.pre_day16_route_payload(payload)
    assert row["counts"]["droplet"] == 2
    assert row["counts"]["hvac_airborne"] == 1
    assert row["total"] == 3
    assert row["day_route_counts"]["0"]["droplet"] == 1
    assert row["day_route_counts"]["1"]["droplet"] == 1
    assert row["day_route_counts"]["2"]["hvac_airborne"] == 1
    assert row["day_route_counts"]["15"]["hvac_airborne"] == 0


def test_instantaneous_residence_factor_contract() -> None:
    assert fd.instantaneous_residence_factor(0.0) == 1.0
    assert fd.instantaneous_residence_factor(3.0) == pytest.approx((1.0 - math.exp(-3.0)) / 3.0)


def test_branch_rates_clean_air_and_dedicated_exhaust() -> None:
    airflow = {
        "hvac_zones": [
            {"id": "mixed", "rooms": ["a"], "ach": 6.0, "hvac_duty": 0.5, "oa_fraction": 0.2, "filter_efficiency": 0.0},
            {"id": "exhaust", "rooms": ["b"], "ach": 10.0, "hvac_duty": 0.0, "oa_fraction": 1.0},
        ]
    }
    rates = fd.branch_rates(airflow)
    assert rates["a"]["legacy_full_flow_rate_ach"] == 3.0
    assert rates["a"]["adv151_clean_air_rate_ach"] == pytest.approx(0.6)
    assert rates["b"]["legacy_full_flow_rate_ach"] == 10.0
    assert rates["b"]["adv151_clean_air_rate_ach"] == 10.0


def test_branch_rates_use_archived_filter_efficiency_default() -> None:
    airflow = {
        "hvac_duty": 0.5,
        "oa_fraction": 0.2,
        "hvac_zones": [{"id": "z", "rooms": ["r"], "ach": 6.0}],
    }
    rates = fd.branch_rates(airflow)
    assert rates["r"]["filter_efficiency"] == pytest.approx(0.25)
    assert rates["r"]["adv151_clean_air_rate_ach"] == pytest.approx(1.2)


def test_edge_weighted_hvac_residence_envelope() -> None:
    cohort = {
        "pre_day16_routes": {
            "pooled_hvac_zone_counts": {
                "GrandPlaza": 3,
                "OpenAirCinema": 1,
                "PC_D9_P_M": 1,
            }
        }
    }
    out = fd.edge_weighted_hvac_residence_envelope(
        cohort,
        {"GrandPlaza": 2.0, "PC_D9_P_M": 1.5},
        {"OpenAirCinema"},
    )
    assert out["non_cabin_exact_edge_weighted_mean"] == pytest.approx(1.75)
    assert out["all_edges_if_cabin_hvac_only_mean"] == pytest.approx(1.7)
    assert out["all_edges_if_cabin_unchanged_mean"] == pytest.approx(1.6)
    assert out["cabin_edge_share"] == pytest.approx(0.2)


def test_edge_weighted_hvac_residence_envelope_rejects_unjustified_unmapped_zone() -> None:
    cohort = {"pre_day16_routes": {"pooled_hvac_zone_counts": {"UnmappedRoom": 1}}}
    with pytest.raises(ValueError, match="UnmappedRoom"):
        fd.edge_weighted_hvac_residence_envelope(cohort, {}, set())


def test_static_input_pin_mismatch_is_reported(tmp_path: Path) -> None:
    paths = {}
    for label in fd.STATIC_INPUT_SHA256:
        path = tmp_path / f"{label}.json"
        path.write_text("{}", encoding="utf-8")
        paths[label] = path
    verified = fd.verify_static_input_pins(paths, enforce=True)
    assert verified["valid"] is False
    assert sorted(verified["mismatches"]) == sorted(fd.STATIC_INPUT_SHA256)


def test_duplicate_input_rows_are_detected_fail_closed() -> None:
    rows = [
        {"regime": "r13", "relative_key": "block/cell.json"},
        {"regime": "r13", "relative_key": "block/cell.json"},
        {"regime": "r14", "relative_key": "block/cell.json"},
    ]
    assert fd.duplicate_input_row_keys(rows) == ["r13:block/cell.json"]


def test_seed_ring_per_founder_means_exclude_nonfounders() -> None:
    rows = [
        {
            "founder": True,
            "seed_ring": {
                "aboard_window_acquisitions": 10,
                "routes": {"hvac_airborne": 8, "droplet": 2},
            },
        },
        {
            "founder": False,
            "seed_ring": {
                "aboard_window_acquisitions": 2,
                "routes": {"hvac_airborne": 1, "droplet": 1},
            },
        },
        {"founder": True, "seed_ring": {}},
    ]
    out = fd.summarize_seed_ring(rows)
    assert out["per_founder_mean_routes"]["hvac_airborne"] == 8.0
    assert out["per_input_cell_mean_routes"]["hvac_airborne"] == 4.5


def test_unrounded_ratio_preserves_intermediate_precision() -> None:
    assert fd.unrounded_ratio(1, 3) == pytest.approx(1.0 / 3.0)
    assert fd.unrounded_ratio(None, 3) is None
    assert fd.unrounded_ratio(1, 0) is None


def test_tail_target_theta_uses_unrounded_exact_fraction() -> None:
    low = 1.0 / 7.0
    mid = 4.0 / 7.0
    expected = 1944.0 + ((0.2 - low) / (mid - low)) * (2320.0 - 1944.0)
    assert fd.tail_target_theta(low, mid) == pytest.approx(expected)
    assert fd.tail_target_theta(low, low) is None


def test_saturation_tail_probability_keeps_exact_internal_value() -> None:
    rows = [
        {"founder": True, "pre_day16_attack_rate": 0.3 if idx < 2 else 0.1}
        for idx in range(7)
    ]
    rows.append({"founder": True, "pre_day16_attack_rate": None})
    out = fd.sat_summary(rows)
    assert out["founder_gt_025_prob_exact"] == pytest.approx(2.0 / 7.0)
    assert out["founder_gt_025_prob"] == pytest.approx(round(2.0 / 7.0, 6))


def test_t4_three_way_shares_mece() -> None:
    tally = {
        "swabs": 10,
        "positives": 4,
        "currently_symptomatic": 1,
        "t4_numerator": 4,
        "subclinical": 1,
        "presymptomatic": 1,
        "true_asymptomatic": 1,
        "post_symptomatic_resolved": 1,
    }
    out = fd.finalize_role_tally([tally])
    assert out["operational_t4_pooled"] == 1.0
    assert out["numerator_share_sum"] == 1.0
    assert sum(out["numerator_share_of_t4_pooled"].values()) == 1.0


def _run_end_to_end(tmp_path: Path) -> tuple[Path, Path, Path]:
    r14 = tmp_path / "r14"
    r13a = tmp_path / "r13a"
    r13b = tmp_path / "r13b"
    r14_path = _write_cell(r14, "clean_air_end34_disembark_t2130", fd.OPERATIONAL_SEED, 2130, "droplet")
    r13a_path = _write_cell(r13a, "clinical_only_end34_disembark_t1944", 2, 1944, "droplet")
    r13b_path = _write_cell(r13b, "clinical_only_end34_disembark_t2320", 3, 2320, "droplet")
    census = {
        "object_count": 1,
        "objects": [{
            "relative_key": "/".join(r14_path.parts[-2:]),
            "size_bytes": r14_path.stat().st_size,
            "metadata": {
                "engine_git_sha": "engine",
                "runtime_tree_sha256": "runtime",
                "image_digest": "image",
                "design_sha256": "design",
            },
        }],
    }
    lineage = {
        "pins": {"engine_git_sha": "engine", "engine_tree_sha256": "runtime", "image_digest": "image"},
        "artifacts": [
            {
                "block": "clinical_only_end34_disembark_t1944",
                "s3_key": "x/" + "/".join(r13a_path.parts[-2:]),
                "sha256": hashlib.sha256(r13a_path.read_bytes()).hexdigest(),
            },
            {
                "block": "clinical_only_end34_disembark_t2320",
                "s3_key": "x/" + "/".join(r13b_path.parts[-2:]),
                "sha256": hashlib.sha256(r13b_path.read_bytes()).hexdigest(),
            },
        ],
    }
    census_path = tmp_path / "census.json"
    lineage_path = tmp_path / "lineage.json"
    census_path.write_text(json.dumps(census), encoding="utf-8")
    lineage_path.write_text(json.dumps(lineage), encoding="utf-8")
    static = _static_inputs(tmp_path)
    out_json = tmp_path / "out.json"
    out_md = tmp_path / "out.md"
    handoff = tmp_path / "handoff.md"
    argv = [
        "--r14-dir", str(r14),
        "--r13-t1944-dir", str(r13a),
        "--r13-t2320-dir", str(r13b),
        "--r14-census", str(census_path),
        "--r13-lineage", str(lineage_path),
        "--r13-spatial-layout", str(static["layout13"]),
        "--r14-spatial-layout", str(static["layout14"]),
        "--r13-airflow", str(static["air13"]),
        "--r14-airflow", str(static["air14"]),
        "--out-json", str(out_json),
        "--out-md", str(out_md),
        "--handoff-out", str(handoff),
        "--workers", "1",
        "--allow-unpinned-static-inputs",
    ]
    assert fd.main(argv) == 0
    return out_json, out_md, handoff


def test_end_to_end_deterministic_and_verified(tmp_path: Path) -> None:
    out_json, out_md, handoff = _run_end_to_end(tmp_path)
    first_json = out_json.read_bytes()
    first_md = out_md.read_bytes()
    first_handoff = handoff.read_bytes()
    out_json, out_md, handoff = _run_end_to_end(tmp_path)
    assert out_json.read_bytes() == first_json
    assert out_md.read_bytes() == first_md
    assert handoff.read_bytes() == first_handoff
    report = json.loads(first_json)
    assert report["provenance_verification"]["regime14"]["valid"] is True
    assert report["provenance_verification"]["regime13"]["valid"] is True
    assert report["zero_new_simulations"] is True
    assert report["firewall"]["held_out_targets_excluded"] is True
    attribution = report["adjudication"]["candidate_attribution"]
    assert len(attribution) == 4
    assert attribution[0]["estimated_fraction_of_pre_day16_shift"] == 0.0
    assert attribution[1]["estimated_fraction_of_pre_day16_shift"] == 0.0
    assert attribution[2]["estimated_fraction_of_pre_day16_shift"] is None
    assert attribution[3]["estimated_fraction_of_pre_day16_shift"] is None
    witness = report["mechanism_witnesses"]["residence_kernel_contract"]
    assert witness["continuous_true_is_intentional_adv100_design"] is True
    assert witness["implementation_bug_proven"] is False
    assert report["adjudication"]["case_2_structural_pre_day16_growth_anomaly_supported"] is False
    assert "adv151_implemented_continuous_residence_factor_ratio_edge_weighted_mean" in report["adjudication"]
    assert "adv151_implemented_continuous_residence_factor_ratio_median" not in report["adjudication"]
    assert "adv151_pulse_standing_mass_counterfactual_ratio_edge_weighted_mean" in report["adjudication"]
    assert "adv151_pulse_standing_mass_counterfactual_ratio_median" not in report["adjudication"]
    theta_diag = report["adjudication"]["theta_candidate_diagnostic"]
    assert theta_diag["directional_case1_shift_supported"] is False
    assert theta_diag["directional_evidence"]["matched_theta_rows"] == 0
    md_text = first_md.decode("utf-8")
    assert "Candidate-attribution accounting" in md_text
    assert "| 0 |" in md_text


def test_census_provenance_mismatch_fails_closed(tmp_path: Path) -> None:
    r14 = tmp_path / "r14"
    path = _write_cell(r14, "clean_air_end34_disembark_t2130", 1, 2130, "droplet")
    rows = fd.load_rows(r14, "r14", 1)
    census_path = tmp_path / "census.json"
    census_path.write_text(json.dumps({
        "object_count": 1,
        "objects": [{
            "relative_key": "/".join(path.parts[-2:]),
            "size_bytes": path.stat().st_size,
            "metadata": {"engine_git_sha": "wrong", "runtime_tree_sha256": "runtime", "image_digest": "image", "design_sha256": "design"},
        }],
    }), encoding="utf-8")
    verified = fd.verify_r14_census(rows, census_path)
    assert verified["valid"] is False
    assert len(verified["provenance_or_size_mismatches"]) == 1
