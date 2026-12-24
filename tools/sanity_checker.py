#!/usr/bin/env python3
"""
sanity_checker.py – Configuration Sanity Gatekeeper
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Scans Crusher Labs configuration files prior to an orchestrator run and
throws explicit errors if the data contains logical or physical
contradictions.  Uses pydantic models for strict structural validation.

Checks:
  1. Mathematical bound violations (probabilities, volumes, non-negative constraints)
  2. Graph referential integrity (orphan edges, ghost destinations)
  3. Logical contradictions (transmission routes, material references)

Usage::

    python tools/sanity_checker.py
    python tools/sanity_checker.py --config-dir data/config \\
                                    --platform-dir data/platforms/destroyer_baseline \\
                                    --pathogen-dir data/pathogens
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import warnings
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROVISIONING_SOURCES_JSON = "provisioning_sources.json"
sys.path.insert(0, _REPO_ROOT)

from pydantic import (  # noqa: E402  (imported after the sys.path insert above)
    BaseModel,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from crusher_labs.modalities.clinical_strain_typing import (  # noqa: E402
    AssayConfigError,
    SequencingAssay,
)
from engines.fomite_surfaces import (  # noqa: E402
    parse_per_surface_config,
)
from engines.illness_duration import IllnessDurationModel  # noqa: E402
from engines.incubation import IncubationModel  # noqa: E402
from engines.strain_state import (  # noqa: E402
    StrainConfigError,
    StrainEvolutionConfig,
)
from engines.transmission_core import (  # noqa: E402
    COMMON_SOURCE_LOT_ITEM_LINES,
    HIGH_TOUCH_AREA_M2,
    HIGH_TOUCH_AREA_SCALE_BOUNDS,
    _parse_flush_surface_deposition_fraction,
)
from picard_framework.simulation.role_checkpoints import (  # noqa: E402
    checkpoint_epoch_index,
)
from simulation_utils import asset_defaults  # noqa: E402
from simulation_utils.paths import validated_open  # noqa: E402


def _config_value_with_retired_alias(
    section: dict[str, Any],
    canonical_key: str,
    retired_key: str,
    default: Any = None,
) -> Any:
    """Read a canonical config value while warning on its retired alias."""
    if canonical_key in section:
        return section[canonical_key]
    if retired_key in section:
        warnings.warn(
            f"{retired_key} is deprecated; use {canonical_key}",
            DeprecationWarning,
            stacklevel=3,
        )
        return section[retired_key]
    return default

# ── ANSI colour codes ────────────────────────────────────────────────────

_GREEN = "\033[92m"
_YELLOW = "\033[93m"
_RED = "\033[91m"
_CYAN = "\033[96m"
_BOLD = "\033[1m"
_RESET = "\033[0m"

_PROTOCOLS_JSON = os.path.basename(asset_defaults.PROTOCOLS_CONFIG)
_ACTIVE_PROFILES_JSON = os.path.basename(asset_defaults.DEFAULT_PATHOGEN_PROFILES)
_SPATIAL_LAYOUT_JSON = asset_defaults.SPATIAL_LAYOUT_FILENAME
_AIR_FLOW_PATHS_JSON = asset_defaults.AIR_FLOW_PATHS_FILENAME
_RESOURCE_COSTS_JSON = os.path.basename(asset_defaults.RESOURCE_COSTS_CONFIG)
_CONFIG_YAML = "config.yaml"

# Sourced interval for immunosuppression prevalence in adults: Harpaz 2016
# (NHIS 2013, 2.7%), Martinson 2024 (6.6% in 2021, 7.4% in 2022),
# Lopez-Gigosos 2020 (24 of 1,196 international travellers, 2.0%). Grade B; the
# width is era and population, not uncertainty. Advisory, not a bound.
_IMM_FRACTION_LOW = 0.02
_IMM_FRACTION_HIGH = 0.074


class Severity(str, Enum):
    ERROR = "ERROR"
    WARN = "WARN"


@dataclass
class Finding:
    severity: Severity
    file: str
    rule: str
    message: str


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)

    def error(self, file: str, rule: str, msg: str) -> None:
        self.findings.append(Finding(Severity.ERROR, file, rule, msg))

    def warn(self, file: str, rule: str, msg: str) -> None:
        self.findings.append(Finding(Severity.WARN, file, rule, msg))

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == Severity.ERROR]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == Severity.WARN]

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0


# ── Pydantic models ─────────────────────────────────────────────────────

class ZoneDisplay(BaseModel):
    x: float
    y: float


# Zone type vocabulary, kept identical to
# schemas/spatial_layout.schema.json $defs.Zone.type.enum so the checker and
# the schema cannot drift.
ZONE_TYPES = frozenset({
    "Free", "Dining", "Room", "Medical", "Engineering", "Cabin_Corridor",
    "Sanitary",
})


class SpatialZone(BaseModel):
    id: str
    type: str
    traffic: str = "medium"
    volume_m3: float = 100.0
    floor_area_m2: float | None = None
    ceiling_height_m: float | None = None
    elevation_m: float | None = None
    deck: str = "main"
    display: ZoneDisplay
    description: str | None = None
    base_ach: float | None = None
    serves: list[str] | None = None
    hot_bunk_ratio: int | None = None
    zone_function: str | None = None
    dining_service_type: str | None = None
    exposure: str | None = None

    @field_validator("hot_bunk_ratio")
    @classmethod
    def hot_bunk_ratio_sane(cls, v: int | None) -> int | None:
        if v is not None and (isinstance(v, bool) or v < 1):
            raise ValueError(
                f"hot_bunk_ratio must be a positive integer, got {v}",
            )
        return v

    @field_validator("type")
    @classmethod
    def type_in_vocabulary(cls, v: str) -> str:
        if v not in ZONE_TYPES:
            raise ValueError(
                f"zone type {v!r} not in the schema enum {sorted(ZONE_TYPES)}",
            )
        return v

    @field_validator("volume_m3")
    @classmethod
    def volume_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError(f"volume_m3 must be positive, got {v}")
        return v

    @field_validator("floor_area_m2")
    @classmethod
    def floor_area_positive(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError(f"floor_area_m2 must be positive, got {v}")
        return v

    @field_validator("ceiling_height_m")
    @classmethod
    def ceiling_height_positive(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError(f"ceiling_height_m must be positive, got {v}")
        return v


class SpatialLayout(BaseModel):
    platform: str
    zones: list[SpatialZone]
    description: str | None = None
    deck_dimensions: dict[str, Any] | None = None
    # ``graywater_zones`` is the canonical key; ``greywater_zones`` (British
    # spelling) is accepted as a deprecated alias and resolved below.
    graywater_zones: list[str] | None = None
    greywater_zones: list[str] | None = None

    @property
    def effective_graywater_zones(self) -> list[str] | None:
        return self.graywater_zones or self.greywater_zones


class HVACZone(BaseModel):
    id: str
    rooms: list[str]
    ach: float = 6.0
    oa_fraction: float | None = None
    hvac_duty: float | None = None
    description: str | None = None

    @field_validator("ach")
    @classmethod
    def ach_positive(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"ach must be non-negative, got {v}")
        return v


class CrossZoneLink(BaseModel):
    from_zone: str = Field(alias="from")
    to_zone: str = Field(alias="to")
    flow_rate_m3h: float = 50.0
    is_hvac_ducted: bool = False
    direction: Literal["oneway", "bidirectional"] | None = None
    mechanism: Literal["prescribed_flow", "pressure_opening"] | None = None
    filtered: bool | None = None
    path: str | None = None
    description: str | None = None

    model_config = {"populate_by_name": True}

    @field_validator("flow_rate_m3h")
    @classmethod
    def flow_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"flow_rate_m3h must be non-negative, got {v}")
        return v


class AdjacencyEdge(BaseModel):
    from_zone: str = Field(alias="from")
    to_zone: str = Field(alias="to")
    type: str = "passageway"

    model_config = {"populate_by_name": True}


class AirFlowPaths(BaseModel):
    platform: str
    oa_fraction: float | None = None
    hvac_duty: float | None = None
    hvac_zones: list[HVACZone] = []
    cross_zone_links: list[CrossZoneLink] = []
    adjacency: list[AdjacencyEdge] = []
    description: str | None = None


class ProtocolTrigger(BaseModel):
    instrument_class: str
    stoplight_level: str
    min_zones_affected: int = 1
    min_agents_affected: int | None = None
    min_modes_affected: int | None = None

    @field_validator("stoplight_level")
    @classmethod
    def valid_stoplight(cls, v: str) -> str:
        valid = {"GREEN", "AMBER", "RED"}
        if v.upper() not in valid:
            raise ValueError(f"stoplight_level must be one of {valid}, got '{v}'")
        return v.upper()


class ProtocolCosts(BaseModel):
    financial_usd: float = 0.0
    materials: dict[str, int] = {}
    labor_person_hours: float = 0.0

    @field_validator("financial_usd")
    @classmethod
    def cost_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"financial_usd must be non-negative, got {v}")
        return v

    @field_validator("labor_person_hours")
    @classmethod
    def labor_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"labor_person_hours must be non-negative, got {v}")
        return v


class StandingProtocol(BaseModel):
    protocol_id: str
    name: str
    description: str | None = None
    trigger: ProtocolTrigger
    modifiers: dict[str, Any] = {}
    costs_per_epoch: ProtocolCosts = ProtocolCosts()
    activation_costs: ProtocolCosts = ProtocolCosts()
    category: str = "intervention"


class ProtocolsConfig(BaseModel):
    protocols: list[StandingProtocol]
    description: str | None = None


class HazardFrailty(BaseModel):
    """FRAILTY-V1 declared per-host frailty draw on the infection hazard."""

    enabled: bool
    distribution: str
    cv: float

    @model_validator(mode="after")
    def check_frailty(self) -> "HazardFrailty":
        if self.distribution not in ("gamma", "lognormal"):
            raise ValueError(
                f"frailty.distribution must be gamma|lognormal, "
                f"got {self.distribution!r}",
            )
        if not math.isfinite(self.cv) or self.cv < 0:
            raise ValueError(f"frailty.cv must be finite and >= 0, got {self.cv}")
        return self


class DoseResponse(BaseModel):
    model: str = "beta_poisson"
    alpha: float | None = None
    beta: float | None = None
    susceptibility_scale: float | None = None
    k: float | None = None
    frailty: HazardFrailty | None = None
    haber_ct_threshold: float | None = None
    symptomatic: bool | None = None

    @model_validator(mode="after")
    def check_model_params(self) -> "DoseResponse":
        if self.model == "beta_poisson":
            self._check_beta_poisson_params()
        elif self.model == "exponential":
            self._check_exponential_params()
        elif self.model == "cumulative_toxicity":
            self._check_cumulative_toxicity_params()
        else:
            raise ValueError(f"Unknown dose-response model: {self.model}")
        return self

    def _check_cumulative_toxicity_params(self) -> None:
        if self.haber_ct_threshold is None:
            raise ValueError(
                "cumulative_toxicity model requires 'haber_ct_threshold'",
            )
        if (
            not math.isfinite(self.haber_ct_threshold)
            or self.haber_ct_threshold <= 0
        ):
            raise ValueError(
                "haber_ct_threshold must be finite and positive, got "
                f"{self.haber_ct_threshold}",
            )

    def _check_beta_poisson_params(self) -> None:
        if self.alpha is None:
            raise ValueError("beta_poisson model requires 'alpha' parameter")
        if self.beta is None:
            raise ValueError("beta_poisson model requires 'beta' parameter")
        if self.alpha <= 0:
            raise ValueError(f"alpha must be positive, got {self.alpha}")
        if self.beta <= 0:
            raise ValueError(f"beta must be positive, got {self.beta}")
        if (
            self.susceptibility_scale is not None
            and (
                not math.isfinite(self.susceptibility_scale)
                or self.susceptibility_scale <= 0
            )
        ):
            raise ValueError(
                "susceptibility_scale must be finite and positive",
            )

    def _check_exponential_params(self) -> None:
        if self.k is None:
            raise ValueError("exponential model requires 'k' parameter")
        if self.k <= 0:
            raise ValueError(f"k must be positive, got {self.k}")


class SeverityModel(BaseModel):
    states: list[str]
    base_probabilities: list[float]
    base_probabilities_by_age_band: dict[str, list[float]] = {}
    prior: dict[str, Any] = {}
    fatality_probability_by_severity: Any | None = None
    trajectory_ladder_offsets_by_day: list[int] | None = None
    evidence_grade: str = ""

    @model_validator(mode="after")
    def validate_shape(self) -> "SeverityModel":
        expected = [
            "asymptomatic", "subclinical", "mild", "moderate", "severe_critical",
        ]
        if self.states != expected:
            raise ValueError("severity_model.states must use canonical five-state order")
        if len(self.base_probabilities) != 5:
            raise ValueError("severity_model.base_probabilities must have length 5")
        if any(
            not math.isfinite(value) or not 0.0 <= value <= 1.0
            for value in self.base_probabilities
        ):
            raise ValueError("severity_model.base_probabilities must be finite and bounded")
        if not math.isclose(sum(self.base_probabilities), 1.0):
            raise ValueError("severity_model.base_probabilities must sum to 1.0")
        if self.base_probabilities[0] >= 1.0:
            raise ValueError("severity_model.base_probabilities[0] must be < 1")
        if self.fatality_probability_by_severity is not None:
            raise NotImplementedError(
                "severity-conditioned fatality is not implemented",
            )
        offsets = self.trajectory_ladder_offsets_by_day
        if offsets is not None and (not offsets or any(off > 0 for off in offsets)):
            raise ValueError(
                "severity_model.trajectory_ladder_offsets_by_day entries are "
                "rungs below the peak: non-empty and never positive",
            )
        return self

    @model_validator(mode="after")
    def validate_age_bands(self) -> "SeverityModel":
        """Per-band vectors are distributions that move only the case mix.

        The draw renormalises over the four symptomatic states, so a band's
        asymptomatic entry must equal the reference vector's or it would
        declare a presenting fraction the draw discards unseen.
        """
        reference = self.base_probabilities[0]
        for band, vector in self.base_probabilities_by_age_band.items():
            label = f"severity_model.base_probabilities_by_age_band.{band}"
            if len(vector) != 5 or any(
                not math.isfinite(value) or not 0.0 <= value <= 1.0
                for value in vector
            ):
                raise ValueError(f"{label} must have five bounded values")
            if not math.isclose(sum(vector), 1.0):
                raise ValueError(f"{label} must sum to 1.0")
            if not math.isclose(vector[0], reference):
                raise ValueError(
                    f"{label}[0] must equal base_probabilities[0]: a band "
                    "moves the case mix inside presentation, never the "
                    "asymptomatic share",
                )
        return self


class ObservationModel(BaseModel):
    system: str
    syndrome_case_eligibility_by_severity: list[float]
    reporting_probability_by_severity_pre_recognition: list[float]
    reporting_probability_by_severity_post_recognition: list[float]
    active_screening: dict[str, Any] | None = None
    lab_sampling_probability_by_severity: list[float] = []
    assay_sensitivity: float | None = None
    assay_sensitivity_by_time_since_infection: Any | None = None
    detectable_duration_days: float | None = None
    detectable_duration_notes: str | None = None
    episode_reporting_window_days: float
    reporting_belief_scaling: Literal["none"] = "none"

    @model_validator(mode="after")
    def validate_vectors(self) -> "ObservationModel":
        vectors = (
            self.syndrome_case_eligibility_by_severity,
            self.reporting_probability_by_severity_pre_recognition,
            self.reporting_probability_by_severity_post_recognition,
            self.lab_sampling_probability_by_severity,
        )
        for vector in vectors:
            if len(vector) != 5 or any(
                not math.isfinite(value) or not 0.0 <= value <= 1.0
                for value in vector
            ):
                raise ValueError("observation severity vectors must have five bounded values")
            if abs(vector[0]) >= 1e-15 or any(
                left > right for left, right in zip(vector, vector[1:])
            ):
                raise ValueError(
                    "observation severity vectors must start at zero and be non-decreasing",
                )
        if self.episode_reporting_window_days <= 0:
            raise ValueError("episode_reporting_window_days must be positive")
        if self.assay_sensitivity is not None and not (
            0.0 <= self.assay_sensitivity <= 1.0
        ):
            raise ValueError("assay_sensitivity must lie in [0, 1]")
        self._validate_active_screening()
        self._validate_sensitivity_curve()
        return self

    def _validate_sensitivity_curve(self) -> None:
        """A day-indexed detectability curve, or nothing.

        Only a list is implemented: it is indexed by days since infection and
        its last entry is held. A scalar declared beside it is refused as a
        second parameterisation of the same quantity.
        """
        if self.detectable_duration_days is not None and (
            not math.isfinite(float(self.detectable_duration_days))
            or float(self.detectable_duration_days) <= 0.0
        ):
            raise ValueError(
                "detectable_duration_days must be finite and positive",
            )
        curve = self.assay_sensitivity_by_time_since_infection
        if curve is None:
            return
        if not isinstance(curve, list):
            raise NotImplementedError(
                "only a day-indexed list of assay sensitivities is implemented",
            )
        if not curve or any(
            not math.isfinite(float(value)) or not 0.0 <= float(value) <= 1.0
            for value in curve
        ):
            raise ValueError(
                "assay_sensitivity_by_time_since_infection must be a "
                "non-empty list of probabilities",
            )
        if self.assay_sensitivity is not None:
            raise ValueError(
                "assay_sensitivity and "
                "assay_sensitivity_by_time_since_infection are one quantity: "
                "declare the curve or the scalar, not both",
            )
        if self.detectable_duration_days is None:
            raise ValueError(
                "observation_model.detectable_duration_days is required "
                "whenever assay_sensitivity_by_time_since_infection is "
                "declared (ADV-050: prevents indefinite tail hold)",
            )

    def _validate_active_screening(self) -> None:
        screening = self.active_screening or {}
        if screening.get("selection_probability_by_time") is not None:
            raise NotImplementedError(
                "time-varying screening selection is not implemented",
            )
        selection = screening.get("selection_probability_per_day")
        if selection is None:
            return
        value = float(selection)
        if not 0.0 <= value <= 1.0:
            raise ValueError(
                "selection_probability_per_day must lie in [0, 1]",
            )


class PathogenProfile(BaseModel):
    pathogen_id: str
    name: str
    category: str = ""
    transmission_routes: list[str] = []
    shedding_curve_log10: list[float] = []
    asymptomatic_shedding_log10: list[float] = []
    dose_adjustment: float = 1.0
    dose_response: DoseResponse | None = None
    # Hill parameters (eta, gamma) plus the HOST-AGE-02 per-band factor
    # map and its provenance notes string.
    illness_probability: dict[str, float | dict[str, float] | str] = {}
    symptomatic_fraction: float | None = None
    symptomatic_fraction_by_age_band: dict[str, float] | None = None
    presentation_age_mode: str | None = None
    severity_age_mode: str | None = None
    susceptibility_age_mode: str | None = None
    presentation_draw_mode: str | None = None
    airborne_emission_mode: str | None = None
    severity_model: SeverityModel | None = None
    observation_model: ObservationModel | None = None
    recovery_day: int = 3
    shedding_duration_days: float | None = None
    chronic_shedder_fraction: float | None = None
    chronic_shedding_duration_days: dict[str, float] | None = None
    surface_deposition_fraction: float = 0.0001
    airborne_emission_fraction: float | None = None
    surface_decay_log10_per_day: float | None = None
    hand_to_surface_drying_multiplier: float | None = None
    emesis_titre_gec_per_ml_range: list[float] | None = None
    emesis_censored_titre_gec_per_ml_range: list[float] | None = None
    base_susceptibility: float = 1.0
    microflora_disruption: dict[str, Any] = {}
    food_contamination: dict[str, Any] = {}
    environmental_contamination: dict[str, Any] = {}
    route_efficiency_multipliers: dict[str, float] = {}
    route_efficiency_multipliers_notes: str | None = None
    transmission_route_weights: dict[str, float] = {}
    # Declared only to be refused (#25), so they take any shape: a profile
    # carrying one is rejected for existing, not for being malformed.
    pre_establishment_clearance: Any = None
    route_clearance_rate_per_hour: Any = None
    route_clearance_rates_per_hour: Any = None
    gastric_survival_fraction: Any = None
    contact_transfer_fraction: Any = None
    innate_nonsusceptible_fraction: float = 0.0
    secretor_negative_fraction: float | None = None
    secretor_negative_relative_susceptibility: float | None = None
    nonsusceptible_mechanism: str = "none"
    introduction_epoch: int = 0
    initial_infected: int | None = 1
    initial_time_infected: int = 0
    shedding_profile: dict[str, Any] = {}
    incubation: dict[str, Any] = {}
    illness_duration: dict[str, Any] | None = None
    boarding: dict[str, Any] | None = None
    symptom_onset_day: float | None = None
    strain_evolution: dict[str, Any] = {}
    sequencing_assay: dict[str, Any] = {}
    symptom_severity: dict[str, Any] | None = None

    @model_validator(mode="after")
    def one_route_efficiency_parameterisation(self) -> "PathogenProfile":
        """Route efficiency is parameterised once, by the multipliers (#25)."""
        clearance = {
            "pre_establishment_clearance": self.pre_establishment_clearance,
            "route_clearance_rate_per_hour": self.route_clearance_rate_per_hour,
            "route_clearance_rates_per_hour": (
                self.route_clearance_rates_per_hour
            ),
            "gastric_survival_fraction": self.gastric_survival_fraction,
        }
        for name, value in clearance.items():
            if value is not None:
                raise ValueError(
                    f"{name} parameterises route efficiency a second time; "
                    "route_efficiency_multipliers owns it. Convert measured "
                    "clearance rates with engines.transmission_core."
                    "route_efficiency_from_clearance_rates and declare the "
                    "result there",
                )
        if self.contact_transfer_fraction is not None:
            raise ValueError(
                "contact_transfer_fraction scales the direct-contact pathway "
                "dose from the same position as route_efficiency_multipliers"
                "['direct_contact'], so only their product is identifiable; "
                "the multipliers own the route (#22)",
            )
        if self.route_efficiency_multipliers and self.transmission_route_weights:
            raise ValueError(
                "route_efficiency_multipliers and its deprecated alias "
                "transmission_route_weights are the same field; declare one",
            )
        return self

    @model_validator(mode="after")
    def reject_retired_severity_model(self) -> "PathogenProfile":
        if self.symptom_severity is not None:
            raise ValueError("symptom_severity is retired; use severity_model")
        if self.severity_model is None and self.observation_model is None:
            return self
        if self.severity_model is None or self.observation_model is None:
            raise ValueError("severity_model and observation_model must be paired")
        return self

    @field_validator("initial_time_infected")
    @classmethod
    def initial_time_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError(f"initial_time_infected must be non-negative, got {v}")
        return v

    @field_validator("innate_nonsusceptible_fraction")
    @classmethod
    def nonsus_frac_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(
                f"innate_nonsusceptible_fraction must be in [0,1], got {v}"
            )
        return v

    @field_validator(
        "route_efficiency_multipliers", "transmission_route_weights",
    )
    @classmethod
    def route_weights_non_negative(
        cls, v: dict[str, float], info: ValidationInfo,
    ) -> dict[str, float]:
        for k, val in v.items():
            if float(val) < 0:
                raise ValueError(
                    f"{info.field_name}[{k}] must be non-negative, got {val}"
                )
        return v

    @field_validator("surface_deposition_fraction")
    @classmethod
    def deposition_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(
                f"surface_deposition_fraction must be in [0,1], got {v}"
            )
        return v

    @field_validator("airborne_emission_fraction")
    @classmethod
    def airborne_emission_bounded(cls, v: float | None) -> float | None:
        # surface_deposition_fraction is the deprecated alias for this key.
        if v is not None and (v < 0 or v > 1):
            raise ValueError(
                f"airborne_emission_fraction must be in [0,1], got {v}"
            )
        return v

    @field_validator("airborne_emission_mode")
    @classmethod
    def airborne_mode_valid(cls, v: str | None) -> str | None:
        if v is not None and v not in {"continuous_fraction", "emesis_conditioned"}:
            raise ValueError(
                "airborne_emission_mode must be one of "
                "{'continuous_fraction', 'emesis_conditioned'}, got "
                f"{v}",
            )
        return v

    @field_validator("symptomatic_fraction")
    @classmethod
    def symptomatic_fraction_bounds(cls, v: float | None) -> float | None:
        if v is not None and (v < 0 or v > 1):
            raise ValueError(
                "symptomatic_fraction must be within [0.0, 1.0], got "
                f"{v}",
            )
        return v

    @field_validator("presentation_draw_mode")
    @classmethod
    def presentation_draw_mode_enum(cls, v: str | None) -> str | None:
        if v is not None and v != "once_per_course":
            raise ValueError(
                f"presentation_draw_mode={v!r} is retired or unsupported "
                "(see git tag pre-legacy-toggle-cleanup); "
                "only 'once_per_course' is supported",
            )
        return v

    @field_validator(
        "presentation_age_mode",
        "severity_age_mode",
        "susceptibility_age_mode",
    )
    @classmethod
    def age_mode_enum(cls, v: str | None) -> str | None:
        if v is not None and v != "by_age_band":
            raise ValueError(
                f"age mode {v!r} is retired or unsupported "
                "(see git tag pre-legacy-toggle-cleanup); "
                "only 'by_age_band' is supported",
            )
        return v

    @field_validator("surface_decay_log10_per_day")
    @classmethod
    def surface_decay_log10_non_negative(cls, v: float | None) -> float | None:
        if v is not None and v < 0:
            raise ValueError(
                f"surface_decay_log10_per_day must be >= 0, got {v}"
            )
        return v

    @field_validator("hand_to_surface_drying_multiplier")
    @classmethod
    def drying_multiplier_bounded(cls, v: float | None) -> float | None:
        if v is not None and (v < 0 or v > 1):
            raise ValueError(
                "hand_to_surface_drying_multiplier must be in [0,1], "
                f"got {v}"
            )
        return v

    @field_validator(
        "emesis_titre_gec_per_ml_range",
        "emesis_censored_titre_gec_per_ml_range",
    )
    @classmethod
    def emesis_titre_ordered(
        cls, v: list[float] | None, info: ValidationInfo,
    ) -> list[float] | None:
        if v is None:
            return v
        if len(v) != 2:
            raise ValueError(
                f"{info.field_name} must be [low, high], got {v}"
            )
        low, high = v
        if low <= 0:
            raise ValueError(
                f"{info.field_name} low must be > 0, got {low}"
            )
        if low >= high:
            raise ValueError(
                f"{info.field_name} low must be < high, got {v}"
            )
        return v

    @field_validator("secretor_negative_fraction")
    @classmethod
    def secretor_fraction_bounded(cls, v: float | None) -> float | None:
        if v is not None and (v < 0 or v > 1):
            raise ValueError(
                f"secretor_negative_fraction must be in [0,1], got {v}"
            )
        return v

    @field_validator("secretor_negative_relative_susceptibility")
    @classmethod
    def secretor_relative_bounded(cls, v: float | None) -> float | None:
        if v is not None and (v < 0 or v > 1):
            raise ValueError(
                "secretor_negative_relative_susceptibility must be in [0,1], "
                f"got {v}"
            )
        return v

    @field_validator("base_susceptibility")
    @classmethod
    def susceptibility_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"base_susceptibility must be non-negative, got {v}")
        return v


