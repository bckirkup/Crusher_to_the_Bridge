#!/usr/bin/env python3
"""Worker for the Regime 1 Wave 1B COVID exploratory campaign on Diamond Princess."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    DEFAULT_DESIGN_REL as DEFAULT_DP_UNION_04_DESIGN_REL,
)
from campaigns.covid.dp_union_04.runner import (  # noqa: E402
    DEFAULT_KAGOSHIMA_VOYAGE_DAY,
    PRIMARY_ARM_ID,
    _configure_kagoshima_before_run,
    _finalize_cell_payload,
    _KagoshimaExcursionObserver,
    apply_arm_controls_to_run_spec,
    load_dp_union_04_raw,
    preassigned_kagoshima_stratum_for_seed,
)
from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    ARM_ID,
    BASE_ARM_CONTROLS,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    EMPIRICAL_DP_PAX_OCCUPANCY,
    EMPIRICAL_DP_PROFILE_ID,
    EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES,
    EPOCH_DURATION_HOURS,
    LEGACY_OCCUPANCY_PROFILE_ID,
    OCCUPANCY_MODES,
    PATHOGEN_ID,
    PRODUCTION_NUM_EPOCHS,
    PROTOCOLS_PATH,
    RETIRED_PASS1_LEVERS,
    SCHEDULED_PROTOCOL_ID,
    SEED_BASE,
    STRATUM,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from engines.infection_dynamics_bridge import InfectionStatus  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    extract_cell_cohort_forward_generation_time,
    extract_cell_realized_generation_time,
    extract_cell_role_stratified_day31,
)
from picard_framework.covid_boarding_screen import (  # noqa: E402
    QuarantineAttributionLedger,
    ScreenCell,
    cell_payload,
    load_design,
    prepare_cell_run_spec,
    run_cell,
    run_fit_spec,
)
from picard_framework.covid_theta_fit import load_covid_profile  # noqa: E402
from picard_framework.run_spec import validate_picard_run_spec_top_level_keys  # noqa: E402

DEFAULT_REGIME1_DESIGN_REL = "campaigns/covid/regime1_exploratory_v1/design.json"
_RHYTHM_DAY_KEYS: tuple[str, ...] = ("sea_day", "port_day", "embarkation", "disembarkation")


def regime1_artifact_name(block_id: str, seed: int) -> str:
    """Canonical per-cell artifact filename inside one Regime 1 COVID block."""
    return f"cell_{block_id}_{int(seed)}.json"


def _resolve_repo_path(path: Path | str, repo_root: Path = _REPO_ROOT) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else repo_root / resolved


def load_regime1_design(path: Path | str = DEFAULT_REGIME1_DESIGN_REL) -> dict[str, Any]:
    """Load the pre-registered Regime 1 COVID exploratory design JSON."""
    design_path = _resolve_repo_path(path)
    payload = strict_json_loads(design_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"regime1 design is not a JSON object: {design_path}")
    return payload


def regime1_design_sha256(path: Path | str = DEFAULT_REGIME1_DESIGN_REL) -> str:
    """SHA-256 digest of the pre-registered design JSON."""
    return hashlib.sha256(_resolve_repo_path(path).read_bytes()).hexdigest()


def _expected_occupancy_profile(occupancy_mode: str) -> str:
    return (
        EMPIRICAL_DP_PROFILE_ID
        if occupancy_mode == "empirical_dp_variable"
        else LEGACY_OCCUPANCY_PROFILE_ID
    )


def _frozen_scalar_errors(design: Mapping[str, Any]) -> list[str]:
    scalar_expectations = {
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "pathogen_id": PATHOGEN_ID,
        "arm_id": ARM_ID,
        "stratum": STRATUM,
        "production_num_epochs": PRODUCTION_NUM_EPOCHS,
    }
    return [
        f"{key}: {design.get(key)!r} != {expected!r}"
        for key, expected in scalar_expectations.items()
        if design.get(key) != expected
    ]


def _frozen_protocol_seed_errors(design: Mapping[str, Any]) -> list[str]:
    errors = []
    epoch_hours = float(design.get("epoch_duration_hours") or -1.0)
    if not math.isclose(epoch_hours, EPOCH_DURATION_HOURS, rel_tol=0.0, abs_tol=1e-12):
        errors.append("epoch_duration_hours mismatch")
    protocol_binding = design.get("protocol_binding") or {}
    if protocol_binding.get("protocols_path") != PROTOCOLS_PATH:
        errors.append("protocol_binding.protocols_path mismatch")
    if protocol_binding.get("scheduled_protocol_id") != SCHEDULED_PROTOCOL_ID:
        errors.append("protocol_binding.scheduled_protocol_id mismatch")
    seed_schedule = design.get("seed_schedule") or {}
    if seed_schedule.get("seed_base") != SEED_BASE:
        errors.append("seed_schedule.seed_base mismatch")
    kagoshima_prestratification = seed_schedule.get("kagoshima_prestratification") or {}
    if kagoshima_prestratification.get("mode") != STRATUM:
        errors.append("seed_schedule.kagoshima_prestratification.mode mismatch")
    return errors


def _frozen_control_errors(design: Mapping[str, Any]) -> list[str]:
    errors = []
    if dict(design.get("base_arm_controls") or {}) != BASE_ARM_CONTROLS:
        errors.append("base_arm_controls differ from the exact agnostic-arm control bundle")
    if list(design.get("retired_pass1_levers_excluded") or []) != list(RETIRED_PASS1_LEVERS):
        errors.append("retired Pass-1 lever exclusion list mismatch")
    return errors


def _frozen_occupancy_errors(design: Mapping[str, Any]) -> list[str]:
    occupancy_weights = (
        ((design.get("contrasts") or {}).get("occupancy_rhythm_bridge") or {})
        .get("provenance", {})
        .get("input_cabin_count_weights")
    ) or {}
    errors = []
    if dict(occupancy_weights.get("passenger") or {}) != EMPIRICAL_DP_PAX_OCCUPANCY:
        errors.append("empirical passenger occupancy input weights mismatch")
    if dict(occupancy_weights.get("non_officer_crew") or {}) != EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY:
        errors.append("empirical non-officer crew occupancy input weights mismatch")
    if list(occupancy_weights.get("single_occupancy_crew_classes") or []) != list(EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES):
        errors.append("single-occupancy crew class list mismatch")
    return errors


def _validate_frozen_design_constants(design: Mapping[str, Any]) -> None:
    """Fail closed when the linked frozen design drifts from the campaign constants."""
    errors = [
        *_frozen_scalar_errors(design),
        *_frozen_protocol_seed_errors(design),
        *_frozen_control_errors(design),
        *_frozen_occupancy_errors(design),
    ]
    if errors:
        raise ValueError("frozen Regime 1 design constants mismatch: " + "; ".join(errors))


_RUNTIME_SCALAR_CASTERS = {
    "theta": float,
    "oa_fraction": float,
    "balcony_ach": float,
    "dp_feb19_21_disembarkation": bool,
    "occupancy_mode": str,
    "cabin_occupancy_profile": str,
    "kagoshima_stratum": str,
}


def _runtime_bool_matches(key: str, value: Any, expected: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"runtime arg {key!r} must be a bool")
    return value is bool(expected)


def _runtime_float_matches(key: str, value: Any, expected: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"runtime arg {key!r} must be numeric")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"runtime arg {key!r} must be finite")
    return expected is not None and math.isclose(
        fval,
        float(expected),
        rel_tol=0.0,
        abs_tol=1e-12,
    )


def _runtime_string_matches(key: str, value: Any, expected: Any) -> bool:
    if not isinstance(value, str):
        raise ValueError(f"runtime arg {key!r} must be a string")
    return value == str(expected)


def _runtime_value_matches(caster: type, key: str, value: Any, expected: Any) -> bool:
    if caster is bool:
        return _runtime_bool_matches(key, value, expected)
    if caster is float:
        return _runtime_float_matches(key, value, expected)
    return _runtime_string_matches(key, value, expected)


def _validate_runtime_values(
    spec: Mapping[str, Any],
    runtime_args: Mapping[str, Any],
) -> None:
    for key, caster in _RUNTIME_SCALAR_CASTERS.items():
        if key not in runtime_args:
            continue
        value = runtime_args[key]
        expected = spec.get(key)
        if not _runtime_value_matches(caster, key, value, expected):
            raise ValueError(
                f"runtime arg {key!r}={value!r} disagrees with frozen design value {expected!r}",
            )


def _validate_runtime_scalar_args(
    spec: Mapping[str, Any],
    runtime_args: Mapping[str, Any] | None,
) -> None:
    """Fail closed when canonical scalar runtime args disagree with the frozen design."""
    if runtime_args is None:
        return
    unknown = sorted(set(runtime_args) - set(_RUNTIME_SCALAR_CASTERS))
    if unknown:
        raise ValueError(f"Unknown Regime 1 runtime scalar args: {unknown}")
    missing_required = sorted(
        key for key in _RUNTIME_SCALAR_CASTERS
        if spec.get(key) is not None and key not in runtime_args
    )
    if missing_required:
        raise ValueError(f"Missing required Regime 1 runtime scalar args: {missing_required}")
    _validate_runtime_values(spec, runtime_args)


def resolve_block_spec(
    block_id: str,
    seed: int,
    *,
    design: Mapping[str, Any] | None = None,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and return the pre-registered block specification for ``(block_id, seed)``."""
    blocks = (design.get("blocks") if isinstance(design, Mapping) else None) or BLOCK_SPECS
    if block_id not in blocks:
        raise ValueError(
            f"Unknown Regime 1 COVID block_id {block_id!r}; allowed: {sorted(blocks)}",
        )
    spec = copy.deepcopy(dict(blocks[block_id]))
    for retired in RETIRED_PASS1_LEVERS:
        if bool(spec.get(retired)):
            raise ValueError(f"Forbidden Pass-1 lever {retired!r} is forbidden in {CAMPAIGN_ID}")
    occ_mode = str(spec.get("occupancy_mode", "legacy_fixed_berth"))
    if occ_mode not in OCCUPANCY_MODES:
        raise ValueError(f"Unknown occupancy_mode {occ_mode!r}; allowed: {OCCUPANCY_MODES}")
    expected_profile = _expected_occupancy_profile(occ_mode)
    if str(spec.get("cabin_occupancy_profile")) != expected_profile:
        raise ValueError(
            f"cabin_occupancy_profile must be {expected_profile!r} for occupancy_mode {occ_mode!r}",
        )
    allowed_seeds = [int(s) for s in (spec.get("seeds") or [])]
    if int(seed) not in allowed_seeds:
        raise ValueError(
            f"seed={seed!r} is not in the pre-registered seed list for block {block_id!r}",
        )
    _validate_runtime_scalar_args(spec, runtime_args)
    mode = str(spec.get("kagoshima_stratum") or "")
    if mode != STRATUM:
        raise ValueError(
            f"kagoshima_stratum must be frozen mode {STRATUM!r}, got {mode!r}",
        )
    spec["kagoshima_stratum_mode"] = mode
    spec["resolved_kagoshima_stratum"] = preassigned_kagoshima_stratum_for_seed(
        int(seed),
        seed_base=SEED_BASE,
    )
    return spec


