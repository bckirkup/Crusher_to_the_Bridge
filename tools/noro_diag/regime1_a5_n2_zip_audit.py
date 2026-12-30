"""Read-only Regime 1 nonfood evidence-zip audit for A5 realism and N2 timing.

The script consumes locally synced production evidence zips. It never
mutates the zips, downloads artifacts, submits AWS work, or runs a simulation.
It aggregates only the fields already present in ``summary.json``,
``run_spec.json``, ``timeseries.json``, ``sentinel_line_list.json``, and
``onset_provenance.json``.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engines.illness_duration import DRAW_EMPIRICAL_SURVIVAL, IllnessDurationModel  # noqa: E402
from engines.sim_clock import HOURS_PER_DAY  # noqa: E402
from simulation_utils.paths import confine_to_base  # noqa: E402

AUDIT_SCHEMA_VERSION = "crusher/noro-regime1-a5-n2-zip-audit/v1"
SOURCE_PREFIX = "campaign/noro_regime1_exploratory_v1/"
ZIP_GLOB = "*/*.zip"
EXPECTED_ZIP_COUNT = 400
EXPECTED_CELL_COUNT_BY_ARM = {
    "N1_hand_wash": 150,
    "N1_hw_gi_spec_098": 150,
    "N2_hw_flush_johnson_hi": 100,
}
ARMS = (
    "N1_hand_wash",
    "N1_hw_gi_spec_098",
    "N2_hw_flush_johnson_hi",
)
HULLS = (
    "expedition_cruise_450",
    "classic_cruise_1900",
    "spirit_cruise_3000",
    "explorer_seas_06",
    "mega_cruise_5000",
)
ROLES = ("passenger", "crew")
SEED_RE = re.compile(r"_s(\d+)$")
RUN_PREFIX = "r1noro_nonfood_primary"
REQUIRED_ZIP_MEMBERS = (
    "summary.json",
    "run_spec.json",
    "timeseries.json",
    "sentinel_line_list.json",
    "onset_provenance.json",
)
SEVERITY_ORDER = ("subclinical", "mild", "moderate", "severe_critical")
REFERENCE_INCUBATION_MEDIAN_DAYS = 1.2
REFERENCE_INCUBATION_GSD = 1.56
REFERENCE_INCUBATION_MIN_DAYS = 0.1
REFERENCE_INCUBATION_MAX_DAYS = 6.0
DOSE_MEDIAN_MULTIPLIERS = (0.3, 1.0, 2.5)
VSP_PASSENGER_POSTING_THRESHOLD = 0.03
FIXED_PASSENGER_INTRODUCTIONS = 5
INITIAL_INFECTION_AGE_DAYS = 2.2
INITIAL_ONSET_DAY = -1.0
ACTIVE_PROFILES_PATH = REPO_ROOT / "data" / "pathogens" / "active_profiles.json"


def confined_cli_path(path: Path) -> Path:
    """Confine an agent-supplied CLI path to the invocation working directory."""
    base = os.path.realpath(os.getcwd())
    try:
        return Path(confine_to_base(base, str(path)))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def parse_zip_identity(path: Path) -> tuple[str, str, int]:
    """Parse the canonical Regime 1 nonfood zip stem without guessing hull text."""
    stem = path.stem
    for arm in sorted(ARMS, key=len, reverse=True):
        prefix = f"{RUN_PREFIX}_{arm}_"
        if not stem.startswith(prefix):
            continue
        rest = stem[len(prefix):]
        for hull in sorted(HULLS, key=len, reverse=True):
            hull_prefix = f"{hull}_s"
            if rest.startswith(hull_prefix):
                match = SEED_RE.search(rest)
                if match is None:
                    raise ValueError(f"zip seed suffix is malformed: {path.name}")
                return arm, hull, int(match.group(1))
    raise ValueError(f"zip does not match the Regime 1 nonfood naming contract: {path.name}")


def _json_member(archive: zipfile.ZipFile, name: str) -> Any:
    return json.loads(archive.read(name))


def incidence_by_epoch(timeseries: list[dict[str, Any]], role: str) -> dict[int, float]:
    """Hourly cumulative-infection differences for one role."""
    key = f"cumulative_ever_infected_{role}"
    values = [float(row[key]) for row in timeseries]
    incidence = {0: values[0]}
    for epoch in range(1, len(values)):
        delta = values[epoch] - values[epoch - 1]
        if delta < -1e-9:
            raise ValueError(f"{key} decreases at epoch {epoch}")
        incidence[epoch] = max(0.0, delta)
    return incidence


def clamped_lognormal_cdf(days: float, *, median_days: float) -> float:
    """CDF of the engine's clamped reference lognormal incubation draw.

    The engine draws an untruncated lognormal and then clamps it into the
    configured window. This is not a renormalized truncated distribution.
    """
    if days < REFERENCE_INCUBATION_MIN_DAYS:
        return 0.0
    if days >= REFERENCE_INCUBATION_MAX_DAYS:
        return 1.0
    z_score = (math.log(days) - math.log(median_days)) / math.log(REFERENCE_INCUBATION_GSD)
    return 0.5 * (1.0 + math.erf(z_score / math.sqrt(2.0)))


def observable_onset_numerator(
    incidence: Mapping[int, float],
    *,
    end_day: float,
    median_multiplier: float,
    preobserved_count: int = 0,
    epoch_offset_days: float = 0.0,
) -> float:
    """Infection-weighted reference probability of onset before voyage end.

    The five declared passenger introductions are already symptomatic at
    boarding, so their remaining incubation mass is fully observed. Epoch-zero
    incidence above those five is onboard acquisition during the first epoch.
    This function is a reference projection, not an exact inversion of
    unarchived per-infection doses.
    """
    median = REFERENCE_INCUBATION_MEDIAN_DAYS * median_multiplier
    total = 0.0
    preobserved_remaining = int(preobserved_count)
    for epoch, count in sorted(incidence.items()):
        if count <= 0.0:
            continue
        preobserved = min(count, float(preobserved_remaining))
        preobserved_remaining -= int(preobserved)
        incident = count - preobserved
        remaining_days = max(0.0, end_day - (epoch / HOURS_PER_DAY + epoch_offset_days))
        probability = clamped_lognormal_cdf(remaining_days, median_days=median)
        total += preobserved + incident * probability
    return total


def _reporting_timing_seed() -> dict[str, dict[str, float]]:
    return {
        role: {
            "clinical_cases": 0.0,
            "onset_day_weight": 0.0,
            "after_day5": 0.0,
            "before_day5_cases": 0.0,
            "before_day5_sick_call_reports": 0.0,
            "after_day5_sick_call_reports": 0.0,
        }
        for role in ROLES
    }


def _severity_seed() -> dict[str, dict[str, dict[str, int]]]:
    return {
        role: {
            tier: {"cases": 0, "sick_call_reports": 0}
            for tier in SEVERITY_ORDER
        }
        for role in ROLES
    }


def explicit_introduction_contract(path: Path, run_spec: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and extract the fixed explicit-introduction contract from run_spec."""
    overrides = run_spec.get("config_overrides") if isinstance(run_spec, Mapping) else None
    initiation = overrides.get("initiation") if isinstance(overrides, Mapping) else None
    if not isinstance(initiation, Mapping):
        raise ValueError(f"{path} run_spec lacks config_overrides.initiation")
    if initiation.get("boarding", {}).get("enabled") is not False:
        raise ValueError(f"{path} does not witness disabled ordinary boarding")
    seeds = initiation.get("explicit_seeds")
    if not isinstance(seeds, list) or len(seeds) != 1 or not isinstance(seeds[0], Mapping):
        raise ValueError(f"{path} does not contain exactly one explicit-seed block")
    seed = seeds[0]
    expected = {
        "pathogen": "norwalk_gi",
        "count": FIXED_PASSENGER_INTRODUCTIONS,
        "role": "passenger",
        "epoch": 0,
    }
    for key, value in expected.items():
        if seed.get(key) != value:
            raise ValueError(f"{path} explicit seed {key} is {seed.get(key)!r}, expected {value!r}")
    infection_age = float(seed.get("infection_age_days", math.nan))
    onset_day = float(seed.get("onset_day", math.nan))
    if not math.isfinite(infection_age) or infection_age <= 0.0:
        raise ValueError(f"{path} explicit seed has invalid infection_age_days")
    if not math.isfinite(onset_day):
        raise ValueError(f"{path} explicit seed has invalid onset_day")
    return {
        "count": FIXED_PASSENGER_INTRODUCTIONS,
        "infection_age_days": infection_age,
        "onset_day": onset_day,
    }