class PathogensFile(BaseModel):
    meta: dict[str, Any] = {}
    pathogens: list[PathogenProfile]


class BudgetEntry(BaseModel):
    starting_balance: float | None = None
    starting_capacity: float | None = None
    description: str | None = None

    @model_validator(mode="after")
    def budget_non_negative(self) -> "BudgetEntry":
        if self.starting_balance is not None and self.starting_balance < 0:
            raise ValueError(
                f"starting_balance must be non-negative, got {self.starting_balance}"
            )
        if self.starting_capacity is not None and self.starting_capacity < 0:
            raise ValueError(
                f"starting_capacity must be non-negative, got {self.starting_capacity}"
            )
        return self


class MaterialItem(BaseModel):
    starting_count: int = 0
    unit_cost_usd: float = 0.0
    description: str | None = None

    @field_validator("starting_count")
    @classmethod
    def count_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError(f"starting_count must be non-negative, got {v}")
        return v

    @field_validator("unit_cost_usd")
    @classmethod
    def unit_cost_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"unit_cost_usd must be non-negative, got {v}")
        return v


class OperationalImpactWeights(BaseModel):
    per_passenger_quarantined: float = 1.0
    per_essential_crew_quarantined: float = 3.0
    per_passenger_isolated: float = 0.5
    per_closed_galley_zone: float = 2.0
    per_fleet_ppe_active: float = 0.1
    essential_crew_classes: list[str] = []
    galley_zone_types: list[str] = []


class ResourceCosts(BaseModel):
    description: str | None = None
    budgets: dict[str, BudgetEntry] = {}
    material_inventory: dict[str, MaterialItem] = {}
    baseline_surveillance_costs_per_epoch: dict[str, Any] = {}
    per_test_costs: dict[str, Any] = {}
    operational_impact_weights: OperationalImpactWeights | None = None


# ── Validation checks ───────────────────────────────────────────────────

_PROBABILITY_MODIFIER_KEYS = {
    "hvac_filter_efficiency_override",
    "ppe_transmission_reduction",
    "direct_contact_scalar",
    "droplet_scalar",
    "hvac_airborne_scalar",
    "fomite_scalar",
    "vsp_isolation_threshold_fraction",
}

_VALID_TRANSMISSION_ROUTES = {
    "direct_contact",
    "fomite",
    "droplet",
    "hvac_airborne",
    "water_aerosol",
    "food",
    "water",
    "bodily_fluids",
}


def _check_protocol_modifier_bounds(
    protocols: ProtocolsConfig | None,
    report: Report,
) -> None:
    """Check protocol modifier probability values are in [0, 1]."""
    if not protocols:
        return
    for proto in protocols.protocols:
        for key, val in proto.modifiers.items():
            if key in _PROBABILITY_MODIFIER_KEYS and isinstance(val, (int, float)):
                if val < 0.0 or val > 1.0:
                    report.error(
                        _PROTOCOLS_JSON,
                        "MATH_BOUND",
                        f"{proto.protocol_id}.modifiers.{key} = {val} "
                        f"is outside [0.0, 1.0]",
                    )


def _check_one_pathogen_probability_bounds(p: Any, report: Report) -> None:
    """Check one pathogen profile's probability fields are in [0, 1]."""
    illness = p.illness_probability
    for key, val in illness.items():
        if isinstance(val, (int, float)) and (val < 0 or val > 1):
            report.error(
                _ACTIVE_PROFILES_JSON,
                "MATH_BOUND",
                f"{p.pathogen_id}.illness_probability.{key} = {val} "
                f"is outside [0.0, 1.0]",
            )
    val = p.symptomatic_fraction
    if val is not None and (val < 0 or val > 1):
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.symptomatic_fraction = {val} "
            f"is outside [0.0, 1.0]",
        )
    for label, val in (p.symptomatic_fraction_by_age_band or {}).items():
        if val < 0 or val > 1:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "MATH_BOUND",
                f"{p.pathogen_id}.symptomatic_fraction_by_age_band."
                f"{label} = {val} is outside [0.0, 1.0]",
            )


def _check_pathogen_probability_bounds(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Check pathogen probability fields are in [0, 1]."""
    if not pathogens:
        return
    for p in pathogens.pathogens:
        _check_one_pathogen_probability_bounds(p, report)


def _check_mathematical_bounds(
    protocols: ProtocolsConfig | None,
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Check probability/scalar values are in [0, 1]."""
    _check_protocol_modifier_bounds(protocols, report)
    _check_pathogen_probability_bounds(pathogens, report)


def _check_emesis_airborne_exclusion(
    pathogen_data: dict[str, Any] | None,
    report: Report,
) -> None:
    """Ensure emesis-conditioned profiles do not carry continuous aliases."""
    if not pathogen_data:
        return
    for profile in pathogen_data.get("pathogens", []):
        if profile.get("airborne_emission_mode") != "emesis_conditioned":
            continue
        for key in ("airborne_emission_fraction", "surface_deposition_fraction"):
            if key in profile:
                report.error(
                    _ACTIVE_PROFILES_JSON,
                    "LOGICAL_CONTRADICTION",
                    f"{profile.get('pathogen_id', '<unknown>')}.airborne_emission_mode "
                    f"cannot carry {key}",
                )


def _check_strain_evolution(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Validate optional strain_evolution blocks (variant surveillance).

    Parsing is delegated to ``StrainEvolutionConfig.from_profile`` so the
    checker and the engine cannot disagree about what a valid block is.
    """
    if pathogens is None:
        return
    for p in pathogens.pathogens:
        if not p.strain_evolution:
            continue
        try:
            StrainEvolutionConfig.from_profile(p.model_dump())
        except StrainConfigError as exc:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "STRAIN_CONFIG",
                f"{p.pathogen_id}.strain_evolution invalid: {exc}",
            )
            continue
        _warn_unreachable_strain_rates(p, report)
        _warn_cross_immunity_shape(p, report)
        _check_sequencing_assay(p, report)


def _check_incubation_models(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Validate optional incubation distributions.

    Parsing is delegated to ``IncubationModel.from_mapping`` so the checker and
    the progression seam cannot disagree about what a valid distribution is.
    """
    if pathogens is None:
        return
    for p in pathogens.pathogens:
        if not p.incubation:
            continue
        try:
            model = IncubationModel.from_mapping(p.incubation)
        except ValueError as exc:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "INCUBATION_CONFIG",
                f"{p.pathogen_id}.incubation invalid: {exc}",
            )
            continue
        if model is not None:
            _check_incubation_shape(p, model, report)


def _check_illness_duration_models(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Validate optional illness_duration distributions.

    Parsing is delegated to ``IllnessDurationModel.from_mapping`` so the
    checker and the progression seam cannot disagree about what a valid
    block is. The one cross-field rule lives here: the table's last day must
    not exceed ``shedding_duration_days``, because clearance takes
    ``max(shedding, illness)`` and a longer illness would silently extend
    the infection.
    """
    if pathogens is None:
        return
    for p in pathogens.pathogens:
        if not p.illness_duration:
            continue
        try:
            model = IllnessDurationModel.from_mapping(p.illness_duration)
        except ValueError as exc:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "ILLNESS_DURATION",
                f"{p.pathogen_id}.illness_duration invalid: {exc}",
            )
            continue
        if model is None or not model.survival:
            continue
        last_day = model.survival[-1][0]
        shedding = p.shedding_duration_days
        if shedding is not None and last_day > shedding:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "ILLNESS_DURATION",
                f"{p.pathogen_id}.illness_duration reaches day {last_day}, "
                f"past shedding_duration_days = {shedding}: an illness "
                f"longer than the shedding window would extend the "
                f"infection silently (clearance takes the max of the two).",
            )


def _check_symptomatic_stream(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Cross-field check for boarding.symptomatic_stream.

    The stream is a partition of the renewal identity (see
    docs/norovirus/symptomatic_boarding_stream.md), so a profile enabling it
    must select ``rate_mode: "renewal"`` and carry the renewal inputs; and
    the partition itself must not go negative — a mean illness duration
    longer than the detectable duration leaves p_asym below zero.
    """
    if pathogens is None:
        return
    for p in pathogens.pathogens:
        _check_symptomatic_stream_profile(p, report)


def _check_symptomatic_stream_profile(
    p: PathogenProfile,
    report: Report,
) -> None:
    """Check one profile's boarding.symptomatic_stream enablement."""
    boarding = p.boarding or {}
    stream = boarding.get("symptomatic_stream")
    # Unstated rate_mode follows the input block present; unstated
    # enabled under renewal is the realism chain's default.
    rate_mode = boarding.get("rate_mode") or (
        "renewal" if boarding.get("renewal") else "screening_prevalence"
    )
    location = f"{p.pathogen_id}.boarding.symptomatic_stream"
    if isinstance(stream, dict) and stream.get("enabled") is False and (
        rate_mode == "renewal"
    ):
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "SYMPTOMATIC_STREAM",
            f"{location} is explicitly disabled under rate_mode "
            "'renewal': a legitimate historical-comparator arm, noted "
            "so the pairing is deliberate and not a stale key",
        )
    if not isinstance(stream, dict):
        stream = {}
    if not stream.get("enabled", rate_mode == "renewal"):
        return
    if rate_mode != "renewal":
        report.error(
            _ACTIVE_PROFILES_JSON,
            "SYMPTOMATIC_STREAM",
            f"{location} is enabled while boarding.rate_mode is "
            f"{rate_mode!r}: the symptomatic stream is "
            "a partition of the renewal identity and requires "
            "rate_mode 'renewal'",
        )
        return
    _check_symptomatic_stream_partition(p, boarding, location, report)


def _check_symptomatic_stream_partition(
    p: PathogenProfile,
    boarding: dict[str, Any],
    location: str,
    report: Report,
) -> None:
    """Check an enabled stream's renewal inputs and partition positivity."""
    renewal = boarding.get("renewal") or {}
    incidence = renewal.get("case_incidence_per_1000_py") or {}
    detectable = renewal.get("detectable_duration_days")
    if not _stream_renewal_inputs_present(incidence, detectable, location, report):
        return
    illness = p.illness_duration or {}
    mean_days = p.recovery_day
    if illness.get("draw") == "empirical_survival":
        try:
            model = IllnessDurationModel.from_mapping(illness)
        except ValueError:
            # The illness-duration check reports the malformed block.
            return
        if model is not None:
            mean_days = model.mean_days()
    never = (
        (boarding.get("state_split") or {})
        .get("never_symptomatic_fraction")
    )
    _check_stream_partition_positivity(
        incidence, detectable, mean_days, never, location, report,
    )


def _stream_renewal_inputs_present(
    incidence: dict[str, Any],
    detectable: Any,
    location: str,
    report: Report,
) -> bool:
    """Report missing renewal inputs; True when the partition can be checked."""
    missing = [
        role for role in ("passenger", "crew")
        if incidence.get(role) is None
    ]
    if missing:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "SYMPTOMATIC_STREAM",
            f"{location} is enabled but renewal."
            "case_incidence_per_1000_py is missing "
            f"{', '.join(missing)}",
        )
    if detectable is None:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "SYMPTOMATIC_STREAM",
            f"{location} is enabled but renewal.detectable_duration_days "
            "is unset",
        )
    return not missing and detectable is not None


def _check_stream_partition_positivity(
    incidence: dict[str, Any],
    detectable: Any,
    mean_days: Any,
    never: Any,
    location: str,
    report: Report,
) -> None:
    """Check the symptomatic partition does not go negative per role."""
    for role, rate in incidence.items():
        p_sym = (float(rate) / 1000.0) * (float(mean_days) / 365.25)
        p_total = (
            (float(rate) / 1000.0) / (1.0 - float(never or 0.0))
            * (float(detectable) / 365.25)
        )
        if p_sym > p_total:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "SYMPTOMATIC_STREAM",
                f"{location} partition goes negative for {role}: "
                f"p_sym {p_sym:.6f} > p_total {p_total:.6f} (mean "
                f"illness {mean_days} d vs detectable {detectable} d)",
            )


def _check_preboarding_assessment(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Cross-field check for boarding.preboarding_assessment.

    The arm is the VSP 4.1.1.2 three-day assessment (see
    docs/norovirus/preboarding_assessment.md): the reportable clause is
    crew-only, its coordinates are bounded operational sweeps, and an
    enabled role needs a boarding draw that can produce an onset-aged host —
    party mode cannot, since incubating replaces convalescent there.
    """
    if pathogens is None:
        return
    for p in pathogens.pathogens:
        _check_preboarding_assessment_profile(p, report)


def _check_preboarding_assessment_profile(
    p: PathogenProfile,
    report: Report,
) -> None:
    """Check one profile's boarding.preboarding_assessment block."""
    boarding = p.boarding or {}
    assessment = boarding.get("preboarding_assessment") or {}
    location = f"{p.pathogen_id}.boarding.preboarding_assessment"
    lookback = assessment.get("lookback_days")
    if lookback is not None and float(lookback) < 0.0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{location}.lookback_days = {lookback} is negative; the "
            "window counts days of onset back from boarding",
        )
    for role in ("passenger", "crew"):
        _check_preboarding_role(boarding, assessment, role, location, report)


def _check_preboarding_role(
    boarding: dict[str, Any],
    assessment: dict[str, Any],
    role: str,
    location: str,
    report: Report,
) -> None:
    """Check one role arm of a preboarding_assessment block."""
    sub = assessment.get(role) or {}
    role_location = f"{location}.{role}"
    _check_preboarding_role_scalars(sub, role_location, report)
    rate_mode = boarding.get("rate_mode") or (
        "renewal" if boarding.get("renewal")
        else "screening_prevalence"
    )
    if role == "crew" and sub.get("enabled") is False and (
        rate_mode == "renewal"
    ):
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{role_location} is explicitly disabled under rate_mode "
            "'renewal': a legitimate historical-comparator arm, "
            "noted so the pairing is deliberate and not a stale key",
        )
    if role == "passenger" and sub.get("reportable"):
        report.error(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{role_location}.reportable is true: the VSP 4.1.1.2 "
            "three-day reportable AGE clause is crew-only, so a "
            "passenger reportable case is not licensed",
        )
    if sub.get("enabled") and boarding.get("mode") == "party":
        report.error(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{role_location} is enabled on a party-mode boarding "
            "block: a party boards its members incubating and no "
            "member carries an onset age, so no host can ever be "
            "eligible for the screen",
        )


def _check_preboarding_role_scalars(
    sub: dict[str, Any],
    role_location: str,
    report: Report,
) -> None:
    """Check the scalar fields of one preboarding role arm."""
    compliance = sub.get("declaration_compliance")
    if compliance is not None and not 0.0 <= float(compliance) <= 1.0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{role_location}.declaration_compliance = {compliance} "
            "is outside [0, 1]",
        )
    halflife = sub.get("recall_halflife_days")
    if halflife is not None and float(halflife) <= 0.0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{role_location}.recall_halflife_days = {halflife} "
            "must be positive; null states perfect recall",
        )
    denial = sub.get("denial_probability")
    if denial is not None and not 0.0 <= float(denial) <= 1.0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "PREBOARDING_ASSESSMENT",
            f"{role_location}.denial_probability = {denial} is "
            "outside [0, 1]",
        )


def _check_incubation_shape(
    profile: PathogenProfile,
    model: IncubationModel,
    report: Report,
) -> None:
    """Flag distributions that cannot produce observable illness.

    A median past the recovery day means the typical host clears before it
    presents, which reads as a mild pathogen but is really a mis-specified
    incubation period; and a leftover ``symptom_onset_day`` alongside a
    distribution is dead configuration that will mislead the next reader.
    """
    if not str(profile.incubation.get("notes", "")).strip():
        report.error(
            _ACTIVE_PROFILES_JSON,
            "INCUBATION_CONFIG",
            f"{profile.pathogen_id}.incubation has no notes: an incubation "
            f"period with no provenance sets detection timing for every result",
        )
    if model.median_days >= float(profile.recovery_day):
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "INCUBATION_CONFIG",
            f"{profile.pathogen_id}.incubation.median_days "
            f"({model.median_days}) is at or past recovery_day "
            f"({profile.recovery_day}): most hosts recover before presenting",
        )
    if profile.symptom_onset_day is not None:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "INCUBATION_CONFIG",
            f"{profile.pathogen_id} has both incubation and symptom_onset_day: "
            f"the distribution wins and symptom_onset_day is never read",
        )


