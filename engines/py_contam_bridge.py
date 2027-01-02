"""
engines.py_contam_bridge
~~~~~~~~~~~~~~~~~~~~~~~~

Python bridge to NIST CONTAM-style multi-zone airflow and contaminant
transport physics.

Re-implements the core mass-balance equations from the NIST CONTAM
program (https://www.nist.gov/el/energy-and-environment-division-73200/
nist-multizone-modeling) using the mathematical structures extracted
from ``py-contam/python/contam_output.py``:

- **Airflow paths**: Volumetric flow rates Q [m³/h] between zones,
  converted to mass flow via air density ρ.
- **Airflow nodes**: Zone pressure P [Pa], temperature T [K],
  air density D [kg/m³].
- **Contaminant transport**: Analytical well-mixed zone ODE per epoch
  (CONTAM-style linear operator)::

  dM/dt = A · M
  M(t+Δt) = expm(A · Δt) · M(t)

  where:
    M_i   = pathogen mass in zone i [copies]
    C_j   = M_j / V_j  concentration in source zone j [copies/m³]
    A     = declared flow, volume and filter operator, with λ on its diagonal
    η     = HVAC filter efficiency (0 = no filter, 0.999 = HEPA)
    λ     = natural decay rate (settling + viral inactivation) [1/h]

The bridge reads ``air_flow_paths.json`` to build the airflow network
and applies transport at each epoch, replacing the flat 50% decay
previously used in ``infection_dynamics_bridge.py``.
"""

from __future__ import annotations

import math
import os
from typing import Any

import numpy as np

from engines.sim_clock import SimClock
from simulation_utils import asset_defaults
from simulation_utils.paths import load_validated_json, resolve_repo_path

# ── Constants ────────────────────────────────────────────────────────────

DEFAULT_AIR_DENSITY = 1.2041  # kg/m³ at 20°C, 101.325 kPa (STP)
DEFAULT_AIR_TEMP = 293.15     # K (20°C)
# Virtual AHU mixing junctions (star topology). Near-zero volume — used for
# topology bookkeeping only; transport_step mixes analytically.
PLENUM_PREFIX = "_plenum_"
PLENUM_VOLUME_M3 = 0.001
PATH_TYPE_HVAC_RETURN = "hvac_return"
PATH_TYPE_HVAC_SUPPLY = "hvac_supply"
AMBIENT_ZONE_ID = "ambient"

# ``ambient_openings`` (CONTAM-AMBIENT-OPENING-SCHEMA-01): authored openings
# between a zone and the weather.  The catalog is the type vocabulary only;
# no magnitude lives here (the native rate is the record's ``exchange_m3h``
# or the declared per-type axis ``hvac.ambient_exchange_m3h``).
AMBIENT_OPENINGS_KEY = "ambient_openings"
AMBIENT_OPENING_KIND = "ambient_opening"
AMBIENT_OPENING_TYPES = (
    "open_deck",
    "balcony_door",
    "weather_hatch",
    "weather_door",
    "hangar_door",
    "makeup_louvre",
)
AMBIENT_OPENING_ALWAYS_OPEN = "always_open"
PATH_TYPE_AMBIENT_EXCHANGE_PREFIX = "ambient_exchange_"

# η for a caller that supplies no filter at all.  UNSOURCED: its old config
# comment called it MERV-13, but the Healthy Sail Panel reports MERV 8 at 30%
# removal over 3-10 um and MERV 13 at 90% over 0.3-1 um, so 0.50 is above every
# pre-2020 filter and below the class it was named after.  E/#10 sweeps
# [0.0, 0.30] pre-2020 and [0.90, 0.99] post-2020, and neither era may reach
# this value: a configuration must state its own η rather than inherit one, so
# an omitted key raises instead of silently landing here.
UNSOURCED_LEGACY_FILTER_EFFICIENCY = 0.50

PATHOGEN_POOL_TRANSPORT_MODES = ("none", "airflow")
DEFAULT_PATHOGEN_POOL_TRANSPORT = "airflow"

DUTY0_TERMINAL_MODES = ("extract", "sealed")
DEFAULT_DUTY0_TERMINAL_MODE = "extract"

PASSIVE_LINK_MODES = ("bidirectional", "oneway")
DEFAULT_PASSIVE_LINK_MODE = "bidirectional"


def parse_passive_link_mode(hvac_cfg: dict[str, Any]) -> str:
    """Read the directionality of passive ``cross_zone_links``.

    ``"bidirectional"`` (default): a passive (non-ducted) link emits
    paths both ways, matching the ContamX export lane where the same
    link becomes a pressure-driven orifice — CONTAM-BIDIR-01. A link
    that declares ``direction`` keeps its declared sense, and a ducted
    link (a fan leg) stays one-way. ``"oneway"`` restores the labelled
    pre-CONTAM-BIDIR-01 baseline: every link emits from\u2192to only.
    """
    mode = str(hvac_cfg.get(
        "passive_link_mode", DEFAULT_PASSIVE_LINK_MODE,
    ))
    if mode not in PASSIVE_LINK_MODES:
        raise ValueError(
            "hvac.passive_link_mode must be one of "
            f"{PASSIVE_LINK_MODES}, got {mode!r}",
        )
    return mode


def cross_zone_link_bidirectional(
    link: dict[str, Any], passive_link_mode: str,
) -> bool:
    """Whether one ``cross_zone_links`` entry emits reverse paths.

    Mode ``oneway`` never does. Under ``bidirectional`` a declared
    ``direction`` wins (``"oneway"`` pins a genuinely directed link);
    absent a declaration, ducted fan legs are one-way and passive
    openings are bidirectional, matching the orifice they export as.
    """
    if passive_link_mode == "oneway":
        return False
    declared = link.get("direction")
    if declared is not None:
        return str(declared) == "bidirectional"
    return not bool(link.get("is_hvac_ducted", False))


def cross_zone_link_semantics(link: dict[str, Any]) -> dict[str, Any]:
    """Resolve direction, mechanism and filtration for one cross-zone link."""
    ducted = bool(link.get("is_hvac_ducted", False))
    fallback_direction, fallback_mechanism, fallback_filtered = (
        ("oneway", "prescribed_flow", True)
        if ducted else ("bidirectional", "pressure_opening", False)
    )
    return {
        "direction": link.get("direction", fallback_direction),
        "mechanism": link.get("mechanism", fallback_mechanism),
        "filtered": link.get("filtered", fallback_filtered),
    }


