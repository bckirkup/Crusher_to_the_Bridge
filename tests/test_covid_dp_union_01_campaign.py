"""DP-UNION-01: the declared matrix, the union arm, and the joint contract."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_union_01"
_RUNS = _REPO_ROOT / "picard_framework/runs"
_DESIGN = json.loads(
    (_RUNS / "covid_dp_union_01_design.json").read_text(encoding="utf-8"),
)
_CONTRACT = _DESIGN["joint_contract"]
_ORDER = "SOP-017-DEDQUARTER"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"dp_union_01_{name}", _CAMPAIGN / f"{name}.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _arm(design: dict, arm_id: str) -> dict:
    return {a["arm_id"]: a["overrides"] for a in design["arms"]}[arm_id]


def test_blocks_are_generated_from_the_lattice_and_count_the_design():
    """campaign.json is build.py's output; union-arm cells equal the design."""
    spec = json.loads((_CAMPAIGN / "campaign.json").read_text(encoding="utf-8"))
    build = _load("design/build")
    assert spec["blocks"] == build.build_blocks(_DESIGN)
    assert sum(len(b["seeds"]) for b in spec["blocks"].values()) == _DESIGN["cells"]
    assert _DESIGN["cells"] == len(_DESIGN["thetas"]) * _DESIGN["seeds"]
    thetas = {b["args"]["theta"] for b in spec["blocks"].values()}
    assert thetas == set(_DESIGN["thetas"])
    assert {b["args"]["arm_id"] for b in spec["blocks"].values()} == {"union_niid"}


def test_pilot_is_a_prefix_of_the_canary_blocks_on_lattice_decades():
    """Pilot cells are the first seeds of declared blocks, not extra cells."""
    spec = json.loads((_CAMPAIGN / "campaign.json").read_text(encoding="utf-8"))
    pilot = _DESIGN["theta_grid"]["pilot"]
    assert set(pilot["thetas"]) <= set(_DESIGN["thetas"])
    for theta in pilot["thetas"]:
        (block,) = [
            b for name, b in spec["blocks"].items()
            if name.endswith("_canary") and b["args"]["theta"] == theta
        ]
        assert block["seeds"][:len(pilot["seeds"])] == pilot["seeds"]


def test_scored_grid_is_a_subset_of_the_lattice():
    grid = _DESIGN["theta_grid"]
    scored = grid["scored_thetas"] or []
    assert set(scored) <= set(_DESIGN["thetas"])
    assert (grid["canary_theta"] is None) == (not scored)
    if scored:
        assert grid["canary_theta"] in scored


def test_pilot_reads_the_t3_side_from_pilot_seeds_only():
    readout = _load("readout")
    contract = _DESIGN["joint_contract"]
    grid = {"pilot": {"thetas": [1e7, 1e8], "seeds": [20200205, 20200206, 20200207]}}

    def row(theta, p31, secondaries):
        return {
            "theta": theta, "dead": True, "saturated": True, "aboard_total": 101,
            "reported_only": {
                "p31_per_seed": p31,
                "secondaries_per_seed": secondaries,
            },
        }

    rows = [
        row(
            1e7,
            {"20200205": 0, "20200206": 100, "20200207": 700, "20200208": 9000},
            {"20200205": 90, "20200206": 94, "20200207": 100, "20200208": 10000},
        ),
        row(
            1e8,
            {"20200205": 634, "20200206": 800},
            {"20200205": 96, "20200206": 98},
        ),
        row(
            3.16e8,
            {"20200205": 900},
            {"20200205": 100},
        ),
    ]
    pilot = readout._pilot(rows, grid, contract)
    assert [p["theta"] for p in pilot] == [1e7, 1e8]
    assert [p["median_p31"] for p in pilot] == [100, 717.0]
    assert [p["at_or_above_t3"] for p in pilot] == [False, True]
    assert [p["n"] for p in pilot] == [3, 2]
    assert [p["dead"] for p in pilot] == [None, None]
    assert [p["saturated"] for p in pilot] == [False, True]
    first, second = pilot
    assert first["saturation_diagnostic"]["n"] == 3
    assert first["saturation_diagnostic"]["median_secondaries"] == 94
    assert first["saturation_diagnostic"]["provisional"] is True
    assert first["saturation_diagnostic"]["cohort"] == "pilot_seeds"
    assert second["saturation_diagnostic"]["n"] == 2
    assert all(
        "cannot be measured" in p["dead_provenance"]
        for p in pilot
    )
    assert all(
        "does not establish whether a separate pilot ran" in p["provenance"]
        for p in pilot
    )