def _check_sequencing_assay(profile: PathogenProfile, report: Report) -> None:
    """Validate the optional clinical typing assay for a strain-tracked pathogen.

    Parsing is delegated to ``SequencingAssay.from_profile`` so the checker and
    the modality cannot disagree. A strain-tracked pathogen with no assay is
    worth a warning rather than an error: the biology diversifies, but no
    clinical specimen can ever say which lineage it was.
    """
    if not profile.sequencing_assay:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "STRAIN_CONFIG",
            f"{profile.pathogen_id} tracks strains but has no sequencing_assay: "
            f"lineages exist and cannot be typed clinically",
        )
        return
    try:
        SequencingAssay.from_profile(profile.model_dump())
    except AssayConfigError as exc:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "STRAIN_CONFIG",
            f"{profile.pathogen_id}.sequencing_assay invalid: {exc}",
        )


def _warn_unreachable_strain_rates(profile: PathogenProfile, report: Report) -> None:
    """Flag rate combinations that can never produce a phenotype variant."""
    block = profile.strain_evolution
    mutation = float(block.get("mutation_rate", 0.0) or 0.0)
    within_host = float(block.get("within_host_mutation_rate", 0.0) or 0.0)
    phenotype = float(block.get("phenotype_mutation_fraction", 0.0) or 0.0)
    if mutation <= 0.0 and within_host <= 0.0:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "STRAIN_CONFIG",
            f"{profile.pathogen_id}.strain_evolution has both mutation rates at "
            f"0: strains are inherited but never diversify",
        )
    elif phenotype <= 0.0:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "STRAIN_CONFIG",
            f"{profile.pathogen_id}.strain_evolution mutates but "
            f"phenotype_mutation_fraction is 0: labels drift, phenotype cannot",
        )
    if float(block.get("recombination_rate", 0.0) or 0.0) > 0.0 and \
            float(block.get("superinfection_susceptibility", 0.0) or 0.0) <= 0.0:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "STRAIN_CONFIG",
            f"{profile.pathogen_id}.strain_evolution has recombination_rate > 0 "
            f"but superinfection_susceptibility 0: co-infection can never occur, "
            f"so no recombination is reachable",
        )


def _warn_cross_immunity_shape(profile: PathogenProfile, report: Report) -> None:
    """Flag a cross-immunity matrix whose rows cannot mean what they say.

    Two shapes are almost always mistakes rather than models: a genotype with no
    row, which silently makes every host that resolved it fully susceptible to
    everything, and a row whose homologous entry is not its maximum, which says
    a host is better protected against a genotype it has never met.
    """
    block = profile.strain_evolution
    matrix = block.get("cross_immunity") or {}
    if not matrix:
        return
    for genotype in block.get("genotypes", []) or []:
        row = matrix.get(genotype)
        if not row:
            report.warn(
                _ACTIVE_PROFILES_JSON,
                "STRAIN_CONFIG",
                f"{profile.pathogen_id}.strain_evolution.cross_immunity has no "
                f"row for genotype {genotype}: prior infection with it confers "
                f"no protection at all",
            )
            continue
        homologous = float(row.get(genotype, 0.0))
        if homologous < max(float(v) for v in row.values()):
            report.warn(
                _ACTIVE_PROFILES_JSON,
                "STRAIN_CONFIG",
                f"{profile.pathogen_id}.strain_evolution.cross_immunity"
                f"[{genotype}] protects better against another genotype than "
                f"against itself",
            )


def _check_graph_integrity(
    layout: SpatialLayout | None,
    airflow: AirFlowPaths | None,
    protocols: ProtocolsConfig | None,
    report: Report,
) -> None:
    """Ensure all references point to existing zone IDs."""

    if layout is None:
        return

    valid_zones = {z.id for z in layout.zones}

    _check_graywater_zones(layout, valid_zones, report)
    _check_zone_serves(layout, valid_zones, report)
    if airflow:
        _check_airflow_graph_refs(airflow, valid_zones, report)
    if protocols:
        _check_protocol_close_zones(protocols, valid_zones, report)


def _check_graywater_zones(
    layout: SpatialLayout,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Ensure graywater_zones lists existing collection zone IDs."""
    if layout.greywater_zones is not None:
        if layout.graywater_zones:
            report.warn(
                _SPATIAL_LAYOUT_JSON,
                "SCHEMA",
                "both graywater_zones and deprecated alias greywater_zones "
                "declared; graywater_zones wins",
            )
        else:
            report.warn(
                _SPATIAL_LAYOUT_JSON,
                "SCHEMA",
                "greywater_zones is a deprecated spelling; rename to "
                "graywater_zones",
            )
    effective_zones = layout.effective_graywater_zones
    if effective_zones:
        for gz in effective_zones:
            if gz not in valid_zones:
                report.error(
                    _SPATIAL_LAYOUT_JSON,
                    "GRAPH_REF",
                    f"graywater_zones entry '{gz}' not found in spatial_layout zones",
                )
    else:  # neither spelling present
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "GRAPH_REF",
            "graywater_zones must list downstream wastewater collection zone(s)",
        )


def _check_zone_serves(
    layout: SpatialLayout,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Ensure zone.serves entries point to existing zone IDs."""
    for zone in layout.zones:
        for served in zone.serves or []:
            if served not in valid_zones:
                report.error(
                    _SPATIAL_LAYOUT_JSON,
                    "GRAPH_REF",
                    f"zone '{zone.id}' serves '{served}' not found in "
                    f"spatial_layout zones",
                )
        if zone.hot_bunk_ratio and zone.type != "Cabin_Corridor":
            report.warn(
                _SPATIAL_LAYOUT_JSON,
                "LOGIC_BERTHING",
                f"zone '{zone.id}' declares hot_bunk_ratio but is not a "
                f"Cabin_Corridor; the ratio only applies to cabin fills",
            )


def _check_airflow_graph_refs(
    airflow: AirFlowPaths,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Ensure airflow zone, link, and adjacency references resolve."""
    _check_hvac_zone_rooms(airflow, valid_zones, report)
    _check_cross_zone_link_endpoints(airflow, valid_zones, report)
    _check_ambient_sink_links(airflow, report)
    _check_exhaust_terminal_link_directions(airflow, report)
    _check_adjacency_endpoints(airflow, valid_zones, report)


def _check_hvac_zone_rooms(
    airflow: AirFlowPaths,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Check HVAC zone room references resolve to spatial zones."""
    for hz in airflow.hvac_zones:
        for room in hz.rooms:
            if room not in valid_zones:
                report.error(
                    _AIR_FLOW_PATHS_JSON,
                    "GRAPH_REF",
                    f"HVAC zone '{hz.id}' references room '{room}' "
                    f"not found in spatial_layout.json zones: {valid_zones}",
                )


def _exhaust_only_terminal_ids(airflow: AirFlowPaths) -> set[str]:
    """HVAC groups and room endpoints treated as exhaust-only terminals."""
    default_oa = airflow.oa_fraction if airflow.oa_fraction is not None else 0.2
    default_duty = airflow.hvac_duty if airflow.hvac_duty is not None else 1.0
    terminals: set[str] = set()
    for zone in airflow.hvac_zones:
        duty = zone.hvac_duty if zone.hvac_duty is not None else default_duty
        oa = zone.oa_fraction if zone.oa_fraction is not None else default_oa
        if float(duty) <= 0.0 and float(oa) >= 1.0:
            terminals.add(zone.id)
            terminals.update(zone.rooms)
    return terminals


def _check_ambient_sink_links(
    airflow: AirFlowPaths,
    report: Report,
) -> None:
    """Reserved ``ambient`` sink endpoints are explicit one-way exhaust."""
    for link in airflow.cross_zone_links:
        if link.from_zone == "ambient":
            report.error(
                _AIR_FLOW_PATHS_JSON,
                "AIRFLOW_SINK",
                f"Cross-zone link '{link.from_zone}' -> '{link.to_zone}' "
                "has 'from' = 'ambient'; ambient is a sink endpoint only",
            )
        if link.to_zone != "ambient":
            continue
        problems: list[str] = []
        if link.direction != "oneway":
            problems.append(
                f"direction {link.direction!r} (required explicit 'oneway')"
            )
        if link.mechanism != "prescribed_flow":
            problems.append(
                f"mechanism {link.mechanism!r} "
                "(required explicit 'prescribed_flow')"
            )
        if link.filtered is not False:
            problems.append(
                f"filtered {link.filtered!r} (required explicit false)"
            )
        if problems:
            report.error(
                _AIR_FLOW_PATHS_JSON,
                "AIRFLOW_SINK",
                f"Cross-zone link '{link.from_zone}' -> 'ambient' is an "
                "exhaust sink and requires " + "; ".join(problems),
            )


def _check_exhaust_terminal_link_directions(
    airflow: AirFlowPaths,
    report: Report,
) -> None:
    """Exhaust terminals may be one-way sinks only, never sources."""
    terminals = _exhaust_only_terminal_ids(airflow)
    for link in airflow.cross_zone_links:
        endpoints = (("from", link.from_zone), ("to", link.to_zone))
        for endpoint_name, endpoint in endpoints:
            if endpoint not in terminals:
                continue
            if endpoint_name == "from":
                report.error(
                    _AIR_FLOW_PATHS_JSON,
                    "AIRFLOW_DIRECTION",
                    f"Cross-zone link '{link.from_zone}' -> '{link.to_zone}' has "
                    f"from '{endpoint}' on an exhaust-only terminal "
                    "(hvac_duty <= 0, oa_fraction >= 1.0); exhaust terminals "
                    "cannot be link sources",
                )
                continue
            if link.direction == "oneway":
                continue
            declared = link.direction or "undeclared"
            report.error(
                _AIR_FLOW_PATHS_JSON,
                "AIRFLOW_DIRECTION",
                f"Cross-zone link '{link.from_zone}' -> '{link.to_zone}' has "
                f"to '{endpoint}' on an exhaust-only terminal "
                f"(hvac_duty <= 0, oa_fraction >= 1.0) with direction "
                f"{declared}; pin \"direction\": \"oneway\"",
            )


_CRUISE_CREW_FUNCTIONS = frozenset({
    "galley", "crew_mess", "engineering", "bridge", "crew_service", "cabin_crew",
})
_CRUISE_PAX_FUNCTIONS = frozenset({
    "dining_mdr", "dining_buffet", "dining_specialty",
    "public_atrium", "public_entertainment", "outdoor_recreation",
    "fitness", "cabin_passenger",
})
_CRUISE_MEDICAL_FUNCTIONS = frozenset({"medical_clinic", "medical_isolation"})
_CRUISE_CABIN_FUNCTIONS = frozenset({"cabin_passenger", "cabin_crew"})
_CRUISE_DINING_PUBLIC_FUNCTIONS = frozenset({
    "dining_mdr", "dining_buffet", "dining_specialty", "crew_mess",
    "public_atrium", "public_entertainment", "outdoor_recreation",
    "fitness", "galley",
})

_MEDICAL_ZONE_RE = re.compile(
    r"(?:^|_)(?:med|medical|isol|sickbay|infirmary|hospital)",
    re.IGNORECASE,
)
_CABIN_ZONE_RE = re.compile(
    r"(?:^|_)(?:cc|pc|cabin|berth|stateroom)(?:_|$|\d)",
    re.IGNORECASE,
)
_DINING_PUBLIC_ZONE_RE = re.compile(
    r"(?:mess|dining|buffet|galley|atrium|lounge|theater|theatre|restaurant|bar|cafe)",
    re.IGNORECASE,
)
_SANITARY_ZONE_RE = re.compile(
    r"(?:^|_)(?:hd|head|sanitary|restroom|toilet|wc)(?:_|$|\d)",
    re.IGNORECASE,
)
_MERV_8_RE = re.compile(r"\bmerv[\s_-]*8\b", re.IGNORECASE)
_MERV_13_RE = re.compile(r"\bmerv[\s_-]*13\b", re.IGNORECASE)
_MERV_8_EFFICIENCY_BAND: tuple[float, float] = (0.0, 0.30)
_MERV_13_EFFICIENCY_BAND: tuple[float, float] = (0.90, 0.99)


def _load_manifest_flags(platform_dir: str) -> tuple[str, bool]:
    """Read schema-native (vessel_class, superseded) from deck_manifest.json."""
    manifest_path = os.path.join(platform_dir, "deck_manifest.json")
    try:
        data = _load_json(manifest_path)
    except (OSError, json.JSONDecodeError):
        return "unknown", False
    if not isinstance(data, dict):
        return "unknown", False
    return str(data.get("vessel_class") or "unknown"), bool(data.get("superseded_by"))


def _load_vessel_class(platform_dir: str) -> str:
    """Read schema-native vessel_class from deck_manifest.json if present."""
    vessel_class, _ = _load_manifest_flags(platform_dir)
    return vessel_class


def _classify_ahu_role(endpoint: str) -> str:
    """Classify an HVAC endpoint name for SOLAS II-2 / ISO 7547 checks."""
    low = endpoint.lower()
    if _MEDICAL_ZONE_RE.search(endpoint) or "isol" in low:
        return "medical"
    if "pax" in low or "cabin" in low:
        return "cabin"
    if any(k in low for k in ("public", "atrium", "expedition", "dining", "observation")):
        return "public"
    return "other"


def _classify_hvac_room_role(
    room_id: str,
    by_id: dict[str, SpatialZone],
) -> str:
    """Classify a room in an ``hvac_zones`` entry using schema-native metadata."""
    zone = by_id.get(room_id)
    if zone is not None:
        if zone.type == "Sanitary":
            return "sanitary"
        if zone.type == "Medical" or zone.zone_function in _CRUISE_MEDICAL_FUNCTIONS:
            return "medical"
        if zone.zone_function in _CRUISE_CABIN_FUNCTIONS or zone.type == "Cabin_Corridor":
            return "cabin"
        if zone.zone_function in _CRUISE_DINING_PUBLIC_FUNCTIONS or zone.type == "Dining":
            return "dining_public"
        return "other"
    if _SANITARY_ZONE_RE.search(room_id):
        return "sanitary"
    if _MEDICAL_ZONE_RE.search(room_id):
        return "medical"
    if _CABIN_ZONE_RE.search(room_id):
        return "cabin"
    if _DINING_PUBLIC_ZONE_RE.search(room_id):
        return "dining_public"
    return "other"


def _report_hvac_zone_finding(
    report: Report,
    message: str,
    *,
    superseded: bool,
) -> None:
    """Emit SOLAS HVAC zone finding as error (active) or warning (superseded)."""
    if superseded:
        report.warn(_AIR_FLOW_PATHS_JSON, "SOLAS_HVAC_SEGREGATION", message)
    else:
        report.error(_AIR_FLOW_PATHS_JSON, "SOLAS_HVAC_SEGREGATION", message)


def _check_hvac_zone_segregation(
    airflow: AirFlowPaths,
    vessel_class: str,
    report: Report,
    layout: SpatialLayout | None = None,
    *,
    superseded: bool = False,
) -> None:
    """Audit ``hvac_zones`` AHU room groupings for SOLAS II-2 / ISO 7547 compliance."""
    by_id = {z.id: z for z in layout.zones} if layout is not None else {}
    for hz in airflow.hvac_zones:
        roles = {_classify_hvac_room_role(r, by_id) for r in hz.rooms}
        if "sanitary" in roles and len(roles) > 1:
            report.error(
                _AIR_FLOW_PATHS_JSON,
                "SOLAS_HVAC_SEGREGATION",
                f"HVAC zone '{hz.id}' mixes sanitary and non-sanitary spaces "
                f"({sorted(hz.rooms)}); sanitary exhaust must remain dedicated",
            )
        if vessel_class != "passenger_cruise":
            continue
        if "cabin" in roles and "dining_public" in roles:
            _report_hvac_zone_finding(
                report,
                f"Cruise HVAC zone '{hz.id}' mixes accommodation cabins with "
                f"dining/mess/public spaces ({sorted(hz.rooms)}); violates "
                "SOLAS II-2 / ISO 7547 (ADV-074)",
                superseded=superseded,
            )
        if "medical" in roles and len(roles - {"medical"}) > 0:
            _report_hvac_zone_finding(
                report,
                f"Cruise HVAC zone '{hz.id}' mixes medical/isolation spaces "
                f"with non-medical spaces ({sorted(hz.rooms)}); violates "
                "SOLAS II-2 / ISO 7547 (ADV-074)",
                superseded=superseded,
            )


def check_solas_hvac_segregation(
    airflow: AirFlowPaths,
    vessel_class: str,
    report: Report,
    layout: SpatialLayout | None = None,
    *,
    superseded: bool = False,
) -> None:
    """Enforce SOLAS II-2 / ISO 7547 segregation on links and ``hvac_zones``."""
    for link in airflow.cross_zone_links:
        src = link.from_zone
        dst = link.to_zone
        src_role = _classify_ahu_role(src)
        dst_role = _classify_ahu_role(dst)
        is_head = dst.startswith("AHU_HD_")
        if (
            link.is_hvac_ducted
            and src_role == "medical"
            and dst != "ambient"
            and dst_role != "medical"
            and not is_head
        ):
            report.error(
                _AIR_FLOW_PATHS_JSON,
                "SOLAS_HVAC_SEGREGATION",
                f"Ducted medical/isolation exhaust '{src}' -> '{dst}' ({link.path}) "
                "must exhaust overboard to ambient, never into occupied spaces",
            )
        if vessel_class != "passenger_cruise":
            continue
        _check_cruise_solas_link(link, src_role, dst_role, is_head, report)
    _check_hvac_zone_segregation(
        airflow, vessel_class, report, layout=layout, superseded=superseded,
    )


def _check_cruise_solas_link(
    link: CrossZoneLink,
    src_role: str,
    dst_role: str,
    is_head: bool,
    report: Report,
) -> None:
    """Cruise-specific SOLAS II-2 / ISO 7547 cabin and medical link rules."""
    if (src_role == "cabin" and dst_role == "public") or (
        src_role == "public" and dst_role == "cabin"
    ):
        report.error(
            _AIR_FLOW_PATHS_JSON,
            "SOLAS_HVAC_SEGREGATION",
            f"Cruise cabin-to-public HVAC transfer '{link.from_zone}' -> "
            f"'{link.to_zone}' ({link.path}) violates SOLAS II-2 / ISO 7547",
        )
    if (
        src_role == "medical"
        and dst_role != "medical"
        and link.to_zone != "ambient"
        and not is_head
    ):
        report.error(
            _AIR_FLOW_PATHS_JSON,
            "SOLAS_HVAC_SEGREGATION",
            f"Outward medical link '{link.from_zone}' -> '{link.to_zone}' "
            f"({link.path}) violates medical negative-pressure isolation",
        )
    if dst_role == "medical" and link.direction == "bidirectional":
        report.error(
            _AIR_FLOW_PATHS_JSON,
            "SOLAS_HVAC_SEGREGATION",
            f"Bidirectional medical link '{link.from_zone}' <-> '{link.to_zone}' "
            f"({link.path}) must be one-way inward under negative pressure",
        )


def _is_isolation_zone_ref(zone_id: str, by_id: dict[str, SpatialZone]) -> bool:
    """Return True if *zone_id* identifies an isolation ward/room."""
    zone = by_id.get(zone_id)
    if zone is not None and zone.zone_function == "medical_isolation":
        return True
    return "isol" in zone_id.lower()


def _is_galley_zone_ref(zone_id: str, by_id: dict[str, SpatialZone]) -> bool:
    """Return True if *zone_id* identifies a galley / food-handler zone."""
    zone = by_id.get(zone_id)
    if zone is not None and zone.zone_function == "galley":
        return True
    return "galley" in zone_id.lower()


def _check_fleet_isol_galley_head_segregation(
    head_id: str,
    serves: list[str],
    by_id: dict[str, SpatialZone],
    report: Report,
) -> None:
    """Ban any sanitary zone fleet-wide from sharing isolation and galley spaces."""
    has_isol = any(_is_isolation_zone_ref(s, by_id) for s in serves)
    has_galley = any(_is_galley_zone_ref(s, by_id) for s in serves)
    if has_isol and has_galley:
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Sanitary head '{head_id}' shares isolation and galley/food-handler "
            f"spaces ({sorted(serves)}); violates CDC VSP §7.3.1 (ADV-045)",
        )


def check_vsp_sanitary_topology(
    layout: SpatialLayout,
    vessel_class: str,
    report: Report,
) -> None:
    """Enforce VSP §7.3.1 sanitary segregation, dead-head, and Isol* mapping."""
    by_id = {z.id: z for z in layout.zones}
    served_zones: set[str] = set()
    for zone in layout.zones:
        if zone.type != "Sanitary":
            continue
        serves = list(zone.serves or [])
        if not serves:
            report.error(
                _SPATIAL_LAYOUT_JSON,
                "VSP_SANITARY_TOPOLOGY",
                f"Sanitary zone '{zone.id}' has empty serves list (dead head)",
            )
            continue
        served_zones.update(serves)
        _check_fleet_isol_galley_head_segregation(zone.id, serves, by_id, report)
        if vessel_class == "passenger_cruise":
            _check_cruise_head_segregation(zone, serves, by_id, report)
    for zone in layout.zones:
        if _is_isolation_zone_ref(zone.id, by_id) and zone.id not in served_zones:
            report.error(
                _SPATIAL_LAYOUT_JSON,
                "VSP_SANITARY_TOPOLOGY",
                f"Isolation zone '{zone.id}' has no mapped sanitary zone",
            )


def _check_cruise_head_role_consistency(
    head_zone: SpatialZone,
    funcs: set[str],
    report: Report,
) -> None:
    """Verify a cruise head's declared sanitary_* zone_function matches its serves."""
    hf = head_zone.zone_function
    if hf == "sanitary_medical" and (funcs - _CRUISE_MEDICAL_FUNCTIONS):
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Medical head '{head_zone.id}' serves non-medical spaces "
            f"({sorted(funcs)}); violates CDC VSP §7.3.1",
        )
    if hf == "sanitary_crew" and (funcs & (_CRUISE_PAX_FUNCTIONS | _CRUISE_MEDICAL_FUNCTIONS)):
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Crew head '{head_zone.id}' serves passenger or medical spaces "
            f"({sorted(funcs)}); violates CDC VSP §7.3.1",
        )
    if hf == "sanitary_passenger" and (funcs & (_CRUISE_CREW_FUNCTIONS | _CRUISE_MEDICAL_FUNCTIONS)):
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Passenger head '{head_zone.id}' serves crew or medical spaces "
            f"({sorted(funcs)}); violates CDC VSP §7.3.1",
        )


