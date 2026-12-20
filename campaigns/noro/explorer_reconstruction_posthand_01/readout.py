#!/usr/bin/env python3
"""Reconstruction table for noro_explorer_reconstruction_01.

Reads the cell archives ``cell.py`` wrote (``<results>/**/<run_id>.zip``),
audits each against the design's invariants, and scores the frozen engine
against the Explorer of the Seas target in ``empirical_target.json``. Every
criterion applied here is the one frozen in ``DESIGN.md`` before any cell
ran; the readout computes them and tunes nothing.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import zipfile
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CAMPAIGN_DIR = Path(__file__).resolve().parent
ROLES = ("passenger", "crew")

# Frozen in DESIGN.md ("Evaluable cells").
MIN_ABOARD_ONSETS = {"passenger": 20, "crew": 5}
CENTRAL_INTERVAL = (0.05, 0.95)
REFERENCE_ARM = "reference"
RESPONSE_SOPS = ("SOP-007", "SOP-009")
# The itinerary spans eight calendar dates and seven elapsed days.
ELAPSED_DAYS = 7


def confined(path: Path | str) -> Path:
    """Resolve ``path`` and refuse anything outside the repository."""
    root = os.path.realpath(_REPO_ROOT)
    resolved = os.path.realpath(os.path.join(root, str(path)))
    if resolved != root and not resolved.startswith(root + os.sep):
        raise SystemExit(f"path leaves the repository: {path}")
    return Path(resolved)


def peak_day(counts: list[int]) -> int | None:
    """Day of the maximum daily count; the earliest day on a tie."""
    if not counts or max(counts) <= 0:
        return None
    return counts.index(max(counts))


def peak_tied(counts: list[int]) -> bool:
    return bool(counts) and max(counts) > 0 and counts.count(max(counts)) > 1


def total_variation(model: list[int], target: list[int]) -> float | None:
    """Half the L1 distance between the two normalized daily curves."""
    if sum(model) <= 0 or sum(target) <= 0:
        return None
    return 0.5 * sum(
        abs(m / sum(model) - t / sum(target)) for m, t in zip(model, target)
    )


def quantile(values: list[float], q: float) -> float | None:
    """Linear-interpolated quantile of ``values``."""
    if not values:
        return None
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _reported_onboard_excluding_preboarding(
    payload: dict[str, Any], reported: dict[str, list[int]],
) -> dict[str, int]:
    """Onboard cumulative reported counts net of preboarding declarations.

    Post-ADV-062/ADV-043 archives already exclude preboarding crew declarations
    from onboard ``ever_reported_ids``; legacy archives folded VSP 4.1.1.2
    crew preboarding declarations into ``cumulative_reported_cases_crew``.
    """
    audit = payload.get("preboarding_asymmetry_audit") or {}
    already_excluded = bool(
        audit.get("crew_preboarding_excluded_from_onboard_reported", False),
    )
    preboard = payload["introduction"].get("preboarding_reportable") or {}
    out: dict[str, int] = {}
    for role in ROLES:
        total = int(reported[role][-1])
        deduct = 0 if already_excluded else int(preboard.get(role, 0))
        out[role] = max(0, total - deduct)
    return out


def _infirmary_cell_fields(
    payload: dict[str, Any],
    complement: dict[str, int],
    aboard7: dict[str, list[int]],
    every: dict[str, list[int]],
    reported: dict[str, list[int]],
) -> dict[str, Any]:
    """CDC Appendix C comparable infirmary fields, kept separate from latent GI."""
    inf_cens = payload.get("infirmary_onsets_by_day_censored")
    lat_cens = payload.get("latent_onsets_by_day_censored")
    rep_inf_cens = payload.get("reported_infirmary_counts_censored")
    reconcile = payload.get("channel_reconciliation")
    reported_onboard = _reported_onboard_excluding_preboarding(payload, reported)

    if lat_cens is not None:
        latent_total_censored = {
            role: sum(lat_cens["all"][role]) for role in ROLES
        }
        latent_total_aboard_censored = {
            role: sum(lat_cens["excluding_declared_seeds"][role])
            for role in ROLES
        }
    else:
        latent_total_censored = {
            role: sum(every[role][:ELAPSED_DAYS]) for role in ROLES
        }
        latent_total_aboard_censored = {
            role: sum(aboard7[role]) for role in ROLES
        }

    out: dict[str, Any] = {
        "comparability_mode": (
            "cdc_appendix_c_infirmary_censored"
            if inf_cens is not None
            else "legacy_latent_first_seven"
        ),
        "disembarkation_censor_epoch": payload.get("disembarkation_censor_epoch"),
        "latent_total_censored": latent_total_censored,
        "latent_total_aboard_censored": latent_total_aboard_censored,
        "reported_onboard_excluding_preboarding": reported_onboard,
        "reported_infirmary_excluding_declared": (
            {
                role: int(rep_inf_cens["excluding_declared_seeds"][role])
                for role in ROLES
            }
            if rep_inf_cens is not None
            else None
        ),
        "channel_reconciled": (
            bool(reconcile.get("reconciled"))
            if isinstance(reconcile, dict)
            else None
        ),
        "preboarding_asymmetry_audit": payload.get("preboarding_asymmetry_audit"),
    }
    if inf_cens is None:
        out.update({
            "infirmary_aboard_curve_censored": None,
            "infirmary_total_censored": None,
            "infirmary_total_aboard_censored": None,
            "infirmary_attack_rate_censored": None,
            "infirmary_peak_day_censored": None,
            "infirmary_lag_days_censored": None,
            "infirmary_evaluable": False,
        })
        return out

    inf_aboard = inf_cens["excluding_declared_seeds"]
    inf_all = inf_cens["all"]
    inf_peaks = {role: peak_day(inf_aboard[role]) for role in ROLES}
    inf_eval = all(
        sum(inf_aboard[role]) >= MIN_ABOARD_ONSETS[role] for role in ROLES
    )
    inf_lag = (
        None
        if not inf_eval or None in inf_peaks.values()
        else int(inf_peaks["crew"]) - int(inf_peaks["passenger"])
    )
    out.update({
        "infirmary_aboard_curve_censored": inf_aboard,
        "infirmary_total_censored": {role: sum(inf_all[role]) for role in ROLES},
        "infirmary_total_aboard_censored": {
            role: sum(inf_aboard[role]) for role in ROLES
        },
        "infirmary_attack_rate_censored": {
            role: sum(inf_all[role]) / complement[role] for role in ROLES
        },
        "infirmary_peak_day_censored": inf_peaks,
        "infirmary_lag_days_censored": inf_lag,
        "infirmary_evaluable": inf_eval,
    })
    return out


def _audit_comparability(payload: dict[str, Any]) -> list[str]:
    reconcile = payload.get("channel_reconciliation")
    if isinstance(reconcile, dict) and not reconcile.get("reconciled", True):
        return [
            "line-list sick_call does not reconcile with onboard reported total "
            "(ll_sick_call != rep_sum)",
        ]
    return []


def cell_metrics(payload: dict[str, Any]) -> dict[str, Any]:
    """One cell's curve metrics, from its archive summary.

    Temporal metrics are computed on both windows: the eight labelled
    days (one model day per date, the declared approximation) and the
    first seven elapsed days. The ``incident`` curve drops every agent
    infected at initialize; archives written before the incident curve
    existed fall back to the declared-seeds curve and are labelled so.
    """
    aboard = payload["onsets_by_day"]["excluding_declared_seeds"]
    every = payload["onsets_by_day"]["all"]
    incident = payload["onsets_by_day"].get("incident")
    incident_is_approximation = incident is None
    if incident is None:
        incident = aboard
    aboard7 = {role: aboard[role][:ELAPSED_DAYS] for role in ROLES}
    reported = payload["reporting_by_day"]["cumulative_end_of_day"]
    complement = payload["introduction"]["complement"]
    peaks = {role: peak_day(aboard[role]) for role in ROLES}
    peaks7 = {role: peak_day(aboard7[role]) for role in ROLES}
    peaks_incident = {role: peak_day(incident[role]) for role in ROLES}
    evaluable = all(
        sum(aboard[role]) >= MIN_ABOARD_ONSETS[role] for role in ROLES
    )

    def _lag(two_peaks: dict[str, Any]) -> int | None:
        if not evaluable or None in two_peaks.values():
            return None
        return two_peaks["crew"] - two_peaks["passenger"]

    first_active = payload["protocols"]["first_active_epoch"]
    return {
        "seed": int(payload["seed"]),
        "tier": payload["tier"],
        "evaluable": evaluable,
        "peak_day": peaks,
        "peak_tied": {role: peak_tied(aboard[role]) for role in ROLES},
        "lag_days": _lag(peaks),
        "peak_day_first_seven": peaks7,
        "lag_days_first_seven": _lag(peaks7),
        "incident_curve": incident,
        "incident_is_approximation": incident_is_approximation,
        "peak_day_incident": peaks_incident,
        "lag_days_incident": _lag(peaks_incident),
        "onset_total": {role: sum(every[role]) for role in ROLES},
        "onset_total_incident": {role: sum(incident[role]) for role in ROLES},
        "onset_total_aboard": {role: sum(aboard[role]) for role in ROLES},
        "onset_attack_rate": {
            role: sum(every[role]) / complement[role] for role in ROLES
        },
        "reported_final": {role: reported[role][-1] for role in ROLES},
        "reported_attack_rate": {
            role: reported[role][-1] / complement[role] for role in ROLES
        },
        "epoch_zero_reported": payload["reporting_by_day"][
            "epoch_zero_cumulative"
        ],
        "preboarding_reportable": payload["introduction"][
            "preboarding_reportable"
        ],
        "aboard_curve": aboard,
        "onset_curve": every,
        "reported_curve": reported,
        "effective_state": payload["effective_state"],
        "onset_total_first_seven_days": {
            role: sum(every[role][:ELAPSED_DAYS]) for role in ROLES
        },
        "response_sop_first_epoch": {
            sop: first_active.get(sop) for sop in RESPONSE_SOPS
        },
        **_infirmary_cell_fields(payload, complement, aboard7, every, reported),
    }


def audit_cell(
    payload: dict[str, Any], manifest: dict[str, Any], expect_sha: str | None,
) -> list[str]:
    """Design invariants; a violation is a defect, not a failed criterion."""
    problems = []
    tier = manifest["tiers"].get(payload["tier"])
    if tier is None:
        return [f"tier {payload['tier']} is not in the manifest"]
    if payload["seed"] not in tier.get("seeds", []):
        problems.append(
            f"seed {payload['seed']} is not in the tier's declared seeds",
        )
    if payload["frozen_block_witness"]["mismatches"]:
        problems.append("frozen block not resolved verbatim")
    if payload["num_epochs"] != tier["epoch_durations"][0]:
        problems.append(f"ran {payload['num_epochs']} epochs")
    declared = manifest["introduction_blocks"][tier["introduction"]]
    wanted = sum(s["count"] for s in declared.get("explicit_seeds") or ())
    roles = payload["introduction"]["declared_seed_roles"]
    if len(roles) != wanted or any(role != "passenger" for role in roles):
        problems.append(f"declared seeds {roles}, design declares {wanted}")
    complement = payload["introduction"]["complement"]
    intended = manifest["complement_blocks"][tier["complement"]]["intended"]
    if sum(complement.values()) != tier["num_agents"]:
        problems.append("complement does not sum to num_agents")
    if complement != intended or payload["intended_complement"] != intended:
        problems.append(f"complement {complement}, declared {intended}")
    state = payload["effective_state"]
    if state["exposure_cap_requested"] != state["exposure_cap_active"]:
        problems.append(
            "exposure cap requested "
            f"{state['exposure_cap_requested']} but active "
            f"{state['exposure_cap_active']} on {payload['platform']}",
        )
    for key, want in (tier.get("expected_state") or {}).items():
        if state.get(key) != want:
            problems.append(
                f"effective state {key} is {state.get(key)!r}, "
                f"tier declares {want!r}",
            )
    if payload["introduction"]["preboarding_reportable"]["passenger"]:
        problems.append("passenger in the embarkation report counter")
    problems += audit_arm(payload, tier)
    problems += _audit_comparability(payload)
    if expect_sha and not str(payload["engine_git_sha"]).startswith(expect_sha):
        problems.append(f"engine {payload['engine_git_sha']}")
    return problems


def audit_arm(payload: dict[str, Any], tier: dict[str, Any]) -> list[str]:
    """The cell ran the tier's declared arm and resolved it as declared."""
    wanted = tier.get("arm", REFERENCE_ARM)
    witness = payload.get("declared_arm")
    if witness is None:
        # Archives written before any arm was declared are reference cells.
        return [] if wanted == REFERENCE_ARM else ["no declared-arm witness"]
    problems = []
    if witness["arm"] != wanted:
        problems.append(f"ran arm {witness['arm']}, tier declares {wanted}")
    if witness["mismatches"]:
        problems.append(f"arm not resolved as declared: {witness['mismatches']}")
    return problems


