#!/usr/bin/env python3
"""COVID-DP-ROUTE-DECOMP-01 pooled route/compartment readout.

Reads the instrumented per-seed JSON objects written by the read-only
COVID-TAKEOFF-ATTR-01 worker and applies the frozen classification in
``docs/covid/covid_dp_route_decomp_01_design.md``. No simulation is rerun and
no held-out anchor is read.

Usage:
    python3 tools/covid_dp_route_decomp_readout.py \
        --cells-dir reports/dp_route_decomp_01/cells \
        --out reports/dp_route_decomp_01/route_decomposition.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from simulation_utils.paths import (  # noqa: E402
    prepare_output_directory,
    resolve_repo_path,
    safe_listdir,
    validated_open,
)
from tools.covid_capture_ceiling import (  # noqa: E402
    load_inputs,
    serial_roster_ceiling,
    single_swab_ceiling,
)

PASSENGER_COUNT = 2666
WINDOW_DAYS = (16, 30)
THETA = 3160000.0
ARM_ID = "union_niid"
CHANNELS = (
    "cabin_mate_ring",
    "dining_ring",
    "near_field_plume",
    "zone_pool",
    "hvac_airborne",
    "contact",
    "other",
)
CATEGORIES = (
    "crew_mediated",
    "cabinmate",
    "corridor_hvac_airborne",
    "other_or_mixed",
)


def role_of(agent_id: int) -> str:
    """Diamond Princess role-class ordering: passengers occupy ids 0..2665."""
    return "passenger" if int(agent_id) < PASSENGER_COUNT else "crew"


def _positive_items(mapping: dict[str, Any]) -> dict[str, float]:
    return {
        str(key).split(":", 1)[0]: float(value)
        for key, value in (mapping or {}).items()
        if float(value) > 0.0
    }


def dominant_lifetime_route(row: dict[str, Any]) -> str | None:
    """Dominant acquired-particle route, mirroring QuarantineAttributionLedger."""
    routes = _positive_items(row.get("lifetime_route") or {})
    if not routes:
        return None
    return max(routes, key=routes.get)


def dominant_channel(row: dict[str, Any]) -> str | None:
    """Dominant positive post-efficiency instrumented channel."""
    doses = {
        key: float(value)
        for key, value in (row.get("channel_dose_post") or {}).items()
        if float(value) > 0.0
    }
    if not doses:
        return None
    return max(doses, key=doses.get)


def source_role_shares(row: dict[str, Any]) -> dict[str, float]:
    """Normalized shedder-credit mass by passenger/crew source role."""
    shares = {"passenger": 0.0, "crew": 0.0}
    for sid, share in (row.get("shedder_credit") or {}).items():
        shares[role_of(int(sid))] += float(share)
    return shares


def classify_infection(row: dict[str, Any]) -> str:
    """Frozen mutually exclusive route/compartment count classification."""
    dominant_route = dominant_lifetime_route(row)
    dominant = dominant_channel(row)
    channel_shares = row.get("channel_shares") or {}
    crew_share = source_role_shares(row)["crew"]
    if dominant_route == "service_to_host" or crew_share >= 0.5:
        return "crew_mediated"
    if (
        dominant_route == "caregiver"
        or dominant == "cabin_mate_ring"
        or float(channel_shares.get("cabin_mate_ring") or 0.0) >= 0.5
    ):
        return "cabinmate"
    venue = str(row.get("venue") or "")
    if (
        dominant == "hvac_airborne"
        or float(channel_shares.get("hvac_airborne") or 0.0) >= 0.5
        or (dominant == "zone_pool" and venue.startswith("PC_D"))
    ):
        return "corridor_hvac_airborne"
    return "other_or_mixed"


def cell_matches_frozen_measurement(payload: dict[str, Any]) -> bool:
    """Whether a payload is the frozen union arm at the frozen theta."""
    cell = payload.get("cell") or {}
    return (
        cell.get("arm_id") == ARM_ID
        and abs(float(cell.get("theta", 0.0)) - THETA) <= 1.0
    )


def target_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Passenger infection rows inside the frozen during-quarantine window."""
    if not cell_matches_frozen_measurement(payload):
        return []
    lo, hi = WINDOW_DAYS
    return [
        row for row in payload.get("onsets") or []
        if role_of(int(row["agent_id"])) == "passenger"
        and lo <= int(row["day"]) <= hi
    ]