def _check_cruise_head_segregation(
    head_zone: SpatialZone,
    serves: list[str],
    by_id: dict[str, SpatialZone],
    report: Report,
) -> None:
    """Verify a cruise sanitary head does not cross-wire crew, medical, or pax."""
    head_id = head_zone.id
    funcs = {
        by_id[s].zone_function
        for s in serves
        if s in by_id and by_id[s].zone_function
    }
    if (funcs & _CRUISE_CREW_FUNCTIONS) and (funcs & _CRUISE_PAX_FUNCTIONS):
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Cruise head '{head_id}' mixes crew and passenger spaces "
            f"({sorted(funcs)}); violates CDC VSP §7.3.1",
        )
    if (funcs & _CRUISE_MEDICAL_FUNCTIONS) and (funcs & _CRUISE_PAX_FUNCTIONS):
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Cruise head '{head_id}' mixes medical/isolation and passenger "
            f"spaces ({sorted(funcs)}); violates CDC VSP §7.3.1",
        )
    if (funcs & _CRUISE_MEDICAL_FUNCTIONS) and (funcs & _CRUISE_CREW_FUNCTIONS):
        report.error(
            _SPATIAL_LAYOUT_JSON,
            "VSP_SANITARY_SEGREGATION",
            f"Cruise head '{head_id}' mixes medical/isolation and crew/galley "
            f"spaces ({sorted(funcs)}); violates CDC VSP §7.3.1 (ADV-045)",
        )
    _check_cruise_head_role_consistency(head_zone, funcs, report)


def validate_fleet_hulls(platforms_root: str) -> Report:
    """Run SOLAS II-2 / ISO 7547 and VSP §7.3.1 lints across every hull."""
    report = Report()
    for entry in sorted(os.listdir(platforms_root)):
        pdir = os.path.join(platforms_root, entry)
        if not os.path.isdir(pdir):
            continue
        vessel_class, superseded = _load_manifest_flags(pdir)
        layout_raw = _load_json(os.path.join(pdir, _SPATIAL_LAYOUT_JSON))
        airflow_raw = _load_json(os.path.join(pdir, _AIR_FLOW_PATHS_JSON))
        layout: SpatialLayout | None = None
        if layout_raw:
            layout = _parse_model(SpatialLayout, layout_raw, f"{entry}/{_SPATIAL_LAYOUT_JSON}", report)
            if layout:
                check_vsp_sanitary_topology(layout, vessel_class, report)
        if airflow_raw:
            airflow = _parse_model(AirFlowPaths, airflow_raw, f"{entry}/{_AIR_FLOW_PATHS_JSON}", report)
            if airflow:
                check_solas_hvac_segregation(
                    airflow, vessel_class, report, layout=layout, superseded=superseded,
                )
    return report


def _check_cross_zone_link_endpoints(
    airflow: AirFlowPaths,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Check cross-zone link endpoints resolve to zones or HVAC zone IDs."""
    hvac_zone_ids = {hz.id for hz in airflow.hvac_zones}
    for link in airflow.cross_zone_links:
        for endpoint_name, endpoint_val in [("from", link.from_zone), ("to", link.to_zone)]:
            if endpoint_name == "to" and endpoint_val == "ambient":
                continue
            if endpoint_val not in valid_zones and endpoint_val not in hvac_zone_ids:
                report.error(
                    _AIR_FLOW_PATHS_JSON,
                    "GRAPH_REF",
                    f"Cross-zone link '{link.from_zone}' -> '{link.to_zone}' "
                    f"has '{endpoint_name}' = '{endpoint_val}' not found in "
                    f"zones or HVAC zone IDs",
                )


def _check_adjacency_endpoints(
    airflow: AirFlowPaths,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Check adjacency edge endpoints resolve to spatial zones."""
    for adj in airflow.adjacency:
        for endpoint_name, endpoint_val in [("from", adj.from_zone), ("to", adj.to_zone)]:
            if endpoint_val not in valid_zones:
                report.error(
                    _AIR_FLOW_PATHS_JSON,
                    "GRAPH_REF",
                    f"Adjacency edge '{adj.from_zone}' -> '{adj.to_zone}' "
                    f"has '{endpoint_name}' = '{endpoint_val}' not found in "
                    f"spatial_layout.json zones: {valid_zones}",
                )


_VALID_CLOSE_ZONE_SERVICE_TYPES: frozenset[str] = frozenset({
    "galley",
    "crew_mess",
    "buffet",
    "main_dining",
    "specialty_dining",
    "cafe",
})


def _check_protocol_close_zones(
    protocols: ProtocolsConfig,
    valid_zones: set[str],
    report: Report,
) -> None:
    """Ensure protocol close_zones and close_zone_service_types modifiers are valid."""
    for proto in protocols.protocols:
        close_zones = proto.modifiers.get("close_zones", [])
        if isinstance(close_zones, list):
            for zone in close_zones:
                if zone not in valid_zones:
                    report.warn(
                        _PROTOCOLS_JSON,
                        "GRAPH_REF",
                        f"{proto.protocol_id}.modifiers.close_zones references "
                        f"'{zone}' not found in spatial_layout.json zones: "
                        f"{valid_zones}",
                    )
        _check_close_zone_service_types(proto, report)


def _check_close_zone_service_types(proto: StandingProtocol, report: Report) -> None:
    service_types = proto.modifiers.get("close_zone_service_types", [])
    if isinstance(service_types, list):
        for st in service_types:
            if str(st).strip().lower() not in _VALID_CLOSE_ZONE_SERVICE_TYPES:
                report.error(
                    _PROTOCOLS_JSON,
                    "GRAPH_REF",
                    f"{proto.protocol_id}.modifiers.close_zone_service_types "
                    f"has unknown dining service type '{st}'",
                )


def _check_zone_geometry(
    layout: SpatialLayout | None,
    report: Report,
    *,
    rel_tolerance: float = 0.01,
) -> None:
    """Validate optional CONTAM geometry fields on spatial zones.

    Warns when ``volume_m3`` disagrees with ``floor_area_m2 *
    ceiling_height_m`` by more than ``rel_tolerance`` (default 1%).
    ``floor_area_m2`` and ``ceiling_height_m`` positivity (Law 3) is
    enforced by the pydantic model; this check covers the cross-field
    consistency the schema documents.
    """
    if layout is None:
        return

    for zone in layout.zones:
        area = zone.floor_area_m2
        height = zone.ceiling_height_m
        if area is None or height is None:
            continue
        derived = area * height
        if derived <= 0:
            continue
        rel_err = abs(zone.volume_m3 - derived) / derived
        if rel_err > rel_tolerance:
            report.warn(
                _SPATIAL_LAYOUT_JSON,
                "GEOMETRY",
                f"zone '{zone.id}': volume_m3 = {zone.volume_m3} disagrees "
                f"with floor_area_m2 * ceiling_height_m = "
                f"{area} * {height} = {derived:.4g} "
                f"(relative error {rel_err:.1%} > {rel_tolerance:.0%}).",
            )


def _check_pathogen_routes(p: Any, report: Report) -> None:
    for route in p.transmission_routes:
        if route not in _VALID_TRANSMISSION_ROUTES:
            report.warn(
                _ACTIVE_PROFILES_JSON,
                "LOGIC_ROUTE",
                f"{p.pathogen_id} has unknown transmission route "
                f"'{route}'. Valid routes: {_VALID_TRANSMISSION_ROUTES}",
            )


def _check_pathogen_route_efficiencies(
    p: Any,
    report: Report,
    *,
    require_explicit: bool = True,
    source_label: str = _ACTIVE_PROFILES_JSON,
) -> None:
    # Route efficiencies are independent per-route dose multipliers,
    # unbounded above; there is deliberately no sum rule. Non-negativity
    # is enforced by the field validator on both key spellings.
    if p.route_efficiency_multipliers:
        field = "route_efficiency_multipliers"
        efficiencies = p.route_efficiency_multipliers
    else:
        field = "transmission_route_weights"
        efficiencies = p.transmission_route_weights or {}
    if p.category == "respiratory_viral" and "food" not in (p.transmission_routes or []):
        if not p.route_efficiency_multipliers:
            if require_explicit:
                report.error(
                    source_label,
                    "LOGIC_ROUTE",
                    f"{p.pathogen_id} (respiratory_viral) must declare explicit "
                    "route_efficiency_multipliers with food_contamination == 0.0 "
                    "(ADV-064)",
                )
                return
        elif "food_contamination" not in p.route_efficiency_multipliers or not math.isclose(
            float(p.route_efficiency_multipliers["food_contamination"]),
            0.0,
            abs_tol=1e-12,
        ):
            report.error(
                source_label,
                "LOGIC_ROUTE",
                f"{p.pathogen_id} (respiratory_viral) must set "
                "route_efficiency_multipliers['food_contamination'] == 0.0 "
                "(ADV-064)",
            )
    if not efficiencies:
        return
    allowed = {
        "direct_contact", "droplet", "hvac_airborne",
        "emesis_aerosol", "flush_aerosol", "fomite",
        "food_contamination", "environmental_source",
    }
    unknown = set(efficiencies) - allowed
    if unknown:
        report.warn(
            source_label,
            "LOGIC_ROUTE",
            f"{p.pathogen_id} {field} has "
            f"unknown keys {sorted(unknown)}",
        )


def _check_pathogen_shedding_curve(p: Any, report: Report) -> None:
    if not p.shedding_curve_log10:
        return
    curve_len = len(p.shedding_curve_log10)
    if curve_len < 2:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "LOGIC_SHED",
            f"{p.pathogen_id} shedding_curve_log10 has only "
            f"{curve_len} entries (expected >= 2 for a time-series).",
        )
    for i, val in enumerate(p.shedding_curve_log10):
        if val < 0:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "MATH_BOUND",
                f"{p.pathogen_id}.shedding_curve_log10[{i}] = {val} "
                f"is negative (log10 shedding rate cannot be negative "
                f"in this model).",
            )


def _check_pathogen_timing_bounds(p: Any, report: Report) -> None:
    if p.recovery_day < 0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.recovery_day = {p.recovery_day} is negative.",
        )

    # The shedding duration is the infectious period from onset, and a
    # host cannot stop being infectious before it stops being ill.
    if p.shedding_duration_days is not None:
        if p.shedding_duration_days < 0:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "MATH_BOUND",
                f"{p.pathogen_id}.shedding_duration_days = "
                f"{p.shedding_duration_days} is negative.",
            )
        elif p.shedding_duration_days < p.recovery_day:
            report.error(
                _ACTIVE_PROFILES_JSON,
                "MATH_BOUND",
                f"{p.pathogen_id}.shedding_duration_days = "
                f"{p.shedding_duration_days} is shorter than "
                f"recovery_day = {p.recovery_day}: shedding cannot "
                f"end before illness does.",
            )

    if p.introduction_epoch < 0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.introduction_epoch = {p.introduction_epoch} "
            f"is negative.",
        )

    if p.initial_time_infected < 0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.initial_time_infected = "
            f"{p.initial_time_infected} is negative.",
        )
    curve_len = len(p.shedding_curve_log10)
    if curve_len and p.initial_time_infected >= curve_len:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "LOGIC",
            f"{p.pathogen_id}.initial_time_infected = "
            f"{p.initial_time_infected} is beyond shedding_curve_log10 "
            f"length ({curve_len}); shedding will clamp to final day.",
        )


def _check_pathogen_food_contamination(p: Any, report: Report) -> None:
    fc = p.food_contamination
    if not fc.get("enabled", False):
        return
    gr = fc.get("growth_rate_per_epoch", 0.0)
    dr = fc.get("decay_rate_per_epoch", 0.0)
    if gr < 0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.food_contamination."
            f"growth_rate_per_epoch = {gr} is negative.",
        )
    if dr < 0 or dr > 1:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.food_contamination."
            f"decay_rate_per_epoch = {dr} outside [0, 1].",
        )
    if "food" not in p.transmission_routes:
        report.warn(
            _ACTIVE_PROFILES_JSON,
            "LOGIC_ROUTE",
            f"{p.pathogen_id} has food_contamination enabled "
            f"but 'food' not in transmission_routes.",
        )


def _check_pathogen_environmental_contamination(p: Any, report: Report) -> None:
    ecc = p.environmental_contamination
    if not ecc.get("enabled", False):
        return
    bl = ecc.get("baseline_environmental_load", 0.0)
    cr = ecc.get("colonization_rate_per_epoch", 0.0)
    if bl < 0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.environmental_contamination."
            f"baseline_environmental_load = {bl} is negative.",
        )
    if cr < 0:
        report.error(
            _ACTIVE_PROFILES_JSON,
            "MATH_BOUND",
            f"{p.pathogen_id}.environmental_contamination."
            f"colonization_rate_per_epoch = {cr} is negative.",
        )


def _check_protocol_material_refs(
    protocols: ProtocolsConfig,
    resource_costs: ResourceCosts,
    report: Report,
) -> None:
    known_materials = set(resource_costs.material_inventory.keys())
    for proto in protocols.protocols:
        for cost_block_name in ("costs_per_epoch", "activation_costs"):
            cost_block = getattr(proto, cost_block_name)
            for mat_name in cost_block.materials:
                if mat_name not in known_materials:
                    report.warn(
                        _PROTOCOLS_JSON,
                        "LOGIC_MATERIAL",
                        f"{proto.protocol_id}.{cost_block_name} references "
                        f"material '{mat_name}' not found in "
                        f"resource_costs.json material_inventory: "
                        f"{known_materials}",
                    )


def _check_protocol_exempt_classes(
    protocols: ProtocolsConfig,
    report: Report,
) -> None:
    for proto in protocols.protocols:
        ec = proto.modifiers.get("exempt_classes", [])
        if ec and not isinstance(ec, list):
            report.error(
                _PROTOCOLS_JSON,
                "SCHEMA",
                f"{proto.protocol_id}.modifiers.exempt_classes must be "
                f"a list of agent class IDs, got {type(ec).__name__}",
            )
        elif ec:
            has_confinement = (
                proto.modifiers.get("confine_symptomatic_to_quarters", False)
                or proto.modifiers.get("confine_all_to_quarters", False)
            )
            if not has_confinement:
                report.warn(
                    _PROTOCOLS_JSON,
                    "LOGIC_EXEMPT",
                    f"{proto.protocol_id} has exempt_classes but no "
                    f"confinement modifier (confine_symptomatic_to_quarters "
                    f"or confine_all_to_quarters).",
                )


def _check_per_test_material_refs(
    resource_costs: ResourceCosts,
    report: Report,
) -> None:
    known_materials = set(resource_costs.material_inventory.keys())
    per_test = resource_costs.per_test_costs
    for test_type, cost_data in per_test.items():
        if isinstance(cost_data, dict):
            for mat_name in cost_data.get("materials", {}):
                if mat_name not in known_materials:
                    report.warn(
                        _RESOURCE_COSTS_JSON,
                        "LOGIC_MATERIAL",
                        f"per_test_costs.{test_type} references "
                        f"material '{mat_name}' not found in "
                        f"material_inventory: {known_materials}",
                    )


def _check_ois_weights(resource_costs: ResourceCosts, report: Report) -> None:
    ois = resource_costs.operational_impact_weights
    if ois is None:
        return
    for field_name in (
        "per_passenger_quarantined",
        "per_essential_crew_quarantined",
        "per_passenger_isolated",
        "per_closed_galley_zone",
        "per_fleet_ppe_active",
    ):
        val = getattr(ois, field_name, 0.0)
        if val < 0:
            report.error(
                _RESOURCE_COSTS_JSON,
                "BOUNDS_OIS",
                f"operational_impact_weights.{field_name} = {val} must be non-negative",
            )


def _check_logical_contradictions(
    protocols: ProtocolsConfig | None,
    resource_costs: ResourceCosts | None,
    pathogens: PathogensFile | None,
    report: Report,
    *,
    require_explicit_respiratory_multipliers: bool = True,
    pathogen_label: str = _ACTIVE_PROFILES_JSON,
) -> None:
    """Check for logical contradictions between config files."""

    # Note: Budget/labor values are tracked for reporting, not enforced
    # as limits.  No warnings are emitted for costs exceeding starting
    # allocations — the ledger is a spend tracker, not a constraint.

    if pathogens:
        for p in pathogens.pathogens:
            _check_pathogen_routes(p, report)
            _check_pathogen_route_efficiencies(
                p,
                report,
                require_explicit=require_explicit_respiratory_multipliers,
                source_label=pathogen_label,
            )
            _check_pathogen_shedding_curve(p, report)
            _check_pathogen_timing_bounds(p, report)
            _check_pathogen_food_contamination(p, report)
            _check_pathogen_environmental_contamination(p, report)

    if protocols and resource_costs:
        _check_protocol_material_refs(protocols, resource_costs, report)

    if protocols:
        _check_protocol_exempt_classes(protocols, report)

    if resource_costs:
        _check_per_test_material_refs(resource_costs, report)
        _check_ois_weights(resource_costs, report)



# ── File loading + pydantic parse ────────────────────────────────────────

def _load_json(path: str) -> dict[str, Any] | None:
    if not os.path.isfile(path):
        return None
    with validated_open(path, allowed_roots=(_REPO_ROOT,), encoding="utf-8") as fh:
        return json.load(fh)


def _load_required_json(
    path: str,
    report: Report,
    label: str,
) -> tuple[dict[str, Any] | None, bool]:
    """Load a required JSON config at *path*. Returns ``(data, existed)``.

    Records a FILE error in *report* when a present file cannot be read or
    parsed, instead of crashing with an unhandled exception.
    """
    if not os.path.isfile(path):
        return None, False
    try:
        data = _load_json(path)
    except (OSError, ValueError) as exc:
        report.error(label, "FILE", f"Failed to read JSON {path}: {exc}")
        return None, True
    if not isinstance(data, dict):
        report.error(label, "FILE", f"JSON root must be an object: {path}")
        return None, True
    return data, True


def _parse_model(
    model_cls: type[BaseModel],
    data: dict[str, Any] | None,
    filename: str,
    report: Report,
) -> BaseModel | None:
    if data is None:
        return None
    try:
        return model_cls.model_validate(data)
    except Exception as e:
        report.error(filename, "SCHEMA", str(e))
        return None



# ── Pydantic models for config.yaml sections ─────────────────────────────

# Schedule vocabulary shared with engines.infection_dynamics_bridge: the
# bare tokens plus any "Meal:<name>" block.
_VALID_SCHEDULE_TOKENS = {"Sleep", "Work", "Free"}


class AgentClassScheduleSpec(BaseModel):
    """An agent class's ``schedule`` block.

    ``template`` names a CLASS_SCHEDULES entry, ``tokens`` is an inline
    24-hour token list, ``watch_sections`` deals the class across that many
    phase-rotated variants, and ``night_watch_fraction`` draws a share of
    the class onto the Java-parity night-watch schedule.
    """

    template: str | None = None
    tokens: list[str] | None = None
    watch_sections: int = 1
    night_watch_fraction: float = 0.0

    @field_validator("watch_sections")
    @classmethod
    def watch_sections_bounded(cls, v: int) -> int:
        if isinstance(v, bool) or v < 1 or v > 24:
            raise ValueError(
                f"watch_sections must be an integer in [1,24], got {v}",
            )
        return v

    @field_validator("night_watch_fraction")
    @classmethod
    def night_watch_fraction_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(
                f"night_watch_fraction must be in [0,1], got {v}",
            )
        return v

    @field_validator("tokens")
    @classmethod
    def tokens_valid(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        if len(v) != 24:
            raise ValueError(
                f"schedule.tokens must hold 24 hourly tokens, got {len(v)}",
            )
        for token in v:
            if (
                token not in _VALID_SCHEDULE_TOKENS
                and not str(token).startswith("Meal:")
            ):
                raise ValueError(
                    f"schedule token {token!r} is not Sleep/Work/Free/Meal:*",
                )
        return v

    @model_validator(mode="after")
    def template_known(self) -> "AgentClassScheduleSpec":
        if self.template:
            from engines.infection_dynamics_bridge import CLASS_SCHEDULES
            if self.template not in CLASS_SCHEDULES:
                raise ValueError(
                    f"schedule template {self.template!r} is not a "
                    f"CLASS_SCHEDULES entry {sorted(CLASS_SCHEDULES)}",
                )
        return self


class AgentClassEntry(BaseModel):
    class_id: str
    role_group: str
    fraction: float
    home_zone_preference: str = ""
    free_zone_preference: str = ""
    duty_zone: str = ""
    schedule: AgentClassScheduleSpec | list[str] | str | None = None
    berth_group: str | None = None

    @field_validator("fraction")
    @classmethod
    def fraction_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(f"fraction must be in [0,1], got {v}")
        return v

    @field_validator("role_group")
    @classmethod
    def valid_role_group(cls, v: str) -> str:
        if v not in ("passenger", "crew"):
            raise ValueError(f"role_group must be 'passenger' or 'crew', got '{v}'")
        return v


class WearableNoiseEntry(BaseModel):
    channel: str
    sigma: float = 0.0
    drift_rate: float = 0.0
    dropout_prob: float = 0.0

    @field_validator("sigma")
    @classmethod
    def sigma_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"sigma must be non-negative, got {v}")
        return v

    @field_validator("drift_rate")
    @classmethod
    def drift_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"drift_rate must be non-negative, got {v}")
        return v

    @field_validator("dropout_prob")
    @classmethod
    def dropout_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(f"dropout_prob must be in [0,1], got {v}")
        return v


class WearableChannelResponse(BaseModel):
    channel: str
    early: float = 0.0
    peak: float = 0.0
    late: float = 0.0
    recovery: float = 0.0


class WearableInfectionResponse(BaseModel):
    pathogen_category: str
    channel_responses: list[WearableChannelResponse] = []


