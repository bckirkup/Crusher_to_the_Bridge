"""Per-class, per-era VSP scoring targets: attack rates and posting incidence.

``score_anchors.py`` carries four hard-coded ``VSP_TARGETS`` class quantile
triples with no recorded provenance and no era split.  This module recomputes
them from ``vsp_outbreak_series.csv`` -- the per-outbreak table extracted from
CDC-hosted pages, whose extraction is documented in
``vsp_outbreak_series_extraction_log.md`` -- separately for the pre-2020 and
post-2020 arms, so that a hull can be scored against the health-practice era it
is configured to represent rather than against a pooled distribution that
straddles the break.

Two quantities per class per era:

``attack rate``
    Distribution of ``reported passengers ill / passengers aboard`` over posted
    outbreaks.  Conditional on VSP posting the voyage.  This is what A4 scores.

``posting incidence``
    Postings per class-year.  This is *not* a per-voyage rate: VSP publishes no
    voyage denominator, so the denominator here is calendar years covered by the
    arm, not voyages sailed.  A per-voyage incidence needs an external
    denominator (fleet size and voyages per ship-year by capacity band) which is
    not in this repository.  Reported so the takeoff channel is visible and so
    the missing denominator is explicit rather than silently absent.

Usage:
    PYTHONPATH=. python3 telemetry_buffer/observation_model/vsp_class_era_scoring.py
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, NamedTuple

from simulation_utils.paths import resolve_repo_path, validated_open
from simulation_utils.platform_complement import declared_complement

SERIES = Path(__file__).with_name("vsp_outbreak_series.csv")
REPO_ROOT = Path(__file__).resolve().parents[2]

# The hulls A4 scores, in ascending order of passenger complement.
SCORED_HULLS: tuple[str, ...] = (
    "expedition_cruise_450",
    "classic_cruise_1900",
    "spirit_cruise_3000",
    "mega_cruise_5000",
)


def _read_passenger_complement(hull: str) -> int:
    """Passenger complement declared by the hull's own spatial layout.

    The platform id is not the passenger complement: three of the four ids
    name the passenger-plus-crew total (``expedition_cruise_450`` berths 300
    passengers and 150 crew) while ``mega_cruise_5000`` names passengers alone
    (5,000 passengers plus 2,000 crew).  Read the declared split rather than
    the id so that a passenger denominator is never compared against a
    total-agent capacity.  The declaration is read by
    ``simulation_utils.platform_complement``, which is also what a *run's*
    complement comes from, so the class A4 bins on and the class a voyage is
    sailed as cannot diverge.
    """
    return declared_complement(hull)[0]


# Passenger complement of each scored hull, from the platform declarations.
HULL_PASSENGER_CAPACITY: dict[str, int] = {
    hull: _read_passenger_complement(hull) for hull in SCORED_HULLS
}


def _band_edges(capacities: dict[str, int]) -> list[tuple[float, str]]:
    """Geometric-mean edges between adjacent passenger complements.

    Geometric rather than arithmetic means keep the assignment
    scale-symmetric, so a posting equidistant in ratio from two complements is
    not pushed into the larger class.  The topmost edge is infinite: a posting
    above the largest complement still belongs to the largest hull.
    """
    ordered = sorted(capacities.items(), key=lambda item: item[1])
    edges: list[tuple[float, str]] = []
    for (hull, capacity), (_, larger) in zip(ordered, ordered[1:]):
        edges.append((math.sqrt(capacity * larger), hull))
    edges.append((float("inf"), ordered[-1][0]))
    return edges


# Capacity band edges assigning a posted outbreak to the hull whose *passenger*
# complement it most nearly matches: sqrt(300*1350)=636, sqrt(1350*2100)=1684,
# sqrt(2100*5000)=3240.
BAND_EDGES: list[tuple[float, str]] = _band_edges(HULL_PASSENGER_CAPACITY)

# Eras present in the series, in chronological order.  ``shutdown`` (2020-2021)
# is reported but never scored and never pooled into either arm: cruising was
# suspended under the CDC No Sail Order and then the Framework for Conditional
# Sailing, so those years carry almost no voyages and would dilute any rate
# computed over them.  ``legacy_pre2004`` is reported as context -- it precedes
# both the 2005 VSP construction guidelines and ATP-era cleaning practice, so it
# is a third health-practice regime rather than more of the pre arm.
ERAS: tuple[str, ...] = ("legacy_pre2004", "pre", "shutdown", "post")
SCORED_ERAS: tuple[str, ...] = ("pre", "post")


class Posting(NamedTuple):
    year: int
    era: str
    hull: str
    pax_total: int
    pax_rate: float
    crew_rate: float | None
    voyage_days: int | None = None


def _capacity_band(pax_total: float) -> str:
    for edge, hull in BAND_EDGES:
        if pax_total < edge:
            return hull
    raise AssertionError("unreachable: last edge is infinite")


MIN_PASSENGERS_ELIGIBLE = 100
VOYAGE_DAYS_RANGE: tuple[int, int] = (3, 21)
_DATE_SPAN_RE = re.compile(
    r"^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\s*[-–—]\s*"
    r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?:,\s*(\d{4}))?"
    r"(?:\s*\([^)]*\))?$",
)


def _expand_year(raw_year: str | None, fallback_year: int) -> int:
    if not raw_year:
        return int(fallback_year)
    yr = int(raw_year)
    return (2000 + yr) if yr < 100 else yr


def parse_voyage_days(raw: str, year: int) -> int | None:
    """Parse VSP ``voyage_dates_raw`` span into integer voyage duration in days."""
    text = str(raw or "").strip()
    match = _DATE_SPAN_RE.match(text)
    if not match:
        return None
    m1, d1, y1_raw, m2, d2, y2_raw, trailing_year = match.groups()
    y2 = _expand_year(y2_raw or trailing_year, year)
    y1 = _expand_year(y1_raw, y2)
    try:
        start = date(y1, int(m1), int(d1))
        end = date(y2, int(m2), int(d2))
    except ValueError:
        return None
    if end < start and not y1_raw:
        try:
            start = date(y1 - 1, int(m1), int(d1))
        except ValueError:
            return None
    delta = (end - start).days
    return delta if delta >= 0 else None


def is_norovirus_agent(agent: str) -> bool:
    """True only for confirmed pure-norovirus VSP postings (ADV-019 curation)."""
    return agent.strip().lower() == "norovirus"


def _row_voyage_days_in_range(
    days: int | None,
    voyage_days_range: tuple[int, int] | None,
) -> bool:
    if voyage_days_range is None:
        return True
    if days is None:
        return False
    return voyage_days_range[0] <= days <= voyage_days_range[1]


def load_postings(
    path: Path = SERIES,
    *,
    norovirus_only: bool = True,
    min_passengers: int = MIN_PASSENGERS_ELIGIBLE,
    voyage_days_range: tuple[int, int] | None = VOYAGE_DAYS_RANGE,
) -> list[Posting]:
    """Curated VSP postings (default: pure norovirus, >=100 passengers, 3-21 days)."""
    out: list[Posting] = []
    safe_path = resolve_repo_path(str(SERIES.parent), str(path))
    with validated_open(
        safe_path,
        "r",
        allowed_roots=(str(SERIES.parent),),
        encoding="utf-8",
        newline="",
    ) as handle:
        for row in csv.DictReader(handle):
            if norovirus_only and not is_norovirus_agent(row.get("causative_agent", "")):
                continue
            pax_total = row["pax_total"].strip()
            pax_ill = row["pax_ill"].strip()
            if not pax_total or not pax_ill:
                continue
            total = int(float(pax_total))
            if total < min_passengers or total <= 0:
                continue
            year = int(row["year"])
            days = parse_voyage_days(row.get("voyage_dates_raw", ""), year)
            if not _row_voyage_days_in_range(days, voyage_days_range):
                continue
            crew_ill = row["crew_ill"].strip()
            crew_total = row["crew_total"].strip()
            crew_rate = None
            if crew_ill and crew_total and float(crew_total) > 0:
                crew_rate = float(crew_ill) / float(crew_total)
            out.append(
                Posting(
                    year=year,
                    era=row["era"].strip(),
                    hull=_capacity_band(total),
                    pax_total=total,
                    pax_rate=float(pax_ill) / total,
                    crew_rate=crew_rate,
                    voyage_days=days,
                ),
            )
    return out


def quantiles(values: list[float]) -> dict[str, float] | None:
    """Median and quartiles, by the same linear interpolation numpy uses."""
    if len(values) < 4:
        return None
    ordered = sorted(values)

    def at(fraction: float) -> float:
        position = fraction * (len(ordered) - 1)
        low = int(position)
        high = min(low + 1, len(ordered) - 1)
        weight = position - low
        return ordered[low] * (1.0 - weight) + ordered[high] * weight

    return {
        "q1": at(0.25),
        "median": at(0.50),
        "q3": at(0.75),
        "min": ordered[0],
        "max": ordered[-1],
        "mean": statistics.fmean(ordered),
    }


def targets_by_class_era(postings: list[Posting]) -> dict[tuple[str, str], Any]:
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    for posting in postings:
        grouped[(posting.hull, posting.era)].append(posting.pax_rate)
    return {
        key: {"n": len(values), **(quantiles(values) or {})}
        for key, values in sorted(grouped.items())
    }


MIN_POSTINGS_FOR_TARGET = 10

# The VSP reporting rule: a voyage is posted when 3% of *either* complement is
# reported ill.  One definition, used by both the observed series read here and
# the model side in ``score_anchors.py``, which imports it.
POSTING_THRESHOLD = 0.03


def observed_posting_channels(postings: list[Posting]) -> dict[str, int]:
    """Which complement carried each posted outbreak CDC actually published.

    The rule is an ``or`` over two complements, so a posting can be carried by
    passengers, by crew, or by both, and A9's numerator is one of those sets.
    Postings whose crew percentage was never published cannot be classified
    and are counted separately rather than folded into the passenger arm.
    """
    channels = {
        "passenger_only": 0,
        "crew_only": 0,
        "both": 0,
        "neither_at_threshold": 0,
        "crew_rate_unpublished": 0,
    }
    for posting in postings:
        pax = posting.pax_rate >= POSTING_THRESHOLD
        if posting.crew_rate is None:
            channels["crew_rate_unpublished"] += 1
            continue
        crew = posting.crew_rate >= POSTING_THRESHOLD
        if pax and crew:
            channels["both"] += 1
        elif pax:
            channels["passenger_only"] += 1
        elif crew:
            channels["crew_only"] += 1
        else:
            channels["neither_at_threshold"] += 1
    return channels


def observed_crew_only_share(postings: list[Posting]) -> float | None:
    """Share of classifiable postings that crew alone carried across 3%.

    This is the observed counterpart of the model's crew arm: A9's numerators
    are passenger outbreak counts, so how much of CDC's own posted record the
    crew rule contributes is a measurement, not a modelling choice.
    """
    channels = observed_posting_channels(postings)
    classifiable = (
        channels["passenger_only"]
        + channels["crew_only"]
        + channels["both"]
        + channels["neither_at_threshold"]
    )
    if not classifiable:
        return None
    return channels["crew_only"] / classifiable


def vsp_attack_rate_targets(
    era: str = "pre",
    series: Path = SERIES,
) -> dict[str, dict[str, float] | None]:
    """A4 quantile targets per hull for one era, or ``None`` where too thin.

    On passenger complements, ``mega_cruise_5000`` carries 16 pre-2020 and 3
    post-2020 postings and ``classic_cruise_1900`` carries 8 post-2020, so the
    post arm of those two classes returns ``None`` rather than a quantile
    triple read off a handful of points; ``MIN_POSTINGS_FOR_TARGET`` is that
    floor.
    """
    if era not in ERAS:
        raise ValueError(f"unknown era {era!r}; expected one of {ERAS}")
    # Passenger A4 is conditional on the passenger complement crossing 3%.
    # Crew-only postings stay in the curated series for A9 / channel analyses.
    passenger_carried = [
        posting
        for posting in load_postings(series)
        if posting.pax_rate >= POSTING_THRESHOLD
    ]
    rates = targets_by_class_era(passenger_carried)
    out: dict[str, dict[str, float] | None] = {}
    for hull in HULL_PASSENGER_CAPACITY:
        cell = rates.get((hull, era))
        if cell is None or cell["n"] < MIN_POSTINGS_FOR_TARGET:
            out[hull] = None
            continue
        out[hull] = {
            "q1": cell["q1"],
            "median": cell["median"],
            "q3": cell["q3"],
            "n": float(cell["n"]),
        }
    return out


def era_year_spans(postings: list[Posting]) -> dict[str, int]:
    """Calendar years covered by each era, taken from the series itself.

    Read from the data rather than hard-coded so that re-extracting the series
    forward in time cannot leave a stale denominator behind.
    """
    years: dict[str, set[int]] = defaultdict(set)
    for posting in postings:
        years[posting.era].add(posting.year)
    return {era: max(seen) - min(seen) + 1 for era, seen in years.items()}


def incidence_by_class_era(postings: list[Posting]) -> dict[tuple[str, str], Any]:
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for posting in postings:
        counts[(posting.hull, posting.era)] += 1
    spans = era_year_spans(postings)
    out: dict[tuple[str, str], Any] = {}
    for (hull, era), count in sorted(counts.items()):
        years = spans[era]
        out[(hull, era)] = {
            "postings": count,
            "years": years,
            "postings_per_year": count / years,
        }
    return out


# The window Jenkins 2021 pools, and so the window A9's numerators come from.
MIDRS_WINDOW: tuple[int, int] = (2006, 2019)


def _channel_rows(postings: list[Posting]) -> list[tuple[str, list[Posting]]]:
    """Posting subsets worth classifying by channel, most specific first."""
    first, last = MIDRS_WINDOW
    rows: list[tuple[str, list[Posting]]] = [
        (
            f"MIDRS window {first}-{last}",
            [p for p in postings if first <= p.year <= last],
        ),
    ]
    rows += [
        (era, [p for p in postings if p.era == era])
        for era in ERAS
    ]
    rows.append(("whole series", postings))
    return [(label, subset) for label, subset in rows if subset]


def _fmt(value: float | None, places: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{places}f}"


def _validated_cli_path(path: Path, root: Path) -> Path:
    """Resolve a CLI path under a fixed root before filesystem access."""
    return Path(resolve_repo_path(str(root), str(path)))


def render(postings: list[Posting]) -> str:
    rates = targets_by_class_era(postings)
    incidence = incidence_by_class_era(postings)
    lines = [
        "# VSP posted-outbreak targets by hull class and era",
        "",
        f"Source: `vsp_outbreak_series.csv`, {len(postings)} postings with a "
        "passenger denominator.",
        "All rates are conditional on VSP posting the voyage.",
        "",
        "## Reported passenger attack rate among posted outbreaks",
        "",
        "| hull | era | n | q1 | median | q3 | max |",
        "|---|---|---|---|---|---|---|",
    ]
    for hull in HULL_PASSENGER_CAPACITY:
        for era in ERAS:
            row = rates.get((hull, era))
            if not row:
                continue
            lines.append(
                f"| {hull} | {era} | {row['n']} | {_fmt(row.get('q1'))} | "
                f"{_fmt(row.get('median'))} | {_fmt(row.get('q3'))} | "
                f"{_fmt(row.get('max'))} |",
            )
    lines += [
        "",
        "## Which complement carried the posting",
        "",
        "VSP posts on 3% of passengers *or* 3% of crew, so A9's numerator is "
        "one of these sets and must say which. Crew alone almost never "
        "carries a posting in CDC's own record.",
        "",
        "Classified on rates recomputed from the curated norovirus-only "
        "(>=100 passengers) series with the three documented CDC archive "
        "transcription corrections applied (2013 Celebrity Millennium pax_ill "
        "23->123, 2011 Sea Princess pax_ill 14->144, 2012 Voyager of the Seas "
        "pax_total 3310->3139). Crew-only postings remain rare (<1% share).",
        "",
        "| subset | n | passenger only | crew only | both | neither | "
        "crew % unpublished | crew-only share |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for label, subset in _channel_rows(postings):
        channels = observed_posting_channels(subset)
        share = observed_crew_only_share(subset)
        lines.append(
            f"| {label} | {len(subset)} | {channels['passenger_only']} | "
            f"{channels['crew_only']} | {channels['both']} | "
            f"{channels['neither_at_threshold']} | "
            f"{channels['crew_rate_unpublished']} | {_fmt(share)} |",
        )
    lines += [
        "",
        "## Posting count per class-year (NOT a per-voyage rate)",
        "",
        "The denominator is calendar years in the era, not voyages sailed. "
        "`shutdown` (2020-2021) is never pooled into either scored arm.",
        "A per-voyage incidence requires an external fleet-size and "
        "voyages-per-ship-year denominator that is not in this repository.",
        "",
        "| hull | era | postings | years | postings/year |",
        "|---|---|---|---|---|",
    ]
    for hull in HULL_PASSENGER_CAPACITY:
        for era in ERAS:
            row = incidence.get((hull, era))
            if not row:
                continue
            lines.append(
                f"| {hull} | {era} | {row['postings']} | {row['years']} | "
                f"{row['postings_per_year']:.2f} |",
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=Path, default=SERIES)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    series_path = _validated_cli_path(args.series, SERIES.parent)
    text = render(load_postings(series_path))
    if args.out:
        output_path = _validated_cli_path(args.out, REPO_ROOT)
        with validated_open(
            str(output_path),
            "w",
            allowed_roots=(str(REPO_ROOT),),
            encoding="utf-8",
        ) as handle:
            handle.write(text)
    print(text)


if __name__ == "__main__":
    main()
