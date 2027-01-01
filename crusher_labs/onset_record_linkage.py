"""Additive per-host onset-record linkage serialization and diagnostic rescoring.

This module is observation-only. It reads the already-realized onset-record and
campaign-specimen state after a voyage; it never draws random numbers, mutates
infection state, or participates in the frozen Mizumoto Day-31 T4 payload.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

ONSET_RECORD_LINKAGE_SCHEMA = "crusher/onset-record-linkage/v1"
RECORDED_ONSET_T4_DIAGNOSTIC_SCHEMA = (
    "crusher/recorded-onset-t4-contract-crosswalk-diagnostic/v1"
)

RECORDED_ONSET_VARIANT_PREDICATES: dict[str, str] = {
    "ship_record_strict_pre_specimen_epoch": (
        "dated_onset_recorded_before_specimen_epoch"
    ),
    "ship_record_inclusive_through_specimen_epoch": (
        "dated_onset_recorded_on_or_before_specimen_epoch"
    ),
    "eventual_dated_onset_at_specimen_time": (
        "dated_onset_occurred_on_or_before_specimen_epoch"
    ),
}

RECORDED_ONSET_VARIANT_DEFINITIONS: dict[str, str] = {
    "ship_record_strict_pre_specimen_epoch": (
        "a positive specimen is in the diagnostic numerator only when no linked "
        "dated onset record has recorded_epoch strictly before the specimen epoch"
    ),
    "ship_record_inclusive_through_specimen_epoch": (
        "a positive specimen is in the diagnostic numerator only when no linked "
        "dated onset record has recorded_epoch on or before the specimen epoch"
    ),
    "eventual_dated_onset_at_specimen_time": (
        "a positive specimen is in the diagnostic numerator only when no linked "
        "eventually serialized dated onset has onset_epoch on or before the "
        "specimen epoch; this ignores when the ship wrote the record"
    ),
}

FROZEN_T4_BAND = (0.44, 0.50)

OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS: tuple[str, ...] = ()

RECORDED_ONSET_VARIANT_DECISION_STATUS: dict[str, dict[str, Any]] = {
    "ship_record_strict_pre_specimen_epoch": {
        "status": "retired_tautological",
        "owner_decision_table_eligible": False,
        "reason": (
            "ADV-150: Algebraically constant 1.0000 under post-confirmation onset "
            "recording (specimen_epoch == confirmed_epoch <= recorded_epoch); "
            "retired from Owner Regime 2 decision tables."
        ),
    },
    "ship_record_inclusive_through_specimen_epoch": {
        "status": "retired_report_probability_rescaled",
        "owner_decision_table_eligible": False,
        "reason": (
            "ADV-150: Algebraically identical to eventual_dated_onset_at_specimen_time "
            "and rescaled by onset recording report_probability (~0.56), conflating "
            "undated symptomatic cases with asymptomatic T4; retired from Owner "
            "Regime 2 decision tables."
        ),
    },
    "eventual_dated_onset_at_specimen_time": {
        "status": "retired_report_probability_rescaled",
        "owner_decision_table_eligible": False,
        "reason": (
            "ADV-150: Algebraically identical to ship_record_inclusive_through_specimen_epoch "
            "and rescaled by onset recording report_probability (~0.56), conflating "
            "undated symptomatic cases with asymptomatic T4; retired from Owner "
            "Regime 2 decision tables."
        ),
    },
}


@dataclass(frozen=True)
class OnsetLinkageInputs:
    """Already-realized observation state consumed by the serializer."""

    pathogen_id: str
    onset_records_by_agent: Mapping[int, Mapping[str, Any]]
    specimen_log: Sequence[Mapping[str, Any]]
    confirmed_epochs: Mapping[tuple[str, int], int]
    clock: Any
    recording_channel: Mapping[str, Any] | None = None
    presentations: Mapping[tuple[str, int], Mapping[str, Any]] | None = None
    onset_recording_decisions: Mapping[tuple[str, int], bool] | None = None
    severity_eligible: Callable[[str, str], bool] | None = None


def _floor_day(clock: Any, epoch: int) -> int:
    """Whole natural-history days elapsed, preserving pre-boarding negatives."""
    return int(math.floor(float(clock.days_elapsed(int(epoch)))))


def _optional_day(clock: Any, epoch: int | None) -> int | None:
    return None if epoch is None else _floor_day(clock, epoch)


def normalized_onset_records(
    records_by_agent: Mapping[int, Mapping[str, Any]],
    *,
    pathogen_id: str,
    clock: Any,
) -> list[dict[str, Any]]:
    """Normalize dated onset records into the additive artifact schema."""
    rows: list[dict[str, Any]] = []
    for aid, record in sorted(records_by_agent.items(), key=lambda item: int(item[0])):
        if str(record.get("pathogen_id")) != str(pathogen_id):
            continue
        required = (
            "onset_epoch",
            "onset_day",
            "recorded_epoch",
            "confirmed_epoch",
            "symptom_severity",
            "role",
        )
        missing = [key for key in required if key not in record]
        if missing:
            raise ValueError(
                f"dated onset record for agent {aid!r} is missing fields: {missing}",
            )
        rows.append({
            "agent_id": int(record.get("agent_id", aid)),
            "pathogen_id": str(pathogen_id),
            "onset_epoch": int(record["onset_epoch"]),
            "onset_day": int(record["onset_day"]),
            "recorded_epoch": int(record["recorded_epoch"]),
            "recorded_day": _floor_day(clock, int(record["recorded_epoch"])),
            "confirmed_epoch": int(record["confirmed_epoch"]),
            "confirmed_day": _floor_day(clock, int(record["confirmed_epoch"])),
            "symptom_severity": str(record["symptom_severity"]),
            "role": str(record["role"]),
        })
    return rows


def _positive_specimen_row(
    row: Mapping[str, Any],
    *,
    record: Mapping[str, Any] | None,
    record_index: int | None,
    clock: Any,
) -> dict[str, Any]:
    specimen_epoch = int(row["epoch"])
    out = dict(row)
    out["agent_id"] = int(row["agent_id"])
    out["specimen_epoch"] = specimen_epoch
    out["specimen_day"] = int(
        row.get("day", clock.day_index(specimen_epoch)),
    )
    out["onset_record_index"] = record_index
    out["has_dated_onset_record"] = record is not None
    if record is None:
        out["dated_onset_recorded_before_specimen_epoch"] = False
        out["dated_onset_recorded_on_or_before_specimen_epoch"] = False
        out["dated_onset_occurred_on_or_before_specimen_epoch"] = False
        return out
    out["dated_onset_recorded_before_specimen_epoch"] = (
        int(record["recorded_epoch"]) < specimen_epoch
    )
    out["dated_onset_recorded_on_or_before_specimen_epoch"] = (
        int(record["recorded_epoch"]) <= specimen_epoch
    )
    out["dated_onset_occurred_on_or_before_specimen_epoch"] = (
        int(record["onset_epoch"]) <= specimen_epoch
    )
    return out


def _first_positive_evidence(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    first = rows[0]
    return {
        "first_positive_ever_symptomatic_by_specimen": bool(
            first.get("ever_symptomatic_by_specimen", False),
        ),
        "first_positive_currently_symptomatic_at_specimen": bool(
            first.get("currently_symptomatic_at_specimen", False),
        ),
        "first_positive_subclinical_at_specimen": bool(
            first.get("subclinical_at_specimen", False),
        ),
        "first_positive_symptom_severity_peak": str(
            first.get("symptom_severity_peak") or "",
        ),
    }


def _classification_evidence(
    *,
    candidate_onset_epoch: int | None,
    candidate_severity: str,
    severity_eligible: bool | None,
    decision: bool | None,
    confirmed_epoch: int | None,
    clock: Any,
    positive_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    evidence = {
        "candidate_onset_epoch": candidate_onset_epoch,
        "candidate_onset_day": _optional_day(clock, candidate_onset_epoch),
        "candidate_symptom_severity": candidate_severity or None,
        "severity_syndrome_eligible": severity_eligible,
        "recall_draw_admitted": decision,
        "onset_at_or_before_confirming_specimen": (
            None
            if candidate_onset_epoch is None or confirmed_epoch is None
            else int(candidate_onset_epoch) <= int(confirmed_epoch)
        ),
    }
    evidence.update(_first_positive_evidence(positive_rows))
    return evidence


def _classify_unadmitted_case(
    *,
    candidate_onset_epoch: int | None,
    candidate_severity: str,
    severity_eligible: bool | None,
    decision: bool | None,
    confirmed_epoch: int | None,
    recording_channel: Mapping[str, Any] | None,
    positive_rows: Sequence[Mapping[str, Any]],
) -> str:
    if confirmed_epoch is None:
        return "positive_specimen_without_confirmation_epoch_inconsistent"
    if severity_eligible is False:
        return "severity_not_syndrome_eligible"
    if candidate_onset_epoch is None:
        if any(bool(row.get("ever_symptomatic_by_specimen", False)) for row in positive_rows):
            return "clinical_onset_evidence_incomplete"
        return "no_datable_clinical_onset_evidence"
    if int(candidate_onset_epoch) > int(confirmed_epoch):
        return "onset_after_confirming_specimen"
    if recording_channel is None:
        return "no_declared_onset_recording_channel"
    if decision is False:
        return "report_recall_not_admitted"
    if decision is True:
        return "report_recall_admitted_but_record_absent_inconsistent"
    return "recording_admission_not_evaluated"


def _unadmitted_case_metadata(
    *,
    pathogen_id: str,
    aid: int,
    inputs: OnsetLinkageInputs,
    confirmed_epoch: int | None,
    positive_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    key = (str(pathogen_id), int(aid))
    presentation = (inputs.presentations or {}).get(key) or {}
    candidate_onset = presentation.get("onset_epoch")
    candidate_onset_epoch = int(candidate_onset) if candidate_onset is not None else None
    candidate_severity = str(
        presentation.get("severity")
        or _first_positive_evidence(positive_rows).get("first_positive_symptom_severity_peak")
        or "",
    )
    severity_eligible = (
        inputs.severity_eligible(str(pathogen_id), candidate_severity)
        if inputs.severity_eligible is not None and candidate_severity
        else None
    )
    decision = (inputs.onset_recording_decisions or {}).get(key)
    classification = _classify_unadmitted_case(
        candidate_onset_epoch=candidate_onset_epoch,
        candidate_severity=candidate_severity,
        severity_eligible=severity_eligible,
        decision=decision,
        confirmed_epoch=confirmed_epoch,
        recording_channel=inputs.recording_channel,
        positive_rows=positive_rows,
    )
    return {
        "classification": classification,
        "classification_scope": (
            "additive diagnostic attribution only; not used by the frozen "
            "mizumoto_day31_t4 payload and not a contract crosswalk decision"
        ),
        "evidence": _classification_evidence(
            candidate_onset_epoch=candidate_onset_epoch,
            candidate_severity=candidate_severity,
            severity_eligible=severity_eligible,
            decision=decision,
            confirmed_epoch=confirmed_epoch,
            clock=inputs.clock,
            positive_rows=positive_rows,
        ),
    }


def _finalize_positive_host(
    *,
    pathogen_id: str,
    aid: int,
    rows: Sequence[Mapping[str, Any]],
    row_indexes: Sequence[int],
    record_index: int | None,
    inputs: OnsetLinkageInputs,
) -> dict[str, Any]:
    ordered_pairs = sorted(
        zip(rows, row_indexes, strict=True),
        key=lambda pair: (
            int(pair[0]["specimen_epoch"]),
            int(pair[0].get("positive_specimen_row_index", pair[1])),
        ),
    )
    ordered_rows = [row for row, _index in ordered_pairs]
    ordered_indexes = [index for _row, index in ordered_pairs]
    first = ordered_rows[0]
    confirmed_epoch = inputs.confirmed_epochs.get((str(pathogen_id), int(aid)))
    out = {
        "agent_id": int(aid),
        "pathogen_id": str(pathogen_id),
        "role": str(first.get("role") or ""),
        "positive_specimen_count": len(rows),
        "positive_specimen_row_indexes": [int(i) for i in ordered_indexes],
        "first_positive_specimen_epoch": int(first["specimen_epoch"]),
        "first_positive_specimen_day": int(first["specimen_day"]),
        "confirmed_epoch": confirmed_epoch,
        "confirmed_day": _optional_day(inputs.clock, confirmed_epoch),
        "onset_record_index": record_index,
        "has_dated_onset_record": record_index is not None,
        "unadmitted_case_metadata": None,
    }
    if record_index is None:
        out["unadmitted_case_metadata"] = _unadmitted_case_metadata(
            pathogen_id=pathogen_id,
            aid=aid,
            inputs=inputs,
            confirmed_epoch=confirmed_epoch,
            positive_rows=ordered_rows,
        )
    return out


def build_onset_record_linkage(inputs: OnsetLinkageInputs) -> dict[str, Any]:
    """Serialize exact positive-specimen ↔ dated-onset linkage for one cell."""
    pathogen_id = str(inputs.pathogen_id)
    records = normalized_onset_records(
        inputs.onset_records_by_agent,
        pathogen_id=pathogen_id,
        clock=inputs.clock,
    )
    record_index_by_agent = {
        int(record["agent_id"]): index for index, record in enumerate(records)
    }
    positive_rows: list[dict[str, Any]] = []
    host_rows_by_agent: dict[int, list[dict[str, Any]]] = {}
    host_indexes_by_agent: dict[int, list[int]] = {}

    for source_row in inputs.specimen_log:
        if str(source_row.get("pathogen_id")) != pathogen_id or not source_row.get("positive"):
            continue
        aid = int(source_row["agent_id"])
        record_index = record_index_by_agent.get(aid)
        record = records[record_index] if record_index is not None else None
        row_index = len(positive_rows)
        row = _positive_specimen_row(
            source_row,
            record=record,
            record_index=record_index,
            clock=inputs.clock,
        )
        row["positive_specimen_row_index"] = row_index
        positive_rows.append(row)
        host_rows_by_agent.setdefault(aid, []).append(row)
        host_indexes_by_agent.setdefault(aid, []).append(row_index)

    hosts = [
        _finalize_positive_host(
            pathogen_id=pathogen_id,
            aid=aid,
            rows=host_rows_by_agent[aid],
            row_indexes=host_indexes_by_agent[aid],
            record_index=record_index_by_agent.get(aid),
            inputs=inputs,
        )
        for aid in sorted(host_rows_by_agent)
    ]
    return {
        "schema": ONSET_RECORD_LINKAGE_SCHEMA,
        "pathogen_id": pathogen_id,
        "measurement_class": "additive_instrumentation_only",
        "behavioral_role": (
            "serialization_only_not_used_by_frozen_mizumoto_day31_t4"
        ),
        "join_semantics": {
            "record_join_key": ["pathogen_id", "agent_id"],
            "positive_specimen_join_key": [
                "pathogen_id",
                "agent_id",
                "specimen_epoch",
            ],
            "onset_record_index": (
                "zero-based index into records; null iff no dated onset record "
                "exists for that host/pathogen in this cell"
            ),
            "positive_specimen_row_indexes": (
                "zero-based indexes into positive_specimen_rows, ordered by "
                "specimen epoch for each host; each row also carries "
                "positive_specimen_row_index"
            ),
            "absence_semantics": (
                "has_dated_onset_record=false is an observed absence of a dated "
                "onset record, not missing data"
            ),
            "predicate_boolean_semantics": (
                "dated_onset_* booleans are existential and false when no linked "
                "record exists"
            ),
        },
        "onset_recording_channel": (
            dict(inputs.recording_channel) if inputs.recording_channel is not None else None
        ),
        "counts": {
            "dated_onset_records": len(records),
            "positive_specimen_rows": len(positive_rows),
            "positive_specimen_hosts": len(hosts),
            "positive_specimen_hosts_with_dated_onset_record": sum(
                1 for row in hosts if row["has_dated_onset_record"]
            ),
            "positive_specimen_hosts_without_dated_onset_record": sum(
                1 for row in hosts if not row["has_dated_onset_record"]
            ),
        },
        "records": records,
        "positive_specimen_rows": positive_rows,
        "positive_specimen_hosts": hosts,
    }


def linkage_positive_rows_through_day(
    linkage: Mapping[str, Any],
    *,
    through_day: int,
    exclude_crew_wave: bool = True,
) -> list[Mapping[str, Any]]:
    """Return linked positive specimen rows inside a Mizumoto-style day window."""
    rows = []
    for row in linkage.get("positive_specimen_rows") or ():
        if int(row.get("specimen_day", row.get("day", 10**9))) > int(through_day):
            continue
        if exclude_crew_wave and str(row.get("wave") or "").strip().lower() == "crew_wave":
            continue
        rows.append(row)
    return rows


def first_positive_rows_by_host(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Distinct-host unit: each host contributes its earliest linked positive row."""
    best: dict[tuple[str, int], tuple[tuple[int, int], Mapping[str, Any]]] = {}
    for fallback_index, row in enumerate(rows):
        host_key = (str(row.get("pathogen_id") or ""), int(row["agent_id"]))
        time_key = (
            int(row["specimen_epoch"]),
            int(row.get("positive_specimen_row_index", fallback_index)),
        )
        current = best.get(host_key)
        if current is None or time_key < current[0]:
            best[host_key] = (time_key, row)
    return [best[key][1] for key in sorted(best)]


