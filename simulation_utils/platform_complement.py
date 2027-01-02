"""The complement a hull carries, read from the hull.

A run has two things that must agree: the platform whose spatial graph, zones
and air paths it walks, and the number of agents it puts in them.  Nothing in
the run spec couples them, so a complement can be stated that the hull does
not berth -- and one was: every bounded screen and feasibility gate ran 450
agents on ``mega_cruise_5000``, a 129-zone hull declaring 5,000 passengers and
2,000 crew.  That is the expedition class's complement in the mega class's
graph, so zone occupancy sat ~1/15 of nominal, the density kernel's
``reference_occupancy`` was never approached, and the VSP 3% rule was applied
to a 134-person crew denominator where it means five cases.

The complement is therefore not a free parameter of a run: it is a property of
the platform, declared in that platform's ``spatial_layout.json`` as
``nominal_complement`` where the hull declares one.  This module is the one
place that reads it, so a second table cannot drift from the first.
``mega_cruise_5000``'s id names its passengers alone; the other three name
passengers plus crew; neither is inferred from the id.  Naval and GA-imported
hulls may additionally carry ``crew_manifest.json`` class rosters; those class
counts supply hull-specific pins, but a declared ``nominal_complement`` role
split remains authoritative when the generated manifest is inconsistent.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from simulation_utils.paths import (
    load_validated_json,
    validate_path_component,
    validated_open,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = REPO_ROOT / "data" / "platforms"

# Canonical 6-department cruise crew staffing schema (ADV-060 / ADV-078 / ADV-084).
# Uses semantic ``function:<category>`` duty_zone selectors so departmental
# postings resolve directly from each hull's spatial_layout.json zone metadata
# with zero hull-ID hardcoding.
CRUISE_DEPARTMENTAL_CREW_SCHEMA: tuple[dict[str, Any], ...] = (
    {
        "class_id": "Hotel_Steward",
        "role_group": "crew",
        "fraction": 260.0 / 1045.0,
        "home_zone_preference": "CC_",
        "free_zone_preference": "",
        "duty_zone": "function:cabin_passenger",
        "schedule": {"template": "Hotel_Steward", "night_watch_fraction": 0.05},
    },
    {
        "class_id": "crew_galley",
        "role_group": "crew",
        "fraction": 180.0 / 1045.0,
        "home_zone_preference": "CC_",
        "free_zone_preference": "",
        "duty_zone": "function:galley",
        "schedule": {"template": "crew_galley", "night_watch_fraction": 0.05},
    },
    {
        "class_id": "crew_engineering",
        "role_group": "crew",
        "fraction": 110.0 / 1045.0,
        "home_zone_preference": "CC_",
        "free_zone_preference": "",
        "duty_zone": "function:engineering",
        "schedule": {"template": "crew_engineering", "night_watch_fraction": 0.05},
    },
    {
        "class_id": "crew_medical",
        "role_group": "crew",
        "fraction": 25.0 / 1045.0,
        "home_zone_preference": "CC_",
        "free_zone_preference": "",
        "duty_zone": "function:medical",
        "schedule": {"template": "crew_medical", "night_watch_fraction": 0.05},
    },
    {
        "class_id": "crew_bridge",
        "role_group": "crew",
        "fraction": 30.0 / 1045.0,
        "home_zone_preference": "CC_",
        "free_zone_preference": "",
        "duty_zone": "function:bridge",
        "schedule": {"template": "crew_bridge", "night_watch_fraction": 0.05},
    },
    {
        "class_id": "crew_general",
        "role_group": "crew",
        "fraction": 440.0 / 1045.0,
        "home_zone_preference": "CC_",
        "free_zone_preference": "",
        "duty_zone": "",
        "schedule": {"template": "crew_general", "night_watch_fraction": 0.05},
    },
)

DEFAULT_CRUISE_PASSENGER_SCHEMA: tuple[dict[str, Any], ...] = (
    {
        "class_id": "passenger_general",
        "role_group": "passenger",
        "fraction": 1.0,
        "home_zone_preference": "PC_",
        "free_zone_preference": "",
        "duty_zone": "",
    },
)


def _validated_manifest_row(
    platform_id: str,
    row: object,
) -> tuple[str, str, int, str, str]:
    """Validate one crew-manifest row and return its class fields."""
    if not isinstance(row, Mapping):
        raise ValueError(f"{platform_id}: crew_manifest rows must be objects")
    class_id = str(row.get("class_id") or "").strip()
    role_group = str(row.get("role_group") or "").strip()
    count = row.get("count")
    berth_zone = str(row.get("berth_zone") or "").strip()
    duty_zone = str(row.get("duty_zone") or "").strip()
    if not class_id:
        raise ValueError(f"{platform_id}: crew_manifest row missing class_id")
    if role_group not in {"passenger", "crew"}:
        raise ValueError(
            f"{platform_id}.{class_id}: role_group must be passenger or crew",
        )
    if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
        raise ValueError(
            f"{platform_id}.{class_id}: count must be a positive integer",
        )
    if not berth_zone:
        raise ValueError(f"{platform_id}.{class_id}: missing berth_zone")
    return class_id, role_group, count, berth_zone, duty_zone


def _largest_remainder_counts(total: int, weights: list[float]) -> list[int]:
    """Largest-remainder integer allocation matching engine role allocation."""
    total_weight = sum(weights)
    raw = [total * weight / total_weight for weight in weights]
    floors = [int(value) for value in raw]
    remainder = total - sum(floors)
    by_fraction = sorted(
        range(len(weights)), key=lambda idx: (floors[idx] - raw[idx], idx),
    )
    counts = floors[:]
    for idx in by_fraction[:remainder]:
        counts[idx] += 1
    return counts


def crew_manifest_roster(
    platform_id: str,
    num_agents: int,
    nominal_complement: tuple[int, int] | None = None,
) -> tuple[int, int, list[dict[str, Any]]] | None:
    """Build a hull-specific roster from ``crew_manifest.json`` when present.

    Manifest counts are exact at full complement unless the hull also declares
    a conflicting ``nominal_complement`` role split; the declared nominal split
    then owns exact role totals and the manifest counts become within-role
    weights. Smaller smoke runs keep ``num_agents`` and use the manifest counts
    as proportional fractional weights, so rounding is largest-remainder rather
    than a systematic passenger-side floor and a naval hull never inherits the
    cruise taxonomy's passenger/crew split or facility pins.
    """
    safe_id = validate_path_component(platform_id, label="platform_id")
    manifest_path = PLATFORMS / safe_id / "crew_manifest.json"
    if not manifest_path.is_file():
        return None
    with validated_open(
        str(manifest_path), "r", allowed_roots=(str(PLATFORMS),), encoding="utf-8",
    ) as fh:
        document = json.load(fh)
    rows = document.get("manifest") if isinstance(document, Mapping) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{platform_id}: crew_manifest.json has no manifest rows")

    validated = [_validated_manifest_row(platform_id, row) for row in rows]
    class_ids = [row[0] for row in validated]
    if len(class_ids) != len(set(class_ids)):
        raise ValueError(f"{platform_id}: crew_manifest class_id values must be unique")
    total = sum(row[2] for row in validated)
    passengers_total = sum(row[2] for row in validated if row[1] == "passenger")
    crew_total = total - passengers_total
    num_agents = int(num_agents)
    use_nominal = (
        nominal_complement is not None
        and num_agents == nominal_complement[0] + nominal_complement[1]
    )
    if use_nominal and nominal_complement is not None:
        passengers, crew = nominal_complement
    else:
        role_order: list[str] = []
        for _, role_group, _, _, _ in validated:
            if role_group not in role_order:
                role_order.append(role_group)
        role_totals = _largest_remainder_counts(
            num_agents,
            [
                (passengers_total if role_group == "passenger" else crew_total) / total
                for role_group in role_order
            ],
        )
        role_target_totals = dict(zip(role_order, role_totals, strict=True))
        passengers = role_target_totals.get("passenger", 0)
        crew = role_target_totals.get("crew", 0)
    exact = (
        num_agents == total
        and (passengers, crew) == (passengers_total, crew_total)
    )

    classes: list[dict[str, Any]] = []
    for class_id, role_group, count, berth_zone, duty_zone in validated:
        role_manifest_total = (
            passengers_total if role_group == "passenger" else crew_total
        )
        role_target = passengers if role_group == "passenger" else crew
        fraction = count / total
        if use_nominal:
            fraction = (count / role_manifest_total) * (role_target / num_agents)
        entry: dict[str, Any] = {
            "class_id": class_id,
            "role_group": role_group,
            "fraction": fraction,
            "home_zone_preference": berth_zone,
            "free_zone_preference": "",
            "duty_zone": duty_zone,
        }
        if exact:
            entry["count"] = count
        classes.append(entry)

    if use_nominal and not exact:
        classes = allocate_nominal_agent_classes(
            classes, passengers=passengers, crew=crew,
        )
    return passengers, crew, classes


def declaring_platforms() -> tuple[str, ...]:
    """Platforms that declare a nominal complement, in id order.

    Only the cruise hulls carry a declaration; the naval and fictional
    platforms do not, and a caller that needs their complement must source it
    rather than default it.
    """
    return tuple(
        sorted(
            path.name
            for path in PLATFORMS.iterdir()
            if (path / "spatial_layout.json").is_file()
            and _declared_block(path.name) is not None
        ),
    )


def _declared_block(platform_id: str) -> dict[str, int] | None:
    """The platform's ``nominal_complement`` block, or ``None`` if absent."""
    layout = PLATFORMS / platform_id / "spatial_layout.json"
    if not layout.is_file():
        raise FileNotFoundError(
            f"{platform_id} has no spatial_layout.json under {PLATFORMS}: a "
            "run cannot walk a hull the repository does not carry",
        )
    document = load_validated_json(
        str(layout), "spatial_layout.schema.json", allowed_roots=(str(PLATFORMS),),
    )
    complement = document.get("nominal_complement")
    return complement if isinstance(complement, dict) else None


