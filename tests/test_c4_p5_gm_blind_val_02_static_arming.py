"""Static-arming, algebraic-reachability, and deprecation tests for GM-BLIND-VAL-02 (ZERO GM execution).

Closes ADV-071, ADV-056, and ADV-034.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from campaigns.covid.gm_blind_val_02.readout import (
    check_static_algebraic_reachability,
    classify_gm_verdict,
    clinical_severity_non_moderate_severe,
    evaluate_gm_blind_val_02,
)
from picard_framework.covid_hull_scenarios import build_run_spec_dict, load_hull_scenarios
from picard_framework.covid_theta_fit import (
    EXPEDITION_PASSENGER_AGE_BRACKET,
    load_covid_profile,
)

REPO = Path(__file__).resolve().parent.parent
GM02_DESIGN_PATH = REPO / "picard_framework/runs/covid_gm_blind_val_02_design.json"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_gm_blind_val_02_static_algebraic_reachability_and_seal() -> None:
    """ADV-071 / ADV-056: H1 ceiling < 217 makes all 4 verdicts reachable while design stays SEALED."""
    design_raw = json.loads(GM02_DESIGN_PATH.read_text(encoding="utf-8"))
    sc2 = load_covid_profile(repo_root=str(REPO))

    audit = check_static_algebraic_reachability(design_raw, sc2)
    assert audit["sealed"] is True
    assert audit["h1_ceiling_strictly_below_tested"] is True
    assert audit["h1_median_band"][1] < 217.0
    assert audit["h1_median_band"] == [pytest.approx(64.0), pytest.approx(192.0)]
    assert audit["all_four_verdicts_reachable"] is True
    assert audit["verdict_witnesses"] == {
        "under_fires": "under_fires",
        "replays": "replays",
        "over_fires": "over_fires",
        "mixed": "mixed",
    }
    assert audit["h2_diagnostic_only"] is True
    assert audit["ascertainment_class_reachable"] is True
    assert audit["infection_age_days"] == pytest.approx(2.0)
    assert audit["severity_comparator_in_range"] is True
    assert audit["ready_when_locked"] is True

    # Fail-closed seal: evaluate_gm_blind_val_02 refuses unlocked execution
    with pytest.raises(RuntimeError, match="SEALED"):
        evaluate_gm_blind_val_02([], design_path=GM02_DESIGN_PATH, repo_root=REPO)


def test_gm_verdict_grammar_over_fires_reachable_below_217() -> None:
    """ADV-071: median in (192, 217] triggers over_fires without exceeding 217 tested."""
    res_over = classify_gm_verdict([205.0] * 20, takeoff_probability=1.0)
    assert res_over["verdict"] == "over_fires"
    res_replays = classify_gm_verdict([100.0] * 10 + [150.0] * 10, takeoff_probability=1.0)
    assert res_replays["verdict"] == "replays"
    res_under = classify_gm_verdict([40.0] * 20, takeoff_probability=1.0)
    assert res_under["verdict"] == "under_fires"
    res_mixed = classify_gm_verdict([80.0] * 20, takeoff_probability=1.0)
    assert res_mixed["verdict"] == "mixed"


def test_clinical_severity_non_moderate_severe_metric_unit_behavior() -> None:
    """ADV-071 / ADV-056: clinical_severity_non_moderate_severe matches Ing 2020 (104/128 = 0.8125)."""
    # 128 positive specimens on day 20: 24 moderate/severe_critical, 104 mild/asymptomatic
    specimens = [
        {"day": 20, "agent_id": i, "positive": True}
        for i in range(128)
    ] + [
        {"day": 20, "agent_id": 200 + i, "positive": False}
        for i in range(89)
    ]
    funnel_hosts = {
        str(i): {
            "symptom_severity_peak": (
                "severe_critical" if i < 8 else ("moderate" if i < 24 else ("mild" if i < 90 else "asymptomatic"))
            ),
        }
        for i in range(128)
    }
    payload = {
        "campaign_specimen_log": specimens,
        "funnel_hosts": funnel_hosts,
    }
    res = clinical_severity_non_moderate_severe(payload, day_filter=20)
    assert res["n_positive"] == 128
    assert res["n_moderate_severe"] == 24
    assert res["n_non_moderate_severe"] == 104
    assert res["clinical_severity_non_moderate_severe"] == pytest.approx(104.0 / 128.0)

    empty = clinical_severity_non_moderate_severe({"campaign_specimen_log": []}, day_filter=20)
    assert empty["n_positive"] == 0
    assert empty["clinical_severity_non_moderate_severe"] is None


def test_greg_mortimer_scenario_dedicated_platform_expedition_bundle_and_age_2() -> None:
    """ADV-034 / ADV-056 / ADV-071: static check of greg_mortimer platform, age bundle, infection_age=2.0."""
    scenarios = load_hull_scenarios(repo_root=str(REPO))
    gm = scenarios["greg_mortimer_2020"]

    assert gm.platform_id == "greg_mortimer"
    assert (REPO / "data/platforms/greg_mortimer/spatial_layout.json").is_file()
    assert gm.agent_profile_bundle == "data/scenarios/agent_profiles/greg_mortimer_2020_expedition.json"
    assert gm.explicit_seeds[0]["infection_age_days"] == pytest.approx(2.0)

    bundle = json.loads((REPO / gm.agent_profile_bundle).read_text(encoding="utf-8"))
    pax_tpl = bundle["class_templates"]["passenger_general"]
    pax_weights = dict(zip(pax_tpl["age_bands"], pax_tpl["age_band_weights"]))
    expected = EXPEDITION_PASSENGER_AGE_BRACKET["expedition_older_adult_bracket"]
    assert set(pax_weights) == set(expected)
    for band, weight in expected.items():
        assert pax_weights[band] == pytest.approx(weight)

    # Static run-spec dict generation only (ZERO simulation execution)
    spec_dict = build_run_spec_dict("greg_mortimer_2020", repo_root=str(REPO))
    assert spec_dict["catalog"]["platform_id"] == "greg_mortimer"
    assert spec_dict["config_overrides"]["initiation"]["explicit_seeds"][0]["infection_age_days"] == pytest.approx(2.0)


def test_gm_blind_val_01_deprecated_across_all_runners_and_governance_docs() -> None:
    """ADV-056 / ADV-071: GM-BLIND-VAL-01 deprecated in all runners, AGENTS.md, and campaign-preflight."""
    runner_names = ("entry.py", "cell.py", "lock_theta.py", "readout.py", "validate.py")
    for fname in runner_names:
        mod = _load_module(
            REPO / "campaigns/covid/gm_blind_val_01" / fname,
            f"gm01_{fname[:-3]}",
        )
        assert getattr(mod, "DEPRECATED", False) is True
        assert getattr(mod, "DEPRECATED_SUPERSEDED_BY", None) == "GM-BLIND-VAL-02"
        assert "DEPRECATED" in (mod.__doc__ or "")

    entry_mod = _load_module(REPO / "campaigns/covid/gm_blind_val_01/entry.py", "gm01_entry_warn")
    with pytest.warns(DeprecationWarning, match="GM-BLIND-VAL-02"):
        entry_mod.build_argv(
            SimpleNamespace(platform="greg_mortimer"),
            {
                "artifact": "cell_{seed}.json",
                "args": {"theta": 1e7, "arm_id": "hygiene_cycle"},
            },
            20200205,
            Path("/tmp/out"),
        )

    for rel in ("AGENTS.md", ".agents/skills/campaign-preflight/SKILL.md"):
        text = (REPO / rel).read_text(encoding="utf-8")
        assert "GM-BLIND-VAL-02" in text
        assert "deprecated" in text.lower()
