"""
Steppable ship simulation extracted from orchestrator.py.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from picard_framework.analysis.sentinel.line_list import SentinelLedger
    from picard_framework.analysis.sentinel.wastewater_ops import WastewaterOpsSampler

from crusher_labs import build_modalities
from crusher_labs.modalities.clinical_strain_typing import (
    specimen_genotype_mixture,
    typed_genotypes,
)
from crusher_labs.modalities.surface_strain_recovery import (
    SurfaceRecoveryConfig,
    recover_surface_mixture,
)
from crusher_labs.protocol_engine import (
    apply_crew_berthing,
    apply_crew_meal_service,
    apply_crew_work_cohorts,
    apply_hvac_modifiers,
    apply_transmission_modifiers,
    compute_stoplights,
    reset_modifiers,
)
from decision_engine.actions import ActionEnvelope
from decision_engine.experience import ExperienceStore
from decision_engine.protocol_filter import eligible_protocol_ids, filter_active_modifiers
from decision_engine.runtime import DecisionRuntime
from engines.crew_duty_exclusion import (
    CrewDutyExclusionTracker,
)
from engines.crew_duty_exclusion import (
    build_tracker as build_crew_duty_exclusion_tracker,
)
from engines.environmental_hazards import (
    merge_environmental_hazard_profiles,
)
from engines.hazard_sources import (
    HazardSourceModel,
    merge_hazard_source_blocks,
    parse_hazard_sources,
)
from engines.initiation import preboarding_reportable_ids
from engines.ppe_fatigue import build_ppe_fatigue_tracker
from engines.py_contam_bridge import (
    DEFAULT_PATHOGEN_POOL_TRANSPORT,
    build_transport_engine,
    load_air_flow_paths,
    parse_ambient_exchange_axis,
    parse_outdoor_air_fraction_override,
    parse_passive_link_mode,
    parse_pathogen_pool_transport,
)
from engines.py_contam_bridge import (
    load_spatial_layout as load_platform_layout,
)
from engines.scenario_schedule import ScenarioSchedule, resolve_scenario_schedule
from engines.ship_functions import (
    DEFAULT_SYMPTOMATIC_EFFECTIVENESS,
    FunctionCapacityRunner,
    merge_capacity_modifiers,
    parse_ship_functions,
    validate_ship_function_refs,
)
from engines.ship_systems import build_ship_systems
from engines.sim_clock import SimClock
from engines.stateroom_air import fold_stateroom_mass, partition_block_air
from engines.transmission_core import (
    DEFAULT_CONFINEMENT_ISOLATION_FACTOR,
    DEFAULT_CORRIDOR_DIRECT_CONTACT_FACTOR,
    TransmissionCore,
    TransmissionRuntime,
    build_hvac_downstream_map,
    build_zone_air_exchange_map,
    parse_room_air_map_arm,
    room_air_changed_zones,
)
from engines.voyage_itinerary import agent_is_departed
from orchestrator_chronic import (
    assign_chronic_diseases,
    get_chronic_behavioral_modifiers,
    get_chronic_wearable_offsets,
    load_chronic_disease_config,
    print_chronic_disease_summary,
)
from orchestrator_epoch import (
    ZoneContext,
    apply_chronic_severity_escalation,
    apply_zone_closures,
    build_cascade_context,
    compute_infection_counters,
    compute_zone_microflora_shifts,
    inactive_syndromic_result,
    resolve_confinement_exempt_ids,
    run_observation_sampling,
    step_cascade_cost_accounting,
    step_cost_accounting,
    step_counter_thresholds,
    step_crew_duty_exclusion,
    step_diagnostic_cascade,
    step_fred_compliance,
    step_infection_progression,
    step_long_read_cost_accounting,
    step_mid_cruise_introductions,
    step_operational_impact_accounting,
    step_ppe_fatigue,
    step_presenting_sign_detection,
    step_quarantine_confinement,
    step_self_isolation,
    step_shore_introductions,
    step_wearable_monitoring,
    surveillance_is_active,
)
from orchestrator_init import (
    _ppe_fatigue_rng,
    apply_voyage_dining_meal_weights,
    apply_voyage_medical_response,
    assign_cabin_mates,
    assign_dining_parties,
    assign_parties,
    build_engine,
    check_escalation,
    compute_group_rates_for_ids,
    engine_payload_to_schema,
    ensure_age_coherent_cabins,
    init_multi_pathogen,
    init_observation_engine,
    init_protocol_engine,
    init_wearable_monitors,
    initialize_grumb_seeding,
    initialize_ship_graph,
    load_and_merge_voyage_config,
    load_hazard_source_declarations,
    load_isolation_unit_capacity,
    load_pathogen_profiles,
    pathogen_profiles_are_respiratory,
    update_cumulative_confirmed_cases,
    update_ever_infected_ids,
    update_ever_reported_ids,
    update_route_attribution,
)
from orchestrator_record import (
    EpochRecordRequest,
    finalize_simulation,
    record_epoch,
)
from orchestrator_types import (
    REPO_ROOT,
    STATUS_ALERT,
    STATUS_CONFIRMED,
    STATUS_RANK,
    STATUS_SUSPECTED,
    ObservationResults,
    SimulationState,
)
from picard_framework.run_spec import PicardRunSpec
from picard_framework.simulation import role_checkpoints
from picard_framework.simulation.action_applier import apply_action_envelope
from picard_framework.simulation.disembarkation import DisembarkationController
from picard_framework.simulation.info_suppression import InfoSuppressionSpec
from picard_framework.simulation.step_result import StepResult
from picard_framework.world_state import WorldState
from telemetry_buffer.agent_axes import agent_has_symptomatic_presentation
from telemetry_buffer.schema import make_ground_truth, read_ground_truth, write_ground_truth

# Keeps wastewater read draws from consuming the transmission stream, so turning
# the channel on cannot change the epidemic it observes.
_WASTEWATER_SEED_OFFSET = 977
# Keeps surface lineage draws from consuming the transmission or swab streams.
_SURFACE_RECOVERY_SEED_OFFSET = 978


def _agent_is_shedding(agent: Any, pathogen_id: str) -> bool:
    """Whether an agent is shedding the sampled pathogen into the plumbing."""
    if pathogen_id:
        return bool(agent.is_infected_with(pathogen_id))
    return bool(agent.is_infected)


def _agent_wastewater_lineages(
    agent: Any,
    pathogen_id: str,
    profile: dict[str, Any],
    registry: Any,
) -> dict[str, float]:
    """Genotype mass one host contributes to the plumbing this epoch.

    Weighted by emitted shedding rather than per capita: a host at peak sheds
    orders of magnitude more than one on its last day, and a tank's composition
    is set by what arrived in it, not by how many people contributed.
    """
    mixture = specimen_genotype_mixture(agent, pathogen_id, profile, registry)
    if not mixture:
        return {}
    emitted = float(agent.get_pathogen_shedding(pathogen_id, dict(profile)))
    if emitted <= 0.0:
        return {}
    return {genotype: emitted * share for genotype, share in mixture.items()}


@dataclass
class RunResult:
    num_epochs: int
    final_trigger_status: str
    history: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _EpochWork:
    """Scratch pad for one ``ShipSimulation.step`` so phase helpers share locals."""

    epoch: int
    state: Any
    cfg: dict[str, Any]
    syndromic: Any
    rdt: Any
    pcr: Any
    seq: Any
    dr: Any
    applied: dict[str, Any]
    epoch_voyage: Any = None
    tracing_matrix: Any = None
    zone_microflora_shifts: dict[str, dict[str, float]] = field(default_factory=dict)
    agents: list[dict[str, Any]] = field(default_factory=list)
    spaces: list[Any] = field(default_factory=list)
    payload: Any = None
    truth: Any = None
    wearable_result: Any = None
    information_state: dict[str, Any] = field(default_factory=dict)
    syn_result: Any = None
    cascade_result: Any = None
    rdt_result: Any = None
    pcr_result: Any = None
    seq_result: Any = None
    observations: ObservationResults = field(default_factory=ObservationResults)
    air_results: Any = None
    swab_results: Any = None
    ww_results: Any = None
    clin_rdt_results: Any = None
    clin_qpcr_results: Any = None
    clin_microbio_results: Any = None
    long_read_results: Any = None
    long_read_ordered_count: int = 0
    wastewater_ht_result: Any = None
    prev_status: str = ""
    stoplights: dict[str, Any] = field(default_factory=dict)
    active_mods: Any = None
    merged_mods: Any = None
    counter_results: Any = None
    function_capacity: dict[str, Any] | None = None
    epoch_record: dict[str, Any] = field(default_factory=dict)
    tx_events: list[Any] = field(default_factory=list)


def _merge_applied(current: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    if not extra:
        return current
    return extra if not current else {**current, **extra}


def _override_factor(
    tx_overrides: dict[str, Any],
    platform_layout: dict[str, Any],
    key: str,
    default: float,
) -> float:
    """transmission.<key> override, else the platform declaration, else the code default."""
    return float(tx_overrides.get(key, platform_layout.get(key, default)))


_REPORTING_OVERRIDE_KINDS = frozenset({"report_sick_call", "hide_symptoms"})


def _agent_uses_declared_reporting_model(
    agent: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> bool:
    """Return True when an agent's active symptomatic pathogen declares a five-state observation model."""
    for pid, inf in (agent.get("pathogen_infections") or {}).items():
        if not isinstance(inf, dict):
            continue
        if str(inf.get("illness", "")).upper() != "SYMPTOMATIC":
            continue
        profile = pathogen_profiles.get(str(inf.get("pathogen_id") or pid), {})
        if "severity_model" in profile and isinstance(profile.get("observation_model"), dict):
            return True
    return False


def _filter_declared_reporting_overrides(
    envelope: ActionEnvelope,
    agents: list[dict[str, Any]],
    pathogen_profiles: dict[str, dict[str, Any]],
) -> ActionEnvelope:
    """Strip ThresholdBeliefPolicy reporting overrides for declared five-state pathogens (NORO-CHANNEL-02 §5)."""
    declared_ids = {
        int(a["agent_id"])
        for a in agents
        if _agent_uses_declared_reporting_model(a, pathogen_profiles)
    }
    if not declared_ids:
        return envelope
    filtered_actions: dict[str, list[dict[str, Any]]] = {}
    for actor_id, acts in envelope.actions.items():
        kept = [
            act for act in acts
            if not (
                act.get("kind") in _REPORTING_OVERRIDE_KINDS
                and int(act.get("agent_id", -1)) in declared_ids
            )
        ]
        if kept:
            filtered_actions[actor_id] = kept
    return ActionEnvelope(epoch=envelope.epoch, actions=filtered_actions)


def _beliefs_from_information(information_state: dict[str, Any]) -> dict[int, dict[str, float]]:
    beliefs: dict[int, dict[str, float]] = {}
    agent_inf = information_state.get("agents", information_state)
    if not isinstance(agent_inf, dict):
        return beliefs
    for aid_str, inf in agent_inf.items():
        if not isinstance(inf, dict):
            continue
        try:
            beliefs[int(aid_str)] = {
                "severity_belief": float(inf.get("severity_belief", 0.1)),
                "trust_medical": float(inf.get("trust_medical", 0.75)),
            }
        except (TypeError, ValueError):
            continue
    return beliefs


