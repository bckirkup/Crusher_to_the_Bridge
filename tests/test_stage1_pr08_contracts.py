"""Stage 1 PR-08 contract tests: ADV-025 fail-closed guards, SOP IDs, and ADV-024 parity."""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from crusher_labs.cost_ledger import CostLedger
from crusher_labs.instrument_turnaround import KNOWN_TURNAROUND_INSTRUMENTS
from crusher_labs.protocol_engine import (
    ProtocolEngine,
    UnknownProtocolError,
    load_protocols,
)
from decision_engine.actions import ActionEnvelope
from engines.rhythm_layer import RhythmLayer
from engines.scenario_schedule import ScenarioSchedule, ScheduledProtocol
from engines.sim_clock import SimClock
from engines.transmission_core import platform_in_exposure_cap_scope
from orchestrator_epoch import resolve_close_zones
from orchestrator_init import (
    _resolve_nominal_role_allocation,
    build_engine,
    initialize_ship_graph,
    load_spatial_layout,
)
from orchestrator_types import SimulationState
from picard_framework.analysis.boundary.campaign import run_campaign
from picard_framework.analysis.boundary.decision_model import run_monte_carlo
from picard_framework.analysis.boundary.posterior_lookup import (
    OutbreakSurface,
    load_fixture_surface,
    load_outbreak_surface,
    load_stan_surface,
)
from picard_framework.analysis.boundary.report import write_report
from picard_framework.analysis.boundary.run_decision_model import main as run_decision_main
from picard_framework.run_spec import PicardRunSpec
from picard_framework.simulation.action_applier import apply_action_envelope
from picard_framework.simulation.ship_simulation import ShipSimulation
from simulation_utils.calibration_status import (
    RESEARCH_ONLY_BANNER,
    SYNTHETIC_FIXTURE_BANNER,
    MissingSurfaceKeyError,
    WithdrawnBaselineError,
    calibration_provenance_envelope,
    check_baseline_not_withdrawn,
    extract_calibration_status,
    inspect_telemetry_calibration,
)
from simulation_utils.platform_complement import (
    allocate_nominal_agent_classes,
    declared_complement,
    declaring_platforms,
    nominal_complement_from_layout,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


# ---------------------------------------------------------------------------
# 1. ADV-025: Fail-closed withdrawn baselines & cross-pathogen fallbacks
# ---------------------------------------------------------------------------


def _sample_curves() -> dict[tuple[str, str, str], dict[str, list[float]]]:
    return {
        ("mega", "norovirus", "vsp"): {
            "k": [0.0, 1.0, 5.0],
            "P_trigger": [0.0, 0.25, 0.85],
            "E_AR": [0.0, 0.03, 0.14],
            "P_accel": [0.0, 0.10, 0.50],
            "E_cost_onboard": [0.0, 200_000.0, 1_500_000.0],
        }
    }


def _sample_scenario(pathogen: str = "norovirus") -> dict[str, Any]:
    return {
        "scenario_id": f"test_{pathogen}_P2",
        "platform_class": "mega",
        "pathogen": pathogen,
        "baseline_response": "vsp",
        "policy": "P2",
        "N": 4000,
        "pi_inf": 0.002,
        "u": 0.5,
        "se_pre": 0.7,
        "sp_pre": 0.98,
        "p_admit_given_neg": 0.0,
        "c_screen_per_pax": 5.0,
        "c_fp_per_pax": 150.0,
        "c_vsp_trigger": 500_000.0,
        "c_case": 1000.0,
        "c_accel": 250_000.0,
    }


def test_outbreak_surface_fails_closed_on_missing_pathogen_key() -> None:
    surface = OutbreakSurface(curves=_sample_curves(), source="unit:test")
    pt = surface.lookup(
        platform_class="mega",
        pathogen="norovirus",
        baseline_response="vsp",
        k=1.0,
    )
    assert pt.p_trigger == pytest.approx(0.25)

    with pytest.raises(MissingSurfaceKeyError):
        surface.lookup(
            platform_class="mega",
            pathogen="covid19",
            baseline_response="vsp",
            k=1.0,
        )

    with pytest.raises(MissingSurfaceKeyError):
        surface.lookup(
            platform_class="expedition",
            pathogen="norovirus",
            baseline_response="vsp",
            k=1.0,
        )


def test_outbreak_surface_fails_closed_on_withdrawn_baseline() -> None:
    surface_withdrawn = OutbreakSurface(
        curves=_sample_curves(),
        source="stan:withdrawn_fit",
        calibration_status="withdrawn",
        withdrawn=True,
        withdrawn_reason="ADV-049 open ledger withdrawal",
    )
    with pytest.raises(WithdrawnBaselineError):
        surface_withdrawn.lookup(
            platform_class="mega",
            pathogen="norovirus",
            baseline_response="vsp",
            k=1.0,
        )

    surface_curve_withdrawn = OutbreakSurface(
        curves=_sample_curves(),
        source="stan:partial_fit",
        curve_metadata={
            ("mega", "norovirus", "vsp"): {
                "calibration_status": "withdrawn",
                "withdrawn_reason": "norovirus_open_ledger",
            }
        },
    )
    with pytest.raises(WithdrawnBaselineError):
        surface_curve_withdrawn.lookup(
            platform_class="mega",
            pathogen="norovirus",
            baseline_response="vsp",
            k=1.0,
        )


def test_load_outbreak_surface_auto_fails_closed_without_stan_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    empty_stan = tmp_path / "stan_empty"
    empty_stan.mkdir()

    with pytest.raises(FileNotFoundError):
        load_outbreak_surface(lookup="auto", stan_fit_dir=str(empty_stan))

    fixture_surface = load_outbreak_surface(
        lookup="auto",
        stan_fit_dir=str(empty_stan),
        allow_fixture_fallback=True,
    )
    assert fixture_surface.source.startswith("fixture:")
    assert fixture_surface.calibration_status == "synthetic_fixture"


def test_load_stan_surface_and_fixture_surface_reject_withdrawn_sidecar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    stan_dir = tmp_path / "stan_fit"
    stan_dir.mkdir()
    (stan_dir / "calibration_status.json").write_text(
        json.dumps({"calibration_status": "withdrawn", "withdrawn_reason": "ADV-049"}),
        encoding="utf-8",
    )
    (stan_dir / "outbreak_surface.json").write_text(
        json.dumps({"curves": []}),
        encoding="utf-8",
    )
    with pytest.raises(WithdrawnBaselineError):
        load_stan_surface(str(stan_dir))

    bad_fixture = tmp_path / "bad_fixture.json"
    bad_fixture.write_text(
        json.dumps(
            {
                "calibration_status": "withdrawn",
                "withdrawn": True,
                "curves": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(WithdrawnBaselineError):
        load_fixture_surface(str(bad_fixture))


def test_boundary_report_and_monte_carlo_fail_closed_and_emit_banners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    surface = load_fixture_surface()
    assert surface.calibration_status == "synthetic_fixture"

    withdrawn_surface = OutbreakSurface(
        curves=_sample_curves(),
        source="stan:withdrawn",
        calibration_status="withdrawn",
        withdrawn=True,
    )
    scenario = _sample_scenario()
    with pytest.raises(WithdrawnBaselineError):
        run_monte_carlo(scenario, withdrawn_surface, n_mc=10, seed=7)
    campaign_dir = str(tmp_path / "c")
    with pytest.raises(WithdrawnBaselineError):
        run_campaign(
            [scenario],
            withdrawn_surface,
            out_dir=campaign_dir,
            n_mc=10,
            seed=7,
        )

    row = run_monte_carlo(_sample_scenario(), surface, n_mc=50, seed=11)
    assert row["total_cost_p05"] <= row["total_cost_p50"] <= row["total_cost_p95"]
    assert row["calibration_status"] == "synthetic_fixture"

    with pytest.raises(WithdrawnBaselineError):
        write_report(
            str(tmp_path / "rep_bad_meta"),
            [row],
            meta={"calibration_status": "withdrawn"},
        )
    bad_row = dict(row, calibration_status="withdrawn")
    with pytest.raises(WithdrawnBaselineError):
        write_report(
            str(tmp_path / "rep_bad_row"),
            [bad_row],
            meta={"surface_source": surface.source},
        )

    rep_path = write_report(
        str(tmp_path / "rep_ok"),
        [row],
        meta={
            "n_completed": 1,
            "n_mc": 50,
            "seed": 11,
            "surface_source": surface.source,
            "calibration_status": surface.calibration_status,
            "provenance": calibration_provenance_envelope(source=surface.source),
        },
    )
    md = Path(rep_path).read_text(encoding="utf-8")
    assert RESEARCH_ONLY_BANNER in md
    assert SYNTHETIC_FIXTURE_BANNER in md
    assert "Active commit SHA:" in md
    assert "Cost p05–p95" in md


def test_run_decision_model_cli_fails_closed_without_smoke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    missing_stan = tmp_path / "missing_stan"
    missing_stan.mkdir()

    with pytest.raises(FileNotFoundError):
        run_decision_main([
            "--lookup", "auto",
            "--stan-fit", str(missing_stan),
            "--out", str(tmp_path / "out_fail"),
            "--n-mc", "5",
            "--no-figures",
        ])

    rc = run_decision_main([
        "--smoke",
        "--out", str(tmp_path / "out_smoke"),
        "--n-mc", "5",
        "--no-figures",
    ])
    assert rc == 0
    report_md = (tmp_path / "out_smoke" / "report.md").read_text(encoding="utf-8")
    assert RESEARCH_ONLY_BANNER in report_md
    assert SYNTHETIC_FIXTURE_BANNER in report_md


def test_telemetry_calibration_inspection_flags_withdrawn_and_emits_banner() -> None:
    ok = inspect_telemetry_calibration(
        [{"epoch": 0, "trigger_status": "GREEN"}],
        {"run_id": "ok-1"},
        repo_root=str(REPO_ROOT),
    )
    assert ok["withdrawn"] is False
    assert ok["research_only"] is True
    assert ok["notice"] == RESEARCH_ONLY_BANNER
    assert ok["git_sha"]

    bad_hist = inspect_telemetry_calibration(
        [{"epoch": 0, "calibration_status": "withdrawn"}],
        {},
        repo_root=str(REPO_ROOT),
    )
    assert bad_hist["withdrawn"] is True
    assert "withdrawn" in bad_hist["reason"].lower()

    bad_nb = inspect_telemetry_calibration(
        [{"epoch": 0}],
        {"baseline_withdrawn": True, "withdrawn_reason": "superseded_calibration"},
        repo_root=str(REPO_ROOT),
    )
    assert bad_nb["withdrawn"] is True
    assert "superseded_calibration" in bad_nb["reason"]


def test_dashboard_telemetry_guard_fails_closed_on_withdrawn() -> None:
    pytest.importorskip("streamlit")
    from dashboard.app import validate_dashboard_telemetry

    ok = validate_dashboard_telemetry(
        [{"epoch": 0, "trigger_status": "GREEN"}],
        {"run_id": "ok-1"},
    )
    assert ok["withdrawn"] is False
    assert ok["research_only"] is True
    assert ok["notice"] == RESEARCH_ONLY_BANNER

    with pytest.raises(WithdrawnBaselineError):
        validate_dashboard_telemetry(
            [{"epoch": 0, "calibration_status": "withdrawn"}],
            {},
        )
    with pytest.raises(WithdrawnBaselineError):
        validate_dashboard_telemetry(
            [{"epoch": 0}],
            {"baseline_withdrawn": True, "withdrawn_reason": "superseded_calibration"},
        )


def test_job_manager_fails_closed_on_withdrawn_baseline() -> None:
    from api.jobs import JobManager

    mgr = JobManager(repo_root=str(REPO_ROOT), max_workers=1)
    try:
        with pytest.raises(WithdrawnBaselineError):
            mgr.submit(
                {
                    "platform_id": "destroyer_baseline",
                    "pathogen_id": "norovirus_gii4",
                    "num_epochs": 2,
                    "num_agents": 20,
                    "parameters": {"calibration_status": "withdrawn"},
                }
            )
    finally:
        mgr.shutdown()


def test_api_fails_closed_on_withdrawn_baseline_and_exposes_provenance() -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from api.app import create_app

    app = create_app(repo_root=str(REPO_ROOT), max_workers=1)
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        h_json = health.json()
        assert h_json["provenance"]["research_only"] is True
        assert h_json["provenance"]["notice"] == RESEARCH_ONLY_BANNER
        assert h_json["provenance"]["git_sha"]

        catalog = client.get("/v1/catalog")
        assert catalog.status_code == 200
        assert catalog.json()["provenance"]["research_only"] is True

        resp = client.post(
            "/v1/runs",
            json={
                "platform_id": "destroyer_baseline",
                "pathogen_id": "norovirus_gii4",
                "num_epochs": 2,
                "num_agents": 20,
                "parameters": {"calibration_status": "withdrawn"},
            },
        )
        assert resp.status_code == 422
        assert "withdrawn" in resp.text.lower()


def test_calibration_status_prefers_direct_then_first_nonblank_nested_label() -> None:
    record = {
        "status": " direct ",
        "calibration": {"status": " "},
        "metadata": {"baseline_status": " withdrawn "},
        "parameters": {"status": "later"},
    }
    assert extract_calibration_status(record) == "direct"
    del record["status"]
    assert extract_calibration_status(record) == "withdrawn"
    assert extract_calibration_status({"metadata": {"status": " "}}, default="missing") == "missing"


def test_check_baseline_not_withdrawn_statuses() -> None:
    for bad in ("withdrawn", "retracted", "superseded", "invalidated", "failed_validation"):
        with pytest.raises(WithdrawnBaselineError):
            check_baseline_not_withdrawn({"calibration_status": bad}, context="unit")
    check_baseline_not_withdrawn({"calibration_status": "research_only_open_ledger"}, context="unit")


# ---------------------------------------------------------------------------
# 2. SOP / Protocol IDs, Rhythm Mapping, Zone Closures & TAT Registry
# ---------------------------------------------------------------------------


def test_protocol_engine_fails_closed_on_invalid_sop_ids() -> None:
    protocols = load_protocols(str(REPO_ROOT / "data" / "config" / "protocols.json"))
    engine = ProtocolEngine(protocols, CostLedger())

    assert "SOP-007" in engine.known_protocol_ids()
    engine.validate_protocol_ids(["SOP-007", "SOP-009"])

    with pytest.raises(UnknownProtocolError):
        engine.validate_protocol_ids(["SOP-999-DOES-NOT-EXIST"])

    with pytest.raises(UnknownProtocolError):
        engine.evaluate_epoch(0, {}, forced_protocol_ids={"SOP-999-INVALID"})

    with pytest.raises(UnknownProtocolError):
        engine.evaluate_epoch(0, {}, authorized_sop_ids=["SOP-999-INVALID"])


def test_scenario_schedule_and_action_applier_and_ship_sim_fail_closed_on_invalid_sop_ids() -> None:
    schedule = ScenarioSchedule(entries=(ScheduledProtocol(protocol_id="SOP-NOPE", start_day=0),))
    with pytest.raises(ValueError, match="SOP-NOPE"):
        schedule.validate_against({"SOP-001", "SOP-007"})

    valid_schedule = ScenarioSchedule(entries=(ScheduledProtocol(protocol_id="SOP-007", start_day=0),))
    valid_schedule.validate_against({"SOP-001", "SOP-007"})

    state = SimulationState()
    env = ActionEnvelope(epoch=0, actions={"command": [{"kind": "activate_sop", "sop_id": "SOP-INVALID-999"}]})
    with pytest.raises(UnknownProtocolError):
        apply_action_envelope(env, state, {}, valid_protocol_ids={"SOP-001", "SOP-007"})

    spec = PicardRunSpec.from_legacy_yaml(str(REPO_ROOT), num_epochs=2)
    spec.legacy_cfg["scenario_schedule"] = {
        "protocols": [
            {"protocol_id": "SOP-NONEXISTENT-999", "start_day": 0}
        ]
    }
    sim = ShipSimulation(spec, repo_root=str(REPO_ROOT))
    with pytest.raises(ValueError, match="SOP-NONEXISTENT-999"):
        sim.initialize()


def test_rhythm_layer_matches_sop_variants_by_protocol_id() -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")

    dp_zones = load_spatial_layout(
        {"ship_graph": {"spatial_layout": "data/platforms/diamond_princess/spatial_layout.json"}}
    )
    assert dp_zones is not None
    dp_rhythm = RhythmLayer.from_platform(
        "diamond_princess", dp_zones, seed=7, clock=clock, config={"catalog": "diamond"}
    )
    assert dp_rhythm is not None
    v_dedq = dp_rhythm._active_sop_variant(set(), sop_ids={"SOP-017-DEDQUARTER"})
    v_ded = dp_rhythm._active_sop_variant(set(), sop_ids={"SOP-017-DEDICATED"})
    assert v_dedq == v_ded
    assert v_dedq.get("trigger_protocol_ids")
    assert "SOP-017-DEDQUARTER" in v_dedq["trigger_protocol_ids"]

    exp_zones = load_spatial_layout(
        {"ship_graph": {"spatial_layout": "data/platforms/explorer_seas_06/spatial_layout.json"}}
    )
    assert exp_zones is not None
    exp_rhythm = RhythmLayer.from_platform(
        "explorer_seas_06", exp_zones, seed=7, clock=clock, config={"catalog": "contemporary_cruise"}
    )
    assert exp_rhythm is not None
    v_conf = exp_rhythm._active_sop_variant(set(), sop_ids={"SOP-017-BERTHPODS"})
    assert "SOP-017-BERTHPODS" in v_conf.get("trigger_protocol_ids", [])
    v_san = exp_rhythm._active_sop_variant(set(), sop_ids={"SOP-003"})
    assert "SOP-003" in v_san.get("trigger_protocol_ids", [])
    v_out = exp_rhythm._active_sop_variant(set(), sop_ids={"SOP-010"})
    assert "SOP-010" in v_out.get("trigger_protocol_ids", [])


def test_sop_007_and_009_resolve_non_empty_zones_across_hulls_and_fail_closed_on_unknown() -> None:
    protocols_doc = json.loads(
        (REPO_ROOT / "data" / "config" / "protocols.json").read_text(encoding="utf-8")
    )
    by_id = {p["protocol_id"]: p for p in protocols_doc["protocols"]}
    for pid in ("SOP-007", "SOP-009"):
        mods = by_id[pid]["modifiers"]
        assert "close_zones" not in mods
        assert mods["close_zone_service_types"] == ["galley", "crew_mess"]

    for hull in ("mega_cruise_5000", "explorer_seas_06", "diamond_princess"):
        layout = json.loads(
            (REPO_ROOT / "data" / "platforms" / hull / "spatial_layout.json").read_text(
                encoding="utf-8"
            )
        )
        resolved = resolve_close_zones(
            layout["zones"],
            close_zone_service_types=["galley", "crew_mess"],
        )
        assert resolved, f"{hull} resolved zero zones for galley/crew_mess"
        valid_names = {z["id"] for z in layout["zones"]}
        assert set(resolved).issubset(valid_names)

        with pytest.raises(ValueError, match="unknown zone"):
            resolve_close_zones(layout["zones"], close_zones=["Main_Galley_Nonexistent"])


def test_instrument_turnaround_registry_covers_all_configured_instruments() -> None:
    tat_doc = json.loads(
        (REPO_ROOT / "data" / "config" / "instrument_turnaround.json").read_text(encoding="utf-8")
    )
    configured = set(tat_doc.get("instruments", {}).keys())
    assert "clinical_multiplex_panel" in KNOWN_TURNAROUND_INSTRUMENTS
    assert "clinical_impression" in KNOWN_TURNAROUND_INSTRUMENTS
    assert configured.issubset(KNOWN_TURNAROUND_INSTRUMENTS)


# ---------------------------------------------------------------------------
# 3. Remaining ADV-024: Nominal Role Complement, Sanity Checker, Exposure Cap
# ---------------------------------------------------------------------------


def test_explorer_seas_06_nominal_role_complement_exact_3245_1183() -> None:
    layout = json.loads(
        (REPO_ROOT / "data" / "platforms" / "explorer_seas_06" / "spatial_layout.json").read_text(
            encoding="utf-8"
        )
    )
    assert nominal_complement_from_layout(layout) == (3245, 1183)

    from crusher_labs import load_config

    cfg = copy.deepcopy(load_config())
    sg = cfg["ship_graph"]
    sg["num_agents"] = 4428
    sg["spatial_layout"] = "data/platforms/explorer_seas_06/spatial_layout.json"
    sg["air_flow_paths"] = "data/platforms/explorer_seas_06/air_flow_paths.json"
    pax_frac = sg["agent_roles"]["passenger_fraction"]

    n_pax, n_crew, allocated = _resolve_nominal_role_allocation(
        cfg,
        4428,
        pax_frac,
        sg.get("agent_classes"),
    )
    assert (n_pax, n_crew) == (3245, 1183)
    assert allocated is not None
    assert sum(c["count"] for c in allocated if c["role_group"] == "passenger") == 3245
    assert sum(c["count"] for c in allocated if c["role_group"] == "crew") == 1183

    graph = initialize_ship_graph(cfg)
    assert sum(c["count"] for c in graph["agent_classes"] if c["role_group"] == "passenger") == 3245
    assert sum(c["count"] for c in graph["agent_classes"] if c["role_group"] == "crew") == 1183

    engine = build_engine(cfg, seed=7)
    pax_count = sum(1 for a in engine.agents if a.role == "passenger")
    crew_count = sum(1 for a in engine.agents if a.role == "crew")
    assert (pax_count, crew_count) == (3245, 1183)


def test_all_declaring_platforms_honor_nominal_role_allocation() -> None:
    from crusher_labs import load_config

    base_cfg = load_config()
    for pid in declaring_platforms():
        pax, crew = declared_complement(pid)
        cfg = copy.deepcopy(base_cfg)
        sg = cfg["ship_graph"]
        sg["num_agents"] = pax + crew
        sg["spatial_layout"] = f"data/platforms/{pid}/spatial_layout.json"
        sg["air_flow_paths"] = f"data/platforms/{pid}/air_flow_paths.json"
        res_pax, res_crew, allocated = _resolve_nominal_role_allocation(
            cfg,
            pax + crew,
            sg["agent_roles"]["passenger_fraction"],
            sg.get("agent_classes"),
        )
        assert (res_pax, res_crew) == (pax, crew), f"Role drift on {pid}"
        assert allocated is not None
        assert sum(c["count"] for c in allocated if c["role_group"] == "passenger") == pax
        assert sum(c["count"] for c in allocated if c["role_group"] == "crew") == crew

    small_cfg = copy.deepcopy(base_cfg)
    small_cfg["ship_graph"]["num_agents"] = 20
    small_cfg["ship_graph"]["spatial_layout"] = "data/platforms/explorer_seas_06/spatial_layout.json"
    s_pax, s_crew, s_alloc = _resolve_nominal_role_allocation(
        small_cfg, 20, 0.7, small_cfg["ship_graph"].get("agent_classes")
    )
    assert s_pax + s_crew == 20
    assert s_alloc == small_cfg["ship_graph"].get("agent_classes")


def test_allocate_nominal_agent_classes_preserves_counts() -> None:
    classes = [
        {"class_id": "pax_a", "role_group": "passenger", "fraction": 0.4},
        {"class_id": "pax_b", "role_group": "passenger", "fraction": 0.3},
        {"class_id": "crew_a", "role_group": "crew", "fraction": 0.2},
        {"class_id": "crew_b", "role_group": "crew", "fraction": 0.1},
    ]
    out = allocate_nominal_agent_classes(classes, passengers=3245, crew=1183)
    assert sum(c["count"] for c in out if c["role_group"] == "passenger") == 3245
    assert sum(c["count"] for c in out if c["role_group"] == "crew") == 1183


def test_exposure_cap_parity_includes_explorer_diamond_and_mortimer() -> None:
    for pid in (
        "classic_cruise_1900",
        "diamond_princess",
        "expedition_cruise_450",
        "explorer_seas_06",
        "greg_mortimer",
        "mega_cruise_5000",
        "spirit_cruise_3000",
    ):
        assert platform_in_exposure_cap_scope(pid) is True, f"Expected {pid} in exposure-cap scope"

    for non_cruise in (
        "destroyer_baseline",
        "submarine_ssn",
        "aircraft_carrier_5000",
        "enterprise_constitution_tos",
        "enterprise_galaxy_tng",
    ):
        assert platform_in_exposure_cap_scope(non_cruise) is False


def test_sanity_checker_cli_zero_warnings_and_nonzero_on_errors(tmp_path: Path) -> None:
    res_ok = subprocess.run(
        [sys.executable, "tools/sanity_checker.py", "--from-config"],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    clean_ok = _ANSI_RE.sub("", res_ok.stdout)
    assert res_ok.returncode == 0, clean_ok + res_ok.stderr
    assert "[WARN]" not in clean_ok
    assert "[ERROR]" not in clean_ok
    assert "VALIDATION PASSED" in clean_ok

    empty_platform = tmp_path / "empty_platform"
    empty_platform.mkdir()
    res_missing = subprocess.run(
        [sys.executable, "tools/sanity_checker.py", "--platform-dir", str(empty_platform)],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    clean_missing = _ANSI_RE.sub("", res_missing.stdout)
    assert res_missing.returncode != 0
    assert "[ERROR]" in clean_missing
    assert "VALIDATION FAILED" in clean_missing

    bad_json_platform = tmp_path / "bad_json_platform"
    bad_json_platform.mkdir()
    (bad_json_platform / "spatial_layout.json").write_text("{not valid json", encoding="utf-8")
    (bad_json_platform / "air_flow_paths.json").write_text("{}", encoding="utf-8")
    res_bad_json = subprocess.run(
        [sys.executable, "tools/sanity_checker.py", "--platform-dir", str(bad_json_platform)],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    clean_bad_json = _ANSI_RE.sub("", res_bad_json.stdout)
    assert res_bad_json.returncode != 0
    assert "[ERROR]" in clean_bad_json

    res_bad_yaml = subprocess.run(
        [
            sys.executable,
            "tools/sanity_checker.py",
            "--from-config",
            "--config-yaml",
            str(tmp_path / "nonexistent_config.yaml"),
        ],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    assert res_bad_yaml.returncode != 0