def test_union_arm_is_replay_niid_plus_exactly_the_declared_deltas():
    fit = json.loads(
        (_RUNS / "covid_dp_theta_fit_01_design.json").read_text(encoding="utf-8"),
    )
    parent = _arm(fit, "replay_niid")
    union = _arm(_DESIGN, "union_niid")
    changed = {
        key for key in set(parent) | set(union)
        if parent.get(key) != union.get(key)
    }
    assert changed == {
        "scheduled_protocol_id", "crew_duty_exclusion", "observation_overrides",
    }
    assert union["scheduled_protocol_id"] == _ORDER
    assert union["crew_duty_exclusion"] == {"enabled": True}
    assert union["observation_overrides"] == {
        "retest_negative_sweeps": True, "campaign_waves": ["crew_wave"],
    }
    # theta is the only swept quantity; the non-arm scalars are FIT-01's.
    for key in ("scenario_id", "voyage_mode", "infection_age_days", "imports",
                "sanitary_visit_mode", "seed_base", "seeds"):
        assert _DESIGN[key] == fit[key]


def test_quarter_order_differs_from_the_dedicated_order_only_in_the_gate():
    catalog = json.loads(
        (_REPO_ROOT / "data/config/protocols_covid_dp_dedicated.json")
        .read_text(encoding="utf-8"),
    )
    by_id = {p["protocol_id"]: p for p in catalog["protocols"]}
    parent, quarter = by_id["SOP-017-DEDICATED"], by_id[_ORDER]
    text_keys = {
        "protocol_id", "name", "description", "modifiers",
        "retired", "superseded_by", "retirement_note",
    }
    assert {k: v for k, v in parent.items() if k not in text_keys} == {
        k: v for k, v in quarter.items() if k not in text_keys
    }
    # ADV-069 / ADV-084: SOP-017-DEDQUARTER is explicitly retired and upgraded
    # to SOP-017-DEDDEPT class_roster parity so zero broken denom=None
    # double-filter protocols remain in data/config/protocols*.json.
    assert quarter.get("retired") is True
    assert quarter.get("superseded_by") == "SOP-017-DEDDEPT"
    p_mod, q_mod = dict(parent["modifiers"]), dict(quarter["modifiers"])
    dept_mod = dict(by_id["SOP-017-DEDDEPT"]["modifiers"])
    assert p_mod != q_mod
    assert "exempt_fraction" not in p_mod
    assert q_mod == dept_mod
    assert q_mod["exempt_fraction_denominator"] == "class_roster"
    assert q_mod["exempt_work_zones"] == p_mod["exempt_work_zones"]
    assert all(str(s).startswith("function:") for s in q_mod["exempt_work_zones"])
    assert "Hotel_Steward" in q_mod["exempt_classes"]
    assert "crew_bridge" in q_mod["exempt_classes"]


@pytest.mark.parametrize(
    "day_max, reachable, confirmed, capture",
    [(29, 3, 2, 2 / 3), (10, 1, 1, 1.0), (0, 0, 0, None)],
)
def test_capture_block_conditions_on_the_reachable_day(
    day_max, reachable, confirmed, capture,
):
    hosts = {
        "1": {"infection_day": 5, "confirmed_day": 20},
        "2": {"infection_day": 29, "confirmed_day": 34},
        "3": {"infection_day": 20, "confirmed_day": None},
        "4": {"infection_day": 30, "confirmed_day": 34},
        "5": {"infection_day": None, "confirmed_day": None},
    }
    block = _load("cell").capture_block(hosts, day_max)
    assert block["infections_funnel"] == 4
    assert block["confirmed_funnel"] == 3
    assert block["infections_reachable"] == reachable
    assert block["confirmed_reachable"] == confirmed
    assert block["conditioned_capture"] == capture


@pytest.mark.parametrize("mass, day", [(3, 4), (4, 9), (5, None)])
def test_timing_block_finds_the_first_day_cumulative_mass_is_reached(mass, day):
    by_day = {"9": 1, "2": 1, "4": 2}
    block = _load("cell").timing_block(by_day, mass)
    assert block["ignition_day"] == day
    assert block["infections_by_day"] == {"2": 1, "4": 2, "9": 1}