def _unit_class(row: dict[str, Any]) -> str:
    unit = str(row.get("unit") or "")
    venue = str(row.get("venue") or "")
    if "::cabin" in unit:
        return "cabin_compartment"
    if venue.startswith("PC_D"):
        return "passenger_cabin_corridor_parent"
    if venue.startswith("CC_D"):
        return "crew_corridor_parent"
    if venue:
        return "public_or_other_zone"
    return "unrecorded_unit"


def _add_count(counter: Counter, key: Any) -> None:
    counter[str(key) if key is not None else "none"] += 1


def accumulate_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate target passenger rows without dropping mixed evidence."""
    categories = Counter()
    routes = Counter()
    channels = Counter()
    venues = Counter()
    units = Counter()
    category_units = defaultdict(Counter)
    category_venues = defaultdict(Counter)
    category_channels = defaultdict(Counter)
    category_days = defaultdict(Counter)
    category_confined = defaultdict(Counter)
    category_source_shares = defaultdict(Counter)
    confined = Counter()
    channel_share_totals = Counter()
    source_share_totals = Counter()
    no_credit = 0
    for row in rows:
        category = classify_infection(row)
        categories[category] += 1
        route = dominant_lifetime_route(row)
        channel = dominant_channel(row)
        _add_count(routes, route)
        _add_count(channels, channel)
        _add_count(venues, row.get("venue"))
        unit_class = _unit_class(row)
        units[unit_class] += 1
        category_units[category][unit_class] += 1
        category_venues[category][str(row.get("venue") or "none")] += 1
        category_channels[category][str(channel) if channel is not None else "none"] += 1
        category_days[category][str(int(row["day"]))] += 1
        confined_state = "confined" if row.get("confined") else "not_confined"
        confined[confined_state] += 1
        category_confined[category][confined_state] += 1
        channel_share_totals.update({
            key: float(value)
            for key, value in (row.get("channel_shares") or {}).items()
        })
        row_source_shares = source_role_shares(row)
        source_share_totals.update(row_source_shares)
        category_source_shares[category].update(row_source_shares)
        if not row.get("shedder_credit"):
            no_credit += 1
    total = max(len(rows), 1)
    return {
        "target_passenger_infections": len(rows),
        "category_counts": {key: categories.get(key, 0) for key in CATEGORIES},
        "category_shares": {
            key: categories.get(key, 0) / total for key in CATEGORIES
        },
        "dominant_lifetime_route_counts": dict(sorted(routes.items())),
        "dominant_channel_counts": dict(sorted(channels.items())),
        "mean_channel_shares": {
            key: channel_share_totals.get(key, 0.0) / total for key in CHANNELS
        },
        "mean_shedder_credit_by_role": {
            key: source_share_totals.get(key, 0.0) / total
            for key in ("passenger", "crew")
        },
        "rows_without_shedder_credit": no_credit,
        "venue_counts": dict(sorted(venues.items())),
        "unit_class_counts": dict(sorted(units.items())),
        "category_by_unit_class": {
            category: dict(sorted(category_units[category].items()))
            for category in CATEGORIES
        },
        "category_by_venue": {
            category: dict(sorted(category_venues[category].items()))
            for category in CATEGORIES
        },
        "category_by_dominant_channel": {
            category: dict(sorted(category_channels[category].items()))
            for category in CATEGORIES
        },
        "category_by_day": {
            category: dict(sorted(category_days[category].items(), key=lambda x: int(x[0])))
            for category in CATEGORIES
        },
        "confined_counts": dict(sorted(confined.items())),
        "category_by_confined": {
            category: dict(sorted(category_confined[category].items()))
            for category in CATEGORIES
        },
        "mean_shedder_credit_by_category": {
            category: {
                role: (
                    category_source_shares[category].get(role, 0.0)
                    / max(categories.get(category, 0), 1)
                )
                for role in ("passenger", "crew")
            }
            for category in CATEGORIES
        },
    }


def infection_age_at_campaign_day(
    infection_epoch: int, test_day: int, epochs_per_day: int = 24,
) -> int | None:
    """Whole-day Kucirka age at the first epoch of a campaign day.

    ShipSimulation's first step is epoch zero; biology runs before
    surveillance in a step, so an infection in the first epoch of a test day
    is age zero.
    """
    test_epoch = int(test_day) * int(epochs_per_day)
    elapsed = test_epoch - int(infection_epoch)
    if elapsed < 0:
        return None
    return elapsed // int(epochs_per_day)


def exact_single_swab_ceiling(
    row: dict[str, Any], curve: list[float], test_days: list[int],
) -> float:
    """Calendar/oracle single-swab ceiling using the row's infection epoch."""
    from tools.covid_capture_ceiling import sensitivity

    values = []
    for day in test_days:
        dpi = infection_age_at_campaign_day(int(row["epoch"]), day)
        if dpi is not None:
            values.append(sensitivity(curve, dpi))
    return max(values, default=0.0)


