"""Tests for Regime 1 Wave 1B COVID exploratory campaign (Diamond Princess)."""

from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    CONTRAST1_N_SEEDS,
    CONTRAST2_N_SEEDS,
    CONTRAST3_N_SEEDS,
    EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    EMPIRICAL_DP_PAX_OCCUPANCY,
    EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES,
    PROTOCOLS_PATH,
    RETIRED_PASS1_LEVERS,
    SEED_BASE,
)
from campaigns.covid.regime1_exploratory_v1.entry import build_argv  # noqa: E402
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _ZERO_TOL,
    EMPIRICAL_BERTHING_ENVELOPE,
    EMPIRICAL_CREW_CABIN_SIZE_RANGE,
    EMPIRICAL_PASSENGER_CABIN_SIZE_RANGE,
    LEGACY_BERTHING_ENVELOPE,
    _cell_contract_issues,
    _load_projected_cell,
    _summarize_witnesses,
    evaluate_regime1_covid,
)
from campaigns.covid.regime1_exploratory_v1.runner import (  # noqa: E402
    _covid_infection_truth,
    build_regime1_covid_run_spec,
    regime1_design_sha256,
    resolve_block_spec,
    run_regime1_covid_cell,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    _canonical_args_sha256,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    validate as validate_regime1_artifacts,
)
from engines.infection_dynamics_bridge import InfectionStatus  # noqa: E402
from simulation_utils.launch_gate import run_launch_gate  # noqa: E402
from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate  # noqa: E402
from simulation_utils.launch_gate.tier2_preflight import _resolve_platform_for_protocols  # noqa: E402
from simulation_utils.launch_gate.tier3_dryrun import (  # noqa: E402
    validate_multiday_canary_receipt,
)

CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/regime1_exploratory_v1"
CAMPAIGN_PATH = CAMPAIGN_DIR / "campaign.json"
DESIGN_PATH = CAMPAIGN_DIR / "design.json"
BASE_CAMPAIGN_SPEC = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
TEST_IMAGE_DIGEST = "sha256:" + "b" * 64
TEST_ENGINE_GIT_SHA = "a" * 40
TEST_ENGINE_TREE_SHA256 = "c" * 64


def _pinned_campaign_spec() -> dict[str, Any]:
    spec = copy.deepcopy(BASE_CAMPAIGN_SPEC)
    spec["image_digest"] = TEST_IMAGE_DIGEST
    spec["engine_git_sha"] = TEST_ENGINE_GIT_SHA
    spec["engine_tree_sha256"] = TEST_ENGINE_TREE_SHA256
    spec["lifecycle_status"] = "active"
    return spec


