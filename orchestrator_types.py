"""
orchestrator_types.py – Shared types, constants, and dataclasses
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Defines the simulation state container, instrument bundles,
protocol context, and shared constants used across all
orchestrator modules.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from crusher_labs.clinical_correlation import ClinicalTestCorrelation
from crusher_labs.cost_ledger import CostLedger
from crusher_labs.lab_notebook import ArtificialLabNotebook
from crusher_labs.observation_core import (
    ClinicalMicrobiology,
    ClinicalQPCR,
    ClinicalRapidDiagnostic,
    ContinuousAirSniffer,
    LongReadVerificationSequencing,
    TargetedSurfaceSwab,
    WastewaterHoldingTankAssay,
    WastewaterSequencingGrid,
)
from crusher_labs.protocol_engine import ProtocolEngine
from engines.sim_clock import SimClock

# ── Trigger status constants ─────────────────────────────────────────────
# Five-level escalation (Campaign v5 / outbreak response architecture):
#   0 BASELINE → 1 ALERT → 2 SUSPECTED → 3 CONFIRMED → 4 LOCKDOWN
STATUS_BASELINE = "BASELINE"
STATUS_ALERT = "ALERT"
STATUS_SUSPECTED = "SUSPECTED"
STATUS_CONFIRMED = "CONFIRMED"
STATUS_LOCKDOWN = "LOCKDOWN"

STATUS_RANK: dict[str, int] = {
    STATUS_BASELINE: 0,
    STATUS_ALERT: 1,
    STATUS_SUSPECTED: 2,
    STATUS_CONFIRMED: 3,
    STATUS_LOCKDOWN: 4,
}

# Compliance class labels (bimodal mixture; assigned at first quarantine order)
COMPLIANCE_CLASS_COMPLIANT = "compliant"
COMPLIANCE_CLASS_RELUCTANT = "reluctant"
COMPLIANCE_CLASS_DEFIANT = "defiant"

# ── Agent orthogonal status axes (telemetry_buffer.agent_axes) ───────────
from telemetry_buffer.agent_axes import (  # noqa: E402,F401
    COMPLIANCE_COMPLIANT,
    COMPLIANCE_ISOLATED,
    COMPLIANCE_NON_COMPLIANT,
    COMPLIANCE_QUARANTINED,
    INFECTION_IMMUNE,
    INFECTION_INFECTED,
    INFECTION_RECOVERED,
    INFECTION_SUSCEPTIBLE,
    PRESENTATION_ASYMPTOMATIC,
    PRESENTATION_MILD,
    PRESENTATION_SEVERE,
    PRESENTATION_SYMPTOMATIC,
    PRESENTATION_SYMPTOMATIC_LEVELS,
)

# ── Synthetic locations for confined agents ──────────────────────────────
LOCATION_ISOLATED = "Isolated_In_Quarters"
LOCATION_QUARANTINED = "Quarantined_In_Quarters"
LOCATION_ASHORE = "Ashore"

# ── Defaults for configurable fractions (Law 1: no hardcoded ops) ────────
DEFAULT_AIRBORNE_FRACTION = 0.6
DEFAULT_SURFACE_FRACTION = 0.4
DEFAULT_GRAYWATER_FRACTION = 0.1
DEFAULT_GRAYWATER_PROPAGATION_FACTOR = 0.3

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))


# ── Simulation state container ───────────────────────────────────────────

@dataclass
class SimulationState:
    """Mutable state carried across epochs."""

    trigger_status: str = STATUS_BASELINE
    isolated_ids: set[int] = field(default_factory=set)
    quarantined_ids: set[int] = field(default_factory=set)
    isolation_unit_capacity: int = 0
    quarantine_refusers: set[int] = field(default_factory=set)
    quarantine_order_epoch: dict[int, int] = field(default_factory=dict)
    # NORO-VENUE-02 escort latency: agent_id -> epoch the escorted
    # admission lands (order fired but the host is still mobile).
    escort_pending: dict[int, int] = field(default_factory=dict)
    # NORO-DETECT-01 presenting-sign detection (written by
    # step_presenting_sign_detection before the confinement pass):
    # first epoch the host's declared presenting sign was physically
    # observed; the epoch its confinement order may fire (sign + clinic
    # wait); and hosts whose only symptomatic channel is the sign gate.
    presenting_sign_epoch: dict[int, int] = field(default_factory=dict)
    sign_order_due_epoch: dict[int, int] = field(default_factory=dict)
    sign_gated_ids: set[int] = field(default_factory=set)
    escalation_log: list[dict[str, Any]] = field(default_factory=list)
    compliance_log: list[dict[str, Any]] = field(default_factory=list)
    simulation_history: list[dict[str, Any]] = field(default_factory=list)
    forced_protocol_ids: set[str] = field(default_factory=set)
    verification_test_queue: list[dict[str, Any]] = field(default_factory=list)
    agent_behavioral_overrides: dict[int, str] = field(default_factory=dict)
    cascade_engine: Any = None  # DiagnosticCascadeEngine | None
    chronic_assignments: dict[int, list[str]] = field(default_factory=dict)
    chronic_behavioral_mods: dict[int, dict[str, float]] = field(default_factory=dict)
    # Outbreak-response architecture (escalation + compliance)
    cumulative_confirmed_case_ids: set[int] = field(default_factory=set)
    ever_infected_ids: set[int] = field(default_factory=set)
    ever_ill_ids: set[int] = field(default_factory=set)
    ever_age_eligible_ids: set[int] = field(default_factory=set)
    ever_reported_ids: set[int] = field(default_factory=set)
    ever_genuine_reported_ids: set[int] = field(default_factory=set)
    preboarding_declared_ids: set[int] = field(default_factory=set)
    ever_reported_noise_ids: set[int] = field(default_factory=set)
    ever_gi_noise_misclassification_ids: set[int] = field(default_factory=set)
    # Read-only role-checkpoint sidecar scratch (picard_framework.simulation
    # .role_checkpoints); never read by any engine phase.
    role_checkpoints: dict[str, Any] = field(default_factory=dict)
    infections_by_dominant_route: dict[str, int] = field(default_factory=dict)
    # agent_id -> per-agent acquired route ledger at establishment
    # (accumulated alongside infections_by_dominant_route by
    # update_route_attribution); agents absent here had no establishing
    # event — the "imported" bucket of reported_cases_by_dominant_route.
    infection_route_ledger_by_agent: dict[int, dict[str, float]] = field(
        default_factory=dict,
    )
    # agent_id -> supply-chain-sourced dose at establishment (subset of
    # the route ledger's mass, recorded alongside it); drives the
    # supply_chain vs aboard split of reported_cases_by_channel.
    infection_supply_dose_by_agent: dict[int, float] = field(
        default_factory=dict,
    )
    infection_dose_share_by_route: dict[str, float] = field(default_factory=dict)
    # Cumulative sanitary-mechanism counters copied from
    # TransmissionCore.sanitary_telemetry each epoch (all zeros when
    # sanitary_visit_mode is "none" -- presence is the arm's witness).
    sanitary_activity: dict[str, float] = field(default_factory=dict)
    # Whole-hull room-air encounter witness copied from
    # TransmissionCore.room_air_witness each epoch; scalars only.
    room_air_witness: dict[str, float] = field(default_factory=dict)
    exposure_cap_status: dict[str, Any] = field(default_factory=dict)
    # Declared transmission.room_air_removal.map_arm, echoed into every
    # epoch summary so a paired run records which room-air map it read.
    room_air_map_arm: str = "ambient_on"
    vsp_reported_case_fraction: float = 0.0
    # Pending escalation: {"to": status, "epoch_triggered": int} or None
    escalation_pending: dict[str, Any] | None = None
    # agent_id → compliant | reluctant | defiant (sticky for the cruise)
    compliance_class_by_agent: dict[int, str] = field(default_factory=dict)
    # Voyage itinerary layer (ship operations)
    voyage_config: dict[str, Any] = field(default_factory=dict)
    epoch_voyage: Any = None  # EpochState | None from engines.voyage_itinerary
    # INFO-SUPPRESS-V1 witness fields: epoch the escalation status first
    # reached the declared trigger, epoch the suppression channels armed
    # (recognition + declared response delay), the venues cancelled at
    # arming, and the hosts who took the voluntary self-isolation offer.
    info_recognition_epoch: int | None = None
    info_suppression_epoch: int | None = None
    info_suppression_closed_zones: list[str] = field(default_factory=list)
    info_suppression_admitted_ids: set[int] = field(default_factory=set)
    # CREW-WINDOW-02: the sticky exempt-subset draw of each order carrying
    # ``exempt_fraction`` — order key -> {agent_class: sorted drawn ids}.
    # Drawn once at the order's first confinement epoch; the exempt set
    # must not re-draw per epoch.
    exempt_fraction_draws: dict[str, dict[str, list[int]]] = field(
        default_factory=dict
    )


# ── Observation engine bundle ────────────────────────────────────────────

@dataclass
class ObservationEngine:
    """Bundle of diagnostic instruments (routine clinical + optional long-read)."""

    air_sniffer: ContinuousAirSniffer
    surface_swab: TargetedSurfaceSwab
    wastewater_seq: WastewaterSequencingGrid
    clin_rdt: ClinicalRapidDiagnostic
    clin_qpcr: ClinicalQPCR
    clin_microbio: ClinicalMicrobiology
    clinical_correlation: ClinicalTestCorrelation
    notebook: ArtificialLabNotebook
    fidelity_name: str
    lab_notebook_enabled: bool
    clin_multiplex: Any = None  # ClinicalMultiplexPanel
    clin_impression: Any = None  # ClinicalImpression
    turnaround: Any = None  # InstrumentTurnaroundQueue
    long_read: LongReadVerificationSequencing | None = None
    wastewater_assay: WastewaterHoldingTankAssay | None = None
    clinical_instrument_params: dict | None = None
    pathogen_profiles: dict | None = None
    outbreak_aware: bool = False
    # Environmental-hazard sensors (spec §8b): hazard_id -> modality ->
    # instrument; absent and empty both mean no chemical surface.
    chemical_sensors: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class ObservationResults:
    """Delivered instrument results for one epoch (turnaround already applied)."""

    # Chemical-hazard reads land immediately — a continuous monitor has no
    # lab turnaround. hazard_id -> {"air"|"surface" -> zone -> sample}.
    chemical: dict[str, dict[str, Any]] = field(default_factory=dict)
    air: dict[str, dict[str, Any]] = field(default_factory=dict)
    swab: dict[str, dict[str, Any]] = field(default_factory=dict)
    ww: dict[str, dict[str, Any]] = field(default_factory=dict)
    clin_rdt: dict[int, dict[str, Any]] = field(default_factory=dict)
    clin_qpcr: dict[int, dict[str, Any]] = field(default_factory=dict)
    clin_microbio: dict[int, dict[str, Any]] = field(default_factory=dict)
    long_read: dict[str, dict[str, Any]] = field(default_factory=dict)
    long_read_ordered_count: int = 0
    wastewater_ht: dict[str, Any] | None = None
    cascade: dict[str, Any] | None = None


# ── Protocol engine bundle ───────────────────────────────────────────────

@dataclass
class ProtocolContext:
    """Bundle of the reactive protocol engine and cost ledger."""

    protocol_engine: ProtocolEngine
    cost_ledger: CostLedger
    resource_costs_cfg: dict[str, Any]
    standing_protocols: list[Any]
    original_filter_eff: float
    clock: SimClock = field(default_factory=SimClock)