class WearablePhaseBoundary(BaseModel):
    day: int
    phase: str

    @field_validator("day")
    @classmethod
    def day_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError(f"day must be non-negative, got {v}")
        return v


class WearableDetectionProfile(BaseModel):
    sensitivity: float = 1.0
    specificity: float = 1.0
    alert_latency_hours: float = 0.0
    fever_sensitivity: float = 1.0
    fever_specificity: float = 1.0

    @field_validator("sensitivity", "specificity", "fever_sensitivity", "fever_specificity")
    @classmethod
    def probability_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(f"probability must be in [0,1], got {v}")
        return v

    @field_validator("alert_latency_hours")
    @classmethod
    def latency_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"alert_latency_hours must be non-negative, got {v}")
        return v


class WearableDeviceEntry(BaseModel):
    model_config = {"extra": "allow"}
    device_id: str
    channels: list[str]
    noise: list[WearableNoiseEntry] = []
    infection_responses: list[WearableInfectionResponse] = []
    phase_boundaries: list[WearablePhaseBoundary] = []
    detection_profile: WearableDetectionProfile | None = None
    confounders: list[dict[str, Any]] = []
    channel_baselines: list[dict[str, Any]] = []


class ClassDeviceMapDeviceEntry(BaseModel):
    device_id: str
    coverage: float = 1.0
    visibility: str = "medical_staff"

    @field_validator("coverage")
    @classmethod
    def coverage_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(f"coverage must be in [0,1], got {v}")
        return v

    @field_validator("visibility")
    @classmethod
    def visibility_valid(cls, v: str) -> str:
        valid = {"medical_staff", "wearer_only", "both"}
        if v not in valid:
            raise ValueError(f"visibility must be one of {valid}, got '{v}'")
        return v


class ClassDeviceMapEntry(BaseModel):
    model_config = {"extra": "allow"}
    agent_class: str
    device_id: str | None = None
    devices: list[ClassDeviceMapDeviceEntry] | None = None
    coverage: float = 1.0
    visibility: str = "medical_staff"


class ChronicDiseaseDeviceMapEntry(BaseModel):
    disease_id: str
    device_id: str
    coverage: float = 1.0
    visibility: str = "medical_staff"

    @field_validator("coverage")
    @classmethod
    def coverage_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(f"coverage must be in [0,1], got {v}")
        return v


class EmodPhase(BaseModel):
    name: str
    max_rate: float = 0.0
    sensitivity_cap: float = 0.0

    @field_validator("max_rate")
    @classmethod
    def rate_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"max_rate must be non-negative, got {v}")
        return v

    @field_validator("sensitivity_cap")
    @classmethod
    def cap_bounded(cls, v: float) -> float:
        if v < 0 or v > 1:
            raise ValueError(f"sensitivity_cap must be in [0,1], got {v}")
        return v


# ── config.yaml validation checks ────────────────────────────────────────

def _check_config_yaml(
    cfg: dict[str, Any],
    report: Report,
    zone_ids: set[str] | None = None,
    layout: "SpatialLayout | None" = None,
) -> None:
    """Validate config.yaml values: bounds, fractions, cross-references."""
    _check_agent_classes(cfg, report, zone_ids, layout=layout)
    _check_gender_distribution(cfg, report)
    _check_infection_counters(cfg, report)
    _check_wearable_monitoring(cfg, report)
    _check_modality_params(cfg, report)
    _check_wastewater_surveillance(cfg, report)
    _check_clinical_diagnostics(cfg, report)
    _check_hvac_params(cfg, report)
    _check_emod_progression(cfg, report)
    _check_escalation_params(cfg, report)
    _check_fred_behavior(cfg, report)
    _check_multi_pathogen_params(cfg, report)
    _check_chronic_disease(cfg, report)
    _check_microflora_params(cfg, report, zone_ids)
    _check_long_read_sequencing(cfg, report)
    _check_instrument_turnaround(cfg, report)
    _check_variant_surveillance(cfg, report)
    _check_surface_cleaning(cfg, report)
    _check_high_touch_area_scale(cfg, report)
    _check_fomite_representation(cfg, report)
    _check_flush_surface_deposition(cfg, report)
    _check_ppe_fatigue(cfg, report)
    _check_common_source(cfg, report, layout)
    _check_role_checkpoints(cfg, report)


def _check_role_checkpoints(cfg: dict[str, Any], report: Report) -> None:
    """Validate the ``role_checkpoints`` sidecar block (PAPER1-SENS Child A).

    Absent resolves to the shipped default (enabled, days 3/7/10/12).
    ``enabled`` must be a bool; ``days`` a non-empty list of distinct
    positive integers. Each day is an hourly boundary ``24*d``, so under an
    hourly voyage clock it must land on an epoch boundary. A day beyond the
    configured voyage is not a config fault: the emitter writes it as
    ``available: false`` with null counts, never as zero.
    """
    block = cfg.get("role_checkpoints")
    if block is None:
        return
    if not isinstance(block, dict):
        report.error(_CONFIG_YAML, "CONFIG", "role_checkpoints must be a mapping")
        return
    enabled = block.get("enabled", True)
    if not isinstance(enabled, bool):
        report.error(_CONFIG_YAML, "CONFIG", "role_checkpoints.enabled must be a bool")
    days = block.get("days", [3, 7, 10, 12])
    valid = (
        isinstance(days, list) and len(days) > 0
        and all(isinstance(d, int) and not isinstance(d, bool) and d > 0 for d in days)
        and len(set(days)) == len(days)
    )
    if not valid:
        report.error(
            _CONFIG_YAML, "CONFIG",
            "role_checkpoints.days must be a non-empty list of distinct positive integers",
        )
        return
    hours = (cfg.get("voyage") or {}).get(
        "epoch_duration_hours", cfg.get("epoch_duration_hours"),
    )
    if not isinstance(hours, (int, float)) or hours <= 0:
        return
    for d in days:
        _, exact = checkpoint_epoch_index(d, float(hours))
        if not exact:
            report.error(
                _CONFIG_YAML, "CONFIG",
                f"role_checkpoints day {d} is not an epoch boundary at {hours}h epochs",
            )


def _check_q_source_spec(spec: Any, field: str, report: Report) -> None:
    """The PROVISIONED-SOURCE-01 q_source grammar (contract §1.1): a
    scalar rung or an ordered [lo, hi] pair, every value in [0, 1]."""
    if isinstance(spec, bool):
        spec = None
    if isinstance(spec, (int, float)):
        vals = [float(spec)]
    elif isinstance(spec, list) and len(spec) == 2 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool)
        for v in spec
    ):
        vals = [float(v) for v in spec]
    else:
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"{field} = {spec!r} must be a scalar or a [lo, hi] pair",
        )
        return
    if any(not math.isfinite(v) or v < 0.0 or v > 1.0 for v in vals):
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"{field} = {spec!r} must lie in [0, 1]",
        )
    elif len(vals) == 2 and vals[0] > vals[1]:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"{field} = {spec!r} must be ordered lo <= hi",
        )


def _check_source_genotype_weights(
    weights: Any, field: str, pid: Any,
    source_file: str, report: Report,
) -> None:
    """One pathogen's ``{genotype: weight}`` map: numbers >= 0, sum 1."""
    if not isinstance(weights, dict) or not weights:
        report.error(
            source_file, "CONFIG",
            f"{field}[{pid!r}] must be a non-empty "
            "{genotype: weight} mapping",
        )
        return
    total = 0.0
    for g, w in weights.items():
        bad = (
            not isinstance(w, (int, float))
            or isinstance(w, bool)
            or w < 0
        )
        if not bad and not math.isfinite(float(w)):
            bad = True
        if bad:
            report.error(
                source_file, "CONFIG",
                f"{field}[{pid!r}][{g!r}] = {w!r} must be a "
                "non-negative number",
            )
            continue
        total += float(w)
    if abs(total - 1.0) > 1e-6:
        report.error(
            source_file, "CONFIG",
            f"{field}[{pid!r}] weights sum to {total}, not 1",
        )


def _check_source_genotype_distribution(
    spec: Any, field: str, source_file: str, report: Report,
) -> None:
    """Issue #1011 — a declared ``genotype_distribution`` is a
    per-pathogen map ``{pathogen_id: {genotype: weight}}`` whose
    per-pathogen weights are numbers >= 0 summing to 1."""
    if spec is None:
        return
    if not isinstance(spec, dict) or not spec:
        report.error(
            source_file, "CONFIG",
            f"{field} must be a non-empty mapping "
            "{pathogen_id: {genotype: weight}}",
        )
        return
    for pid, weights in spec.items():
        _check_source_genotype_weights(
            weights, field, pid, source_file, report,
        )


def _provisioned_source_registry(
    report: Report,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    registry = _load_json(
        os.path.join(
            _REPO_ROOT, "data", "config", _PROVISIONING_SOURCES_JSON))
    sources = (
        registry.get("sources") if isinstance(registry, dict) else None
    )
    if not isinstance(sources, dict) or not sources:
        report.error(
            _PROVISIONING_SOURCES_JSON, "SCHEMA",
            f"{_PROVISIONING_SOURCES_JSON} declares no sources — the "
            "provisioned_source mint model has nothing to resolve "
            "source_id against",
        )
        return None
    return registry, sources


def _check_source_entry_genotypes(sources, report: Report) -> None:
    for sid, source_entry in sources.items():
        if isinstance(source_entry, dict):
            _check_source_genotype_distribution(
                source_entry.get("genotype_distribution"),
                f"sources.{sid}.genotype_distribution",
                _PROVISIONING_SOURCES_JSON, report,
            )


def _check_food_supply_receipt_fields(
    ps: dict[str, Any], report: Report,
) -> None:
    """FOOD-SUPPLY-01 receipt-layer grammar; ``station_lots`` is default."""
    layer = str(ps.get("lot_layer_mode", "station_lots")).strip().lower()
    if layer not in {
        "station_lots", "single_line_receipt", "declared_receipts",
    }:
        report.error(
            _CONFIG_YAML, "CONFIG",
            "provisioned_source.lot_layer_mode must be one of "
            "['station_lots', 'single_line_receipt', 'declared_receipts']",
        )
    prep = str(ps.get("preparation_survival_mode", "raw_rte_only"))
    prep = prep.strip().lower()
    if prep != "raw_rte_only":
        report.error(
            _CONFIG_YAML, "CONFIG",
            "provisioned_source.preparation_survival_mode currently "
            "supports only 'raw_rte_only'",
        )
    if not _valid_receipt_range(ps.get("prevalence_scale", 1.0), minimum=0.0):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "provisioned_source.prevalence_scale must be a non-negative "
            "scalar or ordered [lo, hi] pair",
        )
    if layer == "declared_receipts":
        count = ps.get("receipts_per_item_line")
        if count is None:
            report.error(
                _CONFIG_YAML, "CONFIG",
                "provisioned_source.receipts_per_item_line is required "
                "for lot_layer_mode 'declared_receipts'",
            )
        elif not _valid_receipt_range(count, minimum=1.0):
            report.error(
                _CONFIG_YAML, "CONFIG",
                "provisioned_source.receipts_per_item_line must be a "
                "positive integer scalar or ordered [lo, hi] pair",
            )
    _check_receipt_item_lines(ps.get("q_source_by_item_line"), report)


def _valid_receipt_range(value: Any, *, minimum: float) -> bool:
    pair = isinstance(value, (list, tuple)) and len(value) == 2
    values = list(value) if pair else [value]
    if not all(
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
        and float(v) >= minimum
        for v in values
    ):
        return False
    return not pair or float(values[0]) <= float(values[1])


def _check_receipt_item_lines(q_by_line: Any, report: Report) -> None:
    if q_by_line is None:
        return
    if not isinstance(q_by_line, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "provisioned_source.q_source_by_item_line must be a mapping "
            "of item_line -> {prevalence, implicated_share}",
        )
        return
    for item, entry in q_by_line.items():
        field = f"provisioned_source.q_source_by_item_line.{item}"
        if item not in COMMON_SOURCE_LOT_ITEM_LINES:
            report.error(
                _CONFIG_YAML, "CONFIG",
                f"{field} names an unknown COMMON_SOURCE_LOT_ITEM_LINES "
                f"entry {item!r}",
            )
            continue
        if not isinstance(entry, dict) or "prevalence" not in entry:
            report.error(
                _CONFIG_YAML, "CONFIG",
                f"{field} must be a mapping with a 'prevalence' spec",
            )
            continue
        _check_q_source_spec(entry.get("prevalence"), f"{field}.prevalence", report)
        share = entry.get("implicated_share", 1.0)
        if (
            not isinstance(share, (int, float))
            or isinstance(share, bool)
            or not math.isfinite(float(share))
            or float(share) < 0.0
            or float(share) > 1.0
        ):
            report.error(
                _CONFIG_YAML, "CONFIG",
                f"{field}.implicated_share must lie in [0, 1]",
            )


def _check_common_source_provisioned_arm(
    ps: dict[str, Any],
    report: Report,
    layout: "SpatialLayout | None",
) -> None:
    """Provisioned-source mint model: registry, q_source, genotype mixes."""
    loaded = _provisioned_source_registry(report)
    if loaded is None:
        return
    registry, sources = loaded
    default_source = (
        registry.get("default_source")
        if isinstance(registry, dict) else None
    )
    source_id = ps.get("source_id") or default_source
    if source_id is not None and source_id not in sources:
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"provisioned_source.source_id {source_id!r} names no "
            f"{_PROVISIONING_SOURCES_JSON} entry",
        )
    if default_source is not None and default_source not in sources:
        report.error(
            _PROVISIONING_SOURCES_JSON, "CONFIG",
            f"default_source {default_source!r} names no sources entry",
        )
    spec = ps.get("q_source")
    if spec is None and isinstance(source_id, str):
        spec = (sources.get(source_id) or {}).get("q_source")
    if spec is not None:
        _check_q_source_spec(
            spec, "provisioned_source.q_source", report)
    _check_source_genotype_distribution(
        ps.get("genotype_distribution"),
        "provisioned_source.genotype_distribution",
        _CONFIG_YAML, report,
    )
    _check_food_supply_receipt_fields(ps, report)
    pin = ps.get("station_zone_pin")
    _check_station_zones(pin, layout, report)
    _check_station_weights_and_arm(ps, pin, report)
    _check_source_entry_genotypes(sources, report)
    if layout is not None and not any(
        z.type == "Dining" for z in layout.zones
    ):
        report.warn(
            _CONFIG_YAML, "CONFIG",
            "lot_mint_model 'provisioned_source' is armed but the "
            "platform declares no Dining zones — the station census "
            "resolves N_lots == 0 and no lot object ever mints",
        )


def _check_station_zones(pin: Any, layout: SpatialLayout | None, report: Report) -> None:
    if pin is not None:
        if not isinstance(pin, list) or any(
            not isinstance(z, str) or not z.strip() for z in pin
        ):
            report.error(
                _CONFIG_YAML, "CONFIG",
                "provisioned_source.station_zone_pin must be a list of "
                "non-empty zone names",
            )
        elif layout is not None:
            dining = {
                z.id for z in layout.zones if z.type == "Dining"
            }
            missing = [z for z in pin if z not in dining]
            if missing:
                report.error(
                    _CONFIG_YAML, "CONFIG",
                    "provisioned_source.station_zone_pin names "
                    f"non-Dining/unknown zones: {missing}",
                )


def _check_station_weights_and_arm(
    ps: dict[str, Any], pin: Any, report: Report,
) -> None:
    pin_weights = ps.get("station_zone_pin_weights")
    if pin_weights is not None:
        weight_bad = (
            not isinstance(pin_weights, list)
            or not isinstance(pin, list)
            or len(pin_weights) != len(pin)
            or any(
                not isinstance(w, (int, float))
                or isinstance(w, bool)
                or not math.isfinite(w) or w <= 0
                for w in pin_weights
            )
        )
        if weight_bad:
            report.error(
                _CONFIG_YAML, "CONFIG",
                "provisioned_source.station_zone_pin_weights must be "
                "a list of finite positive numbers parallel to "
                "station_zone_pin",
            )
    arm = ps.get("source_venue_arm")
    if arm is not None and (
        not isinstance(arm, str) or not arm.strip()
    ):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "provisioned_source.source_venue_arm must be a non-empty "
            "string when declared",
        )


def _check_common_source(
    cfg: dict[str, Any],
    report: Report,
    layout: "SpatialLayout | None" = None,
) -> None:
    """Validate ``transmission.common_source`` — PROVISIONED-SOURCE-01
    (issue #1006).

    ``lot_mint_model`` must be ``"provisioned_source"`` and
    ``titre_draw_mode`` must be ``"two_mode"`` (retired legacy baselines
    fail closed; see git tag ``pre-legacy-toggle-cleanup``).
    ``provisioned_source.source_id`` resolves against
    ``data/config/provisioning_sources.json`` (falling back to the
    registry's ``default_source``); ``q_source`` follows the
    scalar|[lo,hi] probability grammar. A ``provisioned_source`` arm
    on a platform with no Dining zones warns — the station census
    resolves N_lots == 0 and no lot object ever mints.
    """
    tx = cfg.get("transmission")
    if not isinstance(tx, dict):
        return
    cs = tx.get("common_source")
    if cs is None:
        cs = {}
    if not isinstance(cs, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "transmission.common_source must be a mapping",
        )
        return
    mint = str(cs.get("lot_mint_model", "provisioned_source"))
    if mint != "provisioned_source":
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"common_source.lot_mint_model {mint!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'provisioned_source' is supported",
        )
    titre_mode = str(cs.get("titre_draw_mode", "two_mode"))
    if titre_mode != "two_mode":
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"common_source.titre_draw_mode {titre_mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'two_mode' is supported",
        )
    ps = cs.get("provisioned_source")
    if ps is None:
        ps = {}
    if not isinstance(ps, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "common_source.provisioned_source must be a mapping",
        )
        return
    if mint != "provisioned_source":
        return
    _check_common_source_provisioned_arm(ps, report, layout)


def _check_ppe_fatigue_conditions(
    type_id: str, conds: list, report: Report,
) -> None:
    for cond in conds:
        if not isinstance(cond, dict):
            report.error(_CONFIG_YAML, "CONFIG",
                         f"ppe_types.{type_id} condition must be a mapping")
            continue
        if not str(cond.get("condition_id") or "").strip():
            report.error(_CONFIG_YAML, "CONFIG",
                         f"ppe_types.{type_id} condition missing "
                         "condition_id")
        rate = cond.get("rate_per_wear_hour")
        if (not isinstance(rate, (int, float)) or not math.isfinite(rate)
                or rate < 0):
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"ppe_types.{type_id} condition rate_per_wear_hour "
                         f"= {rate!r} must be finite and non-negative")


def _check_ppe_type_entry(
    type_id: str, entry: Any, report: Report,
) -> None:
    if not isinstance(entry, dict):
        report.error(_CONFIG_YAML, "CONFIG",
                     f"ppe_types.{type_id} must be a mapping")
        return
    for key in ("fatigue_rate_per_epoch", "heat_load",
                "dexterity_impairment"):
        v = entry.get(key)
        if not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"ppe_types.{type_id}.{key} = {v!r} "
                         "must be finite and non-negative")
    conds = entry.get("fatigue_conditions", [])
    if conds is None:
        conds = []
    if not isinstance(conds, list):
        report.error(_CONFIG_YAML, "CONFIG",
                     f"ppe_types.{type_id}.fatigue_conditions must be a list")
        return
    _check_ppe_fatigue_conditions(type_id, conds, report)


def _check_ppe_types_registry(
    registry: dict[str, Any],
    report: Report,
) -> None:
    for type_id, entry in registry.items():
        _check_ppe_type_entry(type_id, entry, report)


def _check_ppe_fatigue_policy(
    pf: dict[str, Any],
    registry: dict[str, Any],
    report: Report,
) -> None:
    for key in ("fatigue_refusal_threshold",):
        v = pf.get(key)
        if not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"ppe_fatigue.{key} = {v!r} must be finite "
                         "and non-negative")
    prob = pf.get("fatigue_refusal_probability_per_epoch")
    if (not isinstance(prob, (int, float)) or not math.isfinite(prob)
            or not 0.0 <= prob <= 1.0):
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"ppe_fatigue.fatigue_refusal_probability_per_epoch = "
                     f"{prob!r} must lie in [0, 1]")
    default = pf.get("default_ppe_type", "surgical_mask")
    if registry and default not in registry:
        report.error(_CONFIG_YAML, "CONFIG",
                     f"ppe_fatigue.default_ppe_type {default!r} names no "
                     "ppe_types entry")
    if pf.get("enabled", False) and not registry:
        report.error(_CONFIG_YAML, "CONFIG",
                     "ppe_fatigue.enabled is true but ppe_types declares "
                     "no types")


def _report_unknown_ppe_types(
    names, registry, report: Report, name: str, role: str,
) -> None:
    for ppe_type in names:
        if ppe_type is not None and ppe_type not in registry:
            report.error(
                _CONFIG_YAML, "CONFIG",
                f"npi.{name}.coverage_by_role.{role} names "
                f"ppe_type {ppe_type!r}, which has no ppe_types "
                "entry",
            )


def _check_npi_ppe_type_refs(
    cfg: dict[str, Any],
    registry: dict[str, Any],
    report: Report,
) -> None:
    npi = cfg.get("non_pharmaceutical_interventions")
    if not isinstance(npi, dict):
        return
    for name, measure in npi.items():
        coverage = (measure or {}).get("coverage_by_role")
        if not isinstance(coverage, dict):
            continue
        for role, entry in coverage.items():
            if isinstance(entry, dict):
                types = entry.get("ppe_type")
                names = types if isinstance(types, list) else [types]
                _report_unknown_ppe_types(
                    names, registry, report, name, role)


