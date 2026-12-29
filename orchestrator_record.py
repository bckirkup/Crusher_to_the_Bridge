"""
orchestrator_record.py – Epoch recording and simulation finalization
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Builds per-epoch history records and handles end-of-simulation
output serialization (simulation history JSON, lab notebook,
executive summary).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from crusher_labs.lab_notebook import load_logging_profile
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinShipEngine,
)
from engines.py_contam_bridge import ContamTransportEngine
from orchestrator_display import print_executive_summary
from orchestrator_init import (
    compute_group_attack_rates,
    compute_group_rates_for_ids,
    role_group_for_agent,
)
from orchestrator_types import (
    REPO_ROOT,
    ObservationEngine,
    ObservationResults,
    ProtocolContext,
    SimulationState,
)
from simulation_utils import asset_defaults
from simulation_utils.calibration_status import (
    calibration_provenance_envelope,
    extract_calibration_status,
)
from simulation_utils.paths import (
    is_path_under_base,
    prepare_output_directory,
    resolve_repo_path,
    validated_open,
)
from telemetry_buffer.agent_axes import (
    INFECTION_IMMUNE,
    INFECTION_RECOVERED,
    agent_has_symptomatic_presentation,
    agent_is_infected,
    agent_is_isolated,
    resolve_agent_axes,
)
from telemetry_buffer.fields import AGENT_OPTIONAL_FIELDS
from telemetry_buffer.schema import (
    default_lab_notebook_path,
    default_simulation_history_path,
    resolve_telemetry_path,
    telemetry_dir,
)


def _resolve_telemetry_output(path: str, *, allowed_roots: tuple[str, ...]) -> str:
    resolved = resolve_telemetry_path(path, REPO_ROOT)
    if not any(is_path_under_base(root, resolved) for root in allowed_roots):
        raise ValueError(f"Telemetry output path escapes allowed roots: {path!r}")
    return resolved


def _multi_pathogen_summary(
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    if not pathogen_profiles:
        return summary
    for pid in pathogen_profiles:
        mp_s = {"infected": 0, "symptomatic": 0, "recovered": 0}
        for agent in engine.agents:
            inf = agent.infections.get(pid)
            if inf is None:
                continue
            if inf["status"] == InfectionStatus.INFECTED:
                mp_s["infected"] += 1
                if inf["illness"] == IllnessStatus.SYMPTOMATIC:
                    mp_s["symptomatic"] += 1
            elif inf["status"] == InfectionStatus.RECOVERED:
                mp_s["recovered"] += 1
        summary[pid] = mp_s
    return summary


def _update_summary_from_agent(summary: dict[str, Any], agent: dict[str, Any]) -> None:
    infection_state, _, _ = resolve_agent_axes(agent)
    if agent_is_infected(agent):
        summary["infected"] += 1
    elif infection_state == INFECTION_RECOVERED:
        summary["recovered"] += 1
    elif infection_state == INFECTION_IMMUNE:
        summary["immune"] += 1
    else:
        summary["susceptible"] += 1
    if agent_has_symptomatic_presentation(agent) and not agent_is_isolated(agent):
        summary["symptomatic"] += 1


def _space_entries(
    spaces: dict[str, dict[str, Any]],
    contam_engine: ContamTransportEngine | None,
    pathogen_profiles: dict[str, dict[str, Any]],
    *,
    compact: bool,
) -> dict[str, dict[str, Any]]:
    """Per-zone mass / concentration for history (compact omits by-id maps)."""
    out: dict[str, dict[str, Any]] = {}
    for zname, zdata in spaces.items():
        zone_entry: dict[str, Any] = {
            "pathogen_mass": zdata.get("pathogen_mass", 0.0),
        }
        if pathogen_profiles and not compact:
            zone_entry["pathogen_mass_by_id"] = zdata.get("pathogen_mass_by_id", {})
        if contam_engine is not None:
            node = contam_engine.zone_nodes.get(zname)
            if node is not None:
                zone_entry["concentration_per_m3"] = round(
                    node.concentration(zdata.get("pathogen_mass", 0.0)), 3,
                )
                if not compact:
                    zone_entry["volume_m3"] = node.volume_m3
        out[zname] = zone_entry
    return out


def _campaign_count(syn_result: dict[str, Any], key: str) -> int:
    """Specimens (or confirmations) a replicated testing campaign spent this epoch."""
    by_pathogen = syn_result.get(key) or {}
    return sum(len(ids) for ids in by_pathogen.values())


def _reported_route_and_channel(
    agent_ledger: dict[str, float] | None,
    supply: float,
) -> tuple[str, str]:
    """Dominant route + import channel for one reported agent.

    ``agent_ledger`` is the agent's acquired route ledger at
    establishment (absent = no establishing event: a boarding import).
    ``supply`` is the supply-chain-sourced share of that ledger's mass;
    the agent's channel is ``supply_chain`` only when it strictly
    exceeds the aboard dose.
    """
    if not agent_ledger:
        return "imported", "boarding_import"
    dominant = max(agent_ledger, key=agent_ledger.get)
    aboard_dose = sum(agent_ledger.values()) - supply
    channel = "supply_chain" if supply > aboard_dose else "aboard"
    return dominant, channel


def _summary_counts(
    agents: list[dict[str, Any]],
    engine: KorkinShipEngine,
    state: SimulationState,
    syn_result: dict[str, Any],
) -> dict[str, Any]:
    reported_counts = {"passenger": 0, "crew": 0}
    genuine_reported_ids = (
        state.ever_genuine_reported_ids
        if getattr(state, "ever_gi_noise_misclassification_ids", None)
        else state.ever_reported_ids
    )
    genuine_reported_counts = {"passenger": 0, "crew": 0}
    # reported_cases_by_dominant_route (PROVISIONED-SOURCE-01 §3): each
    # reported agent buckets by the dominant route of their established
    # infection (argmax over the per-agent acquired ledger — the same
    # rule infections_by_dominant_route applies — over all of their
    # establishing events); an agent with no establishing event is a
    # boarding import and buckets under "imported".
    reported_by_route = {"passenger": {}, "crew": {}}
    # reported_cases_by_channel (issue #1008 decision): the import
    # channel the case arrived by — "boarding_import" when the agent has
    # no establishing event (the "imported" bucket of the route split),
    # "supply_chain" when supply-chain-sourced pan dose strictly exceeds
    # the aboard dose in their acquired ledger, else "aboard". All three
    # keys emit unconditionally so the block's shape is stable; each
    # role's counts sum to cumulative_reported_cases_{role}.
    reported_by_channel = {
        group: {"boarding_import": 0, "supply_chain": 0, "aboard": 0}
        for group in ("passenger", "crew")
    }
    preboarding_counts = {"passenger": 0, "crew": 0}
    ill_counts = {"passenger": 0, "crew": 0}
    age_eligible_counts = {"passenger": 0, "crew": 0}
    infected_counts = {"passenger": 0, "crew": 0}
    group_totals = {"passenger": 0, "crew": 0}
    preboarding_ids = getattr(state, "preboarding_declared_ids", set())
    for agent in agents:
        aid = int(agent["agent_id"])
        group = role_group_for_agent(agent)
        group_totals[group] += 1
        if aid in preboarding_ids:
            preboarding_counts[group] += 1
        if aid in genuine_reported_ids:
            genuine_reported_counts[group] += 1
        if aid in state.ever_reported_ids:
            reported_counts[group] += 1
            dominant, channel = _reported_route_and_channel(
                state.infection_route_ledger_by_agent.get(aid),
                state.infection_supply_dose_by_agent.get(aid, 0.0),
            )
            cell = reported_by_route[group]
            cell[dominant] = cell.get(dominant, 0) + 1
            reported_by_channel[group][channel] += 1
        if aid in state.ever_ill_ids:
            ill_counts[group] += 1
        if aid in state.ever_age_eligible_ids:
            age_eligible_counts[group] += 1
        if aid in state.ever_infected_ids:
            infected_counts[group] += 1
    reported_rates = compute_group_rates_for_ids(
        agents, state.ever_reported_ids,
    )
    infected_rates = compute_group_rates_for_ids(
        agents, state.ever_infected_ids,
    )
    ever_ill_rates = compute_group_attack_rates(agents, state.ever_ill_ids)
    disrupted_count = sum(
        1 for a in engine.agents if a.microflora_disruption_status > 0
    )
    summary: dict[str, Any] = {
        "susceptible": 0,
        "infected": 0,
        "symptomatic": 0,
        "recovered": 0,
        "immune": 0,
        "isolated": len(state.isolated_ids),
        "quarantined": len(state.quarantined_ids),
        "quarantine_refusers": len(state.quarantine_refusers),
        "sick_call_count": syn_result["sick_call_count"],
        "campaign_specimens": _campaign_count(syn_result, "campaign_specimens_by_pathogen"),
        "campaign_confirmed": _campaign_count(syn_result, "campaign_confirmed_by_pathogen"),
        "onset_observation_count": int(syn_result.get("onset_observation_count", 0)),
        "disrupted_microflora_count": disrupted_count,
        "cumulative_reported_cases": len(state.ever_reported_ids),
        "cumulative_reported_cases_passenger": reported_counts["passenger"],
        "cumulative_reported_cases_crew": reported_counts["crew"],
        "cumulative_genuine_reported_cases": len(genuine_reported_ids),
        "cumulative_genuine_reported_cases_passenger": genuine_reported_counts["passenger"],
        "cumulative_genuine_reported_cases_crew": genuine_reported_counts["crew"],
        "preboarding_declared_cases": len(preboarding_ids),
        "preboarding_declared_cases_passenger": preboarding_counts["passenger"],
        "preboarding_declared_cases_crew": preboarding_counts["crew"],
        "reported_cases_by_dominant_route": {
            group: dict(sorted(cell.items()))
            for group, cell in reported_by_route.items()
        },
        "reported_cases_by_channel": reported_by_channel,
        "cumulative_reported_noise_cases": len(state.ever_reported_noise_ids),
        "cumulative_gi_noise_misclassifications": len(
            getattr(state, "ever_gi_noise_misclassification_ids", ()),
        ),
        "cumulative_ever_infected": len(state.ever_infected_ids),
        "cumulative_ever_infected_passenger": infected_counts["passenger"],
        "cumulative_ever_infected_crew": infected_counts["crew"],
        "infections_by_dominant_route": dict(
            sorted(state.infections_by_dominant_route.items()),
        ),
        "infection_dose_share_by_route": {
            key: round(value, 4)
            for key, value in sorted(state.infection_dose_share_by_route.items())
        },
        # Emitted unconditionally: all-zero under sanitary_visit_mode "none"
        # is the witness that the baseline arm ran the same code path.
        "sanitary_activity": {
            key: round(value, 6)
            for key, value in sorted(state.sanitary_activity.items())
        },
        # ROOM-AIR-PAIRED-VALIDATION-01 encounter witness: whole-hull
        # scalars only, emitted unconditionally.
        "room_air_witness": {
            key: round(value, 6)
            for key, value in sorted(state.room_air_witness.items())
        },
        # Provenance echo, emitted unconditionally: which room-air exchange
        # map the run read (ROOM-AIR-PAIRED-VALIDATION-01).
        "room_air_map_arm": state.room_air_map_arm,
        "cumulative_ever_ill": len(state.ever_ill_ids),
        "cumulative_ever_ill_passenger": ill_counts["passenger"],
        "cumulative_ever_ill_crew": ill_counts["crew"],
        "cumulative_age_eligible": len(state.ever_age_eligible_ids),
        "cumulative_age_eligible_passenger": age_eligible_counts["passenger"],
        "cumulative_age_eligible_crew": age_eligible_counts["crew"],
        "passenger_complement": group_totals["passenger"],
        "crew_complement": group_totals["crew"],
        "reported_case_rate_passenger": round(reported_rates["passenger"], 6),
        "reported_case_rate_crew": round(reported_rates["crew"], 6),
        "infection_attack_rate_passenger": round(infected_rates["passenger"], 6),
        "infection_attack_rate_crew": round(infected_rates["crew"], 6),
        "ever_ill_rate_passenger": round(ever_ill_rates["passenger"], 6),
        "ever_ill_rate_crew": round(ever_ill_rates["crew"], 6),
    }
    for a in agents:
        _update_summary_from_agent(summary, a)
    return summary


def _observation_engine_record(
    results: ObservationResults,
    syn_result: dict[str, Any],
    obs: ObservationEngine,
    final_epoch: bool,
) -> dict[str, Any]:
    syndromic: dict[str, Any] = {
        "sick_call_agents": syn_result.get("sick_call_agents", []),
        "true_positive_ids": syn_result.get("true_positive_ids", []),
        "first_detection_events": syn_result.get(
            "first_detection_events", [],
        ),
        "campaign_specimens_by_pathogen": syn_result.get(
            "campaign_specimens_by_pathogen", {},
        ),
        "campaign_confirmed_by_pathogen": syn_result.get(
            "campaign_confirmed_by_pathogen", {},
        ),
        "onset_observations": syn_result.get("onset_observations", []),
    }
    record: dict[str, Any] = {
        "syndromic": syndromic,
        "air_sniffer": results.air,
        "surface_swab": results.swab,
        "wastewater_sequencing": results.ww,
        "clinical_rdt": results.clin_rdt,
        "clinical_qpcr": results.clin_qpcr,
        "clinical_microbiology": results.clin_microbio,
        "long_read_verification": results.long_read or {},
        "logging_fidelity": obs.fidelity_name,
    }
    if results.wastewater_ht is not None:
        record["wastewater_holding_tank"] = results.wastewater_ht
    if final_epoch:
        syndromic["episode_detection_telemetry"] = syn_result.get(
            "episode_detection_telemetry", [],
        )
    return record


def _wearable_monitoring_record(wearable_result: dict[str, Any]) -> dict[str, Any]:
    fleet = wearable_result.get("fleet_summary", {})
    return {
        "total_monitored": fleet.get("total_monitored", 0),
        "total_staff_visible": fleet.get("total_staff_visible", 0),
        "fever_count": fleet.get("fever_count", 0),
        "fever_rate": fleet.get("fever_rate", 0.0),
        "anomaly_count": fleet.get("anomaly_count", 0),
        "anomaly_rate": fleet.get("anomaly_rate", 0.0),
        "channel_anomaly_counts": fleet.get("channel_anomaly_counts", {}),
        "staff_visible_agents": wearable_result.get("staff_visible_agents", []),
        "wearer_only_agents": wearable_result.get("wearer_only_agents", []),
        "visibility_breakdown": fleet.get("visibility_breakdown", {}),
        "device_deployment_counts": fleet.get("device_deployment_counts", {}),
    }


def _agent_record(a: dict[str, Any], pathogen_profiles: dict[str, dict[str, Any]]) -> dict[str, Any]:
    infection_state, symptom_presentation, compliance_status = resolve_agent_axes(a)
    agent_record: dict[str, Any] = {
        "agent_id": a["agent_id"],
        "infection_state": infection_state,
        "symptom_presentation": symptom_presentation,
        "compliance_status": compliance_status,
        "shedding_rate": a.get("shedding_rate", 0.0),
        "location": a.get("location", "unknown"),
        "agent_class": a.get("agent_class", "unknown"),
        "gender": a.get("gender", "unknown"),
    }
    if pathogen_profiles:
        agent_record["pathogen_infections"] = a.get("pathogen_infections", {})
        agent_record["susceptibility_multiplier"] = a.get("susceptibility_multiplier", {})
        agent_record["microflora_disruption"] = a.get("microflora_disruption", 0.0)
    for key in AGENT_OPTIONAL_FIELDS:
        if key in a and key not in agent_record:
            agent_record[key] = a[key]
    return agent_record


def _microflora_shift_records(
    zone_names: list[str],
    zone_microflora_shifts: dict[str, dict[str, float]],
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for zname in zone_names:
        mf_shift = zone_microflora_shifts.get(zname, {})
        if mf_shift:
            out[zname] = {
                "disruption_types": list(mf_shift.keys()),
                "magnitudes": {k: round(v, 4) for k, v in mf_shift.items()},
                "total_magnitude": round(sum(mf_shift.values()), 4),
            }
    return out


def _microflora_sequencing_record(seq_result: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for zname, zr in seq_result.get("zone_results", {}).items():
        mf_data = zr.get("microflora_disruption", {})
        if mf_data.get("total_disruption_magnitude", 0) > 0:
            out[zname] = mf_data
    return out


def _apply_pcr_result(crusher_ops: dict[str, Any], pcr_result: dict[str, Any]) -> None:
    zone_results = pcr_result.get("zone_results", {})
    crusher_ops["surface_wipe_zones"] = list(zone_results.keys())
    for zname, zdata in zone_results.items():
        crusher_ops["pcr_results"][zname] = {
            "ct_value": zdata.get("ct_value"),
            "detected": zdata.get("detected", False),
        }


def _hvac_record(cfg: dict[str, Any], contam_engine: ContamTransportEngine | None) -> dict[str, Any]:
    return {
        "filter_type": cfg.get("hvac", {}).get("filter_type", "none"),
        "filter_efficiency": (
            contam_engine.filter_efficiency if contam_engine else 0.0
        ),
        "transport_active": contam_engine is not None,
    }


def _active_protocol_records(active_mods: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"protocol_id": m["protocol_id"], "name": m["name"],
         "newly_activated": m["newly_activated"]}
        for m in active_mods
    ]


@dataclass(frozen=True)
class EpochRecordRequest:
    """Every epoch input ``record_epoch`` serializes into one history row."""

    epoch: int
    trigger_status: str
    agents: list[dict[str, Any]]
    spaces: dict[str, dict[str, Any]]
    engine: KorkinShipEngine
    contam_engine: ContamTransportEngine | None
    pathogen_profiles: dict[str, dict[str, Any]]
    zone_names: list[str]
    zone_microflora_shifts: dict[str, dict[str, float]]
    syn_result: dict[str, Any]
    rdt_result: dict[str, Any]
    pcr_result: dict[str, Any] | None
    seq_result: dict[str, Any] | None
    tracing_matrix: Any
    state: SimulationState
    obs: ObservationEngine
    active_mods: list[dict[str, Any]]
    merged_mods: dict[str, Any]
    stoplights: dict[str, dict[str, str]]
    epoch_cost: dict[str, Any]
    cfg: dict[str, Any]
    observations: ObservationResults
    wearable_result: dict[str, Any] | None = None
    infection_counters: dict[str, dict[str, Any]] | None = None
    history_retention: str = "full"
    final_epoch: bool = False


def _epoch_provenance(
    pathogen_profiles: dict[str, dict[str, Any]] | None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build live calibration provenance stamped on every epoch & notebook (ADV-025/061)."""
    pids = list(pathogen_profiles.keys()) if pathogen_profiles else []
    explicit = extract_calibration_status(cfg, default="") if isinstance(cfg, dict) else ""
    return calibration_provenance_envelope(
        calibration_status=explicit or None,
        pathogen_ids=pids or None,
        repo_root=REPO_ROOT,
    )