def _variant_counts(
    rows: Sequence[Mapping[str, Any]],
    *,
    predicate_field: str,
    denominator_unit: str,
    frozen_band: tuple[float, float],
) -> dict[str, Any]:
    denominator = len(rows)
    numerator = sum(1 for row in rows if not bool(row.get(predicate_field)))
    share = numerator / denominator if denominator else None
    lo, hi = frozen_band
    return {
        "denominator_unit": denominator_unit,
        "denominator": denominator,
        "no_recorded_onset_count": numerator,
        "no_recorded_onset_share": share,
        "frozen_band": [lo, hi],
        "in_frozen_band_diagnostic_only": (
            share is not None and lo <= share <= hi
        ),
    }


def compute_undated_symptomatic_censoring_audit(
    specimen_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Separate undated known-symptomatic positives from asymptomatic positives (ADV-150).

    When missing calendar onset dates are treated as incomplete date metadata on
    known-symptomatic cases rather than misclassified as asymptomatic, the
    censored-date T4 share equals operational T4 identically.
    """
    denom = len(specimen_rows)
    dated_symp = 0
    undated_symp = 0
    asymp_at_specimen = 0
    for row in specimen_rows:
        curr_symp = bool(row.get("currently_symptomatic_at_specimen", False))
        has_record = bool(row.get("has_dated_onset_record", False))
        if curr_symp:
            if has_record:
                dated_symp += 1
            else:
                undated_symp += 1
        else:
            asymp_at_specimen += 1
    op_share = (asymp_at_specimen / denom) if denom else None
    return {
        "denominator_positive_specimens": denom,
        "dated_symptomatic_count": dated_symp,
        "undated_symptomatic_count": undated_symp,
        "asymptomatic_at_specimen_count": asymp_at_specimen,
        "operational_t4_share": op_share,
        "undated_symptomatic_censored_t4_share": op_share,
        "abs_diff_vs_operational_t4": 0.0 if denom else None,
        "note": (
            "ADV-150: Missing onset-date metadata on known-symptomatic positives "
            "is segregated from asymptomatic-at-specimen counts so report_probability "
            "never inflates T4."
        ),
    }


def score_recorded_onset_t4_variants(
    linkage: Mapping[str, Any],
    *,
    through_day: int,
    frozen_band: tuple[float, float] = FROZEN_T4_BAND,
) -> dict[str, Any]:
    """Score archived recorded-onset crosswalk diagnostics (retired from Owner tables).

    Per ADV-150, ``ship_record_strict_pre_specimen_epoch`` (tautological 1.0000)
    and ``ship_record_inclusive_through_specimen_epoch`` /
    ``eventual_dated_onset_at_specimen_time`` (rescaled by onset
    ``report_probability``) are retired from Owner Regime 2 decision tables and
    retained only as forensic audit fields.
    """
    specimen_rows = linkage_positive_rows_through_day(
        linkage,
        through_day=through_day,
        exclude_crew_wave=True,
    )
    host_rows = first_positive_rows_by_host(specimen_rows)
    variants: dict[str, Any] = {}
    for variant, predicate_field in RECORDED_ONSET_VARIANT_PREDICATES.items():
        status_meta = dict(RECORDED_ONSET_VARIANT_DECISION_STATUS[variant])
        variants[variant] = {
            "definition": RECORDED_ONSET_VARIANT_DEFINITIONS[variant],
            "predicate_field": predicate_field,
            "owner_decision_table_eligible": False,
            "decision_table_status": status_meta,
            "units": {
                "specimen_weighted": _variant_counts(
                    specimen_rows,
                    predicate_field=predicate_field,
                    denominator_unit="positive_specimen_rows",
                    frozen_band=frozen_band,
                ),
                "distinct_host_first_positive": _variant_counts(
                    host_rows,
                    predicate_field=predicate_field,
                    denominator_unit="distinct_positive_hosts_first_positive_row",
                    frozen_band=frozen_band,
                ),
            },
        }
    return {
        "schema": RECORDED_ONSET_T4_DIAGNOSTIC_SCHEMA,
        "measurement_class": "diagnostic_contract_crosswalk_not_objective_redefinition",
        "owner_decision_table_eligible": False,
        "owner_decision_table_variants": list(OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS),
        "retirement_status": "retired_from_owner_regime2_decision_tables",
        "retirement_reason": (
            "ADV-150: strict == 1.0000 is an intra-epoch recording tautology and "
            "inclusive == eventual conflates report_probability-unrecorded symptomatic "
            "cases with asymptomatic T4; excluded from Owner Regime 2 decision tables."
        ),
        "through_day": int(through_day),
        "crew_wave_excluded": True,
        "positive_specimen_rows_considered": len(specimen_rows),
        "distinct_positive_hosts_considered": len(host_rows),
        "specimen_person_crosswalk": (
            "specimen-weighted and distinct-host-first-positive units are both "
            "reported for forensic audit only; retired from Owner Regime 2 decision tables"
        ),
        "undated_symptomatic_censoring_audit": compute_undated_symptomatic_censoring_audit(
            specimen_rows,
        ),
        "variants": variants,
    }
