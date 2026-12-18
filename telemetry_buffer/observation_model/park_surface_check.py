"""Out-of-sample check of the corrected fomite chain against Park et al. 2015.

Park GW et al., Appl Environ Microbiol 81(17):5987-5992, swabbed surfaces on a
cruise ship during a passenger gastroenteritis outbreak. Macrofoam swabs over
areas up to 645-700 cm2, 1.2-36% recovery:

    cabins of sick passengers   80 - 31,217 GII RNA copies per swab
    public spaces               16 -    113 GII RNA copies per swab

Nothing in the model has been fitted to these numbers, before or after the
fomite correction. This script predicts both from the implemented constants
and reports the comparison whatever it says. It tunes nothing.

The prediction is a steady-state surface loading, so it is reported as a
function of shedder-hours per zone per day rather than for one arbitrary
occupancy: the point of the check is the cabin-to-public gradient, and that
gradient depends on how shedder time distributes across zone classes.

Routine housekeeping is a discrete daily event over the 37% of high-touch
objects it actually reaches, so it is not representable as an extra continuous
loss rate. It enters here as the closed-form periodic steady state of the two
compartments the engine keeps: a cleaned share that is knocked down every pass
and recharges between passes, and a missed share that only ever decays. Both
layouts are reported so the effect of the mechanism is visible rather than
baked in.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import numpy as np

import engines.transmission_core as tc

SWAB_AREA_M2 = 645.0e-4

PARK = {
    "cabin": (80.0, 31217.0),
    "public": (16.0, 113.0),
}

# Liu et al. 2013 hand anchor at the symptomatic shedding plateau.
HAND_LOAD_COPIES = 10.0**3.86

# norwalk_gi's acute (emetic) clinical phase is dpi 0-2.
EMETIC_WINDOW_DAYS = 3.0

# Scenario labels reused by the hand-only and emesis-inclusive reports.
SCENARIO_CABIN_CONFINED = "sick passenger confined to cabin"
SCENARIO_LOUNGE_60 = "lounge, 60 shedder-hours/day"

# Fraction of a symptomatic host's vomiting episodes that occur in its own
# cabin rather than wherever it happens to be. THIS QUANTITY IS NOT MEASURED
# ANYWHERE AND IS NOT A MODEL PARAMETER. It is swept here only to report how
# sensitive the cabin/public gradient is to it. It must not be read off Park
# and written into the model; see the note printed at the end.
#
# It is NOT the cabin-localization fraction f of task #12, which is a share of
# transmission events and is capped near a half by occupancy combinatorics
# (cabin_localization_ceiling). Nothing caps an episode-location fraction at a
# half, and the two quantities were both spelled "cabin localization" until #12.
EMESIS_IN_OWN_CABIN_SWEEP = (0.50, 0.80, 0.95, 0.99, 1.00)

# Frozen un-tuned toilet-flush surface deposition anchors (copies per 100 cm2
# per bowl copy) from Goforth et al. 2024 (AJIC 52(2):141-146, Table 1) and
# Sassi et al. 2018 (AJIC 46(5):507-511 via Li et al. 2023). Zero tuning to
# Park 2015: the engine default is the un-tuned log10 midpoint of Goforth 2024's
# home/residential toilet seat span [-8.79, -5.18] = -6.985.
FLUSH_SURFACE_SWEEP_POINTS: tuple[tuple[str, float], ...] = (
    ("off (0.0)", 0.0),
    ("Goforth 2024 home low (10^-8.79)", 10.0 ** -8.79),
    (
        "engine default: Goforth home log-mid (10^-6.985)",
        tc.DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
    ),
    ("Sassi 2018 1e12-bowl seat (10^-6.47)", 10.0 ** -6.47),
    ("Goforth full-span log-mid (10^-6.22)", 10.0 ** -6.22),
    ("Goforth 2024 home high (10^-5.18)", 10.0 ** -5.18),
    ("Goforth 2024 flushometer high (10^-3.65)", 10.0 ** -3.65),
)

# Acute symptomatic shedding trajectory from norwalk_gi (dpi 0, 1, 2 log10
# copies/g stool) and diarrhoeal stool frequency (5.63/day).
NORWALK_ACUTE_SHEDDING_LOG10: tuple[float, ...] = (7.75, 9.0, 11.0)
NORWALK_DIARRHOEAL_STOOLS_PER_DAY = 5.63



def _mean_truncated_lognormal(meanlog: float, sdlog: float, n: int = 400000) -> float:
    rng = np.random.default_rng(11)
    draws = rng.lognormal(meanlog, sdlog, n)
    return float(np.clip(draws, 0.0, 1.0).mean())


def expectations() -> dict[str, float]:
    return {
        "hand_area_m2": float(np.mean(tc.HAND_AREA_CM2_RANGE)) / 1.0e4,
        "s_h": float(np.mean(tc.SURFACE_CONTACT_FRACTION_RANGE)),
        "s_m": float(np.mean(tc.MOUTH_CONTACT_FRACTION_RANGE)),
        # Pickup direction only. The deposit direction is a separate measured
        # quantity (tc.HAND_TO_SURFACE_LOGNORMAL, with its drying multiplier);
        # this harness models surface pool -> hand -> mouth and never needs it,
        # so the two are never compared here.
        "te_sh": _mean_truncated_lognormal(*tc.SURFACE_TO_HAND_LOGNORMAL),
        "te_hm": tc.HAND_TO_MOUTH_NORMAL[0],
    }


def routine_cleaning_multiplier(
    loss_per_hour: float,
    *,
    coverage: float = tc.ROUTINE_CLEANING_COVERAGE,
    events_per_day: float = tc.ROUTINE_CLEANING_EVENTS_PER_DAY,
    enabled: bool = True,
) -> float:
    """Time-averaged pool with routine cleaning, over the pool without it.

    The engine splits a zone's surface mass into a share housekeeping reaches
    (``ROUTINE_CLEANING_COVERAGE``) and a share it misses. Under a constant
    deposition rate D and a continuous loss rate ``loss_per_hour``, the missed
    share sits at (1-c)D/lambda forever. The cleaned share is periodic: it
    relaxes towards cD/lambda between passes and is multiplied by
    k = 10**-log10_reduction at each pass, giving a cycle-start value of
    x0 = k(1-E)/(1-kE) times its own asymptote, with E = exp(-lambda T) and
    T the interval between passes. A swab lands at a uniformly random time in
    the cycle, so the comparator is the cycle mean of that trajectory.
    """
    if not enabled:
        return 1.0
    if coverage <= 0.0 or events_per_day <= 0.0:
        return 1.0
    kill = 10.0 ** -tc.ROUTINE_CLEANING_LOG10_REDUCTION
    interval_hours = 24.0 / events_per_day  # clock-exempt: analytic harness
    tau = loss_per_hour * interval_hours
    decayed = math.exp(-tau)
    start_ratio = kill * (1.0 - decayed) / (1.0 - kill * decayed)
    cycle_mean_ratio = 1.0 + (start_ratio - 1.0) * (1.0 - decayed) / tau
    return (1.0 - coverage) + coverage * cycle_mean_ratio


def emesis_inclusive_surface_values(
    fraction: float,
    exp_: dict[str, float],
    hand_only: dict[str, float],
    *,
    cabin_cleaning_multiplier: float | None = None,
    public_cleaning_multiplier: float | None = None,
) -> tuple[float, float, float]:
    """Return cabin copies, public copies, and gradient with emesis."""
    per_episode_cabin = emesis_pool_gain_per_episode("cabin")
    per_episode_public = emesis_pool_gain_per_episode("public")
    per_illness_hour = episodes_per_illness_day() / 24.0  # clock-exempt: daily-to-hourly conversion
    lounge_shedder_equivalents = 60.0 / 24.0  # clock-exempt: shedder-hours/day to concurrent shedders
    loss_cabin = surface_loss_per_hour("cabin", 1.0, exp_)
    loss_public = surface_loss_per_hour("public", 60.0, exp_)
    cabin_multiplier = (
        routine_cleaning_multiplier(loss_cabin)
        if cabin_cleaning_multiplier is None
        else cabin_cleaning_multiplier
    )
    public_multiplier = (
        routine_cleaning_multiplier(loss_public)
        if public_cleaning_multiplier is None
        else public_cleaning_multiplier
    )
    cabin_rate = fraction * per_illness_hour
    public_rate = (
        (1.0 - fraction)
        * per_illness_hour
        * lounge_shedder_equivalents
    )
    cabin_pool = (
        cabin_rate * per_episode_cabin / loss_cabin * cabin_multiplier
    )
    public_pool = (
        public_rate * per_episode_public / loss_public * public_multiplier
    )
    cabin_total = (
        hand_only[SCENARIO_CABIN_CONFINED]
        + concentration_per_swab(cabin_pool, "cabin")
    )
    public_total = (
        hand_only[SCENARIO_LOUNGE_60]
        + concentration_per_swab(public_pool, "public")
    )
    return cabin_total, public_total, cabin_total / public_total


def steady_state_pool(
    zone_class: str,
    shedder_hours_per_day: float,
    susceptible_present: float,
    exp_: dict[str, float],
    surface_decay_log10_per_day: float = 0.124939,
    cleaning: bool = True,
) -> float:
    """Copies resident on a zone's high-touch surfaces at steady state.

    Deposition is shedder hand -> surface; removal is surface inactivation,
    pickup by every susceptible hand touching the same pool, and routine
    housekeeping over the objects it reaches.
    """
    contacts = tc.SURFACE_CONTACTS_PER_HOUR[zone_class]

    # Deposition per shedder-hour: hand load x touches x hand fraction x TE.
    dep_per_shedder_hour = (
        contacts * exp_["s_h"] * exp_["te_sh"] * HAND_LOAD_COPIES
    )
    deposition_per_hour = (
        dep_per_shedder_hour * shedder_hours_per_day / 24.0  # clock-exempt: daily-to-hourly conversion
    )

    loss_per_hour = surface_loss_per_hour(
        zone_class, susceptible_present, exp_, surface_decay_log10_per_day,
    )
    uncleaned = deposition_per_hour / loss_per_hour
    return uncleaned * routine_cleaning_multiplier(
        loss_per_hour, enabled=cleaning,
    )


def concentration_per_swab(pool: float, zone_class: str) -> float:
    area = tc.HIGH_TOUCH_AREA_M2[zone_class]
    return pool / area * SWAB_AREA_M2


def mean_episode_load() -> float:
    """Expected genome copies expelled in one vomiting episode.

    The episode load is volume x host titre: volume is drawn per episode,
    titre once per illness from the detectable interval when the illness has
    at least EMESIS_DETECTABLE_MIN_EPISODES events and from the censored
    interval otherwise. The expectation is therefore E[volume] times
    P(detectable) * E[titre | detectable] + P(censored) * E[titre |
    censored], with the detectable share read off the truncated-geometric
    episode weights.
    """
    vol_low, vol_high = tc.EMESIS_VOLUME_ML_RANGE
    mean_volume = (vol_high - vol_low) / math.log(vol_high / vol_low)
    weights = tc.emesis_episode_weights(*tc.EMESIS_EPISODES_RANGE)
    p_detectable = sum(
        weights[k - 1]
        for k in range(1, len(weights) + 1)
        if k >= tc.EMESIS_DETECTABLE_MIN_EPISODES
    )
    det_low, det_high = tc.EMESIS_TITRE_GEC_PER_ML_RANGE
    mean_detectable = (det_high - det_low) / math.log(det_high / det_low)
    cen_low, cen_high = tc.EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE
    mean_censored = (cen_high - cen_low) / math.log(cen_high / cen_low)
    return mean_volume * (
        p_detectable * mean_detectable
        + (1.0 - p_detectable) * mean_censored
    )


def emesis_pool_gain_per_episode(zone_class: str) -> float:
    """Copies one episode adds to a zone's high-touch pool."""
    touchable = min(
        1.0,
        tc.HIGH_TOUCH_AREA_M2[zone_class] / tc.EMESIS_DEPOSITION_AREA_M2,
    )
    aerosol_low, aerosol_high = tc.EMESIS_AEROSOL_FRACTION_RANGE
    mean_aerosol = (aerosol_high - aerosol_low) / math.log(
        aerosol_high / aerosol_low,
    )
    return mean_episode_load() * (1.0 - mean_aerosol) * touchable