def record_epoch(request: EpochRecordRequest) -> dict[str, Any]:
    """Build an epoch record for simulation_history.

    ``observations`` carries every instrument result for the epoch (the
    ``run_observation_sampling`` output plus the diagnostic cascade).
    ``history_retention="compact"`` keeps only scalars needed for campaign
    timeseries / summary (no per-agent, contact-tracing, or raw assay blobs).
    """
    epoch = request.epoch
    trigger_status = request.trigger_status
    agents = request.agents
    spaces = request.spaces
    engine = request.engine
    contam_engine = request.contam_engine
    pathogen_profiles = request.pathogen_profiles
    zone_names = request.zone_names
    zone_microflora_shifts = request.zone_microflora_shifts
    syn_result = request.syn_result
    rdt_result = request.rdt_result
    pcr_result = request.pcr_result
    seq_result = request.seq_result
    tracing_matrix = request.tracing_matrix
    state = request.state
    obs = request.obs
    active_mods = request.active_mods
    merged_mods = request.merged_mods
    stoplights = request.stoplights
    epoch_cost = request.epoch_cost
    cfg = request.cfg
    observations = request.observations
    wearable_result = request.wearable_result
    infection_counters = request.infection_counters
    history_retention = request.history_retention
    final_epoch = request.final_epoch
    if not isinstance(agents, list):
        raise TypeError(f"record_epoch: agents must be list, got {type(agents).__name__}")
    if not isinstance(spaces, dict):
        raise TypeError(f"record_epoch: spaces must be dict, got {type(spaces).__name__}")
    if not isinstance(stoplights, dict):
        raise TypeError(f"record_epoch: stoplights must be dict, got {type(stoplights).__name__}")

    compact = str(history_retention).strip().lower() == "compact"
    summary = _summary_counts(agents, engine, state, syn_result)
    space_map = _space_entries(
        spaces, contam_engine, pathogen_profiles, compact=compact,
    )
    multi_pathogen_summary = _multi_pathogen_summary(engine, pathogen_profiles)
    provenance = _epoch_provenance(pathogen_profiles, cfg)

    if compact:
        return {
            "epoch": epoch,
            "trigger_status": trigger_status,
            "calibration_status": provenance["calibration_status"],
            "provenance": provenance,
            "summary": summary,
            "spaces": space_map,
            "multi_pathogen": multi_pathogen_summary,
            "infection_counters": infection_counters or {},
            "hvac": _hvac_record(cfg, contam_engine),
            "reactive_protocols": {
                "active_protocols": _active_protocol_records(active_mods),
                "stoplights": stoplights,
                "trigger_status": trigger_status,
            },
            "cost_accounting": epoch_cost,
        }

    crusher_ops: dict[str, Any] = {
        "surface_wipe_zones": [],
        "pcr_results": {},
        "rdt_positive_count": sum(1 for r in rdt_result["results"] if r["positive"]),
        "rdt_tested_count": rdt_result["tested_count"],
    }
    epoch_record: dict[str, Any] = {
        "epoch": epoch,
        "trigger_status": trigger_status,
        "calibration_status": provenance["calibration_status"],
        "provenance": provenance,
        "agents": [_agent_record(a, pathogen_profiles) for a in agents],
        "spaces": space_map,
        "summary": summary,
        "multi_pathogen": multi_pathogen_summary,
        "microflora_shifts": _microflora_shift_records(zone_names, zone_microflora_shifts),
        "hvac": _hvac_record(cfg, contam_engine),
        "contact_tracing": tracing_matrix.to_dict(),
        "crusher_ops": crusher_ops,
        "infection_counters": infection_counters or {},
    }

    if seq_result is not None:
        epoch_record["microflora_sequencing"] = _microflora_sequencing_record(seq_result)
    if pcr_result is not None:
        _apply_pcr_result(crusher_ops, pcr_result)

    crusher_ops["isolated_agents"] = sorted(state.isolated_ids)
    crusher_ops["quarantined_agents"] = sorted(state.quarantined_ids)

    epoch_record["observation_engine"] = _observation_engine_record(
        observations, syn_result, obs, final_epoch,
    )
    if wearable_result is not None:
        epoch_record["wearable_monitoring"] = _wearable_monitoring_record(wearable_result)
    if observations.cascade is not None:
        epoch_record["diagnostic_cascade"] = observations.cascade

    epoch_record["reactive_protocols"] = {
        "active_protocols": _active_protocol_records(active_mods),
        "merged_modifiers": merged_mods,
        "stoplights": stoplights,
    }
    epoch_record["cost_accounting"] = epoch_cost

    return epoch_record