def _berths(platform_id: str, role: str, value: object) -> int:
    """A declared berth count, refusing anything that is not one.

    ``bool`` is an ``int`` in Python and a fraction of a person is not a
    complement, so both are refused rather than coerced: a hull that berths
    ``True`` passengers would otherwise sail with one.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise RuntimeError(
            f"{platform_id} declares nominal_complement.{role} = {value!r}: a "
            "hull berths a positive whole number of people",
        )
    return value


def declared_complement(platform_id: str) -> tuple[int, int]:
    """The platform's declared ``(passengers, crew)`` complement."""
    complement = _declared_block(platform_id)
    if complement is None:
        raise RuntimeError(
            f"{platform_id} declares no nominal_complement: a run cannot state "
            "a complement its hull does not berth",
        )
    missing = {"passengers", "crew"} - set(complement)
    if missing:
        raise RuntimeError(
            f"{platform_id}'s nominal_complement omits {sorted(missing)}: the "
            "VSP rule scores passenger and crew denominators separately",
        )
    return (
        _berths(platform_id, "passengers", complement["passengers"]),
        _berths(platform_id, "crew", complement["crew"]),
    )


def declared_total(platform_id: str) -> int:
    """Agents the platform berths: passengers plus crew."""
    passengers, crew = declared_complement(platform_id)
    return passengers + crew