def test_manifest_and_design_structure_and_execution_lock() -> None:
    """Verify all 12 blocks (1,200 cells), CRN pairing, Pass-1 exclusion, pins, and execution lock."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))

    assert spec["name"] == CAMPAIGN_NAME
    assert spec["campaign_class"] == "exploratory_diagnostic"
    assert spec["lifecycle_status"] == "executed_matrix_complete"
    assert spec["status"] == "completed"
    assert spec["require_image_digest"] is True
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", spec["image_digest"])
    assert re.fullmatch(r"[0-9a-f]{40}", spec["engine_git_sha"])
    assert re.fullmatch(r"[0-9a-f]{64}", spec["engine_tree_sha256"])
    assert spec["scheduled_protocol_id"] == "SOP-017-DEDDEPT"
    assert spec["saturation_canary_aggregation"] == {
        "statistic": "cohort_median",
        "ceiling": 0.25,
        "completeness": "all_validated_cohort_cells_required",
        "single_cell_semantics": "median_equals_cell_value",
        "upper_tail_fields": "diagnostic_only",
        "catastrophic_single_cell_ceiling": None,
    }
    assert spec["execution_lock"]["production_fanout_authorized"] is True
    assert spec["s3_prefix"] == "campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/"
    assert spec["firewall"]["gm_blind_val_02_sealed"] is True
    assert spec["firewall"]["theta_selection_performed"] is False
    assert design["campaign_id"] == CAMPAIGN_ID
    assert design["platform_id"] == "diamond_princess"
    erratum = design["platform_erratum"]
    assert erratum["date"] == "2026-12-30"
    assert erratum["prior_incorrect_platform_id"] == "mega_cruise_5000"
    assert erratum["corrected_platform_id"] == "diamond_princess"
    assert erratum["runner_consumes_top_level_platform_id"] is False
    assert erratum["simulation_input_change"] is False
    assert erratum["physical_mechanism_change"] is False
    assert erratum["epidemiological_constant_change"] is False
    assert erratum["legacy_sha_migration_or_grandfathering_implemented"] is False
    assert erratum["fresh_canary_required_before_production_decision"] is True
    artifact_namespace = erratum["fresh_canary_artifact_namespace"]
    assert artifact_namespace["s3_prefix"] == spec["s3_prefix"]
    assert artifact_namespace["legacy_s3_prefix"] == "campaign/covid_regime1_exploratory_v1/"
    assert artifact_namespace["legacy_completion_markers_preserved"] is True
    assert artifact_namespace["legacy_keys_reused"] is False
    pin_disposition = erratum["legacy_execution_pin_disposition"]
    assert pin_disposition["cleared_in_campaign_json"] is True
    assert pin_disposition["repin_required_from_post_merge_rebuild"] is True
    assert erratum["production_fanout_unlocked_by_erratum"] is False
    assert erratum["accepted_realized_platform_evidence"] == [
        "platform_fidelity.resolved_platform_id",
        "exposure_cap_status.platform_id",
    ]
    assert design["retired_pass1_levers_excluded"] == list(RETIRED_PASS1_LEVERS)
    power = design["power_analysis"]
    expected_power_tests = {
        "c1_passenger_t4_sign": (160, 0.992882),
        "c2_oa_main_during_passenger_sign": (100, 0.920120),
        "c2_balcony_main_during_passenger_sign": (100, 0.920120),
        "c2_interaction_during_passenger_sign": (100, 0.920120),
        "c3_crew_t4_sign_t1944": (80, 0.804642),
        "c3_crew_t4_sign_t2320": (80, 0.804642),
        "c3_crew_t4_sign_t2768": (80, 0.804642),
    }
    assert {row["name"] for row in power["tests"]} == set(expected_power_tests)
    for row in power["tests"]:
        n_expected, power_expected = expected_power_tests[row["name"]]
        assert row["n"] == n_expected
        assert math.isclose(power["exact_powers_at_p1_0p7"][f"n{n_expected}"], power_expected, abs_tol=1e-9)
    assert power["full_attribution_power_unclaimed"] is True
    reporting = design["frozen_reporting_contract"]
    assert reporting["founder_min_cells"] == 20
    assert reporting["minimum_nonzero_paired_sign_deltas"] == 20
    assert reporting["bootstrap_resamples"] == 2000
    assert reporting["bootstrap_seed"] == 20261229
    assert reporting["paired_sign_zero_tolerance"] == pytest.approx(1e-12)
    assert reporting["paired_sign_zero_tolerance"] == pytest.approx(_ZERO_TOL)
    assert design["seed_schedule"]["kagoshima_prestratification"]["mode"] == "seed_parity_balanced"
    assert design["governance"]["regime1_pi_authorized_exploratory"] is True
    envelope = design["contrasts"]["occupancy_rhythm_bridge"]["provenance"]["structural_validation_envelope"]
    assert list(envelope["empirical_passenger_mean_persons_per_cabin"]) == list(EMPIRICAL_BERTHING_ENVELOPE["passenger_mean_cabin_size"])
    assert list(envelope["empirical_crew_mean_persons_per_cabin"]) == list(EMPIRICAL_BERTHING_ENVELOPE["crew_mean_cabin_size"])
    assert list(envelope["empirical_passenger_double_room_person_share"]) == list(EMPIRICAL_BERTHING_ENVELOPE["passenger_double_room_person_share"])
    assert list(envelope["empirical_crew_double_room_person_share"]) == list(EMPIRICAL_BERTHING_ENVELOPE["crew_double_room_person_share"])
    assert list(envelope["empirical_passenger_cabin_size_range"]) == list(EMPIRICAL_PASSENGER_CABIN_SIZE_RANGE)
    assert list(envelope["empirical_crew_cabin_size_range"]) == list(EMPIRICAL_CREW_CABIN_SIZE_RANGE)
    assert list(envelope["legacy_passenger_mean_persons_per_cabin"]) == list(LEGACY_BERTHING_ENVELOPE["passenger_mean_cabin_size"])
    assert list(envelope["legacy_crew_mean_persons_per_cabin"]) == list(LEGACY_BERTHING_ENVELOPE["crew_mean_cabin_size"])

    blocks = spec["blocks"]
    assert len(blocks) == 12
    total_cells = sum(len(b["seeds"]) for b in blocks.values())
    assert total_cells == (2 * CONTRAST1_N_SEEDS) + (4 * CONTRAST2_N_SEEDS) + (6 * CONTRAST3_N_SEEDS)
    assert total_cells == 1200

    # Shared CRN prefix across all 12 blocks and retired Pass-1 exclusion
    shared_prefix = list(range(SEED_BASE, SEED_BASE + CONTRAST3_N_SEEDS))
    assert spec["canary"]["block"] == "c3_bridge_empirical_t2320"
    assert spec["canary"]["seeds"] == 20
    scalar_types = (str, bool, int, float)
    for block_id, block in blocks.items():
        assert block["worker"] == "campaigns/covid/regime1_exploratory_v1/runner.py"
        assert block["prereceipt_canary_sizes"] == [20]
        for value in block["args"].values():
            assert isinstance(value, scalar_types), block_id
            if isinstance(value, float):
                assert math.isfinite(value), block_id
        assert block["args"]["dp_pass1_never_swabbed_only"] is False
        assert block["args"]["pcr_sensitivity_mode"] == "ct_coupled_probit"
        assert block["args"]["pcr_ct_coupled"] is True
        assert block["args"]["post_day21_rna_clearance_tail"] is True
        assert math.isclose(block["args"]["puhach_viable_exponent"], 0.2403, abs_tol=1e-9)
        assert math.isclose(block["args"]["within_host_correlation"], 0.5, abs_tol=1e-9)
        assert block["args"]["kagoshima_stratum"] == "seed_parity_balanced"
        assert block["seeds"][:CONTRAST3_N_SEEDS] == shared_prefix, block_id
        n_ashore = sum((seed - SEED_BASE) % 2 == 0 for seed in block["seeds"])
        assert n_ashore == len(block["seeds"]) // 2

    # The committed post-erratum manifest is pinned and passes Tier 1;
    # a synthetically unpinned copy proves the fail-closed pin gate remains intact.
    t1 = run_tier1_manifest_gate(spec, block_name="c1_disembark_on_t2320", repo_root=REPO_ROOT)
    assert t1.passed
    unpinned = copy.deepcopy(spec)
    unpinned["image_digest"] = None
    unpinned["engine_git_sha"] = None
    unpinned["engine_tree_sha256"] = None
    t1_unpinned = run_tier1_manifest_gate(unpinned, block_name="c1_disembark_on_t2320", repo_root=REPO_ROOT)
    assert not t1_unpinned.passed
    failed_names = [c.name for c in t1_unpinned.checks if not c.passed]
    assert failed_names == ["manifest_pins"]


def test_execution_lock_requires_explicit_human_authorization_for_production_fanout() -> None:
    """The canary/erratum cannot unlock production arrays; explicit lock authorization can."""
    loader = importlib.machinery.SourceFileLoader("regime1_campaign_launcher", str(REPO_ROOT / "scripts/campaign"))
    module_spec = importlib.util.spec_from_loader(loader.name, loader)
    assert module_spec is not None
    launcher = importlib.util.module_from_spec(module_spec)
    loader.exec_module(launcher)
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    block = "c3_bridge_empirical_t2320"

    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block=block, index=0),
        campaign,
        None,
    )
    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block=block, index=0),
        campaign,
        20,
    )
    production = SimpleNamespace(register_only=False, canary=False, block=block, index=0)
    launcher._enforce_execution_lock(production, campaign, 160)

    unauthorized = copy.deepcopy(campaign)
    unauthorized["execution_lock"]["production_fanout_authorized"] = False
    with pytest.raises(SystemExit, match="production fan-out is not authorized"):
        launcher._enforce_execution_lock(production, unauthorized, 160)


def test_committed_manifest_renders_jobdef_after_post_erratum_repinned() -> None:
    """The committed pins render an immutable image reference, while null pins still fail closed."""
    loader = importlib.machinery.SourceFileLoader("regime1_campaign_launcher_pins", str(REPO_ROOT / "scripts/campaign"))
    module_spec = importlib.util.spec_from_loader(loader.name, loader)
    assert module_spec is not None
    launcher = importlib.util.module_from_spec(module_spec)
    loader.exec_module(launcher)
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))

    with pytest.raises(SystemExit, match="executed_matrix_complete"):
        launcher._render_jobdef(campaign, "123456789012", "us-east-1")

    submittable = copy.deepcopy(campaign)
    submittable["lifecycle_status"] = "active"
    rendered = launcher._render_jobdef(submittable, "123456789012", "us-east-1")
    image = rendered["containerProperties"]["image"]
    assert image == f"123456789012.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@{campaign['image_digest']}"
    environment = rendered["containerProperties"]["environment"]
    campaign_image = next(row["value"] for row in environment if row["name"] == "CAMPAIGN_IMAGE")
    assert campaign_image == image

    unpinned = copy.deepcopy(submittable)
    unpinned["image_digest"] = None
    with pytest.raises(SystemExit, match="image_digest is required"):
        launcher._render_jobdef(unpinned, "123456789012", "us-east-1")


def test_scripts_campaign_describe_and_entry_argv(tmp_path: Path) -> None:
    """scripts/campaign recognizes covid/regime1_exploratory_v1 and entry.py builds valid argv."""
    res = subprocess.run(
        [sys.executable, "scripts/campaign", "describe", "covid/regime1_exploratory_v1"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "covid_regime1_exploratory_v1" in res.stdout

    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    for block_id, frozen_block in spec["blocks"].items():
        ns_all = type("Args", (), {"block": block_id})()
        build_argv(ns_all, frozen_block, frozen_block["seeds"][0], tmp_path)

    ns = type("Args", (), {"block": "c1_disembark_on_t2320"})()
    cmd, artifact = build_argv(ns, spec["blocks"]["c1_disembark_on_t2320"], SEED_BASE, tmp_path)
    assert cmd[1] == "campaigns/covid/regime1_exploratory_v1/runner.py"
    assert "--block" in cmd
    assert "c1_disembark_on_t2320" in cmd
    assert cmd[cmd.index("--dp-feb19-21-disembarkation") + 1] == "true"
    assert artifact == tmp_path / "c1_disembark_on_t2320" / f"cell_c1_disembark_on_t2320_{SEED_BASE}.json"

    ns_off = type("Args", (), {"block": "c1_disembark_off_t2320"})()
    cmd_off, _artifact_off = build_argv(ns_off, spec["blocks"]["c1_disembark_off_t2320"], SEED_BASE, tmp_path)
    assert cmd_off[cmd_off.index("--dp-feb19-21-disembarkation") + 1] == "false"

    ns = type("Args", (), {"block": "c2_vent_oa02_balc0_t2320"})()
    cmd, _artifact = build_argv(ns, spec["blocks"]["c2_vent_oa02_balc0_t2320"], SEED_BASE, tmp_path)
    assert cmd[cmd.index("--oa-fraction") + 1] == "0.2"
    assert cmd[cmd.index("--balcony-ach") + 1] == "0.0"

    ns = type("Args", (), {"block": "c3_bridge_empirical_t2320"})()
    cmd, _artifact = build_argv(ns, spec["blocks"]["c3_bridge_empirical_t2320"], SEED_BASE, tmp_path)
    assert cmd[cmd.index("--occupancy-mode") + 1] == "empirical_dp_variable"
    assert cmd[cmd.index("--cabin-occupancy-profile") + 1] == "dp_mean_matched_rank_stratified_v1"
    assert "--num-epochs" not in cmd

    ns = type("Args", (), {"block": "c3_bridge_empirical_t2320", "epochs": 840})()
    cmd, _artifact = build_argv(ns, spec["blocks"]["c3_bridge_empirical_t2320"], SEED_BASE, tmp_path)
    assert cmd[cmd.index("--num-epochs") + 1] == "840"

    mutated = copy.deepcopy(spec["blocks"]["c3_bridge_empirical_t2320"])
    mutated["args"]["within_host_correlation"] = 0.4
    with pytest.raises(ValueError, match="do not match frozen design"):
        build_argv(ns, mutated, SEED_BASE, tmp_path)


def test_resolve_block_spec_fails_closed_on_retired_pass1_and_bad_coords() -> None:
    """Fail closed on unregistered blocks, unregistered seeds, or forbidden Pass-1 levers."""
    with pytest.raises(ValueError, match="Unknown Regime 1 COVID block_id"):
        resolve_block_spec("nonexistent_block", SEED_BASE)
    with pytest.raises(ValueError, match="not in the pre-registered seed list"):
        resolve_block_spec("c1_disembark_on_t2320", 999999)

    for lever in (
        "dp_pass1_never_swabbed_only",
        "dp_pass1_retest_deferral_only",
        "dp_pass1_crew_tier_exclusion_only",
    ):
        bad_block = {**BLOCK_SPECS["c1_disembark_on_t2320"], lever: True}
        bad_design = {"blocks": {"c1_disembark_on_t2320": bad_block}}
        with pytest.raises(ValueError, match="Forbidden Pass-1 lever"):
            resolve_block_spec("c1_disembark_on_t2320", SEED_BASE, design=bad_design)


def test_run_spec_wiring_across_all_three_contrasts() -> None:
    """Verify exact run_spec overrides for disembarkation, 2x2 ventilation, and occupancy bridge."""
    # Contrast 1: disembarkation off vs on
    raw_off = build_regime1_covid_run_spec("c1_disembark_off_t2320", SEED_BASE, num_epochs=0)
    raw_on = build_regime1_covid_run_spec("c1_disembark_on_t2320", SEED_BASE, num_epochs=0)
    assert raw_off["catalog"]["platform_id"] == "diamond_princess"
    assert raw_on["catalog"]["platform_id"] == "diamond_princess"
    off_sched = (raw_off["config_overrides"].get("voyage") or {}).get("disembarkation_schedule") or {}
    off_days = {int(m["voyage_day"]) for m in (off_sched.get("milestones") or [])}
    assert off_days.isdisjoint({30, 31, 32})
    on_sched = raw_on["config_overrides"]["voyage"]["disembarkation_schedule"]
    assert {int(m["voyage_day"]) for m in on_sched["milestones"]} >= {30, 31, 32}

    # Contrast 2: 2 x 2 winter ventilation
    vent_cases = [
        ("c2_vent_oa02_balc0_t2320", 0.2, 0.0),
        ("c2_vent_oa02_balc4_t2320", 0.2, 4.0),
        ("c2_vent_oa10_balc0_t2320", 1.0, 0.0),
        ("c2_vent_oa10_balc4_t2320", 1.0, 4.0),
    ]
    for bid, oa, balc in vent_cases:
        raw_v = build_regime1_covid_run_spec(bid, SEED_BASE, num_epochs=0)
        assert math.isclose(raw_v["config_overrides"]["hvac"]["outdoor_air_fraction_override"], oa, abs_tol=1e-9)
        assert math.isclose(
            raw_v["config_overrides"]["transmission"]["room_air_removal"]["balcony_outdoor_air_exchange_per_hour"],
            balc,
            abs_tol=1e-9,
        )

    # Contrast 3: legacy fixed-berth vs empirical DP variable occupancy
    raw_leg = build_regime1_covid_run_spec("c3_bridge_legacy_t2320", SEED_BASE, num_epochs=0)
    raw_emp = build_regime1_covid_run_spec("c3_bridge_empirical_t2320", SEED_BASE, num_epochs=0)
    for cls in raw_leg["config_overrides"]["ship_graph"]["agent_classes"]:
        assert "cabin_occupancy_distribution" not in cls
    for cls in raw_emp["config_overrides"]["ship_graph"]["agent_classes"]:
        if cls["role_group"] == "passenger":
            expected = EMPIRICAL_DP_PAX_OCCUPANCY
        elif cls["class_id"] in EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES:
            expected = {"1": 1.0}
        else:
            expected = EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY
        assert cls["cabin_occupancy_distribution"] == expected


def test_canonical_runtime_scalar_args_fail_closed_on_mismatch() -> None:
    """Canonical scalar block args must match the frozen cell; divergent or unknown values never silently coerce."""
    spec = BLOCK_SPECS["c2_vent_oa02_balc0_t2320"]
    complete_args = {
        key: spec[key]
        for key in (
            "theta",
            "oa_fraction",
            "balcony_ach",
            "dp_feb19_21_disembarkation",
            "occupancy_mode",
            "cabin_occupancy_profile",
            "kagoshima_stratum",
        )
        if spec.get(key) is not None
    }
    with pytest.raises(ValueError, match="disagrees with frozen design"):
        build_regime1_covid_run_spec(
            "c2_vent_oa02_balc0_t2320",
            SEED_BASE,
            num_epochs=0,
            runtime_args={**complete_args, "theta": 2321.0},
        )
    with pytest.raises(ValueError, match="Unknown Regime 1 runtime scalar args"):
        build_regime1_covid_run_spec(
            "c2_vent_oa02_balc0_t2320",
            SEED_BASE,
            num_epochs=0,
            runtime_args={"unexpected": 1.0},
        )
    with pytest.raises(ValueError, match="Missing required Regime 1 runtime scalar args"):
        build_regime1_covid_run_spec(
            "c2_vent_oa02_balc0_t2320",
            SEED_BASE,
            num_epochs=0,
            runtime_args={"theta": 2320.0, "oa_fraction": 0.2},
        )


def test_preprojection_callback_failure_marks_artifact_malformed(tmp_path: Path) -> None:
    path = tmp_path / "cell_example_1.json"
    path.write_text('{"cell": {"seed": 1}}\n', encoding="utf-8")

    def _raise_key_error(cell: dict[str, Any]) -> None:
        raise KeyError("malformed evidence")

    loaded = _load_projected_cell(path, before_projection=_raise_key_error)
    assert loaded["malformed_or_unreadable_artifact"] is True


def test_witness_berthing_summary_prefers_initial_day0_allocation() -> None:
    cell = {
        "regime1_witness": {
            "berthing": {"passenger_mean_cabin_size": 4.0, "crew_mean_cabin_size": 4.0},
            "berthing_initial_day0": {"passenger_mean_cabin_size": 2.0, "crew_mean_cabin_size": 2.5},
        },
    }
    summary = _summarize_witnesses([cell])
    assert summary["passenger_mean_cabin_size_median"] == 2.0
    assert summary["crew_mean_cabin_size_median"] == 2.5
    assert summary["berthing_summary_semantics"] == "initial_day0_when_present_else_legacy_end_of_run"


def test_zero_epoch_live_engine_witnesses_across_contrasts() -> None:
    """Execute 0-epoch cells through ShipSimulation and verify live realized witnesses."""
    p_dis = run_regime1_covid_cell("c1_disembark_on_t2320", SEED_BASE, num_epochs=0)
    w_dis = p_dis["regime1_witness"]
    assert w_dis["realized_disembarkation_armed"] is True
    assert w_dis["realized_allow_crew_disembarkation"] is False
    assert p_dis["arm_controls"]["subclinical_predicate_mode"] == "legacy"
    assert p_dis["arm_controls"]["dp_pass1_never_swabbed_only"] is False
    assert p_dis["arm_controls"]["dp_pass1_retest_deferral_only"] is False
    assert p_dis["arm_controls"]["dp_pass1_crew_tier_exclusion_only"] is False
    assert p_dis["arm_controls"]["dp_feb19_21_disembarkation"] is True
    assert p_dis["regime1_witness"]["realized_emission_controls"] == {
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    }
    p_off = run_regime1_covid_cell("c1_disembark_off_t2320", SEED_BASE, num_epochs=0)
    assert p_off["arm_controls"]["dp_feb19_21_disembarkation"] is False
    assert p_off["regime1_witness"]["realized_disembarkation_armed"] is False
    assert p_off["regime1_witness"]["catalog_protocols_path"] == PROTOCOLS_PATH
    assert math.isclose(p_off["regime1_witness"]["realized_balcony_ach"], 4.0, abs_tol=1e-9)
    assert p_off["regime1_witness"]["realized_oa_fraction_override"] is None

    p_aboard = run_regime1_covid_cell("c1_disembark_off_t2320", SEED_BASE + 1, num_epochs=0)
    assert p_aboard["prestratified_kagoshima_stratum"] == "aboard"
    assert p_aboard["regime1_witness"]["resolved_kagoshima_stratum"] == "aboard"
    assert p_aboard["regime1_witness"]["kagoshima_configuration"] == {
        "seeded_agent_count": 1,
        "port_call_day": 3,
        "expected_ashore": False,
        "port_call_override_configured": True,
    }

    p_v0 = run_regime1_covid_cell("c2_vent_oa02_balc0_t2320", SEED_BASE, num_epochs=0)
    p_v1 = run_regime1_covid_cell("c2_vent_oa10_balc4_t2320", SEED_BASE, num_epochs=0)
    assert math.isclose(p_v0["regime1_witness"]["realized_oa_fraction_override"], 0.2, abs_tol=1e-9)
    assert math.isclose(p_v0["regime1_witness"]["realized_balcony_ach"], 0.0, abs_tol=1e-9)
    assert math.isclose(p_v1["regime1_witness"]["realized_oa_fraction_override"], 1.0, abs_tol=1e-9)
    assert math.isclose(p_v1["regime1_witness"]["realized_balcony_ach"], 4.0, abs_tol=1e-9)

    p_leg = run_regime1_covid_cell("c3_bridge_legacy_t2320", SEED_BASE, num_epochs=0)
    p_emp = run_regime1_covid_cell("c3_bridge_empirical_t2320", SEED_BASE, num_epochs=0)
    b_leg = p_leg["regime1_witness"]["berthing"]
    b_emp = p_emp["regime1_witness"]["berthing"]
    assert set(b_leg["passenger_cabin_histogram"]).issubset({"1", "2"})
    assert b_leg["crew_mean_cabin_size"] > 2.5
    assert set(b_emp["passenger_cabin_histogram"]).issubset({"1", "2", "3", "4"})
    assert len(set(b_emp["passenger_cabin_histogram"])) >= 3
    assert set(b_emp["crew_cabin_histogram"]).issubset({"1", "2", "3"})
    assert len(set(b_emp["crew_cabin_histogram"])) >= 3
    assert b_emp["crew_cabin_count"] > b_leg["crew_cabin_count"]
    assert b_emp["solo_singleton_pax_count"] == b_emp["passenger_cabin_histogram"]["1"]
    assert b_emp["solo_singleton_pax_count"] > b_leg["solo_singleton_pax_count"]
    assert 1.97 <= b_emp["passenger_mean_cabin_size"] <= 2.02
    assert 1.69 <= b_emp["crew_mean_cabin_size"] <= 1.74
    assert 0.885 <= b_emp["passenger_double_room_person_share"] <= 0.900
    assert 0.785 <= b_emp["crew_double_room_person_share"] <= 0.810
    assert p_emp["regime1_witness"]["rhythm"]["rhythm_active"] is True
    assert p_emp["regime1_witness"]["caregiver_numeric_band_active"] is True
    assert p_emp["num_epochs"] == 0
    assert math.isclose(p_emp["epoch_duration_hours"], 1.0, abs_tol=1e-12)

    w_emp = p_emp["regime1_witness"]
    assert w_emp["berthing_initial_day0"] == w_emp["berthing_end_of_run"]
    assert w_emp["berthing"] == w_emp["berthing_end_of_run"]
    assert w_emp["berthing_capture"] == {
        "schema": "crusher/cabin-berthing-capture/v1",
        "legacy_berthing_field_semantics": "end_of_run",
        "initial_day0_epoch": 0,
        "end_of_run_epoch": 0,
        "initial_day0_captured": True,
    }
    assert w_emp["quarantine_crew_berthing_end_state"]["active_at_end_of_run"] is False
    assert p_emp["infection_truth"]["schema"] == "crusher/covid-infection-truth/v1"
    assert p_emp["cohort_forward_generation_time"]["schema"] == "crusher/cohort-forward-generation-time/v1"


def test_covid_infection_truth_omits_malformed_episode_metadata() -> None:
    """Missing or non-integer episode metadata stays unknown instead of becoming episode 1."""
    agents = [
        SimpleNamespace(
            agent_id=1,
            infections={
                "sars_cov2_resp": {
                    "status": InfectionStatus.INFECTED,
                    "episode": 2,
                    "incubation_days": 3.0,
                },
            },
        ),
        SimpleNamespace(
            agent_id=2,
            infections={
                "sars_cov2_resp": {
                    "status": InfectionStatus.RECOVERED,
                    "incubation_days": 4.0,
                },
            },
        ),
        SimpleNamespace(
            agent_id=3,
            infections={
                "sars_cov2_resp": {
                    "status": InfectionStatus.RECOVERED,
                    "episode": 1.5,
                    "incubation_days": 2.0,
                },
            },
        ),
    ]
    sim = SimpleNamespace(engine=SimpleNamespace(agents=agents))

    truth = _covid_infection_truth(sim)

    assert truth["n_infection_records"] == 3
    assert truth["episode_count_by_agent"] == {"1": 2}
    assert truth["n_multi_episode_infection_records"] == 1
    assert truth["n_infection_records_with_incubation"] == 3
    assert truth["n_infection_records_missing_incubation"] == 0
    assert truth["incubation_days_by_agent"] == {"1": 3.0, "2": 4.0, "3": 2.0}


def _synthetic_founder_cell(
    block_id: str,
    seed: int,
    *,
    during_pax: float,
    capture: float,
    pax_t4: float,
    crew_t4: float,
    gt_days: float,
) -> dict[str, Any]:
    """Production-shaped synthetic founder cell: regression coverage for role T4 keys."""
    spec = BLOCK_SPECS[block_id]
    pax_pos = 100
    crew_pos = 40
    pax_asym = int(round(pax_pos * pax_t4))
    crew_asym = int(round(crew_pos * crew_t4))
    total_pos = pax_pos + crew_pos
    stratum = "ashore" if (seed - SEED_BASE) % 2 == 0 else "aboard"
    args = BASE_CAMPAIGN_SPEC["blocks"][block_id]["args"]
    return {
        "block_id": block_id,
        "campaign_id": CAMPAIGN_ID,
        "regime1_design_sha256": regime1_design_sha256(DESIGN_PATH),
        "execution_provenance": {
            "engine_git_sha": TEST_ENGINE_GIT_SHA,
            "engine_tree_sha256": TEST_ENGINE_TREE_SHA256,
            "campaign_image_digest": TEST_IMAGE_DIGEST,
            "completed_at_utc": "2026-12-30T00:00:00+00:00",
            "entrypoint": {"block_args_sha256": _canonical_args_sha256(args)},
            "batch": {
                "job_id": f"job-{block_id}-{seed}",
                "job_queue": BASE_CAMPAIGN_SPEC["queue"],
            },
        },
        "biology_seed": seed,
        "is_founder": True,
        "prestratified_kagoshima_stratum": stratum,
        "kagoshima_stratum_verified": True,
        "num_epochs": 840,
        "epoch_duration_hours": 1.0,
        "exposure_cap_status": {"platform_id": "diamond_princess"},
        "quarantine_witness": {
            "protocol_id": "SOP-017-DEDDEPT",
            "window_days": [16, 34 if spec["dp_feb19_21_disembarkation"] else 30],
            "activated": True,
        },
        "infections_before_quarantine": 1,
        "aboard_total": 3711,
        "cell": {
            "block_id": block_id,
            "seed": seed,
            "biology_seed": seed,
            "prestratified_kagoshima_stratum": stratum,
            "kagoshima_stratum_verified": True,
        },
        "observables": {
            "during_passenger": during_pax,
            "before_share_lag_0d": 0.18,
            "capture_serial_icc": capture,
        },
        "covid_t4": {
            "positive_specimens": total_pos,
            "currently_symptomatic": total_pos - pax_asym - crew_asym,
        },
        "mizumoto_day31_t4": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "positive_specimens": total_pos,
            "currently_symptomatic": total_pos - pax_asym - crew_asym,
        },
        "role_stratified_day31": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "total_swabs": 1500,
            "total_positives": total_pos,
            "passenger": {
                "swabs": 1000,
                "positive_specimens": pax_pos,
                "positivity_rate": 0.10,
                "positive_share_of_total": pax_pos / total_pos,
                "currently_symptomatic": pax_pos - pax_asym,
                "currently_asymptomatic": pax_asym,
                "subclinical_positives": 0,
                "t4_asymptomatic_share": pax_t4,
            },
            "crew": {
                "swabs": 500,
                "positive_specimens": crew_pos,
                "positivity_rate": 0.08,
                "positive_share_of_total": crew_pos / total_pos,
                "currently_symptomatic": crew_pos - crew_asym,
                "currently_asymptomatic": crew_asym,
                "subclinical_positives": 0,
                "t4_asymptomatic_share": crew_t4,
            },
        },
        "realized_generation_time_d0_15": {
            "max_day": 15,
            "tree_present": True,
            "overall": {"n_edges": 25, "mean_days": gt_days, "median_days": gt_days},
            "gen_1": {"n_edges": 5, "mean_days": gt_days - 0.3, "median_days": gt_days - 0.3},
            "gen_2_plus": {"n_edges": 20, "mean_days": gt_days + 0.1, "median_days": gt_days + 0.1},
        },
        "regime1_witness": {
            "block_id": block_id,
            "catalog_protocols_path": PROTOCOLS_PATH,
            "theta": spec["theta"],
            "occupancy_mode": spec["occupancy_mode"],
            "cabin_occupancy_profile": spec["cabin_occupancy_profile"],
            "dp_feb19_21_disembarkation_requested": bool(spec["dp_feb19_21_disembarkation"]),
            "realized_oa_fraction_override": spec["oa_fraction"],
            "realized_balcony_ach": spec["balcony_ach"] if spec["balcony_ach"] is not None else 4.0,
            "realized_disembarkation_armed": bool(spec["dp_feb19_21_disembarkation"]),
            "kagoshima_stratum_mode": spec["kagoshima_stratum"],
            "resolved_kagoshima_stratum": stratum,
            "realized_arm_controls": {
                "subclinical_predicate_mode": "legacy",
                "dp_pass1_never_swabbed_only": False,
                "dp_pass1_retest_deferral_only": False,
                "dp_pass1_crew_tier_exclusion_only": False,
                "pcr_sensitivity_mode": "ct_coupled_probit",
                "pcr_ct_coupled": True,
                "post_day21_rna_clearance_tail": True,
            },
            "realized_emission_controls": {
                "puhach_viable_exponent": 0.2403,
                "within_host_correlation": 0.5,
            },
            "kagoshima_configuration": {
                "seeded_agent_count": 1,
                "port_call_day": 3,
                "expected_ashore": stratum == "ashore",
                "port_call_override_configured": True,
            },
            "realized_allow_crew_disembarkation": False,
            "disembarkation_controller_present": True,
            "disembarkation_schedule": {
                "configured_milestone_days": (
                    [16, 25, 28, 30, 31, 32]
                    if spec["dp_feb19_21_disembarkation"]
                    else [16, 25, 28]
                ),
                "sop017_deddept_end_day": 34 if spec["dp_feb19_21_disembarkation"] else 30,
            },
            "realized_disembarkation_telemetry": {
                "enabled": True,
                "remove_confirmed_positives": True,
                "allow_crew_disembarkation": False,
                "coherent_cabin_cliques": True,
                "exclude_symptomatic": True,
                "cabinmate_reset_days": 14,
                "milestone_disembarked": 120 if spec["dp_feb19_21_disembarkation"] else 0,
                "milestones_fired": [
                    {"voyage_day": 16, "disembarked_at_milestone": 0, "crew_disembarked_at_milestone": 0},
                    {"voyage_day": 25, "disembarked_at_milestone": 100, "crew_disembarked_at_milestone": 0},
                    {"voyage_day": 28, "disembarked_at_milestone": 100, "crew_disembarked_at_milestone": 0},
                    *(
                        [
                            {"voyage_day": 30, "disembarked_at_milestone": 500, "crew_disembarked_at_milestone": 0},
                            {"voyage_day": 31, "disembarked_at_milestone": 500, "crew_disembarked_at_milestone": 0},
                            {"voyage_day": 32, "disembarked_at_milestone": 500, "crew_disembarked_at_milestone": 0},
                        ]
                        if spec["dp_feb19_21_disembarkation"]
                        else []
                    ),
                ],
            },
            "berthing": (
                {
                    "passenger_cabin_histogram": {"1": 93, "2": 1198, "3": 43, "4": 12},
                    "crew_cabin_histogram": {"1": 176, "2": 415, "3": 13},
                    "passenger_mean_cabin_size": 1.9807,
                    "crew_mean_cabin_size": 1.7301,
                    "passenger_double_room_person_share": 0.8987,
                    "crew_double_room_person_share": 0.7943,
                }
                if spec["occupancy_mode"] == "empirical_dp_variable"
                else {
                    "passenger_cabin_histogram": {"2": 100},
                    "crew_cabin_histogram": {"2": 80, "3": 100},
                    "passenger_mean_cabin_size": 2.0,
                    "crew_mean_cabin_size": 2.5556,
                    "passenger_double_room_person_share": 1.0,
                    "crew_double_room_person_share": 0.4444,
                }
            ),
            "rhythm": {"rhythm_active": True, "age_gated_events": ["sanctuary_open"]},
            "caregiver_numeric_band_active": True,
            "caregiver": {
                "active": True,
                "numeric_age_bands_present": ["5-17"],
                "coarse_age_mapping_present": True,
            },
        },
    }


def test_readout_paired_contrasts_factorial_and_implied_theta_shift(tmp_path: Path) -> None:
    """Verify exact paired deltas, 2x2 factorial effects, implied theta shift, and clean firewall."""
    seeds = list(range(SEED_BASE, SEED_BASE + CONTRAST1_N_SEEDS))
    cells_by_block: dict[str, list[dict[str, Any]]] = {bid: [] for bid in BLOCK_SPECS}
    for s in seeds:
        i = s - SEED_BASE
        jit = 0.0001 * i
        # Contrast 1: disembarkation lowers passenger T4 by -0.04, keeps crew T4 fixed
        cells_by_block["c1_disembark_off_t2320"].append(
            _synthetic_founder_cell("c1_disembark_off_t2320", s, during_pax=250 + i, capture=0.72, pax_t4=0.46 + jit, crew_t4=0.52, gt_days=5.2),
        )
        cells_by_block["c1_disembark_on_t2320"].append(
            _synthetic_founder_cell("c1_disembark_on_t2320", s, during_pax=250 + i, capture=0.74, pax_t4=0.42 + jit, crew_t4=0.52, gt_days=5.2),
        )
        if i < CONTRAST2_N_SEEDS:
            # Contrast 2: OA effect = -35, balcony effect = -15, interaction = +10 on during_pax
            cells_by_block["c2_vent_oa02_balc0_t2320"].append(
                _synthetic_founder_cell("c2_vent_oa02_balc0_t2320", s, during_pax=300 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
            )
            cells_by_block["c2_vent_oa02_balc4_t2320"].append(
                _synthetic_founder_cell("c2_vent_oa02_balc4_t2320", s, during_pax=280 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
            )
            cells_by_block["c2_vent_oa10_balc0_t2320"].append(
                _synthetic_founder_cell("c2_vent_oa10_balc0_t2320", s, during_pax=260 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
            )
            cells_by_block["c2_vent_oa10_balc4_t2320"].append(
                _synthetic_founder_cell("c2_vent_oa10_balc4_t2320", s, during_pax=250 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
            )
        if i < CONTRAST3_N_SEEDS:
            # Contrast 3: legacy rises linearly with ln(theta); empirical shifts during_pax by -25
            for tag, base_during in (("1944", 180.0), ("2320", 240.0), ("2768", 300.0)):
                cells_by_block[f"c3_bridge_legacy_t{tag}"].append(
                    _synthetic_founder_cell(f"c3_bridge_legacy_t{tag}", s, during_pax=base_during + i, capture=0.70, pax_t4=0.46, crew_t4=0.52, gt_days=5.2),
                )
                cells_by_block[f"c3_bridge_empirical_t{tag}"].append(
                    _synthetic_founder_cell(f"c3_bridge_empirical_t{tag}", s, during_pax=base_during - 25.0 + i, capture=0.71, pax_t4=0.48, crew_t4=0.49, gt_days=5.3),
                )

    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    report = evaluate_regime1_covid(
        cells_by_block,
        design_path=DESIGN_PATH,
        campaign_path=pinned_path,
    )
    assert report["valid"] is True
    assert report["status"] == "complete_structural_evidence"
    assert report["errors"] == []
    assert report["pooled_in_band_removed"] is True
    assert report["pooled_diagnostic_only"] is True
    assert report["theta_selection_performed"] is False
    assert report["h5_firewall"]["clean"] is True
    assert "in_band" not in json.dumps(report["blocks"])

    role_day31 = report["blocks"]["c1_disembark_off_t2320"]["role_stratified_day31"]
    assert role_day31["passenger"]["swabs_total"] == 1000 * CONTRAST1_N_SEEDS
    assert role_day31["passenger"]["positives_total"] == 100 * CONTRAST1_N_SEEDS
    assert role_day31["passenger"]["t4_asymptomatic_share_pooled"] is not None
    assert role_day31["crew"]["swabs_total"] == 500 * CONTRAST1_N_SEEDS
    assert role_day31["crew"]["positives_total"] == 40 * CONTRAST1_N_SEEDS
    assert role_day31["crew"]["t4_asymptomatic_share_pooled"] is not None

    c1_pax_t4 = report["contrasts"]["disembarkation"]["metrics"]["passenger_day31_t4"]
    assert c1_pax_t4["n_paired_founders"] == CONTRAST1_N_SEEDS
    assert math.isclose(c1_pax_t4["median_delta"], -0.04, abs_tol=1e-9)

    vent_fact = report["contrasts"]["ventilation"]["factorial_decomposition"]["during_passenger"]
    assert vent_fact["n_quad_paired_founders"] == CONTRAST2_N_SEEDS
    # Main effect OA: 0.5 * ((260-300) + (250-280)) = -35.0
    assert math.isclose(vent_fact["main_effect_oa_1p0_minus_0p2"]["median"], -35.0, abs_tol=1e-9)
    # Main effect balcony: 0.5 * ((280-300) + (250-260)) = -15.0
    assert math.isclose(vent_fact["main_effect_balcony_4p0_minus_0p0"]["median"], -15.0, abs_tol=1e-9)
    # Interaction: (250-260) - (280-300) = +10.0
    assert math.isclose(vent_fact["interaction_oa_x_balcony"]["median"], 10.0, abs_tol=1e-9)

    c3_t2320 = report["contrasts"]["occupancy_rhythm_bridge"]["paired_by_theta"]["2320"]["metrics"]
    assert math.isclose(c3_t2320["during_passenger"]["median_delta"], -25.0, abs_tol=1e-9)
    assert math.isclose(c3_t2320["passenger_day31_t4"]["median_delta"], 0.02, abs_tol=1e-9)
    assert math.isclose(c3_t2320["crew_day31_t4"]["median_delta"], -0.03, abs_tol=1e-9)
    assert math.isclose(c3_t2320["realized_gt_gen1_days"]["median_delta"], 0.1, abs_tol=1e-9)
    assert math.isclose(c3_t2320["realized_gt_gen2_plus_days"]["median_delta"], 0.1, abs_tol=1e-9)
    implied = report["contrasts"]["occupancy_rhythm_bridge"]["implied_theta_shifts_at_t2320"]["during_passenger"]
    assert implied["estimable"] is True
    assert implied["implied_theta_pct_shift"] > 0.0
    assert implied["equivalent_legacy_theta_pct_shift"] < 0.0

    primary = {row["name"]: row for row in report["primary_attribution"]["tests"]}
    assert set(primary) == {
        "c1_passenger_t4_sign",
        "c2_oa_main_during_passenger_sign",
        "c2_balcony_main_during_passenger_sign",
        "c2_interaction_during_passenger_sign",
        "c3_crew_t4_sign_t1944",
        "c3_crew_t4_sign_t2320",
        "c3_crew_t4_sign_t2768",
    }
    assert primary["c1_passenger_t4_sign"]["n_nonzero"] == CONTRAST1_N_SEEDS
    assert primary["c2_oa_main_during_passenger_sign"]["n_nonzero"] == CONTRAST2_N_SEEDS
    assert primary["c3_crew_t4_sign_t2320"]["n_nonzero"] == CONTRAST3_N_SEEDS
    assert primary["c1_passenger_t4_sign"]["direction"] == "negative"
    assert primary["c2_interaction_during_passenger_sign"]["direction"] == "positive"
    assert all(row["attribution_status"] == "large_consistent_attributed" for row in primary.values())
    assert all(row["holm_adjusted_p_value"] < 0.05 for row in primary.values())

    cells_by_block["c1_disembark_off_t2320"][0]["execution_provenance"]["engine_git_sha"] = "d" * 40
    untrusted = evaluate_regime1_covid(
        cells_by_block,
        design_path=DESIGN_PATH,
        campaign_path=pinned_path,
    )
    assert untrusted["valid"] is False
    assert any("engine_git_sha does not match campaign source SHA" in error for error in untrusted["errors"])

    provenance = cells_by_block["c1_disembark_off_t2320"][0]["execution_provenance"]
    provenance["engine_git_sha"] = TEST_ENGINE_GIT_SHA
    provenance["entrypoint"] = "malformed-not-a-mapping"
    malformed_provenance = evaluate_regime1_covid(
        cells_by_block,
        design_path=DESIGN_PATH,
        campaign_path=pinned_path,
    )
    assert malformed_provenance["valid"] is False
    assert any("entrypoint provenance missing or malformed" in error for error in malformed_provenance["errors"])


def test_readout_fails_closed_on_empty_or_incomplete_evidence() -> None:
    """Incomplete artifact sets suppress scientific decisions rather than emitting a normal report."""
    empty = evaluate_regime1_covid({}, design_path=DESIGN_PATH)
    assert empty["valid"] is False
    assert empty["status"] == "incomplete_or_invalid_evidence"
    assert empty["errors"]
    assert all(
        row["attribution_status"] == "incomplete_evidence"
        for row in empty["primary_attribution"]["tests"]
    )


def test_launch_gate_platform_resolution_matches_frozen_erratum() -> None:
    """Tier 2 resolves the corrected frozen design platform before any scenario-name fallback."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    block = spec["blocks"]["c3_bridge_empirical_t2320"]
    resolved = _resolve_platform_for_protocols(spec, design, None, REPO_ROOT, block=block)
    assert resolved == REPO_ROOT / "data" / "platforms" / "diamond_princess"


