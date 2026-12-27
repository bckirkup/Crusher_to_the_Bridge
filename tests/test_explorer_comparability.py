"""Unit and shipped-default integration invariants for Explorer comparability (ADV-022, ADV-042).

Verifies:
1. Unreported, non-sick-call, and subclinical/asymptomatic cases never leak into
   CDC Appendix C / VSP infirmary curves (latent GI onsets stay strictly separate).
2. Channel reconciliation enforces exact ``ll_sick_call == rep_sum`` per role and
   overall, including on a real shipped-config norovirus simulation with
   ``dominant_route`` emitted in ``sentinel_line_list.json``.
3. ``compare.py`` matches capture-ratio numerators and denominators strictly,
   eliminating the ``3.0000`` inflation bug on both new and legacy archives.
4. Day-7 morning disembarkation right-censoring (``DISEMBARKATION_CENSOR_EPOCH = 175``)
   excludes post-disembarkation onsets and reports (epochs > 175).
5. Negative/preboarding onset epochs neither wrap around to Day 7 nor clamp onto Day 0.
6. Crew vs. passenger preboarding declaration asymmetry is audited explicitly.
"""
from __future__ import annotations

import importlib.util
import json
import types
from pathlib import Path
from typing import Any

import pytest

from picard_framework.analysis.sentinel.line_list import (
    SentinelLedger,
    filter_infirmary_cases,
    reconcile_line_list_channels,
)
from picard_framework.simulation.ship_simulation import ShipSimulation
from tools.diag.instrument_common import materialized_picard_spec
from tools.noro_diag.explorer_archive_linkage import _day_index, build_onset_provenance

REPO_ROOT = Path(__file__).resolve().parents[1]
POSTHAND_DIR = REPO_ROOT / "campaigns" / "noro" / "explorer_reconstruction_posthand_01"


def _load(name: str, path: Path) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _HourlyClock:
    """Minimal 1-hour-per-epoch clock matching shipped norovirus voyages."""

    def days_elapsed(self, epoch: int) -> float:
        return epoch / 24.0  # clock-exempt: minimal 1h-per-epoch test double for SimClock


@pytest.fixture(scope="module")
def posthand_cell() -> types.ModuleType:
    return _load("explorer_posthand_cell_cmp", POSTHAND_DIR / "cell.py")


@pytest.fixture(scope="module")
def posthand_readout() -> types.ModuleType:
    return _load("explorer_posthand_readout_cmp", POSTHAND_DIR / "readout.py")


@pytest.fixture(scope="module")
def posthand_compare() -> types.ModuleType:
    return _load("explorer_posthand_compare_cmp", POSTHAND_DIR / "compare.py")