def _check_ppe_fatigue(cfg: dict[str, Any], report: Report) -> None:
    """Validate the §7 ppe_types registry and ppe_fatigue policy block.

    Absent is the labelled baseline and always valid. Present means every
    entry is well-formed, every typed coverage name resolves against the
    registry, and an enabled channel has something to arm.
    """
    registry = cfg.get("ppe_types")
    if registry is not None and not isinstance(registry, dict):
        report.error(_CONFIG_YAML, "CONFIG", "ppe_types must be a mapping")
        return
    registry = registry or {}
    _check_ppe_types_registry(registry, report)

    pf = cfg.get("ppe_fatigue")
    if pf is None:
        return
    if not isinstance(pf, dict):
        report.error(_CONFIG_YAML, "CONFIG",
                     "ppe_fatigue must be a mapping")
        return
    _check_ppe_fatigue_policy(pf, registry, report)
    _check_npi_ppe_type_refs(cfg, registry, report)


def _check_fomite_representation(cfg: dict[str, Any], report: Report) -> None:
    """Validate the fomite representation selector and its arm keys."""
    tx = cfg.get("transmission", {})
    if not isinstance(tx, dict):
        return
    try:
        parse_per_surface_config(tx)
    except ValueError as exc:
        report.error(_CONFIG_YAML, "CONFIG", str(exc))


def _check_flush_surface_deposition(cfg: dict[str, Any], report: Report) -> None:
    """Validate transmission.flush_surface_deposition_fraction (ADV-008)."""
    tx = cfg.get("transmission", {})
    if not isinstance(tx, dict):
        return
    try:
        _parse_flush_surface_deposition_fraction(tx)
    except ValueError as exc:
        report.error(_CONFIG_YAML, "MATH_BOUND", str(exc))


def _check_high_touch_area_scale(cfg: dict[str, Any], report: Report) -> None:
    """Validate the optional high-touch-area sweep axis; absent is valid."""
    tx = cfg.get("transmission", {})
    if not isinstance(tx, dict):
        return
    low, high = HIGH_TOUCH_AREA_SCALE_BOUNDS

    def _in_band(value: Any) -> bool:
        return (
            isinstance(value, (int, float))
            and math.isfinite(value)
            and low <= value <= high
        )

    if "high_touch_area_scale" in tx:
        scale = tx["high_touch_area_scale"]
        if not _in_band(scale):
            report.error(
                _CONFIG_YAML, "MATH_BOUND",
                f"transmission.high_touch_area_scale = {scale!r} must be "
                f"finite in [{low}, {high}] (a sweep-arm guard, not a "
                "physical bound)",
            )
    if "high_touch_area_scale_by_zone_class" not in tx:
        return
    by_class = tx["high_touch_area_scale_by_zone_class"]
    if by_class is None:
        by_class = {}
    if not isinstance(by_class, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "transmission.high_touch_area_scale_by_zone_class must be a "
            "mapping from zone class to multiplier",
        )
        return
    for zone_class, value in by_class.items():
        if zone_class not in HIGH_TOUCH_AREA_M2:
            report.error(
                _CONFIG_YAML, "CONFIG",
                "transmission.high_touch_area_scale_by_zone_class: unknown "
                f"zone class {zone_class!r}",
            )
            continue
        if not _in_band(value):
            report.error(
                _CONFIG_YAML, "MATH_BOUND",
                "transmission.high_touch_area_scale_by_zone_class."
                f"{zone_class} = {value!r} must be finite in [{low}, {high}] "
                "(a sweep-arm guard, not a physical bound)",
            )


def _check_surface_cleaning(cfg: dict[str, Any], report: Report) -> None:
    """Validate routine and outbreak surface-cleaning settings."""
    cleaning = (cfg.get("transmission", {}) or {}).get(
        "surface_cleaning", {},
    )
    if not isinstance(cleaning, dict):
        report.error(_CONFIG_YAML, "CONFIG",
                     "transmission.surface_cleaning must be a mapping")
        return
    routine = cleaning.get("routine", {})
    if routine is None:
        routine = {}
    outbreak = cleaning.get("outbreak_response", {})
    if outbreak is None:
        outbreak = {}
    if not isinstance(routine, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "surface_cleaning.routine must be a mapping",
        )
        routine = {}
    if not isinstance(outbreak, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "surface_cleaning.outbreak_response must be a mapping",
        )
        outbreak = {}
    blocks = (
        ("routine", routine),
        ("outbreak_response", outbreak),
    )
    for name, block in blocks:
        _check_surface_cleaning_block(name, block, report)
    events = routine.get("events_per_day")
    if isinstance(events, (int, float)) and events < 0:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            "surface_cleaning.routine.events_per_day must be >= 0",
        )
    _check_surface_cleaning_zone_classes(routine, report)


def _check_surface_cleaning_block(
    name: str,
    block: Any,
    report: Report,
) -> None:
    """Check coverage and log10_reduction of one surface-cleaning block."""
    if not isinstance(block, dict):
        report.error(_CONFIG_YAML, "CONFIG",
                     f"surface_cleaning.{name} must be a mapping")
        return
    coverage = block.get("coverage")
    if isinstance(coverage, (int, float)) and not 0 <= coverage <= 1:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"surface_cleaning.{name}.coverage must be in [0,1]",
        )
    reduction = block.get("log10_reduction")
    if isinstance(reduction, (int, float)) and reduction < 0:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"surface_cleaning.{name}.log10_reduction must be >= 0",
        )


def _check_surface_cleaning_zone_classes(
    routine: dict[str, Any],
    report: Report,
) -> None:
    """Check routine.by_zone_class overrides against known zone classes."""
    by_zone_class = routine.get("by_zone_class", {})
    if by_zone_class is None:
        by_zone_class = {}
    if not isinstance(by_zone_class, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            "surface_cleaning.routine.by_zone_class must be a mapping",
        )
        return
    for zone_class, values in by_zone_class.items():
        _check_surface_cleaning_zone_class(zone_class, values, report)


def _check_surface_cleaning_zone_class(
    zone_class: str,
    values: Any,
    report: Report,
) -> None:
    """Check one zone-class surface-cleaning override."""
    if zone_class not in HIGH_TOUCH_AREA_M2:
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"unknown surface-cleaning zone class: {zone_class}",
        )
        return
    if not isinstance(values, dict):
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"surface_cleaning.routine.by_zone_class.{zone_class} "
            "must be a mapping",
        )
        return
    unknown_fields = set(values) - {"coverage", "events_per_day"}
    if unknown_fields:
        report.error(
            _CONFIG_YAML, "CONFIG",
            f"unknown fields in surface-cleaning zone class "
            f"{zone_class}: {sorted(unknown_fields)}",
        )
    coverage = values.get("coverage")
    if isinstance(coverage, (int, float)) and not 0 <= coverage <= 1:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"surface_cleaning.routine.by_zone_class.{zone_class}."
            "coverage must be in [0,1]",
        )
    events = values.get("events_per_day")
    if isinstance(events, (int, float)) and events < 0:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"surface_cleaning.routine.by_zone_class.{zone_class}."
            "events_per_day must be >= 0",
        )


def _check_variant_surveillance(cfg: dict[str, Any], report: Report) -> None:
    """Validate the variant_surveillance block (strain tracking gate)."""
    vs = cfg.get("variant_surveillance", {})
    if not isinstance(vs, dict):
        report.error(_CONFIG_YAML, "CONFIG",
                     "variant_surveillance must be a mapping")
        return
    founders = vs.get("founder_strains_per_pathogen")
    if isinstance(founders, (int, float)) and founders < 1:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"variant_surveillance.founder_strains_per_pathogen = "
                     f"{founders} must be >= 1")
    interval = _config_value_with_retired_alias(
        vs, "census_interval_hours", "census_interval_epochs",
    )
    if isinstance(interval, (int, float)) and interval < 1:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"variant_surveillance.census_interval_hours = {interval} "
                     f"must be >= 1")


def _check_instrument_turnaround(cfg: dict[str, Any], report: Report) -> None:
    """Validate instrument TAT config file and instrument keys."""
    tat_cfg = cfg.get("instrument_turnaround", {})
    config_path = tat_cfg.get("config_path")
    if not config_path:
        return
    full = config_path if os.path.isabs(config_path) else os.path.join(_REPO_ROOT, config_path)
    if not os.path.isfile(full):
        report.error(
            _CONFIG_YAML, "TAT",
            f"instrument_turnaround.config_path not found: {config_path}",
        )
        return
    try:
        with open(full, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        report.error(config_path, "TAT", f"instrument_turnaround JSON invalid: {exc}")
        return
    instruments = data.get("instruments", {})
    if not isinstance(instruments, dict):
        report.error(config_path, "TAT", "instruments must be an object")
        return
    from crusher_labs.instrument_turnaround import KNOWN_TURNAROUND_INSTRUMENTS

    known = KNOWN_TURNAROUND_INSTRUMENTS
    for key, block in instruments.items():
        if key not in known:
            report.warn(
                config_path, "TAT",
                f"unknown instrument key in turnaround config: {key}",
            )
        if not isinstance(block, dict):
            continue
        if "delay_epochs" in block and int(block["delay_epochs"]) < 0:
            report.error(
                config_path, "TAT",
                f"{key}.delay_epochs must be non-negative",
            )


def _check_long_read_sequencing(cfg: dict[str, Any], report: Report) -> None:
    """Validate long-read Nanopore escalation framework config."""
    lr = cfg.get("long_read_sequencing")
    if not lr:
        return
    valid_sources = {
        "wastewater_metagenomics",
        "clinical_specimen",
        "clinical_culture",
        "surveillance_swab",
    }
    sources = lr.get("specimen_sources", [])
    if isinstance(sources, list):
        for i, src in enumerate(sources):
            if src not in valid_sources:
                report.error(
                    _CONFIG_YAML, "LONG_READ",
                    f"long_read_sequencing.specimen_sources[{i}] invalid: {src}",
                )
    params_path = lr.get("params_path")
    if params_path:
        _check_long_read_params_file(lr, params_path, report)


def _check_long_read_params_file(
    lr: dict[str, Any],
    params_path: str,
    report: Report,
) -> None:
    """Check the long-read params file exists and names a known profile."""
    full = params_path if os.path.isabs(params_path) else os.path.join(_REPO_ROOT, params_path)
    if not os.path.isfile(full):
        report.error(
            _CONFIG_YAML, "LONG_READ",
            f"long_read_sequencing.params_path not found: {params_path}",
        )
    else:
        try:
            with open(full, "r", encoding="utf-8") as fh:
                params = json.load(fh)
            profile = lr.get(
                "default_profile",
                params.get("simulation_parameters", {}).get("default_profile"),
            )
            profiles = params.get("deployment_profiles", {})
            if profile and profile not in profiles:
                report.error(
                    _CONFIG_YAML, "LONG_READ",
                    f"long_read_sequencing.default_profile unknown: {profile}",
                )
        except json.JSONDecodeError as exc:
            report.error(
                params_path, "LONG_READ",
                f"long_read_sequencing.params_path invalid JSON: {exc}",
            )


def _check_agent_classes(
    cfg: dict[str, Any],
    report: Report,
    zone_ids: set[str] | None = None,
    layout: "SpatialLayout | None" = None,
) -> None:
    """Validate agent_classes fractions, role_groups, and zone references."""
    graph_cfg = cfg.get("ship_graph", {})
    classes = graph_cfg.get("agent_classes")
    if not classes:
        return

    parsed: list[AgentClassEntry] = []
    for i, entry in enumerate(classes):
        try:
            parsed.append(AgentClassEntry.model_validate(entry))
        except Exception as e:
            report.error(_CONFIG_YAML, "SCHEMA",
                         f"agent_classes[{i}]: {e}")

    if parsed:
        _check_agent_class_totals(parsed, report)
        _warn_agent_class_schedules(parsed, report)

    if zone_ids and parsed:
        _warn_agent_class_zone_refs(parsed, zone_ids, report, layout=layout)


def _check_agent_class_totals(
    parsed: list[AgentClassEntry],
    report: Report,
) -> None:
    """Check fraction sum and class_id uniqueness across parsed entries."""
    total = sum(c.fraction for c in parsed)
    if abs(total - 1.0) > 0.01:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"agent_classes fractions sum to {total:.4f}, "
                     f"expected ~1.0 (tolerance 0.01)")

    ids = [c.class_id for c in parsed]
    if len(ids) != len(set(ids)):
        report.error(_CONFIG_YAML, "LOGIC_DUP",
                     f"Duplicate class_id values in agent_classes: {ids}")


def _warn_agent_class_schedules(
    parsed: list[AgentClassEntry],
    report: Report,
) -> None:
    """Warn when a class silently inherits its role's generic schedule.

    A class_id that names no CLASS_SCHEDULES entry and declares no
    ``schedule`` block gets the role-generic day schedule — nearly always a
    modelling accident for a specialised class, so flag it.
    """
    from engines.infection_dynamics_bridge import CLASS_SCHEDULES
    for c in parsed:
        if c.schedule is None and c.class_id not in CLASS_SCHEDULES:
            report.warn(
                _CONFIG_YAML, "LOGIC_SCHEDULE",
                f"agent_classes.{c.class_id} declares no schedule and is not "
                f"a built-in template; it inherits the {c.role_group} "
                f"schedule unchanged",
            )


def _matches_semantic_selector(
    selector: str,
    layout: "SpatialLayout | None",
) -> bool:
    if layout is None:
        return True
    from crusher_labs.protocol_engine import resolve_exempt_work_zones

    zone_dicts = [z.model_dump() for z in layout.zones]
    matched, _ = resolve_exempt_work_zones([selector], zone_dicts)
    return bool(matched)


def _zone_ref_matches(
    val: str,
    zone_ids: set[str],
    layout: "SpatialLayout | None",
) -> bool:
    if val.lower().startswith(("function:", "type:", "role:", "tag:")):
        return _matches_semantic_selector(val, layout)
    return any(val in zid for zid in zone_ids)


def _warn_agent_class_zone_refs(
    parsed: list[AgentClassEntry],
    zone_ids: set[str],
    report: Report,
    layout: "SpatialLayout | None" = None,
) -> None:
    """Warn on zone-preference fields that match no spatial_layout zone."""
    for c in parsed:
        for field_name in ("home_zone_preference", "free_zone_preference", "duty_zone"):
            val = getattr(c, field_name)
            if val and not _zone_ref_matches(val, zone_ids, layout):
                report.warn(_CONFIG_YAML, "GRAPH_REF",
                            f"agent_classes.{c.class_id}.{field_name} = '{val}' "
                            f"does not match any zone in spatial_layout")


def _check_gender_distribution(cfg: dict[str, Any], report: Report) -> None:
    """Validate gender_distribution values sum to ~1.0 and are non-negative."""
    graph_cfg = cfg.get("ship_graph", {})
    gender = graph_cfg.get("gender_distribution")
    if not gender:
        return

    for k, v in gender.items():
        if not isinstance(v, (int, float)):
            continue
        if v < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"gender_distribution.{k} = {v} is negative")

    total = sum(v for v in gender.values() if isinstance(v, (int, float)))
    if abs(total - 1.0) > 0.01:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"gender_distribution values sum to {total:.4f}, "
                     f"expected ~1.0 (tolerance 0.01)")


_VALID_COUNTER_METRICS = {
    "attack_rate", "reported_case_rate", "infected_count", "symptomatic_count",
    "recovered_count", "susceptible_count",
}

_VALID_ON_EXCEED = {"log_only", "confine_symptomatic"}


def _check_infection_counters(cfg: dict[str, Any], report: Report) -> None:
    """Validate infection_counters definitions in config.yaml."""
    graph_cfg = cfg.get("ship_graph", {})
    counters = graph_cfg.get("infection_counters")
    if not counters:
        return

    class_ids: set[str] = set()
    classes = graph_cfg.get("agent_classes", [])
    for cls in classes:
        cid = cls.get("class_id")
        if cid:
            class_ids.add(cid)

    counter_ids: list[str] = []
    for i, cdef in enumerate(counters):
        cid = cdef.get("counter_id")
        if not cid:
            report.error(_CONFIG_YAML, "SCHEMA",
                         f"infection_counters[{i}] missing counter_id")
            continue
        counter_ids.append(cid)
        _check_infection_counter(cid, cdef, class_ids, report)

    if len(counter_ids) != len(set(counter_ids)):
        report.error(_CONFIG_YAML, "LOGIC_DUP",
                     f"Duplicate counter_id values: {counter_ids}")


def _check_infection_counter(
    cid: str,
    cdef: dict[str, Any],
    class_ids: set[str],
    report: Report,
) -> None:
    """Check one infection_counters entry: metric, on_exceed, filter refs."""
    metric = cdef.get("metric")
    if metric not in _VALID_COUNTER_METRICS:
        report.error(_CONFIG_YAML, "SCHEMA",
                     f"infection_counters.{cid}.metric = '{metric}' "
                     f"not in {_VALID_COUNTER_METRICS}")

    on_exceed = cdef.get("on_exceed", "log_only")
    if on_exceed not in _VALID_ON_EXCEED:
        report.error(_CONFIG_YAML, "SCHEMA",
                     f"infection_counters.{cid}.on_exceed = '{on_exceed}' "
                     f"not in {_VALID_ON_EXCEED}")

    threshold = cdef.get("threshold")
    if threshold is not None:
        if not isinstance(threshold, (int, float)) or threshold < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"infection_counters.{cid}.threshold = {threshold} "
                         f"must be a non-negative number")

    cfilter = cdef.get("filter", {})
    rg = cfilter.get("role_group")
    if rg and rg not in ("crew", "passenger"):
        report.error(_CONFIG_YAML, "SCHEMA",
                     f"infection_counters.{cid}.filter.role_group = '{rg}' "
                     f"must be 'crew' or 'passenger'")

    _warn_counter_class_refs(
        cid, "filter.classes", cfilter.get("classes", []), class_ids, report,
    )
    _warn_counter_class_refs(
        cid, "exempt_classes", cdef.get("exempt_classes", []), class_ids, report,
    )


def _warn_counter_class_refs(
    cid: str,
    field: str,
    values: list[Any],
    class_ids: set[str],
    report: Report,
) -> None:
    """Warn on counter class references absent from agent_classes."""
    if class_ids and values:
        for fc in values:
            if fc not in class_ids:
                report.warn(_CONFIG_YAML, "GRAPH_REF",
                            f"infection_counters.{cid}.{field} "
                            f"references '{fc}' not in agent_classes")


def _check_wearable_monitoring(cfg: dict[str, Any], report: Report) -> None:
    """Validate wearable monitoring devices, noise, and deployment map."""
    wm = cfg.get("wearable_monitoring")
    if not wm or not wm.get("enabled", False):
        return

    device_ids = _check_wearable_devices(wm, report)
    _check_wearable_device_maps(wm, device_ids, report)
    _check_wearable_scalar_bounds(wm, report)
    _check_wearable_anomaly_detection(wm, report)


def _check_wearable_devices(
    wm: dict[str, Any],
    report: Report,
) -> set[str]:
    """Validate each wearable device; return the set of known device_ids."""
    devices = wm.get("devices", [])
    device_ids: set[str] = set()
    device_channels: dict[str, set[str]] = {}

    for i, dev_raw in enumerate(devices):
        try:
            dev = WearableDeviceEntry.model_validate(dev_raw)
        except Exception as e:
            report.error(_CONFIG_YAML, "SCHEMA",
                         f"wearable_monitoring.devices[{i}]: {e}")
            continue

        _check_wearable_device(dev, device_ids, device_channels, report)
    return device_ids


def _check_wearable_device(
    dev: WearableDeviceEntry,
    device_ids: set[str],
    device_channels: dict[str, set[str]],
    report: Report,
) -> None:
    """Check one wearable device: duplicate id and channel references."""
    if dev.device_id in device_ids:
        report.error(_CONFIG_YAML, "LOGIC_DUP",
                     f"Duplicate device_id '{dev.device_id}' in wearable_monitoring.devices")
    device_ids.add(dev.device_id)
    device_channels[dev.device_id] = set(dev.channels)

    _check_wearable_channel_refs(dev, report)
    _check_wearable_confounder_refs(dev, report)


def _check_wearable_channel_refs(
    dev: WearableDeviceEntry,
    report: Report,
) -> None:
    """Check noise and infection_response channel references."""
    ch_set = set(dev.channels)
    for noise in dev.noise:
        if noise.channel not in ch_set:
            report.error(_CONFIG_YAML, "GRAPH_REF",
                         f"Device '{dev.device_id}' noise references channel "
                         f"'{noise.channel}' not in device channels: {ch_set}")

    for ir in dev.infection_responses:
        for cr in ir.channel_responses:
            if cr.channel not in ch_set:
                report.error(_CONFIG_YAML, "GRAPH_REF",
                             f"Device '{dev.device_id}' infection_response for "
                             f"'{ir.pathogen_category}' references channel "
                             f"'{cr.channel}' not in device channels: {ch_set}")


def _check_wearable_confounder_refs(
    dev: WearableDeviceEntry,
    report: Report,
) -> None:
    """Check confounder affected_channels references."""
    ch_set = set(dev.channels)
    for ci, conf in enumerate(dev.confounders):
        affected = conf.get("affected_channels", {})
        for conf_ch in affected:
            if conf_ch not in ch_set:
                cid = conf.get("confounder_id", f"index {ci}")
                report.error(_CONFIG_YAML, "GRAPH_REF",
                             f"Device '{dev.device_id}' confounder '{cid}' "
                             f"references channel '{conf_ch}' not in device "
                             f"channels: {ch_set}")


def _check_wearable_device_maps(
    wm: dict[str, Any],
    device_ids: set[str],
    report: Report,
) -> None:
    """Validate class_device_map and chronic_disease_device_map references."""
    cdm = wm.get("class_device_map", [])
    for entry_raw in cdm:
        try:
            entry = ClassDeviceMapEntry.model_validate(entry_raw)
        except Exception as e:
            report.error(_CONFIG_YAML, "SCHEMA",
                         f"wearable_monitoring.class_device_map: {e}")
            continue
        _check_class_device_map_entry(entry, device_ids, report)

    # Validate chronic disease device map
    cddm = wm.get("chronic_disease_device_map", [])
    for cd_entry_raw in cddm:
        try:
            cd_entry = ChronicDiseaseDeviceMapEntry.model_validate(cd_entry_raw)
        except Exception as e:
            report.error(_CONFIG_YAML, "SCHEMA",
                         f"wearable_monitoring.chronic_disease_device_map: {e}")
            continue
        if cd_entry.device_id not in device_ids:
            report.error(_CONFIG_YAML, "GRAPH_REF",
                         f"chronic_disease_device_map assigns '{cd_entry.disease_id}' → "
                         f"'{cd_entry.device_id}' which is not in devices: {device_ids}")