def test_full_four_tier_launch_gate_on_pinned_manifest() -> None:
    """Pinned copy of campaign.json passes all 4 Launch Gate tiers across all 3 contrasts."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "b" * 64
    pinned["engine_git_sha"] = "a" * 40
    pinned["lifecycle_status"] = "active"

    for bname in ("c1_disembark_on_t2320", "c2_vent_oa02_balc0_t2320", "c3_bridge_empirical_t2320"):
        report = run_launch_gate(
            "covid/regime1_exploratory_v1",
            pinned,
            block_name=bname,
            repo_root=REPO_ROOT,
            campaign_dir=CAMPAIGN_DIR,
            dry_run_epochs=1,
        )
        assert report.passed, f"Launch Gate failed on {bname}: {report}"


def _write_validated_canary_cell(
    cells_dir: Path,
    campaign_spec: dict[str, Any],
    seed: int,
    *,
    salt: int,
    infections_before_quarantine: int = 1,
    aboard_total: int = 3711,
) -> None:
    block_id = "c3_bridge_empirical_t2320"
    payload = _synthetic_founder_cell(
        block_id,
        seed,
        during_pax=240.0 + salt,
        capture=0.71,
        pax_t4=0.48,
        crew_t4=0.49,
        gt_days=5.3,
    )
    payload["campaign_id"] = CAMPAIGN_ID
    payload["regime1_design_sha256"] = regime1_design_sha256(DESIGN_PATH)
    payload["infections_before_quarantine"] = infections_before_quarantine
    payload["aboard_total"] = aboard_total
    payload["infections_total"] = max(20 + salt, infections_before_quarantine)
    payload["observables"]["recorded_onsets"] = 10 + salt
    payload["observables"]["campaign_specimens"] = 100
    args = campaign_spec["blocks"][block_id]["args"]
    payload["execution_provenance"] = {
        "engine_git_sha": campaign_spec["engine_git_sha"],
        "engine_tree_sha256": campaign_spec.get("engine_tree_sha256"),
        "campaign_image_digest": campaign_spec["image_digest"],
        "completed_at_utc": "2026-12-30T00:00:00+00:00",
        "entrypoint": {"block_args_sha256": _canonical_args_sha256(args)},
        "batch": {
            "job_id": f"job-{seed}",
            "job_queue": campaign_spec["queue"],
        },
    }
    out_dir = cells_dir / block_id
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"cell_{block_id}_{seed}.json").write_text(
        json.dumps(payload, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_platform_witness_canary_cohort(
    cells_dir: Path,
    campaign_spec: dict[str, Any],
    witness_mode: str,
) -> None:
    block_id = "c3_bridge_empirical_t2320"
    seeds = campaign_spec["blocks"][block_id]["seeds"][:20]
    for index, seed in enumerate(seeds):
        _write_validated_canary_cell(cells_dir, campaign_spec, seed, salt=index)
        if witness_mode == "measured":
            continue
        path = cells_dir / block_id / f"cell_{block_id}_{seed}.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        if witness_mode == "explicit":
            payload.pop("exposure_cap_status", None)
            payload["platform_fidelity"] = {"resolved_platform_id": "diamond_princess"}
        elif witness_mode == "mismatched":
            payload["exposure_cap_status"]["platform_id"] = "mega_cruise_5000"
        elif witness_mode == "missing":
            payload.pop("exposure_cap_status", None)
        elif witness_mode == "conflicting":
            payload["platform_fidelity"] = {"resolved_platform_id": "mega_cruise_5000"}
        elif witness_mode == "malformed":
            payload["exposure_cap_status"]["platform_id"] = None
        else:
            raise ValueError(f"unknown witness_mode {witness_mode!r}")
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def test_canary_validator_platform_witness_contract(tmp_path: Path) -> None:
    """Realized platform evidence must exist and agree with the frozen diamond_princess declaration."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")

    reports: dict[str, dict[str, Any]] = {}
    for witness_mode in ("measured", "explicit", "mismatched", "missing", "conflicting", "malformed"):
        cells_dir = tmp_path / f"cells_{witness_mode}"
        _write_platform_witness_canary_cohort(cells_dir, pinned, witness_mode)
        reports[witness_mode] = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)

    assert reports["measured"]["valid"] is True, reports["measured"]["errors"]
    assert reports["explicit"]["valid"] is True, reports["explicit"]["errors"]

    assert reports["mismatched"]["valid"] is False
    assert any(
        "realized platform 'mega_cruise_5000' does not match frozen platform 'diamond_princess'" in error
        for error in reports["mismatched"]["errors"]
    )
    assert reports["missing"]["valid"] is False
    assert any("missing realized platform evidence" in error for error in reports["missing"]["errors"])
    assert reports["conflicting"]["valid"] is False
    assert any("conflicting realized platform evidence" in error for error in reports["conflicting"]["errors"])
    assert reports["malformed"]["valid"] is False
    assert any("malformed realized platform evidence" in error for error in reports["malformed"]["errors"])