def test_filter_infirmary_excludes_unreported_subclinical_and_post_disembarkation(
    posthand_cell: types.ModuleType,
) -> None:
    """Zero unreported, non-sick-call, subclinical, or >175h cases leak into infirmary."""
    assert posthand_cell.DISEMBARKATION_CENSOR_EPOCH == 175
    cases = [
        # Valid passenger sick-call onset & report before disembarkation
        {
            "person_id": "10",
            "crew": False,
            "onset_epoch": 48,
            "report_epoch": 54,
            "reported_via": "sick_call",
            "symptom_tier": "moderate",
            "dominant_route": "fomite",
        },
        # Valid boundary case right at Day-7 morning disembarkation (epoch 175)
        {
            "person_id": "11",
            "crew": True,
            "onset_epoch": 168,
            "report_epoch": 175,
            "reported_via": "sick_call",
            "symptom_tier": "mild",
            "dominant_route": "direct_contact",
        },
        # Unreported clinical onset: must stay in latent only, NEVER in infirmary
        {
            "person_id": "12",
            "crew": False,
            "onset_epoch": 50,
            "report_epoch": None,
            "reported_via": "unreported",
            "symptom_tier": "moderate",
            "dominant_route": "fomite",
        },
        # Non-reporting tier (asymptomatic): excluded even if tagged sick_call (ADV-118)
        {
            "person_id": "13",
            "crew": False,
            "onset_epoch": 52,
            "report_epoch": 53,
            "reported_via": "sick_call",
            "symptom_tier": "asymptomatic",
            "dominant_route": "fomite",
        },
        # Wearable detection: excluded from historical CDC Appendix C infirmary
        {
            "person_id": "14",
            "crew": False,
            "onset_epoch": 60,
            "report_epoch": 61,
            "reported_via": "wearable",
            "symptom_tier": "moderate",
            "dominant_route": "fomite",
        },
        # Post-disembarkation onset (epoch 176 > 175): right-censored
        {
            "person_id": "15",
            "crew": False,
            "onset_epoch": 176,
            "report_epoch": 178,
            "reported_via": "sick_call",
            "symptom_tier": "moderate",
            "dominant_route": "fomite",
        },
        # Onset before 175, but infirmary visit after disembarkation (180 > 175): right-censored
        {
            "person_id": "16",
            "crew": True,
            "onset_epoch": 170,
            "report_epoch": 180,
            "reported_via": "sick_call",
            "symptom_tier": "moderate",
            "dominant_route": "fomite",
        },
    ]

    kept = filter_infirmary_cases(
        cases,
        exclude_unreported=True,
        exclude_subclinical=True,
        require_sick_call=True,
        max_epoch=posthand_cell.DISEMBARKATION_CENSOR_EPOCH,
    )
    assert [c["person_id"] for c in kept] == ["10", "11"]

    clock = _HourlyClock()
    inf_curves = posthand_cell.infirmary_onset_curves(
        cases, declared_ids=set(), clock=clock, n_days=8,
    )
    lat_curves = posthand_cell.onset_curves(
        cases, declared_ids=set(), clock=clock, n_days=8,
        max_epoch=posthand_cell.DISEMBARKATION_CENSOR_EPOCH,
        infirmary_only=False,
    )
    # Infirmary excludes unreported (12), subclinical (13), wearable (14), and >175 (15, 16)
    assert sum(inf_curves["all"]["passenger"]) == 1
    assert sum(inf_curves["all"]["crew"]) == 1
    # Latent censored still carries all onsets <= 175 (10,12,13,14 pax; 11,16 crew)
    assert sum(lat_curves["all"]["passenger"]) == 4
    assert sum(lat_curves["all"]["crew"]) == 2
    assert sum(lat_curves["all"]["passenger"]) > sum(inf_curves["all"]["passenger"])


def test_empirical_target_day7_disembarkation_is_zero() -> None:
    """Shipped CDC March 29, 2006 target has 0 onsets on Day 7 morning disembarkation."""
    target = json.loads((POSTHAND_DIR / "empirical_target.json").read_text("utf-8"))
    assert target["voyage"] == "Explorer of the Seas, Feb 26 - Mar 5 2006"
    assert target["onsets_by_day"]["passenger"][7] == 0
    assert target["onsets_by_day"]["crew"][7] == 0


def test_day0_no_clamping_and_no_negative_wraparound(
    posthand_cell: types.ModuleType,
) -> None:
    """Preboarding negative epochs return -1, never clamp to Day 0 or wrap to Day 7."""
    clock = _HourlyClock()
    assert posthand_cell.day_index(clock, -12, 8) == -1
    assert posthand_cell.day_index(clock, -1, 8) == -1
    assert posthand_cell.day_index(clock, 0, 8) == 0
    assert _day_index(clock, -12, 8) == -1
    assert _day_index(clock, 0, 8) == 0

    cases = [
        {
            "person_id": "1",
            "crew": False,
            "onset_epoch": -12,
            "report_epoch": 2,
            "reported_via": "sick_call",
        },
        {
            "person_id": "2",
            "crew": False,
            "onset_epoch": 24,
            "report_epoch": 28,
            "reported_via": "sick_call",
        },
    ]
    curves = posthand_cell.onset_curves(
        cases, declared_ids={1}, clock=clock, n_days=8, prevalent_ids={1},
    )
    assert curves["all"]["passenger"] == [0, 1, 0, 0, 0, 0, 0, 0]
    assert curves["all"]["passenger"][0] == 0  # not clamped to Day 0
    assert curves["all"]["passenger"][7] == 0  # not wrapped to Day 7
    assert curves["preboarding_excluded"]["all"]["passenger"] == 1
    assert curves["preboarding_excluded"]["excluding_declared_seeds"]["passenger"] == 0