def require_declared_total(platform_id: str, num_agents: int) -> int:
    """The complement, refusing one that contradicts the hull's declaration.

    A run whose complement is not its hull's is not a run of that class, and
    any per-complement quantity read out of it -- attack rate, the 3% posting
    rule, zone occupancy -- belongs to no class at all.
    """
    declared = declared_total(platform_id)
    if int(num_agents) != declared:
        passengers, crew = declared_complement(platform_id)
        raise ValueError(
            f"{platform_id} berths {declared} agents "
            f"({passengers} passengers + {crew} crew), but the run states "
            f"{int(num_agents)}: a complement that is not the hull's makes "
            "every per-complement quantity classless",
        )
    return declared


def nominal_complement_from_layout(
    layout: Mapping[str, Any] | None,
) -> tuple[int, int] | None:
    """Extract ``(passengers, crew)`` from a loaded spatial layout document, if declared."""
    if not isinstance(layout, Mapping):
        return None
    complement = layout.get("nominal_complement")
    if not isinstance(complement, Mapping):
        return None
    pax = complement.get("passengers")
    crew = complement.get("crew")
    if (
        isinstance(pax, bool)
        or isinstance(crew, bool)
        or not isinstance(pax, int)
        or not isinstance(crew, int)
        or pax <= 0
        or crew <= 0
    ):
        return None
    return (pax, crew)


def _largest_remainder_role_counts(
    classes: list[dict[str, Any]],
    role_total: int,
) -> dict[str, int]:
    """Divide ``role_total`` across same-role classes by fractional weight."""
    weights = [float(cls.get("fraction", 0.0)) for cls in classes]
    weight_sum = sum(weights)
    if weight_sum <= 0.0:
        equal = role_total / len(classes)
        exact = [(cls["class_id"], equal) for cls in classes]
    else:
        exact = [
            (cls["class_id"], role_total * w / weight_sum)
            for cls, w in zip(classes, weights, strict=True)
        ]
    counts = {cid: int(val) for cid, val in exact}
    short = role_total - sum(counts.values())
    ranked = sorted(exact, key=lambda pair: -(pair[1] - int(pair[1])))
    for cid, _ in ranked[:short]:
        counts[cid] += 1
    return counts