def test_canonical_canary_validator_receipt_and_fail_closed_missing_cell(tmp_path: Path) -> None:
    """Validator emits the canonical 20-cell nondegenerate receipt and rejects incomplete cohorts."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "b" * 64
    pinned["engine_git_sha"] = "a" * 40
    pinned["engine_tree_sha256"] = "c" * 64
    pinned["lifecycle_status"] = "active"
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")

    cells_dir = tmp_path / "cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    for index, seed in enumerate(seeds):
        _write_validated_canary_cell(cells_dir, pinned, seed, salt=index)
    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is True, report["errors"]
    assert report["errors"] == []
    assert report["cells_present"] == 20
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is True
    assert report["canary_duration_days"] == pytest.approx(35.0)
    assert report["pre_day16_attack_rate_median"] == pytest.approx(1.0 / 3711.0)
    assert report["max_pre_day16_attack_rate"] == pytest.approx(1.0 / 3711.0)
    assert report["pre_day16_attack_rate_upper_tail_count"] == 0
    assert report["pre_day16_attack_rate_upper_tail_seeds"] == []
    assert report["saturation_gate_statistic"] == "cohort_median_pre_day16_attack_rate"
    assert report["saturation_pre_day16_attack_rate_ceiling"] == pytest.approx(0.25)
    assert report["saturation_passed"] is True
    assert validate_multiday_canary_receipt(
        report,
        pinned,
        pinned["blocks"]["c3_bridge_empirical_t2320"],
        block_name="c3_bridge_empirical_t2320",
    ) == []
    assert report["campaign_image_digest"] == pinned["image_digest"]
    assert report["campaign_engine_git_sha"] == pinned["engine_git_sha"]
    assert report["campaign_engine_tree_sha256"] == pinned["engine_tree_sha256"]
    assert report["campaign_queue"] == pinned["queue"]
    assert report["campaign_s3_prefix"] == pinned["s3_prefix"]

    drifted = copy.deepcopy(pinned)
    drifted["saturation_canary_aggregation"]["statistic"] = "cohort_max"
    drifted_path = tmp_path / "campaign.drifted.json"
    drifted_path.write_text(json.dumps(drifted, indent=2) + "\n", encoding="utf-8")
    drifted_report = validate_regime1_artifacts(cells_dir, drifted_path, DESIGN_PATH)
    assert drifted_report["valid"] is False
    assert any("saturation_canary_aggregation" in error for error in drifted_report["errors"])

    legacy_prefix = copy.deepcopy(pinned)
    legacy_prefix["s3_prefix"] = "campaign/covid_regime1_exploratory_v1/"
    legacy_prefix_path = tmp_path / "campaign.legacy_prefix.json"
    legacy_prefix_path.write_text(json.dumps(legacy_prefix, indent=2) + "\n", encoding="utf-8")
    legacy_prefix_report = validate_regime1_artifacts(cells_dir, legacy_prefix_path, DESIGN_PATH)
    assert legacy_prefix_report["valid"] is False
    assert any("campaign s3_prefix" in error for error in legacy_prefix_report["errors"])

    incomplete_dir = tmp_path / "cells_incomplete"
    for index, seed in enumerate(seeds[:-1]):
        _write_validated_canary_cell(incomplete_dir, pinned, seed, salt=index)
    incomplete = validate_regime1_artifacts(incomplete_dir, pinned_path, DESIGN_PATH)
    assert incomplete["valid"] is False
    assert incomplete["canary_cells_validated"] == 19
    assert incomplete["canary_nondegenerate"] is False
    assert any("canonical canary cohort missing/invalid" in err for err in incomplete["errors"])


def test_canary_validator_gates_cohort_median_not_upper_tail(tmp_path: Path) -> None:
    """A multi-cell cohort can pass on median while upper-tail seeds remain visible diagnostics."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "upper_tail_cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    infection_counts = [900] * 18 + [1000, 1010]
    for index, (seed, infections) in enumerate(zip(seeds, infection_counts, strict=True)):
        _write_validated_canary_cell(
            cells_dir,
            pinned,
            seed,
            salt=index,
            infections_before_quarantine=infections,
        )

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is True, report["errors"]
    assert report["pre_day16_attack_rate_median"] == pytest.approx(900.0 / 3711.0)
    assert report["max_pre_day16_attack_rate"] == pytest.approx(1010.0 / 3711.0)
    assert report["max_pre_day16_attack_rate"] > 0.25
    assert report["pre_day16_attack_rate_upper_tail_count"] == 2
    assert report["pre_day16_attack_rate_upper_tail_seeds"] == seeds[-2:]
    assert report["saturation_passed"] is True
    assert validate_multiday_canary_receipt(
        report,
        pinned,
        pinned["blocks"]["c3_bridge_empirical_t2320"],
        block_name="c3_bridge_empirical_t2320",
    ) == []