def cross_zone_link_filtered(link: dict[str, Any]) -> bool:
    """Whether one cross-zone link applies recirculation filtration."""
    return bool(cross_zone_link_semantics(link)["filtered"])


def parse_ambient_exchange_axis(hvac_cfg: dict[str, Any]) -> dict[str, float]:
    """Read ``hvac.ambient_exchange_m3h``: native exchange rate per opening type.

    This is the declared per-type axis (proposal D4(a)) that supplies the
    native-lane rate for an ``ambient_openings`` record whose
    ``exchange_m3h`` is null.  It has no default: an opening with neither a
    record rate nor an axis entry raises at build time rather than silently
    exchanging nothing.
    """
    raw = hvac_cfg.get("ambient_exchange_m3h") or {}
    if not isinstance(raw, dict):
        raise ValueError(
            "hvac.ambient_exchange_m3h must map opening type -> m3/h, "
            f"got {raw!r}"
        )
    axis: dict[str, float] = {}
    for opening_type, value in raw.items():
        if opening_type not in AMBIENT_OPENING_TYPES:
            raise ValueError(
                f"hvac.ambient_exchange_m3h names unknown opening type "
                f"{opening_type!r}; expected one of {AMBIENT_OPENING_TYPES}"
            )
        rate = float(value)
        if not math.isfinite(rate) or rate < 0.0:
            raise ValueError(
                f"hvac.ambient_exchange_m3h[{opening_type!r}] must be a "
                f"finite rate >= 0, got {value!r}"
            )
        axis[str(opening_type)] = rate
    return axis


def ambient_opening_records(airflow: dict[str, Any]) -> list[dict[str, Any]]:
    """Validated ``ambient_openings`` records (empty when the key is absent).

    Both lanes read the list through this one function so a record the
    native builder accepts is a record the exporter accepts.
    """
    records = airflow.get(AMBIENT_OPENINGS_KEY) or []
    if not isinstance(records, list):
        raise ValueError(f"{AMBIENT_OPENINGS_KEY} must be a list, got {records!r}")
    for record in records:
        _validate_ambient_opening(record)
    return records


def _validate_ambient_opening(record: Any) -> None:
    if not isinstance(record, dict):
        raise ValueError(f"{AMBIENT_OPENINGS_KEY} entry must be an object, got {record!r}")
    zone = record.get("zone")
    if not isinstance(zone, str) or not zone or zone == AMBIENT_ZONE_ID:
        raise ValueError(
            f"{AMBIENT_OPENINGS_KEY} entry needs a room id in 'zone', got {zone!r}"
        )
    opening_type = record.get("type")
    if opening_type not in AMBIENT_OPENING_TYPES:
        raise ValueError(
            f"{AMBIENT_OPENINGS_KEY} entry for {zone!r} has unknown type "
            f"{opening_type!r}; expected one of {AMBIENT_OPENING_TYPES}"
        )
    _require_number(record, "area_m2", zone, minimum=0.0, exclusive=True, nullable=False)
    _require_number(record, "exchange_m3h", zone, minimum=0.0)
    _require_number(record, "azimuth_deg", zone, minimum=0.0, maximum=360.0)
    _require_number(record, "wind_speed_m_s", zone, minimum=0.0)


def _require_number(
    record: dict[str, Any],
    key: str,
    zone: str,
    *,
    minimum: float,
    maximum: float = math.inf,
    exclusive: bool = False,
    nullable: bool = True,
) -> None:
    value = record.get(key)
    if value is None and nullable:
        return
    valid = (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and minimum <= value <= maximum
        and not (exclusive and value == minimum)
    )
    if not valid:
        raise ValueError(
            f"{AMBIENT_OPENINGS_KEY} entry for {zone!r} has invalid {key} {value!r}"
        )


def parse_pathogen_pool_transport(hvac_cfg: dict[str, Any]) -> str:
    """Read the declared transport mode for per-pathogen airborne pools."""
    mode = str(hvac_cfg.get(
        "pathogen_pool_transport", DEFAULT_PATHOGEN_POOL_TRANSPORT,
    ))
    if mode not in PATHOGEN_POOL_TRANSPORT_MODES:
        raise ValueError(
            "hvac.pathogen_pool_transport must be one of "
            f"{PATHOGEN_POOL_TRANSPORT_MODES}, got {mode!r}",
        )
    return mode


def parse_outdoor_air_fraction_override(hvac_cfg: dict[str, Any]) -> float | None:
    """Read the declared override of every HVAC zone's ``oa_fraction``.

    Absent or ``None`` leaves each zone's declared value in place. Set, it
    replaces the ``oa_fraction`` of every HVAC zone at operator-build time:
    ``1.0`` is fully outdoor air so no recirculated mass returns through the
    plenum, ``0.0`` is full recirculation. It touches nothing else — not
    ``hvac_duty``, ``ach``, cross-zone links, or passive adjacency.
    """
    raw = hvac_cfg.get("outdoor_air_fraction_override")
    if raw is None:
        return None
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        raise ValueError(
            f"hvac.outdoor_air_fraction_override = {raw!r} is not a number: "
            "it must be finite and in [0, 1]",
        )
    value = float(raw)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(
            f"hvac.outdoor_air_fraction_override = {raw!r} must be finite "
            "and in [0, 1]",
        )
    return value


def parse_duty0_terminal_mode(hvac_cfg: dict[str, Any]) -> str:
    """Read the terminal behaviour of ``hvac_duty`` <= 0 HVAC groups.

    ``"extract"`` (default): exhaust-only branches pull room air at the
    declared ``ach`` and supply nothing back, so airborne mass drains
    overboard — the commissioned-export ``exhaust_only`` convention
    (supply 0, return ``ach * V_room``). Only a duty-0 group declared
    with ``oa_fraction`` 1.0 counts as exhaust-only; a duty-0 group at
    lower oa reads as a disabled AHU and stays sealed. ``"sealed"``: the
    labelled pre-CONTAM-DUTY0-01 baseline that emitted zero legs and
    trapped mass in the room forever.
    """
    mode = str(hvac_cfg.get(
        "duty0_terminal_mode", DEFAULT_DUTY0_TERMINAL_MODE,
    ))
    if mode not in DUTY0_TERMINAL_MODES:
        raise ValueError(
            "hvac.duty0_terminal_mode must be one of "
            f"{DUTY0_TERMINAL_MODES}, got {mode!r}",
        )
    return mode