def load_cells(results: Path) -> list[dict[str, Any]]:
    cells = []
    for zip_path in sorted(results.rglob("*.zip")):
        with zipfile.ZipFile(zip_path) as archive:
            cells.append(json.loads(archive.read("summary.json")))
    return cells


def _share(values: list[Any], wanted: Any, tolerance: int = 0) -> float | None:
    if not values:
        return None
    return sum(abs(v - wanted) <= tolerance for v in values) / len(values)


def _states(cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Distinct effective mechanism states seen in a tier."""
    seen = {json.dumps(c["effective_state"], sort_keys=True) for c in cells}
    return [json.loads(state) for state in sorted(seen)]


def _interval(values: list[float]) -> dict[str, Any]:
    return {
        "median": statistics.median(values) if values else None,
        "q05": quantile(values, CENTRAL_INTERVAL[0]),
        "q95": quantile(values, CENTRAL_INTERVAL[1]),
    }


def _covers(interval: dict[str, Any], value: float) -> bool | None:
    if interval["q05"] is None:
        return None
    return interval["q05"] <= value <= interval["q95"]


def _infirmary_tier_summary(
    cells: list[dict[str, Any]], target: dict[str, Any],
) -> dict[str, Any] | None:
    censored = [
        c for c in cells if c.get("infirmary_attack_rate_censored") is not None
    ]
    if not censored:
        return None
    inf_eval = [c for c in censored if c.get("infirmary_evaluable")]
    lags = [
        float(c["infirmary_lag_days_censored"])
        for c in inf_eval
        if c.get("infirmary_lag_days_censored") is not None
    ]
    target_lag = target["crew_minus_passenger_peak_lag_days"]
    block: dict[str, Any] = {
        "cells_with_censored_infirmary": len(censored),
        "evaluable_infirmary": len(inf_eval),
        "lag_days_censored": {
            **_interval(lags),
            "target": target_lag,
            "target_in_central_90": _covers(_interval(lags), target_lag),
        },
    }
    for role in ROLES:
        finals = target["investigation_finals"][role]
        rates = [float(c["infirmary_attack_rate_censored"][role]) for c in censored]
        peaks = [
            float(c["infirmary_peak_day_censored"][role])
            for c in inf_eval
            if c["infirmary_peak_day_censored"][role] is not None
        ]
        block[role] = {
            "attack_rate_censored": {
                **_interval(rates),
                "target": finals["cases"] / finals["denominator"],
            },
            "peak_day_censored": {
                **_interval(peaks),
                "target": target["peak_day_index"][role],
            },
        }
    return block


def tier_summary(
    cells: list[dict[str, Any]], target: dict[str, Any], same_ship: bool,
) -> dict[str, Any]:
    """Seed-ensemble summary of one tier against the target."""
    evaluable = [c for c in cells if c["evaluable"]]
    lags = [c["lag_days"] for c in evaluable if c["lag_days"] is not None]
    lags_first_seven = [
        c["lag_days_first_seven"] for c in evaluable
        if c["lag_days_first_seven"] is not None
    ]
    target_lag = target["crew_minus_passenger_peak_lag_days"]
    out: dict[str, Any] = {
        "cells": len(cells),
        "evaluable": len(evaluable),
        "lag_days": {
            **_interval(lags),
            "p_equal_target": _share(lags, target_lag),
            "p_crew_later": (
                None if not lags else sum(v >= 1 for v in lags) / len(lags)
            ),
            "target": target_lag,
            "target_in_central_90": _covers(_interval(lags), target_lag),
        },
        "lag_days_first_seven": {
            **_interval(lags_first_seven),
            "p_equal_target": _share(lags_first_seven, target_lag),
            "p_crew_later": (
                None if not lags_first_seven
                else sum(v >= 1 for v in lags_first_seven) / len(lags_first_seven)
            ),
            "target": target_lag,
            "target_in_central_90": _covers(
                _interval(lags_first_seven), target_lag,
            ),
        },
        "lag_days_incident": _interval([
            float(c["lag_days_incident"]) for c in evaluable
            if c["lag_days_incident"] is not None
        ]),
        "incident_curve_approximated": any(
            c["incident_is_approximation"] for c in cells
        ),
        "response_sop_cells": {
            sop: sum(c["response_sop_first_epoch"][sop] is not None for c in cells)
            for sop in RESPONSE_SOPS
        },
        "effective_state": _states(cells),
        "embarkation_declarations_max": {
            role: max(
                (c["preboarding_reportable"][role] for c in cells), default=0,
            )
            for role in ROLES
        },
        "epoch_zero_reported_max": {
            role: max((c["epoch_zero_reported"][role] for c in cells), default=0)
            for role in ROLES
        },
    }
    for role in ROLES:
        peaks = [c["peak_day"][role] for c in evaluable]
        peaks7 = [
            c["peak_day_first_seven"][role] for c in evaluable
            if c["peak_day_first_seven"][role] is not None
        ]
        finals = target["investigation_finals"][role]
        posting = target["posting_figures"][role]
        onset_rate = [c["onset_attack_rate"][role] for c in cells]
        reported_rate = [c["reported_attack_rate"][role] for c in cells]
        curve_distance = [
            d for d in (
                total_variation(
                    c["aboard_curve"][role], target["onsets_by_day"][role],
                )
                for c in evaluable
            ) if d is not None
        ]
        block = {
            "peak_day": {
                **_interval(peaks),
                "p_equal_target": _share(peaks, target["peak_day_index"][role]),
                "p_within_one_day": _share(
                    peaks, target["peak_day_index"][role], 1,
                ),
                "target": target["peak_day_index"][role],
                "target_in_central_90": _covers(
                    _interval(peaks), target["peak_day_index"][role],
                ),
                "tied_cells": sum(c["peak_tied"][role] for c in evaluable),
            },
            "peak_day_first_seven": {
                **_interval(peaks7),
                "p_equal_target": _share(
                    peaks7, target["peak_day_index"][role],
                ),
                "p_within_one_day": _share(
                    peaks7, target["peak_day_index"][role], 1,
                ),
                "target": target["peak_day_index"][role],
                "target_in_central_90": _covers(
                    _interval(peaks7), target["peak_day_index"][role],
                ),
            },
            "peak_day_incident": _interval([
                float(c["peak_day_incident"][role]) for c in evaluable
                if c["peak_day_incident"][role] is not None
            ]),
            "incident_onset_total": _interval([
                float(c["onset_total_incident"][role]) for c in cells
            ]),
            "onset_attack_rate": {
                **_interval(onset_rate),
                "target": finals["cases"] / finals["denominator"],
            },
            "reported_attack_rate_vs_posting": {
                **_interval(reported_rate),
                "target": posting["cases"] / posting["denominator"],
            },
            "curve_total_variation": _interval(curve_distance),
        }
        if same_ship:
            totals = [float(c["onset_total"][role]) for c in evaluable]
            block["onset_total_all_cells"] = _interval(
                [float(c["onset_total"][role]) for c in cells],
            )
            block["onset_total"] = {
                **_interval(totals),
                "target": finals["cases"],
                "target_in_central_90": _covers(
                    _interval(totals), finals["cases"],
                ),
            }
            block["onset_total_first_seven_days"] = _interval([
                float(c["onset_total_first_seven_days"][role])
                for c in evaluable
            ])
        out[role] = block
    inf_summary = _infirmary_tier_summary(cells, target)
    if inf_summary is not None:
        out["infirmary_censored"] = inf_summary
    return out


def paired_contrast(
    explorer: list[dict[str, Any]], mega: list[dict[str, Any]],
) -> dict[str, Any]:
    """Explorer minus mega on shared seed labels (bundle, not geometry)."""
    by_seed = {c["seed"]: c for c in mega}
    pairs = [(c, by_seed[c["seed"]]) for c in explorer if c["seed"] in by_seed]
    both = [(e, m) for e, m in pairs if e["evaluable"] and m["evaluable"]]
    out: dict[str, Any] = {
        "pairs": len(pairs),
        "pairs_both_evaluable": len(both),
        "lag_days_diff": _interval([
            float(e["lag_days"] - m["lag_days"]) for e, m in both
            if e["lag_days"] is not None and m["lag_days"] is not None
        ]),
    }
    for role in ROLES:
        out[role] = {
            "peak_day_diff": _interval([
                float(e["peak_day"][role] - m["peak_day"][role])
                for e, m in both
            ]),
            "onset_attack_rate_diff": _interval([
                e["onset_attack_rate"][role] - m["onset_attack_rate"][role]
                for e, m in pairs
            ]),
        }
    return out


def _mean_daily_diff(
    pairs: list[tuple[dict[str, Any], dict[str, Any]]], curve: str,
) -> dict[str, list[float] | None]:
    """Mean over pairs of the per-day difference of one curve, per role."""
    out: dict[str, list[float] | None] = {}
    for role in ROLES:
        rows = [
            [a - b for a, b in zip(left[curve][role], right[curve][role])]
            for left, right in pairs
        ]
        out[role] = (
            [sum(day) / len(rows) for day in zip(*rows)] if rows else None
        )
    return out


def arm_contribution(
    reference: list[dict[str, Any]], arm: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reference minus arm on paired seeds of one hull: what the arm removed.

    Every pair is used, quiet cells included; nothing here is a criterion.
    """
    by_seed = {c["seed"]: c for c in arm}
    pairs = [(c, by_seed[c["seed"]]) for c in reference if c["seed"] in by_seed]
    curves = ("onset_curve", "reported_curve")
    out: dict[str, Any] = {
        "pairs": len(pairs),
        "pairs_identical_curves": sum(
            all(r[c] == a[c] for c in curves) for r, a in pairs
        ),
        "mean_daily_onset_diff": _mean_daily_diff(pairs, "onset_curve"),
        "mean_cumulative_reported_diff": _mean_daily_diff(
            pairs, "reported_curve",
        ),
    }
    for role in ROLES:
        out[role] = {
            key: _interval([r[key][role] - a[key][role] for r, a in pairs])
            for key in ("onset_attack_rate", "reported_attack_rate")
        }
    out["contrast"] = paired_contrast(reference, arm)
    return out


def _hull_contrasts(
    manifest: dict[str, Any], by_tier: dict[str, list[dict[str, Any]]],
    arm: str,
) -> dict[str, Any]:
    """Explorer minus mega per introduction, within one arm."""
    explorer_platform = manifest["platform"]
    contrasts = {}
    for introduction in manifest["introduction_blocks"]:
        names = {
            tier["platform"]: name for name, tier in manifest["tiers"].items()
            if tier["introduction"] == introduction
            and tier.get("arm", REFERENCE_ARM) == arm
        }
        mega = [p for p in names if p != explorer_platform]
        if explorer_platform in names and mega:
            contrasts[introduction] = paired_contrast(
                by_tier[names[explorer_platform]], by_tier[names[mega[0]]],
            )
    return contrasts


def _arm_readouts(
    manifest: dict[str, Any], by_tier: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Per declared arm: its contribution per hull and its hull contrast."""
    out = {}
    for arm, block in (manifest.get("arm_blocks") or {}).items():
        out[arm] = {
            "changed_paths": block["changed_paths"],
            "reference_minus_arm": {
                arm_tier: {
                    "reference_tier": reference_tier,
                    "platform": manifest["tiers"][arm_tier]["platform"],
                    **arm_contribution(
                        by_tier[reference_tier], by_tier[arm_tier],
                    ),
                }
                for arm_tier, reference_tier in block["paired_with"].items()
            },
            "explorer_minus_mega": _hull_contrasts(manifest, by_tier, arm),
        }
    return out


def build_readout(
    payloads: list[dict[str, Any]], manifest: dict[str, Any],
    target: dict[str, Any], expect_sha: str | None = None,
) -> dict[str, Any]:
    defects: list[dict[str, Any]] = []
    by_tier: dict[str, list[dict[str, Any]]] = {t: [] for t in manifest["tiers"]}
    expected = {
        tier_id: set(tier["seeds"])
        for tier_id, tier in manifest["tiers"].items()
    }
    unexpected: dict[str, set[int]] = {t: set() for t in manifest["tiers"]}
    seen: set[tuple[str, int]] = set()
    for payload in payloads:
        key = (payload["tier"], payload["seed"])
        if key in seen:
            defects.append({
                "tier": payload["tier"], "seed": payload["seed"],
                "problems": ["duplicate cell archive; dropped before pairing"],
            })
            continue
        seen.add(key)
        problems = audit_cell(payload, manifest, expect_sha)
        if problems:
            defects.append({
                "tier": payload["tier"], "seed": payload["seed"],
                "problems": problems,
            })
        if payload["tier"] not in expected:
            continue
        if payload["seed"] not in expected[payload["tier"]]:
            unexpected[payload["tier"]].add(payload["seed"])
            continue
        by_tier[payload["tier"]].append(cell_metrics(payload))
    coverage = {
        tier_id: {
            "expected": len(expected[tier_id]),
            "read": len(by_tier[tier_id]),
            "missing": sorted(
                expected[tier_id]
                - {cell["seed"] for cell in by_tier[tier_id]}
            ),
            "unexpected": sorted(unexpected[tier_id]),
        }
        for tier_id in manifest["tiers"]
    }
    shortfalls = [
        reason
        for tier_id, cov in coverage.items()
        for reason in (
            [f"{tier_id}: {len(cov['missing'])} seeds missing"]
            if cov["missing"] else []
        )
        + (
            [f"{tier_id}: {len(cov['unexpected'])} unexpected seeds"]
            if cov["unexpected"] else []
        )
    ]
    reasons = list(shortfalls)
    if defects:
        reasons.append(f"{len(defects)} audit defect(s)")
    if expect_sha is None:
        reasons.append("no expected source reference (--expect-sha)")
    status = "complete" if not reasons else "partial"
    explorer_platform = manifest["platform"]
    tiers = {
        tier: tier_summary(
            cells, target,
            manifest["tiers"][tier]["platform"] == explorer_platform,
        )
        for tier, cells in by_tier.items()
    }
    contrasts = _hull_contrasts(manifest, by_tier, REFERENCE_ARM)
    return {
        "campaign": manifest["campaign"],
        "expected_cells": sum(len(t["seeds"]) for t in manifest["tiers"].values()),
        "cells": len(payloads),
        "engine_git_sha": sorted({str(p["engine_git_sha"]) for p in payloads}),
        "status": status,
        "incomplete_reasons": reasons,
        "coverage": coverage,
        "defects": defects,
        "target": target,
        "tiers": tiers,
        "explorer_minus_mega": contrasts,
        "arms": _arm_readouts(manifest, by_tier),
    }


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _span(stats: dict[str, Any], digits: int = 2) -> str:
    return (
        f"{_fmt(stats['median'], digits)} "
        f"[{_fmt(stats['q05'], digits)}, {_fmt(stats['q95'], digits)}]"
    )


def _curve(values: list[float] | None) -> str:
    if values is None:
        return "—"
    return ", ".join(f"{value:+.2f}" for value in values)


def _arm_markdown(arm: str, block: dict[str, Any]) -> list[str]:
    changed = "; ".join(
        f"`{c['path']}` {c['baseline']} → {c['arm']}"
        for c in block["changed_paths"]
    )
    lines = [
        "",
        f"Declared arm `{arm}` ({changed}). Reference tier minus arm tier "
        "on paired seeds of the same hull: what the changed path "
        "contributes. All pairs, quiet cells included; reported, never "
        "judged:",
        "",
        "| Arm tier | Pairs | Identical curves | Pax onset AR diff | "
        "Crew onset AR diff | Pax reported AR diff | Crew reported AR diff |",
        "|---|---:|---:|---|---|---|---|",
    ]
    for tier, row in block["reference_minus_arm"].items():
        lines.append(
            f"| `{tier}` | {row['pairs']} | {row['pairs_identical_curves']} | "
            f"{_span(row['passenger']['onset_attack_rate'], 4)} | "
            f"{_span(row['crew']['onset_attack_rate'], 4)} | "
            f"{_span(row['passenger']['reported_attack_rate'], 4)} | "
            f"{_span(row['crew']['reported_attack_rate'], 4)} |",
        )
    lines += [
        "",
        "Mean paired difference by voyage day (reference minus arm):",
        "",
        "| Arm tier | Curve | Passengers | Crew |",
        "|---|---|---|---|",
    ]
    for tier, row in block["reference_minus_arm"].items():
        for label, key in (
            ("daily onsets", "mean_daily_onset_diff"),
            ("cumulative reported", "mean_cumulative_reported_diff"),
        ):
            lines.append(
                f"| `{tier}` | {label} | {_curve(row[key]['passenger'])} | "
                f"{_curve(row[key]['crew'])} |",
            )
    lines += [
        "",
        f"Explorer minus mega within arm `{arm}` (both hulls on the arm "
        "value):",
        "",
        "| Introduction | Pairs | Both evaluable | Lag diff | "
        "Pax onset AR diff | Crew onset AR diff |",
        "|---|---:|---:|---|---|---|",
    ]
    for introduction, row in block["explorer_minus_mega"].items():
        lines.append(
            f"| {introduction} | {row['pairs']} | "
            f"{row['pairs_both_evaluable']} | "
            f"{_span(row['lag_days_diff'], 1)} | "
            f"{_span(row['passenger']['onset_attack_rate_diff'], 4)} | "
            f"{_span(row['crew']['onset_attack_rate_diff'], 4)} |",
        )
    return lines


def build_markdown(readout: dict[str, Any]) -> str:
    target = readout["target"]
    lines = [
        f"# {readout['campaign']} reconstruction table",
        "",
        f"Cells read: {readout['cells']} of {readout['expected_cells']}. "
        f"Engine: {', '.join(readout['engine_git_sha']) or 'n/a'}. "
        f"Audit defects: {len(readout['defects'])}.",
        "",
        f"Status: **{readout['status']}**"
        + (
            " -- " + "; ".join(readout["incomplete_reasons"])
            if readout["incomplete_reasons"] else ""
        ) + ". A readout is complete only when coverage is exact, no "
        "audit defects stand, and --expect-sha named the source "
        "reference.",
        "",
        "Model entries are median [5th, 95th percentile] over seeds. Peak "
        "days count from 0 = embarkation day "
        f"({target['day_labels'][0]}). Peaks and the lag use onsets "
        "excluding the declared seeds, on evaluable cells only.",
        "",
        "| Tier | Cells | Evaluable | Pax peak day | Crew peak day | "
        "Lag (crew - pax) | P(lag = target) | Pax onset AR | Crew onset AR | "
        "Target lag in central 90% |",
        "|---|---:|---:|---|---|---|---:|---|---|---|",
        f"| Empirical ({target['voyage']}) | | | "
        f"{target['peak_day_index']['passenger']} | "
        f"{target['peak_day_index']['crew']} | "
        f"{target['crew_minus_passenger_peak_lag_days']} | | "
        + " | ".join(
            _fmt(
                target["investigation_finals"][role]["cases"]
                / target["investigation_finals"][role]["denominator"], 4,
            )
            for role in ROLES
        ) + " | |",
    ]
    for tier, block in readout["tiers"].items():
        lines.append(
            f"| `{tier}` | {block['cells']} | {block['evaluable']} | "
            f"{_span(block['passenger']['peak_day'], 1)} | "
            f"{_span(block['crew']['peak_day'], 1)} | "
            f"{_span(block['lag_days'], 1)} | "
            f"{_fmt(block['lag_days']['p_equal_target'])} | "
            f"{_span(block['passenger']['onset_attack_rate'], 4)} | "
            f"{_span(block['crew']['onset_attack_rate'], 4)} | "
            f"{_fmt(block['lag_days']['target_in_central_90'])} |",
        )
    lines += [
        "",
        "Reported-case attack rates against the posting figures "
        "(cross-posting comparison only):",
        "",
        "| Tier | Pax reported AR | Crew reported AR | "
        "Embarkation declarations, max (pax / crew) | "
        "Reported by end of epoch 0, max (pax / crew) | "
        "Cells with SOP-007 / SOP-009 |",
        "|---|---|---|---|---|---|",
        "| Posting | " + " | ".join(
            _fmt(
                target["posting_figures"][role]["cases"]
                / target["posting_figures"][role]["denominator"], 4,
            )
            for role in ROLES
        ) + " | | | |",
    ]
    for tier, block in readout["tiers"].items():
        declared = block["embarkation_declarations_max"]
        zero = block["epoch_zero_reported_max"]
        sop = block["response_sop_cells"]
        lines.append(
            f"| `{tier}` | "
            f"{_span(block['passenger']['reported_attack_rate_vs_posting'], 4)} | "
            f"{_span(block['crew']['reported_attack_rate_vs_posting'], 4)} | "
            f"{declared['passenger']} / {declared['crew']} | "
            f"{zero['passenger']} / {zero['crew']} | "
            f"{sop['SOP-007']} / {sop['SOP-009']} |",
        )
    lines += [
        "",
        "Hull-dependent effective state and timing sensitivity "
        "(share of evaluable cells with the peak within one day of the "
        "target; Explorer onset totals over the first seven days):",
        "",
        "| Tier | Exposure cap requested / active | Rhythm layer active | "
        "Pax peak within 1 day | Crew peak within 1 day | "
        "Pax onsets, days 0-6 | Crew onsets, days 0-6 |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for tier, block in readout["tiers"].items():
        states = block["effective_state"]
        first_seven = [
            _span(block[role]["onset_total_first_seven_days"], 0)
            if "onset_total_first_seven_days" in block[role] else "n/a"
            for role in ROLES
        ]
        lines.append(
            f"| `{tier}` | "
            + ", ".join(
                f"{_fmt(s['exposure_cap_requested'])} / "
                f"{_fmt(s['exposure_cap_active'])}" for s in states
            ) + " | "
            + ", ".join(_fmt(s["rhythm_layer_active"]) for s in states)
            + f" | {_fmt(block['passenger']['peak_day']['p_within_one_day'])}"
            f" | {_fmt(block['crew']['peak_day']['p_within_one_day'])}"
            f" | {first_seven[0]} | {first_seven[1]} |",
        )
    lines += [
        "",
        "Embarkation declarations are the engine's pre-boarding report "
        "counter (crew only; the VSP 4.1.1.2 reportable clause does not "
        "cover passengers). Reports by the end of epoch 0 add sick-call "
        "reports made during that epoch.",
        "",
        "Explorer minus mega on shared seed labels. The two hulls differ in "
        "geometry and in complement, so a difference is attributed to the "
        "bundle, not to geometry:",
        "",
        "| Introduction | Pairs | Both evaluable | Lag diff | "
        "Pax peak-day diff | Crew peak-day diff | Pax onset AR diff | "
        "Crew onset AR diff |",
        "|---|---:|---:|---|---|---|---|---|",
    ]
    for introduction, block in readout["explorer_minus_mega"].items():
        lines.append(
            f"| {introduction} | {block['pairs']} | "
            f"{block['pairs_both_evaluable']} | "
            f"{_span(block['lag_days_diff'], 1)} | "
            f"{_span(block['passenger']['peak_day_diff'], 1)} | "
            f"{_span(block['crew']['peak_day_diff'], 1)} | "
            f"{_span(block['passenger']['onset_attack_rate_diff'], 4)} | "
            f"{_span(block['crew']['onset_attack_rate_diff'], 4)} |",
        )
    lines += [
        "",
        "Temporal comparators. The main window pairs each of the eight "
        "date labels with a model day (the declared inclusive-day "
        "approximation); the first block here restricts the same metrics "
        "to the first seven elapsed days. The incident curve drops every "
        "agent infected at initialize -- all prevalent boarders, not only "
        "the five declared seeds -- and answers the incident-onset "
        "question the observed-onset curve cannot:",
        "",
        "| Tier | Pax peak, days 0-6 | Crew peak, days 0-6 | "
        "Lag, days 0-6 | Pax incident peak | Crew incident peak | "
        "Incident lag | Pax incident onsets | Crew incident onsets |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for tier, block in readout["tiers"].items():
        approx = " (approx.)" if block["incident_curve_approximated"] else ""
        lines.append(
            f"| `{tier}` | "
            f"{_span(block['passenger']['peak_day_first_seven'], 1)} | "
            f"{_span(block['crew']['peak_day_first_seven'], 1)} | "
            f"{_span(block['lag_days_first_seven'], 1)} | "
            f"{_span(block['passenger']['peak_day_incident'], 1)}{approx} | "
            f"{_span(block['crew']['peak_day_incident'], 1)}{approx} | "
            f"{_span(block['lag_days_incident'], 1)}{approx} | "
            f"{_span(block['passenger']['incident_onset_total'], 0)}{approx} | "
            f"{_span(block['crew']['incident_onset_total'], 0)}{approx} |",
        )
    lines += [
        "",
        "`(approx.)` marks incident columns read from an archive written "
        "before the incident curve existed: the value is the "
        "excluding-declared-seeds curve, which still counts boarding "
        "prevalence beyond the five declared seeds.",
    ]
    for arm, block in readout.get("arms", {}).items():
        lines += _arm_markdown(arm, block)
    if readout["defects"]:
        lines += ["", "Audit defects:", ""]
        lines += [
            f"- `{d['tier']}` seed {d['seed']}: {'; '.join(d['problems'])}"
            for d in readout["defects"]
        ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results", default="out/noro/explorer_reconstruction_posthand_01",
        help="directory holding the cell zips (searched recursively)",
    )
    parser.add_argument(
        "--out", default="telemetry_buffer/noro_explorer_reconstruction_posthand_01",
        help="directory for readout.json and reconstruction_table.md",
    )
    parser.add_argument(
        "--expect-sha", default=None,
        help="named reference commit; a cell from another engine is a defect",
    )
    parser.add_argument(
        "--allow-partial", action="store_true",
        help="exit 0 on a partial readout with no defects (canary reads); "
             "without it only a complete readout exits 0",
    )
    args = parser.parse_args(argv)
    manifest = json.loads(
        (_CAMPAIGN_DIR / "manifest.json").read_text(encoding="utf-8"),
    )
    target = json.loads(
        (_CAMPAIGN_DIR / "empirical_target.json").read_text(encoding="utf-8"),
    )
    payloads = load_cells(confined(args.results))
    readout = build_readout(payloads, manifest, target, args.expect_sha)
    out_dir = confined(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    table = build_markdown(readout)
    confined(out_dir / "readout.json").write_text(
        json.dumps(readout, indent=1) + "\n", encoding="utf-8",
    )
    confined(out_dir / "reconstruction_table.md").write_text(
        table, encoding="utf-8",
    )
    print(table)
    if readout["status"] == "complete":
        return 0
    return 0 if args.allow_partial and not readout["defects"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