def _cell(
    seed: int, *, p31: int = 634, wave_pos: int = 57, during: int = 250,
    onsets: int = 200, before: int = 35, reach: int = 800, conf: int = 700,
    infections: int = 850, wave_specimens: int = 831, founders: int = 12,
    ignition: int | None = 8,
) -> dict:
    # Seeds straddle the target so the side rule reads "compatible".
    if p31:
        p31 += 10 if seed % 2 else -10
    by_day = {"16": {"specimens": 3000, "positives": p31}}
    if wave_specimens:
        by_day["34"] = {"specimens": wave_specimens, "positives": wave_pos}
    waves = {"crew_wave": wave_specimens} if wave_specimens else {}

    def _block(through: int) -> dict:
        late = through >= 34 and bool(wave_specimens)
        return {
            "positives_through_day": p31 + (wave_pos if late else 0),
            "specimens_through_day": 3000 + (wave_specimens if late else 0),
            "last_specimen_day": 34 if wave_specimens else 16,
            "specimens_by_wave": waves,
            "by_day": by_day,
        }

    return {
        "design_id": "covid-dp-union-01",
        "infections_total": infections,
        "aboard_total": 3711,
        "attack_rate": infections / 3711,
        "lab_confirmed_total": conf,
        "infections_before_quarantine": 400,
        "infections_during_window": during,
        "index_onset_day": 3.0,
        "index_shedding_at_day0": True,
        "dose_response": {"susceptibility_scale": 1e9 * 58.18 / 0.18},
        "quarantine_witness": {"activated": True, "activation_epoch": 391},
        "platform_fidelity": {
            "resolved_platform_id": "diamond_princess",
            "protocols_path": "data/config/protocols_covid_dp_dedicated.json",
            "fired_protocol_ids": [_ORDER],
            "close_zones_fired_flag": False,
        },
        "seed_ring": {"aboard_window_acquisitions": founders},
        "crew_window": {
            "exempt_fraction": {"crew_general": 0.25},
            "exempt_work_zones": None,
            "exempt_fraction_drawn": {_ORDER: {"crew_general": 261}},
            "at_activation": {"total_crew": 1045, "realized_exempt_share": 0.25},
        },
        "crew_duty_exclusion": {"resolved": {"enabled": True}, "excluded_hosts": 4},
        "specimen_channel": {
            "retest_negatives_on_sweep": True, "campaign_waves": ["crew_wave"],
        },
        "observables": {
            "recorded_onsets": onsets,
            "onsets_before_split_day": before,
            "campaign_positives": p31 + (wave_pos if wave_specimens else 0),
        },
        "dp_union": {
            "seed": seed, "theta": 1e9, "arm_id": "union_niid",
            "timing": {"ignition_day": ignition},
            "t3": _block(31),
            "onboard_table": _block(34),
            "capture": {
                "infections_funnel": infections, "confirmed_funnel": conf,
                "infections_reachable": reach, "confirmed_reachable": conf,
                "conditioned_capture": conf / reach if reach else None,
            },
        },
    }


def _row(n: int = 24, **kwargs) -> dict:
    by_seed = {seed: _cell(seed, **kwargs) for seed in range(n)}
    return _load("readout")._theta_row(1e9, by_seed, _CONTRACT, 24)


def test_all_legs_pass_on_a_record_like_cell():
    row = _row()
    assert row["failing_legs"] == []
    assert row["consistent"] is True
    assert row["audit_deviations"] == {}
    assert row["dead"] is False
    assert row["saturated"] is False
    assert row["median_not_representative"] is False


@pytest.mark.parametrize(
    "kwargs, failing",
    [
        ({"p31": 900}, ["t3", "onboard_table"]),
        ({"p31": 600}, ["t3", "onboard_table"]),
        ({"wave_pos": 80}, ["onboard_table"]),
        ({"during": 149}, ["during"]),
        ({"during": 351}, ["during"]),
        ({"before": 56}, ["timing_before_share"]),
        ({"before": 14}, ["timing_before_share"]),
        ({"ignition": 10}, ["timing_ignition"]),
        ({"ignition": None}, ["timing_ignition"]),
        ({"infections": 711}, ["attack"]),
        ({"infections": 961}, ["attack"]),
        ({"conf": 630}, ["capture"]),
    ],
)
def test_each_leg_fails_alone_when_its_statistic_leaves_its_band(kwargs, failing):
    row = _row(**kwargs)
    assert row["failing_legs"] == failing
    assert row["consistent"] is False


@pytest.mark.parametrize(
    "kwargs",
    [{"during": 150}, {"during": 350}, {"before": 54}, {"conf": 640},
     {"ignition": 9}, {"infections": 712}, {"infections": 960}],
)
def test_band_edges_are_inclusive(kwargs):
    assert _row(**kwargs)["failing_legs"] == []


