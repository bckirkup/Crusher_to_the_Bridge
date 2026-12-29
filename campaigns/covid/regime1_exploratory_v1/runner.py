#!/usr/bin/env python3
"""Worker for the Regime 1 Wave 1B COVID exploratory campaign on Diamond Princess."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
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
    DEFAULT_KAGOSHIMA_VOYAGE_DAY,
    PRIMARY_ARM_ID,
    _KagoshimaExcursionObserver,
    _configure_kagoshima_before_run,
    _finalize_cell_payload,
    apply_arm_controls_to_run_spec,
    load_dp_union_04_raw,
)
from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    ARM_ID,
    BASE_ARM_CONTROLS,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    EMPIRICAL_DP_CREW_OCCUPANCY,
    EMPIRICAL_DP_PAX_OCCUPANCY,
    OCCUPANCY_MODES,
    RETIRED_PASS1_LEVERS,
    STRATUM,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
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
    payload = json.loads(design_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"regime1 design is not a JSON object: {design_path}")
    return payload


def regime1_design_sha256(path: Path | str = DEFAULT_REGIME1_DESIGN_REL) -> str:
    """SHA-256 digest of the pre-registered design JSON."""
    return hashlib.sha256(_resolve_repo_path(path).read_bytes()).hexdigest()


def resolve_block_spec(
    block_id: str,
    seed: int,
    *,
    design: Mapping[str, Any] | None = None,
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
            raise ValueError(f"Retired Pass-1 lever {retired!r} is forbidden in {CAMPAIGN_ID}")
    occ_mode = str(spec.get("occupancy_mode", "legacy_fixed_berth"))
    if occ_mode not in OCCUPANCY_MODES:
        raise ValueError(f"Unknown occupancy_mode {occ_mode!r}; allowed: {OCCUPANCY_MODES}")
    allowed_seeds = [int(s) for s in (spec.get("seeds") or [])]
    if int(seed) not in allowed_seeds:
        raise ValueError(
            f"seed={seed!r} is not in the pre-registered seed list for block {block_id!r}",
        )
    return spec


def _arm_controls_for_block(block_spec: Mapping[str, Any]) -> dict[str, Any]:
    controls = dict(BASE_ARM_CONTROLS)
    if bool(block_spec.get("dp_feb19_21_disembarkation")):
        controls["dp_feb19_21_disembarkation"] = True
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
    for cls in agent_classes:
        dist = (
            EMPIRICAL_DP_PAX_OCCUPANCY
            if str(cls.get("role_group") or "") == "passenger"
            else EMPIRICAL_DP_CREW_OCCUPANCY
        )
        cls["cabin_occupancy_distribution"] = dict(dist)


def apply_regime1_structural_overrides(
    raw: dict[str, Any],
    block_spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Apply Contrast 2 ventilation and Contrast 3 variable-occupancy overrides fail-closed."""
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
) -> dict[str, Any]:
    """Build a verified ShipSimulation run spec for one Regime 1 COVID cell."""
    r1_design = load_regime1_design(regime1_design_path)
    block_spec = resolve_block_spec(block_id, int(seed), design=r1_design)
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
        "solo_singleton_pax_count": int(solo_singleton_pax),
        "age_coherent_cabin_swaps": int(getattr(sim, "age_coherent_cabin_swaps", 0)),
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
    events = [ev for key in _RHYTHM_DAY_KEYS for ev in (catalog.get(key) or [])]
    gated = sorted({ev_id for ev in events if (ev_id := _age_gated_event_id(ev)) is not None})
    return {
        "rhythm_active": True,
        "age_gated_events": gated,
        "adult_only_zone_count": len(getattr(rhythm, "_adult_only_zones", ()) or ()),
    }


def _collect_regime1_witness(sim: Any, block_spec: Mapping[str, Any]) -> dict[str, Any]:
    rar = getattr(sim.tx_core, "room_air_removal", None)
    dis = getattr(sim, "disembarkation_controller", None)
    dis_tel = dis.telemetry() if dis is not None and hasattr(dis, "telemetry") else None
    return {
        "contrast_id": block_spec["contrast_id"],
        "block_id": block_spec["block_id"],
        "arm_label": block_spec["arm_label"],
        "theta": float(block_spec["theta"]),
        "occupancy_mode": block_spec["occupancy_mode"],
        "oa_fraction_requested": block_spec["oa_fraction"],
        "balcony_ach_requested": block_spec["balcony_ach"],
        "dp_feb19_21_disembarkation_requested": bool(block_spec["dp_feb19_21_disembarkation"]),
        "dp_pass1_never_swabbed_only": False,
        "realized_oa_fraction_override": getattr(sim, "outdoor_air_fraction_override", None),
        "realized_balcony_ach": (
            getattr(rar, "balcony_outdoor_air_exchange_per_hour", None) if rar is not None else None
        ),
        "realized_disembarkation_armed": dis is not None,
        "realized_allow_crew_disembarkation": (
            bool(getattr(dis, "allow_crew_disembarkation", False)) if dis is not None else None
        ),
        "realized_disembarkation_telemetry": dis_tel,
        "berthing": _summarize_cabin_berthing(sim),
        "rhythm": _rhythm_age_gating_witness(sim),
        "caregiver_numeric_band_active": True,
    }


def run_regime1_covid_cell(
    block_id: str,
    seed: int,
    *,
    regime1_design_path: Path | str = DEFAULT_REGIME1_DESIGN_REL,
    dp_union_04_design_path: Path | str | None = None,
    num_epochs: int | None = None,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Execute one Regime 1 Wave 1B COVID cell through ShipSimulation."""
    r1_design = load_regime1_design(regime1_design_path)
    block_spec = resolve_block_spec(block_id, int(seed), design=r1_design)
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
    stratum = str(block_spec.get("kagoshima_stratum", STRATUM))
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
            before_run=lambda s: _configure_kagoshima_before_run(s, stratum, kagoshima_day),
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
        finalized["regime1_witness"] = _collect_regime1_witness(sim, block_spec)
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
    return payload


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--block", required=True, help="Pre-registered Regime 1 block ID")
    parser.add_argument("--seed", required=True, type=int, help="Pre-registered seed")
    parser.add_argument("--out", required=True, help="Output directory for cell JSON")
    parser.add_argument("--design", default=DEFAULT_REGIME1_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--num-epochs", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    payload = run_regime1_covid_cell(
        args.block,
        args.seed,
        regime1_design_path=args.design,
        dp_union_04_design_path=args.dp_union_04_design,
        num_epochs=args.num_epochs,
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / regime1_artifact_name(args.block, args.seed)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
