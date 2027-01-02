"""
protocol_engine.py – Reactive Protocol Engine
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Evaluates standing protocols (SOPs) against LOW_FIDELITY stoplight
indicators at the end of each epoch.  When an instrument class trips a
trigger condition, the engine autonomously applies the designated
physics/behavior modifiers and debits costs from the CostLedger.

The engine re-derives stoplight levels from raw instrument results using
the same threshold functions as ``lab_notebook.py`` so it works regardless
of the configured fidelity tier.
"""

from __future__ import annotations

import math
import os
from typing import Any

from crusher_labs.cost_ledger import CATEGORY_INTERVENTION, CostLedger
from crusher_labs.stoplight import (
    DEFAULT_NOISE_AMBER_FWER,
    DEFAULT_NOISE_RED_FWER,
    DEFAULT_RDT_AMBER_FWER,
    DEFAULT_RDT_AMBER_POSITIVE_COUNT,
    DEFAULT_RDT_RED_FWER,
    DEFAULT_RDT_RED_POSITIVE_COUNT,
    aggregate_stoplight_max,
    expected_rdt_false_positives_per_epoch,
    expected_syndromic_noise_per_epoch,
    meets_threshold,
    resolve_fwer_alpha,
    resolve_rdt_specificity,
    resolve_voyage_fwer_epochs,
    stoplight_from_anomaly,
    stoplight_from_ct,
    stoplight_from_disruption,
    stoplight_from_long_read_verification,
    stoplight_from_rdt,
    stoplight_from_rdt_cluster,
    stoplight_from_sick_call_count,
    stoplight_from_wearable_agent,
    stoplight_from_wearable_fleet_rates,
)
from engines.sim_clock import SimClock, config_epochs_for_hours
from simulation_utils.paths import load_validated_json

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WEARABLE_AGENT_INSTRUMENT = "wearable_physiological_monitor"
WEARABLE_FLEET_INSTRUMENT = "wearable_fleet_monitor"
DETECTION_ESCALATION_INSTRUMENT = "detection_escalation"


# ── Compute stoplight arrays from instrument results ─────────────────────

def _default_wearable_fleet_thresholds(
    cfg: dict[str, Any] | None,
) -> dict[str, float]:
    """Resolve fleet wearable rate thresholds from config."""
    wm = (cfg or {}).get("wearable_monitoring", {})
    thresholds = wm.get("stoplight_thresholds", {})
    return {
        "amber_fever_rate": float(thresholds.get("fleet_fever_rate_amber", 0.03)),
        "red_fever_rate": float(thresholds.get("fleet_fever_rate_red", 0.08)),
        "amber_anomaly_rate": float(thresholds.get("fleet_anomaly_rate_amber", 0.05)),
        "red_anomaly_rate": float(thresholds.get("fleet_anomaly_rate_red", 0.12)),
    }