def test_legs_are_scored_on_the_founder_class_not_on_all_seeds():
    """Off-class seeds with wild values must not move any scored leg."""
    readout = _load("readout")
    by_seed = {seed: _cell(seed) for seed in range(12)}
    by_seed.update({
        seed: _cell(seed, founders=2, ignition=None, during=0, infections=3,
                    p31=1, wave_pos=0, onsets=0, before=0, reach=3, conf=0)
        for seed in range(12, 24)
    })
    row = readout._theta_row(1e9, by_seed, _CONTRACT, 24)
    assert row["class_n"] == {"founder": 12, "takeoff": 12, "all": 24}
    assert row["failing_legs"] == []
    assert row["consistent"] is True
    on_all = row["reported_only"]["legs_on_all_seeds"]
    assert on_all["timing_ignition"]["pass"] is False
    assert on_all["timing_ignition"]["never_ignited"] == 12


def test_side_rule_scales_eighteen_of_twenty_four_to_the_class():
    readout = _load("readout")
    assert readout._side([700] * 9 + [600] * 3, 634, 0.75)["side"] == "above"
    assert readout._side([700] * 8 + [600] * 4, 634, 0.75)["side"] == "compatible"
    assert readout._side([600] * 18 + [700] * 6, 634, 0.75)["side"] == "below"


def test_partial_row_is_provisional_and_issues_no_verdict():
    row = _row(n=20)
    assert row["provisional"] is True
    assert row["consistent"] is None
    assert row["failing_legs"] == []


def test_no_leg_passes_without_founder_class_mass():
    row = _row(founders=9)
    assert row["class_n"]["founder"] == 0
    assert row["passing_legs"] == []
    assert all(
        leg["verdict"] == "insufficient class mass"
        for leg in row["legs"].values()
    )


@pytest.mark.parametrize(
    "infections, saturated", [(3524, False), (3525, True)],
)
def test_saturation_edge_excludes_the_index_exactly_once(infections, saturated):
    row = _row(infections=infections)
    assert row["saturated"] is saturated
    assert row["aboard_total"] == 3711


def test_dead_cell_and_machinery_gap_are_surfaced():
    row = _row(p31=0, wave_pos=0)
    assert row["dead"] is True
    assert row["consistent"] is False
    assert row["reported_only"]["machinery_gap_seeds"] == list(range(24))


@pytest.mark.parametrize(
    "mutate, deviation",
    [
        (lambda c: c.update(index_shedding_at_day0=False),
         "index_shedding_at_day0"),
        (lambda c: c["platform_fidelity"].update(
            fired_protocol_ids=["SOP-017-DEDICATED"]), "quarter_order_fired"),
        (lambda c: c["crew_window"].update(
            exempt_fraction_drawn={_ORDER: {"crew_general": 260}}),
         "exempt_fraction_drawn"),
        (lambda c: c["crew_duty_exclusion"]["resolved"].update(enabled=False),
         "crew_duty_exclusion"),
        (lambda c: c["specimen_channel"].update(campaign_waves=[]),
         "campaign_waves_armed"),
        (lambda c: c["specimen_channel"].update(retest_negatives_on_sweep=False),
         "retest_sweeps_armed"),
        (lambda c: c["dp_union"]["onboard_table"].update(last_specimen_day=35),
         "no_specimen_after_wave_day"),
    ],
)
def test_audit_names_the_arming_key_that_did_not_resolve(mutate, deviation):
    readout = _load("readout")
    cell = _cell(0)
    mutate(cell)
    assert readout._audit_cell(cell, 1e9, _CONTRACT) == [deviation]


def test_audit_requires_the_wave_to_have_run():
    readout = _load("readout")
    found = readout._audit_cell(_cell(0, wave_specimens=0), 1e9, _CONTRACT)
    assert found == ["wave_ran"]


def test_joint_reports_the_leg_that_fails_at_every_theta():
    readout = _load("readout")
    rows = [_row(before=80), _row(before=80, during=500)]
    joint = readout._joint(rows)
    assert joint["consistent_thetas"] == []
    assert joint["legs_failing_at_every_theta"] == ["timing_before_share"]
    assert joint["split_verdict"] is False


def test_joint_treats_an_all_audit_dirty_grid_as_unreadable():
    readout = _load("readout")
    row = _row()
    row["audit_deviations"] = {"0": ["platform"]}
    row["audit_clean"] = False
    row["consistent"] = False
    joint = readout._joint([row])
    assert joint["legs_failing_at_every_theta"] == []
    assert joint["split_verdict"] is False
    assert joint["audit_deviation_thetas"] == [1e9]


