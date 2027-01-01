"""Per-class, per-era VSP scoring targets.

Locks the derivation behind A4's targets, which replaced the unprovenanced
``VSP_TARGETS`` triples in ``score_anchors.py``.  The regression locks here are
labelled change-detectors: they exist so a target cannot move without the diff
that moved it saying so.  Design and provenance:
`telemetry_buffer/observation_model/incidence_and_attack_rate_scoring_spec.md`.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
from pathlib import Path
from types import ModuleType

import pytest

from simulation_utils.repo_scratch import repo_scratch_prefix
from telemetry_buffer.observation_model import score_anchors, vsp_class_era_scoring

HARNESS = (
    Path(__file__).resolve().parents[1]
    / "telemetry_buffer"
    / "observation_model"
    / "vsp_class_era_scoring.py"
)

SERIES_HEADER = (
    "year,cruise_line,ship,voyage_dates_raw,voyage_end,causative_agent,"
    "pax_ill,pax_total,pax_pct_page,crew_ill,crew_total,crew_pct_page,era,"
    "counts_published,source_url,retrieved"
)

# Postings per (hull, era) in the shipped series, at the extraction recorded in
# `vsp_outbreak_series_extraction_log.md`. Change-detector: a move means the
# series was re-extracted, and every A4 target moved with it.
EXPECTED_COUNTS = {
    ("expedition_cruise_450", "pre"): 5,
    ("expedition_cruise_450", "post"): 1,
    ("classic_cruise_1900", "pre"): 58,
    ("classic_cruise_1900", "post"): 5,
    ("spirit_cruise_3000", "pre"): 107,
    ("spirit_cruise_3000", "post"): 33,
    ("mega_cruise_5000", "pre"): 14,
    ("mega_cruise_5000", "post"): 2,
}

# The one hull-era cell whose quantiles are pinned outright: the spirit pre
# arm carries 107 curated pure-norovirus (>=100 pax, 3-21 day) postings, so it
# is the least noise-sensitive of the eight.
SPIRIT_PRE_Q1 = 0.04588
SPIRIT_PRE_MEDIAN = 0.05608
SPIRIT_PRE_Q3 = 0.07752
QUANTILE_TOLERANCE = 5e-5

# Passenger-carried A4 counts: curated 3-21 day postings whose passenger rate
# itself crosses 3%. Crew-only postings stay in EXPECTED_COUNTS / load_postings().
A4_PASSENGER_COUNTS = {
    ("expedition_cruise_450", "pre"): 5,
    ("expedition_cruise_450", "post"): 1,
    ("classic_cruise_1900", "pre"): 58,
    ("classic_cruise_1900", "post"): 4,
    ("spirit_cruise_3000", "pre"): 106,
    ("spirit_cruise_3000", "post"): 33,
    ("mega_cruise_5000", "pre"): 12,
    ("mega_cruise_5000", "post"): 2,
}
A4_SPIRIT_PRE_Q1 = 0.04602
A4_SPIRIT_PRE_MEDIAN = 0.05655
A4_SPIRIT_PRE_Q3 = 0.07762


def _load_harness() -> ModuleType:
    spec = importlib.util.spec_from_file_location("vsp_class_era_scoring", HARNESS)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # `NamedTuple` resolves annotations through `sys.modules`, so the module
    # has to be registered before its body runs.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


scoring = _load_harness()


def _row(
    *,
    year: int = 2015,
    era: str = "pre",
    pax_ill: str = "10",
    pax_total: str = "1000",
    crew_ill: str = "2",
    crew_total: str = "400",
    voyage_dates_raw: str | None = None,
) -> str:
    dates = voyage_dates_raw if voyage_dates_raw is not None else f"01/01/{year}-01/08/{year}"
    return (
        f"{year},Line,Ship,{dates},{year}-01-08,norovirus,{pax_ill},{pax_total},"
        f"1.0,{crew_ill},{crew_total},0.5,{era},full,https://example.invalid,"
        "2026-08-30"
    )


def _series(tmp_path: Path, rows: list[str]) -> Path:
    path = tmp_path / "series.csv"
    path.write_text("\n".join([SERIES_HEADER, *rows]) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def permitted_series_dir() -> object:
    with tempfile.TemporaryDirectory(dir=scoring.SERIES.parent) as directory:
        yield Path(directory)


@pytest.mark.parametrize(
    ("pax_total", "expected"),
    [
        (636.0, "expedition_cruise_450"),
        (637.0, "classic_cruise_1900"),
        (1683.0, "classic_cruise_1900"),
        (1684.0, "spirit_cruise_3000"),
        (3240.0, "spirit_cruise_3000"),
        (3241.0, "mega_cruise_5000"),
        (6364.0, "mega_cruise_5000"),
    ],
)
def test_capacity_band_edges(pax_total: float, expected: str) -> None:
    """Each band edge is closed below and open above, with no gap at the top."""
    assert scoring._capacity_band(pax_total) == expected


def test_hull_capacities_are_the_declared_passenger_complements() -> None:
    """The bins carry passenger capacities, never passenger-plus-crew totals."""
    layouts = Path(__file__).resolve().parents[1] / "data" / "platforms"
    for hull, capacity in scoring.HULL_PASSENGER_CAPACITY.items():
        declared = json.loads(
            (layouts / hull / "spatial_layout.json").read_text(encoding="utf-8"),
        )["nominal_complement"]

        assert capacity == declared["passengers"]
        assert capacity < declared["passengers"] + declared["crew"]


def test_band_edges_are_geometric_means_of_adjacent_capacities() -> None:
    """An edge sits at the ratio midpoint of the two complements it separates."""
    edges = scoring._band_edges({"small": 100, "large": 400, "middle": 200})

    assert [hull for _, hull in edges] == ["small", "middle", "large"]
    assert edges[0][0] == pytest.approx(math.sqrt(100 * 200))
    assert edges[1][0] == pytest.approx(math.sqrt(200 * 400))
    assert edges[2][0] == float("inf")


def test_a_posting_at_a_hull_complement_lands_in_that_hull() -> None:
    """Each declared complement bins to its own hull, not to a larger one."""
    for hull, capacity in scoring.HULL_PASSENGER_CAPACITY.items():
        assert scoring._capacity_band(float(capacity)) == hull


def test_load_postings_drops_rows_without_a_passenger_denominator(
    permitted_series_dir: Path,
) -> None:
    """A posting with no usable passenger denominator cannot carry a rate."""
    path = _series(
        permitted_series_dir,
        [
            _row(pax_total=""),
            _row(pax_ill=""),
            _row(pax_total="0"),
            _row(pax_ill="50", pax_total="1000"),
        ],
    )

    postings = scoring.load_postings(path)

    assert len(postings) == 1
    assert postings[0].pax_rate == pytest.approx(0.05)


def test_load_postings_rejects_a_series_outside_the_module_directory(
    tmp_path: Path,
    permitted_series_dir: Path,
) -> None:
    """The public loader applies the same fixed-root guard as the CLI."""
    external_path = _series(tmp_path, [_row(pax_ill="50", pax_total="1000")])
    permitted_path = permitted_series_dir / "series.csv"
    permitted_path.write_bytes(external_path.read_bytes())

    assert len(scoring.load_postings(permitted_path)) == 1

    with pytest.raises(ValueError, match="escapes"):
        scoring.load_postings(external_path)


@pytest.mark.parametrize("crew_total", ["", "0"])
def test_load_postings_crew_rate_is_none_without_a_crew_denominator(
    permitted_series_dir: Path,
    crew_total: str,
) -> None:
    """A missing or zero crew complement yields no crew rate, not a zero one."""
    path = _series(permitted_series_dir, [_row(crew_total=crew_total)])

    assert scoring.load_postings(path)[0].crew_rate is None


def test_load_postings_crew_rate_present_with_a_denominator(
    permitted_series_dir: Path,
) -> None:
    """A crew denominator gives the crew rate its own value."""
    path = _series(permitted_series_dir, [_row(crew_ill="20", crew_total="400")])

    assert scoring.load_postings(path)[0].crew_rate == pytest.approx(0.05)


@pytest.mark.parametrize("count", [0, 1, 2, 3])
def test_quantiles_declines_fewer_than_four_values(count: int) -> None:
    """Three points cannot bracket an interquartile range."""
    assert scoring.quantiles([1.0] * count) is None


def test_quantiles_interpolate_linearly() -> None:
    """Quartiles interpolate between order statistics, as numpy's default does."""
    result = scoring.quantiles([1.0, 2.0, 3.0, 4.0])

    assert result is not None
    assert result["q1"] == pytest.approx(1.75)
    assert result["median"] == pytest.approx(2.5)
    assert result["q3"] == pytest.approx(3.25)