def _check_class_device_map_entry(
    entry: ClassDeviceMapEntry,
    device_ids: set[str],
    report: Report,
) -> None:
    """Validate device references for both old and new map formats."""
    if entry.devices:
        for dev_entry in entry.devices:
            if dev_entry.device_id not in device_ids:
                report.error(_CONFIG_YAML, "GRAPH_REF",
                             f"class_device_map assigns '{entry.agent_class}' → "
                             f"'{dev_entry.device_id}' which is not in devices: {device_ids}")
    elif entry.device_id and entry.device_id not in device_ids:
        report.error(_CONFIG_YAML, "GRAPH_REF",
                     f"class_device_map assigns '{entry.agent_class}' → "
                     f"'{entry.device_id}' which is not in devices: {device_ids}")


def _check_wearable_scalar_bounds(
    wm: dict[str, Any],
    report: Report,
) -> None:
    """Validate top-level wearable noise/dropout/anomaly scalars."""
    obs_sigma = wm.get("observation_noise_sigma", 0.5)
    if isinstance(obs_sigma, (int, float)) and obs_sigma < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"wearable_monitoring.observation_noise_sigma = {obs_sigma} is negative")

    dropout = wm.get("sync_dropout_prob", 0.02)
    if isinstance(dropout, (int, float)) and (dropout < 0 or dropout > 1):
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"wearable_monitoring.sync_dropout_prob = {dropout} outside [0,1]")

    z_thresh = wm.get("anomaly_z_threshold", 2.0)
    if isinstance(z_thresh, (int, float)) and z_thresh <= 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"wearable_monitoring.anomaly_z_threshold = {z_thresh} must be positive")


def _check_wearable_anomaly_detection(
    wm: dict[str, Any],
    report: Report,
) -> None:
    """Validate the wearable_monitoring.anomaly_detection sub-block."""
    z_thresh = wm.get("anomaly_z_threshold", 2.0)
    ad_cfg = wm.get("anomaly_detection")
    if ad_cfg and ad_cfg.get("enabled", True):
        ad_z = ad_cfg.get("anomaly_z_threshold", z_thresh)
        if isinstance(ad_z, (int, float)) and ad_z <= 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"wearable_monitoring.anomaly_detection.anomaly_z_threshold "
                         f"= {ad_z} must be positive")
        _check_anomaly_fraction_keys(ad_cfg, report)
        inf_thresh = ad_cfg.get("infection_score_threshold", 1.5)
        if isinstance(inf_thresh, (int, float)) and inf_thresh <= 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"wearable_monitoring.anomaly_detection.infection_score_threshold "
                         f"= {inf_thresh} must be positive")
        weights = ad_cfg.get("channel_infection_weights", {})
        if isinstance(weights, dict):
            _check_anomaly_channel_weights(weights, report)


def _check_anomaly_fraction_keys(
    ad_cfg: dict[str, Any],
    report: Report,
) -> None:
    """Validate the [0,1]-bounded anomaly_detection keys."""
    for key in ("fleet_anomaly_floor", "fleet_anomaly_downweight",
                "confounder_match_threshold"):
        val = ad_cfg.get(key)
        if val is not None and isinstance(val, (int, float)):
            if val < 0 or val > 1:
                report.error(_CONFIG_YAML, "MATH_BOUND",
                             f"wearable_monitoring.anomaly_detection.{key} "
                             f"= {val} outside [0,1]")


def _check_anomaly_channel_weights(
    weights: dict[str, Any],
    report: Report,
) -> None:
    """Validate anomaly_detection.channel_infection_weights values."""
    for ch, w in weights.items():
        if isinstance(w, (int, float)) and (w < 0 or w > 1):
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"wearable_monitoring.anomaly_detection."
                         f"channel_infection_weights.{ch} = {w} outside [0,1]")


def _check_crew_screening_interval(cfg: dict[str, Any], report: Report) -> None:
    crew_screen = _config_value_with_retired_alias(
        cfg.get("syndromic", {}),
        "crew_screening_interval_hours",
        "crew_screening_interval_epochs",
    )
    if crew_screen is None or not isinstance(crew_screen, (int, float)):
        return
    if crew_screen >= 1:
        return
    report.error(
        _CONFIG_YAML, "MATH_BOUND",
        f"syndromic.crew_screening_interval_hours = {crew_screen} "
        f"must be null or >= 1",
    )


def _check_modality_params(cfg: dict[str, Any], report: Report) -> None:
    """Validate probability/scalar parameters for syndromic, RDT, PCR, sequencing."""
    _prob_fields = [
        ("syndromic", "sick_call_probability"),
        ("syndromic", "background_noise_rate"),
        ("clinical_rdt", "base_sensitivity"),
        ("clinical_rdt", "specificity"),
    ]
    for section, key in _prob_fields:
        val = cfg.get(section, {}).get(key)
        if val is not None and isinstance(val, (int, float)):
            if val < 0 or val > 1:
                report.error(_CONFIG_YAML, "MATH_BOUND",
                             f"{section}.{key} = {val} outside [0,1]")

    _non_neg_fields = [
        ("syndromic", "cadence"),
        ("syndromic", "activation_delay_hours"),
        ("syndromic", "detection_delay_hours"),
        ("diagnostic_cascade", "activation_delay_hours"),
        ("clinical_rdt", "cadence"),
        ("targeted_pcr", "cadence"),
        ("targeted_pcr", "extraction_efficiency"),
        ("targeted_pcr", "lod_ct_threshold"),
        ("sequencing", "cadence"),
        ("sequencing", "read_depth"),
        ("wastewater_sequencing", "read_depth"),
        ("wastewater_sequencing", "dirichlet_concentration"),
    ]
    for section, key in _non_neg_fields:
        val = cfg.get(section, {}).get(key)
        if val is not None and isinstance(val, (int, float)) and val < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"{section}.{key} = {val} is negative")

    _check_crew_screening_interval(cfg, report)
    _check_clinical_rdt_stoplight_bounds(cfg, report)


def _check_wastewater_surveillance(cfg: dict[str, Any], report: Report) -> None:
    """Validate the sentinel wastewater sampling policy against its own dataclass.

    The dataclass is the single source of truth for what a runnable operating
    point is, so the config check asks it rather than re-deriving the bounds and
    drifting from the simulator.
    """
    block = cfg.get("wastewater_surveillance")
    if not isinstance(block, dict):
        return
    from picard_framework.analysis.sentinel.wastewater_ops import WastewaterOpsConfig

    try:
        WastewaterOpsConfig.from_mapping(block)
    except (TypeError, ValueError) as exc:
        report.error(_CONFIG_YAML, "MATH_BOUND", f"wastewater_surveillance: {exc}")


def _check_clinical_diagnostics(cfg: dict[str, Any], report: Report) -> None:
    """Validate clinical test autocorrelation matrix."""
    block = cfg.get("clinical_diagnostics", {})
    if not block:
        return
    raw = block.get("autocorrelation_matrix")
    if raw is None:
        return
    try:
        from crusher_labs.clinical_correlation import (
            CLINICAL_TEST_KEYS,
            parse_autocorrelation_matrix,
            validate_autocorrelation_matrix,
        )

        matrix = parse_autocorrelation_matrix(raw, test_order=CLINICAL_TEST_KEYS)
        validate_autocorrelation_matrix(matrix)
        if matrix.shape[0] != len(CLINICAL_TEST_KEYS):
            report.error(
                _CONFIG_YAML,
                "SCHEMA",
                "clinical_diagnostics.autocorrelation_matrix size must match test_order",
            )
        for i in range(matrix.shape[0]):
            for j in range(matrix.shape[1]):
                val = float(matrix[i, j])
                if val < -1.0 or val > 1.0:
                    report.error(
                        _CONFIG_YAML,
                        "MATH_BOUND",
                        f"clinical_diagnostics.autocorrelation_matrix[{i}][{j}] "
                        f"= {val} outside [-1,1]",
                    )
    except ValueError as exc:
        report.error(_CONFIG_YAML, "SCHEMA", str(exc))


def _check_hvac_filter_merv_band(
    eff: float,
    filter_type_raw: str,
    report: Report,
) -> None:
    """Enforce numeric MERV-8 [0.0, 0.30] and MERV-13 [0.90, 0.99] bands (ADV-057)."""
    ft_norm = filter_type_raw.strip().lower()
    if ft_norm == "unlabelled":
        report.warn(
            _CONFIG_YAML,
            "HVAC_PROVENANCE",
            f"hvac.filter_efficiency = {eff} carries filter_type='unlabelled'; "
            "declare pre-2020 MERV-8 [0.0, 0.30] or post-2020 MERV-13 [0.90, 0.99]",
        )
        return
    if _MERV_8_RE.search(filter_type_raw):
        lo, hi = _MERV_8_EFFICIENCY_BAND
        if not (lo <= eff <= hi):
            report.error(
                _CONFIG_YAML,
                "HVAC_PROVENANCE",
                f"hvac.filter_efficiency = {eff} outside MERV-8 band "
                f"[{lo:.2f}, {hi:.2f}] for filter_type='{filter_type_raw}'",
            )
        return
    if _MERV_13_RE.search(filter_type_raw):
        lo, hi = _MERV_13_EFFICIENCY_BAND
        if not (lo <= eff <= hi):
            report.error(
                _CONFIG_YAML,
                "HVAC_PROVENANCE",
                f"hvac.filter_efficiency = {eff} outside MERV-13 band "
                f"[{lo:.2f}, {hi:.2f}] for filter_type='{filter_type_raw}'",
            )


def _check_hvac_params(cfg: dict[str, Any], report: Report) -> None:
    """Validate HVAC filter efficiency, numeric MERV band, and decay rate."""
    hvac = cfg.get("hvac", {})
    eff = hvac.get("filter_efficiency")
    if eff is not None and isinstance(eff, (int, float)) and not isinstance(eff, bool):
        if eff < 0 or eff > 1:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"hvac.filter_efficiency = {eff} outside [0,1]")
        else:
            _check_hvac_filter_merv_band(
                float(eff), str(hvac.get("filter_type", "")), report,
            )
    decay = hvac.get("natural_decay_rate")
    if decay is not None and isinstance(decay, (int, float)) and decay < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"hvac.natural_decay_rate = {decay} is negative")


def _check_emod_progression(cfg: dict[str, Any], report: Report) -> None:
    """Validate EMOD progression phases and durations."""
    emod = cfg.get("emod_progression", {})
    incub = _config_value_with_retired_alias(
        emod, "incubation_days", "incubation_epochs",
    )
    if incub is not None and isinstance(incub, (int, float)) and incub < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"emod_progression.incubation_days = {incub} is negative")

    phases_raw = emod.get("shedding_phases", [])
    durations = _config_value_with_retired_alias(
        emod, "phase_durations_days", "phase_durations", [],
    )

    for i, p in enumerate(phases_raw):
        try:
            EmodPhase.model_validate(p)
        except Exception as e:
            report.error(_CONFIG_YAML, "SCHEMA",
                         f"emod_progression.shedding_phases[{i}]: {e}")

    if phases_raw and durations:
        if len(phases_raw) != len(durations):
            report.error(_CONFIG_YAML, "LOGIC_MISMATCH",
                         f"emod_progression has {len(phases_raw)} shedding_phases "
                         f"but {len(durations)} phase_durations_days — counts must match")
        for i, d in enumerate(durations):
            if isinstance(d, (int, float)) and d <= 0:
                report.error(_CONFIG_YAML, "MATH_BOUND",
                             f"emod_progression.phase_durations_days[{i}] = {d} must be positive")


def _is_valid_fwer_alpha(val: Any) -> bool:
    return (
        val is not None
        and not isinstance(val, bool)
        and isinstance(val, (int, float))
        and math.isfinite(float(val))
        and 0.0 < float(val) < 1.0
    )


def _is_positive_finite(val: Any) -> bool:
    return (
        val is not None
        and not isinstance(val, bool)
        and isinstance(val, (int, float))
        and math.isfinite(float(val))
        and float(val) > 0.0
    )


def _is_positive_int(val: Any) -> bool:
    return val is not None and not isinstance(val, bool) and isinstance(val, int) and val >= 1



def _resolve_validated_rdt_count(
    block: dict[str, Any],
    key: str,
    default: int,
) -> int | None:
    """Return resolved positive count if omitted or valid, else ``None``."""
    if key not in block:
        return int(default)
    val = block[key]
    return int(val) if _is_positive_int(val) else None


def _check_rdt_count_ordering(
    block: dict[str, Any],
    prefix: str,
    report: Report,
) -> bool:
    """Verify resolved RED floor >= AMBER floor after defaults/merge."""
    from crusher_labs.stoplight import (
        DEFAULT_RDT_AMBER_POSITIVE_COUNT,
        DEFAULT_RDT_RED_POSITIVE_COUNT,
    )

    amber_c = _resolve_validated_rdt_count(
        block, "amber_positive_count", DEFAULT_RDT_AMBER_POSITIVE_COUNT,
    )
    red_c = _resolve_validated_rdt_count(
        block, "red_positive_count", DEFAULT_RDT_RED_POSITIVE_COUNT,
    )
    if amber_c is not None and red_c is not None and red_c < amber_c:
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"{prefix}.red_positive_count ({red_c}) < amber_positive_count ({amber_c})",
        )
        return False
    return True


def _validate_rdt_stoplight_block(
    block: dict[str, Any],
    prefix: str,
    report: Report,
) -> None:
    """Validate FWER and cluster-count bounds on one RDT stoplight mapping."""
    for key in ("amber_noise_fwer", "red_noise_fwer"):
        if key in block and not _is_valid_fwer_alpha(block[key]):
            report.error(_CONFIG_YAML, "MATH_BOUND", f"{prefix}.{key} = {block[key]} must be in (0, 1)")
    if "voyage_fwer_hours" in block and not _is_positive_finite(block["voyage_fwer_hours"]):
        report.error(
            _CONFIG_YAML, "MATH_BOUND",
            f"{prefix}.voyage_fwer_hours = {block['voyage_fwer_hours']} must be positive",
        )
    for key in ("voyage_fwer_epochs", "amber_positive_count", "red_positive_count"):
        if key in block and not _is_positive_int(block[key]):
            report.error(
                _CONFIG_YAML, "MATH_BOUND",
                f"{prefix}.{key} = {block[key]} must be a positive integer",
            )


def _check_clinical_rdt_stoplight_bounds(cfg: dict[str, Any], report: Report) -> None:
    """Validate clinical_rdt.stoplight FWER calibration bounds (ADV-088)."""
    base_block: dict[str, Any] = {}
    base_order_ok = True
    rdt_cfg = cfg.get("clinical_rdt")
    if isinstance(rdt_cfg, dict) and "stoplight" in rdt_cfg:
        block = rdt_cfg.get("stoplight")
        if isinstance(block, dict):
            base_block = block
            _validate_rdt_stoplight_block(block, "clinical_rdt.stoplight", report)
            base_order_ok = _check_rdt_count_ordering(block, "clinical_rdt.stoplight", report)
        else:
            report.error(_CONFIG_YAML, "MATH_BOUND", "clinical_rdt.stoplight must be a mapping")
    esc_modes = (cfg.get("escalation") or {}).get("detection_modes")
    if isinstance(esc_modes, dict) and "clinical_rdt" in esc_modes:
        esc_rdt = esc_modes.get("clinical_rdt")
        if isinstance(esc_rdt, dict):
            _validate_rdt_stoplight_block(
                esc_rdt, "escalation.detection_modes.clinical_rdt", report,
            )
            esc_touches_counts = (
                "amber_positive_count" in esc_rdt or "red_positive_count" in esc_rdt
            )
            if esc_touches_counts or base_order_ok:
                merged = dict(base_block)
                merged.update(esc_rdt)
                _check_rdt_count_ordering(
                    merged, "escalation.detection_modes.clinical_rdt", report,
                )
        else:
            report.error(
                _CONFIG_YAML, "MATH_BOUND",
                "escalation.detection_modes.clinical_rdt must be a mapping",
            )

def _check_escalation_fwer_bounds(
    esc: dict[str, Any],
    report: Report,
) -> None:
    """Validate exact Poisson voyage-FWER stoplight parameters (ADV-076)."""
    raw_modes = esc.get("detection_modes")
    syn_mode = (raw_modes.get("syndromic") if isinstance(raw_modes, dict) else None) or {}
    fwer_checks = (
        ("escalation.alert_noise_fwer", esc, "alert_noise_fwer"),
        ("escalation.detection_modes.syndromic.amber_noise_fwer", syn_mode, "amber_noise_fwer"),
        ("escalation.detection_modes.syndromic.red_noise_fwer", syn_mode, "red_noise_fwer"),
    )
    for label, mapping, key in fwer_checks:
        if key in mapping and not _is_valid_fwer_alpha(mapping[key]):
            report.error(_CONFIG_YAML, "MATH_BOUND", f"{label} = {mapping[key]} must be in (0, 1)")
    for label, mapping, key in (
        ("escalation.voyage_fwer_hours", esc, "voyage_fwer_hours"),
        ("escalation.detection_modes.syndromic.voyage_fwer_hours", syn_mode, "voyage_fwer_hours"),
    ):
        if key in mapping and not _is_positive_finite(mapping[key]):
            report.error(_CONFIG_YAML, "MATH_BOUND", f"{label} = {mapping[key]} must be positive")
    for label, mapping, key in (
        ("escalation.voyage_fwer_epochs", esc, "voyage_fwer_epochs"),
        ("escalation.detection_modes.syndromic.voyage_fwer_epochs", syn_mode, "voyage_fwer_epochs"),
    ):
        if key in mapping and not _is_positive_int(mapping[key]):
            report.error(_CONFIG_YAML, "MATH_BOUND", f"{label} = {mapping[key]} must be a positive integer")


def _check_escalation_params(cfg: dict[str, Any], report: Report) -> None:
    """Validate escalation thresholds, FWER bounds, and decision latency."""
    esc = cfg.get("escalation", {})
    _check_escalation_scalar_bounds(esc, report)
    _check_escalation_fwer_bounds(esc, report)
    _check_escalation_lockdown_and_ct(esc, report)
    _check_escalation_latency(esc, report)
    _check_escalation_respiratory_overrides(esc, report)


def _check_escalation_scalar_bounds(
    esc: dict[str, Any],
    report: Report,
) -> None:
    """Validate escalation threshold/rate scalar bounds."""
    for key in (
        "syndromic_suspect_threshold",
        "alert_sick_call_threshold",
    ):
        val = esc.get(key)
        if val is not None and isinstance(val, (int, float)) and val < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"escalation.{key} = {val} is negative")
    for key in ("suspect_attack_rate", "confirm_attack_rate"):
        val = esc.get(key)
        if val is not None and isinstance(val, (int, float)) and (val < 0 or val > 1):
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"escalation.{key} = {val} outside [0,1]")


def _check_escalation_lockdown_and_ct(
    esc: dict[str, Any],
    report: Report,
) -> None:
    """Validate lockdown_attack_rate and pcr_confirm_ct_threshold."""
    lockdown = esc.get("lockdown_attack_rate")
    if lockdown is not None and lockdown != "never":
        if isinstance(lockdown, (int, float)) and (lockdown < 0 or lockdown > 1):
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"escalation.lockdown_attack_rate = {lockdown} outside [0,1]")
    pct = esc.get("pcr_confirm_ct_threshold")
    if pct is not None and isinstance(pct, (int, float)) and pct <= 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"escalation.pcr_confirm_ct_threshold = {pct} must be positive")


def _check_escalation_latency(
    esc: dict[str, Any],
    report: Report,
) -> None:
    """Validate escalation.decision_latency delay fields."""
    latency = esc.get("decision_latency") or {}
    for key in (
        "alert_delay_epochs",
        "suspected_delay_epochs",
        "confirmed_delay_epochs",
        "lockdown_delay_epochs",
    ):
        val = latency.get(key)
        if val is not None and isinstance(val, (int, float)) and val < 0:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"escalation.decision_latency.{key} = {val} is negative")


def _check_escalation_respiratory_overrides(
    esc: dict[str, Any],
    report: Report,
) -> None:
    """Validate escalation.respiratory_overrides fields."""
    resp = esc.get("respiratory_overrides") or {}
    ac = resp.get("alert_confirmed_cases")
    if ac is not None and isinstance(ac, (int, float)) and ac < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"escalation.respiratory_overrides.alert_confirmed_cases "
                     f"= {ac} is negative")
    sar = resp.get("suspect_attack_rate")
    if sar is not None and isinstance(sar, (int, float)) and (sar < 0 or sar > 1):
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"escalation.respiratory_overrides.suspect_attack_rate "
                     f"= {sar} outside [0,1]")


def _check_fred_behavior(cfg: dict[str, Any], report: Report) -> None:
    """Validate FRED behavioral compliance parameters."""
    fred = cfg.get("fred_behavior", {})
    qc = fred.get("quarantine_compliance")
    if qc is not None and isinstance(qc, (int, float)) and (qc < 0 or qc > 1):
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"fred_behavior.quarantine_compliance = {qc} outside [0,1]")
    for retired_key in ("compliance_delay_hours", "compliance_delay_epochs"):
        if retired_key in fred:
            report.error(
                _CONFIG_YAML,
                "RETIRED_CONFIG",
                f"fred_behavior.{retired_key} is retired (see git tag pre-legacy-toggle-cleanup)",
            )
    rf = fred.get("reluctant_fraction")
    if rf is not None and isinstance(rf, (int, float)) and (rf < 0 or rf > 1):
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"fred_behavior.reluctant_fraction = {rf} outside [0,1]")
    rd = _config_value_with_retired_alias(
        fred, "reluctant_delay_hours", "reluctant_delay_epochs",
    )
    if rd is not None and isinstance(rd, (int, float)) and rd < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"fred_behavior.reluctant_delay_hours = {rd} is negative")
    de = _config_value_with_retired_alias(
        fred, "defiant_escalation_hours", "defiant_escalation_epochs",
    )
    if de is not None and isinstance(de, (int, float)) and de < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"fred_behavior.defiant_escalation_hours = {de} is negative")
    _check_fred_compliance_by_class(fred, report)
    _check_fred_healthy_noise(fred, report)