def test_canary_validator_accepts_cohort_median_exactly_at_ceiling(tmp_path: Path) -> None:
    """The repaired boundary is inclusive: median exactly 0.25 passes and is not upper tail."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "boundary_median_cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    for index, seed in enumerate(seeds):
        at_boundary = index < 11
        _write_validated_canary_cell(
            cells_dir,
            pinned,
            seed,
            salt=index,
            infections_before_quarantine=1000 if at_boundary else 800,
            aboard_total=4000,
        )

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is True, report["errors"]
    assert report["pre_day16_attack_rate_median"] == pytest.approx(0.25)
    assert report["pre_day16_attack_rate_upper_tail_count"] == 0
    assert report["pre_day16_attack_rate_upper_tail_seeds"] == []
    assert report["saturation_passed"] is True


def test_canary_validator_fails_when_cohort_median_exceeds_ceiling(tmp_path: Path) -> None:
    """The multi-cell gate fails on cohort median even when some cells are below the ceiling."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "median_burnout_cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    infection_counts = [800] * 9 + [1000] * 11
    for index, (seed, infections) in enumerate(zip(seeds, infection_counts, strict=True)):
        _write_validated_canary_cell(
            cells_dir,
            pinned,
            seed,
            salt=index,
            infections_before_quarantine=infections,
        )

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is False
    assert report["pre_day16_attack_rate_median"] == pytest.approx(1000.0 / 3711.0)
    assert report["max_pre_day16_attack_rate"] == pytest.approx(1000.0 / 3711.0)
    assert report["pre_day16_attack_rate_upper_tail_count"] == 11
    assert report["saturation_passed"] is False
    assert any("cohort median pre-Day-16 AR" in error for error in report["errors"])
    assert any("saturation burnout" in error for error in report["errors"])


