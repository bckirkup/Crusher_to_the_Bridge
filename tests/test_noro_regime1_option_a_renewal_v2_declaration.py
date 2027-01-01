"""Declaration and seed-bank regression tests for the Regime 1 Option A v2 successor."""

from __future__ import annotations

import copy
import hashlib
import importlib.machinery
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from picard_framework.analysis.boarding_stream_probe import BoardingStreamProbe
from simulation_utils.launch_gate import run_tier1_manifest_gate
from simulation_utils.platform_complement import declared_complement
from simulation_utils.witness_digest import canonical_json

REPO_ROOT = Path(__file__).resolve().parents[1]
V1_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v1"
V2_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_option_a_renewal_v2"
CONTRACT_V2 = "crusher/scientific-realization-nondegeneracy/v2"


def _load_campaign_module(campaign_dir: Path, filename: str, mod_name: str) -> Any:
    saved_path = list(sys.path)
    missing = object()
    previous_runtime = sys.modules.get("_runtime", missing)
    sys.modules.pop("_runtime", None)
    try:
        if str(campaign_dir) not in sys.path:
            sys.path.insert(0, str(campaign_dir))
        spec = importlib.util.spec_from_file_location(mod_name, campaign_dir / filename)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if previous_runtime is missing:
            sys.modules.pop("_runtime", None)
        else:
            sys.modules["_runtime"] = previous_runtime


def _load_v2_module(filename: str, suffix: str) -> Any:
    return _load_campaign_module(V2_DIR, filename, f"test_noro_opt_a_v2_{suffix}")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _window_interval(window: dict[str, Any]) -> tuple[int, int]:
    return int(window["start_seed"]), int(window["end_seed"])


def _windows_overlap(first: dict[str, Any], second: dict[str, Any]) -> bool:
    first_start, first_end = _window_interval(first)
    second_start, second_end = _window_interval(second)
    return first_start <= second_end and second_start <= first_end


def _window_width(window: dict[str, Any]) -> int:
    start, end = _window_interval(window)
    return end - start + 1