def _check_fred_compliance_by_class(
    fred: dict[str, Any],
    report: Report,
) -> None:
    """Validate fred_behavior.compliance_by_class values."""
    for key, val in (fred.get("compliance_by_class") or {}).items():
        if isinstance(val, (int, float)) and (val < 0 or val > 1):
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"fred_behavior.compliance_by_class[{key}] = {val} "
                         f"outside [0,1]")


def _check_fred_healthy_noise(
    fred: dict[str, Any],
    report: Report,
) -> None:
    """Validate fred_behavior.healthy_noise_categories probabilities."""
    for i, cat in enumerate(fred.get("healthy_noise_categories", [])):
        prob = cat.get("probability")
        if prob is not None and isinstance(prob, (int, float)):
            if prob < 0 or prob > 1:
                report.error(_CONFIG_YAML, "MATH_BOUND",
                             f"fred_behavior.healthy_noise_categories[{i}].probability "
                             f"= {prob} outside [0,1]")


def _check_multi_pathogen_params(cfg: dict[str, Any], report: Report) -> None:
    """Validate multi-pathogen config parameters."""
    mp = cfg.get("multi_pathogen", {})
    imm_frac = mp.get("immunocompromised_fraction")
    if imm_frac is not None and isinstance(imm_frac, (int, float)):
        if imm_frac < 0 or imm_frac > 1:
            report.error(_CONFIG_YAML, "MATH_BOUND",
                         f"multi_pathogen.immunocompromised_fraction = {imm_frac} "
                         f"outside [0,1]")
        elif not (_IMM_FRACTION_LOW <= imm_frac <= _IMM_FRACTION_HIGH):
            report.warn(_CONFIG_YAML, "PROVENANCE",
                        f"multi_pathogen.immunocompromised_fraction = {imm_frac} "
                        f"outside the sourced interval "
                        f"[{_IMM_FRACTION_LOW}, {_IMM_FRACTION_HIGH}] "
                        f"(Harpaz 2016, Martinson 2024, Lopez-Gigosos 2020); see "
                        f"docs/parameter_provenance_register.md")
    if "immunocompromised_multiplier" in mp:
        report.warn(_CONFIG_YAML, "PROVENANCE",
                    "multi_pathogen.immunocompromised_multiplier is set but "
                    "refuted and ignored: it was a susceptibility multiplier on "
                    "acquisition, the one quantity no source measures. "
                    "Immunocompromise acts on shedding duration through the "
                    "pathogen profile's chronic_shedder_fraction and "
                    "chronic_shedding_duration_days; see "
                    "docs/parameter_provenance_register.md")


def _check_chronic_disease(cfg: dict[str, Any], report: Report) -> None:
    """Validate chronic disease config block and JSON file."""
    cd = cfg.get("chronic_disease", {})
    if not cd.get("enabled", False):
        return

    config_path = cd.get("config_path", "")
    if not config_path:
        report.warn(_CONFIG_YAML, "CONFIG",
                     "chronic_disease.enabled but no config_path specified")
        return

    full_path = os.path.join(_REPO_ROOT, config_path)
    if not os.path.isfile(full_path):
        report.error(_CONFIG_YAML, "FILE",
                      f"chronic_disease.config_path '{config_path}' not found")
        return

    try:
        with open(full_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        report.error(config_path, "FILE", f"Cannot parse: {exc}")
        return

    diseases = data.get("diseases", [])
    if not diseases:
        report.warn(config_path, "CONFIG", "No diseases defined")
        return

    for i, d in enumerate(diseases):
        _check_chronic_disease_entry(d, i, config_path, report)

    max_comorbid = cd.get("max_comorbid")
    if max_comorbid is not None and isinstance(max_comorbid, int) and max_comorbid < 1:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                      f"chronic_disease.max_comorbid = {max_comorbid} must be >= 1")


def _check_chronic_disease_entry(
    d: dict[str, Any],
    i: int,
    config_path: str,
    report: Report,
) -> None:
    """Check one diseases[] entry of the chronic disease file."""
    did = d.get("disease_id", "")
    if not did:
        report.error(config_path, "SCHEMA",
                      f"diseases[{i}] missing disease_id")
        return

    prev_map = d.get("prevalence_by_class", {})
    for cls_name, prev in prev_map.items():
        if isinstance(prev, (int, float)) and (prev < 0 or prev > 1):
            report.error(config_path, "MATH_BOUND",
                          f"{did}.prevalence_by_class.{cls_name} = {prev} "
                          f"outside [0,1]")

    pmods = d.get("pathogen_modifiers", {})
    for pid, mods in pmods.items():
        _check_chronic_pathogen_modifier(did, pid, mods, config_path, report)

    wscale = d.get("wearable_infection_response_scale")
    if wscale is not None and isinstance(wscale, (int, float)) and wscale < 0:
        report.error(config_path, "MATH_BOUND",
                      f"{did}.wearable_infection_response_scale = {wscale} "
                      f"is negative")


def _check_chronic_pathogen_modifier(
    did: str,
    pid: str,
    mods: dict[str, Any],
    config_path: str,
    report: Report,
) -> None:
    """Check one pathogen_modifiers entry of a chronic disease."""
    susc = mods.get("susceptibility_multiplier")
    if susc is not None and isinstance(susc, (int, float)) and susc < 0:
        report.error(config_path, "MATH_BOUND",
                      f"{did}.pathogen_modifiers.{pid}."
                      f"susceptibility_multiplier = {susc} is negative")
    sev = mods.get("severity_multiplier")
    if sev is not None and isinstance(sev, (int, float)) and sev < 0:
        report.error(config_path, "MATH_BOUND",
                      f"{did}.pathogen_modifiers.{pid}."
                      f"severity_multiplier = {sev} is negative")
    rec = mods.get("recovery_day_extension")
    if rec is not None and isinstance(rec, (int, float)) and rec < 0:
        report.error(config_path, "MATH_BOUND",
                      f"{did}.pathogen_modifiers.{pid}."
                      f"recovery_day_extension = {rec} is negative")
    boost = mods.get("illness_probability_boost")
    if boost is not None and isinstance(boost, (int, float)):
        if boost < 0 or boost > 1:
            report.error(config_path, "MATH_BOUND",
                          f"{did}.pathogen_modifiers.{pid}."
                          f"illness_probability_boost = {boost} "
                          f"outside [0,1]")


def _check_microflora_params(
    cfg: dict[str, Any],
    report: Report,
    zone_ids: set[str] | None = None,
) -> None:
    """Validate microflora config and cross-reference graywater zones."""
    mf = cfg.get("microflora", {})
    shed = mf.get("disrupted_shed_mass")
    if shed is not None and isinstance(shed, (int, float)) and shed < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"microflora.disrupted_shed_mass = {shed} is negative")
    scale = mf.get("clr_shift_scale")
    if scale is not None and isinstance(scale, (int, float)) and scale < 0:
        report.error(_CONFIG_YAML, "MATH_BOUND",
                     f"microflora.clr_shift_scale = {scale} is negative")

    if zone_ids:
        _check_microflora_graywater(mf, zone_ids, report)


def _check_microflora_graywater(
    mf: dict[str, Any],
    zone_ids: set[str],
    report: Report,
) -> None:
    """Validate the microflora graywater_zones override (legacy alias ok)."""
    explicit = mf.get("graywater_zones")
    legacy_explicit = mf.get("greywater_zones")
    if legacy_explicit is not None:
        if explicit:
            report.warn(_CONFIG_YAML, "SCHEMA",
                        "microflora declares both graywater_zones and "
                        "deprecated alias greywater_zones; "
                        "graywater_zones wins")
        else:
            report.warn(_CONFIG_YAML, "SCHEMA",
                        "microflora.greywater_zones is a deprecated "
                        "spelling; rename to graywater_zones")
            explicit = legacy_explicit
    if explicit:
        for gz in explicit:
            if gz not in zone_ids:
                report.warn(_CONFIG_YAML, "GRAPH_REF",
                            f"microflora.graywater_zones override references '{gz}' "
                            f"not found in spatial_layout zones")


# ── Path resolution (orchestrator-aligned) ───────────────────────────────

def paths_from_run_config(repo_root: str, config_yaml: str | None = None) -> dict[str, Any]:
    """Resolve platform + pathogen paths from crusher_labs/config.yaml.

    Returns a dict with ``config_dir``, ``platform_dir``, ``pathogen_file``,
    and ``cfg`` (the raw parsed config dict for downstream validation).
    """
    if config_yaml is None:
        config_yaml = os.path.join(repo_root, "crusher_labs", _CONFIG_YAML)
    sys.path.insert(0, repo_root)
    from crusher_labs import load_config
    cfg = load_config(config_yaml)
    layout_rel = cfg.get("ship_graph", {}).get(
        "spatial_layout", asset_defaults.DEFAULT_SPATIAL_LAYOUT)
    platform_dir = os.path.dirname(os.path.join(repo_root, layout_rel))
    profiles_rel = cfg.get("multi_pathogen", {}).get(
        "profiles_path", asset_defaults.DEFAULT_PATHOGEN_PROFILES)
    return {
        "config_dir": os.path.join(repo_root, asset_defaults.CONFIG_DIR),
        "platform_dir": platform_dir,
        "pathogen_file": os.path.join(repo_root, profiles_rel),
        "cfg": cfg,
    }

# ── Main ─────────────────────────────────────────────────────────────────

def run_checks(
    config_dir: str,
    platform_dir: str,
    pathogen_dir: str | None = None,
    *,
    pathogen_file: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> Report:
    """Run all sanity checks.

    Uses pathogen_file or {pathogen_dir}/active_profiles.json.
    When *cfg* is provided (the parsed config.yaml dict), also validates
    config.yaml values: bounds, fractions, cross-references.
    """
    if pathogen_file is None:
        base = pathogen_dir or os.path.join(config_dir, "..", "pathogens")
        pathogen_file = os.path.join(base, _ACTIVE_PROFILES_JSON)
    pathogen_label = os.path.basename(pathogen_file)
    report = Report()

    print(f"\n{_CYAN}{_BOLD}  CRUSHER LABS SANITY CHECKER{_RESET}")
    print(f"  {'─' * 50}")
    print(f"  Config dir:     {config_dir}")
    print(f"  Platform dir:   {platform_dir}")
    print(f"  Pathogen file:  {pathogen_file}")
    print(f"  {'─' * 50}\n")

    inputs = _load_and_parse_inputs(
        config_dir, platform_dir, pathogen_file, pathogen_label, report,
    )
    if inputs is None:
        return report

    # Run checks
    _run_check_phase(
        report,
        "mathematical bound checks",
        "All bounds valid",
        lambda: _check_bounds_phase(inputs, report),
        fail_color=_RED,
    )
    _run_check_phase(
        report,
        "graph referential integrity checks",
        "All references resolved",
        lambda: _check_graph_integrity(
            inputs.layout, inputs.airflow, inputs.protocols, report,
        ),
        fail_color=_RED,
    )
    _run_check_phase(
        report,
        "zone geometry checks",
        "All zone geometry consistent",
        lambda: _check_zone_geometry(inputs.layout, report),
    )
    vessel_class, superseded = _load_manifest_flags(platform_dir)
    _run_check_phase(
        report,
        "SOLAS II-2 / VSP §7.3.1 maritime topology checks",
        "HVAC exhaust and sanitary topology compliant",
        lambda: _check_maritime_topology(
            inputs.layout, inputs.airflow, vessel_class, report, superseded=superseded,
        ),
        fail_color=_RED,
    )
    _run_check_phase(
        report,
        "logical contradiction checks",
        "No contradictions detected",
        lambda: _check_logical_contradictions(
            inputs.protocols,
            inputs.resource_costs,
            inputs.pathogens,
            report,
            require_explicit_respiratory_multipliers=(
                pathogen_label == _ACTIVE_PROFILES_JSON
            ),
            pathogen_label=pathogen_label,
        ),
    )
    _run_check_phase(
        report,
        "incubation distribution checks",
        "Incubation distributions valid",
        lambda: _check_incubation_models(inputs.pathogens, report),
    )
    _run_check_phase(
        report,
        "illness-duration checks",
        "Illness-duration blocks valid",
        lambda: _check_illness_duration_models(inputs.pathogens, report),
    )
    _run_check_phase(
        report,
        "symptomatic-stream checks",
        "Symptomatic-stream blocks valid",
        lambda: _check_boarding_stream_phase(inputs.pathogens, report),
    )
    _run_check_phase(
        report,
        "strain evolution checks",
        "Strain parameters valid",
        lambda: _check_strain_evolution(inputs.pathogens, report),
    )

    if cfg is not None:
        _run_config_yaml_phase(cfg, inputs.layout, report)

    return report


@dataclass
class _LoadedInputs:
    """Parsed config models plus the raw pathogen profile data."""

    layout: SpatialLayout | None
    airflow: AirFlowPaths | None
    protocols: ProtocolsConfig | None
    pathogens: PathogensFile | None
    resource_costs: ResourceCosts | None
    pathogen_data: dict[str, Any] | None


def _load_and_parse_inputs(
    config_dir: str,
    platform_dir: str,
    pathogen_file: str,
    pathogen_label: str,
    report: Report,
) -> _LoadedInputs | None:
    """Load and pydantic-parse all config files; None when nothing was found."""
    # Load files (fail closed when any required configuration file is missing or malformed)
    file_specs = (
        (_SPATIAL_LAYOUT_JSON, os.path.join(platform_dir, _SPATIAL_LAYOUT_JSON)),
        (_AIR_FLOW_PATHS_JSON, os.path.join(platform_dir, _AIR_FLOW_PATHS_JSON)),
        (_PROTOCOLS_JSON, os.path.join(config_dir, _PROTOCOLS_JSON)),
        (pathogen_label, pathogen_file),
        (_RESOURCE_COSTS_JSON, os.path.join(config_dir, _RESOURCE_COSTS_JSON)),
    )
    loaded: dict[str, dict[str, Any] | None] = {}
    for fname, fpath in file_specs:
        data, existed = _load_required_json(fpath, report=report, label=fname)
        loaded[fname] = data
        if data is not None:
            icon = f"{_GREEN}OK{_RESET}"
        elif existed:
            icon = f"{_RED}INVALID{_RESET}"
        else:
            icon = f"{_RED}MISSING{_RESET}"
            report.error(fname, "FILE", f"Required configuration file not found: {fpath}")
        print(f"  [{icon}] {fname}")
    print()

    spatial_data = loaded[_SPATIAL_LAYOUT_JSON]
    airflow_data = loaded[_AIR_FLOW_PATHS_JSON]
    protocols_data = loaded[_PROTOCOLS_JSON]
    pathogen_data = loaded[pathogen_label]
    resource_data = loaded[_RESOURCE_COSTS_JSON]

    if not any(v is not None for v in loaded.values()):
        return None

    # Parse with pydantic
    print(f"  {_CYAN}Parsing schemas...{_RESET}")
    inputs = _LoadedInputs(
        layout=_parse_model(SpatialLayout, spatial_data, _SPATIAL_LAYOUT_JSON, report),
        airflow=_parse_model(AirFlowPaths, airflow_data, _AIR_FLOW_PATHS_JSON, report),
        protocols=_parse_model(ProtocolsConfig, protocols_data, _PROTOCOLS_JSON, report),
        pathogens=_parse_model(PathogensFile, pathogen_data, pathogen_label, report),
        resource_costs=_parse_model(ResourceCosts, resource_data, _RESOURCE_COSTS_JSON, report),
        pathogen_data=pathogen_data,
    )

    schema_errors = len(report.errors)
    if schema_errors:
        print(f"  {_RED}Schema validation found {schema_errors} error(s){_RESET}")
    else:
        print(f"  {_GREEN}All schemas valid{_RESET}")
    print()
    return inputs


def _check_maritime_topology(
    layout: SpatialLayout | None,
    airflow: AirFlowPaths | None,
    vessel_class: str,
    report: Report,
    *,
    superseded: bool = False,
) -> None:
    """Run SOLAS II-2 HVAC and VSP §7.3.1 sanitary topology checks."""
    if layout is not None:
        check_vsp_sanitary_topology(layout, vessel_class, report)
    if airflow is not None:
        check_solas_hvac_segregation(
            airflow, vessel_class, report, layout=layout, superseded=superseded,
        )


def _check_bounds_phase(inputs: _LoadedInputs, report: Report) -> None:
    """Mathematical bound + emesis-exclusion checks for one phase."""
    _check_mathematical_bounds(inputs.protocols, inputs.pathogens, report)
    _check_emesis_airborne_exclusion(inputs.pathogen_data, report)


def _check_boarding_stream_phase(
    pathogens: PathogensFile | None,
    report: Report,
) -> None:
    """Symptomatic-stream + preboarding-assessment checks for one phase."""
    _check_symptomatic_stream(pathogens, report)
    _check_preboarding_assessment(pathogens, report)


def _run_check_phase(
    report: Report,
    label: str,
    ok_msg: str,
    check: Any,
    *,
    fail_color: str = _YELLOW,
) -> None:
    """Run one check phase and print its added-findings summary."""
    print(f"  {_CYAN}Running {label}...{_RESET}")
    pre = len(report.findings)
    check()
    added = report.findings[pre:]
    if added:
        print(f"  {fail_color}Found {len(added)} issue(s){_RESET}")
    else:
        print(f"  {_GREEN}{ok_msg}{_RESET}")


def _run_config_yaml_phase(
    cfg: dict[str, Any],
    layout: SpatialLayout | None,
    report: Report,
) -> None:
    """Run the config.yaml validation phase and print its error/warning split."""
    zone_ids = {z.id for z in layout.zones} if layout else None
    print(f"\n  {_CYAN}Running config.yaml validation checks...{_RESET}")
    pre = len(report.findings)
    _check_config_yaml(cfg, report, zone_ids, layout)
    added = len(report.findings) - pre
    if added:
        errs = sum(1 for f in report.findings[pre:] if f.severity == Severity.ERROR)
        warns = added - errs
        parts = []
        if errs:
            parts.append(f"{errs} error(s)")
        if warns:
            parts.append(f"{warns} warning(s)")
        color = _RED if errs else _YELLOW
        print(f"  {color}Found {', '.join(parts)}{_RESET}")
    else:
        print(f"  {_GREEN}All config.yaml values valid{_RESET}")


def print_report(report: Report) -> None:
    """Print the final pass/fail report with colour coding."""
    print(f"\n  {'═' * 60}")

    if report.findings:
        for f in report.findings:
            if f.severity == Severity.ERROR:
                icon = f"{_RED}{_BOLD}ERROR{_RESET}"
            else:
                icon = f"{_YELLOW}{_BOLD} WARN{_RESET}"
            print(f"  [{icon}] [{f.rule}] {f.file}")
            print(f"         {f.message}")
        print(f"\n  {'─' * 60}")

    n_err = len(report.errors)
    n_warn = len(report.warnings)

    if report.passed:
        if n_warn:
            print(
                f"\n  {_GREEN}{_BOLD}VALIDATION PASSED{_RESET} "
                f"with {_YELLOW}{n_warn} warning(s){_RESET}\n"
            )
        else:
            print(
                f"\n  {_GREEN}{_BOLD}VALIDATION PASSED{_RESET} — "
                f"all configuration files are structurally sound.\n"
            )
    else:
        print(
            f"\n  {_RED}{_BOLD}VALIDATION FAILED{_RESET} — "
            f"{n_err} error(s), {n_warn} warning(s)\n"
            f"  Fix the errors above before running the orchestrator.\n"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate Crusher Labs configuration files for structural "
                    "and logical correctness.",
    )
    parser.add_argument(
        "--config-dir",
        default=os.path.join(_REPO_ROOT, asset_defaults.CONFIG_DIR),
        help=f"Path to config directory (default: {asset_defaults.CONFIG_DIR}/)",
    )
    parser.add_argument(
        "--platform-dir",
        default=os.path.join(_REPO_ROOT, asset_defaults.platform_dir_rel()),
        help=f"Path to platform directory (default: {asset_defaults.platform_dir_rel()}/)",
    )
    parser.add_argument(
        "--from-config",
        action="store_true",
        help="Use platform and pathogen paths from crusher_labs/config.yaml.",
    )
    parser.add_argument(
        "--config-yaml",
        default=os.path.join(_REPO_ROOT, "crusher_labs", _CONFIG_YAML),
    )
    parser.add_argument(
        "--pathogen-dir",
        default=os.path.join(_REPO_ROOT, asset_defaults.PATHOGENS_DIR),
        help="Directory for active_profiles.json when --pathogen-file omitted",
    )
    parser.add_argument(
        "--pathogen-file",
        default=None,
        help="Pathogen profiles JSON (multi_pathogen.profiles_path)",
    )
    args = parser.parse_args()
    if args.from_config:
        try:
            r = paths_from_run_config(_REPO_ROOT, args.config_yaml)
        except Exception as exc:
            report = Report()
            report.error(args.config_yaml, "CONFIG", f"Failed to load run config: {exc}")
            print_report(report)
            sys.exit(1)
        print(f"  Paths from {args.config_yaml}\n")
        report = run_checks(
            r["config_dir"], r["platform_dir"],
            pathogen_file=r["pathogen_file"], cfg=r["cfg"],
        )
    else:
        pf = args.pathogen_file or os.path.join(args.pathogen_dir, _ACTIVE_PROFILES_JSON)
        report = run_checks(args.config_dir, args.platform_dir, pathogen_file=pf)
    print_report(report)

    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
