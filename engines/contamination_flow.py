"""Continuous within-epoch hand-mediated contamination flow.

The discrete pathway deposits hands to surfaces/food and then picks up once
per epoch, which makes the answer depend on the arbitrary epoch boundary.
This module integrates the same pooled mass exchange in continuous time: hand
mass moves to surface and food pools, surface mass moves back to hands, food
is eaten, and hand-to-mouth contact removes dose continuously. It is a
staged-aggregate solver: it reuses the engine's contact/transfer kernels as
constant per-epoch rates and integrates the resulting linear flow, rather
than introducing new epidemiological constants.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Hashable

import numpy as np


@dataclass
class FlowResult:
    """Endpoint masses and cumulative dose fluxes for one pathogen epoch."""

    hand: dict[Hashable, float] = field(default_factory=dict)
    surface: dict[str, float] = field(default_factory=dict)
    food: dict[str, float] = field(default_factory=dict)
    mouth_dose: dict[Hashable, float] = field(default_factory=dict)
    food_dose: dict[Hashable, float] = field(default_factory=dict)
    pickup_mass: dict[Hashable, float] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class HandFlowRates:
    """Per-hour exchange and removal coefficients for an epoch."""

    surface_deposit: dict[tuple[Hashable, str], float]
    surface_pickup: dict[tuple[Hashable, str], float]
    food_deposit: dict[tuple[Hashable, str], float]
    mouth_rate: dict[Hashable, float]
    food_growth_rate: dict[str, float]
    food_removal_rate: dict[str, float]
    food_dose_rate: dict[tuple[Hashable, str], float]
    food_dose_denominator: dict[str, float]
    surface_removal_rate: dict[str, float] = field(default_factory=dict)

    @classmethod
    def resolve(cls, rates: HandFlowRates | None, fields: dict[str, Any]) -> HandFlowRates:
        """Accept the existing individual keywords or one rates object."""
        if rates is None:
            return cls(**fields)
        if fields:
            raise TypeError("Pass either rates or individual rate fields")
        return rates


@dataclass(frozen=True)
class _SparseFlowOperator:
    """Pure-NumPy COO sparse linear operator for compartmental flow ODEs."""

    rows: np.ndarray
    cols: np.ndarray
    vals: np.ndarray
    size: int
    max_diag_rate: float

    def matvec(self, y: np.ndarray) -> np.ndarray:
        if self.vals.size == 0:
            return np.zeros_like(y)
        return np.bincount(
            self.rows, weights=self.vals * y[self.cols], minlength=self.size,
        )


def _indexed_edges(
    rates: dict[tuple[Hashable, str], float],
    agent_index: dict[Hashable, int],
    location_index: dict[str, int],
) -> Iterator[tuple[int, int, float]]:
    for (agent, location), rate in rates.items():
        if rate <= 0.0 or agent not in agent_index or location not in location_index:
            continue
        yield agent_index[agent], location_index[location], float(rate)


def _load_masses(
    state: np.ndarray, offset: int, index: dict, initial: dict,
) -> None:
    for key, value in initial.items():
        if key in index:
            v = float(value)
            if v > 0.0:
                state[offset + index[key]] = v


def _csc_adjacency(operator: _SparseFlowOperator) -> tuple[np.ndarray, np.ndarray]:
    """Pure-NumPy column-compressed outgoing-edge adjacency for graph reachability."""
    order = np.argsort(operator.cols, kind="mergesort")
    sorted_cols = operator.cols[order]
    sorted_rows = operator.rows[order]
    indptr = np.zeros(operator.size + 1, dtype=np.intp)
    np.cumsum(np.bincount(sorted_cols, minlength=operator.size), out=indptr[1:])
    return indptr, sorted_rows


def _reachable_support(
    y: np.ndarray, operator: _SparseFlowOperator,
) -> np.ndarray:
    """Nodes reachable via directed flow edges from positive initial mass."""
    seeds = np.flatnonzero(y > 0.0)
    if seeds.size == 0 or operator.vals.size == 0:
        return seeds
    indptr, indices = _csc_adjacency(operator)
    visited = np.zeros(operator.size, dtype=bool)
    visited[seeds] = True
    stack = seeds.tolist()
    while stack:
        col = stack.pop()
        for idx in range(indptr[col], indptr[col + 1]):
            row = int(indices[idx])
            if not visited[row]:
                visited[row] = True
                stack.append(row)
    return np.flatnonzero(visited)


def _restrict_operator(
    operator: _SparseFlowOperator, support: np.ndarray,
) -> _SparseFlowOperator:
    """Restrict a sparse COO operator onto the sorted reachable support."""
    inv = np.full(operator.size, -1, dtype=np.intp)
    inv[support] = np.arange(support.size, dtype=np.intp)
    sub_rows = inv[operator.rows]
    sub_cols = inv[operator.cols]
    mask = (sub_rows >= 0) & (sub_cols >= 0)
    return _SparseFlowOperator(
        rows=sub_rows[mask],
        cols=sub_cols[mask],
        vals=operator.vals[mask],
        size=int(support.size),
        max_diag_rate=operator.max_diag_rate,
    )


def _integrate_linear_rk4(
    y: np.ndarray, hours: float, steps: int, operator: _SparseFlowOperator,
) -> np.ndarray:
    """Integrate dy/dt = operator @ y over ``hours`` with stiffness-safe RK4.

    Explicit RK4 is stable for ``|lambda * dt| <= 2.785``; for this Metzler
    compartmental operator, Gershgorin bounds the spectral radius by
    ``2 * max_diag_rate``. When crowded rooms drive small-fixture pickup rates
    above the fixed-step ceiling, refine ``n_steps`` so
    ``max_diag_rate * dt <= 0.5``, keeping explicit RK4 unconditionally stable,
    non-oscillatory, and mass-conserving without external solver dependencies.
    Integrating only the directed subgraph reachable from positive initial
    masses is mathematically identical to integrating the full state vector
    because unreachable zero compartments remain identically zero.
    """
    if operator.vals.size == 0 or hours <= 0.0:
        return y
    n_steps = max(1, int(steps))
    max_rate = operator.max_diag_rate
    if max_rate > 0.0:
        required = int(math.ceil(max_rate * float(hours) / 0.5))
        if required > n_steps:
            n_steps = required
    support = _reachable_support(y, operator)
    if support.size == 0:
        return y
    sub_op = _restrict_operator(operator, support)
    y_sub = y[support].copy()
    dt = float(hours) / n_steps
    half_dt = 0.5 * dt
    sixth_dt = dt / 6.0
    matvec = sub_op.matvec
    for _ in range(n_steps):
        k1 = matvec(y_sub)
        k2 = matvec(y_sub + half_dt * k1)
        k3 = matvec(y_sub + half_dt * k2)
        k4 = matvec(y_sub + dt * k3)
        y_sub = y_sub + sixth_dt * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        np.maximum(y_sub, 0.0, out=y_sub)
    out = np.zeros_like(y)
    out[support] = y_sub
    return out


def _build_flow_operator(
    *,
    agents: list[Hashable],
    units: list[str],
    zones: list[str],
    agent_index: dict[Hashable, int],
    unit_index: dict[str, int],
    zone_index: dict[str, int],
    rates: HandFlowRates,
) -> _SparseFlowOperator:
    """Assemble the pure-NumPy sparse linear flow operator."""
    a_count = len(agents)
    u_count = len(units)
    z_count = len(zones)
    mass_count = a_count + u_count + z_count
    mouth_offset = mass_count
    food_offset = mass_count + a_count
    pickup_offset = mass_count + 2 * a_count
    n = mass_count + 3 * a_count

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []

    deposit_out = np.zeros(a_count, dtype=np.float64)
    pickup_out = np.zeros(u_count, dtype=np.float64)
    food_dep_out = np.zeros(a_count, dtype=np.float64)

    for i, u, rate in _indexed_edges(rates.surface_deposit, agent_index, unit_index):
        rows.append(a_count + u)
        cols.append(i)
        vals.append(rate)
        deposit_out[i] += rate

    for i, u, rate in _indexed_edges(rates.surface_pickup, agent_index, unit_index):
        u_col = a_count + u
        rows.append(i)
        cols.append(u_col)
        vals.append(rate)
        rows.append(pickup_offset + i)
        cols.append(u_col)
        vals.append(rate)
        pickup_out[u] += rate

    for i, z, rate in _indexed_edges(rates.food_deposit, agent_index, zone_index):
        rows.append(a_count + u_count + z)
        cols.append(i)
        vals.append(rate)
        food_dep_out[i] += rate

    dose_denom = [
        max(1.0, float(rates.food_dose_denominator.get(zone, 1.0))) for zone in zones
    ]
    for i, z, coeff in _indexed_edges(rates.food_dose_rate, agent_index, zone_index):
        rows.append(food_offset + i)
        cols.append(a_count + u_count + z)
        vals.append(coeff / dose_denom[z])

    max_diag = _append_diagonal_terms(
        rows=rows,
        cols=cols,
        vals=vals,
        agents=agents,
        units=units,
        zones=zones,
        rates=rates,
        deposit_out=deposit_out,
        food_dep_out=food_dep_out,
        pickup_out=pickup_out,
        u_count=u_count,
        mouth_offset=mouth_offset,
    )
    return _SparseFlowOperator(
        rows=np.asarray(rows, dtype=np.intp),
        cols=np.asarray(cols, dtype=np.intp),
        vals=np.asarray(vals, dtype=np.float64),
        size=n,
        max_diag_rate=max_diag,
    )


def _append_agent_diagonal_terms(
    rows: list[int],
    cols: list[int],
    vals: list[float],
    agents: list[Hashable],
    rates: HandFlowRates,
    deposit_out: np.ndarray,
    food_dep_out: np.ndarray,
    mouth_offset: int,
) -> float:
    max_diag = 0.0
    for i, agent in enumerate(agents):
        mouth_r = max(0.0, float(rates.mouth_rate.get(agent, 0.0)))
        out_r = mouth_r + float(deposit_out[i]) + float(food_dep_out[i])
        if out_r > 0.0:
            rows.append(i)
            cols.append(i)
            vals.append(-out_r)
            max_diag = max(max_diag, out_r)
        if mouth_r > 0.0:
            rows.append(mouth_offset + i)
            cols.append(i)
            vals.append(mouth_r)
    return max_diag


def _append_surface_food_diagonal_terms(
    rows: list[int],
    cols: list[int],
    vals: list[float],
    units: list[str],
    zones: list[str],
    rates: HandFlowRates,
    pickup_out: np.ndarray,
    a_count: int,
    u_count: int,
) -> float:
    max_diag = 0.0
    surf_rem = rates.surface_removal_rate
    for u in range(u_count):
        p_out = float(pickup_out[u]) + max(0.0, float(surf_rem.get(units[u], 0.0)))
        if p_out > 0.0:
            idx = a_count + u
            rows.append(idx)
            cols.append(idx)
            vals.append(-p_out)
            max_diag = max(max_diag, p_out)
    for z, zone in enumerate(zones):
        net = float(rates.food_growth_rate.get(zone, 0.0)) - max(
            0.0, float(rates.food_removal_rate.get(zone, 0.0)),
        )
        abs_net = abs(net)
        if abs_net > 0.0:
            idx = a_count + u_count + z
            rows.append(idx)
            cols.append(idx)
            vals.append(net)
            max_diag = max(max_diag, abs_net)
    return max_diag


def _append_diagonal_terms(
    *,
    rows: list[int],
    cols: list[int],
    vals: list[float],
    agents: list[Hashable],
    units: list[str],
    zones: list[str],
    rates: HandFlowRates,
    deposit_out: np.ndarray,
    food_dep_out: np.ndarray,
    pickup_out: np.ndarray,
    u_count: int,
    mouth_offset: int,
) -> float:
    agent_max = _append_agent_diagonal_terms(
        rows, cols, vals, agents, rates, deposit_out, food_dep_out, mouth_offset,
    )
    pool_max = _append_surface_food_diagonal_terms(
        rows, cols, vals, units, zones, rates, pickup_out, len(agents), u_count,
    )
    return max(agent_max, pool_max)


def _empty_result(
    agents: list[Hashable], units: list[str], zones: list[str],
) -> FlowResult:
    return FlowResult(
        hand=dict.fromkeys(agents, 0.0),
        surface=dict.fromkeys(units, 0.0),
        food=dict.fromkeys(zones, 0.0),
        mouth_dose=dict.fromkeys(agents, 0.0),
        food_dose=dict.fromkeys(agents, 0.0),
        pickup_mass=dict.fromkeys(agents, 0.0),
    )


def integrate_hand_flow(
    *,
    hours: float,
    agent_ids: list[Hashable],
    surface_units: list[str],
    food_zones: list[str],
    hand0: dict[Hashable, float],
    surface0: dict[str, float],
    food0: dict[str, float],
    steps: int = 24,
    rates: HandFlowRates | None = None,
    **rate_fields: Any,
) -> FlowResult:
    """Integrate hand/surface/food mass exchange over ``hours``.

    Rates are per hour. ``surface_pickup`` is a fraction of the surface pool
    transferred to one hand per hour; ``surface_deposit``/``food_deposit`` are
    fractions of one hand transferred per hour. ``food_removal_rate`` is the
    fraction of a food pool eaten per hour and ``food_dose_rate`` carries the
    susceptible-diner share (already divided by occupants) for each diner.
    """
    rates = HandFlowRates.resolve(rates, rate_fields)
    agents = list(agent_ids)
    units = list(surface_units)
    zones = list(food_zones)
    a_count = len(agents)
    u_count = len(units)
    z_count = len(zones)
    agent_index = {agent: i for i, agent in enumerate(agents)}
    unit_index = {unit: i for i, unit in enumerate(units)}
    zone_index = {zone: i for i, zone in enumerate(zones)}

    mass_count = a_count + u_count + z_count
    mouth_offset = mass_count
    food_offset = mass_count + a_count
    pickup_offset = mass_count + 2 * a_count
    n = mass_count + 3 * a_count

    y = np.zeros(n, dtype=np.float64)
    _load_masses(y, 0, agent_index, hand0)
    _load_masses(y, a_count, unit_index, surface0)
    _load_masses(y, a_count + u_count, zone_index, food0)

    if not np.any(y):
        return _empty_result(agents, units, zones)

    operator = _build_flow_operator(
        agents=agents,
        units=units,
        zones=zones,
        agent_index=agent_index,
        unit_index=unit_index,
        zone_index=zone_index,
        rates=rates,
    )
    y = _integrate_linear_rk4(y, hours, steps, operator)

    hand = {agent: float(y[i]) for agent, i in agent_index.items()}
    surface = {unit: float(y[a_count + u]) for u, unit in enumerate(units)}
    food = {zone: float(y[a_count + u_count + z]) for z, zone in enumerate(zones)}
    mouth_dose = {agent: float(y[mouth_offset + i]) for agent, i in agent_index.items()}
    food_dose = {agent: float(y[food_offset + i]) for agent, i in agent_index.items()}
    pickup_mass = {agent: float(y[pickup_offset + i]) for agent, i in agent_index.items()}
    return FlowResult(
        hand, surface, food, mouth_dose, food_dose, pickup_mass,
    )