def _arm_controls_for_block(block_spec: Mapping[str, Any]) -> dict[str, Any]:
    controls = dict(BASE_ARM_CONTROLS)
    for retired in RETIRED_PASS1_LEVERS:
        if bool(controls.get(retired)):
            raise ValueError(f"Forbidden Pass-1 lever {retired!r} is forbidden in {CAMPAIGN_ID}")
    controls["dp_feb19_21_disembarkation"] = bool(block_spec.get("dp_feb19_21_disembarkation"))
    return controls


def _apply_ventilation_overrides(cfg_ov: dict[str, Any], block_spec: Mapping[str, Any]) -> None:
    oa_fraction = block_spec.get("oa_fraction")
    if oa_fraction is not None:
        cfg_ov.setdefault("hvac", {})["outdoor_air_fraction_override"] = float(oa_fraction)
    balcony_ach = block_spec.get("balcony_ach")
    if balcony_ach is not None:
        rar = cfg_ov.setdefault("transmission", {}).setdefault("room_air_removal", {})
        rar["balcony_outdoor_air_exchange_per_hour"] = float(balcony_ach)


def _apply_occupancy_override(cfg_ov: dict[str, Any], occ_mode: str) -> None:
    if occ_mode == "legacy_fixed_berth":
        return
    if occ_mode != "empirical_dp_variable":
        raise ValueError(f"Unsupported occupancy_mode {occ_mode!r}")
    agent_classes = cfg_ov.get("ship_graph", {}).get("agent_classes") or []
    if not agent_classes:
        raise ValueError("empirical_dp_variable requires populated ship_graph.agent_classes")
    seen_single_classes: set[str] = set()
    for cls in agent_classes:
        class_id = str(cls.get("class_id") or "")
        role_group = str(cls.get("role_group") or "")
        if role_group == "passenger":
            dist = EMPIRICAL_DP_PAX_OCCUPANCY
        elif role_group == "crew" and class_id in EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES:
            dist = {"1": 1.0}
            seen_single_classes.add(class_id)
        elif role_group == "crew":
            dist = EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY
        else:
            raise ValueError(f"Unsupported role_group {role_group!r} in agent class {class_id!r}")
        cls["cabin_occupancy_distribution"] = dict(dist)
    missing = sorted(set(EMPIRICAL_DP_SINGLE_OCCUPANCY_CREW_CLASSES) - seen_single_classes)
    if missing:
        raise ValueError(f"empirical crew occupancy requires officer classes: {missing}")