def test_operational_single_cell_saturation_uses_that_cell_value(tmp_path: Path) -> None:
    """In the one-cell operational cohort, the median is the single cell's value."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "single_burnout_cell"
    seed = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][0]
    _write_validated_canary_cell(
        cells_dir,
        pinned,
        seed,
        salt=0,
        infections_before_quarantine=1000,
    )

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH, mode="operational")
    assert report["valid"] is False
    assert report["pre_day16_attack_rate_median"] == pytest.approx(1000.0 / 3711.0)
    assert report["max_pre_day16_attack_rate"] == pytest.approx(1000.0 / 3711.0)
    assert report["pre_day16_attack_rate_upper_tail_count"] == 1
    assert report["saturation_passed"] is False
    assert any("cohort median pre-Day-16 AR" in error for error in report["errors"])


def test_operational_canary_validator_accepts_exactly_one_valid_cell(tmp_path: Path) -> None:
    """The one-child operational receipt no longer requires the future 20-cell cohort."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "operational_cells"
    seed = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][0]
    _write_validated_canary_cell(cells_dir, pinned, seed, salt=0)

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH, mode="operational")
    assert report["valid"] is True, report["errors"]
    assert report["validation_mode"] == "operational"
    assert report["cells_present"] == 1
    assert report["canary_cells_validated"] == 1
    assert report["canary_nondegenerate"] is False
    assert report["canary_duration_days"] == pytest.approx(35.0)
    assert report["saturation_passed"] is True
    assert validate_multiday_canary_receipt(
        report,
        pinned,
        pinned["blocks"]["c3_bridge_empirical_t2320"],
        block_name="c3_bridge_empirical_t2320",
    ) == []