def test_joint_reports_a_split_verdict_and_its_disjoint_leg_pair():
    readout = _load("readout")
    low, high = _row(during=500), _row(infections=1500)
    high["theta"] = 1e10
    joint = readout._joint([low, high])
    assert joint["consistent_thetas"] == []
    assert joint["legs_failing_at_every_theta"] == []
    assert joint["split_verdict"] is True
    assert joint["disjoint_leg_pairs"] == [["attack", "during"]]
    assert joint["leg_pass_thetas"]["during"] == [1e10]
    assert joint["leg_pass_thetas"]["attack"] == [1e9]


def _shipped_dedicated_protocols() -> dict[str, dict]:
    catalog = json.loads(
        (_REPO_ROOT / "data/config/protocols_covid_dp_dedicated.json")
        .read_text(encoding="utf-8"),
    )
    return {p["protocol_id"]: p for p in catalog["protocols"]}


def _real_dp_intersected_telemetry(seed: int = 20200205) -> dict:
    """Build real diamond_princess_2020 engine and apply shipped SOP-017-DEDQUARTER."""
    from types import SimpleNamespace

    import orchestrator_epoch as oe
    from crusher_labs.protocol_engine import resolve_exempt_work_zones
    from picard_framework import covid_theta_fit as ctf
    from picard_framework.covid_boarding_screen import (
        ScreenCell,
        load_design,
        prepare_cell_run_spec,
    )

    by_id = _shipped_dedicated_protocols()
    ded_mods = by_id["SOP-017-DEDICATED"]["modifiers"]
    # Archived DP-UNION-01 historical readout audit fixture (pre-retirement
    # 25% crew_general intersected contract); shipped SOP-017-DEDQUARTER is
    # retired and upgraded to SOP-017-DEDDEPT class_roster parity.
    assert by_id[_ORDER].get("retired") is True
    assert by_id[_ORDER]["modifiers"]["exempt_fraction_denominator"] == "class_roster"
    dedq_mods = {
        **ded_mods,
        "exempt_fraction": {"crew_general": 0.25},
    }
    design = load_design(
        str(_RUNS / "covid_dp_union_01_design.json"),
        repo_root=str(_REPO_ROOT),
    )
    sc = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=1e8,
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=seed,
        arm_id="union_niid",
    )
    spec = prepare_cell_run_spec(
        design, sc, repo_root=str(_REPO_ROOT), num_epochs=1,
    )
    sim = ctf.build_fit_sim(spec, repo_root=str(_REPO_ROOT))
    eng = sim.engine
    zones = eng.zones
    zone_types = {
        str(z.get("name") or z.get("id")): str(z.get("type", ""))
        for z in zones
    }
    matched_zones, unmatched = resolve_exempt_work_zones(
        dedq_mods["exempt_work_zones"], zones,
    )
    assert not unmatched

    cell_mod = _load("cell")
    obs = cell_mod._EligibleCrewObserver()
    work = SimpleNamespace(
        active_mods=[{"protocol_id": _ORDER, "modifiers": dedq_mods}],
    )
    obs.observe(sim, work)

    agent_dicts = [
        {
            "agent_id": a.agent_id,
            "agent_class": a.agent_class,
            "work_zone": a.work_zone,
        }
        for a in eng.agents
    ]
    state = SimpleNamespace(exempt_fraction_draws={})
    ex_ded = oe._order_exempt_ids(
        agent_dicts, ded_mods, state, "SOP-017-DEDICATED", seed,
        zone_types=zone_types, zones=zones,
    )
    ex_dedq = oe._order_exempt_ids(
        agent_dicts, dedq_mods, state, _ORDER, seed,
        zone_types=zone_types, zones=zones,
    )
    crew_agents = [a for a in eng.agents if str(getattr(a, "role", "")) == "crew"]
    working_by_zone: dict[str, int] = {}
    for agent in crew_agents:
        if agent.agent_id in ex_dedq and agent.work_zone:
            working_by_zone[agent.work_zone] = (
                working_by_zone.get(agent.work_zone, 0) + 1
            )
    layout_zones = json.loads(
        (_REPO_ROOT / "data/platforms/diamond_princess/spatial_layout.json")
        .read_text(encoding="utf-8"),
    )["zones"]
    exercise_set, _ = resolve_exempt_work_zones(
        ["function:fitness", "function:outdoor_recreation"], layout_zones,
    )
    exercise_zones = sorted(exercise_set)
    assert exercise_zones
    assert not (exercise_set & matched_zones)
    crew_general_count = sum(
        1 for a in crew_agents if str(getattr(a, "agent_class", "")) == "crew_general"
    )
    drawn_counts = {
        cls: len(ids) for cls, ids in state.exempt_fraction_draws[_ORDER].items()
    }
    return {
        "total_crew": len(crew_agents),
        "crew_general_count": crew_general_count,
        "eligible_by_class": obs.eligible_by_class,
        "eligible_crew_general": obs.eligible_by_class["crew_general"],
        "ded_exempt_count": len(ex_ded),
        "dedq_total_exempt": len(ex_dedq),
        "dedq_drawn": drawn_counts["crew_general"],
        "dedq_drawn_map": drawn_counts,
        "exempt_fraction_echo": dict(dedq_mods["exempt_fraction"]),
        "working_by_zone": working_by_zone,
        "declared_zones": sorted(dedq_mods["exempt_work_zones"]),
        "matched_zones": matched_zones,
        "exercise_zone": exercise_zones[0],
    }