def _zone_layout_fields(
    platform_layout: dict[str, Any],
) -> tuple[dict[str, str], dict[str, float], dict[str, float]]:
    zone_ventilation: dict[str, str] = {}
    zone_floor_areas: dict[str, float] = {}
    food_zone_multipliers: dict[str, float] = {}
    for z in platform_layout.get("zones", []):
        zid = z["id"]
        vent = z.get("cabin_ventilation_type")
        if vent:
            zone_ventilation[zid] = vent
        floor_area = z.get("floor_area_m2")
        if floor_area is not None:
            zone_floor_areas[zid] = float(floor_area)
        if z.get("type") == "Dining":
            mult = z.get("food_contamination_multiplier")
            if mult is None:
                stype = str(z.get("dining_service_type") or "")
                from engines.infection_dynamics_bridge import (
                    DEFAULT_FOOD_CONTAMINATION_MULTIPLIER,
                )
                mult = DEFAULT_FOOD_CONTAMINATION_MULTIPLIER.get(stype, 1.0)
            food_zone_multipliers[zid] = float(mult)
    return zone_ventilation, zone_floor_areas, food_zone_multipliers


def _head_sex(zone_id: str) -> str:
    sex = "any"
    for seg in reversed(str(zone_id).split("_")):
        token = seg.rstrip("0123456789")
        if token in ("M", "F"):
            sex = "male" if token == "M" else "female"
            break
    return sex


def _zone_capacities(platform_layout: dict[str, Any]) -> dict[str, int]:
    """Extract positive declared max_occupancy per zone id from layout."""
    capacities: dict[str, int] = {}
    for z in platform_layout.get("zones", []):
        cap = z.get("max_occupancy")
        if cap is not None and int(cap) > 0:
            capacities[str(z["id"])] = int(cap)
    return capacities


def _sanitary_zone_map(
    platform_layout: dict[str, Any],
) -> dict[str, dict[str, list[str]]]:
    """Map served zone -> sex -> ordered sibling Sanitary head IDs (ADV-045).

    Preserves every sibling head serving the same (zone, sex) so no sanitary
    block is stranded by scalar overwrite.
    """
    sanitary_zone_map: dict[str, dict[str, list[str]]] = {}
    for z in platform_layout.get("zones", []):
        if z.get("type") != "Sanitary":
            continue
        head_id = str(z["id"])
        sex = _head_sex(head_id)
        for served in z.get("serves", []):
            siblings = sanitary_zone_map.setdefault(served, {}).setdefault(sex, [])
            if head_id not in siblings:
                siblings.append(head_id)
    return sanitary_zone_map


def _zone_weather_wind_speeds(
    airflow_data: dict[str, Any] | None,
) -> dict[str, float]:
    """Extract outdoor wind speeds (m/s) for open_deck ambient openings (ADV-052)."""
    if not airflow_data:
        return {}
    winds: dict[str, float] = {}
    for rec in airflow_data.get("ambient_openings", []) or ():
        if str(rec.get("type") or "") != "open_deck":
            continue
        zone = str(rec.get("zone") or "")
        if not zone:
            continue
        speed = rec.get("wind_speed_m_s")
        if speed is not None:
            winds[zone] = max(winds.get(zone, 0.0), float(speed))
        elif float(rec.get("exchange_m3h") or 0.0) > 0.0:
            winds.setdefault(zone, 1.0)
    return winds