def _all_boarding_windows(bundle: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    return [
        (hull, window)
        for hull, bank in sorted(bundle["renewal_boarding_banks"].items())
        for window in bank["windows"]
    ]


def _window_by_stratum(bank: dict[str, Any], stratum: str) -> dict[str, Any] | None:
    matches = [window for window in bank["windows"] if window["stratum"] == stratum]
    return matches[0] if matches else None


def _sha256_without_key(payload: dict[str, Any], key: str) -> str:
    copied = copy.deepcopy(payload)
    digest = copied.pop(key)
    return str(digest), hashlib.sha256(canonical_json(copied).encode("utf-8")).hexdigest()


def test_v2_campaign_declaration_shape_and_fail_closed_execution_boundary() -> None:
    design = _load_v2_module("design.py", "design_shape")
    spec = _load_json(V2_DIR / "campaign.json")
    manifest = _load_json(V2_DIR / "manifest.json")

    assert len(design.MATRIX) == 220
    assert design.FOOD_POSITIVE_CELL_COUNT == 50
    assert design.FOOD_NULL_CELL_COUNT == 10
    assert design.BOARDING_ACTIVE_CELL_COUNT == 150
    assert design.BOARDING_NULL_CELL_COUNT == 10
    cohort_counts = Counter(cell["cohort_type"] for cell in design.MATRIX)
    assert cohort_counts == {
        "food_only_receipt_conditioned": 50,
        "food_only_receipt_null": 10,
        "renewal_boarding_primary": 150,
        "renewal_boarding_null": 10,
    }
    stratum_counts = Counter(cell["stratum"] for cell in design.MATRIX)
    assert stratum_counts == {
        "shellfish": 20,
        "salad_leaf": 15,
        "fresh_produce": 15,
        "null": 10,
        "sym_founder_present": 100,
        "asym_only_founder": 50,
        "null_no_founder": 10,
    }

    block_sizes = {name: len(block["seeds"]) for name, block in spec["blocks"].items()}
    assert block_sizes == {
        "food_receipt_positive": 50,
        "food_receipt_null": 10,
        "renewal_boarding_active": 150,
        "renewal_boarding_null": 10,
    }
    matrix_indexes = sorted(
        index
        for block in spec["blocks"].values()
        for index in block["seeds"]
    )
    assert matrix_indexes == list(range(220))

    assert spec["name"] == "noro_regime1_option_a_renewal_v2"
    assert spec["scientific_payload_contract"] == CONTRACT_V2
    assert spec["governance"]["scientific_payload_contract"] == CONTRACT_V2
    assert manifest["scientific_payload_contract"] == CONTRACT_V2
    assert design.SCIENTIFIC_PAYLOAD_CONTRACT == CONTRACT_V2

    assert spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"
    assert spec["image_digest"] == "sha256:516e30d7f157815d933886618038a0e63060cd3f6e426885950e0017303999dc"
    assert spec["engine_git_sha"] == "c8be94500c2f3b858923a6641e5368c70195416c"
    assert spec["engine_tree_sha256"] == "c9c0338603df3ab6922787a619fbb92b9223b9a63c4c2629f0808917b2b0e84a"
    assert spec["require_image_digest"] is True
    assert spec["execution_lock"]["submission_blocked_until_image_digest_and_engine_git_sha_are_pinned"] is True
    assert spec["execution_lock"]["production_fanout_authorized"] is True
    assert spec["governance"]["aws_submission_authorized_by_this_declaration"] is False
    assert spec["governance"]["production_fanout_authorized_by_this_declaration"] is False
    assert spec["s3_prefix"] == "campaign/noro_regime1_option_a_renewal_v2/"
    assert spec["s3_prefix"] != "campaign/noro_regime1_option_a_renewal_v1/"
    prefix_collisions = []
    for other_path in sorted(REPO_ROOT.glob("campaigns/*/*/campaign.json")):
        if other_path == V2_DIR / "campaign.json":
            continue
        other_spec = _load_json(other_path)
        if other_spec.get("s3_prefix") == spec["s3_prefix"]:
            prefix_collisions.append(str(other_path.relative_to(REPO_ROOT)))
    assert prefix_collisions == []

    seed_bundle = _load_json(V2_DIR / "seed_bank.json")
    seed_governance = spec["governance"]["seed_bank_bundle"]
    assert seed_governance["file"] == "campaigns/noro/regime1_option_a_renewal_v2/seed_bank.json"
    assert seed_governance["schema_version"] == seed_bundle["schema_version"]
    assert seed_governance["bundle_sha256"] == seed_bundle["bundle_sha256"]
    assert seed_governance["food_bank_sha256"] == seed_bundle["food_receipt_bank"]["manifest_sha256"]

    for block in spec["blocks"].values():
        assert block["worker"] == "campaigns/noro/regime1_option_a_renewal_v2/cell.py"
        assert block["artifact"].startswith("r1norov2_cell_")
    first_run_id = design.run_id_for_cell(design.cell_for_index(0))
    assert first_run_id.startswith("r1optv2_")
    assert spec["governance"]["holdout_protections"] == design.HOLDOUT_PROTECTIONS


def test_v2_launch_gate_accepts_execution_pins_and_lock_copy_fails_closed() -> None:
    spec = _load_json(V2_DIR / "campaign.json")
    tier1 = run_tier1_manifest_gate(
        spec,
        "renewal_boarding_active",
        campaign_dir=V2_DIR,
        repo_root=REPO_ROOT,
    )
    pin_checks = [check for check in tier1.checks if check.name == "manifest_pins"]
    assert len(pin_checks) == 1
    assert pin_checks[0].passed is True
    non_pin_checks = [check for check in tier1.checks if check.name != "manifest_pins"]
    assert non_pin_checks
    assert all(check.passed for check in non_pin_checks)

    launcher_path = REPO_ROOT / "scripts" / "campaign"
    source_loader = importlib.machinery.SourceFileLoader(
        "test_v2_campaign_launcher",
        str(launcher_path),
    )
    loader_spec = importlib.util.spec_from_loader(source_loader.name, source_loader)
    assert loader_spec is not None
    launcher = importlib.util.module_from_spec(loader_spec)
    sys.modules[loader_spec.name] = launcher
    loader_spec.loader.exec_module(launcher)
    production_args = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=False,
        block="renewal_boarding_active",
        index=0,
    )
    launcher._enforce_execution_lock(production_args, spec, None)
    with pytest.raises(SystemExit, match="terminal lifecycle status"):
        launcher._enforce_campaign_submittable(spec)
    locked_spec = copy.deepcopy(spec)
    locked_spec["execution_lock"]["production_fanout_authorized"] = False
    with pytest.raises(SystemExit, match="production fan-out is not authorized"):
        launcher._enforce_execution_lock(production_args, locked_spec, None)