def _intersected_cell(telemetry: dict, *, include_eligible: bool = True) -> dict:
    cell = _cell(0)
    at_act = {
        "total_crew": telemetry["total_crew"],
        "working_crew_count": telemetry["dedq_drawn"],
        "confined_crew_count": telemetry["total_crew"] - telemetry["dedq_drawn"],
        "realized_exempt_share": telemetry["dedq_drawn"] / telemetry["total_crew"],
        "working_crew_by_posted_zone": dict(telemetry["working_by_zone"]),
    }
    if include_eligible:
        at_act["eligible_crew_by_class"] = dict(telemetry["eligible_by_class"])
        at_act["eligible_crew_general"] = telemetry["eligible_crew_general"]
    cell["crew_window"] = {
        "exempt_fraction": dict(telemetry["exempt_fraction_echo"]),
        "exempt_work_zones": list(telemetry["declared_zones"]),
        "exempt_fraction_drawn": {
            _ORDER: dict(telemetry["dedq_drawn_map"]),
        },
        "at_activation": at_act,
    }
    return cell


def test_audit_arming_passes_shipped_intersected_sop_017_dedquarter_on_real_hull():
    """ADV-069 / #1540: intersected SOP-017-DEDQUARTER passes on live DP hull telemetry."""
    readout = _load("readout")
    tel = _real_dp_intersected_telemetry(seed=20200205)

    # With observed per-seed eligible_crew_general (from _EligibleCrewObserver)
    live_cell = _intersected_cell(tel, include_eligible=True)
    assert readout._audit_cell(live_cell, 1e9, _CONTRACT) == []
    expected, eligible = readout._expected_exempt_crew(
        live_cell["crew_window"], platform_id="diamond_princess",
    )
    assert eligible == pytest.approx(float(tel["eligible_crew_general"]))
    assert expected == tel["dedq_drawn"]
    assert set(tel["working_by_zone"]).issubset(tel["matched_zones"])

    # Without explicit eligible_crew_general: legacy DP-UNION-01 fallback
    # estimates eligible crew_general as total_crew * (matched_postable / postable).
    fallback_tel = {**tel, "total_crew": tel["crew_general_count"]}
    fallback_cell = _intersected_cell(fallback_tel, include_eligible=False)
    fb_expected, fb_eligible = readout._expected_exempt_crew(
        fallback_cell["crew_window"], platform_id="diamond_princess",
    )
    assert fb_eligible is not None
    assert fb_eligible > 0
    assert fb_expected == int(0.25 * fb_eligible + 0.5)
    fallback_cell["crew_window"]["exempt_fraction_drawn"] = {
        _ORDER: {"crew_general": fb_expected},
    }
    assert readout._audit_cell(fallback_cell, 1e9, _CONTRACT) == []