def apply_regime1_structural_overrides(
    raw: dict[str, Any],
    block_spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Apply Contrast 2 ventilation and Contrast 3 variable-occupancy overrides fail-closed."""
    if (raw.get("catalog") or {}).get("protocols_path") != PROTOCOLS_PATH:
        raise ValueError(
            f"run spec catalog protocols_path {(raw.get('catalog') or {}).get('protocols_path')!r} "
            f"!= frozen {PROTOCOLS_PATH!r}",
        )
    cfg_ov = raw.setdefault("config_overrides", {})
    _apply_ventilation_overrides(cfg_ov, block_spec)
    _apply_occupancy_override(cfg_ov, str(block_spec.get("occupancy_mode", "legacy_fixed_berth")))
    validate_picard_run_spec_top_level_keys(raw)
    return raw


def build_regime1_covid_run_spec(
    block_id: str,
    seed: int,
    *,
    regime1_design_path: Path | str = DEFAULT_REGIME1_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a verified ShipSimulation run spec for one Regime 1 COVID cell."""
    r1_design = load_regime1_design(regime1_design_path)
    _validate_frozen_design_constants(r1_design)
    block_spec = resolve_block_spec(
        block_id, int(seed), design=r1_design, runtime_args=runtime_args,
    )
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    load_dp_union_04_raw(dp_path, repo_root=repo_root)
    design = load_design(str(dp_path), repo_root=str(repo_root))
    cell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=float(block_spec["theta"]),
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=int(seed),
        arm_id=PRIMARY_ARM_ID,
    )
    raw = prepare_cell_run_spec(
        design, cell, repo_root=str(repo_root), num_epochs=num_epochs,
    )
    profile = load_covid_profile(repo_root=str(repo_root))
    apply_arm_controls_to_run_spec(
        raw, profile, float(block_spec["theta"]), _arm_controls_for_block(block_spec),
    )
    apply_regime1_structural_overrides(raw, block_spec)
    raw.setdefault("campaign_parameters", {}).update({
        "campaign_id": CAMPAIGN_ID,
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "arm_id": ARM_ID,
        "occupancy_mode": block_spec["occupancy_mode"],
        "cabin_occupancy_profile": block_spec["cabin_occupancy_profile"],
        "oa_fraction": block_spec["oa_fraction"],
        "balcony_ach": block_spec["balcony_ach"],
        "dp_feb19_21_disembarkation": bool(block_spec["dp_feb19_21_disembarkation"]),
        "dp_pass1_never_swabbed_only": False,
    })
    validate_picard_run_spec_top_level_keys(raw)
    return raw