def test_full_production_validator_requires_complete_frozen_census(tmp_path: Path) -> None:
    """A valid 20-cell canary cohort is not evidence that the 1,200-cell production census exists."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "canary_only_cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    for index, seed in enumerate(seeds):
        _write_validated_canary_cell(cells_dir, pinned, seed, salt=index)

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH, mode="full_production")
    assert report["valid"] is False
    assert report["validation_mode"] == "full_production"
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is True
    assert report["production_cells_expected"] == 1200
    assert report["production_cells_validated"] == 20
    assert any("full production census missing/invalid cells" in error for error in report["errors"])


def test_canary_validator_missing_saturation_evidence_fails_closed(tmp_path: Path) -> None:
    """Partial attack-rate evidence cannot pass even if its available aggregate is below limit."""
    pinned = _pinned_campaign_spec()
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")
    cells_dir = tmp_path / "partial_saturation_cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    for index, seed in enumerate(seeds):
        _write_validated_canary_cell(cells_dir, pinned, seed, salt=index)
    first_path = cells_dir / "c3_bridge_empirical_t2320" / f"cell_c3_bridge_empirical_t2320_{seeds[0]}.json"
    first = json.loads(first_path.read_text(encoding="utf-8"))
    del first["infections_before_quarantine"]
    first_path.write_text(json.dumps(first, indent=2) + "\n", encoding="utf-8")

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is False
    assert report["canary_cells_validated"] == 20
    assert report["canary_saturation_evidence_cells"] == 19
    assert report["pre_day16_attack_rate_median"] == pytest.approx(1.0 / 3711.0)
    assert report["saturation_passed"] is False
    assert any("attack-rate evidence present for 19/20 cells" in error for error in report["errors"])


def test_canary_validator_rejects_seed_relabelled_duplicate_payloads(tmp_path: Path) -> None:
    """Nondegeneracy ignores seed/provenance identity echoes, so copied cells cannot pass."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "b" * 64
    pinned["engine_git_sha"] = "a" * 40
    pinned["engine_tree_sha256"] = "c" * 64
    pinned["lifecycle_status"] = "active"
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")

    cells_dir = tmp_path / "duplicate_cells"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    for seed in seeds:
        _write_validated_canary_cell(cells_dir, pinned, seed, salt=0)
    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is False
    assert report["canary_cells_validated"] == 20
    assert report["canary_nondegenerate"] is False
    assert any("degenerate" in err for err in report["errors"])


