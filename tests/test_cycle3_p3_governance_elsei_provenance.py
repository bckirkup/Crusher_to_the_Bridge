"""Cycle 3 PR-C3-03 shipped-default CI parity tests (ADV-025..028, ADV-046, ADV-061, ADV-065).

Every test loads real shipped configs and live code paths with ZERO synthetic
fixture overrides masking unset defaults.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from api.jobs import JobRecord
from crusher_labs.cost_ledger import (
    OIS_HEURISTIC_DISCLAIMER,
    CostLedger,
)
from crusher_labs.lab_notebook import ArtificialLabNotebook
from decision_engine.actions import ActionEnvelope
from decision_engine.observation.command import (
    build_command_observation,
    compute_role_equity_metrics,
)
from decision_engine.regulatory_floor import (
    DEFAULT_VSP_REGULATORY_FLOOR_SOPS,
    RegulatoryFloorViolationError,
    resolve_regulatory_floor,
    validate_action_against_regulatory_floor,
)
from decision_engine.utility.features import UtilityFeatureExtractor
from picard_framework.analysis.boundary.decision_model import run_monte_carlo
from picard_framework.analysis.boundary.figures import (
    build_figure_watermark,
    write_boundary_figures,
)
from picard_framework.analysis.boundary.posterior_lookup import load_fixture_surface
from picard_framework.analysis.boundary.report import write_report as write_boundary_report
from picard_framework.analysis.boundary.screening import (
    P3_MAX_FP_PER_TP,
    evaluate_p3_disqualification,
    run_screening,
)
from picard_framework.analysis.sentinel.artifacts import SentinelArtifacts
from picard_framework.analysis.sentinel.identifiability_gate import (
    apply_port_identifiability_gate,
    is_synthetic_port_id,
)
from picard_framework.simulation.action_applier import apply_action_envelope
from simulation_utils.calibration_status import (
    PATHOGEN_CALIBRATION_STATUS,
    RESEARCH_ONLY_BANNER,
    calibration_provenance_envelope,
    resolve_pathogen_calibration_status,
)
from simulation_utils.execution_provenance import execution_provenance

REPO = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# ADV-025 / ADV-061: Fail-closed provenance stamping on live runs/API/dashboard/figures
# ---------------------------------------------------------------------------


def test_pathogen_calibration_registry_covers_all_three_pathogens() -> None:
    assert PATHOGEN_CALIBRATION_STATUS["sars_cov2_resp"] == "dp_union_03_no_admissible"
    assert PATHOGEN_CALIBRATION_STATUS["norwalk_gi"] == "stage2a_pre_adv014_historical"
    assert PATHOGEN_CALIBRATION_STATUS["influenza_a"] == "unverified_post_adv014"
    env_covid = calibration_provenance_envelope(pathogen_ids=["sars_cov2_resp"])
    assert env_covid["calibration_status"] == "dp_union_03_no_admissible"
    assert env_covid["pathogen_statuses"]["sars_cov2_resp"] == "dp_union_03_no_admissible"
    assert "DP-UNION-03" in RESEARCH_ONLY_BANNER
    assert resolve_pathogen_calibration_status(None) == "research_only_open_ledger"


def test_orchestrator_record_auto_stamps_calibration_status_in_source_and_schema() -> None:
    """ADV-025 / ADV-061: orchestrator_record.py stamps calibration_status on compact & full records."""
    import orchestrator_record as orec

    src = (REPO / "orchestrator_record.py").read_text(encoding="utf-8")
    assert "calibration_provenance_envelope" in src
    schema = json.loads((REPO / "schemas/simulation_history.schema.json").read_text(encoding="utf-8"))
    epoch_props = schema["$defs"]["EpochRecord"]["properties"]
    assert "calibration_status" in epoch_props
    assert "provenance" in epoch_props

    env = orec._epoch_provenance(
        {"sars_cov2_resp": {"pathogen_id": "sars_cov2_resp"}},
        {},
    )
    assert env["calibration_status"] == "dp_union_03_no_admissible"
    assert env["pathogen_statuses"]["sars_cov2_resp"] == "dp_union_03_no_admissible"


def test_lab_notebook_auto_stamps_calibration_status_on_serialize(tmp_path: Path) -> None:
    nb = ArtificialLabNotebook()
    nb.set_run_metadata(
        num_agents=10,
        num_epochs=2,
        pathogens=["norwalk_gi"],
        zones=["Deck1"],
    )
    assert nb._metadata["calibration_status"] == "stage2a_pre_adv014_historical"
    assert (
        nb._metadata["provenance"]["calibration_status"]
        == "stage2a_pre_adv014_historical"
    )


def test_dashboard_renders_research_only_banner_on_empty_history() -> None:
    """ADV-025 / ADV-061: empty-history dashboard must emit calibration banner before returning."""
    source = (REPO / "dashboard/app.py").read_text(encoding="utf-8")
    empty_block = source.split("if not history:", 1)[1].split("return", 1)[0]
    assert "inspect_telemetry_calibration" in empty_block
    assert "st.warning(" in empty_block
    assert "calibration_status" in empty_block


def test_api_job_accepted_includes_provenance_envelope() -> None:
    """ADV-025 / ADV-061: POST /v1/runs JobRecord and JobAccepted stamp pathogen-resolved provenance."""
    from api.jobs import _spec_pathogen_ids

    pids = _spec_pathogen_ids(
        {"pathogens": ["sars_cov2_resp"]},
        SimpleNamespace(legacy_cfg=None),
    )
    rec = JobRecord(
        job_id="job-123",
        spec={"pathogens": ["sars_cov2_resp"]},
        status="queued",
        created_at="2026-12-20T00:00:00Z",
        provenance=calibration_provenance_envelope(pathogen_ids=pids),
    )
    payload = rec.to_status_dict()
    assert payload["provenance"]["calibration_status"] == "dp_union_03_no_admissible"

    api_src = (REPO / "api/app.py").read_text(encoding="utf-8")
    assert "calibration_provenance_envelope" in api_src
    assert "provenance:" in api_src

    if importlib.util.find_spec("fastapi") is not None:
        from api.app import JobAccepted

        accepted = JobAccepted(
            job_id=rec.job_id,
            status=rec.status,
            poll_url=f"/v1/runs/{rec.job_id}",
            provenance=calibration_provenance_envelope(pathogen_ids=["sars_cov2_resp"]),
        )
        assert accepted.provenance["calibration_status"] == "dp_union_03_no_admissible"


def test_boundary_figures_watermark_and_report_rom_basis() -> None:
    """ADV-025 / ADV-026: boundary figures carry watermarks and report declares ROM basis."""
    surface = load_fixture_surface()
    scenario_base = {
        "scenario_id": "c3_test",
        "platform_class": "mega",
        "pathogen": "norovirus",
        "baseline_response": "vsp",
        "N_pax": 3000,
        "N_crew": 1000,
        "pi_inf": 0.0005,
        "adoption_pax": 0.85,
        "adoption_crew": 0.90,
        "Se_w": 0.70,
        "Sp_w": 0.84,
        "Se_confirm": 0.92,
        "Sp_confirm": 0.995,
    }
    rows = []
    for policy in ("P0", "P1", "P2", "P3"):
        row = run_monte_carlo(
            {**scenario_base, "policy": policy},
            surface,
            n_mc=40,
            seed=17,
        )
        rows.append(row)

    assert all(r["economic_basis"] == "ROM_unanchored" for r in rows)
    p3 = next(r for r in rows if r["policy"] == "P3")
    assert p3["p3_disqualified"] is True
    assert p3["disqualification_reason"] is not None
    assert p3["expected_n_fp_crew"] > 0
    assert p3["expected_n_fp_pax"] > 0

    meta = {"pathogen": "norwalk_gi", "synthetic_fixture": True}
    wm = build_figure_watermark(rows, meta)
    assert "SYNTHETIC" in wm.upper() or "RESEARCH ONLY" in wm.upper()

    scratch = REPO / "out_test_c3_boundary"
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir()
    try:
        rel_scratch = os.path.relpath(str(scratch), os.getcwd())
        report_path = write_boundary_report(
            rel_scratch,
            rows,
            meta=meta,
            allow_withdrawn=True,
        )
        report_text = Path(report_path).read_text(encoding="utf-8")
        assert "ROM_unanchored" in report_text
        assert "E[FP_crew]" in report_text
        assert "E[FP_pax]" in report_text
        assert "disqualified" in report_text.lower()

        figs = write_boundary_figures(rel_scratch, rows, meta=meta)
        assert figs, "expected boundary figures to be generated"
        assert all(Path(p).stat().st_size > 0 for p in figs)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


# ---------------------------------------------------------------------------
# ADV-026: Pre-boarding wearable screening equity, PPV, P3 disqualification
# ---------------------------------------------------------------------------


def test_boundary_screening_role_stratified_fp_ppv_and_p3_disqualification() -> None:
    """ADV-026: role-stratified FP/TP/PPV, subgroup specificity disparity, and P3 FP/TP > 10."""
    n_crew, n_pax = 1000, 3000
    is_crew = np.array([True] * n_crew + [False] * n_pax)
    z = np.zeros(n_crew + n_pax, dtype=bool)
    z[0] = True
    z[n_crew] = True

    res_p3 = run_screening(
        z=z,
        is_crew=is_crew,
        policy="P3",
        adoption_pax=1.0,
        adoption_crew=1.0,
        se_w=0.80,
        sp_w=0.84,
        se_confirm=0.95,
        sp_confirm=0.995,
        rng=np.random.default_rng(1234),
    )
    assert res_p3.n_fp_crew > 0
    assert res_p3.n_fp_pax > 0
    assert res_p3.n_fp == res_p3.n_fp_crew + res_p3.n_fp_pax
    assert res_p3.ppv is not None
    assert res_p3.ppv < 0.02
    disq, reason = evaluate_p3_disqualification("P3", float(res_p3.n_fp), float(res_p3.n_tp))
    assert disq is True
    assert reason is not None
    assert f"{P3_MAX_FP_PER_TP:g}" in reason

    # Subgroup specificity disparity (sp_w_crew reduced by 0.15) increases crew FP
    res_disp = run_screening(
        z=z,
        is_crew=is_crew,
        policy="P3",
        adoption_pax=1.0,
        adoption_crew=1.0,
        se_w=0.80,
        sp_w=0.84,
        sp_w_crew=0.69,
        se_confirm=0.95,
        sp_confirm=0.995,
        rng=np.random.default_rng(1234),
    )
    assert res_disp.n_fp_crew > res_p3.n_fp_crew

    spec_text = (REPO / "docs/preboarding_wearable_decision_model_spec.md").read_text(
        encoding="utf-8",
    )
    assert "ADV-026" in spec_text
    assert "FP/TP" in spec_text


# ---------------------------------------------------------------------------
# ADV-027: Vessel de-anonymization scrub & Sentinel real-port identifiability gate
# ---------------------------------------------------------------------------


def test_mega_voyage_source_evidence_scrubs_deanonymization_and_quarantines_media() -> None:
    text = (REPO / "docs/norovirus/mega_voyage_source_evidence.md").read_text(
        encoding="utf-8",
    )
    assert "Data provenance & attribution governance" in text
    assert "ADV-027" in text
    assert "Quarantined non-authoritative media leads" in text
    for forbidden in ("AIDAdiva", "AIDAluna"):
        assert forbidden not in text, f"De-anonymized vessel name {forbidden!r} remains"


def test_sentinel_identifiability_gate_blocks_rank_deficient_and_passes_synthetic() -> None:
    assert is_synthetic_port_id("PORT_01") is True
    assert is_synthetic_port_id("SYNTH_03") is True
    assert is_synthetic_port_id("MXCZM") is False

    rank_def_artifacts = SentinelArtifacts(
        fit_dir="out/test_sentinel_fit",
        mode="fleet",
        status={"status": "ok"},
        meta={"design_rank": 12, "identified_rank": 17, "excess_rank_deficiency": 5},
        port_rows=[
            {
                "port_id": "MXCZM",
                "hazard_mean": 4e-5,
                "fleet_time_confounded": False,
                "port_resolution_adequate": True,
            },
        ],
        visit_rows=[{"visit_key": "MXCZM@2026-W04", "port_id": "MXCZM", "week": "2026-W04"}],
        week_rows=[],
        onboard={},
        crew={},
        wastewater={},
    )
    verdict, mapping, gated_ports, gated_visits = apply_port_identifiability_gate(
        rank_def_artifacts,
    )
    assert verdict.passed is False
    assert verdict.real_ports_redacted is True
    assert mapping["MXCZM"] == "PORT_01"
    assert gated_ports[0]["port_id"] == "PORT_01"
    assert gated_visits[0]["visit_key"] == "PORT_01@2026-W04"


# ---------------------------------------------------------------------------
# ADV-028: VSP 4.4.1.1.1 regulatory floor, equity ratios, OIS 3.0x disclaimer
# ---------------------------------------------------------------------------


def test_shipped_config_enables_vsp_regulatory_floor_by_default() -> None:
    """ADV-028 / ADV-061: shipped crusher_labs/config.yaml enables VSP regulatory floor."""
    cfg = yaml.safe_load((REPO / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    floor_cfg = resolve_regulatory_floor(cfg)
    assert floor_cfg.enabled is True
    assert DEFAULT_VSP_REGULATORY_FLOOR_SOPS.issubset(floor_cfg.required_sops)


def test_decision_engine_blocks_vsp_regulatory_floor_suppression_by_default() -> None:
    """ADV-028: authorize_sop_subset suppressing SOP-008 or SOP-010 fails closed."""
    cfg = yaml.safe_load((REPO / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    bad_action = {
        "kind": "authorize_sop_subset",
        "protocol_ids": ["SOP-001"],
    }
    floor_cfg = resolve_regulatory_floor(cfg)
    with pytest.raises(RegulatoryFloorViolationError, match="SOP-008"):
        validate_action_against_regulatory_floor(bad_action, floor_cfg)

    # Action applier fails closed by default on shipped config
    bad_env = ActionEnvelope(
        epoch=1,
        actions={
            "commanding_officer": [bad_action],
        },
    )
    with pytest.raises(RegulatoryFloorViolationError):
        apply_action_envelope(
            bad_env,
            state=SimpleNamespace(active_protocols=set()),
            cfg=cfg,
            valid_protocol_ids={"SOP-001", "SOP-008", "SOP-010"},
        )

    # Compliant authorize_sop_subset including SOP-008 & SOP-010 passes
    good_action = {
        "kind": "authorize_sop_subset",
        "protocol_ids": ["SOP-001", "SOP-008", "SOP-010"],
    }
    validate_action_against_regulatory_floor(good_action, floor_cfg)

    # Direct deactivate_sop on SOP-008 also fails closed
    with pytest.raises(RegulatoryFloorViolationError, match="SOP-008"):
        validate_action_against_regulatory_floor(
            {"kind": "deactivate_sop", "protocol_id": "SOP-008"},
            floor_cfg,
        )


def test_utility_observation_bundle_exports_crew_pax_equity_ratios() -> None:
    """ADV-028: utility bundle exports AR_crew, AR_pax, and crew-vs-pax confinement ratios."""
    snapshot = {
        "agents": [
            {"id": 1, "role": "crew", "status": "INFECTED", "isolated": True},
            {"id": 2, "role": "crew", "status": "SUSCEPTIBLE", "isolated": True},
            {"id": 3, "role": "passenger", "status": "INFECTED", "isolated": False},
            {"id": 4, "role": "passenger", "status": "SUSCEPTIBLE", "isolated": False},
            {"id": 5, "role": "passenger", "status": "SUSCEPTIBLE", "isolated": True},
            {"id": 6, "role": "passenger", "status": "SUSCEPTIBLE", "isolated": False},
        ],
        "trigger_status": "GREEN",
        "active_protocols": ["SOP-008", "SOP-010"],
    }
    eq = compute_role_equity_metrics(snapshot)
    assert eq["AR_crew"] == pytest.approx(0.5)
    assert eq["AR_pax"] == pytest.approx(0.25)
    assert eq["confinement_rate_crew"] == pytest.approx(1.0)
    assert eq["confinement_rate_pax"] == pytest.approx(0.25)
    assert eq["crew_pax_confinement_ratio"] == pytest.approx(4.0)

    from decision_engine.information.reputation import ReputationTracker

    rep = ReputationTracker()
    cmd_obs = build_command_observation(
        epoch=24,
        epoch_snapshot=snapshot,
        reputation=rep,
        all_protocol_ids=["SOP-008", "SOP-010"],
        stoplight_eligible_sop_ids=["SOP-008", "SOP-010"],
        economics_weights={},
    )
    assert cmd_obs["equity_metrics"]["AR_crew"] == pytest.approx(0.5)
    assert cmd_obs["equity_metrics"]["crew_pax_confinement_ratio"] == pytest.approx(4.0)

    lived = SimpleNamespace(experiences={})
    bundle = UtilityFeatureExtractor().build_bundle(
        epoch=24,
        cruise_id="test_cruise",
        command_obs=cmd_obs,
        medical_obs={"summary": {}, "cost_accounting": {}},
        reputation=rep,
        lived=lived,
        information_state={},
        incentives={},
        economics_weights={},
    )
    assert bundle["equity_metrics"]["crew_pax_confinement_ratio"] == pytest.approx(4.0)
    assert bundle["command"]["features"]["AR_crew"] == pytest.approx(0.5)
    assert bundle["command"]["features"]["crew_pax_confinement_ratio"] == pytest.approx(4.0)


def test_cost_ledger_exposes_ois_heuristic_proxy_disclaimer() -> None:
    """ADV-028: OIS 3.0x crew quarantine weight carries explicit heuristic disclaimer."""
    ledger = CostLedger()
    audit = ledger.generate_financial_audit()
    summary = audit["summary"]
    assert summary["ois_weight_basis"] == "heuristic_proxy_uncalibrated"
    assert summary["ois_heuristic_disclaimer"] == OIS_HEURISTIC_DISCLAIMER
    assert "3.0" in OIS_HEURISTIC_DISCLAIMER or "heuristic" in OIS_HEURISTIC_DISCLAIMER.lower()


# ---------------------------------------------------------------------------
# ADV-046 / ADV-065: Consolidated provenance, DP-UNION-03 LEDGER, 2006 Explorer
# ---------------------------------------------------------------------------


def test_single_consolidated_execution_provenance_module() -> None:
    """ADV-046 / ADV-065: zero forked execution_provenance.py copies under campaigns/."""
    forks = list((REPO / "campaigns").rglob("execution_provenance.py"))
    assert forks == [], f"Forked execution_provenance.py modules still exist: {forks}"
    prov = execution_provenance(replica_index=0, expected_cpu_family="c7i")
    assert prov["cpu_architecture"]
    assert "cpu_model" in prov
    assert len(prov["cpu_flags_normalized_sorted_sha256"]) == 64
    assert "instance_type" in prov
    assert prov["expected_cpu_family"] == "c7i"


def test_dp_union_03_ledger_reconciled_and_zero_2014_explorer_misdating() -> None:
    """ADV-065: DP-UNION-03 LEDGER.md State matches NO-ADMISSIBLE and no 2014 Explorer misdating."""
    ledger = (REPO / "campaigns/covid/dp_union_03/LEDGER.md").read_text(encoding="utf-8")
    state_section = ledger.split("## State", 1)[1].split("## Execution log", 1)[0]
    assert "NO-ADMISSIBLE" in state_section
    assert "no pilot array has been submitted" not in state_section

    for rel in (
        "campaigns/noro/explorer_reconstruction_posthand_01/cell.py",
        "tests/test_stage0_vsp_anchor_ruler.py",
    ):
        content = (REPO / rel).read_text(encoding="utf-8")
        assert "2014 Explorer" not in content
        assert "2006 Explorer" in content


# ---------------------------------------------------------------------------
# Regression tests for PR #1527 review findings (Devin Review #1-#7)
# ---------------------------------------------------------------------------


def test_command_threshold_policy_preserves_mandated_floor_sops_under_max_cap(tmp_path: Path) -> None:
    """Devin #1: built-in CommandThresholdPolicy preserves all VSP floor SOPs under max cap."""
    from decision_engine.context import EpochDecisionContext
    from decision_engine.experience import ExperienceStore
    from decision_engine.information.reputation import ReputationTracker
    from decision_engine.lived_experience import AgentLivedExperienceStore
    from decision_engine.policy import CommandThresholdPolicy, RuleBasedPolicy
    from decision_engine.stackelberg.round import StackelbergRound

    cfg = yaml.safe_load((REPO / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    reg_floor = resolve_regulatory_floor(cfg)
    policy = CommandThresholdPolicy(
        ois_escalation_threshold=5.0,
        infected_rate_threshold=0.01,
        max_authorized_sops=2,
        regulatory_floor=reg_floor,
    )
    # Place mandated SOPs AFTER discretionary ones so naive slicing would drop them
    eligible = [
        "DISCRETIONARY_A",
        "DISCRETIONARY_B",
        "DISCRETIONARY_C",
        *sorted(reg_floor.required_sops),
    ]
    sr = StackelbergRound(
        command_policy=policy,
        medical_policy=RuleBasedPolicy(),
        population_policy=RuleBasedPolicy(),
        all_protocol_ids=eligible,
        regulatory_floor=reg_floor,
    )
    agents = [
        {"id": i, "role": "passenger", "infection_state": "infected", "symptomatic": True}
        for i in range(10)
    ]
    snapshot = {
        "agents": agents,
        "trigger_status": "RED",
        "active_protocols": list(sorted(reg_floor.required_sops)),
        "cost_accounting": {"operational_impact_cumulative": 25.0},
        "summary": {"infected": 5, "susceptible": 5},
    }
    env = sr.solve_command_medical(
        epoch=12,
        epoch_snapshot=snapshot,
        decision_ctx=EpochDecisionContext(),
        lived_store=AgentLivedExperienceStore(),
        information_state={"agents": {}},
        reputation=ReputationTracker(),
        global_health_timeline={},
        experience=ExperienceStore(str(tmp_path / "exp.json")),
        stoplight_eligible_sop_ids=eligible,
    )
    cmd_actions = env.actions.get("command", [])
    auth_actions = [a for a in cmd_actions if a.get("kind") == "authorize_sop_subset"]
    assert auth_actions, "expected authorize_sop_subset action on escalated OIS"
    authorized = set(auth_actions[0]["protocol_ids"])
    assert set(reg_floor.required_sops) <= authorized

    # External/custom policy that drops a mandated SOP must still fail closed.
    class _DroppingPolicy(RuleBasedPolicy):
        def decide(self, obs, experience):
            return [{"kind": "authorize_sop_subset", "protocol_ids": ["DISCRETIONARY_A"]}]

    sr_bad = StackelbergRound(
        command_policy=_DroppingPolicy(),
        medical_policy=RuleBasedPolicy(),
        population_policy=RuleBasedPolicy(),
        all_protocol_ids=eligible,
        regulatory_floor=reg_floor,
    )
    with pytest.raises(RegulatoryFloorViolationError):
        sr_bad.solve_command_medical(
            epoch=12,
            epoch_snapshot=snapshot,
            decision_ctx=EpochDecisionContext(),
            lived_store=AgentLivedExperienceStore(),
            information_state={"agents": {}},
            reputation=ReputationTracker(),
            global_health_timeline={},
            experience=ExperienceStore(str(tmp_path / "exp.json")),
            stoplight_eligible_sop_ids=eligible,
        )


def test_command_observation_reads_canonical_compliance_status_and_emits_null_ratio() -> None:
    """Devin #2: canonical compliance_status counts confinement and undefined ratios stay JSON null."""
    from decision_engine.information.reputation import ReputationTracker

    # Engine-schema payload uses compliance_status (not legacy quarantined/isolated booleans).
    snapshot = {
        "agents": [
            {
                "id": 1,
                "role": "crew",
                "infection_state": "infected",
                "compliance_status": "isolated",
            },
            {
                "id": 2,
                "role": "crew",
                "infection_state": "susceptible",
                "compliance_status": "normal",
            },
            {
                "id": 3,
                "role": "passenger",
                "infection_state": "susceptible",
                "compliance_status": "normal",
            },
            {
                "id": 4,
                "role": "passenger",
                "infection_state": "susceptible",
                "compliance_status": "normal",
            },
        ],
        "trigger_status": "GREEN",
        "active_protocols": ["SOP-008", "SOP-010"],
        "summary": {"total_agents": 4},
    }
    rep = ReputationTracker()
    obs = build_command_observation(
        epoch=5,
        epoch_snapshot=snapshot,
        reputation=rep,
        all_protocol_ids=["SOP-008", "SOP-010"],
        stoplight_eligible_sop_ids=["SOP-008", "SOP-010"],
        economics_weights={},
    )
    eq = obs["equity_metrics"]
    assert eq["confinement_rate_crew"] == pytest.approx(0.5)
    assert eq["confinement_rate_pax"] == pytest.approx(0.0)
    assert eq["crew_pax_confinement_ratio"] is None

    bundle = UtilityFeatureExtractor().build_bundle(
        epoch=5,
        cruise_id="test_cruise",
        command_obs=obs,
        medical_obs={"summary": {}, "cost_accounting": {}},
        reputation=rep,
        lived=SimpleNamespace(experiences={}),
        information_state={},
        incentives={},
        economics_weights={},
    )
    assert bundle["command"]["features"]["crew_pax_confinement_ratio"] is None
    assert bundle["equity_metrics"]["crew_pax_confinement_ratio"] is None
    # Must serialize under strict RFC 8259 JSON (no NaN tokens).
    serialized = json.dumps(bundle, allow_nan=False)
    assert "NaN" not in serialized


def test_sentinel_identifiability_gate_detects_disconnected_fleet_visits_without_meta_flags() -> None:
    """Devin #3: disconnected fleet visits or missing visit metadata fail closed without meta flags."""
    from picard_framework.analysis.sentinel.identifiability_gate import (
        assess_port_identifiability,
    )

    port_rows = [
        {"port_id": "MXCZM", "fleet_time_confounded": False, "port_resolution_adequate": True, "hazard_mean": 4e-5},
        {"port_id": "KYGEC", "fleet_time_confounded": False, "port_resolution_adequate": True, "hazard_mean": 1e-5},
    ]
    disconnected_visits = [
        {"visit_key": "MXCZM@2026-W01", "port_id": "MXCZM", "week": "2026-W01"},
        {"visit_key": "KYGEC@2026-W02", "port_id": "KYGEC", "week": "2026-W02"},
    ]
    disconnected = SentinelArtifacts(
        fit_dir="synthetic",
        mode="fleet",
        status={"status": "ok", "engine": "cmdstan"},
        meta={"pathogen": "norovirus"},
        port_rows=port_rows,
        visit_rows=disconnected_visits,
    )
    verdict = assess_port_identifiability(disconnected)
    assert not verdict.passed
    assert verdict.design_rank == 2
    assert verdict.identified_rank == 3
    gated_verdict, _, redacted_ports, _ = apply_port_identifiability_gate(disconnected)
    assert gated_verdict.real_ports_redacted
    assert all(r["port_id"].startswith("PORT_") for r in redacted_ports)

    missing_visits = SentinelArtifacts(
        fit_dir="synthetic",
        mode="fleet",
        status={"status": "ok", "engine": "cmdstan"},
        meta={"pathogen": "norovirus"},
        port_rows=port_rows,
        visit_rows=[],
    )
    verdict_missing = assess_port_identifiability(missing_visits)
    assert not verdict_missing.passed
    assert any("fail-closed" in reason for reason in verdict_missing.reasons)


def test_boundary_report_legacy_p3_row_does_not_false_pass() -> None:
    """Devin #4: resumed legacy P3 rows missing counts must not falsely print PASS."""
    from picard_framework.analysis.boundary.report import _p3_gate_label

    legacy_missing = {"scenario_id": "S1", "policy": "P3"}
    assert _p3_gate_label("P3", legacy_missing) == "UNKNOWN (recompute required)"

    legacy_ratio_high = {
        "scenario_id": "S2",
        "policy": "P3",
        "false_positives_per_true_positive": 14.5,
    }
    assert _p3_gate_label("P3", legacy_ratio_high) == "DISQUALIFIED (FP/TP>10)"

    legacy_ratio_low = {
        "scenario_id": "S3",
        "policy": "P3",
        "false_positives_per_true_positive": 3.2,
    }
    assert _p3_gate_label("P3", legacy_ratio_low) == "PASS"


def test_api_spec_pathogen_ids_extracts_catalog_pathogen_profiles() -> None:
    """Devin #5: _spec_pathogen_ids extracts pathogen IDs from catalog-resolved pathogen_profiles."""
    from api.jobs import _spec_pathogen_ids

    parsed = SimpleNamespace(
        pathogen_profiles={"norovirus": {"r0": 3.2}, "sars_cov_2": {"r0": 2.5}},
        legacy_cfg={},
    )
    ids = _spec_pathogen_ids({"pathogen_catalog": "active_profiles.json"}, parsed)
    assert ids == ["norovirus", "sars_cov_2"]


def test_active_git_sha_honors_engine_git_sha_and_ignores_unknown_sentinel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Devin #6: active_git_sha honors ENGINE_GIT_SHA and ignores 'unknown' sentinels."""
    from simulation_utils.calibration_status import active_git_sha

    monkeypatch.delenv("CTTB_GIT_SHA", raising=False)
    monkeypatch.setenv("ENGINE_GIT_SHA", "deadbeef1234")
    assert active_git_sha(str(REPO)) == "deadbeef1234"

    monkeypatch.setenv("CTTB_GIT_SHA", "unknown")
    monkeypatch.setenv("ENGINE_GIT_SHA", "unknown")
    resolved = active_git_sha(str(REPO))
    assert resolved != "unknown"
    assert len(resolved) >= 7


def test_campaign_dockerfile_requires_overlay_tree_hash_and_preserves_base_tree_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Devin #7: Dockerfile.campaign fails closed without OVERLAY_TREE_SHA256 and preserves base hash."""
    from deploy.aws.campaign_entrypoint import _runtime_execution_provenance

    text = (REPO / "deploy" / "aws" / "Dockerfile.campaign").read_text(encoding="utf-8")
    assert "ARG ALLOW_UNPINNED_OVERLAY=0" in text
    assert "OVERLAY_TREE_SHA256 is required for campaign images" in text
    assert "OVERLAY_TREE_SHA256=${OVERLAY_TREE_SHA256}" in text
    assert "ENGINE_TREE_SHA256=${OVERLAY_TREE_SHA256}" not in text

    monkeypatch.setenv("ENGINE_GIT_SHA", "a" * 40)
    monkeypatch.setenv("ENGINE_TREE_SHA256", "b" * 64)
    monkeypatch.setenv("OVERLAY_TREE_SHA256", "b" * 64)
    monkeypatch.setenv("ALLOW_UNPINNED_OVERLAY", "0")
    prov = _runtime_execution_provenance({"id": "smoke", "seeds": [1]})
    assert prov["engine_tree_sha256"] == "b" * 64
    assert prov["overlay_tree_sha256"] == "b" * 64
    assert prov["overlay_unpinned"] is False