def _hist_mean(hist: Counter[int]) -> float | None:
    total = sum(hist.values())
    return (sum(k * v for k, v in hist.items()) / total) if total else None


def _is_solo_singleton_passenger(agent: Any, clique_size: int) -> bool:
    return (
        agent.role == "passenger"
        and clique_size == 1
        and len(getattr(agent, "party_member_ids", ())) == 0
    )


def _double_room_person_share(hist: Counter[int]) -> float | None:
    total_persons = sum(size * count for size, count in hist.items())
    if total_persons <= 0:
        return None
    return float(2 * hist.get(2, 0)) / float(total_persons)


def _summarize_cabin_berthing(sim: Any) -> dict[str, Any]:
    pax_hist: Counter[int] = Counter()
    crew_hist: Counter[int] = Counter()
    solo_singleton_pax = 0
    seen: set[int] = set()
    for agent in sim.engine.agents:
        if agent.agent_id in seen:
            continue
        clique = frozenset({agent.agent_id} | set(getattr(agent, "cabin_mate_ids", ())))
        seen.update(clique)
        size = len(clique)
        target = pax_hist if agent.role == "passenger" else crew_hist
        target[size] += 1
        if _is_solo_singleton_passenger(agent, size):
            solo_singleton_pax += 1
    return {
        "passenger_cabin_histogram": {str(k): int(v) for k, v in sorted(pax_hist.items())},
        "crew_cabin_histogram": {str(k): int(v) for k, v in sorted(crew_hist.items())},
        "passenger_cabin_count": int(sum(pax_hist.values())),
        "crew_cabin_count": int(sum(crew_hist.values())),
        "passenger_mean_cabin_size": _hist_mean(pax_hist),
        "crew_mean_cabin_size": _hist_mean(crew_hist),
        "passenger_double_room_person_share": _double_room_person_share(pax_hist),
        "crew_double_room_person_share": _double_room_person_share(crew_hist),
        "solo_singleton_pax_count": int(solo_singleton_pax),
        "age_coherent_cabin_swaps": int(getattr(sim, "age_coherent_cabin_swaps", 0)),
    }


def _crew_berthing_end_state(sim: Any) -> dict[str, Any]:
    """End-of-run quarantine crew-berthing state, separate from cabin allocation."""
    witness_fn = getattr(getattr(sim, "engine", None), "crew_berthing_witness", None)
    witness = witness_fn() if callable(witness_fn) else {}
    berths_held = int(witness.get("berths_held") or 0)
    restored_epoch = witness.get("restored_epoch")
    return {
        "schema": "crusher/crew-berthing-end-state/v1",
        "witness": dict(witness),
        "berths_held": berths_held,
        "restored_epoch": restored_epoch,
        "active_at_end_of_run": bool(berths_held > 0 and restored_epoch is None),
    }