def surface_loss_per_hour(
    zone_class: str,
    susceptible_present: float,
    exp_: dict[str, float],
    surface_decay_log10_per_day: float = 0.124939,
) -> float:
    """Inactivation plus pickup by every susceptible hand on the pool."""
    area = tc.HIGH_TOUCH_AREA_M2[zone_class]
    contacts = tc.SURFACE_CONTACTS_PER_HOUR[zone_class]
    pickup_fraction_per_person_hour = (
        contacts * exp_["s_h"] * (exp_["hand_area_m2"] / area) * exp_["te_sh"]
    )
    decay_fraction_per_day = tc.surface_fraction_per_day(
        surface_decay_log10_per_day,
    )
    return (
        decay_fraction_per_day / 24.0  # clock-exempt: daily-to-hourly conversion
        + pickup_fraction_per_person_hour * susceptible_present
    )


def episodes_per_illness_day() -> float:
    """Mean episodes per day while a host is in its emetic phase.

    norwalk_gi's acute (emetic) phase is dpi 0-2, i.e. a three-day window.
    """
    low, high = tc.EMESIS_EPISODES_RANGE
    return 0.5 * (low + high) / EMETIC_WINDOW_DAYS


def dynamic_flush_surface_gradient(
    flush_fraction_per_100cm2: float,
    exp_: dict[str, float],
    *,
    hours: int = 48,
    surface_decay_log10_per_day: float = 0.124939,
    cleaning: bool = True,
) -> dict[str, float]:
    """Deterministic multi-hour integration of a sick cabin vs public lounge.

    Evaluates a single symptomatic norovirus shedder confined to a cabin
    (22 h/day hand shedding + diarrhoeal flushes at ``NORWALK_DIARRHOEAL_STOOLS_PER_DAY``
    on ``NORWALK_ACUTE_SHEDDING_LOG10`` over ``hours`` since onset) contrasted
    against a public lounge (60 shedder-h/day, 60 susceptibles, no cabin
    toilet). Reports both the ``toilet_seat`` fixture concentration (per 645 cm2
    swab) and the pooled-equivalent cabin concentration so the ADV-008
    per-surface non-dilution gain is directly visible. Zero tuning to Park 2015.
    """
    from engines.fomite_surfaces import ITEM_AREA_M2, ZONE_ITEM_SETS

    seat_area_m2 = ITEM_AREA_M2["toilet_seat"][0]
    cabin_total_m2 = tc.HIGH_TOUCH_AREA_M2["cabin"]
    cabin_shared_raw = sum(
        float(cnt) * ITEM_AREA_M2[cls][0]
        for cls, cnt in ZONE_ITEM_SETS["cabin"]["shared_fixed"].items()
    )
    # Under shipped area_basis, per-class area scales proportionally so total
    # area equals HIGH_TOUCH_AREA_M2["cabin"].
    area_scale = cabin_total_m2 / cabin_shared_raw
    seat_eff_m2 = seat_area_m2 * area_scale
    seat_touch_share = seat_eff_m2 / cabin_total_m2

    decay_per_h = tc.surface_fraction_per_day(surface_decay_log10_per_day) / 24.0  # clock-exempt: daily-to-hourly conversion
    cab_contacts = tc.SURFACE_CONTACTS_PER_HOUR["cabin"]
    pickup_per_h = (
        cab_contacts
        * exp_["s_h"]
        * (exp_["hand_area_m2"] / seat_eff_m2)
        * exp_["te_sh"]
        * seat_touch_share
    )
    loss_seat_per_h = decay_per_h + pickup_per_h

    clean_cov = tc.ROUTINE_CLEANING_COVERAGE if cleaning else 0.0
    clean_kill = 10.0 ** -tc.ROUTINE_CLEANING_LOG10_REDUCTION

    # Track cleanable and missed compartments on toilet_seat (per_surface)
    # and on pooled cabin (if flush mass were diluted across cabin_total_m2).
    seat_clean = 0.0
    seat_miss = 0.0
    pooled_clean = 0.0
    pooled_miss = 0.0
    hand_dep_cab_per_h = (
        cab_contacts * exp_["s_h"] * exp_["te_sh"] * HAND_LOAD_COPIES
        * (22.0 / 24.0)  # clock-exempt: 22h/24h confined share
    )
    stools_per_h = NORWALK_DIARRHOEAL_STOOLS_PER_DAY / 24.0  # clock-exempt: daily-to-hourly conversion
    seat_frac_per_flush = (
        flush_fraction_per_100cm2 * (seat_area_m2 / tc.FLUSH_SURFACE_REF_AREA_M2)
    )
    actuator_area_m2 = ITEM_AREA_M2["flush_actuator"][0]
    total_fixture_frac = flush_fraction_per_100cm2 * (
        (seat_area_m2 + actuator_area_m2) / tc.FLUSH_SURFACE_REF_AREA_M2
    )

    seat_trace: list[float] = []
    pooled_trace: list[float] = []
    for hr in range(1, hours + 1):
        day_idx = min((hr - 1) // 24, len(NORWALK_ACUTE_SHEDDING_LOG10) - 1)  # clock-exempt: dpi bucket
        bowl_copies = (
            (10.0 ** NORWALK_ACUTE_SHEDDING_LOG10[day_idx])
            * tc.FLUSH_STOOL_MASS_G
        )
        dep_seat = (
            hand_dep_cab_per_h * seat_touch_share
            + stools_per_h * bowl_copies * seat_frac_per_flush
        )
        dep_pooled = (
            hand_dep_cab_per_h
            + stools_per_h * bowl_copies * total_fixture_frac
        )
        surv = math.exp(-loss_seat_per_h)
        seat_clean = seat_clean * surv + dep_seat * clean_cov
        seat_miss = seat_miss * surv + dep_seat * (1.0 - clean_cov)
        pooled_clean = pooled_clean * surv + dep_pooled * clean_cov
        pooled_miss = pooled_miss * surv + dep_pooled * (1.0 - clean_cov)
        if cleaning and hr % 24 == 0:  # clock-exempt: daily cleaning cadence
            seat_clean *= clean_kill
            pooled_clean *= clean_kill
        seat_trace.append(seat_clean + seat_miss)
        pooled_trace.append(pooled_clean + pooled_miss)

    seat_mass = seat_trace[-1]
    pooled_mass = pooled_trace[-1]
    seat_mean_mass = sum(seat_trace) / len(seat_trace)
    pooled_mean_mass = sum(pooled_trace) / len(pooled_trace)
    seat_per_swab = (seat_mass / seat_eff_m2) * SWAB_AREA_M2
    seat_mean_per_swab = (seat_mean_mass / seat_eff_m2) * SWAB_AREA_M2
    pooled_per_swab = (pooled_mass / cabin_total_m2) * SWAB_AREA_M2
    pooled_mean_per_swab = (pooled_mean_mass / cabin_total_m2) * SWAB_AREA_M2
    public_pool = steady_state_pool(
        "public", 60.0, 60.0, exp_, surface_decay_log10_per_day, cleaning=cleaning,
    )
    public_per_swab = concentration_per_swab(public_pool, "public")
    return {
        "seat_copies_per_swab": seat_per_swab,
        "seat_mean_copies_per_swab": seat_mean_per_swab,
        "pooled_cabin_copies_per_swab": pooled_per_swab,
        "pooled_mean_copies_per_swab": pooled_mean_per_swab,
        "public_copies_per_swab": public_per_swab,
        "seat_to_public_gradient": seat_per_swab / public_per_swab,
        "seat_mean_to_public_gradient": seat_mean_per_swab / public_per_swab,
        "pooled_to_public_gradient": pooled_per_swab / public_per_swab,
        "non_dilution_ratio": (
            seat_per_swab / pooled_per_swab if pooled_per_swab > 0.0 else 0.0
        ),
    }


def simulate_engine_park_gradient(
    *,
    fomite_representation: str = "per_surface",
    flush_surface_deposition_fraction: float = (
        tc.DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2
    ),
    hours: int = 48,
    seed: int = 2015,
) -> dict[str, float]:
    """Run TransmissionCore directly for a sick cabin vs public lounge.

    Executes the actual engine (per-surface sub-pools, stool flush surface
    deposition, hand deposition/pickup, decay, and Carling 2009 daily routine
    cleaning) for ``hours`` hourly epochs with zero tuning to Park 2015.
    """
    import json

    from engines.infection_dynamics_bridge import IllnessStatus, KorkinAgent
    from engines.sim_clock import HOURS, SimClock

    profiles_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "pathogens"
        / "active_profiles.json"
    )
    raw_profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
    noro = next(
        p for p in raw_profiles["pathogens"] if p["pathogen_id"] == "norwalk_gi"
    )
    # Disable emesis episodes here to isolate the hand + toilet-flush gradient
    # cleanly from stochastic vomiting timing.
    noro_no_emesis = dict(noro)
    noro_no_emesis["airborne_emission_mode"] = "none"

    cabin_zone = "Cabin_D5_01"
    lounge_zone = "Public_Lounge"
    core = tc.TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={cabin_zone: 60.0, lounge_zone: 600.0},
        zone_types={cabin_zone: "Cabin_Corridor", lounge_zone: "Free"},
        pathogen_profiles={"norwalk_gi": noro_no_emesis},
        clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
        cfg={
            "transmission": {
                "fomite_representation": fomite_representation,
                "flush_surface_deposition_fraction": (
                    flush_surface_deposition_fraction
                ),
                "cabin_partition": True,
                "sanitary_visit_mode": "none",
            },
        },
    )

    def _make_agent(
        aid: int, zone: str, home: str, mates: list[int], gender: str,
    ) -> KorkinAgent:
        ag = KorkinAgent(
            aid, "passenger", False, home, zone, zone, zone,
            ["Free"] * 24, agent_class="passenger", gender=gender,  # clock-exempt: 24-slot schedule fixture
        )
        ag.cabin_mate_ids = list(mates)
        ag.clock = core.clock
        return ag

    def _infect(ag: KorkinAgent) -> None:
        ag.infect_with_pathogen("norwalk_gi", 1.0, 0, time_infected=0)
        ag.infections["norwalk_gi"]["onset_time_infected"] = 0
        ag.infections["norwalk_gi"]["illness"] = IllnessStatus.SYMPTOMATIC
        ag.emesis_episode_schedule_by_pathogen["norwalk_gi"] = []

    # 1 sick passenger + 1 susceptible cabinmate confined in their stateroom.
    sick = _make_agent(1, cabin_zone, cabin_zone, [2], "male")
    _infect(sick)
    mate = _make_agent(2, cabin_zone, cabin_zone, [1], "female")

    # Public lounge: 3 passing symptomatic shedders (~72 shedder-h/day) + 60
    # susceptibles touching the lounge surfaces.
    lounge_agents: list[KorkinAgent] = []
    shedders = [sick]
    for idx in range(3):
        sh = _make_agent(100 + idx, lounge_zone, "Other_Deck", [], "male")
        _infect(sh)
        lounge_agents.append(sh)
        shedders.append(sh)
    for idx in range(60):
        lounge_agents.append(
            _make_agent(200 + idx, lounge_zone, "Other_Deck", [], "female"),
        )

    zone_occ = {
        cabin_zone: [sick, mate],
        lounge_zone: lounge_agents,
    }
    cab_key = core._cabin_compartment_key(cabin_zone, sick)
    seat_swab_trace: list[float] = []
    pub_swab_trace: list[float] = []
    for epoch in range(hours):
        doses: dict[int, float] = {}
        matrix = tc.ContactTracingMatrix(epoch=epoch)
        core._pathway_fomite(
            epoch, zone_occ, doses, matrix, [],
            pathogen_id="norwalk_gi", profile=noro_no_emesis,
        )
        core._update_surface_pools(zone_occ)
        core._update_prev_occupancy(zone_occ)
        for sh in shedders:
            sh.infections["norwalk_gi"]["time_infected"] += 1
        p_mass = core.surface_pools_by_pathogen.get("norwalk_gi", {}).get(
            lounge_zone, 0.0,
        )
        p_area = core._fomite_surface_area(lounge_zone)
        pub_swab_trace.append(
            (p_mass / p_area) * SWAB_AREA_M2 if p_area > 0.0 else 0.0,
        )
        if core._per_surface is not None:
            d_now = core._per_surface.class_density_per_m2(cab_key, "norwalk_gi")
            seat_swab_trace.append(d_now.get("toilet_seat", 0.0) * SWAB_AREA_M2)
        else:
            c_mass = core.surface_pools_by_pathogen.get("norwalk_gi", {}).get(
                cab_key, 0.0,
            )
            c_area = core._fomite_surface_area(cab_key)
            seat_swab_trace.append(
                (c_mass / c_area) * SWAB_AREA_M2 if c_area > 0.0 else 0.0,
            )

    cab_key = core._cabin_compartment_key(cabin_zone, sick)
    pub_mass = core.surface_pools_by_pathogen.get("norwalk_gi", {}).get(
        lounge_zone, 0.0,
    )
    pub_area = core._fomite_surface_area(lounge_zone)
    pub_swab = (pub_mass / pub_area) * SWAB_AREA_M2 if pub_area > 0.0 else 0.0

    cab_mass = core.surface_pools_by_pathogen.get("norwalk_gi", {}).get(
        cab_key, 0.0,
    )
    cab_area = core._fomite_surface_area(cab_key)
    cab_mean_swab = (
        (cab_mass / cab_area) * SWAB_AREA_M2 if cab_area > 0.0 else 0.0
    )

    if core._per_surface is not None:
        dens = core._per_surface.class_density_per_m2(cab_key, "norwalk_gi")
        seat_swab = dens.get("toilet_seat", 0.0) * SWAB_AREA_M2
        actuator_swab = dens.get("flush_actuator", 0.0) * SWAB_AREA_M2
    else:
        seat_swab = cab_mean_swab
        actuator_swab = cab_mean_swab

    seat_mean_swab = (
        sum(seat_swab_trace) / len(seat_swab_trace) if seat_swab_trace else 0.0
    )
    pub_mean_swab = (
        sum(pub_swab_trace) / len(pub_swab_trace) if pub_swab_trace else 0.0
    )
    return {
        "fomite_representation": fomite_representation,
        "flush_surface_events": float(
            core.sanitary_telemetry["flush_surface_events"],
        ),
        "flush_surface_deposited": float(
            core.sanitary_telemetry["flush_surface_deposited"],
        ),
        "cabin_seat_copies_per_swab": seat_swab,
        "cabin_seat_mean_copies_per_swab": seat_mean_swab,
        "cabin_actuator_copies_per_swab": actuator_swab,
        "cabin_mean_copies_per_swab": cab_mean_swab,
        "public_copies_per_swab": pub_swab,
        "public_mean_copies_per_swab": pub_mean_swab,
        "seat_to_public_gradient": (
            seat_swab / pub_swab if pub_swab > 0.0 else 0.0
        ),
        "seat_mean_to_public_gradient": (
            seat_mean_swab / pub_mean_swab if pub_mean_swab > 0.0 else 0.0
        ),
        "cabin_mean_to_public_gradient": (
            cab_mean_swab / pub_swab if pub_swab > 0.0 else 0.0
        ),
    }