def exact_serial_roster_ceiling(
    row: dict[str, Any], curve: list[float], test_days: list[int],
) -> float:
    """Ideal independent-assay serial capture using the row's infection epoch."""
    from tools.covid_capture_ceiling import sensitivity

    escape = 1.0
    for day in test_days:
        dpi = infection_age_at_campaign_day(int(row["epoch"]), day)
        if dpi is not None:
            escape *= 1.0 - sensitivity(curve, dpi)
    return 1.0 - escape


def capture_ceiling_for_rows(
    rows: list[dict[str, Any]], curve: list[float], test_days: dict[str, list[int]],
) -> dict[str, Any]:
    """Realized-infection-day-weighted analytical capture expectations."""
    reachable = [row for row in rows if int(row["day"]) <= 29]
    if not reachable:
        return {"reachable_rows": 0}
    single = 0.0
    serial = 0.0
    single_exact = 0.0
    serial_exact = 0.0
    by_role = {}
    for row in reachable:
        role = role_of(int(row["agent_id"]))
        day = int(row["day"])
        days = test_days[role]
        role_totals = by_role.setdefault(role, {"rows": 0, "single": 0.0, "serial": 0.0})
        role_totals["rows"] += 1
        single += single_swab_ceiling(curve, day, days)["sensitivity"]
        serial += serial_roster_ceiling(curve, day, days)["capture_probability"]
        if "epoch" in row:
            row_single = exact_single_swab_ceiling(row, curve, days)
            row_serial = exact_serial_roster_ceiling(row, curve, days)
        else:
            row_single = single_swab_ceiling(curve, day, days)["sensitivity"]
            row_serial = serial_roster_ceiling(
                curve, day, days,
            )["capture_probability"]
        single_exact += row_single
        serial_exact += row_serial
        role_totals["single"] += row_single
        role_totals["serial"] += row_serial
    count = len(reachable)
    return {
        "reachable_rows": count,
        "ideal_single_swab_expected_capture": single_exact / count,
        "ideal_serial_roster_expected_capture": serial_exact / count,
        "ideal_single_swab_integer_day_mean": single / count,
        "ideal_serial_roster_integer_day_mean": serial / count,
        "by_role": {
            role: {
                "reachable_rows": totals["rows"],
                "ideal_single_swab_expected_capture": (
                    totals["single"] / totals["rows"]
                ),
                "ideal_serial_roster_expected_capture": (
                    totals["serial"] / totals["rows"]
                ),
            }
            for role, totals in sorted(by_role.items())
        },
        "scope": (
            "non-seeded infection rows emitted by the read-only onset observer; "
            "exact means use infection epochs; integer-day means are the nominal "
            "calendar approximation, not a strict upper envelope because the "
            "sensitivity curve is non-monotone"
        ),
    }


def _allowed_roots() -> tuple[str, ...]:
    return (str(_REPO_ROOT),)


def load_cell_payloads(cells_dir: Path) -> list[dict[str, Any]]:
    """Load instrumented worker JSON objects from one local directory."""
    payloads = []
    root = str(cells_dir)
    for name in safe_listdir(root, allowed_roots=_allowed_roots()):
        if not name.endswith(".json"):
            continue
        path = os.path.join(root, name)
        with validated_open(path, "rb", allowed_roots=_allowed_roots()) as handle:
            raw = handle.read()
        payload = json.loads(raw.decode("utf-8"))
        if "onsets" in payload and "cell" in payload:
            payload["_artifact_path"] = os.path.relpath(
                os.path.realpath(path), str(_REPO_ROOT),
            )
            payload["_artifact_sha256"] = hashlib.sha256(raw).hexdigest()
            payloads.append(payload)
    return payloads