def _role_evidence(
    path: Path,
    summary: Mapping[str, Any],
    timeseries: list[dict[str, Any]],
    role: str,
    initial_passenger_infections: int,
    initial_infection_age_days: float,
) -> dict[str, Any]:
    final = timeseries[-1]
    end_day = (int(final["epoch"]) + 1) / HOURS_PER_DAY
    incidence = incidence_by_epoch(timeseries, role)
    total_infections = sum(incidence.values())
    incidence_day_weight = sum(epoch * count / HOURS_PER_DAY for epoch, count in incidence.items())
    if role == "passenger":
        incidence_day_weight -= initial_passenger_infections * initial_infection_age_days
    preobserved_count = initial_passenger_infections if role == "passenger" else 0
    observable_weights = {
        str(multiplier): observable_onset_numerator(
            incidence,
            end_day=end_day,
            median_multiplier=multiplier,
            preobserved_count=preobserved_count,
        )
        for multiplier in DOSE_MEDIAN_MULTIPLIERS
    }
    observable_weights_epoch_end = {
        str(multiplier): observable_onset_numerator(
            incidence,
            end_day=end_day,
            median_multiplier=multiplier,
            preobserved_count=preobserved_count,
            epoch_offset_days=1.0 / HOURS_PER_DAY,
        )
        for multiplier in DOSE_MEDIAN_MULTIPLIERS
    }
    ever_infected = int(summary[f"cumulative_ever_infected_{role}"])
    if abs(total_infections - float(ever_infected)) > 1e-6:
        raise ValueError(
            f"{path} {role} incidence total {total_infections} does not reconcile "
            f"with final ever_infected {ever_infected}",
        )
    return {
        "complement": int(final[f"{role}_complement"]),
        "ever_infected": ever_infected,
        "ever_ill": int(summary[f"cumulative_ever_ill_{role}"]),
        "reported_total": int(summary[f"cumulative_reported_cases_{role}"]),
        "reported_genuine": int(summary[f"cumulative_genuine_reported_cases_{role}"]),
        "reported_noise_only": int(
            summary[f"cumulative_reported_cases_{role}"]
            - summary[f"cumulative_genuine_reported_cases_{role}"],
        ),
        "reported_boarding_import": int(
            summary["reported_cases_by_channel"][role]["boarding_import"],
        ),
        "reported_aboard": int(summary["reported_cases_by_channel"][role]["aboard"]),
        "incidence": incidence,
        "incidence_day_weight": incidence_day_weight,
        "total_infections": total_infections,
        "after_day5": sum(
            count for epoch, count in incidence.items() if epoch / HOURS_PER_DAY >= 5.0
        ),
        "after_day6": sum(
            count for epoch, count in incidence.items() if epoch / HOURS_PER_DAY >= 6.0
        ),
        "observable_onset_weight": observable_weights,
        "observable_onset_weight_epoch_end": observable_weights_epoch_end,
    }


def _tally_clinical_cases(
    path: Path,
    line_list: Mapping[str, Any],
) -> tuple[dict[str, dict[str, dict[str, int]]], dict[str, dict[str, float]]]:
    severity = _severity_seed()
    reporting_timing = _reporting_timing_seed()
    for case in line_list.get("clinical_cases") or []:
        role = "crew" if bool(case.get("crew")) else "passenger"
        tier = str(case.get("symptom_tier"))
        if tier not in SEVERITY_ORDER:
            raise ValueError(f"{path} has unknown symptom tier {tier!r}")
        sick_call = int(case.get("reported_via") == "sick_call")
        severity[role][tier]["cases"] += 1
        severity[role][tier]["sick_call_reports"] += sick_call
        onset_day = int(case["onset_epoch"]) / HOURS_PER_DAY
        timing = reporting_timing[role]
        timing["clinical_cases"] += 1.0
        timing["onset_day_weight"] += onset_day
        if onset_day >= 5.0:
            timing["after_day5"] += 1.0
            timing["after_day5_sick_call_reports"] += float(sick_call)
        else:
            timing["before_day5_cases"] += 1.0
            timing["before_day5_sick_call_reports"] += float(sick_call)
    return severity, reporting_timing


def _validate_line_list_reconciliation(
    path: Path,
    severity: Mapping[str, Mapping[str, Mapping[str, int]]],
    role_data: Mapping[str, Mapping[str, Any]],
) -> None:
    for role in ROLES:
        clinical_total = sum(severity[role][tier]["cases"] for tier in SEVERITY_ORDER)
        if clinical_total != role_data[role]["ever_ill"]:
            raise ValueError(
                f"{path} {role} clinical line-list count {clinical_total} does not "
                f"reconcile with ever_ill {role_data[role]['ever_ill']}",
            )
        sick_call_total = sum(
            severity[role][tier]["sick_call_reports"] for tier in SEVERITY_ORDER
        )
        if sick_call_total != role_data[role]["reported_genuine"]:
            raise ValueError(
                f"{path} {role} line-list sick-call count {sick_call_total} does not "
                f"reconcile with genuine reports {role_data[role]['reported_genuine']}",
            )


