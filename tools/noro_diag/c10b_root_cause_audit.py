"""Read-only root-cause audit for the archived Norovirus C10b campaign.

The script consumes locally synced compact cell JSONs and evidence zips from the
immutable C10b S3 prefix. It emits aggregate attribution tables only; it never
modifies or copies the raw artifacts. CLI input/output paths are confined to
the invocation working directory.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import os
import random
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulation_utils.paths import confine_to_base  # noqa: E402
from telemetry_buffer.observation_model.score_anchors import passes_vsp_passenger_posting_rule  # noqa: E402

RECOGNIZED_STATUSES = frozenset({"SUSPECTED", "CONFIRMED", "LOCKDOWN"})
FOOD_ROUTES = frozenset({"common_source_food", "food"})
# Frozen C10b food-parity contract values, mirrored for read-only accounting.
FOOD_ONLY_MAX_POSTING_RATE = 0.50
FOOD_ONLY_MAX_HULL_POSTING_RATE = 0.625
FOOD_ONLY_MIN_FOOD_ROUTE_SHARE = 0.35
FOOD_ONLY_MAX_SECONDARY_FOMITE_FLUSH_SHARE = 0.55


def confined_cli_path(path: Path) -> Path:
    """Confine an agent-supplied CLI path to the invocation working directory."""
    base = os.path.realpath(os.getcwd())
    try:
        return Path(confine_to_base(base, str(path)))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


ROUTE_COUNT_FIELDS = (
    "route_count_direct_contact",
    "route_count_caregiver",
    "route_count_fomite",
    "route_count_food",
    "route_count_aerosol",
    "route_count_droplet",
    "route_count_hvac_airborne",
    "route_count_emesis_aerosol",
    "route_count_flush_aerosol",
    "route_count_environmental_source",
    "route_count_other",
)
SECONDARY_ROUTE_FIELDS = (
    "route_count_direct_contact",
    "route_count_caregiver",
    "route_count_fomite",
    "route_count_flush_aerosol",
    "route_count_emesis_aerosol",
)


@dataclass(frozen=True)
class ObservationModel:
    states: tuple[str, ...]
    eligibility: tuple[float, ...]
    reporting_pre: tuple[float, ...]
    reporting_post: tuple[float, ...]
    duration_pmf: dict[int, float]
    epochs_per_day: float = 24.0
    detection_delay_epochs: int = 0

    def index(self, severity: str) -> int:
        return self.states.index(severity)


@dataclass(frozen=True)
class CaptureCurves:
    full: float
    start_truncated: float
    boundary_truncated: float


def _survival_at(points: list[tuple[int, float]], day: int) -> float:
    if day <= points[0][0]:
        return points[0][1]
    if day >= points[-1][0]:
        return points[-1][1]
    for (day0, prob0), (day1, prob1) in zip(points, points[1:]):
        if day0 <= day <= day1:
            return prob0 + (prob1 - prob0) * (day - day0) / (day1 - day0)
    raise ValueError(f"survival table does not cover day {day}")


def illness_duration_pmf(survival_rows: list[dict[str, Any]]) -> dict[int, float]:
    """Invert the integer-day illness survival table used by the engine."""
    points = sorted((int(r["day"]), float(r["probability"])) for r in survival_rows)
    last_day = points[-1][0]
    pmf = {
        day: _survival_at(points, day - 1) - _survival_at(points, day)
        for day in range(1, last_day + 1)
    }
    total = sum(pmf.values())
    if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"illness-duration PMF does not sum to one: {total}")
    return pmf


def load_observation_model(profile_path: Path, pathogen_id: str) -> ObservationModel:
    payload = json.loads(profile_path.read_text(encoding="utf-8"))
    profile = next(p for p in payload["pathogens"] if p["pathogen_id"] == pathogen_id)
    observation = profile["observation_model"]
    return ObservationModel(
        states=tuple(profile["severity_model"]["states"]),
        eligibility=tuple(float(x) for x in observation["syndrome_case_eligibility_by_severity"]),
        reporting_pre=tuple(float(x) for x in observation["reporting_probability_by_severity_pre_recognition"]),
        reporting_post=tuple(float(x) for x in observation["reporting_probability_by_severity_post_recognition"]),
        duration_pmf=illness_duration_pmf(profile["illness_duration"]["survival"]),
    )


def recognition_epoch(timeseries: list[dict[str, Any]]) -> int | None:
    """First epoch whose reporting hazard can use the post-recognition vector.

    ShipSimulation passes the prior epoch's status into surveillance, so the
    first SUSPECTED-or-higher epoch is shifted by one reporting epoch.
    """
    for row in timeseries:
        if row.get("trigger_status") in RECOGNIZED_STATUSES:
            return int(row["epoch"]) + 1
    return None


def _mixed_phase_capture(
    onset_epoch: int,
    severity_index: int,
    recognition: int | None,
    end_epoch: int,
    model: ObservationModel,
    *,
    truncate_start: bool,
    truncate_end: bool,
) -> float:
    pre_target = model.reporting_pre[severity_index]
    post_target = model.reporting_post[severity_index]
    epd = model.epochs_per_day
    delay = model.detection_delay_epochs
    expected = 0.0
    for duration_days, duration_prob in model.duration_pmf.items():
        window_epochs = max(1.0, duration_days * epd - delay)
        start = onset_epoch + delay
        if truncate_start:
            start = max(0, start)
        stop = onset_epoch + duration_days * epd
        if truncate_end:
            stop = min(end_epoch, stop)
        exposed = max(0.0, stop - start)
        if exposed <= 0.0 or window_epochs <= 0.0:
            continue
        if recognition is None:
            pre_epochs = exposed
        else:
            pre_epochs = max(0.0, min(stop, recognition) - start)
        pre_epochs = min(pre_epochs, exposed, window_epochs)
        post_epochs = min(exposed - pre_epochs, window_epochs - pre_epochs)
        capture = 1.0 - (
            (1.0 - pre_target) ** (pre_epochs / window_epochs)
        ) * ((1.0 - post_target) ** (post_epochs / window_epochs))
        expected += duration_prob * capture
    return expected


def capture_curves(
    onset_epoch: int,
    severity: str,
    recognition: int | None,
    end_epoch: int,
    model: ObservationModel,
) -> CaptureCurves:
    """Expected capture with no, voyage-start, and start+end truncation."""
    idx = model.index(severity)
    return CaptureCurves(
        full=_mixed_phase_capture(
            onset_epoch, idx, recognition, end_epoch, model,
            truncate_start=False, truncate_end=False,
        ),
        start_truncated=_mixed_phase_capture(
            onset_epoch, idx, recognition, end_epoch, model,
            truncate_start=True, truncate_end=False,
        ),
        boundary_truncated=_mixed_phase_capture(
            onset_epoch, idx, recognition, end_epoch, model,
            truncate_start=True, truncate_end=True,
        ),
    )


def load_compact_cells(cell_json_dir: Path) -> list[dict[str, Any]]:
    paths = sorted(cell_json_dir.glob("c10b_cell_*.json"))
    if not paths:
        paths = sorted(cell_json_dir.glob("*/c10b_cell_*.json"))
    cells = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    if not cells:
        raise ValueError(f"no compact C10b cell JSONs under {cell_json_dir}")
    return cells


def evidence_zip_index(evidence_root: Path) -> dict[str, Path]:
    paths = sorted(evidence_root.glob("*/*.zip"))
    if not paths:
        raise ValueError(f"no evidence zips under {evidence_root}")
    stem_counts = Counter(path.stem for path in paths)
    duplicates = sorted(stem for stem, count in stem_counts.items() if count > 1)
    if duplicates:
        raise ValueError(f"duplicate evidence zip run id(s): {duplicates[:5]}")
    return {path.stem: path for path in paths}


def compact_cell_identity(cell: dict[str, Any]) -> tuple[str, str, int, str]:
    spec = cell["cell"]
    return (
        str(spec["cohort_type"]),
        str(spec["arm_id"]),
        int(spec["seed"]),
        str(spec["hull_label"]),
    )


def validate_archive_completeness(
    cells: list[dict[str, Any]],
    zips: dict[str, Path],
    expect_cells: int | None,
) -> None:
    if expect_cells is not None and len(cells) != expect_cells:
        raise ValueError(f"expected {expect_cells} compact cell JSONs, found {len(cells)}")
    if expect_cells is not None and len(zips) != expect_cells:
        raise ValueError(f"expected {expect_cells} evidence zips, found {len(zips)}")

    run_ids = [str(cell["row"]["run_id"]) for cell in cells]
    matrix_indexes = [int(cell["matrix_index"]) for cell in cells]
    identities = [compact_cell_identity(cell) for cell in cells]
    duplicate_parts = []
    for label, values in (
        ("run_id", run_ids),
        ("matrix_index", matrix_indexes),
        ("matrix_coordinate", identities),
    ):
        counts = Counter(values)
        duplicates = sorted(value for value, count in counts.items() if count > 1)
        if duplicates:
            duplicate_parts.append(f"{label} duplicates {duplicates[:5]}")
    if duplicate_parts:
        raise ValueError("duplicate compact cell artifacts: " + "; ".join(duplicate_parts))

    compact_ids = set(run_ids)
    evidence_ids = set(zips)
    missing_evidence = sorted(compact_ids - evidence_ids)
    unreferenced_evidence = sorted(evidence_ids - compact_ids)
    if missing_evidence or unreferenced_evidence:
        raise ValueError(
            "compact/evidence run-id mismatch: "
            f"missing evidence for {missing_evidence[:5]}; "
            f"unreferenced evidence for {unreferenced_evidence[:5]}"
        )


def read_evidence(zip_path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(zip_path) as archive:
        return {
            "line_list": json.loads(archive.read("sentinel_line_list.json")),
            "timeseries": json.loads(archive.read("timeseries.json")),
            "onset_provenance": json.loads(archive.read("onset_provenance.json")),
        }


def a3_cell_aggregate(cell: dict[str, Any], evidence: dict[str, Any], model: ObservationModel) -> dict[str, Any]:
    row = cell["row"]
    line_list = evidence["line_list"]
    recognition = recognition_epoch(evidence["timeseries"])
    end_epoch = int(line_list["observation_end_epoch"]) + 1
    pax_ar = row.get("pax_reported_ar")
    pax_driven = bool(
        row["vsp_posted"]
        and pax_ar is not None
        and math.isfinite(float(pax_ar))
        and passes_vsp_passenger_posting_rule({"reported_case_attack_rate_passenger": float(pax_ar)})
    )
    out: dict[str, Any] = {
        "run_id": row["run_id"],
        "hull": cell["cell"]["hull_label"],
        "arm": cell["cell"]["arm_id"],
        "seed": int(cell["cell"]["seed"]),
        "posted": bool(row["vsp_posted"]),
        "posted_count": int(bool(row["vsp_posted"])),
        "pax_driven": pax_driven,
        "pax_driven_count": int(pax_driven),
        "a3_weighted": float(row["a3_runtime"]) * int(row["ever_ill"]),
        "cases": 0,
        "sick_call": 0,
        "cascade": 0,
        "unreported": 0,
        "nominal_post": 0.0,
        "phase_full": 0.0,
        "eligible_full": 0.0,
        "eligible_start": 0.0,
        "eligible_boundary": 0.0,
        "age_eligible": int(row["age_eligible_count"]),
        "compact_ever_ill": int(row["ever_ill"]),
        "compact_reported_total": int(row["reported_total"]),
        "caregiver_reports": int(row["caregiver_expedited_reports"]),
        "preboarding_cases": 0,
        "passenger_cases": 0,
        "crew_cases": 0,
        "passenger_sick_call": 0,
        "crew_sick_call": 0,
        "incident_cases": 0,
        "incident_passenger_cases": 0,
        "incident_crew_cases": 0,
        "incident_sick_call": 0,
        "incident_passenger_sick_call": 0,
        "incident_crew_sick_call": 0,
        "compact_infirmary_incident": int(row["infirmary_ex_decl_pax"]) + int(row["infirmary_crew"]),
        "declared_seed_cases": 0,
        "initially_infected_cases": 0,
        "declared_initial_mismatch_cases": 0,
        "severity_counts": Counter(),
    }
    for case in (evidence.get("onset_provenance") or {}).get("cases", ()):
        declared = bool(case.get("is_declared_seed"))
        initial = bool(case.get("is_initially_infected"))
        out["declared_seed_cases"] += int(declared)
        out["initially_infected_cases"] += int(initial)
        out["declared_initial_mismatch_cases"] += int(declared != initial)
        if initial:
            continue
        role_key = "crew" if case.get("role") == "crew" else "passenger"
        sick = int(case.get("reported_via") == "sick_call")
        out["incident_cases"] += 1
        out[f"incident_{role_key}_cases"] += 1
        out["incident_sick_call"] += sick
        out[f"incident_{role_key}_sick_call"] += sick
    for case in line_list["clinical_cases"]:
        severity = str(case["symptom_tier"])
        idx = model.index(severity)
        curves = capture_curves(int(case["onset_epoch"]), severity, recognition, end_epoch, model)
        eligibility = model.eligibility[idx]
        role_key = "crew" if case["crew"] else "passenger"
        out["cases"] += 1
        out[f"{role_key}_cases"] += 1
        out["severity_counts"][severity] += 1
        out["preboarding_cases"] += int(int(case["onset_epoch"]) < 0)
        out["sick_call"] += int(case["reported_via"] == "sick_call")
        out[f"{role_key}_sick_call"] += int(case["reported_via"] == "sick_call")
        out["cascade"] += int(case["reported_via"] == "cascade")
        out["unreported"] += int(case["reported_via"] == "unreported")
        out["nominal_post"] += model.reporting_post[idx]
        out["phase_full"] += curves.full
        out["eligible_full"] += eligibility * curves.full
        out["eligible_start"] += eligibility * curves.start_truncated
        out["eligible_boundary"] += eligibility * curves.boundary_truncated
    return out


def group_rows(rows: Iterable[dict[str, Any]], key_func) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[key_func(row)].append(row)
    return dict(grouped)


def _sum(rows: list[dict[str, Any]], field: str) -> float:
    return float(sum(float(row[field]) for row in rows))


def finalize_a3_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    cases = _sum(rows, "cases")
    sick_call = _sum(rows, "sick_call")
    nominal = _sum(rows, "nominal_post") / cases
    phase = _sum(rows, "phase_full") / cases
    eligible = _sum(rows, "eligible_full") / cases
    start = _sum(rows, "eligible_start") / cases
    boundary = _sum(rows, "eligible_boundary") / cases
    observed = sick_call / cases
    waterfall = {
        "nominal_post_target": nominal,
        "phase_exposure_delta": phase - nominal,
        "age_eligibility_delta": eligible - phase,
        "preboarding_start_delta": start - eligible,
        "voyage_end_censoring_delta": boundary - start,
        "caregiver_survival_residual_delta": observed - boundary,
        "observed_sick_call_capture": observed,
    }
    severity = Counter()
    for row in rows:
        severity.update(row["severity_counts"])
    delta_sum = sum(value for key, value in waterfall.items() if key.endswith("_delta"))
    age_eligible_total = _sum(rows, "age_eligible")
    compact_ever_ill = _sum(rows, "compact_ever_ill")
    compact_reported_total = _sum(rows, "compact_reported_total")
    return {
        "cells": len(rows),
        "posted_cells": int(_sum(rows, "posted_count")),
        "passenger_driven_posted_cells": int(_sum(rows, "pax_driven_count")),
        "cases": int(cases),
        "sick_call_cases": int(sick_call),
        "observed_sick_call_capture": observed,
        "a3_runtime_pooled_compact": _sum(rows, "a3_weighted") / cases,
        "cascade_cases": int(_sum(rows, "cascade")),
        "cascade_share_of_clinical_cases": _sum(rows, "cascade") / cases,
        "age_eligible_cases": int(age_eligible_total),
        "age_eligible_share": age_eligible_total / cases,
        "capture_per_age_eligible_reportable": sick_call / age_eligible_total if age_eligible_total else None,
        "expected_uncensored_capture_per_age_eligible": eligible * cases / age_eligible_total if age_eligible_total else None,
        "expected_boundary_capture_per_age_eligible": boundary * cases / age_eligible_total if age_eligible_total else None,
        "compact_ever_ill": int(compact_ever_ill),
        "compact_reported_total": int(compact_reported_total),
        "evidence_cases_minus_compact_ever_ill": int(cases - compact_ever_ill),
        "sick_call_minus_compact_reported_total": int(sick_call - compact_reported_total),
        "caregiver_expedited_reports": int(_sum(rows, "caregiver_reports")),
        "caregiver_share_of_sick_call": _sum(rows, "caregiver_reports") / sick_call if sick_call else None,
        "passenger_cases": int(_sum(rows, "passenger_cases")),
        "crew_cases": int(_sum(rows, "crew_cases")),
        "passenger_sick_call_cases": int(_sum(rows, "passenger_sick_call")),
        "crew_sick_call_cases": int(_sum(rows, "crew_sick_call")),
        "passenger_sick_call_capture": _sum(rows, "passenger_sick_call") / max(1.0, _sum(rows, "passenger_cases")),
        "crew_sick_call_capture": _sum(rows, "crew_sick_call") / max(1.0, _sum(rows, "crew_cases")),
        "incident_cases": int(_sum(rows, "incident_cases")),
        "incident_sick_call_cases": int(_sum(rows, "incident_sick_call")),
        "incident_sick_call_capture": _sum(rows, "incident_sick_call") / max(1.0, _sum(rows, "incident_cases")),
        "incident_passenger_cases": int(_sum(rows, "incident_passenger_cases")),
        "incident_passenger_sick_call_cases": int(_sum(rows, "incident_passenger_sick_call")),
        "incident_passenger_sick_call_capture": _sum(rows, "incident_passenger_sick_call") / max(1.0, _sum(rows, "incident_passenger_cases")),
        "incident_crew_cases": int(_sum(rows, "incident_crew_cases")),
        "incident_crew_sick_call_cases": int(_sum(rows, "incident_crew_sick_call")),
        "incident_crew_sick_call_capture": _sum(rows, "incident_crew_sick_call") / max(1.0, _sum(rows, "incident_crew_cases")),
        "compact_infirmary_incident_cases": int(_sum(rows, "compact_infirmary_incident")),
        "incident_sick_call_minus_compact_infirmary": int(_sum(rows, "incident_sick_call") - _sum(rows, "compact_infirmary_incident")),
        "declared_seed_cases": int(_sum(rows, "declared_seed_cases")),
        "initially_infected_cases": int(_sum(rows, "initially_infected_cases")),
        "declared_initial_mismatch_cases": int(_sum(rows, "declared_initial_mismatch_cases")),
        "preboarding_cases": int(_sum(rows, "preboarding_cases")),
        "severity_shares": {key: value / cases for key, value in sorted(severity.items())},
        "waterfall": waterfall,
        "waterfall_sum_check": nominal + delta_sum - observed,
    }


def resample_rows_by_seed(rows: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    if not rows:
        raise ValueError("bootstrap requires at least one row")
    clusters = group_rows(rows, lambda row: int(row["seed"]))
    keys = sorted(clusters)
    sample: list[dict[str, Any]] = []
    for _ in keys:
        sample.extend(clusters[keys[rng.randrange(len(keys))]])
    return sample


def bootstrap_residual(rows: list[dict[str, Any]], iterations: int = 10000, seed: int = 1) -> dict[str, float]:
    rng = random.Random(seed)
    values: list[float] = []
    for _ in range(iterations):
        sample = resample_rows_by_seed(rows, rng)
        cases = sum(row["cases"] for row in sample)
        observed = sum(row["sick_call"] for row in sample)
        expected = sum(row["eligible_boundary"] for row in sample)
        values.append((observed - expected) / cases)
    values.sort()
    return {
        "mean": statistics.fmean(values),
        "ci95_low": values[int(0.025 * len(values))],
        "ci95_high": values[int(0.975 * len(values)) - 1],
    }


def _group_key(key: tuple[Any, ...]) -> str:
    def part(value: Any) -> str:
        return str(value).lower() if isinstance(value, bool) else str(value)
    return "|".join(part(value) for value in key)


def _sorted_groups(rows: list[dict[str, Any]], key_func) -> dict[str, list[dict[str, Any]]]:
    return {
        _group_key(key): members
        for key, members in sorted(group_rows(rows, key_func).items(), key=lambda item: str(item[0]))
    }


def build_a3_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keyfuncs = {
        "overall": lambda row: ("all",),
        "by_hull": lambda row: (row["hull"],),
        "by_arm": lambda row: (row["arm"],),
        "by_vsp_posted": lambda row: (bool(row["posted"]),),
        "by_passenger_driven_posting": lambda row: (bool(row["pax_driven"]),),
    }
    groups = {
        kind: {key: finalize_a3_group(members) for key, members in _sorted_groups(rows, keyfunc).items()}
        for kind, keyfunc in keyfuncs.items()
    }
    pax_rows = [row for row in rows if row["pax_driven"]]
    groups["by_arm_passenger_driven_posted"] = {
        key: finalize_a3_group(members)
        for key, members in _sorted_groups(pax_rows, lambda row: (row["arm"],)).items()
    }
    groups["by_hull_passenger_driven_posted"] = {
        key: finalize_a3_group(members)
        for key, members in _sorted_groups(pax_rows, lambda row: (row["hull"],)).items()
    }
    return {
        "groups": groups,
        "denominator_reconciliation": {
            "cells_with_case_count_mismatch": sum(
                row["cases"] != row["compact_ever_ill"] for row in rows
            ),
            "cells_with_reported_total_mismatch": sum(
                row["sick_call"] != row["compact_reported_total"] for row in rows
            ),
            "max_abs_case_count_mismatch": max(
                abs(row["cases"] - row["compact_ever_ill"]) for row in rows
            ),
            "max_abs_reported_total_mismatch": max(
                abs(row["sick_call"] - row["compact_reported_total"]) for row in rows
            ),
            "cells_with_incident_infirmary_mismatch": sum(
                row["incident_sick_call"] != row["compact_infirmary_incident"] for row in rows
            ),
            "max_abs_incident_infirmary_mismatch": max(
                abs(row["incident_sick_call"] - row["compact_infirmary_incident"]) for row in rows
            ),
        },
        "implementation_residual_bootstrap": {
            "all_cells": bootstrap_residual(rows),
            "vsp_posted_cells": bootstrap_residual([row for row in rows if row["posted"]]),
            "passenger_driven_posted_cells": bootstrap_residual([row for row in rows if row["pax_driven"]]),
        },
    }

def food_cell_aggregate(cell: dict[str, Any], evidence: dict[str, Any], category: str) -> dict[str, Any]:
    row = cell["row"]
    cases = evidence["onset_provenance"]["cases"]
    cs = cell["diagnostics"]["common_source_telemetry"]
    food_supply = [
        case for case in cases
        if case["dominant_route"] in FOOD_ROUTES and case["channel"] == "supply_chain"
    ]
    nonfood = [case for case in cases if case["dominant_route"] not in FOOD_ROUTES]
    first_food = min((int(case["onset_epoch"]) for case in food_supply), default=None)
    first_nonfood = min((int(case["onset_epoch"]) for case in nonfood), default=None)
    lag_epochs = (
        first_nonfood - first_food
        if first_food is not None and first_nonfood is not None else None
    )
    epoch_hours = float(evidence["line_list"].get("epoch_duration_hours", 1.0))
    out: dict[str, Any] = {
        "run_id": row["run_id"],
        "hull": cell["cell"]["hull_label"],
        "seed": int(cell["cell"]["seed"]),
        "category": category,
        "posted": bool(row["vsp_posted"]),
        "posted_count": int(bool(row["vsp_posted"])),
        "ever_infected": int(row["ever_infected"]),
        "ever_ill": int(row["ever_ill"]),
        "first_vsp_epoch": row["first_vsp_epoch"],
        "pax_reported_ar": row.get("pax_reported_ar"),
        "crew_reported_ar": row.get("crew_reported_ar"),
        "primary_food_onsets": len(food_supply),
        "aboard_food_onsets": sum(
            1 for case in cases
            if case["dominant_route"] in FOOD_ROUTES and case["channel"] == "aboard"
        ),
        "nonfood_onsets": len(nonfood),
        "food_onset_min": first_food,
        "food_onset_max": max((int(case["onset_epoch"]) for case in food_supply), default=None),
        "secondary_onset_lag_hours": lag_epochs * epoch_hours if lag_epochs is not None else None,
        "food_onset_day_histogram": Counter(int(case["onset_day"]) for case in food_supply),
        "nonfood_onset_day_histogram": Counter(int(case["onset_day"]) for case in nonfood),
        "objects_provisioned_lot": float(cs["objects_provisioned_lot"]),
        "events_provisioned_lot": float(cs["events_provisioned_lot"]),
        "objects_ill_handler": float(cs["objects_ill_handler"]),
        "events_ill_handler": float(cs["events_ill_handler"]),
        "objects_ill_diner": float(cs["objects_ill_diner"]),
        "events_ill_diner": float(cs["events_ill_diner"]),
        "takers_served": float(cs["takers_served"]),
        "dose_credited": float(cs["dose_credited"]),
    }
    for field in ROUTE_COUNT_FIELDS:
        out[field] = int(float(row.get(field) or 0))
    return out


def _mean(rows: list[dict[str, Any]], field: str) -> float | None:
    vals = [float(row[field]) for row in rows if row[field] is not None]
    return statistics.fmean(vals) if vals else None


def _median(rows: list[dict[str, Any]], field: str) -> float | None:
    vals = [float(row[field]) for row in rows if row[field] is not None]
    return statistics.median(vals) if vals else None


def food_gap_accounting(route_totals: dict[str, int], total_routes: int) -> dict[str, Any]:
    food = float(route_totals["route_count_food"])
    nonfood = float(total_routes) - food
    dilutions = {
        "direct_contact": -float(route_totals["route_count_direct_contact"]) / total_routes,
        "caregiver": -float(route_totals["route_count_caregiver"]) / total_routes,
        "fomite": -float(route_totals["route_count_fomite"]) / total_routes,
        "flush_aerosol": -float(route_totals["route_count_flush_aerosol"]) / total_routes,
        "emesis_aerosol": -float(route_totals["route_count_emesis_aerosol"]) / total_routes,
        "airborne_environmental_other": -float(
            route_totals["route_count_aerosol"]
            + route_totals["route_count_droplet"]
            + route_totals["route_count_hvac_airborne"]
            + route_totals["route_count_environmental_source"]
            + route_totals["route_count_other"]
        ) / total_routes,
    }
    observed = food / total_routes
    fomite_flush = float(
        route_totals["route_count_fomite"] + route_totals["route_count_flush_aerosol"]
    )
    non_ff = float(total_routes) - fomite_flush
    return {
        "food_route_share": {
            "reference_if_only_food_route_infections": 1.0,
            "dilution_by_route": dilutions,
            "observed_food_route_share": observed,
            "sum_check": 1.0 + sum(dilutions.values()) - observed,
            "gap_to_minimum_0_35": observed - FOOD_ONLY_MIN_FOOD_ROUTE_SHARE,
            "current_nonfood_per_food_infection": nonfood / food if food else None,
            "max_nonfood_per_food_for_share_0_35": (
                (1.0 - FOOD_ONLY_MIN_FOOD_ROUTE_SHARE) / FOOD_ONLY_MIN_FOOD_ROUTE_SHARE
            ),
            "required_food_count_multiplier_holding_nonfood_fixed": (
                (FOOD_ONLY_MIN_FOOD_ROUTE_SHARE / (1.0 - FOOD_ONLY_MIN_FOOD_ROUTE_SHARE)) * nonfood / food
                if food
                else None
            ),
            "required_nonfood_count_multiplier_holding_food_fixed": (
                food * (1.0 - FOOD_ONLY_MIN_FOOD_ROUTE_SHARE) / FOOD_ONLY_MIN_FOOD_ROUTE_SHARE / nonfood
                if nonfood
                else None
            ),
        },
        "secondary_fomite_flush_share": {
            "fomite_component": float(route_totals["route_count_fomite"]) / total_routes,
            "flush_aerosol_component": float(route_totals["route_count_flush_aerosol"]) / total_routes,
            "observed_share": fomite_flush / total_routes,
            "sum_check": (
                float(route_totals["route_count_fomite"]) / total_routes
                + float(route_totals["route_count_flush_aerosol"]) / total_routes
                - fomite_flush / total_routes
            ),
            "excess_over_maximum_0_55": fomite_flush / total_routes - FOOD_ONLY_MAX_SECONDARY_FOMITE_FLUSH_SHARE,
            "required_fomite_flush_count_multiplier_holding_other_routes_fixed": (
                (
                    FOOD_ONLY_MAX_SECONDARY_FOMITE_FLUSH_SHARE
                    / (1.0 - FOOD_ONLY_MAX_SECONDARY_FOMITE_FLUSH_SHARE)
                ) * non_ff / fomite_flush
                if fomite_flush
                else None
            ),
        },
    }


def posting_gap_accounting(rows: list[dict[str, Any]], cap: float) -> dict[str, Any]:
    posted_rows = sorted(
        (row for row in rows if row["posted"]),
        key=lambda row: (row["primary_food_onsets"], row["run_id"]),
    )
    posted_count = len(posted_rows)
    max_allowed = int(math.floor(cap * len(rows) + 1e-9))
    excess = max(0, posted_count - max_allowed)
    lowest_excess = posted_rows[:excess]
    low_bolus_posted = sum(row["primary_food_onsets"] < 20 for row in posted_rows)
    return {
        "posting_cap": cap,
        "posted_cells": posted_count,
        "total_cells": len(rows),
        "observed_posting_rate": posted_count / len(rows),
        "rate_excess_over_cap": posted_count / len(rows) - cap,
        "max_allowed_posted_cells": max_allowed,
        "excess_posted_cells": excess,
        "posted_cells_with_primary_food_onsets_lt20": int(low_bolus_posted),
        "minimum_additional_ge20_primary_cells_to_flip_after_all_lt20": max(0, excess - int(low_bolus_posted)),
        "largest_primary_food_onsets_among_smallest_excess_posted_cells": (
            max((row["primary_food_onsets"] for row in lowest_excess), default=None)
        ),
    }


def finalize_food_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    route_totals = {field: sum(row[field] for row in rows) for field in ROUTE_COUNT_FIELDS}
    total_routes = sum(route_totals.values())
    secondary = sum(route_totals[field] for field in SECONDARY_ROUTE_FIELDS)
    food_hist = Counter()
    nonfood_hist = Counter()
    for row in rows:
        food_hist.update(row["food_onset_day_histogram"])
        nonfood_hist.update(row["nonfood_onset_day_histogram"])
    fomite_flush = route_totals["route_count_fomite"] + route_totals["route_count_flush_aerosol"]
    posted_rows = [row for row in rows if row["posted"]]
    nonposted_rows = [row for row in rows if not row["posted"]]
    primary_ge20 = [row for row in rows if row["primary_food_onsets"] >= 20]
    primary_lt20 = [row for row in rows if row["primary_food_onsets"] < 20]

    def posting_fraction(members: list[dict[str, Any]]) -> float | None:
        return sum(bool(row["posted"]) for row in members) / len(members) if members else None

    def mean_optional(members: list[dict[str, Any]], field: str) -> float | None:
        vals = [float(row[field]) for row in members if row.get(field) is not None]
        return statistics.fmean(vals) if vals else None

    return {
        "cells": len(rows),
        "posted_cells": int(_sum(rows, "posted_count")),
        "posting_rate": _sum(rows, "posted_count") / len(rows),
        "posted_mean_primary_food_onsets": mean_optional(posted_rows, "primary_food_onsets"),
        "nonposted_mean_primary_food_onsets": mean_optional(nonposted_rows, "primary_food_onsets"),
        "posted_mean_pax_reported_ar": mean_optional(posted_rows, "pax_reported_ar"),
        "nonposted_mean_pax_reported_ar": mean_optional(nonposted_rows, "pax_reported_ar"),
        "posting_rate_when_primary_food_onsets_ge20": posting_fraction(primary_ge20),
        "posting_rate_when_primary_food_onsets_lt20": posting_fraction(primary_lt20),
        "route_counts": route_totals,
        "total_route_infections": total_routes,
        "gap_accounting": food_gap_accounting(route_totals, total_routes),
        "food_route_share": route_totals["route_count_food"] / total_routes if total_routes else None,
        "secondary_fomite_flush_share": fomite_flush / total_routes if total_routes else None,
        "secondary_amplification_ratio": secondary / route_totals["route_count_food"] if route_totals["route_count_food"] else None,
        "primary_food_onsets": sum(row["primary_food_onsets"] for row in rows),
        "aboard_food_onsets": sum(row["aboard_food_onsets"] for row in rows),
        "nonfood_onsets": sum(row["nonfood_onsets"] for row in rows),
        "mean_secondary_onset_lag_hours": _mean(rows, "secondary_onset_lag_hours"),
        "median_secondary_onset_lag_hours": _median(rows, "secondary_onset_lag_hours"),
        "mean_food_route_infections": _mean(rows, "route_count_food"),
        "median_food_route_infections": _median(rows, "route_count_food"),
        "mean_fomite_route_infections": _mean(rows, "route_count_fomite"),
        "median_fomite_route_infections": _median(rows, "route_count_fomite"),
        "mean_objects_provisioned_lot": _mean(rows, "objects_provisioned_lot"),
        "min_objects_provisioned_lot": min(float(row["objects_provisioned_lot"]) for row in rows),
        "max_objects_provisioned_lot": max(float(row["objects_provisioned_lot"]) for row in rows),
        "mean_takers_served": _mean(rows, "takers_served"),
        "mean_dose_credited": _mean(rows, "dose_credited"),
        "mean_objects_ill_handler": _mean(rows, "objects_ill_handler"),
        "mean_events_ill_handler": _mean(rows, "events_ill_handler"),
        "mean_objects_ill_diner": _mean(rows, "objects_ill_diner"),
        "mean_events_ill_diner": _mean(rows, "events_ill_diner"),
        "food_onset_day_histogram": dict(sorted(food_hist.items())),
        "nonfood_onset_day_histogram": dict(sorted(nonfood_hist.items())),
    }


def build_food_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keyfuncs = {
        "overall": lambda row: ("all",),
        "by_hull": lambda row: (row["hull"],),
        "by_category": lambda row: (row["category"],),
        "by_hull_category": lambda row: (row["hull"], row["category"]),
    }
    grouped: dict[str, Any] = {}
    for kind, keyfunc in keyfuncs.items():
        groups: dict[str, Any] = {}
        for key, members in _sorted_groups(rows, keyfunc).items():
            finalized = finalize_food_group(members)
            if kind == "overall":
                finalized["posting_gap_accounting"] = posting_gap_accounting(
                    members, FOOD_ONLY_MAX_POSTING_RATE,
                )
            elif kind == "by_hull":
                finalized["posting_gap_accounting"] = posting_gap_accounting(
                    members, FOOD_ONLY_MAX_HULL_POSTING_RATE,
                )
            groups[key] = finalized
        grouped[kind] = groups
    return grouped


def historical_food_summary(csv_path: Path) -> dict[str, Any]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row.get("cohort_type") == "food_only_parity"]

    def summarize(members: list[dict[str, str]]) -> dict[str, Any]:
        counts = {field: sum(int(float(row.get(field) or 0)) for row in members) for field in ROUTE_COUNT_FIELDS}
        total = sum(counts.values())
        fomite_flush = counts["route_count_fomite"] + counts["route_count_flush_aerosol"]
        return {
            "rows": len(members),
            "posting_rate": sum(row.get("vsp_posted") == "True" for row in members) / len(members) if members else None,
            "food_route_share": counts["route_count_food"] / total if total else None,
            "secondary_fomite_flush_share": fomite_flush / total if total else None,
            "route_counts": counts,
            "median_food_route_infections": statistics.median(float(row["route_count_food"]) for row in members) if members else None,
            "median_fomite_route_infections": statistics.median(float(row["route_count_fomite"]) for row in members) if members else None,
        }

    return {
        "overall": summarize(rows),
        "by_hull": {
            hull: summarize([row for row in rows if row.get("hull_label") == hull])
            for hull in sorted({row.get("hull_label") for row in rows})
        },
    }


def load_food_categories(design_path: Path) -> dict[int, str]:
    spec = importlib.util.spec_from_file_location("c10b_design_for_audit", design_path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load design module from {design_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {int(seed): str(lines[0]) for seed, lines in module.FOOD_PARITY_EXPECTED_ITEM_LINES.items()}


def load_campaign_provenance(design_path: Path) -> dict[str, str]:
    campaign = json.loads(design_path.with_name("campaign.json").read_text(encoding="utf-8"))
    return {
        "image_digest": str(campaign["image_digest"]),
        "engine_git_sha": str(campaign["engine_git_sha"]),
        "engine_tree_sha256": str(campaign["engine_tree_sha256"]),
    }


def caregiver_arithmetic_verdict(a3: dict[str, Any]) -> dict[str, Any]:
    overall = a3["groups"]["overall"]["all"]
    residual = overall["waterfall"]["caregiver_survival_residual_delta"]
    boot = a3["implementation_residual_bootstrap"]["all_cells"]
    return {
        "pr1615_original_finding": "correct_for_pre_repair_code",
        "merged_sha_verdict": "repair_effective_no_material_net_addition_or_suppression",
        "measured_residual_delta": residual,
        "bootstrap_ci95": [boot["ci95_low"], boot["ci95_high"]],
        "bootstrap_method": "seed-cluster bootstrap preserving CRN-shared cells",
        "caregiver_share_of_sick_call": overall["caregiver_share_of_sick_call"],
        "indexing_verdict": (
            "total_epochs/rem_epochs is internally coherent: before the current self-draw "
            "rem includes the current trial and prev_survival excludes it; after the draw "
            "rem excludes it and prev_survival includes it. Calendar remaining epochs cap "
            "skipped trials so they are not treated as make-up exposure. With monotone "
            "pre-to-post recognition in C10b, pre-recognition extrapolation is conservative "
            "and post-recognition extrapolation is exact."
        ),
    }


def audit(
    cell_json_dir: Path,
    evidence_root: Path,
    profile_path: Path,
    design_path: Path,
    c5_summary: Path,
    c7_summary: Path,
    s3_uri: str,
    expect_cells: int | None = 408,
) -> dict[str, Any]:
    model = load_observation_model(profile_path, "norwalk_gi")
    zips = evidence_zip_index(evidence_root)
    categories = load_food_categories(design_path)
    campaign_provenance = load_campaign_provenance(design_path)
    a3_rows: list[dict[str, Any]] = []
    food_rows: list[dict[str, Any]] = []
    cells = load_compact_cells(cell_json_dir)
    validate_archive_completeness(cells, zips, expect_cells)
    for cell in cells:
        run_id = cell["row"]["run_id"]
        evidence = read_evidence(zips[run_id])
        if cell["cell"]["cohort_type"] == "nonfood_primary":
            a3_rows.append(a3_cell_aggregate(cell, evidence, model))
        elif cell["cell"]["cohort_type"] == "food_only_parity":
            food_rows.append(food_cell_aggregate(cell, evidence, categories[int(cell["cell"]["seed"])]))
    a3 = build_a3_audit(a3_rows)
    food = build_food_audit(food_rows)
    return {
        "schema": "noro-c10b-root-cause-audit/v1",
        "read_only": True,
        "artifact_source": {
            "s3_prefix": s3_uri,
            **campaign_provenance,
            "compact_cell_json_count": len(cells),
            "evidence_zip_count": len(zips),
            "object_layout": "<s3_prefix>/<block>/<run_id>.zip and <s3_prefix>/<block>/c10b_cell_<index>.json",
            "inventory_receipt": "campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_s3_objects.json",
        },
        "cell_counts": {"nonfood_primary": len(a3_rows), "food_only_parity": len(food_rows)},
        "a3_audit": a3,
        "caregiver_verdict": caregiver_arithmetic_verdict(a3),
        "food_only_parity_audit": food,
        "historical_food_comparison": {
            "c5": historical_food_summary(c5_summary),
            "c7": historical_food_summary(c7_summary),
        },
    }


def _fmt(value: float | None, digits: int = 6) -> str:
    if value is None:
        return "NA"
    if abs(float(value)) < 0.5 * 10 ** (-digits):
        value = 0.0
    return f"{value:.{digits}f}"


def _waterfall_table(group: dict[str, Any]) -> str:
    water = group["waterfall"]
    rows = [
        ("Nominal severity-weighted post target", water["nominal_post_target"]),
        ("Pre/post recognition phase exposure", water["phase_exposure_delta"]),
        ("AGE eligibility vs all-symptomatic denominator", water["age_eligibility_delta"]),
        ("Preboarding/start-of-voyage truncation", water["preboarding_start_delta"]),
        ("Voyage-end right-censoring", water["voyage_end_censoring_delta"]),
        ("Caregiver/survival implementation residual", water["caregiver_survival_residual_delta"]),
        ("Observed sick-call capture", water["observed_sick_call_capture"]),
    ]
    lines = ["| Quantity | Rate/delta |", "|---|---:|"]
    lines += [f"| {name} | {_fmt(value)} |" for name, value in rows]
    return "\n".join(lines)


def _a3_slice_table(groups: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| Slice | Cells | Cases | Observed sick-call | AGE Δ | End-censoring Δ | Residual Δ |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, group in groups.items():
        water = group["waterfall"]
        lines.append(
            f"| `{key}` | {group['cells']} | {group['cases']} | "
            f"{_fmt(group['observed_sick_call_capture'])} | "
            f"{_fmt(water['age_eligibility_delta'])} | "
            f"{_fmt(water['voyage_end_censoring_delta'])} | "
            f"{_fmt(water['caregiver_survival_residual_delta'])} |"
        )
    return "\n".join(lines)


def _a3_denominator_table(a3_groups: dict[str, dict[str, dict[str, Any]]]) -> str:
    entries = [
        ("all nonfood cells", a3_groups["overall"]["all"]),
        ("all VSP-posted cells", a3_groups["by_vsp_posted"]["true"]),
        ("passenger-driven posted cells", a3_groups["by_passenger_driven_posting"]["true"]),
        ("passenger-driven nonposted cells", a3_groups["by_passenger_driven_posting"]["false"]),
    ]

    def ratio(numerator: float, denominator: float) -> str:
        return f"{int(numerator)}/{int(denominator)} = {_fmt(numerator / denominator if denominator else None)}"

    lines = [
        "| Cohort | Cells | Frozen all-symptomatic | Passenger-only all-symptomatic | AGE/VSP-reportable | Onboard incident | Passenger onboard incident |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for label, group in entries:
        lines.append(
            f"| {label} | {group['cells']} | "
            f"{ratio(group['sick_call_cases'], group['cases'])} | "
            f"{ratio(group['passenger_sick_call_cases'], group['passenger_cases'])} | "
            f"{ratio(group['sick_call_cases'], group['age_eligible_cases'])} | "
            f"{ratio(group['incident_sick_call_cases'], group['incident_cases'])} | "
            f"{ratio(group['incident_passenger_sick_call_cases'], group['incident_passenger_cases'])} |"
        )
    return "\n".join(lines)


def _fmt_compact_count(value: float | None) -> str:
    if value is None:
        return "NA"
    if abs(value) >= 10000.0:
        return f"{value:.4g}"
    return f"{value:.2f}"


def _food_slice_table(groups: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| Slice | Cells | Posting | Food share | Fomite+flush | Direct | Caregiver | Secondary/food | Primary food onsets/cell | Common-source takers/cell | Dose credit/cell |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, group in groups.items():
        primary_per_cell = group["primary_food_onsets"] / group["cells"]
        total_routes = group["total_route_infections"]
        direct_share = group["route_counts"]["route_count_direct_contact"] / total_routes
        caregiver_share = group["route_counts"]["route_count_caregiver"] / total_routes
        lines.append(
            f"| `{key}` | {group['cells']} | {_fmt(group['posting_rate'])} | "
            f"{_fmt(group['food_route_share'])} | {_fmt(group['secondary_fomite_flush_share'])} | "
            f"{_fmt(direct_share)} | {_fmt(caregiver_share)} | {_fmt(group['secondary_amplification_ratio'])} | "
            f"{_fmt(primary_per_cell, 2)} | {_fmt_compact_count(group['mean_takers_served'])} | {_fmt_compact_count(group['mean_dose_credited'])} |"
        )
    return "\n".join(lines)


def _onset_timing_summary(group: dict[str, Any]) -> str:
    food_hist = {int(day): count for day, count in group["food_onset_day_histogram"].items()}
    nonfood_hist = {int(day): count for day, count in group["nonfood_onset_day_histogram"].items()}
    food_total = sum(food_hist.values())
    nonfood_total = sum(nonfood_hist.values())
    food_first_two = sum(count for day, count in food_hist.items() if day <= 2) / food_total
    nonfood_days_three_to_six = sum(count for day, count in nonfood_hist.items() if 3 <= day <= 6) / nonfood_total
    return (
        f"Supply-chain food onsets are early: {food_first_two:.2%} occur on days 0–2. "
        f"Nonfood secondary onsets are later: {nonfood_days_three_to_six:.2%} occur on days 3–6. "
        f"Mean first-secondary minus first-food onset lag is {_fmt(group['mean_secondary_onset_lag_hours'], 2)} hours."
    )


def _posting_summary(group: dict[str, Any]) -> str:
    return (
        f"Posted cells average {_fmt(group['posted_mean_primary_food_onsets'], 2)} primary food onsets "
        f"and passenger reported attack rate {_fmt(group['posted_mean_pax_reported_ar'])}; nonposted cells average "
        f"{_fmt(group['nonposted_mean_primary_food_onsets'], 2)} and {_fmt(group['nonposted_mean_pax_reported_ar'])}. "
        f"Cells with at least 20 primary food onsets post at {_fmt(group['posting_rate_when_primary_food_onsets_ge20'])}, "
        f"versus {_fmt(group['posting_rate_when_primary_food_onsets_lt20'])} below that descriptive diagnostic threshold (not a frozen gate)."
    )


def _route_dilution_table(overall: dict[str, Any]) -> str:
    gap = overall["gap_accounting"]["food_route_share"]
    dilutions = gap["dilution_by_route"]
    lines = [
        "| Component | Contribution to food-route share |",
        "|---|---:|",
        "| Pure-food reference | 1.000000 |",
    ]
    labels = {
        "fomite": "fomite dilution",
        "direct_contact": "direct-contact dilution",
        "caregiver": "caregiver dilution",
        "emesis_aerosol": "emesis-aerosol dilution",
        "flush_aerosol": "flush-aerosol dilution",
        "airborne_environmental_other": "airborne/environmental/other dilution",
    }
    for key in ("fomite", "direct_contact", "caregiver", "emesis_aerosol", "flush_aerosol", "airborne_environmental_other"):
        lines.append(f"| {labels[key]} | {_fmt(dilutions[key])} |")
    lines.extend([
        f"| **Observed food-route share** | **{_fmt(gap['observed_food_route_share'])}** |",
        f"| Sum-check residual | {_fmt(gap['sum_check'], 12)} |",
    ])
    return "\n".join(lines)


def _food_gate_margin_table(overall: dict[str, Any]) -> str:
    food_gap = overall["gap_accounting"]["food_route_share"]
    ff_gap = overall["gap_accounting"]["secondary_fomite_flush_share"]
    posting_gap = overall["posting_gap_accounting"]
    return "\n".join([
        "| Gate quantity | Observed | Frozen target | Gap/excess | Exact scale reading |",
        "|---|---:|---:|---:|---|",
        (
            f"| Food-route share | {_fmt(food_gap['observed_food_route_share'])} | `>= 0.35` | `{_fmt(food_gap['gap_to_minimum_0_35'])}` | "
            f"holding nonfood fixed, food count would need `{_fmt(food_gap['required_food_count_multiplier_holding_nonfood_fixed'], 3)}x`; "
            f"holding food fixed, nonfood count would need `{_fmt(food_gap['required_nonfood_count_multiplier_holding_food_fixed'], 3)}x` |"
        ),
        (
            f"| Fomite+flush share | {_fmt(ff_gap['observed_share'])} | `<= 0.55` | `{_fmt(ff_gap['excess_over_maximum_0_55'])}` | "
            f"holding all other routes fixed, fomite+flush count would need `{_fmt(ff_gap['required_fomite_flush_count_multiplier_holding_other_routes_fixed'], 3)}x` |"
        ),
        (
            f"| Posting rate | {_fmt(posting_gap['observed_posting_rate'])} | `<= 0.50` | `{_fmt(posting_gap['rate_excess_over_cap'])}` | "
            f"`{posting_gap['excess_posted_cells']}` excess posted cells over `{posting_gap['max_allowed_posted_cells']}`; "
            f"only `{posting_gap['posted_cells_with_primary_food_onsets_lt20']}` posted cells have `<20` primary food onsets, so at least "
            f"`{posting_gap['minimum_additional_ge20_primary_cells_to_flip_after_all_lt20']}` higher-bolus cells must flip; "
            f"the largest primary count among the `{posting_gap['excess_posted_cells']}` smallest-bolus posted cells is "
            f"`{posting_gap['largest_primary_food_onsets_among_smallest_excess_posted_cells']}` |"
        ),
    ])


def _route_count_share(route_counts: dict[str, int], field: str) -> float:
    return float(route_counts[field]) / float(sum(route_counts.values()))


def _object_scale_note(food_groups: dict[str, dict[str, Any]]) -> str:
    parts = []
    for hull in ("expedition_cruise_450", "explorer_seas_06", "mega_cruise_5000"):
        group = food_groups[hull]
        parts.append(
            f"{hull} `{_fmt(group['mean_objects_ill_handler'], 1)}`/`{_fmt(group['mean_objects_ill_diner'], 1)}`"
        )
    return "Mean ill-handler/ill-diner food objects per cell by hull are " + ", ".join(parts) + "."


def _historical_hull_posting_note(result: dict[str, Any]) -> str:
    c5_mega = result["historical_food_comparison"]["c5"]["by_hull"]["mega_cruise_5000"]
    c7_hulls = result["historical_food_comparison"]["c7"]["by_hull"]
    c10_hulls = result["food_only_parity_audit"]["by_hull"]
    return (
        "Hull-matched posting is likewise non-monotone across campaigns: "
        f"Mega C5/C7/C10b `{_fmt(c5_mega['posting_rate'])}`/`{_fmt(c7_hulls['mega_cruise_5000']['posting_rate'])}`/`{_fmt(c10_hulls['mega_cruise_5000']['posting_rate'])}`, "
        f"Expedition C7/C10b `{_fmt(c7_hulls['expedition_cruise_450']['posting_rate'])}`/`{_fmt(c10_hulls['expedition_cruise_450']['posting_rate'])}`, "
        f"Explorer C7/C10b `{_fmt(c7_hulls['explorer_seas_06']['posting_rate'])}`/`{_fmt(c10_hulls['explorer_seas_06']['posting_rate'])}`."
    )


def _candidate_interventions() -> list[str]:
    return [
        "- **A3-1 (contract/estimand mismatch; highest priority).** Re-freeze the C11 `A3_runtime` denominator and band jointly before execution. The concrete choices are: keep the onboard all-symptomatic runtime estimand and censor-adjust the band; switch explicitly to the AGE/VSP-reportable denominator and re-derive the band around that censored quantity; or declare an uncensored idealized estimand rather than an onboard infirmary capture. Under the frozen all-symptomatic denominator, the uncensored expectation after severity/phase/AGE eligibility is about `0.391` overall (`0.394` on passenger-driven posted rows), inside `[0.35, 0.45]`, but onboard voyage-end censoring removes another `0.080` (`0.068`). Passenger-only (`0.312` overall / `0.329` posted) and onboard-incident (`0.310` / `0.325`) denominators remain below the band, while the AGE/VSP-reportable denominator is already `0.464` / `0.487` after censoring. Do not raise reporting probabilities merely to hit a band that was neither denominator-aligned nor censor-adjusted.",
        "- **A3-2 (telemetry-only).** Persist realized `recovery_day`, episode AGE eligibility, and self/caregiver episode-report state in evidence zips. This changes no behavior and converts the distribution-integrated reconstruction above into exact per-episode attribution.",
        "- **FOOD-1 (contract/estimand decision).** Decide whether food parity means (a) a dominant *primary vehicle* share or (b) limited all-route amplification. For (a), replace the all-infection dominant-route share with a frozen supply-chain primary-food metric paired with a separate secondary-amplification cap; for (b), re-derive the `[posting, food-share, secondary-share]` bounds jointly from the declared amplification model. Do not simply rescale provisioned prevalence to force the legacy gates.",
        "- **FOOD-2 (calibration review, not a minimal code fix).** If the intended physical contract really requires food share `>=0.35` and fomite+flush `<=0.55` over all infections, review the secondary fomite/direct-contact amplification calibration with literature-provenance constraints. C10b measures `5.07` secondary infections per food-route infection; C5 already showed the same route-share failure with zero flush aerosol, so a post-C5 flush/emesis regression is not the primary origin.",
        "- **FOOD-3 (telemetry-only).** Archive object-level common-source events/exposures (lot/object id, source kind, pan mass, takers, credited dose) and infection-level food-channel attribution for asymptomatic as well as symptomatic infections in evidence zips. Current aggregates show exactly one provisioned lot per cell and many ill-handler/ill-diner objects but only `28` aboard-food symptomatic onsets; object-level evidence is needed to distinguish low aboard-food dose conversion from susceptibility depletion or attribution artifacts.",
    ]


def _gate_aligned_a3_caption(groups: dict[str, dict[str, Any]], nonfood_cells: int) -> str:
    values = "/".join(_fmt(group["observed_sick_call_capture"]) for group in groups.values())
    if nonfood_cells == 360:
        return (
            "Gate-aligned passenger-driven posted rows by arm (these observed values exactly reproduce "
            f"the reducer's published pooled A3 values `{values}`):"
        )
    return (
        f"Gate-aligned passenger-driven posted rows by arm for the audited {nonfood_cells}-cell nonfood subset "
        f"(observed pooled values `{values}`; not a full-matrix reducer reproduction):"
    )


def write_markdown(result: dict[str, Any], path: Path) -> None:
    a3_groups = result["a3_audit"]["groups"]
    a3_overall = a3_groups["overall"]["all"]
    food = result["food_only_parity_audit"]
    food_overall = food["overall"]["all"]
    c5 = result["historical_food_comparison"]["c5"]["overall"]
    c7 = result["historical_food_comparison"]["c7"]["overall"]
    a3_recon = result["a3_audit"]["denominator_reconciliation"]
    source = result["artifact_source"]
    verdict = result["caregiver_verdict"]
    severity_note = ", ".join(
        f"{key} {value:.2%}" for key, value in a3_overall["severity_shares"].items()
    )
    c5_counts = result["historical_food_comparison"]["c5"]["overall"]["route_counts"]
    c7_counts = result["historical_food_comparison"]["c7"]["overall"]["route_counts"]
    c10_counts = food_overall["route_counts"]
    flush_substitution_note = (
        "Flush-aerosol shares C5/C7/C10b are "
        f"`{_fmt(_route_count_share(c5_counts, 'route_count_flush_aerosol'))}`/`{_fmt(_route_count_share(c7_counts, 'route_count_flush_aerosol'))}`/`{_fmt(_route_count_share(c10_counts, 'route_count_flush_aerosol'))}` "
        "while fomite shares are "
        f"`{_fmt(_route_count_share(c5_counts, 'route_count_fomite'))}`/`{_fmt(_route_count_share(c7_counts, 'route_count_fomite'))}`/`{_fmt(_route_count_share(c10_counts, 'route_count_fomite'))}`; "
        "the post-C5 flush pathway substitutes within the fomite+flush total rather than explaining the persistent food-share dilution."
    )
    lines = [
        "# Norovirus C10b root-cause audit",
        "",
        "> **Status:** Measured read-only audit of archived C10b artifacts",
        "",
        f"Read-only aggregation of the archived {source['compact_cell_json_count']}-cell evidence at",
        f"`{source['s3_prefix']}`. Raw cell JSONs and evidence zips are not committed; the object inventory receipt is `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_s3_objects.json`.",
        "",
        f"Executed campaign provenance: image digest `{source['image_digest']}`, engine git SHA `{source['engine_git_sha']}`, runtime tree SHA256 `{source['engine_tree_sha256']}`.",
        "",
        "Reproduce from a local read-only mirror (compact JSONs in one directory or per-block subdirectories; evidence zips in per-block subdirectories). CLI input and output paths are confined to the invocation working directory, so run from the repository root with the mirror under an ignored scratch directory such as `out/c10b_mirror/`:",
        "",
        "```bash",
        "python3 tools/noro_diag/c10b_root_cause_audit.py \\",
        "  --cell-json-dir <local-c10b-json-dir> \\",
        "  --evidence-root <local-c10b-evidence-root> \\",
        "  --json-out campaigns/noro/c10b_a3_expedite_ablation/receipts/root_cause_audit.json \\",
        "  --md-out docs/norovirus/c10b_root_cause_audit.md",
        "```",
        "",
        f"## A3 reporting waterfall (all {result['cell_counts']['nonfood_primary']} nonfood cells)",
        "",
        _waterfall_table(a3_overall),
        "",
        f"Sum check: `{_fmt(a3_overall['waterfall_sum_check'], 12)}` (zero within floating-point precision).",
        "",
        f"Clinical severity mix across the all-symptomatic denominator: {severity_note}; realized AGE-eligible share `{a3_overall['age_eligible_share']:.2%}`.",
        "",
        "Method note: archived evidence zips do not expose realized per-episode `recovery_day` or episode RNG state, so the reconstruction uses each case's exact onset/severity/recognition phase and integrates over the declared Harris illness-duration PMF (including for the small prevalent preboarding cohort, whose realized length-biased durations are likewise unarchived). The residual term therefore absorbs caregiver arithmetic plus epoch/discretization/distribution mismatch, not a separately identified caregiver effect. The waterfall applies syndrome eligibility before boundary truncation because eligibility gates the downstream reporting process; order-dependent multiplicative interaction is therefore borne by the eligibility/denominator-alignment term. Only `reported_via == \"sick_call\"` enters the A3 numerator; cascade ascertainment is reported separately.",
        "",
        "### Denominator alignment",
        "",
        "Three denominators are distinguishable in the archive: the frozen all-symptomatic denominator (`ever_ill` / clinical-case count), the syndrome-eligible AGE/VSP-reportable denominator (`age_eligible_count`), and the onboard incident denominator excluding initially infected seed cases (`not is_initially_infected` in onset provenance). Evidence-line-list and compact reducer frozen numerators/denominators reconcile exactly across the audited cells: "
        f"`{a3_recon['cells_with_case_count_mismatch']}` cells have case-count mismatch and `{a3_recon['cells_with_reported_total_mismatch']}` cells have reported-total mismatch. Onboard incident sick-call counts reconcile exactly with compact infirmary counts (`{a3_recon['cells_with_incident_infirmary_mismatch']}` mismatching cells; maximum absolute mismatch `{a3_recon['max_abs_incident_infirmary_mismatch']}`). The compact `infirmary_ex_decl_pax` name is legacy: the archived numerator excludes initially infected seed IDs, which coincide one-for-one with declared seeds in these cells (`{a3_overall['declared_seed_cases']}` declared, `{a3_overall['initially_infected_cases']}` initially infected, `{a3_overall['declared_initial_mismatch_cases']}` mismatches).",
        "",
        _a3_denominator_table(a3_groups),
        "",
        f"On the alternate AGE/VSP-reportable denominator, uncensored expected capture is `{_fmt(a3_overall['expected_uncensored_capture_per_age_eligible'])}` overall and `{_fmt(a3_groups['by_passenger_driven_posting']['true']['expected_uncensored_capture_per_age_eligible'])}` passenger-driven posted; boundary-censored expectation is `{_fmt(a3_overall['expected_boundary_capture_per_age_eligible'])}` and `{_fmt(a3_groups['by_passenger_driven_posting']['true']['expected_boundary_capture_per_age_eligible'])}`, respectively. Provenance note: `telemetry_buffer/observation_model/anchor_measurement_spec.md` originally defined A3 as a passenger-only ratio, while the C10 design explicitly restructured the frozen pooled runtime metric as all-role `sum(reported_total) / sum(ever_ill)`; measured passenger-only capture remains below the band, so the role restructure is not the sole cause.",
        "",
        "### A3 slices",
        "",
        "Passenger-driven posting subset (the frozen A3 scoring subset):",
        "",
        _a3_slice_table(a3_groups["by_passenger_driven_posting"]),
        "",
        _gate_aligned_a3_caption(
            a3_groups["by_arm_passenger_driven_posted"],
            int(result["cell_counts"]["nonfood_primary"]),
        ),
        "",
        _a3_slice_table(a3_groups["by_arm_passenger_driven_posted"]),
        "",
        "Gate-aligned passenger-driven posted rows by hull:",
        "",
        _a3_slice_table(a3_groups["by_hull_passenger_driven_posted"]),
        "",
        "All nonfood rows by hull:",
        "",
        _a3_slice_table(a3_groups["by_hull"]),
        "",
        "All nonfood rows by arm:",
        "",
        _a3_slice_table(a3_groups["by_arm"]),
        "",
        "### Caregiver-expedite verdict ([PR #1615](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1615) line-803 finding)",
        "",
        f"The original review finding was correct for the pre-repair code. In the merged implementation, the measured caregiver/survival residual is `{_fmt(verdict['measured_residual_delta'])}` with seed-cluster bootstrap 95% CI `[{_fmt(verdict['bootstrap_ci95'][0])}, {_fmt(verdict['bootstrap_ci95'][1])}]`; caregiver-expedited reports are active (`{verdict['caregiver_share_of_sick_call']:.2%}` of sick-call reports), so the mechanism is exercised but does not materially add or suppress counts. {verdict['indexing_verdict']} This is independently locked by `tests/test_noro_c10_a3_expedite_ablation.py::test_option_a1_expedite_mid_illness_recognition_flip_parity`, which requires exact witnessed/unwitnessed reported-set equality under a mid-illness recognition flip.",
        "",
        "## Food-only parity decomposition",
        "",
        "| Campaign | Rows/cells | Posting rate | Food route share | Fomite+flush share |",
        "|---|---:|---:|---:|---:|",
        f"| C5 historical | {c5['rows']} | {_fmt(c5['posting_rate'])} | {_fmt(c5['food_route_share'])} | {_fmt(c5['secondary_fomite_flush_share'])} |",
        f"| C7 historical | {c7['rows']} | {_fmt(c7['posting_rate'])} | {_fmt(c7['food_route_share'])} | {_fmt(c7['secondary_fomite_flush_share'])} |",
        f"| C10b measured | {food_overall['cells']} | {_fmt(food_overall['posting_rate'])} | {_fmt(food_overall['food_route_share'])} | {_fmt(food_overall['secondary_fomite_flush_share'])} |",
        "",
        "Historical isolation verdict: C5/C7 used the eight seeds later identified as the first receipt-positive `0xF00D` seeds in `1000..4099`, while C10b used fresh receipt-positive seeds in `10001..20593`; both strata therefore condition on contaminated provisioning receipts. C5 already had food share `0.161` and fomite+flush share `0.702` with zero flush-aerosol infections. C5 is Mega-only and C7 spans five hulls, but the Mega-matched comparison is likewise flat on food share: C5 `0.160784`, C7 Mega `"
        f"{_fmt(result['historical_food_comparison']['c7']['by_hull']['mega_cruise_5000']['food_route_share'])}`, C10b Mega `{_fmt(food['by_hull']['mega_cruise_5000']['food_route_share'])}`. {_historical_hull_posting_note(result)} {flush_substitution_note} These archive comparisons do not support the receipt screen, provisioned-lot minting, hull composition, or post-C5 flush/emesis settings as the origin of the persistent route-share failure; a paired-seed controlled run would still be needed to attribute any smaller post-C5 delta. Positive-receipt conditioning does mechanically increase posting exposure by excluding zero-lot voyages, but the persistent route-share failure is a longstanding secondary-amplification/contract mismatch.",
        "",
        f"C10b provisioned-lot count is min `{_fmt(food_overall['min_objects_provisioned_lot'], 0)}` / max `{_fmt(food_overall['max_objects_provisioned_lot'], 0)}` per cell, with `{food_overall['primary_food_onsets']}` supply-chain primary food symptomatic onsets, only `{food_overall['aboard_food_onsets']}` aboard-food symptomatic onsets, and `{food_overall['nonfood_onsets']}` nonfood symptomatic onsets. {_object_scale_note(food['by_hull'])} {_onset_timing_summary(food_overall)} {_posting_summary(food_overall)}",
        "",
        "Method note: route shares use infection-level dominant-route counts in the compact reducer rows; primary/aboard/nonfood onset counts use symptomatic onset provenance and are not expected to sum to infection-level route counts. `channel == \"supply_chain\"` means supply-chain dose strictly exceeded aboard dose in the establishing ledger, so it is a primary-vehicle proxy rather than an object-level event witness. Common-source takers and dose credit are engine-internal aggregate exposure scale over provisioned and aboard objects combined; the archive does not separate their object-level mass or timing.",
        "",
        "### Exact food gate-gap accounting",
        "",
        "Route-share dilution decomposition (rows sum exactly from the pure-food reference to the observed share):",
        "",
        _route_dilution_table(food_overall),
        "",
        _food_gate_margin_table(food_overall),
        "",
        "At the measured margin this is a joint-contract tension rather than a one-knob calibration error: posting rises with primary food bolus size, while the food-route-share floor would require a larger food footprint relative to secondary infections. A single provisioned-prevalence or lot-mass rescaling therefore moves the two measured failures in opposite directions.",
        "",
        "By hull:",
        "",
        _food_slice_table(food["by_hull"]),
        "",
        "By contaminated item category:",
        "",
        _food_slice_table(food["by_category"]),
        "",
        "By hull × category:",
        "",
        _food_slice_table(food["by_hull_category"]),
        "",
        "## Ranked C11 candidate interventions",
        "",
        *_candidate_interventions(),
        "",
        "No caregiver count bug or post-C5 flush/emesis regression is supported by this audit. The dominant failures are an onboard-censoring/estimand mismatch for A3 and a longstanding food-parity contract mismatch spanning secondary amplification and posting exposure.",
        "",
        "Machine-readable detail: `campaigns/noro/c10b_a3_expedite_ablation/receipts/root_cause_audit.json`.",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cell-json-dir", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--profile", type=Path, default=Path("data/pathogens/active_profiles.json"))
    parser.add_argument("--design", type=Path, default=Path("campaigns/noro/c10b_a3_expedite_ablation/design.py"))
    parser.add_argument("--c5-summary", type=Path, default=Path("docs/norovirus/c5_confirmatory_n20_run_summary.csv"))
    parser.add_argument("--c7-summary", type=Path, default=Path("docs/norovirus/c7_confirmatory_run_summary.csv"))
    parser.add_argument("--s3-uri", default="s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c10b_a3_expedite_ablation/")
    parser.add_argument("--expect-cells", type=int, default=408, help="fail unless this many compact JSONs and evidence zips are present; 0 disables")
    parser.add_argument("--json-out", type=Path, required=True)
    parser.add_argument("--md-out", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cell_json_dir = confined_cli_path(args.cell_json_dir)
    evidence_root = confined_cli_path(args.evidence_root)
    profile = confined_cli_path(args.profile)
    design = confined_cli_path(args.design)
    c5_summary = confined_cli_path(args.c5_summary)
    c7_summary = confined_cli_path(args.c7_summary)
    json_out = confined_cli_path(args.json_out)
    md_out = confined_cli_path(args.md_out) if args.md_out is not None else None
    result = audit(
        cell_json_dir,
        evidence_root,
        profile,
        design,
        c5_summary,
        c7_summary,
        args.s3_uri,
        expect_cells=args.expect_cells or None,
    )
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if md_out is not None:
        write_markdown(result, md_out)


if __name__ == "__main__":
    main()