def test_quantiles_are_monotone_in_the_input() -> None:
    """Shifting every value up shifts every quantile up by the same amount."""
    base = scoring.quantiles([1.0, 2.0, 3.0, 4.0, 9.0])
    shifted = scoring.quantiles([3.0, 4.0, 5.0, 6.0, 11.0])

    assert base is not None
    assert shifted is not None
    for key in ("q1", "median", "q3"):
        assert shifted[key] == pytest.approx(base[key] + 2.0)


def test_era_year_spans_counts_inclusive_calendar_years(
    permitted_series_dir: Path,
) -> None:
    """The span is read from the series, so a re-extraction cannot go stale."""
    path = _series(
        permitted_series_dir,
        [
            _row(year=2006, era="pre"),
            _row(year=2019, era="pre"),
            _row(year=2012, era="pre"),
            _row(year=2022, era="post"),
            _row(year=2024, era="post"),
        ],
    )

    spans = scoring.era_year_spans(scoring.load_postings(path))

    assert spans["pre"] == 14
    assert spans["post"] == 3


@pytest.mark.parametrize(("key", "expected"), sorted(EXPECTED_COUNTS.items()))
def test_shipped_series_posting_counts(key: tuple[str, str], expected: int) -> None:
    """Change-detector on the postings behind every A4 target."""
    cells = scoring.targets_by_class_era(scoring.load_postings())

    assert cells[key]["n"] == expected