def _matrix_exponential(operator: np.ndarray) -> np.ndarray:
    """Require SciPy for exact transport; never fall back to approximation."""
    try:
        from scipy.linalg import expm
    except ImportError as exc:
        raise RuntimeError(
            "scipy.linalg.expm is required for CONTAM transport",
        ) from exc
    return expm(operator)


def require_filter_efficiency(hvac_cfg: dict[str, Any]) -> float:
    """η stated by a configuration, never defaulted on its behalf."""
    if "filter_efficiency" not in hvac_cfg:
        raise KeyError(
            "hvac.filter_efficiency is unset: state it, because the removal "
            "efficiency of a plant that is not described is not "
            f"{UNSOURCED_LEGACY_FILTER_EFFICIENCY}",
        )
    return float(hvac_cfg["filter_efficiency"])


def is_plenum_zone(zone_id: str) -> bool:
    """True for virtual AHU plenum nodes excluded from epidemic reporting."""
    return zone_id.startswith(PLENUM_PREFIX)


def derive_volume_m3(
    volume_m3: float | None,
    floor_area_m2: float | None,
    ceiling_height_m: float | None,
    default: float = 100.0,
) -> float:
    """Resolve a zone volume from explicit volume or area × height.

    CONTAM describes zones by floor area and ceiling height; this project
    historically stored only ``volume_m3``.  Resolution order:

    1. Use ``volume_m3`` when provided (preserves backward compatibility).
    2. Otherwise derive ``floor_area_m2 * ceiling_height_m`` when both
       geometry fields are present.
    3. Otherwise fall back to ``default``.
    """
    if volume_m3 is not None:
        return volume_m3
    if floor_area_m2 is not None and ceiling_height_m is not None:
        return floor_area_m2 * ceiling_height_m
    return default


class ContamZoneNode:
    """Represents a single airflow node in the CONTAM multi-zone model.

    Mirrors the zone node structure from contam_output.py:
    - T: temperature [K]
    - P: reference pressure [Pa]
    - D: air density [kg/m³]
    - volume: zone volume [m³]
    - floor_area_m2 / ceiling_height_m: CONTAM zone geometry [m², m]
    - elevation_m: relative floor elevation (CONTAM level) [m]
    - pathogen_mass: absolute pathogen mass in zone [copies]
    """

    __slots__ = (
        "zone_id", "volume_m3", "temperature_k",
        "pressure_pa", "density_kg_m3",
        "floor_area_m2", "ceiling_height_m", "elevation_m",
    )

    def __init__(
        self,
        zone_id: str,
        volume_m3: float,
        temperature_k: float = DEFAULT_AIR_TEMP,
        pressure_pa: float = 101325.0,
        density_kg_m3: float = DEFAULT_AIR_DENSITY,
        floor_area_m2: float | None = None,
        ceiling_height_m: float | None = None,
        elevation_m: float | None = None,
    ) -> None:
        self.zone_id = zone_id
        self.volume_m3 = volume_m3
        self.temperature_k = temperature_k
        self.pressure_pa = pressure_pa
        self.density_kg_m3 = density_kg_m3
        self.floor_area_m2 = floor_area_m2
        self.ceiling_height_m = ceiling_height_m
        self.elevation_m = elevation_m

    def concentration(self, pathogen_mass: float) -> float:
        """Pathogen concentration [copies/m³]."""
        if self.volume_m3 <= 0:
            return 0.0
        return pathogen_mass / self.volume_m3


class ContamAirflowPath:
    """Represents a single airflow path between two zones.

    Mirrors the airflow path structure from contam_output.py SIM format:
    - dP: pressure drop across path [Pa]
    - Flow0: primary volumetric flow [m³/h]
    - bidirectional: whether flow reverses (set to False for HVAC ducts)

    Filter efficiency is applied to contaminant mass passing through
    HVAC-ducted paths but NOT through passive openings (passageways,
    ladder wells). ``filtered`` is the per-path filtration flag; it defaults
    to ``is_hvac_ducted`` for paths constructed without S1 link fields.

    ``sink`` marks a path whose mass leaves the domain.  ``exchange`` (only
    ever set together with ``sink``) states that the sink is a bidirectional
    exchange with clean ambient air rather than net extraction; the transport
    operator treats both the same (``-(Q/V) * C``), air-balance audits must not.
    """

    __slots__ = (
        "path_id", "from_zone", "to_zone",
        "flow_rate_m3h", "path_type", "is_hvac_ducted", "filtered", "sink",
        "exchange",
    )

    def __init__(
        self,
        path_id: str,
        from_zone: str,
        to_zone: str,
        flow_rate_m3h: float,
        path_type: str = "hvac_duct",
        is_hvac_ducted: bool = True,
        filtered: bool | None = None,
        sink: bool = False,
        exchange: bool = False,
    ) -> None:
        self.path_id = path_id
        self.from_zone = from_zone
        self.to_zone = to_zone
        self.flow_rate_m3h = flow_rate_m3h
        self.path_type = path_type
        self.is_hvac_ducted = is_hvac_ducted
        self.filtered = is_hvac_ducted if filtered is None else filtered
        self.sink = sink
        # True on a sink that is a two-way exchange with clean ambient air
        # (``ambient_openings``), not net extraction: ``flow_rate_m3h`` of
        # zone air leaves and the same volume of ambient air replaces it,
        # so the path adds nothing to the zone's net air balance.
        self.exchange = exchange