def allocate_nominal_agent_classes(
    agent_classes: list[dict[str, Any]],
    *,
    passengers: int,
    crew: int,
) -> list[dict[str, Any]]:
    """Realize exact ``(passengers, crew)`` head counts across ``agent_classes``.

    Classes that already declare explicit integer ``count`` values are returned
    unchanged so historical campaign overrides (e.g. Diamond Princess
    2,666 / 1,045) retain full precedence. Otherwise each role's nominal berth
    count is apportioned among that role's classes via largest-remainder
    rounding, preventing 70/30 default fraction drift (e.g. 3,102/1,326 vs.
    3,245/1,183 on ``explorer_seas_06``, ADV-024).
    """
    if not agent_classes:
        return []
    if all(cls.get("count") is not None for cls in agent_classes):
        return [dict(cls) for cls in agent_classes]

    pax_classes = [c for c in agent_classes if c.get("role_group") == "passenger"]
    crew_classes = [c for c in agent_classes if c.get("role_group") == "crew"]
    if not pax_classes or not crew_classes:
        return [dict(cls) for cls in agent_classes]

    counts = {
        **_largest_remainder_role_counts(pax_classes, int(passengers)),
        **_largest_remainder_role_counts(crew_classes, int(crew)),
    }
    total = int(passengers) + int(crew)
    return [
        {
            **cls,
            "count": counts[cls["class_id"]],
            "fraction": counts[cls["class_id"]] / total,
        }
        for cls in agent_classes
    ]


def _is_active_passenger_cruise(platform_dir: Path) -> bool:
    """True when platform metadata marks an active (non-superseded) passenger cruise hull."""
    layout_path = platform_dir / "spatial_layout.json"
    if not layout_path.is_file():
        return False
    layout = load_validated_json(
        str(layout_path), "spatial_layout.schema.json", allowed_roots=(str(PLATFORMS),),
    )
    if layout.get("superseded_by") is not None:
        return False
    if nominal_complement_from_layout(layout) is None:
        return False
    manifest_path = platform_dir / "deck_manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        vessel_class = str(manifest.get("vessel_class") or "").strip().lower()
        if vessel_class and vessel_class != "passenger_cruise":
            return False
    return True


def active_cruise_platforms() -> tuple[str, ...]:
    """Active (non-superseded) passenger cruise hulls discovered from platform metadata."""
    return tuple(
        sorted(
            path.name
            for path in PLATFORMS.iterdir()
            if path.is_dir() and _is_active_passenger_cruise(path)
        ),
    )


def _enforce_departmental_floor(
    counts: dict[str, int],
    floor_ids: Sequence[str],
    donor_id: str,
) -> dict[str, int]:
    """Ensure every essential department has >= 1 berth when crew size permits."""
    adjusted = dict(counts)
    for cid in floor_ids:
        if adjusted.get(cid, 0) < 1 and adjusted.get(donor_id, 0) > 1:
            adjusted[cid] = adjusted.get(cid, 0) + 1
            adjusted[donor_id] -= 1
    return adjusted


def cruise_departmental_agent_classes(
    platform_id: str,
    *,
    passengers: int | None = None,
    crew: int | None = None,
    passenger_classes: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build 6-department cruise agent classes matching a hull's nominal complement.

    Reads ``(passengers, crew)`` from ``spatial_layout.json`` when omitted and
    apportions crew across ``Hotel_Steward``, ``crew_galley``,
    ``crew_engineering``, ``crew_medical``, ``crew_bridge``, and
    ``crew_general`` using semantic ``function:*`` duty selectors so every
    active cruise hull achieves departmental schema parity with zero hardcoded
    hull IDs (ADV-060 / ADV-078 / ADV-084).
    """
    nom_pax, nom_crew = declared_complement(platform_id)
    pax_total = nom_pax if passengers is None else int(passengers)
    crew_total = nom_crew if crew is None else int(crew)
    if pax_total <= 0 or crew_total <= 0:
        raise ValueError(
            f"{platform_id}: passengers ({pax_total}) and crew ({crew_total}) must be positive",
        )

    pax_templates = [
        dict(cls) for cls in (passenger_classes or DEFAULT_CRUISE_PASSENGER_SCHEMA)
    ]
    crew_templates = [
        {
            **cls,
            "schedule": dict(cls["schedule"]),
        }
        for cls in CRUISE_DEPARTMENTAL_CREW_SCHEMA
    ]
    pax_counts = _largest_remainder_role_counts(pax_templates, pax_total)
    crew_counts = _largest_remainder_role_counts(crew_templates, crew_total)
    if crew_total >= len(crew_templates):
        crew_counts = _enforce_departmental_floor(
            crew_counts,
            [c["class_id"] for c in crew_templates if c["class_id"] != "crew_general"],
            donor_id="crew_general",
        )
    total = pax_total + crew_total
    out: list[dict[str, Any]] = []
    for cls in pax_templates:
        cnt = pax_counts[cls["class_id"]]
        out.append({**cls, "count": cnt, "fraction": cnt / total})
    for cls in crew_templates:
        cnt = crew_counts[cls["class_id"]]
        out.append({**cls, "count": cnt, "fraction": cnt / total})
    return out