def test_v2_seed_bank_shape_hash_integrity_and_zero_epoch_contract() -> None:
    bundle = _load_json(V2_DIR / "seed_bank.json")
    manifest = _load_json(V2_DIR / "manifest.json")
    assert bundle["schema_version"] == "crusher/noro-regime1-option-a-renewal-v2-seed-bank-bundle/v1"
    assert bundle["bank_id"] == "noro-regime1-option-a-renewal-v2"
    assert bundle["bank_version"] == "v2"

    recorded, recomputed = _sha256_without_key(bundle, "bundle_sha256")
    assert recomputed == recorded
    food_bank = bundle["food_receipt_bank"]
    recorded_food, recomputed_food = _sha256_without_key(food_bank, "manifest_sha256")
    assert recomputed_food == recorded_food
    for bank in bundle["renewal_boarding_banks"].values():
        recorded_boarding, recomputed_boarding = _sha256_without_key(bank, "manifest_sha256")
        assert recomputed_boarding == recorded_boarding

    contract = food_bank["zero_epoch_contract"]
    assert contract["outcome_peeking"] == "impossible_by_contract"
    assert "no agents" in contract["meaning"]
    assert "no epoch loop" in contract["meaning"]
    assert "no movement/contact/infection process" in contract["meaning"]

    expected_food_counts = {"shellfish": 4, "salad_leaf": 3, "fresh_produce": 3, "null": 2}
    assert {
        window["stratum"]: window["selected_count"]
        for window in food_bank["windows"]
    } == expected_food_counts
    for window in food_bank["windows"]:
        start, end = _window_interval(window)
        assert len(window["selected_seeds"]) == int(window["quota"])
        assert len(set(window["selected_seeds"])) == int(window["quota"])
        assert all(start <= int(seed) <= end for seed in window["selected_seeds"])

    for hull, bank in bundle["renewal_boarding_banks"].items():
        active_windows = [
            window for window in bank["windows"] if window["stratum"] != "null_no_founder"
        ]
        assert [window["selected_count"] for window in active_windows] == [20, 10]
        expected_null = hull in {"expedition_cruise_450", "classic_cruise_1900"}
        null_window = _window_by_stratum(bank, "null_no_founder")
        assert (null_window is not None) is expected_null
        if null_window is not None:
            assert null_window["selected_count"] == 5
        for window in bank["windows"]:
            start, end = _window_interval(window)
            assert len(window["selected_seeds"]) == int(window["quota"])
            assert len(set(window["selected_seeds"])) == int(window["quota"])
            assert all(start <= int(seed) <= end for seed in window["selected_seeds"])

    frozen_contract = manifest["zero_epoch_seed_bank_contract"]
    actual_food_windows = {
        str(window["stratum"]): [int(window["start_seed"]), int(window["end_seed"])]
        for window in food_bank["windows"]
    }
    assert actual_food_windows == frozen_contract["food_scan_windows"]
    actual_boarding_windows = {
        hull: {
            str(window["stratum"]): [int(window["start_seed"]), int(window["end_seed"])]
            for window in bank["windows"]
        }
        for hull, bank in bundle["renewal_boarding_banks"].items()
    }
    assert actual_boarding_windows == frozen_contract["boarding_scan_windows_by_hull"]


def test_v2_seed_windows_are_disjoint_from_v1_and_at_least_v1_width() -> None:
    v1 = _load_json(V1_DIR / "seed_bank.json")
    v2 = _load_json(V2_DIR / "seed_bank.json")

    for v2_window in v2["food_receipt_bank"]["windows"]:
        for v1_window in v1["food_receipt_bank"]["windows"]:
            assert not _windows_overlap(v2_window, v1_window)
        matching_v1 = _window_by_stratum(v1["food_receipt_bank"], str(v2_window["stratum"]))
        assert matching_v1 is not None
        assert _window_width(v2_window) >= _window_width(matching_v1)

    v2_boarding = _all_boarding_windows(v2)
    v1_boarding = _all_boarding_windows(v1)
    for _, v2_window in v2_boarding:
        for _, v1_window in v1_boarding:
            assert not _windows_overlap(v2_window, v1_window)

    for hull, v2_bank in v2["renewal_boarding_banks"].items():
        v1_bank = v1["renewal_boarding_banks"][hull]
        for v2_window in v2_bank["windows"]:
            matching_v1 = _window_by_stratum(v1_bank, str(v2_window["stratum"]))
            assert matching_v1 is not None
            assert _window_width(v2_window) >= _window_width(matching_v1)

    ordered_windows = sorted(
        (window for _, window in v2_boarding),
        key=lambda window: int(window["start_seed"]),
    )
    for left, right in zip(ordered_windows, ordered_windows[1:]):
        assert int(left["end_seed"]) < int(right["start_seed"])