def test_capture_ratio_eliminates_3_0000_denominator_bug(
    posthand_cell: types.ModuleType,
    posthand_readout: types.ModuleType,
    posthand_compare: types.ModuleType,
) -> None:
    """Eliminate compare.py 3.0000 inflation on both new censored and legacy archives."""
    clock = _HourlyClock()
    # Exact 3.0000 reproducer: 3 declared passenger seeds report via sick_call,
    # while 1 aboard passenger has onset (unreported) -> old formula was 3 / 1 = 3.0000.
    declared_ids = {1, 2, 3}
    cases = [
        {
            "person_id": str(pid),
            "crew": False,
            "onset_epoch": 0,
            "report_epoch": 4,
            "reported_via": "sick_call",
            "symptom_tier": "moderate",
        }
        for pid in (1, 2, 3)
    ] + [
        {
            "person_id": "4",
            "crew": False,
            "onset_epoch": 48,
            "report_epoch": None,
            "reported_via": "unreported",
            "symptom_tier": "moderate",
        },
        {
            "person_id": "5",
            "crew": True,
            "onset_epoch": 72,
            "report_epoch": 76,
            "reported_via": "sick_call",
            "symptom_tier": "moderate",
        },
    ]
    # 1. New archive with censored infirmary counts
    new_payload = {
        "seed": 8105,
        "tier": "exp_declared_five",
        "disembarkation_censor_epoch": 175,
        "effective_state": {"rhythm_layer_active": False},
        "introduction": {
            "complement": {"passenger": 3245, "crew": 1183},
            "preboarding_reportable": {"passenger": 0, "crew": 2},
            "declared_seed_roles": ["passenger", "passenger", "passenger"],
        },
        "onsets_by_day": posthand_cell.onset_curves(
            cases, declared_ids, clock, 8, declared_ids,
        ),
        "latent_onsets_by_day_censored": posthand_cell.onset_curves(
            cases, declared_ids, clock, 8, declared_ids, max_epoch=175,
        ),
        "infirmary_onsets_by_day_censored": posthand_cell.infirmary_onset_curves(
            cases, declared_ids, clock, 8, declared_ids, censor_epoch=175,
        ),
        "reported_infirmary_counts_censored": posthand_cell.reported_infirmary_counts(
            cases, declared_ids, declared_ids, max_epoch=175,
        ),
        "preboarding_asymmetry_audit": posthand_cell.preboarding_asymmetry_audit(
            {
                "preboarding_reportable": {"passenger": 0, "crew": 2},
                "declared_seed_roles": ["passenger", "passenger", "passenger"],
            },
        ),
        "reporting_by_day": {
            "cumulative_end_of_day": {
                "passenger": [3, 3, 3, 3, 3, 3, 3, 3],
                "crew": [0, 0, 0, 1, 1, 1, 1, 1],
            },
            "epoch_zero_cumulative": {"passenger": 0, "crew": 0},
        },
        "protocols": {"first_active_epoch": {}},
    }
    new_metrics = posthand_readout.cell_metrics(new_payload)
    assert posthand_compare.capture_ratio_mode(new_metrics) == (
        "censored_infirmary_excluding_declared"
    )
    pax_ratio = posthand_compare.capture_ratio(new_metrics, "passenger")
    crew_ratio = posthand_compare.capture_ratio(new_metrics, "crew")
    assert pax_ratio == pytest.approx(0.0)
    assert crew_ratio == pytest.approx(1.0)
    assert 0.0 <= pax_ratio <= 1.0
    assert 0.0 <= crew_ratio <= 1.0

    # 2. Legacy archive without censored infirmary counts (and with 2 preboarding crew folded into reported_final)
    legacy_payload = {
        "seed": 8105,
        "tier": "exp_declared_five",
        "effective_state": {"rhythm_layer_active": False},
        "introduction": {
            "complement": {"passenger": 3245, "crew": 1183},
            "preboarding_reportable": {"passenger": 0, "crew": 2},
            "declared_seed_roles": ["passenger", "passenger", "passenger"],
        },
        "onsets_by_day": posthand_cell.onset_curves(
            cases, declared_ids, clock, 8, declared_ids,
        ),
        "reporting_by_day": {
            "cumulative_end_of_day": {
                "passenger": [3, 3, 3, 3, 3, 3, 3, 3],
                # Legacy folded 2 crew preboarding declarations + 1 onboard crew report = 3
                "crew": [2, 2, 2, 3, 3, 3, 3, 3],
            },
            "epoch_zero_cumulative": {"passenger": 0, "crew": 2},
        },
        "protocols": {"first_active_epoch": {}},
    }
    legacy_metrics = posthand_readout.cell_metrics(legacy_payload)
    assert posthand_compare.capture_ratio_mode(legacy_metrics) == (
        "legacy_reported_onboard_over_all_onsets"
    )
    # 3 onboard pax reported / 4 total pax onsets = 0.75 (NOT 3 / 1 = 3.0000!)
    assert posthand_compare.capture_ratio(legacy_metrics, "passenger") == pytest.approx(0.75)
    # (3 - 2 preboarding crew) / 1 crew onset = 1.0 (NOT 3 / 1 = 3.0000!)
    assert posthand_compare.capture_ratio(legacy_metrics, "crew") == pytest.approx(1.0)


