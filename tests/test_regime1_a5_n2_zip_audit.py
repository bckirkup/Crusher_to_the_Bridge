"""Analytic invariant tests for the read-only Regime 1 zip audit helpers."""

import json
from pathlib import Path

import pytest

from engines.incubation import MAX_DOSE_FACTOR
from tools.noro_diag.regime1_a5_n2_zip_audit import (
    ACTIVE_PROFILES_PATH,
    DOSE_MEDIAN_MULTIPLIERS,
    HULLS,
    REFERENCE_INCUBATION_GSD,
    REFERENCE_INCUBATION_MAX_DAYS,
    REFERENCE_INCUBATION_MEDIAN_DAYS,
    REFERENCE_INCUBATION_MIN_DAYS,
    boarding_prevalence_block,
    candidate_zip_paths,
    clamped_lognormal_cdf,
    explicit_introduction_contract,
    incidence_by_epoch,
    load_boarding_prevalence_provenance,
    observable_onset_numerator,
    parse_zip_identity,
    passenger_fixed5_excluded_a5,
    posted_rows,
)


def test_parse_zip_identity_uses_canonical_arm_and_hull_boundaries() -> None:
    path = Path(
        "r1noro_nonfood_primary_N2_hw_flush_johnson_hi_explorer_seas_06_s11018.zip",
    )

    assert parse_zip_identity(path) == ("N2_hw_flush_johnson_hi", "explorer_seas_06", 11018)


def test_candidate_zip_paths_ignore_food_and_probe_archives_in_full_mirror(tmp_path: Path) -> None:
    arm_dir = tmp_path / "N1_hand_wash"
    arm_dir.mkdir()
    nonfood = arm_dir / "r1noro_nonfood_primary_N1_hand_wash_expedition_cruise_450_s11001.zip"
    food_dir = tmp_path / "food_only_unconditional"
    food_dir.mkdir()
    food = food_dir / "r1noro_food_only_unconditional_N1_hand_wash_expedition_cruise_450_s12001.zip"
    probe_dir = tmp_path / "_probe"
    probe_dir.mkdir()
    probe = probe_dir / "probe.zip"
    for path in (nonfood, food, probe):
        path.touch()

    assert candidate_zip_paths(tmp_path) == [nonfood]


def test_clamped_lognormal_cdf_bounds_and_median_identity() -> None:
    assert clamped_lognormal_cdf(0.05, median_days=1.2) == pytest.approx(0.0)
    assert clamped_lognormal_cdf(6.0, median_days=1.2) == pytest.approx(1.0)
    assert clamped_lognormal_cdf(1.2, median_days=1.2) == pytest.approx(0.5)

    support = [0.5, 1.2, 3.0]
    values = [clamped_lognormal_cdf(day, median_days=1.2) for day in support]
    assert values == sorted(values)
    assert values[-1] - values[0] > 0.5
    assert all(0.0 <= value <= 1.0 for value in values)


def test_observable_projection_exempts_only_preobserved_introductions() -> None:
    incidence = {0: 7.0, 24: 1.0}
    end_day = 2.0
    expected = (
        5.0
        + 2.0 * clamped_lognormal_cdf(2.0, median_days=1.2)
        + clamped_lognormal_cdf(1.0, median_days=1.2)
    )

    actual = observable_onset_numerator(
        incidence,
        end_day=end_day,
        median_multiplier=1.0,
        preobserved_count=5,
    )

    assert actual == pytest.approx(expected)
    assert 0.0 <= actual <= sum(incidence.values())
    epoch_end = observable_onset_numerator(
        incidence,
        end_day=end_day,
        median_multiplier=1.0,
        preobserved_count=5,
        epoch_offset_days=1.0 / 24.0,
    )
    assert 0.0 <= epoch_end <= actual


def test_incidence_difference_rejects_nonmonotone_cumulative_series() -> None:
    timeseries = [
        {"cumulative_ever_infected_crew": 2.0},
        {"cumulative_ever_infected_crew": 1.0},
    ]

    with pytest.raises(ValueError, match="decreases at epoch"):
        incidence_by_epoch(timeseries, "crew")