def test_audit_arming_fails_closed_when_intersected_exempt_fraction_drifts_beyond_5pct():
    """Deviations > +/-0.05 from eligible crew_general denominator fail closed."""
    readout = _load("readout")
    tel = _real_dp_intersected_telemetry(seed=20200205)
    elig = tel["eligible_crew_general"]

    # Boundary inside +/-0.05 passes; outside +/-0.05 fails (low, high, and legacy 261).
    low_ok = int(0.20 * elig) + (1 if (int(0.20 * elig) / elig) < 0.20 else 0)
    high_ok = int(0.30 * elig)
    for ok_count in (low_ok, high_ok):
        cell = _intersected_cell(tel, include_eligible=True)
        cell["crew_window"]["exempt_fraction_drawn"] = {
            _ORDER: {"crew_general": ok_count},
        }
        assert readout._audit_cell(cell, 1e9, _CONTRACT) == []

    for bad_count in (low_ok - 1, high_ok + 1, int(0.25 * tel["total_crew"] + 0.5)):
        cell = _intersected_cell(tel, include_eligible=True)
        cell["crew_window"]["exempt_fraction_drawn"] = {
            _ORDER: {"crew_general": bad_count},
        }
        assert readout._audit_cell(cell, 1e9, _CONTRACT) == ["exempt_fraction_drawn"]


def test_audit_arming_fails_closed_on_exercise_deck_leak_or_tampered_zone_echo():
    """Intersected SOP-017-DEDQUARTER rejects exercise-deck postings and wrong selectors."""
    readout = _load("readout")
    tel = _real_dp_intersected_telemetry(seed=20200205)

    # Exercise-deck crew leak in working_crew_by_posted_zone fails closed.
    leaked = _intersected_cell(tel, include_eligible=True)
    leaked["crew_window"]["at_activation"]["working_crew_by_posted_zone"][
        tel["exercise_zone"]
    ] = 1
    assert readout._audit_cell(leaked, 1e9, _CONTRACT) == ["exempt_fraction_drawn"]

    # Tampered exempt_work_zones echo (adding fitness) fails closed.
    tampered = _intersected_cell(tel, include_eligible=True)
    tampered["crew_window"]["exempt_work_zones"].append("function:fitness")
    assert "exempt_fraction_echo" in readout._audit_cell(tampered, 1e9, _CONTRACT)


def test_zones_only_sop_017_dedicated_and_fraction_only_preserve_semantics():
    """Zones-only SOP-017-DEDICATED and archived fraction-only protocols stay intact."""
    readout = _load("readout")
    tel = _real_dp_intersected_telemetry(seed=20200205)

    # Zones-only (SOP-017-DEDICATED): expected exempt == 100% of eligible crew_general.
    zones_only_cw = {
        "exempt_fraction": None,
        "exempt_work_zones": list(tel["declared_zones"]),
        "exempt_fraction_drawn": None,
        "at_activation": {
            "total_crew": tel["total_crew"],
            "eligible_crew_general": tel["eligible_crew_general"],
            "working_crew_by_posted_zone": dict(tel["working_by_zone"]),
        },
    }
    expected_ded, eligible_ded = readout._expected_exempt_crew(
        zones_only_cw, platform_id="diamond_princess",
    )
    assert eligible_ded == pytest.approx(float(tel["eligible_crew_general"]))
    assert expected_ded == tel["eligible_crew_general"]

    # On the union arm audit, SOP-017-DEDICATED is still rejected as non-quarter.
    ded_cell = _cell(0)
    ded_cell["platform_fidelity"]["fired_protocol_ids"] = ["SOP-017-DEDICATED"]
    ded_cell["crew_window"] = zones_only_cw
    arming_ded = readout._audit_arming(ded_cell)
    assert arming_ded["quarter_order_fired"] is False
    assert arming_ded["exempt_fraction_echo"] is False
    assert arming_ded["exempt_fraction_drawn"] is False

    # Fraction-only (archived contract without exempt_work_zones): exact 261 of 1045.
    frac_only = _cell(0)
    assert readout._audit_cell(frac_only, 1e9, _CONTRACT) == []
    expected_frac, eligible_frac = readout._expected_exempt_crew(
        frac_only["crew_window"], platform_id="diamond_princess",
    )
    assert eligible_frac == pytest.approx(1045.0)
    assert expected_frac == 261
    frac_only["crew_window"]["exempt_fraction_drawn"] = {
        _ORDER: {"crew_general": 260},
    }
    assert readout._audit_cell(frac_only, 1e9, _CONTRACT) == ["exempt_fraction_drawn"]