def test_shipped_series_spirit_pre_quantiles() -> None:
    """Change-detector on the one cell whose target values are pinned."""
    cell = scoring.targets_by_class_era(scoring.load_postings())[
        ("spirit_cruise_3000", "pre")
    ]

    assert cell["q1"] == pytest.approx(SPIRIT_PRE_Q1, abs=QUANTILE_TOLERANCE)
    assert cell["median"] == pytest.approx(
        SPIRIT_PRE_MEDIAN,
        abs=QUANTILE_TOLERANCE,
    )
    assert cell["q3"] == pytest.approx(SPIRIT_PRE_Q3, abs=QUANTILE_TOLERANCE)


def test_targets_withheld_where_the_postings_are_too_thin() -> None:
    """Three and eight postings are not anchors; sixteen is."""
    assert scoring.vsp_attack_rate_targets("post")["mega_cruise_5000"] is None
    assert scoring.vsp_attack_rate_targets("post")["classic_cruise_1900"] is None
    assert scoring.vsp_attack_rate_targets("pre")["mega_cruise_5000"] is not None


@pytest.mark.parametrize("hull", sorted(scoring.HULL_PASSENGER_CAPACITY))
def test_targets_are_ordered_quantiles_with_their_postings(hull: str) -> None:
    """Every issued target is a real IQR and carries the n behind it."""
    target = scoring.vsp_attack_rate_targets("pre")[hull]
    expected_n = A4_PASSENGER_COUNTS[(hull, "pre")]

    if expected_n < scoring.MIN_POSTINGS_FOR_TARGET:
        assert target is None
    else:
        assert target is not None
        assert target["q1"] < target["median"] < target["q3"]
        assert target["n"] == expected_n


def test_targets_reject_an_unknown_era() -> None:
    """An era outside the series' own vocabulary is a caller error."""
    with pytest.raises(ValueError, match="unknown era"):
        scoring.vsp_attack_rate_targets("during_covid")


def test_targets_cover_every_hull_class() -> None:
    """Every scored hull gets a key, present or explicitly withheld."""
    targets = scoring.vsp_attack_rate_targets("pre")

    assert set(targets) == set(scoring.HULL_PASSENGER_CAPACITY)