def stream_neutrality_comparison(
    instrumented: dict[str, Any], reference: dict[str, Any],
) -> dict[str, Any]:
    """Bitwise comparison of fields shared with the compact DP-UNION-03 cell."""
    pairs = {
        "observables": (
            instrumented.get("payload_observables"), reference.get("observables"),
        ),
        "onset_curve": (
            instrumented.get("payload_onset_curve"), reference.get("onset_curve"),
        ),
        "sanitary_activity": (
            instrumented.get("payload_sanitary_activity"),
            reference.get("sanitary_activity"),
        ),
    }
    for key in (
        "first_onset_day",
        "index_onset_day",
        "index_departed_epoch",
        "infections_total",
        "aboard_total",
        "attack_rate",
        "lab_confirmed_total",
        "vsp_reported_case_fraction_max",
    ):
        pairs[key] = (instrumented.get(key), reference.get(key))
    mismatches = sorted(
        key for key, (left, right) in pairs.items() if left != right
    )
    return {
        "all_shared_fields_bit_identical": not mismatches,
        "mismatched_fields": mismatches,
        "compared_fields": sorted(pairs),
    }


def load_reference_cells(reference_dir: Path) -> dict[int, dict[str, Any]]:
    """Compact DP-UNION-03 artifacts keyed by their cell seed."""
    refs = {}
    root = str(reference_dir)
    for name in safe_listdir(root, allowed_roots=_allowed_roots()):
        if not name.startswith("cell_") or not name.endswith(".json"):
            continue
        path = os.path.join(root, name)
        with validated_open(
            path, "r", allowed_roots=_allowed_roots(), encoding="utf-8",
        ) as handle:
            payload = json.load(handle)
        seed = int((payload.get("cell") or {}).get("seed"))
        refs[seed] = payload
    return refs


