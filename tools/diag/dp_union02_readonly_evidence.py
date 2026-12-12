#!/usr/bin/env python3
"""Extract read-only DP-UNION-02 evidence from already saved cell artifacts.

The input artifact root is expected to contain the four directories written by
the artifact sync: ``pilot``, ``canary_t1e8``, ``obs_t1e9``, and
``elig_record_control``. The extractor selects exactly the five frozen seeds at
each family's expected theta and arm. OBS/ELIG additionally select the canonical
c6i replica-zero cell so sibling CPU replicas can coexist in the same sync.
Additional artifacts are ignored; a missing selected cell fails. It only reads
those JSON objects; it does not run a voyage, mutate the artifacts, or score a
theta row.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

SEEDS = [20200208, 20200213, 20200302, 20200320, 20200321]
DAY0 = dt.date(2020, 1, 20)
DAYS = range(35)
EXPECTED_PREWAVE_CAMPAIGN_SPECIMENS = 3063
ARTIFACT_BUCKET_URI = "s3://crusherbucket-994254241749-us-east-1-an/"
GROUPS = {
    "pilot_theta1e9_union_niid": {
        "dir": "pilot",
        "theta": "1e9",
        "arm_id": "union_niid",
        "image_digest": "sha256:40b95eb4b84c681ce0fb4020cbb0b11fc751c9b7a677d3109b40c80f7405b3e9",
        "engine_git_sha": "f585f710299040c374a02e94fe1afa563cb90f74",
        "metadata_source": "docs/covid/covid_dp_union_02_pilot_readout.md; compact cell has no execution_provenance",
        "canonical_prefix": "union_t1e9_canary",
        "s3_prefix": "campaign/covid_dp_union_02/",
    },
    "canary_theta1e8_union_niid": {
        "dir": "canary_t1e8",
        "theta": "1e8",
        "arm_id": "union_niid",
        "image_digest": "sha256:40b95eb4b84c681ce0fb4020cbb0b11fc751c9b7a677d3109b40c80f7405b3e9",
        "engine_git_sha": "f585f710299040c374a02e94fe1afa563cb90f74",
        "metadata_source": "docs/covid/covid_dp_union_02_pilot_readout.md; compact cell has no execution_provenance",
        "canonical_prefix": "union_t1e8_canary",
        "s3_prefix": "campaign/covid_dp_union_02/",
    },
    "obs_attrib_02_theta1e9_union_niid": {
        "dir": "obs_t1e9",
        "theta": "1e9",
        "arm_id": "union_niid",
        "image_digest": "sha256:99824b050f922836503ecf79639405d51d3c76d17cc5f1bd74c1a996f0c0d263",
        "engine_git_sha": "d6b55af120dcbb8db02bcf8547c2b7ca46e5fabf",
        "metadata_source": "docs/covid/dp_union_02_obs_attrib_02_readout.json + cell execution_provenance",
        "canonical_prefix": "obs_t1e9_r0_c6i",
        "s3_prefix": "campaign/covid_dp_union_02_obs_attrib_02/",
        "replica_index": 0,
        "cpu_family": "c6i",
    },
    "elig_expand_01_theta1e9_record_control": {
        "dir": "elig_record_control",
        "theta": "1e9",
        "arm_id": "record_control",
        "image_digest": "sha256:547ce42fa4c096d0978c1fd2ec3ff11cce7c8ab89ad33867c60d28121d201d28",
        "engine_git_sha": "702bf2a8c4a620d3606e91bbd24235f18c3b0090",
        "metadata_source": "docs/covid/dp_union_02_elig_expand_01_readout.json + cell execution_provenance",
        "canonical_prefix": "measure_t1e9_r0_c6i_record_control",
        "s3_prefix": "campaign/covid_dp_union_02_elig_expand_01/",
        "replica_index": 0,
        "cpu_family": "c6i",
    },
}


@dataclass(frozen=True)
class ExtractConfig:
    artifact_root: Path
    repo_root: Path
    output_dir: Path


@dataclass(frozen=True)
class LoadedCell:
    path: Path
    payload: dict[str, Any]


def parse_args() -> ExtractConfig:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    return ExtractConfig(
        artifact_root=args.artifact_root,
        repo_root=args.repo_root,
        output_dir=args.output_dir,
    )


def theta_matches(theta: Any, expected_theta: str) -> bool:
    return Decimal(str(theta)) == Decimal(expected_theta)


def cell_identity_matches(
    cell_meta: dict[str, Any],
    expected_theta: str | None,
    expected_arm_id: str | None,
) -> bool:
    if expected_theta is not None and not theta_matches(cell_meta["theta"], expected_theta):
        return False
    return expected_arm_id is None or str(cell_meta.get("arm_id")) == expected_arm_id


def execution_identity_matches(
    payload: dict[str, Any],
    expected_cpu_family: str | None,
    expected_replica_index: int | None,
) -> bool:
    if expected_cpu_family is None and expected_replica_index is None:
        return True
    execution = payload.get("execution_provenance") or {}
    if expected_cpu_family is not None and execution.get("expected_cpu_family") != expected_cpu_family:
        return False
    return expected_replica_index is None or execution.get("replica_index") == expected_replica_index


def load_group(
    artifact_root: Path,
    dirname: str,
    expected_theta: str | None = None,
    expected_arm_id: str | None = None,
    expected_cpu_family: str | None = None,
    expected_replica_index: int | None = None,
) -> dict[int, LoadedCell]:
    out = {}
    for path in sorted((artifact_root / dirname).glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        cell_meta = payload["cell"]
        if not cell_identity_matches(cell_meta, expected_theta, expected_arm_id):
            continue
        if not execution_identity_matches(payload, expected_cpu_family, expected_replica_index):
            continue
        seed = int(cell_meta["seed"])
        if seed not in SEEDS:
            continue
        if seed in out:
            raise ValueError(f"{artifact_root / dirname} has duplicate artifacts for frozen seed {seed}")
        out[seed] = LoadedCell(path=path, payload=payload)
    missing = sorted(set(SEEDS) - set(out))
    if missing:
        raise ValueError(f"{artifact_root / dirname} is missing frozen seeds {missing}")
    return out


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def schema_rows(payload: dict[str, Any], provenance_key: str, schema_key: str, rows_key: str) -> list[dict[str, Any]]:
    provenance = payload.get(provenance_key) or {}
    schema = provenance.get(schema_key) or []
    return [dict(zip(schema, row, strict=True)) for row in provenance.get(rows_key) or []]


def specimen_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return schema_rows(payload, "observation_provenance", "tuple_schema", "specimens")


def reach_hosts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return schema_rows(payload, "reach_provenance", "infected_host_tuple_schema", "infected_hosts")


def infected_roster_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return schema_rows(
        payload,
        "reach_provenance",
        "infected_roster_host_day_tuple_schema",
        "infected_roster_host_days",
    )


def first_positive_rows(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    first = {}
    positive_rows = (row for row in rows if row.get("assay_positive"))
    for row in sorted(positive_rows, key=lambda item: (int(item["host_id"]), int(item["simulated_day"]))):
        first.setdefault(int(row["host_id"]), row)
    return first


def calendar_date(day: int) -> str:
    return (DAY0 + dt.timedelta(days=day)).isoformat()


def int_or_blank(value: Any) -> Any:
    return "" if value is None else int(value)


def role_count(rows: Iterable[dict[str, Any]], role: str) -> int:
    return sum(1 for row in rows if row.get("host_role") == role)


def source_rows(repo_root: Path) -> dict[int, dict[str, Any]]:
    crosswalk_path = repo_root / "docs/covid/dp_union_02_testing_endpoint_crosswalk.json"
    crosswalk = json.loads(crosswalk_path.read_text(encoding="utf-8"))
    rows = {}
    for row in crosswalk["published_daily_series"]["rows"]:
        day = int(row["voyage_day"])
        tests = None
        positives = None
        label = ""
        availability = row.get("availability", "")
        if availability == "reported_both":
            tests = row.get("mizumoto_tests")
            positives = row.get("mizumoto_positive_individuals")
            label = "Mizumoto positive individuals / Yamahata positive results (same printed numerals)"
        elif day == 25:
            tests = row.get("yamahata_tests")
            positives = row.get("yamahata_positive_results")
            label = "Yamahata alternative date for the single 217-test/67-positive step; Mizumoto is NA"
        elif day == 26:
            tests = row.get("mizumoto_tests")
            positives = row.get("mizumoto_positive_individuals")
            label = "Mizumoto alternative date for the single 217-test/67-positive step; Yamahata is not available"
        elif day == 34:
            tests = row.get("yamahata_tests")
            positives = row.get("yamahata_positive_results")
            label = "Yamahata-only crew-wave row; positive results"
        rows[day] = {
            "availability": availability,
            "tests": tests,
            "positives": positives,
            "label": label,
        }
    return rows


def onset_counts(payload: dict[str, Any], day: int) -> Counter:
    roles = (payload.get("onset_curve") or {}).get(str(day)) or {}
    return Counter({str(key): int(value) for key, value in roles.items()})


def acquisition_curve_counts(payload: dict[str, Any], day: int) -> int:
    return int((payload.get("acquisition_curve") or {}).get("total_by_day", {}).get(str(day), 0))


def campaign_day_counts(
    rows: list[dict[str, Any]],
    campaign: list[dict[str, Any]],
    passive: list[dict[str, Any]],
    roster: dict[str, Any] | None,
    reduced_t3: dict[str, Any] | None,
) -> dict[str, Any]:
    blank = {
        "campaign_total": "",
        "campaign_pos": "",
        "passive_total": "",
        "passive_pos": "",
        "first_spec": "",
        "retests": "",
        "include_first_positive": False,
    }
    if rows and roster is not None:
        return {
            "campaign_total": len(campaign),
            "campaign_pos": sum(1 for row in campaign if row.get("assay_positive")),
            "passive_total": len(passive),
            "passive_pos": sum(1 for row in passive if row.get("assay_positive")),
            "first_spec": sum(1 for row in campaign if not row.get("prior_negative_specimen")),
            "retests": sum(1 for row in campaign if row.get("prior_negative_specimen")),
            "include_first_positive": True,
        }
    if rows:
        return {
            **blank,
            "passive_total": len(passive),
            "passive_pos": sum(1 for row in passive if row.get("assay_positive")),
            "include_first_positive": True,
        }
    if reduced_t3 is not None:
        return {
            **blank,
            "campaign_total": int(reduced_t3["specimens"]),
            "campaign_pos": int(reduced_t3["positives"]),
        }
    return blank


def evidence_note(
    rows: list[dict[str, Any]],
    campaign: list[dict[str, Any]],
    reduced_t3: dict[str, Any] | None,
    day: int,
) -> str:
    if rows:
        if campaign:
            return "simulated campaign row present; zero cells are simulated zeros"
        if 16 <= day <= 34:
            return "no campaign row; unavailable date, not a zero"
        return ""
    if reduced_t3 is not None:
        return "reduced campaign log only; zero cells are simulated zeros"
    if 16 <= day <= 34:
        return "no campaign row; unavailable date, not a zero"
    return ""


def roster_value(roster: dict[str, Any] | None, key: str) -> Any:
    return "" if roster is None else roster.get(key, "")


def calendar_fieldnames() -> list[str]:
    return [
        "artifact_family", "theta", "seed", "voyage_day", "calendar_date",
        "published_availability", "published_tests", "published_positives", "published_unit_note",
        "acquisition_total", "acquisition_passenger", "acquisition_crew",
        "recorded_onset_total", "recorded_onset_passenger", "recorded_onset_crew",
        "first_positive_campaign_total", "first_positive_campaign_passenger", "first_positive_campaign_crew",
        "first_positive_passive_total", "first_positive_passive_passenger", "first_positive_passive_crew",
        "campaign_specimens_total", "campaign_specimens_passenger", "campaign_specimens_crew",
        "campaign_first_specimens", "campaign_retests_after_any_prior_negative",
        "campaign_positive_specimens",
        "passive_specimens_total", "passive_specimens_passenger", "passive_specimens_crew",
        "passive_positive_specimens",
        "roster_host_total", "roster_declared_capacity", "roster_candidate_total", "roster_rostered_total",
        "roster_unspent_capacity", "roster_never_rostered_total",
        "roster_barred_after_confirmation_total", "roster_skipped_after_prior_negative_total",
        "roster_unreached_capacity_exhausted_total",
        "roster_reopened_by_indication_total", "roster_reopened_by_retest_tier_total",
        "evidence_note",
    ]


def acquisition_roles(infected_hosts: list[dict[str, Any]]) -> Counter:
    return Counter(
        (int(row["acquisition_day"]), row["host_role"])
        for row in infected_hosts
        if isinstance(row.get("acquisition_day"), int)
    )


def roster_by_day(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    rows = (payload.get("observation_provenance") or {}).get("roster_days") or []
    return {int(row["day"]): row for row in rows}


def reduced_t3_by_day(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    rows = ((payload.get("dp_union") or {}).get("t3") or {}).get("by_day", {})
    return {int(day): value for day, value in rows.items()}


def positive_rows_on_day(first_positive: dict[int, dict[str, Any]], day: int) -> list[dict[str, Any]]:
    return [row for row in first_positive.values() if int(row["simulated_day"]) == day]


def count_or_blank(include: bool, count: int) -> Any:
    return count if include else ""


def campaign_first_positive_included(include_first_positive: bool, roster: dict[str, Any] | None) -> bool:
    if not include_first_positive:
        return False
    return roster is not None


def acquisition_role_or_blank(acq_role: Counter, infected_hosts: list[dict[str, Any]], day: int, role: str) -> Any:
    if not infected_hosts:
        return ""
    return acq_role[(day, role)]


def specimen_role_or_blank(
    all_rows: list[dict[str, Any]],
    include_channel: bool,
    channel_rows: list[dict[str, Any]],
    role: str,
) -> Any:
    if not all_rows or not include_channel:
        return ""
    return role_count(channel_rows, role)


def calendar_row(
    *,
    family: str,
    meta: dict[str, str],
    seed: int,
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
    first_positive: dict[int, dict[str, Any]],
    infected_hosts: list[dict[str, Any]],
    acq_role: Counter,
    roster: dict[str, Any] | None,
    reduced_t3: dict[str, Any] | None,
    source: dict[str, Any],
    day: int,
) -> dict[str, Any]:
    day_specimens = [row for row in rows if int(row["simulated_day"]) == day]
    campaign = [row for row in day_specimens if row.get("channel") == "campaign"]
    passive = [row for row in day_specimens if row.get("channel") != "campaign"]
    first_positive_day = positive_rows_on_day(first_positive, day)
    first_positive_campaign = [row for row in first_positive_day if row.get("channel") == "campaign"]
    first_positive_passive = [row for row in first_positive_day if row.get("channel") != "campaign"]
    onset = onset_counts(payload, day)
    counts = campaign_day_counts(rows, campaign, passive, roster, reduced_t3)
    include_first_positive = counts["include_first_positive"]
    return {
        "artifact_family": family,
        "theta": meta["theta"],
        "seed": seed,
        "voyage_day": day,
        "calendar_date": calendar_date(day),
        "published_availability": source.get("availability", ""),
        "published_tests": int_or_blank(source.get("tests")),
        "published_positives": int_or_blank(source.get("positives")),
        "published_unit_note": source.get("label", ""),
        "acquisition_total": acquisition_curve_counts(payload, day),
        "acquisition_passenger": acquisition_role_or_blank(acq_role, infected_hosts, day, "passenger"),
        "acquisition_crew": acquisition_role_or_blank(acq_role, infected_hosts, day, "crew"),
        "recorded_onset_total": onset["passenger"] + onset["crew"],
        "recorded_onset_passenger": onset["passenger"],
        "recorded_onset_crew": onset["crew"],
        "first_positive_campaign_total": count_or_blank(
            campaign_first_positive_included(include_first_positive, roster),
            len(first_positive_campaign),
        ),
        "first_positive_campaign_passenger": count_or_blank(
            campaign_first_positive_included(include_first_positive, roster),
            role_count(first_positive_campaign, "passenger"),
        ),
        "first_positive_campaign_crew": count_or_blank(
            campaign_first_positive_included(include_first_positive, roster),
            role_count(first_positive_campaign, "crew"),
        ),
        "first_positive_passive_total": count_or_blank(include_first_positive, len(first_positive_passive)),
        "first_positive_passive_passenger": count_or_blank(
            include_first_positive,
            role_count(first_positive_passive, "passenger"),
        ),
        "first_positive_passive_crew": count_or_blank(
            include_first_positive,
            role_count(first_positive_passive, "crew"),
        ),
        "campaign_specimens_total": counts["campaign_total"],
        "campaign_specimens_passenger": specimen_role_or_blank(
            rows,
            isinstance(counts["campaign_total"], int),
            campaign,
            "passenger",
        ),
        "campaign_specimens_crew": specimen_role_or_blank(
            rows,
            isinstance(counts["campaign_total"], int),
            campaign,
            "crew",
        ),
        "campaign_first_specimens": counts["first_spec"],
        "campaign_retests_after_any_prior_negative": counts["retests"],
        "campaign_positive_specimens": counts["campaign_pos"],
        "passive_specimens_total": counts["passive_total"],
        "passive_specimens_passenger": specimen_role_or_blank(
            rows,
            isinstance(counts["passive_total"], int),
            passive,
            "passenger",
        ),
        "passive_specimens_crew": specimen_role_or_blank(
            rows,
            isinstance(counts["passive_total"], int),
            passive,
            "crew",
        ),
        "passive_positive_specimens": counts["passive_pos"],
        "roster_host_total": roster_value(roster, "host_total"),
        "roster_declared_capacity": roster_value(roster, "declared_capacity"),
        "roster_candidate_total": roster_value(roster, "candidate_total"),
        "roster_rostered_total": roster_value(roster, "rostered_total"),
        "roster_unspent_capacity": roster_value(roster, "unspent_capacity"),
        "roster_never_rostered_total": roster_value(roster, "never_rostered_total"),
        "roster_barred_after_confirmation_total": roster_value(roster, "barred_after_confirmation_total"),
        "roster_skipped_after_prior_negative_total": roster_value(roster, "skipped_after_prior_negative_total"),
        "roster_unreached_capacity_exhausted_total": roster_value(roster, "unreached_capacity_exhausted_total"),
        "roster_reopened_by_indication_total": roster_value(roster, "reopened_by_indication_total"),
        "roster_reopened_by_retest_tier_total": roster_value(roster, "reopened_by_retest_tier_total"),
        "evidence_note": evidence_note(rows, campaign, reduced_t3, day),
    }


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def iter_group_cells(config: ExtractConfig) -> Iterable[tuple[str, dict[str, str], int, LoadedCell]]:
    for family, meta in GROUPS.items():
        for seed, cell in sorted(load_group(
            config.artifact_root,
            meta["dir"],
            expected_theta=meta["theta"],
            expected_arm_id=meta["arm_id"],
            expected_cpu_family=meta.get("cpu_family"),
            expected_replica_index=meta.get("replica_index"),
        ).items()):
            yield family, meta, seed, cell


def build_calendar(config: ExtractConfig) -> Path:
    sources = source_rows(config.repo_root)
    rows = []
    for family, meta, seed, cell in iter_group_cells(config):
        payload = cell.payload
        specimens = specimen_rows(payload)
        first_positive = first_positive_rows(specimens)
        infected_hosts = reach_hosts(payload)
        acq_role = acquisition_roles(infected_hosts)
        rosters = roster_by_day(payload)
        reduced_t3 = reduced_t3_by_day(payload)
        for day in DAYS:
            rows.append(calendar_row(
                family=family,
                meta=meta,
                seed=seed,
                payload=payload,
                rows=specimens,
                first_positive=first_positive,
                infected_hosts=infected_hosts,
                acq_role=acq_role,
                roster=rosters.get(day),
                reduced_t3=reduced_t3.get(day),
                source=sources.get(day, {}),
                day=day,
            ))
    expected_rows = len(GROUPS) * len(SEEDS) * len(DAYS)
    if len(rows) != expected_rows:
        raise ValueError(f"calendar row count {len(rows)} != {expected_rows}")
    outpath = config.output_dir / "dp_union_02_per_seed_calendar.csv"
    write_csv(outpath, calendar_fieldnames(), rows)
    return outpath


def reconciliation_fieldnames() -> list[str]:
    return [
        "seed", "voyage_day", "calendar_date", "host_total", "declared_capacity", "campaign_specimens",
        "first_specimens", "retests_after_any_prior_negative", "campaign_sequence_first", "campaign_sequence_repeat",
        "positive_specimens", "positive_first_specimens", "positive_retests",
        "passenger_specimens", "crew_specimens", "tier_counts", "indication_counts",
        "counted_in_published_capacity", "unspent_capacity", "candidate_total", "unreached_capacity_exhausted_total",
        "infected_rostered_rows", "infected_selected_tier_matches",
        "infected_selected_tier_mismatches", "infected_selected_tier_missing_specimen",
        "source_note",
    ]


def campaign_sequence_flags(campaign: list[dict[str, Any]]) -> dict[tuple[int, int], bool]:
    seen = set()
    sequence = {}
    ordered = sorted(campaign, key=lambda row: (int(row["host_id"]), int(row["simulated_day"])))
    for row in ordered:
        host = int(row["host_id"])
        sequence[(int(row["simulated_day"]), host)] = host in seen
        seen.add(host)
    return sequence


def selected_tier_evidence(
    rows: list[dict[str, Any]],
    infected_rows: list[dict[str, Any]],
    day: int,
) -> dict[str, int]:
    specimen_tiers = {
        (int(row["simulated_day"]), int(row["host_id"])): row.get("tier")
        for row in rows
        if row.get("channel") == "campaign"
    }
    selected_rows = [
        row for row in infected_rows
        if int(row["simulated_day"]) == day and row.get("selected_tier_or_empty")
    ]
    comparisons = [specimen_tiers.get((day, int(row["host_id"]))) for row in selected_rows]
    return {
        "infected_rostered_rows": len(selected_rows),
        "infected_selected_tier_matches": sum(
            1 for row, tier in zip(selected_rows, comparisons, strict=True)
            if tier == row.get("selected_tier_or_empty")
        ),
        "infected_selected_tier_mismatches": sum(
            1 for row, tier in zip(selected_rows, comparisons, strict=True)
            if tier is not None and tier != row.get("selected_tier_or_empty")
        ),
        "infected_selected_tier_missing_specimen": sum(1 for tier in comparisons if tier is None),
    }


def reconciliation_row(
    *,
    seed: int,
    day: int,
    rows: list[dict[str, Any]],
    campaign: list[dict[str, Any]],
    infected_rows: list[dict[str, Any]],
    sequence: dict[tuple[int, int], bool],
    roster: dict[str, Any],
    source: dict[str, Any],
) -> dict[str, Any]:
    day_rows = [row for row in campaign if int(row["simulated_day"]) == day]
    first = [row for row in day_rows if not row.get("prior_negative_specimen")]
    retest = [row for row in day_rows if row.get("prior_negative_specimen")]
    tier_evidence = selected_tier_evidence(rows, infected_rows, day)
    return {
        "seed": seed,
        "voyage_day": day,
        "calendar_date": calendar_date(day),
        "host_total": roster["host_total"],
        "declared_capacity": roster["declared_capacity"],
        "campaign_specimens": len(day_rows),
        "first_specimens": len(first),
        "retests_after_any_prior_negative": len(retest),
        "campaign_sequence_first": sum(1 for row in day_rows if not sequence[(day, int(row["host_id"]))]),
        "campaign_sequence_repeat": sum(1 for row in day_rows if sequence[(day, int(row["host_id"]))]),
        "positive_specimens": sum(1 for row in day_rows if row.get("assay_positive")),
        "positive_first_specimens": sum(1 for row in first if row.get("assay_positive")),
        "positive_retests": sum(1 for row in retest if row.get("assay_positive")),
        "passenger_specimens": role_count(day_rows, "passenger"),
        "crew_specimens": role_count(day_rows, "crew"),
        "tier_counts": json.dumps(dict(Counter(row.get("tier") for row in day_rows)), sort_keys=True),
        "indication_counts": json.dumps(dict(Counter(row.get("indication") for row in day_rows)), sort_keys=True),
        "counted_in_published_capacity": sum(1 for row in day_rows if row.get("counted_in_published_capacity")),
        "unspent_capacity": roster["unspent_capacity"],
        "candidate_total": roster["candidate_total"],
        "unreached_capacity_exhausted_total": roster["unreached_capacity_exhausted_total"],
        **tier_evidence,
        "source_note": f"{source.get('availability', '')}; {source.get('label', '')}",
    }


def build_reconciliation(config: ExtractConfig) -> Path:
    sources = source_rows(config.repo_root)
    meta = GROUPS["elig_expand_01_theta1e9_record_control"]
    payloads = load_group(
        config.artifact_root,
        meta["dir"],
        expected_theta=meta["theta"],
        expected_arm_id=meta["arm_id"],
        expected_cpu_family=meta.get("cpu_family"),
        expected_replica_index=meta.get("replica_index"),
    )
    output_rows = []
    for seed, cell in sorted(payloads.items()):
        rows = specimen_rows(cell.payload)
        infected_rows = infected_roster_rows(cell.payload)
        campaign = [row for row in rows if row.get("channel") == "campaign" and int(row["simulated_day"]) <= 31]
        if len(campaign) != EXPECTED_PREWAVE_CAMPAIGN_SPECIMENS:
            raise ValueError(
                f"seed {seed} pre-wave campaign specimens {len(campaign)} != {EXPECTED_PREWAVE_CAMPAIGN_SPECIMENS}",
            )
        sequence = campaign_sequence_flags(campaign)
        rosters = roster_by_day(cell.payload)
        for day in sorted({int(row["simulated_day"]) for row in campaign}):
            output_rows.append(reconciliation_row(
                seed=seed,
                day=day,
                rows=rows,
                campaign=campaign,
                infected_rows=infected_rows,
                sequence=sequence,
                roster=rosters[day],
                source=sources.get(day, {}),
            ))
    outpath = config.output_dir / "dp_union_02_prewave_reconciliation.csv"
    write_csv(outpath, reconciliation_fieldnames(), output_rows)
    return outpath


def canonical_reference_hashes(repo_root: Path) -> dict[str, dict[int, str]]:
    """Per-artifact hashes published in the canonical OBS/ELIG readouts."""
    out: dict[str, dict[int, str]] = {}
    obs_path = repo_root / "docs/covid/dp_union_02_obs_attrib_02_readout.json"
    obs = json.loads(obs_path.read_text(encoding="utf-8"))
    out["obs_attrib_02_theta1e9_union_niid"] = {
        int(cell["seed"]): str(cell["artifact_sha256"])
        for cell in obs["measurement"]["cells"]
        if theta_matches(cell["theta"], "1e9")
        and int(cell["replica_index"]) == 0
        and cell["cpu_family"] == "c6i"
    }
    elig_path = repo_root / "docs/covid/dp_union_02_elig_expand_01_readout.json"
    elig = json.loads(elig_path.read_text(encoding="utf-8"))
    out["elig_expand_01_theta1e9_record_control"] = {
        int(cell["seed"]): str(cell["sha256"])
        for cell in elig["measurement_artifact_inventory"]
        if cell["arm_id"] == "record_control"
        and int(cell["replica_index"]) == 0
        and cell["cpu_family"] == "c6i"
    }
    for family, hashes in out.items():
        if set(hashes) != set(SEEDS):
            raise ValueError(f"canonical readout for {family} does not cover exactly the frozen seeds")
    return out


def provenance_fieldnames() -> list[str]:
    return [
        "artifact_family", "theta", "seed", "arm_id", "local_file", "canonical_s3_uri", "local_sha256",
        "canonical_readout_sha256", "canonical_readout_sha256_match",
        "execution_image_digest", "engine_git_sha", "execution_metadata_source", "cpu_family", "batch_job_id",
        "specimen_provenance", "reach_provenance",
    ]


def provenance_row(
    family: str,
    meta: dict[str, str],
    seed: int,
    cell: LoadedCell,
    canonical_sha256: str | None,
) -> dict[str, Any]:
    payload = cell.payload
    execution = payload.get("execution_provenance") or {}
    local_sha256 = sha256_file(cell.path)
    return {
        "artifact_family": family,
        "theta": meta["theta"],
        "seed": seed,
        "arm_id": payload["cell"].get("arm_id"),
        "local_file": cell.path.name,
        "canonical_s3_uri": (
            f"{ARTIFACT_BUCKET_URI}{meta['s3_prefix']}{meta['canonical_prefix']}/{cell.path.name}"
        ),
        "local_sha256": local_sha256,
        "canonical_readout_sha256": canonical_sha256 or "",
        "canonical_readout_sha256_match": (
            canonical_sha256 == local_sha256 if canonical_sha256 else ""
        ),
        "execution_image_digest": meta["image_digest"],
        "engine_git_sha": meta["engine_git_sha"],
        "execution_metadata_source": meta["metadata_source"],
        "cpu_family": execution.get("expected_cpu_family", ""),
        "batch_job_id": (execution.get("batch") or {}).get("job_id", ""),
        "specimen_provenance": bool(payload.get("observation_provenance")),
        "reach_provenance": bool(payload.get("reach_provenance")),
    }


def build_provenance(config: ExtractConfig) -> Path:
    reference_hashes = canonical_reference_hashes(config.repo_root)
    rows = []
    for family, meta, seed, cell in iter_group_cells(config):
        canonical_sha256 = reference_hashes.get(family, {}).get(seed)
        row = provenance_row(family, meta, seed, cell, canonical_sha256)
        if canonical_sha256 and row["local_sha256"] != canonical_sha256:
            raise ValueError(f"{family} seed {seed} sha256 does not match the canonical readout")
        rows.append(row)
    expected_rows = len(GROUPS) * len(SEEDS)
    if len(rows) != expected_rows:
        raise ValueError(f"provenance row count {len(rows)} != {expected_rows}")
    outpath = config.output_dir / "dp_union_02_artifact_provenance.csv"
    write_csv(outpath, provenance_fieldnames(), rows)
    return outpath


def main() -> None:
    config = parse_args()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    for path in (build_provenance(config), build_calendar(config), build_reconciliation(config)):
        print(path)


if __name__ == "__main__":
    main()