def _age_gated_event_id(ev: Any) -> str | None:
    if not isinstance(ev, Mapping):
        return None
    elig = ev.get("eligible")
    if not isinstance(elig, Mapping):
        return None
    if not (elig.get("exclude_age_bands") or elig.get("age_bands")):
        return None
    ev_id = str(ev.get("id") or ev.get("event_id") or "")
    return ev_id or None


def _rhythm_age_gating_witness(sim: Any) -> dict[str, Any]:
    rhythm = getattr(sim.engine, "_rhythm", None)
    if rhythm is None:
        return {"rhythm_active": False, "age_gated_events": []}
    catalog = getattr(rhythm, "catalog", {}) or {}
    templates = catalog.get("baseline_day_templates") or {}
    events = [
        ev
        for key in _RHYTHM_DAY_KEYS
        for ev in ((templates.get(key) or {}).get("events") or [])
    ]
    gated = sorted({ev_id for ev in events if (ev_id := _age_gated_event_id(ev)) is not None})
    return {
        "rhythm_active": True,
        "age_gated_events": gated,
        "adult_only_zone_count": len(getattr(rhythm, "_adult_only_zones", ()) or ()),
    }


def _numeric_age_band_present(agents: list[Any]) -> list[str]:
    bands = {
        str(getattr(agent, "age_band", "") or "")
        for agent in agents
    }
    return sorted(
        band for band in bands
        if band.endswith("+") or (band and band[0].isdigit() and "-" in band)
    )


def _caregiver_role_enabled(role_cfg: Mapping[str, Any]) -> bool:
    enabled = role_cfg.get("enabled", False)
    if isinstance(enabled, Mapping):
        return bool(enabled.get(PATHOGEN_ID, enabled.get("*", False)))
    return bool(enabled)


def _caregiver_numeric_band_witness(sim: Any) -> dict[str, Any]:
    tx_core = getattr(sim, "tx_core", None)
    if tx_core is None or not hasattr(tx_core, "caregiver_resolved_block"):
        return {"active": False, "reason": "caregiver_resolved_block_unavailable"}
    resolved = tx_core.caregiver_resolved_block()
    roles = resolved.get("roles") if isinstance(resolved, Mapping) else None
    tending = roles.get("tending") if isinstance(roles, Mapping) else {}
    numeric_bands = _numeric_age_band_present(list(getattr(sim.engine, "agents", ()) or ()))
    tending_enabled = (
        _caregiver_role_enabled(tending)
        if isinstance(tending, Mapping)
        else False
    )
    care_age_map = resolved.get("care_response_by_host_age_band")
    responder_age_map = resolved.get("responder_draw_weight_by_band")
    required_coarse_keys = {"child", "adult", "elderly"}
    coarse_age_mapping_present = bool(
        isinstance(care_age_map, Mapping)
        and isinstance(responder_age_map, Mapping)
        and required_coarse_keys.issubset(care_age_map)
        and required_coarse_keys.issubset(responder_age_map)
    )
    active = bool(
        resolved.get("mode") == "on"
        and tending_enabled
        and numeric_bands
        and coarse_age_mapping_present
    )
    return {
        "active": active,
        "mode": resolved.get("mode"),
        "tending_enabled_for_pathogen": tending_enabled,
        "numeric_age_bands_present": numeric_bands,
        "coarse_age_mapping_present": coarse_age_mapping_present,
        "care_response_age_keys": sorted(care_age_map) if isinstance(care_age_map, Mapping) else [],
        "responder_draw_age_keys": sorted(responder_age_map) if isinstance(responder_age_map, Mapping) else [],
        "tending_response_probability": (
            list(tending.get("response_probability"))
            if isinstance(tending, Mapping) and isinstance(tending.get("response_probability"), (list, tuple))
            else None
        ),
    }


def _disembarkation_schedule_witness(raw: Mapping[str, Any]) -> dict[str, Any]:
    cfg_ov = raw.get("config_overrides") if isinstance(raw, Mapping) else None
    voyage = cfg_ov.get("voyage") if isinstance(cfg_ov, Mapping) else None
    schedule = voyage.get("disembarkation_schedule") if isinstance(voyage, Mapping) else None
    milestones = schedule.get("milestones") if isinstance(schedule, Mapping) else []
    days = sorted({
        int(item["voyage_day"])
        for item in (milestones or [])
        if isinstance(item, Mapping) and "voyage_day" in item
    })
    protocols = (
        (cfg_ov.get("scenario_schedule") or {}).get("protocols") or []
        if isinstance(cfg_ov, Mapping)
        else []
    )
    sop_end_day = next(
        (
            int(protocol["end_day"])
            for protocol in protocols
            if isinstance(protocol, Mapping)
            and protocol.get("protocol_id") == "SOP-017-DEDDEPT"
            and protocol.get("end_day") is not None
        ),
        None,
    )
    return {
        "configured_milestone_days": days,
        "feb19_21_window_milestones_configured": {30, 31, 32}.issubset(days),
        "sop017_deddept_end_day": sop_end_day,
    }