def _emit_flush_per_surface_section(
    emit: Callable[..., None],
    exp_: dict[str, float],
) -> None:
    """Report ADV-008 per-surface toilet-flush deposition against Park 2015."""
    emit()
    emit(
        "ADV-008 per-surface toilet-flush fixture deposition "
        "(48h acute dpi 0-1, Carling cleaning ON, zero tuning to Park 2015)",
    )
    emit("-" * 78)
    emit(
        f"{'flush deposition anchor':<48} | {'mean/swab':>9} | "
        f"{'mean/pub':>9} | {'end/pub':>9} | {'non-dil':>7}",
    )
    for label, frac in FLUSH_SURFACE_SWEEP_POINTS:
        row = dynamic_flush_surface_gradient(frac, exp_, hours=48, cleaning=True)
        emit(
            f"{label:<48} | {row['seat_mean_copies_per_swab']:>9.4g} | "
            f"{row['seat_mean_to_public_gradient']:>8.4g}x | "
            f"{row['seat_to_public_gradient']:>8.4g}x | "
            f"{row['non_dilution_ratio']:>6.2f}x",
        )
    emit()
    emit("Engine TransmissionCore verification (48h, un-tuned default 10^-6.985)")
    emit("-" * 78)
    for rep in ("pooled", "per_surface"):
        sim = simulate_engine_park_gradient(
            fomite_representation=rep,
            flush_surface_deposition_fraction=(
                tc.DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2
            ),
            hours=48,
            seed=2015,
        )
        emit(
            f"  {rep:<12}: flush_events={int(sim['flush_surface_events'])}, "
            f"seat={sim['cabin_seat_copies_per_swab']:.4g}/swab, "
            f"cabin_mean={sim['cabin_mean_copies_per_swab']:.4g}/swab, "
            f"public={sim['public_copies_per_swab']:.4g}/swab, "
            f"mean_seat/public={sim['seat_mean_to_public_gradient']:.4g}x, "
            f"end_seat/public={sim['seat_to_public_gradient']:.4g}x",
        )


