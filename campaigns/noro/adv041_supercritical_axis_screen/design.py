#!/usr/bin/env python3
"""Frozen ADV-041 same-host supercritical axis-screen design matrix."""

from __future__ import annotations

import copy
from typing import Any

from tools.reproducibility.noro_supercritical_axis_screen import (
    ADV041_CRN_SEEDS,
    CANONICAL_SUPERCRITICAL_AXES,
    DEFAULT_BASELINE_DOSE_ADJ,
    DEFAULT_DOSE_ADJ_REFERENCE,
    DEFAULT_HULL,
    DEFAULT_PATHOGEN,
    DEFAULT_PATHOGEN_BUNDLE,
    DEFAULT_PATHOGEN_ID,
    DEFAULT_VOYAGE_EPOCHS,
    AxisRungSpec,
    axis_override_channel,
    is_dose_adjustment_path,
)

PATHOGEN_ID = DEFAULT_PATHOGEN_ID
BUNDLE_ID = DEFAULT_PATHOGEN_BUNDLE
CRN_SEEDS = tuple(ADV041_CRN_SEEDS)

HULL: dict[str, Any] = {
    "hull_label": DEFAULT_HULL,
    "platform_id": DEFAULT_HULL,
    "passengers": 1350,
    "crew": 560,
    "epochs": DEFAULT_VOYAGE_EPOCHS,
}

EXPLICIT_SEED = {
    "pathogen": PATHOGEN_ID,
    "count": 5,
    "role": "passenger",
    "epoch": 0,
    "onset_day": -1.0,
    "infection_age_days": 2.2,
    "measurement_note": (
        "five explicit symptomatic infectious passenger introductions, "
        "copied from the frozen P7 design"
    ),
}

OPERATING_POINT = {
    "hull": DEFAULT_HULL,
    "pathogen": DEFAULT_PATHOGEN,
    "pathogen_id": PATHOGEN_ID,
    "pathogen_bundle": BUNDLE_ID,
    "baseline_dose_adjustment": DEFAULT_BASELINE_DOSE_ADJ,
    "dose_adjustment_reference": DEFAULT_DOSE_ADJ_REFERENCE,
    "explicit_introductions": int(EXPLICIT_SEED["count"]),
    "voyage_epochs": DEFAULT_VOYAGE_EPOCHS,
    "wearable_monitoring_enabled": False,
    "diagnostic_cascade_enabled": False,
}


def canonical_seed_index(seed: int) -> int:
    """Return the canonical array/artifact index for one CRN seed."""
    if seed not in CRN_SEEDS:
        raise ValueError(f"ADV-041 seed {seed!r} is outside the frozen 9101..9120 set")
    return CRN_SEEDS.index(int(seed))


def _set_nested(mapping: dict[str, Any], dotted_path: str, value: Any) -> None:
    parts = str(dotted_path).split(".")
    if not parts or any(not part for part in parts):
        raise ValueError(f"invalid override path {dotted_path!r}")
    cursor = mapping
    for part in parts[:-1]:
        child = cursor.setdefault(part, {})
        if not isinstance(child, dict):
            raise ValueError(f"override path {dotted_path!r} crosses a scalar")
        cursor = child
    cursor[parts[-1]] = copy.deepcopy(value)


def axis_execution_overrides(
    axis_spec: AxisRungSpec | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Map one canonical axis to Picard config/pathogen override channels."""
    if axis_spec is None:
        return {}, None
    if is_dose_adjustment_path(axis_spec.parameter_path):
        allowed = {"dose_adjustment", f"{PATHOGEN_ID}.dose_adjustment"}
        if axis_spec.parameter_path not in allowed:
            raise ValueError(
                f"dose axis path {axis_spec.parameter_path!r} is not the canonical norwalk_gi path",
            )
        leaf = axis_spec.parameter_path.rsplit(".", 1)[-1]
        return {}, {PATHOGEN_ID: {leaf: copy.deepcopy(axis_spec.perturbed_value)}}
    if axis_override_channel(axis_spec) != "config_overrides":
        raise ValueError(f"axis {axis_spec.axis_id!r} has no executable override channel")
    overrides: dict[str, Any] = {}
    _set_nested(overrides, axis_spec.parameter_path, axis_spec.perturbed_value)
    return overrides, None


def canonical_rungs() -> list[AxisRungSpec | None]:
    """Baseline first, then the eight frozen axes in canonical order."""
    return [None, *CANONICAL_SUPERCRITICAL_AXES]


def rung_identity(axis_spec: AxisRungSpec | None) -> dict[str, Any]:
    """Machine-readable axis identity embedded in one artifact rung."""
    if axis_spec is None:
        return {
            "axis_id": "baseline",
            "parameter_path": "baseline",
            "override_channel": "baseline",
        }
    return {
        "axis_id": axis_spec.axis_id,
        "parameter_path": axis_spec.parameter_path,
        "override_channel": axis_override_channel(axis_spec),
    }