def pool_payloads(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """Pool the eight frozen cells and calculate both diagnostic halves."""
    curve, test_days = load_inputs()
    matching_payloads = [
        payload for payload in payloads if cell_matches_frozen_measurement(payload)
    ]
    per_seed = []
    pooled_rows = []
    all_rows = []
    for payload in matching_payloads:
        rows = target_rows(payload)
        cell = payload["cell"]
        summary = accumulate_rows(rows)
        summary["seed"] = int(cell["seed"])
        summary["arm_id"] = cell.get("arm_id")
        summary["theta"] = float(cell.get("theta", 0.0))
        summary["artifact_path"] = payload.get("_artifact_path")
        summary["artifact_sha256"] = payload.get("_artifact_sha256")
        summary["capture_ceiling"] = capture_ceiling_for_rows(
            list(payload.get("onsets") or []), curve, test_days,
        )
        per_seed.append(summary)
        pooled_rows.extend(rows)
        all_rows.extend(payload.get("onsets") or [])
    pooled = accumulate_rows(pooled_rows)
    pooled["capture_ceiling"] = capture_ceiling_for_rows(
        all_rows, curve, test_days,
    )
    counts = [row["target_passenger_infections"] for row in per_seed]
    return {
        "diagnostic_id": "COVID-DP-ROUTE-DECOMP-01",
        "window_days": list(WINDOW_DAYS),
        "theta": THETA,
        "arm_id": ARM_ID,
        "n_cells": len(per_seed),
        "seeds": sorted(row["seed"] for row in per_seed),
        "target_passenger_infections_median": median(counts) if counts else None,
        "pooled": pooled,
        "per_seed": sorted(per_seed, key=lambda row: row["seed"]),
        "instrument_quality": {
            "droplet_unattributed_onsets_total": sum(
                int((payload.get("summary") or {}).get("mechanism", {}).get(
                    "droplet_unattributed_onsets", 0,
                ))
                for payload in matching_payloads
            ),
        },
    }


def reference_capture_summary(reference: dict[str, Any]) -> dict[str, Any] | None:
    """Compact DP-UNION-03 conditioned-capture block, when present."""
    capture = ((reference.get("dp_union") or {}).get("capture") or {})
    if not capture:
        return None
    return {
        "infections_reachable": capture.get("infections_reachable"),
        "confirmed_reachable": capture.get("confirmed_reachable"),
        "conditioned_capture": capture.get("conditioned_capture"),
    }


def exempt_crew_source_overlap(
    rows: list[dict[str, Any]], reference: dict[str, Any],
) -> dict[str, Any]:
    """Share of crew-mediated source credit belonging to the quarter-exempt draw."""
    drawn = (
        ((reference.get("crew_window") or {}).get("exempt_fraction_drawn_ids") or {})
        .get("SOP-017-DEDQUARTER") or {}
    ).get("crew_general") or []
    exempt_ids = {int(agent_id) for agent_id in drawn}
    crew_rows = [
        row for row in rows if classify_infection(row) == "crew_mediated"
    ]
    ratios = []
    source_ids = set()
    exempt_source_ids = set()
    majority_rows = 0
    for row in crew_rows:
        credit = {
            int(agent_id): float(value)
            for agent_id, value in (row.get("shedder_credit") or {}).items()
        }
        crew_total = sum(
            value for agent_id, value in credit.items() if agent_id >= PASSENGER_COUNT
        )
        if crew_total <= 0.0:
            continue
        exempt = sum(
            value for agent_id, value in credit.items() if agent_id in exempt_ids
        )
        ratio = exempt / crew_total
        ratios.append(ratio)
        majority_rows += int(ratio >= 0.5)
        row_sources = {
            agent_id for agent_id, value in credit.items()
            if agent_id >= PASSENGER_COUNT and value > 0.0
        }
        source_ids.update(row_sources)
        exempt_source_ids.update(row_sources & exempt_ids)
    return {
        "crew_mediated_rows": len(crew_rows),
        "rows_with_credit": len(ratios),
        "exempt_fraction_of_crew_credit_mean": (
            sum(ratios) / len(ratios) if ratios else None
        ),
        "rows_with_majority_exempt_crew_credit": majority_rows,
        "unique_crew_source_ids": sorted(source_ids),
        "unique_exempt_crew_source_ids": sorted(exempt_source_ids),
    }


def pooled_exempt_overlap(per_seed: list[dict[str, Any]]) -> dict[str, Any]:
    """Row-weighted pool of the per-seed exempt-source overlap witness."""
    overlaps = [
        row["exempt_crew_source_overlap"] for row in per_seed
        if row.get("exempt_crew_source_overlap")
    ]
    rows = sum(int(row["rows_with_credit"]) for row in overlaps)
    if not rows:
        return {"rows_with_credit": 0}
    weighted = sum(
        float(row["exempt_fraction_of_crew_credit_mean"] or 0.0)
        * int(row["rows_with_credit"])
        for row in overlaps
    )
    return {
        "crew_mediated_rows": sum(int(row["crew_mediated_rows"]) for row in overlaps),
        "rows_with_credit": rows,
        "exempt_fraction_of_crew_credit_mean": weighted / rows,
        "rows_with_majority_exempt_crew_credit": sum(
            int(row["rows_with_majority_exempt_crew_credit"]) for row in overlaps
        ),
    }


def crew_window_activation_summary(
    references: dict[int, dict[str, Any]], seeds: list[int],
) -> dict[str, Any]:
    """Reference witness for where exempt crew were posted at activation."""
    per_seed = []
    pooled_zones = Counter()
    for seed in seeds:
        activation = (
            ((references.get(seed) or {}).get("crew_window") or {})
            .get("at_activation") or {}
        )
        zones = {
            str(zone): int(count)
            for zone, count in (
                activation.get("working_crew_by_posted_zone") or {}
            ).items()
        }
        pooled_zones.update(zones)
        per_seed.append({
            "seed": seed,
            "working_crew_count": activation.get("working_crew_count"),
            "confined_crew_count": activation.get("confined_crew_count"),
            "realized_exempt_share": activation.get("realized_exempt_share"),
            "working_crew_by_posted_zone": dict(sorted(zones.items())),
        })
    return {
        "per_seed": per_seed,
        "pooled_working_crew_by_posted_zone": dict(sorted(pooled_zones.items())),
    }


def measurement_seeds(payloads: list[dict[str, Any]]) -> list[int]:
    """Sorted founder seeds represented by instrumented measurement payloads."""
    return sorted(int(payload["cell"]["seed"]) for payload in payloads)


def compare_reference_payload(
    payload: dict[str, Any],
    reference: dict[str, Any],
    per_seed: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Compare one instrumented payload with its compact reference cell."""
    seed = int(payload["cell"]["seed"])
    comparison = stream_neutrality_comparison(payload, reference)
    comparison["seed"] = seed
    seed_summary = next(item for item in per_seed if item["seed"] == seed)
    reference_role_counts = reference.get("during_window_by_role") or {}
    comparison["target_passenger_count_matches_reference"] = (
        seed_summary["target_passenger_infections"]
        == reference_role_counts.get("passenger")
    )
    comparison["confined_target_count_matches_reference"] = (
        seed_summary["confined_counts"].get("confined", 0)
        == reference.get("confined_passenger_infections_during_window")
    )
    seed_summary["exempt_crew_source_overlap"] = exempt_crew_source_overlap(
        target_rows(payload), reference,
    )
    capture = reference_capture_summary(reference)
    if capture is not None:
        seed_summary["reference_capture"] = capture
    return comparison, capture


def apply_reference_measurements(
    result: dict[str, Any],
    measurement_payloads: list[dict[str, Any]],
    references: dict[int, dict[str, Any]],
) -> None:
    """Attach compact-reference validation and capture evidence to the result."""
    seeds = measurement_seeds(measurement_payloads)
    missing_references = [seed for seed in seeds if seed not in references]
    if missing_references:
        raise SystemExit(
            "missing compact reference cells for seeds "
            + ",".join(str(seed) for seed in missing_references)
        )
    result["reference_crew_window_activation"] = crew_window_activation_summary(
        references, seeds,
    )
    comparisons = []
    capture_totals = {"infections_reachable": 0, "confirmed_reachable": 0}
    for payload in measurement_payloads:
        seed = int(payload["cell"]["seed"])
        comparison, capture = compare_reference_payload(
            payload, references[seed], result["per_seed"],
        )
        comparisons.append(comparison)
        if capture is None:
            continue
        for key in capture_totals:
            capture_totals[key] += int(capture.get(key) or 0)
    if capture_totals["infections_reachable"]:
        result["pooled"]["reference_capture"] = {
            **capture_totals,
            "conditioned_capture": (
                capture_totals["confirmed_reachable"]
                / capture_totals["infections_reachable"]
            ),
        }
    result["pooled"]["exempt_crew_source_overlap"] = pooled_exempt_overlap(
        result["per_seed"],
    )
    result["stream_neutrality"] = {
        "n_compared": len(comparisons),
        "all_compared_bit_identical": bool(comparisons) and all(
            row["all_shared_fields_bit_identical"] for row in comparisons
        ),
        "all_target_counts_match_reference": bool(comparisons) and all(
            row["target_passenger_count_matches_reference"] for row in comparisons
        ),
        "all_confined_counts_match_reference": bool(comparisons) and all(
            row["confined_target_count_matches_reference"] for row in comparisons
        ),
        "per_seed": comparisons,
    }


def write_result(result: dict[str, Any], out_arg: str, repo_root: str) -> str:
    """Write the report JSON below the repository root and return its path."""
    out_path = resolve_repo_path(repo_root, out_arg)
    prepare_output_directory(
        os.path.dirname(out_path) or repo_root,
        allowed_roots=(repo_root,),
    )
    with validated_open(
        out_path, "w", allowed_roots=(repo_root,), encoding="utf-8",
    ) as handle:
        handle.write(json.dumps(result, indent=1) + "\n")
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--s3-prefix", default=None)
    parser.add_argument("--job-ids", default=None)
    parser.add_argument("--image-digest", default=None)
    parser.add_argument("--engine-sha", default=None)
    parser.add_argument("--reference-cells-dir", default=None)
    args = parser.parse_args(argv)

    repo_root = str(_REPO_ROOT)
    payloads = load_cell_payloads(
        Path(resolve_repo_path(repo_root, args.cells_dir)),
    )
    measurement_payloads = [
        payload for payload in payloads if cell_matches_frozen_measurement(payload)
    ]
    if not measurement_payloads:
        raise SystemExit(f"no frozen measurement cell payloads under {args.cells_dir}")
    result = pool_payloads(measurement_payloads)
    if args.reference_cells_dir:
        references = load_reference_cells(
            Path(resolve_repo_path(repo_root, args.reference_cells_dir)),
        )
        apply_reference_measurements(result, measurement_payloads, references)
    result["provenance"] = {
        "s3_prefix": args.s3_prefix,
        "job_ids": (
            [part for part in args.job_ids.split(",") if part]
            if args.job_ids else []
        ),
        "image_digest": args.image_digest,
        "engine_sha": args.engine_sha,
    }
    out_path = write_result(result, args.out, repo_root)
    print(
        f"wrote {out_path}: {result['pooled']['target_passenger_infections']} "
        "target passenger infections",
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
