#!/usr/bin/env python3
"""Read-only forensic decomposition of archived Pre-C11 v3 Stage 2a artifacts.

The input is a local sync of ``s3://crusherbucket-994254241749-us-east-1-an/
campaign/noro_regime1_prec11_v3_v1/``.  This script performs no network I/O,
runs no simulations, and reads only the 74 compact JSONs plus selected
non-holdout members of their matching evidence zips.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design  # noqa: E402

from engines.sim_clock import HOURS, SimClock  # noqa: E402

_design = load_local_design()
_FORENSIC_CLOCK = SimClock(epoch_duration_hours=1.0, mode=HOURS)

BLOCKS = (
    "food_receipt_positive",
    "food_receipt_null",
    "renewal_boarding_null",
    "renewal_boarding_active",
)
EXPECTED_COUNTS = {
    "food_receipt_positive": 30,
    "food_receipt_null": 10,
    "renewal_boarding_null": 2,
    "renewal_boarding_active": 32,
}
EXPECTED_MATRIX_INDEXES = tuple(list(range(0, 30)) + list(range(50, 60)) + list(range(60, 62)) + list(range(70, 102)))
ZIP_MEMBERS = ("summary.json", "run_spec.json", "sentinel_line_list.json", "onset_provenance.json", "timeseries.json")
ROUTE_KEYS = (
    "food",
    "fomite",
    "flush_aerosol",
    "direct_contact",
    "caregiver",
    "emesis_aerosol",
    "hvac_airborne",
    "aerosol",
    "droplet",
    "environmental_source",
    "other",
)
ZONE_GROUPS = {
    "dining_buffet_mdr_specialty": {"dining_buffet", "dining_mdr", "dining_specialty"},
    "public_restroom": {"sanitary_passenger"},
    "cabins_passenger_crew": {"cabin_passenger", "cabin_crew"},
    "entertainment_corridors_recreation": {
        "public_entertainment",
        "public_atrium",
        "outdoor_recreation",
        "fitness",
    },
    "crew_mess_galley_workservice": {
        "crew_mess",
        "galley",
        "engineering",
        "bridge",
        "crew_service",
        "sanitary_crew",
    },
    "medical_clinic": {"medical_clinic", "sanitary_medical"},
}
FOOD_STRATA = tuple(str(stratum) for stratum in _design.FOOD_POSITIVE_STRATA)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def surface_cleaning_contract() -> dict[str, Any]:
    path = _CAMPAIGN_DIR.parents[2] / "crusher_labs" / "config.yaml"
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    # ADV-160 updated ship_graph.agent_classes (semantic duty_zone selectors &
    # 2.393% crew_medical share); transmission.surface_cleaning is unchanged.
    expected = "80af3a9adcfedb956c9096d9c2e443cf7266009ad633ba9c30964ca575e5c92f"
    if digest != expected:
        raise RuntimeError(f"surface-cleaning forensic config hash mismatch: {digest}")
    config = yaml.safe_load(raw.decode("utf-8"))
    cleaning = ((config.get("transmission") or {}).get("surface_cleaning") or {})
    routine = float((cleaning.get("routine") or {})["coverage"])
    outbreak_nominal = float((cleaning.get("outbreak_response") or {})["coverage"])
    upper = max(routine, outbreak_nominal)
    return {
        "config_path": "crusher_labs/config.yaml",
        "config_sha256": digest,
        "routine_cleanable_fraction": routine,
        "nominal_outbreak_coverage_fraction": outbreak_nominal,
        "outbreak_extra_fraction": round(max(0.0, outbreak_nominal - routine), 6),
        "uncleaned_refuge_fraction": round(max(0.0, 1.0 - upper), 6),
        "exact_event_assignment_possible": False,
        "reason": (
            "archived cascade telemetry records zone-level cleaning cadence/regime at infection time, "
            "not the exact source surface's cleanable/outbreak-extra/refuge compartment"
        ),
    }


def sanitary_zone_context() -> dict[str, Any]:
    rows = []
    totals: Counter[str] = Counter()
    for hull in _design.HULLS:
        platform = str(hull["platform_id"])
        path = _CAMPAIGN_DIR.parents[2] / "data" / "platforms" / platform / "spatial_layout.json"
        layout = read_json(path)
        counts: Counter[str] = Counter()
        for zone in layout.get("zones") or []:
            function = str(zone.get("zone_function") or "")
            if str(zone.get("type") or "").lower() == "sanitary" or function.startswith("sanitary"):
                counts[function or "sanitary_unclassified"] += 1
                totals[function or "sanitary_unclassified"] += 1
        rows.append({
            "platform_id": platform,
            "spatial_layout_sha256": sha256_file(path),
            "sanitary_zone_counts": dict(sorted(counts.items())),
            "sanitary_zones_total": sum(counts.values()),
        })
    return {
        "measurement_scope": "locked hull spatial-layout zone inventory; cascade telemetry records only nonzero event-attribution buckets",
        "hulls": rows,
        "fleet_zone_totals": dict(sorted(totals.items())),
        "fleet_sanitary_zones_total": sum(totals.values()),
    }


def round6(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), 6)


def ratio(num: int | float, den: int | float) -> float | None:
    return (float(num) / float(den)) if den else None


def canonical_route_name(route: str) -> str:
    return "food" if route in {"food", "common_source_food"} else route


def canonical_route_counts(counts: dict[str, Any]) -> dict[str, int]:
    out: Counter[str] = Counter()
    for route, count in (counts or {}).items():
        out[canonical_route_name(str(route))] += int(count or 0)
    return dict(sorted(out.items()))


def summary_route_evidence(cell: dict[str, Any]) -> dict[str, Any]:
    summary = (cell["summary_zip"].get("summary") or {})
    reported = summary.get("reported_cases_by_dominant_route") or {}
    return {
        "infections_by_dominant_route": canonical_route_counts(summary.get("infections_by_dominant_route") or {}),
        "reported_cases_by_dominant_route": {
            role: canonical_route_counts(reported.get(role) or {})
            for role in ("passenger", "crew")
        },
    }


def aggregate_summary_route_evidence(cells: list[dict[str, Any]]) -> dict[str, Any]:
    infections: Counter[str] = Counter()
    reported_routes: dict[str, Counter[str]] = {"passenger": Counter(), "crew": Counter()}
    for cell in cells:
        evidence = summary_route_evidence(cell)
        infections.update(evidence["infections_by_dominant_route"])
        for role in ("passenger", "crew"):
            reported_routes[role].update(evidence["reported_cases_by_dominant_route"][role])
    role_blocks = {}
    for role in ("passenger", "crew"):
        routes = dict(sorted(reported_routes[role].items()))
        role_blocks[role] = {
            "total": sum(routes.values()),
            "routes": routes,
            "route_shares_within_role": {
                route: round6(ratio(count, sum(routes.values())))
                for route, count in routes.items()
            },
        }
    return {
        "measurement_scope": "exact acquisition-route counts for archived reported true-positive cases by infected host role; source/counterpart role remains unobserved",
        "infections_by_dominant_route": dict(sorted(infections.items())),
        "reported_cases_by_role_route": role_blocks,
    }


def finite_or_infinite_float(raw: Any) -> float | None:
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        return None
    value = float(raw)
    if math.isfinite(value) or math.isinf(value):
        return value
    return None


def derived_a5_value(row: dict[str, Any]) -> float | None:
    pax_ar = row.get("pax_reported_ar")
    crew_ar = row.get("crew_reported_ar")
    if pax_ar is None or crew_ar is None:
        return None
    pax_float = float(pax_ar)
    crew_float = float(crew_ar)
    if crew_float > 0.0:
        return pax_float / crew_float
    if pax_float > 0.0:
        return math.inf
    return None


def a5_result_kind(value: float | None) -> dict[str, Any]:
    if value is None:
        return {"kind": "undefined", "value": None}
    if math.isinf(value):
        return {"kind": "positive_infinity", "value": None}
    return {"kind": "finite", "value": round6(value)}


def a5_posted_analysis(row: dict[str, Any]) -> dict[str, Any]:
    if not strict_posted(row):
        return {"kind": "undefined", "value": None}
    value = finite_or_infinite_float(row.get("a5_posted"))
    if value is None:
        value = derived_a5_value(row)
    return a5_result_kind(value)


def strict_posted(row: dict[str, Any]) -> bool:
    if not bool(row.get("vsp_posted")):
        return False
    pax_ar = row.get("pax_reported_ar")
    if pax_ar is None:
        pax_ar = ratio(int(row.get("reported_pax") or 0), int(row.get("n_pax") or 0))
    try:
        return math.isfinite(float(pax_ar)) and float(pax_ar) >= 0.03
    except (TypeError, ValueError):
        return False


def bucket_add(bucket: dict[str, dict[str, int]], key: str, total: int, day3_6: int) -> None:
    row = bucket.setdefault(key, {"total": 0, "day3_6": 0})
    row["total"] += int(total)
    row["day3_6"] += int(day3_6)


def sorted_bucket_rows(bucket: dict[str, dict[str, int]], total: int) -> list[dict[str, Any]]:
    rows = []
    for key, val in sorted(bucket.items(), key=lambda item: (-item[1]["total"], item[0])):
        rows.append({
            "key": key,
            "total": val["total"],
            "day3_6": val["day3_6"],
            "share_of_total": round6(ratio(val["total"], total)),
            "day3_6_share_within_key": round6(ratio(val["day3_6"], val["total"])),
        })
    return rows


def census_by_relative_key(census_path: Path | None) -> dict[str, dict[str, Any]]:
    if census_path is None:
        return {}
    census = read_json(census_path)
    objects = census.get("objects")
    if not isinstance(objects, list):
        raise ValueError(f"artifact census lacks an objects list: {census_path}")
    return {str(row["relative_key"]): row for row in objects}


def artifact_file_manifest(files: list[Path], artifact_root: Path) -> tuple[dict[str, dict[str, Any]], int]:
    manifest = {}
    total_bytes = 0
    for path in sorted(files):
        rel = str(path.relative_to(artifact_root))
        digest = sha256_file(path)
        size = path.stat().st_size
        manifest[rel] = {"sha256": digest, "size_bytes": size}
        total_bytes += size
    return manifest, total_bytes


def census_hash_mismatches(manifest: dict[str, dict[str, Any]], census: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    mismatches = []
    expected = set(census)
    observed = set(manifest)
    mismatches.extend({"key": key, "error": "missing"} for key in sorted(expected - observed))
    mismatches.extend({"key": key, "error": "unexpected"} for key in sorted(observed - expected))
    for key in sorted(expected & observed):
        if int(census[key]["size_bytes"]) != int(manifest[key]["size_bytes"]):
            mismatches.append({"key": key, "error": "size_mismatch"})
        elif str(census[key]["sha256"]) != str(manifest[key]["sha256"]):
            mismatches.append({"key": key, "error": "sha256_mismatch"})
    return mismatches


def combined_manifest_sha256(manifest: dict[str, dict[str, Any]]) -> str:
    combined = hashlib.sha256()
    for rel in sorted(manifest):
        combined.update(rel.encode("utf-8"))
        combined.update(b"\0")
        combined.update(manifest[rel]["sha256"].encode("ascii"))
        combined.update(b"\n")
    return combined.hexdigest()


def validate_input_hashes(files: list[Path], artifact_root: Path, census_path: Path | None) -> dict[str, Any]:
    manifest, total_bytes = artifact_file_manifest(files, artifact_root)
    census = census_by_relative_key(census_path)
    mismatches = census_hash_mismatches(manifest, census) if census else []
    if mismatches:
        raise ValueError(f"artifact census mismatch: {mismatches[:5]}")
    return {
        "object_count": len(manifest),
        "total_bytes": total_bytes,
        "combined_sha256": combined_manifest_sha256(manifest),
        "objects": manifest,
        "census_path": str(census_path) if census_path else None,
        "census_validated": bool(census),
    }


def load_zip_members(zip_path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(zip_path) as archive:
        return {name: json.loads(archive.read(name)) for name in ZIP_MEMBERS}


def load_cells(artifact_root: Path) -> tuple[list[dict[str, Any]], list[Path]]:
    cells = []
    files = []
    for block in BLOCKS:
        block_dir = artifact_root / block
        json_paths = sorted(block_dir.glob("*.json"))
        zip_paths = sorted(block_dir.glob("*.zip"))
        files.extend(json_paths)
        files.extend(zip_paths)
        if len(json_paths) != EXPECTED_COUNTS[block] or len(zip_paths) != EXPECTED_COUNTS[block]:
            raise ValueError(f"{block}: expected {EXPECTED_COUNTS[block]} json+zips, found {len(json_paths)}+{len(zip_paths)}")
        for json_path in json_paths:
            payload = read_json(json_path)
            row = payload["row"]
            zip_path = block_dir / f"{row['run_id']}.zip"
            if not zip_path.is_file():
                raise ValueError(f"missing evidence zip {zip_path}")
            members = load_zip_members(zip_path)
            cells.append({
                "block": block,
                "json_path": json_path,
                "zip_path": zip_path,
                "payload": payload,
                "cell": payload["cell"],
                "row": row,
                "diagnostics": payload.get("diagnostics") or {},
                "summary_zip": members["summary.json"],
                "run_spec": members["run_spec.json"],
                "line_list": members["sentinel_line_list.json"],
                "onset": members["onset_provenance.json"],
                "timeseries": members["timeseries.json"],
            })
    indexes = sorted(int(cell["payload"]["matrix_index"]) for cell in cells)
    if tuple(indexes) != EXPECTED_MATRIX_INDEXES:
        raise ValueError("Stage 2a matrix indexes do not match the frozen 74-cell panel")
    return cells, files


def infection_incidence_by_day(timeseries: list[dict[str, Any]]) -> dict[int, dict[str, int]]:
    rows = sorted(timeseries, key=lambda item: int(item["epoch"]))
    if not rows:
        return {}
    out: dict[int, dict[str, int]] = defaultdict(lambda: {"passenger": 0, "crew": 0})
    previous = {
        role: int(rows[0].get(f"cumulative_ever_infected_{role}") or 0)
        for role in ("passenger", "crew")
    }
    for row in rows[1:]:
        day = math.floor(int(row["epoch"]) * _FORENSIC_CLOCK.day_fraction_per_epoch)
        for role in ("passenger", "crew"):
            key = f"cumulative_ever_infected_{role}"
            current = int(row.get(key) or 0)
            out[day][role] += max(0, current - previous[role])
            previous[role] = current
    return dict(sorted(out.items()))


def incidence_band(incidence: dict[int, dict[str, int]], lo: int, hi: int) -> dict[str, int]:
    return {
        role: sum(counts.get(role, 0) for day, counts in incidence.items() if lo <= day <= hi)
        for role in ("passenger", "crew")
    }


def incidence_bands(incidence: dict[int, dict[str, int]]) -> dict[str, dict[str, int]]:
    return {
        "day0_2": incidence_band(incidence, 0, 2),
        "day3_4": incidence_band(incidence, 3, 4),
        "day5_7": incidence_band(incidence, 5, 7),
        "day3_6": incidence_band(incidence, 3, 6),
        "day7_plus": incidence_band(incidence, 7, 9999),
    }


def aggregate_infection_incidence(cells: list[dict[str, Any]]) -> dict[str, Any]:
    combined: dict[int, dict[str, int]] = defaultdict(lambda: {"passenger": 0, "crew": 0})
    for cell in cells:
        for day, counts in infection_incidence_by_day(cell["timeseries"]).items():
            for role in ("passenger", "crew"):
                combined[day][role] += int(counts.get(role, 0))
    return {
        "measurement_scope": "exact post-initial all-infection role/day marginals reconstructed from cumulative timeseries; epoch-0 initial/imported infections are excluded and no route or person-level outcome linkage exists",
        "by_day": [
            {"day": day, **combined[day]} for day in sorted(combined)
        ],
        "bands": incidence_bands(combined),
    }


def day7_plus_infections(timeseries: list[dict[str, Any]]) -> int:
    rows = sorted(timeseries, key=lambda item: int(item["epoch"]))
    if not rows:
        return 0
    day7_final_epoch = int(_FORENSIC_CLOCK.epochs_for_days(7)) - 1
    epoch167 = next((row for row in rows if int(row["epoch"]) == day7_final_epoch), None)
    if epoch167 is None:
        return 0
    return int(rows[-1].get("cumulative_ever_infected") or 0) - int(epoch167.get("cumulative_ever_infected") or 0)


def is_uncensored(case: dict[str, Any], voyage_days: float) -> bool:
    try:
        return float(case["onset_day"]) + float(case["recovery_day"]) <= voyage_days + 1e-9
    except (KeyError, TypeError, ValueError):
        return False


def role_from_clinical(case: dict[str, Any]) -> str:
    return "crew" if bool(case.get("crew")) else "passenger"


def sick_call_count(cases: list[dict[str, Any]]) -> int:
    return sum(case.get("reported_via") == "sick_call" for case in cases)


def symptomatic_role_metrics(selected: list[dict[str, Any]], voyage_days: float) -> dict[str, Any]:
    uncensored = [case for case in selected if is_uncensored(case, voyage_days)]
    censored = [case for case in selected if not is_uncensored(case, voyage_days)]
    age = [case for case in selected if case.get("episode_age_eligible") is True]
    reported_count = sick_call_count(selected)
    uncensored_reported = sick_call_count(uncensored)
    censored_reported = sick_call_count(censored)
    return {
        "ever_ill": len(selected),
        "age_eligible": len(age),
        "reported": reported_count,
        "ill_to_age_fraction": round6(ratio(len(age), len(selected))),
        "age_to_reported_fraction": round6(ratio(reported_count, len(age))),
        "ill_to_reported_fraction": round6(ratio(reported_count, len(selected))),
        "uncensored_total": len(uncensored),
        "uncensored_reported": uncensored_reported,
        "uncensored_reporting_fraction": round6(ratio(uncensored_reported, len(uncensored))),
        "right_censored_total": len(censored),
        "right_censored_reported": censored_reported,
        "right_censored_reporting_fraction": round6(ratio(censored_reported, len(censored))),
    }


def symptomatic_role_summary(cases: list[dict[str, Any]], voyage_days: float) -> dict[str, Any]:
    return {
        role: symptomatic_role_metrics(
            [case for case in cases if role_from_clinical(case) == role], voyage_days,
        )
        for role in ("passenger", "crew")
    }


def onset_role_day_rows(cases: list[dict[str, Any]], voyage_days: float) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int], dict[str, int]] = defaultdict(lambda: {
        "ill": 0,
        "age_eligible": 0,
        "reported": 0,
        "right_censored": 0,
        "right_censored_reported": 0,
    })
    for case in cases:
        role = role_from_clinical(case)
        day = math.floor(float(case["onset_day"]))
        row = grouped[(role, day)]
        reported = case.get("reported_via") == "sick_call"
        censored = not is_uncensored(case, voyage_days)
        row["ill"] += 1
        row["age_eligible"] += int(case.get("episode_age_eligible") is True)
        row["reported"] += int(reported)
        row["right_censored"] += int(censored)
        row["right_censored_reported"] += int(censored and reported)
    return [
        {"role": role, "onset_day": day, **grouped[(role, day)]}
        for role, day in sorted(grouped, key=lambda item: (item[0], item[1]))
    ]


def onset_role_band_rows(daily_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def band(day: int) -> str:
        if day < 0:
            return "preboarding"
        if day <= 2:
            return "day0_2"
        if day <= 4:
            return "day3_4"
        return "day5_7"

    grouped: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {
        "ill": 0,
        "age_eligible": 0,
        "reported": 0,
        "right_censored": 0,
        "right_censored_reported": 0,
    })
    for row in daily_rows:
        key = (str(row["role"]), band(int(row["onset_day"])))
        for field in ("ill", "age_eligible", "reported", "right_censored", "right_censored_reported"):
            grouped[key][field] += int(row[field])
    return [
        {"role": role, "onset_band": onset_band, **grouped[(role, onset_band)]}
        for role, onset_band in sorted(grouped, key=lambda item: (item[0], item[1]))
    ]


def counterfactual_food_cell(cell: dict[str, Any]) -> dict[str, Any]:
    row = cell["row"]
    cases = cell["onset"].get("cases") or []
    missing_schema = sum(
        any(key not in case for key in ("is_food", "role", "reported_via"))
        for case in cases
    )
    if missing_schema:
        raise ValueError(f"{row['run_id']}: onset provenance rows missing counterfactual schema keys")
    n_pax = int(row["n_pax"])

    def count(food: bool, role: str) -> int:
        return sum(
            case.get("reported_via") == "sick_call"
            and bool(case.get("is_food")) == food
            and str(case.get("role")) == role
            for case in cases
        )

    primary_pax = count(True, "passenger")
    primary_crew = count(True, "crew")
    secondary_pax = count(False, "passenger")
    secondary_crew = count(False, "crew")
    primary_pax_ar = primary_pax / n_pax
    secondary_pax_ar = secondary_pax / n_pax
    return {
        "run_id": row["run_id"],
        "stratum": row.get("stratum"),
        "hull_label": row["hull_label"],
        "seed": int(row["seed"]),
        "observed_vsp_posted": bool(row.get("vsp_posted")),
        "observed_strict_posted": strict_posted(row),
        "observed_reported_pax": int(row["reported_pax"]),
        "observed_reported_crew": int(row["reported_crew"]),
        "n_pax": n_pax,
        "n_crew": int(row["n_crew"]),
        "primary_reported_pax": primary_pax,
        "primary_reported_crew": primary_crew,
        "primary_reported_pax_ar": round6(primary_pax_ar),
        "primary_reported_crew_ar": round6(ratio(primary_crew, int(row["n_crew"]))),
        "primary_only_strict_posted": primary_pax_ar >= 0.03,
        "secondary_reported_pax": secondary_pax,
        "secondary_reported_crew": secondary_crew,
        "secondary_reported_pax_ar": round6(secondary_pax_ar),
        "secondary_reported_crew_ar": round6(ratio(secondary_crew, int(row["n_crew"]))),
        "secondary_only_strict_posted": secondary_pax_ar >= 0.03,
    }


def counterfactual_report_totals(counter_rows: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for role in ("pax", "crew"):
        primary = sum(int(row["primary_reported_" + role]) for row in counter_rows)
        secondary = sum(int(row["secondary_reported_" + role]) for row in counter_rows)
        total = primary + secondary
        out[role] = {
            "primary": primary,
            "secondary": secondary,
            "total": total,
            "primary_share": round6(ratio(primary, total)),
            "secondary_share": round6(ratio(secondary, total)),
        }
    return out


def food_panel_metric_map(cells: list[dict[str, Any]], metric_by_run_id: dict[str, float]) -> dict[tuple[str, int], dict[str, float]]:
    by_seed_hull: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)
    for cell in cells:
        row = cell["row"]
        cohort = str(row.get("cohort_type"))
        if cohort not in ("food_only_receipt_conditioned", "food_only_receipt_null"):
            continue
        key = (str(row.get("stratum") or "null"), int(row["seed"]))
        if row["run_id"] in metric_by_run_id:
            by_seed_hull[key][str(row["hull_label"])] = float(metric_by_run_id[row["run_id"]])
    return by_seed_hull


def stratum_panel_values(
    stratum: str,
    by_seed_hull: dict[tuple[str, int], dict[str, float]],
    hulls: set[str],
) -> tuple[list[float], list[int]]:
    panel_values = []
    incomplete_seeds = []
    for (seed_stratum, seed), hull_map in sorted(by_seed_hull.items()):
        if seed_stratum != stratum:
            continue
        if set(hull_map) == hulls:
            panel_values.append(sum(hull_map[hull] for hull in sorted(hulls)) / len(hulls))
        else:
            incomplete_seeds.append(seed)
    return panel_values, incomplete_seeds


def complete_stratum_panels(
    by_seed_hull: dict[tuple[str, int], dict[str, float]],
    hulls: set[str],
) -> tuple[dict[str, float], dict[str, int], dict[str, list[int]]]:
    stratum_means: dict[str, float] = {}
    replicate_counts: dict[str, int] = {}
    incomplete_panels: dict[str, list[int]] = {}
    for stratum in (*FOOD_STRATA, "null"):
        panel_values, incomplete_seeds = stratum_panel_values(stratum, by_seed_hull, hulls)
        replicate_counts[stratum] = len(panel_values)
        stratum_means[stratum] = sum(panel_values) / len(panel_values) if panel_values else 0.0
        if incomplete_seeds:
            incomplete_panels[stratum] = incomplete_seeds
    return stratum_means, replicate_counts, incomplete_panels


def fleet_panel_unconditional(cells: list[dict[str, Any]], metric_by_run_id: dict[str, float]) -> dict[str, Any]:
    probs = {
        str(key): float(value)
        for key, value in _design.SEED_BANK["pooled"]["analytic_stratum_probabilities"].items()
    }
    hulls = {str(h["hull_label"]) for h in _design.HULLS}
    by_seed_hull = food_panel_metric_map(cells, metric_by_run_id)
    stratum_means, replicate_counts, incomplete_panels = complete_stratum_panels(by_seed_hull, hulls)
    unconditional = sum(probs.get(stratum, 0.0) * stratum_means.get(stratum, 0.0) for stratum in probs)
    positive_mass = sum(probs.get(stratum, 0.0) for stratum in FOOD_STRATA)
    positive_weighted = sum(
        probs.get(stratum, 0.0) * stratum_means.get(stratum, 0.0) for stratum in FOOD_STRATA
    ) / positive_mass
    return {
        "unconditional_mean": round6(unconditional),
        "positive_conditional_stratum_weighted": round6(positive_weighted),
        "positive_receipt_probability_mass": positive_mass,
        "stratum_probabilities": probs,
        "stratum_conditional_means": stratum_means,
        "replicate_counts_complete_5_hull_seed_panels": replicate_counts,
        "incomplete_seed_panels": incomplete_panels,
    }


def zone_group_for(zone_name: str, spatial_hub: str) -> str:
    lowered = zone_name.lower()
    for group, members in ZONE_GROUPS.items():
        if spatial_hub in members:
            return group
    if any(token in lowered for token in ("restroom", "toilet", "bathroom", "washroom", "sanitary", "public head")):
        return "public_restroom"
    return "unmapped"


def empty_cascade_accumulator() -> dict[str, Any]:
    return {
        "totals": Counter(),
        "zone_class": {},
        "hubs": {},
        "zones": {},
        "cadence": {},
        "disinfection": {},
        "pathways": {},
        "hub_group_totals": {group: {"total": 0, "day3_6": 0} for group in ZONE_GROUPS},
        "sanitary_events": 0,
    }


def accumulate_cascade_totals(acc: dict[str, Any], tel: dict[str, Any]) -> None:
    for key in (
        "total_secondary_events",
        "day3_6_secondary_events",
        "total_fomite_flush_events",
        "day3_6_fomite_flush_events",
    ):
        acc["totals"][key] += int(tel.get(key) or 0)


def accumulate_cascade_hub_rows(acc: dict[str, Any], tel: dict[str, Any]) -> None:
    for hub, val in (tel.get("by_spatial_hub") or {}).items():
        total = int(val.get("total") or 0)
        day3_6 = int(val.get("day3_6") or 0)
        bucket_add(acc["hubs"], hub, total, day3_6)
        bucket_add(acc["zone_class"], str(val.get("fomite_zone_class")), total, day3_6)


def accumulate_cascade_zone_rows(acc: dict[str, Any], tel: dict[str, Any]) -> None:
    for zone, val in (tel.get("by_zone") or {}).items():
        total = int(val.get("total") or 0)
        day3_6 = int(val.get("day3_6") or 0)
        bucket_add(acc["zones"], zone, total, day3_6)
        spatial_hub = str(val.get("spatial_hub") or "")
        if spatial_hub.startswith("sanitary"):
            acc["sanitary_events"] += total
        bucket_add(acc["hub_group_totals"], zone_group_for(zone, spatial_hub), total, day3_6)


def accumulate_cascade_dimension_rows(acc: dict[str, Any], tel: dict[str, Any]) -> None:
    dimensions = (
        ("by_cleaning_cadence", "cadence"),
        ("by_outbreak_disinfection_state", "disinfection"),
        ("by_pathway_family", "pathways"),
    )
    for telemetry_key, accumulator_key in dimensions:
        for key, val in (tel.get(telemetry_key) or {}).items():
            bucket_add(acc[accumulator_key], key, int(val.get("total") or 0), int(val.get("day3_6") or 0))


def accumulate_food_cascade_cell(acc: dict[str, Any], cell: dict[str, Any]) -> None:
    tel = cell["diagnostics"].get("secondary_fomite_cascade_telemetry") or {}
    accumulate_cascade_totals(acc, tel)
    accumulate_cascade_hub_rows(acc, tel)
    accumulate_cascade_zone_rows(acc, tel)
    accumulate_cascade_dimension_rows(acc, tel)


def outbreak_regime_event_total(disinfection: dict[str, dict[str, int]]) -> int:
    return sum(
        int(val["total"])
        for key, val in disinfection.items()
        if key.startswith("outbreak:")
    )


def cascade_result_from_accumulator(acc: dict[str, Any], food_cells: list[dict[str, Any]]) -> dict[str, Any]:
    totals = acc["totals"]
    total_fomite = int(totals["total_fomite_flush_events"])
    outbreak_events = outbreak_regime_event_total(acc["disinfection"])
    day7_plus_upper = sum(day7_plus_infections(cell["timeseries"]) for cell in food_cells)
    non_day3_6 = total_fomite - int(totals["day3_6_fomite_flush_events"])
    zones_rows = sorted_bucket_rows(acc["zones"], total_fomite)
    return {
        **{key: int(totals[key]) for key in (
            "total_secondary_events",
            "day3_6_secondary_events",
            "total_fomite_flush_events",
            "day3_6_fomite_flush_events",
        )},
        "fomite_day3_6_share": round6(ratio(totals["day3_6_fomite_flush_events"], total_fomite)),
        "not_day3_6_events_including_day7_plus": non_day3_6,
        "day7_plus_all_route_infections_upper_bound": day7_plus_upper,
        "day0_2_events_bounds": [max(0, non_day3_6 - day7_plus_upper), non_day3_6],
        "by_zone_class": sorted_bucket_rows(acc["zone_class"], total_fomite),
        "public_passenger_sanitary_zone_events": int(acc["hub_group_totals"].get("public_restroom", {}).get("total", 0)),
        "sanitary_zone_events_all_roles": int(acc["sanitary_events"]),
        "sanitary_zone_context": sanitary_zone_context(),
        "by_analysis_zone_group": sorted_bucket_rows(acc["hub_group_totals"], total_fomite),
        "outbreak_regime_events": outbreak_events,
        "outbreak_regime_share": round6(ratio(outbreak_events, total_fomite)),
        "adv148_surface_compartments": surface_cleaning_contract(),
        "by_outbreak_disinfection_state": sorted_bucket_rows(acc["disinfection"], total_fomite),
        "by_cleaning_cadence": sorted_bucket_rows(acc["cadence"], total_fomite),
        "by_pathway_family": sorted_bucket_rows(acc["pathways"], int(totals["total_secondary_events"])),
        "by_spatial_hub": sorted_bucket_rows(acc["hubs"], total_fomite),
        "by_zone": zones_rows,
        "top_zones": zones_rows[:25],
    }


def aggregate_food_cascade(food_cells: list[dict[str, Any]]) -> dict[str, Any]:
    acc = empty_cascade_accumulator()
    for cell in food_cells:
        accumulate_food_cascade_cell(acc, cell)
    return cascade_result_from_accumulator(acc, food_cells)


def symptomatic_food_role_decomposition(food_cells: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[tuple[str, str, str], int] = Counter()
    for cell in food_cells:
        for case in cell["onset"].get("cases") or []:
            if bool(case.get("is_food")):
                continue
            route = str(case.get("dominant_route"))
            role = str(case.get("role"))
            band = "day3_6" if 3 <= int(case.get("onset_day")) <= 6 else "day0_2_or_day7_residual"
            counts[(role, route, band)] += 1
            counts[(role, route, "all_days")] += 1
    rows = []
    for (role, route, band), count in sorted(counts.items()):
        rows.append({"role": role, "route": route, "day_band": band, "symptomatic_onsets": count})
    fomite_total = sum(row["symptomatic_onsets"] for row in rows if row["route"] == "fomite" and row["day_band"] == "all_days")
    return {
        "measurement_scope": "symptomatic onset subset only; archived cascade telemetry does not record susceptible role for every infection event",
        "fomite_symptomatic_onsets_total": fomite_total,
        "rows": rows,
    }


def conditional_posting_summary(counter_rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    by_hull: dict[str, dict[str, int]] = defaultdict(lambda: {"cells": 0, "posted": 0})
    for row in counter_rows:
        hull = str(row["hull_label"])
        by_hull[hull]["cells"] += 1
        by_hull[hull]["posted"] += int(bool(row[key]))
    rates = {
        hull: round6(ratio(counts["posted"], counts["cells"]))
        for hull, counts in sorted(by_hull.items())
    }
    total = len(counter_rows)
    posted = sum(bool(row[key]) for row in counter_rows)
    return {
        "posted_cells": posted,
        "cells": total,
        "unweighted_conditional_rate": round6(ratio(posted, total)),
        "per_hull_conditional_rates": rates,
        "max_hull_conditional_rate": max((value for value in rates.values() if value is not None), default=None),
    }


def counterfactual_crew_only_leaks(counter_rows: list[dict[str, Any]], scenario: str) -> int:
    if scenario == "observed":
        return sum(
            bool(row["observed_vsp_posted"]) and not bool(row["observed_strict_posted"])
            for row in counter_rows
        )
    prefix = "primary" if scenario == "primary_only" else "secondary"
    return sum(
        (not bool(row[f"{prefix}_only_strict_posted"]))
        and ratio(int(row[f"{prefix}_reported_crew"]), int(row["n_crew"])) >= 0.03
        for row in counter_rows
    )


def positive_food_probabilities() -> dict[str, float]:
    return {
        str(key): float(value)
        for key, value in _design.SEED_BANK["pooled"]["analytic_stratum_probabilities"].items()
        if str(key) != "null"
    }


def weighted_conditional_posting(counter_rows: list[dict[str, Any]], key: str) -> float | None:
    probs = positive_food_probabilities()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in counter_rows:
        stratum = str(row.get("stratum") or "")
        if stratum in probs:
            grouped.setdefault(stratum, []).append(row)
    if any(not grouped.get(stratum) for stratum in probs):
        return None
    weighted_posts = 0.0
    for stratum, prob in probs.items():
        rows = grouped[stratum]
        weighted_posts += prob * sum(1.0 for row in rows if bool(row[key])) / len(rows)
    return weighted_posts / sum(probs.values())


def food_cells_by_positive_stratum(food_cells: list[dict[str, Any]], probs: dict[str, float]) -> dict[str, list[dict[str, Any]]] | None:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for cell in food_cells:
        stratum = str(cell["row"].get("stratum") or "")
        if stratum in probs:
            grouped.setdefault(stratum, []).append(cell)
    if any(not grouped.get(stratum) for stratum in probs):
        return None
    return grouped


def weighted_food_timing_sums(grouped: dict[str, list[dict[str, Any]]], probs: dict[str, float]) -> tuple[float, float, float]:
    weighted_primary = 0.0
    weighted_day0_2 = 0.0
    weighted_secondary = 0.0
    for stratum, prob in probs.items():
        rows = [cell["row"] for cell in grouped[stratum]]
        count = len(rows)
        weighted_primary += prob * sum(int(row["food3_primary_food_onsets"]) for row in rows) / count
        weighted_day0_2 += prob * sum(int(row["food3_day0_2_food_onsets"]) for row in rows) / count
        weighted_secondary += prob * sum(int(row["food3_secondary_nonfood_onsets"]) for row in rows) / count
    return weighted_primary, weighted_day0_2, weighted_secondary


def weighted_food_timing_metrics(food_cells: list[dict[str, Any]]) -> dict[str, float | None]:
    probs = positive_food_probabilities()
    grouped = food_cells_by_positive_stratum(food_cells, probs)
    if grouped is None:
        return {"day0_2_food_share": None, "secondary_per_primary_ratio": None}
    weighted_primary, weighted_day0_2, weighted_secondary = weighted_food_timing_sums(grouped, probs)
    return {
        "day0_2_food_share": ratio(weighted_day0_2, weighted_primary),
        "secondary_per_primary_ratio": ratio(weighted_secondary, weighted_primary),
    }


def food_gate_comparison(
    summary: dict[str, Any],
    weighted_conditional: float | None,
    unconditional: dict[str, Any],
    positive_mass: float,
    *,
    crew_only_leaks: int,
    primary_day0_2_food_share: float | None,
    food_route_share: float,
    secondary_fomite_flush_share: float,
    food_block_complete: bool,
    food_cells_full_length: bool,
    age_ineligible_total: int,
    cumulative_hvac_total: int,
    route_parity_exact: bool,
) -> dict[str, Any]:
    unconditional_ceiling = min(0.01, positive_mass * 0.5)
    conditional = summary["unweighted_conditional_rate"]
    max_hull = summary["max_hull_conditional_rate"]
    uncond = unconditional["unconditional_mean"]
    checks = {
        "positive_rows_present": int(summary["cells"]) > 0,
        "food_block_complete": food_block_complete,
        "food_cells_full_length": food_cells_full_length,
        "crew_only_leaks_zero": crew_only_leaks == 0,
        "primary_day0_2_share_ge_floor": primary_day0_2_food_share is not None and primary_day0_2_food_share >= 0.65,
        "conditional_posting_le_ceiling": (
            conditional is not None and conditional <= 0.5
            and weighted_conditional is not None and weighted_conditional <= 0.5
        ),
        "max_hull_conditional_posting_le_ceiling": max_hull is not None and max_hull <= 0.625,
        "unconditional_posting_le_ceiling": uncond is not None and uncond <= unconditional_ceiling,
        "food_route_share_ge_floor": food_route_share >= 0.35,
        "secondary_fomite_flush_share_le_ceiling": secondary_fomite_flush_share <= 0.55,
        "age_ineligible_zero": age_ineligible_total == 0,
        "cumulative_hvac_zero": cumulative_hvac_total == 0,
        "route_accounting_parity_exact": route_parity_exact,
    }
    return {
        "conditional_posting_rate": conditional,
        "conditional_posting_rate_stratum_weighted": round6(weighted_conditional),
        "max_hull_conditional_posting_rate": max_hull,
        "unconditional_posting_mean": uncond,
        "effective_unconditional_posting_ceiling": round6(unconditional_ceiling),
        "effective_unconditional_ceiling": round6(unconditional_ceiling),
        "primary_day0_2_food_share": round6(primary_day0_2_food_share),
        "food_route_share": round6(food_route_share),
        "secondary_fomite_flush_share": round6(secondary_fomite_flush_share),
        "crew_only_leaks": crew_only_leaks,
        "checks": checks,
        "pass": all(checks.values()),
        "joint_food1_option_a_pass": all(checks.values()),
        "thresholds": {
            "min_day0_2_primary_food_share": 0.65,
            "max_conditional_posting_rate": 0.5,
            "max_hull_conditional_posting_rate": 0.625,
            "max_unconditional_posting_rate_cap": 0.01,
            "max_unconditional_posting_rate_effective": round6(unconditional_ceiling),
            "min_food_route_share": 0.35,
            "max_secondary_fomite_flush_share": 0.55,
            "max_crew_only_leaks": 0,
        },
    }


def canonical_food_contract_validation(observed: dict[str, Any]) -> dict[str, Any]:
    path = _CAMPAIGN_DIR / "receipts" / "stage2a_reduction" / "regime1_prec11_v3_v1_evaluation.json"
    reference = read_json(path)["evaluation"]["food_option_a"]["option_a_contract"]
    metric_pairs = {
        "conditional_posting_rate": "conditional_posting_rate",
        "conditional_posting_rate_stratum_weighted": "conditional_posting_rate_stratum_weighted",
        "max_hull_conditional_posting_rate": "max_hull_conditional_posting_rate",
        "unconditional_posting_mean": "unconditional_posting_mean",
        "effective_unconditional_posting_ceiling": "effective_unconditional_posting_ceiling",
        "primary_day0_2_food_share": "day0_2_food_share",
        "food_route_share": "food_route_share",
        "secondary_fomite_flush_share": "secondary_fomite_flush_share",
    }
    deltas = {}
    for ours_key, reference_key in metric_pairs.items():
        ours = observed.get(ours_key)
        ref = reference.get(reference_key)
        if ours is None or ref is None:
            deltas[ours_key] = 0.0 if ours == ref else "incomparable"
        else:
            deltas[ours_key] = abs(float(ours) - float(ref))
    return {
        "reference_path": "campaigns/noro/regime1_prec11_v3_v1/receipts/stage2a_reduction/regime1_prec11_v3_v1_evaluation.json",
        "numeric_abs_deltas_after_round6": deltas,
        "all_numeric_within_1e-6": all(isinstance(value, (int, float)) and value <= 1e-6 for value in deltas.values()),
        "checks_exact": observed["checks"] == reference["checks"],
        "pass_exact": bool(observed["pass"]) == bool(reference["pass"]),
        "crew_only_leaks_exact": int(observed["crew_only_leaks"]) == int(reference["crew_only_leaks"]),
    }


def food_cohort_partition(cells: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    food_cells = [cell for cell in cells if str(cell["cell"].get("cohort_type")) == "food_only_receipt_conditioned"]
    null_cells = [cell for cell in cells if str(cell["cell"].get("cohort_type")) == "food_only_receipt_null"]
    return food_cells, null_cells


def food_route_accounting(food_cells: list[dict[str, Any]]) -> dict[str, Any]:
    route_totals = {
        key: sum(int(cell["row"].get(f"route_count_{key}") or 0) for cell in food_cells)
        for key in ROUTE_KEYS
    }
    archived_summary_routes = aggregate_summary_route_evidence(food_cells)
    compact_minus_summary_routes = {
        key: route_totals[key] - int(archived_summary_routes["infections_by_dominant_route"].get(key, 0))
        for key in ROUTE_KEYS
    }
    return {
        "route_totals": route_totals,
        "route_total": sum(route_totals.values()),
        "archived_summary_routes": archived_summary_routes,
        "compact_minus_summary_routes": compact_minus_summary_routes,
    }


def binary_metric(posted: bool) -> float:
    return 1.0 if posted else 0.0


def counterfactual_metric_maps(counter_rows: list[dict[str, Any]], null_cells: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    metric_maps = {
        "observed": {
            row["run_id"]: binary_metric(bool(row["observed_strict_posted"]))
            for row in counter_rows
        },
        "primary_only": {
            row["run_id"]: binary_metric(bool(row["primary_only_strict_posted"]))
            for row in counter_rows
        },
        "secondary_only": {
            row["run_id"]: binary_metric(bool(row["secondary_only_strict_posted"]))
            for row in counter_rows
        },
    }
    for cell in null_cells:
        run_id = cell["row"]["run_id"]
        metric_maps["observed"][run_id] = binary_metric(strict_posted(cell["row"]))
        metric_maps["primary_only"][run_id] = 0.0
        metric_maps["secondary_only"][run_id] = 0.0
    return metric_maps


def food_route_share_scenarios(route_totals: dict[str, int]) -> dict[str, tuple[float | None, float | None]]:
    route_total = sum(route_totals.values())
    food_plus_flush = route_totals["fomite"] + route_totals["flush_aerosol"]
    nonfood_route_total = route_total - route_totals["food"]
    return {
        "observed": (ratio(route_totals["food"], route_total), ratio(food_plus_flush, route_total)),
        "primary_only": (1.0, 0.0),
        "secondary_only": (0.0, ratio(food_plus_flush, nonfood_route_total)),
    }


def food_contract_integrity_inputs(food_cells: list[dict[str, Any]], null_cells: list[dict[str, Any]]) -> dict[str, Any]:
    all_food_panel_cells = food_cells + null_cells
    return {
        "food_block_complete": len(food_cells) == 30 and len(null_cells) == 10,
        "food_cells_full_length": all(
            len(cell["timeseries"]) == int(cell["row"]["num_epochs"])
            for cell in all_food_panel_cells
        ),
        "age_ineligible_total": sum(int(cell["row"].get("age_ineligible_reported_count") or 0) for cell in food_cells),
        "cumulative_hvac_total": sum(int(cell["row"].get("route_count_hvac_airborne") or 0) for cell in food_cells),
        "route_parity_exact": all(
            bool(cell["row"].get("route_parity_ok")) and int(cell["row"].get("route_parity_dropped_events") or 0) == 0
            for cell in all_food_panel_cells
        ),
    }


def build_food_analysis_inputs(cells: list[dict[str, Any]]) -> dict[str, Any]:
    food_cells, null_cells = food_cohort_partition(cells)
    all_food_panel_cells = food_cells + null_cells
    route_accounting = food_route_accounting(food_cells)
    counter_rows = [counterfactual_food_cell(cell) for cell in food_cells]
    metric_maps = counterfactual_metric_maps(counter_rows, null_cells)
    unconditional = {
        scenario: fleet_panel_unconditional(all_food_panel_cells, metric_maps[scenario])
        for scenario in ("observed", "primary_only", "secondary_only")
    }
    posting_keys = {
        "observed": "observed_strict_posted",
        "primary_only": "primary_only_strict_posted",
        "secondary_only": "secondary_only_strict_posted",
    }
    return {
        **route_accounting,
        "food_cells": food_cells,
        "null_cells": null_cells,
        "all_food_panel_cells": all_food_panel_cells,
        "counter_rows": counter_rows,
        "unconditional": unconditional,
        "posting_summaries": {
            scenario: conditional_posting_summary(counter_rows, posting_keys[scenario])
            for scenario in ("observed", "primary_only", "secondary_only")
        },
        "posting_keys": posting_keys,
        "positive_mass": float(unconditional["observed"]["positive_receipt_probability_mass"]),
        "timing": weighted_food_timing_metrics(food_cells),
        "route_share_by_scenario": food_route_share_scenarios(route_accounting["route_totals"]),
        "contract_integrity": food_contract_integrity_inputs(food_cells, null_cells),
    }


def food_gate_for_scenario(scenario: str, inputs: dict[str, Any]) -> dict[str, Any]:
    food_route_share, secondary_fomite_flush_share = inputs["route_share_by_scenario"][scenario]
    primary_share = inputs["timing"]["day0_2_food_share"]
    if scenario == "secondary_only":
        primary_share = None
    return food_gate_comparison(
        inputs["posting_summaries"][scenario],
        weighted_conditional_posting(inputs["counter_rows"], inputs["posting_keys"][scenario]),
        inputs["unconditional"][scenario],
        inputs["positive_mass"],
        crew_only_leaks=counterfactual_crew_only_leaks(inputs["counter_rows"], scenario),
        primary_day0_2_food_share=primary_share,
        food_route_share=food_route_share,
        secondary_fomite_flush_share=secondary_fomite_flush_share,
        **inputs["contract_integrity"],
    )


def food_gate_comparisons(inputs: dict[str, Any]) -> dict[str, Any]:
    return {
        scenario: food_gate_for_scenario(scenario, inputs)
        for scenario in ("observed", "primary_only", "secondary_only")
    }


def sum_row_metric(cells: list[dict[str, Any]], key: str) -> int:
    return sum(int(cell["row"].get(key) or 0) for cell in cells)


def food_stratum_route_metrics(selected: list[dict[str, Any]]) -> dict[str, Any]:
    fomite = [int(cell["diagnostics"]["secondary_fomite_cascade_telemetry"]["total_fomite_flush_events"]) for cell in selected]
    day36 = [int(cell["diagnostics"]["secondary_fomite_cascade_telemetry"]["day3_6_fomite_flush_events"]) for cell in selected]
    stratum_route_total = sum(
        sum(int(cell["row"].get(f"route_count_{key}") or 0) for key in ROUTE_KEYS)
        for cell in selected
    )
    return {
        "fomite": fomite,
        "day36": day36,
        "stratum_route_total": stratum_route_total,
        "stratum_food_route_total": sum_row_metric(selected, "route_count_food"),
    }


def food_per_stratum_row(stratum: str, selected: list[dict[str, Any]], counter_selected: list[dict[str, Any]]) -> dict[str, Any]:
    metrics = food_stratum_route_metrics(selected)
    fomite = metrics["fomite"]
    day36 = metrics["day36"]
    primary_total = sum_row_metric(selected, "food3_primary_food_onsets")
    secondary_total = sum_row_metric(selected, "food3_secondary_nonfood_onsets")
    return {
        "stratum": stratum,
        "cells": len(selected),
        "servings_served_median": statistics.median(int(cell["row"]["food3_servings_served"]) for cell in selected),
        "food_route_infections_total": metrics["stratum_food_route_total"],
        "food_route_infections_median": statistics.median(int(cell["row"].get("route_count_food") or 0) for cell in selected),
        "primary_food_onsets_total": primary_total,
        "primary_food_onsets_median": statistics.median(int(cell["row"]["food3_primary_food_onsets"]) for cell in selected),
        "secondary_nonfood_onsets_total": secondary_total,
        "secondary_nonfood_onsets_median": statistics.median(int(cell["row"]["food3_secondary_nonfood_onsets"]) for cell in selected),
        "secondary_onsets_per_primary_onset_total": round6(ratio(secondary_total, primary_total)),
        "fomite_share_of_all_routes": round6(ratio(sum(fomite), metrics["stratum_route_total"])),
        "fomite_share_of_nonfood_routes": round6(ratio(sum(fomite), metrics["stratum_route_total"] - metrics["stratum_food_route_total"])),
        "fomite_flush_events_total": sum(fomite),
        "fomite_flush_events_median": statistics.median(fomite),
        "day3_6_fomite_flush_events_total": sum(day36),
        "day3_6_fomite_flush_share": round6(ratio(sum(day36), sum(fomite))),
        "food_handler_infections_total": sum_row_metric(selected, "food_handler_infections"),
        "observed_strict_posted_cells": sum(row["observed_strict_posted"] for row in counter_selected),
        "primary_only_strict_posted_cells": sum(row["primary_only_strict_posted"] for row in counter_selected),
        "secondary_only_strict_posted_cells": sum(row["secondary_only_strict_posted"] for row in counter_selected),
    }


def food_per_stratum_rows(food_cells: list[dict[str, Any]], counter_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        food_per_stratum_row(
            stratum,
            [cell for cell in food_cells if str(cell["row"].get("stratum")) == stratum],
            [row for row in counter_rows if row["stratum"] == stratum],
        )
        for stratum in FOOD_STRATA
    ]


def report_reconciliation_mismatches(counter_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mismatches = []
    for row in counter_rows:
        for role in ("pax", "crew"):
            observed = int(row["observed_reported_" + role])
            counterfactual_sum = int(row["primary_reported_" + role]) + int(row["secondary_reported_" + role])
            if observed != counterfactual_sum:
                mismatches.append({
                    "run_id": row["run_id"],
                    "role": role,
                    "observed": observed,
                    "counterfactual_sum": counterfactual_sum,
                })
    return mismatches


def primary_food_onset_timing(food_cells: list[dict[str, Any]]) -> dict[str, Any]:
    primary_total = sum_row_metric(food_cells, "food3_primary_food_onsets")
    day0_2_total = sum_row_metric(food_cells, "food3_day0_2_food_onsets")
    return {
        "primary_food_onsets_total": primary_total,
        "day0_2_primary_food_onsets": day0_2_total,
        "day0_2_share_of_primary_food_onsets": round6(ratio(day0_2_total, primary_total)),
    }


def receipt_exposure_design(food_cells: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "dose_adjustment_values": sorted({float(cell["row"]["dose_adjustment"]) for cell in food_cells}),
        "lots_minted_values": sorted({int(cell["row"]["food3_lots_minted"]) for cell in food_cells}),
        "servings_served_total": sum_row_metric(food_cells, "food3_servings_served"),
    }


def compact_route_accounting_validation(inputs: dict[str, Any]) -> dict[str, Any]:
    differences = inputs["compact_minus_summary_routes"]
    return {
        "compact_minus_archived_summary_infection_routes": {
            key: value for key, value in differences.items() if value != 0
        },
        "exact_parity": all(value == 0 for value in differences.values()),
    }


def observed_reported_count_reconciliation(counter_rows: list[dict[str, Any]], mismatches: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "cells_exact": len(counter_rows) - len({row["run_id"] for row in mismatches}),
        "cell_count": len(counter_rows),
        "role_mismatches": mismatches,
        "exact": not mismatches,
    }


def secondary_only_route_shares(inputs: dict[str, Any]) -> dict[str, Any]:
    nonfood_total = inputs["route_total"] - inputs["route_totals"]["food"]
    return {
        key: round6(ratio(inputs["route_totals"][key], nonfood_total))
        for key in ROUTE_KEYS if key != "food"
    }


def food_counterfactual_output(
    inputs: dict[str, Any],
    gate_comparisons: dict[str, Any],
    mismatches: list[dict[str, Any]],
) -> dict[str, Any]:
    counter_rows = inputs["counter_rows"]
    return {
        "definition": (
            "within-case deletion arithmetic using archived onset/report outcomes; "
            "primary food means onset provenance rows flagged is_food (common-source exposure plus rare food-attributed handler cases); "
            "not a resimulation and not independent of realized outbreak-response dynamics; "
            "because outbreak response can increase reporting, the primary-only posting row is an upper-bound accounting counterfactual"
        ),
        "conditional_posting": inputs["posting_summaries"],
        "gate_comparisons": gate_comparisons,
        "canonical_observed_contract_validation": canonical_food_contract_validation(gate_comparisons["observed"]),
        "reported_true_case_deletion_totals": counterfactual_report_totals(counter_rows),
        "observed_reported_count_reconciliation": observed_reported_count_reconciliation(counter_rows, mismatches),
        "observed_strict_posted_cells": sum(row["observed_strict_posted"] for row in counter_rows),
        "primary_only_strict_posted_cells": sum(row["primary_only_strict_posted"] for row in counter_rows),
        "secondary_only_strict_posted_cells": sum(row["secondary_only_strict_posted"] for row in counter_rows),
        "observed_unconditional_posting": inputs["unconditional"]["observed"],
        "primary_only_unconditional_posting": inputs["unconditional"]["primary_only"],
        "secondary_only_unconditional_posting": inputs["unconditional"]["secondary_only"],
        "primary_only_route_shares_arithmetic": {"food": 1.0, "all_nonfood_routes": 0.0},
        "secondary_only_route_shares_arithmetic": secondary_only_route_shares(inputs),
        "cell_rows": counter_rows,
    }


def food_analysis_output(
    inputs: dict[str, Any],
    per_stratum: list[dict[str, Any]],
    gate_comparisons: dict[str, Any],
    mismatches: list[dict[str, Any]],
) -> dict[str, Any]:
    food_cells = inputs["food_cells"]
    route_totals = inputs["route_totals"]
    route_total = inputs["route_total"]
    return {
        "cell_count": len(food_cells),
        "primary_food_onset_timing": primary_food_onset_timing(food_cells),
        "receipt_exposure_design": receipt_exposure_design(food_cells),
        "route_totals": route_totals,
        "route_total": route_total,
        "observed_route_shares": {
            key: round6(ratio(route_totals[key], route_total)) for key in ROUTE_KEYS
        },
        "observed_nonfood_route_shares": {
            key: round6(ratio(route_totals[key], route_total - route_totals["food"])) for key in ROUTE_KEYS if key != "food"
        },
        "archived_summary_route_evidence": inputs["archived_summary_routes"],
        "compact_route_accounting_validation": compact_route_accounting_validation(inputs),
        "cascade": aggregate_food_cascade(food_cells),
        "host_role_infection_incidence_marginal": aggregate_infection_incidence(food_cells),
        "host_role_symptomatic_onset_subset": symptomatic_food_role_decomposition(food_cells),
        "per_stratum": per_stratum,
        "counterfactuals": food_counterfactual_output(inputs, gate_comparisons, mismatches),
    }


def analyze_food(cells: list[dict[str, Any]]) -> dict[str, Any]:
    inputs = build_food_analysis_inputs(cells)
    gate_comparisons = food_gate_comparisons(inputs)
    mismatches = report_reconciliation_mismatches(inputs["counter_rows"])
    per_stratum = food_per_stratum_rows(inputs["food_cells"], inputs["counter_rows"])
    return food_analysis_output(inputs, per_stratum, gate_comparisons, mismatches)


def hub_totals(tel: dict[str, Any], names: set[str]) -> int:
    return sum(int(val.get("total") or 0) for key, val in (tel.get("by_spatial_hub") or {}).items() if key in names)


def renewal_cell_analysis(cell: dict[str, Any]) -> dict[str, Any]:
    row = cell["row"]
    diag = cell["diagnostics"]
    voyage_days = float(row["num_epochs"]) * _FORENSIC_CLOCK.day_fraction_per_epoch
    cases = cell["line_list"].get("clinical_cases") or []
    incidence = infection_incidence_by_day(cell["timeseries"])
    role_summary = symptomatic_role_summary(cases, voyage_days)
    route_total = sum(int(row.get(f"route_count_{key}") or 0) for key in ROUTE_KEYS)
    first_ts = cell["timeseries"][0] if cell["timeseries"] else {}
    initial_by_role = {
        role: int(first_ts.get(f"cumulative_ever_infected_{role}") or 0)
        for role in ("passenger", "crew")
    }
    tel = diag.get("secondary_fomite_cascade_telemetry") or {}
    initiation = (diag.get("initiation_manifest") or {}).get("boarding", {}).get("norwalk_gi", {})
    ever_pax = int(row.get("ever_infected_pax") or 0)
    ever_crew = int(row.get("ever_infected_crew") or 0)
    ill_pax = int(row.get("ever_ill_pax") or 0)
    ill_crew = int(row.get("ever_ill_crew") or 0)
    caregiver = diag.get("caregiver_telemetry") or {}
    archived_route_evidence = summary_route_evidence(cell)
    onset_daily_rows = onset_role_day_rows(cases, voyage_days)
    return {
        "run_id": row["run_id"],
        "matrix_index": int(cell["payload"]["matrix_index"]),
        "hull_label": row["hull_label"],
        "seed": int(row["seed"]),
        "stratum": row.get("stratum"),
        "ever_infected": int(row["ever_infected"]),
        "ever_infected_passenger": ever_pax,
        "ever_infected_crew": ever_crew,
        "passenger_share_of_infections": round6(ratio(ever_pax, int(row["ever_infected"]))),
        "ever_ill": int(row["ever_ill"]),
        "ever_ill_passenger": ill_pax,
        "ever_ill_crew": ill_crew,
        "infection_to_ill_fraction_all": round6(ratio(int(row["ever_ill"]), int(row["ever_infected"]))),
        "infection_to_ill_fraction_passenger": round6(ratio(ill_pax, ever_pax)),
        "infection_to_ill_fraction_crew": round6(ratio(ill_crew, ever_crew)),
        "asymptomatic_or_unmanifested_fraction_all": round6(ratio(int(row["ever_infected"]) - int(row["ever_ill"]), int(row["ever_infected"]))),
        "age_eligible_count": int(row.get("age_eligible_count") or 0),
        "reported_total": int(row["reported_total"]),
        "reported_passenger": int(row["reported_pax"]),
        "reported_crew": int(row["reported_crew"]),
        "reported_passenger_attack_rate": round6(ratio(int(row["reported_pax"]), int(row["n_pax"]))),
        "reported_crew_attack_rate": round6(ratio(int(row["reported_crew"]), int(row["n_crew"]))),
        "vsp_posted": bool(row.get("vsp_posted")),
        "strict_passenger_posted": strict_posted(row),
        "a5_posted": row.get("a5_posted"),
        "a5_posted_analysis": a5_posted_analysis(row),
        "route_total_secondary": route_total,
        "archived_summary_infection_routes": archived_route_evidence["infections_by_dominant_route"],
        "reported_cases_by_dominant_route": archived_route_evidence["reported_cases_by_dominant_route"],
        "implied_initial_or_imported_infections": int(row["ever_infected"]) - route_total,
        "initial_or_imported_infections_by_role": initial_by_role,
        "founder_drawn_by_role": initiation.get("drawn_by_role") or {},
        "founder_composition": initiation.get("composition") or {},
        "infection_incidence_by_day": [
            {"day": day, **counts} for day, counts in incidence.items()
        ],
        "infection_incidence_bands": {
            key: incidence_bands(incidence)[key] for key in ("day0_2", "day3_4", "day5_7")
        },
        "clinical_case_count": len(cases),
        "reported_age_ineligible_count": sum(
            case.get("reported_via") == "sick_call" and case.get("episode_age_eligible") is not True
            for case in cases
        ),
        "symptomatic_attrition_by_role": role_summary,
        "onset_attrition_by_role_day": onset_daily_rows,
        "onset_attrition_by_role_day_band": onset_role_band_rows(onset_daily_rows),
        "onset_role_route_counts": (cell["onset"].get("summary") or {}).get("counts_by_role_and_route") or {},
        "zone_amplification_proxies": {
            "crew_mess_fomite_events": hub_totals(tel, {"crew_mess"}),
            "galley_fomite_events": hub_totals(tel, {"galley"}),
            "crew_cabin_fomite_events": hub_totals(tel, {"cabin_crew"}),
            "passenger_cabin_fomite_events": hub_totals(tel, {"cabin_passenger"}),
            "dining_fomite_events": hub_totals(tel, {"dining_buffet", "dining_mdr", "dining_specialty"}),
            "public_entertainment_fomite_events": hub_totals(tel, {"public_entertainment"}),
            "public_atrium_fomite_events": hub_totals(tel, {"public_atrium"}),
            "medical_clinic_fomite_events": hub_totals(tel, {"medical_clinic"}),
        },
        "passenger_crew_interface_telemetry": {
            "caregiver_reports": int(caregiver.get("caregiver_reports") or 0),
            "cleanup_reports": int(caregiver.get("cleanup_reports") or 0),
            "cleanup_steward_responses": int(caregiver.get("cleanup_steward_responses") or 0),
            "service_deliveries": int(caregiver.get("service_deliveries") or 0),
            "service_reports": int(caregiver.get("service_reports") or 0),
            "service_dose_credited": round6(float(caregiver.get("service_dose_credited") or 0.0)),
            "crew_duty_exclusion_excluded_hosts": int(row.get("crew_duty_exclusion_excluded_hosts") or 0),
            "crew_duty_exclusion_food_hosts": int(row.get("crew_duty_exclusion_food_hosts") or 0),
            "crew_duty_exclusion_nonfood_hosts": int(row.get("crew_duty_exclusion_nonfood_hosts") or 0),
        },
    }


def analyze_renewal(cells: list[dict[str, Any]]) -> dict[str, Any]:
    active = [cell for cell in cells if str(cell["cell"].get("cohort_type")) == "renewal_boarding_primary"]
    rows = [renewal_cell_analysis(cell) for cell in active]
    outbreak_rows = [row for row in rows if row["ever_infected"] >= 20]
    outbreak_rows.sort(key=lambda row: (-row["ever_infected"], row["run_id"]))
    by_hull: dict[str, dict[str, int]] = defaultdict(lambda: {"active_rows": 0, "strict_posted_rows": 0, "crew_only_vsp_rows": 0})
    for row in rows:
        hull = row["hull_label"]
        by_hull[hull]["active_rows"] += 1
        by_hull[hull]["strict_posted_rows"] += int(row["strict_passenger_posted"])
        by_hull[hull]["crew_only_vsp_rows"] += int(row["vsp_posted"] and not row["strict_passenger_posted"])
    clinical_mismatches = [
        row["run_id"] for row in rows if int(row["ever_ill"]) != int(row["clinical_case_count"])
    ]
    founder_mismatches = [
        row["run_id"] for row in rows
        if any(
            int((row["founder_drawn_by_role"] or {}).get(role) or 0) != int(row["initial_or_imported_infections_by_role"].get(role) or 0)
            for role in ("passenger", "crew")
        )
    ]
    age_mismatches = [
        row["run_id"] for row in rows
        if int(row["age_eligible_count"]) != sum(int(role_row["age_eligible"]) for role_row in row["symptomatic_attrition_by_role"].values())
    ]
    age_ineligible_report_rows = [row["run_id"] for row in rows if int(row["reported_age_ineligible_count"]) != 0]
    sick_call_values = sorted({
        float(cell["run_spec"]["campaign_parameters"]["sick_call_probability_per_day"])
        for cell in active
    })
    return {
        "cell_count": len(active),
        "observation_model_parameters": {
            "sick_call_probability_per_day_values": sick_call_values,
            "sick_call_probability_per_day_uniform": len(sick_call_values) == 1,
        },
        "archival_reconciliation": {
            "clinical_cases_equal_compact_ever_ill_rows": len(rows) - len(clinical_mismatches),
            "clinical_case_mismatches": clinical_mismatches,
            "clinical_age_eligible_equal_compact_rows": len(rows) - len(age_mismatches),
            "clinical_age_eligible_mismatches": age_mismatches,
            "reported_cases_all_age_eligible_rows": len(rows) - len(age_ineligible_report_rows),
            "reported_age_ineligible_rows": age_ineligible_report_rows,
            "founder_draws_equal_epoch0_import_rows": len(rows) - len(founder_mismatches),
            "founder_reconciliation_mismatches": founder_mismatches,
        },
        "measurement_limitations": [
            "infection incidence by day and role is aggregate post-initial timeseries evidence, not linked person-level infection-to-report trajectories; epoch-0 founders/imports are reported separately",
            "onset-day attrition is exact for symptomatic clinical cases; asymptomatic infections have no onset case rows",
            "archived fomite cascade telemetry does not record susceptible role per infection event",
            "zone occupancy person-time is not archived; crew-mess/galley/cabin fomite event counts are amplification proxies, not occupancy measurements",
            "role-resolved onset routes identify the infected host role but not the counterpart/source role, so passenger-to-crew bridge attribution is indirect",
            "the uncensored-versus-right-censored reporting contrast is observational rather than a pure reporting-probability coefficient because onset timing is correlated with response phase and severity mix",
        ],
        "posting_by_hull": dict(sorted(by_hull.items())),
        "outbreak_rows_ever_infected_ge_20": outbreak_rows,
    }


def build_adjudication(food: dict[str, Any], renewal: dict[str, Any]) -> dict[str, Any]:
    counter = food["counterfactuals"]
    cascade = food["cascade"]
    outbreak_disinfection = {
        row["key"]: row for row in cascade["by_outbreak_disinfection_state"]
    }
    post_outbreak = sum(
        row["total"] for key, row in outbreak_disinfection.items() if key.startswith("outbreak:")
    )
    return {
        "decision_table": [
            {
                "question": "FOOD-1-OPTION-A failure anatomy",
                "adjudication": "combination_with_post_receipt_fomite_persistence_dominant",
                "measured_evidence": [
                    f"observed strict posting {counter['observed_strict_posted_cells']}/30 versus primary-only deletion {counter['primary_only_strict_posted_cells']}/30",
                    f"secondary-only deletion posting {counter['secondary_only_strict_posted_cells']}/30",
                    f"fomite/flush route share {food['observed_route_shares']['fomite']} versus food {food['observed_route_shares']['food']}",
                    f"{food['primary_food_onset_timing']['day0_2_primary_food_onsets']}/{food['primary_food_onset_timing']['primary_food_onsets_total']} primary-food onsets on Days 0-2",
                    f"{cascade['day3_6_fomite_flush_events']}/{cascade['total_fomite_flush_events']} fomite events on Days 3-6",
                    f"{post_outbreak}/{cascade['total_fomite_flush_events']} fomite events under outbreak disinfection states",
                ],
                "interpretation": (
                    "The item-line bolus controls initial seed size, especially salad_leaf, but the strict-posting "
                    "and route-share failures are principally downstream environmental amplification"
                ),
            },
            {
                "question": "renewal A5 divergence and reporting drop-off",
                "adjudication": "founder_composition_and_crew_zone_coupling_primary_with_right_censoring_as_major_reporting_modifier",
                "measured_evidence": [
                    f"configured sick-call probability per day is uniform across renewal cells: {renewal['observation_model_parameters']['sick_call_probability_per_day_values']}",
                    "Explorer 890001 had zero crew founders, 1024 passenger infections of 1084 total, 4 reported crew, and A5 11.7570878274",
                    "mega 900001 had nine crew founders, early crew incidence, 490 crew infections of 1299 total, and 65 reported crew",
                    "Explorer 890001 had substantial service/cleanup interface activity (843 deliveries, 327 steward responses) but only 5 crew-mess/galley fomite events and 11 crew fomite symptomatic onsets; mega 900001 had 233 crew-mess/galley events and 187 crew fomite symptomatic onsets",
                    "reported crew acquisition routes were 1 fomite/3 direct-contact/0 caregiver/0 imported on Explorer 890001 versus 45/16/3/1 on mega 900001; passenger reported fomite/direct-contact acquisition was 103/26 on Explorer and 53/8 on mega",
                    "spirit 880005 had three crew founders but only 35 crew infections of 473 total, 7 crew illness onsets, 4 crew-mess/galley fomite events, and 1 reported crew",
                    "crew symptomatic reporting fractions are not uniformly collapsed: mega 900001 crew 65/243 versus Explorer 890001 crew 4/20 and spirit 880005 crew 1/7",
                    "right-censoring is a major modifier: 18/20 Explorer 890001 crew illness onsets were right-censored (2/18 reported) and 5/7 spirit 880005 crew onsets were right-censored (0/5 reported), while mega 900001 retained 97 uncensored crew onsets (39/97 reported)",
                ],
                "interpretation": (
                    "A5 is structurally unstable in this sparse canary because strict posting first requires passenger "
                    "reported AR >= 3%, then divides by very small crew reporting denominators"
                ),
            },
        ],
        "dominant_driver": "post_receipt_surface_fomite_persistence_for_food_plus_renewal_founder_zone_timing_for_a5",
        "not_dominant_or_excluded": [
            "pathogen-free control contamination: zero in null controls",
            "route accounting loss: zero dropped events on 74/74 cells",
            "HVAC airborne food attribution: zero",
            "food-handler transmission as the main fresh_produce amplifier: two handler infections total across 30 positive cells",
            "public sanitary/head zones as direct infection locations: zero archived fomite infection events despite 175 sanitary zones in the locked hull layouts",
        ],
        "evidence_gaps": [
            "the archived cascade telemetry aggregates by zone/day/cleaning state but not susceptible role",
            "the outbreak disinfection key records the zone-level regime at infection time, not whether the exact surface was in the uncleaned refuge fraction; zone/day and disinfection/day cascade buckets are parallel marginals rather than a joint cross-tabulation",
            "infection-day person-level linkage to later illness/reporting is not archived; infection timing and onset attrition are therefore parallel marginal decompositions",
            "counterpart/source role and zone occupancy person-time are not archived, so crew bridging is evidenced indirectly rather than by passenger-to-crew transmission edges",
        ],
        "recommended_minimal_followup": {
            "before_stage2b": (
                "Land a telemetry-only amendment recording susceptible role, source/counterpart role where defined, and infection day "
                "in secondary cascade aggregates plus exact refuge/cleaned surface class and zone occupancy person-time, then run a pre-registered <=24-cell paired AWS mechanistic ablation"
            ),
            "food_ablation": (
                "paired receipt-positive cells separating primary-only food exposure, full cascade, and a unity-coverage/no-refuge "
                "structural disinfection ablation on contrasting salad_leaf and fresh_produce cells; the ablation is non-operating mechanism evidence, not parameter tuning or holdout scoring"
            ),
            "renewal_ablation": (
                "paired explorer/mega founder-composition cells contrasting passenger-only and crew-inclusive founders, with crew-zone "
                "occupancy/coupling telemetry enabled, before resizing or authorizing any Stage 2b fan-out"
            ),
        },
    }


def markdown_cell(value: Any) -> str:
    if value is None:
        return "n/a"
    return str(value).replace("|", "\\|")


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(markdown_cell(header) for header in headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(markdown_cell(value) for value in row) + " |")
    return "\n".join(lines)


def focus_onset_rows_for_cell(row: dict[str, Any]) -> list[list[Any]]:
    by_key = {
        (str(item["role"]), str(item["onset_band"])): item
        for item in row["onset_attrition_by_role_day_band"]
    }
    rows = []
    for role in ("passenger", "crew"):
        for band in ("preboarding", "day0_2", "day3_4", "day5_7"):
            item = by_key.get((role, band))
            if item is None or int(item["ill"]) == 0:
                continue
            rows.append([
                f"{row['hull_label']} s{row['seed']}",
                role,
                band,
                f"{item['ill']}→{item['age_eligible']}→{item['reported']}",
                f"{item['right_censored_reported']}/{item['right_censored']}",
            ])
    return rows


def focus_onset_band_markdown_rows(outbreak_rows: list[dict[str, Any]]) -> list[list[Any]]:
    focus = {
        ("mega_cruise_5000", 900001),
        ("explorer_seas_06", 890001),
        ("spirit_cruise_3000", 880005),
    }
    rows = []
    for row in outbreak_rows:
        if (str(row["hull_label"]), int(row["seed"])) in focus:
            rows.extend(focus_onset_rows_for_cell(row))
    return rows


def fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return str(value)


def onset_count_from_rows(onset_rows: list[dict[str, Any]], role: str, route: str, band: str) -> int:
    return sum(
        int(row["symptomatic_onsets"])
        for row in onset_rows
        if row["role"] == role and row["route"] == route and row["day_band"] == band
    )


def food_host_role_row(role: str, onset_rows: list[dict[str, Any]], fomite_total: int) -> list[Any]:
    fomite_all = onset_count_from_rows(onset_rows, role, "fomite", "all_days")
    fomite_d36 = onset_count_from_rows(onset_rows, role, "fomite", "day3_6")
    return [
        role,
        fomite_all,
        fmt(ratio(fomite_all, fomite_total)),
        fomite_d36,
        fmt(ratio(fomite_d36, fomite_all)),
        onset_count_from_rows(onset_rows, role, "direct_contact", "all_days"),
        onset_count_from_rows(onset_rows, role, "caregiver", "all_days"),
    ]


def food_host_role_rows(food: dict[str, Any]) -> list[list[Any]]:
    onset_rows = food["host_role_symptomatic_onset_subset"]["rows"]
    fomite_total = int(food["host_role_symptomatic_onset_subset"]["fomite_symptomatic_onsets_total"])
    return [food_host_role_row(role, onset_rows, fomite_total) for role in ("passenger", "crew")]


def food_reported_route_row(role: str, block: dict[str, Any]) -> list[Any]:
    routes = block["routes"]
    total = int(block["total"])
    named_routes = ("food", "fomite", "direct_contact", "caregiver", "emesis_aerosol")
    named = sum(int(routes.get(route, 0)) for route in named_routes)
    return [
        role,
        total,
        int(routes.get("food", 0)),
        int(routes.get("fomite", 0)),
        fmt(ratio(int(routes.get("fomite", 0)), total)),
        int(routes.get("direct_contact", 0)),
        int(routes.get("caregiver", 0)),
        int(routes.get("emesis_aerosol", 0)),
        total - named,
    ]


def food_reported_route_rows(food: dict[str, Any]) -> list[list[Any]]:
    evidence = food["archived_summary_route_evidence"]["reported_cases_by_role_route"]
    return [food_reported_route_row(role, evidence[role]) for role in ("passenger", "crew")]


def food_infection_role_rows(food: dict[str, Any]) -> list[list[Any]]:
    bands = food["host_role_infection_incidence_marginal"]["bands"]
    return [
        [role, *(bands[band][role] for band in ("day0_2", "day3_6", "day7_plus"))]
        for role in ("passenger", "crew")
    ]


def food_gate_comparison_table(counter: dict[str, Any]) -> str:
    return markdown_table(
        ["measure", "observed", "primary-only deletion", "secondary-only deletion"],
        [[
            "strict posted cells",
            f"{counter['observed_strict_posted_cells']}/30",
            f"{counter['primary_only_strict_posted_cells']}/30",
            f"{counter['secondary_only_strict_posted_cells']}/30",
        ], [
            "stratum-weighted conditional posting",
            fmt(counter["observed_unconditional_posting"]["positive_conditional_stratum_weighted"]),
            fmt(counter["primary_only_unconditional_posting"]["positive_conditional_stratum_weighted"]),
            fmt(counter["secondary_only_unconditional_posting"]["positive_conditional_stratum_weighted"]),
        ], [
            "unweighted conditional posting",
            fmt(counter["conditional_posting"]["observed"]["unweighted_conditional_rate"]),
            fmt(counter["conditional_posting"]["primary_only"]["unweighted_conditional_rate"]),
            fmt(counter["conditional_posting"]["secondary_only"]["unweighted_conditional_rate"]),
        ], [
            "max-hull conditional posting",
            fmt(counter["conditional_posting"]["observed"]["max_hull_conditional_rate"]),
            fmt(counter["conditional_posting"]["primary_only"]["max_hull_conditional_rate"]),
            fmt(counter["conditional_posting"]["secondary_only"]["max_hull_conditional_rate"]),
        ], [
            "unconditional posting mean",
            fmt(counter["observed_unconditional_posting"]["unconditional_mean"]),
            fmt(counter["primary_only_unconditional_posting"]["unconditional_mean"]),
            fmt(counter["secondary_only_unconditional_posting"]["unconditional_mean"]),
        ], [
            "joint FOOD-1 gate arithmetic pass",
            counter["gate_comparisons"]["observed"]["joint_food1_option_a_pass"],
            counter["gate_comparisons"]["primary_only"]["joint_food1_option_a_pass"],
            counter["gate_comparisons"]["secondary_only"]["joint_food1_option_a_pass"],
        ]],
    )


def food_route_share_table(food: dict[str, Any], counter: dict[str, Any]) -> str:
    return markdown_table(
        ["route", "observed share of all routed infections", "secondary-only share of nonfood routes"],
        [[
            key,
            fmt(food["observed_route_shares"][key]),
            "n/a" if key == "food" else fmt(counter["secondary_only_route_shares_arithmetic"].get(key)),
        ] for key in ("food", "fomite", "direct_contact", "caregiver", "emesis_aerosol", "flush_aerosol", "hvac_airborne")],
    )


def food_stratum_table(food: dict[str, Any]) -> str:
    return markdown_table(
        ["stratum", "servings median", "food-route infection median", "primary onset median", "secondary onset median", "secondary/primary onset total ratio", "fomite median", "fomite share all/nonfood", "Day 3-6 fomite share", "posted obs/primary/secondary", "handler infections"],
        [[
            row["stratum"],
            row["servings_served_median"],
            row["food_route_infections_median"],
            row["primary_food_onsets_median"],
            row["secondary_nonfood_onsets_median"],
            fmt(row["secondary_onsets_per_primary_onset_total"]),
            row["fomite_flush_events_median"],
            f"{fmt(row['fomite_share_of_all_routes'])}/{fmt(row['fomite_share_of_nonfood_routes'])}",
            fmt(row["day3_6_fomite_flush_share"]),
            f"{row['observed_strict_posted_cells']}/{row['primary_only_strict_posted_cells']}/{row['secondary_only_strict_posted_cells']}",
            row["food_handler_infections_total"],
        ] for row in food["per_stratum"]],
    )


def zone_group_table(cascade: dict[str, Any]) -> str:
    return markdown_table(
        ["zone group", "fomite events", "share", "Day 3-6", "Day 3-6 within group"],
        [[
            row["key"], row["total"], fmt(row["share_of_total"]), row["day3_6"], fmt(row["day3_6_share_within_key"]),
        ] for row in cascade["by_analysis_zone_group"]],
    )


def disinfection_state_table(cascade: dict[str, Any]) -> str:
    return markdown_table(
        ["disinfection state", "fomite events", "share", "Day 3-6"],
        [[row["key"], row["total"], fmt(row["share_of_total"]), row["day3_6"]] for row in cascade["by_outbreak_disinfection_state"]],
    )


def renewal_overview_table(outbreak_rows: list[dict[str, Any]]) -> str:
    return markdown_table(
        ["cell", "infected pax/crew", "ill pax/crew", "reported pax/crew", "strict posted", "A5", "founders pax/crew", "crew-mess+galley fomite"],
        [[
            f"{row['hull_label']} s{row['seed']}",
            f"{row['ever_infected_passenger']}/{row['ever_infected_crew']}",
            f"{row['ever_ill_passenger']}/{row['ever_ill_crew']}",
            f"{row['reported_passenger']}/{row['reported_crew']}",
            row["strict_passenger_posted"],
            "+inf" if row["a5_posted_analysis"]["kind"] == "positive_infinity" else fmt(row["a5_posted_analysis"]["value"]),
            f"{(row['founder_drawn_by_role'] or {}).get('passenger', 0)}/{(row['founder_drawn_by_role'] or {}).get('crew', 0)}",
            row["zone_amplification_proxies"]["crew_mess_fomite_events"] + row["zone_amplification_proxies"]["galley_fomite_events"],
        ] for row in outbreak_rows],
    )


def renewal_attrition_table(outbreak_rows: list[dict[str, Any]]) -> str:
    return markdown_table(
        ["cell", "passenger infected→ill→AGE→reported", "crew infected→ill→AGE→reported", "all infected→ill fraction"],
        [[
            f"{row['hull_label']} s{row['seed']}",
            f"{row['ever_infected_passenger']}→{row['ever_ill_passenger']}→{row['symptomatic_attrition_by_role']['passenger']['age_eligible']}→{row['reported_passenger']}",
            f"{row['ever_infected_crew']}→{row['ever_ill_crew']}→{row['symptomatic_attrition_by_role']['crew']['age_eligible']}→{row['reported_crew']}",
            fmt(row["infection_to_ill_fraction_all"]),
        ] for row in outbreak_rows],
    )


def renewal_interface_table(outbreak_rows: list[dict[str, Any]]) -> str:
    return markdown_table(
        ["cell", "service deliveries/dose credited", "steward cleanup responses", "caregiver reports", "crew duty exclusions", "crew fomite symptomatic onsets"],
        [[
            f"{row['hull_label']} s{row['seed']}",
            f"{row['passenger_crew_interface_telemetry']['service_deliveries']}/{fmt(row['passenger_crew_interface_telemetry']['service_dose_credited'])}",
            row["passenger_crew_interface_telemetry"]["cleanup_steward_responses"],
            row["passenger_crew_interface_telemetry"]["caregiver_reports"],
            row["passenger_crew_interface_telemetry"]["crew_duty_exclusion_excluded_hosts"],
            (row["onset_role_route_counts"].get("crew") or {}).get("fomite", 0),
        ] for row in outbreak_rows],
    )


def renewal_reported_acquisition_table(outbreak_rows: list[dict[str, Any]]) -> str:
    return markdown_table(
        ["cell", "passenger reported acquisition fomite/direct", "crew reported acquisition fomite/direct/caregiver/imported"],
        [[
            f"{row['hull_label']} s{row['seed']}",
            f"{row['reported_cases_by_dominant_route']['passenger'].get('fomite', 0)}/{row['reported_cases_by_dominant_route']['passenger'].get('direct_contact', 0)}",
            f"{row['reported_cases_by_dominant_route']['crew'].get('fomite', 0)}/{row['reported_cases_by_dominant_route']['crew'].get('direct_contact', 0)}/{row['reported_cases_by_dominant_route']['crew'].get('caregiver', 0)}/{row['reported_cases_by_dominant_route']['crew'].get('imported', 0)}",
        ] for row in outbreak_rows],
    )


def renewal_censoring_table(outbreak_rows: list[dict[str, Any]]) -> str:
    return markdown_table(
        ["cell", "passenger uncensored/censored report", "crew uncensored/censored report", "post-initial infection incidence d0-2 pax/crew", "d3-4", "d5-7"],
        [[
            f"{row['hull_label']} s{row['seed']}",
            f"{fmt(row['symptomatic_attrition_by_role']['passenger']['uncensored_reporting_fraction'])}/{fmt(row['symptomatic_attrition_by_role']['passenger']['right_censored_reporting_fraction'])}",
            f"{fmt(row['symptomatic_attrition_by_role']['crew']['uncensored_reporting_fraction'])}/{fmt(row['symptomatic_attrition_by_role']['crew']['right_censored_reporting_fraction'])}",
            f"{row['infection_incidence_bands']['day0_2']['passenger']}/{row['infection_incidence_bands']['day0_2']['crew']}",
            f"{row['infection_incidence_bands']['day3_4']['passenger']}/{row['infection_incidence_bands']['day3_4']['crew']}",
            f"{row['infection_incidence_bands']['day5_7']['passenger']}/{row['infection_incidence_bands']['day5_7']['crew']}",
        ] for row in outbreak_rows],
    )


def append_renewal_markdown(lines: list[str], renewal: dict[str, Any]) -> None:
    outbreak_rows = renewal["outbreak_rows_ever_infected_ge_20"]
    lines.append(renewal_overview_table(outbreak_rows))
    lines.extend(["", renewal_attrition_table(outbreak_rows)])
    lines.extend(["", renewal_interface_table(outbreak_rows)])
    lines.append("Explorer `s890001` has fewer service deliveries than mega `s900001` but higher credited service dose (`55832.422553` versus `26367.369478`) and more steward cleanup responses (`327` versus `276`), yet far fewer crew-mess/galley fomite events (`5` versus `233`) and reported crew (`4` versus `65`); passenger/crew interface volume alone therefore does not explain the divergence.")
    lines.extend(["", renewal_reported_acquisition_table(outbreak_rows)])
    lines.extend(["", "Exact per-cell onset-day attrition rows (`ill`, `age_eligible`, `reported`, `right_censored`, and `right_censored_reported` by role and integer onset day) are in the JSON receipt under `renewal_boarding_active.outbreak_rows_ever_infected_ge_20[].onset_attrition_by_role_day`; banded onset attrition is shown here for the three principal crew-divergence contrasts.", "", markdown_table(
        ["cell", "role", "onset band", "ill→AGE→reported", "right-censored reported/total"],
        focus_onset_band_markdown_rows(outbreak_rows),
    ), "", renewal_censoring_table(outbreak_rows)])


def append_adjudication_markdown(lines: list[str], report: dict[str, Any]) -> None:
    lines.extend(["", "## Adjudication", ""])
    for row in report["adjudication"]["decision_table"]:
        lines.extend([
            f"### {row['question']}",
            "",
            f"**Decision:** `{row['adjudication']}`. {row['interpretation']}.",
            "",
        ])
        lines.extend(f"- {item}" for item in row["measured_evidence"])
        lines.append("")
    lines.extend(["### Measurement boundaries", ""])
    lines.extend(f"- {item}" for item in report["adjudication"]["evidence_gaps"])
    lines.extend([
        "",
        "## Minimal follow-up before Stage 2b",
        "",
        report["adjudication"]["recommended_minimal_followup"]["before_stage2b"] + ".",
        "",
        "- Food: " + report["adjudication"]["recommended_minimal_followup"]["food_ablation"] + ".",
        "- Renewal: " + report["adjudication"]["recommended_minimal_followup"]["renewal_ablation"] + ".",
        "",
    ])


def render_markdown(report: dict[str, Any]) -> str:
    food = report["food_receipt_conditioned"]
    renewal = report["renewal_boarding_active"]
    cascade = food["cascade"]
    counter = food["counterfactuals"]
    lines = [
        "# Norovirus Pre-C11 v3 Stage 2a forensic decomposition",
        "",
        "Read-only deterministic decomposition of the 74 archived Stage 2a artifacts. No simulations were run; no sealed holdout artifact is an input.",
        "",
        "## Input integrity",
        "",
        f"- Objects: `{report['input_manifest']['object_count']}` (`74` compact JSONs + `74` evidence zips), `{report['input_manifest']['total_bytes']}` bytes.",
        f"- Combined input manifest SHA-256: `{report['input_manifest']['combined_sha256']}`.",
        f"- Census validated against committed Stage 2a S3 census: `{report['input_manifest']['census_validated']}`.",
        f"- Execution provenance: uniform engine SHA `{report['execution_provenance_audit']['uniform_engine_git_sha']}` (`{report['execution_provenance_audit']['engine_git_sha_values'][0] if report['execution_provenance_audit']['engine_git_sha_values'] else 'n/a'}`), uniform image digest `{report['execution_provenance_audit']['uniform_campaign_image_digest']}` (`{report['execution_provenance_audit']['campaign_image_digest_values'][0] if report['execution_provenance_audit']['campaign_image_digest_values'] else 'n/a'}`), `{report['execution_provenance_audit']['batch_job_id_count']}` archived Batch job IDs.",
        "- `reported` means a true-positive `reported_via == sick_call` case throughout; cascade/screening/wearable detections are not VSP sick-call reports.",
        f"- Compact infection routes exactly match archived summary infection-route totals: `{food['compact_route_accounting_validation']['exact_parity']}`.",
        f"- Counterfactual sick-call deletion rows reconcile compact observed reports exactly: `{food['counterfactuals']['observed_reported_count_reconciliation']['cells_exact']}/{food['counterfactuals']['observed_reported_count_reconciliation']['cell_count']}`.",
        f"- Canonical observed FOOD-1 contract replication: checks/pass exact `{food['counterfactuals']['canonical_observed_contract_validation']['checks_exact']}`/`{food['counterfactuals']['canonical_observed_contract_validation']['pass_exact']}`, numeric within 1e-6 `{food['counterfactuals']['canonical_observed_contract_validation']['all_numeric_within_1e-6']}`.",
        f"- Renewal clinical-case/AGE-eligibility/founder reconciliation rows: `{renewal['archival_reconciliation']['clinical_cases_equal_compact_ever_ill_rows']}/32`, `{renewal['archival_reconciliation']['clinical_age_eligible_equal_compact_rows']}/32`, and `{renewal['archival_reconciliation']['founder_draws_equal_epoch0_import_rows']}/32`.",
        f"- Null-control audit: `{report['null_control_audit']['cell_count']}` cells, ever-infected/ill/reported totals all zero: `{report['null_control_audit']['all_zero']}`.",
        f"- Route-parity dropped events across `{report['route_parity_audit']['cell_count']}` cells: `{report['route_parity_audit']['dropped_event_total']}`.",
        "",
        "## Food-fomite amplification anatomy",
        "",
        food_gate_comparison_table(counter),
        "",
        f"The frozen posting ceilings are conditional `<= 0.5`, max-hull conditional `<= 0.625`, and unconditional `<= {counter['gate_comparisons']['observed']['effective_unconditional_ceiling']}`; the full canonical contract also requires Day 0-2 primary share `>= 0.65`, food route share `>= 0.35`, secondary fomite/flush share `<= 0.55`, zero crew-only leaks/AGE-ineligible reports/HVAC attribution, exact route parity, and complete full-length blocks. The deletion rows are accounting counterfactuals, not resimulations: outbreak response and cascade feedback remain those realized in the archived full-cascade voyages. Because response-driven reporting is retained, primary-only posting is an upper-bound counterfactual rather than a prediction of a physically rerun primary-only voyage.",
        "",
        food_route_share_table(food, counter),
        "",
        "The primary-only arithmetic route mixture is tautologically `food = 1.0` and every nonfood route `0.0`; the useful comparison is therefore posting/reporting, not route diversity.",
        "",
        f"Deletion attribution of true sick-call reports: secondary/nonfood acquisition accounts for `{counter['reported_true_case_deletion_totals']['pax']['secondary']}/{counter['reported_true_case_deletion_totals']['pax']['total']}` passenger reports (`{counter['reported_true_case_deletion_totals']['pax']['secondary_share']}`) and `{counter['reported_true_case_deletion_totals']['crew']['secondary']}/{counter['reported_true_case_deletion_totals']['crew']['total']}` crew reports (`{counter['reported_true_case_deletion_totals']['crew']['secondary_share']}`).",
        "",
        food_stratum_table(food),
        "",
        f"Receipt exposure design: dose-adjustment values `{food['receipt_exposure_design']['dose_adjustment_values']}`, lots-minted values `{food['receipt_exposure_design']['lots_minted_values']}`, and total servings served `{food['receipt_exposure_design']['servings_served_total']}`. The strata share the same archived scalar dose adjustment and lot count; the serving medians above are therefore the item-line exposure contrast available in the archive.",
        "",
        "Median reconciliation: the fleet-wide salad_leaf medians are `208.5` food-route infections and `161.5` symptomatic primary-food onsets (`10/10` observed posted); `185` is the spirit `s643523` cell-level primary-onset count, not the 10-cell median. The fleet-wide fresh_produce medians are `26.5` food-route infections, `18.5` primary onsets, and `428.5` secondary onsets; `23` is the classic `s685655` primary-onset count and `524` is the spirit `s685655` secondary-onset count, not paired fleet-wide medians.",
        "",
        f"Primary-food onset timing is early but not exclusively early: `{food['primary_food_onset_timing']['day0_2_primary_food_onsets']}/{food['primary_food_onset_timing']['primary_food_onsets_total']}` (`{food['primary_food_onset_timing']['day0_2_share_of_primary_food_onsets']}` unweighted pooled) primary-food onsets occur on Days 0-2; the canonical analytic positive-stratum-weighted share is `{counter['gate_comparisons']['observed']['primary_day0_2_food_share']}`. By contrast, `{cascade['day3_6_fomite_flush_events']}/{cascade['total_fomite_flush_events']}` (`{cascade['fomite_day3_6_share']}`) fomite events occur on Days 3-6.",
        "",
        zone_group_table(cascade),
        "",
        f"Sanitary/public-head context: the five locked hull layouts contain `{cascade['sanitary_zone_context']['fleet_sanitary_zones_total']}` sanitary zones (`{cascade['sanitary_zone_context']['fleet_zone_totals'].get('sanitary_passenger', 0)}` passenger, `{cascade['sanitary_zone_context']['fleet_zone_totals'].get('sanitary_crew', 0)}` crew, `{cascade['sanitary_zone_context']['fleet_zone_totals'].get('sanitary_medical', 0)}` medical), yet exactly `{cascade['sanitary_zone_events_all_roles']}` fomite events are attributed to any sanitary zone. This is a transmission-attribution zero, not an absence of restroom geometry.",
        "",
        disinfection_state_table(cascade),
        "",
        f"Outbreak-regime events total `{cascade['outbreak_regime_events']}` ({fmt(cascade['outbreak_regime_share'])} of fomite events). The frozen ADV-148 surface contract has routine-cleanable fraction `{cascade['adv148_surface_compartments']['routine_cleanable_fraction']}`, nominal outbreak coverage `{cascade['adv148_surface_compartments']['nominal_outbreak_coverage_fraction']}`, hence outbreak-extra fraction `{cascade['adv148_surface_compartments']['outbreak_extra_fraction']}` and uncleaned refuge `{cascade['adv148_surface_compartments']['uncleaned_refuge_fraction']}`. **No event count can be assigned to refuge versus cleaned surfaces from this archive**: the telemetry records the zone-level disinfection regime at infection time, not the exact source-surface compartment. The outbreak-state and cadence tables below are therefore exact regime marginals, not refuge measurements.",
        "",
        markdown_table(
            ["host role", "all infections Day 0-2", "all infections Day 3-6", "all infections Day 7+"],
            food_infection_role_rows(food),
        ),
        "",
        markdown_table(
            ["host role", "fomite symptomatic onsets", "share of fomite symptomatic onsets", "Day 3-6 onset subset", "Day 3-6 onset share within role", "direct-contact symptomatic onsets", "caregiver symptomatic onsets"],
            food_host_role_rows(food),
        ),
        "",
        markdown_table(
            ["host role", "reported true cases", "food-acquisition reports", "fomite-acquisition reports", "fomite share of role reports", "direct-contact reports", "caregiver reports", "emesis reports", "other/imported"],
            food_reported_route_rows(food),
        ),
        "",
        "The first host-role table is an exact all-infection incidence marginal by role and infection day reconstructed from cumulative timeseries, but it has no route linkage. The second is an onset-day marginal for the symptomatic subset only. The third is exact for archived reported true-positive cases by acquisition route and infected-host role, but still does not identify the source/counterpart role; none can be equated one-for-one with all role-resolved fomite infection events because incubation delays, asymptomatic infections, reporting losses, and person-level route linkage are absent from the archive.",
        "",
        f"Fomite events total `{cascade['total_fomite_flush_events']}`; `{cascade['day3_6_fomite_flush_events']}` ({fmt(cascade['fomite_day3_6_share'])}) are Days 3-6. The complementary bucket is `{cascade['not_day3_6_events_including_day7_plus']}` events; because the archive only stores a Day 3-6 bit, the Day 0-2 estimate is bounded at `{cascade['day0_2_events_bounds']}` using the all-route Day-7+ incidence upper bound `{cascade['day7_plus_all_route_infections_upper_bound']}`.",
        "",
        "## Renewal-boarding drop-off and A5 divergence",
        "",
        f"Configured sick-call probability per day is uniform across the `32` active renewal cells: `{renewal['observation_model_parameters']['sick_call_probability_per_day_values']}`. Differences in realized reporting therefore reflect infection/onset incidence, AGE eligibility, right-censoring, and stochastic realization rather than a varied configured reporting parameter.",
        "",
    ]
    append_renewal_markdown(lines, renewal)
    append_adjudication_markdown(lines, report)
    return "\n".join(lines)


def render_handoff(report: dict[str, Any]) -> str:
    adj = report["adjudication"]
    food = report["food_receipt_conditioned"]
    lines = [
        "# Norovirus Pre-C11 v3 Stage 2a forensic handoff",
        "",
        "> **Status:** measured read-only forensic analysis of archived Stage 2a artifacts. No new simulations, no AWS Batch submissions, no engine/platform/config edits, and no sealed-holdout artifact is an input.",
        "",
        "## Single adjudication",
        "",
        f"`{adj['dominant_driver']}`",
        "",
        "The food leg is a combination, but not a symmetric one: the receipt/item-line bolus sets the initial exposure size while the decisive posting and route-share failure is post-receipt environmental fomite amplification. The renewal leg is founder-composition and crew-zone coupling first, with voyage-end right-censoring strongly reducing realized reports; crew reporting probability alone does not explain the Explorer-versus-mega divergence.",
        "",
        "## Headline measurements",
        "",
    ]
    counter = food["counterfactuals"]
    cascade = food["cascade"]
    lines.extend([
        f"- Food strict posting: observed `{counter['observed_strict_posted_cells']}/30`, primary-only deletion `{counter['primary_only_strict_posted_cells']}/30`, secondary-only deletion `{counter['secondary_only_strict_posted_cells']}/30`; full FOOD-1 arithmetic pass is `{counter['gate_comparisons']['observed']['pass']}`/`{counter['gate_comparisons']['primary_only']['pass']}`/`{counter['gate_comparisons']['secondary_only']['pass']}` in that order.",
        f"- Food route shares: food `{food['observed_route_shares']['food']}`, fomite `{food['observed_route_shares']['fomite']}`; `{cascade['day3_6_fomite_flush_events']}/{cascade['total_fomite_flush_events']}` fomite events are Days 3-6, while `{food['primary_food_onset_timing']['day0_2_primary_food_onsets']}/{food['primary_food_onset_timing']['primary_food_onsets_total']}` primary-food onsets are Days 0-2. Secondary/nonfood acquisition accounts for `{counter['reported_true_case_deletion_totals']['pax']['secondary_share']}` of true passenger sick-call reports and `{counter['reported_true_case_deletion_totals']['crew']['secondary_share']}` of true crew reports.",
        "- Receipt exposure: all positive cells share dose adjustment `7.57` and one minted lot; serving-count medians are shellfish `297.0`, salad_leaf `1895.5`, fresh_produce `508.0`.",
        "- Fomite zone decomposition and disinfection-state tables are in `campaigns/noro/regime1_prec11_v3_v1/receipts/stage2a_forensic_decomposition.md` and the sibling JSON receipt.",
        "- Explorer `s890001`: zero crew founders, `1024` passenger infections of `1084` total, `4` reported crew, finite `A5 = 11.7570878274`. Mega `s900001`: nine crew founders, `490` crew infections of `1299` total, `65` reported crew, but no strict passenger posting because passenger reported AR is only `0.0124`.",
        "- Spirit `s880005`: three crew founders but only `35` crew infections, `7` crew illness onsets (`5` right-censored), and `1` reported crew; crew-mess/galley fomite events total `4`.",
        "- Reported crew acquisition routes: Explorer `s890001` `1` fomite/`3` direct/`0` caregiver/`0` imported versus mega `s900001` `45/16/3/1`.",
        "- Configured sick-call probability per day is uniformly `0.7` across the `32` active renewal cells; reporting divergence is therefore not a varied observation-model parameter.",
        "- Median correction: salad_leaf fleet-wide primary-onset median is `161.5` (`185` is one spirit cell); fresh_produce primary/secondary medians are `18.5/428.5` (`23` and `524` are different individual cells).",
        "",
        "## Evidence classes",
        "",
        "- **Measured:** artifact hashes, route counts, onset/report counts, reported acquisition routes by infected-host role, zone/day/disinfection cascade buckets, founder manifests, role-resolved onset attrition, and posting counterfactual arithmetic.",
        "- **Inferred:** fomite persistence/amplification is the dominant food-failure driver because the primary-only accounting counterfactual posts only `4/30` while the secondary-only counterfactual still posts `20/30`, and because Day 3-6/outbreak-state zone-resident amplification dominates the route budget.",
        "- **Hypothesis requiring successor evidence:** the exact surface-level refuge fraction and passenger/crew bridge mechanism; current archives lack exact surface refuge identity and role-resolved infection-event cascade telemetry.",
        "",
        "## Required successor evidence",
        "",
        adj["recommended_minimal_followup"]["before_stage2b"] + ".",
        "",
        "Until that evidence exists, Stage 2b remains unauthorized. The recommended ablation is a measurement design, not permission to tune physical constants or relax frozen gates.",
        "",
        "## Provenance and reproducibility",
        "",
        f"Input manifest: `{report['input_manifest']['object_count']}` objects, combined SHA-256 `{report['input_manifest']['combined_sha256']}`. Uniform archived execution pins: engine `{report['execution_provenance_audit']['engine_git_sha_values'][0] if report['execution_provenance_audit']['engine_git_sha_values'] else 'n/a'}`, image `{report['execution_provenance_audit']['campaign_image_digest_values'][0] if report['execution_provenance_audit']['campaign_image_digest_values'] else 'n/a'}`. Reproduce with:",
        "",
        "```bash",
        "AWS_PROFILE=picard aws s3 sync s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_prec11_v3_v1/ ./stage2a_artifacts/",
        ".venv/bin/python campaigns/noro/regime1_prec11_v3_v1/forensic_stage2a.py \\",
        "  --artifact-root ./stage2a_artifacts \\",
        "  --census campaigns/noro/regime1_prec11_v3_v1/receipts/stage2a_s3_census.json \\",
        "  --out campaigns/noro/regime1_prec11_v3_v1/receipts \\",
        "  --docs-out docs/norovirus/regime1_prec11_v3_stage2a_forensic_handoff.md",
        "```",
        "",
    ])
    return "\n".join(lines)


def analysis_input_manifest() -> list[dict[str, Any]]:
    paths = [
        Path(__file__).resolve(),
        _CAMPAIGN_DIR / "design.py",
        _CAMPAIGN_DIR / "seed_bank.json",
        _CAMPAIGN_DIR / "receipts" / "stage2a_reduction" / "regime1_prec11_v3_v1_evaluation.json",
        _CAMPAIGN_DIR.parents[2] / "crusher_labs" / "config.yaml",
    ]
    paths.extend(
        _CAMPAIGN_DIR.parents[2] / "data" / "platforms" / str(hull["platform_id"]) / "spatial_layout.json"
        for hull in _design.HULLS
    )
    return [
        {
            "repo_relative_path": str(path.relative_to(_CAMPAIGN_DIR.parents[2])).replace("\\", "/"),
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
        for path in paths
    ]


def analyze_execution_provenance(cells: list[dict[str, Any]]) -> dict[str, Any]:
    def values(selector: Any) -> list[Any]:
        return sorted({
            selector(cell)
            for cell in cells
            if selector(cell) is not None
        }, key=str)

    def provenance(cell: dict[str, Any]) -> dict[str, Any]:
        return cell["payload"].get("execution_provenance") or {}

    selectors = {
        "engine_git_sha": lambda cell: cell["payload"].get("engine_git_sha"),
        "python_hash_seed": lambda cell: cell["payload"].get("python_hash_seed"),
        "scientific_payload_contract": lambda cell: cell["payload"].get("scientific_payload_contract"),
        "engine_tree_sha256": lambda cell: provenance(cell).get("engine_tree_sha256"),
        "runtime_tree_sha256": lambda cell: provenance(cell).get("runtime_tree_sha256"),
        "campaign_image_digest": lambda cell: provenance(cell).get("campaign_image_digest"),
        "design_sha256": lambda cell: provenance(cell).get("design_sha256"),
        "overlay_unpinned": lambda cell: provenance(cell).get("overlay_unpinned"),
    }
    value_sets = {name: values(selector) for name, selector in selectors.items()}
    batch_job_ids = sorted({
        str((provenance(cell).get("batch") or {}).get("job_id"))
        for cell in cells
        if (provenance(cell).get("batch") or {}).get("job_id")
    })
    return {
        **{name + "_values": vals for name, vals in value_sets.items()},
        "uniform_engine_git_sha": len(value_sets["engine_git_sha"]) == 1,
        "uniform_runtime_tree": len(value_sets["runtime_tree_sha256"]) == 1,
        "uniform_campaign_image_digest": len(value_sets["campaign_image_digest"]) == 1,
        "uniform_design_sha256": len(value_sets["design_sha256"]) == 1,
        "batch_job_id_count": len(batch_job_ids),
        "batch_job_ids": batch_job_ids,
    }


def analyze_route_parity_audit(cells: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [cell["row"] for cell in cells]
    dropped = [int(row.get("route_parity_dropped_events") or 0) for row in rows]
    return {
        "cell_count": len(rows),
        "dropped_event_total": sum(dropped),
        "cells_with_dropped_events": sum(value != 0 for value in dropped),
        "max_dropped_events_in_cell": max(dropped, default=0),
    }


def analyze_null_controls(cells: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [
        cell["row"] for cell in cells
        if str(cell["cell"].get("cohort_type")) in {"food_only_receipt_null", "renewal_boarding_null"}
    ]
    totals = {
        "ever_infected": sum(int(row.get("ever_infected") or 0) for row in rows),
        "ever_ill": sum(int(row.get("ever_ill") or 0) for row in rows),
        "reported_total": sum(int(row.get("reported_total") or 0) for row in rows),
    }
    return {
        "cell_count": len(rows),
        "cohort_counts": dict(Counter(str(row.get("cohort_type")) for row in rows)),
        "totals": totals,
        "all_zero": all(value == 0 for value in totals.values()),
    }


def build_report(cells: list[dict[str, Any]], input_manifest: dict[str, Any]) -> dict[str, Any]:
    food = analyze_food(cells)
    renewal = analyze_renewal(cells)
    return {
        "schema": "crusher/noro-regime1-prec11-v3-v1-stage2a-forensic-decomposition/v1",
        "campaign_id": "noro_regime1_prec11_v3_v1",
        "analysis_type": "read_only_archival_forensic_decomposition",
        "simulations_run": 0,
        "aws_batch_submissions": 0,
        "sealed_holdout_analysis_inputs_read": [],
        "measurement_definitions": {
            "reported_case": "true-positive clinical case with reported_via == sick_call; cascade, screening, wearable, noise, and unreported observations are not counted as VSP/sick-call reports",
            "strict_passenger_posted": "vsp_posted is true and passenger reported attack rate is >= 0.03, matching the frozen FOOD-1/A5 passenger-channel rule",
            "food_route": "canonical union of archived food and common_source_food dominant-route keys, matching the Stage 2a reducer",
            "voyage_day": "floor(epoch * SimClock(1 hour).day_fraction_per_epoch); epoch-0 initial/imported infections are excluded from post-initial incidence marginals",
        },
        "input_manifest": input_manifest,
        "analysis_inputs": analysis_input_manifest(),
        "execution_provenance_audit": analyze_execution_provenance(cells),
        "cell_counts": dict(EXPECTED_COUNTS),
        "food_receipt_conditioned": food,
        "renewal_boarding_active": renewal,
        "null_control_audit": analyze_null_controls(cells),
        "route_parity_audit": analyze_route_parity_audit(cells),
        "adjudication": build_adjudication(food, renewal),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--census", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--docs-out", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cells, files = load_cells(args.artifact_root)
    input_manifest = validate_input_hashes(files, args.artifact_root, args.census)
    report = build_report(cells, input_manifest)
    json_path = args.out / "stage2a_forensic_decomposition.json"
    md_path = args.out / "stage2a_forensic_decomposition.md"
    write_json(json_path, report)
    md_path.write_text(render_markdown(report), encoding="utf-8")
    args.docs_out.parent.mkdir(parents=True, exist_ok=True)
    args.docs_out.write_text(render_handoff(report), encoding="utf-8")
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    print(f"wrote {args.docs_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