def _default_detection_mode_thresholds(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """Resolve integrated detection-mode thresholds from config."""
    cfg_map = cfg or {}
    esc = cfg_map.get("escalation") or {}
    modes = esc.get("detection_modes") or {}
    syndromic = modes.get("syndromic") or {}
    amber_rate = syndromic.get("amber_sick_call_rate")
    red_rate = syndromic.get("red_sick_call_rate")
    return {
        "syndromic_amber": int(syndromic.get("amber_sick_call_count", 2)),
        "syndromic_red": int(syndromic.get("red_sick_call_count", 5)),
        "syndromic_amber_rate": float(amber_rate) if amber_rate is not None else None,
        "syndromic_red_rate": float(red_rate) if red_rate is not None else None,
        "complement_normalized": bool(syndromic.get("complement_normalized", False)),
        "amber_noise_fwer": resolve_fwer_alpha(
            syndromic, "amber_noise_fwer", DEFAULT_NOISE_AMBER_FWER,
        ),
        "red_noise_fwer": resolve_fwer_alpha(
            syndromic, "red_noise_fwer", DEFAULT_NOISE_RED_FWER,
        ),
        "voyage_fwer_epochs": resolve_voyage_fwer_epochs(
            syndromic, fallback_mapping=esc, cfg=cfg_map,
        ),
    }


def compute_wearable_stoplights(
    wearable_result: dict[str, Any] | None,
    cfg: dict[str, Any] | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Derive per-agent and fleet wearable stoplights.

    Returns ``(agent_lights, fleet_lights)`` where fleet uses key ``fleet``.
    """
    if not wearable_result:
        return {}, {}

    fleet_thresholds = _default_wearable_fleet_thresholds(cfg)
    agent_lights: dict[str, str] = {}
    for aid, data in wearable_result.get("agent_results", {}).items():
        agent_lights[str(aid)] = stoplight_from_wearable_agent(
            fever=bool(data.get("fever", False)),
            anomaly_count=int(data.get("anomaly_count", 0)),
        )

    fleet = wearable_result.get("fleet_summary", {})
    fleet_level = stoplight_from_wearable_fleet_rates(
        float(fleet.get("fever_rate", 0.0)),
        float(fleet.get("anomaly_rate", 0.0)),
        **fleet_thresholds,
    )
    return agent_lights, {"fleet": fleet_level}


def _resolve_positive_int(
    mapping: dict[str, Any],
    key: str,
    default: int,
) -> int:
    raw = mapping.get(key)
    if raw is None or isinstance(raw, bool):
        return int(default)
    return max(1, int(raw))


def _observed_rdt_specificity(
    clin_rdt_results: dict[Any, dict[str, Any]] | None,
) -> float | None:
    """Return conservative minimum assay specificity carried by panel results."""
    if not clin_rdt_results:
        return None
    specs: list[float] = []
    for data in clin_rdt_results.values():
        if not isinstance(data, dict):
            continue
        raw = data.get("specificity")
        if raw is None or isinstance(raw, bool):
            continue
        val = float(raw)
        if not math.isnan(val) and 0.0 <= val <= 1.0:
            specs.append(val)
    return min(specs) if specs else None


def _resolve_screened_count(
    syndromic_result: dict[str, Any] | None,
    clin_rdt_results: dict[Any, dict[str, Any]] | None = None,
) -> int:
    """Resolve proactively screened healthy crew count for this epoch's RDTs."""
    syn_screened = len((syndromic_result or {}).get("crew_screening_ids") or ())
    if clin_rdt_results is None:
        return syn_screened
    has_tag = any(
        isinstance(data, dict) and "crew_screening" in data
        for data in clin_rdt_results.values()
    )
    if has_tag:
        return sum(
            1
            for data in clin_rdt_results.values()
            if isinstance(data, dict) and data.get("crew_screening")
        )
    return min(len(clin_rdt_results), syn_screened)


def _spontaneous_sick_call_count(syndromic_result: dict[str, Any] | None) -> int:
    """Return spontaneous sick calls excluding proactively screened healthy crew."""
    syn = syndromic_result or {}
    total = int(syn.get("sick_call_count", 0))
    screened = len(syn.get("crew_screening_ids") or ())
    return max(0, total - screened)


def _default_rdt_stoplight_thresholds(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """Resolve clinical RDT cluster stoplight FWER settings from config (ADV-088)."""
    cfg_map = cfg or {}
    rdt_cfg = cfg_map.get("clinical_rdt") or {}
    esc = cfg_map.get("escalation") or {}
    esc_modes = esc.get("detection_modes") or {}
    esc_rdt = esc_modes.get("clinical_rdt") or {}
    rdt_stop = dict(rdt_cfg.get("stoplight") or {})
    rdt_stop.update(esc_rdt)
    return {
        "complement_normalized": bool(rdt_stop.get("complement_normalized", False)),
        "amber_positive_count": _resolve_positive_int(
            rdt_stop, "amber_positive_count", DEFAULT_RDT_AMBER_POSITIVE_COUNT,
        ),
        "red_positive_count": _resolve_positive_int(
            rdt_stop, "red_positive_count", DEFAULT_RDT_RED_POSITIVE_COUNT,
        ),
        "amber_noise_fwer": resolve_fwer_alpha(
            rdt_stop, "amber_noise_fwer", DEFAULT_RDT_AMBER_FWER,
        ),
        "red_noise_fwer": resolve_fwer_alpha(
            rdt_stop, "red_noise_fwer", DEFAULT_RDT_RED_FWER,
        ),
        "voyage_fwer_epochs": resolve_voyage_fwer_epochs(
            rdt_stop, fallback_mapping=esc, cfg=cfg_map,
        ),
        "specificity": resolve_rdt_specificity(cfg_map),
    }


def _resolve_rdt_cluster_stoplight(
    positive_count: int,
    cfg: dict[str, Any] | None,
    population_size: int | None,
    *,
    specificity_override: float | None = None,
    screened_count: int = 0,
) -> str | None:
    """Return FWER-calibrated RDT cluster stoplight, or ``None`` in legacy mode."""
    rdt_params = _default_rdt_stoplight_thresholds(cfg)
    if not rdt_params["complement_normalized"]:
        return None
    effective_spec = (
        float(specificity_override)
        if specificity_override is not None
        else rdt_params["specificity"]
    )
    expected_fp = expected_rdt_false_positives_per_epoch(
        cfg,
        population_size,
        specificity=effective_spec,
        screened_count=screened_count,
    )
    return stoplight_from_rdt_cluster(
        positive_count,
        amber_threshold=rdt_params["amber_positive_count"],
        red_threshold=rdt_params["red_positive_count"],
        population_size=population_size,
        expected_false_positives=expected_fp,
        noise_amber_fwer=rdt_params["amber_noise_fwer"],
        noise_red_fwer=rdt_params["red_noise_fwer"],
        voyage_epochs=rdt_params["voyage_fwer_epochs"],
    )


def _resolve_population_size(
    population_size: int | None,
    syndromic_result: dict[str, Any] | None,
) -> int | None:
    if population_size is not None:
        return int(population_size)
    syn = syndromic_result or {}
    raw_pop = syn.get("population_size", syn.get("total_agents"))
    return int(raw_pop) if raw_pop is not None else None


def _expected_syndromic_noise(
    mode_thresholds: dict[str, Any],
    population_size: int | None,
    cfg: dict[str, Any] | None,
) -> float | None:
    """Expected healthy noise sick calls per epoch when complement-normalized."""
    if not mode_thresholds.get("complement_normalized"):
        return None
    return expected_syndromic_noise_per_epoch(cfg, population_size)


def compute_detection_escalation_stoplights(
    base_lights: dict[str, dict[str, str]],
    syndromic_result: dict[str, Any] | None,
    wearable_result: dict[str, Any] | None,
    cfg: dict[str, Any] | None = None,
    *,
    population_size: int | None = None,
    rdt_specificity: float | None = None,
    rdt_screened_count: int | None = None,
) -> dict[str, str]:
    """Integrate syndromic, wearable, environmental, and clinical detection modes.

    Each mode contributes one stoplight used by escalation-category SOPs that
    require multiple concurrent detection signals (``min_modes_affected``).
    """
    mode_thresholds = _default_detection_mode_thresholds(cfg)
    modes: dict[str, str] = {}

    syn = syndromic_result or {}
    sick_calls = _spontaneous_sick_call_count(syndromic_result)
    pop = population_size
    if pop is None:
        raw_pop = syn.get("population_size", syn.get("total_agents"))
        pop = int(raw_pop) if raw_pop is not None else None
    modes["syndromic"] = stoplight_from_sick_call_count(
        sick_calls,
        amber_threshold=mode_thresholds["syndromic_amber"],
        red_threshold=mode_thresholds["syndromic_red"],
        population_size=pop,
        amber_rate=mode_thresholds["syndromic_amber_rate"],
        red_rate=mode_thresholds["syndromic_red_rate"],
        expected_noise_count=_expected_syndromic_noise(mode_thresholds, pop, cfg),
        noise_amber_fwer=mode_thresholds["amber_noise_fwer"],
        noise_red_fwer=mode_thresholds["red_noise_fwer"],
        voyage_epochs=mode_thresholds["voyage_fwer_epochs"],
    )

    agent_wearable, fleet_wearable = compute_wearable_stoplights(wearable_result, cfg)
    if agent_wearable:
        modes["wearable_individual"] = aggregate_stoplight_max(list(agent_wearable.values()))
    else:
        modes["wearable_individual"] = "GREEN"
    modes["wearable_fleet"] = fleet_wearable.get("fleet", "GREEN")

    env_levels: list[str] = []
    for instrument in (
        "continuous_air_sampler",
        "targeted_surface_swab",
        "wastewater_sequencing_grid",
    ):
        env_levels.extend(base_lights.get(instrument, {}).values())
    modes["environmental"] = aggregate_stoplight_max(env_levels)

    clinical_levels: list[str] = []
    rdt_entries = base_lights.get("clinical_rdt", {})
    rdt_pos_count = sum(1 for lvl in rdt_entries.values() if lvl != "GREEN")
    eff_screened = (
        _resolve_screened_count(syndromic_result)
        if rdt_screened_count is None
        else int(rdt_screened_count)
    )
    rdt_cluster = _resolve_rdt_cluster_stoplight(
        rdt_pos_count,
        cfg,
        pop,
        specificity_override=rdt_specificity,
        screened_count=eff_screened,
    )
    if rdt_cluster is not None:
        clinical_levels.append(rdt_cluster)
    else:
        clinical_levels.extend(rdt_entries.values())
    for instrument in (
        "clinical_qpcr",
        "clinical_microbiology",
        "long_read_verification_sequencing",
    ):
        clinical_levels.extend(base_lights.get(instrument, {}).values())
    modes["clinical"] = aggregate_stoplight_max(clinical_levels)

    return modes


def compute_stoplights(
    air_results: dict[str, dict[str, Any]],
    swab_results: dict[str, dict[str, Any]],
    ww_results: dict[str, dict[str, Any]],
    clin_rdt_results: dict[int, dict[str, Any]],
    clin_qpcr_results: dict[int, dict[str, Any]],
    clin_microbio_results: dict[int, dict[str, Any]],
    wearable_result: dict[str, Any] | None = None,
    syndromic_result: dict[str, Any] | None = None,
    long_read_results: dict[str, dict[str, Any]] | None = None,
    cfg: dict[str, Any] | None = None,
    *,
    population_size: int | None = None,
) -> dict[str, dict[str, str]]:
    """Derive per-zone and per-agent stoplight levels from raw instrument results.

    Returns::

        {
            "continuous_air_sampler": {"Bridge": "GREEN", "MedBay": "RED", ...},
            "targeted_surface_swab": {"Bridge": "GREEN", ...},
            "wastewater_sequencing_grid": {"Engine_Room": "AMBER", ...},
            "clinical_rdt": {<agent_id_str>: "GREEN"|"RED", ...},
            "clinical_qpcr": {<agent_id_str>: "GREEN"|"AMBER"|"RED", ...},
            "clinical_microbiology": {<agent_id_str>: "GREEN"|"AMBER"|"RED", ...},
            "wearable_physiological_monitor": {<agent_id_str>: ...},
            "wearable_fleet_monitor": {"fleet": "GREEN"|"AMBER"|"RED"},
            "detection_escalation": {mode: "GREEN"|"AMBER"|"RED", ...},
        }
    """
    lights: dict[str, dict[str, str]] = {}

    # Environmental instruments (keyed by zone)
    air_lights: dict[str, str] = {}
    for zone, data in air_results.items():
        air_lights[zone] = stoplight_from_ct(data.get("ct_value"), data.get("detected", False))
    lights["continuous_air_sampler"] = air_lights

    swab_lights: dict[str, str] = {}
    for zone, data in swab_results.items():
        swab_lights[zone] = stoplight_from_ct(data.get("ct_value"), data.get("detected", False))
    lights["targeted_surface_swab"] = swab_lights

    ww_lights: dict[str, str] = {}
    for zone, data in ww_results.items():
        anomaly = data.get("anomaly_score", 0.0)
        ww_lights[zone] = stoplight_from_anomaly(anomaly)
    lights["wastewater_sequencing_grid"] = ww_lights

    # Clinical instruments (keyed by agent id string)
    resolved_pop = _resolve_population_size(population_size, syndromic_result)
    rdt_pos_count = sum(1 for data in clin_rdt_results.values() if data.get("positive", False))
    observed_rdt_spec = _observed_rdt_specificity(clin_rdt_results)
    screened_count = _resolve_screened_count(syndromic_result, clin_rdt_results)
    rdt_cluster_level = _resolve_rdt_cluster_stoplight(
        rdt_pos_count,
        cfg,
        resolved_pop,
        specificity_override=observed_rdt_spec,
        screened_count=screened_count,
    )
    rdt_lights: dict[str, str] = {}
    for aid, data in clin_rdt_results.items():
        positive = bool(data.get("positive", False))
        if rdt_cluster_level is not None:
            rdt_lights[str(aid)] = rdt_cluster_level if positive else "GREEN"
        else:
            rdt_lights[str(aid)] = stoplight_from_rdt(positive)
    lights["clinical_rdt"] = rdt_lights

    qpcr_lights: dict[str, str] = {}
    for aid, data in clin_qpcr_results.items():
        qpcr_lights[str(aid)] = stoplight_from_ct(data.get("ct_value"), data.get("detected", False))
    lights["clinical_qpcr"] = qpcr_lights

    microbio_lights: dict[str, str] = {}
    for aid, data in clin_microbio_results.items():
        disruption = data.get("microflora_disruption_level", 0.0)
        microbio_lights[str(aid)] = stoplight_from_disruption(disruption)
    lights["clinical_microbiology"] = microbio_lights

    lr_lights: dict[str, str] = {}
    for req_id, data in (long_read_results or {}).items():
        lr_lights[str(req_id)] = stoplight_from_long_read_verification(data)
    if lr_lights:
        lights["long_read_verification_sequencing"] = lr_lights

    agent_wearable, fleet_wearable = compute_wearable_stoplights(wearable_result, cfg)
    if agent_wearable:
        lights[WEARABLE_AGENT_INSTRUMENT] = agent_wearable
    if fleet_wearable:
        lights[WEARABLE_FLEET_INSTRUMENT] = fleet_wearable

    lights[DETECTION_ESCALATION_INSTRUMENT] = compute_detection_escalation_stoplights(
        lights,
        syndromic_result,
        wearable_result,
        cfg,
        population_size=population_size,
        rdt_specificity=observed_rdt_spec,
        rdt_screened_count=screened_count,
    )

    return lights


# ── Protocol evaluation ──────────────────────────────────────────────────

class StandingProtocol:
    """A single SOP loaded from ``protocols.json``."""

    def __init__(
        self,
        config: dict[str, Any],
        *,
        clock: SimClock | None = None,
    ) -> None:
        self.protocol_id: str = config["protocol_id"]
        self.name: str = config["name"]
        self.description: str = config.get("description", "")
        self.trigger: dict[str, Any] = config["trigger"]
        self.modifiers: dict[str, Any] = config.get("modifiers", {})
        self.costs_per_epoch: dict[str, Any] = config.get("costs_per_epoch", {})
        self.activation_costs: dict[str, Any] = config.get("activation_costs", {})
        self.category: str = config.get("category", CATEGORY_INTERVENTION)
        self.required_cascade_tier: int | None = config.get("required_cascade_tier")
        # Organizational decision latency is authored in wall-clock hours.
        self.activation_delay_epochs = config_epochs_for_hours(
            config,
            "activation_delay_hours",
            "activation_delay_epochs",
            clock or SimClock.from_config({}),
        ) or 0
        # Minimum ship escalation status required (ALERT/SUSPECTED/CONFIRMED/LOCKDOWN)
        self.min_escalation_status: str | None = config.get("min_escalation_status")

    def escalation_gate_open(self, trigger_status: str | None) -> bool:
        """True when ship escalation level meets this SOP's minimum."""
        if not self.min_escalation_status:
            return True
        if trigger_status is None:
            return False
        from orchestrator_types import STATUS_RANK

        return STATUS_RANK.get(trigger_status, 0) >= STATUS_RANK.get(
            self.min_escalation_status, 0,
        )

    def is_triggered(
        self,
        stoplights: dict[str, dict[str, str]],
        cascade_context: dict[str, Any] | None = None,
        trigger_status: str | None = None,
    ) -> bool:
        """Check whether this protocol's trigger condition is met.

        When a ``required_cascade_tier`` is set and *cascade_context* is
        provided, the protocol only fires if enough agents have reached
        that tier in the cascade (or the cascade has unlocked this SOP
        via fleet escalation rules).

        When ``min_escalation_status`` is set, the ship must have reached
        that escalation level (post decision-latency) before the SOP can fire.
        """
        if not self.escalation_gate_open(trigger_status):
            return False

        if self.required_cascade_tier is not None and cascade_context is not None:
            tier_req = self.required_cascade_tier
            unlocked_sops = set(cascade_context.get("unlocked_sops", []))
            fleet_sops = set(cascade_context.get("fleet_sops_unlocked", []))
            tier_distribution = cascade_context.get("tier_distribution", {})

            if self.protocol_id in unlocked_sops or self.protocol_id in fleet_sops:
                pass  # cascade explicitly unlocked this SOP
            else:
                agents_at_tier = sum(
                    count for tid, count in tier_distribution.items()
                    if int(tid) >= tier_req
                )
                min_agents = self.trigger.get("min_agents_affected", 1)
                if agents_at_tier < max(min_agents, 1):
                    return False

        instrument_class = self.trigger.get("instrument_class", "")
        required_level = self.trigger.get("stoplight_level", "RED")
        instrument_lights = stoplights.get(instrument_class, {})

        if not instrument_lights:
            return False

        matching = sum(
            1 for light in instrument_lights.values()
            if meets_threshold(light, required_level)
        )

        if instrument_class == DETECTION_ESCALATION_INSTRUMENT:
            min_modes = self.trigger.get("min_modes_affected", 2)
            return matching >= min_modes

        min_zones = self.trigger.get("min_zones_affected", 0)
        min_agents = self.trigger.get("min_agents_affected", 0)
        required_count = max(min_zones, min_agents, 1)

        return matching >= required_count


class UnknownProtocolError(ValueError):
    """Raised when a caller references an SOP protocol_id not in the active catalog."""


class ProtocolEngine:
    """Evaluates standing protocols each epoch and tracks active state."""

    def __init__(
        self,
        protocols: list[StandingProtocol],
        ledger: CostLedger,
    ) -> None:
        self.protocols = protocols
        self.ledger = ledger
        self._active: dict[str, bool] = {p.protocol_id: False for p in protocols}
        self._activation_epoch: dict[str, int] = {}
        # Epoch when stoplight/force first became true (for activation_delay_hours)
        self._trigger_first_seen_epoch: dict[str, int | None] = {
            p.protocol_id: None for p in protocols
        }
        self.protocol_log: list[dict[str, Any]] = []

    def _may_debit_protocol(
        self,
        authorized: set[str] | None,
        pid: str,
        forced_on: bool,
    ) -> bool:
        return authorized is None or pid in authorized or forced_on

    def _activate_protocol(
        self,
        protocol: StandingProtocol,
        *,
        epoch: int,
        forced_on: bool,
        triggered: bool,
        may_debit: bool,
    ) -> dict[str, Any]:
        pid = protocol.protocol_id
        newly_activated = not self._active[pid]
        if newly_activated:
            self._active[pid] = True
            self._activation_epoch[pid] = epoch
            if may_debit and protocol.activation_costs:
                self.ledger.debit_protocol(
                    epoch=epoch,
                    protocol_id=pid,
                    protocol_name=protocol.name,
                    costs=protocol.activation_costs,
                    category=protocol.category,
                    is_activation=True,
                )
            self.protocol_log.append({
                "epoch": epoch,
                "protocol_id": pid,
                "name": protocol.name,
                "event": "ACTIVATED",
                "modifiers": protocol.modifiers,
                "forced": forced_on and not triggered,
            })

        if may_debit and protocol.costs_per_epoch:
            self.ledger.debit_protocol(
                epoch=epoch,
                protocol_id=pid,
                protocol_name=protocol.name,
                costs=protocol.costs_per_epoch,
                category=protocol.category,
                is_activation=False,
            )

        return {
            "protocol_id": pid,
            "name": protocol.name,
            "modifiers": protocol.modifiers,
            "newly_activated": newly_activated,
            "active_since_epoch": self._activation_epoch[pid],
            "forced": forced_on and not triggered,
        }

    def evaluate_epoch(
        self,
        epoch: int,
        stoplights: dict[str, dict[str, str]],
        forced_protocol_ids: set[str] | None = None,
        authorized_sop_ids: list[str] | None = None,
        cascade_context: dict[str, Any] | None = None,
        trigger_status: str | None = None,
    ) -> list[dict[str, Any]]:
        """Evaluate all protocols and return the list of active modifiers.

        Protocols activate when stoplight-triggered or listed in
        *forced_protocol_ids*. Costs debit only when authorized (if a CO
        subset is set) or when explicitly forced via command action.

        When *cascade_context* is provided, protocols with a
        ``required_cascade_tier`` are gated by the cascade engine's
        current state.

        ``activation_delay_hours`` defers modifier application after the
        first epoch the SOP becomes eligible (stoplight + escalation gate).
        Forced activations bypass the per-SOP delay.

        Returns a list of dicts, each containing:
        - ``protocol_id``, ``name``, ``modifiers``
        - ``newly_activated`` (True if just turned on this epoch)
        """
        active_modifiers: list[dict[str, Any]] = []
        forced = set(forced_protocol_ids) if forced_protocol_ids else set()
        authorized = set(authorized_sop_ids) if authorized_sop_ids is not None else None
        self.validate_protocol_ids(forced, context="forced_protocol_ids")
        if authorized is not None:
            self.validate_protocol_ids(authorized, context="authorized_sop_ids")

        for protocol in self.protocols:
            pid = protocol.protocol_id
            triggered = protocol.is_triggered(
                stoplights, cascade_context, trigger_status=trigger_status,
            )
            forced_on = pid in forced
            was_active = self._active[pid]
            if self._activation_due(protocol, epoch, triggered, forced_on):
                may_debit = self._may_debit_protocol(authorized, pid, forced_on)
                active_modifiers.append(
                    self._activate_protocol(
                        protocol,
                        epoch=epoch,
                        forced_on=forced_on,
                        triggered=triggered,
                        may_debit=may_debit,
                    ),
                )
            elif was_active:
                self._active[pid] = False
                self.protocol_log.append({
                    "epoch": epoch,
                    "protocol_id": pid,
                    "name": protocol.name,
                    "event": "DEACTIVATED",
                })

        return active_modifiers

    def _activation_due(
        self, protocol: StandingProtocol, epoch: int, triggered: bool, forced_on: bool,
    ) -> bool:
        """Forced activations bypass the timer without changing its state."""
        if forced_on:
            return True
        pid = protocol.protocol_id
        if not triggered:
            self._trigger_first_seen_epoch[pid] = None
            return False
        if self._trigger_first_seen_epoch[pid] is None:
            self._trigger_first_seen_epoch[pid] = epoch
        first_seen = self._trigger_first_seen_epoch[pid]
        return epoch >= int(first_seen) + max(0, int(protocol.activation_delay_epochs))

    def known_protocol_ids(self) -> frozenset[str]:
        """Return the exact set of protocol IDs loaded in this engine."""
        return frozenset(p.protocol_id for p in self.protocols)

    def validate_protocol_ids(
        self,
        protocol_ids: Any,
        *,
        context: str = "protocol reference",
    ) -> None:
        """Fail closed when *protocol_ids* contains any ID absent from the catalog."""
        if not protocol_ids:
            return
        known = self.known_protocol_ids()
        unknown = sorted({str(pid) for pid in protocol_ids} - known)
        if unknown:
            raise UnknownProtocolError(
                f"Unknown SOP protocol_id(s) in {context}: {unknown}; "
                f"valid IDs: {sorted(known)}"
            )

    def get_active_protocols(self) -> list[str]:
        """Return IDs of currently active protocols."""
        return [pid for pid, active in self._active.items() if active]

    @staticmethod
    def _merge_modifier_value(key: str, existing: Any, value: Any) -> Any:
        if isinstance(value, list):
            prev = existing if isinstance(existing, list) else [existing]
            return sorted(set(prev + value))
        if not isinstance(value, (int, float)):
            return value
        if "reduction" in key or "scalar" in key:
            return min(existing, value)
        if "override" in key or "multiplier" in key or "cap" in key:
            if "cap" in key:
                return min(existing, value)
            return max(existing, value)
        return max(existing, value)

    def get_merged_modifiers(
        self,
        active_modifiers: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Merge modifiers from all active protocols.

        For scalar modifiers, the most aggressive (highest/lowest as
        appropriate) value wins.  For list modifiers (e.g., ``close_zones``),
        values are unioned.
        """
        merged: dict[str, Any] = {}

        for entry in active_modifiers:
            mods = entry["modifiers"]
            for key, value in mods.items():
                if key not in merged:
                    merged[key] = value
                else:
                    merged[key] = self._merge_modifier_value(key, merged[key], value)

        return merged

    def generate_protocol_summary(self) -> dict[str, Any]:
        """Produce a summary of all protocol activations for reporting."""
        activations = [e for e in self.protocol_log if e["event"] == "ACTIVATED"]
        deactivations = [e for e in self.protocol_log if e["event"] == "DEACTIVATED"]
        return {
            "total_activations": len(activations),
            "total_deactivations": len(deactivations),
            "protocols_still_active": self.get_active_protocols(),
            "event_log": self.protocol_log,
        }


# ── Modifier application helpers ────────────────────────────────────────

def apply_hvac_modifiers(
    contam_engine: Any,
    merged_modifiers: dict[str, Any],
    transmission_core: Any = None,
) -> None:
    """Apply HVAC-related protocol modifiers to CONTAM and room-air clean-air removal."""
    if "hvac_filter_efficiency_override" not in merged_modifiers:
        return
    eff = merged_modifiers["hvac_filter_efficiency_override"]
    if contam_engine is not None:
        contam_engine.filter_efficiency = eff
    if transmission_core is not None and hasattr(
        transmission_core, "set_hvac_filter_efficiency",
    ):
        transmission_core.set_hvac_filter_efficiency(eff)


def apply_transmission_modifiers(
    transmission_core: Any,
    merged_modifiers: dict[str, Any],
) -> None:
    """Apply transmission-pathway scalars from protocol modifiers."""
    if transmission_core is None:
        return
    if "direct_contact_scalar" in merged_modifiers:
        transmission_core.direct_contact_scalar = merged_modifiers["direct_contact_scalar"]
    if "droplet_scalar" in merged_modifiers:
        transmission_core.droplet_scalar = merged_modifiers["droplet_scalar"]
    if "hvac_airborne_scalar" in merged_modifiers:
        transmission_core.hvac_airborne_scalar = merged_modifiers["hvac_airborne_scalar"]
    if "fomite_scalar" in merged_modifiers:
        transmission_core.fomite_scalar = merged_modifiers["fomite_scalar"]


def apply_crew_meal_service(
    engine: Any,
    merged_modifiers: dict[str, Any],
) -> None:
    """Apply the CREW-MESS-01 crew meal-service directive to the engine.

    The ``crew_meal_service`` modifier is a mapping carried on a
    confinement order (e.g. ``{"mode": "boxed"}``); it lives and dies with
    the order window like every other modifier. Called unconditionally —
    the engine must see the falling edge to release the directive, the
    same contract ``set_outbreak_disinfection`` documents.
    """
    if engine is None:
        return
    setter = getattr(engine, "set_crew_meal_directive", None)
    if setter is None:
        return
    block = (merged_modifiers or {}).get("crew_meal_service")
    setter(block if isinstance(block, dict) else None)


_SEMANTIC_ZONE_SELECTOR_PREFIXES = ("type:", "function:", "role:", "tag:")

_SEMANTIC_ZONE_FUNCTION_ALIASES: dict[str, frozenset[str]] = {
    "medical": frozenset({"medical", "medical_clinic", "medical_isolation"}),
    "medical_clinic": frozenset({"medical_clinic", "medical"}),
    "dining": frozenset({"dining", "dining_mdr", "dining_buffet", "dining_specialty"}),
    "food_service": frozenset({"galley", "dining", "dining_mdr", "dining_buffet", "dining_specialty", "crew_mess"}),
    "cabin": frozenset({"cabin", "cabin_passenger", "cabin_crew"}),
    "hotel": frozenset({"galley", "crew_service", "crew_mess", "cabin_passenger", "cabin_crew"}),
    "hotel_service": frozenset({"galley", "crew_service", "crew_mess", "cabin_passenger", "cabin_crew"}),
    "essential_ops": frozenset({"galley", "crew_mess", "crew_service", "medical", "medical_clinic", "medical_isolation", "engineering", "bridge"}),
}

_SEMANTIC_ZONE_FUNCTION_TOKENS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "galley": (("galley",), ("galley", "kitchen", "pantry", "provision")),
    "dining": (("dining",), ("dining", "buffet", "mess", "restaurant", "lido", "cafe", "bistro")),
    "food_service": (("dining", "galley"), ("galley", "kitchen", "dining", "buffet", "mess", "restaurant", "lido")),
    "crew_mess": ((), ("crew_mess", "crewmess", "mess_hall", "crew_dining")),
    "crew_service": ((), ("laundry", "stores", "provision", "linen", "housekeeping")),
    "medical": (("medical",), ("medbay", "medical", "infirmary", "hospital", "clinic", "isol")),
    "medical_clinic": ((), ("medbay", "medcenter", "medical", "infirmary", "hospital", "clinic", "sick_bay", "sickbay")),
    "bridge": (("bridge",), ("bridge", "helm", "navigation")),
    "engineering": (("engineering",), ("engine", "machinery", "mechanical", "propulsion", "ecr", "wastetreat")),
    "cabin": (("cabin_corridor", "cabin", "berthing"), ("cabin", "stateroom", "berthing", "quarters")),
    "security": (("security",), ("security", "brig", "gangway")),
}


def _zone_matches_function(
    zone_name: str,
    zone_type: str,
    meta: dict[str, Any],
    func_key: str,
) -> bool:
    """True when one hull zone matches a semantic functional tag (ADV-018)."""
    key = func_key.strip().lower()
    tags = {str(t).strip().lower() for t in (meta.get("tags") or ())}
    if key in tags:
        return True
    explicit_fn = str(
        meta.get("zone_function") or meta.get("function") or "",
    ).strip().lower()
    if explicit_fn:
        aliases = _SEMANTIC_ZONE_FUNCTION_ALIASES.get(key)
        return explicit_fn == key or (aliases is not None and explicit_fn in aliases)
    spec = _SEMANTIC_ZONE_FUNCTION_TOKENS.get(key)
    if spec is None:
        return False
    types, name_tokens = spec
    ztype = zone_type.strip().lower()
    zname = zone_name.strip().lower()
    if key == "crew_service" and ("selflaundry" in zname or "self_laundry" in zname):
        return False
    return ztype in types or any(tok in zname for tok in name_tokens)


def _match_zone_selector(
    selector: str,
    zone_names: list[str],
    zone_type_map: dict[str, str],
    zone_meta: dict[str, dict[str, Any]],
) -> set[str]:
    """Resolve one literal or semantic zone selector against hull metadata."""
    text = str(selector).strip()
    if not text:
        return set()
    lower = text.lower()
    if lower.startswith("type:"):
        target_type = text.split(":", 1)[1].strip().lower()
        return {
            name for name in zone_names
            if zone_type_map.get(name, "").strip().lower() == target_type
        }
    if lower.startswith(("function:", "role:", "tag:")):
        target_fn = text.split(":", 1)[1].strip().lower()
        return {
            name for name in zone_names
            if _zone_matches_function(
                name, zone_type_map.get(name, ""), zone_meta.get(name, {}), target_fn,
            )
        }
    return {text} if text in zone_type_map else set()


def resolve_exempt_work_zones(
    zone_specs: Any,
    zones: Any = None,
    *,
    zone_types: dict[str, str] | None = None,
    extra_zone_types: Any = (),
    extra_zone_functions: Any = (),
) -> tuple[frozenset[str], frozenset[str]]:
    """Resolve literal and semantic work-zone exemptions against a hull (ADV-018).

    Accepts literal zone IDs as well as ``type:<ZoneType>`` and
    ``function:<category>`` / ``tag:<tag>`` selectors (plus dedicated
    ``exempt_work_zone_types`` and ``exempt_work_zone_functions`` lists).
    Returns ``(matched_zone_names, unmatched_selectors)``.
    """
    zone_meta, zone_type_map = _index_work_zones(zones, zone_types)

    zone_names = sorted(zone_type_map)
    all_specs: list[str] = [str(s) for s in (zone_specs or ()) if str(s).strip()]
    all_specs.extend(
        f"type:{str(t).strip()}" for t in (extra_zone_types or ()) if str(t).strip()
    )
    all_specs.extend(
        f"function:{str(f).strip()}"
        for f in (extra_zone_functions or ())
        if str(f).strip()
    )

    matched: set[str] = set()
    unmatched: set[str] = set()
    for spec in all_specs:
        hits = _match_zone_selector(spec, zone_names, zone_type_map, zone_meta)
        if hits:
            matched.update(hits)
        else:
            unmatched.add(spec)
    return frozenset(matched), frozenset(unmatched)


def _index_work_zones(
    zones: Any, zone_types: dict[str, str] | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    zone_meta: dict[str, dict[str, Any]] = {}
    zone_type_map: dict[str, str] = {}
    for entry in zones or ():
        if isinstance(entry, dict):
            raw_name = entry.get("name") or entry.get("id")
            if raw_name:
                name = str(raw_name)
                zone_meta[name] = entry
                zone_type_map[name] = str(entry.get("type", ""))
        elif isinstance(entry, str) and entry:
            zone_type_map.setdefault(entry, "")
    for name, ztype in (zone_types or {}).items():
        zone_type_map[str(name)] = str(ztype or "")
    return zone_meta, zone_type_map


def _resolve_modifier_exempt_zones(
    engine: Any,
    mods: dict[str, Any],
) -> frozenset[str]:
    """Resolve work-zone exemptions from a merged modifier dict against *engine*."""
    raw_zones = mods.get("exempt_work_zones") or ()
    raw_types = mods.get("exempt_work_zone_types") or ()
    raw_funcs = mods.get("exempt_work_zone_functions") or ()
    engine_zones = getattr(engine, "zones", None)
    has_semantic = bool(raw_types or raw_funcs) or any(
        str(z).lower().startswith(_SEMANTIC_ZONE_SELECTOR_PREFIXES)
        for z in raw_zones
    )
    if engine_zones and has_semantic:
        resolved, _ = resolve_exempt_work_zones(
            raw_zones,
            engine_zones,
            extra_zone_types=raw_types,
            extra_zone_functions=raw_funcs,
        )
        return resolved
    return frozenset(raw_zones)


def apply_crew_berthing(
    engine: Any,
    transmission_core: Any,
    merged_modifiers: dict[str, Any],
    *,
    exempt_ids: frozenset[int] | None = None,
) -> None:
    """Apply the CREW-BERTH-01 crew berthing directive to the engine.

    The ``crew_berthing`` modifier is a mapping carried on a
    confinement order (e.g. ``{"mode": "cohort"}``); it lives and dies
    with the order window like every other modifier. Called
    unconditionally — the engine must see the falling edge to release
    the directive and restore the roster, the same contract
    ``apply_crew_meal_service`` documents. When the engine reports the
    roster's berths changed (rising edge or restore), the transmission
    core's berth registry is rebuilt so stateroom air shares and
    occupancy denominators reflect the new pairing.
    """
    if engine is None:
        return
    setter = getattr(engine, "set_crew_berthing", None)
    if setter is None:
        return
    mods = merged_modifiers or {}
    block = mods.get("crew_berthing")
    call_kwargs: dict[str, Any] = {
        "exempt_classes": frozenset(mods.get("exempt_classes") or ()),
        "exempt_work_zones": _resolve_modifier_exempt_zones(engine, mods),
    }
    if exempt_ids is not None:
        call_kwargs["exempt_ids"] = frozenset(int(aid) for aid in exempt_ids)
    try:
        changed = setter(
            block if isinstance(block, dict) else None,
            **call_kwargs,
        )
    except TypeError:
        call_kwargs.pop("exempt_ids", None)
        changed = setter(
            block if isinstance(block, dict) else None,
            **call_kwargs,
        )
    if not changed or transmission_core is None:
        return
    register = getattr(transmission_core, "register_cabin_berths", None)
    if register is not None:
        register(getattr(engine, "agents", ()) or ())


def apply_crew_work_cohorts(
    engine: Any,
    merged_modifiers: dict[str, Any],
) -> None:
    """Apply the CREW-BERTH-01 work-cohort directive to the engine.

    The ``crew_work_cohorts`` modifier is a mapping carried on a
    confinement order (e.g. ``{"mode": "shift_split", "pods": 2}``).
    ``zones`` absent in the block resolves to the order's merged
    ``exempt_work_zones`` — the essential-service roster by posting.
    Same unconditional/falling-edge contract as
    ``apply_crew_meal_service``.
    """
    if engine is None:
        return
    setter = getattr(engine, "set_crew_work_cohorts", None)
    if setter is None:
        return
    mods = merged_modifiers or {}
    block = mods.get("crew_work_cohorts")
    zones = block.get("zones") if isinstance(block, dict) else None
    resolved_zones = (
        _resolve_modifier_exempt_zones(engine, mods)
        if zones is None
        else frozenset(zones)
    )
    setter(
        block if isinstance(block, dict) else None,
        zones=resolved_zones,
    )


def reset_modifiers(
    contam_engine: Any,
    transmission_core: Any,
    original_filter_eff: float,
) -> None:
    """Reset physics parameters to pre-protocol baseline values."""
    if contam_engine is not None:
        contam_engine.filter_efficiency = original_filter_eff
    if transmission_core is not None:
        if hasattr(transmission_core, "set_hvac_filter_efficiency"):
            transmission_core.set_hvac_filter_efficiency(original_filter_eff)
        transmission_core.direct_contact_scalar = 1.0
        transmission_core.droplet_scalar = 1.0
        transmission_core.hvac_airborne_scalar = 1.0
        transmission_core.fomite_scalar = 1.0


# ── Factory ──────────────────────────────────────────────────────────────

def load_protocols(
    config_path: str,
    *,
    clock: SimClock | None = None,
) -> list[StandingProtocol]:
    """Load standing protocols from ``protocols.json``."""
    cfg = load_validated_json(config_path, "protocols.schema.json", allowed_roots=(REPO_ROOT,))
    return [StandingProtocol(p, clock=clock) for p in cfg.get("protocols", [])]