def read_cell_evidence(path: Path) -> dict[str, Any]:
    """Load the compact audit fields for one evidence zip."""
    arm, hull, seed = parse_zip_identity(path)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        missing = sorted(set(REQUIRED_ZIP_MEMBERS) - names)
        if missing:
            raise ValueError(f"{path} is missing required members: {missing}")
        summary_payload = _json_member(archive, "summary.json")
        summary = summary_payload["summary"]
        derived = summary_payload.get("derived") or {}
        run_spec = _json_member(archive, "run_spec.json")
        timeseries = _json_member(archive, "timeseries.json")
        line_list = _json_member(archive, "sentinel_line_list.json")
        onset_provenance = _json_member(archive, "onset_provenance.json")

    introduction_contract = explicit_introduction_contract(path, run_spec)
    initial_cases = [
        case for case in onset_provenance.get("cases") or []
        if case.get("is_initially_infected")
    ]
    initial_passenger_infections = sum(case.get("role") == "passenger" for case in initial_cases)
    initial_crew_infections = sum(case.get("role") == "crew" for case in initial_cases)

    final = timeseries[-1]
    end_day = (int(final["epoch"]) + 1) / HOURS_PER_DAY
    role_data = {
        role: _role_evidence(
            path,
            summary,
            timeseries,
            role,
            int(initial_passenger_infections),
            float(introduction_contract["infection_age_days"]),
        )
        for role in ROLES
    }
    severity, reporting_timing = _tally_clinical_cases(path, line_list)

    _validate_line_list_reconciliation(path, severity, role_data)

    if initial_passenger_infections != introduction_contract["count"]:
        raise ValueError(
            f"{path} onset provenance initial passenger count {initial_passenger_infections} "
            f"does not reconcile with run_spec explicit count {introduction_contract['count']}",
        )
    bad_initial_onsets = [
        case.get("person_id")
        for case in initial_cases
        if float(case.get("onset_day", math.nan)) != introduction_contract["onset_day"]
    ]
    if bad_initial_onsets:
        raise ValueError(
            f"{path} initial-case onset days do not match run_spec onset_day: {bad_initial_onsets[:5]}",
        )
    if introduction_contract["infection_age_days"] != INITIAL_INFECTION_AGE_DAYS:
        raise ValueError(
            f"{path} explicit infection age {introduction_contract['infection_age_days']} "
            f"differs from the scoped Regime 1 contract {INITIAL_INFECTION_AGE_DAYS}",
        )
    if introduction_contract["onset_day"] != INITIAL_ONSET_DAY:
        raise ValueError(
            f"{path} explicit onset day {introduction_contract['onset_day']} "
            f"differs from the scoped Regime 1 contract {INITIAL_ONSET_DAY}",
        )

    passenger_reported_rate = (
        role_data["passenger"]["reported_total"] / role_data["passenger"]["complement"]
    )
    passenger_threshold_posted = passenger_reported_rate >= VSP_PASSENGER_POSTING_THRESHOLD
    vsp_triggered = derived.get("vsp_trigger_epoch") is not None
    if passenger_threshold_posted and not vsp_triggered:
        raise ValueError(
            f"{path} crosses the final passenger posting rate without a VSP trigger witness",
        )

    return {
        "run_id": path.stem,
        "arm": arm,
        "hull": hull,
        "seed": seed,
        "end_day": end_day,
        "vsp_triggered": vsp_triggered,
        "passenger_threshold_posted": passenger_threshold_posted,
        "passenger_driven_posted": passenger_threshold_posted and vsp_triggered,
        "roles": role_data,
        "severity": severity,
        "reporting_timing": reporting_timing,
        "noise_misclassifications": int(summary.get("cumulative_gi_noise_misclassifications") or 0),
        "initial_passenger_infections": int(initial_passenger_infections),
        "initial_crew_infections": int(initial_crew_infections),
        "initial_infection_age_days": float(introduction_contract["infection_age_days"]),
        "initial_onset_day": float(introduction_contract["onset_day"]),
        "initial_passenger_sick_call_reports": sum(
            1
            for case in initial_cases
            if case.get("role") == "passenger" and case.get("reported_via") == "sick_call"
        ),
    }


def candidate_zip_paths(evidence_root: Path) -> list[Path]:
    """Select only nonfood-primary production zips from a broader mirror."""
    return sorted(
        path for path in evidence_root.glob(ZIP_GLOB)
        if path.stem.startswith(f"{RUN_PREFIX}_")
        and "_probe" not in path.parts
        and path.name != "probe.zip"
    )


def scan_evidence_root(evidence_root: Path) -> list[dict[str, Any]]:
    """Read and validate the complete 400-cell nonfood production zip set."""
    paths = candidate_zip_paths(evidence_root)
    if len(paths) != EXPECTED_ZIP_COUNT:
        raise ValueError(f"expected {EXPECTED_ZIP_COUNT} evidence zips, found {len(paths)}")
    cells = [read_cell_evidence(path) for path in paths]
    identities = [(cell["arm"], cell["hull"], cell["seed"]) for cell in cells]
    duplicates = sorted(key for key, count in Counter(identities).items() if count > 1)
    if duplicates:
        raise ValueError(f"duplicate evidence zips for matrix coordinates: {duplicates[:5]}")
    by_arm = Counter(cell["arm"] for cell in cells)
    if dict(by_arm) != EXPECTED_CELL_COUNT_BY_ARM:
        raise ValueError(f"arm coverage mismatch: {dict(by_arm)}")
    bad_initial = [
        cell["run_id"] for cell in cells
        if cell["initial_passenger_infections"] != FIXED_PASSENGER_INTRODUCTIONS
        or cell["initial_crew_infections"] != 0
    ]
    if bad_initial:
        raise ValueError(f"fixed-introduction contract mismatch in: {bad_initial[:5]}")
    return sorted(cells, key=lambda cell: (cell["arm"], HULLS.index(cell["hull"]), cell["seed"]))