def test_paired_capture_uses_one_shared_definition_across_archive_modes(
    posthand_compare: types.ModuleType,
) -> None:
    """A censored post arm is not differenced against a legacy pre-arm ratio."""
    legacy = {
        "seed": 8105,
        "evaluable": True,
        "onset_attack_rate": {"passenger": 0.10, "crew": 0.04},
        "onset_total": {"passenger": 2, "crew": 1},
        "reported_final": {"passenger": 1, "crew": 1},
        "reported_onboard_excluding_preboarding": {"passenger": 1, "crew": 1},
    }
    censored = {
        "seed": 8105,
        "evaluable": True,
        "onset_attack_rate": {"passenger": 0.10, "crew": 0.04},
        "onset_total": {"passenger": 2, "crew": 1},
        "reported_final": {"passenger": 1, "crew": 1},
        "reported_onboard_excluding_preboarding": {"passenger": 1, "crew": 1},
        "latent_total_aboard_censored": {"passenger": 1, "crew": 1},
        "reported_infirmary_excluding_declared": {"passenger": 0, "crew": 1},
    }
    mixed = posthand_compare.paired_summary({8105: legacy}, {8105: censored})
    assert mixed["capture_ratio_mode"] == "legacy_reported_onboard_over_all_onsets"
    # Shared legacy: 1/2 vs 1/2, not legacy 1/2 vs censored 0/1.
    assert mixed["passenger"]["post_minus_pre_capture_ratio_where_both_defined"][
        "median"
    ] == pytest.approx(0.0)

    both_censored = posthand_compare.paired_summary(
        {8105: censored}, {8105: censored},
    )
    assert both_censored["capture_ratio_mode"] == (
        "censored_infirmary_excluding_declared"
    )
    assert both_censored["passenger"][
        "post_minus_pre_capture_ratio_where_both_defined"
    ]["median"] == pytest.approx(0.0)


def test_channel_reconciliation_and_readout_defect_detection(
    posthand_readout: types.ModuleType,
) -> None:
    """reconcile_line_list_channels asserts exact ll_sick_call == rep_sum."""
    cases = [
        {"person_id": "1", "crew": False, "onset_epoch": 10, "reported_via": "sick_call"},
        {"person_id": "2", "crew": False, "onset_epoch": 12, "reported_via": "unreported"},
        {"person_id": "3", "crew": True, "onset_epoch": 20, "reported_via": "sick_call"},
    ]
    ok = reconcile_line_list_channels(
        cases,
        reported_totals_by_role={"passenger": 1, "crew": 1},
        preboarding_declared_by_role={"passenger": 0, "crew": 2},
        strict=True,
    )
    assert ok["reconciled"] is True
    assert ok["by_role"]["passenger"]["ll_sick_call_minus_rep_sum"] == 0
    assert ok["by_role"]["crew"]["ll_sick_call_minus_rep_sum"] == 0
    assert ok["by_role"]["crew"]["preboarding_declared_excluded"] == 2

    with pytest.raises(AssertionError, match="does not reconcile"):
        reconcile_line_list_channels(
            cases,
            reported_totals_by_role={"passenger": 2, "crew": 1},
            strict=True,
        )

    bad = reconcile_line_list_channels(
        cases,
        reported_totals_by_role={"passenger": 2, "crew": 1},
        strict=False,
    )
    assert bad["reconciled"] is False
    assert posthand_readout._audit_comparability({"channel_reconciliation": bad})


def test_preboarding_asymmetry_audit_records_crew_vs_passenger_contract(
    posthand_cell: types.ModuleType,
) -> None:
    """Crew preboarding declarations are audited and separated; passenger hook documented for P5."""
    audit = posthand_cell.preboarding_asymmetry_audit(
        {
            "preboarding_reportable": {"passenger": 0, "crew": 3},
            "declared_seed_roles": ["passenger"] * 5,
        },
    )
    assert audit["crew_preboarding_declared"] == 3
    assert audit["passenger_preboarding_declared"] == 0
    assert audit["declared_passenger_seeds"] == 5
    assert audit["crew_preboarding_excluded_from_onboard_reported"] is True
    assert "p5" in audit["engine_passenger_preboarding_hook_status"].lower()


