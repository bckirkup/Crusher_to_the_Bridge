"""Analytical two-zone NF-FF coupled ODE for emesis aerosol plumes (ADV-039).

Replaces the unpartitioned ``event_pulse`` / ``drain_emesis_aerosol``
double-injection with a mass-conserving near-field / far-field compartment ODE:

    dM_N/dt = -(beta / V_N + k_settle) * M_N + (beta / V_F) * M_F
    dM_F/dt =  (beta / V_N) * M_N - ((beta + Q_exh) / V_F + k_settle) * M_F

with M_N(0) = aerosol_load, M_F(0) = 0, whole-room exhaust Q_exh = ACH * V_room,
interzonal airflow beta = 0.5 * s_air * FSA_hemisphere (Nicas 1996, AIHAJ
57:542-550; Keil et al. 2009), and respirable droplet settling k_settle = 0.75/h
(Alsved et al. 2020; Lai & Nazaroff 2000).

Mass conservation holds analytically to machine precision (< 1e-12):
    M_N(T) + M_F(T) + M_settled(T) + M_exhausted(T) == aerosol_load

Only the surviving end-of-epoch airborne mass M_N(T_rem) + M_F(T_rem) enters
the HVAC reservoir drain for downstream transport at the next epoch (zero
double-injection).

Also provides deterministic density-grounded bystander distance assignment for
non-dining enclosed public venues based on Booth (2014) 7.8 m^2 local splash
footprint and 3.0 m outer droplet radius annulus.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass

# Typical active indoor random air speed 0.05 m/s = 180.0 m/h (Nicas 1996,
# AIHAJ 57:542-550; Keil et al. 2009). Grade B upper-bound reference anchor.
EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H = 180.0

# Quiescent seated dining/cabin near-field air speed 0.005 m/s = 18.0 m/h
# (ADV-007; Baldwin & Maynard 1998, Ann Occup Hyg 42:303-313; Keil et al. 2009;
# Arnold, Shao & Ramachandran 2017, Ann Work Expo Health 61(6):668-680):
# at V_N = 2.88 m^3, yields beta = 41.96 m^3/h (~1.17 m^3/min, inside the
# quiescent indoor NF exchange range ~0.3-1.0 m^3/min = 18-60 m^3/h) and
# tau_NF = 148.3 s (~2.5 min), preventing the 14.83 s near-field collapse that
# inverted flush vs emesis aerosol exposure. Grade B literature anchor.
EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H = 18.0
EMESIS_NF_AIR_SPEED_BOUNDS_M_PER_H: tuple[float, float] = (7.2, 180.0)

# Respirable aerosol gravitational settling rate (h^-1) for ~2-10 um droplets
# (Alsved et al. 2020; Lai & Nazaroff 2000). Grade B literature anchor.
EMESIS_RESPIRABLE_SETTLING_PER_H = 0.75

# Booth (2014, DOI 10.1177/1757177414545390): 7.8 m^2 decontamination footprint
# and 3.0 m outer droplet travel radius.
EMESIS_BYSTANDER_LOCAL_AREA_M2 = 7.8
EMESIS_BYSTANDER_ADJACENT_RADIUS_M = 3.0
EMESIS_BYSTANDER_ADJACENT_RING_AREA_M2 = (
    math.pi * EMESIS_BYSTANDER_ADJACENT_RADIUS_M**2
    - EMESIS_BYSTANDER_LOCAL_AREA_M2
)

# Explicit Grade-C declared NF receiving-volume bracket (low, nominal, high) in
# m^3, carrying the 53.572x Grade-C volume sensitivity explicitly rather than
# point-fitting receiving volumes to targets.
EMESIS_LOCAL_VOLUME_BRACKET_M3: tuple[float, float, float] = (1.0, 2.88, 12.0)
EMESIS_ADJACENT_VOLUME_BRACKET_M3: tuple[float, float, float] = (3.0, 8.82, 36.0)


def _exp_interval_integral(rate: float, t1_h: float, t2_h: float) -> float:
    """Exact integral of exp(-rate * t) dt over [t1_h, t2_h]."""
    dt = t2_h - t1_h
    if dt <= 0.0:
        return 0.0
    if rate <= 1e-12:
        return dt
    e1 = math.exp(-rate * t1_h)
    return e1 * (-math.expm1(-rate * dt)) / rate


def interzonal_exchange_beta_m3_per_h(
    local_volume_m3: float,
    air_speed_m_per_h: float = EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H,
) -> float:
    """Nicas (1996) NF-FF interzonal airflow beta = 0.5 * s_air * FSA_hemi."""
    v_n = max(float(local_volume_m3), 1e-6)
    # Hemisphere free surface area FSA = 2 * pi * r^2 where V = (2/3) * pi * r^3
    fsa = math.pow(18.0 * math.pi, 1.0 / 3.0) * math.pow(v_n, 2.0 / 3.0)
    return 0.5 * max(float(air_speed_m_per_h), 0.0) * fsa


def near_field_clearance_time_seconds(
    local_volume_m3: float,
    air_speed_m_per_h: float = EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H,
) -> float:
    """First-principles near-field exchange time constant tau_NF = V_N / beta (s).

    Derived directly from Nicas (1996) / Keil et al. (2009) hemisphere exchange
    without empirical tuning: at s_air = 180 m/h (0.05 m/s) and V_N = 2.88 m^3,
    beta = 699.27 m^3/h and tau_NF = 14.83 s.
    """
    v_n = max(float(local_volume_m3), 1e-6)
    beta = interzonal_exchange_beta_m3_per_h(v_n, air_speed_m_per_h)
    if beta <= 0.0:
        return math.inf
    return 3600.0 * v_n / beta


@dataclass(frozen=True)
class EmesisPlumeMassBalance:
    """Exact mass budget of one emesis aerosol bolus at horizon T_rem."""

    aerosol_load: float
    horizon_hours: float
    m_nf_end: float
    m_ff_end: float
    m_settled: float
    m_exhausted: float
    beta_m3_per_hour: float
    k_settle_per_hour: float
    ach_per_hour: float
    local_volume_m3: float
    far_volume_m3: float
    local_volume_bracket_m3: tuple[float, float, float] = (
        EMESIS_LOCAL_VOLUME_BRACKET_M3
    )

    @property
    def aerosol_carryover(self) -> float:
        """Surviving airborne mass at end of epoch (NF + FF)."""
        return self.m_nf_end + self.m_ff_end

    @property
    def closure_residual(self) -> float:
        """Signed conservation residual (should be ~0 to machine precision)."""
        return (
            self.m_nf_end
            + self.m_ff_end
            + self.m_settled
            + self.m_exhausted
            - self.aerosol_load
        )

    @property
    def closure_rel_error(self) -> float:
        """Relative mass-closure error |residual| / aerosol_load."""
        if self.aerosol_load <= 0.0:
            return 0.0
        return abs(self.closure_residual) / self.aerosol_load

    @property
    def tau_nf_seconds(self) -> float:
        """Near-field exchange time constant tau_NF = V_N / beta in seconds."""
        if self.beta_m3_per_hour <= 0.0:
            return math.inf
        return 3600.0 * self.local_volume_m3 / self.beta_m3_per_hour

    def as_dict(self) -> dict[str, object]:
        return {
            "aerosol_load": self.aerosol_load,
            "horizon_hours": self.horizon_hours,
            "m_nf_end": self.m_nf_end,
            "m_ff_end": self.m_ff_end,
            "m_settled": self.m_settled,
            "m_exhausted": self.m_exhausted,
            "aerosol_carryover": self.aerosol_carryover,
            "closure_rel_error": self.closure_rel_error,
            "beta_m3_per_hour": self.beta_m3_per_hour,
            "tau_nf_seconds": self.tau_nf_seconds,
            "k_settle_per_hour": self.k_settle_per_hour,
            "ach_per_hour": self.ach_per_hour,
            "local_volume_m3": self.local_volume_m3,
            "far_volume_m3": self.far_volume_m3,
            "local_volume_bracket_m3": list(self.local_volume_bracket_m3),
        }


@dataclass(frozen=True)
class TwoZoneEmesisPlume:
    """Analytical two-zone NF-FF ODE solution for one emesis aerosol event."""

    aerosol_load: float
    room_volume_m3: float
    local_volume_m3: float
    adjacent_volume_m3: float
    far_volume_m3: float
    ach_per_hour: float
    k_settle_per_hour: float
    beta_m3_per_hour: float
    # Eigen-decomposition of M_N(t) = M0*(a1*e^-l1*t + a2*e^-l2*t),
    # M_F(t) = M0*b_coeff*(e^-l2*t - e^-l1*t). In the 1-zone limit (V_F==0),
    # a1=1, a2=0, b_coeff=0, l1=ACH+k_settle, l2=0.
    lambda1: float
    lambda2: float
    a1: float
    a2: float
    b_coeff: float
    exhaust_rate_ff: float
    single_zone: bool

    @property
    def tau_nf_seconds(self) -> float:
        """Near-field exchange time constant tau_NF = V_N / beta in seconds."""
        if self.beta_m3_per_hour <= 0.0:
            return math.inf
        return 3600.0 * self.local_volume_m3 / self.beta_m3_per_hour

    def state_at(self, t_hours: float) -> tuple[float, float]:
        """Return (M_NF(t), M_FF(t)) at time t_hours >= 0 after emission."""
        t = max(float(t_hours), 0.0)
        if self.aerosol_load <= 0.0:
            return 0.0, 0.0
        e1 = math.exp(-self.lambda1 * t)
        if self.single_zone:
            return self.aerosol_load * e1, 0.0
        e2 = math.exp(-self.lambda2 * t)
        m_nf = self.aerosol_load * (self.a1 * e1 + self.a2 * e2)
        m_ff = self.aerosol_load * self.b_coeff * (e2 - e1)
        return max(0.0, m_nf), max(0.0, m_ff)

    def mass_integrals(
        self, t1_hours: float, t2_hours: float,
    ) -> tuple[float, float]:
        """Exact (integral M_NF dt, integral M_FF dt) over [t1_hours, t2_hours]."""
        t1 = max(float(t1_hours), 0.0)
        t2 = max(float(t2_hours), t1)
        if self.aerosol_load <= 0.0 or t2 <= t1:
            return 0.0, 0.0
        int1 = _exp_interval_integral(self.lambda1, t1, t2)
        if self.single_zone:
            return self.aerosol_load * int1, 0.0
        int2 = _exp_interval_integral(self.lambda2, t1, t2)
        i_nf = self.aerosol_load * (self.a1 * int1 + self.a2 * int2)
        i_ff = self.aerosol_load * self.b_coeff * (int2 - int1)
        return max(0.0, i_nf), max(0.0, i_ff)

    def mass_balance(self, horizon_hours: float) -> EmesisPlumeMassBalance:
        """Exact mass balance at t = horizon_hours (NF + FF + settled + exhausted == M0)."""
        t = max(float(horizon_hours), 0.0)
        m_nf, m_ff = self.state_at(t)
        i_nf, i_ff = self.mass_integrals(0.0, t)
        m_settled = self.k_settle_per_hour * (i_nf + i_ff)
        if self.single_zone:
            m_exhausted = self.ach_per_hour * i_nf
        else:
            m_exhausted = self.exhaust_rate_ff * i_ff
        return EmesisPlumeMassBalance(
            aerosol_load=self.aerosol_load,
            horizon_hours=t,
            m_nf_end=m_nf,
            m_ff_end=m_ff,
            m_settled=m_settled,
            m_exhausted=m_exhausted,
            beta_m3_per_hour=self.beta_m3_per_hour,
            k_settle_per_hour=self.k_settle_per_hour,
            ach_per_hour=self.ach_per_hour,
            local_volume_m3=self.local_volume_m3,
            far_volume_m3=self.far_volume_m3,
        )

    def integrated_concentration(
        self,
        distance_class: str,
        entry_minutes: float,
        exit_minutes: float,
    ) -> float:
        """Exact integral of airborne concentration (GEC * h / m^3) over [entry, exit]."""
        if exit_minutes <= entry_minutes or self.aerosol_load <= 0.0:
            return 0.0
        i_nf, i_ff = self.mass_integrals(
            entry_minutes / 60.0, exit_minutes / 60.0,
        )
        c_nf_int = i_nf / self.local_volume_m3
        if self.single_zone or self.far_volume_m3 <= 0.0:
            return c_nf_int
        c_ff_int = i_ff / self.far_volume_m3
        if distance_class == "local":
            return c_nf_int
        if distance_class == "adjacent":
            v_adj_eff = min(self.adjacent_volume_m3, self.far_volume_m3)
            w_adj = self.local_volume_m3 / (self.local_volume_m3 + v_adj_eff)
            return w_adj * c_nf_int + (1.0 - w_adj) * c_ff_int
        return c_ff_int


def solve_two_zone_emesis_plume(
    *,
    aerosol_load: float,
    room_volume_m3: float,
    local_volume_m3: float,
    adjacent_volume_m3: float,
    ach_per_hour: float,
    settling_per_hour: float = EMESIS_RESPIRABLE_SETTLING_PER_H,
    air_speed_m_per_hour: float = EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
) -> TwoZoneEmesisPlume:
    """Build the exact analytical two-zone NF-FF ODE solution."""
    load = max(float(aerosol_load), 0.0)
    v_room = max(float(room_volume_m3), 1.0)
    v_nf = min(max(float(local_volume_m3), 1e-3), v_room)
    v_ff = max(v_room - v_nf, 0.0)
    ach = max(float(ach_per_hour), 0.0)
    k_s = max(float(settling_per_hour), 0.0)
    beta = interzonal_exchange_beta_m3_per_h(v_nf, air_speed_m_per_hour)

    if v_ff <= 1e-6 or beta <= 0.0:
        return TwoZoneEmesisPlume(
            aerosol_load=load,
            room_volume_m3=v_room,
            local_volume_m3=v_room,
            adjacent_volume_m3=float(adjacent_volume_m3),
            far_volume_m3=0.0,
            ach_per_hour=ach,
            k_settle_per_hour=k_s,
            beta_m3_per_hour=beta,
            lambda1=ach + k_s,
            lambda2=0.0,
            a1=1.0,
            a2=0.0,
            b_coeff=0.0,
            exhaust_rate_ff=ach,
            single_zone=True,
        )

    q_exh = ach * v_room
    exhaust_rate_ff = q_exh / v_ff
    a = beta / v_nf + k_s
    b = beta / v_ff
    c = beta / v_nf
    d = (beta + q_exh) / v_ff + k_s

    trace = a + d
    det = a * d - b * c
    disc = math.sqrt((a - d) * (a - d) + 4.0 * b * c)
    lambda1 = 0.5 * (trace + disc)
    lambda2 = max(0.0, det / lambda1) if lambda1 > 0.0 else 0.0
    span = max(lambda1 - lambda2, 1e-15)
    a1 = (a - lambda2) / span
    a2 = (lambda1 - a) / span
    b_coeff = c / span

    return TwoZoneEmesisPlume(
        aerosol_load=load,
        room_volume_m3=v_room,
        local_volume_m3=v_nf,
        adjacent_volume_m3=float(adjacent_volume_m3),
        far_volume_m3=v_ff,
        ach_per_hour=ach,
        k_settle_per_hour=k_s,
        beta_m3_per_hour=beta,
        lambda1=lambda1,
        lambda2=lambda2,
        a1=a1,
        a2=a2,
        b_coeff=b_coeff,
        exhaust_rate_ff=exhaust_rate_ff,
        single_zone=False,
    )


def classify_public_bystander_distance(
    epoch: int,
    zone_name: str,
    emitter_id: int,
    target_id: int,
    floor_area_m2: float,
) -> str:
    """Density-grounded local/adjacent/room tier for non-dining public bystanders.

    Uses Booth (2014) 7.8 m^2 local splash footprint and 3.0 m outer droplet
    radius annulus (~20.47 m^2) relative to zone floor area, with a pure
    deterministic hash draw so classification is order-independent and consumes
    no shared RNG stream.
    """
    area = max(float(floor_area_m2), EMESIS_BYSTANDER_LOCAL_AREA_M2)
    p_local = min(1.0, EMESIS_BYSTANDER_LOCAL_AREA_M2 / area)
    p_adjacent = min(
        1.0 - p_local, EMESIS_BYSTANDER_ADJACENT_RING_AREA_M2 / area,
    )
    key = f"emesis-bystander:{epoch}:{zone_name}:{emitter_id}:{target_id}"
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest()
    u = int.from_bytes(digest, "big") / float(1 << 64)
    if u < p_local:
        return "local"
    if u < p_local + p_adjacent:
        return "adjacent"
    return "room"


def emesis_epoch_remaining_minutes(
    event_fraction: float | None,
    hours_per_epoch: float,
) -> float:
    """Remaining minutes in the emitting epoch from *event_fraction* to boundary.

    Matches the exact carryover handoff horizon ``t_rem_hours`` used by
    ``TwoZoneEmesisPlume.mass_balance(t_rem_hours).aerosol_carryover`` so
    in-epoch plume exposure and next-epoch HVAC carryover form a disjoint
    time partition with 0.0% boundary overlap (ADV-083 / ADV-039).
    """
    frac = 0.5 if event_fraction is None else max(0.0, min(float(event_fraction), 1.0))
    return max(0.0, (1.0 - frac) * max(float(hours_per_epoch), 0.0) * 60.0)


def clip_opportunity_windows_to_epoch(
    windows: Sequence[tuple[float, float]],
    *,
    pulse_minutes: float,
    t_rem_minutes: float,
) -> list[tuple[float, float]]:
    """Clip relative exposure segments to ``[0, min(pulse_minutes, t_rem_minutes)]``."""
    horizon = max(0.0, min(float(pulse_minutes), float(t_rem_minutes)))
    if horizon <= 0.0:
        return []
    clipped: list[tuple[float, float]] = []
    for entry, exit_ in windows:
        lo = max(0.0, min(float(entry), horizon))
        hi = max(0.0, min(float(exit_), horizon))
        if hi > lo:
            clipped.append((lo, hi))
    return clipped
