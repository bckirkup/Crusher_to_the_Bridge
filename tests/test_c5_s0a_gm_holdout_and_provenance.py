"""Cycle 5 Stage-0A (C5-S0A) gate-integrity, GM holdout safety, and provenance contracts.

Covers Gate IDs:
- ADV-092: Hard-archived GM-BLIND-VAL-01, sealed fail-closed GM-BLIND-VAL-02,
  re-centered [1e3..1e5] lattice, DP-UNION-04 lock provenance.
- ADV-056 / ADV-071: GM-BLIND-VAL-02 algebraic H1 < 217 & H2 parity, davies_flat
  sensitivity wiring, greg_mortimer_2020 dedicated hull routing, SOP-017 static
  setup-only crew exemption hygiene (ZERO GM simulation execution!).
- ADV-096 / ADV-065 / ADV-073: DECOMP-02b-v3 ledger indexing, mutable campaign
  receipts excluded from ENGINE_TREE_SHA256, fail-closed require_image_digest,
  S3 bucket hardening receipt, self-contained AWS verification gates.
- ADV-047: crusher_labs mid-pipeline round() removal and AST guard.
- ADV-037 / ADV-077 / ADV-082 / ADV-024 / ADV-043: AGENTS.md & SECURITY.md sync,
  Norovirus Stage 2A Explorer wording fix, and 3-tier provenance badges.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from crusher_labs.modalities.targeted_pcr import ct_from_mass  # noqa: E402
from crusher_labs.modalities.wearable import WearableDataStream  # noqa: E402
from crusher_labs.observation_core import InstrumentQC  # noqa: E402
from tests.test_c4_p1_stage0_regressions import (  # noqa: E402
    _build_shipped_engine,
    _decimal_round_calls_by_function,
)
import orchestrator_epoch as oe  # noqa: E402

CLOSED_NONESSENTIAL_GM_FUNCTIONS = frozenset(
    {
        "outdoor_recreation",
        "fitness",
        "public_entertainment",
        "public_atrium",
        "dining_buffet",
        "dining_specialty",
    },
)
EXPECTED_GM02_LATTICE = [1000.0, 1780.0, 3160.0, 5620.0, 10000.0, 31600.0, 100000.0]


def _load_py(rel: str, name: str):
    path = REPO / rel
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


# ── ADV-092: Hard-archived GM-BLIND-VAL-01 & campaign CLI isolation ─────────


def test_gm_blind_val_01_hard_archived_across_manifest_and_all_runners() -> None:
    """ADV-092: GM-BLIND-VAL-01 manifest is archived and every CLI runner fails closed."""
    spec = json.loads(
        (REPO / "campaigns/covid/gm_blind_val_01/campaign.json").read_text(encoding="utf-8"),
    )
    assert spec["archived"] is True
    assert spec["lifecycle_status"] == "archived_superseded"
    assert spec["superseded_by"] == "GM-BLIND-VAL-02"
    assert spec["require_image_digest"] is True
    assert spec["runtime_block_args"] is True
    assert all(b["args"]["theta"] is None for b in spec["blocks"].values())

    entry_mod = _load_py("campaigns/covid/gm_blind_val_01/entry.py", "c5_gm01_entry")
    cell_mod = _load_py("campaigns/covid/gm_blind_val_01/cell.py", "c5_gm01_cell")
    lock_mod = _load_py("campaigns/covid/gm_blind_val_01/lock_theta.py", "c5_gm01_lock")
    readout_mod = _load_py("campaigns/covid/gm_blind_val_01/readout.py", "c5_gm01_readout")
    validate_mod = _load_py("campaigns/covid/gm_blind_val_01/validate.py", "c5_gm01_validate")

    with pytest.raises(RuntimeError, match="ADV-092.*GM-BLIND-VAL-02"):
        entry_mod.build_argv(
            SimpleNamespace(platform="greg_mortimer"),
            {"artifact": "cell_{seed}.json", "args": {"theta": 1e4, "arm_id": "hygiene_cycle"}},
            20200205,
            Path("/tmp/out"),
        )
    with pytest.raises(RuntimeError, match="ADV-092"):
        cell_mod.main(["--help"])
    with pytest.raises(RuntimeError, match="ADV-092"):
        lock_mod.main([])
    with pytest.raises(RuntimeError, match="ADV-092"):
        readout_mod.main([])
    with pytest.raises(RuntimeError, match="ADV-092"):
        validate_mod.main([])


def test_scripts_campaign_hides_and_refuses_gm01_and_refuses_sealed_gm02(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """ADV-092: scripts/campaign list hides archived gm_blind_val_01; submit/run refuse gm01 and sealed gm02."""
    launcher = _load_py("scripts/campaign", "c5_campaign_launcher")
    assert launcher.cmd_list(SimpleNamespace()) == 0
    listed = capsys.readouterr().out
    assert "covid/gm_blind_val_01" not in listed
    assert "covid/gm_blind_val_02" in listed
    assert "covid/dp_union_03" in listed

    gm01_spec = json.loads(
        (REPO / "campaigns/covid/gm_blind_val_01/campaign.json").read_text(encoding="utf-8"),
    )
    gm02_spec = json.loads(
        (REPO / "campaigns/covid/gm_blind_val_02/campaign.json").read_text(encoding="utf-8"),
    )
    with pytest.raises(SystemExit, match="hard-archived.*GM-BLIND-VAL-02"):
        launcher._render_jobdef(gm01_spec, "123456789012", "us-east-1")
    with pytest.raises(SystemExit, match="SEALED.*ADV-092"):
        launcher._render_jobdef(gm02_spec, "123456789012", "us-east-1")

    for target, pattern in (
        ("covid/gm_blind_val_01", "hard-archived"),
        ("covid/gm_blind_val_02", "SEALED"),
    ):
        submit_args = SimpleNamespace(
            analysis_spec=None,
            campaign=target,
            block="gm_primary",
            bucket="test-bucket",
            region="us-east-1",
            queue=None,
        )
        with pytest.raises(SystemExit, match=pattern):
            launcher.cmd_submit(submit_args)
        run_args = SimpleNamespace(
            campaign=target,
            block="gm_primary",
            index=0,
            out=None,
        )
        with pytest.raises(SystemExit, match=pattern):
            launcher.cmd_run(run_args)


# ── ADV-056 / ADV-071 / ADV-092: GM-BLIND-VAL-02 design, sealing, & lock ───


def test_gm_blind_val_02_design_and_sealed_campaign_contracts() -> None:
    """ADV-056 / ADV-071 / ADV-092: re-centered [1e3..1e5] lattice, H1<217, davies_flat, sealed null theta."""
    design = json.loads(
        (REPO / "picard_framework/runs/covid_gm_blind_val_02_design.json").read_text(
            encoding="utf-8",
        ),
    )
    assert design["thetas"] == EXPECTED_GM02_LATTICE
    assert design["theta_envelope_cells"] == 350
    assert design["status"] == "pre_registered_unexecuted"
    assert design["theta_lock"]["theta"] is None
    assert design["scenario_id"] == "greg_mortimer_2020"
    h1_hi = design["blind_validation"]["covid_h1"]["median_band"][1]
    assert h1_hi < 217
    assert design["blind_validation"]["covid_h2"]["enters_replays_verdict"] is False
    assert "davies_flat" in design["sensitivity_options"]
    arm_ids = {arm["arm_id"] for arm in design["arms"]}
    assert {"gm_dp_parity", "gm_dp_parity_davies_flat"} <= arm_ids

    scenarios = json.loads(
        (REPO / "data/scenarios/covid_hull_scenarios.json").read_text(encoding="utf-8"),
    )
    gm_scenario = next(
        s for s in scenarios["scenarios"] if s["scenario_id"] == "greg_mortimer_2020"
    )
    assert gm_scenario["platform_id"] == "greg_mortimer"
    assert (REPO / "data/platforms/greg_mortimer/spatial_layout.json").is_file()

    campaign = json.loads(
        (REPO / "campaigns/covid/gm_blind_val_02/campaign.json").read_text(encoding="utf-8"),
    )
    assert campaign["sealed"] is True
    assert campaign["status"] == "sealed"
    assert campaign["theta_lock"]["theta"] is None
    assert campaign["image_digest"] is None
    assert campaign["require_image_digest"] is True
    assert campaign["blocks"]["gm_primary"]["args"]["theta"] is None
    assert campaign["blocks"]["gm_davies_flat_sensitivity"]["args"]["theta"] is None
    assert campaign["sensitivity_options"]["davies_flat"]["block"] == "gm_davies_flat_sensitivity"


def test_gm_blind_val_02_entry_fails_closed_when_sealed_and_accepts_unlocked_fixture(
    tmp_path: Path,
) -> None:
    """ADV-092: GM-BLIND-VAL-02 entry refuses sealed/null-theta execution; builds argv only on unlocked fixture."""
    entry_mod = _load_py("campaigns/covid/gm_blind_val_02/entry.py", "c5_gm02_entry")
    block = {
        "artifact": "cell_{seed}.json",
        "args": {"theta": None, "arm_id": "gm_dp_parity"},
    }
    # Negative controls against real sealed repo campaign.json
    with pytest.raises(RuntimeError, match="SEALED"):
        entry_mod.build_argv(SimpleNamespace(platform="greg_mortimer"), block, 20200205, tmp_path)
    with pytest.raises(RuntimeError, match="SEALED"):
        entry_mod.main([])

    # Negative control: unsealed flag but null theta still refuses
    null_theta_campaign = tmp_path / "campaign_null_theta.json"
    null_theta_campaign.write_text(
        json.dumps({"sealed": False, "status": "unlocked", "theta_lock": {"theta": None}}),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="theta_lock.theta is null"):
        entry_mod.build_argv(
            SimpleNamespace(platform="greg_mortimer"),
            {"artifact": "cell_{seed}.json", "args": {"theta": 10000.0, "arm_id": "gm_dp_parity"}},
            20200205,
            tmp_path,
            campaign_path=null_theta_campaign,
        )

    # Positive control (argv construction ONLY — zero simulation execution!)
    unlocked_campaign = tmp_path / "campaign_unlocked.json"
    unlocked_campaign.write_text(
        json.dumps({"sealed": False, "status": "locked", "theta_lock": {"theta": 10000.0}}),
        encoding="utf-8",
    )
    cmd, artifact = entry_mod.build_argv(
        SimpleNamespace(platform="greg_mortimer"),
        {"artifact": "cell_{seed}.json", "args": {"theta": 10000.0, "arm_id": "gm_dp_parity"}},
        20200205,
        tmp_path,
        campaign_path=unlocked_campaign,
    )
    assert "--theta" in cmd
    assert "10000.0" in cmd
    assert artifact == tmp_path / "cell_20200205.json"

    # Negative control: mismatched block arg theta refused even when unlocked
    with pytest.raises(RuntimeError, match="does not match"):
        entry_mod.build_argv(
            SimpleNamespace(platform="greg_mortimer"),
            {"artifact": "cell_{seed}.json", "args": {"theta": 3160.0, "arm_id": "gm_dp_parity"}},
            20200205,
            tmp_path,
            campaign_path=unlocked_campaign,
        )


def _write_dp04_readout(
    path: Path,
    *,
    campaign_id: str | None = "DP-UNION-04",
    design_id: str | None = None,
    task_id: str | None = None,
    status: str = "LOCKED",
    theta_star: float | None = 10000.0,
    training_only: bool = True,
    held_out_targets_read: bool = False,
) -> Path:
    """Write a producer-shaped DP-UNION-04 readout matching dp_union_04/readout.py."""
    payload: dict[str, Any] = {
        "firewall": {
            "held_out_targets_read": held_out_targets_read,
            "blocked_targets_scored": [],
        },
        "completeness": {"complete": True},
        "theta_selection": {
            "status": status,
            "theta_star": theta_star,
            "uses_only_training_observables": training_only,
        },
    }
    if campaign_id is not None:
        payload["campaign_id"] = campaign_id
    if design_id is not None:
        payload["design_id"] = design_id
    if task_id is not None:
        payload["task_id"] = task_id
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_gm_blind_val_02_lock_theta_enforces_dp_union_04_provenance_and_lattice(
    tmp_path: Path,
) -> None:
    """ADV-092: GM-BLIND-VAL-02 lock_theta enforces DP-UNION-04 provenance, lattice membership, and idempotency."""
    lock_mod = _load_py("campaigns/covid/gm_blind_val_02/lock_theta.py", "c5_gm02_lock")
    design_copy = tmp_path / "design.json"
    campaign_copy = tmp_path / "campaign.json"
    design_copy.write_text(
        (REPO / "picard_framework/runs/covid_gm_blind_val_02_design.json").read_text(
            encoding="utf-8",
        ),
        encoding="utf-8",
    )
    campaign_copy.write_text(
        (REPO / "campaigns/covid/gm_blind_val_02/campaign.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    # Negative controls: wrong campaign_id, conflicting design_id, missing IDs, firewall leak,
    # NO-ADMISSIBLE, non-training-only, off-lattice theta
    wrong_source = _write_dp04_readout(
        tmp_path / "wrong_source.json", campaign_id="DP-UNION-03",
    )
    with pytest.raises(ValueError, match="DP-UNION-04"):
        lock_mod.lock_theta(wrong_source, design_path=design_copy, campaign_path=campaign_copy)

    conflicting_design = _write_dp04_readout(
        tmp_path / "conflict.json", campaign_id="DP-UNION-04", design_id="covid-dp-union-03",
    )
    with pytest.raises(ValueError, match="covid-dp-union-04"):
        lock_mod.lock_theta(conflicting_design, design_path=design_copy, campaign_path=campaign_copy)

    missing_ids = _write_dp04_readout(tmp_path / "missing_ids.json", campaign_id=None)
    with pytest.raises(ValueError, match="none were present"):
        lock_mod.lock_theta(missing_ids, design_path=design_copy, campaign_path=campaign_copy)

    firewall_leak = _write_dp04_readout(
        tmp_path / "firewall_leak.json", held_out_targets_read=True,
    )
    with pytest.raises(ValueError, match="held_out_targets_read"):
        lock_mod.lock_theta(firewall_leak, design_path=design_copy, campaign_path=campaign_copy)

    no_admissible = _write_dp04_readout(
        tmp_path / "no_adm.json", status="NO-ADMISSIBLE", theta_star=None,
    )
    with pytest.raises(ValueError, match="NO-ADMISSIBLE"):
        lock_mod.lock_theta(no_admissible, design_path=design_copy, campaign_path=campaign_copy)

    leaked_eval = _write_dp04_readout(tmp_path / "leaked.json", training_only=False)
    with pytest.raises(ValueError, match="uses_only_training_observables"):
        lock_mod.lock_theta(leaked_eval, design_path=design_copy, campaign_path=campaign_copy)

    off_lattice = _write_dp04_readout(tmp_path / "off_lattice.json", theta_star=1e7)
    with pytest.raises(ValueError, match="outside GM-BLIND-VAL-02 declared lattice"):
        lock_mod.lock_theta(off_lattice, design_path=design_copy, campaign_path=campaign_copy)

    # Positive control: valid DP-UNION-04 readout locks both design and campaign atomically
    valid = _write_dp04_readout(tmp_path / "dp04_valid.json", theta_star=10000.0)
    receipt_path = tmp_path / "lock_receipt.json"
    first = lock_mod.lock_theta(
        valid, design_path=design_copy, campaign_path=campaign_copy, out_path=receipt_path,
    )
    assert first["theta_star"] == pytest.approx(10000.0)
    assert first["no_heldout_evaluation_performed"] is True
    assert receipt_path.is_file()
    updated_campaign = json.loads(campaign_copy.read_text(encoding="utf-8"))
    assert updated_campaign["theta_lock"]["theta"] == pytest.approx(10000.0)
    assert updated_campaign["blocks"]["gm_primary"]["args"]["theta"] == pytest.approx(10000.0)
    assert updated_campaign["blocks"]["gm_davies_flat_sensitivity"]["args"]["theta"] == pytest.approx(
        10000.0,
    )

    # Idempotent same-readout rerun preserves timestamp; mismatched theta rewrite is refused
    second = lock_mod.lock_theta(valid, design_path=design_copy, campaign_path=campaign_copy)
    assert second["locked_at_utc"] == first["locked_at_utc"]

    different_theta = _write_dp04_readout(tmp_path / "dp04_other.json", theta_star=31600.0)
    with pytest.raises(ValueError, match="refusing rewrite"):
        lock_mod.lock_theta(different_theta, design_path=design_copy, campaign_path=campaign_copy)


# ── ADV-056 / ADV-071: SOP-017 static/setup-only Greg Mortimer crew check ──


def test_gm_sop017_static_setup_zero_working_crew_on_closed_decks() -> None:
    """ADV-060 / ADV-069 / ADV-084 / ADV-092: real 223-agent GM 0-epoch verification (ZERO sim epochs)."""
    import contextlib
    import io

    from picard_framework.covid_theta_fit import build_fit_run_spec
    from picard_framework.run_spec import PicardRunSpec
    from picard_framework.simulation.ship_simulation import ShipSimulation

    protocols = json.loads(
        (REPO / "data/config/protocols_covid_pf_gm.json").read_text(encoding="utf-8"),
    )
    sop017 = next(p for p in protocols["protocols"] if p["protocol_id"] == "SOP-017")
    mods = sop017["modifiers"]
    essential_depts = (
        "Hotel_Steward",
        "crew_galley",
        "crew_engineering",
        "crew_bridge",
        "crew_medical",
    )
    expected_gm_counts = {
        "passenger_general": 128,
        "Hotel_Steward": 24,
        "crew_galley": 16,
        "crew_engineering": 10,
        "crew_medical": 2,
        "crew_bridge": 3,
        "crew_general": 40,
    }
    assert mods.get("exempt_fraction_denominator") == "class_roster"
    assert set(essential_depts).issubset(mods["exempt_classes"])
    assert "crew_general" in mods["exempt_classes"]
    assert set(essential_depts).issubset(mods["exempt_fraction"])
    assert mods["exempt_fraction"]["crew_general"] == pytest.approx(0.08)
    assert mods["crew_berthing"]["mode"] == "cohort"
    assert len(mods["exempt_work_zones"]) >= 6
    assert all(str(z).startswith("function:") for z in mods["exempt_work_zones"])

    spatial = json.loads(
        (REPO / "data/platforms/greg_mortimer/spatial_layout.json").read_text(encoding="utf-8"),
    )
    zone_types = {z["id"]: z.get("type", "") for z in spatial["zones"]}
    zone_funcs = {z["id"]: z.get("zone_function", "") for z in spatial["zones"]}

    # Real 223-agent build_fit_run_spec("greg_mortimer_2020") 0-epoch verification (ZERO sim.step() calls!)
    for seed in (42, 20200205, 20200315, 20200319):
        raw = build_fit_run_spec(
            "greg_mortimer_2020", 10000.0, seed, num_epochs=1, repo_root=str(REPO),
        )
        raw.setdefault("catalog", {})["protocols_path"] = "data/config/protocols_covid_pf_gm.json"
        sim = ShipSimulation(PicardRunSpec.from_picard_dict(str(REPO), raw))
        with contextlib.redirect_stdout(io.StringIO()):
            sim.initialize()
        assert sim.epoch <= 0, "Holdout firewall: zero GM epochs may be stepped"
        assert len(sim.engine.agents) == 223

        tally: dict[str, int] = {}
        for agent in sim.engine.agents:
            tally[agent.agent_class] = tally.get(agent.agent_class, 0) + 1
        assert tally == expected_gm_counts

        agent_dicts = [
            {
                "agent_id": a.agent_id,
                "agent_class": a.agent_class,
                "work_zone": getattr(a, "work_zone", None),
            }
            for a in sim.engine.agents
        ]
        state = SimpleNamespace(exempt_fraction_draws={})
        exempt_ids = oe._order_exempt_ids(
            agent_dicts,
            mods,
            state,
            "SOP-017",
            seed,
            zone_types=zone_types,
            zones=spatial["zones"],
        )
        assert exempt_ids, "SOP-017 must retain essential GM crew exemptions"
        crew_exempt = [
            a for a in agent_dicts
            if a["agent_id"] in exempt_ids and a["agent_class"] != "passenger_general"
        ]
        realized_exempt_share = len(crew_exempt) / 95.0
        assert 19 <= len(crew_exempt) <= 28
        assert 0.20 <= realized_exempt_share <= 0.30

        exempt_by_dept: dict[str, int] = {}
        for rec in crew_exempt:
            exempt_by_dept[rec["agent_class"]] = exempt_by_dept.get(rec["agent_class"], 0) + 1
        for dept in essential_depts:
            assert exempt_by_dept.get(dept, 0) > 0, (
                f"seed={seed}: essential dept {dept} has 0 exempt GM crew ({exempt_by_dept})"
            )

        closed_deck_workers = [
            a for a in crew_exempt
            if zone_funcs.get(str(a["work_zone"] or ""), "") in CLOSED_NONESSENTIAL_GM_FUNCTIONS
        ]
        assert closed_deck_workers == []

    # Negative control: synthetic crew_general stationed in a closed public_entertainment zone
    # is NOT exempted by exempt_work_zones (even with exempt_fraction=1.0).
    closed_zone = next(
        z["id"]
        for z in spatial["zones"]
        if z.get("zone_function") in CLOSED_NONESSENTIAL_GM_FUNCTIONS
    )
    probe_mods = {**mods, "exempt_fraction": {"crew_general": 1.0}}
    probe_exempt = oe._order_exempt_ids(
        [{"agent_id": 999999, "agent_class": "crew_general", "work_zone": closed_zone}],
        probe_mods,
        SimpleNamespace(exempt_fraction_draws={}),
        "SOP-017",
        42,
        zone_types=zone_types,
        zones=spatial["zones"],
    )
    assert 999999 not in probe_exempt


def test_gm_blind_val_02_protocols_path_bound_and_fails_closed_when_omitted(
    tmp_path: Path,
) -> None:
    """ADV-069 / ADV-092: GM-BLIND-VAL-02 binds protocols_covid_pf_gm.json and fails closed if omitted."""
    from dataclasses import replace

    from picard_framework.covid_boarding_screen import (
        ScreenCell,
        load_design,
        prepare_cell_run_spec,
    )

    design_file = REPO / "picard_framework/runs/covid_gm_blind_val_02_design.json"
    design_doc = json.loads(design_file.read_text(encoding="utf-8"))
    assert design_doc["protocols_path"] == "data/config/protocols_covid_pf_gm.json"
    assert design_doc["status"] == "pre_registered_unexecuted"
    assert design_doc["theta_lock"]["theta"] is None

    loaded = load_design(str(design_file), repo_root=str(REPO))
    assert loaded.protocols_path == "data/config/protocols_covid_pf_gm.json"
    for idx, arm_id in enumerate(loaded.arm_ids):
        cell = ScreenCell(
            index=idx,
            scenario_id="greg_mortimer_2020",
            theta=10000.0,
            infection_age_days=2.0,
            imports=1,
            seed=20200315,
            arm_id=arm_id,
        )
        raw = prepare_cell_run_spec(loaded, cell, num_epochs=1, repo_root=str(REPO))
        assert raw["catalog"]["protocols_path"] == "data/config/protocols_covid_pf_gm.json"

    # Negative control 1: load_design refuses GM-BLIND-VAL-02 design omitting protocols_path
    stripped_doc = {k: v for k, v in design_doc.items() if k != "protocols_path"}
    for arm in stripped_doc.get("arms", []):
        arm["overrides"] = {
            k: v for k, v in (arm.get("overrides") or {}).items() if k != "protocols_path"
        }
    stripped_path = tmp_path / "gm02_no_protocols.json"
    stripped_path.write_text(json.dumps(stripped_doc), encoding="utf-8")
    with pytest.raises(ValueError, match="protocols_path"):
        load_design(str(stripped_path), repo_root=str(tmp_path))

    # Negative control 2: prepare_cell_run_spec fails closed on in-memory design omitting protocols_path
    stripped_arms = tuple(
        {
            **arm,
            "overrides": {
                k: v for k, v in (arm.get("overrides") or {}).items()
                if k != "protocols_path"
            },
        }
        for arm in loaded.arms
    )
    unbound_design = replace(loaded, protocols_path=None, arms=stripped_arms)
    with pytest.raises(ValueError, match="protocols_path"):
        prepare_cell_run_spec(
            unbound_design,
            ScreenCell(
                index=0,
                scenario_id="greg_mortimer_2020",
                theta=10000.0,
                infection_age_days=2.0,
                imports=1,
                seed=20200315,
                arm_id="replay_baseline",
            ),
            num_epochs=1,
            repo_root=str(REPO),
        )

    # Negative control 3: gm_blind_val_02/entry.py fails closed when protocols_path is omitted
    entry_mod = _load_py("campaigns/covid/gm_blind_val_02/entry.py", "c5_gm02_entry_proto")
    unlocked_campaign = tmp_path / "campaign_unlocked.json"
    unlocked_campaign.write_text(
        json.dumps({"sealed": False, "status": "locked", "theta_lock": {"theta": 10000.0}}),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="protocols_path"):
        entry_mod.build_argv(
            SimpleNamespace(platform="greg_mortimer"),
            {
                "artifact": "cell_{seed}.json",
                "args": {
                    "theta": 10000.0,
                    "arm_id": "gm_dp_parity",
                    "design": str(stripped_path),
                },
            },
            20200315,
            tmp_path,
            campaign_path=unlocked_campaign,
        )


def test_fleet_cruise_departmental_crew_schema_parity_and_protocol_hygiene() -> None:
    """ADV-060 / ADV-069 / ADV-078 / ADV-084: 7-hull schema parity + zero broken DEDQUARTER patterns."""
    from engines.infection_dynamics_bridge import KorkinShipEngine
    from simulation_utils.platform_complement import (
        active_cruise_platforms,
        cruise_departmental_agent_classes,
        declared_complement,
    )

    hulls = active_cruise_platforms()
    assert len(hulls) >= 7
    assert "greg_mortimer" in hulls
    assert "diamond_princess" in hulls

    dp_catalog = json.loads(
        (REPO / "data/config/protocols_covid_dp_dedicated.json").read_text(encoding="utf-8"),
    )
    deddept_mods = next(
        p for p in dp_catalog["protocols"] if p["protocol_id"] == "SOP-017-DEDDEPT"
    )["modifiers"]
    essential_depts = (
        "Hotel_Steward",
        "crew_galley",
        "crew_engineering",
        "crew_bridge",
        "crew_medical",
    )

    for hull in hulls:
        nom_pax, nom_crew = declared_complement(hull)
        classes = cruise_departmental_agent_classes(hull)
        layout = json.loads(
            (REPO / "data/platforms" / hull / "spatial_layout.json").read_text(encoding="utf-8"),
        )
        engine_zones = [{**z, "name": z.get("name") or z["id"]} for z in layout["zones"]]
        ztypes = {z["id"]: z.get("type", "") for z in layout["zones"]}
        zfuncs = {z["id"]: z.get("zone_function", "") for z in layout["zones"]}
        eng = KorkinShipEngine(
            num_passengers=nom_pax,
            num_crew=nom_crew,
            initial_infected=0,
            zones=engine_zones,
            agent_classes=classes,
            seed=42,
        )
        assert len(eng.agents) == nom_pax + nom_crew
        tally: dict[str, int] = {}
        for agent in eng.agents:
            tally[agent.agent_class] = tally.get(agent.agent_class, 0) + 1
        assert tally["passenger_general"] == nom_pax
        assert sum(v for k, v in tally.items() if k != "passenger_general") == nom_crew
        for dept in (*essential_depts, "crew_general"):
            assert tally.get(dept, 0) >= 1, f"{hull} missing {dept}"

        # Semantic duty selector "function:medical" resolves to a medical zone on all hulls
        resolved_med = eng._resolve_duty_zone("function:medical")
        assert zfuncs.get(resolved_med, "").startswith("medical") or "med" in resolved_med.lower()

        adicts = [
            {"agent_id": a.agent_id, "agent_class": a.agent_class, "work_zone": a.work_zone}
            for a in eng.agents
        ]
        exempt_ids = oe._order_exempt_ids(
            adicts,
            deddept_mods,
            SimpleNamespace(exempt_fraction_draws={}),
            "SOP-017-DEDDEPT",
            42,
            zone_types=ztypes,
            zones=layout["zones"],
        )
        crew_ex = [a for a in adicts if a["agent_id"] in exempt_ids and a["agent_class"] != "passenger_general"]
        share = len(crew_ex) / nom_crew
        assert 0.20 <= share <= 0.30, f"{hull}: share={share:.4f}"
        for dept in essential_depts:
            assert any(a["agent_class"] == dept for a in crew_ex), f"{hull} has 0 exempt {dept}"
        assert [
            a for a in crew_ex if zfuncs.get(str(a["work_zone"] or ""), "") in CLOSED_NONESSENTIAL_GM_FUNCTIONS
        ] == []

    # Protocol catalog hygiene: zero remaining denom=None double-filter across data/config/protocols*.json
    for proto_file in sorted((REPO / "data/config").glob("protocols*.json")):
        catalog = json.loads(proto_file.read_text(encoding="utf-8"))
        for proto in catalog.get("protocols", []):
            mods = proto.get("modifiers") or {}
            if mods.get("exempt_fraction") and mods.get("exempt_work_zones"):
                assert mods.get("exempt_fraction_denominator") == "class_roster", (
                    f"{proto_file.name}::{proto['protocol_id']} retains broken denom=None double-filter"
                )
            if proto.get("protocol_id") == "SOP-017-DEDQUARTER":
                assert proto.get("retired") is True
                assert proto.get("superseded_by") == "SOP-017-DEDDEPT"


def test_covid_boarding_screen_separates_assigned_vs_surviving_exempt_and_serializes_caregiver_telemetry() -> None:
    """ADV-078 / ADV-084 / ADV-097: separate initial assigned_exempt_share from surviving crew and serialize caregiver counters."""
    import contextlib
    import io

    from picard_framework import covid_boarding_screen as cbs
    from picard_framework.run_spec import PicardRunSpec
    from picard_framework.simulation.ship_simulation import ShipSimulation

    design = cbs.load_design(repo_root=str(REPO))
    cell = cbs.ScreenCell(
        index=0,
        scenario_id="diamond_princess_2020",
        theta=1e10,
        infection_age_days=0.0,
        imports=1,
        seed=20200205,
    )
    raw = cbs.prepare_cell_run_spec(design, cell, num_epochs=2, repo_root=str(REPO))
    raw.setdefault("catalog", {})["protocols_path"] = "data/config/protocols_covid_dp_dedicated.json"
    raw["config_overrides"]["scenario_schedule"]["protocols"] = [
        {
            "protocol_id": "SOP-017-DEDDEPT",
            "start_day": 0,
            "end_day": 2,
            "start_hour_of_day": 1,
            "end_hour_of_day": None,
        },
    ]

    ledger = cbs.QuarantineAttributionLedger()
    sim = ShipSimulation(PicardRunSpec.from_picard_dict(str(REPO), raw))
    sim.epoch_observer = ledger.observe
    with contextlib.redirect_stdout(io.StringIO()):
        sim.initialize()
        sim.step()
        pre_isolated_med = [
            a.agent_id for a in sim.engine.agents if a.agent_class == "crew_medical"
        ][:2]
        sim.state.isolated_ids.update(pre_isolated_med)
        sim.step()

    payload = cbs.cell_payload(design, cell, sim, ledger, raw)
    cw_block = cbs._crew_window_block(sim, ledger)
    assert payload["crew_total"] == 1045
    assert payload["assigned_exempt_crew_count"] == 268
    assert payload["assigned_exempt_share"] == pytest.approx(268 / 1045)
    assert payload["pre_activation_isolated_exempt_crew_count"] == 2
    assert payload["surviving_exempt_crew_count"] == 266
    assert payload["surviving_exempt_crew_share"] == pytest.approx(266 / 1045)
    assert payload["realized_exempt_crew_count"] == 266
    assert payload["realized_exempt_share"] == pytest.approx(266 / 1045)
    assert payload["assigned_exempt_share"] > payload["realized_exempt_share"]
    assert payload["galley_crew_cabin_deliveries"] == 0
    assert payload["galley_crew_emesis_cleanups"] == 0
    assert payload["n_hotel_stewards"] == 260
    assert cw_block["galley_crew_cabin_deliveries"] == 0
    assert cw_block["galley_crew_emesis_cleanups"] == 0
    assert cw_block["n_hotel_stewards"] == 260
    assert cw_block["at_activation"]["assigned_exempt_crew_count"] == 268
    assert cw_block["at_activation"]["surviving_exempt_crew_count"] == 266
    assert cw_block["at_activation"]["pre_activation_isolated_exempt_crew_count"] == 2


# ── ADV-096 / ADV-065 / ADV-073: Digest fail-closed & mutable tree hash ───


def test_require_image_digest_fails_closed_positive_and_negative_controls() -> None:
    """ADV-096 / ADV-065: scripts/campaign rejects null/missing/malformed digests and require_image_digest=false."""
    launcher = _load_py("scripts/campaign", "c5_campaign_digest")
    good_digest = "sha256:" + "a" * 64
    base_spec = {
        "name": "synthetic_digest_test",
        "image_tag": "test-tag",
        "image_digest": good_digest,
        "require_image_digest": True,
        "resources": {"vcpu": "1", "memory": "2048"},
    }
    # Positive control: valid pinned digest resolves cleanly
    sep, ref = launcher._resolve_pinned_image(base_spec)
    assert (sep, ref) == ("@", good_digest)
    rendered = launcher._render_jobdef(base_spec, "123456789012", "us-east-1")
    assert rendered["containerProperties"]["image"].endswith(f"@{good_digest}")

    # Negative controls: null digest, missing digest, malformed digest, require_image_digest=false
    for bad_spec, expected_msg in (
        ({**base_spec, "image_digest": None}, "image_digest is required"),
        ({k: v for k, v in base_spec.items() if k != "image_digest"}, "image_digest is required"),
        ({**base_spec, "image_digest": "sha256:deadbeef"}, "image_digest is required"),
        ({**base_spec, "require_image_digest": False}, "require_image_digest cannot be false"),
        (
            {"name": "legacy_no_flag", "image_tag": "mutable-tag-only", "image_digest": None},
            "image_digest is required",
        ),
    ):
        with pytest.raises(SystemExit, match=expected_msg):
            launcher._resolve_pinned_image(bad_spec)


def test_aws_container_verification_uses_synthetic_specs_not_gm01() -> None:
    """ADV-092 / ADV-065: AWS verification negative-control gates pass without gm_blind_val_01."""
    verify_mod = _load_py(
        "tools/reproducibility/aws_container_verification.py",
        "c5_aws_container_verification",
    )
    src = (REPO / "tools/reproducibility/aws_container_verification.py").read_text(encoding="utf-8")
    assert "campaigns/covid/gm_blind_val_01" not in src
    launcher = _load_py("scripts/campaign", "c5_aws_verify_launcher")
    digest_gate = verify_mod._missing_digest_gate(launcher)
    assert digest_gate["rejected"] is True
    canary_gate = verify_mod._missing_canary_gate(launcher)
    assert canary_gate["rejected"] is True
    assert canary_gate["aws_invocations_before_rejection"] == 0


def test_engine_tree_sha256_excludes_mutable_campaign_receipts_and_tracks_code(
    tmp_path: Path,
) -> None:
    """ADV-096 / ADV-073: mutable campaign receipts/ledgers never drift ENGINE_TREE_SHA256; code edits do."""
    writer = _load_py("deploy/aws/write_engine_tree_sha256.py", "c5_tree_sha_writer")
    tree_a = tmp_path / "tree_a"
    tree_b = tmp_path / "tree_b"
    for root_dir in (tree_a, tree_b):
        (root_dir / "campaigns/covid/gm_blind_val_02").mkdir(parents=True)
        (root_dir / "campaigns/covid/gm_blind_val_02/entry.py").write_text(
            "print('sealed')\n", encoding="utf-8",
        )
        (root_dir / "campaigns/covid/gm_blind_val_02/campaign.json").write_text(
            '{"sealed": true}\n', encoding="utf-8",
        )

    # Positive control: adding mutable receipts / LEDGER.md / READOUT*.md does NOT change hash
    (tree_b / "campaigns/covid/gm_blind_val_02/receipts").mkdir(parents=True)
    (tree_b / "campaigns/covid/gm_blind_val_02/receipts/run_01.json").write_text(
        '{"status": "SUCCEEDED"}\n', encoding="utf-8",
    )
    (tree_b / "campaigns/covid/gm_blind_val_02/LEDGER.md").write_text("# ledger\n", encoding="utf-8")
    (tree_b / "campaigns/covid/gm_blind_val_02/READOUT_v1.md").write_text("# ro\n", encoding="utf-8")
    assert writer.engine_tree_sha256(tree_a) == writer.engine_tree_sha256(tree_b)

    # Negative control: modifying an executable campaign file MUST change hash
    (tree_b / "campaigns/covid/gm_blind_val_02/entry.py").write_text(
        "print('modified')\n", encoding="utf-8",
    )
    assert writer.engine_tree_sha256(tree_a) != writer.engine_tree_sha256(tree_b)


# ── ADV-047 / ADV-096: crusher_labs mid-pipeline rounding guard ───────────


def test_crusher_labs_mid_pipeline_preserves_float64_precision_and_ast_guard() -> None:
    """ADV-047 / ADV-096: zero mid-pipeline decimal round() in PCR Ct, QC carryover, and wearable noise."""
    # AST check on targeted_pcr.py (0 decimal round() calls anywhere in file)
    tpcr_path = REPO / "crusher_labs/modalities/targeted_pcr.py"
    assert _decimal_round_calls_by_function(tpcr_path.read_text(encoding="utf-8"), str(tpcr_path)) == []

    # AST check on mid-pipeline functions in observation_core.py and wearable.py
    obs_path = REPO / "crusher_labs/observation_core.py"
    obs_rounds = _decimal_round_calls_by_function(obs_path.read_text(encoding="utf-8"), str(obs_path))
    forbidden_obs_funcs = {"_compute_ct", "process_sample"}
    obs_offenders = [item for item in obs_rounds if item[0] in forbidden_obs_funcs]
    assert obs_offenders == [], f"Mid-pipeline round() found in observation_core.py: {obs_offenders}"

    wearable_path = REPO / "crusher_labs/modalities/wearable.py"
    wearable_rounds = _decimal_round_calls_by_function(
        wearable_path.read_text(encoding="utf-8"),
        str(wearable_path),
    )
    wearable_offenders = [item for item in wearable_rounds if item[0] == "_apply_observation_noise"]
    assert wearable_offenders == [], (
        f"Mid-pipeline round() found in wearable._apply_observation_noise: {wearable_offenders}"
    )

    # Positive runtime controls: float64 precision exceeds 2-decimal truncation
    ct = ct_from_mass(1.23456789123, extraction_efficiency=0.85)
    assert ct is not None
    assert abs(ct - round(ct, 2)) > 1e-6

    qc = InstrumentQC(cross_contamination_rate=0.0123456789, rng=np.random.default_rng(7))
    qc.process_sample(1.0)
    _, carryover = qc.process_sample(0.5)
    assert carryover == pytest.approx(0.0123456789, rel=1e-15, abs=0.0)
    assert abs(carryover - round(carryover, 6)) > 0.0

    stream = WearableDataStream(
        rng=np.random.default_rng(42),
        observation_noise_sigma=1.0,
        sync_dropout_prob=0.0,
    )
    observed = stream._apply_observation_noise(
        {"summary": {"heart_rate": {"mean": 70.0, "min": 65.0, "max": 75.0, "anomaly": False}}},
    )
    hr_mean = observed["summary"]["heart_rate"]["mean"]
    assert abs(hr_mean - round(hr_mean, 2)) > 1e-6


# ── ADV-096 / ADV-082 / ADV-037 / ADV-077 / ADV-024 / ADV-043: Docs & Ledgers


def test_decomp_02b_v3_indexed_in_ledgers_and_s3_hardening_archived() -> None:
    """ADV-096 / ADV-082: DECOMP-02b-v3 indexed verbatim from receipt and S3 hardening archived."""
    receipt = json.loads(
        (REPO / "docs/covid/covid_dp_route_decomp_02b_receipt_v3.json").read_text(encoding="utf-8"),
    )
    prov = receipt["provenance"]
    expected_sha = prov["frozen_head_sha"]
    expected_tree = prov["runtime_engine_tree_sha256"]
    expected_digest = prov["campaign_image_digest"]

    for rel in (
        "docs/ledger/COVID-DP-ROUTE-DECOMP-02B.md",
        "docs/covid/covid_open_ledger.md",
    ):
        txt = (REPO / rel).read_text(encoding="utf-8")
        assert expected_sha in txt, f"{rel} missing DECOMP-02b-v3 commit SHA"
        assert expected_tree in txt, f"{rel} missing DECOMP-02b-v3 tree SHA"
        assert expected_digest in txt, f"{rel} missing DECOMP-02b-v3 ECR digest"
        assert "DECOMP-02b-v3" in txt or "COVID-DP-ROUTE-DECOMP-02b" in txt

    ledger_readme = (REPO / "docs/ledger/README.md").read_text(encoding="utf-8")
    assert "COVID-DP-ROUTE-DECOMP-02B.md" in ledger_readme

    forensics = (REPO / "docs/ledger/AWS-REPRO-FORENSICS-01.md").read_text(encoding="utf-8")
    for token in (
        "crusherbucket-994254241749-us-east-1-an",
        "Enabled",
        "AES256",
        "BucketKeyEnabled: true",
        "SSE-C",
    ):
        assert token in forensics, f"AWS-REPRO-FORENSICS-01.md missing S3 hardening token {token!r}"


def test_governance_security_and_norovirus_provenance_badges_synced() -> None:
    """ADV-037 / ADV-077 / ADV-082 / ADV-043: AGENTS/SECURITY sync, Explorer wording fix, 3-tier badges."""
    agents_md = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "[`SECURITY.md`](SECURITY.md)" in agents_md or "(SECURITY.md)" in agents_md
    assert "ADV-037" in agents_md
    assert "GM-BLIND-VAL-02" in agents_md

    security_md = (REPO / "SECURITY.md").read_text(encoding="utf-8")
    assert "ADV-037" in security_md
    assert "role-level" in security_md.lower() or "Role-Level" in security_md

    stage2a = (
        REPO / "docs/norovirus/stage2a_noro_fleet_refit_and_external_validation_2026_12_17.md"
    ).read_text(encoding="utf-8")
    # Explorer must be explicitly separated from Isakbaeva untouched holdout at L133
    l133 = stage2a.splitlines()[132]
    assert "[In-Sample Diagnostic]" in l133
    assert "not an untouched out-of-sample holdout" in l133
    assert "both historical outbreaks strictly out-of-sample" not in stage2a.lower()

    v3_readout = (
        REPO / "docs/norovirus/post_cycle4_noro_single_operating_point_v3_2026_12_24.md"
    ).read_text(encoding="utf-8")
    for tier in ("Untouched Holdout", "In-Sample Diagnostic", "Context-Only"):
        assert tier in v3_readout, f"Missing ADV-043 provenance tier {tier!r} in v3 readout"


def test_gm_blind_val_02_readout_cli_fails_closed_nonzero() -> None:
    """ADV-092: running gm_blind_val_02/readout.py directly or via scripts/campaign fails closed."""
    readout_mod = _load_py("campaigns/covid/gm_blind_val_02/readout.py", "c5_gm02_readout_cli")
    with pytest.raises(SystemExit, match="SEALED"):
        readout_mod.main([])

    proc = subprocess.run(
        [sys.executable, str(REPO / "campaigns/covid/gm_blind_val_02/readout.py")],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "SEALED" in proc.stderr


def test_default_sop017_exempts_all_six_crew_departments_while_gm_blind_val_stays_explicit() -> None:
    """PRRT_kwDOSl6Rac7JHPnB: default SOP-017 exempts all 6 crew classes on GM/DP replay; GM-BLIND-VAL-02 stays explicitly bound."""
    import contextlib
    import io

    from picard_framework.covid_theta_fit import build_fit_run_spec
    from picard_framework.run_spec import PicardRunSpec
    from picard_framework.simulation.ship_simulation import ShipSimulation

    default_cat = json.loads((REPO / "data/config/protocols.json").read_text(encoding="utf-8"))
    default_sop17 = next(p for p in default_cat["protocols"] if p["protocol_id"] == "SOP-017")
    expected_crew_classes = {
        "crew_general",
        "crew_medical",
        "crew_engineering",
        "crew_galley",
        "Hotel_Steward",
        "crew_bridge",
    }
    assert expected_crew_classes.issubset(default_sop17["modifiers"]["exempt_classes"])
    assert "exempt_fraction" not in default_sop17["modifiers"]

    # 0-epoch real 223-agent Greg Mortimer standard replay: all 95 crew exempt (including 24 stewards + 3 bridge), 0 pax exempt
    raw_gm = build_fit_run_spec("greg_mortimer_2020", 1.0, seed=42)
    spec_gm = PicardRunSpec.from_picard_dict(REPO, raw_gm)
    with contextlib.redirect_stdout(io.StringIO()):
        sim_gm = ShipSimulation(spec_gm)
        sim_gm.initialize()
    assert sim_gm.epoch == -1
    gm_spatial = json.loads((REPO / "data/platforms/greg_mortimer/spatial_layout.json").read_text(encoding="utf-8"))
    ztypes = {str(z["id"]): str(z.get("type", "")) for z in gm_spatial["zones"]}
    adicts = [
        {"agent_id": a.agent_id, "agent_class": a.agent_class, "work_zone": a.work_zone}
        for a in sim_gm.engine.agents
    ]
    # Pure class-based order has no exempt_work_zones/exempt_fraction filter (returns None),
    # so confinement follows modifiers["exempt_classes"] directly.
    assert oe._order_exempt_ids(
        adicts,
        default_sop17["modifiers"],
        SimpleNamespace(exempt_fraction_draws={}),
        "SOP-017",
        42,
        zone_types=ztypes,
        zones=gm_spatial["zones"],
    ) is None
    exempt_classes = frozenset(default_sop17["modifiers"]["exempt_classes"])
    exempt_default = {a.agent_id for a in sim_gm.engine.agents if a.agent_class in exempt_classes}
    confined_default = {a.agent_id for a in sim_gm.engine.agents if a.agent_class not in exempt_classes}
    crew_ids = {a.agent_id for a in sim_gm.engine.agents if a.role == "crew"}
    pax_ids = {a.agent_id for a in sim_gm.engine.agents if a.role == "passenger"}
    assert len(crew_ids) == 95
    assert len(pax_ids) == 128
    assert exempt_default == crew_ids
    assert confined_default == pax_ids
    # Specifically verify all 24 Hotel_Steward and 3 crew_bridge agents remain operational
    steward_ids = {a.agent_id for a in sim_gm.engine.agents if a.agent_class == "Hotel_Steward"}
    bridge_ids = {a.agent_id for a in sim_gm.engine.agents if a.agent_class == "crew_bridge"}
    assert len(steward_ids) == 24
    assert len(bridge_ids) == 3
    assert steward_ids.issubset(exempt_default)
    assert bridge_ids.issubset(exempt_default)

    # Blind-validation design stays explicitly bound to protocols_covid_pf_gm.json (distinct ~25% DEDDEPT policy)
    gm_design = json.loads(
        (REPO / "picard_framework/runs/covid_gm_blind_val_02_design.json").read_text(encoding="utf-8"),
    )
    assert gm_design["protocols_path"] == "data/config/protocols_covid_pf_gm.json"
    gm_cat = json.loads((REPO / gm_design["protocols_path"]).read_text(encoding="utf-8"))
    gm_sop17 = next(p for p in gm_cat["protocols"] if p["protocol_id"] == "SOP-017")
    assert gm_sop17["modifiers"].get("exempt_fraction_denominator") == "class_roster"
    assert gm_sop17["modifiers"] != default_sop17["modifiers"]
def test_adv111_direct_build_fit_run_spec_binds_gm_protocols_fail_closed() -> None:
    """ADV-111: direct build_fit_run_spec(greg_mortimer_2020) binds protocols_covid_pf_gm.json fail-closed."""
    from picard_framework.covid_theta_fit import build_fit_run_spec

    raw = build_fit_run_spec("greg_mortimer_2020", 1.0, seed=42, repo_root=str(REPO))
    assert raw["catalog"]["protocols_path"] == "data/config/protocols_covid_pf_gm.json"
    with pytest.raises(ValueError, match="protocols_path"):
        build_fit_run_spec("greg_mortimer_2020", 1.0, seed=42, repo_root=str(REPO), protocols_path="")
    with pytest.raises(ValueError, match="not found"):
        build_fit_run_spec(
            "greg_mortimer_2020", 1.0, seed=42, repo_root=str(REPO),
            protocols_path="data/config/nonexistent_gm_protocols.json",
        )