def test_shipped_config_norovirus_run_reconciles_ll_sick_call_and_emits_dominant_route(
    tmp_path: Path,
) -> None:
    """Shipped-default CI parity: real norovirus simulation satisfies ll_sick_call == rep_sum."""
    ll_rel = Path("out") / f"_pytest_explorer_cmp_{tmp_path.name}_ll.json"
    ll_path = REPO_ROOT / ll_rel
    spec = {
        "catalog": {
            "platform_id": "expedition_cruise_450",
            "pathogen_bundle_id": "norwalk_only",
        },
        "config_overrides": {
            "wearable_monitoring": {"enabled": False},
            "diagnostic_cascade": {"enabled": False},
            "initiation": {
                "explicit_seeds": [
                    {"pathogen": "norwalk_gi", "role": "passenger", "count": 5, "stage": "symptomatic"},
                    {"pathogen": "norwalk_gi", "role": "crew", "count": 2, "stage": "symptomatic"},
                ],
            },
        },
        "run": {
            "random_seed": 2006,
            "num_epochs": 48,
            "sentinel_line_list": str(ll_rel),
        },
    }
    try:
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            result = sim.run()

        assert ll_path.exists()
        doc = json.loads(ll_path.read_text(encoding="utf-8"))
    finally:
        if ll_path.exists():
            ll_path.unlink()
    rec = doc["channel_reconciliation"]
    assert rec["reconciled"] is True
    assert rec["total"]["ll_sick_call_minus_rep_sum"] == 0
    assert rec["by_role"]["passenger"]["ll_sick_call_minus_rep_sum"] == 0
    assert rec["by_role"]["crew"]["ll_sick_call_minus_rep_sum"] == 0

    # Cross-check directly against final epoch summary counters
    final_rec = result.history[-1]["summary"]
    assert rec["by_role"]["passenger"]["ll_sick_call"] == int(
        final_rec.get("cumulative_reported_cases_passenger", 0),
    )
    assert rec["by_role"]["crew"]["ll_sick_call"] == int(
        final_rec.get("cumulative_reported_cases_crew", 0),
    )
    assert len(doc["clinical_cases"]) >= 7
    for case in doc["clinical_cases"]:
        assert isinstance(case.get("dominant_route"), str)
        assert case["dominant_route"] != ""
    # Live norovirus clinical_cases carry symptom_tier from symptom_severity;
    # per ADV-118, norwalk_gi subclinical sick-call reporters are retained while
    # asymptomatic/unreported rows are excluded cleanly.
    inf_filtered = filter_infirmary_cases(doc["clinical_cases"])
    assert all(c["reported_via"] == "sick_call" for c in inf_filtered)
    assert all((c.get("symptom_tier") or "") != "asymptomatic" for c in inf_filtered)

    # build_onset_provenance respects infirmary_only + censor_epoch
    prov_all = build_onset_provenance(
        sim, doc, declared_ids=set(), prevalent_ids=set(),
        clock=sim.engine.clock, n_days=3,
    )
    prov_inf = build_onset_provenance(
        sim, doc, declared_ids=set(), prevalent_ids=set(),
        clock=sim.engine.clock, n_days=3,
        censor_epoch=24, infirmary_only=True,
    )
    assert all(c["reported_via"] == "sick_call" for c in prov_inf["cases"])
    assert all(c["onset_epoch"] <= 24 for c in prov_inf["cases"])
    assert len(prov_inf["cases"]) <= len(prov_all["cases"])


