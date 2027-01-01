#!/usr/bin/env python3
"""Fail-closed artifact/provenance validator for Iteration 1.2 COVID evidence."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.iteration12_paired_exploratory_v1 import (  # noqa: E402
    ARM_ID,
    CAMPAIGN_ID,
    EPOCH_DURATION_HOURS,
    OBSERVATION_SPECIMEN_TUPLE_SCHEMA,
    PATHOGEN_ID,
    PRODUCTION_NUM_EPOCHS,
    SATURATION_CANARY_AGGREGATION_CONTRACT,
)
from campaigns.covid.iteration12_paired_exploratory_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.iteration12_paired_exploratory_v1.runner import (  # noqa: E402
    DEFAULT_ITERATION12_DESIGN_REL,
    iteration12_design_sha256,
    load_iteration12_design,
    validate_iteration12_design_constants,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    HEX64_RE,
    campaign_execution_pin_errors,
    canonical_args_sha256,
    validate_execution_provenance,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _cell_contract_issues,
    _cell_seed,
    _required_berthing_namespace_issues,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    _canary_multiday_errors,
    _canary_multiday_evidence,
    _platform_witness_errors,
    _scientific_payload_sha256,
    _scientifically_active,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    extract_cell_cohort_forward_generation_time,
    extract_cell_realized_generation_time,
    summarize_specimen_log_by_role,
)

DEFAULT_ITERATION12_CAMPAIGN_REL = "campaigns/covid/iteration12_paired_exploratory_v1/campaign.json"
_MODES = {"operational", "scientific_canary", "full_production"}
_FORBIDDEN_HOLDOUT_TOKENS = ("covid.H5", "covid.T3", "attack_infections_band", "GM-BLIND-VAL-02")


def _load_json(path: Path) -> dict[str, Any]:
    payload = strict_json_loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: not a JSON object")
    return payload


def _load_campaign(path: Path) -> dict[str, Any]:
    return _load_json(path)


def _static_design_errors(design: Mapping[str, Any]) -> list[str]:
    try:
        validate_iteration12_design_constants(design)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        return [str(exc)]
    return []


def _static_pin_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors = campaign_execution_pin_errors(campaign)
    tree_sha = campaign.get("engine_tree_sha256")
    if not isinstance(tree_sha, str) or not HEX64_RE.fullmatch(tree_sha):
        errors.append("campaign engine_tree_sha256 is not a pinned 64-lowercase-hex tree hash")
    return errors


def _static_scalar_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors = []
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    if campaign.get("s3_prefix") != "campaign/covid_iteration12_paired_exploratory_v1/":
        errors.append("campaign s3_prefix mismatch")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
    if campaign.get("campaign_class") != "exploratory_diagnostic":
        errors.append("campaign campaign_class is not exploratory_diagnostic")
    if campaign.get("epochs") != PRODUCTION_NUM_EPOCHS:
        errors.append("campaign epochs do not match frozen production duration")
    for key in (
        "require_image_digest",
        "require_engine_git_sha",
        "require_engine_tree_sha256",
        "require_multiday_canary_saturation",
    ):
        if campaign.get(key) is not True:
            errors.append(f"campaign {key} must be true")
    if campaign.get("saturation_canary_min_days") != 16:
        errors.append("campaign saturation_canary_min_days is not 16")
    if campaign.get("saturation_canary_aggregation") != SATURATION_CANARY_AGGREGATION_CONTRACT:
        errors.append(
            "campaign saturation_canary_aggregation does not match the frozen cohort-median contract",
        )
    return errors


def _static_storage_errors(campaign: Mapping[str, Any]) -> list[str]:
    storage = campaign.get("storage_contract")
    if not isinstance(storage, Mapping):
        return ["campaign storage_contract missing or malformed"]
    errors = []
    if storage.get("artifact_form") != "per-cell JSON objects, not zip archives":
        errors.append("campaign storage artifact form mismatch")
    if storage.get("serialization") != (
        "pretty-printed UTF-8 per-cell JSON object with trailing newline, "
        "matching canonical entrypoint artifact formatting"
    ):
        errors.append("campaign storage serialization contract mismatch")
    return errors


def _static_canary_errors(campaign: Mapping[str, Any]) -> list[str]:
    canary = campaign.get("canary")
    if not isinstance(canary, Mapping):
        return ["campaign canary block is missing or malformed"]
    errors = []
    if canary.get("block") != "c1sym_disembark_on_end34_empirical_t2320":
        errors.append("campaign canonical scientific canary block mismatch")
    if canary.get("seeds") != 20:
        errors.append("campaign canonical scientific canary size is not 20")
    return errors


def _static_one_block_errors(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    block_id: str,
    design_block: Mapping[str, Any],
) -> list[str]:
    errors = []
    campaign_block = (campaign.get("blocks") or {}).get(block_id) or {}
    if list(campaign_block.get("seeds") or []) != list(design_block.get("seeds") or []):
        errors.append(f"{block_id}: campaign seeds differ from frozen design")
    if (campaign_block.get("args") or {}) != _expected_canonical_args_from_design(design, block_id):
        errors.append(f"{block_id}: campaign canonical args differ from frozen design")
    canonical_canary_block = "c1sym_disembark_on_end34_empirical_t2320"
    expected_canary_sizes = [20] if block_id == canonical_canary_block else []
    if list(campaign_block.get("prereceipt_canary_sizes") or []) != expected_canary_sizes:
        errors.append(f"{block_id}: prereceipt canary sizes are not {expected_canary_sizes}")
    return errors


def _static_block_errors(campaign: Mapping[str, Any], design: Mapping[str, Any]) -> list[str]:
    errors = []
    if set(campaign.get("blocks") or {}) != set(design.get("blocks") or {}):
        errors.append("campaign/design block ID sets differ")
    for block_id, design_block in (design.get("blocks") or {}).items():
        errors.extend(_static_one_block_errors(campaign, design, block_id, design_block))
    return errors


def _static_execution_lock_errors(campaign: Mapping[str, Any], design: Mapping[str, Any]) -> list[str]:
    lock = campaign.get("execution_lock")
    if not isinstance(lock, Mapping):
        return ["campaign execution_lock missing or malformed"]
    errors = []
    expected_single = {block_id: [0] for block_id in (design.get("blocks") or {})}
    if lock.get("authorized_single_child_canaries") != expected_single:
        errors.append("execution_lock authorized single-child canaries mismatch")
    expected_arrays = {"c1sym_disembark_on_end34_empirical_t2320": [20]}
    if lock.get("authorized_canary_arrays") != expected_arrays:
        errors.append("execution_lock authorized canary arrays mismatch")
    if lock.get("production_fanout_authorized") is not True:
        errors.append("execution_lock production_fanout_authorized must remain true")
    if lock.get("submission_blocked_until_image_digest_and_engine_git_sha_are_pinned") is not True:
        errors.append("execution_lock pre-pin submission block must remain true")
    if lock.get("engine_tree_sha256_pin_required") is not True:
        errors.append("execution_lock engine_tree_sha256_pin_required must remain true")
    return errors


def _static_errors(campaign: Mapping[str, Any], design: Mapping[str, Any]) -> list[str]:
    errors = []
    errors.extend(_static_design_errors(design))
    errors.extend(_static_pin_errors(campaign))
    errors.extend(_static_scalar_errors(campaign))
    errors.extend(_static_storage_errors(campaign))
    errors.extend(_static_canary_errors(campaign))
    errors.extend(_static_block_errors(campaign, design))
    errors.extend(_static_execution_lock_errors(campaign, design))
    return errors


def _valid_short_incubation_threshold(raw: Any) -> bool:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return False
    return math.isclose(float(raw), 3.5, rel_tol=0.0, abs_tol=1e-12)


def _short_incubation_counts(value: Mapping[str, Any], label: str) -> tuple[list[str], dict[str, int]]:
    issues = []
    counts = {}
    for key in (
        "n_edges",
        "n_edges_with_known_source_incubation",
        "n_edges_missing_source_incubation",
        "n_short_incubation_source_edges",
    ):
        item = value.get(key)
        if isinstance(item, bool) or not isinstance(item, int) or item < 0:
            issues.append(f"{label} {key} malformed")
        else:
            counts[key] = item
    return issues, counts


def _short_incubation_arithmetic_issues(
    value: Mapping[str, Any],
    counts: Mapping[str, int],
    label: str,
) -> list[str]:
    if len(counts) != 4:
        return []
    issues = []
    known = counts["n_edges_with_known_source_incubation"]
    if known + counts["n_edges_missing_source_incubation"] != counts["n_edges"]:
        issues.append(f"{label} incubation coverage counts do not sum to edges")
    if counts["n_short_incubation_source_edges"] > known:
        issues.append(f"{label} short-incubation count exceeds known-incubation edges")
    share = value.get("contributor_share")
    if known == 0 and share is not None:
        issues.append(f"{label} contributor share is non-null without known incubation")
    if known:
        expected = counts["n_short_incubation_source_edges"] / known
        valid_share = (
            isinstance(share, (int, float))
            and not isinstance(share, bool)
            and math.isclose(float(share), expected, rel_tol=0.0, abs_tol=1e-12)
        )
        if not valid_share:
            issues.append(f"{label} contributor share inconsistent with counts")
    return issues


def _short_incubation_contract_issues(value: Any, label: str) -> list[str]:
    if not isinstance(value, Mapping):
        return [f"missing {label}"]
    issues = []
    if not _valid_short_incubation_threshold(value.get("threshold_days")):
        issues.append(f"{label} threshold is not 3.5 days")
    if value.get("coverage") not in {"no_edges", "unavailable", "partial", "complete"}:
        issues.append(f"{label} coverage enum malformed")
    count_issues, counts = _short_incubation_counts(value, label)
    issues.extend(count_issues)
    issues.extend(_short_incubation_arithmetic_issues(value, counts, label))
    return issues


def _iteration12_berthing_issues(cell: Mapping[str, Any]) -> list[str]:
    witness = cell.get("regime1_witness")
    if not isinstance(witness, Mapping):
        return []
    return _required_berthing_namespace_issues(witness)


def _crew_berthing_end_state_issues(cell: Mapping[str, Any]) -> list[str]:
    witness = cell.get("regime1_witness")
    if not isinstance(witness, Mapping):
        return []
    state = witness.get("quarantine_crew_berthing_end_state")
    if not isinstance(state, Mapping):
        return []
    issues = []
    if state.get("schema") != "crusher/crew-berthing-end-state/v1":
        issues.append("crew-berthing end-state schema mismatch")
    berths = state.get("berths_held")
    if isinstance(berths, bool) or not isinstance(berths, int) or berths < 0:
        issues.append("crew-berthing berths_held malformed")
        berths = None
    restored = state.get("restored_epoch")
    if restored is not None and (isinstance(restored, bool) or not isinstance(restored, int) or restored < 0):
        issues.append("crew-berthing restored_epoch malformed")
        restored = "malformed"
    active = state.get("active_at_end_of_run")
    if not isinstance(active, bool):
        issues.append("crew-berthing active_at_end_of_run malformed")
    elif isinstance(berths, int) and restored != "malformed":
        expected = bool(berths > 0 and restored is None)
        if active != expected:
            issues.append("crew-berthing active state inconsistent with berths/restored epoch")
    return issues


def _backward_gt_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    backward = cell.get("realized_generation_time_d0_15")
    if not isinstance(backward, Mapping):
        return ["missing realized_generation_time_d0_15"]
    issues = []
    if backward.get("max_day") != 15:
        issues.append("backward generation-time max_day is not 15")
    if backward.get("tree_present") is not True:
        issues.append("backward generation-time tree is absent")
    for key in ("n_total_tree_edges", "n_window_edges", "n_resolved_edges"):
        value = backward.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            issues.append(f"backward generation-time {key} malformed")
    if (
        isinstance(backward.get("n_window_edges"), int)
        and isinstance(backward.get("n_resolved_edges"), int)
        and backward.get("n_window_edges") != backward.get("n_resolved_edges")
    ):
        issues.append("backward generation-time lineage has unresolved window edges")
    for section in ("overall", "gen_1", "gen_2_plus"):
        if not isinstance(backward.get(section), Mapping):
            issues.append(f"missing backward generation-time {section} summary")
    return issues


def _forward_source_cohort_contract_issues(cohorts: Any) -> list[str]:
    if not isinstance(cohorts, Mapping) or set(cohorts) != {"imported_seed", "d0_5", "d6_10"}:
        return ["cohort-forward source cohort keys mismatch"]
    issues = []
    for cohort in ("imported_seed", "d0_5", "d6_10"):
        block = cohorts.get(cohort)
        if not isinstance(block, Mapping):
            continue
        if not isinstance(block.get("overall"), Mapping):
            issues.append(f"missing cohort-forward {cohort} overall summary")
        issues.extend(
            _short_incubation_contract_issues(
                block.get("short_incubation_source"),
                f"cohort-forward {cohort} short_incubation_source",
            ),
        )
    return issues


def _forward_gt_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    forward = cell.get("cohort_forward_generation_time")
    if not isinstance(forward, Mapping):
        return ["missing cohort_forward_generation_time"]
    issues = []
    if forward.get("schema") != "crusher/cohort-forward-generation-time/v1":
        issues.append("cohort-forward generation-time schema mismatch")
    if forward.get("follow_through_day") != 25:
        issues.append("cohort-forward follow-through day is not 25")
    if forward.get("n_unresolved_source_edges") != 0:
        issues.append("cohort-forward generation-time lineage has unresolved source edges")
    for section in ("overall", "by_target_generation"):
        if not isinstance(forward.get(section), Mapping):
            issues.append(f"missing cohort_forward_generation_time.{section}")
    issues.extend(_forward_source_cohort_contract_issues(forward.get("by_source_cohort")))
    issues.extend(
        _short_incubation_contract_issues(
            forward.get("short_incubation_source"),
            "cohort_forward_generation_time.short_incubation_source",
        ),
    )
    return issues


_VALID_SPECIMEN_INFECTION_STATUSES = {"infected", "uninfected", "recovered"}
_VALID_SPECIMEN_HOST_ROLES = {"passenger", "crew"}
_MAX_SPECIMEN_SIMULATED_DAY = int(PRODUCTION_NUM_EPOCHS * EPOCH_DURATION_HOURS / 24.0) - 1  # clock-exempt: epoch hours -> 24h validation days


def _valid_specimen_sensitivity(value: Any) -> bool:
    if value is None:
        return True
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def _valid_optional_nonnegative_int(value: Any) -> bool:
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)


def _valid_specimen_acquisition_day(value: Any) -> bool:
    return value == "uninfected" or (
        isinstance(value, int) and not isinstance(value, bool) and value >= 0
    )


def _specimen_string_field_issues(values: Mapping[str, Any], label: str) -> list[str]:
    issues = []
    for key in ("channel", "wave", "tier", "indication"):
        if not isinstance(values[key], str):
            issues.append(f"{label}.{key} is not a string")
    for key in ("channel", "tier", "indication"):
        if isinstance(values[key], str) and not values[key]:
            issues.append(f"{label}.{key} is empty")
    return issues


def _specimen_numeric_field_issues(values: Mapping[str, Any], label: str) -> list[str]:
    issues = []
    day = values["simulated_day"]
    if (
        isinstance(day, bool)
        or not isinstance(day, int)
        or not 0 <= day <= _MAX_SPECIMEN_SIMULATED_DAY
    ):
        issues.append(f"{label}.simulated_day malformed")
    host_id = values["host_id"]
    if isinstance(host_id, bool) or not isinstance(host_id, int) or host_id < 0:
        issues.append(f"{label}.host_id malformed")
    if not _valid_specimen_acquisition_day(values["infection_acquisition_day_or_uninfected"]):
        issues.append(f"{label}.infection_acquisition_day_or_uninfected malformed")
    if not _valid_optional_nonnegative_int(values["days_since_infection_at_draw"]):
        issues.append(f"{label}.days_since_infection_at_draw malformed")
    if not _valid_specimen_sensitivity(values["declared_assay_sensitivity_at_age"]):
        issues.append(f"{label}.declared_assay_sensitivity_at_age malformed")
    return issues


def _specimen_boolean_field_issues(values: Mapping[str, Any], label: str) -> list[str]:
    return [
        f"{label}.{key} is not boolean"
        for key in (
            "assay_positive",
            "already_laboratory_confirmed",
            "prior_negative_specimen",
            "counted_in_published_capacity",
        )
        if not isinstance(values[key], bool)
    ]


def _specimen_row_type_issues(index: int, row: list[Any]) -> list[str]:
    values = dict(zip(OBSERVATION_SPECIMEN_TUPLE_SCHEMA, row, strict=True))
    label = f"observation specimen row {index}"
    issues = [
        *_specimen_numeric_field_issues(values, label),
        *_specimen_string_field_issues(values, label),
        *_specimen_boolean_field_issues(values, label),
    ]
    if values["host_role"] not in _VALID_SPECIMEN_HOST_ROLES:
        issues.append(f"{label}.host_role is not passenger/crew")
    if values["infection_status"] not in _VALID_SPECIMEN_INFECTION_STATUSES:
        issues.append(f"{label}.infection_status invalid")
    return issues


def _specimen_cross_field_issues(index: int, row: list[Any]) -> list[str]:
    values = dict(zip(OBSERVATION_SPECIMEN_TUPLE_SCHEMA, row, strict=True))
    label = f"observation specimen row {index}"
    issues = []
    status = values["infection_status"]
    acquired = values["infection_acquisition_day_or_uninfected"]
    age_days = values["days_since_infection_at_draw"]
    sensitivity = values["declared_assay_sensitivity_at_age"]
    if status == "uninfected":
        if acquired != "uninfected" or age_days is not None or sensitivity is not None:
            issues.append(f"{label} uninfected provenance fields inconsistent")
    else:
        if (
            not isinstance(acquired, int)
            or isinstance(acquired, bool)
            or not isinstance(age_days, int)
            or isinstance(age_days, bool)
            or sensitivity is None
        ):
            issues.append(f"{label} infected/recovered provenance fields inconsistent")
        elif acquired > values["simulated_day"]:
            issues.append(f"{label} acquisition day is after specimen day")
    return issues


def _observation_provenance_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    provenance = cell.get("observation_provenance")
    if not isinstance(provenance, Mapping):
        return ["missing observation_provenance"]
    issues = []
    if provenance.get("pathogen_id") != PATHOGEN_ID:
        issues.append("observation provenance pathogen_id mismatch")
    schema = provenance.get("tuple_schema")
    if schema != list(OBSERVATION_SPECIMEN_TUPLE_SCHEMA):
        issues.append("observation provenance specimen tuple schema mismatch")
    specimens = provenance.get("specimens")
    if not isinstance(specimens, list):
        issues.append("observation provenance specimens malformed")
        return issues
    malformed = 0
    for index, row in enumerate(specimens):
        if not isinstance(row, list) or len(row) != len(OBSERVATION_SPECIMEN_TUPLE_SCHEMA):
            malformed += 1
            continue
        issues.extend(_specimen_row_type_issues(index, row))
        issues.extend(_specimen_cross_field_issues(index, row))
    if malformed:
        issues.append(f"{malformed} observation provenance specimen rows malformed")
    return issues


def _valid_nonnegative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _incubation_shape_issues(incubation: Any) -> list[str]:
    if not isinstance(incubation, Mapping):
        return ["infection truth incubation_days_by_agent missing or malformed"]
    bad_incubation = []
    for key, value in incubation.items():
        try:
            int(key)
        except (TypeError, ValueError):
            bad_incubation.append(key)
            continue
        valid_value = (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            and float(value) >= 0.0
        )
        if not valid_value:
            bad_incubation.append(key)
    if bad_incubation:
        return ["infection truth incubation keys/values malformed"]
    return []


def _episode_count_shape_issues(episode_counts: Any) -> list[str]:
    if not isinstance(episode_counts, Mapping):
        return ["infection truth episode_count_by_agent missing or malformed"]
    bad_counts = [
        key for key, value in episode_counts.items()
        if isinstance(value, bool) or not isinstance(value, int) or value < 1
    ]
    if bad_counts:
        return ["infection truth episode counts malformed"]
    return []


def _parsed_episode_ids(episode_counts: Mapping[str, Any]) -> tuple[set[int], bool]:
    parsed = set()
    malformed = False
    for key in episode_counts:
        try:
            parsed.add(int(key))
        except (TypeError, ValueError):
            malformed = True
    return parsed, malformed


def _episode_crosscheck_issues(
    cell: Mapping[str, Any],
    truth: Mapping[str, Any],
    episode_counts: Mapping[str, Any],
    incubation: Mapping[str, Any],
) -> list[str]:
    issues = []
    n_records = truth.get("n_infection_records")
    expected_multi = sum(
        1 for value in episode_counts.values()
        if isinstance(value, int) and not isinstance(value, bool) and value > 1
    )
    if truth.get("n_multi_episode_infection_records") != expected_multi:
        issues.append("infection truth multi-episode count mismatch")
    if _valid_nonnegative_int(n_records) and len(episode_counts) != n_records:
        issues.append("infection truth episode-record census mismatch")
    if set(incubation) - set(episode_counts):
        issues.append("infection truth incubation values lack infection-record episode metadata")
    parsed_episode_ids, malformed_keys = _parsed_episode_ids(episode_counts)
    if malformed_keys:
        issues.append("infection truth episode keys malformed")
    elif parsed_episode_ids != _expected_infection_record_agent_ids(cell):
        issues.append("infection truth episode census does not match seeded/tree-infected agents")
    return issues


def _incubation_coverage_issues(truth: Mapping[str, Any], incubation: Mapping[str, Any]) -> list[str]:
    issues = []
    n_records = truth.get("n_infection_records")
    n_with = truth.get("n_infection_records_with_incubation")
    n_missing = truth.get("n_infection_records_missing_incubation")
    if not _valid_nonnegative_int(n_records):
        issues.append("infection truth record count malformed")
    if n_with != len(incubation):
        issues.append("infection truth incubation coverage count mismatch")
    if (
        _valid_nonnegative_int(n_records)
        and _valid_nonnegative_int(n_with)
        and n_missing != n_records - n_with
    ):
        issues.append("infection truth missing-incubation count mismatch")
    return issues


def _seed_ring_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    seed_ring = cell.get("seed_ring")
    if not isinstance(seed_ring, Mapping):
        return ["missing or malformed seed_ring"]
    issues = []
    hosts = seed_ring.get("seeded_hosts")
    if not isinstance(hosts, list) or not hosts:
        issues.append("seed_ring.seeded_hosts missing or empty")
        hosts = []
    seeded_count = seed_ring.get("seeded_count")
    if not _valid_nonnegative_int_field(seeded_count) or int(seeded_count or 0) < 1:
        issues.append("seed_ring.seeded_count malformed")
    elif len(hosts) != int(seeded_count):
        issues.append("seed_ring.seeded_count does not match seeded_hosts length")
    agent_ids = []
    for index, row in enumerate(hosts):
        if not isinstance(row, Mapping):
            issues.append(f"seed_ring.seeded_hosts row {index} is not an object")
            continue
        agent_id = row.get("agent_id")
        if not _valid_nonnegative_int_field(agent_id):
            issues.append(f"seed_ring.seeded_hosts row {index}.agent_id malformed")
        else:
            agent_ids.append(int(agent_id))
    if len(agent_ids) != len(set(agent_ids)):
        issues.append("seed_ring.seeded_hosts contains duplicate agent_id values")
    if not _valid_nonnegative_int_field(seed_ring.get("aboard_window_acquisitions")):
        issues.append("seed_ring.aboard_window_acquisitions malformed")
    return issues


def _tree_acquisition_and_outgoing_maps(
    cell: Mapping[str, Any],
) -> tuple[dict[int, int], dict[int, int]]:
    tree = cell.get("passive_transmission_tree")
    if not isinstance(tree, list):
        tree = cell.get("transmission_tree")
    if not isinstance(tree, list):
        return {}, {}
    acquisition_epoch_by_agent: dict[int, int] = {}
    outgoing_edges_by_agent: dict[int, int] = {}
    for row in tree:
        if not isinstance(row, Mapping):
            continue
        source_id = row.get("source_agent_id")
        if _valid_nonnegative_int(source_id):
            outgoing_edges_by_agent[int(source_id)] = outgoing_edges_by_agent.get(int(source_id), 0) + 1
        if row.get("superinfection"):
            continue
        target_id = row.get("target_agent_id")
        epoch = row.get("epoch")
        if _valid_nonnegative_int(target_id) and _valid_nonnegative_int(epoch):
            acquisition_epoch_by_agent.setdefault(int(target_id), int(epoch))
    return acquisition_epoch_by_agent, outgoing_edges_by_agent


def _missing_incubation_boundary_issues(
    cell: Mapping[str, Any],
    episode_counts: Mapping[str, Any],
    incubation: Mapping[str, Any],
) -> list[str]:
    parsed_episode_ids, malformed_ep = _parsed_episode_ids(episode_counts)
    parsed_incubation_ids, malformed_inc = _parsed_episode_ids(incubation)
    if malformed_ep or malformed_inc:
        return []
    missing_ids = sorted(parsed_episode_ids - parsed_incubation_ids)
    if not missing_ids:
        return []
    num_epochs = cell.get("num_epochs")
    if not _valid_nonnegative_int(num_epochs) or int(num_epochs) < 1:
        return ["infection truth missing-incubation check requires positive integer num_epochs"]
    final_epoch = int(num_epochs) - 1
    seeded_ids = _seeded_host_agent_ids(cell)
    acquisition_epochs, outgoing_counts = _tree_acquisition_and_outgoing_maps(cell)
    issues = []
    for agent_id in missing_ids:
        acquisition_epoch = 0 if agent_id in seeded_ids else acquisition_epochs.get(agent_id)
        if acquisition_epoch != final_epoch:
            issues.append(
                f"infection truth missing-incubation agent {agent_id} "
                f"acquisition_epoch={acquisition_epoch} != final_epoch={final_epoch}",
            )
        outgoing_edges = outgoing_counts.get(agent_id, 0)
        if outgoing_edges != 0:
            issues.append(
                f"infection truth missing-incubation agent {agent_id} "
                f"has outgoing_edges={outgoing_edges} > 0",
            )
    return issues


def _infection_truth_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    truth = cell.get("infection_truth")
    if not isinstance(truth, Mapping):
        return ["missing infection_truth"]
    issues = []
    if truth.get("schema") != "crusher/covid-infection-truth/v1":
        issues.append("infection truth schema mismatch")
    if truth.get("pathogen_id") != "sars_cov2_resp":
        issues.append("infection truth pathogen_id mismatch")
    raw_incubation = truth.get("incubation_days_by_agent")
    issues.extend(_incubation_shape_issues(raw_incubation))
    incubation = raw_incubation if isinstance(raw_incubation, Mapping) else {}
    episode_counts = truth.get("episode_count_by_agent")
    issues.extend(_episode_count_shape_issues(episode_counts))
    if isinstance(episode_counts, Mapping):
        issues.extend(_episode_crosscheck_issues(cell, truth, episode_counts, incubation))
        issues.extend(_missing_incubation_boundary_issues(cell, episode_counts, incubation))
    issues.extend(_incubation_coverage_issues(truth, incubation))
    return issues


_CAMPAIGN_SPECIMEN_ROW_KEYS = {
    "agent_id",
    "pathogen_id",
    "epoch",
    "day",
    "positive",
    "symptomatic_at_specimen",
    "ever_symptomatic_by_specimen",
    "currently_symptomatic_at_specimen",
    "currently_any_symptom_at_specimen",
    "subclinical_at_specimen",
    "onset_severity_eligible",
    "symptom_severity_peak",
    "role",
    "retest",
    "wave",
}
_CAMPAIGN_SPECIMEN_BOOL_KEYS = (
    "positive",
    "symptomatic_at_specimen",
    "ever_symptomatic_by_specimen",
    "currently_symptomatic_at_specimen",
    "currently_any_symptom_at_specimen",
    "subclinical_at_specimen",
    "onset_severity_eligible",
    "retest",
)


def _valid_nonnegative_int_field(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _campaign_specimen_clock_issues(row: Mapping[str, Any], label: str) -> list[str]:
    issues = []
    if not _valid_nonnegative_int_field(row.get("epoch")):
        issues.append(f"{label}.epoch malformed")
    day = row.get("day")
    if (
        isinstance(day, bool)
        or not isinstance(day, int)
        or not 0 <= day <= _MAX_SPECIMEN_SIMULATED_DAY
    ):
        issues.append(f"{label}.day malformed")
    elif _valid_nonnegative_int_field(row.get("epoch")):
        epoch_day = int(math.floor(int(row["epoch"]) * EPOCH_DURATION_HOURS / 24.0))  # clock-exempt: epoch hours -> 24h validation days
        if epoch_day != day:
            issues.append(f"{label}.epoch/day mismatch")
    return issues


def _campaign_specimen_boolean_issues(row: Mapping[str, Any], label: str) -> list[str]:
    return [
        f"{label}.{key} is not boolean"
        for key in _CAMPAIGN_SPECIMEN_BOOL_KEYS
        if row.get(key) not in (True, False)
    ]


def _campaign_specimen_string_issues(row: Mapping[str, Any], label: str) -> list[str]:
    issues = []
    if row.get("role") not in _VALID_SPECIMEN_HOST_ROLES:
        issues.append(f"{label}.role is not passenger/crew")
    if not isinstance(row.get("wave"), str):
        issues.append(f"{label}.wave is not a string")
    if not isinstance(row.get("symptom_severity_peak"), str) or not row.get("symptom_severity_peak"):
        issues.append(f"{label}.symptom_severity_peak is not a nonempty string")
    return issues


def _campaign_specimen_row_issues(index: int, row: Any) -> list[str]:
    label = f"campaign specimen log row {index}"
    if not isinstance(row, Mapping):
        return [f"{label} is not an object"]
    if set(row) != _CAMPAIGN_SPECIMEN_ROW_KEYS:
        return [f"{label} keys differ from the frozen specimen-log schema"]
    issues = [
        *_campaign_specimen_clock_issues(row, label),
        *_campaign_specimen_boolean_issues(row, label),
        *_campaign_specimen_string_issues(row, label),
    ]
    if not _valid_nonnegative_int_field(row.get("agent_id")):
        issues.append(f"{label}.agent_id malformed")
    if row.get("pathogen_id") != PATHOGEN_ID:
        issues.append(f"{label}.pathogen_id mismatch")
    return issues


def _campaign_log_identity_key(row: Mapping[str, Any]) -> tuple[Any, ...] | None:
    if (
        not isinstance(row.get("day"), int)
        or not isinstance(row.get("agent_id"), int)
        or not isinstance(row.get("role"), str)
        or not isinstance(row.get("wave"), str)
        or row.get("positive") not in (True, False)
        or row.get("retest") not in (True, False)
    ):
        return None
    return (
        row["day"],
        row["agent_id"],
        row["role"],
        row["wave"],
        row["positive"],
        row["retest"],
    )


def _observation_identity_key(schema: Sequence[Any], row: Any) -> tuple[Any, ...] | None:
    if not isinstance(row, list) or len(row) != len(schema):
        return None
    values = dict(zip(schema, row, strict=True))
    if (
        not isinstance(values.get("simulated_day"), int)
        or not isinstance(values.get("host_id"), int)
        or not isinstance(values.get("host_role"), str)
        or not isinstance(values.get("wave"), str)
        or values.get("assay_positive") not in (True, False)
        or values.get("prior_negative_specimen") not in (True, False)
    ):
        return None
    return (
        values["simulated_day"],
        values["host_id"],
        values["host_role"],
        values["wave"],
        values["assay_positive"],
        values["prior_negative_specimen"],
    )


def _specimen_log_observation_census_issues(cell: Mapping[str, Any], log: Sequence[Any]) -> list[str]:
    provenance = cell.get("observation_provenance")
    if not isinstance(provenance, Mapping) or not isinstance(provenance.get("specimens"), list):
        return []
    schema = provenance.get("tuple_schema")
    if schema != list(OBSERVATION_SPECIMEN_TUPLE_SCHEMA):
        return []
    log_keys = [
        key for row in log
        if isinstance(row, Mapping) and (key := _campaign_log_identity_key(row)) is not None
    ]
    observation_keys = [
        key for row in provenance["specimens"]
        if (key := _observation_identity_key(schema, row)) is not None
    ]
    from collections import Counter

    if Counter(log_keys) != Counter(observation_keys):
        return ["campaign specimen log and observation provenance specimen census differ"]
    return []


def _role_summary_consistency_issues(cell: Mapping[str, Any]) -> list[str]:
    actual = cell.get("role_stratified_day31")
    if not isinstance(actual, Mapping):
        return ["missing or malformed role_stratified_day31"]
    log = cell.get("campaign_specimen_log")
    if not isinstance(log, list):
        return []
    try:
        expected = summarize_specimen_log_by_role(log)
    except (AttributeError, TypeError, ValueError, OverflowError):
        expected = None
    if not isinstance(expected, dict):
        return ["role_stratified_day31 cannot be recomputed from raw campaign specimen log"]
    expected.pop("excluded_crew_wave_specimens", None)
    expected.pop("excluded_post_day31_specimens", None)
    if dict(actual) != expected:
        return ["role_stratified_day31 is inconsistent with raw campaign specimen log"]
    return []


def _campaign_specimen_log_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    log = cell.get("campaign_specimen_log")
    if not isinstance(log, list):
        return ["missing or malformed campaign_specimen_log"]
    issues = []
    for index, row in enumerate(log):
        issues.extend(_campaign_specimen_row_issues(index, row))
    issues.extend(_specimen_log_observation_census_issues(cell, log))
    issues.extend(_role_summary_consistency_issues(cell))
    return issues


_PASSIVE_TREE_ROW_KEYS = {
    "epoch",
    "pathogen_id",
    "source_agent_id",
    "target_agent_id",
    "dominant_pathway",
    "zone",
    "generation",
    "emitter_class",
    "superinfection",
}


def _passive_tree_integer_issues(row: Mapping[str, Any], label: str) -> list[str]:
    issues = []
    for key in ("epoch", "source_agent_id", "target_agent_id", "generation"):
        value = row.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            issues.append(f"{label}.{key} is not an integer")
    if isinstance(row.get("epoch"), int) and not isinstance(row.get("epoch"), bool) and row["epoch"] < 0:
        issues.append(f"{label}.epoch is negative")
    if isinstance(row.get("generation"), int) and not isinstance(row.get("generation"), bool) and row["generation"] < 1:
        issues.append(f"{label}.generation is not positive")
    return issues


def _passive_tree_string_issues(row: Mapping[str, Any], label: str) -> list[str]:
    return [
        f"{label}.{key} is not a nonempty string"
        for key in ("dominant_pathway", "zone", "emitter_class")
        if not isinstance(row.get(key), str) or not row.get(key)
    ]


def _passive_tree_row_issues(index: int, row: Any) -> list[str]:
    label = f"passive transmission tree row {index}"
    if not isinstance(row, Mapping):
        return [f"{label} is not an object"]
    if set(row) != _PASSIVE_TREE_ROW_KEYS:
        return [f"{label} keys differ from the frozen transmission-tree schema"]
    issues = [
        *_passive_tree_integer_issues(row, label),
        *_passive_tree_string_issues(row, label),
    ]
    if row.get("pathogen_id") != PATHOGEN_ID:
        issues.append(f"{label}.pathogen_id mismatch")
    if row.get("superinfection") not in (True, False):
        issues.append(f"{label}.superinfection is not boolean")
    return issues


def _first_target_id(row: Any) -> int | None:
    if not isinstance(row, Mapping) or row.get("superinfection") is not False:
        return None
    target = row.get("target_agent_id")
    if isinstance(target, int) and not isinstance(target, bool):
        return target
    return None


def _duplicate_first_target_issues(tree: Sequence[Any]) -> list[str]:
    first_target_ids = set()
    duplicate_first_targets = set()
    for row in tree:
        target = _first_target_id(row)
        if target is None:
            continue
        if target in first_target_ids:
            duplicate_first_targets.add(target)
        first_target_ids.add(target)
    if duplicate_first_targets:
        return ["duplicate first non-superinfection target rows in passive transmission tree"]
    return []


def _passive_transmission_tree_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    tree = cell.get("passive_transmission_tree")
    if not isinstance(tree, list):
        return ["missing or malformed passive_transmission_tree"]
    legacy = cell.get("transmission_tree")
    issues = []
    if legacy is not None and legacy != tree:
        issues.append("legacy transmission_tree differs from passive_transmission_tree")
    for index, row in enumerate(tree):
        issues.extend(_passive_tree_row_issues(index, row))
    issues.extend(_duplicate_first_target_issues(tree))
    return issues


def _seeded_host_agent_ids(cell: Mapping[str, Any]) -> set[int]:
    expected: set[int] = set()
    seed_ring = cell.get("seed_ring")
    seed_sources = []
    if isinstance(seed_ring, Mapping):
        seed_sources.extend(seed_ring.get("seeded_hosts") or ())
    seed_sources.extend(cell.get("seeded_hosts") or ())
    for item in seed_sources:
        try:
            if isinstance(item, Mapping):
                expected.add(int(item["agent_id"]))
            elif isinstance(item, int) and not isinstance(item, bool):
                expected.add(int(item))
        except (KeyError, TypeError, ValueError):
            continue
    return expected


def _tree_target_agent_ids(cell: Mapping[str, Any]) -> set[int]:
    expected: set[int] = set()
    tree = cell.get("passive_transmission_tree")
    if not isinstance(tree, list):
        tree = cell.get("transmission_tree")
    if not isinstance(tree, list):
        return expected
    for row in tree:
        if not isinstance(row, Mapping) or row.get("superinfection"):
            continue
        try:
            expected.add(int(row["target_agent_id"]))
        except (KeyError, TypeError, ValueError):
            continue
    return expected


def _expected_infection_record_agent_ids(cell: Mapping[str, Any]) -> set[int]:
    return _seeded_host_agent_ids(cell) | _tree_target_agent_ids(cell)


def _payload_seed(cell: Mapping[str, Any]) -> int | None:
    return _cell_seed(cell)


def _holdout_firewall_issues(cell: Mapping[str, Any]) -> list[str]:
    serialized = json.dumps(cell, sort_keys=True, default=str)
    return [
        f"holdout firewall token {token!r} present"
        for token in _FORBIDDEN_HOLDOUT_TOKENS
        if token in serialized
    ]


def _seed_identity_issues(cell: Mapping[str, Any], seed: int) -> list[str]:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    values = []
    malformed = False
    for raw in (
        cell.get("biology_seed"),
        meta.get("biology_seed"),
        meta.get("seed"),
    ):
        if raw is None:
            continue
        if isinstance(raw, bool) or not isinstance(raw, int):
            malformed = True
            continue
        values.append(raw)
    if malformed:
        return ["malformed seed identity field"]
    if values and set(values) != {int(seed)}:
        return ["inconsistent seed identity fields"]
    return []


def _iteration12_cell_metadata_issues(
    cell: Mapping[str, Any],
    block_id: str,
    seed: int,
    block_spec: Mapping[str, Any],
) -> list[str]:
    issues = []
    expected = {
        "block_id": block_id,
        "contrast_id": block_spec.get("contrast_id"),
        "arm_label": block_spec.get("arm_label"),
        "arm_id": ARM_ID,
    }
    for key, expected_value in expected.items():
        if cell.get(key) != expected_value:
            issues.append(f"top-level {key} does not match frozen block identity")
    if cell.get("crn_paired") is not True:
        issues.append("top-level crn_paired marker is not true")
    meta = cell.get("cell")
    if not isinstance(meta, Mapping):
        issues.append("cell metadata missing or malformed")
        return issues
    for key, expected_value in expected.items():
        if meta.get(key) != expected_value:
            issues.append(f"cell metadata {key} does not match frozen block identity")
    if meta.get("seed") != seed or meta.get("biology_seed") != seed:
        issues.append("cell metadata seed identity mismatch")
    if meta.get("crn_paired") is not True:
        issues.append("cell metadata crn_paired marker is not true")
    return issues


def _lightweight_valid_payload(cell: Mapping[str, Any], *, scientific_hash: str | None) -> dict[str, Any]:
    """Retain only fields needed by cohort evidence after a raw artifact passes audit."""
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    seed_ring = cell.get("seed_ring") if isinstance(cell.get("seed_ring"), Mapping) else {}
    return {
        "num_epochs": cell.get("num_epochs"),
        "infections_before_quarantine": cell.get("infections_before_quarantine"),
        "aboard_total": cell.get("aboard_total"),
        "infections_total": cell.get("infections_total"),
        "biology_seed": cell.get("biology_seed"),
        "cell": {
            "seed": meta.get("seed"),
            "biology_seed": meta.get("biology_seed"),
        },
        "seed_ring": {
            "aboard_window_acquisitions": seed_ring.get("aboard_window_acquisitions"),
        },
        "_scientific_payload_sha256": scientific_hash,
    }


def _row_nondegenerate_prevalidated(payloads: list[Mapping[str, Any]]) -> bool:
    hashes = [row.get("_scientific_payload_sha256") for row in payloads]
    if any(not isinstance(value, str) or not value for value in hashes):
        return False
    return len(set(hashes)) == len(hashes) and any(
        _scientifically_active(dict(row)) for row in payloads
    )


@dataclass(frozen=True)
class _PayloadAuditContext:
    campaign: Mapping[str, Any]
    design: Mapping[str, Any]
    design_sha: str
    arg_hashes: Mapping[str, str]
    canonical_canary_keys: set[tuple[str, int]]


def _payload_identity(cell: Mapping[str, Any], blocks: Mapping[str, Any]) -> tuple[str | None, int | None, str | None]:
    meta = cell.get("cell")
    if not isinstance(meta, Mapping):
        meta = {}
    block_id = str(cell.get("block_id") or meta.get("block_id") or "")
    seed = _payload_seed(cell)
    if block_id not in blocks:
        return None, None, f"unknown block_id {block_id!r}"
    if seed is None:
        return None, None, "missing readable seed"
    return block_id, seed, None


def _without_precomputed_generation_time(cell: Mapping[str, Any]) -> dict[str, Any]:
    raw = dict(cell)
    raw.pop("realized_generation_time_d0_15", None)
    raw.pop("cohort_forward_generation_time", None)
    return raw


def _backward_gt_consistency_issues(cell: Mapping[str, Any]) -> list[str]:
    actual = cell.get("realized_generation_time_d0_15")
    if not isinstance(actual, Mapping):
        return []
    try:
        expected = extract_cell_realized_generation_time(
            _without_precomputed_generation_time(cell),
            include_samples=False,
        )
    except (AttributeError, TypeError, ValueError, OverflowError):
        return ["backward ADV-138 generation-time summary cannot be recomputed from raw transmission lineage"]
    if dict(actual) != expected:
        return ["backward ADV-138 generation-time summary is inconsistent with raw transmission lineage"]
    return []


def _forward_gt_consistency_issues(cell: Mapping[str, Any]) -> list[str]:
    actual = cell.get("cohort_forward_generation_time")
    if not isinstance(actual, Mapping):
        return []
    try:
        expected = extract_cell_cohort_forward_generation_time(
            _without_precomputed_generation_time(cell),
            include_samples=False,
        )
    except (AttributeError, TypeError, ValueError, OverflowError):
        return ["cohort-forward generation-time summary cannot be recomputed from raw transmission lineage"]
    if dict(actual) != expected:
        return ["cohort-forward generation-time summary is inconsistent with raw transmission lineage/infection truth"]
    return []


def _payload_contract_issues(
    cell: Mapping[str, Any],
    block_id: str,
    *,
    context: _PayloadAuditContext,
    label: str,
) -> list[str]:
    blocks = context.design.get("blocks") or {}
    issues = []
    issues.extend(
        _cell_contract_issues(
            cell,
            block_id,
            blocks[block_id],
            production_num_epochs=int(context.design.get("production_num_epochs") or 840),
            epoch_duration_hours=float(context.design.get("epoch_duration_hours") or 1.0),
            enforce_production_duration=True,
            kagoshima_seed_base=int((context.design.get("seed_schedule") or {}).get("seed_base") or 0),
        ),
    )
    issues.extend(_iteration12_berthing_issues(cell))
    issues.extend(_crew_berthing_end_state_issues(cell))
    issues.extend(_backward_gt_contract_issues(cell))
    issues.extend(_forward_gt_contract_issues(cell))
    issues.extend(_backward_gt_consistency_issues(cell))
    issues.extend(_forward_gt_consistency_issues(cell))
    issues.extend(_passive_transmission_tree_contract_issues(cell))
    issues.extend(_seed_ring_contract_issues(cell))
    issues.extend(_infection_truth_contract_issues(cell))
    issues.extend(_observation_provenance_contract_issues(cell))
    issues.extend(_campaign_specimen_log_contract_issues(cell))
    seed = _payload_seed(cell)
    if seed is not None:
        issues.extend(
            _iteration12_cell_metadata_issues(
                cell,
                block_id,
                int(seed),
                blocks[block_id],
            ),
        )
    issues.extend(
        _platform_witness_errors(cell, str(context.design.get("platform_id") or "")),
    )
    issues.extend(_holdout_firewall_issues(cell))
    if cell.get("campaign_id") != CAMPAIGN_ID:
        issues.append("campaign_id mismatch")
    if cell.get("iteration12_design_sha256") != context.design_sha:
        issues.append("iteration12 design sha256 mismatch")
    tree_sha = context.campaign.get("engine_tree_sha256")
    issues.extend(
        validate_execution_provenance(
            cell,
            label,
            expected_digest=str(context.campaign.get("image_digest")),
            expected_queue=str(context.campaign.get("queue")),
            expected_engine_sha=str(context.campaign.get("engine_git_sha")),
            expected_tree_sha=str(tree_sha) if isinstance(tree_sha, str) else None,
            expected_args_sha=context.arg_hashes.get(block_id),
        ),
    )
    return issues


def _audit_one_payload_file(
    path: Path,
    *,
    by_key: Mapping[tuple[str, int], dict[str, Any]],
    context: _PayloadAuditContext,
) -> tuple[tuple[str, int] | None, dict[str, Any] | None, list[str]]:
    label = f"{path.name}"
    try:
        cell = _load_json(path)
    except (OSError, ValueError) as exc:
        return None, None, [f"{path}: unreadable cell JSON: {exc}"]
    blocks = context.design.get("blocks") or {}
    block_id, seed, identity_error = _payload_identity(cell, blocks)
    if identity_error is not None:
        return None, None, [f"{label}: {identity_error}"]
    key = (str(block_id), int(seed))
    if key in by_key:
        return None, None, [f"{label}: duplicate block/seed {key}"]
    errors = []
    expected_name = f"cell_{block_id}_{seed}.json"
    if path.name != expected_name:
        errors.append(f"{label}: artifact filename is not {expected_name}")
    allowed_seeds = {int(item) for item in (blocks[block_id].get("seeds") or [])}
    issues = _seed_identity_issues(cell, int(seed))
    if seed not in allowed_seeds:
        issues.append("seed outside frozen block cohort")
    try:
        issues.extend(
            _payload_contract_issues(
                cell,
                str(block_id),
                context=context,
                label=label,
            ),
        )
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        issues.append(f"contract validation could not complete fail-open-free: {type(exc).__name__}: {exc}")
    if issues:
        errors.extend(f"{label}: {issue}" for issue in issues)
        return None, None, errors
    scientific_hash = (
        _scientific_payload_sha256(dict(cell))
        if key in context.canonical_canary_keys
        else None
    )
    return key, _lightweight_valid_payload(cell, scientific_hash=scientific_hash), errors


def _audit_payload_files(
    cells_dir: Path,
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    design_sha: str,
) -> tuple[dict[tuple[str, int], dict[str, Any]], list[str], int]:
    """Stream raw artifacts one at a time and retain only slim valid rows."""
    by_key: dict[tuple[str, int], dict[str, Any]] = {}
    errors = []
    cells_present = 0
    _canary_block, _canary_size, canonical_canary_keys = _canary_cohort(campaign, design)
    context = _PayloadAuditContext(
        campaign=campaign,
        design=design,
        design_sha=design_sha,
        arg_hashes={
            block_id: canonical_args_sha256(block.get("args") or {})
            for block_id, block in (campaign.get("blocks") or {}).items()
        },
        canonical_canary_keys=canonical_canary_keys,
    )
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if "failed" in path.parts:
            continue
        cells_present += 1
        key, payload, file_errors = _audit_one_payload_file(path, by_key=by_key, context=context)
        errors.extend(file_errors)
        if key is not None and payload is not None:
            by_key[key] = payload
    return by_key, errors, cells_present


def _canary_cohort(campaign: Mapping[str, Any], design: Mapping[str, Any]) -> tuple[str, int, set[tuple[str, int]]]:
    raw_canary = campaign.get("canary")
    canary = raw_canary if isinstance(raw_canary, Mapping) else {}
    block_id = str(canary.get("block") or "")
    try:
        size = int(canary.get("seeds") or 20)
    except (TypeError, ValueError):
        size = 20
    seeds = [int(seed) for seed in ((design.get("blocks") or {}).get(block_id, {}).get("seeds") or [])]
    return block_id, size, {(block_id, seed) for seed in seeds[:size]}


def _all_census_keys(design: Mapping[str, Any]) -> set[tuple[str, int]]:
    return {
        (block_id, int(seed))
        for block_id, block in (design.get("blocks") or {}).items()
        for seed in (block.get("seeds") or [])
    }


def _key_list(keys: set[tuple[str, int]]) -> list[dict[str, int | str]]:
    return [
        {"block_id": block_id, "seed": seed}
        for block_id, seed in sorted(keys)
    ]


def _multiday_for_keys(
    keys: Sequence[tuple[str, int]],
    by_key: Mapping[tuple[str, int], dict[str, Any]],
    design: Mapping[str, Any],
) -> dict[str, Any]:
    return _canary_multiday_evidence(
        [by_key[key] for key in keys if key in by_key],
        epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
    )


def _operational_evidence(
    *,
    design: Mapping[str, Any],
    by_key: dict[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    errors = []
    if len(by_key) != 1:
        errors.append(f"operational validation requires exactly one valid cell, got {len(by_key)}")
    active_key = next(iter(sorted(by_key)), None)
    authorized_operational = {
        (block_id, int((block.get("seeds") or [None])[0]))
        for block_id, block in (design.get("blocks") or {}).items()
        if block.get("seeds")
    }
    if len(by_key) == 1 and active_key not in authorized_operational:
        errors.append("operational validation cell is not an authorized index-0 block canary")
    active_block = str(active_key[0]) if active_key is not None else ""
    multiday = (
        _multiday_for_keys([active_key], by_key, design)
        if active_key is not None
        else _canary_multiday_evidence(
            [],
            epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
        )
    )
    errors.extend(_canary_multiday_errors(multiday, canary_complete=True))
    evidence = {
        "validation_mode": "operational",
        "canary_block": active_block,
        "block": active_block,
        "canary_cells_validated": len(by_key),
        "canary_nondegenerate": False,
        "canary_expected_size": 1,
        "canary_missing_or_invalid": [],
        "production_cells_expected": 1,
        "production_cells_validated": len(by_key),
        "production_cells_missing_or_invalid": [],
        **multiday,
    }
    return evidence, errors


def _scientific_or_full_evidence(
    mode: str,
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    by_key: dict[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    canary_block, canary_size, expected_canary = _canary_cohort(campaign, design)
    expected_full = _all_census_keys(design)
    expected = expected_canary if mode == "scientific_canary" else expected_full
    valid_keys = set(by_key)
    missing = expected - valid_keys
    extra = valid_keys - expected
    errors = []
    if missing:
        errors.append(f"missing/invalid cells: {_key_list(missing)[:10]}")
    if extra:
        errors.append(f"cells outside validated cohort: {_key_list(extra)[:10]}")
    canary_keys = sorted(expected_canary & valid_keys)
    canary_payloads = [by_key[key] for key in canary_keys]
    canary_complete = len(canary_keys) >= canary_size
    nondegenerate = canary_complete and _row_nondegenerate_prevalidated(canary_payloads)
    if canary_complete and not nondegenerate:
        errors.append("canonical canary payloads are degenerate or scientifically inactive")
    multiday = _multiday_for_keys(canary_keys, by_key, design)
    errors.extend(_canary_multiday_errors(multiday, canary_complete=canary_complete))
    evidence = {
        "validation_mode": mode,
        "canary_block": canary_block,
        "block": canary_block,
        "canary_cells_validated": len(canary_keys),
        "canary_nondegenerate": bool(nondegenerate),
        "canary_expected_size": canary_size,
        "canary_missing_or_invalid": _key_list(expected_canary - valid_keys),
        "production_cells_expected": len(expected),
        "production_cells_validated": len(expected & valid_keys),
        "production_cells_missing_or_invalid": _key_list(missing),
        **multiday,
    }
    return evidence, errors


def _cohort_evidence(
    mode: str,
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    by_key: dict[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    if mode == "operational":
        return _operational_evidence(design=design, by_key=by_key)
    return _scientific_or_full_evidence(
        mode,
        campaign=campaign,
        design=design,
        by_key=by_key,
    )


def validate(
    cells_dir: Path,
    campaign_path: Path,
    design_path: Path,
    *,
    mode: str = "scientific_canary",
) -> dict[str, Any]:
    """Validate cell artifacts under ``cells_dir`` and emit a canonical receipt."""
    if mode not in _MODES:
        raise ValueError(f"unsupported validation mode {mode!r}")
    campaign = _load_campaign(campaign_path)
    design = load_iteration12_design(design_path)
    errors = _static_errors(campaign, design)
    design_sha = iteration12_design_sha256(design_path)
    by_key, payload_errors, cells_present = _audit_payload_files(
        cells_dir,
        campaign=campaign,
        design=design,
        design_sha=design_sha,
    )
    errors.extend(payload_errors)
    cohort_evidence, cohort_errors = _cohort_evidence(
        mode,
        campaign=campaign,
        design=design,
        by_key=by_key,
    )
    errors.extend(cohort_errors)
    receipt = {
        "schema": "crusher/covid-iteration12-paired-exploratory-validation/v1",
        "valid": not errors,
        "errors": errors,
        "cells_present": cells_present,
        "campaign_image_digest": campaign.get("image_digest"),
        "campaign_engine_git_sha": campaign.get("engine_git_sha"),
        "campaign_engine_tree_sha256": campaign.get("engine_tree_sha256"),
        "campaign_queue": campaign.get("queue"),
        "campaign_s3_prefix": campaign.get("s3_prefix"),
        "iteration12_design_sha256": design_sha,
        **cohort_evidence,
    }
    return receipt


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--campaign", default=DEFAULT_ITERATION12_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_ITERATION12_DESIGN_REL)
    parser.add_argument("--mode", choices=sorted(_MODES), default="scientific_canary")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    receipt = validate(
        Path(args.cells_dir),
        Path(args.campaign),
        Path(args.design),
        mode=args.mode,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out}")
    return 0 if receipt["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