def test_reference_incubation_constants_match_active_profile_and_engine_bounds() -> None:
    profiles = json.loads(ACTIVE_PROFILES_PATH.read_text(encoding="utf-8"))["pathogens"]
    profile = next(p for p in profiles if p["pathogen_id"] == "norwalk_gi")
    incubation = profile["incubation"]

    assert incubation["median_days"] == pytest.approx(REFERENCE_INCUBATION_MEDIAN_DAYS)
    assert incubation["dispersion"] == pytest.approx(REFERENCE_INCUBATION_GSD)
    assert incubation["min_days"] == pytest.approx(REFERENCE_INCUBATION_MIN_DAYS)
    assert incubation["max_days"] == pytest.approx(REFERENCE_INCUBATION_MAX_DAYS)
    assert DOSE_MEDIAN_MULTIPLIERS == (
        pytest.approx(float(incubation["dose_floor"])),
        1.0,
        pytest.approx(MAX_DOSE_FACTOR),
    )


def test_explicit_introduction_contract_validates_run_spec_fields() -> None:
    run_spec = {
        "config_overrides": {
            "initiation": {
                "boarding": {"enabled": False},
                "explicit_seeds": [{
                    "pathogen": "norwalk_gi",
                    "count": 5,
                    "role": "passenger",
                    "epoch": 0,
                    "onset_day": -1.0,
                    "infection_age_days": 2.2,
                }],
            },
        },
    }

    contract = explicit_introduction_contract(Path("cell.zip"), run_spec)

    assert contract == {"count": 5, "infection_age_days": 2.2, "onset_day": -1.0}
    broken = {
        "config_overrides": {
            "initiation": {
                "boarding": {"enabled": True},
                "explicit_seeds": run_spec["config_overrides"]["initiation"]["explicit_seeds"],
            },
        },
    }
    with pytest.raises(ValueError, match="disabled ordinary boarding"):
        explicit_introduction_contract(Path("cell.zip"), broken)


def test_posted_rows_require_passenger_threshold_and_vsp_trigger_witness() -> None:
    rows = [
        {"passenger_driven_posted": True},
        {"passenger_driven_posted": False},
    ]

    assert posted_rows(rows) == [rows[0]]


def test_fixed5_excluded_a5_subtracts_initial_reports_and_keeps_crew_denominator() -> None:
    def row(pax_reports: int, pax_complement: int, crew_reports: int, crew_complement: int) -> dict:
        return {
            "initial_passenger_sick_call_reports": 2 if pax_reports else 0,
            "roles": {
                "passenger": {
                    "reported_total": pax_reports,
                    "complement": pax_complement,
                },
                "crew": {
                    "reported_total": crew_reports,
                    "complement": crew_complement,
                },
            },
        }

    rows = [
        row(12, 300, 1, 100),
        row(0, 100, 0, 100),
    ]

    assert passenger_fixed5_excluded_a5(rows) == pytest.approx(5.0)


def test_registered_boarding_prevalence_derivation_and_fixed5_comparison() -> None:
    provenance = load_boarding_prevalence_provenance()

    assert provenance["mean_illness_duration_days"] == pytest.approx(2.5715)
    assert provenance["rna_positive_prevalence"]["passenger"] == pytest.approx(0.004210891633166556)
    assert provenance["symptomatic_at_embarkation_prevalence"]["passenger"] == pytest.approx(0.00027457494866529777)

    complements = [300, 1340, 2100, 3245, 5000]
    rows = [
        {"hull": hull, "roles": {"passenger": {"complement": complement}}}
        for hull, complement in zip(HULLS, complements, strict=True)
    ]
    block = boarding_prevalence_block(rows, provenance)

    expedition = block["by_hull"]["expedition_cruise_450"]
    mega = block["by_hull"]["mega_cruise_5000"]
    assert expedition["expected_symptomatic_passenger_imports"] == pytest.approx(0.08237248459958933)
    assert mega["expected_symptomatic_passenger_imports"] == pytest.approx(1.372874743326489)
    assert expedition["fixed_to_registered_symptomatic_expectation_ratio"] > mega["fixed_to_registered_symptomatic_expectation_ratio"]