def test_canary_validator_malformed_nested_seed_identity_fails_closed(tmp_path: Path) -> None:
    """Unhashable/non-scalar seed evidence is an invalid cell, never a validator crash."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "b" * 64
    pinned["engine_git_sha"] = "a" * 40
    pinned["engine_tree_sha256"] = "c" * 64
    pinned["lifecycle_status"] = "active"
    pinned_path = tmp_path / "campaign.pinned.json"
    pinned_path.write_text(json.dumps(pinned, indent=2) + "\n", encoding="utf-8")

    cells_dir = tmp_path / "cells_bad_seed_shape"
    seeds = pinned["blocks"]["c3_bridge_empirical_t2320"]["seeds"][:20]
    for index, seed in enumerate(seeds):
        _write_validated_canary_cell(cells_dir, pinned, seed, salt=index)
    bad_path = cells_dir / "c3_bridge_empirical_t2320" / f"cell_c3_bridge_empirical_t2320_{seeds[0]}.json"
    payload = json.loads(bad_path.read_text(encoding="utf-8"))
    payload["biology_seed"] = {"nested": seeds[0]}
    payload["cell"]["seed"] = [seeds[0]]
    payload["cell"]["biology_seed"] = {"nested": seeds[0]}
    bad_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    report = validate_regime1_artifacts(cells_dir, pinned_path, DESIGN_PATH)
    assert report["valid"] is False
    assert report["canary_cells_validated"] == 19
    assert any("payload seed values" in error for error in report["errors"])
    assert any("canonical canary cohort missing/invalid" in error for error in report["errors"])


def test_readout_counts_malformed_seed_as_incomplete_not_crash() -> None:
    """Malformed seed identity is audited as incomplete evidence rather than raising."""
    malformed = _synthetic_founder_cell(
        "c1_disembark_off_t2320",
        SEED_BASE,
        during_pax=240.0,
        capture=0.7,
        pax_t4=0.45,
        crew_t4=0.5,
        gt_days=5.2,
    )
    malformed["biology_seed"] = "not-a-seed"
    malformed["cell"]["seed"] = "not-a-seed"
    malformed["cell"]["biology_seed"] = "not-a-seed"
    report = evaluate_regime1_covid(
        {"c1_disembark_off_t2320": [malformed]},
        design_path=DESIGN_PATH,
    )
    assert report["valid"] is False
    assert any("missing a readable seed" in error for error in report["errors"])


def test_day31_t4_scope_rejects_crew_wave_goalpost_shift() -> None:
    """Day-34 crew-wave mixing is malformed evidence, not an alternative T4 definition."""
    cell = _synthetic_founder_cell(
        "c1_disembark_off_t2320",
        SEED_BASE,
        during_pax=240.0,
        capture=0.7,
        pax_t4=0.45,
        crew_t4=0.5,
        gt_days=5.2,
    )
    cell["mizumoto_day31_t4"]["crew_wave_excluded"] = False
    cell["role_stratified_day31"]["crew_wave_excluded"] = False
    issues = _cell_contract_issues(
        cell,
        "c1_disembark_off_t2320",
        BLOCK_SPECS["c1_disembark_off_t2320"],
    )
    assert any("crew_wave" in issue for issue in issues)


def test_worker_fails_closed_if_linked_design_control_bundle_drifts(tmp_path: Path) -> None:
    """The worker compares the linked frozen design against the exact agnostic-arm controls."""
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    design["base_arm_controls"]["within_host_correlation"] = 0.0
    drifted = tmp_path / "design.drifted.json"
    drifted.write_text(json.dumps(design), encoding="utf-8")
    with pytest.raises(ValueError, match="agnostic-arm control bundle"):
        build_regime1_covid_run_spec(
            "c1_disembark_off_t2320",
            SEED_BASE,
            regime1_design_path=drifted,
            num_epochs=0,
        )


def test_readout_cli_exits_nonzero_but_writes_invalid_report(tmp_path: Path) -> None:
    """Automation cannot mistake an incomplete reduction for a successful readout."""
    cells = tmp_path / "empty_cells"
    cells.mkdir()
    out = tmp_path / "readout.json"
    proc = subprocess.run(
        [
            sys.executable,
            "campaigns/covid/regime1_exploratory_v1/readout.py",
            "--cells-dir",
            str(cells),
            "--out",
            str(out),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["valid"] is False
    assert report["status"] == "incomplete_or_invalid_evidence"


def test_production_disembarkation_witness_scope_is_feb19_21_only() -> None:
    """Early DP milestones are common-mode; only Day 30/31/32 are forbidden in the off arm."""
    cell = _synthetic_founder_cell(
        "c1_disembark_off_t2320",
        SEED_BASE,
        during_pax=240.0,
        capture=0.7,
        pax_t4=0.45,
        crew_t4=0.5,
        gt_days=5.2,
    )
    clean = _cell_contract_issues(
        cell,
        "c1_disembark_off_t2320",
        BLOCK_SPECS["c1_disembark_off_t2320"],
    )
    assert clean == []
    inactive = copy.deepcopy(cell)
    inactive["quarantine_witness"]["activated"] = False
    inactive_issues = _cell_contract_issues(
        inactive,
        "c1_disembark_off_t2320",
        BLOCK_SPECS["c1_disembark_off_t2320"],
    )
    assert any("quarantine is not activated" in issue for issue in inactive_issues)
    fired = cell["regime1_witness"]["realized_disembarkation_telemetry"]["milestones_fired"]
    fired.append({"voyage_day": 30, "disembarked_at_milestone": 100, "crew_disembarked_at_milestone": 0})
    issues = _cell_contract_issues(
        cell,
        "c1_disembark_off_t2320",
        BLOCK_SPECS["c1_disembark_off_t2320"],
    )
    assert any("unexpected Feb 19-21" in issue for issue in issues)


def test_common_mode_baseline_balcony_ach_is_witness_validated() -> None:
    """C1/C3 omit the override but must still realize the frozen 4.0 ACH background."""
    cell = _synthetic_founder_cell(
        "c1_disembark_off_t2320",
        SEED_BASE,
        during_pax=240.0,
        capture=0.7,
        pax_t4=0.45,
        crew_t4=0.5,
        gt_days=5.2,
    )
    cell["regime1_witness"]["realized_balcony_ach"] = 2.0
    issues = _cell_contract_issues(
        cell,
        "c1_disembark_off_t2320",
        BLOCK_SPECS["c1_disembark_off_t2320"],
    )
    assert any("realized balcony ACH mismatch" in issue for issue in issues)