def test_v1_v2_seed_bank_complements_match_locked_platform_declarations() -> None:
    generators = (
        _load_campaign_module(V1_DIR, "generate_seed_bank.py", "test_v1_seed_generator_complement"),
        _load_v2_module("generate_seed_bank.py", "seed_generator_complement"),
    )
    bundles = (
        _load_json(V1_DIR / "seed_bank.json"),
        _load_json(V2_DIR / "seed_bank.json"),
    )
    for generator, bundle in zip(generators, bundles):
        for hull, n_pax, n_crew in generator.HULL_COMPLEMENTS:
            assert (n_pax, n_crew) == declared_complement(hull)
            probe = bundle["renewal_boarding_banks"][hull]["probe"]
            assert int(probe["n_pax"]) == n_pax
            assert int(probe["n_crew"]) == n_crew


@pytest.mark.parametrize(
    ("campaign_dir", "suffix"),
    ((V1_DIR, "v1_archived_weights"), (V2_DIR, "v2_archived_weights")),
)
def test_archived_row_complement_controls_renewal_importance_weights(
    campaign_dir: Path,
    suffix: str,
) -> None:
    reducer = _load_campaign_module(campaign_dir, "reduce.py", f"test_reducer_{suffix}")
    design = _load_campaign_module(campaign_dir, "design.py", f"test_design_{suffix}")
    hull = "classic_cruise_1900"
    rows: list[dict[str, Any]] = []
    for stratum, count in (("sym_founder_present", 2), ("asym_only_founder", 2)):
        for replicate in range(count):
            rows.append({
                "cohort_type": "renewal_boarding_primary",
                "hull_label": hull,
                "stratum": stratum,
                "seed": 410001 + replicate,
                "vsp_posted": True,
                "n_pax": 1340,
                "n_crew": 560,
                "reported_pax": 41,
                "reported_crew": 3,
                "a5_posted": 2.0,
                "a3_1_pre_censoring_age_reportable": 0.4,
                "a3_2_onboard_right_censored": 0.3,
                "ever_infected": 50,
                "ever_ill": 30,
            })

    report = reducer.build_renewal_boarding_report(rows, [], n_bootstrap=20)
    actual = report["per_hull"][hull]["analytic_stratum_probabilities"]
    bank_probe = dict(design.RENEWAL_BOARDING_BANKS[hull]["probe"])
    archived_probe = BoardingStreamProbe(
        hull_label=hull,
        pathogen_id=str(bank_probe["pathogen_id"]),
        n_pax=1340,
        n_crew=560,
        symptomatic_stream=bool(bank_probe["symptomatic_stream"]),
        p_sym_pax=float(bank_probe["p_sym_pax"]),
        p_sym_crew=float(bank_probe["p_sym_crew"]),
        p_asym_pax=float(bank_probe["p_asym_pax"]),
        p_asym_crew=float(bank_probe["p_asym_crew"]),
        day=int(bank_probe.get("day", 0)),
    )
    expected = archived_probe.analytic_stratum_probabilities()
    for stratum, probability in expected.items():
        assert actual[stratum] == pytest.approx(probability)
    current_bank = design.RENEWAL_BOARDING_BANKS[hull]["pooled"]["analytic_stratum_probabilities"]
    assert abs(actual["sym_founder_present"] - float(current_bank["sym_founder_present"])) > 1e-4

    mixed_rows = copy.deepcopy(rows)
    mixed_rows[0]["n_pax"] = 1350
    with pytest.raises(RuntimeError, match="mix complements"):
        reducer.build_renewal_boarding_report(mixed_rows, [], n_bootstrap=20)