def test_audit_arming_accepts_retired_aliased_deddept_and_rejects_drift():
    """PRRT_kwDOSl6Rac7JHPmd: readout accepts both archived single-class and DEDDEPT replays."""
    readout = _load("readout")
    catalog = json.loads(
        (_REPO_ROOT / "data/config/protocols_covid_dp_dedicated.json").read_text(encoding="utf-8"),
    )
    by_id = {p["protocol_id"]: p for p in catalog["protocols"]}
    deddept_mods = by_id["SOP-017-DEDDEPT"]["modifiers"]
    declared_frac = dict(deddept_mods["exempt_fraction"])
    declared_zones = list(deddept_mods["exempt_work_zones"])

    # Build a clean fresh cell payload echoing SOP-017-DEDQUARTER with retired/aliased DEDDEPT modifiers
    drawn_ok = {
        "Hotel_Steward": 91,
        "crew_galley": 63,
        "crew_engineering": 39,
        "crew_bridge": 15,
        "crew_medical": 25,
        "crew_general": 35,
    }
    cell = _cell(0)
    cell["crew_window"] = {
        "exempt_fraction": declared_frac,
        "exempt_work_zones": declared_zones,
        "exempt_fraction_drawn": {"SOP-017-DEDQUARTER": dict(drawn_ok)},
        "at_activation": {
            "total_crew": 1045,
            "working_crew_count": sum(drawn_ok.values()),
            "confined_crew_count": 1045 - sum(drawn_ok.values()),
            "working_crew_by_posted_zone": {"Bridge": 15, "MainGalley": 63},
        },
    }
    assert readout._audit_cell(cell, 1e9, _CONTRACT) == []

    # Also accepts direct SOP-017-DEDDEPT protocol_id firing
    cell_deddept = json.loads(json.dumps(cell))
    cell_deddept["platform_fidelity"]["fired_protocol_ids"] = ["SOP-017-DEDDEPT"]
    cell_deddept["crew_window"]["exempt_fraction_drawn"] = {"SOP-017-DEDDEPT": dict(drawn_ok)}
    assert readout._audit_cell(cell_deddept, 1e9, _CONTRACT) == []

    # Zero-crew edge case passes when total_drawn == 0
    cell_zero = json.loads(json.dumps(cell))
    cell_zero["crew_window"]["exempt_fraction_drawn"] = {
        "SOP-017-DEDQUARTER": {k: 0 for k in drawn_ok},
    }
    cell_zero["crew_window"]["at_activation"]["total_crew"] = 0
    cell_zero["crew_window"]["at_activation"]["working_crew_by_posted_zone"] = {}
    assert readout._audit_cell(cell_zero, 1e9, _CONTRACT) == []

    # Missing an essential department (>0 required) fails closed
    bad_zero_dept = json.loads(json.dumps(cell))
    bad_zero_dept["crew_window"]["exempt_fraction_drawn"]["SOP-017-DEDQUARTER"]["crew_bridge"] = 0
    assert "exempt_fraction_drawn" in readout._audit_cell(bad_zero_dept, 1e9, _CONTRACT)

    # Realized share outside [0.20, 0.30] fails closed
    bad_drift = json.loads(json.dumps(cell))
    bad_drift["crew_window"]["exempt_fraction_drawn"]["SOP-017-DEDQUARTER"]["crew_general"] = 200
    assert "exempt_fraction_drawn" in readout._audit_cell(bad_drift, 1e9, _CONTRACT)

    # Boolean / negative count fails closed
    bad_bool = json.loads(json.dumps(cell))
    bad_bool["crew_window"]["exempt_fraction_drawn"]["SOP-017-DEDQUARTER"]["crew_medical"] = True
    assert "exempt_fraction_drawn" in readout._audit_cell(bad_bool, 1e9, _CONTRACT)

    # Invalid total_crew fails closed
    bad_crew = json.loads(json.dumps(cell))
    bad_crew["crew_window"]["at_activation"]["total_crew"] = -1
    assert "exempt_fraction_drawn" in readout._audit_cell(bad_crew, 1e9, _CONTRACT)

    # Non-essential deck leak fails closed
    bad_zone = json.loads(json.dumps(cell))
    bad_zone["crew_window"]["at_activation"]["working_crew_by_posted_zone"] = {"MainTheater": 2}
    assert "exempt_fraction_drawn" in readout._audit_cell(bad_zone, 1e9, _CONTRACT)

    # Wrong key set in drawn fails closed
    bad_keys = json.loads(json.dumps(cell))
    del bad_keys["crew_window"]["exempt_fraction_drawn"]["SOP-017-DEDQUARTER"]["crew_bridge"]
    assert "exempt_fraction_drawn" in readout._audit_cell(bad_keys, 1e9, _CONTRACT)

    # Tampered exempt_fraction value fails echo check
    bad_echo = json.loads(json.dumps(cell))
    bad_echo["crew_window"]["exempt_fraction"]["crew_bridge"] = 0.99
    assert "exempt_fraction_echo" in readout._audit_cell(bad_echo, 1e9, _CONTRACT)