def _emit_emesis_section(
    emit: Callable[..., None],
    exp_: dict[str, float],
    hand_only: dict[str, float],
) -> None:
    """Add the implemented emesis term and re-report the gradient.

    The hand-chain pools above are unchanged; emesis is an additional
    deposition into the same pools, so the two add.
    """
    per_episode_cabin = emesis_pool_gain_per_episode("cabin")
    per_episode_public = emesis_pool_gain_per_episode("public")
    per_illness_day = episodes_per_illness_day()

    emit("Emesis term as implemented")
    emit("-" * 78)
    emit(f"  mean episode load        {mean_episode_load():.4g} copies")
    emit(f"  episodes per illness-day {per_illness_day:.4g}")
    emit(f"  pool gain per episode    cabin {per_episode_cabin:.4g}, "
         f"public {per_episode_public:.4g} copies")
    emit()

    # Park swabbed cabins *of sick passengers*, i.e. conditioned on an episode
    # having happened there. Report the immediate post-episode load too.
    bolus = concentration_per_swab(per_episode_cabin, "cabin")
    low, high = PARK["cabin"]
    emit(
        f"  single episode, cabin, immediately after: {bolus:.4g} copies/swab",
    )
    emit(
        f"  at Park's stated 1.2-36% swab recovery that reads as "
        f"{bolus * 0.012:.4g}-{bolus * 0.36:.4g} copies/swab, "
        f"against Park's observed {low:g}-{high:g}",
    )
    emit()

    # Time-averaged loading, swept over how localized vomiting is to the
    # host's own cabin. That fraction is unmeasured; see the closing note.
    loss_cabin = surface_loss_per_hour("cabin", 1.0, exp_)
    loss_public = surface_loss_per_hour("public", 60.0, exp_)
    clean_cabin = routine_cleaning_multiplier(loss_cabin)
    clean_public = routine_cleaning_multiplier(loss_public)
    emit(
        "Time-averaged loading with emesis, swept over emesis-in-own-cabin"
        " fraction",
    )
    emit("-" * 78)
    emit(
        f"{'in-cab':>6} | {'cabin copies/swab':>18} | {'public copies/swab':>19} | "
        f"{'gradient':>9} | vs Park 100-300x",
    )
    for fraction in EMESIS_IN_OWN_CABIN_SWEEP:
        cabin_total, public_total, gradient = (
            emesis_inclusive_surface_values(
                fraction,
                exp_,
                hand_only,
                cabin_cleaning_multiplier=clean_cabin,
                public_cleaning_multiplier=clean_public,
            )
        )
        verdict = "IN RANGE" if 100.0 <= gradient <= 300.0 else "out of range"
        emit(
            f"{fraction:>6.2f} | {cabin_total:>18.4g} | {public_total:>19.4g} | "
            f"{gradient:>8.4g}x | {verdict}",
        )
    emit()
    emit(
        "f is the fraction of a host's vomiting episodes that occur in its "
        "own cabin.",
    )
    emit(
        "No study measures it. It is NOT a model parameter and the model does "
        "not use",
    )
    emit(
        "it: emesis is deposited wherever the host is, which is f implied by "
        "the",
    )
    emit(
        "schedule rather than declared. This sweep exists to report how much "
        "of the",
    )
    emit(
        "gradient rests on an unmeasured behavioural quantity. Reading f off "
        "Park's",
    )
    emit("gradient would be fitting, and is refused.")


