"""Person-to-cabin roster linkage and non-food onset provenance (ADV-022).

Provides compact-archive writers and readers for Explorer of the Seas runs so
non-food passenger onset counts (resolving seeds 8164/8175 without replaying
full trajectories) and cabinmate-clustering diagnostics are decidable directly
from retained compact archives without mutating ``sentinel_line_list.json``.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

from engines.transmission_core import CABIN_COMPARTMENT_SEPARATOR
from orchestrator_record import _reported_route_and_channel
from picard_framework.analysis.sentinel.line_list import filter_infirmary_cases

ROLES = ("passenger", "crew")
# Engine ledgers use both labels for provisioned / plated food dose.
FOOD_ROUTES = frozenset({"common_source_food", "food"})
FOOD_ROUTE = "common_source_food"  # canonical provisioned-source label
Z_95 = 1.959963984540054


def cabin_id_for_agent(agent: Any) -> str:
    """Canonical stateroom compartment identifier shared by cabinmates."""
    aid = int(agent.agent_id)
    mates = getattr(agent, "cabin_mate_ids", ()) or ()
    anchor = min((int(m) for m in mates), default=aid)
    anchor = min(anchor, aid)
    return f"{agent.home_zone}{CABIN_COMPARTMENT_SEPARATOR}{anchor}"


def build_cabin_roster(sim: Any) -> dict[str, Any]:
    """Build complete vessel person-to-cabin roster (cases and controls)."""
    rows: list[dict[str, Any]] = []
    cabins: set[str] = set()
    by_role: Counter[str] = Counter()
    multi_berth_by_role: Counter[str] = Counter()

    for agent in sorted(sim.engine.agents, key=lambda a: int(a.agent_id)):
        aid = int(agent.agent_id)
        role = str(agent.role)
        mates = sorted(int(m) for m in (getattr(agent, "cabin_mate_ids", ()) or ()) if int(m) != aid)
        cid = cabin_id_for_agent(agent)
        cabin_size = 1 + len(mates)
        cabins.add(cid)
        by_role[role] += 1
        if cabin_size >= 2:
            multi_berth_by_role[role] += 1
        rows.append({
            "person_id": str(aid),
            "role": role,
            "home_zone": str(agent.home_zone),
            "cabin_id": cid,
            "cabin_size": cabin_size,
            "cabin_mate_ids": [str(m) for m in mates],
        })

    return {
        "schema": "explorer_cabin_roster/1.0",
        "n_agents": len(rows),
        "n_cabins": len(cabins),
        "by_role": {role: int(by_role.get(role, 0)) for role in ROLES},
        "multi_berth_by_role": {
            role: int(multi_berth_by_role.get(role, 0)) for role in ROLES
        },
        "agents": rows,
    }


def _day_index(clock: Any, epoch: int, n_days: int) -> int:
    """Return 0-based voyage day, or -1 for preboarding epochs (< 0)."""
    ep = int(epoch)
    if ep < 0:
        return -1
    day = int(clock.days_elapsed(ep))
    if day < 0:
        return -1
    return min(day, max(0, n_days - 1))


def _summarize_onset_rows(
    rows: list[dict[str, Any]], n_days: int,
) -> dict[str, Any]:
    by_role_route: dict[str, Counter[str]] = {r: Counter() for r in ROLES}
    excl_decl: dict[str, dict[str, int]] = {
        r: {
            "total": 0,
            "food": 0,
            "non_food": 0,
            "non_food_onboard": 0,
            "boarding_import_non_declared": 0,
        }
        for r in ROLES
    }
    incident: dict[str, dict[str, int]] = {
        r: {"total": 0, "food": 0, "non_food": 0} for r in ROLES
    }
    nonfood_excl_daily = {r: [0] * n_days for r in ROLES}
    nonfood_inc_daily = {r: [0] * n_days for r in ROLES}

    for row in rows:
        role = row["role"]
        route = row["dominant_route"]
        day = int(row["onset_day"])
        by_role_route[role][route] += 1
        if not row["is_declared_seed"]:
            _count_onset(excl_decl[role], nonfood_excl_daily[role], day, row["is_food"])
            if not row["is_food"]:
                if row["is_initially_infected"]:
                    excl_decl[role]["boarding_import_non_declared"] += 1
                else:
                    excl_decl[role]["non_food_onboard"] += 1
        if not row["is_initially_infected"]:
            _count_onset(incident[role], nonfood_inc_daily[role], day, row["is_food"])

    return {
        "n_cases": len(rows),
        "counts_by_role_and_route": {
            r: dict(sorted(by_role_route[r].items())) for r in ROLES
        },
        "excluding_declared_by_role": excl_decl,
        "incident_by_role": incident,
        "non_food_onsets_by_day_excluding_declared": nonfood_excl_daily,
        "non_food_onsets_by_day_incident": nonfood_inc_daily,
    }


def _count_onset(
    bucket: dict[str, int], nonfood_daily: list[int], day: int, is_food: bool,
) -> None:
    bucket["total"] += 1
    if is_food:
        bucket["food"] += 1
    else:
        bucket["non_food"] += 1
        if 0 <= day < len(nonfood_daily):
            nonfood_daily[day] += 1


def _select_provenance_cases(
    line_list: dict[str, Any],
    *,
    censor_epoch: int | None,
    infirmary_only: bool,
) -> list[dict[str, Any]]:
    raw_cases = list(line_list.get("clinical_cases") or [])
    if infirmary_only:
        return filter_infirmary_cases(
            raw_cases,
            exclude_unreported=True,
            exclude_subclinical=True,
            require_sick_call=True,
            max_epoch=censor_epoch,
        )
    if censor_epoch is not None:
        return [
            dict(c) for c in raw_cases if int(c["onset_epoch"]) <= int(censor_epoch)
        ]
    return raw_cases


def build_onset_provenance(
    sim: Any,
    line_list: dict[str, Any],
    declared_ids: set[int],
    prevalent_ids: set[int],
    clock: Any,
    n_days: int,
    *,
    censor_epoch: int | None = None,
    infirmary_only: bool = False,
) -> dict[str, Any]:
    """Attach dominant route, channel, import flags, and cabin_id per clinical onset."""
    agents_by_id = {int(a.agent_id): a for a in sim.engine.agents}
    route_ledgers = getattr(sim.state, "infection_route_ledger_by_agent", {}) or {}
    supply_doses = getattr(sim.state, "infection_supply_dose_by_agent", {}) or {}
    selected = _select_provenance_cases(
        line_list, censor_epoch=censor_epoch, infirmary_only=infirmary_only,
    )

    rows: list[dict[str, Any]] = []
    for case in selected:
        pid = int(case["person_id"])
        agent = agents_by_id.get(pid)
        role = "crew" if case["crew"] else "passenger"
        dominant, channel = _reported_route_and_channel(
            route_ledgers.get(pid),
            float(supply_doses.get(pid, 0.0)),
        )
        if dominant == "imported" and case.get("dominant_route"):
            dominant = str(case["dominant_route"])
        is_declared = pid in declared_ids
        is_initial = pid in prevalent_ids
        is_food = dominant in FOOD_ROUTES
        onset_epoch = int(case["onset_epoch"])
        onset_day = _day_index(clock, onset_epoch, n_days)
        rows.append({
            "person_id": str(pid),
            "role": role,
            "home_zone": str(agent.home_zone) if agent is not None else None,
            "cabin_id": cabin_id_for_agent(agent) if agent is not None else None,
            "onset_epoch": onset_epoch,
            "onset_day": onset_day,
            "is_preboarding_onset": onset_day < 0,
            "report_epoch": case.get("report_epoch"),
            "reported_via": case.get("reported_via"),
            "symptom_tier": case.get("symptom_tier"),
            "dominant_route": dominant,
            "channel": channel,
            "is_declared_seed": is_declared,
            "is_initially_infected": is_initial,
            "is_food": is_food,
            "is_non_food_excluding_declared": (not is_declared) and (not is_food),
            "is_non_food_incident": (not is_initial) and (not is_food),
        })

    return {
        "schema": "explorer_onset_provenance/1.0",
        "censor_epoch": censor_epoch,
        "infirmary_only": bool(infirmary_only),
        "summary": _summarize_onset_rows(rows, n_days),
        "cases": rows,
    }


def _two_by_two_metrics(a: int, b: int, c: int, d: int) -> dict[str, Any]:
    """Compute exact 2x2 counts, odds ratio, Haldane OR, Woolf 95% CI, and ARs."""
    or_raw = (a * d) / (b * c) if (b > 0 and c > 0) else None
    or_haldane = ((a + 0.5) * (d + 0.5)) / ((b + 0.5) * (c + 0.5))
    ci95 = None
    if a > 0 and b > 0 and c > 0 and d > 0 and or_raw is not None:
        se = math.sqrt(1.0 / a + 1.0 / b + 1.0 / c + 1.0 / d)
        log_or = math.log(or_raw)
        ci95 = [math.exp(log_or - Z_95 * se), math.exp(log_or + Z_95 * se)]
    return {
        "case_exposed": a,
        "case_unexposed": b,
        "control_exposed": c,
        "control_unexposed": d,
        "odds_ratio": or_raw,
        "odds_ratio_haldane": or_haldane,
        "ci95_woolf": ci95,
        "attack_rate_exposed": (a / (a + c)) if (a + c) > 0 else None,
        "attack_rate_unexposed": (b / (b + d)) if (b + d) > 0 else None,
    }


def _evaluate_exposure_window(
    cohort: list[dict[str, Any]],
    case_by_pid: dict[str, dict[str, Any]],
    cases_by_cabin: dict[str, list[dict[str, Any]]],
    *,
    temporal_precedence: bool,
    max_day: int | None,
    exclude_declared: set[str],
) -> dict[str, Any]:
    a = b = c = d = 0
    for agent in cohort:
        pid = agent["person_id"]
        if pid in exclude_declared:
            continue
        case = case_by_pid.get(pid)
        is_case = case is not None and (
            max_day is None or int(case["onset_day"]) <= max_day
        )
        exposed = _mate_exposure(
            agent, cases_by_cabin, max_day, case if is_case else None, temporal_precedence,
        )
        if is_case:
            if exposed:
                a += 1
            else:
                b += 1
        elif exposed:
            c += 1
        else:
            d += 1
    return _two_by_two_metrics(a, b, c, d)


def _mate_exposure(
    agent: dict[str, Any], cases_by_cabin: dict[str, list[dict[str, Any]]],
    max_day: int | None, case: dict[str, Any] | None, temporal_precedence: bool,
) -> bool:
    pid = agent["person_id"]
    mates = [
        m for m in cases_by_cabin.get(agent["cabin_id"], ())
        if m["person_id"] != pid
        and (max_day is None or int(m["onset_day"]) <= max_day)
    ]
    if temporal_precedence and case is not None:
        return any(
            int(m["onset_epoch"]) <= int(case["onset_epoch"]) for m in mates
        )
    return bool(mates)


def _cabinmate_sar_and_multiplicity(
    multi_berth: list[dict[str, Any]],
    cases_by_cabin: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    cabin_sizes: dict[str, int] = {}
    for agent in multi_berth:
        cabin_sizes[agent["cabin_id"]] = int(agent["cabin_size"])

    affected = 0
    multi_case = 0
    total_cases_in_multi_berth = 0
    cases_in_multi_case_cabins = 0
    strict_secondary = 0
    strict_at_risk = 0
    any_additional = 0
    any_at_risk = 0

    for cid, size in cabin_sizes.items():
        cc = cases_by_cabin.get(cid, ())
        if not cc:
            continue
        affected += 1
        n_c = len(cc)
        total_cases_in_multi_berth += n_c
        if n_c >= 2:
            multi_case += 1
            cases_in_multi_case_cabins += n_c
        t0 = min(int(row["onset_epoch"]) for row in cc)
        n_index = sum(1 for row in cc if int(row["onset_epoch"]) == t0)
        strict_secondary += n_c - n_index
        strict_at_risk += max(0, size - n_index)
        any_additional += max(0, n_c - 1)
        any_at_risk += max(0, size - 1)

    return {
        "multi_berth_cabins_total": len(cabin_sizes),
        "affected_multi_berth_cabins": affected,
        "multi_case_cabins": multi_case,
        "multi_case_fraction_of_affected_cabins": (
            multi_case / affected if affected > 0 else None
        ),
        "fraction_of_multi_berth_cases_in_multi_case_cabins": (
            cases_in_multi_case_cabins / total_cases_in_multi_berth
            if total_cases_in_multi_berth > 0 else None
        ),
        "strict_secondary_cases": strict_secondary,
        "strict_at_risk_cabinmates": strict_at_risk,
        "cabinmate_sar_strict_temporal": (
            strict_secondary / strict_at_risk if strict_at_risk > 0 else None
        ),
        "additional_co_cabin_cases": any_additional,
        "co_cabin_at_risk_cabinmates": any_at_risk,
        "cabinmate_sar_any_additional": (
            any_additional / any_at_risk if any_at_risk > 0 else None
        ),
    }


def _index_cases_by_cabin(
    cases: list[dict[str, Any]],
    cabin_by_pid: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    norm_cases: list[dict[str, Any]] = []
    for case in cases:
        pid = str(case["person_id"])
        cid = case.get("cabin_id") or cabin_by_pid.get(pid)
        if cid is None:
            continue
        norm_cases.append({
            **case,
            "person_id": pid,
            "cabin_id": cid,
            "onset_day": int(case.get("onset_day", 0)),
            "onset_epoch": int(case["onset_epoch"]),
        })
    case_by_pid = {c["person_id"]: c for c in norm_cases}
    cases_by_cabin: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in norm_cases:
        cases_by_cabin[c["cabin_id"]].append(c)
    return norm_cases, case_by_pid, cases_by_cabin


def compute_cabin_clustering(
    roster: dict[str, Any],
    cases: list[dict[str, Any]],
    *,
    role: str = "passenger",
    declared_ids: set[int] | None = None,
    day_5_max_day: int = 4,
) -> dict[str, Any]:
    """Compute cabinmate-clustering observability metrics from compact archives."""
    cohort = [a for a in roster["agents"] if a["role"] == role]
    multi_berth = [a for a in cohort if int(a["cabin_size"]) >= 2]
    cabin_by_pid = {a["person_id"]: a["cabin_id"] for a in roster["agents"]}
    norm_cases, case_by_pid, cases_by_cabin = _index_cases_by_cabin(cases, cabin_by_pid)

    if declared_ids is not None:
        excl_decl = {str(x) for x in declared_ids}
    else:
        excl_decl = {
            c["person_id"] for c in norm_cases if c.get("is_declared_seed")
        }

    result: dict[str, Any] = {
        "schema": "explorer_cabin_clustering/1.0",
        "observability_status": "decidable_from_compact_archive",
        "role": role,
        "cohort_size": len(cohort),
        "multi_berth_cohort_size": len(multi_berth),
        "day_5_max_day": day_5_max_day,
        "full_voyage_any_cabinmate_multi_berth": _evaluate_exposure_window(
            multi_berth, case_by_pid, cases_by_cabin,
            temporal_precedence=False, max_day=None, exclude_declared=excl_decl,
        ),
        "full_voyage_temporal_multi_berth": _evaluate_exposure_window(
            multi_berth, case_by_pid, cases_by_cabin,
            temporal_precedence=True, max_day=None, exclude_declared=excl_decl,
        ),
        "day5_window_temporal_multi_berth": _evaluate_exposure_window(
            multi_berth, case_by_pid, cases_by_cabin,
            temporal_precedence=True, max_day=day_5_max_day, exclude_declared=excl_decl,
        ),
        "full_voyage_temporal_all_cohort": _evaluate_exposure_window(
            cohort, case_by_pid, cases_by_cabin,
            temporal_precedence=True, max_day=None, exclude_declared=excl_decl,
        ),
        "sar_and_multiplicity": _cabinmate_sar_and_multiplicity(
            multi_berth, cases_by_cabin,
        ),
        "external_scoring_note": (
            "Internal observability diagnostic only; Isakbaeva 2005 Cruise 1 "
            "Day-5 cabinmate OR=2.01 lacks published 2x2 counts and is unscored "
            "per docs/norovirus/noro_external_evaluation_spec_2026_12_12.md."
        ),
    }

    if any("is_food" in c for c in norm_cases):
        nonfood_cases = [c for c in norm_cases if not c.get("is_food")]
        nf_by_pid = {c["person_id"]: c for c in nonfood_cases}
        nf_by_cabin: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in nonfood_cases:
            nf_by_cabin[c["cabin_id"]].append(c)
        result["nonfood_only_temporal_multi_berth"] = _evaluate_exposure_window(
            multi_berth, nf_by_pid, nf_by_cabin,
            temporal_precedence=True, max_day=None, exclude_declared=excl_decl,
        )
        result["nonfood_only_sar_and_multiplicity"] = _cabinmate_sar_and_multiplicity(
            multi_berth, nf_by_cabin,
        )

    return result