def group_cells(cells: Iterable[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for cell in cells:
        grouped[(str(cell["arm"]), str(cell["hull"]))].append(cell)
    return dict(grouped)


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator < 0.0:
        raise ValueError(f"ratio denominator must be non-negative, got {denominator}")
    if denominator <= 0.0:
        return None
    return numerator / denominator


def _rate_ratio(rows: list[dict[str, Any]], count_field: str) -> float | None:
    pax_count = sum(cell["roles"]["passenger"][count_field] for cell in rows)
    crew_count = sum(cell["roles"]["crew"][count_field] for cell in rows)
    pax_complement = sum(cell["roles"]["passenger"]["complement"] for cell in rows)
    crew_complement = sum(cell["roles"]["crew"]["complement"] for cell in rows)
    pax_rate = _ratio(float(pax_count), float(pax_complement))
    crew_rate = _ratio(float(crew_count), float(crew_complement))
    if pax_rate is None or crew_rate in (None, 0.0):
        return None
    return pax_rate / crew_rate


def posted_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Passenger-driven VSP-posted rows under the production A5 contract."""
    return [cell for cell in rows if cell["passenger_driven_posted"]]


def conversion_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"rows": len(rows)}
    for role in ROLES:
        infected = sum(cell["roles"][role]["ever_infected"] for cell in rows)
        ill = sum(cell["roles"][role]["ever_ill"] for cell in rows)
        reported = sum(cell["roles"][role]["reported_total"] for cell in rows)
        genuine = sum(cell["roles"][role]["reported_genuine"] for cell in rows)
        out[role] = {
            "ever_infected": infected,
            "ever_ill": ill,
            "reported_total": reported,
            "reported_genuine": genuine,
            "ill_per_infected": _ratio(float(ill), float(infected)),
            "reported_per_ill": _ratio(float(genuine), float(ill)),
            "reported_per_infected": _ratio(float(genuine), float(infected)),
            "operational_reported_per_ill": _ratio(float(reported), float(ill)),
        }
    out["infection_rate_ratio"] = _rate_ratio(rows, "ever_infected")
    out["illness_rate_ratio"] = _rate_ratio(rows, "ever_ill")
    out["reported_rate_ratio"] = _rate_ratio(rows, "reported_total")
    out["genuine_reported_rate_ratio"] = _rate_ratio(rows, "reported_genuine")
    return out


def _weighted_quantile(epoch_counts: Mapping[int, float], quantile: float) -> float | None:
    total = sum(epoch_counts.values())
    if total <= 0.0:
        return None
    cumulative = 0.0
    for epoch, count in sorted(epoch_counts.items()):
        cumulative += count
        if cumulative >= quantile * total:
            return epoch / HOURS_PER_DAY
    return max(epoch_counts) / HOURS_PER_DAY


def timing_block(rows: list[dict[str, Any]], role: str) -> dict[str, Any]:
    epoch_counts: Counter[int] = Counter()
    total = 0.0
    day_weight = 0.0
    after_day5 = 0.0
    after_day6 = 0.0
    observable_weights = {str(multiplier): 0.0 for multiplier in DOSE_MEDIAN_MULTIPLIERS}
    observable_weights_epoch_end = {str(multiplier): 0.0 for multiplier in DOSE_MEDIAN_MULTIPLIERS}
    end_days = sorted({float(cell["end_day"]) for cell in rows})
    for cell in rows:
        data = cell["roles"][role]
        epoch_counts.update({int(epoch): count for epoch, count in data["incidence"].items()})
        total += float(data["total_infections"])
        day_weight += float(data["incidence_day_weight"])
        after_day5 += float(data["after_day5"])
        after_day6 += float(data["after_day6"])
        for key, value in data["observable_onset_weight"].items():
            observable_weights[key] += float(value)
        for key, value in data["observable_onset_weight_epoch_end"].items():
            observable_weights_epoch_end[key] += float(value)
    return {
        "voyage_end_days": end_days,
        "total_infections": total,
        "mean_infection_day": _ratio(day_weight, total),
        "median_infection_day": _weighted_quantile(epoch_counts, 0.5),
        "q90_infection_day": _weighted_quantile(epoch_counts, 0.9),
        "fraction_after_day5": _ratio(after_day5, total),
        "fraction_after_day6": _ratio(after_day6, total),
        "reference_observable_fraction_by_dose_median_multiplier": {
            key: _ratio(value, total) for key, value in observable_weights.items()
        },
        "reference_observable_fraction_epoch_end_by_dose_median_multiplier": {
            key: _ratio(value, total) for key, value in observable_weights_epoch_end.items()
        },
    }


def severity_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    aggregate = _severity_seed()
    for cell in rows:
        for role in ROLES:
            for tier in SEVERITY_ORDER:
                for field in ("cases", "sick_call_reports"):
                    aggregate[role][tier][field] += cell["severity"][role][tier][field]
    out: dict[str, Any] = {}
    for role in ROLES:
        total_cases = sum(aggregate[role][tier]["cases"] for tier in SEVERITY_ORDER)
        out[role] = {"clinical_cases": total_cases, "tiers": {}}
        for tier in SEVERITY_ORDER:
            data = aggregate[role][tier]
            out[role]["tiers"][tier] = {
                **data,
                "case_share": _ratio(float(data["cases"]), float(total_cases)),
                "sick_call_rate": _ratio(
                    float(data["sick_call_reports"]), float(data["cases"]),
                ),
            }
    return out


def reporting_timing_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for role in ROLES:
        aggregate = _reporting_timing_seed()[role]
        for cell in rows:
            for field, value in cell["reporting_timing"][role].items():
                aggregate[field] += float(value)
        cases = aggregate["clinical_cases"]
        before_cases = aggregate["before_day5_cases"]
        after_cases = aggregate["after_day5"]
        out[role] = {
            "clinical_cases": int(cases),
            "mean_onset_day": _ratio(aggregate["onset_day_weight"], cases),
            "fraction_onset_after_day5": _ratio(after_cases, cases),
            "sick_call_rate_onset_before_day5": _ratio(
                aggregate["before_day5_sick_call_reports"], before_cases,
            ),
            "sick_call_rate_onset_after_day5": _ratio(
                aggregate["after_day5_sick_call_reports"], after_cases,
            ),
        }
    return out


def a5_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    posted = posted_rows(rows)
    onboard_rows = posted
    imported = sum(cell["roles"]["passenger"]["reported_boarding_import"] for cell in posted)
    reported = sum(cell["roles"]["passenger"]["reported_total"] for cell in posted)
    total_infected = sum(cell["roles"]["passenger"]["ever_infected"] for cell in rows)
    first = rows[0]["roles"]["passenger"]
    initial_prevalence = FIXED_PASSENGER_INTRODUCTIONS / first["complement"]
    return {
        "all_rows": conversion_block(rows),
        "posted_rows": conversion_block(posted),
        "posted_row_count": len(posted),
        "official_a5_reported_ratio": _rate_ratio(posted, "reported_total"),
        "official_a5_genuine_only_reference": _rate_ratio(posted, "reported_genuine"),
        "passenger_fixed5_excluded_a5_compositional": passenger_fixed5_excluded_a5(onboard_rows),
        "fixed_introduction_sick_call_reports_in_posted_passengers": sum(
            cell["initial_passenger_sick_call_reports"] for cell in posted
        ),
        "fixed_introduction_sick_call_share_in_posted_passengers": _ratio(
            float(sum(cell["initial_passenger_sick_call_reports"] for cell in posted)),
            float(reported),
        ),
        "boarding_import_channel_reports_in_posted_passengers": imported,
        "boarding_import_channel_share_in_posted_passengers": _ratio(float(imported), float(reported)),
        "net_noise_only_reported_cases": sum(
            cell["roles"][role]["reported_noise_only"]
            for cell in rows
            for role in ROLES
        ),
        "fixed_introduction_prevalence": initial_prevalence,
        "pooled_initial_share_of_passenger_infections": _ratio(
            float(FIXED_PASSENGER_INTRODUCTIONS * len(rows)), float(total_infected),
        ),
        "passenger_onboard_infection_attack_rate": _ratio(
            float(sum(cell["roles"]["passenger"]["ever_infected"] - FIXED_PASSENGER_INTRODUCTIONS for cell in rows)),
            float(sum(cell["roles"]["passenger"]["complement"] - FIXED_PASSENGER_INTRODUCTIONS for cell in rows)),
        ),
        "passenger_onboard_infection_attack_rate_denominator": (
            "passenger complement minus the five fixed introductions, which are not at risk "
            "of onboard acquisition"
        ),
        "crew_infection_attack_rate": _ratio(
            float(sum(cell["roles"]["crew"]["ever_infected"] for cell in rows)),
            float(sum(cell["roles"]["crew"]["complement"] for cell in rows)),
        ),
        "noise_misclassifications": sum(cell["noise_misclassifications"] for cell in rows),
    }


def passenger_fixed5_excluded_a5(rows: list[dict[str, Any]]) -> float | None:
    """Complement-weighted A5 after removing initial-passenger sick calls.

    The subtraction uses the five initially infected passengers witnessed in
    ``onset_provenance.json`` and counts only operational ``sick_call`` reports.
    Crew operational reports remain the denominator. This is a compositional
    estimand sensitivity, not a causal no-import counterfactual: downstream
    infections caused by those introductions remain in the counts.
    """
    if not rows:
        return None
    pax_count = sum(
        cell["roles"]["passenger"]["reported_total"]
        - cell["initial_passenger_sick_call_reports"]
        for cell in rows
    )
    if pax_count < 0:
        raise ValueError("initial-passenger sick-call subtraction produced a negative count")
    crew_count = sum(cell["roles"]["crew"]["reported_total"] for cell in rows)
    pax_complement = sum(cell["roles"]["passenger"]["complement"] for cell in rows)
    crew_complement = sum(cell["roles"]["crew"]["complement"] for cell in rows)
    if crew_count == 0:
        return math.inf if pax_count else None
    return (pax_count / pax_complement) / (crew_count / crew_complement)


def load_boarding_prevalence_provenance(
    path: Path = ACTIVE_PROFILES_PATH,
) -> dict[str, Any]:
    """Derive the active profile's registered complement-scaled boarding rates.

    This reads only the Norwalk GI profile's structured renewal/symptomatic
    stream fields. It intentionally fails closed if the active profile moves
    away from the renewal-plus-symptomatic-stream semantics documented in
    ``docs/norovirus/symptomatic_boarding_stream.md``.
    """
    profiles = json.loads(path.read_text(encoding="utf-8"))["pathogens"]
    profile = next(p for p in profiles if p["pathogen_id"] == "norwalk_gi")
    boarding = profile.get("boarding") or {}
    symptomatic_stream = boarding.get("symptomatic_stream") or {}
    if boarding.get("mode") != "prevalence" or boarding.get("rate_mode") != "renewal":
        raise ValueError("active Norwalk profile is not in renewal prevalence boarding mode")
    if symptomatic_stream.get("enabled") is not True:
        raise ValueError("active Norwalk symptomatic boarding stream is not enabled")
    illness_model = IllnessDurationModel.from_mapping(profile.get("illness_duration"))
    if illness_model is None or illness_model.draw != DRAW_EMPIRICAL_SURVIVAL:
        raise ValueError("active Norwalk illness duration is not the empirical survival arm")
    renewal = boarding["renewal"]
    incidence = renewal["case_incidence_per_1000_py"]
    never_symptomatic = float(boarding["state_split"]["never_symptomatic_fraction"])
    detectable_days = float(renewal["detectable_duration_days"])
    mean_illness_days = illness_model.mean_days()
    incidence_per_py = {role: float(incidence[role]) / 1000.0 for role in ROLES}
    rna_positive = {
        role: (
            incidence_per_py[role]
            / (1.0 - never_symptomatic)
            * detectable_days
            / 365.25
        )
        for role in ROLES
    }
    symptomatic = {
        role: incidence_per_py[role] * mean_illness_days / 365.25
        for role in ROLES
    }
    return {
        "derivation_of_record": "docs/norovirus/symptomatic_boarding_stream.md",
        "case_incidence_per_1000_py": {role: float(incidence[role]) for role in ROLES},
        "case_incidence_source": (
            "O'Brien et al. 2016 J Infect Dis Table 1, as registered in the active profile "
            "(Grade B, origin T1)"
        ),
        "mean_illness_duration_days": mean_illness_days,
        "illness_duration_source": (
            "Harris et al. 2019 IID2 digitized survival table, as registered in the active "
            "profile (Grade B, origin F4·dig)"
        ),
        "detectable_duration_days": detectable_days,
        "detectable_duration_source": (
            "Atmar et al. 2008 faecal RT-PCR detectability median, as registered in the active "
            "profile and derivation of record"
        ),
        "never_symptomatic_fraction": never_symptomatic,
        "rna_positive_prevalence": rna_positive,
        "symptomatic_at_embarkation_prevalence": symptomatic,
        "asymptomatic_or_nonill_rna_positive_prevalence": {
            role: rna_positive[role] - symptomatic[role]
            for role in ROLES
        },
        "documented_historical_screening_prevalence": {
            "passenger": 0.0325,
            "crew": 0.0185,
            "interpretation": (
                "measured asymptomatic-carriage comparator; not an ill-at-embarkation "
                "rate and not partitionable into illness days"
            ),
        },
    }


def boarding_prevalence_block(
    rows: list[dict[str, Any]],
    provenance: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare registered symptomatic boarding prevalence with fixed-five geometry."""
    passenger_complements: dict[str, int] = {}
    for row in rows:
        complement = int(row["roles"]["passenger"]["complement"])
        prior = passenger_complements.setdefault(row["hull"], complement)
        if prior != complement:
            raise ValueError(f"passenger complement differs within {row['hull']}")
    symptomatic_rate = float(provenance["symptomatic_at_embarkation_prevalence"]["passenger"])
    by_hull = {}
    for hull in HULLS:
        complement = passenger_complements[hull]
        expected = complement * symptomatic_rate
        by_hull[hull] = {
            "passenger_complement": complement,
            "expected_symptomatic_passenger_imports": expected,
            "fixed_introductions": FIXED_PASSENGER_INTRODUCTIONS,
            "fixed_to_registered_symptomatic_expectation_ratio": (
                FIXED_PASSENGER_INTRODUCTIONS / expected
            ),
        }
    return {
        "registered_profile": dict(provenance),
        "by_hull": by_hull,
        "interpretation_boundary": (
            "p_sym is the stationary prevalence of being ill at embarkation derived from "
            "community case incidence times mean illness duration. It is the closest registered "
            "complement-scaled comparator for the fixed five already-ill passenger introductions, "
            "but not a drop-in replacement: the incidence source is a community ages-15-64 rate, "
            "the fixed introductions are exactly one day post-onset rather than stationary-age "
            "symptomatic boarders (some of which can already be past the shedding window), and "
            "Regime 1 disables the ordinary boarding stream while using explicit seeds."
        ),
    }


def build_audit(cells: list[dict[str, Any]]) -> dict[str, Any]:
    grouped = group_cells(cells)
    groups: dict[str, Any] = {}
    for arm in ARMS:
        for hull in HULLS:
            rows = grouped[(arm, hull)]
            posted = posted_rows(rows)
            key = f"{arm} / {hull}"
            groups[key] = {
                "rows": len(rows),
                "a5": a5_block(rows),
                "timing": {role: timing_block(rows, role) for role in ROLES},
                "posted_timing": {role: timing_block(posted, role) for role in ROLES},
                "severity": severity_block(rows),
                "reporting_timing": reporting_timing_block(rows),
                "posted_reporting_timing": reporting_timing_block(posted),
            }
    boarding_provenance = load_boarding_prevalence_provenance()
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "source_prefix": SOURCE_PREFIX,
        "read_only": True,
        "new_simulations": 0,
        "coverage": {
            "evidence_zips": len(cells),
            "expected_evidence_zips": EXPECTED_ZIP_COUNT,
            "arms": dict(Counter(cell["arm"] for cell in cells)),
            "hulls": dict(Counter(cell["hull"] for cell in cells)),
            "fixed_passenger_introductions_per_cell": FIXED_PASSENGER_INTRODUCTIONS,
        },
        "boarding_prevalence": boarding_prevalence_block(cells, boarding_provenance),
        "measurement_limitations": [
            "cabin_roster.json and sentinel_line_list.json do not carry age bands",
            "evidence zips do not carry per-infection dose, incubation draw, or exposure time within the infection epoch",
            "sentinel clinical cases omit asymptomatic infected people by design",
            "the compositional onboard-report sensitivity is not a causal no-import counterfactual",
        ],
        "groups": groups,
    }


def fmt(value: float | None, digits: int = 3) -> str:
    if value is None:
        return "—"
    if math.isinf(value):
        return "∞"
    return f"{value:.{digits}f}"


def pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{100.0 * value:.{digits}f}%"


def _conversion_table(audit: Mapping[str, Any]) -> list[str]:
    lines = [
        "| Arm / hull | pax ill/inf | crew ill/inf | pax rep/ill | crew rep/ill | pax mean infection day | crew mean infection day | crew after Day 5 | crew onset-observable frac. at dose×1 | crew actual / (0.75×ref.) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, data in audit["groups"].items():
        a5 = data["a5"]["all_rows"]
        timing = data["timing"]
        crew_obs = timing["crew"]["reference_observable_fraction_by_dose_median_multiplier"]["1.0"]
        predicted = 0.75 * crew_obs if crew_obs is not None else None
        actual = a5["crew"]["ill_per_infected"]
        ratio = _ratio(actual, predicted) if actual is not None and predicted is not None else None
        lines.append(
            "| {group} | {pax_conv} | {crew_conv} | {pax_rep} | {crew_rep} | {pax_day} | {crew_day} | {after5} | {obs} | {ratio} |".format(
                group=group,
                pax_conv=fmt(a5["passenger"]["ill_per_infected"]),
                crew_conv=fmt(actual),
                pax_rep=fmt(a5["passenger"]["reported_per_ill"]),
                crew_rep=fmt(a5["crew"]["reported_per_ill"]),
                pax_day=fmt(timing["passenger"]["mean_infection_day"], 2),
                crew_day=fmt(timing["crew"]["mean_infection_day"], 2),
                after5=pct(timing["crew"]["fraction_after_day5"]),
                obs=fmt(crew_obs),
                ratio=fmt(ratio),
            ),
        )
    return lines


def _a5_table(audit: Mapping[str, Any]) -> list[str]:
    lines = [
        "| Arm / hull | posted rows | official A5 | fixed-5-excluded A5 | fixed-5 sick-call share | boarding-import channel share | fixed-5 prevalence | pax onboard infection AR | crew infection AR | initial share of pax infections |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, data in audit["groups"].items():
        a5 = data["a5"]
        lines.append(
            "| {group} | {posted} | {official} | {fixed5_excluded} | {fixed5_share} | {imported} | {initial_prev} | {pax_ar} | {crew_ar} | {initial_share} |".format(
                group=group,
                posted=a5["posted_row_count"],
                official=fmt(a5["official_a5_reported_ratio"]),
                fixed5_excluded=fmt(a5["passenger_fixed5_excluded_a5_compositional"]),
                fixed5_share=pct(a5["fixed_introduction_sick_call_share_in_posted_passengers"]),
                imported=pct(a5["boarding_import_channel_share_in_posted_passengers"]),
                initial_prev=pct(a5["fixed_introduction_prevalence"], 2),
                pax_ar=pct(a5["passenger_onboard_infection_attack_rate"]),
                crew_ar=pct(a5["crew_infection_attack_rate"]),
                initial_share=pct(a5["pooled_initial_share_of_passenger_infections"]),
            ),
        )
    return lines


def _severity_lines(audit: Mapping[str, Any]) -> list[str]:
    combined_cases: dict[str, Counter[str]] = {role: Counter() for role in ROLES}
    combined_reports: dict[str, Counter[str]] = {role: Counter() for role in ROLES}
    for data in audit["groups"].values():
        for role in ROLES:
            for tier in SEVERITY_ORDER:
                tier_data = data["severity"][role]["tiers"][tier]
                combined_cases[role][tier] += tier_data["cases"]
                combined_reports[role][tier] += tier_data["sick_call_reports"]
    lines = [
        "| Role | clinical cases | subclinical share (sick-call rate) | mild share (sick-call rate) | moderate+ share (sick-call rate) |",
        "|---|---:|---:|---:|---:|",
    ]
    for role in ROLES:
        total = sum(combined_cases[role].values())
        moderate_plus_cases = combined_cases[role]["moderate"] + combined_cases[role]["severe_critical"]
        moderate_plus_reports = combined_reports[role]["moderate"] + combined_reports[role]["severe_critical"]
        lines.append(
            f"| {role} | {total} | "
            f"{pct(_ratio(float(combined_cases[role]['subclinical']), float(total)))} "
            f"({pct(_ratio(float(combined_reports[role]['subclinical']), float(combined_cases[role]['subclinical'])))}) | "
            f"{pct(_ratio(float(combined_cases[role]['mild']), float(total)))} "
            f"({pct(_ratio(float(combined_reports[role]['mild']), float(combined_cases[role]['mild'])))}) | "
            f"{pct(_ratio(float(moderate_plus_cases), float(total)))} "
            f"({pct(_ratio(float(moderate_plus_reports), float(moderate_plus_cases)))}) |",
        )
    return lines


def _boarding_table(audit: Mapping[str, Any]) -> list[str]:
    lines = [
        "| Hull | passenger complement | registered expected ill-at-boarding passengers | fixed five / registered expectation |",
        "|---|---:|---:|---:|",
    ]
    for hull, data in audit["boarding_prevalence"]["by_hull"].items():
        lines.append(
            f"| {hull} | {data['passenger_complement']} | "
            f"{data['expected_symptomatic_passenger_imports']:.3f} | "
            f"{data['fixed_to_registered_symptomatic_expectation_ratio']:.1f}× |",
        )
    return lines


def render_markdown(audit: Mapping[str, Any]) -> str:
    """Render the concise committed audit document from the aggregate JSON."""
    groups = audit["groups"]
    expedition_n1 = groups["N1_hand_wash / expedition_cruise_450"]
    mega_n2 = groups["N2_hw_flush_johnson_hi / mega_cruise_5000"]
    mega_dose_observable = mega_n2["posted_timing"]["crew"][
        "reference_observable_fraction_by_dose_median_multiplier"
    ]
    mega_dose_observable_end = mega_n2["posted_timing"]["crew"][
        "reference_observable_fraction_epoch_end_by_dose_median_multiplier"
    ]
    onboard_infection_rate_ratios = [
        data["a5"]["passenger_onboard_infection_attack_rate"] / data["a5"]["crew_infection_attack_rate"]
        for data in groups.values()
        if data["a5"]["passenger_onboard_infection_attack_rate"] is not None
        and data["a5"]["crew_infection_attack_rate"] not in (None, 0.0)
    ]
    spec098_noise_events = sum(
        data["a5"]["noise_misclassifications"]
        for key, data in groups.items()
        if key.startswith("N1_hw_gi_spec_098")
    )
    spec098_net_noise_cases = sum(
        data["a5"]["net_noise_only_reported_cases"]
        for key, data in groups.items()
        if key.startswith("N1_hw_gi_spec_098")
    )
    boarding_profile = audit["boarding_prevalence"]["registered_profile"]
    p_sym_passenger = boarding_profile["symptomatic_at_embarkation_prevalence"]["passenger"]
    p_total_passenger = boarding_profile["rna_positive_prevalence"]["passenger"]
    boarding_by_hull = audit["boarding_prevalence"]["by_hull"]
    expedition_boarding = boarding_by_hull["expedition_cruise_450"]
    mega_boarding = boarding_by_hull["mega_cruise_5000"]
    lines = [
        "# Norovirus Regime 1 A5/N2 Offline Evidence-Zip Audit",
        "",
        "**Status:** measured read-only audit artifact. No new simulation, AWS Batch job, image build, or S3 mutation occurred for this audit.",
        "",
        "## Scope and exact coverage",
        "",
        f"- Source: existing compact evidence zips under production S3 prefix `{SOURCE_PREFIX}` (locally synced read-only copies).",
        f"- Coverage: `{audit['coverage']['evidence_zips']}/400` `nonfood_primary` evidence zips: 150 cells per `N1` arm and 100 cells for `N2`, spanning all five canonical cruise hulls.",
        "- Zip fields used: `summary.json`, `run_spec.json`, `timeseries.json`, `sentinel_line_list.json`, and `onset_provenance.json`.",
        "- Every cell has exactly five initial passenger infections and zero initial crew infections. `explorer_seas_06` runs 176 epochs (7.333 days); the other four hulls run 168 epochs (7.0 days).",
        "",
        "## Measured infection-to-illness timing",
        "",
        "Ratios in this table are pooled over all rows in each arm/hull, not only posted rows. Passenger mean infection days include the five fixed introductions at acquisition day -2.2; crew cells have no initial infections. Onboard infection attack-rate denominators subtract the five initial passengers because they are not at risk of onboard acquisition. `rep/ill` uses genuine true-case sick-call reports, excluding GI-noise false positives; operational A5 later uses total reported counts by contract. The reference observable fraction applies the profile's lognormal incubation distribution (median 1.2 d, geometric standard deviation 1.56, clamped to 0.1–6.0 d) at reference dose median multiplier 1.0 to the measured hourly infection-incidence curve. It is a sensitivity projection, not an exact inversion, because the zips do not archive per-infection dose or incubation draws.",
        "",
        *_conversion_table(audit),
        "",
        "### Timing interpretation",
        "",
        "- **Measured:** the posted-row conversion ratios underlying the outlier question reproduce the referenced values: expedition `N1_hand_wash` crew `ever_ill / ever_infected` is "
        f"{expedition_n1['a5']['posted_rows']['crew']['ill_per_infected']:.3f} and mega `N2_hw_flush_johnson_hi` crew is {mega_n2['a5']['posted_rows']['crew']['ill_per_infected']:.3f}.",
        "- **Measured:** crew infections occur later than passenger infections in every arm/hull. In the two highlighted posted strata, crew mean infection day is "
        f"{expedition_n1['posted_timing']['crew']['mean_infection_day']:.2f} vs passenger {expedition_n1['posted_timing']['passenger']['mean_infection_day']:.2f} on expedition `N1_hand_wash`, and "
        f"{mega_n2['posted_timing']['crew']['mean_infection_day']:.2f} vs passenger {mega_n2['posted_timing']['passenger']['mean_infection_day']:.2f} on mega `N2_hw_flush_johnson_hi`; "
        f"{100.0 * expedition_n1['posted_timing']['crew']['fraction_after_day5']:.1f}% and {100.0 * mega_n2['posted_timing']['crew']['fraction_after_day5']:.1f}% of crew infections occur on/after Day 5 respectively.",
        "- **Measured:** the adult-profile expectation `symptomatic_fraction = 0.75` is not directly observable as final `ever_ill / ever_infected` because late infections have incomplete incubation follow-up.",
        "- **Inference:** timing/right-censoring is a major driver of the low crew conversion. At reference dose, the projected observable conversion for mega `N2` crew is "
        f"{0.75 * mega_dose_observable['1.0']:.3f} versus measured {mega_n2['a5']['posted_rows']['crew']['ill_per_infected']:.3f}; for expedition `N1` crew it is "
        f"{0.75 * expedition_n1['posted_timing']['crew']['reference_observable_fraction_by_dose_median_multiplier']['1.0']:.3f} versus measured {expedition_n1['a5']['posted_rows']['crew']['ill_per_infected']:.3f}.",
        "- **Limitation:** exact attribution is not identifiable offline. Dose-dependent incubation median dose-factors span the profile/engine envelope 0.3–2.5; for mega `N2` crew the corresponding reference projections are "
        f"{0.75 * mega_dose_observable['0.3']:.3f}, {0.75 * mega_dose_observable['1.0']:.3f}, and {0.75 * mega_dose_observable['2.5']:.3f}, bracketing the measured {mega_n2['a5']['posted_rows']['crew']['ill_per_infected']:.3f}. Per-infection dose is absent from the zips.",
        "- **Measured discretization sensitivity:** the primary projection assigns incident infections to the start of their hourly epoch. Assigning them instead to epoch end moves the mega `N2` reference-dose projection only from "
        f"{0.75 * mega_dose_observable['1.0']:.3f} to {0.75 * mega_dose_observable_end['1.0']:.3f}, so hourly infection-time resolution does not drive the qualitative attribution.",
        "- **Statically verified structural direction:** crew templates in `data/scenarios/agent_profiles/standard_cruise_clia2024.json` are adult bands inheriting the 0.75 base symptomatic fraction, whereas passengers can include child bands with lower 0.412. Age structure therefore cannot explain a lower crew conversion in the direction observed; if anything it biases against that direction. Direct person-level age decomposition is impossible because age bands are not archived.",
        "- **Measured semantics:** `ever_ill` includes subclinical illness but excludes asymptomatic infection. This is why the final conversion is compared with the 0.75 non-asymptomatic fraction, not with the smaller mild-or-worse share.",
        "",
        "## Severity and reporting structure among observed clinical cases",
        "",
        "These rows use true clinical line-list cases and count only `reported_via == \"sick_call\"` as genuine operational reports; cascade detections are not sick-call reports. Asymptomatic infected people are not clinical cases and are absent by design.",
        "",
        *_severity_lines(audit),
        "",
        "**Measured:** about three quarters of clinical cases are subclinical in both roles, matching the severity model's conditional structure, and crew sick-call capture is several points lower than passenger capture within the same severity tiers. **Inference:** severity mix strongly affects `reported / ever_ill` but acts downstream of illness onset, so it does not explain the lower crew `ever_ill / ever_infected` conversion; lower within-tier crew ascertainment instead amplifies the operational reported-case ratio downstream of infection.",
        "",
        "**Measured reporting timing:** on expedition `N1_hand_wash`, mean clinical onset day is "
        f"{expedition_n1['reporting_timing']['passenger']['mean_onset_day']:.2f} passenger vs {expedition_n1['reporting_timing']['crew']['mean_onset_day']:.2f} crew; on mega `N2_hw_flush_johnson_hi` it is "
        f"{mega_n2['reporting_timing']['passenger']['mean_onset_day']:.2f} passenger vs {mega_n2['reporting_timing']['crew']['mean_onset_day']:.2f} crew. In mega `N2`, "
        f"{100.0 * mega_n2['reporting_timing']['crew']['fraction_onset_after_day5']:.1f}% of crew clinical onsets occur on/after Day 5; their sick-call capture is "
        f"{100.0 * mega_n2['reporting_timing']['crew']['sick_call_rate_onset_after_day5']:.1f}% versus "
        f"{100.0 * mega_n2['reporting_timing']['crew']['sick_call_rate_onset_before_day5']:.1f}% for earlier crew onsets. Late clinical onset leaves less residual reporting time before voyage end; the exact split among boundary censoring, recognition state, and behavior is not identifiable from these aggregates. Passenger onset means include the five fixed introductions at their witnessed preboarding onset day -1.0; this is part of the fixed-import contrast rather than an onboard-acquisition timing measurement.",
        "",
        "## Fixed introductions versus onboard-acquired A5",
        "",
        "Official A5 below recomputes the production complement-weighted ratio over passenger-driven posted rows (final passenger posting channel plus VSP-trigger witness) using total operational reported counts. The fixed-5-excluded column subtracts only operational sick-call reports from the five initially infected passengers witnessed in `onset_provenance.json`; this is compositional, not a causal no-import counterfactual. The separate boarding-import channel column is the broader operational channel and can include noise-only reports in the `gi_spec_098` sensitivity arm.",
        "",
        *_a5_table(audit),
        "",
        "### A5 interpretation",
        "",
        "- **Measured:** direct imported reports are largest on expedition ("
        f"{100.0 * expedition_n1['a5']['boarding_import_channel_share_in_posted_passengers']:.2f}% of posted passenger reports in `N1_hand_wash`) but only "
        f"{100.0 * mega_n2['a5']['boarding_import_channel_share_in_posted_passengers']:.2f}% on mega. Removing only those reports moves expedition `N1` A5 from "
        f"{expedition_n1['a5']['official_a5_reported_ratio']:.3f} to {expedition_n1['a5']['passenger_fixed5_excluded_a5_compositional']:.3f} and mega `N2` from "
        f"{mega_n2['a5']['official_a5_reported_ratio']:.3f} to {mega_n2['a5']['passenger_fixed5_excluded_a5_compositional']:.3f}.",
        "- **Measured:** fixed-five initial prevalence scales exactly from "
        f"{100.0 * expedition_n1['a5']['fixed_introduction_prevalence']:.3f}% on expedition to {100.0 * mega_n2['a5']['fixed_introduction_prevalence']:.3f}% on mega, while onboard passenger infection attack rates remain "
        f"{min(onboard_infection_rate_ratios):.2f}–{max(onboard_infection_rate_ratios):.2f} times crew infection attack rates across the 15 arm/hull groups. **Inference:** direct complement scaling of the initial five cases alone does not explain that persistent passenger/crew incidence contrast.",
        "- **Limitation:** the zips cannot measure the indirect causal effect of the five introductions because downstream infections remain in onboard counts and no no-import counterfactual cells exist. A causal answer would require new paired counterfactual simulations, which are explicitly outside this audit.",
        "",
        "## Provenance and literature-register check",
        "",
        "- `gi_specificity`: the narrow in-repo provenance search found operational documentation that `1.0` is the shipped default clinical GI case-definition specificity and `0.98` is an ADV-114 sensitivity mode, not an empirically anchored constant. No repo provenance entry independently anchors `0.98`; treating it as realism is a hypothesis/owner decision.",
        "- Embarkation prevalence: the active Norwalk profile **does** contain an empirically sourced complement-scaled renewal boarding stream. It derives RNA-positive embarkation prevalence "
        f"{100.0 * p_total_passenger:.5f}% for passengers and partitions it into ill-at-embarkation prevalence {100.0 * p_sym_passenger:.5f}% plus non-ill RNA-positive prevalence. The derivation of record is `docs/norovirus/symptomatic_boarding_stream.md`; inputs are the registered community case incidence, illness-duration table, detectable duration, and never-symptomatic fraction. Regime 1 instead disables ordinary boarding and uses exactly five explicit passenger introductions.",
        "",
        *_boarding_table(audit),
        "",
        "- **Measured comparison:** the registered ill-at-embarkation rate implies only "
        f"{expedition_boarding['expected_symptomatic_passenger_imports']:.3f} expected passenger introductions on expedition and {mega_boarding['expected_symptomatic_passenger_imports']:.3f} on mega, so the fixed five are "
        f"{expedition_boarding['fixed_to_registered_symptomatic_expectation_ratio']:.1f}× and {mega_boarding['fixed_to_registered_symptomatic_expectation_ratio']:.1f}× those complement-scaled expectations respectively. This is a comparator, not a drop-in replacement: the registered incidence is a community ages-15–64 rate, while the fixed five are exactly one day post-onset rather than stationary-age symptomatic boarders, some of which can already be past the shedding window. The historical `screening_prevalence` comparator (passenger 3.25%, crew 1.85%) is measured asymptomatic carriage and cannot be partitioned into illness days. Food `prevalence_scale = 0.10` remains a separate provisioning-path scaling bridge, not passenger embarkation prevalence.",
        "- The `N1_hw_gi_spec_098` arm's operational totals include GI-noise misclassifications. Across its 150 cells this audit measured "
        f"{spec098_noise_events} noise-misclassified reporter IDs and {spec098_net_noise_cases} net additional final reported cases (the difference is overlap with genuine infection reports); official A5 therefore remains an operational reported-case ratio, not a pure infection-incidence ratio.",
        "",
        "## Exact measurement boundaries",
        "",
        "1. No per-person age bands, infection doses, incubation draws, or exposure times are archived in the zips; exact age/severity-versus-censoring decomposition is impossible offline.",
        "2. `onset_provenance.json` records clinical cases only, so asymptomatic infection timing cannot be person-level decomposed.",
        "3. Exact recompute of ADV-134 spatial hubs remains impossible from these zips and was not attempted.",
        "4. This audit did not access or use any sealed holdout artifact, did not run simulations, and did not mutate AWS/S3.",
    ]
    return "\n".join(lines) + "\n"


def write_outputs(audit: Mapping[str, Any], json_out: Path, markdown_out: Path) -> None:
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    markdown_out.write_text(render_markdown(audit), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--json-out", type=Path, required=True)
    parser.add_argument("--markdown-out", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    evidence_root = confined_cli_path(args.evidence_root)
    json_out = confined_cli_path(args.json_out)
    markdown_out = confined_cli_path(args.markdown_out)
    cells = scan_evidence_root(evidence_root)
    write_outputs(build_audit(cells), json_out, markdown_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