def main() -> None:
    exp_ = expectations()
    lines: list[str] = []

    def emit(text: str = "") -> None:
        print(text)
        lines.append(text)

    emit("Sampled expectations of the implemented distributions")
    emit("-" * 58)
    for key, value in exp_.items():
        emit(f"  {key:<14} {value:.6g}")
    emit(f"  hand load     {HAND_LOAD_COPIES:.6g} copies (Liu 2013 anchor)")
    emit()

    # Scenarios chosen to bracket plausible shedder occupancy, not to fit.
    # A confined symptomatic passenger is in their cabin ~22 h/day. A public
    # lounge during an outbreak sees many shedders passing through.
    scenarios = [
        ("cabin", SCENARIO_CABIN_CONFINED, 22.0, 1.0),
        ("cabin", "sick passenger, unconfined", 8.0, 1.0),
        ("public", "lounge, 10 shedder-hours/day", 10.0, 60.0),
        ("public", SCENARIO_LOUNGE_60, 60.0, 60.0),
        ("public", "lounge, 200 shedder-hours/day", 200.0, 60.0),
    ]

    emit("Routine cleaning multiplier on the time-averaged pool")
    emit("-" * 78)
    emit(
        f"  coverage {tc.ROUTINE_CLEANING_COVERAGE:g}, "
        f"{tc.ROUTINE_CLEANING_LOG10_REDUCTION:g} log10 per pass, "
        f"{tc.ROUTINE_CLEANING_EVENTS_PER_DAY:g} pass/day",
    )
    for zone_class, susceptible in (("cabin", 1.0), ("public", 60.0)):
        loss = surface_loss_per_hour(zone_class, susceptible, exp_)
        emit(
            f"  {zone_class:<7} loss {loss:.4g}/h -> pool x "
            f"{routine_cleaning_multiplier(loss):.4g}",
        )
    emit(
        "  A pass matters only where hand pickup is slow enough to let the "
        "cleaned",
    )
    emit(
        "  share recharge; in a busy public zone pickup already dominates "
        "removal.",
    )
    emit()

    emit("Predicted steady-state surface loading")
    emit("-" * 78)
    emit(
        f"{'zone':<8} | {'scenario':<34} | {'pool':>11} | "
        f"{'copies/swab':>11} | {'no cleaning':>11} | "
        f"{'Park range':>14} | verdict",
    )
    results: dict[str, float] = {}
    for zone_class, label, shedder_hours, susceptible in scenarios:
        pool = steady_state_pool(zone_class, shedder_hours, susceptible, exp_)
        bare = steady_state_pool(
            zone_class, shedder_hours, susceptible, exp_, cleaning=False,
        )
        conc = concentration_per_swab(pool, zone_class)
        bare_conc = concentration_per_swab(bare, zone_class)
        low, high = PARK[zone_class]
        verdict = "IN RANGE" if low <= conc <= high else "out of range"
        emit(
            f"{zone_class:<8} | {label:<34} | {pool:>11.4g} | "
            f"{conc:>11.4g} | {bare_conc:>11.4g} | "
            f"{f'{low:g}-{high:g}':>14} | {verdict}",
        )
        results[label] = conc
        results[f"{label} (no cleaning)"] = bare_conc
    emit()

    cabin = results[SCENARIO_CABIN_CONFINED]
    public = results[SCENARIO_LOUNGE_60]
    bare_gradient = (
        results[f"{SCENARIO_CABIN_CONFINED} (no cleaning)"]
        / results[f"{SCENARIO_LOUNGE_60} (no cleaning)"]
    )
    emit(f"Cabin/public gradient: {cabin / public:.3g}x")
    emit(f"Same gradient without routine cleaning: {bare_gradient:.3g}x")
    emit("Park observed gradient: roughly 100-300x")
    emit(
        "Cleaning moves the gradient the wrong way: it removes more from a "
        "quiet cabin",
    )
    emit(
        "than from a busy public zone, where hand pickup already clears the "
        "pool faster",
    )
    emit(
        "than housekeeping can. The gradient shortfall is therefore not a "
        "cleaning gap.",
    )
    emit()

    # What shedder-hour ratio would be needed to reach Park's gradient?
    ratio_needed = 100.0
    emit(
        "Shedder-hour asymmetry required for a 100x gradient, holding the "
        "implemented constants fixed:",
    )
    area_c = tc.HIGH_TOUCH_AREA_M2["cabin"]
    area_p = tc.HIGH_TOUCH_AREA_M2["public"]
    # concentration ratio scales as (dep_c/area_c)/(dep_p/area_p) for equal
    # loss rates, where deposition is proportional to contacts per hour.
    per_hour_c = tc.SURFACE_CONTACTS_PER_HOUR["cabin"] / area_c
    per_hour_p = tc.SURFACE_CONTACTS_PER_HOUR["public"] / area_p
    emit(
        f"  needed shedder-hours(cabin)/shedder-hours(public) = "
        f"{ratio_needed * per_hour_p / per_hour_c:.4g}",
    )
    emit(
        "  A cabin cannot accumulate that many more shedder-hours than a "
        "public zone;",
    )
    emit(
        "  the gradient is therefore not reachable by hand transfer at any "
        "occupancy.",
    )
    emit()
    _emit_emesis_section(emit, exp_, results)
    _emit_flush_per_surface_section(emit, exp_)

    out = Path(__file__).with_name("park_surface_check_out.txt")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nwritten: {out}")


if __name__ == "__main__":
    math.isfinite(1.0)
    main()