class ShipSimulation:
    """One ship cruise: init, step, run, finalize."""

    def __init__(
        self,
        run_spec: PicardRunSpec,
        *,
        display: bool = False,
        repo_root: str | None = None,
    ) -> None:
        self.run_spec = run_spec
        self.display = display
        self.repo_root = repo_root or run_spec.repo_root or REPO_ROOT
        self._epoch = -1
        self._initialized = False

        self.cfg = run_spec.inject_into_cfg()
        self.seed = run_spec.random_seed
        self.rng = np.random.default_rng(self.seed)
        self.num_epochs = run_spec.num_epochs

        self.state: SimulationState | None = None
        self.world: WorldState | None = None
        self.engine = None
        self.contam_engine = None
        self.pathogen_pool_transport = DEFAULT_PATHOGEN_POOL_TRANSPORT
        self.outdoor_air_fraction_override: float | None = None
        self.tx_core = None
        self.crew_exclusion: CrewDutyExclusionTracker | None = None
        self._ship_functions: FunctionCapacityRunner | None = None
        self.ppe_fatigue = None
        self.hazard_model: HazardSourceModel | None = None
        self.obs = None
        self.proto_ctx = None
        self.pathogen_profiles: dict[str, dict[str, Any]] = {}
        self.zone_names: list[str] = []
        self.high_traffic: list[str] = []
        self.zone_volumes: dict[str, float] = {}
        self.zone_types: dict[str, str] = {}
        self.hvac_downstream: dict[str, list[str]] = {}
        self.modalities: dict[str, Any] = {}
        self.wearable_monitor = None
        self.wearable_modality = None
        self.enable_dual_signal = True
        self.mp_cfg: dict[str, Any] = {}
        self.mf_cfg: dict[str, Any] = {}
        self.graph_cfg: dict[str, Any] = {}
        self.age_coherent_cabin_swaps: int = 0
        self.decision_runtime: DecisionRuntime | None = None
        self.decision_experience = ExperienceStore("")
        self.chronic_config: dict[str, dict[str, Any]] = {}
        self.chronic_assignments: dict[int, list[str]] = {}
        self.chronic_behavioral_mods: dict[int, dict[str, float]] = {}
        self.sentinel_ledger: SentinelLedger | None = None
        self._sentinel_port_ids: dict[str, str] = {}
        self.wastewater_sampler: WastewaterOpsSampler | None = None
        self._wastewater_routing: dict[str, str] = {}
        self.surface_recovery_config: SurfaceRecoveryConfig | None = None
        self.surface_recovery_rng: np.random.Generator | None = None
        self._gi_specificity_rng: np.random.Generator | None = None
        self.scenario_schedule = ScenarioSchedule()
        self.disembarkation_controller: DisembarkationController | None = None
        # Read-only per-epoch seam: fired at the end of every step with the
        # epoch's scratch pad so attribution screens can accumulate the
        # detail that history_retention compact drops.
        self.epoch_observer: Callable[[ShipSimulation, _EpochWork], None] | None = None


    @property
    def epoch(self) -> int:
        return self._epoch

    @property
    def disembarkation_telemetry(self) -> dict[str, Any] | None:
        if self.disembarkation_controller is None:
            return None
        return self.disembarkation_controller.telemetry()

    def _init_transmission_core(
        self,
        ship: dict[str, Any],
        airflow_data: dict[str, Any] | None,
        platform_layout: dict[str, Any],
    ) -> None:
        self.zone_volumes = {
            z["name"]: z.get("volume_m3", 100.0) for z in ship.get("zones", [])
        }
        zone_types = {z["name"]: z.get("type", "") for z in ship.get("zones", [])}
        (
            zone_ventilation,
            zone_floor_areas,
            food_zone_multipliers,
        ) = _zone_layout_fields(platform_layout)
        self.zone_types = zone_types
        self.hvac_downstream = (
            build_hvac_downstream_map(
                airflow_data,
                passive_link_mode=parse_passive_link_mode(
                    self.cfg.get("hvac", {}),
                ),
            ) if airflow_data else {}
        )
        # Room -> air changes per hour from the hull's declared AHU figures
        # plus positive ambient-opening exchange; the room-pool routes
        # dilute each epoch's emission through this removal instead of an
        # implicit sealed room. ``room_air_removal.map_arm`` selects the
        # shipped map or the labelled AHU-only baseline.
        self.room_air_map_arm = parse_room_air_map_arm(
            self.cfg.get("transmission"),
        )
        ambient_axis = parse_ambient_exchange_axis(self.cfg.get("hvac") or {})
        if self.contam_engine is not None:
            initial_filter_eff: float | None = float(
                self.contam_engine.filter_efficiency,
            )
        else:
            raw_filter_eff = (self.cfg.get("hvac") or {}).get("filter_efficiency")
            initial_filter_eff = (
                float(raw_filter_eff) if raw_filter_eff is not None else None
            )

        room_airflow_data = airflow_data
        hvac_cfg = self.cfg.get("hvac") or {}
        if airflow_data and "oa_fraction" in hvac_cfg:
            room_airflow_data = {
                **airflow_data,
                "oa_fraction": float(hvac_cfg["oa_fraction"]),
            }

        def _build_air_exchange_for_filter(
            eff: float | None,
        ) -> dict[str, float]:
            return build_zone_air_exchange_map(
                room_airflow_data,
                zone_volumes=self.zone_volumes,
                ambient_exchange_m3h=ambient_axis,
                map_arm=self.room_air_map_arm,
                outdoor_air_fraction_override=self.outdoor_air_fraction_override,
                filter_efficiency=eff,
            )

        zone_air_exchange = (
            _build_air_exchange_for_filter(initial_filter_eff)
            if airflow_data
            else {}
        )
        # Encounter-witness zone set (ROOM-AIR-PAIRED-VALIDATION-01): summed
        # over, never reported zone by zone.
        changed_zones = (
            room_air_changed_zones(
                airflow_data,
                zone_volumes=self.zone_volumes,
                ambient_exchange_m3h=ambient_axis,
            )
            if airflow_data
            else frozenset()
        )
        # Served zone -> sex-keyed head block, from each head's declared
        # ``serves`` list. Head ids carry a _M/_F suffix; a single-fixture
        # block (e.g. the bridge head) serves as "any".
        sanitary_zone_map = _sanitary_zone_map(platform_layout)
        zone_capacities = _zone_capacities(platform_layout)
        self.tx_core = self._build_transmission_core(
            platform_layout,
            zone_types=zone_types,
            zone_ventilation=zone_ventilation,
            zone_floor_areas=zone_floor_areas,
            sanitary_zone_map=sanitary_zone_map,
            food_zone_multipliers=food_zone_multipliers,
            zone_capacities=zone_capacities,
        )
        self.tx_core.zone_air_exchange_per_hour = zone_air_exchange
        if airflow_data:
            self.tx_core.bind_air_exchange_builder(
                _build_air_exchange_for_filter,
                initial_filter_efficiency=initial_filter_eff,
            )
        self.tx_core.room_air_changed_zones = changed_zones
        self.tx_core.set_zone_metadata(
            platform_layout.get("zones", []),
            zone_wind_speed_m_s=_zone_weather_wind_speeds(airflow_data),
        )
        # ENV-SOURCE-01 emitter model parsed from the merged hazard_sources
        # declaration (None on the labelled baseline).
        self.tx_core.hazard_model = self.hazard_model
        self.tx_core.initialize_zones(self.zone_names)
        self.engine.enable_external_transmission()
        if self.display:
            from orchestrator_display import print_transmission_core
            print_transmission_core(self.hvac_downstream, self.pathogen_profiles)

    def _build_transmission_core(
        self,
        platform_layout: dict[str, Any],
        *,
        zone_types: dict[str, str],
        zone_ventilation: dict[str, float],
        zone_floor_areas: dict[str, float],
        sanitary_zone_map: dict[str, Any],
        food_zone_multipliers: dict[str, float],
        zone_capacities: dict[str, int] | None = None,
    ) -> TransmissionCore:
        tx_overrides = self.cfg.get("transmission", {}) or {}
        # FOOD-COMMON-SOURCE-01: the platform layout's VSP-conditioned
        # posture is the default the core reads; a transmission block
        # override keeps precedence (cfg > platform > 1.0).
        if (
            "food_safety_posture" in platform_layout
            and "food_safety_posture"
            not in (tx_overrides.get("common_source") or {})
        ):
            self.cfg["transmission"] = {
                **tx_overrides,
                "common_source": {
                    **(tx_overrides.get("common_source") or {}),
                    "food_safety_posture": float(
                        platform_layout["food_safety_posture"],
                    ),
                },
            }
            tx_overrides = self.cfg["transmission"]
        return TransmissionCore(
            rng=np.random.default_rng(self.seed),
            zone_volumes=self.zone_volumes,
            pathogen_profiles=self.pathogen_profiles,
            zone_types=zone_types,
            zone_ventilation=zone_ventilation,
            zone_floor_areas=zone_floor_areas,
            sanitary_zone_map=sanitary_zone_map,
            confinement_isolation_factor=_override_factor(
                tx_overrides,
                platform_layout,
                "confinement_isolation_factor",
                DEFAULT_CONFINEMENT_ISOLATION_FACTOR,
            ),
            corridor_direct_contact_factor=_override_factor(
                tx_overrides,
                platform_layout,
                "corridor_direct_contact_factor",
                DEFAULT_CORRIDOR_DIRECT_CONTACT_FACTOR,
            ),
            cfg=self.cfg,
            food_zone_multipliers=food_zone_multipliers,
            runtime=TransmissionRuntime(
                clock=self.clock,
                rhythm_layer=getattr(self.engine, "_rhythm", None),
                zone_capacities=zone_capacities,
            ),
        )

    def initialize(self) -> WorldState:
        if self._initialized:
            return self.world  # type: ignore[return-value]

        cfg = self.cfg
        voyage_cfg = load_and_merge_voyage_config(
            cfg,
            repo_root=self.repo_root,
            platform_id=self.run_spec.platform_id,
        )
        cfg = apply_voyage_dining_meal_weights(cfg, voyage_cfg)
        cfg = apply_voyage_medical_response(cfg, voyage_cfg)
        # Keep local cfg and run_spec in sync for downstream helpers
        self.cfg = cfg
        self.run_spec.legacy_cfg = cfg
        ship = initialize_ship_graph(cfg)
        self.zone_names = ship["zone_names"]
        self.high_traffic = ship["high_traffic_zones"]
        self.graph_cfg = cfg.get("ship_graph", {})

        # One clock for the whole run: the itinerary sets the epoch length and
        # the natural history reads it, so the two cannot drift apart.
        self.clock = SimClock.for_run(cfg, voyage_cfg)
        self.scenario_schedule = resolve_scenario_schedule(cfg)
        self.pathogen_profiles = load_pathogen_profiles(cfg)
        # Environmental/chemical hazards (ship_function_capacity_spec §8):
        # merged only when the voyage block enables them, so a
        # declared-disabled run is bit-identical to never declaring it.
        self.pathogen_profiles = merge_environmental_hazard_profiles(
            self.pathogen_profiles, voyage_cfg,
        )
        # ENV-SOURCE-01: source declarations merge profiles-file < platform
        # voyage < run config; an armed model registers its substance
        # profiles here so initiation, transports, and the dose ledger all
        # see them through the ordinary profile machinery.
        self.hazard_model = parse_hazard_sources(
            merge_hazard_source_blocks(
                load_hazard_source_declarations(cfg),
                voyage_cfg.get("hazard_sources"),
                cfg.get("hazard_sources"),
            ),
            zone_names=self.zone_names,
            known_profile_ids=set(self.pathogen_profiles),
            clock=self.clock,
        )
        if self.hazard_model is not None:
            self.pathogen_profiles.update(self.hazard_model.profile_fragments())
        self.pathogen_pool_transport = parse_pathogen_pool_transport(
            cfg.get("hvac", {}),
        )
        self.outdoor_air_fraction_override = parse_outdoor_air_fraction_override(
            cfg.get("hvac", {}),
        )
        self.modalities = build_modalities(
            cfg,
            self.rng,
            total_epochs=self.num_epochs,
            clock=self.clock,
            pathogen_profiles=self.pathogen_profiles,
        )
        self.engine = build_engine(cfg, seed=self.seed, clock=self.clock)
        if self.display:
            from orchestrator_display import print_korkin_engine
            print_korkin_engine(self.engine)

        assign_cabin_mates(self.engine.agents, ship["zones"], graph_cfg=self.graph_cfg)
        assign_parties(self.engine.agents, self.graph_cfg, zones=ship["zones"])
        assign_dining_parties(self.engine.agents, ship["zones"])

        self.contam_engine = build_transport_engine(
            self.repo_root,
            cfg,
            clock=self.clock,
            outdoor_air_fraction_override=self.outdoor_air_fraction_override,
        )
        if self.contam_engine is not None:
            self.engine.enable_external_transport()
        if self.display:
            from orchestrator_display import print_contam_engine
            print_contam_engine(self.contam_engine, self.engine, cfg)

        self.mp_cfg = cfg.get("multi_pathogen", {})
        self.mf_cfg = cfg.get("microflora", {})
        self.enable_dual_signal = self.mf_cfg.get("enable_dual_signal", True)
        self._info_suppression = InfoSuppressionSpec.from_config(
            cfg.get("info_suppression"),
            hours_per_epoch=self.clock.hours_per_epoch,
        )
        self._info_recognition_epoch: int | None = None
        self._info_suppression_epoch: int | None = None
        init_multi_pathogen(self.engine, self.pathogen_profiles, cfg, self.rng)

        if self.display:
            from orchestrator_display import print_multi_pathogen
            print_multi_pathogen(
                self.pathogen_profiles, set(), self.engine, self.enable_dual_signal,
            )

        # Chronic disease assignment
        self.chronic_config = load_chronic_disease_config(cfg, repo_root=self.repo_root)
        self.chronic_assignments = assign_chronic_diseases(
            self.engine, self.chronic_config, self.pathogen_profiles, cfg, self.rng,
        )
        chronic_wearable_offsets = get_chronic_wearable_offsets(
            self.chronic_config, self.chronic_assignments,
        )
        self.chronic_behavioral_mods = get_chronic_behavioral_modifiers(
            self.chronic_config, self.chronic_assignments,
        )
        if self.display:
            print_chronic_disease_summary(
                self.chronic_config, self.chronic_assignments, len(self.engine.agents),
            )

        airflow_data = load_air_flow_paths(self.repo_root, cfg)
        platform_layout = load_platform_layout(self.repo_root, cfg) or {}
        self._init_transmission_core(ship, airflow_data, platform_layout)
        if self.tx_core is not None:
            self.tx_core.register_cabin_berths(self.engine.agents)
            self.tx_core.register_seeded_founders(self.engine.agents)

        self.obs = init_observation_engine(
            cfg,
            self.seed,
            pathogen_profiles=self.pathogen_profiles,
            clock=self.clock,
        )
        from crusher_labs.modalities.chemical_sensor import (
            build_chemical_sensors,
        )
        self.obs.chemical_sensors = build_chemical_sensors(
            self.pathogen_profiles, seed=self.seed + 11,
        )
        # Compact retention skips lab-notebook accumulation (campaign never finalizes it).
        if self.run_spec.history_retention == "compact":
            self.obs.lab_notebook_enabled = False
        self.proto_ctx = init_protocol_engine(
            cfg,
            self.contam_engine,
            protocols_path=self.run_spec.protocols_path,
            resource_costs_path=self.run_spec.resource_costs_path,
            logging_profile_path=self.run_spec.logging_profile_path,
        )
        self.scenario_schedule.validate_against(
            self.proto_ctx.protocol_engine.known_protocol_ids(),
        )
        self.wearable_monitor, self.wearable_modality = init_wearable_monitors(
            self.engine, cfg, self.seed,
            chronic_wearable_offsets=chronic_wearable_offsets,
            chronic_assignments=self.chronic_assignments,
            repo_root=self.repo_root,
        )
        if self.display:
            from orchestrator_display import print_wearable_monitoring
            print_wearable_monitoring(self.wearable_monitor)

        seq = self.modalities["sequencing"]
        grumb_seeds = initialize_grumb_seeding(seq, ship["zones"])
        if self.display:
            from orchestrator_display import print_initialization
            print_initialization(ship, grumb_seeds, cfg)

        from crusher_labs.diagnostic_cascade import build_cascade_engine

        cascade_engine = build_cascade_engine(
            cfg, repo_root=self.repo_root, clock=self.clock,
        )
        sim_state = SimulationState(
            isolation_unit_capacity=load_isolation_unit_capacity(cfg),
            cascade_engine=cascade_engine,
            chronic_assignments=self.chronic_assignments,
            chronic_behavioral_mods=self.chronic_behavioral_mods,
            voyage_config=voyage_cfg,
            room_air_map_arm=self.room_air_map_arm,
            # VSP 4.1.1.2 reportable AGE declarations at boarding are tracked
            # separately from onboard incident ever_reported_ids (ADV-062/ADV-043)
            # so epoch-0 crew declarations never contaminate voyage A4/A5 rates.
            preboarding_declared_ids=preboarding_reportable_ids(self.engine),
        )
        self.state = sim_state
        return self._attach_initialized_world(cfg, voyage_cfg, ship, sim_state)

    def _attach_initialized_world(self, cfg, voyage_cfg, ship, sim_state):
        """Trackers, world, and the decision runtime. Called once per run."""
        self.crew_exclusion = build_crew_duty_exclusion_tracker(
            cfg.get("crew_duty_exclusion"),
            self.engine.agents,
            self.tx_core.service_zones if self.tx_core is not None else (),
            rng=self.rng,
        )
        self._ship_functions = self._build_ship_function_runner(voyage_cfg, ship)
        # PPE wear-fatigue channel (ship_function_capacity_spec §7): the
        # dedicated stream spawns only when the channel arms, so a run that
        # never enables it keeps every draw where it was.
        ppe_fatigue_enabled = bool(
            (cfg.get("ppe_fatigue") or {}).get("enabled", False),
        )
        self.ppe_fatigue = build_ppe_fatigue_tracker(
            cfg,
            rng=_ppe_fatigue_rng(self.rng, cfg) if ppe_fatigue_enabled else None,
        )
        self._init_sentinel_ledger(voyage_cfg)
        self._init_wastewater_ops(voyage_cfg)
        self._init_surface_strain_recovery()
        self.disembarkation_controller = DisembarkationController.from_config(
            cfg, seed=self.seed,
        )
        self.world = WorldState(
            simulation=sim_state,
            observation=self.obs,
            protocol=self.proto_ctx,
        )
        self.decision_runtime = DecisionRuntime.from_run_spec(
            self.run_spec, self.engine, self.proto_ctx,
        )
        self.engine.enforce_age_restricted_free_zones()
        self.age_coherent_cabin_swaps = ensure_age_coherent_cabins(self.engine.agents)
        if self.age_coherent_cabin_swaps > 0:
            assign_parties(self.engine.agents, self.graph_cfg, zones=ship["zones"])
            assign_dining_parties(self.engine.agents, ship["zones"])
            if self.tx_core is not None:
                self.tx_core.register_cabin_berths(self.engine.agents)
        exp_path = self.run_spec.social_config.get("experience_store", "")
        if exp_path:
            ep = exp_path if os.path.isabs(exp_path) else os.path.join(self.repo_root, exp_path)
            self.decision_experience = ExperienceStore(
                ep,
                allowed_roots=(self.repo_root,),
            )
            self.decision_experience.load()
        self._initialized = True
        return self.world

    def _build_ship_function_runner(
        self,
        voyage_cfg: dict[str, Any] | None,
        ship: dict[str, Any],
    ) -> FunctionCapacityRunner | None:
        """Assemble the capacity runner from the declared blocks (spec §3).

        ``ship_functions`` lives beside ``medical_response`` in the platform's
        voyage_config, overridable through the same voyage merge. An absent
        block (or ``enabled: false``) means no runner at all — the identity
        arm, bit-identical. Referential failures are load errors, not
        partial functions.
        """
        voyage_cfg = voyage_cfg or {}
        systems = build_ship_systems(voyage_cfg.get("ship_systems"))
        enabled, specs = parse_ship_functions(voyage_cfg.get("ship_functions"))
        if not specs:
            return None
        class_ids = {
            str(cls.get("class_id"))
            for cls in self.graph_cfg.get("agent_classes") or []
        }
        zone_ids = {
            str(z.get("id", z["name"])) for z in ship.get("zones", [])
        } | set(self.zone_types)
        validate_ship_function_refs(
            specs,
            class_ids=class_ids,
            zone_names=zone_ids,
            zone_types={t for t in self.zone_types.values() if t},
            system_ids=set(systems.system_ids) if systems else set(),
        )
        if not enabled:
            return None
        block = voyage_cfg.get("ship_functions") or {}
        return FunctionCapacityRunner(
            specs,
            systems,
            default_symptomatic_effectiveness=float(
                block.get(
                    "symptomatic_effectiveness",
                    DEFAULT_SYMPTOMATIC_EFFECTIVENESS,
                ),
            ),
        )

    def _init_sentinel_ledger(self, voyage_cfg: dict[str, Any] | None) -> None:
        """Arm the sentinel ledger when a line-list output path is configured.

        Off by default: per-person onset and ashore hours are only collected
        when someone asked for them, so ``compact`` runs stay compact.
        """
        paths = self.run_spec.telemetry
        if paths is None or not paths.sentinel_line_list:
            return
        from picard_framework.analysis.sentinel.export_line_list import port_id_lookup
        from picard_framework.analysis.sentinel.line_list import SentinelLedger

        voyage = (voyage_cfg or {}).get("voyage") or {}
        self.sentinel_ledger = SentinelLedger(
            epoch_duration_hours=float(voyage.get("epoch_duration_hours", 1) or 1),
        )
        self._sentinel_port_ids = port_id_lookup(voyage_cfg)

    def _init_wastewater_ops(self, voyage_cfg: dict[str, Any] | None) -> None:
        """Arm shipboard wastewater sampling when the run asks for the channel.

        Tied to the sentinel ledger: the samples exist to be written into the
        observation bundle, so a run that collects no bundle draws no samples.
        """
        if self.sentinel_ledger is None:
            return
        from picard_framework.analysis.sentinel.wastewater_ops import (
            WastewaterOpsConfig,
            WastewaterOpsSampler,
            assign_collection_points,
        )

        config = WastewaterOpsConfig.from_mapping(self.cfg.get("wastewater_surveillance"))
        if not config.enabled:
            return
        voyage = (voyage_cfg or {}).get("voyage") or {}
        self.wastewater_sampler = WastewaterOpsSampler(
            config,
            epoch_duration_hours=float(voyage.get("epoch_duration_hours", 1) or 1),
            rng=np.random.default_rng(int(self.seed) + _WASTEWATER_SEED_OFFSET),
        )
        self._wastewater_routing = assign_collection_points(
            self.zone_names, config.collection_points,
        )

    def _init_surface_strain_recovery(self) -> None:
        """Arm surface lineage recovery when configured and strains are tracked.

        Surface recovery reads the PR-4 reservoir composition after the swab
        instrument has drawn its sample, so the disabled channel adds no draws
        to the transmission or existing swab streams.
        """
        if self.tx_core is None or self.tx_core.strain_registry is None:
            return
        variant_cfg = self.cfg.get("variant_surveillance", {}) or {}
        config = SurfaceRecoveryConfig.from_mapping(
            variant_cfg.get("surface_sampling"),
        )
        if not config.enabled:
            return
        self.surface_recovery_config = config
        self.surface_recovery_rng = np.random.default_rng(
            int(self.seed) + _SURFACE_RECOVERY_SEED_OFFSET,
        )

    def _observe_wastewater(self, epoch: int) -> None:
        """Mix this epoch's shedder prevalence into the holding tanks.

        Agents ashore or departed are excluded: they are not using the ship's
        plumbing, so counting them would dilute the very port-call epochs the
        channel is supposed to inform.
        """
        sampler = self.wastewater_sampler
        if sampler is None or self.engine is None:
            return
        pathogen_id = sampler.config.pathogen_id
        fallback = sampler.config.collection_points[0]
        registry = self._wastewater_strain_registry()
        profile = (self.pathogen_profiles or {}).get(pathogen_id) or {}
        aboard: dict[str, float] = {}
        shedders: dict[str, float] = {}
        composition: dict[str, dict[str, float]] = {}
        for agent in self.engine.agents:
            if agent.ashore or agent_is_departed(agent):
                continue
            point = self._wastewater_routing.get(agent.home_zone, fallback)
            aboard[point] = aboard.get(point, 0.0) + 1.0
            if not _agent_is_shedding(agent, pathogen_id):
                continue
            shedders[point] = shedders.get(point, 0.0) + 1.0
            if registry is None:
                continue
            tap = composition.setdefault(point, {})
            for genotype, mass in _agent_wastewater_lineages(
                agent, pathogen_id, profile, registry,
            ).items():
                tap[genotype] = tap.get(genotype, 0.0) + mass
        sampler.observe_epoch(
            epoch,
            shedders_by_point=shedders,
            population_by_point=aboard,
            composition_by_point=composition,
        )

    def _wastewater_strain_registry(self) -> Any | None:
        """Strain registry the wastewater channel deconvolves against, if any.

        ``None`` when strains are untracked or deconvolution is not configured:
        without a registry there are no lineages in the tank, and the pathogen
        call is the whole result.
        """
        sampler = self.wastewater_sampler
        if sampler is None or not sampler.config.strain_deconvolution.enabled:
            return None
        if self.tx_core is None or not sampler.config.pathogen_id:
            return None
        return self.tx_core.strain_registry

    def _sentinel_port_id(self, port_name: str) -> str:
        """Configured ``port_id`` for a port name, or a slug of it."""
        from picard_framework.analysis.sentinel.itinerary import slugify_port

        if not port_name:
            return ""
        return self._sentinel_port_ids.get(port_name) or slugify_port(port_name)

    def _note_shore_introductions(
        self,
        introductions: list[dict[str, Any]],
    ) -> None:
        """Record port-acquired infections as validation ground truth."""
        ledger = self.sentinel_ledger
        if ledger is None:
            return
        for rec in introductions:
            ledger.note_introduction(
                person_id=str(rec["agent_id"]),
                epoch=int(rec["epoch"]),
                port_id=self._sentinel_port_id(str(rec.get("port") or "")),
                pathogen=rec.get("pathogen"),
            )

    def _channel_ids(self, values: Any) -> list[int]:
        return [int(agent) for agent in values or []]

    def _sentinel_detections(
        self,
        syn_result: dict[str, Any] | None,
        cascade_result: dict[str, Any] | None,
        wearable_result: dict[str, Any] | None,
    ) -> dict[str, list[int]]:
        syn = syn_result or {}
        screening = self._channel_ids(syn.get("crew_screening_ids"))
        screening_set = set(screening)
        noise_set = set(self._channel_ids(syn.get("noise_ids")))
        cascade = cascade_result or {}
        channels = {
            "sick_call": [
                agent
                for agent in self._channel_ids(syn.get("sick_call_agents"))
                if agent not in screening_set and agent not in noise_set
            ],
            "screening": screening,
            "cascade": [
                int(agent)
                for key in ("new_tier0_agents", "new_tier1_agents")
                for agent in cascade.get(key) or []
            ],
            "wearable": self._channel_ids(
                (wearable_result or {}).get("staff_visible_agents"),
            ),
        }
        return {name: ids for name, ids in channels.items() if ids}

    def _observe_sentinel(
        self,
        epoch: int,
        agents: list[dict[str, Any]],
        syn_result: dict[str, Any] | None,
        cascade_result: dict[str, Any] | None,
        wearable_result: dict[str, Any] | None,
        long_read_results: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """Fold this epoch's per-person state into the sentinel ledger."""
        ledger = self.sentinel_ledger
        if ledger is None or self.engine is None:
            return
        epoch_voyage = self.state.epoch_voyage if self.state else None
        port_name = str(epoch_voyage.port or "") if epoch_voyage else ""
        dominant_routes: dict[int, str] = {}
        if self.state is not None:
            from orchestrator_record import _reported_route_and_channel

            route_ledgers = getattr(self.state, "infection_route_ledger_by_agent", {}) or {}
            supply_doses = getattr(self.state, "infection_supply_dose_by_agent", {}) or {}
            ever_inf = getattr(self.state, "ever_infected_ids", ()) or ()
            for aid in set(route_ledgers) | set(supply_doses) | {int(x) for x in ever_inf}:
                route, _ = _reported_route_and_channel(
                    route_ledgers.get(aid),
                    float(supply_doses.get(aid, 0.0)),
                )
                dominant_routes[int(aid)] = route
        age_elig_map, age_elig_ids, cg_rep_ids = self._sentinel_episode_metadata(
            syn_result,
        )
        ledger.observe_epoch(
            epoch,
            agents,
            port_id=self._sentinel_port_id(port_name),
            ashore_ids=[a.agent_id for a in self.engine.agents if a.ashore],
            detections=self._sentinel_detections(
                syn_result, cascade_result, wearable_result,
            ),
            genotypes=typed_genotypes(long_read_results),
            dominant_routes=dominant_routes or None,
            age_eligible_ids=age_elig_ids or None,
            age_eligibility_by_agent=age_elig_map or None,
            caregiver_reported_ids=cg_rep_ids or None,
        )
        self._observe_wastewater(epoch)

    @staticmethod
    def _collect_episode_eligibility(synd: Any) -> dict[int, bool]:
        elig_map: dict[int, bool] = {}
        ep_map = getattr(synd, "_age_eligibility_by_episode", None) or {}
        for key, flag in ep_map.items():
            aid = int(key[0]) if isinstance(key, tuple) else int(key)
            if flag or aid not in elig_map:
                elig_map[aid] = bool(flag)
        return elig_map

    def _sentinel_episode_metadata(
        self,
        syn_result: dict[str, Any] | None,
    ) -> tuple[dict[int, bool], set[int], set[int]]:
        """Collect per-episode AGE eligibility and caregiver report flags (ADV-133)."""
        elig_map: dict[int, bool] = {}
        elig_ids: set[int] = set()
        cg_ids: set[int] = set()
        synd = (self.modalities or {}).get("syndromic")
        if synd is not None:
            elig_map = self._collect_episode_eligibility(synd)
            elig_ids.update(int(a) for a in (getattr(synd, "ever_age_eligible_ids", ()) or ()))
            cg_ids.update(int(a) for a in (getattr(synd, "ever_caregiver_reported_ids", ()) or ()))
        if syn_result:
            elig_ids.update(int(a) for a in (syn_result.get("age_eligible_ids", ()) or ()))
            cg_ids.update(int(a) for a in (syn_result.get("caregiver_report_ids", ()) or ()))
        return elig_map, elig_ids, cg_ids

    def _resolve_gi_specificity(self, cfg: dict[str, Any]) -> tuple[float, np.random.Generator | None]:
        """Return validated syndromic.gi_specificity and lazy dedicated RNG (ADV-114)."""
        raw = (cfg.get("syndromic") or {}).get("gi_specificity", 1.0)
        if isinstance(raw, bool):
            raise ValueError(f"syndromic.gi_specificity must be a number in [0.0, 1.0], got {raw!r}")
        spec = float(raw)
        if not (0.0 <= spec <= 1.0):
            raise ValueError(f"syndromic.gi_specificity must lie in [0.0, 1.0], got {raw!r}")
        if spec >= 1.0:
            return spec, None
        if self._gi_specificity_rng is None:
            self._gi_specificity_rng = np.random.default_rng(
                np.random.SeedSequence([int(self.seed), 0x6150]),
            )
        return spec, self._gi_specificity_rng

    def _write_sentinel_line_list(self) -> None:
        """Write the sentinel observation bundle, if one was collected."""
        ledger = self.sentinel_ledger
        paths = self.run_spec.telemetry
        if ledger is None or paths is None or not paths.sentinel_line_list:
            return
        from picard_framework.analysis._io import safe_path, write_json

        agents = self.engine.agents if self.engine else []
        n_crew = sum(1 for a in agents if a.role == "crew")
        role_by_id = {int(a.agent_id): str(a.role) for a in agents}
        channel_reconciliation = None
        if self.state is not None:
            recon_reported_ids = (
                self.state.ever_genuine_reported_ids
                if self.state.ever_gi_noise_misclassification_ids
                else self.state.ever_reported_ids
            )
            reported_by_role = {"passenger": 0, "crew": 0}
            for aid in recon_reported_ids:
                role = role_by_id.get(int(aid), "passenger")
                reported_by_role[role] = reported_by_role.get(role, 0) + 1
            preboard_by_role = {"passenger": 0, "crew": 0}
            for aid in self.state.preboarding_declared_ids:
                role = role_by_id.get(int(aid), "passenger")
                preboard_by_role[role] = preboard_by_role.get(role, 0) + 1
            channel_reconciliation = ledger.reconcile_channels(
                reported_totals_by_role=reported_by_role,
                preboarding_declared_by_role=preboard_by_role,
                strict=False,
            )
        sampler = self.wastewater_sampler
        payload = ledger.to_payload(
            voyage_id=str(self.cfg.get("voyage_id") or f"seed{self.seed}"),
            ship_id=self.run_spec.platform_id,
            n_passengers=len(agents) - n_crew,
            n_crew=n_crew,
            platform_class=self.run_spec.platform_id,
            observation_end_epoch=max(self._epoch, 1),
            wastewater_samples=() if sampler is None else sampler.samples(),
            channel_reconciliation=channel_reconciliation,
        )
        write_json(safe_path(paths.sentinel_line_list), payload)

    def _write_lineage_census(self) -> None:
        """Write the run's lineage census artifact, if one was asked for.

        The phylodynamic truth channel, and the reason it is its own file: the
        per-epoch census is attached to the epoch record, which a ``compact``
        campaign run never persists, so at campaign scale the observed lineages
        had nothing to be compared against. Carries the clock with it, because
        every phylodynamic observable is a rate per physical hour.
        """
        paths = self.run_spec.telemetry
        registry = None if self.tx_core is None else self.tx_core.strain_registry
        if paths is None or not paths.lineage_census or registry is None:
            return
        from picard_framework.analysis._io import safe_path, write_json
        from picard_framework.analysis.phylodynamics.artifact import (
            LINEAGE_CENSUS_SCHEMA_VERSION,
        )

        clock = self.clock
        payload = {
            "schema_version": LINEAGE_CENSUS_SCHEMA_VERSION,
            "voyage_id": str(self.cfg.get("voyage_id") or f"seed{self.seed}"),
            "ship_id": self.run_spec.platform_id,
            "random_seed": self.seed,
            "num_epochs": self.num_epochs,
            "observation_end_epoch": max(self._epoch, 1),
            "epoch_duration_hours": clock.hours_per_epoch,
            "natural_history_clock": clock.mode,
            **registry.to_telemetry(),
        }
        write_json(safe_path(paths.lineage_census), payload)

    def step(self, actions: ActionEnvelope | None = None) -> StepResult:
        work = self._begin_epoch(actions)
        self._step_biology(work)
        self._step_export_truth(work)
        self._step_information(work)
        self._step_surveillance(work)
        self._step_labs(work)
        self._step_escalation(work)
        self._step_command(work)
        self._step_protocols(work)
        self._step_info_suppression(work)
        self._step_record(work)
        if self.epoch_observer is not None:
            self.epoch_observer(self, work)
        return StepResult(
            epoch=work.epoch,
            trigger_status=work.state.trigger_status,
            stoplights=work.stoplights,
            epoch_record=work.epoch_record,
            ground_truth=work.payload,
            active_protocols=work.active_mods,
            merged_modifiers=work.merged_mods,
            decisions=work.applied,
        )

    def _begin_epoch(self, actions: ActionEnvelope | None) -> _EpochWork:
        if not self._initialized:
            self.initialize()
        assert self.state is not None
        assert self.engine is not None
        assert self.tx_core is not None
        assert self.obs is not None
        assert self.proto_ctx is not None

        epoch = self._epoch + 1
        if epoch >= self.num_epochs:
            raise RuntimeError(f"Simulation complete ({self.num_epochs} epochs)")

        state = self.state
        cfg = self.cfg
        syndromic = self.modalities["syndromic"]
        dr = self.decision_runtime
        state.agent_behavioral_overrides.clear()
        cfg.pop("_picard_epoch_overrides", None)
        if dr is not None:
            dr.decision_ctx.reset_ephemeral()

        applied = apply_action_envelope(
            actions,
            state,
            cfg,
            decision_ctx=dr.decision_ctx if dr else None,
            valid_zones=set(self.zone_names),
            valid_protocol_ids=(
                self.proto_ctx.protocol_engine.known_protocol_ids()
                if self.proto_ctx is not None
                else None
            ),
        )
        self.scenario_schedule.apply(epoch, self.clock, state.forced_protocol_ids)
        fred_agents = [
            {
                "agent_id": a.agent_id,
                "agent_class": a.agent_class,
                "symptom_presentation": (
                    "symptomatic" if a.is_symptomatic else "asymptomatic"
                ),
            }
            for a in self.engine.agents
        ]
        step_fred_compliance(epoch, state, syndromic, agents=fred_agents)
        step_mid_cruise_introductions(
            epoch, self.engine, self.pathogen_profiles, self.rng,
            state=state,
        )

        from engines.voyage_itinerary import resolve_epoch_state

        epoch_voyage = resolve_epoch_state(state.voyage_config, epoch)
        state.epoch_voyage = epoch_voyage
        self.engine.voyage_epoch_state = epoch_voyage
        self.tx_core.voyage_contact_multiplier = (
            float(epoch_voyage.contact_multiplier)
            if epoch_voyage.effects_active
            else 1.0
        )
        return _EpochWork(
            epoch=epoch,
            state=state,
            cfg=cfg,
            syndromic=syndromic,
            rdt=self.modalities["clinical_rdt"],
            pcr=self.modalities["targeted_pcr"],
            seq=self.modalities["sequencing"],
            dr=dr,
            applied=applied,
            epoch_voyage=epoch_voyage,
        )

    def _step_biology(self, work: _EpochWork) -> None:
        assert self.engine is not None
        assert self.tx_core is not None
        state = work.state
        self.engine.isolated_ids = set(state.isolated_ids)
        self.engine.quarantined_ids = set(state.quarantined_ids)
        # CAREGIVER-V1: designations refresh and the tending epoch's
        # relocations must exist before agent movement resolves this
        # epoch's locations (reallocate arm; additive returns {}).
        self.engine.caregiver_tending_zones = self.tx_core.caregiver_epoch_setup(
            work.epoch, self.engine.agents
        )
        self.engine.vsp_reported_case_fraction = state.vsp_reported_case_fraction
        self.engine.vsp_reported_case_fraction_max = max(
            self.engine.vsp_reported_case_fraction_max,
            state.vsp_reported_case_fraction,
        )
        # SHIP-RHYTHM-02 §4.6: the SOP set the rhythm layer reads. Runs one
        # epoch behind evaluate_epoch because biology steps before protocols.
        pe = getattr(self.proto_ctx, "protocol_engine", None)
        if pe is not None:
            name_by_id = {p.protocol_id: p.name for p in pe.protocols}
            active_ids = set(pe.get_active_protocols())
            # DP-REPLAY-ENVIRON-01 dealing-day union: a scheduled order that
            # opens later today is part of this day's dealt SOP variant, so
            # the confinement template deals its service routes and exercise
            # outings on the activation day. The order's own modifiers still
            # bind only at the declared hour — this changes only which
            # template the first-epoch-of-day deal reads.
            active_ids |= self.scenario_schedule.protocol_ids_for_day(
                self.clock.day_index(self.epoch),
            )
            pe.validate_protocol_ids(active_ids, context="rhythm active SOP set")
            ordered_ids = sorted(active_ids)
            self.engine.active_sop_ids = ordered_ids
            self.engine.active_sop_names = [
                name_by_id[pid]
                for pid in ordered_ids
            ]
        self.engine.step(export=False)
        self._note_shore_introductions(
            step_shore_introductions(
                work.epoch,
                self.engine,
                self.pathogen_profiles,
                self.rng,
                work.epoch_voyage,
            ),
        )
        step_infection_progression(
            self.engine,
            self.pathogen_profiles,
            self.tx_core.strain_registry,
            work.epoch,
            self.tx_core,
        )
        excluded_crew = (
            set(self.crew_exclusion.excluded_ids)
            if self.crew_exclusion is not None
            else set()
        )
        if not self.pathogen_profiles:
            self.tx_core.set_epoch_airborne_deposits(
                "_default", self.engine.last_epoch_airborne_deposits,
            )
        tracing, tx_events = self.tx_core.execute_transmission(
            epoch=work.epoch,
            agents=self.engine.agents,
            zone_pathogen_mass=self.engine.zone_pathogen_mass,
            hvac_downstream_zones=self.hvac_downstream,
            multi_pathogen_mass=(
                self.engine.multi_pathogen_mass if self.pathogen_profiles else None
            ),
            quarantined_ids=set(state.quarantined_ids),
            excluded_crew_ids=excluded_crew,
        )
        work.tracing_matrix = tracing
        work.tx_events = tx_events
        update_route_attribution(
            tx_events,
            state.infections_by_dominant_route,
            state.infection_dose_share_by_route,
            state.infection_route_ledger_by_agent,
            state.infection_supply_dose_by_agent,
        )
        # Cumulative totals, not deltas: copy the core's running counters so a
        # multi-epoch run reports the same totals the core holds.
        state.sanitary_activity = dict(self.tx_core.sanitary_telemetry)
        state.room_air_witness = self.tx_core.room_air_witness()
        state.exposure_cap_status = self.tx_core.exposure_cap_echo()
        self._transport_airborne_pools()
        self._transport_hazard_source_pools()
        if self.pathogen_profiles and self.enable_dual_signal:
            work.zone_microflora_shifts = compute_zone_microflora_shifts(
                self.engine.agents, self.pathogen_profiles, work.cfg,
            )

    def _transport_airborne_pools(self) -> None:
        """Move aggregate or per-pathogen airborne pools through CONTAM."""
        if self.contam_engine is None:
            return
        if self.pathogen_pool_transport == "airflow" and self.pathogen_profiles:
            tx_core = self.tx_core
            for pathogen_id in self.pathogen_profiles:
                pre = self.engine.get_pathogen_zone_mass(pathogen_id)
                block_in = pre
                shares_by_block: dict[str, dict[str, float]] = {}
                if tx_core is not None:
                    block_in = fold_stateroom_mass(pre, tx_core.compartment_parent)
                    shares_by_block = tx_core.stateroom_air_shares_by_block()
                masses = self.contam_engine.transport_step(
                    block_in,
                    natural_decay_rate=0.0,
                )
                if shares_by_block:
                    masses = partition_block_air(
                        pre,
                        masses,
                        shares_by_block,
                        {
                            block: self.contam_engine.zone_specific_outflow_rate(block)
                            for block in shares_by_block
                        },
                        self.clock.hours_per_epoch,
                    )
                self.engine.set_pathogen_zone_mass(pathogen_id, masses)
            return
        self.engine.zone_pathogen_mass = self.contam_engine.transport_step(
            self.engine.zone_pathogen_mass,
        )

    def _transport_hazard_source_pools(self) -> None:
        """Step armed substances' env pools through the armed transport.

        The declaration layer is transport-agnostic: whichever engine
        ``build_transport_engine`` resolved (native airflow or ContamX)
        carries the pool, identically to pathogen airborne mass. A
        substance declaring ``transport: "none"`` keeps a standing field.
        """
        model = self.hazard_model
        if model is None or self.contam_engine is None or self.tx_core is None:
            return
        for pid, pool in self.tx_core.env_contamination.items():
            if not model.transport_armed(pid) or not pool:
                continue
            self.tx_core.env_contamination[pid] = dict(
                self.contam_engine.transport_step(
                    dict(pool), natural_decay_rate=0.0,
                ),
            )

    def _step_export_truth(self, work: _EpochWork) -> None:
        assert self.engine is not None
        engine_payload = self.engine._export_payload()
        work.agents, work.spaces = engine_payload_to_schema(
            engine_payload,
            work.state.isolated_ids,
            work.state.quarantined_ids,
            work.state.quarantine_refusers,
            pathogen_profiles=self.pathogen_profiles,
        )
        if self.chronic_assignments:
            apply_chronic_severity_escalation(work.agents, self.engine, self.rng)
        work.payload = make_ground_truth(
            epoch=work.epoch, agents=work.agents, spaces=work.spaces,
        )
        gt_path = self.run_spec.telemetry.ground_truth if self.run_spec.telemetry else None
        if not self.run_spec.write_ground_truth:
            work.truth = work.payload
        elif gt_path:
            write_ground_truth(work.payload, path=gt_path)
            work.truth = read_ground_truth(path=gt_path)
            assert work.truth is not work.payload, "Shared-memory leak!"
        else:
            write_ground_truth(work.payload)
            work.truth = read_ground_truth()
            assert work.truth is not work.payload, "Shared-memory leak!"
        work.wearable_result = step_wearable_monitoring(
            work.epoch, self.engine, self.wearable_monitor, self.wearable_modality,
            work.truth, self.pathogen_profiles,
        )

    def _step_information(self, work: _EpochWork) -> None:
        dr = work.dr
        if dr is None:
            return
        conf_rate = len(work.state.quarantined_ids) / max(1, len(work.agents))
        agent_classes = {
            int(a["agent_id"]): a.get("agent_class", "unknown") for a in work.agents
        }
        if self.run_spec.history_retention == "compact":
            dr.contact_graph.update_grouped(
                work.agents, work.tracing_matrix.to_dict(),
                dr.class_matrix, agent_classes=agent_classes,
            )
            work.information_state = dr.information_engine.step_grouped(
                dr.contact_graph,
                agent_classes,
                work.state.trigger_status,
                conf_rate,
            )
        else:
            dr.contact_graph.update(
                work.agents, work.tracing_matrix.to_dict(),
                dr.class_matrix, agent_classes=agent_classes,
            )
            work.information_state = dr.information_engine.step(
                dr.contact_graph.agent_adjacency,
                agent_classes,
                work.state.trigger_status,
                conf_rate,
            )
        if dr.stackelberg is None:
            return
        pop_envelope = _filter_declared_reporting_overrides(
            dr.stackelberg.solve_population(
                work.epoch,
                {
                    "epoch": work.epoch,
                    "agents": work.agents,
                    "summary": self._build_summary(work.agents, syn_result=None),
                    "trigger_status": work.state.trigger_status,
                    "high_traffic_zones": self.high_traffic,
                },
                work.information_state,
                self.decision_experience,
            ),
            work.agents,
            self.pathogen_profiles,
        )
        pop_applied = apply_action_envelope(
            pop_envelope,
            work.state,
            work.cfg,
            dr.decision_ctx,
            set(self.zone_names),
        )
        work.applied = _merge_applied(work.applied, pop_applied)

    def _step_surveillance(self, work: _EpochWork) -> None:
        from crusher_labs.clinical_presentation import apply_noise_syndromes_to_agents

        beliefs = _beliefs_from_information(work.information_state)
        if surveillance_is_active(work.epoch, work.cfg, self.clock):
            work.syn_result = work.syndromic.query_ground_truth(
                work.truth,
                behavioral_overrides=work.state.agent_behavioral_overrides,
                information_beliefs=beliefs,
                chronic_behavioral_mods=self.chronic_behavioral_mods,
                include_episode_telemetry=(
                    work.epoch + 1 >= self.num_epochs
                ),
                # Surveillance runs before escalation, so this is the prior
                # epoch's recognition state by design.
                outbreak_recognized=(
                    STATUS_RANK.get(work.state.trigger_status, 0)
                    >= STATUS_RANK[STATUS_SUSPECTED]
                ),
            )
            self._consume_caregiver_stamps(work.syn_result["sick_call_agents"])
            work.cascade_result = step_diagnostic_cascade(
                work.epoch, work.state, work.agents, work.syn_result,
                work.wearable_result, self.obs,
                wearable_monitor=self.wearable_monitor,
                syndromic=work.syndromic,
                cfg=work.cfg,
                clock=self.clock,
            )
        else:
            work.syn_result = inactive_syndromic_result(
                work.epoch, n_agents=len(work.agents),
            )
            work.cascade_result = None
        apply_noise_syndromes_to_agents(
            work.agents,
            work.syn_result,
            work.cfg.get("fred_behavior", {}).get("healthy_noise_categories"),
        )
        step_cascade_cost_accounting(work.epoch, self.proto_ctx, work.cascade_result)

        work.rdt_result = work.rdt.query_ground_truth(
            work.truth, sick_call_ids=work.syn_result["sick_call_agents"],
        )
        if work.dr is not None:
            compact_counts = (
                work.dr.contact_graph.degree_counts()
                if self.run_spec.history_retention == "compact"
                else None
            )
            work.dr.lived_store.update(
                work.epoch, work.agents, work.syn_result,
                [], work.state.quarantined_ids, work.state.isolated_ids,
                work.dr.contact_graph.agent_adjacency,
                work.wearable_result, work.dr.profiles,
                contact_counts=compact_counts,
            )
        if work.syn_result is None:
            return
        gi_spec, gi_rng = self._resolve_gi_specificity(work.cfg)
        update_ever_reported_ids(
            work.agents,
            work.syn_result,
            work.state.ever_reported_ids,
            work.state.ever_reported_noise_ids,
            ever_genuine_reported_ids=work.state.ever_genuine_reported_ids,
            gi_specificity=gi_spec,
            gi_noise_misclassification_ids=work.state.ever_gi_noise_misclassification_ids,
            rng=gi_rng,
        )
        work.state.ever_age_eligible_ids.update(
            int(aid) for aid in work.syn_result.get("age_eligible_ids", ())
        )
        reported_rates = compute_group_rates_for_ids(
            work.agents, work.state.ever_reported_ids,
        )
        work.state.vsp_reported_case_fraction = reported_rates["passenger"]
        if self.disembarkation_controller is not None:
            self.disembarkation_controller.apply_epoch(
                work.epoch, self.clock, self.engine.agents, work.syndromic,
            )

    def _consume_caregiver_stamps(self, sick_call_ids: list[int]) -> None:
        """Clear a caregiver stamp once the episode that prompted it ends.

        NORO-CAREGIVER-01: the stamp persists across epochs until the
        host reports through any channel or stops being symptomatic;
        a fresh emesis episode re-stamps it. Leftover stamps cannot
        leak into a later illness.
        """
        reported = set(sick_call_ids or ())
        for agent in self.engine.agents:
            if agent.caregiver_report_due_epoch is None:
                continue
            if agent.agent_id in reported or not agent.is_symptomatic:
                agent.caregiver_report_due_epoch = None

    def _query_pcr_seq(self, work: _EpochWork) -> None:
        overrides = work.cfg.get("_picard_epoch_overrides", {})
        pcr_cadence = overrides.get(
            "pcr_cadence", work.cfg.get("targeted_pcr", {}).get("cadence", 4),
        )
        seq_cadence = overrides.get(
            "sequencing_cadence", work.cfg.get("sequencing", {}).get("cadence", 8),
        )
        verify_zones = [
            str(q["zone"]) for q in work.state.verification_test_queue
            if int(q.get("epoch", 0)) <= work.epoch
        ]
        work.state.verification_test_queue = [
            q for q in work.state.verification_test_queue
            if int(q.get("epoch", 0)) > work.epoch
        ]
        if not work.cfg.get("observation", {}).get("enabled", True):
            return
        status_rank = STATUS_RANK.get(work.state.trigger_status, 0)
        if status_rank >= STATUS_RANK[STATUS_CONFIRMED]:
            wipe = list(dict.fromkeys(self.zone_names + verify_zones))
            work.pcr_result = work.pcr.query_ground_truth(
                work.truth, surface_wipe_zones=wipe,
            )
        elif status_rank >= STATUS_RANK[STATUS_ALERT]:
            wipe = list(dict.fromkeys(self.high_traffic + verify_zones))
            work.pcr_result = work.pcr.query_ground_truth(
                work.truth, surface_wipe_zones=wipe,
            )
        elif work.epoch % int(pcr_cadence) == 0:
            if verify_zones:
                work.pcr_result = work.pcr.query_ground_truth(
                    work.truth, surface_wipe_zones=verify_zones,
                )
            else:
                work.pcr_result = work.pcr.query_ground_truth(work.truth)
        if work.epoch % int(seq_cadence) == 0:
            work.seq_result = work.seq.query_ground_truth(
                work.truth, zone_microflora_shifts=work.zone_microflora_shifts,
            )

    def _step_labs(self, work: _EpochWork) -> None:
        self._query_pcr_seq(work)
        work.observations = run_observation_sampling(
            work.epoch, self.obs, work.agents, work.spaces,
            ZoneContext(
                zone_names=self.zone_names,
                zone_volumes=self.zone_volumes,
                zone_microflora_shifts=work.zone_microflora_shifts,
                high_traffic=self.high_traffic,
            ),
            work.state.trigger_status, work.syn_result,
            self.engine, self.pathogen_profiles, work.cfg,
            strain_registry=(
                None if self.tx_core is None else self.tx_core.strain_registry
            ),
            tx_core=self.tx_core,
        )
        results = work.observations
        work.air_results = results.air
        work.swab_results = results.swab
        work.ww_results = results.ww
        work.clin_rdt_results = results.clin_rdt
        work.clin_qpcr_results = results.clin_qpcr
        work.clin_microbio_results = results.clin_microbio
        work.long_read_results = results.long_read
        work.long_read_ordered_count = results.long_read_ordered_count
        work.wastewater_ht_result = results.wastewater_ht
        self._attach_surface_strain_recovery(work)

    def _recover_zone_surface_strains(
        self,
        work: _EpochWork,
        zone_name: str,
        swab: dict[str, Any],
    ) -> None:
        recovered_mass = float(swab.get("recovered_mass", 0.0))
        aggregate = float(self.tx_core.zone_surface_mass(zone_name))
        if recovered_mass <= 0.0 or aggregate <= 0.0:
            return
        by_pathogen: dict[str, dict[str, float]] = {}
        for pathogen_id in self.pathogen_profiles:
            mixture_row = self._recover_pathogen_surface_mixture(
                work, zone_name, pathogen_id, recovered_mass, aggregate,
            )
            if mixture_row is not None:
                by_pathogen[pathogen_id] = mixture_row
        if by_pathogen:
            swab["strain_recovery"] = by_pathogen

    def _recover_pathogen_surface_mixture(
        self,
        work: _EpochWork,
        zone_name: str,
        pathogen_id: str,
        recovered_mass: float,
        aggregate: float,
    ) -> dict[str, float] | None:
        composition = self.tx_core.zone_surface_lineage_masses(
            pathogen_id, zone_name,
        )
        pathogen_mass = sum(composition.values())
        if pathogen_mass <= 0.0:
            return None
        epochs = self.tx_core.zone_surface_epochs_since_deposition(
            pathogen_id, zone_name, work.epoch,
        )
        if not composition or epochs is None:
            return None
        pathogen_share = min(pathogen_mass / aggregate, 1.0)
        sampled = recovered_mass * pathogen_share
        mixture = recover_surface_mixture(
            sampled,
            composition,
            surface_type=self.zone_types.get(zone_name, ""),
            epochs_since_deposition=epochs,
            config=self.surface_recovery_config,
            rng=self.surface_recovery_rng,
            clock=self.clock,
        )
        return mixture.as_row()

    def _attach_surface_strain_recovery(self, work: _EpochWork) -> None:
        """Attach conserved lineage payloads without changing swab fields."""
        if (
            self.surface_recovery_config is None
            or self.surface_recovery_rng is None
            or self.tx_core is None
        ):
            return
        for zone_name, swab in work.swab_results.items():
            self._recover_zone_surface_strains(work, zone_name, swab)

    def _log_pending_escalation(
        self,
        work: _EpochWork,
        prev_status: str,
        new_pending: dict[str, Any] | None,
    ) -> None:
        if new_pending is None or prev_status != work.state.trigger_status:
            return
        pending_to = new_pending.get("to")
        already = any(
            e.get("pending_to") == pending_to
            and e.get("epoch_triggered") == new_pending.get("epoch_triggered")
            for e in work.state.escalation_log
        )
        if already:
            return
        work.state.escalation_log.append({
            "epoch": work.epoch,
            "from": work.state.trigger_status,
            "to": pending_to,
            "pending": True,
            "pending_to": pending_to,
            "epoch_triggered": new_pending.get("epoch_triggered"),
        })

    def _step_escalation(self, work: _EpochWork) -> None:
        update_ever_infected_ids(work.agents, work.state.ever_infected_ids)
        # Keep ground-truth ever_ill_ids telemetry populated while escalation
        # reads strictly observable ever_reported_ids (ADV-015).
        from orchestrator_init import update_ever_ill_ids

        update_ever_ill_ids(work.agents, work.state.ever_ill_ids)
        n_confirmed = update_cumulative_confirmed_cases(
            work.clin_qpcr_results, work.clin_rdt_results,
            work.state.cumulative_confirmed_case_ids,
        )
        work.prev_status = work.state.trigger_status
        new_status, new_pending, _rates = check_escalation(
            work.state.trigger_status, work.syn_result, work.pcr_result, work.cfg,
            agents=work.agents,
            ever_reported_ids=work.state.ever_reported_ids,
            cumulative_confirmed_cases=n_confirmed,
            epoch=work.epoch,
            escalation_pending=work.state.escalation_pending,
            respiratory_mode=pathogen_profiles_are_respiratory(self.pathogen_profiles),
            clock=self.clock,
        )
        work.state.escalation_pending = new_pending
        work.state.trigger_status = new_status
        if work.state.trigger_status != work.prev_status:
            work.state.escalation_log.append({
                "epoch": work.epoch,
                "from": work.prev_status,
                "to": work.state.trigger_status,
            })
            if self.obs.lab_notebook_enabled:
                self.obs.notebook.log_trigger_transition(
                    work.epoch, work.prev_status, work.state.trigger_status,
                )
        else:
            self._log_pending_escalation(work, work.prev_status, new_pending)
        work.stoplights = compute_stoplights(
            work.air_results, work.swab_results, work.ww_results,
            work.clin_rdt_results, work.clin_qpcr_results, work.clin_microbio_results,
            wearable_result=work.wearable_result,
            syndromic_result=work.syn_result,
            long_read_results=work.long_read_results,
            cfg=work.cfg,
            population_size=len(work.agents),
        )

    def _step_command(self, work: _EpochWork) -> None:
        dr = work.dr
        if dr is None:
            return
        for msg in dr.decision_ctx.sop_announcements + dr.lived_store.sop_announcements:
            dr.information_engine.seed_public_message(msg)
        dr.information_engine.reputation.on_corporate_stance(
            dr.decision_ctx.corporate_communication_stance,
        )
        if dr.stackelberg is None:
            return
        eligible = eligible_protocol_ids(
            self.proto_ctx.standing_protocols, work.stoplights,
            trigger_status=work.state.trigger_status,
        )
        cmd_applied = apply_action_envelope(
            dr.stackelberg.solve_command_medical(
                work.epoch,
                {
                    "epoch": work.epoch,
                    "agents": work.agents,
                    "trigger_status": work.state.trigger_status,
                    "summary": self._build_summary(work.agents, work.syn_result),
                    "reactive_protocols": {"stoplights": work.stoplights},
                    "observation_engine": {
                        "air_sniffer": work.air_results,
                        "surface_swab": work.swab_results,
                    },
                    "cost_accounting": {
                        "operational_impact_cumulative": (
                            self.proto_ctx.cost_ledger.operational_impact_cumulative
                        ),
                    },
                    "high_traffic_zones": self.high_traffic,
                },
                dr.decision_ctx,
                dr.lived_store,
                work.information_state,
                dr.information_engine.reputation,
                dr.global_health_timeline,
                self.decision_experience,
                eligible,
            ),
            work.state,
            work.cfg,
            dr.decision_ctx,
            set(self.zone_names),
        )
        work.applied = _merge_applied(work.applied, cmd_applied)

    def _authorized_sop_ids(self, work: _EpochWork) -> list[str] | None:
        """Command's SOP authorization, with the scenario calendar's entries added.

        A scheduled protocol replays something that historically happened; it
        is an event fact, not a proposal the simulated command may decline.
        """
        authorized = work.dr.decision_ctx.authorized_sop_ids if work.dr else None
        if authorized is None:
            return None
        scheduled = self.scenario_schedule.protocol_ids & work.state.forced_protocol_ids
        return list(authorized) + sorted(scheduled - set(authorized))

    def _step_protocols(self, work: _EpochWork) -> None:
        reset_modifiers(
            self.contam_engine, self.tx_core, self.proto_ctx.original_filter_eff,
        )
        authorized = self._authorized_sop_ids(work)
        work.active_mods = self.proto_ctx.protocol_engine.evaluate_epoch(
            work.epoch,
            work.stoplights,
            forced_protocol_ids=work.state.forced_protocol_ids,
            authorized_sop_ids=authorized,
            cascade_context=build_cascade_context(work.state, work.cascade_result),
            trigger_status=work.state.trigger_status,
        )
        if authorized is not None:
            work.active_mods = filter_active_modifiers(work.active_mods, authorized)
        work.merged_mods = self.proto_ctx.protocol_engine.get_merged_modifiers(
            work.active_mods,
        )
        if self._ship_functions is not None:
            # Capacity writers contribute through the same merge an SOP does:
            # a lost-galley zone close and a protocol zone close compose with
            # identical semantics. Emitted last epoch, consumed this epoch.
            work.merged_mods = merge_capacity_modifiers(
                work.merged_mods,
                self._ship_functions.pending_modifiers,
                self.proto_ctx.protocol_engine._merge_modifier_value,
            )
        if self.tx_core is not None:
            # Armed or cleared every epoch, merged or not -- the meter must
            # see the falling edge to release the in-force reduction.
            self.tx_core.set_outbreak_disinfection(
                work.merged_mods.get("surface_disinfection_log10_reduction")
                if work.merged_mods else None,
                defer_pass=True,
            )
        if self.engine is not None:
            # CREW-MESS-01: same falling-edge contract — the meal-service
            # directive must clear when the order leaves merged_mods.
            apply_crew_meal_service(self.engine, work.merged_mods)
            # CREW-BERTH-01 / ADV-084: berthing/cohort directives carry the
            # same contract and reconcile against the exact resolved exempt IDs
            # (including sticky exempt_fraction draws) so working/confined
            # cabin cohorts match realized confinement 1:1.
            berth_exempt_ids = (
                resolve_confinement_exempt_ids(
                    [
                        {
                            "agent_id": int(a.agent_id),
                            "agent_class": str(getattr(a, "agent_class", "")),
                            "work_zone": getattr(a, "work_zone", None),
                        }
                        for a in self.engine.agents
                    ],
                    work.merged_mods,
                    work.state,
                    active_mods=work.active_mods,
                    run_seed=self.seed,
                    zone_types=self.zone_types,
                    zones=getattr(self.engine, "zones", None),
                )
                if (work.merged_mods or {}).get("crew_berthing")
                else None
            )
            apply_crew_berthing(
                self.engine,
                self.tx_core,
                work.merged_mods,
                exempt_ids=berth_exempt_ids,
            )
            apply_crew_work_cohorts(self.engine, work.merged_mods)
        if not work.merged_mods:
            return
        apply_hvac_modifiers(
            self.contam_engine, work.merged_mods, transmission_core=self.tx_core,
        )
        apply_transmission_modifiers(self.tx_core, work.merged_mods)
        if (
            "close_zones" in work.merged_mods
            or "close_zone_service_types" in work.merged_mods
        ):
            resolved_closed = apply_zone_closures(
                self.engine,
                work.merged_mods.get("close_zones") or [],
                close_zone_service_types=work.merged_mods.get(
                    "close_zone_service_types",
                ),
            )
            if resolved_closed:
                work.merged_mods["close_zones"] = resolved_closed

    def _step_ship_function_capacity(
        self,
        work: _EpochWork,
    ) -> dict[str, Any] | None:
        """Score declared ship functions on this epoch's settled crew state.

        Runs after confinement and the VSP duty exclusion have written the
        epoch's absent sets, so the read sees post-policy crew — the same
        state the OIS ledger above it consumes (spec §6). Writers land on
        slots engines already read; the modifier contributions merge at the
        top of the next epoch's protocol pass.
        """
        runner = self._ship_functions
        if runner is None or self.engine is None:
            return None
        symptomatic_ids = {
            int(a["agent_id"])
            for a in work.agents
            if agent_has_symptomatic_presentation(a)
        }
        return runner.step(
            hour=self.clock.hour_of_day(work.epoch),
            agents=self.engine.agents,
            symptomatic_ids=symptomatic_ids,
            state=work.state,
            tracker=self.crew_exclusion,
            merged_mods=work.merged_mods,
            engine=self.engine,
            tx_core=self.tx_core,
            clock=self.clock,
            zone_type_by_id=self.zone_types,
        )

    def _attach_strain_census(self, work: _EpochWork) -> None:
        """Record this epoch's lineage census, once per tracked pathogen.

        A census, not an event log: a mutating voyage mints a lineage per
        transmission, so the per-epoch carrier counts are what keeps a
        thousand-run campaign's telemetry finite. Absent entirely when strains
        are untracked, so a run without ``variant_surveillance`` writes the
        same record it always did — and it survives ``compact`` retention,
        because the census *is* the aggregate.
        """
        registry = None if self.tx_core is None else self.tx_core.strain_registry
        if registry is None or self.engine is None or not self.tx_core.strain_configs:
            return
        census: list[dict[str, Any]] = []
        for pathogen_id in sorted(self.tx_core.strain_configs):
            counts: dict[str, int] = {}
            for agent in self.engine.agents:
                for strain_id in agent.resident_strains(pathogen_id):
                    counts[strain_id] = counts.get(strain_id, 0) + 1
            snapshot = registry.take_snapshot(work.epoch, pathogen_id, counts)
            census.append(snapshot.to_telemetry())
        work.epoch_record["strain_census"] = census

    def _attach_decision_telemetry(self, work: _EpochWork) -> None:
        dr = work.dr
        if dr is None:
            return
        if self.run_spec.history_retention == "compact":
            dr.capture_sop_events(self.proto_ctx.protocol_engine, work.epoch)
            return
        dr.capture_sop_events(self.proto_ctx.protocol_engine, work.epoch)
        work.epoch_record.setdefault("reactive_protocols", {})["sop_events"] = (
            dr.sop_events_buffer
        )
        work.epoch_record["information_state"] = work.information_state
        if dr.decision_detail_telemetry and work.wearable_result:
            work.epoch_record["wearable_agent_snapshot"] = (
                work.wearable_result.get("agent_results", {})
            )
        for ag in work.epoch_record.get("agents", []):
            pid = dr.profiles.get(int(ag.get("agent_id", -1)))
            if pid:
                ag["profile_id"] = pid.profile_id
        work.epoch_record.setdefault("contact_tracing", {})["agent_adjacency"] = (
            dr.contact_graph.to_dict().get("agent_adjacency", {})
        )

    def _step_info_suppression(self, work: _EpochWork) -> None:
        """INFO-SUPPRESS-V1: suppression keyed on outbreak recognition.

        A parallel channel to the scheduled-SOP machinery: the info
        state latches when the escalation status reaches the declared
        trigger (plus the declared response delay) and never unlatches.
        Venue cancellation lands one-shot at arming; route scalars and
        the voluntary self-isolation offer apply every epoch while
        latched. Default OFF -- absent/disabled blocks return before
        touching anything, so the baseline consumes no draws.
        """
        spec = self._info_suppression
        if not spec.enabled:
            return
        if self._info_recognition_epoch is None:
            if (
                STATUS_RANK.get(work.state.trigger_status, 0)
                < spec.trigger_rank
            ):
                return
            self._info_recognition_epoch = work.epoch
            work.state.info_recognition_epoch = work.epoch
        if (
            work.epoch
            < self._info_recognition_epoch + spec.response_delay_epochs
        ):
            return
        if self._info_suppression_epoch is None:
            self._info_suppression_epoch = work.epoch
            work.state.info_suppression_epoch = work.epoch
            if spec.closed_zones:
                work.state.info_suppression_closed_zones = sorted(
                    self.engine.cancel_venues(spec.closed_zones)
                )
        for channel, scalar in spec.route_scalars.items():
            setattr(
                self.tx_core,
                channel,
                getattr(self.tx_core, channel) * scalar,
            )
        if spec.scope_role is not None:
            step_self_isolation(
                work.epoch, work.agents, work.state, work.syndromic,
                spec.scope_role,
                work.epoch - self._info_suppression_epoch,
            )

    def _step_record(self, work: _EpochWork) -> None:
        step_cost_accounting(
            work.epoch, self.proto_ctx,
            work.air_results, work.swab_results, work.ww_results,
            work.clin_rdt_results, work.clin_qpcr_results, work.clin_microbio_results,
        )
        step_long_read_cost_accounting(
            work.epoch, self.proto_ctx, work.long_read_ordered_count,
        )
        step_crew_duty_exclusion(
            work.epoch, work.agents, work.state, self.clock, self.crew_exclusion,
        )
        # Wear fatigue accrues on the engine's live agents, not the exported
        # dicts — it writes the agent-level fields the dicts are built from.
        step_ppe_fatigue(
            work.epoch, self.engine.agents, work.state, self.clock,
            self.ppe_fatigue,
        )
        # Presenting-sign detection (NORO-DETECT-01): emeses land earlier
        # this epoch in _step_biology, so the sign scan sees this epoch's
        # deposits; at clinic_wait 0 an observed sign is orderable the
        # same epoch it lands.
        step_presenting_sign_detection(
            work.epoch, self.engine, work.state, work.syndromic,
        )
        step_quarantine_confinement(
            work.epoch, work.agents, work.merged_mods, work.state.trigger_status,
            work.state, work.syndromic, active_mods=work.active_mods,
            run_seed=self.seed,
            zone_types=self.zone_types,
            zones=getattr(self.engine, "zones", None),
        )
        counter_defs = self.graph_cfg.get("infection_counters", [])
        work.counter_results = compute_infection_counters(
            work.agents,
            counter_defs,
            ever_reported_ids=work.state.ever_reported_ids,
        )
        step_counter_thresholds(
            work.epoch, work.agents, work.counter_results, counter_defs,
            work.state, work.syndromic,
            confinement_enabled=self.graph_cfg.get(
                "counter_confinement_enabled", True,
            ),
        )
        step_operational_impact_accounting(
            work.epoch, work.state, work.agents, work.merged_mods, self.proto_ctx,
            zone_type_by_id=self.zone_types,
        )
        work.function_capacity = self._step_ship_function_capacity(work)
        work.state.agent_behavioral_overrides.clear()
        if work.epoch + 1 >= self.num_epochs and self.tx_core is not None:
            # FOOD-COMMON-SOURCE-02: provisioned-lot objects still alive
            # at voyage end close on the final epoch's matrix as
            # ``end_reason: voyage_end``.
            self.tx_core._cs_close_voyage(work.epoch, work.tracing_matrix)
        # Role-checkpoint sidecar (read-only over the state ID sets, zero
        # draws): snapshot after surveillance + escalation closed the epoch.
        role_checkpoints.maybe_record(
            work.state, work.agents, epoch=work.epoch, cfg=work.cfg,
            hours_per_epoch=self.clock.hours_per_epoch,
        )
        work.epoch_record = record_epoch(
            EpochRecordRequest(
                epoch=work.epoch,
                trigger_status=work.state.trigger_status,
                agents=work.agents,
                spaces=work.spaces,
                engine=self.engine,
                contam_engine=self.contam_engine,
                pathogen_profiles=self.pathogen_profiles,
                zone_names=self.zone_names,
                zone_microflora_shifts=work.zone_microflora_shifts,
                syn_result=work.syn_result,
                rdt_result=work.rdt_result,
                pcr_result=work.pcr_result,
                seq_result=work.seq_result,
                tracing_matrix=work.tracing_matrix,
                state=work.state,
                obs=self.obs,
                active_mods=work.active_mods,
                merged_mods=work.merged_mods,
                stoplights=work.stoplights,
                epoch_cost=self.proto_ctx.cost_ledger.get_epoch_summary(work.epoch),
                cfg=work.cfg,
                observations=replace(work.observations, cascade=work.cascade_result),
                    wearable_result=work.wearable_result,
                    infection_counters=work.counter_results,
                    history_retention=self.run_spec.history_retention,
                    final_epoch=(work.epoch + 1 >= self.num_epochs),
                ),
        )
        if work.applied and self.run_spec.history_retention != "compact":
            work.epoch_record["decisions"] = work.applied
        if work.function_capacity is not None:
            work.epoch_record["function_capacity"] = work.function_capacity
        if work.epoch + 1 >= self.num_epochs:
            block = role_checkpoints.finalize_block(
                work.state, cfg=work.cfg,
                hours_per_epoch=self.clock.hours_per_epoch,
                clock_mode=self.clock.mode, num_epochs=self.num_epochs,
            )
            if block is not None:
                work.epoch_record["role_checkpoints"] = block
        if work.state.epoch_voyage is not None:
            work.epoch_record["voyage_epoch"] = work.state.epoch_voyage.to_telemetry()
        self._attach_decision_telemetry(work)
        self._attach_strain_census(work)
        work.state.simulation_history.append(work.epoch_record)
        self._observe_sentinel(
            work.epoch, work.agents, work.syn_result, work.cascade_result,
            work.wearable_result, work.long_read_results,
        )
        self._epoch = work.epoch
        if not self.display:
            return
        from orchestrator_display import print_progress
        total_spent = (
            self.proto_ctx.cost_ledger.starting_financial_usd
            - self.proto_ctx.cost_ledger.financial_balance
        )
        print_progress(
            work.epoch, self.num_epochs, work.state.trigger_status,
            len(work.active_mods), total_spent, work.prev_status,
        )

    @staticmethod
    def _build_summary(
        agents: list[dict[str, Any]],
        syn_result: dict[str, Any] | None,
    ) -> dict[str, Any]:
        from telemetry_buffer.agent_axes import (
            agent_has_symptomatic_presentation,
            resolve_agent_axes,
        )
        counts = {
            "sick_call_count": syn_result.get("sick_call_count", 0) if syn_result else 0,
            "susceptible": 0,
            "infected": 0,
            "recovered": 0,
            "immune": 0,
            "symptomatic": 0,
        }
        for ag in agents:
            inf, _, _ = resolve_agent_axes(ag)
            if inf in counts:
                counts[inf] += 1
            if agent_has_symptomatic_presentation(ag):
                counts["symptomatic"] += 1
        return counts

    def run(self, n_epochs: int | None = None) -> RunResult:
        if not self._initialized:
            self.initialize()
        target = n_epochs if n_epochs is not None else self.num_epochs
        while self._epoch + 1 < target:
            self.step()
        assert self.state is not None
        self._write_sentinel_line_list()
        self._write_lineage_census()
        return RunResult(
            num_epochs=target,
            final_trigger_status=self.state.trigger_status,
            history=list(self.state.simulation_history),
        )

    def finalize(self, *, display: bool | None = None) -> None:
        if not self._initialized or self.state is None:
            return
        show = self.display if display is None else display
        paths = self.run_spec.telemetry
        history_path = paths.simulation_history if paths else None
        logging_path = self.run_spec.logging_profile_path

        finalize_simulation(
            state=self.state,
            engine=self.engine,
            obs=self.obs,
            proto_ctx=self.proto_ctx,
            pathogen_profiles=self.pathogen_profiles,
            zone_names=self.zone_names,
            num_agents=len(self.engine.agents) if self.engine else 0,
            num_epochs=self.num_epochs,
            history_path=history_path,
            lab_notebook_path=paths.lab_notebook if paths else None,
            logging_profile_path=logging_path,
            display=show,
        )
        self._write_sentinel_line_list()
        self._write_lineage_census()