def _syndromic_arm_control_witness(sim: Any) -> dict[str, Any]:
    modalities = getattr(sim, "modalities", None)
    syndromic = modalities.get("syndromic") if isinstance(modalities, Mapping) else None
    keys = (
        "subclinical_predicate_mode",
        "dp_pass1_never_swabbed_only",
        "dp_pass1_retest_deferral_only",
        "dp_pass1_crew_tier_exclusion_only",
        "pcr_sensitivity_mode",
        "pcr_ct_coupled",
        "post_day21_rna_clearance_tail",
    )
    return {key: getattr(syndromic, key, None) for key in keys}


def _emission_arm_control_witness(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Actual resolved viable-burst controls after the emission shape is built."""
    shape = payload.get("emission_shape")
    if not isinstance(shape, Mapping):
        return {"puhach_viable_exponent": None, "within_host_correlation": None}
    resolved = shape.get("viable_burst_resolved")
    if not isinstance(resolved, Mapping):
        resolved = {}
    episodic = shape.get("episodic_burst")
    if not isinstance(episodic, Mapping):
        episodic = {}
    return {
        "puhach_viable_exponent": (
            resolved.get("puhach_viable_exponent", episodic.get("puhach_viable_exponent"))
        ),
        "within_host_correlation": (
            resolved.get("within_host_correlation", shape.get("within_host_correlation"))
        ),
    }


def _valid_episode_count(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return int(value)
    return None


def _finite_nonnegative_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) and parsed >= 0.0 else None


def _covid_infection_record_parts(agent: Any) -> tuple[int | None, float | None] | None:
    inf = getattr(agent, "infections", {}).get(PATHOGEN_ID)
    if not isinstance(inf, Mapping):
        return None
    if inf.get("status") in (None, InfectionStatus.SUSCEPTIBLE, InfectionStatus.IMMUNE):
        return None
    return (
        _valid_episode_count(inf.get("episode")),
        _finite_nonnegative_float(inf.get("incubation_days")),
    )


def _covid_infection_truth(sim: Any) -> dict[str, Any]:
    """Compact latent-truth fields needed by forward GT diagnostics.

    Only the drawn incubation period is exported. Missing values are left absent
    rather than inferred from onset observations, so downstream coverage remains
    honest for final-epoch infections whose natural history never advanced.
    """
    incubation: dict[str, float] = {}
    episode_count: dict[str, int] = {}
    n_records = 0
    for agent in getattr(sim.engine, "agents", ()) or ():
        parts = _covid_infection_record_parts(agent)
        if parts is None:
            continue
        episode, days = parts
        n_records += 1
        agent_key = str(int(agent.agent_id))
        if episode is not None:
            episode_count[agent_key] = episode
        if days is not None:
            incubation[agent_key] = days
    return {
        "schema": "crusher/covid-infection-truth/v1",
        "pathogen_id": PATHOGEN_ID,
        "incubation_days_by_agent": incubation,
        "episode_count_by_agent": episode_count,
        "n_multi_episode_infection_records": sum(1 for count in episode_count.values() if count > 1),
        "n_infection_records": int(n_records),
        "n_infection_records_with_incubation": len(incubation),
        "n_infection_records_missing_incubation": int(n_records - len(incubation)),
    }


def _kagoshima_configuration_witness(
    sim: Any,
    *,
    stratum: str,
    kagoshima_day: int,
) -> dict[str, Any]:
    rhythm = getattr(getattr(sim, "engine", None), "_rhythm", None)
    if rhythm is None:
        rhythm = getattr(sim, "rhythm_layer", None)
    overrides = getattr(rhythm, "port_call_agent_overrides", {}) if rhythm is not None else {}
    day_overrides = overrides.get(int(kagoshima_day)) if isinstance(overrides, Mapping) else None
    seeded = {
        int(aid) for aid in (getattr(sim.engine, "explicit_seed_agent_ids", None) or ())
    }
    expected_ashore = stratum == "ashore"
    configured = bool(
        isinstance(day_overrides, Mapping)
        and seeded
        and all(day_overrides.get(aid) is expected_ashore for aid in seeded)
    )
    return {
        "seeded_agent_count": len(seeded),
        "port_call_day": int(kagoshima_day),
        "expected_ashore": expected_ashore,
        "port_call_override_configured": configured,
    }


def _collect_regime1_witness(
    sim: Any,
    block_spec: Mapping[str, Any],
    raw: Mapping[str, Any],
    *,
    kagoshima_day: int,
    initial_berthing: Mapping[str, Any],
) -> dict[str, Any]:
    rar = getattr(sim.tx_core, "room_air_removal", None)
    dis = getattr(sim, "disembarkation_controller", None)
    dis_tel = dis.telemetry() if dis is not None and hasattr(dis, "telemetry") else None
    schedule_witness = _disembarkation_schedule_witness(raw)
    caregiver = _caregiver_numeric_band_witness(sim)
    realized_arm_controls = _syndromic_arm_control_witness(sim)
    end_of_run_berthing = _summarize_cabin_berthing(sim)
    initial_day0_berthing = copy.deepcopy(initial_berthing)
    return {
        "contrast_id": block_spec["contrast_id"],
        "block_id": block_spec["block_id"],
        "catalog_protocols_path": (raw.get("catalog") or {}).get("protocols_path"),
        "arm_label": block_spec["arm_label"],
        "theta": float(block_spec["theta"]),
        "occupancy_mode": block_spec["occupancy_mode"],
        "cabin_occupancy_profile": block_spec["cabin_occupancy_profile"],
        "kagoshima_stratum_mode": block_spec["kagoshima_stratum"],
        "resolved_kagoshima_stratum": block_spec["resolved_kagoshima_stratum"],
        "oa_fraction_requested": block_spec["oa_fraction"],
        "balcony_ach_requested": block_spec["balcony_ach"],
        "dp_feb19_21_disembarkation_requested": bool(block_spec["dp_feb19_21_disembarkation"]),
        "dp_pass1_never_swabbed_only": realized_arm_controls["dp_pass1_never_swabbed_only"],
        "dp_pass1_retest_deferral_only": realized_arm_controls["dp_pass1_retest_deferral_only"],
        "dp_pass1_crew_tier_exclusion_only": realized_arm_controls["dp_pass1_crew_tier_exclusion_only"],
        "realized_arm_controls": realized_arm_controls,
        "realized_oa_fraction_override": getattr(sim, "outdoor_air_fraction_override", None),
        "realized_balcony_ach": (
            getattr(rar, "balcony_outdoor_air_exchange_per_hour", None) if rar is not None else None
        ),
        "kagoshima_configuration": _kagoshima_configuration_witness(
            sim,
            stratum=str(block_spec["resolved_kagoshima_stratum"]),
            kagoshima_day=kagoshima_day,
        ),
        "disembarkation_controller_present": dis is not None,
        "realized_disembarkation_armed": bool(
            schedule_witness["feb19_21_window_milestones_configured"],
        ),
        "disembarkation_schedule": schedule_witness,
        "realized_allow_crew_disembarkation": (
            bool(getattr(dis, "allow_crew_disembarkation", False)) if dis is not None else None
        ),
        "realized_disembarkation_telemetry": dis_tel,
        "berthing": end_of_run_berthing,
        "berthing_initial_day0": initial_day0_berthing,
        "berthing_end_of_run": copy.deepcopy(end_of_run_berthing),
        "berthing_capture": {
            "schema": "crusher/cabin-berthing-capture/v1",
            "legacy_berthing_field_semantics": "end_of_run",
            "initial_day0_epoch": 0,
            "end_of_run_epoch": int(getattr(sim.engine, "epoch", getattr(sim, "epoch", 0)) or 0),
            "initial_day0_captured": bool(initial_day0_berthing),
        },
        "quarantine_crew_berthing_end_state": _crew_berthing_end_state(sim),
        "rhythm": _rhythm_age_gating_witness(sim),
        "caregiver_numeric_band_active": bool(caregiver["active"]),
        "caregiver": caregiver,
    }


def run_regime1_covid_cell(
    block_id: str,
    seed: int,
    *,
    regime1_design_path: Path | str = DEFAULT_REGIME1_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
    runtime_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one Regime 1 Wave 1B COVID cell through ShipSimulation."""
    r1_design = load_regime1_design(regime1_design_path)
    _validate_frozen_design_constants(r1_design)
    block_spec = resolve_block_spec(
        block_id, int(seed), design=r1_design, runtime_args=runtime_args,
    )
    dp_path = (
        Path(dp_union_04_design_path)
        if dp_union_04_design_path is not None
        else repo_root / DEFAULT_DP_UNION_04_DESIGN_REL
    )
    raw_dp_design = load_dp_union_04_raw(dp_path, repo_root=repo_root)
    kag_cfg = raw_dp_design.get("kagoshima_excursion_balance") or {}
    kagoshima_day = int(kag_cfg.get("voyage_day", DEFAULT_KAGOSHIMA_VOYAGE_DAY))
    design = load_design(str(dp_path), repo_root=str(repo_root))
    theta = float(block_spec["theta"])
    stratum = str(block_spec["resolved_kagoshima_stratum"])
    cell = ScreenCell(
        index=0,
        scenario_id=design.scenario_id,
        theta=theta,
        infection_age_days=float(design.infection_age_days[0]),
        imports=int(design.imports[0]),
        seed=int(seed),
        arm_id=PRIMARY_ARM_ID,
    )
    profile = load_covid_profile(repo_root=str(repo_root))
    controls = _arm_controls_for_block(block_spec)
    initial_berthing_holder: dict[str, Any] = {}

    def _capture_initial_berthing_before_run(s: Any) -> None:
        initial_berthing_holder.clear()
        initial_berthing_holder.update(_summarize_cabin_berthing(s))
        _configure_kagoshima_before_run(s, stratum, kagoshima_day)

    def _runner(des: Any, scell: ScreenCell) -> dict[str, Any]:
        raw = prepare_cell_run_spec(
            des, scell, num_epochs=num_epochs, repo_root=str(repo_root),
        )
        apply_arm_controls_to_run_spec(raw, profile, theta, controls)
        apply_regime1_structural_overrides(raw, block_spec)
        ledger = QuarantineAttributionLedger()
        observer = _KagoshimaExcursionObserver(ledger, kagoshima_voyage_day=kagoshima_day)
        sim = run_fit_spec(
            raw,
            repo_root=str(repo_root),
            epoch_observer=observer.observe,
            before_run=_capture_initial_berthing_before_run,
        )
        out = cell_payload(des, scell, sim, ledger, raw)
        finalized = _finalize_cell_payload(
            out,
            sim=sim,
            ledger=ledger,
            observer=observer,
            raw=raw,
            profile=profile,
            theta=theta,
            seed=int(seed),
            resolved_stratum=stratum,
        )
        finalized["num_epochs"] = int(
            getattr(sim, "num_epochs", (raw.get("run") or {}).get("num_epochs")),
        )
        finalized["epoch_duration_hours"] = float(sim.clock.hours_per_epoch)
        finalized["infection_truth"] = _covid_infection_truth(sim)
        witness = _collect_regime1_witness(
            sim,
            block_spec,
            raw,
            kagoshima_day=kagoshima_day,
            initial_berthing=initial_berthing_holder,
        )
        witness["realized_emission_controls"] = _emission_arm_control_witness(finalized)
        finalized["regime1_witness"] = witness
        return finalized

    payload = run_cell(design, cell, runner=_runner)
    payload["campaign_id"] = CAMPAIGN_ID
    payload["block_id"] = block_id
    payload["contrast_id"] = block_spec["contrast_id"]
    payload["arm_label"] = block_spec["arm_label"]
    payload["arm_id"] = ARM_ID
    payload["biology_seed"] = int(seed)
    payload["crn_paired"] = True
    payload["regime1_design_sha256"] = regime1_design_sha256(regime1_design_path)
    payload.setdefault("cell", {}).update({
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "arm_id": ARM_ID,
        "biology_seed": int(seed),
        "crn_paired": True,
        "prestratified_kagoshima_stratum": stratum,
        "kagoshima_stratum_verified": bool(payload.get("kagoshima_stratum_verified")),
    })
    role_day31 = extract_cell_role_stratified_day31(payload)
    if role_day31 is not None:
        payload["role_stratified_day31"] = role_day31
    payload["realized_generation_time_d0_15"] = extract_cell_realized_generation_time(payload)
    payload["cohort_forward_generation_time"] = extract_cell_cohort_forward_generation_time(payload)
    return payload


def _runtime_args_from_namespace(args: argparse.Namespace) -> dict[str, Any]:
    runtime: dict[str, Any] = {
        "theta": args.theta,
        "oa_fraction": args.oa_fraction,
        "balcony_ach": args.balcony_ach,
        "occupancy_mode": args.occupancy_mode,
        "cabin_occupancy_profile": args.cabin_occupancy_profile,
        "kagoshima_stratum": args.kagoshima_stratum,
    }
    if args.dp_feb19_21_disembarkation is not None:
        runtime["dp_feb19_21_disembarkation"] = args.dp_feb19_21_disembarkation == "true"
    return {key: value for key, value in runtime.items() if value is not None}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--block", required=True, help="Pre-registered Regime 1 block ID")
    parser.add_argument("--seed", required=True, type=int, help="Pre-registered seed")
    parser.add_argument("--out", required=True, help="Output directory for cell JSON")
    parser.add_argument("--design", default=DEFAULT_REGIME1_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--num-epochs", type=int, default=None)
    parser.add_argument("--theta", type=float, default=None)
    parser.add_argument("--oa-fraction", type=float, default=None)
    parser.add_argument("--balcony-ach", type=float, default=None)
    parser.add_argument("--dp-feb19-21-disembarkation", choices=("true", "false"), default=None)
    parser.add_argument("--occupancy-mode", default=None)
    parser.add_argument("--cabin-occupancy-profile", default=None)
    parser.add_argument("--kagoshima-stratum", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    payload = run_regime1_covid_cell(
        args.block,
        args.seed,
        regime1_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        num_epochs=args.num_epochs,
        runtime_args=_runtime_args_from_namespace(args),
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / regime1_artifact_name(args.block, args.seed)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