def test_worker_emitted_symptomatic_boarder_keeps_preboarding_onset(
    posthand_cell: types.ModuleType,
    tmp_path: Path,
) -> None:
    """A host already ill at boarding keeps a negative line-list onset."""
    ll_rel = Path("out") / f"_pytest_explorer_boarder_{tmp_path.name}_ll.json"
    ll_path = REPO_ROOT / ll_rel
    spec = {
        "catalog": {
            "platform_id": "expedition_cruise_450",
            "pathogen_bundle_id": "norwalk_only",
        },
        "config_overrides": {
            "wearable_monitoring": {"enabled": False},
            "diagnostic_cascade": {"enabled": False},
            "initiation": {
                "boarding": {"enabled": False},
                "explicit_seeds": [
                    {
                        "pathogen": "norwalk_gi",
                        "role": "passenger",
                        "count": 20,
                        "onset_day": -0.5,
                        "infection_age_days": 2.0,
                    },
                ],
            },
        },
        "run": {
            "random_seed": 2008,
            "num_epochs": 48,
            "sentinel_line_list": str(ll_rel),
        },
    }
    try:
        with materialized_picard_spec(spec, REPO_ROOT) as picard_spec:
            sim = ShipSimulation(picard_spec, display=False)
            sim.initialize()
            elapsed = []
            for agent in sim.engine.agents:
                exported = agent.to_schema_dict()
                infections = exported.get("pathogen_infections") or {}
                for info in infections.values():
                    if str(info.get("illness")) == "SYMPTOMATIC":
                        elapsed.append(info.get("epochs_since_symptom_onset"))
            sim.run()
        assert ll_path.exists()
        doc = json.loads(ll_path.read_text(encoding="utf-8"))
    finally:
        if ll_path.exists():
            ll_path.unlink()

    assert elapsed
    assert all(value is not None for value in elapsed)
    assert all(int(value) > 0 for value in elapsed)
    preboarding = [
        case for case in doc["clinical_cases"] if int(case["onset_epoch"]) < 0
    ]
    assert preboarding
    clock = sim.engine.clock
    n_days = 8
    for case in preboarding:
        assert posthand_cell.day_index(clock, case["onset_epoch"], n_days) == -1
        assert posthand_cell.day_index(clock, 1, n_days) == 0
    curves = posthand_cell.onset_curves(
        doc["clinical_cases"],
        declared_ids=set(),
        clock=clock,
        n_days=n_days,
    )
    excluded = (
        curves["preboarding_excluded"]["all"]["passenger"]
        + curves["preboarding_excluded"]["all"]["crew"]
    )
    assert excluded >= len(preboarding)
    infirmary = posthand_cell.infirmary_onset_curves(
        doc["clinical_cases"],
        declared_ids=set(),
        clock=clock,
        n_days=n_days,
    )
    reportable_preboarding = [
        case
        for case in preboarding
        if case.get("reported_via") == "sick_call"
        and (case.get("symptom_tier") or "") != "asymptomatic"
    ]
    infirmary_excluded = (
        infirmary["preboarding_excluded"]["all"]["passenger"]
        + infirmary["preboarding_excluded"]["all"]["crew"]
    )
    assert reportable_preboarding
    assert infirmary_excluded >= len(reportable_preboarding)
    # A clamped first-observed onset of 1 would have landed those sick calls
    # on embarkation day instead of in the preboarding tally.
    assert infirmary["all"]["passenger"][0] == 0


def test_sentinel_ledger_records_dominant_route_and_symptom_tier() -> None:
    """SentinelLedger persists dominant_route and symptom_tier cleanly."""
    ledger = SentinelLedger(epoch_duration_hours=1.0)
    agents: list[dict[str, Any]] = [
        {
            "agent_id": 101,
            "role": "passenger",
            "infection_state": "infected",
            "symptom_presentation": "symptomatic",
            "symptom_tier": "subclinical",
            "pathogen_infections": {"norwalk_gi": {"status": "INFECTED", "illness": "SYMPTOMATIC"}},
        },
        {
            "agent_id": 102,
            "role": "crew",
            "infection_state": "infected",
            "symptom_presentation": "symptomatic",
            "symptom_tier": "moderate",
            "pathogen_infections": {"norwalk_gi": {"status": "INFECTED", "illness": "SYMPTOMATIC"}},
        },
    ]
    ledger.observe_epoch(
        epoch=5,
        agents=agents,
        port_id="",
        ashore_ids=set(),
        detections={"sick_call": {102}},
        dominant_routes={101: "fomite", 102: "direct_contact"},
    )
    records = {r.person_id: r.to_dict() for r in ledger.records()}
    assert records["101"]["dominant_route"] == "fomite"
    assert records["101"]["symptom_tier"] == "subclinical"
    assert records["101"]["reported_via"] == "unreported"
    assert records["102"]["dominant_route"] == "direct_contact"
    assert records["102"]["symptom_tier"] == "moderate"
    assert records["102"]["reported_via"] == "sick_call"

    inf = filter_infirmary_cases(list(records.values()))
    assert [c["person_id"] for c in inf] == ["102"]
