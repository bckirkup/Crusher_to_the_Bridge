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
``nominal_complement``.  This module is the one place that reads it, so a
second table cannot drift from the first.  ``mega_cruise_5000``'s id names its
passengers alone; the other three name passengers plus crew; neither is
inferred from the id.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from simulation_utils.paths import load_validated_json

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = REPO_ROOT / "data" / "platforms"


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