def test_cli_paths_are_confined_to_their_declared_roots(tmp_path: Path) -> None:
    """Series and output CLI paths accept in-tree files and reject escapes."""
    assert (
        scoring._validated_cli_path(scoring.SERIES, scoring.SERIES.parent)
        == scoring.SERIES.resolve()
    )
    assert (
        scoring._validated_cli_path(Path("tests/report.md"), scoring.REPO_ROOT)
        == (scoring.REPO_ROOT / "tests/report.md").resolve()
    )

    with pytest.raises(ValueError, match="escapes"):
        scoring._validated_cli_path(tmp_path / "series.csv", scoring.SERIES.parent)
    with pytest.raises(ValueError, match="escapes"):
        scoring._validated_cli_path(Path("../outside.csv"), scoring.SERIES.parent)
    with pytest.raises(ValueError, match="escapes"):
        scoring._validated_cli_path(tmp_path / "report.md", scoring.REPO_ROOT)
    with pytest.raises(ValueError, match="escapes"):
        scoring._validated_cli_path(Path("../outside.md"), scoring.REPO_ROOT)


def test_vsp_cli_writes_a_report_inside_the_repository_root(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The direct CLI derives targets and writes only to an allowed root."""
    with tempfile.TemporaryDirectory(dir=scoring.REPO_ROOT, prefix=repo_scratch_prefix()) as directory:
        output = Path(directory) / "vsp_report.md"
        monkeypatch.setattr(
            sys,
            "argv",
            ["vsp_class_era_scoring.py", "--out", str(output)],
        )

        scoring.main()

        assert output.is_file()
        assert "VSP posted-outbreak targets" in output.read_text(encoding="utf-8")
    assert "VSP posted-outbreak targets" in capsys.readouterr().out


def test_anchor_report_identifies_era_and_target_sample_sizes() -> None:
    """A rendered report carries enough context to interpret its A4 verdicts."""
    targets = scoring.vsp_attack_rate_targets("pre")

    report = score_anchors.render({}, "pre", targets)

    assert "`pre` era" in report
    assert "| spirit_cruise_3000 | 0.0460-0.0776 (median 0.0566) | 106 |" in report


def test_anchor_report_names_the_cells_with_too_few_postings() -> None:
    """A withheld cell reads as unanchored rather than as a passing one."""
    report = score_anchors.render(
        {},
        "post",
        scoring.vsp_attack_rate_targets("post"),
    )

    assert "| mega_cruise_5000 | none — n/a (insufficient VSP postings) | - |" in report


def _cell(reported: float) -> dict[str, float]:
    return {"reported_case_attack_rate_passenger": reported}


def test_verdict_reports_the_mega_hull_as_unanchored() -> None:
    """A mega-hull A4 result must never read as a pass or a plain n/a."""
    targets = scoring.vsp_attack_rate_targets("post")

    verdict, _ = score_anchors.verdicts(
        "mega_cruise_5000", _cell(0.05), targets
    )

    assert verdict["A4_vsp_iqr"] == "n/a (insufficient VSP postings)"


@pytest.mark.parametrize(
    ("reported", "expected"),
    [
        (0.0300, "FAIL"),
        (0.0450, "PASS"),
        (0.0546, "PASS"),
        (0.0750, "PASS"),
        (0.1200, "FAIL"),
    ],
)
def test_verdict_scores_against_the_classic_pre_iqr(
    reported: float,
    expected: str,
) -> None:
    """A4 passes inside the derived IQR and fails on either side of it."""
    targets = scoring.vsp_attack_rate_targets("pre")

    verdict, _ = score_anchors.verdicts(
        "classic_cruise_1900", _cell(reported), targets
    )

    assert verdict["A4_vsp_iqr"] == expected


def _posting(pax_rate: float, crew_rate: float | None, year: int = 2010):
    return scoring.Posting(
        year=year,
        era="pre",
        hull="classic_cruise_1900",
        pax_total=1000,
        pax_rate=pax_rate,
        crew_rate=crew_rate,
    )


def test_posting_channels_classify_each_arm_of_the_or_rule() -> None:
    """Passenger, crew, both, neither and unclassifiable are five disjoint sets."""
    channels = scoring.observed_posting_channels(
        [
            _posting(0.05, 0.01),
            _posting(0.01, 0.05),
            _posting(0.05, 0.05),
            _posting(0.01, 0.01),
            _posting(0.05, None),
        ],
    )

    assert channels["passenger_only"] == 1
    assert channels["crew_only"] == 1
    assert channels["both"] == 1
    assert channels["neither_at_threshold"] == 1
    assert channels["crew_rate_unpublished"] == 1


def test_a_posting_with_no_published_crew_rate_is_not_a_passenger_posting() -> None:
    """An unpublished crew percentage is unclassifiable, not a negative."""
    channels = scoring.observed_posting_channels([_posting(0.05, None)])

    assert channels["passenger_only"] == 0
    assert scoring.observed_crew_only_share([_posting(0.05, None)]) is None


def test_crew_alone_almost_never_carries_a_posting_in_the_cdc_record() -> None:
    """A9's window: one posted outbreak of 207 crossed 3% on crew only.

    Change-detector on the observed numerator's composition. The model's own
    crew arm carries 51.5% of the low-posting region's postings, two orders
    above this, which is what makes the arm a defect candidate rather than a
    definitional preference.
    """
    first, last = scoring.MIDRS_WINDOW
    window = [
        posting for posting in scoring.load_postings()
        if first <= posting.year <= last
    ]

    channels = scoring.observed_posting_channels(window)
    assert channels["crew_only"] == 1
    assert channels["passenger_only"] + channels["both"] == 150
    assert scoring.observed_crew_only_share(window) < 0.01


def test_the_series_and_the_scorer_share_one_posting_threshold() -> None:
    """One 3% rule, defined where the CDC series is read."""
    assert score_anchors.A9_POSTING_THRESHOLD is (
        vsp_class_era_scoring.POSTING_THRESHOLD
    )


def test_shipped_series_has_cdc_transcription_corrections_and_norovirus_curation() -> None:
    """ADV-019/ADV-062: verify 3 CDC transcription fixes and pure-norovirus >=100 pax default."""
    import csv

    rows_by_key: dict[tuple[str, str, str], dict[str, str]] = {}
    with scoring.SERIES.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows_by_key[(row["year"], row["ship"], row["voyage_dates_raw"])] = row

    # 3 documented CDC transcription fixes
    assert rows_by_key[("2013", "Celebrity Millennium", "04/25/2013-05/10/2013")]["pax_ill"] == "123"
    assert rows_by_key[("2011", "Sea Princess", "05/30/2011-06/09/2011")]["pax_ill"] == "144"
    assert rows_by_key[("2012", "Voyager of the Seas", "01/28/2012-02/04/2012")]["pax_total"] == "3139"

    curated = scoring.load_postings()
    unfiltered = scoring.load_postings(norovirus_only=False, min_passengers=0)
    assert len(curated) < len(unfiltered)
    assert all(p.pax_total >= scoring.MIN_PASSENGERS_ELIGIBLE for p in curated)
    passenger_carried = [
        posting
        for posting in curated
        if posting.pax_rate >= scoring.POSTING_THRESHOLD
    ]
    assert len(passenger_carried) < len(curated)
    spirit_pre = scoring.vsp_attack_rate_targets("pre")["spirit_cruise_3000"]
    assert spirit_pre is not None
    assert spirit_pre["n"] == A4_PASSENGER_COUNTS[("spirit_cruise_3000", "pre")]
    assert spirit_pre["q1"] == pytest.approx(A4_SPIRIT_PRE_Q1, abs=QUANTILE_TOLERANCE)
    assert spirit_pre["median"] == pytest.approx(
        A4_SPIRIT_PRE_MEDIAN, abs=QUANTILE_TOLERANCE,
    )
    assert spirit_pre["q3"] == pytest.approx(A4_SPIRIT_PRE_Q3, abs=QUANTILE_TOLERANCE)
    assert scoring.is_norovirus_agent("Norovirus")
    assert not scoring.is_norovirus_agent("Unknown")
    assert not scoring.is_norovirus_agent("Norovirus, E. coli")
    assert not scoring.is_norovirus_agent("Salmonella")