# ── Finalization ─────────────────────────────────────────────────────────

def finalize_simulation(
    state: SimulationState,
    engine: KorkinShipEngine,
    obs: ObservationEngine,
    proto_ctx: ProtocolContext,
    pathogen_profiles: dict[str, dict[str, Any]],
    zone_names: list[str],
    num_agents: int,
    num_epochs: int,
    *,
    history_path: str | None = None,
    lab_notebook_path: str | None = None,
    logging_profile_path: str | None = None,
    display: bool = True,
) -> None:
    """Save simulation history, lab notebook, and print executive summary."""
    output_roots = (REPO_ROOT, telemetry_dir())
    if history_path is None:
        history_path = default_simulation_history_path()
    else:
        history_path = _resolve_telemetry_output(history_path, allowed_roots=output_roots)
    prepare_output_directory(
        os.path.dirname(history_path),
        allowed_roots=output_roots,
    )
    with validated_open(history_path, "w", allowed_roots=output_roots, encoding="utf-8") as fh:
        json.dump(state.simulation_history, fh, indent=2)
    print(f"\n  Simulation history saved to: {history_path}")

    logging_config_path = resolve_repo_path(
        REPO_ROOT,
        logging_profile_path or asset_defaults.LOGGING_PROFILE_CONFIG,
    )
    _, _, logging_config = load_logging_profile(logging_config_path)

    if obs.lab_notebook_enabled:
        provenance = _epoch_provenance(pathogen_profiles)
        obs.notebook.set_run_metadata(
            num_agents=num_agents,
            num_epochs=num_epochs,
            pathogens=list(pathogen_profiles.keys()) if pathogen_profiles else [],
            zones=zone_names,
            trigger_timeline=state.escalation_log,
            provenance=provenance,
        )
        if lab_notebook_path:
            nb_path = _resolve_telemetry_output(
                lab_notebook_path, allowed_roots=output_roots,
            )
        else:
            nb_output = logging_config.get("lab_notebook", {}).get("output_path")
            nb_path = (
                _resolve_telemetry_output(nb_output, allowed_roots=output_roots)
                if nb_output
                else default_lab_notebook_path()
            )
        financial_audit = proto_ctx.cost_ledger.generate_financial_audit()
        protocol_summary = proto_ctx.protocol_engine.generate_protocol_summary()
        obs.notebook.serialize(
            nb_path,
            financial_audit=financial_audit,
            protocol_summary=protocol_summary,
        )
        print(f"  Lab notebook saved to: {nb_path} ({len(obs.notebook.records)} records)")

    final_summary = engine.get_summary()
    audit = proto_ctx.cost_ledger.generate_financial_audit()
    proto_summary = proto_ctx.protocol_engine.generate_protocol_summary()

    final_counters: dict[str, dict[str, Any]] = {}
    if state.simulation_history:
        final_counters = state.simulation_history[-1].get("infection_counters", {})

    if display:
        print_executive_summary(
            num_agents=num_agents,
            num_epochs=num_epochs,
            engine_summary=final_summary,
            audit=audit,
            proto_summary=proto_summary,
            escalation_log=state.escalation_log,
            compliance_log=state.compliance_log,
            trigger_status=state.trigger_status,
            isolated_count=len(state.isolated_ids),
            quarantined_count=len(state.quarantined_ids),
            refuser_count=len(state.quarantine_refusers),
            pathogen_profiles=pathogen_profiles,
            infection_counters=final_counters,
        )