class ContamTransportEngine:
    """CONTAM-style multi-zone aerosol mass transport engine.

    Implements the NIST CONTAM contaminant transport equation via an exact
    linear-operator solution of the well-mixed zone ODE per epoch.
    The engine:

    1. Reads the airflow network from ``air_flow_paths.json``
    2. Builds zone nodes with volumes from ``spatial_layout.json``
    3. At each epoch, aggregates inter-zone source/removal rates via:
       - HVAC star recirculation through virtual AHU plenums (filter η)
       - Cross-zone airflow through ladder wells, ventilation shafts
       - Passive adjacency exchange through passageways and hatches
    4. Builds the decay-free linear operator by probing the existing
       path-rate code, then applies its matrix exponential at each epoch.

    Parameters
    ----------
    spatial_layout : dict
        Parsed ``spatial_layout.json`` content.
    air_flow_paths : dict
        Parsed ``air_flow_paths.json`` content.
    filter_efficiency : float
        HVAC filter efficiency η ∈ [0, 1].  Defaults to
        ``UNSOURCED_LEGACY_FILTER_EFFICIENCY`` for callers that do not model
        filtration; a run built from a configuration must state it, and an era
        arm must state a swept coordinate.
    natural_decay_rate : float
        Continuous natural decay rate λ [1/h] for settling and
        viral inactivation (folded into removal rate ``k``).
        Default 0.10 /h.
    duty0_terminal_mode : str
        Terminal behaviour of ``hvac_duty`` <= 0 HVAC groups:
        ``"extract"`` (default) emits return-only legs at the declared
        ``ach`` so exhaust-only branches (the fleet's ``AHU_HD_*``
        sanitary heads, declared ``oa_fraction`` 1.0) drain room air
        overboard; ``"sealed"`` restores the pre-CONTAM-DUTY0-01 baseline
        of zero legs, which trapped mass in the room forever. A duty-0
        group below ``oa_fraction`` 1.0 stays sealed under either mode —
        it reads as a disabled AHU, which moves no air.
    ambient_exchange_m3h : dict, optional
        Declared native exchange rate [m³/h] per ``ambient_openings`` type,
        used for a record whose own ``exchange_m3h`` is null. No default:
        an opening with no rate from either source raises.
    """

    def __init__(
        self,
        spatial_layout: dict[str, Any],
        air_flow_paths: dict[str, Any],
        filter_efficiency: float = UNSOURCED_LEGACY_FILTER_EFFICIENCY,
        natural_decay_rate: float = 0.10,
        outdoor_air_fraction_override: float | None = None,
        duty0_terminal_mode: str = DEFAULT_DUTY0_TERMINAL_MODE,
        passive_link_mode: str = DEFAULT_PASSIVE_LINK_MODE,
        clock: SimClock | None = None,
        ambient_exchange_m3h: dict[str, float] | None = None,
    ) -> None:
        if duty0_terminal_mode not in DUTY0_TERMINAL_MODES:
            raise ValueError(
                "duty0_terminal_mode must be one of "
                f"{DUTY0_TERMINAL_MODES}, got {duty0_terminal_mode!r}",
            )
        if passive_link_mode not in PASSIVE_LINK_MODES:
            raise ValueError(
                "passive_link_mode must be one of "
                f"{PASSIVE_LINK_MODES}, got {passive_link_mode!r}",
            )
        self.filter_efficiency = filter_efficiency
        self.natural_decay_rate = natural_decay_rate
        self.outdoor_air_fraction_override = outdoor_air_fraction_override
        self.duty0_terminal_mode = duty0_terminal_mode
        self.passive_link_mode = passive_link_mode
        self.ambient_exchange_m3h = dict(ambient_exchange_m3h or {})
        self.clock = clock or SimClock.from_config({})

        self.zone_nodes: dict[str, ContamZoneNode] = {}
        self.airflow_paths: list[ContamAirflowPath] = []
        self._real_zone_ids: tuple[str, ...] = ()
        self._decay_free_operator: np.ndarray | None = None
        self._propagator_cache: dict[tuple[float, float], np.ndarray] = {}
        self._outflow_rate_cache: dict[str, float] = {}

        self._build_zone_nodes(spatial_layout)
        self._build_airflow_paths(air_flow_paths)
        self._real_zone_ids = tuple(
            sorted(zid for zid in self.zone_nodes if not is_plenum_zone(zid))
        )

    def _build_zone_nodes(self, layout: dict[str, Any]) -> None:
        """Create zone nodes from spatial layout.

        Reads optional CONTAM geometry fields (``floor_area_m2``,
        ``ceiling_height_m``, ``elevation_m``) when present.  ``volume_m3``
        is used directly when specified; otherwise it is derived from
        floor area × ceiling height, falling back to 100.0 m³ when neither
        is available.  Platforms that only specify ``volume_m3`` are
        unaffected.
        """
        for zone in layout.get("zones", []):
            zone_id = zone["id"]
            floor_area = zone.get("floor_area_m2")
            ceiling_height = zone.get("ceiling_height_m")
            elevation = zone.get("elevation_m")
            volume = derive_volume_m3(
                zone.get("volume_m3"), floor_area, ceiling_height,
            )
            self.zone_nodes[zone_id] = ContamZoneNode(
                zone_id=zone_id,
                volume_m3=volume,
                floor_area_m2=floor_area,
                ceiling_height_m=ceiling_height,
                elevation_m=elevation,
            )

    def _ensure_plenum_node(self, plenum_id: str) -> None:
        """Create a near-zero-volume virtual AHU mixing junction if needed."""
        if plenum_id in self.zone_nodes:
            return
        self.zone_nodes[plenum_id] = ContamZoneNode(
            zone_id=plenum_id,
            volume_m3=PLENUM_VOLUME_M3,
            temperature_k=DEFAULT_AIR_TEMP,
        )

    def _append_hvac_room_paths(
        self,
        zone_id: str,
        plenum_id: str,
        room: str,
        room_flow: float,
        oa: float,
    ) -> None:
        if room_flow <= 0:
            return
        # Return: full design flow room → plenum (no filter)
        self.airflow_paths.append(ContamAirflowPath(
            path_id=f"{zone_id}_ret_{room}",
            from_zone=room,
            to_zone=plenum_id,
            flow_rate_m3h=room_flow,
            path_type=PATH_TYPE_HVAC_RETURN,
            is_hvac_ducted=False,
        ))
        # Supply: recirculated fraction only; OA dilutes pathogen.
        # Filter applies on the ducted supply leg.
        supply_flow = room_flow * (1.0 - oa)
        if supply_flow <= 0:
            return
        self.airflow_paths.append(ContamAirflowPath(
            path_id=f"{zone_id}_sup_{room}",
            from_zone=plenum_id,
            to_zone=room,
            flow_rate_m3h=supply_flow,
            path_type=PATH_TYPE_HVAC_SUPPLY,
            is_hvac_ducted=True,
        ))

    def _build_one_hvac_zone_paths(
        self,
        hvac_zone: dict[str, Any],
        default_oa: float,
        default_duty: float,
    ) -> None:
        zone_id = hvac_zone["id"]
        rooms = [
            r for r in hvac_zone.get("rooms", [])
            if r in self.zone_nodes and not is_plenum_zone(r)
        ]
        if not rooms:
            return
        total_volume = sum(self.zone_nodes[r].volume_m3 for r in rooms)
        if total_volume <= 0:
            return
        declared_oa = float(hvac_zone.get("oa_fraction", default_oa))
        oa = (
            self.outdoor_air_fraction_override
            if self.outdoor_air_fraction_override is not None
            else declared_oa
        )
        duty = float(hvac_zone.get("hvac_duty", default_duty))
        oa = min(max(oa, 0.0), 1.0)
        duty = max(duty, 0.0)
        ach = float(hvac_zone.get("ach", 6.0))
        supply_total = ach * total_volume * duty
        if supply_total <= 0:
            # Declared oa 1.0 marks the exhaust-only branch (makeup in, all
            # out overboard); the runtime override only rescales supply
            # composition, it cannot retype the terminal. Duty-0 below
            # declared oa 1.0 reads as a disabled AHU — sealed either way.
            if (
                self.duty0_terminal_mode == "extract"
                and declared_oa >= 1.0 and ach > 0.0
            ):
                self._append_exhaust_paths(zone_id, rooms, ach)
            return
        plenum_id = f"{PLENUM_PREFIX}{zone_id}"
        self._ensure_plenum_node(plenum_id)
        for room in rooms:
            room_volume = self.zone_nodes[room].volume_m3
            room_flow = supply_total * (room_volume / total_volume)
            self._append_hvac_room_paths(
                zone_id, plenum_id, room, room_flow, oa,
            )

    def _append_exhaust_paths(
        self,
        zone_id: str,
        rooms: list[str],
        ach: float,
    ) -> None:
        """Exhaust-only terminal for duty-0 groups declared oa 1.0.

        Each room returns air to a plenum that has no supply legs, so the
        plenum fold drains mass out of the domain at ``ach * V_room`` per
        room — the commissioned-export ``exhaust_only`` convention
        (``flows[room] = (0.0, ach * vol)``).  This is the terminal the
        fleet's ``AHU_HD_*`` sanitary branches declare; the ``"sealed"``
        baseline mode never reaches this helper.
        """
        plenum_id = f"{PLENUM_PREFIX}{zone_id}"
        self._ensure_plenum_node(plenum_id)
        for room in rooms:
            self.airflow_paths.append(ContamAirflowPath(
                path_id=f"{zone_id}_ret_{room}",
                from_zone=room,
                to_zone=plenum_id,
                flow_rate_m3h=ach * self.zone_nodes[room].volume_m3,
                path_type=PATH_TYPE_HVAC_RETURN,
                is_hvac_ducted=False,
            ))

    def _build_hvac_recirculation_paths(self, airflow: dict[str, Any]) -> None:
        """Build star-topology HVAC paths through a virtual AHU plenum.

        Real HVAC / Contam simple-AHS recirculation is a star, not a complete
        room↔room graph::

            room_i → plenum   (return, unfiltered) at Q_i = ACH · V_i · duty
            plenum → room_j   (supply, filtered)   at Q_j · (1 − OA)

        Optional ``oa_fraction`` / ``hvac_duty`` may be set per HVAC zone or
        at the air_flow_paths top level. Defaults: OA 0.2 (Contam OAFrac),
        duty 1.0 (design). Fiction Contam twins that freeze ContamX at the
        hobbyist night half-duty set ``hvac_duty: 0.5``.

        A group whose effective duty is <= 0 and declared ``oa_fraction``
        1.0 is an exhaust-only terminal: under
        ``duty0_terminal_mode == "extract"`` it keeps return legs at the
        full ``ach`` exhaust rate and no supply legs; under ``"sealed"``
        it emits no legs at all. A duty-0 group below oa 1.0 is sealed in
        both modes — it reads as a disabled AHU, which moves no air.

        Single-room AHUs are included (OA + filter removal with no mixing).
        """
        default_oa = float(airflow.get("oa_fraction", 0.2))
        default_duty = float(airflow.get("hvac_duty", 1.0))
        for hvac_zone in airflow.get("hvac_zones", []):
            self._build_one_hvac_zone_paths(hvac_zone, default_oa, default_duty)

    def _build_cross_zone_paths(self, airflow: dict[str, Any]) -> None:
        for link in airflow.get("cross_zone_links", []):
            self._add_cross_zone_link(link, airflow)

    def _add_cross_zone_link(
        self, link: dict[str, Any], airflow: dict[str, Any],
    ) -> None:
        from_rooms = self._get_zone_rooms(link["from"], airflow)
        to_token = str(link["to"])
        is_sink = to_token == AMBIENT_ZONE_ID
        to_rooms = (
            [] if is_sink else self._get_zone_rooms(to_token, airflow)
        )
        if not from_rooms or (not is_sink and not to_rooms):
            return
        flow = link.get("flow_rate_m3h", 0)
        path_name = link.get("path", f"{link['from']}_to_{link['to']}")
        is_ducted = link.get("is_hvac_ducted", False)
        filtered = cross_zone_link_filtered(link)
        if is_sink:
            pair_flow = flow / len(from_rooms)
            for fr in from_rooms:
                self.airflow_paths.append(ContamAirflowPath(
                    path_id=(
                        f"xzone_{path_name}_{fr}_{AMBIENT_ZONE_ID}"
                    ),
                    from_zone=fr,
                    to_zone=AMBIENT_ZONE_ID,
                    flow_rate_m3h=pair_flow,
                    path_type="cross_zone",
                    is_hvac_ducted=is_ducted,
                    filtered=filtered,
                    sink=True,
                ))
            return
        n_pairs = len(from_rooms) * len(to_rooms)
        pair_flow = flow / n_pairs
        bidirectional = cross_zone_link_bidirectional(
            link, self.passive_link_mode,
        )
        room_pairs = [(fr, tr) for fr in from_rooms for tr in to_rooms]
        if bidirectional:
            room_pairs += [(tr, fr) for fr in from_rooms
                           for tr in to_rooms]
        for fr, tr in room_pairs:
            if fr == tr:
                continue
            self.airflow_paths.append(ContamAirflowPath(
                path_id=f"xzone_{path_name}_{fr}_{tr}",
                from_zone=fr,
                to_zone=tr,
                flow_rate_m3h=pair_flow,
                path_type="cross_zone",
                is_hvac_ducted=is_ducted,
                filtered=filtered,
            ))

    def _build_adjacency_paths(self, airflow: dict[str, Any]) -> None:
        passive_rates = {
            "passageway": 15.0,
            "service_hatch": 8.0,
            "ladder_well": 12.0,
            "sealed_door": 2.0,
        }
        for adj in airflow.get("adjacency", []):
            from_room = adj["from"]
            to_room = adj["to"]
            adj_type = adj.get("type", "passageway")
            rate = passive_rates.get(adj_type, 10.0)
            for src, dst in ((from_room, to_room), (to_room, from_room)):
                self.airflow_paths.append(ContamAirflowPath(
                    path_id=f"adj_{src}_{dst}",
                    from_zone=src,
                    to_zone=dst,
                    flow_rate_m3h=rate,
                    path_type=f"adjacency_{adj_type}",
                    is_hvac_ducted=False,
                ))

    def _ambient_exchange_rate(self, record: dict[str, Any]) -> float:
        """Native exchange rate of one opening: record first, then the axis."""
        declared = record.get("exchange_m3h")
        if declared is not None:
            return float(declared)
        opening_type = record["type"]
        if opening_type not in self.ambient_exchange_m3h:
            raise ValueError(
                f"{AMBIENT_OPENINGS_KEY} entry for {record['zone']!r} declares "
                f"no exchange_m3h and hvac.ambient_exchange_m3h has no rate "
                f"for type {opening_type!r}"
            )
        return float(self.ambient_exchange_m3h[opening_type])

    def _build_ambient_opening_paths(self, airflow: dict[str, Any]) -> None:
        """One exchange sink per ``ambient_openings`` record.

        The native operator is fixed-flow and linear with no ambient
        concentration state, so two-way exchange at rate Q with ambient air
        at zero concentration is ``-(Q/V) * C`` on the zone and nothing
        else — exactly a sink path at flow Q.  ``exchange=True`` records
        that Q of ambient air also enters, so the path is not net
        extraction.  The equivalence holds only while ambient is clean.
        """
        for index, record in enumerate(ambient_opening_records(airflow)):
            zone = record["zone"]
            if zone not in self.zone_nodes or is_plenum_zone(zone):
                raise ValueError(
                    f"{AMBIENT_OPENINGS_KEY} zone {zone!r} is not a room in "
                    "the spatial layout"
                )
            opening_type = record["type"]
            self.airflow_paths.append(ContamAirflowPath(
                path_id=f"ambopen_{index}_{zone}_{opening_type}",
                from_zone=zone,
                to_zone=AMBIENT_ZONE_ID,
                flow_rate_m3h=self._ambient_exchange_rate(record),
                path_type=f"{PATH_TYPE_AMBIENT_EXCHANGE_PREFIX}{opening_type}",
                is_hvac_ducted=False,
                filtered=False,
                sink=True,
                exchange=True,
            ))

    def _build_airflow_paths(self, airflow: dict[str, Any]) -> None:
        """Build airflow paths from air_flow_paths.json.

        Creates paths from four sources:
        1. Intra-zone HVAC recirculation (within each HVAC zone)
        2. Cross-zone links (between HVAC zones)
        3. Room adjacency (passive exchange through doors/hatches)
        4. Ambient openings (two-way exchange with clean ambient air)
        """
        self._build_hvac_recirculation_paths(airflow)
        self._build_cross_zone_paths(airflow)
        self._build_adjacency_paths(airflow)
        self._build_ambient_opening_paths(airflow)
        self._ensure_unique_path_ids()

    @staticmethod
    def _path_id_with_suffix(base: str, count: int) -> str:
        return f"{base}_dup{count}"

    def _ensure_unique_path_ids(self) -> None:
        """Make diagnostic path ids unique without changing any path flow.

        Several builders can legitimately emit more than one path with the
        same id (overlapping bidirectional cross-zone groups, repeated
        adjacency records, repeated HVAC rooms). The transport operator keys
        on zones, not path ids, so only the later duplicates are renamed.
        """
        used: set[str] = set()
        counts: dict[str, int] = {}
        for path in self.airflow_paths:
            base = path.path_id
            if base not in used:
                used.add(base)
                counts[base] = 1
                continue
            count = counts.get(base, 1) + 1
            candidate = self._path_id_with_suffix(base, count)
            while candidate in used:
                count += 1
                candidate = self._path_id_with_suffix(base, count)
            counts[base] = count
            path.path_id = candidate
            used.add(candidate)

    def _get_zone_rooms(
        self, zone_id: str, airflow: dict[str, Any],
    ) -> list[str]:
        """Resolve a cross-zone-link endpoint to rooms.

        An endpoint names either an HVAC group (expanded to its declared
        rooms) or a bare room id, matching the export lane where a
        ContamX zone *is* a room. An endpoint that is neither raises —
        silently dropping the link was the CONTAM-XZONE-01 defect
        class (~45 links on 10 hulls).
        """
        for hz in airflow.get("hvac_zones", []):
            if hz["id"] == zone_id:
                return [r for r in hz.get("rooms", []) if r in self.zone_nodes]
        if zone_id in self.zone_nodes:
            return [zone_id]
        raise ValueError(
            f"cross_zone_links endpoint {zone_id!r} is neither an HVAC "
            "zone id nor a room in the spatial layout"
        )

    def _accumulate_path_rates(
        self,
        path: ContamAirflowPath,
        concentrations: dict[str, float],
        source_rate: dict[str, float],
        outflow_rate: dict[str, float],
    ) -> None:
        """Add one non-star path into aggregate source and removal rates."""
        src = path.from_zone
        dst = path.to_zone
        if src not in concentrations:
            return
        if not path.sink and dst not in source_rate:
            return

        q = path.flow_rate_m3h
        if not path.sink:
            c_src = concentrations.get(src, 0.0)
            arriving = q * c_src
            if path.filtered:
                arriving *= (1.0 - self.filter_efficiency)
            source_rate[dst] += arriving

        node = self.zone_nodes.get(src)
        if node is not None and node.volume_m3 > 0:
            outflow_rate[src] = outflow_rate.get(src, 0.0) + q / node.volume_m3

    def _accumulate_ahs_star_rates(
        self,
        concentrations: dict[str, float],
        source_rate: dict[str, float],
        outflow_rate: dict[str, float],
    ) -> None:
        """Fold AHU star return/supply into zone source and removal rates.

        Plenum concentration is the flow-weighted mix of return rooms at
        epoch-start concentrations (semi-implicit; same freeze as Contam)::

            C_mix = Σ(Q_ret,i · C_i) / Σ(Q_ret,i)
            k_i  += Q_ret,i / V_i
            S_j  += Q_sup,j · C_mix · (1 − η)
        """
        returns_by_plenum, supplies_by_plenum = self._ahs_star_paths_by_plenum()

        for plenum_id, returns in returns_by_plenum.items():
            self._fold_ahs_plenum(
                returns,
                supplies_by_plenum.get(plenum_id, []),
                concentrations,
                source_rate,
                outflow_rate,
            )

    def _ahs_star_paths_by_plenum(
        self,
    ) -> tuple[
        dict[str, list[ContamAirflowPath]],
        dict[str, list[ContamAirflowPath]],
    ]:
        """Group HVAC return paths by plenum and supply paths by plenum."""
        returns_by_plenum: dict[str, list[ContamAirflowPath]] = {}
        supplies_by_plenum: dict[str, list[ContamAirflowPath]] = {}
        for path in self.airflow_paths:
            if path.path_type == PATH_TYPE_HVAC_RETURN:
                returns_by_plenum.setdefault(path.to_zone, []).append(path)
            elif path.path_type == PATH_TYPE_HVAC_SUPPLY:
                supplies_by_plenum.setdefault(path.from_zone, []).append(path)
        return returns_by_plenum, supplies_by_plenum

    def _fold_ahs_plenum(
        self,
        returns: list[ContamAirflowPath],
        supplies: list[ContamAirflowPath],
        concentrations: dict[str, float],
        source_rate: dict[str, float],
        outflow_rate: dict[str, float],
    ) -> None:
        """Fold one plenum's return mix and supply distribution into rates."""
        sum_q_ret = sum(p.flow_rate_m3h for p in returns)
        if sum_q_ret <= 0:
            return

        weighted = 0.0
        for path in returns:
            src = path.from_zone
            weighted += path.flow_rate_m3h * concentrations.get(src, 0.0)
            node = self.zone_nodes.get(src)
            if node is not None and node.volume_m3 > 0:
                outflow_rate[src] = (
                    outflow_rate.get(src, 0.0)
                    + path.flow_rate_m3h / node.volume_m3
                )
        c_mix = weighted / sum_q_ret

        for path in supplies:
            dst = path.to_zone
            if dst not in source_rate:
                continue
            arriving = path.flow_rate_m3h * c_mix
            if path.filtered:
                arriving *= (1.0 - self.filter_efficiency)
            source_rate[dst] += arriving

    def _probe_path_rates(
        self,
        source_zone: str,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Probe the existing rate code with unit mass in one real zone."""
        working = dict.fromkeys(self.zone_nodes, 0.0)
        working[source_zone] = 1.0
        concentrations: dict[str, float] = {}
        for zone_id, mass in working.items():
            node = self.zone_nodes.get(zone_id)
            concentrations[zone_id] = (
                node.concentration(mass) if node is not None else 0.0
            )

        source_rate = dict.fromkeys(self._real_zone_ids, 0.0)
        outflow_rate = dict.fromkeys(self._real_zone_ids, 0.0)
        for path in self.airflow_paths:
            if path.path_type in (PATH_TYPE_HVAC_RETURN, PATH_TYPE_HVAC_SUPPLY):
                continue
            self._accumulate_path_rates(
                path, concentrations, source_rate, outflow_rate,
            )
        self._accumulate_ahs_star_rates(
            concentrations, source_rate, outflow_rate,
        )
        source_rate[source_zone] -= outflow_rate[source_zone]
        return source_rate, outflow_rate

    def zone_specific_outflow_rate(self, zone_id: str) -> float:
        """Gross specific outflow rate k [1/h] leaving one real zone.

        The same rate the transport operator already carries on its diagonal,
        read from the declared paths rather than restated, so a caller that
        partitions a zone's air holds it for exactly the step the operator
        used.
        """
        cached = self._outflow_rate_cache.get(zone_id)
        if cached is not None:
            return cached
        if zone_id not in self._real_zone_ids:
            rate = 0.0
        else:
            rate = float(self._probe_path_rates(zone_id)[1].get(zone_id, 0.0))
        self._outflow_rate_cache[zone_id] = rate
        return rate

    def _build_decay_free_operator(self) -> np.ndarray:
        """Build dM/dt = A₀M by probing each real-zone basis vector."""
        operator = np.zeros(
            (len(self._real_zone_ids), len(self._real_zone_ids)),
            dtype=float,
        )
        for column, source_zone in enumerate(self._real_zone_ids):
            source_rate, _ = self._probe_path_rates(source_zone)
            for row, destination_zone in enumerate(self._real_zone_ids):
                operator[row, column] = source_rate[destination_zone]
        return operator

    def _get_propagator(
        self,
        natural_decay_rate: float,
        dt: float,
    ) -> np.ndarray:
        """Return and cache the epoch propagator for a decay rate and step."""
        if self._decay_free_operator is None:
            self._decay_free_operator = self._build_decay_free_operator()
        key = (natural_decay_rate, dt)
        propagator = self._propagator_cache.get(key)
        if propagator is None:
            operator = self._decay_free_operator.copy()
            operator[np.diag_indices_from(operator)] -= natural_decay_rate
            propagator = _matrix_exponential(operator * dt)
            self._propagator_cache[key] = propagator
        return propagator

    def transport_step(
        self,
        zone_pathogen_mass: dict[str, float],
        *,
        natural_decay_rate: float | None = None,
    ) -> dict[str, float]:
        """Execute one epoch of exact linear CONTAM mass transport.

        The declared flow network is linear and time-invariant, so its
        decay-free operator is probed once from the existing path-rate code
        and each epoch applies ``expm((A₀ − λI) · Δt)``. This avoids the
        measured source-freeze asymmetry of the former semi-implicit scheme:
        on the real ship, 1000 units in Bridge (k=7/h, Δt=1 h) created about
        3.4× total mass on the first epoch because the donor's exponential
        sink was paired with epoch-start receiver sources.

        Parameters
        ----------
        zone_pathogen_mass : dict
            Current pathogen mass per zone {zone_id: mass}.
        natural_decay_rate : float, optional
            Override the engine decay rate for this transport step. Per-
            pathogen pools are already aged by their declared airborne
            half-life, so transporting them must not apply generic decay
            a second time.

        Returns
        -------
        dict
            Updated pathogen mass per real zone after transport and decay.
            Virtual ``_plenum_*`` keys are never returned; a zone the airflow
            network does not model passes through untouched rather than
            losing its mass to a silent sink.
        """
        dt = self.clock.hours_per_epoch
        decay_rate = (
            self.natural_decay_rate
            if natural_decay_rate is None
            else natural_decay_rate
        )
        input_vector = np.array(
            [
                zone_pathogen_mass.get(zone_id, 0.0)
                for zone_id in self._real_zone_ids
            ],
            dtype=float,
        )
        output_vector = self._get_propagator(decay_rate, dt) @ input_vector
        result = {
            zone_id: max(0.0, float(mass))
            for zone_id, mass in zip(self._real_zone_ids, output_vector)
        }
        for zone_id, mass in zone_pathogen_mass.items():
            if zone_id not in result and not is_plenum_zone(zone_id):
                result[zone_id] = mass
        return result

    def get_transport_summary(
        self,
        zone_pathogen_mass: dict[str, float],
    ) -> dict[str, Any]:
        """Return a diagnostic summary of the current transport state."""
        concentrations = {}
        for zone_id, mass in zone_pathogen_mass.items():
            if is_plenum_zone(zone_id):
                continue
            node = self.zone_nodes.get(zone_id)
            if node is not None:
                concentrations[zone_id] = {
                    "mass": float(mass),
                    "concentration_per_m3": float(node.concentration(mass)),
                    "volume_m3": node.volume_m3,
                }

        total_hvac_paths = sum(
            1 for p in self.airflow_paths if p.is_hvac_ducted
        )
        total_passive_paths = sum(
            1 for p in self.airflow_paths if not p.is_hvac_ducted
        )
        n_returns = sum(
            1 for p in self.airflow_paths
            if p.path_type == PATH_TYPE_HVAC_RETURN
        )
        n_supplies = sum(
            1 for p in self.airflow_paths
            if p.path_type == PATH_TYPE_HVAC_SUPPLY
        )

        return {
            "filter_efficiency": self.filter_efficiency,
            "natural_decay_rate": self.natural_decay_rate,
            "total_hvac_paths": total_hvac_paths,
            "total_passive_paths": total_passive_paths,
            "hvac_return_paths": n_returns,
            "hvac_supply_paths": n_supplies,
            "zone_concentrations": concentrations,
        }


def load_air_flow_paths(repo_root: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Load air_flow_paths.json from the configured path."""
    graph_cfg = cfg.get("ship_graph", {})
    rel_path = graph_cfg.get(
        "air_flow_paths", asset_defaults.DEFAULT_AIR_FLOW_PATHS,
    )
    full_path = resolve_repo_path(repo_root, rel_path)
    if not os.path.isfile(full_path):
        return {}
    return load_validated_json(full_path, "air_flow_paths.schema.json", allowed_roots=(repo_root,))


def load_spatial_layout(repo_root: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Load spatial_layout.json from the configured path."""
    graph_cfg = cfg.get("ship_graph", {})
    rel_path = graph_cfg.get(
        "spatial_layout", asset_defaults.DEFAULT_SPATIAL_LAYOUT,
    )
    full_path = resolve_repo_path(repo_root, rel_path)
    if not os.path.isfile(full_path):
        return {}
    return load_validated_json(full_path, "spatial_layout.schema.json", allowed_roots=(repo_root,))


def _build_native_engine(
    spatial: dict[str, Any],
    airflow: dict[str, Any],
    hvac_cfg: dict[str, Any],
    clock: SimClock | None = None,
    outdoor_air_fraction_override: float | None = None,
) -> ContamTransportEngine:
    return ContamTransportEngine(
        spatial_layout=spatial,
        air_flow_paths=airflow,
        filter_efficiency=require_filter_efficiency(hvac_cfg),
        natural_decay_rate=hvac_cfg.get("natural_decay_rate", 0.10),
        outdoor_air_fraction_override=outdoor_air_fraction_override,
        duty0_terminal_mode=parse_duty0_terminal_mode(hvac_cfg),
        passive_link_mode=parse_passive_link_mode(hvac_cfg),
        clock=clock,
        ambient_exchange_m3h=parse_ambient_exchange_axis(hvac_cfg),
    )


def build_transport_engine(
    repo_root: str,
    cfg: dict[str, Any],
    *,
    clock: SimClock | None = None,
    outdoor_air_fraction_override: float | None = None,
) -> ContamTransportEngine | None:
    """Build a CONTAM transport engine from config and layout files.

    The engine is selected by ``hvac.transport_engine``:

    - ``"native"`` (default): the pure-Python ``ContamTransportEngine``.
    - ``"contamx"``: require the real ContamX solver; fall back to native
      with a warning if it is unavailable.
    - ``"auto"``: use ContamX when a binary/valid project is available,
      otherwise silently fall back to native.

    Returns ``None`` if the platform layout files are not found.
    """
    spatial = load_spatial_layout(repo_root, cfg)
    airflow = load_air_flow_paths(repo_root, cfg)
    if not spatial or not airflow:
        return None

    hvac_cfg = cfg.get("hvac", {})
    effective_oa_override = (
        parse_outdoor_air_fraction_override(hvac_cfg)
        if outdoor_air_fraction_override is None
        else outdoor_air_fraction_override
    )
    # Native path: apply hvac.oa_fraction to the in-memory airflow dict passed
    # to _build_native_engine. ContamX reloads airflow from disk inside
    # build_contamx_engine and re-applies the same override there.
    if "oa_fraction" in hvac_cfg:
        airflow = {**airflow, "oa_fraction": float(hvac_cfg["oa_fraction"])}

    selection = str(hvac_cfg.get("transport_engine", "native")).lower()

    if selection in ("contamx", "auto"):
        # Imported lazily so the native path never depends on the ContamX seam.
        from engines.contamx_runner import ContamXUnavailable
        from engines.contamx_transport import build_contamx_engine
        try:
            return build_contamx_engine(
                repo_root,
                cfg,
                clock=clock,
                outdoor_air_fraction_override=effective_oa_override,
            )
        except ContamXUnavailable as exc:
            if selection == "contamx":
                print(
                    f"  [hvac] ContamX requested but unavailable "
                    f"({exc}); using native transport engine."
                )
            # "auto" falls back silently.

    return _build_native_engine(
        spatial,
        airflow,
        hvac_cfg,
        clock=clock,
        outdoor_air_fraction_override=effective_oa_override,
    )