@pytest.mark.parametrize(
    ("campaign_dir", "suffix", "artifact_name", "report_name"),
    (
        (V1_DIR, "v1_preflight", "r1noro_cell_{index:03d}.json", "regime1_noro_exploratory_evaluation.json"),
        (V2_DIR, "v2_preflight", "r1norov2_cell_{index:03d}.json", "regime1_option_a_renewal_v2_evaluation.json"),
    ),
)
def test_mixed_complement_preflight_preserves_existing_report(
    tmp_path: Path,
    campaign_dir: Path,
    suffix: str,
    artifact_name: str,
    report_name: str,
) -> None:
    reducer = _load_campaign_module(campaign_dir, "reduce.py", f"test_reducer_{suffix}")
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"
    input_dir.mkdir()
    output_dir.mkdir()
    for index, n_pax in enumerate((1340, 1350)):
        payload = {
            "matrix_index": index,
            "row": {
                "cohort_type": "renewal_boarding_primary",
                "hull_label": "classic_cruise_1900",
                "stratum": "sym_founder_present",
                "n_pax": n_pax,
                "n_crew": 560,
            },
        }
        (input_dir / artifact_name.format(index=index)).write_text(
            json.dumps(payload),
            encoding="utf-8",
        )
    report_path = output_dir / report_name
    report_path.write_text("prior report\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="mix complements"):
        reducer.reduce_directory(input_dir, output_dir, n_bootstrap=20)

    assert report_path.read_text(encoding="utf-8") == "prior report\n"


def test_zero_epoch_probes_replay_selected_seeds_deterministically() -> None:
    generator = _load_v2_module("generate_seed_bank.py", "seed_probe_determinism")
    bundle = _load_json(V2_DIR / "seed_bank.json")

    food_probe = generator.production_food_probe()
    for window in bundle["food_receipt_bank"]["windows"]:
        seed = int(window["selected_seeds"][0])
        observed = food_probe.probe_seed(seed)
        replayed = food_probe.probe_seed(seed)
        assert replayed == observed

    for hull, n_pax, n_crew in generator.HULL_COMPLEMENTS:
        boarding_probe = generator.production_boarding_probe(hull, n_pax, n_crew)
        first_window = bundle["renewal_boarding_banks"][hull]["windows"][0]
        seed = int(first_window["selected_seeds"][0])
        observed = boarding_probe.probe_seed(seed)
        replayed = boarding_probe.probe_seed(seed)
        assert replayed == observed


@pytest.mark.slow
def test_committed_seed_bank_matches_deterministic_regeneration() -> None:
    generator = _load_v2_module("generate_seed_bank.py", "seed_regeneration")
    committed = _load_json(V2_DIR / "seed_bank.json")
    assert generator.generate_manifest() == committed


def _synthetic_boarding_payload(
    index: int,
    seed: int,
    *,
    sym_pax: int,
) -> dict[str, Any]:
    return {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-cell/v1",
        "matrix_index": index,
        "cell": {
            "cohort_type": "renewal_boarding_primary",
            "arm_id": "N1_hand_wash",
            "hull_label": "expedition_cruise_450",
            "seed": seed,
        },
        "row": {
            "ever_infected": 0,
            "ever_ill": 0,
            "reported_total": 0,
        },
        "config_witness": {},
        "diagnostics": {
            "boarding_count_stream_witness": {
                "sym_pax": sym_pax,
                "asym_pax": 0,
                "sym_crew": 0,
                "asym_crew": 0,
                "sym_total": sym_pax,
                "asym_total": 0,
                "total_boarded_drawn": sym_pax,
            },
        },
    }


def test_v2_artifact_readers_use_v2_prefixes(tmp_path: Path) -> None:
    validate = _load_v2_module("validate.py", "validate_artifact_prefix")
    reduce = _load_v2_module("reduce.py", "reduce_artifact_prefix")
    entry = _load_v2_module("entry.py", "entry_artifact_prefix")
    (tmp_path / "r1noro_cell_000.json").write_text(
        json.dumps({"matrix_index": 0}),
        encoding="utf-8",
    )
    (tmp_path / "r1norov2_cell_001.json").write_text(
        json.dumps({"matrix_index": 1, "row": {}}),
        encoding="utf-8",
    )

    cells, errors = validate.load_artifact_directory(tmp_path)
    assert errors == []
    assert sorted(cells) == [1]
    assert sorted(reduce.load_artifacts(tmp_path)) == [1]

    command, artifact, extra = entry.build_argv(
        object(),
        {"worker": "campaigns/noro/regime1_option_a_renewal_v2/cell.py"},
        60,
        tmp_path,
    )
    assert artifact == tmp_path / "r1norov2_cell_060.json"
    assert len(extra) == 1
    assert extra[0].name.startswith("r1optv2_renewal_boarding_primary_sym_founder_present_")
    assert "--matrix-index" in command
    assert command[command.index("--matrix-index") + 1] == "60"


def test_v2_inherited_reducer_uses_v2_loader_and_restores_binding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reduce = _load_v2_module("reduce.py", "reduce_loader_binding")
    (tmp_path / "r1noro_cell_000.json").write_text(
        json.dumps({"matrix_index": 0}),
        encoding="utf-8",
    )
    (tmp_path / "r1norov2_cell_001.json").write_text(
        json.dumps({"matrix_index": 1}),
        encoding="utf-8",
    )
    original_loader = reduce._impl.load_artifacts
    sentinel = {"evaluation": {}}
    loaded_indexes: list[int] = []

    def fake_reduce_directory(*args: Any, **kwargs: Any) -> dict[str, Any]:
        del args, kwargs
        loaded_indexes.extend(sorted(reduce._impl.load_artifacts(tmp_path)))
        return sentinel

    monkeypatch.setattr(reduce._impl, "reduce_directory", fake_reduce_directory)
    result = reduce._run_inherited_reduce(
        tmp_path,
        tmp_path,
        allow_partial=False,
        allow_short_epochs=False,
        n_bootstrap=0,
    )
    assert result is sentinel
    assert loaded_indexes == [1]
    assert reduce._impl.load_artifacts is original_loader


def test_v2_reducer_refuses_legacy_output_collisions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reduce = _load_v2_module("reduce.py", "reduce_output_collision")
    inherited_summary = tmp_path / "regime1_noro_exploratory_summary.csv"
    inherited_summary.write_text("legacy,report\n", encoding="utf-8")
    called: list[bool] = []

    def unexpected_reduce(*args: Any, **kwargs: Any) -> dict[str, Any]:
        del args, kwargs
        called.append(True)
        return {}

    monkeypatch.setattr(reduce, "_run_inherited_reduce", unexpected_reduce)
    with pytest.raises(RuntimeError, match="refusing to overwrite inherited"):
        reduce.reduce_directory(tmp_path, tmp_path, n_bootstrap=0)
    assert called == []
    assert inherited_summary.read_text(encoding="utf-8") == "legacy,report\n"


def test_v2_reducer_output_names_are_campaign_scoped(tmp_path: Path) -> None:
    reduce = _load_v2_module("reduce.py", "reduce_output_names")
    inherited_summary = tmp_path / "regime1_noro_exploratory_summary.csv"
    inherited_evaluation = tmp_path / "regime1_noro_exploratory_evaluation.json"
    inherited_summary.write_text("column\n", encoding="utf-8")
    inherited_evaluation.write_text("{}\n", encoding="utf-8")
    report: dict[str, Any] = {}

    reduce._rename_inherited_outputs(tmp_path, report)
    assert not inherited_summary.exists()
    assert not inherited_evaluation.exists()
    assert (tmp_path / "regime1_option_a_renewal_v2_summary.csv").is_file()
    assert report["summary_csv"] == str(tmp_path / "regime1_option_a_renewal_v2_summary.csv")


def test_v2_contract_is_declared_and_emitted_for_independent_realizations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate = _load_v2_module("validate.py", "validate_contract_emission")
    monkeypatch.setattr(validate, "validate_cell_payload", lambda *args, **kwargs: [])
    cells = {
        60: _synthetic_boarding_payload(60, 500008, sym_pax=1),
        61: _synthetic_boarding_payload(61, 500011, sym_pax=2),
    }

    receipt = validate.validate_cells(
        cells,
        2,
        expected_indexes=(60, 61),
        operational_receipt=True,
    )
    assert receipt["valid"] is True
    assert receipt["canary_nondegenerate"] is True
    assert receipt["scientific_payload_contract"] == CONTRACT_V2

    canonicalizer = validate._declared_scientific_payload_canonicalizer()
    assert canonicalizer is validate._base.canonical_scientific_payload_realization_v2
    assert canonicalizer(cells[60]) != canonicalizer(cells[61])


def test_v2_copied_input_plus_outcome_realization_remains_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate = _load_v2_module("validate.py", "validate_copied_realization")
    monkeypatch.setattr(validate, "validate_cell_payload", lambda *args, **kwargs: [])
    first = _synthetic_boarding_payload(60, 500008, sym_pax=1)
    copied = _synthetic_boarding_payload(61, 500011, sym_pax=1)

    receipt = validate.validate_cells(
        {60: first, 61: copied},
        2,
        expected_indexes=(60, 61),
        operational_receipt=True,
    )
    assert receipt["valid"] is False
    assert "scientific payload hashes are duplicated across cells" in receipt["errors"]
    assert receipt["scientific_payload_contract"] == CONTRACT_V2


def test_unknown_successor_contract_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    validate = _load_v2_module("validate.py", "validate_unknown_contract")
    monkeypatch.setattr(
        validate,
        "_load_this_campaign_spec",
        lambda: {"scientific_payload_contract": "crusher/unregistered-contract/v0"},
    )
    with pytest.raises(RuntimeError, match="unsupported scientific_payload_contract"):
        validate._declared_scientific_payload_canonicalizer()


def test_v1_legacy_contract_remains_undeclared_and_unmodified() -> None:
    v1_validate = _load_campaign_module(
        V1_DIR,
        "validate.py",
        "test_noro_opt_a_v1_legacy_validate",
    )
    v1_spec = _load_json(V1_DIR / "campaign.json")
    assert "scientific_payload_contract" not in v1_spec
    assert v1_validate._declared_scientific_payload_canonicalizer() is None
    assert v1_spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"
    assert v1_spec["s3_prefix"] == "campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/"


def _minimal_lineage_inputs(tmp_path: Path, artifact_job_id: str) -> tuple[Path, Path]:
    block = "food_receipt_positive"
    artifact_root = tmp_path / "artifacts"
    artifact_dir = artifact_root / block
    artifact_dir.mkdir(parents=True)
    (artifact_dir / "r1norov2_cell_000.json").write_text(
        json.dumps({"execution_provenance": {"batch": {"job_id": artifact_job_id, "job_attempt": 1}}}),
        encoding="utf-8",
    )
    batch_report = {
        "submissions": [
            {
                "stage": "production",
                "block": block,
                "job_id": "prod-job",
                "array_size": 50,
                "children": [
                    {
                        "job_id": "prod-child",
                        "array_index": 0,
                        "matrix_index": 0,
                        "status": "SUCCEEDED",
                        "attempts": [{"log_stream": "prod-stream"}],
                    },
                ],
            },
            {
                "stage": "canary",
                "block": block,
                "job_id": "canary-job",
                "array_size": 5,
                "children": [
                    {
                        "job_id": "canary-child",
                        "array_index": 0,
                        "matrix_index": 0,
                        "status": "SUCCEEDED",
                        "attempts": [{"log_stream": "canary-stream"}],
                    },
                ],
            },
        ],
    }
    batch_path = tmp_path / "batch_report.json"
    batch_path.write_text(json.dumps(batch_report), encoding="utf-8")
    return batch_path, artifact_root


def _run_minimal_lineage_report(
    evidence: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    artifact_job_id: str,
    fetch_logs: bool,
) -> dict[str, Any]:
    batch_path, artifact_root = _minimal_lineage_inputs(tmp_path, artifact_job_id)
    captured: dict[str, Any] = {}
    monkeypatch.setattr(evidence, "write_json", lambda path, payload: captured.setdefault("report", payload))
    args = SimpleNamespace(
        batch_report=batch_path,
        artifact_root=artifact_root,
        target_stage="production",
        fetch_logs=fetch_logs,
        output=tmp_path / "lineage.json",
        profile="picard",
        region="us-east-1",
    )
    assert evidence.lineage_report(args) == 2
    return captured["report"]


def test_v2_lineage_report_fails_closed_when_production_children_are_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_v2_module("execution_evidence.py", "execution_evidence_missing_targets")
    report = _run_minimal_lineage_report(
        evidence,
        tmp_path,
        monkeypatch,
        artifact_job_id="prod-job:0",
        fetch_logs=False,
    )

    assert len(report["rows"]) == 220
    assert report["rows"][0]["execution_credit"] == "newly_executed"
    missing = [row for row in report["rows"] if row["execution_credit"] == "missing_production_target"]
    assert len(missing) == 219
    assert all(row["lineage_exception"] == "missing production child target" for row in missing)
    assert report["summary"]["lineage_exception_count"] == 219


def test_v2_lineage_report_does_not_count_unverified_completion_skip_as_reuse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_v2_module("execution_evidence.py", "execution_evidence_unverified_skip")
    report = _run_minimal_lineage_report(
        evidence,
        tmp_path,
        monkeypatch,
        artifact_job_id="canary-job:0",
        fetch_logs=False,
    )

    row = report["rows"][0]
    assert row["execution_credit"] == "unverified_completion_marker_reuse"
    assert row["completion_marker_skip"] is True
    assert row["completion_marker_skip_verified"] is False
    assert row["completion_marker_skip_line"] is None
    assert row["lineage_exception"] == "completion-marker reuse was not verified in the production child log"
    assert report["summary"]["execution_credit_counts"]["unverified_completion_marker_reuse"] == 1
    assert report["summary"]["reused_completion_marker_count"] == 0


def test_v2_lineage_report_counts_logged_completion_skip_as_reuse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_v2_module("execution_evidence.py", "execution_evidence_verified_skip")

    class FakeLogs:
        def get_log_events(self, **kwargs: Any) -> dict[str, Any]:
            del kwargs
            return {"events": [{"message": "SKIP r1norov2_cell_000.json already uploaded"}]}

    monkeypatch.setattr(evidence, "aws_client", lambda *args, **kwargs: FakeLogs())
    report = _run_minimal_lineage_report(
        evidence,
        tmp_path,
        monkeypatch,
        artifact_job_id="canary-job:0",
        fetch_logs=True,
    )

    row = report["rows"][0]
    assert row["execution_credit"] == "reused_completion_marker"
    assert row["completion_marker_skip_verified"] is True
    assert "already uploaded" in row["completion_marker_skip_line"]
    assert report["summary"]["execution_credit_counts"]["reused_completion_marker"] == 1


def test_v2_lineage_report_canary_stage_matches_operational_and_scientific_names(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_v2_module("execution_evidence.py", "execution_evidence_canary_stage_aliases")
    submissions = []

    def add_array(block: str, stage: str, matrix_indexes: list[int]) -> None:
        submissions.append(
            {
                "stage": stage,
                "block": block,
                "job_id": f"{stage}-{block}",
                "array_size": len(matrix_indexes),
                "children": [
                    {
                        "job_id": f"{stage}-{block}-{array_index}",
                        "array_index": array_index,
                        "matrix_index": matrix_index,
                        "status": "SUCCEEDED",
                        "attempts": [{"log_stream": "stream"}],
                    }
                    for array_index, matrix_index in enumerate(matrix_indexes)
                ],
            },
        )

    campaign_spec = _load_json(V2_DIR / "campaign.json")
    add_array("food_receipt_positive", "operational_array5", campaign_spec["blocks"]["food_receipt_positive"]["seeds"][:5])
    add_array("food_receipt_null", "operational_array5", campaign_spec["blocks"]["food_receipt_null"]["seeds"][:5])
    add_array("renewal_boarding_active", "scientific_array24", campaign_spec["blocks"]["renewal_boarding_active"]["seeds"][:24])
    add_array("renewal_boarding_null", "operational_array5", campaign_spec["blocks"]["renewal_boarding_null"]["seeds"][:5])
    batch_path = tmp_path / "canary_batch.json"
    batch_path.write_text(json.dumps({"submissions": submissions}), encoding="utf-8")
    captured: dict[str, Any] = {}
    monkeypatch.setattr(evidence, "write_json", lambda path, payload: captured.setdefault("report", payload))
    args = SimpleNamespace(
        batch_report=batch_path,
        artifact_root=tmp_path / "empty-artifacts",
        target_stage="canary",
        fetch_logs=False,
        output=tmp_path / "lineage.json",
        profile="picard",
        region="us-east-1",
    )

    assert evidence.lineage_report(args) == 2
    report = captured["report"]
    assert len(report["rows"]) == 39
    assert not any(row["execution_credit"] == "missing_production_target" for row in report["rows"])
    assert all(row["execution_credit"] == "missing_artifact" for row in report["rows"])


def test_v2_cost_report_includes_missing_artifact_child_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _load_v2_module("execution_evidence.py", "execution_evidence_missing_artifact_cost")
    batch_path = tmp_path / "batch.json"
    batch_path.write_text(
        json.dumps(
            {
                "submissions": [
                    {
                        "stage": "production",
                        "block": "food_receipt_positive",
                        "job_id": "prod-job",
                        "created_at_ms": 0,
                        "children": [
                            {
                                "matrix_index": 0,
                                "started_at_ms": 0,
                                "stopped_at_ms": 3_600_000,
                                "attempts": [{"started_at_ms": 0, "stopped_at_ms": 3_600_000}],
                            },
                        ],
                    },
                ],
            },
        ),
        encoding="utf-8",
    )
    lineage_path = tmp_path / "lineage.json"
    lineage_path.write_text(
        json.dumps({"rows": [{"matrix_index": 0, "execution_credit": "missing_artifact"}]}),
        encoding="utf-8",
    )
    captured: dict[str, Any] = {}
    monkeypatch.setattr(evidence, "write_json", lambda path, payload: captured.setdefault("report", payload))
    args = SimpleNamespace(batch_report=batch_path, lineage_report=lineage_path, output=tmp_path / "cost.json")

    assert evidence.cost_report(args) == 0
    report = captured["report"]
    assert report["lineage"]["unclassified_lineage_runtime_hours"] == pytest.approx(1.0)
    assert report["all_production_child_direct_slot_cost_including_noops_usd"] == pytest.approx([0.02, 0.04])
