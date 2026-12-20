#!/usr/bin/env python3
"""COVID-DP-ROUTE-DECOMP-01 analytical capture ceiling.

Computes the Kucirka single-swab and ideal serial-roster capture bounds on
the declared Diamond Princess testing calendar. This is algebra over the
frozen observation inputs, not a simulation and not a fit.

Usage:
    python3 tools/covid_capture_ceiling.py --out reports/capture_ceiling.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from simulation_utils.paths import (  # noqa: E402
    prepare_output_directory,
    resolve_repo_path,
    validated_open,
)

PATHOGEN_ID = "sars_cov2_resp"
PASSENGER_COUNT = 2666
REACHABLE_DAY_MAX = 29


def load_inputs(repo_root: Path = _REPO_ROOT) -> tuple[list[float], dict[str, list[int]]]:
    """Load the declared sensitivity curve and DP campaign test days."""
    profiles = json.loads(
        (repo_root / "data" / "pathogens" / "active_profiles.json").read_text()
    )
    curve = None
    for entry in profiles["pathogens"]:
        if entry.get("pathogen_id") == PATHOGEN_ID or entry.get("id") == PATHOGEN_ID:
            observation = entry.get("observation_model") or {}
            curve = [
                float(v)
                for v in observation.get(
                    "assay_sensitivity_by_time_since_infection", [],
                )
            ]
            break
    if not curve:
        raise ValueError(f"{PATHOGEN_ID} sensitivity curve not found")

    scenarios = json.loads(
        (repo_root / "data" / "scenarios" / "covid_hull_scenarios.json").read_text()
    )
    scenario = next(
        row for row in scenarios["scenarios"]
        if row["scenario_id"] == "diamond_princess_2020"
    )
    start_day = int(scenario["testing_campaign"]["start_day"])
    campaigns = json.loads(
        (repo_root / "data" / "observation" / "covid_testing_campaigns.json").read_text()
    )
    campaign = next(
        row for row in campaigns["campaigns"]
        if row["campaign_id"] == "diamond_princess_2020"
    )
    passenger_days = []
    crew_days = []
    for day in campaign["days"]:
        if day.get("tests") is None:
            continue
        sim_day = start_day + int(day["day_offset"])
        if day.get("wave") == "crew_wave":
            crew_days.append(sim_day)
        else:
            passenger_days.append(sim_day)
            crew_days.append(sim_day)
    return curve, {
        "passenger": sorted(passenger_days),
        "crew": sorted(crew_days),
    }


def sensitivity(curve: list[float], dpi: int) -> float:
    """Declared detectability at integer days since infection."""
    if dpi < 0:
        return 0.0
    return curve[min(dpi, len(curve) - 1)]


def single_swab_ceiling(
    curve: list[float], infection_day: int, test_days: list[int],
) -> dict[str, Any]:
    """Best achievable one-swab detection probability on the calendar."""
    choices = [
        {
            "test_day": day,
            "dpi": day - infection_day,
            "sensitivity": sensitivity(curve, day - infection_day),
        }
        for day in test_days
        if day >= infection_day
    ]
    if not choices:
        return {"sensitivity": 0.0, "test_day": None, "dpi": None}
    return max(choices, key=lambda row: row["sensitivity"])


def serial_roster_ceiling(
    curve: list[float], infection_day: int, test_days: list[int],
) -> dict[str, Any]:
    """Ideal independent-assay capture probability if every later test reaches the host."""
    escape = 1.0
    swabs = []
    for day in test_days:
        if day < infection_day:
            continue
        dpi = day - infection_day
        sens = sensitivity(curve, dpi)
        escape *= 1.0 - sens
        swabs.append({"test_day": day, "dpi": dpi, "sensitivity": sens})
    return {"capture_probability": 1.0 - escape, "n_swabs": len(swabs)}


def ceiling_tables(
    curve: list[float], test_days: dict[str, list[int]],
    day_max: int = REACHABLE_DAY_MAX,
) -> dict[str, Any]:
    """Single-swab and serial bounds for every reachable infection day."""
    out: dict[str, Any] = {}
    for role, days in sorted(test_days.items()):
        rows = []
        for infection_day in range(REACHABLE_DAY_MAX + 1):
            single = single_swab_ceiling(curve, infection_day, days)
            serial = serial_roster_ceiling(curve, infection_day, days)
            rows.append({
                "infection_day": infection_day,
                "single_swab": single,
                "serial_roster": serial,
            })
        out[role] = rows
    return out


def summarize(curve: list[float], test_days: dict[str, list[int]]) -> dict[str, Any]:
    """The contract-facing summary of the capture algebra."""
    tables = ceiling_tables(curve, test_days)
    peak = max(curve)
    peak_dpi = curve.index(peak)
    summary: dict[str, Any] = {
        "curve_max_sensitivity": peak,
        "curve_peak_dpi": peak_dpi,
        "test_days": test_days,
        "reachable_day_max": REACHABLE_DAY_MAX,
        "by_role": {},
    }
    for role, rows in tables.items():
        during = [r for r in rows if 16 <= r["infection_day"] <= REACHABLE_DAY_MAX]
        all_rows = list(rows)
        test_calendar = test_days[role]
        summary["by_role"][role] = {
            "last_test_day": max(test_calendar),
            "latest_infection_day_reaching_dpi5": max(
                day for day in range(REACHABLE_DAY_MAX + 1)
                if max(test_calendar) - day >= 5
            ),
            "mean_ideal_single_swab_days_0_29": (
                sum(r["single_swab"]["sensitivity"] for r in all_rows) / len(all_rows)
            ),
            "mean_ideal_single_swab_days_16_29": (
                sum(r["single_swab"]["sensitivity"] for r in during) / len(during)
            ),
            "mean_ideal_serial_days_16_29": (
                sum(r["serial_roster"]["capture_probability"] for r in during) / len(during)
            ),
            "single_swab_less_than_0p8_days_0_29": [
                r["infection_day"] for r in all_rows
                if r["single_swab"]["sensitivity"] < peak
            ],
        }
    summary["tables"] = tables
    summary["contract_implication"] = (
        "A strict single-swab capture floor at 0.80 is an equality boundary, "
        "reachable only if every reachable host is swabbed at dpi 8 with no "
        "other loss. The union_niid serial retest structure is not a strict "
        "single-swab process, so its measured shortfall is not bounded by the "
        "Kucirka maximum alone."
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    curve, test_days = load_inputs()
    payload = summarize(curve, test_days)
    text = json.dumps(payload, indent=1) + "\n"
    if args.out:
        repo_root = str(_REPO_ROOT)
        out_path = resolve_repo_path(repo_root, args.out)
        prepare_output_directory(
            os.path.dirname(out_path) or repo_root,
            allowed_roots=(repo_root,),
        )
        with validated_open(
            out_path, "w", allowed_roots=(repo_root,), encoding="utf-8",
        ) as handle:
            handle.write(text)
        print(f"wrote {out_path}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
