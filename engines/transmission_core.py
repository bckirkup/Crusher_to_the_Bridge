"""
engines.transmission_core
~~~~~~~~~~~~~~~~~~~~~~~~~

Four-pathway transmission model for the Crusher-to-the-Bridge digital twin.

Pathogens navigate the shipboard environment through four distinct,
independent transport pathways, each with its own dose contribution
and contact-tracing signature:

1. **Direct Contact** — stochastic person-to-person transmission when
   an infectious and susceptible agent share the same room node,
   scaled by the room's vicinity density (avgR).

2. **Short-Range Droplet** — immediate aerosolization within the shared
   room.  Large droplets settle quickly; fine aerosols remain suspended
   in the room's airborne mass pool.

3. **Long-Range Airborne (HVAC Drift)** — the py-contam bridge reads
   the suspended aerosol pools and drifts a fraction through ductwork
   to downstream room nodes via ``air_flow_paths.json``.

4. **Fomite Deposition & Surface Touch** — pathogen mass from air and
   direct shedding deposits onto fixed surface pools.  Agents entering
   later have a stochastic probability of picking up surface mass,
   carrying it on their FRED schedule.

Each pathway produces:
- A **dose contribution** to susceptible agents
- A **contact-tracing record** for the surveillance inference hook

The combined dose from all pathways feeds the dose-response function:
- **Beta-Poisson**: ``P(inf) = 1 - (1 + dose/β)^{-α}``
- **Exponential**: ``P(inf) = 1 - exp(-k * dose)``
"""

from __future__ import annotations

import fnmatch
import functools
import json
import math
import os
import warnings
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from crusher_labs.clinical_presentation import resolve_phase
from engines.contamination_flow import HandFlowRates, integrate_hand_flow
from engines.cooperative_packet import (
    COOP_CLASSES,
    COOP_MODEL,
    classify_pathway_doses,
    coop_class_weights,
)
from engines.crew_duty_exclusion import is_food_employee
from engines.emesis_plume import (
    EMESIS_LOCAL_VOLUME_BRACKET_M3,
    EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
    EMESIS_RESPIRABLE_SETTLING_PER_H,
    classify_public_bystander_distance,
    clip_opportunity_windows_to_epoch,
    emesis_epoch_remaining_minutes,
    solve_two_zone_emesis_plume,
)
from engines.environmental_hazards import (
    CUMULATIVE_TOXICITY_MODEL,
    cumulative_toxicity_spec,
)
from engines.fomite_surfaces import (
    ITEM_AREA_M2,
    ZONE_ITEM_SETS,
    ItemInstanceFomiteState,
    PerSurfaceFomiteState,
    UnitInventory,
    floor_surface_residue,
    parse_per_surface_config,
    pickup_gate_open,
)
from engines.hazard_sources import HazardSourceModel
from engines.infection_dynamics_bridge import (
    ALPHA,
    BETA,
    DEFAULT_AIRBORNE_HALF_LIFE_HOURS,
    DEFAULT_DINING_TABLE_SIZE,
    DEPARTMENT_TABLE_DINING_SERVICE_TYPES,
    HAND_CARRIAGE_PROPENSITY_BETA,
    HAND_LOAD_REFERENCE_PEAK_LOG10,
    MEAL_PREFIX,
    PER_MEAL_TABLE_DINING_SERVICE_TYPES,
    SURFACE_DEPOSITION_FRACTION,
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    environmental_release_log10_per_day,
    resolve_dining_service_type,
    seated_diners_in_booking_order,
)
from engines.mechanistic_telemetry import (
    SURFACE_COMPARTMENT_EMESIS_PATCH,
    SURFACE_COMPARTMENT_OUTBREAK_EXTRA,
    SURFACE_COMPARTMENT_ROUTINE_CLEANABLE,
    SURFACE_COMPARTMENT_UNATTRIBUTED,
    SURFACE_COMPARTMENT_UNCLEANED_REFUGE,
    accumulate_epoch_zone_occupancy,
    accumulate_fomite_surface_compartment,
    accumulate_sanitary_visit_person_time,
    accumulate_secondary_role_and_day,
    blend_compartment_shares,
    classify_zone_group,
    init_secondary_cascade_telemetry,
    init_zone_occupancy_person_time_telemetry,
    normalize_compartment_shares,
    parse_diagnostic_ablations,
)
from engines.rhythm_layer import (
    DEFAULT_POST_PRANDIAL_EMESIS_MULTIPLIER,
)
from engines.sim_clock import HOURS, HOURS_PER_DAY, LEGACY_EPOCH_DAY, SimClock
from engines.strain_dose_ledger import (
    NO_SOURCE_AGENT,
    UNRESOLVED_STRAIN,
    Contributor,
    DoseAttribution,
    EmissionContribution,
    EmissionMix,
    ReservoirComposition,
    StrainDoseLedger,
    attribution,
    build_emission_mix,
    draw_contributor,
    single_strain_mix,
)
from engines.strain_mutation import MutationOperator
from engines.strain_state import (
    IMMUNITY_AT_EMBARKATION,
    IMMUNITY_FROM_INFECTION,
    SHIP_LOCATION,
    ImmuneRecord,
    Phenotype,
    StrainEvolutionConfig,
    StrainRegistry,
    StrainState,
)
from engines.symptom_withdrawal import (
    _profile_is_enteric,
    _shipped_pathogen_profiles,
)
from engines.wastewater_plumbing import (
    BLACKWATER_L_PER_PERSON_DAY,
    BLACKWATER_RESIDENCE_HOURS,
    EMESIS_DRAIN_CAPTURE_FRACTION,
    BlackwaterHoldingTank,
)
from simulation_utils.paths import REPO_ROOT, load_validated_json
from simulation_utils.witness_digest import (
    sha256_canonical_json,
    sha256_json_lines,
)

# ── Pathway-specific parameters ──────────────────────────────────────────

# Continuous share of shedding that becomes immediate room-level aerosol for a
# continuous-emission arm. UNSOURCED: as a fraction of continuous shedding this
# quantity has no commensurable numerator and denominator (shedding is copies/g
# of stool or vomitus, airborne virus copies/m3 of room air, never measured in
# the same subjects) — the same null the register records for the reservoir
# path's airborne_emission_fraction. An emesis_conditioned arm receives no
# continuous droplet emission at all (see _droplet_emission_fraction); this
# constant now governs only continuous arms, whose own declared
# airborne_emission_fraction the droplet route still does not read — a separate
# open item, deliberately left measurable rather than folded in here.
DROPLET_AEROSOL_FRACTION = 0.05

# How the droplet route resolves a shedder's continuous emission fraction.
# Sole active mode "profile_conditioned": emesis_conditioned arms emit zero
# continuous droplet aerosol, continuous arms keep DROPLET_AEROSOL_FRACTION.
# The pre-change "shipped_uniform" scaffolding was retired in PR-06 and fails
# closed; reproduce it only from the archival tag.
DROPLET_EMISSION_MODES = frozenset({"profile_conditioned"})
DEFAULT_DROPLET_EMISSION_MODE = "profile_conditioned"

# ICRP-style adult daily inhaled air volume, converted through SimClock.
BREATHING_RATE_M3_PER_DAY = 14.4

# Hand-transfer distributions and contact frequencies from the authored
# fomite rederivation specification.
HAND_AREA_CM2_RANGE = (445.0, 535.0)
SURFACE_CONTACT_FRACTION_RANGE = (0.008, 0.25)
MOUTH_CONTACT_FRACTION_RANGE = (0.008, 0.012)
# Surface -> hand transfer efficiency (pickup direction). Drying is a weak
# lever here: 2-11% off a dried donor surface (Sharps 2012, via fomite), and
# 2.0 +/- 2.0% from stainless steel (Tuladhar 2013).
SURFACE_TO_HAND_LOGNORMAL = (-2.1, 1.4)
# Hand -> surface transfer efficiency (deposit direction). Identical numbers to
# the pickup distribution, split out because they are two different measured
# quantities and the drying lever differs sharply between them: hand -> surface
# falls from 13% to 0.1% after 10 minutes of drying (Tuladhar 2013) and from
# 59% to below 1% (Sharps 2012), a ~100x lever that has no counterpart on the
# pickup side. The shipped distribution is a *wet-contact* parameterisation,
# defensible against Tuladhar's immediate 13% and Bidawid's 13%; reusing it for
# a dried donor hand would be about 100x too high.
HAND_TO_SURFACE_LOGNORMAL = (-2.1, 1.4)
# Drying-state multiplier on the deposit direction only. Neutral by default, so
# it reproduces the shipped arithmetic exactly and consumes no RNG; the sourced
# axis it opens is screened, not asserted (see bounded_screen.py).
HAND_TO_SURFACE_DRYING_MULTIPLIER = 1.0
HAND_TO_MOUTH_NORMAL = (0.339, 0.132)
# Donor hand -> recipient hand transfer efficiency: the fraction of a
# contaminated hand's load moved to a clean hand in one interpersonal hand
# contact. Wa human rotavirus suspended in 10% faeces on volunteers'
# fingerpads, donor held against recipient for 10 s at ~1 kg/cm2: 6.6% of the
# input infectious virus transferred 20 min after inoculation and 2.8% at
# 60 min. Ansari et al. 1988, J Clin Microbiol 26:1513-1518, read from the
# Abstract -- the 1988 issue is a scanned PDF with no machine-readable full
# text and no OCR available, so the Results dispersion was not retrievable.
# Grade B: measured hand-to-hand, right direction, right matrix (faeces),
# wrong virus. The same experiment's hand -> steel (16.1%) and steel -> hand
# (16.8%) arms bracket this engine's fomite transfer distributions, which is
# the cross-check that it is the same measurement family. The two time points
# are the frozen interval; neither is a stated central value, so a contact
# draws uniformly across them. Origin: Ab.
HAND_TO_HAND_TRANSFER_RANGE = (0.028, 0.066)
HAND_INACTIVATION_RATE_PER_HOUR_RANGE = (0.61, 1.7)
# NORO-HAND-PRACTICE-01 (tranche 51): the hygiene_cycle arm's practice
# constants. Post-toilet wash compliance -- the probability a bathroom visit
# ends in a hand wash at all. Observed restroom fractions: Lawson et al. 2019
# (IJERPH 16:5036) 51.1% basic compliance; Drankiewicz & Dundes 2003 (AJIC
# 31:67) 63% washed at all. The interval covers both. Grade B. Origin: Ab.
HAND_WASH_COMPLIANCE_RANGE = (0.35, 0.75)
# Share of wash acts that use soap rather than water only. Drankiewicz 2003:
# 38% of observed washers used soap. Grade B. Origin: Ab.
HAND_WASH_SOAP_SHARE = 0.4
# Per-act log10 removal on hands, soap + water, virus arm: summary LRV 2.03,
# 95% CI [1.45, 2.62]. Hilton et al. 2025, BMJ Global Health
# (10.1136/bmjgh-2025-018925) systematic review for the WHO community
# hand-hygiene guidelines. The draw's spread is declared wider than the
# meta-analytic CI -- a CI over a summary mean is not a per-act spread.
# Standing liability: Hilton's field-study LRVs are 0.45-0.55, far below the
# lab-seeded arm. Grade B. Origin: R/T2.
HAND_WASH_EFFICACY_SOAP_LOG10 = (2.03, 0.5, 0.5, 3.5)
# Per-act log10 removal, water-only virus arm: summary LRV 1.55,
# 95% CI [0.74, 2.35] over five studies. Hilton 2025. Grade B. Origin: R/T2.
HAND_WASH_EFFICACY_WATER_LOG10 = (1.55, 0.6, 0.2, 3.0)
# Field-observed per-act viral log10 removal on hands: 0.45-0.55 log10 from
# Hilton et al. 2025 (BMJ Global Health 10.1136/bmjgh-2025-018925) field-study
# virus arm. Used by opt-in ``sanitary_exit_hand_wash`` for susceptible
# post-restroom hand hygiene (ADV-089). Grade B. Origin: R/T2.
HAND_WASH_FIELD_EFFICACY_LOG10_RANGE = (0.45, 0.55)
# Restroom exit door handle classes contacted *after* handwashing (ADV-089):
# matches ``ZONE_ITEM_SETS["sanitary"]`` in ``engines/fomite_surfaces.py``.
# Default probability 1.0 reflects a standard pull-handle restroom exit door;
# set ``transmission.sanitary_exit_door_recontamination_prob = 0.0`` for VSP
# hands-free / paper-towel exit doors.
SANITARY_EXIT_DOOR_SURFACE_CLASSES: frozenset[str] = frozenset({"door_lever"})
DEFAULT_SANITARY_EXIT_DOOR_RECONTAMINATION_PROB = 1.0
# Non-bathroom routine washes per day. Measured totals 5-10/day (Machida
# 2020 median 5 IQR 3-8; Machida 2021 mean 10.2; Glabska 2020 3-10
# pre-pandemic); the stool-event stream already carries 1.0-5.63/day, so the
# residual is declared. Grade C. Origin: Ab.
ROUTINE_WASHES_PER_DAY_RANGE = (2.0, 8.0)
# Routine self-contact re-loading episodes per day: activity contacts that
# re-inoculate a shedding host's own hands between bathroom visits. Ram 2011
# reads within-person hand titres as 2-3.5 log10 swings over hours -- bursts
# then decay, not a plateau -- so the stream runs at the daily scale of the
# activities that plausibly re-inoculate (food handling, own environment),
# not the per-hour scale of all hand contact. Declared (tranche 40 section
# 4); no dedicated frequency measurement retrieved. Grade C.
SELF_CONTACT_TICKS_PER_DAY_RANGE = (2.0, 8.0)
# Seconds a hand stays wet after one wash act -- the residual-moisture window
# Patrick 1997 showed controls touch-contact translocation; no duration
# series retrieved, declared. Grade C. Origin: Ab.
HAND_WET_SECONDS_RANGE = (20.0, 90.0)
# Deposit-side transfer efficiency of a dry hand as a fraction of the shipped
# wet-contact parameterisation: Tuladhar 2013 hand->surface 13% -> 0.1% over
# 10 min (~0.008); Sharps 2012 59% -> <1% (<0.017); Patrick 1997 wet:dry
# translocation ratios 47-486x bracket the reciprocal. Grade B. Origin: Ab.
HAND_DRY_TRANSFER_MULTIPLIER_RANGE = (0.005, 0.08)
# NORO-HAND-CARRIAGE-01: the protected compartment -- load sequestered in
# sites a wash cannot reach (subungual folds, creases, rings). Lin et al.
# 2003 (J Food Prot 66:2296, DOI 10.4315/0362-028x-66.12.2296): the
# subungual region harbors the most microorganisms and is the most
# difficult to clean, FCV persisting beneath natural and artificial nails
# through every method except soap + nailbrush; Walaszek 2018 (J Hosp
# Infect, DOI 10.1016/j.jhin.2018.06.023) nail colonization after hand
# disinfection. Grade B for the mechanism.
#
# GEC queued for the protected sites per propensity-fired contaminating
# event: bounded by Liu's own post-bathroom arm -- after a bathroom visit
# + wash, 12.4% of the rinses still read >= 2.30 log10 and the positive
# band runs ~2.3-4 log10, i.e. the surviving mass is the protected
# compartment measured directly. Two-order span, so the draw is
# log-uniform; it lands in hand_protected_pending_by_pathogen and settles
# over HAND_PROTECTED_SEQUESTER_HOURS_RANGE rather than at the visit
# instant. Grade B (magnitude), the band is the same Liu 2013 dataset
# the hand target comes from. Origin: T.
HAND_PROTECTED_SEQUESTER_GEC_RANGE = (50.0, 3200.0)
# Per-hour inactivation of the protected compartment, drawn once per
# infection: sheltered sites lose virus at a fraction of the fingertip-pad
# rate HAND_INACTIVATION_RATE_PER_HOUR_RANGE carries -- nail folds and
# creases hold material against the desiccation that drives pad
# inactivation. No dedicated under-nail survival series retrieved, so the
# interval is declared an order below the pad rate. Grade C. Origin: Ab.
HAND_PROTECTED_INACTIVATION_PER_HOUR_RANGE = (0.01, 0.06)
# NORO-HAND-CARRIAGE-01: the protected sites are not filled at the
# contaminating instant -- fresh material works into subungual folds and
# creases through handling over days, so the measured sequester draw is
# queued and settles at this per-infection timescale. McNeil et al. 2001
# (Clin Infect Dis 32:367, DOI 10.1086/318488): potential-pathogen
# colonization beneath artificial nails rose from 21% positive on day 1
# to 71% on day 15; McGinley 1988 (J Clin Microbiol, DOI
# 10.1128/jcm.26.5.950-953.1988) the subungual space holds a standing
# ~10^5-CFU reservoir. No series measures a mass-accretion rate (?nr),
# so the settling time is declared order-days, centred on 48 h. Grade C.
# Origin: Ab (McNeil positivity series).
HAND_PROTECTED_SEQUESTER_HOURS_RANGE = (24.0, 72.0)
# Defecation events per day: the frequency at which a faecally shedding host
# recontaminates its own hands, and so the only quantity through which symptom
# status reaches the faecal-hand-fomite-food chain. Two arms, because that is
# what the symptom axis changes; the per-event hand load is the same measured
# Liu ceiling in both. Applies only to a profile that declares
# ``stool_events_per_day``; a profile without it keeps the continuous
# relaxation this pair replaces.
#
# Non-diarrhoeal arm: US adults reporting normal bowel habits, 95.9% between 3
# and 21 bowel movements per week = 0.43-3.0/day, with once daily the single
# most common habit and only 40% of men / 33% of women on a regular 24 h cycle.
# Interval: 0.43-3.0/day; Shape: U. Mitsuhashi et al. 2017, Am J Gastroenterol
# (NHANES 2009-2010, N=4,775), and Heaton et al. 1992, Gut (N=1,897 prospective
# diaries). Grade B: general adult population standing in for a passenger
# complement. Origin: Ab.
BASELINE_STOOL_EVENTS_PER_DAY = 1.0
# Diarrhoeal arm: adults presenting with acute gastroenteritis, mean stool
# frequency 5.63 +/- 1.43/day at presentation falling to 1.65 +/- 0.65/day by
# day 7. Interval: 3.0-8.5/day, floored at the >=3 unformed stools/24 h that
# *defines* acute diarrhoea (the case definition Kirby et al. 2016 scored
# norovirus challenge subjects against) and ceilinged at mean + 2 SD; Shape: U.
# Patel et al. 2025, BMC Nutrition (MAESTRO, 683 AGE patients, 239 sites,
# India). Grade C: mixed-aetiology care-seeking AGE under probiotic treatment,
# not norovirus-confirmed and not a community cohort, so the arm is swept
# rather than asserted. Origin: Ab. No norovirus-specific stools-per-day
# distribution was retrieved; the challenge literature reports the case
# definition and total stool weight, not an event rate (Atmar 2008, Kirby
# 2016), and a case-definition threshold is not a mean.
DIARRHOEAL_STOOL_EVENTS_PER_DAY = 5.63
# Feature names any enteric profile may use for the diarrhoeal phase feature.
DIARRHOEAL_PHASE_FEATURES = frozenset({
    "watery_diarrhea", "diarrhea", "bloody_diarrhea",
})
# Per-act handwash log10 reduction on carried hand load, [mean, sd, low,
# high]. Authored inside the fomite-chain corridor (the chain's "efficacy
# from the same source" as its Rusin/Julian/Wilson legs); bounded from
# above by Tuladhar 2015's infectious-MNV1 finger-pad intervals (soap
# [2.6, 3.4], alcohol rub [1.3, 4.3] log10) — the shipped mean sits below
# both, the direction expected for RNA copies vs infectious titre.
# Grade C declared; no primary reading of this exact tuple.
HAND_HYGIENE_EFFICACY_LOG10 = (1.06, 0.54, 0.0, 1.89)
HAND_HYGIENE_RATE_PER_HOUR_DEFAULT = 0.0
NON_EATING_MOUTH_CONTACTS_PER_HOUR = (2.9, 2.5)
EATING_MOUTH_CONTACTS_PER_HOUR = (7.7, 4.1)
# Measured shared-surface touch rates, contacts per hour. These are
# public/shared-surface rates, not all-surface rates: the studies separate
# touches of one's own belongings from touches of shared fomites, and only the
# latter drive fomite transmission.
SURFACE_CONTACTS_PER_HOUR = {
    # University dormitory primary shared surfaces, 10.4-25.4/h; midpoint.
    # Yuan et al. 2024, Building and Environment. Grade B.
    "cabin": 17.9,
    # Hotel lobby, 627 touches by 324 people over 30 h.
    # Ackerley et al. 2023/2025. Grade B, and the only hospitality field study.
    "public": 21.0,
    # Restaurant diners, public-surface contacts. Jin et al. 2022, IJID
    # (a norovirus surface-transmission study). Grade B.
    "dining": 42.8,
    # Restaurant staff, public-surface contacts. Jin et al. 2022. Grade B.
    "galley": 545.4,
    # Crew eating; diner rate applies to the eater, not the server.
    "crew_mess": 42.8,
    # No restroom touch-rate measurement exists; the shared public-surface
    # rate (Ackerley 2023/2025, above) is the declared stand-in.
    # Grade C (declared, borrowed class rate). Origin: n/a.
    "sanitary": 21.0,
}
# Same restaurant, same study, same hour: staff touch shared surfaces 12.7x
# more than diners do. Touch rate is a property of the activity, not the room,
# so it is the shift that carries this rate: a food employee working its
# service zone, not any crew member present in one (a crew member eating in
# the crew mess is a diner, and takes the diner rate).
CREW_SERVICE_SURFACE_CONTACTS_PER_HOUR = 545.4
# Denominator of the fomite pickup model: the pool's mass enters a pickup only
# as the areal density mass/area, so these are what converts a zone's pool into
# a surface concentration. No retrieved source reports the summed high-touch
# area of any room (register null ∅nr; ∅lit for cruise zone classes), although
# item sets, per-item areas and total room surface are each measured -- see
# docs/literature/consensus_tranche_45_high_touch_area.md, which derives a
# Grade C envelope from them. Every entry here is a declared assumption;
# nothing from that envelope is adopted.
# No source: declared assumption. Grade C. Origin: n/a.
# The density is uniform over the zone: a pool gain deposited by one event is
# available at the same concentration to every touch anywhere in the zone.
HIGH_TOUCH_AREA_M2 = {
    "cabin": 1.5,
    "dining": 8.0,
    "public": 6.0,
    "galley": 10.0,
    "crew_mess": 4.0,
    # Fallback for a sanitary zone that declares no floor_area_m2 to scale
    # SANITARY_HIGH_TOUCH_AREA_M2_PER_WC from: a whole-zone single-fixture
    # head, i.e. one water closet's hardware. Same Grade C
    # declared-assumption class as the rest of this table. Origin: n/a.
    "sanitary": 0.5,
}

# Fraction of high-touch objects actually cleaned in a daily housekeeping
# pass. Covert fluorescent-marker audit of 8,344 objects in 273 public
# restrooms on 56 cruise ships: 37% cleaned daily (range 4-100%, 95% CI
# 29.2-45.4%). Carling et al. 2009, Clin Infect Dis 49:1312. Direct
# measurement of this quantity in this setting. Grade A.
ROUTINE_CLEANING_COVERAGE = 0.37

# Log10 reduction of norovirus on a hard surface per cleaning event, over the
# objects actually cleaned. Midpoint of the two definition-matched
# measurements: 1.0 for a single liquid-soap or 250-ppm-chlorine wipe of
# hNoV on stainless steel (Tuladhar et al. 2012, lab carrier test) and 1.57
# for targeted hygiene wipes and sprays measured with a viral tracer in a
# hotel lobby (Spitzer et al. 2025, Int J Hyg Environ Health 267:114586 —
# field, hospitality). Midpoint of the two, stated as such. Grade B.
ROUTINE_CLEANING_LOG10_REDUCTION = 1.29

# Housekeeping passes per day. One pass is the denominator of Carling's
# "cleaned on a daily basis". Grade B.
ROUTINE_CLEANING_EVENTS_PER_DAY = 1.0

# Log10 reduction of the hypochlorite step of outbreak-response disinfection.
# 5,000 ppm sodium hypochlorite on a fecally soiled stainless steel surface
# reduces norovirus surrogates by 3 log10 at >=3 min contact (Park et al.
# 2011, Foodborne Pathog Dis 8:1005); 1,000-5,000 ppm for 60 s gives 2.5-3.1
# log10 GEC on soiled steel (Escudero-Abarca et al. 2022, J Appl Microbiol).
# Grade B.
OUTBREAK_DISINFECTION_STEP_LOG10_REDUCTION = 3.0

# Outbreak response is a two-step procedure: detergent preclean, then
# hypochlorite (Dancer 2014; Park et al. 2011 both recommend precleaning to
# drop the organic load first). The field reports two-step efficacy additively
# in log10, and that additivity is an assumption, not a measurement. Grade C.
OUTBREAK_DISINFECTION_LOG10_REDUCTION = (
    ROUTINE_CLEANING_LOG10_REDUCTION + OUTBREAK_DISINFECTION_STEP_LOG10_REDUCTION
)

# Fraction of high-touch objects reached by an outbreak-response pass. Not
# measured on ships. The only measured effect of supervision and feedback on
# cleaning thoroughness is 34% -> 53% in two hospitals (Murphy et al. 2011,
# Healthcare Infection, fluorescent marker), a relative factor of 1.56, which
# applied to Carling's 37% baseline gives 0.58. Inferred across settings, and
# it must be swept rather than asserted. Grade C.
OUTBREAK_CLEANING_COVERAGE = 0.58

# Outbreak-response disinfection passes per day on public-area hand-contact
# surfaces. VSP 2018 Operations Manual §9.1.1.1.1 "Continuous Disinfection
# (41)" requires, at >=2% AGE, cleaning/disinfecting the hand-contact
# surfaces of all public areas "on a continuous basis while passengers
# and/or crew are circulating", "without interruption along a logical
# route by deck, venue, and area". VSP specifies no circuit time, so the
# per-surface revisit rate is NOT sourced: this is a declared assumption of
# an hourly circuit, and it is deliberately the value that preserves the
# pre-repair public-area behaviour at 1-hour epochs, so the metering change
# is the defect fix and nothing else. Grade C. Origin: Tr.
# https://www.cdc.gov/vessel-sanitation/media/files/vsp_operations_manual_2018-508.pdf §9.1.1.1
OUTBREAK_CLEANING_EVENTS_PER_DAY = 24.0

# Outbreak-response cabin passes per day. VSP 2018 Operations Manual
# §9.1.1.1.2 "Cabin Cleaning (41)": "Cabins that house passengers or crew
# with AGE must be cleaned and disinfected daily while the occupants are
# ill." The regulator's own prescription for this setting. Grade A.
# Origin: Tr. Same manual, §9.1.1.1.
OUTBREAK_CABIN_CLEANING_EVENTS_PER_DAY = 1.0
# Per-sample emesis titre is the identified quantity: Kirby et al. 2016's
# cumulative shed is titre x volume summed over positive samples, and Table 3
# reports per-subject positives-only sample means. Titre is a host property,
# drawn log-uniform once per illness; volume is drawn per episode. The
# interval spans the two strains the paper's own Results decline to
# distinguish (GII.2 Snow Mountain 1.6e5 vs All GI 8.0e5 GEC/mL, p = 0.36),
# declared as genotype uncertainty -- no GII.4 emesis measurement exists. The
# 2-subject GII.1 Hawaii pilot (5.0e3) is excluded from this span exactly as
# the paper excludes it from every genogroup comparison.
# Kirby et al. 2016, PLoS ONE 11(4):e0143759, Table 3. Grade B (surrogate
# genotype). Origin: T3.
EMESIS_TITRE_GEC_PER_ML_RANGE = (1.6e5, 8.0e5)
# A host below the detectable-episode threshold is not virus-free -- it is a
# censored interval. Upper bound: Ge et al. 2023's stated challenge-study
# assay LOD, 1.5e4 GEC/g by immunomagnetic-capture RT-PCR
# (doi:10.3201/eid2907.230117), with Kirby's 1 g = 1 mL proxy. Lower bound:
# the lowest emesis titre the literature measures at all, the Hawaii pilot's
# 5.0e3 GEC/mL. Grade C declared inference bounded by two measured numbers.
# The Hawaii pilot is excluded from the detectable span above because the
# paper excludes it from genogroup comparisons; it anchors this floor because
# "lowest titre ever measured" is a different claim than "genogroup-typical
# titre", and the two are consistent.
EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE = (5.0e3, 1.5e4)
# Detectable-illness threshold read directly off Kirby et al. 2016 Fig 1: of
# the subjects who vomited once (7) or twice (2), every one was
# virus-negative; every subject with 3+ events was positive. Grade B.
# Origin: F1.
EMESIS_DETECTABLE_MIN_EPISODES = 3
# Registered Grade-B episode-threshold interval [2, 3] from Kirby et al. 2016
# Fig 1 (ADV-013); undocumented k = 1 is retired from active defaults.
EMESIS_DETECTABLE_MIN_EPISODES_REGISTERED_RANGE: tuple[int, int] = (2, 3)
# Fraction of subjects vomiting exactly once, measured 32% (Kirby et al. 2016
# Table 2 / Results, "32% of subjects only vomiting once"). The episode count
# is drawn from a truncated geometric on EMESIS_EPISODES_RANGE solved to
# reproduce this fraction, so there is no free shape knob. Grade B. Origin: T2.
EMESIS_SINGLE_EPISODE_FRACTION = 0.32
# Vomitus volume per episode from Tung-Thompson et al. 2015 and Booth & Frost
# 2019; measured range, evidence grade B. Drawn log-uniform per episode at
# emission time and multiplied by the host's per-illness titre to make the
# episode load -- Kirby's own arithmetic (titre x volume summed over positive
# samples).
EMESIS_VOLUME_ML_RANGE = (50.0, 800.0)
# Emesis events per subject, 1-7 with mode 1 (Kirby et al. 2016, Tables 2-3);
# measured count, evidence grade B. The count is drawn from a truncated
# geometric solved against EMESIS_SINGLE_EPISODE_FRACTION -- see
# emesis_episode_weights -- not a discrete uniform (which would put 14.3% at
# one event against the measured 32%).
EMESIS_EPISODES_RANGE = (1, 7)
# Aerosol fraction from Tung-Thompson et al. 2015 surrogate measurements;
# evidence grade B.
EMESIS_AEROSOL_FRACTION_RANGE = (7.2e-7, 2.67e-4)
# Forward/lateral deposition footprint from Booth 2014 and Booth & Frost 2019;
# measured geometry, evidence grade B.
EMESIS_DEPOSITION_AREA_M2 = 7.8

# EMESIS-PLUME-01: coarse event-moment exposure geometry. Tranche 58 licenses
# a local footprint and an outer splash envelope, but no concentration,
# distance kernel, receiving volume, removal constant, or pulse duration.
# These are therefore declared sweep-axis values, not measurements. Booth's
# 1.2 m x 1.6 m main-bulk rectangle and 7.8 m2 outer decontamination
# footprint are measured floor geometry (Grade B, origin R/Ab); conversion
# to receiving volumes uses a declared 1.5 m breathing/mixing height, making
# the volumes themselves Grade C composite declarations. The adjacent ring
# volume is the outer shell, not the whole footprint. The 15 min pulse is the
# midpoint of a declared [5, 30] min pre-cleanup/avoidance window; tranche 58
# found no measurement of that window.
EMESIS_EVENT_PLUME_MODES = frozenset({"event_pulse"})
DEFAULT_EMESIS_EVENT_PLUME_MODE = "event_pulse"
DEFAULT_EMESIS_EVENT_PLUME_PULSE_MINUTES = 15.0
EMESIS_EVENT_PLUME_BREATHING_HEIGHT_M = 1.5
EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3 = (
    1.2 * 1.6 * EMESIS_EVENT_PLUME_BREATHING_HEIGHT_M
)
EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3 = (
    EMESIS_DEPOSITION_AREA_M2 - 1.2 * 1.6
) * EMESIS_EVENT_PLUME_BREATHING_HEIGHT_M

# ── Caregiver response (NORO-CAREGIVER-01) ───────────────────────────────
# The family member, spouse or steward who rushes towards an emesis event
# to clean it up: a discrete high-dose exposure plus the discovery moment
# the case enters the report channel.
# P(party/cabin responder answers an event): uniform per-episode draw.
# Origin D, grade C — no published cleanup-response propensity (empty
# literature, two Consensus phrasings, 2026-10-02); declared.
CAREGIVER_RESPONSE_PROBABILITY = (0.40, 0.90)
# P(crew fallback answers when no party responder does): uniform.
# Origin D, grade C — the VSP operations manual requires immediate
# cleanup and disinfection of vomiting incidents (VSP 2018), but field
# compliance rates are unmeasured; declared.
CAREGIVER_STEWARD_RESPONSE_PROBABILITY = (0.60, 0.95)
# Surface→hand contacts during one cleanup event: integer uniform [9, 34].
# Origin R, grade B — Overbey et al. 2021, J Hosp Infect
# (doi:10.1016/j.jhin.2021.08.006): observed fomite contacts per entry
# into a soiled patient room by environmental service workers.
CAREGIVER_CLEANUP_CONTACTS = (9, 34)
# P(the responder carries the case to medical attention on first
# contact): uniform. Origin D, grade C — bounded below by community AGI
# care-seeking fractions (US 19-20%, France 33%, China 50%) and capped
# near Wikswo 2011's realised capture of ~0.60.
CAREGIVER_REPORT_PROBABILITY = (0.20, 0.70)

# ── CAREGIVER-V1 additions (docs/proposals/caregiver_v1_spec.md §5) ───────
# Every cell below is a Grade C declaration — intervals are boxes, not fits.
#
# U-shaped care-eligibility on host age: children and the elderly draw care,
# the working-age adult draws least. Direction supported for the child end
# by Balachandran 2023 (household AGE analysis, n=570 primary cases):
# secondary transmission aOR 2.2 when the case was <5y, aOR 3.3 at 5-17y —
# Grade B direction, Origin T; the elderly end is inferred from
# frailty/dependency and flagged as the weaker half.
CAREGIVER_AGE_BAND_MULTIPLIERS = {
    "child": 1.5,
    "adult": 1.0,
    "elderly": 1.25,
}
# Responder-side draw weights: within a family party the capable adult
# tends, a child cannot respond, and the elderly spouse answers at reduced
# weight — still nonzero, so an elderly-only pair still draws care.
# Grade C declared (spec §11.6; no measured responder-age table exists).
CAREGIVER_RESPONDER_AGE_WEIGHTS = {
    "child": 0.0,
    "adult": 1.0,
    "elderly": 0.5,
}
# Steward cleanup discount on the responder's own exposure: gloves and the
# documented vomitus-cleanup procedure attenuate both fomite pickup and the
# hand→mouth term on the steward's visit; the family responder improvises
# at 1.0. The duty exists (VSP vomitus-cleanup SOP); the dose discount it
# produces is unmeasured — Grade C declared. Origin: Tr.
CAREGIVER_STEWARD_PROTECTION_FACTOR = (0.3, 0.7)  # central 0.5
# R2 `tending` — the course-bound family caregiver (respiratory pathogens).
# P(a primary caregiver is designated at symptom onset), age-banded.
# Grade C — admits "no one steps up".
CAREGIVER_TENDING_RESPONSE_PROBABILITY = (0.50, 0.90)
# Co-presence share upgrade on the designated pair: the share a bedside
# attendant reaches vs an ordinary berth-mate. Bounded ABOVE by the check,
# not fitted to it — Kordsmeyer 2022 infected cabin-mate aOR 3.27
# [0.97-11.07] (Grade B, Tr) is the total cabin-mate risk the repaired
# structure must reproduce. Grade C declared, central 2.0.
CAREGIVER_TENDING_COPRESENCE_MULTIPLIER = (1.5, 3.0)
# Tending hours per symptomatic day. Grade C — no shipboard tending-time
# measurement exists; a declared field gap, not an invented number.
CAREGIVER_TENDING_HOURS_PER_DAY = (2.0, 6.0)
# P(the attendant's evidence reaches medical attention), per designation.
# Grade C — DP passengers reached the medical centre through attendants and
# companions, not only self-assessment; the interval centres "a tended case
# reports more readily than a self-assessed one", consistent with the
# shipboard-capture bound used for noro's ceiling.
CAREGIVER_TENDING_REPORT_PROBABILITY = (0.30, 0.70)
# R3 `service` — crew deliveries to a confined host.
# One near-field/droplet contact of 5 minutes per delivery; the ~3/day cadence
# comes from the host's Meal tokens rather than a declared count — the SOP
# re-routes those tokens to the cabin and R3 attaches the crew contact the
# re-route never created. Grade C — nobody has timed a cabin meal drop; a
# declared field gap (the HIGH_TOUCH_AREA_M2 sense).
CAREGIVER_SERVICE_EPISODE_MINUTES = 5.0
# The door-drop contact discount on that episode: the steward is masked,
# does not enter the cabin, and touches nothing the cleanup role would
# reach — a posture strictly more protected than R1's gloved hands-on
# cleanup, so the declared interval sits strictly below
# ``CAREGIVER_STEWARD_PROTECTION_FACTOR`` (0.3, 0.7). Nobody has measured
# a door-drop dose discount — Grade C declared, the
# ``CAREGIVER_SERVICE_EPISODE_MINUTES`` sense. Origin: Tr.
CAREGIVER_SERVICE_CONTACT_FACTOR = (0.05, 0.3)
# P(the steward's delivery reports the case), per delivery. Grade C — a
# door-drop is weaker discovery than tending; strictly below R2's floor.
CAREGIVER_SERVICE_REPORT_PROBABILITY = (0.10, 0.40)
# Emetic-side service pickup: the surface contacts the steward takes off
# the host's cabin emesis deposits during the drop — the emetic-pathogen
# equivalent of the near-field episode (noro has no continuous emission to
# stand in). Grade C declared, same field gap.
CAREGIVER_SERVICE_TOUCHES = (1, 3)

# Deck-to-deck height, used only to convert a zone's declared air volume into
# a deck area. 2.8 m is the deck height assumed throughout a statistical
# preliminary-design study of 21 parent cruise ships (Bruce, "Cruise Ship
# Preliminary Design: The Influence of Design Features on Profitability",
# Univ. of New Orleans thesis 1914, 2014 — staterooms and machinery spaces
# alike). Design practice for this ship type, not a measurement of any zone
# in this model: Grade C. Origin: Sec.
# Multi-deck public rooms (theatres, atria) are one zone here, so their floor
# area is understated and their touchable share correspondingly overstated --
# the error is in the conservative direction.
PASSENGER_DECK_HEIGHT_M = 2.8

# Public head geometry. Floor area is a declared assumption: a 0.9 x 1.5 m
# water-closet stall footprint doubled to carry the handwashing and
# circulation share. Nobody has measured ship head floor area. It is deck
# plan only -- fomite transfer runs on SANITARY_HIGH_TOUCH_AREA_M2_PER_WC,
# not on this footprint.
# Grade C (declared). Origin: Tr (VSP/IPC fixture dimensions).
SANITARY_FLOOR_AREA_M2_PER_WC = 2.7
# High-touch hardware per water closet: tap set, flush actuator, stall latch
# and door hardware. This is the same declared-assumption class as the rest
# of HIGH_TOUCH_AREA_M2 -- a hardware area, NOT a footprint: a head's
# floor_area_m2 is its deck plan and touching it transfers nothing. Sized so
# a single-fixture head sits below a stateroom's 1.5 m2 (whose high-touch set
# includes its own toilet and fittings) and a ten-fixture block sits just
# under a public space's 6.0 m2.
# Grade C (declared). Origin: n/a.
SANITARY_HIGH_TOUCH_AREA_M2_PER_WC = 0.5
# Accommodation deckhead height; MLC 2006 Standard A3.1.6 sets a 2.03 m
# headroom floor and 2.3 m is ship-typical.
# Grade C (declared, above a regulatory floor). Origin: Tr (MLC A3.1.6).
SANITARY_CEILING_HEIGHT_M = 2.3
# Public toilet room exhaust per water closet, intermittent operation:
# 70 cfm = 118.9 m3/h. Interval: 50-70 cfm (continuous vs intermittent);
# the higher rate is taken because a cruise head has periods of heavy use,
# which is the condition the table names for it.
# ASHRAE 62.1 Table 6-5. Grade B (land-side public toilet). Origin: T6-5.
SANITARY_EXHAUST_M3H_PER_WC = 118.9
# En-suite stateroom negative-pressure wet-unit bathroom compartment (ADV-116;
# ISO 7547 / USPH VSP / ASHRAE 170): ~4.0-5.0 m^3 prefabricated wet unit
# mechanically exhausted overboard at 118.9 m^3/h (~26.42 ACH) with door
# undercut make-up air flowing *into* the wet unit -> 0 direct dump into
# sleeping-cabin living air under default wet-unit exhaust containment.
CABIN_WET_UNIT_VOLUME_M3 = 4.5
CABIN_WET_UNIT_EXHAUST_M3H = SANITARY_EXHAUST_M3H_PER_WC
DEFAULT_FLUSH_CABIN_WET_UNIT_EXHAUST = True
# Bathroom dwell time, mean, no queuing; 502 users of male, female and
# accessible bathrooms at a North American airport. Female facilities ran
# 22% longer. Shape: point (no range reported).
# Gwynne et al. 2019, J Building Engineering. Grade B (public transport hub).
# Origin: Ab.
SANITARY_DWELL_SECONDS = 155.0
SANITARY_DWELL_FEMALE_MULTIPLIER = 1.22
# Voiding frequency, healthy adult males, 3-day voiding diary, n=935:
# median 6 voids daily and 0.5 nightly. Defecation is not added here -- the
# existing sourced stool_events_per_day draw is rerouted to the same
# resolution rather than duplicated.
# Chung et al. 2009, J Urol. Grade B (healthy adults, not shipboard).
# Origin: R.
SANITARY_VOIDS_PER_DAY = 6.0
SANITARY_VOIDS_PER_NIGHT = 0.5

# Mean stool mass per defecation event, adults. Rose et al. 2015
# (Crit Rev Environ Sci Technol), via the exposure arithmetic in
# Boles et al. 2021. It multiplies the profile's own shedding curve
# (copies/g), so a flush inherits the profile's titre, host multiplier
# and strain multiplier rather than a second, incommensurable titre.
# Grade B. Origin: Sec.
FLUSH_STOOL_MASS_G = 107.0
# Formed solid stool vs liquid watery diarrhoea toilet-flush dispersion ratio
# (ADV-013; Barker & Jones 2005, J Appl Microbiol 99:339-347; Best et al. 2012,
# J Hosp Infect 80:1-5): watery diarrhoea suspends completely in bowl water
# (1.0), whereas formed solid stool (asymptomatic, presymptomatic, convalescent,
# or vomiting-only hosts) elutes only from its outer boundary layer (1.5-2.0
# log10 lower flush droplet/aerosol dispersal, i.e. [10^-2.0, 10^-1.5];
# remaining copies enter blackwater). Ad-hoc unregistered point 0.02 retired in
# favour of the exact log10 midpoint 10^-1.75 (~0.01778) of the registered
# Grade-B span, overridable inside the span via
# ``transmission.formed_stool_bowl_dispersion_fraction``.
FORMED_STOOL_BOWL_DISPERSION_FRACTION_RANGE: tuple[float, float] = (
    0.01,
    math.pow(10.0, -1.5),
)
FORMED_STOOL_BOWL_DISPERSION_FRACTION: float = math.pow(10.0, -1.75)
# Aerosolised fraction of the bowl load per flush. The two primary
# measurements disagree by four to five decades because they measure
# different fractions: Johnson et al. 2013 (flushometer, fluorescent-
# microsphere surrogate, settled droplets excluded -> droplet nuclei
# only) gives ~1e-9 to 8e-8; Boles et al. 2021 (murine norovirus
# surrogate, RT-ddPCR, 0.15 m above the rim) back-calculates to ~1e-4
# to 1e-3. Neither refutes the other, and cruise-ship vacuum systems
# have no virus measurement at all, so no point value is adopted: the
# frozen span is swept (docs/norovirus/flush_aerosolisation_v1.md).
# Grade C. Origin: T2-3 (Johnson) / Sec (Boles back-calculation).
FLUSH_AEROSOL_FRACTION_BOUNDS = (1e-9, 1e-3)
DEFAULT_FLUSH_AEROSOL_FRACTION = 0.0  # off
# Fraction of bowl viral copies deposited per 100 cm2 of adjacent toilet
# fixture surface per flush (ADV-008 / NORO-FOMITE-FLUSH-PARK-01).
# Measured quantity: MS2 coliphage PFU recovered per 100 cm2 of toilet seat
# divided by seeded bowl PFU across single flushes.
# Primary evidence span: Goforth et al. 2024 (Am J Infect Control 52(2):141-146,
# DOI 10.1016/j.ajic.2023.11.020, Table 1) reports 10^-8.79 to 10^-5.18 on
# home siphonic toilet seats (median ~10^-6.75, lid up/down indistinguishable)
# and 10^-3.90 to 10^-3.65 on commercial lidless flushometer seats; Sassi et al.
# 2018 (Am J Infect Control 46(5):507-511, DOI 10.1016/j.ajic.2017.11.005, via
# Li et al. 2023 DOI 10.1021/acsestwater.2c00521) reports 3.4e5 PFU on seat from
# 1e12 PFU bowl load (10^-6.47 per 100 cm2) and <1 PFU/100 cm2 at 1e6 PFU bowl
# (<10^-6 bound).
# Default value: 10^-6.985 (~1.035e-7 per 100 cm2), the un-tuned log10 midpoint
# of Goforth 2024 Table 1's home/residential toilet seat span [-8.79, -5.18]
# (closest low-volume analogue to EPA 842-R-07-005 1.14 L cruise vacuum toilets,
# distinct from commercial flushometers). Zero tuning to Park 2015, VSP, or
# Explorer; the full frozen span [10^-8.79, 10^-3.65] is swept in validation.
# Grade B on MS2 surrogate PFU per 100 cm2 per flush; Grade C on MS2-to-
# norovirus partition transfer and vacuum-toilet geometry. Origin: T1/R.
FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS = (
    10.0 ** -8.79,
    10.0 ** -3.65,
)
DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2 = 10.0 ** -6.985
# Reference swab area (100 cm2 = 0.01 m2) matching Goforth 2024 / Sassi 2018.
FLUSH_SURFACE_REF_AREA_M2 = 0.01
# Fixture classes receiving direct flush plume fallout (Abney et al. 2021,
# DOI 10.1111/jam.15121; Park et al. 2015, DOI 10.1128/aem.01657-15 seat
# 700 cm2; Gerba et al. 2025, DOI 10.3390/hygiene5030027 flush handle 10 cm2).
FLUSH_SURFACE_TARGET_CLASSES: tuple[str, ...] = (
    "toilet_seat",
    "flush_actuator",
)

# Sweep axis over the declared HIGH_TOUCH_AREA_M2 / per-WC sanitary hardware
# assumption, multiplied onto ``_fomite_surface_area``'s single choke point so
# the pickup denominator, the emesis ``touchable_fraction``, the EmesisPatch
# area and the surface-swab density denominator all move together: the sweep
# asks "what if the hull has s times the high-touch hardware we declared".
# This is not a sourced constant -- 1.0 is the shipped declaration and the
# axis adopts nothing. The axis exists because the high-touch area per room
# has never been measured directly, while the *enumerated item count* per
# room (Huslage 2010: 5 objects; Murphy 2011: 7 predefined HTOs; Heo 2023:
# 38 items; Carling 2009: 8,344 objects over 273 ship restrooms; Lei 2017:
# 422 surfaces in a 21-row 737 economy cabin) and the *per-fomite swabbed
# area* distribution (Zambrana 2023: 26% of 275 datasets <50 cm2, 23%
# 50-100 cm2, 12% >100 cm2; Gerba 2025: 10 cm2 flush handle to 385-500 cm2
# floor) bound it from below, and measured total room object-surface
# inventories bound it from above (Manuja 2019: 22 rooms, S/V 3.2 +/- 1.2
# m-1 with contents; Hodgson 2005: 33 rooms).
# The map form (``high_touch_area_scale_by_zone_class``) is the same axis
# per zone class and adopts nothing either: it exists because the declared
# table is per-zone-class while the enumerated inventories scale with items
# and occupants, so the two differ by a class-dependent factor.
# Grade C (declared assumption axis). Origin: sweep (NORO-HIGH-TOUCH-AREA-01).
DEFAULT_HIGH_TOUCH_AREA_SCALE = 1.0  # shipped declaration; absent = 1.0
# Guard against a typo'd sweep arm, not a physical claim: two decades on
# either side of the declaration comfortably covers any defensible hardware
# inventory and refuses nonsense without pretending to know the bound.
HIGH_TOUCH_AREA_SCALE_BOUNDS = (0.01, 100.0)


VOMITING_AXIS = "vomiting"
DIARRHOEA_AXIS = "diarrhoea"


def _age_band_multiplier(
    dose_response: dict[str, Any],
    agent: Any,
    profile: dict[str, Any] | None = None,
) -> float:
    """The host's age-graded susceptibility multiplier; exactly 1.0 unarmed.

    ``dose_response.susceptibility_by_age_band`` is an exact-label lookup, as
    the incubation host factors and the severity ladder are: a host whose band
    the profile does not name — or a minimal host that carries no band —
    multiplies by 1.0 rather than reading a pooled value, because no
    population config in this repository states a numeric span for its named
    bands that a pooled fallback could be justified from.
    ``"by_age_band"`` (or omitted) applies the declared map; retired
    ``susceptibility_age_mode: "flat"`` fails closed with ValueError.
    """
    raw_age_mode = (profile or {}).get("susceptibility_age_mode")
    if raw_age_mode is not None and raw_age_mode != "" and str(raw_age_mode) != "by_age_band":
        raise ValueError(
            f"susceptibility_age_mode={raw_age_mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'by_age_band' is supported",
        )
    by_band = dose_response.get("susceptibility_by_age_band") or {}
    if not by_band:
        return 1.0
    band = str(getattr(agent, "age_band", "") or "")
    value = by_band.get(band) if band else None
    return float(value) if value is not None else 1.0


def has_symptom_axis(inf: dict[str, Any], axis: str) -> bool:
    """Whether one infection record carries a symptom axis.

    A record with no drawn axes carries every feature its phase declares, so a
    profile that declares no axis probabilities behaves as it did before the
    axes existed.
    """
    axes = inf.get("symptom_axes")
    if not isinstance(axes, dict):
        return True
    return bool(axes.get(axis, True))


def draw_symptom_axes(
    inf: dict[str, Any],
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> None:
    """Draw which symptom classes one symptomatic host expresses.

    Vomiting and diarrhoea are independent observables in the challenge
    literature, not two labels for one severity: 72% of symptomatic GII.2
    subjects vomited (70% GI.1), and of those who vomited 50% also met the
    diarrhoea case definition (57% GI.1). Kirby et al. 2016, PLoS ONE
    (DOI 10.1371/journal.pone.0143759), Tables 1-2; human challenge subjects,
    Grade B for an adult passenger complement, origin Tn. A symptomatic host
    that does not vomit met the illness definition through diarrhoea, so the
    diarrhoea share of non-vomiters defaults to 1: that is the case definition
    closing the classes, not a measurement, and a profile may declare it.

    A profile declaring no ``symptom_axis_probabilities`` draws nothing and
    consumes no RNG.
    """
    shares = profile.get("clinical_presentation", {}).get(
        "symptom_axis_probabilities",
    )
    if not isinstance(shares, dict):
        return
    vomits = bool(rng.random() < float(shares.get("vomiting", 1.0)))
    key = (
        "diarrhoea_given_vomiting" if vomits
        else "diarrhoea_given_no_vomiting"
    )
    diarrhoea = bool(rng.random() < float(shares.get(key, 1.0)))
    inf["symptom_axes"] = {
        VOMITING_AXIS: vomits,
        DIARRHOEA_AXIS: diarrhoea,
    }


@lru_cache(maxsize=None)
def emesis_episode_weights(low: int, high: int) -> tuple[float, ...]:
    """Truncated-geometric episode-count weights on ``low..high``.

    The distribution is P(K=k) proportional to q^(k-1), with q solved by
    bisection from the measured single-episode share
    ``EMESIS_SINGLE_EPISODE_FRACTION`` -- on 1..7, (1-q)/(1-q^7) = 0.32 gives
    q ~= 0.708 and E[K] ~= 2.75. The measured input is the fraction; q is
    derived from it, so there is no free shape knob. Deterministic, consumes
    no RNG.
    """
    n = int(high) - int(low) + 1
    target = EMESIS_SINGLE_EPISODE_FRACTION
    lo, hi = 0.0, 1.0
    for _ in range(200):
        q = 0.5 * (lo + hi)
        single = (1.0 - q) / (1.0 - q**n) if q < 1.0 else 1.0 / n
        if single > target:
            lo = q
        else:
            hi = q
    q = 0.5 * (lo + hi)
    weights = [q**k for k in range(n)]
    total = sum(weights)
    return tuple(w / total for w in weights)


def _coerce_emesis_detectable_min_episodes(raw_min: Any, field_name: str) -> int:
    """Validate and normalize an emesis detectable-episode threshold (>= 1).

    Accepts Python ``int`` (excluding ``bool``) as well as finite whole-valued
    ``float`` (e.g. ``3.0``), matching JSON Schema ``"type": "integer"`` semantics.
    """
    if isinstance(raw_min, bool):
        raise ValueError(f"{field_name} must be an integer >= 1, got {raw_min!r}")
    if isinstance(raw_min, int):
        val = raw_min
    elif isinstance(raw_min, float) and math.isfinite(raw_min) and raw_min.is_integer():
        val = int(raw_min)
    else:
        raise ValueError(f"{field_name} must be an integer >= 1, got {raw_min!r}")
    if val < 1:
        raise ValueError(f"{field_name} must be an integer >= 1, got {raw_min!r}")
    return val


def draw_emesis_schedule(
    agent: Any,
    pathogen_id: str,
    profile: dict[str, Any],
    rng: np.random.Generator,
) -> None:
    """Draw onset-relative emesis times and the host titre, once per illness.

    Kirby et al. 2016's arithmetic is cumulative shed = titre x volume summed
    over positive samples: titre is a host property drawn once here, and the
    per-episode volume drawn at emission time multiplies it, so cumulative
    shed rises with episode count as Fig 1 measures instead of falling as
    1/K. Episode count comes from the truncated geometric solved to reproduce
    the measured 32% single-episode share; a host with fewer than
    EMESIS_DETECTABLE_MIN_EPISODES events is below the assay LOD -- a
    censored interval, not a zero -- and draws its titre from the censored
    range. A host whose drawn symptom axes exclude vomiting draws no
    schedule at all.
    """
    if not hasattr(agent, "emesis_episode_schedule_by_pathogen"):
        return
    if not has_symptom_axis(
        agent.infections.get(pathogen_id) or {}, VOMITING_AXIS,
    ):
        agent.emesis_episode_schedule_by_pathogen[pathogen_id] = []
        agent.emesis_titre_gec_per_ml_by_pathogen[pathogen_id] = 0.0
        agent.emesis_censored_below_lod_by_pathogen[pathogen_id] = False
        return
    phases = profile.get("clinical_presentation", {}).get("phases", [])
    emetic_phases = [
        phase for phase in phases if "vomiting" in phase.get("features", [])
    ]
    if not emetic_phases:
        agent.emesis_episode_schedule_by_pathogen[pathogen_id] = []
        agent.emesis_titre_gec_per_ml_by_pathogen[pathogen_id] = 0.0
        agent.emesis_censored_below_lod_by_pathogen[pathogen_id] = False
        return
    bounds = [
        (
            float(phase.get("dpi_min", 0)),
            float(phase["dpi_max"]) + 1.0
            if phase.get("dpi_max") is not None
            else float(profile.get("recovery_day", 3)),
        )
        for phase in emetic_phases
    ]
    window_start = min(start for start, _ in bounds)
    window_end = max(end for _, end in bounds)
    low, high = profile.get("emesis_episodes_range", EMESIS_EPISODES_RANGE)
    count = int(low) + int(rng.choice(
        len(emesis_episode_weights(int(low), int(high))),
        p=emesis_episode_weights(int(low), int(high)),
    ))
    schedule = rng.uniform(window_start, window_end, count)
    agent.emesis_episode_schedule_by_pathogen[pathogen_id] = sorted(
        float(age) for age in schedule
    )
    raw_min = profile.get(
        "emesis_detectable_min_episodes", EMESIS_DETECTABLE_MIN_EPISODES,
    )
    min_episodes = _coerce_emesis_detectable_min_episodes(
        raw_min, "emesis_detectable_min_episodes",
    )
    censored = count < min_episodes
    if censored:
        titre_key = "emesis_censored_titre_gec_per_ml_range"
        titre_default = EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE
    else:
        titre_key = "emesis_titre_gec_per_ml_range"
        titre_default = EMESIS_TITRE_GEC_PER_ML_RANGE
    titre_low, titre_high = profile.get(titre_key, titre_default)
    agent.emesis_titre_gec_per_ml_by_pathogen[pathogen_id] = math.exp(
        rng.uniform(
            math.log(float(titre_low)), math.log(float(titre_high)),
        ),
    )
    agent.emesis_censored_below_lod_by_pathogen[pathogen_id] = censored


# Deprecated names retained for import compatibility. The measured hand
# transfer chain above no longer uses these lumped factors.
FOMITE_PICKUP_PROBABILITY = 0.10
FOMITE_TRANSFER_FRACTION = 0.01
DECK_HEIGHT_M = 2.5
FOMITE_CONTACT_AREA_M2 = 2e-4

# Default surface decay rate, in the log10-per-day unit every source measures.
DEFAULT_SURFACE_DECAY_LOG10_PER_DAY = 0.301030


def surface_fraction_per_day(log10_per_day: float) -> float:
    """Convert a measured log10 reduction per day to the fractional daily loss the clock consumes."""
    return 1.0 - math.pow(10.0, -float(log10_per_day))

# Mean daily contacts, POLYMOD 8-country diary study (Mossong et al. 2008,
# PLoS Med; 7,290 diaries, 97,904 contacts; a contact is skin-to-skin or a
# two-way conversation of >= 3 words; distinct persons per day). Supersedes
# the avgR pool inherited from Korkin's Person.java. Grade C for this
# setting: a general European population, not a confined ship, and role- and
# activity-blind by construction. Kept as the whole-day reference and as the
# uniform control arm; CONTACT-ARCH-01 (``activity_contacts`` below) derives
# the draw from the schedule and the architecture instead when a run declares
# it. docs/literature/consensus_tranche_37_contact_architecture.md.
POLYMOD_CONTACTS_PER_DAY = 13.4

# CONTACT-ARCH-01: the contact draw as a property of the activity the schedule
# and the ship's architecture put a host in, not of the day. Each activity's
# rate is distinct partners per hour, declared by the run; there is no engine
# default for any of them because none is measured on a cruise ship under
# ordinary operations (Pung et al. 2022, Nat Commun 13:1956, is the only
# cruise sensor record and a COVID-era floor: passengers median 20 close
# contacts/day, crew 10; ~3 per >=1 h F&B visit). A run that enables the block
# must declare all eight. Absent, the uniform POLYMOD draw above runs on its
# old RNG path. docs/contact_architecture_spec.md.
CONTACT_ACTIVITIES: tuple[str, ...] = (
    "cabin",
    "corridor",
    "work_service",
    "work_other",
    "dining_table",
    "dining_venue",
    "leisure",
    "other",
)
# Refusal band on a declared per-hour rate, not an interval: the largest
# individual daily count in the institutional sensor record is 47.3 (Duval et
# al. 2018), so 30/h admits any measured rate and refuses a units error.
CONTACT_RATE_PER_HOUR_BOUNDS = (0.0, 30.0)
CONTACT_RATE_ROLES: tuple[str, ...] = ("passenger", "crew")

# CONTACT-ARCH-02: a visit's contacts saturate with dwell time. The per-hour
# rates above are measured over short dwells (Pung Fig. 2a: an F&B visit's
# close contacts plateau after >= 1 h), so a run may declare, per activity, a
# saturation time-scale tau in hours: the expected new contacts over a dwell
# of t hours is rate * tau * (1 - exp(-t / tau)), whose initial slope is the
# declared rate and whose plateau is rate * tau. An activity with no tau
# declared accrues at the constant rate, which is the tau -> infinity limit
# and the CONTACT-ARCH-01 path bit for bit. No tau is measured for any
# setting; each is a declared swept axis. Refusal band, not an interval: a
# visit cannot outlast a day of schedule.
CONTACT_SATURATION_HOURS_BOUNDS = (0.0, HOURS_PER_DAY)

# Defaults for density_dependent contact_mode (partial overrides merge onto these)
DEFAULT_DENSITY_CFG: dict[str, float] = {
    "reference_occupancy": 50.0,
    "base_contacts_per_day": POLYMOD_CONTACTS_PER_DAY,
    "max_contacts_per_day": 40.0,
    "exponent": 0.5,
    "crew_contact_multiplier": 2.0,
}
DEFAULT_CONTACT_MODE = "per_partner_contact"

# CONTACT-SCALE-01: how a person's contacts divide between the classes present.
# Shirreff et al. 2024 (Epidemics 47:100807; 2,114 wearers, 15 hospital wards,
# 33,946 proximity-sensor contacts) fit contact rate against the number of
# persons actually present as c = a(phi) * N^phi, with a(phi) renormalised so
# total contact time is conserved: phi = 0 is frequency-dependent, phi = 1
# linear density-dependent. Two findings, Grade B (analogous confined
# institution), origin R + Fig 1/3: a person's contacts with *everyone* present
# are frequency-dependent (credibility intervals include zero ward by ward, and
# the aggregate favours phi = 0) -- which is the POLYMOD draw above and is left
# alone -- while contacts *directed at a subpopulation* scale with that
# subpopulation's density, superlinearly (phi > 1) in several wards for
# patient-to-patient and nurse-to-patient contact, and negatively in a few.
# So the exponent here divides a draw whose total it never changes. No value is
# adopted: nothing measures phi for a dining room or a cruise ship, so it is a
# declared swept axis and the default reproduces the shipped model exactly.
DEFAULT_CONTACT_CLASS_EXPONENT = 0.0
# Refusal band on the declaration, not an interval and not a prior: wide enough
# to contain the reported ward posteriors (below zero through above one) and
# narrow enough that a typo cannot enter as a contact kernel.
CONTACT_CLASS_EXPONENT_BOUNDS = (-2.0, 3.0)

# Per-route dose efficiency multipliers (identity default → no change when
# absent). These are independent per-route multipliers, not normalised shares:
# the one pathogen with a measured per-portal ratio (influenza, intranasal vs
# aerosol ID50) differs by orders of magnitude between routes, so a set of
# shares cannot represent route efficiency. They neither do nor need to sum
# to 1.
DEFAULT_ROUTE_EFFICIENCY: dict[str, float] = {
    "direct_contact": 1.0,
    "droplet": 1.0,
    "hvac_airborne": 1.0,
    "emesis_aerosol": 1.0,
    "flush_aerosol": 1.0,
    "fomite": 1.0,
    "food_contamination": 1.0,
    "environmental_source": 1.0,
}
# Deprecated alias, kept for external readers.
DEFAULT_ROUTE_WEIGHTS = DEFAULT_ROUTE_EFFICIENCY

_DOSE_RESPONSE_MODELS = frozenset(
    {"beta_poisson", "exponential", COOP_MODEL, CUMULATIVE_TOXICITY_MODEL},
)

# FRAILTY-V1: the continuous frailty families a ``dose_response.frailty``
# block may declare. The multiplier's mean is pinned at 1.0 so the cell's
# theta still carries the mean hazard — a corner declares dispersion only
# (survival-analysis frailty: the hyper-frail burn early and the surviving
# susceptible pool thins), never a refit of the mean.
HAZARD_FRAILTY_DISTRIBUTIONS = ("gamma", "lognormal")
# Spawn-tree address of the frailty stream. ``SeedSequence(entropy,
# spawn_key=(KEY,))`` derives the run seed's own material at a fixed
# address far from the sequential indices ``.spawn()`` hands out, so the
# stream is deterministic per seed, order-independent, and touches neither
# the shared stream's draws nor the parent sequence's spawn counter —
# a frailty-off run stays bit-identical by construction.
_FRAILTY_STREAM_KEY = 0x5F1A17
# Spawn-tree address of the caregiver service-contact stream — same
# derivation as the frailty key: per-delivery ``contact_factor`` draws run
# on a dedicated stream so a uniform-drawn factor never reorders the
# shared stream, and ``contact_factor: 1.0`` (the labelled baseline)
# spawns nothing and multiplies nothing.
_SERVICE_CONTACT_STREAM_KEY = 0x5EC7CE
# Spawn-tree address of the host-direction contact stream (MEAL-SVC-02):
# a declared ``contact_factor_to_host`` interval draws per delivery on
# its own spawn of the dedicated stream family, so the shared door-drop
# realization — and the steward-side dose — is untouched.
_SERVICE_HOST_CONTACT_STREAM_KEY = 0x5EC7CF
# Bounded reservoir of realized host-direction factors kept per cell —
# enough for the median/quantile lottery witness without carrying
# ~160k draws in the payload.
_SERVICE_HOST_FACTOR_SAMPLE_CAP = 4096

# Internal pathway dose keys → route_efficiency_multipliers keys
PATHWAY_EFFICIENCY_KEYS: dict[str, str] = {
    "direct_contact": "direct_contact",
    "droplet": "droplet",
    "hvac_airborne": "hvac_airborne",
    "emesis_aerosol": "emesis_aerosol",
    "flush_aerosol": "flush_aerosol",
    "fomite": "fomite",
    "food": "food_contamination",
    # FOOD-COMMON-SOURCE-01: servings ride the food portal's route
    # efficiency exactly as grazed pool shares do — same portal.
    "common_source_food": "food_contamination",
    "environmental": "environmental_source",
}
# Deprecated alias, kept for external readers.
PATHWAY_WEIGHT_KEYS = PATHWAY_EFFICIENCY_KEYS


def pathway_family_from_key(pathway_key: str) -> str:
    """Return the pathway family encoded in an internal pathway dose key.

    Pathogen-resolved dose ledgers use ``<pathway>:<pathogen_id>`` while the
    legacy default-pathogen ledger keeps the bare ``<pathway>`` spelling. The
    family is therefore the first colon-delimited token in both forms; the raw
    key remains the provenance record wherever it is serialized.
    """
    return str(pathway_key).partition(":")[0]


SECONDARY_CASCADE_FOOD_PATHWAY_FAMILIES = frozenset(("food", "common_source_food"))
SECONDARY_CASCADE_FOMITE_FLUSH_PATHWAY_FAMILIES = frozenset(("fomite", "flush_aerosol"))

# Pathway dose keys the room-air encounter witness sums as airborne
# (ROOM-AIR-PAIRED-VALIDATION-01, W2). ``droplet`` carries the room-pool and
# near-field terms together. The caregiver and cabin-service channels mix
# air terms with others under one key, so they are left out of both sides
# and totalled separately. The witness share is therefore an unbounded
# proxy: it is neither the design's Q nor a proven bound on it.
ROOM_AIR_WITNESS_AIRBORNE_PATHWAYS = (
    "droplet", "hvac_airborne", "emesis_aerosol", "flush_aerosol",
)
ROOM_AIR_WITNESS_CAREGIVER_PATHWAYS = ("caregiver", "service_to_host")


def route_efficiency_from_clearance_rates(
    rates_per_hour: dict[str, float],
    reference_route: str,
) -> dict[str, float]:
    """Route efficiency multipliers implied by per-route clearance rates.

    Inoculum retained at portal *j* and cleared at ``lambda_j`` accrues total
    hazard proportional to ``D_j / lambda_j``, so per-virion efficiency goes as
    the mean residence time ``1 / lambda_j``. A dose-response is fitted to
    inoculum administered at one portal, and every loss upstream of that portal
    is already inside its constants, so that portal is the reference:
    ``lambda_reference / lambda_j``, identically 1.0 on the reference route. Any
    other reference multiplies every route by one constant, which the dose scale
    absorbs.

    This is the only route by which a clearance rate enters the model. Route
    efficiency has one owning field, ``route_efficiency_multipliers``; a
    clearance layer standing beside it would parameterise the same quantity
    twice and neither would be identifiable, so profiles declaring one are
    refused at load. Which portal an exposure route terminates at is a claim
    about the pathogen and not a default: ``reference_route`` is required, and
    only the routes supplied are returned.
    """
    if reference_route not in DEFAULT_ROUTE_EFFICIENCY:
        raise ValueError(
            f"reference_route {reference_route!r} is not a transmission route; "
            f"expected one of {sorted(DEFAULT_ROUTE_EFFICIENCY)}",
        )
    rates: dict[str, float] = {}
    for route, rate in rates_per_hour.items():
        if route not in DEFAULT_ROUTE_EFFICIENCY:
            raise ValueError(
                f"clearance rate given for unknown route {route!r}; "
                f"expected one of {sorted(DEFAULT_ROUTE_EFFICIENCY)}",
            )
        value = float(rate)
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(
                f"clearance rate for {route!r} must be finite and positive, "
                f"got {rate!r}: a zero rate is an infinite residence time",
            )
        rates[route] = value
    reference = rates.get(reference_route)
    if reference is None:
        raise ValueError(
            f"no clearance rate given for the reference route "
            f"{reference_route!r}; without it the multipliers have no scale",
        )
    return {route: reference / rate for route, rate in rates.items()}


# Log-sigma defaults for heterogeneous_zone_dose (mean-1 lognormal).
# Low in cabins (near-uniform stateroom mixing); high in dining/service;
# medium-high in free/common areas. Not the default contact_mode.
DEFAULT_HETEROGENEOUS_SIGMA_BY_ZONE_TYPE: dict[str, float] = {
    "Cabin_Corridor": 0.25,  # low
    "Dining": 1.0,           # high
    "Free": 0.75,            # medium-high
    "Room": 0.5,
    "Medical": 0.5,
    "Engineering": 0.5,
    "Sanitary": 0.75,        # shared public space, same band as Free
}
DEFAULT_HETEROGENEOUS_SIGMA_SERVICE = 1.0  # Galley / service (high)
DEFAULT_HETEROGENEOUS_SIGMA_DEFAULT = 0.75
CONTACT_MODES = frozenset({
    "density_dependent",
    "heterogeneous_zone_dose",
    "per_partner_contact",
})


# ── Data structures ─────────────────────────────────────────────────────

@dataclass
class TransmissionEvent:
    """A single transmission event across any pathway.

    ``source_agent_id`` and ``source_strain_id`` are populated only when strain
    attribution is active and the winning contribution came from a pathway that
    knows its shedder; reservoir pathways name a strain but no source agent.
    """
    epoch: int
    pathway: str  # "direct_contact" | "droplet" | "hvac_airborne" | "fomite"
    source_agent_id: int | None
    target_agent_id: int
    zone: str
    dose: float
    source_strain_id: str | None = None
    acquired_particles_by_route: dict[str, float] = field(default_factory=dict)
    # Effective dose at establishment credited by supply-chain
    # common-source pans (subset of acquired_particles_by_route's mass);
    # ``reported_cases_by_channel``'s supply_chain channel reads this.
    acquired_supply_chain_dose: float = 0.0
    # ADV-036: passive observation-only infector-edge telemetry drawn on
    # an isolated RNG stream without mutating self.rng or source_agent_id.
    passive_source_agent_id: int | None = None
    generation: int | None = None
    emitter_class: str | None = None


@dataclass
class ExposureRecord:
    """Per-agent exposure record for the contact-tracing matrix."""
    agent_id: int
    zone: str
    pathway: str
    dose: float
    source_agents: list[int] = field(default_factory=list)
    source_zone: str | None = None


@dataclass
class ContactTracingMatrix:
    """Per-epoch contact-tracing matrix for surveillance inference."""
    epoch: int
    # Pathway 1: Who shared a room with whom
    shared_room_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 2: Short-range droplet exposures within rooms
    droplet_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 3: HVAC downstream — who entered a room receiving air from
    # a room that had a shedding agent
    hvac_downstream_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 4: Fomite trailing — who entered a room after an infectious
    # agent left, contacting contaminated surfaces
    fomite_trailing_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 3b: Emesis aerosol — inhalation dose in the zone an emesis
    # event happened in, in the epoch it happened
    emesis_aerosol_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 3c: Flush aerosol — inhalation dose at the venue a
    # toilet-flush event aerosolised into, in the epoch it happened
    flush_aerosol_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 5: Food contamination — ingestion dose from contaminated
    # food in Dining-type zones
    food_contamination_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 5b: Common-source events — one contaminated pan at one Dining
    # zone in one meal window (FOOD-COMMON-SOURCE-01). Witness records per
    # event plus per-taker exposure rows mirroring food_contamination_exposures.
    common_source_events: list[dict[str, Any]] = field(default_factory=list)
    common_source_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 5b object records (FOOD-COMMON-SOURCE-02): one row per
    # contamination object, appended to the matrix of the epoch the
    # object closes — or of the voyage's final epoch for survivors
    # (``end_reason: voyage_end``).
    common_source_objects: list[dict[str, Any]] = field(default_factory=list)
    # Pathway 6: Environmental source — dose from HVAC-colonized pathogen
    # (e.g. Legionella biofilm) independent of infected agents
    environmental_exposures: list[dict[str, Any]] = field(default_factory=list)
    # Actual infection events across all pathways
    transmission_events: list[dict[str, Any]] = field(default_factory=list)
    # Epoch x zone occupancy / contact summary (surfaces zone_occupants map)
    zone_contact_summary: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "epoch": self.epoch,
            "shared_room_exposures": self.shared_room_exposures,
            "droplet_exposures": self.droplet_exposures,
            "hvac_downstream_exposures": self.hvac_downstream_exposures,
            "emesis_aerosol_exposures": self.emesis_aerosol_exposures,
            "flush_aerosol_exposures": self.flush_aerosol_exposures,
            "fomite_trailing_exposures": self.fomite_trailing_exposures,
            "food_contamination_exposures": self.food_contamination_exposures,
            "common_source_events": self.common_source_events,
            "common_source_exposures": self.common_source_exposures,
            "common_source_objects": self.common_source_objects,
            "environmental_exposures": self.environmental_exposures,
            "transmission_events": self.transmission_events,
            "zone_contact_summary": self.zone_contact_summary,
        }


# ── Four-pathway transmission engine ────────────────────────────────────

# Balcony cabins: additive outdoor air exchange rate (ACH) folded into
# _unit_air_exchange_rate (ADV-017) rather than multiplicative stacking.
BALCONY_AEROSOL_REDUCTION = 0.5
BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR = 4.0
# Weather-deck near-field wind dilution (ADV-052): Q_wind = u_wind * A_nf * 3600.
DEFAULT_WEATHER_DECK_WIND_SPEED_M_S = 1.0
NEAR_FIELD_CROSS_SECTION_M2 = 1.0

# Default confinement isolation for quarantined agents in cabin corridors
DEFAULT_CONFINEMENT_ISOLATION_FACTOR = 0.05

# Direct contact between confined agent and non-cabin-mate (closed door)
NON_MATE_CONFINEMENT_CONTACT_FACTOR = 0.01

# Hallway encounter rate vs well-mixed ward (Cabin_Corridor zones). Applies
# to the corridor residual only: a cabin is its own compartment and its
# occupants meet at full strength (see ``_cabin_compartments``).
DEFAULT_CORRIDOR_DIRECT_CONTACT_FACTOR = 0.15

# ── CABIN-OCC-01: time-partitioned cabin-mate co-occupancy ────────────────
# The pre-change cabinmate model gave a mate pair breathing-zone dose for
# every epoch either agent was shedding: near-field weight 1.0 plus the
# full pool-share addback, 24 draws a day, whatever either agent was doing.
# A confined pair is not face-to-face all day: the record behind the DP
# cabinmate attack rates (Plucinski 2020, CID 71:2997, doi:10.1093/cid/
# ciaa1180 — held-out anchors, never a fit target) is two people
# alternating between co-asleep co-presence and separate whereabouts.
DEFAULT_CABIN_COOCCUPANCY_MODE = "time_partitioned"
CABIN_COOCCUPANCY_MODES = {"time_partitioned"}

# Share of co-asleep co-presence inside the breathing zone: berths pushed
# together or a shared bed put the mate's head in the plume for a large
# share of the night, separated berths far less. No survey partitions
# this; a declared swept axis on [0, 1] (Grade C, origin I).
DEFAULT_CABIN_SLEEP_PLUME_SHARE = 0.5

# Share of awake in-cabin co-presence within the near-field ring — two
# people occupying a stateroom are not face-to-face for the whole awake
# hour. Declared swept axis on [0, 1] (Grade C, origin I).
DEFAULT_CABIN_AWAKE_PLUME_SHARE = 0.4

# Out-of-cabin-airspace hours per day for a confined occupant: on the DP
# the confined inside cabins were rotated to open deck ~60–90 min every
# 1–3 days and balcony cabins had open balcony air on demand — a
# composite ≈1 h/day from the confinement record (passenger accounts,
# National Post / AP / DW wire reports, Feb 2020; Grade C, origin E).
# Declared axis, refusal band [0, 8] hours.
DEFAULT_CONFINED_CABIN_ABSENCE_HOURS_PER_DAY = 1.0

# Direct-contact dose share for a pair while both are asleep: hand-mediated
# transfer needs a waking contact, so the shipped value is zero and the
# axis exists for measurement only (Grade C, origin I).
DEFAULT_CABIN_ASLEEP_CONTACT_SHARE = 0.0

# ── NORO-CABIN-01: confined-cabin fomite scope ──────────────────────────
# The pre-change confinement gate assumed a quarantined host touches no
# surfaces at all, which dead-codes the shared-fittings route the
# confinement literature actually carries norovirus on — the head and
# fixtures the cabinmates still share (Wikswo 2011, Chimonas 2008 cabinmate
# clusters ran on confinement-supervised staterooms; Grade B for the
# mechanism's existence, the shares are measured by the instrument).
# ``own_cabin`` narrows the gate to the pair's stateroom compartment pool:
# the confined host deposits to and picks up from that pool only, its
# draws running on a dedicated spawned stream so the shared stream stays
# bit-identical. The pre-change ``off`` blanket gate was retired in PR-06 and
# fails closed.
DEFAULT_CABIN_CONFINED_FOMITE_MODE = "own_cabin"
CABIN_CONFINED_FOMITE_MODES = {"own_cabin"}

# ── ISO-QUARTERS-01: emesis deposits from hosts held in isolation ─────────
# ``_epoch_zone_occupants`` drops a host at ``Isolated_In_Quarters`` out of
# every occupancy unit before the deposit pass — physically the host is
# still in its stateroom, where the bolus lands, so the deposit vanished
# and the steward-side service read in ``_caregiver_service_surface_dose``
# had nothing to pick up. ``deposits_only`` emits the isolated host's
# emesis into its quarters' own pool (``_emesis_deposit_unit`` — the same
# key a home emit files under) while the host stays out of every pickup
# and contact draw. The pre-change ``off`` spelling was retired in PR-06 and
# fails closed. The service read resolves through the same unit key, so a confined host's
# patch is found where it was filed — on a compartmented hull the
# parent-zone read it replaces only ever matched a pool no emit wrote to.
DEFAULT_ISOLATED_QUARTERS_DEPOSITS_MODE = "deposits_only"
ISOLATED_QUARTERS_DEPOSITS_MODES = {"deposits_only"}

# Spawn-key for the isolated-quarters deposit stream: every draw the pass
# makes runs on a dedicated stream seeded off the voyage entropy, so the
# new emits cannot reorder the shared stream; a voyage with no isolated host
# still consumes no extra draws. The retired ``off`` spelling fails closed.
_ISOLATED_DEPOSIT_STREAM_KEY = 0x150A17

# ── ROOM-AIR-01: first-order ventilation removal on the room pools ────────
# The shipped pools treated the epoch's emitted mass as standing at full
# concentration for the whole epoch — a sealed box. The sanitary flush
# route already knew better: f(x) = (1 - e^-x)/x at x = ACH * T is the
# mean of e^(-lambda*t) over the epoch for a room exchanging at ACH.
# ROOM-AIR-01 applies that residence factor to every "inhale this epoch's
# room air" dose at the zone's declared AHU rate (``ach`` x ``hvac_duty``
# from the platform's air_flow_paths), plus a stateroom's own continuously
# vented head. The pre-change ``sealed`` spelling was retired in PR-06 and
# fails closed.
DEFAULT_ROOM_AIR_REMOVAL_MODE = "first_order"
ROOM_AIR_REMOVAL_MODES = {"first_order"}
# Which room-air exchange map the residence factor reads
# (ROOM-AIR-PAIRED-VALIDATION-01, blocker B1). Sole active ``ambient_on``:
# declared AHU removal plus positive ``ambient_openings`` exchange. The
# pre-change ``ambient_off`` spelling was retired in PR-06 and fails closed.
DEFAULT_ROOM_AIR_MAP_ARM = "ambient_on"
ROOM_AIR_MAP_ARMS = ("ambient_on",)

# Air-change rate for a zone the hull never put on an AHU branch: zero,
# so such a zone keeps zero declared ventilation rather than gaining an
# invented rate.
DEFAULT_UNDECLARED_ACH_PER_HOUR = 0.0

# Key separator for the cabin compartments a Cabin_Corridor is split into.
# A compartment is one stateroom: the agent and its ``cabin_mate_ids``,
# labelled by the lowest agent id in the cabin.
CABIN_COMPARTMENT_SEPARATOR = "::cabin"

# Share of a seated diner's direct contacts that fall within its own table
# party rather than elsewhere in the venue (other tables, staff). Video
# observation of a full lunch service in a table-service restaurant (Zhang et
# al. 2021, J Infect 83:207, doi:10.1016/j.jinf.2021.05.030; ~13,000
# close-contact episodes, >40,000 touches): no close contact between diners at
# different tables, and 0 % of a diner's touches on another table's diners or
# objects (Results, Table 3: self 97.9 %, same table 2.1 %, other table 0 %,
# staff 0 %). Corroborated on a second service (Zhang et al. 2022, J Infect,
# doi:10.1016/j.jinf.2022.08.029: 3,108 close contacts, none between the
# source diners and the diners at two of the other tables). Grade B (analogous setting:
# a land restaurant, not a ship's dining room), origin R + T3. The residual
# staff–diner close contacts those studies do record are small and not
# tabulated as a share, so they are absorbed at 1.0 and stand as the open
# term; the share is a sweep axis on [0, 1] where 0 is the venue-wide draw
# the model made before parties existed (bit-identical), not a fitted value.
DEFAULT_DINING_PARTY_CONTACT_SHARE = 1.0

# AERO-NEAR-02: the identifiable near-field quantity is interzonal airflow
# beta, not retained_fraction times an inverse unit volume. Keil C. et al.
# 2017, J Occup Environ Hyg, DOI 10.1080/15459624.2017.1334903 (Abstract +
# Results) measured 3.4 m3/min = 204 m3/h (geometric mean; GSD 2.3; 95% CI
# of GM 2.8-4.2; range 0.4-19 m3/min over 74 measurements in 12 rooms; NF box
# 0.32 m3, 0.60 m high over a 0.60 x 0.90 m table; beta approximately half
# free-surface-area times random air speed; beta uncorrelated with room ACH).
# Grade B, analogous workspace setting, Origin: Ab + R. The sweep is 0.4-19
# m3/min (24-1,140 m3/h), same source and grade. The neighbour-table ratio rho
# defaults to 0.43, midpoint of 0.40-0.47, the CFD exposure at two tables in
# the same HVAC zone downstream of the index table (index = 1): Li Y. et al.
# 2021, Build Environ, Table 3. Grade B, analogous setting, Origin: T3.
DEFAULT_NEAR_FIELD_MODE = "two_box"
# Shipped beta is Keil 2017's geometric-mean interzonal airflow: 3.4 m3/min
# (204 m3/h), measured across 74 analogous workspace rooms (Abstract + Results).
# Grade B, Origin: Ab + R. Sweep: 24-1,140 m3/h, same source and grade.
DEFAULT_NEAR_FIELD_INTERZONAL_AIRFLOW_M3_PER_HOUR = 204.0
# Li 2021 Build Environ Table 3 reports 0.40-0.47 at neighbouring tables in
# the same HVAC zone; the shipped midpoint is a Grade B analogous-setting
# declaration, Origin: T3, and is not fitted to a campaign anchor.
DEFAULT_NEAR_FIELD_NEIGHBOUR_TABLE_RATIO = 0.43

# AERO-SPLIT-01. Of a shedder's continuous droplet-channel emission, the share
# that room-mixes into the far-field pool. Only droplets that evaporate to
# <=~5 um nuclei (initial diameter <=~15 um) contribute to the long-range
# route at all (Li Y. et al. 2021, Indoor Air, DOI 10.1111/ina.12946, Guilin
# restaurant reconstruction); coarser spray settles within ~1.5-2 m (Xie et
# al. 2007, Indoor Air, DOI 10.1111/j.1600-0668.2007.00469.x) or deposits
# inside the breathing zone its partners share. The <=5 um band carrying
# ~85-90% of exhaled SARS-CoV-2 RNA (Coleman 2022, Clin Infect Dis, DOI
# 10.1093/cid/ciab691; Alsved 2022, Infect Dis, DOI
# 10.1080/23744235.2022.2140822) is the airborne band — the reservoir route's
# share — so the room-reachable tail of the droplet channel is a small
# fraction of it, not its bulk.
# Grade C: composite bound — measured size/partition physics applied to the
# engine's droplet channel. Declared interval [0.05, 0.30], shipped midpoint;
# swept, never fit to a scored record.

DEFAULT_DROPLET_FIELD_SPLIT_MODE = "partition"
DEFAULT_DROPLET_FIELD_SPLIT_FAR_SHARE = 0.175
# Share routed to surfaces/decay instead of air: the ballistic deposit. Zero
# until a surface path consumes it; the partition conserves
# far + near + settled = emitted.
DEFAULT_DROPLET_FIELD_SPLIT_SETTLED_SHARE = 0.0

# Hand → food transfer efficiency per bare-hand contact with communal or
# served food. Span of the measured means across food matrices and studies:
# finger → tomato 0.3 ± 0.5 % and → cucumber 7 ± 8 % (Tuladhar 2013, MNV-1),
# glove → cucumber 1.5 ± 1.9 % (Rönnqvist 2014, human norovirus), finger pad →
# lettuce 18 ± 5.7 % and → ham 46 ± 20.3 % (Bidawid 2004, FCV infectivity),
# hand → lettuce 25 % (Grove 2015). Direct measurement of this quantity on
# this material, but in the laboratory and mostly on surrogates, so B is the
# ceiling exactly as it is for the non-porous fomite legs in tranche 12.
# The span is read as a per-contact draw; a uniform draw across it is a
# convention, not a measured distribution. Grade B (interval), shape Grade X.
HAND_TO_FOOD_TRANSFER_FRACTION_RANGE = (0.003, 0.46)

# Bare-hand contacts with communal or served food, per shedder per day of
# presence in a food zone. ∅ null in the literature (tranche 29 §4): nothing
# measures how often a person touches communal food, and the nearest
# retrievals are bacterial loads on self-service touchscreens and touch
# frequencies from indoor-chemical exposure work. It is therefore declared,
# and it is the axis this route must be swept on rather than valued at.
# The shipped number is not a measurement and is not a new assumption: it is
# the retired ``FOOD_DEPOSITION_FRACTION_OF_EMISSION`` = 1e-4 re-expressed in
# the composed units, so that decomposing the route does not silently move its
# magnitude. At the shipped hand load (10^3.86 referenced to a curve peak of
# 10^11.0) and release adjustment (10^4.0/day), 1e-4 of the emission is 1e3
# copies/day, and 1e3 / (E[transfer] × 10^3.86) = 0.6 contacts/day. Two things
# follow and are recorded rather than repaired: a physically plausible rate is
# a few contacts per meal, i.e. 5–17× higher, so the sourced corridor's own
# interior deposits more than the retired constant did; and unlike that
# constant this deposit no longer scales with the swept release adjustment,
# because hand load is measured directly against the curve peak.
# Tranche 30 found the nearest measured analogues, and both sit an order of
# magnitude above this rate without measuring it: hand-to-*mouth* contacts
# during eating run at a median 7/h, adults 6/h and an adult 75th percentile
# of 11/h (Wilson 2020, J Expo Sci Environ Epidemiol, 263 people observed
# 30 min each; Grade B, origin R), and hand-hygiene-requiring occasions in a
# sandwich factory at ~3.1 per handler-hour (Mohamed 2024, J Food Prot, 588
# occasions, 12 handlers, 16 h of CCTV). Neither is a hand-to-*food* contact,
# so neither replaces this value; together they make it plausibly low by an
# order of magnitude, which is a reason to sweep it and not to reset it.
# No source: declared assumption, swept. Grade C. Origin: n/a.
FOOD_HAND_CONTACTS_PER_DAY = 0.6

# Multiplier on the food-contact rate for crew working a service zone, i.e.
# the food-handler channel. NEARS attributes ~40 % of retail outbreaks with
# identified contributing factors to food contamination by an ill or
# infectious food worker (Moritz 2023), so the channel is real; its *rate* is
# not measured, and the only measured staff-vs-diner contact ratio in a
# restaurant is 12.7× on shared surfaces (Jin 2022, the same study behind
# ``CREW_SERVICE_SURFACE_CONTACTS_PER_HOUR``). Carried across from surface
# contacts to food contacts, which is an inference, not a measurement.
# Note what this multiplier is *not*: it scales a service-zone crew agent's
# contact rate, and carries no probability that the handler is shedding while
# working. That quantity is bounded in the general food-service literature but
# on the wrong denominator — 11.9 % of 491 US food workers worked two or more
# shifts while vomiting or with diarrhoea in the previous year (Sumner 2011),
# ~20 % at least one shift (Carpenter 2013), and one third of restaurants have
# no policy stating when an ill worker is excluded (Norton 2015) — all
# 12-month worker-level recall, where a per-shift probability is what would be
# needed, and there is no food-handler shift in the model to attach one to
# (tranche 30 §2). Recorded as bounded and not adoptable — and those figures
# are land-based, where VSP's crew arm is the opposite regime: a crew member
# meeting the AGE case definition is *required* to be isolated, a food employee
# until 48 h symptom-free with documented medical clearance before returning to
# work (VSP 2018 Operations Manual §4.4.1.1.1), where the same manual only
# *advises* it of passengers. No standing exclusion of that kind exists here;
# the model's only symptom-triggered removal is SOP-008, gated at escalation
# status ALERT (tranche 33). The multiplier is not a stand-in for it and does
# not move to compensate.
# Grade C inferred. Origin: Jin 2022 ratio, transferred across contact type.
FOOD_HANDLER_CONTACT_MULTIPLIER = 12.7
# ADV-040: Liu et al. 2013 (Appl Environ Microbiol 79:7875-7881; Mokhtari &
# Jaykus 2009): acute post-defecation/emesis food-handler hygiene lapse
# transfers 10^2-10^3 GEC per bare-hand contamination event (Grade B),
# floored at >= 1.0 whole virion copy so active handler pans never mint
# sub-copy (< 1 GEC) artifacts.
HANDLER_LAPSE_DEPOSIT_LOG10_GEC_RANGE = (2.0, 3.0)
MIN_ACTIVE_HANDLER_PAN_GEC = 1.0
# ADV-011: Sukhrie et al. 2012 (J Infect Dis 205(12):1808-1813) benchmark
# ratio of asymptomatic to symptomatic secondary transmission (R_asym/R_sym).
SUKHRIE_2012_R_ASYM_OVER_R_SYM_POINT = 0.52
SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95 = (0.32, 0.67)

# Fraction of a food pool's standing pathogen mass ingested per agent per day.
# A fractional removal from a stock, so it compounds within a day and is read
# to the epoch through ``SimClock.decay_per_epoch``. The unit is declared here,
# not the shape: a constant fraction is continuous grazing, not sized meals at
# set hours, and the value is not a measurement of either.
# Not a biological quantity, and no literature search can raise its grade
# (tranche 29 §3): with the shipped decay of 0.1/day it leaves 85.5 % of the
# pool standing each day, which is a statement about food-service turnover —
# how long served food remains available before it is eaten or discarded — not
# about virus. Virus persistence on food is the conservative half of that
# product and is supported (HuNoV < 1 log in 1–2 weeks on produce, Cook 2016;
# MNV infectivity 1 log in 4 days on lettuce ≈ 0.44/day, Fallahi 2011, i.e. 4×
# faster than the shipped decay). The carry-over, not the deposition share, is
# what makes this route dominate delivered dose, which is why the profile may
# override it (``food_contamination.ingestion_fraction_per_day``) and sweep it.
# No source: declared assumption, swept. Grade C. Origin: n/a.
FOOD_INGESTION_FRACTION_PER_DAY = 0.05

# ── FOOD-COMMON-SOURCE-01: synchronized common-source foodborne events ──
# One contaminated pan at one Dining zone during one meal window — the
# bounded cohort-exposure draw NORO-ONSET-CURVE-01 showed structurally
# absent (docs/food_common_source_01_design.md, frozen). Intervals below
# are the design's frozen constant table; per-pathogen profiles arm the
# mechanism through a ``common_source_events`` block and
# ``transmission.common_source.mode`` gates it globally.
#
# Per-voyage probability a contaminated provisioned item reaches service.
# Bounded below by posted-outbreak incidence: Mouchtouri 2024
# (Eurosurveillance) counted 45 cruise outbreaks over 26 ships with
# foodborne vehicles the minority share, and NEARS retail data (Moritz
# 2023, MMWR) give ~0.3 reported foodborne outbreaks per
# establishment-year. Bounded above by contaminated-lot prevalence
# (Dirks 2025: 44% sequence-positive market-ready oysters) netting out
# sub-outbreak events that never surface. ∅lit per-voyage measurement —
# declared sweep axis, Grade C. Origin: declared.
COMMON_SOURCE_LOT_EVENT_PROBABILITY_RANGE = (0.02, 0.15)
# Per (shedding food-handler, service window) event probability. ∅ direct
# per-shift measurement; bounded by NEARS (~40% of outbreaks with
# identified contributing factors implicate an ill worker, Moritz 2023;
# only 16.1% of establishments had all four ill-worker policy components)
# with the Sabrià 2016 (J Clin Virol) asymptomatic-shedding precondition —
# 59.1% of exposed workers NoV+, >70% asymptomatic at comparable titres.
# Grade C declared-bounded. Origin: declared.
COMMON_SOURCE_HANDLER_EVENT_PROBABILITY_RANGE = (0.005, 0.10)
# Per (shedding diner, meal) event probability. ∅ — no study reports a
# per-meal contamination probability for an infectious self-serve diner;
# shared-service events are documented (Papafragkou 2024 wedding buffet)
# but rarer than handler events in the investigation record, so the
# interval sits strictly below the handler arm's. Grade C. Origin: declared.
COMMON_SOURCE_DINER_EVENT_PROBABILITY_RANGE = (0.001, 0.05)
# Voyage-day span fresh provisioned lots surface in — perishables turn
# over within days. Documentary provisioning practice; no literature
# measurement. Grade C. Origin: declared.
COMMON_SOURCE_EMBARKATION_LOT_WINDOW_DAYS_RANGE = (1, 3)
# Item-exposure share among the meal cohort: buffet investigations span
# roughly a tenth to a majority of the meal cohort (Papafragkou 2024: 41%
# of interviewed guests ate the implicated fruit salad). Grade C.
# Origin: declared.
COMMON_SOURCE_ITEM_TAKE_SHARE_RANGE = (0.10, 0.60)
# Servings per pan — hotel-pan/buffet service practice; the pan as the
# bounded exposure unit matches the retained-sample practice in the
# design's grounding. Documentary, Grade C. Origin: declared.
COMMON_SOURCE_PAN_SERVINGS_RANGE = (20, 80)
# Portion mass in grams — documentary portion sizes. Grade C.
# Origin: declared.
COMMON_SOURCE_SERVING_MASS_G_RANGE = (50.0, 250.0)
# Contaminated-lot titre, GEC/g. Outbreak-investigation item titres:
# Flannery 2013 oyster lots >1e3 copies/g digestive tissue; produce/RTE
# items sit lower. Log-uniform draw — the underlying distribution is
# multiplicative and heavy-tailed. Grade B. Origin: analogous.
# NORO-IMPLICATED-TITRE-01 (review §8, applied): this legacy pre-two-mode
# interval is retained so older profile declarations still validate, but no
# current draw site resolves it. Under sole-active
# ``titre_draw_mode: "two_mode"`` a fired ``provisioned_lot`` object IS the
# implicated denominator and draws the implicated band below; a non-implicated
# site would draw the separate background band further below. The pre-change
# single-mode ``background`` spelling was retired in PR-06 and fails closed.
COMMON_SOURCE_LOT_TITRE_GEC_PER_G_RANGE = (1.0e1, 1.0e4)
# Implicated-item titre band, GEC/g — every quantitative outbreak-
# implicated measurement in the NORO-IMPLICATED-TITRE-01 census
# (docs/norovirus/noro_implicated_titre_review.md §2, §8): floor from
# the smallest implicated quantification (Lowther 2012 outbreak minimum
# 152 copies/g; Polo 2016's 43-1,170 copies/oyster sits at comparable
# per-gram scale), ceiling from Rexin 2024's implicated 4,630 GC/g —
# the largest implicated quantification found. Grade B for shellfish
# item lines (direct implicated measurements); Grade C for produce/RTE
# lines — no quantitative implicated RTE titre exists, so the shellfish
# band is carried as analogous (§2's honest gap). Origin: Ab (census).
COMMON_SOURCE_LOT_TITRE_IMPLICATED_GEC_PER_G_RANGE = (1.5e2, 5.0e3)
# Background-stock titre band, GEC/g — market/production stock on the
# non-implicated denominator: EFSA BIOHAZ dispatch means 168-337 cpg,
# Dirks 2021 ready-for-sale 1.76-2.04 log10 gc/g, Lowther 2012
# non-outbreak GM 121 (review §3, §8). The band a titre draw site takes
# when it is NOT the implicated mint event — no such site is modelled
# yet (every current titre draw is a fired ``provisioned_lot``), so the
# resolver below only reaches it for a future background-stock use or a
# direct spec draw. Grade B. Origin: Ab.
COMMON_SOURCE_LOT_TITRE_BACKGROUND_GEC_PER_G_RANGE = (1.0e1, 1.0e3)
# Shared-utensil/pan-edge contacts per diner pass — a handful of touches;
# no literature measurement. Grade C. Origin: declared.
COMMON_SOURCE_DINER_CONTACTS_PER_EVENT_RANGE = (1, 5)

# ── FOOD-COMMON-SOURCE-02 leg 1: provisioned-lot contamination objects ──
# The voyage's contaminated-lot plan becomes a count over persistent
# objects (docs/food_common_source_02_design.md, frozen): a Bernoulli on
# ``lot_object_probability`` gates the voyage, then each extra object is
# an independent Bernoulli on ``extra_lot_probability`` — a geometric
# tail where one object is rare and several are very very rare. Each
# object carries ONE realized contamination state — titre, strain mix,
# take-share — shared by every pan it emits (the draw discipline's
# one-realized-draw-per-physical-event).
#
# Per-voyage probability the voyage carries >=1 contaminated provisioned
# lot. Composed bound: posted-outbreak incidence ~0.3-0.5%/voyage
# (VSP/Mouchtouri — the measured anchor) divided by the measured
# excursion→posting conversion ~0.43 (NORO-FOOD-01 readout) ≈ 0.7-1.2%
# required object frequency; the interval brackets the composed point and
# sits below the contaminated-lot prevalence ceiling (Dirks 2025
# market-ready lots) netting sub-outbreak events. Supersedes
# ``lot_event_probability`` under object mode — the superseded name stays
# only inside the ``"independent"`` baseline. Declared sweep axis — not
# a fit. Grade C. Origin: declared.
COMMON_SOURCE_LOT_OBJECT_PROBABILITY_RANGE = (0.001, 0.02)
# Per extra object: P(K >= k+1 | K >= k). Co-contaminated provisioning
# receipt — one supplier batch spanning several item lines in a single
# load. ∅ direct per-receipt measurement; the multi-vehicle share in
# investigation records (Clough 2018: outbreaks with several implicated
# items are the minority tail) bounds the shape, not the value. Grade C.
# Origin: declared.
COMMON_SOURCE_EXTRA_LOT_PROBABILITY_RANGE = (0.02, 0.25)
# PROVISIONED-SOURCE-01 — declared upstream contaminated-lot prevalence
# interval: one hull-invariant q_source the provisioned_source mint model
# draws against per station. Grade C pending the sourcing leg; the shipped
# default carries the generic cruise embarkation-port provisioning-source
# entry from data/config/provisioning_sources.json.
COMMON_SOURCE_Q_SOURCE_RANGE = (0.0002, 0.0005)
# Registry entry id used when ``provisioned_source.source_id`` is absent and
# the registry declares no ``default_source``.
_PROVISIONED_SOURCE_FALLBACK_ID = "generic_cruise_port"
# The lot's edible extent in servings — documentary provisioning units:
# a shellfish sack ~100-200 pieces, produce cases tens of portions.
# Log-uniform because provisioning sizes are multiplicative. ∅ per-lot
# shipboard measurement. Grade C. Origin: declared.
COMMON_SOURCE_LOT_SERVINGS_RANGE = (30.0, 600.0)
# ADV-009: classic-cruise reference complement for hull-agnostic galley
# throughput scaling of centralized embarkation receipts (median ~10% pax).
COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT = 1900.0
COMMON_SOURCE_LOT_SERVINGS_SCALE_MODES = ("fixed", "complement_scaled")
COMMON_SOURCE_LOT_SERVINGS_SCALE_MODE_ABSENT = "fixed"
# The object's maximum live span in voyage days — fresh perishables hold
# ~1-3 days refrigerated. Documentary; bounds the interval half of
# (station, interval). Grade C. Origin: declared.
COMMON_SOURCE_LOT_SHELF_LIFE_DAYS_RANGE = (1, 4)
# NORO-CS-EXTENT (NORO-ENTRAIN-01 design §4.3): the number of served
# meal windows a provisioned lot spans when ``lot_extent_mode:
# "declared"`` meters ``lot_servings`` uniformly per window (per-window
# serving cap, leftover to the last window). A campaign-arm
# discriminator — the iso-dose isolation (fx_wide (12,24) / fx_narrow
# (2,4) are config overrides, declared there) — not a physical fit.
# The shipped interval brackets the shelf-life span in services
# (~3 meal windows per day x the (1,4)-day shelf-life band).
# Grade C. Origin: declared.
COMMON_SOURCE_LOT_EXTENT_WINDOWS_RANGE = (3, 12)
# Nominal item-line labels — a traceability label on the object witness,
# no rate effect.
COMMON_SOURCE_LOT_ITEM_LINES = (
    "shellfish",
    "salad_leaf",
    "fresh_produce",
    "deli",
    "bakery",
    "dairy",
    "garnish",
)

# FOOD-SUPPLY-01 — categorical supply-class metadata (docs/food_supply_01_design.md).
# These labels stratify witnesses and gate the raw/RTE preparation filter; they
# are not rates and carry no fitted value. Grade C declared classification.
_COMMON_SOURCE_ITEM_LINE_META = {
    "shellfish": {
        "supply_stratum": "shellfish",
        "preparation_class": "raw_or_rte_no_kill",
        "scale_class": "bulk_raw",
    },
    "salad_leaf": {
        "supply_stratum": "raw_produce",
        "preparation_class": "raw_or_rte_no_kill",
        "scale_class": "bulk_raw",
    },
    "fresh_produce": {
        "supply_stratum": "raw_produce",
        "preparation_class": "raw_or_rte_no_kill",
        "scale_class": "bulk_raw",
    },
    "garnish": {
        "supply_stratum": "garnish_unit",
        "preparation_class": "raw_or_rte_no_kill",
        "scale_class": "garnish_unit",
    },
    "deli": {
        "supply_stratum": "prepared_rte",
        "preparation_class": "prepared_or_pasteurized",
        "scale_class": "prepared_rte",
    },
    "bakery": {
        "supply_stratum": "prepared_rte",
        "preparation_class": "prepared_or_pasteurized",
        "scale_class": "prepared_rte",
    },
    "dairy": {
        "supply_stratum": "prepared_rte",
        "preparation_class": "prepared_or_pasteurized",
        "scale_class": "prepared_rte",
    },
}
# Receipt-count layer above the station census. ``station_lots`` is the
# PROVISIONED-SOURCE-01 baseline and stays bit-identical; the receipt modes
# are the FOOD-SUPPLY-01 labelled arms.
COMMON_SOURCE_LOT_LAYER_MODES = frozenset({
    "station_lots",
    "single_line_receipt",
    "declared_receipts",
})
COMMON_SOURCE_LOT_LAYER_MODE_ABSENT = "station_lots"
# Only the conservative raw/RTE-no-kill filter is implemented; a sourced
# preparation-survival factor is a later arm (FOOD-SUPPLY-01 §4).
COMMON_SOURCE_PREPARATION_SURVIVAL_MODES = frozenset({"raw_rte_only"})
COMMON_SOURCE_PREPARATION_SURVIVAL_MODE_ABSENT = "raw_rte_only"

# SUPPLY-STRUCTURE-01 (docs/norovirus/supply_structure_01_design.md) — the
# labelled supply-structure arms above the PROVISIONED-SOURCE-01 census.
# These are structural scenario labels, not fitted epidemiological constants;
# ``mode: "flat"`` / an absent block is the shipped baseline and consumes no
# extra uniforms. Grade C declared arms. Origin: declared.
SUPPLY_STRUCTURE_MODES = frozenset({"flat", "declared"})
SUPPLY_STRUCTURE_MODE_ABSENT = "flat"
SUPPLY_STRUCTURE_SOURCE_CLUSTER_RUNGS = frozenset({
    "independent",
    "line_shared",
    "venue_group_shared",
    "fleet_shared",
})
SUPPLY_STRUCTURE_SOURCE_CLUSTER_ABSENT = "independent"
SUPPLY_STRUCTURE_VENUE_MENU_MASKS = frozenset({
    "flat",
    "passenger_raw",
    "buffet_specialty",
})
SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT = "flat"
# The venue-menu masks are declared over the three nonzero-prevalence
# raw/RTE lines only; the remaining census lines are mask-invariant in v1.
_SUPPLY_STRUCTURE_MENU_ITEM_LINES = frozenset({
    "shellfish",
    "salad_leaf",
    "fresh_produce",
})
_SUPPLY_STRUCTURE_MENU_SERVICE_TYPES = (
    "buffet",
    "specialty",
    "mdr",
    "crew_mess",
)
_SUPPLY_STRUCTURE_MENU_MASK_ITEMS = {
    "flat": {
        service: frozenset(_SUPPLY_STRUCTURE_MENU_ITEM_LINES)
        for service in _SUPPLY_STRUCTURE_MENU_SERVICE_TYPES
    },
    "passenger_raw": {
        "buffet": frozenset(_SUPPLY_STRUCTURE_MENU_ITEM_LINES),
        "specialty": frozenset(_SUPPLY_STRUCTURE_MENU_ITEM_LINES),
        "mdr": frozenset(_SUPPLY_STRUCTURE_MENU_ITEM_LINES),
        "crew_mess": frozenset(),
    },
    "buffet_specialty": {
        "buffet": frozenset(_SUPPLY_STRUCTURE_MENU_ITEM_LINES),
        "specialty": frozenset(_SUPPLY_STRUCTURE_MENU_ITEM_LINES),
        "mdr": frozenset({"salad_leaf", "fresh_produce"}),
        "crew_mess": frozenset(),
    },
}

# ── FOOD-COMMON-SOURCE-02 leg 2: handler/diner contamination objects ──
# One seeding draw per contamination-relevant span of the agent's
# infectious course replaces the per-window iid Bernoulli (spec §Leg 2):
# an ``ill_handler`` object binds a contiguous shedding ∧ on-duty ∧
# same-station span and emits the pan the handler works in each covered
# window; an ``ill_diner`` object binds the whole infectious course at
# the agent's self-serve venue and emits one pan per infectious meal
# pass. ``crew_duty_exclusion``/quarantine/confinement terminates the
# object; a later eligible span re-seeds on a fresh draw.
#
# Per (shedding, on-duty, same-station) span seeding probability. ∅
# per-shift contamination measurement — unchanged from v1's null.
# Declared via v1-equivalence arithmetic: v1's per-window expectation
# (~0.05 x ~1-2 service windows per duty span ≈ 0.05-0.10 per span)
# brackets the interval's lower half and the tail leaves headroom for
# multi-shift spans — same bounds argument as v1 (NEARS ~40% ill-worker
# implication, Sabrià 2016 asymptomatic pool), re-denominatored from
# per-window to per-span. Supersedes ``handler_event_probability`` under
# object mode — the superseded name stays only inside the
# ``"independent"`` baseline. Declared sweep axis — not a fit.
# Grade C. Origin: declared.
COMMON_SOURCE_HANDLER_SPAN_CONTAMINATION_PROBABILITY_RANGE = (0.01, 0.30)
# Per infectious course seeding probability. ∅ per-meal contamination
# measurement — unchanged from v1's null. v1-equivalence arithmetic:
# per-meal expectation ~0.025 x ~10 infectious meal passes ≈ 0.25
# expected events per infectious diner course; the per-course interval
# sits below that, trading raw event count for the clustered shape (each
# seeded course emits a pan at every infectious pass). Supersedes
# ``diner_event_probability`` under object mode — the superseded name
# stays only inside the ``"independent"`` baseline. Declared sweep axis
# — not a fit. Grade C. Origin: declared.
COMMON_SOURCE_DINER_COURSE_CONTAMINATION_PROBABILITY_RANGE = (0.005, 0.15)
# Spawn-tree address of the common-source stream, same convention as
# _FRAILTY_STREAM_KEY: every mechanism draw (voyage rates, lot plan,
# per-window Bernoulli, cohort take-share, titres) runs on it, so
# ``mode: off`` draws nothing anywhere and stays bit-identical.
_COMMON_SOURCE_STREAM_KEY = 0xF00D
# Sub-key under the common-source stream partition for the
# Phase-2 venue-pin placement draws — a parallel SeedSequence on the
# voyage entropy, never the shared ``_cs_rng`` stream.
_VENUE_PIN_STREAM_KEY = 0xFE11E
# Spawn-tree address of the service-section stream, same convention as
# _COMMON_SOURCE_STREAM_KEY: the section partition sizes and the sticky
# steward draws of ``service_responder_mode: "section"`` (MEAL-SVC-01)
# run on it, so ``uniform`` mode draws nothing anywhere and stays
# bit-identical.
_SERVICE_SECTION_STREAM_KEY = 0x5EC7
_COMMON_SOURCE_MEAL_TOKENS = ("Meal:Breakfast", "Meal:Lunch", "Meal:Dinner")
# constant name → (default interval, draw kind). The interval part of each
# spec is the shipped range above; a ``transmission.common_source.<name>``
# scalar or [lo, hi] overrides it fleet-wide, and a pathogen's
# ``common_source_events.<name>`` overrides it for that pathogen only
# (per-pathogen literature replaces constants, not the mechanism).
_COMMON_SOURCE_SPECS: dict[str, tuple[tuple[float, float], str]] = {
    "lot_event_probability": (
        COMMON_SOURCE_LOT_EVENT_PROBABILITY_RANGE, "uniform"),
    "handler_event_probability": (
        COMMON_SOURCE_HANDLER_EVENT_PROBABILITY_RANGE, "uniform"),
    "diner_event_probability": (
        COMMON_SOURCE_DINER_EVENT_PROBABILITY_RANGE, "uniform"),
    "embarkation_lot_window_days": (
        COMMON_SOURCE_EMBARKATION_LOT_WINDOW_DAYS_RANGE, "int"),
    "item_take_share": (COMMON_SOURCE_ITEM_TAKE_SHARE_RANGE, "uniform"),
    "pan_servings": (COMMON_SOURCE_PAN_SERVINGS_RANGE, "int"),
    "serving_mass_g": (COMMON_SOURCE_SERVING_MASS_G_RANGE, "uniform"),
    "lot_titre_gec_per_g": (
        COMMON_SOURCE_LOT_TITRE_GEC_PER_G_RANGE, "loguniform"),
    # NORO-TWO-MODE-TITRE — the two-mode bands resolved per draw site
    # under sole-active ``titre_draw_mode: "two_mode"``. Retired
    # ``"background"`` fails closed rather than resolving every site to
    # ``lot_titre_gec_per_g`` above.
    "lot_titre_implicated_gec_per_g": (
        COMMON_SOURCE_LOT_TITRE_IMPLICATED_GEC_PER_G_RANGE, "loguniform"),
    "lot_titre_background_gec_per_g": (
        COMMON_SOURCE_LOT_TITRE_BACKGROUND_GEC_PER_G_RANGE, "loguniform"),
    "diner_contacts_per_event": (
        COMMON_SOURCE_DINER_CONTACTS_PER_EVENT_RANGE, "int"),
    # FOOD-COMMON-SOURCE-02 leg 1 — drawn only under ``lot_mode: object``.
    "lot_object_probability": (
        COMMON_SOURCE_LOT_OBJECT_PROBABILITY_RANGE, "uniform"),
    "extra_lot_probability": (
        COMMON_SOURCE_EXTRA_LOT_PROBABILITY_RANGE, "uniform"),
    # PROVISIONED-SOURCE-01 — per-station contaminated-lot prevalence under
    # ``lot_mint_model: "provisioned_source"``; drawn once per voyage at the
    # first lot-rate slot (the q_source contract position).
    "q_source": (COMMON_SOURCE_Q_SOURCE_RANGE, "uniform"),
    "lot_servings": (COMMON_SOURCE_LOT_SERVINGS_RANGE, "loguniform"),
    "lot_shelf_life_days": (
        COMMON_SOURCE_LOT_SHELF_LIFE_DAYS_RANGE, "int"),
    # NORO-CS-EXTENT — drawn only under ``lot_extent_mode: "declared"``.
    "lot_extent_windows": (
        COMMON_SOURCE_LOT_EXTENT_WINDOWS_RANGE, "int"),
    # FOOD-COMMON-SOURCE-02 leg 2 — drawn only under the arm's
    # ``"object"`` mode.
    "handler_span_contamination_probability": (
        COMMON_SOURCE_HANDLER_SPAN_CONTAMINATION_PROBABILITY_RANGE, "uniform"),
    "diner_course_contamination_probability": (
        COMMON_SOURCE_DINER_COURSE_CONTAMINATION_PROBABILITY_RANGE, "uniform"),
}
# Per-arm voyage-rate draw order, composed by the arm modes: each arm's
# mode picks its own names, so any per-arm mix of ``"object"`` /
# ``"independent"`` is expressible and the all-independent composition
# is the v1 triple verbatim. Draw order is lot → handler → diner.
_COMMON_SOURCE_LOT_VOYAGE_RATES = {
    "independent": ("lot_event_probability",),
    "object": ("lot_object_probability", "extra_lot_probability"),
}

# Lot voyage-rate names under the sole active ``lot_mint_model``
# (PROVISIONED-SOURCE-01 contract §2.1). ``provisioned_source`` replaces the
# object-mode fiat gate with one q_source draw at the first lot-rate slot;
# ``off``/``independent`` ignore the mint model. Retired ``fiat`` fails closed.
_COMMON_SOURCE_LOT_MINT_VOYAGE_RATES = {
    "provisioned_source": {
        "independent": ("lot_event_probability",),
        "object": ("q_source",),
    },
}
_COMMON_SOURCE_ARM_VOYAGE_RATES = {
    "ill_handler": {
        "independent": ("handler_event_probability",),
        "object": ("handler_span_contamination_probability",),
    },
    "ill_diner": {
        "independent": ("diner_event_probability",),
        "object": ("diner_course_contamination_probability",),
    },
}
# Object-mode span-seeding rate name per source kind — the seeding draw
# a span start takes when the span's arm runs object semantics.
_COMMON_SOURCE_SPAN_RATES = {
    "ill_handler": "handler_span_contamination_probability",
    "ill_diner": "diner_course_contamination_probability",
}
# Common-source arms whose pan doses are supply-chain sourced — the
# food arrived contaminated (the v1 ``"independent"`` fiat arm and
# ``"provisioned_lot"`` objects) — vs aboard-sourced arms
# (``"ill_handler"`` / ``"ill_diner"``: an aboard shedder contaminated
# the serving). ``reported_cases_by_channel`` buckets the first set
# under "supply_chain"; a contract-added arm kind joins one side here.
_CS_SUPPLY_SOURCE_KINDS = frozenset({"independent", "provisioned_lot"})

# PROVISIONED-SOURCE-01 (contract §1.1/§1.3): sole active
# ``"provisioned_source"`` mints each contaminated (zone, item-line) station
# off the derived census, per upstream prevalence q_source. An absent
# ``lot_mint_model`` resolves ``"provisioned_source"``. The v1 ``"fiat"``
# Bernoulli gate was retired in PR-06 and fails closed. Mint model is only
# meaningful under object-mode lot mints.
COMMON_SOURCE_LOT_MINT_MODELS = frozenset({"provisioned_source"})
COMMON_SOURCE_LOT_MINT_MODEL_ABSENT = "provisioned_source"

_PROVISIONING_SOURCES_REGISTRY_PATH = os.path.join(
    REPO_ROOT, "data", "config", "provisioning_sources.json")


@lru_cache(maxsize=None)
def _provisioning_source_registry() -> dict:
    """The ``data/config/provisioning_sources.json`` source registry
    (PROVISIONED-SOURCE-01 contract §1.3), validated against its schema
    and cached for the process lifetime."""
    raw = load_validated_json(
        _PROVISIONING_SOURCES_REGISTRY_PATH,
        "provisioning_sources.schema.json",
        allowed_roots=(REPO_ROOT,),
    )
    return raw if isinstance(raw, dict) else {}

# Sentinel for ``_cs_pan_deposit``: a mix argument of ``_MIX_UNSET``
# means "build the pan mix fresh" (the v1 path); an object always passes
# the mix minted at object creation — possibly ``None`` — so the strain
# is taken once per object and never re-derived mid-span.
_MIX_UNSET: Any = object()

# Fraction of the standing environmental load delivered to a zone per day.
# Delivery does not deplete the load, so a day's flux divides linearly across
# the day's epochs: read through ``SimClock.amount_per_epoch``.
# Searched and null (tranche 29 §8): nothing measures occupant intake as a
# fraction of a standing zone load. The only values published in this shape are
# environmental transmission rates of fitted compartmental models (e.g. Gogovi
# 2025), rejected as model outputs under the register's standing rule, and the
# nearest empirical analogue is chemical hand-to-mouth exposure, not virus.
# No source: declared assumption. Grade C. Origin: n/a.
ENV_DELIVERY_FRACTION_PER_DAY = 0.01

# Share of a shedding host's emission entering a zone-scoped environmental
# reservoir (spore shedding into a spa or ward). Applied only under variant
# surveillance, since it adds a host input the scalar reservoir never had.
# A share of an already per-epoch emission, like the food deposition share,
# so it is dimensionless and takes no clock conversion.
# Searched and null (tranche 29 §8), and unlike the food share it cannot even
# be composed: the reservoir it feeds is not a defined material, so no transfer
# assay is commensurable with it.
# No source: declared assumption. Grade C. Origin: n/a.
ENV_HOST_DEPOSITION_FRACTION_OF_EMISSION = 1e-4

# Reservoir kinds tracked by the strain composition shadow of the pools
SURFACE_RESERVOIR = "surface"
FOOD_RESERVOIR = "food"
AIRBORNE_RESERVOIR = "air"
ENV_RESERVOIR = "env"

# Zone stand-in for the ship-wide (HVAC-systemic) environmental reservoir
SHIP_WIDE_ZONE = "_ship"

# Pool mass at or under which a contributor counts as gone from a reservoir
POOL_EXTINCTION_MASS = 1e-12


def _best_protection(
    config: StrainEvolutionConfig,
    priors: Mapping[str, float | None],
    challenge: StrainState,
) -> float:
    """Protection the best-matched prior exposure gives against a challenge.

    The maximum over the host's immune history rather than a sum: repeated
    exposure to related genotypes does not stack past what the closest match
    already gives, and a host that has met the challenge genotype itself is
    protected as if its heterologous exposures had not happened.

    Each prior carries its own age in days of natural history (``None`` for a
    lineage still resident), so a fresh exposure and a year-old one to the same
    genotype are not the same immunity.
    """
    return max(
        config.waned_protection(prior, challenge, age)
        for prior, age in priors.items()
    )


def _nonspecific_protection(
    config: StrainEvolutionConfig,
    priors: Mapping[str, float | None],
) -> float:
    """Protection a host has against a challenge it cannot even name.

    Only the refractory window counts: it is a genotype-blind post-resolution
    refractoriness, so it applies to unlabeled dose exactly as it applies to a
    named lineage, while the matched ``cross_immunity`` value cannot — there is
    no genotype to match. Passing a matched value of zero makes the waning
    kernel return the window inside it and decay to zero after it, so unlabeled
    dose outside the window stays unprotected as it was.

    A prior with no resolution age (a resident lineage, or an embarkation prior
    of unknown date) has no window and contributes nothing here.
    """
    return max(
        (
            config.immune_waning.protection_at(0.0, age, 0.0)
            for age in priors.values() if age is not None
        ),
        default=0.0,
    )


def _parse_contact_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("contact_mode", DEFAULT_CONTACT_MODE))
    if mode not in CONTACT_MODES:
        raise ValueError(
            f"transmission.contact_mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); expected one of "
            f"{sorted(CONTACT_MODES)}",
        )
    return mode


def _parse_droplet_emission_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("droplet_emission_mode", DEFAULT_DROPLET_EMISSION_MODE))
    if mode not in DROPLET_EMISSION_MODES:
        raise ValueError(
            f"transmission.droplet_emission_mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'profile_conditioned' is supported",
        )
    return mode


# AERO-CABIN-01: which air volume a Cabin_Corridor occupant inhales from.
# Sole active ``cabin_compartment`` runs the short-range inhalation route on
# the stateroom the occupant actually shares -- the same compartments BERTH-01
# already gives direct contact and fomites -- and the corridor block keeps the
# aerosol mass for the HVAC route, so between-cabin air still moves the way
# the airflow paths say it does. This repairs the well-mixed-pool archetype in
# ``.agents/skills/model-parameter-provenance``. The pre-change ``zone_pool``
# whole-corridor spelling was retired in PR-06 and fails closed.
CABIN_AIR_MODES = ("cabin_compartment",)
DEFAULT_CABIN_AIR_MODE = "cabin_compartment"

SANITARY_VISIT_MODES = ("none", "dwell_weighted")
DEFAULT_SANITARY_VISIT_MODE = "none"

# NORO-HAND-PRACTICE-01: the hand-reservoir mechanism arm.
# ``hygiene_cycle`` (default) runs the practice cycle of tranche 51 --
# compliance-gated per-act washes on stool events, a routine non-bathroom
# wash stream, self-contact re-loading ticks, and a post-wash wet window
# driving the deposit-side drying multiplier. The pre-repair
# ``wash_reuptake`` and ``spike_decay`` scaffolding modes were retired in
# PR-06 and fail closed.
HAND_RESERVOIR_MODES = ("hygiene_cycle",)
DEFAULT_HAND_RESERVOIR_MODE = "hygiene_cycle"

# NORO-HAND-RECONTACT-01: whether surface/mouth contact mass bookkeeping in
# the hygiene_cycle arm reads infection state. ``all_hands`` is the tranche-59
# repair: a contaminated surface loads any hand that touches it, whether or
# not that host is challengeable, while dose accounting stays challengeable-
# only inside _record_fomite_pickup. The pre-repair ``challengeable_only``
# spelling was retired in PR-06 and fails closed.
HAND_SURFACE_PICKUP_SCOPES = ("all_hands",)
DEFAULT_HAND_SURFACE_PICKUP_SCOPE = "all_hands"

# EXTERNAL-SEQUESTER (D2''): which loads may migrate into the wash-proof
# protected compartment. ``stool_only`` is the shipped arm -- only
# propensity-fired stool-linked draws queue pending mass. ``any_load``
# also admits externally acquired accessible load, bounded by a per-host
# capacity drawn from the shipped sequester band.
HAND_SEQUESTER_FILL_MODES = ("stool_only", "any_load")
DEFAULT_HAND_SEQUESTER_FILL = "stool_only"
# Whether the discrete arm re-exposes residual hand load to the shipped
# mouth draw once per epoch. ``pickup_only`` is the shipped arm -- a host
# mouths only at pickup instants, so retained load is never re-sampled.
HAND_RESIDUAL_MOUTHING_MODES = ("pickup_only", "per_epoch")
DEFAULT_HAND_RESIDUAL_MOUTHING = "pickup_only"

# NORO-HAND-CASCADE-01a: carrier redeposition and causal intra-epoch order.
# Sole active hand-transfer relay physics (ADV-038): non-shedders whose
# accessible hand load passes the shipped ``pickup_gate_open`` gate redeposit
# hand load to surfaces/food and join the direct-contact donor pool. Hand
# maintenance stays on the shared replenish stream, and transfer debits read
# hand load rather than shedding rate. Legacy ``shedders_only`` was retired
# (see git tag pre-legacy-toggle-cleanup / stage1-complete).
HAND_REDEPOSIT_MODES = ("carriers",)
DEFAULT_HAND_REDEPOSIT_MODE = "carriers"

HAND_DONOR_MODES = ("carriers",)
DEFAULT_HAND_DONOR_MODE = "carriers"

INTRA_EPOCH_ORDER_MODES = ("legacy", "ordered")
DEFAULT_INTRA_EPOCH_ORDER = "legacy"
# NORO-HAND-CASCADE-01 solver gate: repeat only the hand-mediated
# contamination cycle this many times per epoch. M=1 keeps the ordered
# M=1 call sequence bit-identical; M>1 is the fixed-step arm measured
# against the continuous/event-driven reference.
DEFAULT_INTRA_EPOCH_SUBSTEPS = 1

# NORO-HAND-CASCADE-01 solver replacement: ``continuous`` integrates the
# pooled hand-mediated surface/food exchange inside the epoch instead of
# quantizing it to the legacy deposit-then-pickup order or to fixed substeps.
# ``discrete`` keeps the shipped epoch-boundary pathway as the labelled
# baseline for paired-seed attribution.
CONTAMINATION_SOLVER_MODES = ("discrete", "continuous")
DEFAULT_CONTAMINATION_SOLVER = "continuous"


def _parse_cabin_air_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("cabin_air_mode", DEFAULT_CABIN_AIR_MODE))
    if mode not in CABIN_AIR_MODES:
        raise ValueError(
            f"transmission.cabin_air_mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'cabin_compartment' is supported",
        )
    return mode


def _parse_sanitary_visit_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("sanitary_visit_mode", DEFAULT_SANITARY_VISIT_MODE))
    if mode not in SANITARY_VISIT_MODES:
        return DEFAULT_SANITARY_VISIT_MODE
    return mode


def _parse_hand_reservoir_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("hand_reservoir_mode", DEFAULT_HAND_RESERVOIR_MODE))
    if mode not in HAND_RESERVOIR_MODES:
        raise ValueError(
            f"transmission.hand_reservoir_mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'hygiene_cycle' is supported",
        )
    return mode


def _parse_hand_surface_pickup_scope(tx: dict[str, Any]) -> str:
    scope = str(tx.get(
        "hand_surface_pickup_scope", DEFAULT_HAND_SURFACE_PICKUP_SCOPE,
    ))
    if scope not in HAND_SURFACE_PICKUP_SCOPES:
        raise ValueError(
            f"transmission.hand_surface_pickup_scope={scope!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'all_hands' is supported",
        )
    return scope


def _parse_hand_sequester_fill(tx: dict[str, Any]) -> str:
    mode = str(tx.get("hand_sequester_fill", DEFAULT_HAND_SEQUESTER_FILL))
    if mode not in HAND_SEQUESTER_FILL_MODES:
        raise ValueError(
            "transmission.hand_sequester_fill must be one of "
            f"{HAND_SEQUESTER_FILL_MODES}, got {mode!r}",
        )
    return mode


def _parse_hand_residual_mouthing(tx: dict[str, Any]) -> str:
    mode = str(tx.get("hand_residual_mouthing", DEFAULT_HAND_RESIDUAL_MOUTHING))
    if mode not in HAND_RESIDUAL_MOUTHING_MODES:
        raise ValueError(
            "transmission.hand_residual_mouthing must be one of "
            f"{HAND_RESIDUAL_MOUTHING_MODES}, got {mode!r}",
        )
    return mode


def _parse_hand_redeposit_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("hand_redeposit_mode", DEFAULT_HAND_REDEPOSIT_MODE))
    if mode not in HAND_REDEPOSIT_MODES:
        raise ValueError(
            f"transmission.hand_redeposit_mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup / stage1-complete); "
            "only 'carriers' is supported",
        )
    return mode


def _parse_hand_donor_mode(tx: dict[str, Any]) -> str:
    mode = str(tx.get("hand_donor_mode", DEFAULT_HAND_DONOR_MODE))
    if mode not in HAND_DONOR_MODES:
        raise ValueError(
            f"transmission.hand_donor_mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup / stage1-complete); "
            "only 'carriers' is supported",
        )
    return mode


def _parse_intra_epoch_order(tx: dict[str, Any]) -> str:
    mode = str(tx.get("intra_epoch_causal_order", DEFAULT_INTRA_EPOCH_ORDER))
    if mode not in INTRA_EPOCH_ORDER_MODES:
        raise ValueError(
            "transmission.intra_epoch_causal_order must be one of "
            f"{INTRA_EPOCH_ORDER_MODES}, got {mode!r}",
        )
    return mode


def _parse_intra_epoch_substeps(tx: dict[str, Any]) -> int:
    raw = tx.get("intra_epoch_substeps", DEFAULT_INTRA_EPOCH_SUBSTEPS)
    try:
        substeps = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "transmission.intra_epoch_substeps must be an integer >= 1, "
            f"got {raw!r}",
        ) from exc
    if substeps < 1:
        raise ValueError(
            "transmission.intra_epoch_substeps must be an integer >= 1, "
            f"got {raw!r}",
        )
    return substeps


def _parse_contamination_solver(tx: dict[str, Any]) -> str:
    mode = str(tx.get("contamination_solver", DEFAULT_CONTAMINATION_SOLVER))
    if mode not in CONTAMINATION_SOLVER_MODES:
        raise ValueError(
            "transmission.contamination_solver must be one of "
            f"{CONTAMINATION_SOLVER_MODES}, got {mode!r}",
        )
    return mode


def _parse_flush_aerosol_fraction(tx: dict[str, Any]) -> float:
    """Read the toilet-flush aerosol fraction (FLUSH-AERO-01).

    Absent or ``0.0`` is off and takes the pre-change code path, so a run
    is bit-identical to the pre-change tree. Any other value must lie in
    ``FLUSH_AEROSOL_FRACTION_BOUNDS`` -- a refusal band spanning both
    primary measurements end to end, not a prior.
    """
    raw = tx.get("flush_aerosol_fraction", DEFAULT_FLUSH_AEROSOL_FRACTION)
    frac = float(raw)
    low, high = FLUSH_AEROSOL_FRACTION_BOUNDS
    if (
        not math.isfinite(frac)
        or frac < 0.0
        or 0.0 < frac < low
        or frac > high
    ):
        raise ValueError(
            "transmission.flush_aerosol_fraction must be 0 (off) or finite "
            f"in [{low}, {high}], got {raw!r}",
        )
    return frac


def _parse_flush_surface_deposition_fraction(tx: dict[str, Any]) -> float:
    """Read the per-100-cm2 toilet-flush surface deposition fraction (ADV-008).

    Absent resolves to ``DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2``
    (un-tuned log10 midpoint of Goforth 2024 Table 1 home toilet seat span).
    Explicit ``0.0`` disables fixture-scoped flush surface deposition. Any
    positive value must lie in
    ``FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS``.
    """
    raw = tx.get(
        "flush_surface_deposition_fraction",
        DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
    )
    try:
        frac = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "transmission.flush_surface_deposition_fraction must be numeric, "
            f"got {raw!r}",
        ) from exc
    low, high = FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS
    if (
        not math.isfinite(frac)
        or frac < 0.0
        or 0.0 < frac < low
        or frac > high
    ):
        raise ValueError(
            "transmission.flush_surface_deposition_fraction must be 0 (off) "
            f"or finite in [{low}, {high}], got {raw!r}",
        )
    return frac


def _coerce_high_touch_area_scale(raw: Any, key: str) -> float:
    """Validate one arm of the area sweep axis against the refusal band."""
    try:
        scale = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be numeric, got {raw!r}") from exc
    low, high = HIGH_TOUCH_AREA_SCALE_BOUNDS
    if not math.isfinite(scale) or scale <= 0.0 or scale < low or scale > high:
        raise ValueError(
            f"{key} is a sweep-arm guard, not a "
            f"physical bound: must be finite in [{low}, {high}], got {raw!r}",
        )
    return scale


def _parse_high_touch_area_scale(tx: dict[str, Any]) -> float:
    """Read the high-touch-area sweep axis (NORO-HIGH-TOUCH-AREA-01).

    Absent or ``1.0`` is the shipped declaration and bit-identical to the
    pre-change tree: the multiply is exact and no draw is taken. The band
    is a guard against a typo'd sweep arm, not a physical claim.
    """
    return _coerce_high_touch_area_scale(
        tx.get("high_touch_area_scale", DEFAULT_HIGH_TOUCH_AREA_SCALE),
        "transmission.high_touch_area_scale",
    )


def _parse_high_touch_area_scale_by_zone_class(
    tx: dict[str, Any],
) -> dict[str, float]:
    """Read per-zone-class multipliers on the same sweep axis.

    Absent or empty is the shipped declaration and bit-identical to today:
    a class absent from the map takes ``1.0``. The axis exists because the
    declared table is per-zone-class while the enumerated inventories scale
    with items and occupants, so the two differ by a class-dependent
    factor; it is a sweep arm, not a sourced value.
    """
    raw = tx.get("high_touch_area_scale_by_zone_class", {})
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise ValueError(
            "transmission.high_touch_area_scale_by_zone_class must be a "
            "mapping from zone class to multiplier",
        )
    scales: dict[str, float] = {}
    for zone_class, value in raw.items():
        if zone_class not in HIGH_TOUCH_AREA_M2:
            raise ValueError(
                "transmission.high_touch_area_scale_by_zone_class: unknown "
                f"zone class {zone_class!r}; allowed "
                f"{sorted(HIGH_TOUCH_AREA_M2)}",
            )
        scales[zone_class] = _coerce_high_touch_area_scale(
            value,
            f"transmission.high_touch_area_scale_by_zone_class.{zone_class}",
        )
    return scales


def cabin_wet_unit_mass_balance(
    aerosol_load: float,
    *,
    hours: float = 1.0,
    wet_unit_volume_m3: float = CABIN_WET_UNIT_VOLUME_M3,
    exhaust_m3_per_h: float = CABIN_WET_UNIT_EXHAUST_M3H,
) -> dict[str, float]:
    """Exact negative-pressure en-suite wet-unit exhaust mass balance (ADV-116).

    Models a closed prefabricated marine cabin wet unit (~4.5 m^3, 118.9 m^3/h
    = 26.42 ACH continuous overboard exhaust per ISO 7547 / USPH VSP / ASHRAE
    170) where door undercut make-up air flows *into* the wet unit, preventing
    direct backflow into sleeping-cabin living air (``living_air_dumped == 0``)
    and conserving mass analytically to machine precision (< 1e-12):
        exhausted_overboard + residual_wet_unit_end + living_air_dumped == aerosol_load
    """
    load = max(float(aerosol_load), 0.0)
    vol = max(float(wet_unit_volume_m3), 1e-6)
    q_exh = max(float(exhaust_m3_per_h), 0.0)
    ach = q_exh / vol
    dt_h = max(float(hours), 0.0)
    x = ach * dt_h
    f_vent = (-math.expm1(-x) / x) if x > 1e-12 else 1.0
    residual = load * math.exp(-x)
    exhausted = load * (-math.expm1(-x))
    living_air_dumped = 0.0
    closure_rel_error = (
        abs((exhausted + residual + living_air_dumped) - load) / load
        if load > 0.0
        else 0.0
    )
    return {
        "aerosol_load": load,
        "wet_unit_volume_m3": vol,
        "exhaust_m3_per_h": q_exh,
        "wet_unit_ach": ach,
        "f_vent": f_vent,
        "exhausted_overboard": exhausted,
        "residual_wet_unit_end": residual,
        "living_air_dumped": living_air_dumped,
        "closure_rel_error": closure_rel_error,
    }


def _parse_flush_cabin_emission(tx: dict[str, Any]) -> bool:
    """Whether a flush at a host's own fittings emits (corner sweep)."""
    return bool(tx.get("flush_cabin_emission", True))


def _parse_flush_cabin_wet_unit_exhaust(tx: dict[str, Any]) -> bool:
    """Whether cabin toilet flushes exhaust via en-suite negative-pressure wet unit (ADV-116).

    Defaults to True (ISO 7547 / USPH VSP / ASHRAE 170): stateroom toilet
    flushes exhaust overboard through the dedicated negative-pressure en-suite
    wet unit with zero direct dump into sleeping-cabin living air and zero
    recirculation into cabin-corridor HVAC supply. Pass False explicitly only
    for legacy whole-cabin dump comparisons.
    """
    raw = tx.get(
        "flush_cabin_wet_unit_exhaust", DEFAULT_FLUSH_CABIN_WET_UNIT_EXHAUST,
    )
    if not isinstance(raw, bool):
        raise ValueError(
            "transmission.flush_cabin_wet_unit_exhaust must be a boolean, "
            f"got {raw!r}",
        )
    return raw


def _parse_formed_stool_bowl_dispersion_fraction(tx: dict[str, Any]) -> float:
    """Parse formed-stool bowl dispersion fraction inside the Grade-B span (ADV-013)."""
    raw = tx.get(
        "formed_stool_bowl_dispersion_fraction",
        FORMED_STOOL_BOWL_DISPERSION_FRACTION,
    )
    if isinstance(raw, bool):
        raise ValueError(
            "transmission.formed_stool_bowl_dispersion_fraction must be a float "
            f"in {FORMED_STOOL_BOWL_DISPERSION_FRACTION_RANGE}, got {raw!r}",
        )
    val = float(raw)
    low, high = FORMED_STOOL_BOWL_DISPERSION_FRACTION_RANGE
    if not math.isfinite(val) or not (low <= val <= high):
        raise ValueError(
            "transmission.formed_stool_bowl_dispersion_fraction must lie inside "
            f"the registered Grade-B span [{low}, {high:.6f}], got {raw!r}",
        )
    return val


def _parse_flush_aerosol_exhaust_overboard(tx: dict[str, Any]) -> bool:
    """Whether sanitary toilet flush aerosol exhausts 100% overboard (ADV-007).

    Per USPH VSP / ISO 7547 / ASHRAE 170, marine head exhaust vents directly
    overboard rather than recirculating through cabin-corridor HVAC supply
    branches. Defaults to False so legacy configurations and unit tests stay
    bit-identical; when True, ``drain_flush_aerosol`` returns {} while local
    in-restroom flush aerosol exposure stays intact.
    """
    raw = tx.get("flush_aerosol_exhaust_overboard", False)
    if not isinstance(raw, bool):
        raise ValueError(
            "transmission.flush_aerosol_exhaust_overboard must be a boolean, "
            f"got {raw!r}",
        )
    return raw


def _parse_sanitary_exit_hand_wash(tx: dict[str, Any]) -> bool:
    """Whether susceptible restroom visitors apply enteric-scoped exit hand wash (ADV-089).

    Defaults to False so legacy configurations stay bit-identical (zero RNG
    consumption when off). When True, strictly scoped to enteric pathogen
    families (``0.0%`` drift on ``sars_cov2_resp`` and ``influenza_a``):
    susceptible enteric pickups apply per-agent compliance
    (``HAND_WASH_COMPLIANCE_RANGE``) and Hilton et al. (2025) field-study
    viral log10 removal (``HAND_WASH_FIELD_EFFICACY_LOG10_RANGE``) to pre-wash
    fixtures before post-wash exit ``door_lever`` recontamination, booking
    removed mass to ``sink_wash_epoch`` for exact EXTERNAL-SEQUESTER conservation.
    """
    raw = tx.get("sanitary_exit_hand_wash", False)
    if not isinstance(raw, bool):
        raise ValueError(
            "transmission.sanitary_exit_hand_wash must be a boolean, "
            f"got {raw!r}",
        )
    return raw


def _parse_sanitary_exit_door_recontamination_prob(tx: dict[str, Any]) -> float:
    """Probability an exiting restroom visitor touches the bare exit door handle post-wash (ADV-089).

    Door-recontamination comparisons require fixture-level sanitary surfaces
    (``transmission.fomite_representation`` in ``{'per_surface', 'item_instances'}``).
    When ``transmission.sanitary_exit_hand_wash=True`` with pooled sanitary
    surfaces (no ``door_lever`` fixture identity), explicitly configuring this
    key fails closed with ``ValueError`` in ``_init_sanitary_state``.
    """
    raw = tx.get(
        "sanitary_exit_door_recontamination_prob",
        DEFAULT_SANITARY_EXIT_DOOR_RECONTAMINATION_PROB,
    )
    if isinstance(raw, bool):
        raise ValueError(
            "transmission.sanitary_exit_door_recontamination_prob must be a "
            f"float in [0.0, 1.0], got {raw!r}",
        )
    val = float(raw)
    if not math.isfinite(val) or not (0.0 <= val <= 1.0):
        raise ValueError(
            "transmission.sanitary_exit_door_recontamination_prob must be in "
            f"[0.0, 1.0], got {raw!r}",
        )
    return val


def _parse_blackwater_plumbing(tx: dict[str, Any]) -> BlackwaterHoldingTank:
    """Build the ship's blackwater holding tank (always active; dict overrides nominals)."""
    raw = tx.get("blackwater_plumbing", True)
    if raw is True:
        return BlackwaterHoldingTank()
    if isinstance(raw, dict):
        if raw.get("enabled") is False:
            raise ValueError(
                "transmission.blackwater_plumbing.enabled=False is retired "
                "(see git tag pre-legacy-toggle-cleanup); blackwater plumbing is always active",
            )
        return BlackwaterHoldingTank(
            l_per_person_day=raw.get(
                "l_per_person_day", BLACKWATER_L_PER_PERSON_DAY,
            ),
            residence_hours=raw.get(
                "residence_hours", BLACKWATER_RESIDENCE_HOURS,
            ),
            emesis_drain_capture_fraction=raw.get(
                "emesis_drain_capture_fraction",
                EMESIS_DRAIN_CAPTURE_FRACTION,
            ),
        )
    raise ValueError(
        f"transmission.blackwater_plumbing={raw!r} is retired or unsupported "
        "(see git tag pre-legacy-toggle-cleanup); pass True or an override mapping",
    )


def _parse_dining_party_share(tx: dict[str, Any]) -> float:
    raw = tx.get("dining_party_contact_share", DEFAULT_DINING_PARTY_CONTACT_SHARE)
    share = float(raw)
    if not math.isfinite(share) or not 0.0 <= share <= 1.0:
        raise ValueError(
            "transmission.dining_party_contact_share must be in [0, 1], "
            f"got {raw!r}",
        )
    return share


@dataclass(frozen=True)
class NearFieldAir:
    """Declared near-field air compartment (AERO-NEAR-02)."""

    mode: str = DEFAULT_NEAR_FIELD_MODE
    interzonal_airflow_m3_per_hour: float = (
        DEFAULT_NEAR_FIELD_INTERZONAL_AIRFLOW_M3_PER_HOUR
    )
    neighbour_table_ratio: float = DEFAULT_NEAR_FIELD_NEIGHBOUR_TABLE_RATIO

    @property
    def active(self) -> bool:
        return self.mode == "two_box"


def _near_field_unit_fraction(block: dict[str, Any], key: str, default: float) -> float:
    raw = block.get(key, default)
    value = float(raw)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(
            f"transmission.near_field_air.{key} must be finite in [0, 1], got {raw!r}",
        )
    return value


def _parse_near_field_air(tx: dict[str, Any]) -> NearFieldAir:
    """Read the AERO-NEAR-02 two-box declaration."""
    block = tx.get("near_field_air") or {}
    if not isinstance(block, dict):
        raise ValueError("transmission.near_field_air must be a mapping")
    retired = {
        "retained_fraction",
        "cabin_berth_volume_m3",
        "table_seat_volume_m3",
    } & block.keys()
    if retired:
        raise ValueError(
            "transmission.near_field_air uses retired key(s) "
            f"{sorted(retired)}; use interzonal_airflow_m3_per_hour",
        )
    mode = str(block.get("mode", DEFAULT_NEAR_FIELD_MODE))
    if mode != "two_box":
        raise ValueError(
            f"transmission.near_field_air.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'two_box' is supported",
        )
    beta_raw = block.get(
        "interzonal_airflow_m3_per_hour",
        DEFAULT_NEAR_FIELD_INTERZONAL_AIRFLOW_M3_PER_HOUR,
    )
    beta = float(beta_raw)
    if not math.isfinite(beta) or beta <= 0.0:
        raise ValueError(
            "transmission.near_field_air.interzonal_airflow_m3_per_hour "
            f"must be finite and positive, got {beta_raw!r}",
        )
    rho = _near_field_unit_fraction(
        block, "neighbour_table_ratio", DEFAULT_NEAR_FIELD_NEIGHBOUR_TABLE_RATIO,
    )
    return NearFieldAir(
        mode=mode,
        interzonal_airflow_m3_per_hour=beta,
        neighbour_table_ratio=rho,
    )


@dataclass(frozen=True)
class DropletFieldSplit:
    """Declared droplet-emission partition (AERO-SPLIT-01).

    Continuous droplet emission divides three ways at the source: the far
    field's room-pool share, the near field's partner-bounded plume share,
    and a settled share routed to surfaces and decay. Sole active
    ``partition`` is the only executable mode; the pre-change whole-pool
    ``off`` spelling was retired in PR-06 and fails closed.
    """

    mode: str = DEFAULT_DROPLET_FIELD_SPLIT_MODE
    far_field_share: float = DEFAULT_DROPLET_FIELD_SPLIT_FAR_SHARE
    settled_share: float = DEFAULT_DROPLET_FIELD_SPLIT_SETTLED_SHARE

    @property
    def active(self) -> bool:
        return self.mode == "partition"

    @property
    def near_field_share(self) -> float:
        return 1.0 - self.far_field_share - self.settled_share


def _droplet_split_fraction(
    block: dict[str, Any],
    key: str,
    default: float,
) -> float:
    raw = block.get(key, default)
    value = float(raw)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(
            f"transmission.droplet_field_split.{key} must be finite in "
            f"[0, 1], got {raw!r}",
        )
    return value


@dataclass(frozen=True)
class EmesisEventPlume:
    """Declared coarse event-moment emesis exposure structure.

    ``event_pulse`` replaces the same-epoch compartment-averaged source-room
    dose with same-table/unit, adjacent-table/footprint, and room classes.
    The pre-change ``compartment_average`` spelling was retired in PR-06 and
    fails closed.
    """

    mode: str = DEFAULT_EMESIS_EVENT_PLUME_MODE
    pulse_minutes: float = DEFAULT_EMESIS_EVENT_PLUME_PULSE_MINUTES
    local_volume_m3: float = EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3
    adjacent_volume_m3: float = EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3
    air_speed_m_per_hour: float = EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H

    @property
    def active(self) -> bool:
        return self.mode == "event_pulse"


def _positive_plume_value(block: dict[str, Any], key: str, default: float) -> float:
    raw = block.get(key, default)
    value = float(raw)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(
            f"transmission.emesis_event_plume.{key} must be finite and "
            f"positive, got {raw!r}",
        )
    return value


def _parse_emesis_event_plume(tx: dict[str, Any]) -> EmesisEventPlume:
    raw = tx.get("emesis_event_plume")
    if isinstance(raw, str):
        raw = {"mode": raw}
    block = raw or {}
    if not isinstance(block, dict):
        raise ValueError(
            "transmission.emesis_event_plume must be a mapping or a mode string",
        )
    mode = str(block.get("mode", DEFAULT_EMESIS_EVENT_PLUME_MODE))
    if mode not in EMESIS_EVENT_PLUME_MODES:
        raise ValueError(
            f"transmission.emesis_event_plume.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'event_pulse' is supported",
        )
    return EmesisEventPlume(
        mode=mode,
        pulse_minutes=_positive_plume_value(
            block, "pulse_minutes", DEFAULT_EMESIS_EVENT_PLUME_PULSE_MINUTES,
        ),
        local_volume_m3=_positive_plume_value(
            block, "local_volume_m3", EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        ),
        adjacent_volume_m3=_positive_plume_value(
            block, "adjacent_volume_m3", EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        ),
        air_speed_m_per_hour=_positive_plume_value(
            block,
            "air_speed_m_per_hour",
            EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
        ),
    )


def _parse_droplet_field_split(tx: dict[str, Any]) -> DropletFieldSplit:
    """Read the AERO-SPLIT-01 emission partition."""
    block = tx.get("droplet_field_split") or {}
    if not isinstance(block, dict):
        raise ValueError("transmission.droplet_field_split must be a mapping")
    mode = str(block.get("mode", DEFAULT_DROPLET_FIELD_SPLIT_MODE))
    if mode != "partition":
        raise ValueError(
            f"transmission.droplet_field_split.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'partition' is supported",
        )
    far = _droplet_split_fraction(
        block, "far_field_share", DEFAULT_DROPLET_FIELD_SPLIT_FAR_SHARE,
    )
    settled = _droplet_split_fraction(
        block, "settled_share", DEFAULT_DROPLET_FIELD_SPLIT_SETTLED_SHARE,
    )
    if far + settled > 1.0:
        raise ValueError(
            "transmission.droplet_field_split shares must sum to <= 1, "
            f"got far_field_share {far} + settled_share {settled}",
        )
    return DropletFieldSplit(
        mode=mode,
        far_field_share=far,
        settled_share=settled,
    )


def _platform_id_from_cfg(cfg: dict[str, Any] | None) -> str:
    """Platform id parsed from the declared ``ship_graph.spatial_layout``
    path — the same convention ``orchestrator_init`` resolves the rhythm
    platform by, kept local so the transmission engine stays importable
    below it."""
    layout = str(
        ((cfg or {}).get("ship_graph") or {}).get("spatial_layout") or ""
    )
    parts = layout.replace("\\", "/").split("/")
    if "platforms" in parts:
        idx = parts.index("platforms")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return ""


@functools.lru_cache(maxsize=256)
def _platform_deck_manifest(platform_id: str) -> dict[str, Any]:
    """Read deck_manifest.json for *platform_id* (empty dict if absent)."""
    if not platform_id:
        return {}
    manifest_path = Path(REPO_ROOT) / "data" / "platforms" / platform_id / "deck_manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@functools.lru_cache(maxsize=256)
def _platform_spatial_zones(platform_id: str) -> tuple[dict[str, Any], ...]:
    """Read spatial_layout.json zones for *platform_id* (empty tuple if absent)."""
    if not platform_id:
        return ()
    layout_path = Path(REPO_ROOT) / "data" / "platforms" / platform_id / "spatial_layout.json"
    if not layout_path.is_file():
        return ()
    try:
        data = json.loads(layout_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    return tuple(z for z in (data.get("zones") or ()) if isinstance(z, dict))


def _open_deck_wind_entry(rec: Any) -> tuple[str, float] | None:
    """Extract ``(zone, wind_speed_m_s)`` from an ``open_deck`` opening record."""
    if not isinstance(rec, dict) or str(rec.get("type") or "") != "open_deck":
        return None
    zone = str(rec.get("zone") or "")
    if not zone:
        return None
    speed = rec.get("wind_speed_m_s")
    if speed is not None:
        return zone, float(speed)
    if float(rec.get("exchange_m3h") or 0.0) > 0.0:
        return zone, DEFAULT_WEATHER_DECK_WIND_SPEED_M_S
    return None


@functools.lru_cache(maxsize=256)
def _platform_weather_winds(platform_id: str) -> dict[str, float]:
    """Read open_deck ambient_openings wind speeds for *platform_id*."""
    af_path = (
        Path(REPO_ROOT) / "data" / "platforms" / platform_id / "air_flow_paths.json"
        if platform_id else None
    )
    if af_path is None or not af_path.is_file():
        return {}
    try:
        data = json.loads(af_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    winds: dict[str, float] = {}
    for rec in data.get("ambient_openings") or ():
        entry = _open_deck_wind_entry(rec)
        if entry is not None:
            zone, speed = entry
            winds[zone] = max(winds.get(zone, 0.0), speed)
    return winds


def _exposure_cap_scope_detail(platform_id: str) -> tuple[bool, str, str]:
    """Return ``(in_scope, vessel_class, scope_reason)`` for *platform_id*."""
    if not platform_id:
        return False, "", "no_platform_id"
    manifest = _platform_deck_manifest(platform_id)
    if not manifest:
        return False, "", "missing_deck_manifest"
    vessel_class = str(manifest.get("vessel_class") or "")
    if manifest.get("superseded_by"):
        return False, vessel_class, "superseded_platform"
    if vessel_class == "passenger_cruise":
        return True, vessel_class, "passenger_cruise_in_scope"
    label = vessel_class or "unspecified"
    return False, vessel_class, f"vessel_class_excluded:{label}"


def platform_in_exposure_cap_scope(platform_id: str) -> bool:
    """Whether EXPO-CAP-01 applies on *platform_id* (ADV-051 / ADV-083).

    Driven strictly by schema-native ``deck_manifest.json`` metadata: only
    active ``passenger_cruise`` hulls (excluding ``superseded_by`` legacy
    hulls, naval hulls, and starships) are in scope.
    """
    in_scope, _vessel_class, _reason = _exposure_cap_scope_detail(platform_id)
    return in_scope


def _parse_exposure_cap_enabled(tx: dict[str, Any]) -> bool:
    """Read ``transmission.exposure_cap.enabled`` (EXPO-CAP-01).

    Absent or true arms the cap; ``enabled: false`` is the labelled
    baseline — the pooled routes dose every susceptible in the air unit,
    byte-identical, and no cap stream is ever created. The platform gate
    (``platform_in_exposure_cap_scope``) is applied by the caller.
    """
    block = tx.get("exposure_cap")
    if block is None:
        return True
    if not isinstance(block, Mapping):
        raise ValueError("transmission.exposure_cap must be a mapping")
    enabled = block.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError(
            f"transmission.exposure_cap.enabled must be a bool, "
            f"got {enabled!r}",
        )
    return enabled


def _parse_exposure_cap_include_fixed_rings(tx: dict[str, Any]) -> bool:
    """Read ``transmission.exposure_cap.include_fixed_rings`` (RING-CAP-V1).

    Absent or false is the v13-measured baseline: the pre-committed fixed
    rings (cabin mates, same-table party) dose outside the per-epoch
    contact budget, and the pooled cohort draws the whole draw. True
    makes each shedder's fixed-ring deals consume its budget first —
    unavoidable contacts displace incidental pooled reach, so the cohort
    draws only the remainder. Inert while the cap itself is inactive.
    """
    block = tx.get("exposure_cap")
    if block is None:
        return False
    if not isinstance(block, Mapping):
        raise ValueError("transmission.exposure_cap must be a mapping")
    flag = block.get("include_fixed_rings", False)
    if not isinstance(flag, bool):
        raise ValueError(
            f"transmission.exposure_cap.include_fixed_rings must be a "
            f"bool, got {flag!r}",
        )
    return flag


def _parse_hazard_frailty(
    pathogen_id: str,
    dose_response: dict[str, Any],
) -> dict[str, Any] | None:
    """Resolve a pathogen's declared frailty draw, or None when unarmed.

    ``dose_response.frailty`` = ``{enabled, distribution, cv}`` — a
    continuous per-host multiplier on the infection hazard with mean
    pinned at 1.0 (FRAILTY-V1). Absent or ``enabled`` false resolves to
    None: zero draws, shipped behaviour bit-identical. ``cv`` is the
    declared coefficient of variation; ``cv`` 0 is the degenerate inert
    corner (multiplier identically 1.0, still written per host so the
    binding is auditable on the payload echo).
    """
    spec = dose_response.get("frailty")
    if spec is None:
        return None
    if not isinstance(spec, Mapping):
        raise ValueError(
            f"{pathogen_id}: dose_response.frailty must be a mapping, "
            f"got {spec!r}",
        )
    if not spec.get("enabled", False):
        return None
    unknown = set(spec) - {"enabled", "distribution", "cv"}
    if unknown:
        raise ValueError(
            f"{pathogen_id}: dose_response.frailty keys {sorted(unknown)} "
            "are not frailty fields; allowed: "
            f"{sorted(('enabled', 'distribution', 'cv'))}",
        )
    distribution = spec.get("distribution")
    if distribution not in HAZARD_FRAILTY_DISTRIBUTIONS:
        raise ValueError(
            f"{pathogen_id}: dose_response.frailty.distribution must be "
            f"one of {HAZARD_FRAILTY_DISTRIBUTIONS}, got {distribution!r}",
        )
    cv = spec.get("cv")
    if isinstance(cv, bool) or not isinstance(cv, (int, float)):
        raise ValueError(
            f"{pathogen_id}: dose_response.frailty.cv must be numeric, "
            f"got {cv!r}",
        )
    if not math.isfinite(float(cv)) or float(cv) < 0.0:
        raise ValueError(
            f"{pathogen_id}: dose_response.frailty.cv must be finite and "
            f">= 0, got {cv!r}",
        )
    return {"distribution": distribution, "cv": float(cv)}


@dataclass(frozen=True)
class CabinCooccupancy:
    """Declared cabin-mate co-occupancy partition (CABIN-OCC-01).

    ``time_partitioned`` splits a mate pair's epoch exposure by the two
    schedule tokens they stand on — co-asleep versus awake co-presence
    versus absent — so a confined pair no longer receives breathing-zone
    dose for 24 draws a day regardless of actual co-presence. Sole active
    ``time_partitioned`` is the only executable mode; retired ``off`` fails
    closed.
    """

    mode: str = DEFAULT_CABIN_COOCCUPANCY_MODE
    sleep_plume_share: float = DEFAULT_CABIN_SLEEP_PLUME_SHARE
    awake_plume_share: float = DEFAULT_CABIN_AWAKE_PLUME_SHARE
    confined_absence_hours_per_day: float = (
        DEFAULT_CONFINED_CABIN_ABSENCE_HOURS_PER_DAY
    )
    asleep_contact_share: float = DEFAULT_CABIN_ASLEEP_CONTACT_SHARE

    @property
    def active(self) -> bool:
        return self.mode == "time_partitioned"


def _cooccupancy_fraction(
    block: dict[str, Any],
    key: str,
    default: float,
) -> float:
    raw = block.get(key, default)
    value = float(raw)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(
            f"transmission.cabin_cooccupancy.{key} must be finite in "
            f"[0, 1], got {raw!r}",
        )
    return value


def _parse_cabin_cooccupancy(tx: dict[str, Any]) -> CabinCooccupancy:
    """Read the CABIN-OCC-01 co-occupancy declaration."""
    raw = tx.get("cabin_cooccupancy")
    if isinstance(raw, str):
        raw = {"mode": raw}
    block = raw or {}
    if not isinstance(block, dict):
        raise ValueError(
            "transmission.cabin_cooccupancy must be a mapping or a "
            "mode string",
        )
    mode = str(block.get("mode", DEFAULT_CABIN_COOCCUPANCY_MODE))
    if mode not in CABIN_COOCCUPANCY_MODES:
        raise ValueError(
            f"transmission.cabin_cooccupancy.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'time_partitioned' is supported",
        )
    absence_raw = block.get(
        "confined_absence_hours_per_day",
        DEFAULT_CONFINED_CABIN_ABSENCE_HOURS_PER_DAY,
    )
    absence = float(absence_raw)
    if not math.isfinite(absence) or not 0.0 <= absence <= 8.0:
        raise ValueError(
            "transmission.cabin_cooccupancy.confined_absence_hours_per_day "
            f"must be finite in [0, 8], got {absence_raw!r}",
        )
    return CabinCooccupancy(
        mode=mode,
        sleep_plume_share=_cooccupancy_fraction(
            block, "sleep_plume_share", DEFAULT_CABIN_SLEEP_PLUME_SHARE,
        ),
        awake_plume_share=_cooccupancy_fraction(
            block, "awake_plume_share", DEFAULT_CABIN_AWAKE_PLUME_SHARE,
        ),
        confined_absence_hours_per_day=absence,
        asleep_contact_share=_cooccupancy_fraction(
            block, "asleep_contact_share", DEFAULT_CABIN_ASLEEP_CONTACT_SHARE,
        ),
    )


def _parse_cabin_confined_fomite(tx: dict[str, Any]) -> str:
    """Read the NORO-CABIN-01 confined-cabin fomite scope declaration."""
    raw = tx.get("cabin_confined_fomite")
    if isinstance(raw, str):
        raw = {"mode": raw}
    block = raw or {}
    if not isinstance(block, dict):
        raise ValueError(
            "transmission.cabin_confined_fomite must be a mapping or a "
            "mode string",
        )
    mode = str(block.get("mode", DEFAULT_CABIN_CONFINED_FOMITE_MODE))
    if mode not in CABIN_CONFINED_FOMITE_MODES:
        raise ValueError(
            f"transmission.cabin_confined_fomite.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'own_cabin' is supported",
        )
    return mode


def _parse_isolated_quarters_deposits(tx: dict[str, Any]) -> str:
    """Read the ISO-QUARTERS-01 isolated-quarters deposit declaration."""
    raw = tx.get("isolated_quarters_deposits")
    if isinstance(raw, str):
        raw = {"mode": raw}
    block = raw or {}
    if not isinstance(block, dict):
        raise ValueError(
            "transmission.isolated_quarters_deposits must be a mapping or "
            "a mode string",
        )
    mode = str(block.get("mode", DEFAULT_ISOLATED_QUARTERS_DEPOSITS_MODE))
    if mode not in ISOLATED_QUARTERS_DEPOSITS_MODES:
        raise ValueError(
            f"transmission.isolated_quarters_deposits.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'deposits_only' is supported",
        )
    return mode


@dataclass(frozen=True)
class RoomAirRemoval:
    """Declared first-order ventilation removal on room air (ROOM-AIR-01).

    ``first_order`` doses a whole-epoch occupant at the epoch-mean
    concentration of a pool exchanging at the zone's declared ACH —
    ``(1 - e^-x)/x`` of the naive standing-mass dose, the factor the
    sanitary flush route already uses. Sole active ``first_order`` is the
    only executable mode; retired ``sealed`` fails closed. ``map_arm``
    selects the exchange map the factor reads, with sole active
    ``ambient_on``.
    """

    mode: str = DEFAULT_ROOM_AIR_REMOVAL_MODE
    default_ach_per_hour: float = DEFAULT_UNDECLARED_ACH_PER_HOUR
    map_arm: str = DEFAULT_ROOM_AIR_MAP_ARM
    balcony_outdoor_air_exchange_per_hour: float = BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR

    @property
    def active(self) -> bool:
        return self.mode == "first_order"


def _parse_room_air_removal(tx: dict[str, Any]) -> RoomAirRemoval:
    """Read the ROOM-AIR-01 ventilation-removal declaration (incl. ADV-139 balcony ACH)."""
    raw = tx.get("room_air_removal")
    if isinstance(raw, str):
        raw = {"mode": raw}
    block = raw or {}
    if not isinstance(block, dict):
        raise ValueError(
            "transmission.room_air_removal must be a mapping or a "
            "mode string",
        )
    mode = str(block.get("mode", DEFAULT_ROOM_AIR_REMOVAL_MODE))
    if mode not in ROOM_AIR_REMOVAL_MODES:
        raise ValueError(
            f"transmission.room_air_removal.mode={mode!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'first_order' is supported",
        )
    ach_raw = block.get(
        "default_ach_per_hour", DEFAULT_UNDECLARED_ACH_PER_HOUR,
    )
    ach = float(ach_raw)
    if not math.isfinite(ach) or ach < 0.0:
        raise ValueError(
            "transmission.room_air_removal.default_ach_per_hour must be "
            f"finite and non-negative, got {ach_raw!r}",
        )
    balcony_raw = block.get(
        "balcony_outdoor_air_exchange_per_hour",
        BALCONY_OUTDOOR_AIR_EXCHANGE_PER_HOUR,
    )
    balcony_ach = float(balcony_raw)
    if not math.isfinite(balcony_ach) or balcony_ach < 0.0:
        raise ValueError(
            "transmission.room_air_removal.balcony_outdoor_air_exchange_per_hour "
            f"must be finite and non-negative, got {balcony_raw!r}",
        )
    map_arm = str(block.get("map_arm", DEFAULT_ROOM_AIR_MAP_ARM))
    if map_arm not in ROOM_AIR_MAP_ARMS:
        raise ValueError(
            f"transmission.room_air_removal.map_arm={map_arm!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'ambient_on' is supported",
        )
    return RoomAirRemoval(
        mode=mode,
        default_ach_per_hour=ach,
        map_arm=map_arm,
        balcony_outdoor_air_exchange_per_hour=balcony_ach,
    )


def parse_room_air_map_arm(tx: dict[str, Any] | None) -> str:
    """The declared ``transmission.room_air_removal.map_arm``."""
    return _parse_room_air_removal(tx or {}).map_arm


def _parse_contact_class_exponent(tx: dict[str, Any]) -> float:
    """Read the class-directed contact exponent phi (CONTACT-SCALE-01).

    phi = 0 (the default) leaves a target's contacts distributed over the other
    occupants exactly as before, and takes the same code path, so a run is
    bit-identical to the pre-change tree. Non-zero phi reweights *which* class
    the same number of contacts land on; it never changes how many.
    """
    raw = tx.get("contact_class_exponent", DEFAULT_CONTACT_CLASS_EXPONENT)
    phi = float(raw)
    low, high = CONTACT_CLASS_EXPONENT_BOUNDS
    if not math.isfinite(phi) or not low <= phi <= high:
        raise ValueError(
            "transmission.contact_class_exponent must be finite in "
            f"[{low}, {high}], got {raw!r}",
        )
    return phi


def _parse_contact_rate(activity: str, raw: Any) -> dict[str, float]:
    """One activity's declared rate as a per-role mapping (CONTACT-ARCH-01).

    A bare number applies to every role; a mapping must name every role in
    ``CONTACT_RATE_ROLES``. Either way each value is finite and inside
    ``CONTACT_RATE_PER_HOUR_BOUNDS``.
    """
    key = f"transmission.activity_contacts.rates_per_hour.{activity}"
    if isinstance(raw, Mapping):
        missing = [r for r in CONTACT_RATE_ROLES if r not in raw]
        unknown = [r for r in raw if r not in CONTACT_RATE_ROLES]
        if missing or unknown:
            raise ValueError(
                f"{key} must map exactly the roles {list(CONTACT_RATE_ROLES)}; "
                f"missing {missing}, unknown {unknown}",
            )
        items = {str(r): raw[r] for r in CONTACT_RATE_ROLES}
    else:
        items = dict.fromkeys(CONTACT_RATE_ROLES, raw)
    low, high = CONTACT_RATE_PER_HOUR_BOUNDS
    out: dict[str, float] = {}
    for role, value in items.items():
        try:
            rate = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key}[{role}] must be a number, got {value!r}") from exc
        if not math.isfinite(rate) or not low <= rate <= high:
            raise ValueError(
                f"{key}[{role}] must be finite in [{low}, {high}] per hour, "
                f"got {value!r}",
            )
        out[role] = rate
    return out


def _parse_activity_saturation(block: Mapping[str, Any]) -> dict[str, float]:
    """Read ``activity_contacts.saturation_hours`` (CONTACT-ARCH-02).

    Optional and partial: only the activities named saturate; each value is
    a finite time-scale in hours inside ``CONTACT_SATURATION_HOURS_BOUNDS``,
    exclusive at zero. Absent, no activity saturates.
    """
    raw = block.get("saturation_hours")
    if raw is None:
        return {}
    key = "transmission.activity_contacts.saturation_hours"
    if not isinstance(raw, Mapping):
        raise ValueError(f"{key} must be a mapping over activities")
    unknown = [a for a in raw if a not in CONTACT_ACTIVITIES]
    if unknown:
        raise ValueError(f"{key} names unknown activities {unknown}")
    low, high = CONTACT_SATURATION_HOURS_BOUNDS
    out: dict[str, float] = {}
    for activity, value in raw.items():
        try:
            tau = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"{key}.{activity} must be a number of hours, got {value!r}",
            ) from exc
        if not math.isfinite(tau) or not low < tau <= high:
            raise ValueError(
                f"{key}.{activity} must be finite in ({low}, {high}] hours, "
                f"got {value!r}",
            )
        out[str(activity)] = tau
    return out


def _parse_activity_contacts(tx: dict[str, Any]) -> dict[str, dict[str, float]] | None:
    """Read ``transmission.activity_contacts`` (CONTACT-ARCH-01), or None.

    None -- the block absent or ``enabled: false`` -- keeps the uniform
    POLYMOD draw on its old code path and RNG. Enabled, every activity in
    ``CONTACT_ACTIVITIES`` must be declared: there is no default rate for any
    of them, and the block is only read under ``per_partner_contact``.
    """
    block = tx.get("activity_contacts")
    if not block:
        return None
    if not isinstance(block, Mapping):
        raise ValueError("transmission.activity_contacts must be a mapping")
    if not bool(block.get("enabled", False)):
        return None
    if _parse_contact_mode(tx) != "per_partner_contact":
        raise ValueError(
            "transmission.activity_contacts requires contact_mode "
            "per_partner_contact",
        )
    rates = block.get("rates_per_hour")
    if not isinstance(rates, Mapping):
        raise ValueError(
            "transmission.activity_contacts.rates_per_hour must be a mapping "
            f"over {list(CONTACT_ACTIVITIES)}",
        )
    missing = [a for a in CONTACT_ACTIVITIES if a not in rates]
    unknown = [a for a in rates if a not in CONTACT_ACTIVITIES]
    if missing or unknown:
        raise ValueError(
            "transmission.activity_contacts.rates_per_hour must declare every "
            f"activity in {list(CONTACT_ACTIVITIES)}; missing {missing}, "
            f"unknown {unknown}",
        )
    return {a: _parse_contact_rate(a, rates[a]) for a in CONTACT_ACTIVITIES}


def _parse_service_surface_knockout(cfg: dict[str, Any]) -> bool:
    """Whether this run knocks out the service-surface rate (SURF-KO-01).

    A diagnostic arm, off unless a run declares ``service_surface_knockout:
    {enabled: true}``. On, a food employee on shift in its service zone touches
    shared surfaces at the diner rate rather than the staff rate, which
    measures how much of the crew arm that one rate carries. It is not a
    production setting and the staff rate itself is unchanged.
    """
    block = cfg.get("service_surface_knockout")
    if block is None:
        return False
    if not isinstance(block, dict):
        raise ValueError(
            "service_surface_knockout must be a mapping with an 'enabled' key",
        )
    enabled = block.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError(
            f"service_surface_knockout.enabled must be a bool, got {enabled!r}",
        )
    return enabled


def _parse_density_cfg(tx: dict[str, Any]) -> dict[str, float]:
    provided = tx.get("density_dependent") or {}
    if not isinstance(provided, dict):
        provided = {}
    aliases = {
        "base_contacts": "base_contacts_per_day",
        "max_contacts": "max_contacts_per_day",
    }
    normalized = {aliases.get(k, k): v for k, v in provided.items()}
    return {
        **DEFAULT_DENSITY_CFG,
        **{
            k: float(v)
            for k, v in normalized.items()
            if k in DEFAULT_DENSITY_CFG
        },
    }


def _parse_heterogeneous_sigma(
    tx: dict[str, Any],
) -> tuple[dict[str, float], float, float]:
    het_raw = tx.get("heterogeneous_zone_dose") or {}
    if not isinstance(het_raw, dict):
        het_raw = {}
    sigma_map = dict(DEFAULT_HETEROGENEOUS_SIGMA_BY_ZONE_TYPE)
    provided_sigma = het_raw.get("sigma_by_zone_type") or {}
    if isinstance(provided_sigma, dict):
        for k, v in provided_sigma.items():
            sigma_map[str(k)] = float(v)
    sigma_service = float(
        het_raw.get("sigma_service", DEFAULT_HETEROGENEOUS_SIGMA_SERVICE),
    )
    sigma_default = float(
        het_raw.get("default_sigma", DEFAULT_HETEROGENEOUS_SIGMA_DEFAULT),
    )
    return sigma_map, sigma_service, sigma_default


def _parse_surface_cleaning_cfg(
    tx: dict[str, Any],
) -> dict[str, Any]:
    """Resolve surface-cleaning settings, retaining module defaults."""
    cleaning = tx.get("surface_cleaning", {})
    if cleaning is None:
        cleaning = {}
    if not isinstance(cleaning, Mapping):
        raise ValueError("transmission.surface_cleaning must be a mapping")
    routine = cleaning.get("routine", {})
    if routine is None:
        routine = {}
    outbreak = cleaning.get("outbreak_response", {})
    if outbreak is None:
        outbreak = {}
    if not isinstance(routine, Mapping):
        raise ValueError("surface_cleaning.routine must be a mapping")
    if not isinstance(outbreak, Mapping):
        raise ValueError("surface_cleaning.outbreak_response must be a mapping")
    routine_coverage, routine_events, routine_log10_reduction = (
        _parse_routine_cleaning_scalars(routine)
    )
    outbreak_coverage = float(
        outbreak.get("coverage", OUTBREAK_CLEANING_COVERAGE),
    )
    if not 0.0 <= outbreak_coverage <= 1.0:
        raise ValueError(
            "surface_cleaning.outbreak_response.coverage must be in [0,1]",
        )
    outbreak_events = float(
        outbreak.get("events_per_day", OUTBREAK_CLEANING_EVENTS_PER_DAY),
    )
    if outbreak_events < 0.0:
        raise ValueError(
            "surface_cleaning.outbreak_response.events_per_day must be >= 0",
        )
    return {
        "enabled": bool(cleaning.get("enabled", True)),
        "routine_coverage": routine_coverage,
        "routine_log10_reduction": routine_log10_reduction,
        "routine_events_per_day": routine_events,
        "routine_by_zone_class": _parse_cleaning_by_zone_class(
            routine.get("by_zone_class", {}),
            routine_coverage,
            routine_events,
            "routine",
        ),
        "outbreak_coverage": outbreak_coverage,
        "outbreak_log10_reduction": float(
            outbreak.get(
                "log10_reduction", OUTBREAK_DISINFECTION_LOG10_REDUCTION,
            ),
        ),
        "outbreak_events_per_day": outbreak_events,
        "outbreak_by_zone_class": _parse_cleaning_by_zone_class(
            outbreak.get("by_zone_class", {}),
            outbreak_coverage,
            outbreak_events,
            "outbreak_response",
        ),
    }


def _parse_routine_cleaning_scalars(
    routine: Mapping[str, Any],
) -> tuple[float, float, float]:
    """Parse and validate global routine-cleaning values."""
    routine_coverage = float(
        routine.get("coverage", ROUTINE_CLEANING_COVERAGE),
    )
    routine_events = float(
        routine.get("events_per_day", ROUTINE_CLEANING_EVENTS_PER_DAY),
    )
    if not 0.0 <= routine_coverage <= 1.0:
        raise ValueError("surface_cleaning.routine.coverage must be in [0,1]")
    if routine_events < 0.0:
        raise ValueError("surface_cleaning.routine.events_per_day must be >= 0")
    routine_log10_reduction = float(
        routine.get(
            "log10_reduction", ROUTINE_CLEANING_LOG10_REDUCTION,
        ),
    )
    if routine_log10_reduction < 0.0:
        raise ValueError(
            "surface_cleaning.routine.log10_reduction must be >= 0",
        )
    return routine_coverage, routine_events, routine_log10_reduction


def _parse_cleaning_by_zone_class(
    raw: Any,
    default_coverage: float,
    default_events: float,
    block: str,
) -> dict[str, dict[str, float]]:
    """Parse optional per-zone cleaning overrides for one config block."""
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise ValueError(
            f"surface_cleaning.{block}.by_zone_class must be a mapping",
        )
    by_zone_class: dict[str, dict[str, float]] = {}
    for zone_class, values in raw.items():
        if zone_class not in HIGH_TOUCH_AREA_M2:
            raise ValueError(
                f"unknown surface-cleaning zone class: {zone_class}",
            )
        if not isinstance(values, Mapping):
            raise ValueError(
                f"surface_cleaning.{block}.by_zone_class.{zone_class} "
                "must be a mapping",
            )
        unknown_fields = set(values) - {"coverage", "events_per_day"}
        if unknown_fields:
            raise ValueError(
                f"unknown fields in surface-cleaning zone class "
                f"{zone_class}: {sorted(unknown_fields)}",
            )
        coverage = float(values.get("coverage", default_coverage))
        events = float(values.get("events_per_day", default_events))
        if not 0.0 <= coverage <= 1.0:
            raise ValueError(
                f"surface_cleaning.{block}.by_zone_class.{zone_class}."
                "coverage must be in [0,1]",
            )
        if events < 0.0:
            raise ValueError(
                f"surface_cleaning.{block}.by_zone_class.{zone_class}."
                "events_per_day must be >= 0",
            )
        by_zone_class[zone_class] = {
            "coverage": coverage,
            "events_per_day": events,
        }
    return by_zone_class


@dataclass
class EmesisPatch:
    """The localised patch of soiled high-touch surface one emesis episode leaves.

    Filed against the unit key (zone or cabin compartment) the episode
    happened in, so the mass stays inside the bolus footprint instead of
    joining the zone-wide surface pool. ``occupant_share`` is the fraction
    of the unit's occupants the footprint can reach
    (``footprint_area / floor_area``, in (0, 1]); ``high_touch_area_m2`` is
    the footprint's share of the unit's high-touch inventory, so the patch's
    areal density equals the zone-wide share's density by construction --
    the extent of exposure shrinks, the per-touch dose does not.
    """

    mass: float               # GEC on soiled high-touch surface
    high_touch_area_m2: float  # footprint_share * high_touch_area, > 0
    occupant_share: float      # footprint_area / floor_area, in (0, 1]
    epoch: int                 # deposition epoch, for diagnostics
    source_agent_id: int | None = None  # biological emitter id for passive attribution


@dataclass(frozen=True)
class _ContactUnitCtx:
    """Loop-invariant context for one direct-contact mixing unit."""

    epoch: int
    unit_name: str
    zone_name: str
    hallway: bool
    occupants: list[KorkinAgent]
    shedders: list[tuple[KorkinAgent, float]]
    # The sampling pool contacts are drawn from: shedders + loaded carriers
    # under sole active ``carriers`` relay physics (ADV-038). Shedder-keyed
    # values (``shedder_ids``, ``total_shedding``, ``zone_mix``) stay on the
    # real shedder list.
    donors: list[tuple[KorkinAgent, float]]
    shedder_ids: list[int]
    total_shedding: float
    n_occupants: int
    present_ids: frozenset[int]
    cabin_confinement: bool
    zone_mix: EmissionMix | None
    zone_dc_factor: float
    use_partner: bool
    by_activity: bool
    use_het: bool
    pathogen_id: str


@dataclass(frozen=True)
class _DropletUnitState:
    """Loop-invariant air-unit state for the short-range droplet route."""

    epoch: int
    unit_name: str
    zone_name: str
    shedders: list[tuple[KorkinAgent, float]]
    emitted_shedders: list[tuple[KorkinAgent, float]]
    shedder_ids: list[int]
    pathogen_id: str
    n_occupants: int
    volume: float
    concentration: float
    total_aerosol: float
    vent_factor: float
    residence: float
    mix: EmissionMix | None
    emission_fraction: float
    pool_share: float
    near_field_on: bool
    in_compartment: bool
    # EXPO-CAP-01: the susceptibles the pooled far-field term may dose this
    # epoch (None = the uncapped labelled baseline: every susceptible).
    pool_recipients: frozenset[int] | None = None
    # ADV-012: per-shedder attributed far-field aerosol mass by target_id
    # so multi-shedder pooled dosing scales O(S) rather than O(S^2).
    pool_aerosol_by_target: dict[int, float] | None = None
    pool_source_aerosol_by_target: dict[int, dict[int, float]] | None = None
    # ADV-016/ADV-038: unit occupants and reciprocal dining-server proximity
    # shedder IDs for table/role-clustered near-field breathing-zone sampling.
    occupants: tuple[KorkinAgent, ...] = ()
    present_ids: frozenset[int] = frozenset()
    server_proximity_by_diner: dict[int, frozenset[int]] | None = None
    dining_staff_ids: frozenset[int] = frozenset()
    corridor_egress: bool = False
    shedder_weights: dict[int, float] = field(default_factory=dict)


def _agent_is_embarkation_immune(agent: Any, pathogen_id: str) -> bool:
    """Return pathogen-scoped embarkation immunity with duck-typed fallback."""
    checker = getattr(agent, "is_embarkation_immune", None)
    if callable(checker):
        return bool(checker(pathogen_id))
    return bool(getattr(agent, "immune", False))


@dataclass(frozen=True)
class TransmissionRuntime:
    """Optional simulation services in their historical constructor order."""

    strain_registry: StrainRegistry | None = None
    clock: SimClock | None = None
    rhythm_layer: Any | None = None
    zone_capacities: dict[str, int] | None = None


def _resolve_runtime_inputs(
    runtime: TransmissionRuntime | None,
    food_zone_multipliers: dict[str, float] | None = None,
    *runtime_args: Any,
    **runtime_fields: Any,
) -> tuple[TransmissionRuntime, dict[str, float] | None]:
    """Bind the historical arguments after cfg, including the optional food map."""
    if runtime is None:
        runtime = TransmissionRuntime(*runtime_args, **runtime_fields)
    elif runtime_args or runtime_fields:
        raise TypeError("Pass either runtime or individual runtime arguments")
    return runtime, food_zone_multipliers


@dataclass(frozen=True)
class _EmesisAirConditions:
    breathing_m3_per_hour: float
    removal_per_hour: float
    ventilation: float


@dataclass(frozen=True)
class _SanitaryPickupContext:
    """Immutable venue context for dwell-scaled sanitary hand-to-mouth delivery."""

    venue: str
    surface_mass: float
    epoch: int
    agent_doses: dict[int, float]
    matrix: ContactTracingMatrix
    agent_pathway_doses: dict[int, dict[str, float]] | None
    pathogen_id: str
    surface_attribution: DoseAttribution | None
    use_zone_rng: bool = True


class TransmissionCore:
    """Executes six transmission pathways per epoch.

    Pathways 1–4 are the original four-pathway model.  Pathway 5 (food
    contamination) and pathway 6 (environmental source) extend coverage
    to enteric foodborne and environmentally-colonised pathogens.

    Parameters
    ----------
    rng : np.random.Generator
        Shared RNG for reproducibility.
    zone_volumes : dict
        Zone name → volume in m³ (from spatial_layout.json).
    pathogen_profiles : dict, optional
        Pathogen ID → profile dict (from active_profiles.json).
    zone_types : dict, optional
        Zone name → type string (from spatial_layout.json).
    runtime : TransmissionRuntime, optional
        Grouped strain-registry, clock, rhythm and occupancy services. New
        callers should use this grouped form. Legacy arguments after cfg are
        food_zone_multipliers, strain_registry, clock, rhythm_layer and
        zone_capacities, in that order; that compatibility surface is frozen.
    """

    def __init__(
        self,
        rng: np.random.Generator,
        zone_volumes: dict[str, float] | None = None,
        pathogen_profiles: dict[str, dict] | None = None,
        zone_types: dict[str, str] | None = None,
        zone_ventilation: dict[str, str] | None = None,
        zone_floor_areas: dict[str, float] | None = None,
        sanitary_zone_map: dict[str, dict[str, str]] | None = None,
        confinement_isolation_factor: float = DEFAULT_CONFINEMENT_ISOLATION_FACTOR,
        corridor_direct_contact_factor: float = DEFAULT_CORRIDOR_DIRECT_CONTACT_FACTOR,
        cfg: dict[str, Any] | None = None,
        *runtime_args: Any,
        runtime: TransmissionRuntime | None = None,
        **runtime_fields: Any,
    ) -> None:
        runtime, food_zone_multipliers = _resolve_runtime_inputs(
            runtime, *runtime_args, **runtime_fields,
        )
        self.rng = rng
        self._event_schedule = runtime.rhythm_layer
        tx = (cfg or {}).get("transmission", {}) or {}
        self._init_clock_and_kinetics(runtime.clock, cfg)
        # ENV-SOURCE-01 emitter model, or None on the labelled baseline.
        # ShipSimulation populates it post-construction from the merged
        # hazard_sources declaration (same seam as zone_air_exchange).
        self.hazard_model: HazardSourceModel | None = None
        self.zone_volumes = zone_volumes or {}
        self.pathogen_profiles = pathogen_profiles or {}
        self.zone_types = zone_types or {}
        self.zone_ventilation = zone_ventilation or {}
        self.zone_floor_areas = zone_floor_areas or {}
        self.zone_metadata: dict[str, dict[str, Any]] = {}
        self.zone_exposure: dict[str, str] = {}
        self.zone_wind_speed_m_s: dict[str, float] = {}
        _init_pid = _platform_id_from_cfg(cfg)
        if _init_pid:
            self.set_zone_metadata(
                _platform_spatial_zones(_init_pid),
                zone_wind_speed_m_s=_platform_weather_winds(_init_pid),
            )
        self.zone_capacities: dict[str, int] = {
            str(k): int(v) for k, v in (runtime.zone_capacities or {}).items()
            if int(v) > 0
        }
        # Zone name -> clean air changes removed per hour from the platform's
        # air_flow_paths (Q_supply * (oa + (1 - oa) * filter_efficiency) / V_zone
        # plus ambient openings), the first-order removal rate the ROOM-AIR-01
        # residence factor reads. An empty map means no declared ventilation
        # removal. ShipSimulation populates it post-construction from
        # build_zone_air_exchange_map and binds a filter-efficiency rebuilder.
        self.zone_air_exchange_per_hour: dict[str, float] = {}
        self._air_exchange_builder: Callable[[float | None], dict[str, float]] | None = None
        self._current_hvac_filter_efficiency: float | None = None
        # ADV-169: current-epoch continuous airborne deposits recorded by
        # orchestrator_epoch / KorkinShipEngine so _pathway_hvac_airborne reads
        # strictly pre-epoch standing HVAC mass (continuous=False, f(x)) without
        # double-dosing current-epoch emissions already dosed in _pathway_droplet.
        self._epoch_airborne_deposits: dict[str, dict[str, float]] = {}
        # ROOM-AIR-PAIRED-VALIDATION-01 encounter witness. The zones whose
        # declared openings change the sole-active ambient_on room-air map
        # are held here only to sum over; nothing per-zone is reported.
        # ShipSimulation populates the set post-construction. Bookkeeping
        # only: no dose, draw or state reads these counters.
        self.room_air_changed_zones: frozenset[str] = frozenset()
        self._room_air_witness_person_hours = 0.0
        self._room_air_witness_airborne_dose = 0.0
        self._room_air_witness_airborne_dose_changed = 0.0
        self._room_air_witness_caregiver_dose = 0.0
        self.confinement_isolation_factor = confinement_isolation_factor
        self.corridor_direct_contact_factor = corridor_direct_contact_factor
        self.food_zone_multipliers = food_zone_multipliers or {}
        self._init_contact_config(cfg, tx)
        self._init_air_layout(tx)
        self._init_contact_modes(tx)
        self._init_sanitary_state(tx, sanitary_zone_map)
        self._init_cleaning_config(tx)
        self._init_pool_state()

        self._init_strain_tracking(cfg, runtime.strain_registry)

        # Protocol-driven pathway scalars (1.0 = no modification)
        self.direct_contact_scalar: float = 1.0
        self.droplet_scalar: float = 1.0
        raw_hvac_scalar = tx.get("hvac_airborne_scalar", 1.0)
        hvac_scalar = float(raw_hvac_scalar)
        if not math.isfinite(hvac_scalar) or hvac_scalar < 0.0:
            raise ValueError(
                f"transmission.hvac_airborne_scalar must be finite and >= 0, got {raw_hvac_scalar!r}"
            )
        self.hvac_airborne_scalar: float = hvac_scalar

        # SHIP-RHYTHM-02 §4.5: per-epoch fire probability for a pending
        # emesis episode outside a post-prandial window (1.0 inside). The
        # constant lives in rhythm_layer with the other rhythm defaults; the
        # gate stays inert while every agent's ``_rhythm_post_prandial``
        # flag is None — the labelled baseline.
        rhythm_cfg = (cfg or {}).get("rhythm", {}) or {}
        self._rhythm_pp_outside = 1.0 / max(
            float(rhythm_cfg.get(
                "post_prandial_emesis_multiplier",
                DEFAULT_POST_PRANDIAL_EMESIS_MULTIPLIER,
            )),
            1.0,
        )
        self._init_exposure_cap(cfg, tx)
        self._init_caregiver(tx)
        self._init_hazard_frailty()
        self._init_common_source(tx)

    def _init_caregiver_role_blocks(self, cg: dict[str, Any]) -> None:
        """Parse cleanup/tending/service role tables from ``transmission.caregiver``."""
        self._cg_cleanup = self._parse_caregiver_role(
            cg,
            "cleanup",
            {
                "response_probability": CAREGIVER_RESPONSE_PROBABILITY,
                "steward_response_probability":
                    CAREGIVER_STEWARD_RESPONSE_PROBABILITY,
                "cleanup_contacts": CAREGIVER_CLEANUP_CONTACTS,
                "report_probability": CAREGIVER_REPORT_PROBABILITY,
                "steward_fallback": True,
            },
            {"norwalk_gi": True},
        )
        self._cg_tending = self._parse_caregiver_role(
            cg,
            "tending",
            {
                "response_probability":
                    CAREGIVER_TENDING_RESPONSE_PROBABILITY,
                "tending_copresence_multiplier":
                    CAREGIVER_TENDING_COPRESENCE_MULTIPLIER,
                "tending_hours_per_day": CAREGIVER_TENDING_HOURS_PER_DAY,
                "report_probability":
                    CAREGIVER_TENDING_REPORT_PROBABILITY,
            },
            {"sars_cov2_resp": True, "influenza_a": True},
        )
        self._cg_service = self._parse_caregiver_role(
            cg,
            "service",
            {
                "service_episode_minutes": CAREGIVER_SERVICE_EPISODE_MINUTES,
                "report_probability":
                    CAREGIVER_SERVICE_REPORT_PROBABILITY,
                "service_touches": CAREGIVER_SERVICE_TOUCHES,
                "service_function_classes": [
                    "Hotel_Steward", "hotel_steward", "cabin_steward",
                ],
                # MEAL-SVC-01 / ADV-060: bidirectional cabin meal delivery
                # credits dose to both the steward and the confined host.
                "direction": "both",
                # ADV-060: "section" binds each cabin block (~10-15 cabins)
                # to one steward drawn once and reused.
                "service_responder_mode": "section",
                "service_section_cabins": (10, 15),
                "contact_factor": CAREGIVER_SERVICE_CONTACT_FACTOR,
            },
            {"*": True},
        )
        self._normalize_service_arms()

    def _init_caregiver_service_contact_rngs(self, entropy: Any) -> None:
        """Door-drop contact factors and dedicated delivery draw streams."""
        raw_factor = self._cg_service.get(
            "contact_factor", CAREGIVER_SERVICE_CONTACT_FACTOR
        )
        self._cg_service_contact = self._parse_service_contact_factor(
            raw_factor
        )
        self._cg_service["contact_factor"] = (
            list(raw_factor)
            if isinstance(raw_factor, (tuple, list))
            else raw_factor
        )
        self._service_contact_rng = (
            np.random.default_rng(
                np.random.SeedSequence(
                    entropy, spawn_key=(_SERVICE_CONTACT_STREAM_KEY,),
                ),
            )
            if entropy is not None
            and self._cg_service_contact[0] == "uniform"
            else None
        )
        raw_host_factor = self._cg_service.get("contact_factor_to_host")
        self._cg_service_to_host_contact = (
            None
            if raw_host_factor is None
            else self._parse_service_contact_factor(
                raw_host_factor, field="contact_factor_to_host"
            )
        )
        self._service_host_contact_rng = (
            np.random.default_rng(
                np.random.SeedSequence(
                    entropy,
                    spawn_key=(_SERVICE_HOST_CONTACT_STREAM_KEY,),
                ),
            )
            if entropy is not None
            and self._cg_service_to_host_contact is not None
            and self._cg_service_to_host_contact[0] == "uniform"
            else None
        )
        self._last_service_source_weights: dict[int, float] = {}
        self._last_service_hand_context: tuple[float, int | None, float] = (
            0.0, None, 0.0,
        )
        effective_host_factor = (
            raw_factor if raw_host_factor is None else raw_host_factor
        )
        self._cg_service["contact_factor_to_host_mode"] = (
            "shared" if raw_host_factor is None else "declared"
        )
        self._cg_service["contact_factor_to_host"] = (
            list(effective_host_factor)
            if isinstance(effective_host_factor, (tuple, list))
            else effective_host_factor
        )
        self._service_host_factor_stats = {"n": 0, "sum": 0.0}
        self._service_host_factor_sample: list[float] = []

    def _init_caregiver_runtime_state(self) -> None:
        """Per-voyage designation, telemetry, and section-steward state."""
        self._cg_designations: dict[tuple[int, str], dict[str, Any]] = {}
        self._cg_tending_epoch: dict[int, tuple[int, float]] = {}
        self._cg_absorbed_ids: set[int] = set()
        self.caregiver_telemetry: dict[str, float] = {
            # NORO-CAREGIVER-01 legacy keys (cleanup aliases, kept for
            # existing readouts).
            "caregiver_responses": 0,
            "steward_responses": 0,
            "caregiver_dose_delivered": 0.0,
            "caregiver_dose_credited": 0.0,
            "caregiver_reports": 0,
            # Per-role conformance counters (V1 §8.4).
            "cleanup_responses": 0,
            "cleanup_steward_responses": 0,
            "cleanup_dose_delivered": 0.0,
            "cleanup_dose_credited": 0.0,
            "cleanup_reports": 0,
            "tending_designations": 0,
            "tending_refusals": 0,
            "tending_epochs": 0,
            "tending_dose_delivered": 0.0,
            "tending_dose_credited": 0.0,
            "tending_reports": 0,
            "service_deliveries": 0,
            "service_dose_delivered": 0.0,
            "service_dose_credited": 0.0,
            "service_dose_to_host_delivered": 0.0,
            "service_dose_to_host_credited": 0.0,
            "service_reports": 0,
            "service_section_steward_draws": 0,
            "galley_crew_cabin_deliveries": 0,
            "galley_crew_emesis_cleanups": 0,
        }
        # MEAL-SVC-01 structure witnesses + sticky section state.
        # ``_service_stewards_by_host`` records every steward that
        # delivered to each confined host (uniform ~many, section ~1-2);
        # ``_service_section_*`` is the lazy cabin-block partition and
        # the per-section steward binding used only in section mode.
        self._service_stewards_by_host: dict[int, set[int]] = {}
        self._service_section_built = False
        self._service_section_by_unit: dict[str, int] = {}
        self._service_section_steward: dict[int, int] = {}
        self._service_section_count = 0
        self._service_section_rng = (
            self._spawn_service_stream()
            if self._cg_service["service_responder_mode"] == "section"
            else None
        )
        self._agents_by_id: dict[int, KorkinAgent] = {}

    def _init_caregiver(self, tx: dict[str, Any]) -> None:
        """CAREGIVER-V1 role grammar over the NORO-CAREGIVER-01 channel.

        ``transmission.caregiver`` owns the three role blocks
        (``cleanup``/``tending``/``service``); NORO-CAREGIVER-01's flat
        keys remain as the cleanup role's shorthand (spec §7 — the
        shipped tree predates the role layout and converges on it
        here). Each role's ``enabled`` is a bool or a per-pathogen map
        (``{pathogen_id: bool}``, ``"*"`` as the default key) because
        the transmission block is shared across pathogens.
        """
        cg = tx.get("caregiver") or {}
        mode = str(cg.get("mode", "on")).strip().lower()
        self.caregiver_mode = mode if mode in {"on", "off"} else "on"
        budget = str(cg.get("budget_mode", "reallocate")).strip().lower()
        self.caregiver_budget_mode = (
            budget if budget in {"reallocate", "additive"} else "reallocate"
        )
        self._cg_age_mult = {
            str(k): float(v)
            for k, v in (
                cg.get("care_response_by_host_age_band")
                or CAREGIVER_AGE_BAND_MULTIPLIERS
            ).items()
        }
        self._cg_draw_wt = {
            str(k): float(v)
            for k, v in (
                cg.get("responder_draw_weight_by_band")
                or CAREGIVER_RESPONDER_AGE_WEIGHTS
            ).items()
        }
        pf = cg.get("responder_protection_factor") or {}
        self._cg_protect_family = float(pf.get("family", 1.0))
        self._cg_protect_steward = tuple(
            pf.get("steward", CAREGIVER_STEWARD_PROTECTION_FACTOR)
        )
        self._init_caregiver_role_blocks(cg)
        seed_seq = getattr(
            getattr(self.rng, "bit_generator", None), "seed_seq", None,
        )
        entropy = getattr(seed_seq, "entropy", None)
        self._init_caregiver_service_contact_rngs(entropy)
        self._init_caregiver_runtime_state()

    def _normalize_service_arms(self) -> None:
        """Validate the MEAL-SVC-01 service-role arm grammar in place."""
        svc = self._cg_service
        direction = str(svc.get("direction", "responder")).strip().lower()
        svc["direction"] = (
            direction if direction in {"responder", "both"} else "responder"
        )
        mode = str(
            svc.get("service_responder_mode", "section")
        ).strip().lower()
        svc["service_responder_mode"] = (
            mode if mode in {"uniform", "section"} else "section"
        )
        lo_hi = svc.get("service_section_cabins") or (10, 15)
        try:
            lo, hi = int(lo_hi[0]), int(lo_hi[1])
        except (TypeError, IndexError, ValueError):
            lo, hi = 10, 15
        svc["service_section_cabins"] = (
            (lo, hi) if lo >= 1 and hi >= lo else (10, 15)
        )

    def _spawn_service_stream(self) -> np.random.Generator:
        """The dedicated section stream (same spawn-key convention as
        frailty/common-source): draws under section mode never consume
        the voyage stream, so a ``uniform`` cell is bit-identical to the
        shipped baseline."""
        seed_seq = getattr(
            getattr(self.rng, "bit_generator", None), "seed_seq", None,
        )
        entropy = getattr(seed_seq, "entropy", None)
        if entropy is None:
            return self.rng
        return np.random.default_rng(
            np.random.SeedSequence(
                entropy, spawn_key=(_SERVICE_SECTION_STREAM_KEY,),
            ),
        )

    @staticmethod
    def _parse_caregiver_role(
        cg: dict[str, Any],
        role: str,
        defaults: dict[str, Any],
        enabled_default: Any,
    ) -> dict[str, Any]:
        """One role block: defaults, flat-key shorthand (cleanup only),
        then the role's own ``transmission.caregiver.<role>`` overrides."""
        merged = dict(defaults)
        if role == "cleanup":
            # NORO-CAREGIVER-01's flat keys are this role's shorthand.
            for key in defaults:
                if key in cg:
                    merged[key] = cg[key]
        merged.update(cg.get(role) or {})
        enabled = merged.pop("enabled", enabled_default)
        out = dict(merged)
        out["enabled"] = enabled
        return out

    def _cg_role_enabled(self, role_cfg: dict[str, Any], pathogen_id: str) -> bool:
        """Per-pathogen enablement inside the shared caregiver tree."""
        enabled = role_cfg.get("enabled", False)
        if isinstance(enabled, dict):
            return bool(enabled.get(pathogen_id, enabled.get("*", False)))
        return bool(enabled)

    @staticmethod
    def _parse_service_contact_factor(
        raw: Any, field: str = "contact_factor",
    ) -> tuple:
        """Resolve ``service.contact_factor`` to a 3-tuple:
        ``("fixed", value, value)`` for a scalar or ``("uniform", lo, hi)``
        for a 2-sequence. Same arity keeps callers index-stable. Fails at
        spec-lands on a malformed value."""
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            value = float(raw)
            if not 0.0 <= value <= 1.0:
                raise ValueError(
                    f"caregiver.service.{field} scalar out of "
                    f"[0,1]: {raw!r}"
                )
            # Same length as the uniform arm (Sonar S8495); consumers use
            # spec[1] for fixed draws.
            return ("fixed", value, value)
        if isinstance(raw, (tuple, list)) and len(raw) == 2:
            lo, hi = float(raw[0]), float(raw[1])
            if not 0.0 <= lo <= hi <= 1.0:
                raise ValueError(
                    f"caregiver.service.{field} window out of "
                    f"[0,1] or inverted: {raw!r}"
                )
            return ("uniform", lo, hi)
        raise ValueError(
            f"caregiver.service.{field} must be a scalar or a "
            f"[lo, hi] pair, got {raw!r}"
        )

    def _service_contact_factor(self) -> float:
        """The contact discount one delivery applies to its dose."""
        spec = self._cg_service_contact
        if spec[0] == "fixed":
            return spec[1]
        rng = self._service_contact_rng or self.rng
        return float(rng.uniform(spec[1], spec[2]))

    def _service_host_contact_factor(self, shared_factor: float) -> float:
        """The steward->host direction's contact discount (MEAL-SVC-02).

        ``contact_factor_to_host`` absent -> the delivery's shared
        realized draw (status quo). A declared scalar/interval resolves
        on the host direction's own spawn of the dedicated stream
        family, so the shared realization — and the steward-side dose —
        is untouched. Every realized factor is recorded for the
        per-cell lottery witness.
        """
        spec = self._cg_service_to_host_contact
        if spec is None:
            factor = shared_factor
        elif spec[0] == "fixed":
            factor = spec[1]
        else:
            rng = self._service_host_contact_rng or self.rng
            factor = float(rng.uniform(spec[1], spec[2]))
        stats = self._service_host_factor_stats
        stats["n"] += 1
        stats["sum"] += factor
        sample = self._service_host_factor_sample
        if len(sample) < _SERVICE_HOST_FACTOR_SAMPLE_CAP:
            sample.append(factor)
        return factor

    _CG_MINOR_BANDS: frozenset[str] = frozenset({"0-4", "5-17", "child"})
    _CG_ELDERLY_BANDS: frozenset[str] = frozenset({"65-74", "75+", "senior"})

    @classmethod
    def _cg_age_key(cls, agent: KorkinAgent) -> str:
        """The spec's {child, adult, elderly} key for a roster age band."""
        band = str(getattr(agent, "age_band", "") or "")
        if band in cls._CG_MINOR_BANDS:
            return "child"
        if band in cls._CG_ELDERLY_BANDS:
            return "elderly"
        return "adult"

    def caregiver_resolved_block(self) -> dict[str, Any]:
        """The resolved caregiver config for payload echoes (V1 §8.2)."""
        def _role_view(role_cfg: dict[str, Any]) -> dict[str, Any]:
            return {
                k: (list(v) if isinstance(v, tuple) else v)
                for k, v in sorted(role_cfg.items())
            }

        return {
            "mode": self.caregiver_mode,
            "budget_mode": self.caregiver_budget_mode,
            "roles": {
                "cleanup": _role_view(self._cg_cleanup),
                "tending": _role_view(self._cg_tending),
                "service": _role_view(self._cg_service),
            },
            "care_response_by_host_age_band": dict(self._cg_age_mult),
            "responder_draw_weight_by_band": dict(self._cg_draw_wt),
            "responder_protection_factor": {
                "family": self._cg_protect_family,
                "steward": list(self._cg_protect_steward),
            },
        }

    def _init_hazard_frailty(self) -> None:
        """FRAILTY-V1 — the declared continuous per-host frailty surface.

        Resolves every pathogen's ``dose_response.frailty`` block once at
        init, so a malformed block raises at spec-lands, not mid-voyage.
        Draws run on a dedicated stream derived from the run's own seed
        material (``SeedSequence(entropy, spawn_key=(KEY,))``) — never
        ``self.rng`` and never a shared spawn index — so an armed arm
        cannot reorder the shared stream: arm-vs-baseline differences
        travel only through changed infection outcomes, and a run with no
        armed pathogen keeps the shipped draw order bit-identical.
        """
        self._hazard_frailty: dict[str, dict[str, Any]] = {}
        for pid, profile in (self.pathogen_profiles or {}).items():
            dose_response = (profile or {}).get("dose_response") or {}
            spec = _parse_hazard_frailty(str(pid), dose_response)
            if spec is not None:
                self._hazard_frailty[str(pid)] = spec
        if not self._hazard_frailty:
            self._frailty_rng = None
            return
        seed_seq = getattr(
            getattr(self.rng, "bit_generator", None), "seed_seq", None,
        )
        entropy = getattr(seed_seq, "entropy", None)
        self._frailty_rng = (
            np.random.default_rng(
                np.random.SeedSequence(
                    entropy, spawn_key=(_FRAILTY_STREAM_KEY,),
                ),
            )
            if entropy is not None
            else self.rng
        )

    # ── FOOD-COMMON-SOURCE-01: config and dedicated stream ───────────

    def _apply_common_source_mode_fields(self, cs: dict[str, Any]) -> None:
        """Resolve lot/handler/diner arm modes and titre/extent knobs."""
        self._cs_lot_mode = (
            "independent"
            if str(cs.get("lot_mode", "object")).strip().lower()
            == "independent"
            else "object"
        )
        mint_raw = cs.get("lot_mint_model", COMMON_SOURCE_LOT_MINT_MODEL_ABSENT)
        mint_norm = str(mint_raw).strip().lower()
        if mint_norm != "provisioned_source":
            raise ValueError(
                f"transmission.common_source.lot_mint_model={mint_raw!r} is retired or "
                "unsupported (see git tag pre-legacy-toggle-cleanup); "
                "only 'provisioned_source' is supported",
            )
        self._cs_lot_mint_model = "provisioned_source"
        self._cs_handler_mode = (
            "independent"
            if str(cs.get("handler_mode", "object")).strip().lower()
            == "independent"
            else "object"
        )
        self._cs_diner_mode = (
            "independent"
            if str(cs.get("diner_mode", "object")).strip().lower()
            == "independent"
            else "object"
        )
        titre_raw = cs.get("titre_draw_mode", "two_mode")
        titre_norm = str(titre_raw).strip().lower()
        if titre_norm != "two_mode":
            raise ValueError(
                f"transmission.common_source.titre_draw_mode={titre_raw!r} is retired or "
                "unsupported (see git tag pre-legacy-toggle-cleanup); "
                "only 'two_mode' is supported",
            )
        self._cs_titre_mode = "two_mode"
        self._cs_lot_extent_mode = (
            "declared"
            if str(cs.get("lot_extent_mode", "emergent")).strip().lower()
            == "declared"
            else "emergent"
        )
        self._cs_lot_state_redraw = (
            "per_window"
            if str(cs.get("lot_state_redraw", "per_object"))
            .strip().lower() == "per_window"
            else "per_object"
        )
        self._cs_posture = max(0.0, float(
            cs.get("food_safety_posture", 1.0),
        ))
        self._cs_lot_posture_coupling = bool(
            cs.get("lot_posture_coupling", False),
        )
        self._cs_ps_lot_layer_mode = COMMON_SOURCE_LOT_LAYER_MODE_ABSENT
        self._cs_ps_preparation_survival_mode = (
            COMMON_SOURCE_PREPARATION_SURVIVAL_MODE_ABSENT
        )
        self._cs_ps_q_by_item_line = None
        self._cs_ps_prevalence_scale = 1.0
        self._cs_ps_receipts_per_item_line = None
        self._cs_ps_lot_servings_scale_mode = (
            COMMON_SOURCE_LOT_SERVINGS_SCALE_MODE_ABSENT
        )
        self._cs_ss_mode = SUPPLY_STRUCTURE_MODE_ABSENT
        self._cs_ss_source_cluster = SUPPLY_STRUCTURE_SOURCE_CLUSTER_ABSENT
        self._cs_ss_venue_menu_mask = SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT
        self._cs_ss_lot_servings_multiplier = 1.0
        self._cs_ss_active = False

    @staticmethod
    def _coerce_positive_float(raw: Any) -> float | None:
        """Convert *raw* to a finite positive float, or None."""
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        return value if math.isfinite(value) and value > 0.0 else None

    @classmethod
    def _resolve_provisioned_station_pin(
        cls,
        raw_pin: Any,
        declared_weights: Any,
    ) -> tuple[list[str] | None, list[float] | None]:
        """Deduplicate station-zone pins and validate parallel positive weights."""
        if not isinstance(raw_pin, (list, tuple)):
            return None, None
        pin = [str(z).strip() for z in raw_pin if str(z).strip()]
        if not pin:
            return None, None
        has_weights = (
            isinstance(declared_weights, (list, tuple))
            and len(declared_weights) == len(pin)
        )
        deduped: list[str] = []
        weights: list[float] = []
        weights_valid = has_weights
        for i, zone_name in enumerate(pin):
            if zone_name in deduped:
                continue
            deduped.append(zone_name)
            if not weights_valid:
                continue
            weight = cls._coerce_positive_float(declared_weights[i])
            if weight is None:
                weights_valid = False
            else:
                weights.append(weight)
        return deduped, (weights if weights_valid else None)

    @staticmethod
    def _normalize_provisioned_mode(
        raw: Any,
        valid_modes: Any,
        default: str,
    ) -> str:
        """Normalize a provisioned-source mode string to a valid member."""
        mode = str(raw or default).strip().lower()
        return mode if mode in valid_modes else default

    def _resolve_provisioned_source_block(
        self,
        ps: dict[str, Any],
    ) -> Any:
        """PROVISIONED-SOURCE-01 registry resolution; returns resolved ``q_source``."""
        self._cs_ps_genotype_distribution = {}
        self._cs_ps_venue_arm = None
        registry = _provisioning_source_registry()
        self._cs_ps_source_id = str(
            ps.get("source_id")
            or registry.get("default_source")
            or _PROVISIONED_SOURCE_FALLBACK_ID
        )
        entry = (
            (registry.get("sources") or {}).get(self._cs_ps_source_id)
            or {}
        )
        ps_q = ps.get("q_source")
        if ps_q is None:
            ps_q = entry.get("q_source")
        ps_mix = ps.get("genotype_distribution")
        if ps_mix is None:
            ps_mix = entry.get("genotype_distribution")
        if isinstance(ps_mix, dict):
            self._cs_ps_genotype_distribution = ps_mix
        pin, weights = self._resolve_provisioned_station_pin(
            ps.get("station_zone_pin"),
            ps.get("station_zone_pin_weights"),
        )
        self._cs_ps_station_zone_pin = pin
        self._cs_ps_station_zone_weights = weights
        arm = str(ps.get("source_venue_arm") or "").strip()
        if arm:
            self._cs_ps_venue_arm = arm
        self._cs_ps_lot_layer_mode = self._normalize_provisioned_mode(
            ps.get("lot_layer_mode"),
            COMMON_SOURCE_LOT_LAYER_MODES,
            COMMON_SOURCE_LOT_LAYER_MODE_ABSENT,
        )
        self._cs_ps_preparation_survival_mode = (
            self._normalize_provisioned_mode(
                ps.get("preparation_survival_mode"),
                COMMON_SOURCE_PREPARATION_SURVIVAL_MODES,
                COMMON_SOURCE_PREPARATION_SURVIVAL_MODE_ABSENT,
            )
        )
        q_by_line = ps.get("q_source_by_item_line")
        if q_by_line is None:
            q_by_line = entry.get("q_source_by_item_line")
        self._cs_ps_q_by_item_line = (
            q_by_line if isinstance(q_by_line, dict) else None
        )
        self._cs_ps_prevalence_scale = ps.get("prevalence_scale", 1.0)
        self._cs_ps_receipts_per_item_line = ps.get(
            "receipts_per_item_line",
        )
        self._cs_ps_lot_servings_scale_mode = self._normalize_provisioned_mode(
            ps.get("lot_servings_scale_mode"),
            COMMON_SOURCE_LOT_SERVINGS_SCALE_MODES,
            COMMON_SOURCE_LOT_SERVINGS_SCALE_MODE_ABSENT,
        )
        self._resolve_supply_structure_block(ps.get("supply_structure"))
        return ps_q

    @staticmethod
    def _supply_structure_mode(ss: dict[str, Any]) -> str:
        mode = str(ss.get("mode") or SUPPLY_STRUCTURE_MODE_ABSENT)
        mode = mode.strip().lower()
        if mode not in SUPPLY_STRUCTURE_MODES:
            raise ValueError(f"unknown supply_structure.mode {mode!r}")
        return mode

    @staticmethod
    def _supply_structure_cluster_rung(ss: dict[str, Any]) -> str:
        cluster = ss.get("source_cluster") or {}
        if not isinstance(cluster, dict):
            raise ValueError("supply_structure.source_cluster must be a mapping")
        rung = str(
            cluster.get("rung")
            or cluster.get("mode")
            or SUPPLY_STRUCTURE_SOURCE_CLUSTER_ABSENT,
        ).strip().lower()
        if rung not in SUPPLY_STRUCTURE_SOURCE_CLUSTER_RUNGS:
            raise ValueError(f"unknown supply_structure.source_cluster {rung!r}")
        return rung

    @staticmethod
    def _supply_structure_menu_mask(ss: dict[str, Any]) -> str:
        menu = ss.get("venue_menu") or {}
        if not isinstance(menu, dict):
            raise ValueError("supply_structure.venue_menu must be a mapping")
        mask = str(
            menu.get("service_class_mask")
            or SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT,
        ).strip().lower()
        if mask not in SUPPLY_STRUCTURE_VENUE_MENU_MASKS:
            raise ValueError(f"unknown supply_structure.venue_menu {mask!r}")
        return mask

    @staticmethod
    def _supply_structure_lot_multiplier(ss: dict[str, Any]) -> float:
        scale = ss.get("lot_scale") or {}
        if not isinstance(scale, dict):
            raise ValueError("supply_structure.lot_scale must be a mapping")
        try:
            multiplier = float(scale.get("servings_multiplier", 1.0))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "supply_structure.lot_scale.servings_multiplier must be numeric",
            ) from exc
        if not math.isfinite(multiplier) or multiplier <= 0.0:
            raise ValueError(
                "supply_structure.lot_scale.servings_multiplier must be > 0",
            )
        return multiplier

    def _resolve_supply_structure_block(self, ss: Any) -> None:
        """Resolve SUPPLY-STRUCTURE-01 arms; absent/flat is the no-op baseline."""
        self._cs_ss_mode = SUPPLY_STRUCTURE_MODE_ABSENT
        self._cs_ss_source_cluster = SUPPLY_STRUCTURE_SOURCE_CLUSTER_ABSENT
        self._cs_ss_venue_menu_mask = SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT
        self._cs_ss_lot_servings_multiplier = 1.0
        self._cs_ss_active = False
        if ss is None:
            return
        if not isinstance(ss, dict):
            raise ValueError(
                "provisioned_source.supply_structure must be a mapping",
            )
        mode = self._supply_structure_mode(ss)
        rung = self._supply_structure_cluster_rung(ss)
        mask = self._supply_structure_menu_mask(ss)
        multiplier = self._supply_structure_lot_multiplier(ss)
        nondefault = (
            rung != SUPPLY_STRUCTURE_SOURCE_CLUSTER_ABSENT
            or mask != SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT
            or not math.isclose(
                multiplier, 1.0, rel_tol=0.0, abs_tol=1e-12,
            )
        )
        if mode == SUPPLY_STRUCTURE_MODE_ABSENT and nondefault:
            raise ValueError(
                "supply_structure.mode 'flat' requires default sub-arms; "
                "set mode 'declared' for a labelled structure arm",
            )
        self._cs_ss_mode = mode
        self._cs_ss_source_cluster = rung
        self._cs_ss_venue_menu_mask = mask
        self._cs_ss_lot_servings_multiplier = multiplier
        self._cs_ss_active = mode == "declared" or nondefault

    def _cs_supply_structure_echo(self) -> dict[str, Any]:
        return {
            "mode": self._cs_ss_mode,
            "source_cluster": {"rung": self._cs_ss_source_cluster},
            "venue_menu": {"service_class_mask": self._cs_ss_venue_menu_mask},
            "lot_scale": {
                "servings_multiplier": self._cs_ss_lot_servings_multiplier,
            },
        }

    @staticmethod
    def _coerce_zone_meta(z: Any) -> tuple[str, dict[str, Any], str] | None:
        if not isinstance(z, Mapping):
            return None
        zid = str(z.get("id") or z.get("name") or "")
        if not zid:
            return None
        rec = dict(z)
        rec.setdefault("name", zid)
        return zid, rec, str(z.get("exposure") or "")

    def set_zone_metadata(
        self,
        zones: Any,
        *,
        zone_wind_speed_m_s: Mapping[str, float] | None = None,
    ) -> None:
        """Register full spatial_layout zone records and open-deck winds (ADV-040, ADV-052)."""
        for z in zones or ():
            parsed = self._coerce_zone_meta(z)
            if parsed is None:
                continue
            zid, rec, exp = parsed
            self.zone_metadata[zid] = rec
            if exp:
                self.zone_exposure[zid] = exp
        for zid, spd in (zone_wind_speed_m_s or {}).items():
            self.zone_wind_speed_m_s[str(zid)] = float(spd)
        if hasattr(self, "_cs_venue_selfserve"):
            self._cs_venue_selfserve.clear()

    def _dining_service_type(self, zone_name: str) -> str:
        """Resolve dining service type from full zone metadata when present (ADV-040)."""
        parent = self.compartment_parent(zone_name)
        rec = self.zone_metadata.get(parent)
        if rec is not None:
            return resolve_dining_service_type(rec)
        return resolve_dining_service_type({"name": parent})

    def _cs_supply_structure_service_type(self, zone: str) -> str:
        return self._dining_service_type(zone)

    def _cs_supply_structure_menu_allows(self, zone: str, item: str) -> bool:
        if (
            not self._cs_ss_active
            or self._cs_ss_venue_menu_mask == SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT
            or item not in _SUPPLY_STRUCTURE_MENU_ITEM_LINES
        ):
            return True
        service = self._cs_supply_structure_service_type(zone)
        allowed = _SUPPLY_STRUCTURE_MENU_MASK_ITEMS[
            self._cs_ss_venue_menu_mask
        ].get(service, _SUPPLY_STRUCTURE_MENU_ITEM_LINES)
        return item in allowed

    def _cs_supply_structure_stations(
        self,
        stations: list[tuple[str, str]],
    ) -> list[tuple[str, str]]:
        if not self._cs_ss_active or self._cs_ss_venue_menu_mask == (
            SUPPLY_STRUCTURE_VENUE_MENU_MASK_ABSENT
        ):
            return stations
        return [
            station for station in stations
            if self._cs_supply_structure_menu_allows(*station)
        ]

    def _cs_supply_structure_cluster_key(
        self,
        zone: str,
        item: str,
    ) -> tuple[str, ...]:
        rung = self._cs_ss_source_cluster
        if rung == "line_shared":
            return ("line", "all", item)
        if rung == "venue_group_shared":
            return (
                "venue_group",
                self._cs_supply_structure_service_type(zone),
                item,
            )
        if rung == "fleet_shared":
            return ("fleet", "all", "all")
        return ("station", zone, item)

    def _cs_supply_structure_cluster_id(self, key: tuple[str, ...]) -> str:
        kind = key[0]
        if kind == "fleet":
            return "fleet"
        if kind == "line":
            return f"line|{key[2]}"
        if kind == "venue_group":
            return f"venue_group|{key[1]}|{key[2]}"
        return f"station|{key[1]}|{key[2]}"

    def _cs_supply_structure_clusters(
        self,
        stations: list[tuple[str, str]],
    ) -> tuple[list[tuple[str, ...]], dict[tuple[str, ...], list[tuple[str, str]]]]:
        clusters: dict[tuple[str, ...], list[tuple[str, str]]] = {}
        order: list[tuple[str, ...]] = []
        for station in stations:
            key = self._cs_supply_structure_cluster_key(*station)
            if key not in clusters:
                clusters[key] = []
                order.append(key)
            clusters[key].append(station)
        return order, clusters

    def _cs_supply_structure_counts(
        self,
        objects: list[dict[str, Any]],
    ) -> dict[str, Any]:
        counts: dict[str, Any] = {
            "n_lots": len(objects),
            "n_contaminated_lots": len(objects),
            "contaminated_by_item_line": {},
            "contaminated_by_preparation_class": {},
            "contaminated_by_supply_stratum": {},
            "contaminated_by_service_type": {},
            "contaminated_by_source_cluster": {},
        }
        for obj in objects:
            item = str(obj.get("item_label") or "")
            meta = _COMMON_SOURCE_ITEM_LINE_META.get(item, {})
            fields = {
                "contaminated_by_item_line": item or "unknown",
                "contaminated_by_preparation_class": str(
                    meta.get("preparation_class")
                    or obj.get("preparation_class")
                    or "unknown"
                ),
                "contaminated_by_supply_stratum": str(
                    meta.get("supply_stratum")
                    or obj.get("supply_stratum")
                    or "unknown"
                ),
                "contaminated_by_service_type": (
                    self._cs_supply_structure_service_type(
                        str(obj.get("zone") or ""),
                    )
                ),
                "contaminated_by_source_cluster": str(
                    obj.get("source_cluster_id") or "independent"
                ),
            }
            for key, value in fields.items():
                bucket = counts[key]
                bucket[value] = bucket.get(value, 0) + 1
        return counts

    def _init_common_source_state_buckets(self) -> None:
        """Mutable per-voyage common-source witnesses and object state.

        FOOD-3 chain semantics: ``exposures`` counts serving/taker credit
        events (not unique exposed people); ``infections`` counts new,
        non-superinfection establishments whose dominant pathway family is
        ``common_source_food``.
        """
        self.common_source_telemetry = {
            "events_provisioned_lot": 0,
            "events_ill_handler": 0,
            "events_ill_diner": 0,
            "takers_served": 0,
            "dose_credited": 0.0,
            "objects_provisioned_lot": 0,
            "objects_ill_handler": 0,
            "objects_ill_diner": 0,
            "objects_minted": 0,
            "exposures": 0,
            "infections": 0,
            "handler_food_infections": 0,
            "lots_minted": 0,
            "servings_served": 0,
            "servings_served_provisioned_lot": 0,
            "servings_served_ill_handler": 0,
            "servings_served_ill_diner": 0,
            "pans_emitted": 0,
            "object_windows": 0,
            "multi_pan_windows": 0,
            "objects_exhausted": 0,
            "objects_perished": 0,
        }
        self.common_source_lots_by_item_line: dict[str, int] = {}
        self.secondary_fomite_cascade_telemetry: dict[str, Any] = (
            init_secondary_cascade_telemetry()
        )
        self.zone_occupancy_person_time_telemetry: dict[str, Any] = (
            init_zone_occupancy_person_time_telemetry()
        )
        self._obs_hand_surface_compartments: dict[tuple[int, str], dict[str, float]] = {}
        self._obs_cum_fomite_compartment_dose: dict[tuple[int, str], dict[str, float]] = {}
        self._obs_flow_pickup_compartments: dict[int, dict[str, float]] = {}
        self._cs_dining_zones = [
            z for z, t in (self.zone_types or {}).items() if t == "Dining"
        ]
        self._cs_rates = {}
        self._cs_lot_plan = {}
        self._cs_lot_plan_done = False
        self._cs_provisioned_source = {}
        self._cs_contaminated_stations = {}
        self._cs_venue_pin_rng = None
        self._cs_windows = {}
        self._cs_members_epoch = -1
        self._cs_members = {}
        self._cs_event_counter = 0
        self._cs_objects = {}
        self._cs_object_log = []
        self._cs_object_counter = 0
        self._cs_receipt_log = []
        self._cs_receipt_counter = 0
        self._cs_voyage_closed = False
        self._cs_spans = {}
        self._cs_venue_selfserve = {}
        self._cs_event_log = []
        self.common_source_receipt_planner_witness: dict[str, dict[str, Any]] = {}

    def _maybe_arm_common_source_rng(self) -> None:
        armed = self.common_source_mode == "on" and any(
            (p or {}).get("common_source_events", {}).get("enabled", False)
            for p in (self.pathogen_profiles or {}).values()
        )
        self._cs_rng = None
        self._cs_seed_seq = None
        if not armed:
            return
        seed_seq = getattr(
            getattr(self.rng, "bit_generator", None), "seed_seq", None,
        )
        entropy = getattr(seed_seq, "entropy", None)
        self._cs_seed_seq = (
            np.random.SeedSequence(
                entropy, spawn_key=(_COMMON_SOURCE_STREAM_KEY,),
            )
            if entropy is not None
            else None
        )
        self._cs_rng = (
            np.random.default_rng(self._cs_seed_seq)
            if self._cs_seed_seq is not None
            else self.rng
        )
        self._cs_draw_voyage_rates()

    def _init_common_source(
        self,
        tx: dict[str, Any],
    ) -> None:
        """FOOD-COMMON-SOURCE-01 — synchronized common-source food events.

        ``transmission.common_source`` owns the global gate: ``mode: on``
        (shipped default — the better physics ships on) or ``off`` (the
        labelled pre-mechanism baseline). Within ``on``, a pathogen still
        needs its own ``common_source_events.enabled`` — both gates must
        pass for an event to exist, and every unarmed profile is a strict
        no-op by construction.

        Every draw the mechanism makes — the per-voyage rate draws, the
        lot plan, the per-window Bernoulli, cohort take-share, titres —
        runs on a dedicated stream keyed at ``_COMMON_SOURCE_STREAM_KEY``,
        spawned only when at least one profile is armed. ``mode: off``
        (or no armed profile) spawns nothing, so the baseline is
        bit-identical: no draws anywhere, and no code path reaches the
        shared stream.
        """
        cs = tx.get("common_source") or {}
        self.common_source_mode = str(
            cs.get("mode", "on"),
        ).strip().lower()
        self._apply_common_source_mode_fields(cs)
        ps = cs.get("provisioned_source")
        if not isinstance(ps, dict):
            ps = {}
        ps_q = self._resolve_provisioned_source_block(ps)
        self._cs_cfg = dict(cs)
        if ps_q is not None:
            self._cs_cfg["q_source"] = ps_q
        self._init_common_source_state_buckets()
        self._maybe_arm_common_source_rng()

    def _cs_draw_voyage_rates(self) -> None:
        # Each arm's mode picks that arm's rate names; the composition
        # keeps the v1 draw order lot → handler → diner, so the
        # all-independent mix draws the v1 triple verbatim
        # (bit-identical to the pre-change tree).
        rate_names = (
            _COMMON_SOURCE_LOT_MINT_VOYAGE_RATES[self._cs_lot_mint_model][
                self._cs_lot_mode]
            + _COMMON_SOURCE_ARM_VOYAGE_RATES["ill_handler"][
                self._cs_handler_mode]
            + _COMMON_SOURCE_ARM_VOYAGE_RATES["ill_diner"][
                self._cs_diner_mode]
        )
        for pid, profile in (self.pathogen_profiles or {}).items():
            if not (profile or {}).get(
                "common_source_events", {},
            ).get("enabled", False):
                continue
            self._cs_rates[str(pid)] = {
                name: self._cs_draw(name, pid)
                for name in rate_names
            }

    def _cs_spec_range(
        self,
        name: str,
        pathogen_id: str,
        cs_block: dict[str, Any] | None = None,
    ) -> tuple[float, float]:
        """Resolve a constant's (lo, hi): profile block > tx cfg > frozen."""
        default_range, _kind = _COMMON_SOURCE_SPECS[name]
        value = self._cs_cfg.get(name)
        block = (self.pathogen_profiles.get(pathogen_id) or {}).get(
            "common_source_events", {},
        ) if cs_block is None else cs_block
        if isinstance(block, dict) and name in block:
            value = block[name]
        if value is None:
            return float(default_range[0]), float(default_range[1])
        if isinstance(value, (list, tuple)) and len(value) == 2:
            return float(value[0]), float(value[1])
        return float(value), float(value)

    def _cs_titre_spec(self, source_kind: str) -> str:
        """The titre spec a draw site resolves under ``_cs_titre_mode``.

        Sole-active ``two_mode``: a ``provisioned_lot`` site IS the
        implicated denominator — the object only mints conditional on the
        voyage carrying a contaminated lot — so it draws the implicated band;
        any other titre site is background stock and draws the background
        band. Retired ``"background"`` fails closed. The draw consumes exactly
        one uniform per titre.
        """
        if source_kind == "provisioned_lot":
            return "lot_titre_implicated_gec_per_g"
        return "lot_titre_background_gec_per_g"

    def _cs_draw(
        self,
        name: str,
        pathogen_id: str,
        cs_block: dict[str, Any] | None = None,
        rng: np.random.Generator | None = None,
    ) -> float:
        """One draw of a named constant on the dedicated stream — or on
        a caller-supplied partition (a lot object's own stream under
        ``lot_state_redraw: "per_window"``), which the shared stream
        then never sees."""
        lo, hi = self._cs_spec_range(name, pathogen_id, cs_block)
        lo = max(0.0, lo)
        hi = max(lo, hi)
        if lo == hi:
            return lo
        _range, kind = _COMMON_SOURCE_SPECS[name]
        stream = self._cs_rng if rng is None else rng
        if kind == "int":
            return float(stream.integers(int(lo), int(hi) + 1))
        if kind == "loguniform":
            return float(10.0 ** stream.uniform(
                math.log10(lo), math.log10(hi),
            ))
        return float(stream.uniform(lo, hi))

    def _init_exposure_cap(
        self,
        cfg: dict[str, Any] | None,
        tx: dict[str, Any],
    ) -> None:
        """EXPO-CAP-01 — per-shedder per-epoch pooled-route reach budget.

        The contact-structure record (Pung et al. 2022, Nat Commun
        13:1956, cruise-ship wearables — passengers median ~20 unique
        close contacts/day, crew ~10; POLYMOD 13.4/day control arm;
        Shirreff et al. 2024 aggregate contact rate is frequency-
        independent, i.e. contacts do not scale with venue occupancy)
        bounds a host's dose-forming exposure set by its contact budget,
        not by the venue's capacity. When active, each shedder's
        pooled-air reach per epoch — the droplet far-field pool and the
        HVAC downstream drift, the two routes that otherwise dose every
        susceptible in the air unit — is bounded by a Poisson draw of
        that budget on the dedicated ``_exposure_cap_rng`` stream, which
        is spawned only while the cap is active, so the labelled
        baseline (``enabled: false``) consumes zero extra draws and
        stays byte-identical. Application is gated to the cruise platform
        scope (``platform_in_exposure_cap_scope``); naval hulls and
        legacy platforms are unchanged either way.
        """
        self._exposure_cap_platform_id = _platform_id_from_cfg(cfg)
        self._exposure_cap_configured = _parse_exposure_cap_enabled(tx)
        (
            self._exposure_cap_in_scope,
            self._exposure_cap_vessel_class,
            self._exposure_cap_scope_reason,
        ) = _exposure_cap_scope_detail(self._exposure_cap_platform_id)
        self._exposure_cap_active = (
            self._exposure_cap_configured and self._exposure_cap_in_scope
        )
        if not self._exposure_cap_active:
            self._exposure_cap_rng = None
        else:
            seed_seq = getattr(
                getattr(self.rng, "bit_generator", None), "seed_seq", None,
            )
            self._exposure_cap_rng = (
                np.random.default_rng(seed_seq.spawn(1)[0])
                if seed_seq is not None
                else self.rng
            )
        self._exposure_cap_include_fixed_rings = (
            _parse_exposure_cap_include_fixed_rings(tx)
        )
        self._exposure_budgets: dict[tuple[int, str, int], int] = {}
        self._exposure_budget_epoch = -1
        # agent_id -> agent, populated by register_cabin_berths so a
        # shedder's cabin-mate and table ring partners are resolvable
        # outside its own air unit. No draws; the map alone changes
        # nothing.
        self._agent_by_id: dict[int, KorkinAgent] = {}

    def exposure_cap_echo(self) -> dict[str, Any]:
        """Explicit runtime status of EXPO-CAP-01 for result payload echo (ADV-051 / ADV-083)."""
        return {
            "platform_id": self._exposure_cap_platform_id,
            "vessel_class": self._exposure_cap_vessel_class,
            "configured_enabled": self._exposure_cap_configured,
            "requested_enabled": self._exposure_cap_configured,
            "platform_in_scope": self._exposure_cap_in_scope,
            "active": self._exposure_cap_active,
            "effective_enabled": self._exposure_cap_active,
            "scope_reason": self._exposure_cap_scope_reason,
            "stateroom_exempt": True,
            "hvac_coupled": False,
        }

    def _init_clock_and_kinetics(
        self,
        clock: SimClock | None,
        cfg: dict[str, Any] | None,
    ) -> None:
        # The run's one clock, so an immunity parameter written in days of
        # natural history is aged on the same grid the biology advances on.
        self.clock = clock if clock is not None else SimClock.from_config(cfg)
        self.inhaled_air_volume_m3_per_epoch = self.clock.amount_per_epoch(
            BREATHING_RATE_M3_PER_DAY,
        )
        # Two pool fractions read off a standing mass rather than off an
        # emission, so each needs the conversion its own kinetics implies:
        # ingestion removes a share of the pool and compounds, while delivery
        # is a flux out of an undepleted load and divides.
        self.food_ingestion_fraction_per_epoch = self.clock.decay_per_epoch(
            FOOD_INGESTION_FRACTION_PER_DAY,
        )
        self.env_delivery_fraction_per_epoch = self.clock.amount_per_epoch(
            ENV_DELIVERY_FRACTION_PER_DAY,
        )

    def _init_contact_config(
        self,
        cfg: dict[str, Any] | None,
        tx: dict[str, Any],
    ) -> None:
        self.dining_party_contact_share = _parse_dining_party_share(tx)
        self.service_surface_knockout = _parse_service_surface_knockout(
            cfg or {},
        )
        self.contact_class_exponent = _parse_contact_class_exponent(tx)
        # phi is only ever exactly 0.0 by default or declaration; any other
        # value, however small, is a declared class-directed kernel.
        self._class_directed_contacts = abs(self.contact_class_exponent) > 0.0
        self.activity_contacts = _parse_activity_contacts(tx)
        self.activity_saturation_hours: dict[str, float] = (
            _parse_activity_saturation(
                tx.get("activity_contacts", {}) or {},
            )
            if self.activity_contacts is not None else {}
        )
        if self.activity_saturation_hours and self.clock.mode == LEGACY_EPOCH_DAY:
            raise ValueError(
                "transmission.activity_contacts.saturation_hours needs an "
                "hourly clock: a visit cannot be timed on a day-long epoch",
            )

    def _init_air_layout(self, tx: dict[str, Any]) -> None:
        self.near_field_air = _parse_near_field_air(tx)
        self.droplet_field_split = _parse_droplet_field_split(tx)
        self.near_field_flushed_volume_m3_per_epoch = (
            self.near_field_air.interzonal_airflow_m3_per_hour
            * self.clock.hours_per_epoch
        )
        self._meal_tables: dict[
            tuple[str, int], dict[int, tuple[int, frozenset[int]]]
        ] = {}
        self._quarantined_ids: set[int] = set()
        self._excluded_crew_ids: set[int] = set()
        # Voyage layer contact scale (1.0 when effects disabled)
        self.voyage_contact_multiplier: float = 1.0

    def _init_contact_modes(self, tx: dict[str, Any]) -> None:
        self.contact_mode = _parse_contact_mode(tx)
        self.droplet_emission_mode = _parse_droplet_emission_mode(tx)
        self.cabin_air_mode = _parse_cabin_air_mode(tx)
        self.cabin_cooccupancy = _parse_cabin_cooccupancy(tx)
        self.cabin_confined_fomite = _parse_cabin_confined_fomite(tx)
        self.room_air_removal = _parse_room_air_removal(tx)
        self.emesis_event_plume = _parse_emesis_event_plume(tx)
        self.isolated_quarters_deposits = _parse_isolated_quarters_deposits(tx)
        # The isolated-quarters emit draws run on a dedicated stream spawned
        # off the voyage entropy, so the new emits never reorder the shared
        # stream and a voyage with no isolated host consumes no extra draws.
        seed_seq = getattr(
            getattr(self.rng, "bit_generator", None), "seed_seq", None,
        )
        entropy = getattr(seed_seq, "entropy", None)
        self._isolated_deposit_rng = (
            np.random.default_rng(
                np.random.SeedSequence(
                    entropy, spawn_key=(_ISOLATED_DEPOSIT_STREAM_KEY,),
                ),
            )
            if entropy is not None
            else None
        )
        # Berths per stateroom and per corridor block, from the cabin roster,
        # so a compartment's share of the block volume is a fixed property of
        # the berthing plan rather than of who happens to be aboard the zone
        # this epoch. Empty until ``register_cabin_berths`` is called.
        self._cabin_berths: dict[str, int] = {}
        # ADV-036: zero-RNG-diff passive infector-edge + cabin roster state
        self._passive_telemetry_rng: np.random.Generator = (
            self._derive_passive_telemetry_rng(self.rng)
        )
        self.passive_transmission_tree: list[dict[str, Any]] = []
        self._passive_infection_generation: dict[tuple[str, int], int] = {}
        self._passive_cabin_roster: dict[int, dict[str, Any]] = {}
        self._passive_caregiver_doses: dict[
            tuple[str, int], dict[int, float]
        ] = {}
        self._passive_caregiver_unattributed: dict[tuple[str, int], float] = {}
        self._passive_hand_mouth_doses: dict[
            tuple[str, int], dict[int, float]
        ] = {}
        self._block_berths: dict[str, int] = {}
        self._block_cabins: dict[str, int] = {}
        self._stateroom_air_shares_cache: dict[str, dict[str, float]] = {}
        self._epoch_shedding_cache: dict[tuple[int, str, int], float] | None = None

    def _init_sanitary_state(
        self,
        tx: dict[str, Any],
        sanitary_zone_map: dict[str, dict[str, str]] | None,
    ) -> None:
        self.sanitary_visit_mode = _parse_sanitary_visit_mode(tx)
        self.hand_reservoir_mode = _parse_hand_reservoir_mode(tx)
        self.hand_surface_pickup_scope = _parse_hand_surface_pickup_scope(tx)
        self.hand_redeposit_mode = _parse_hand_redeposit_mode(tx)
        self.hand_donor_mode = _parse_hand_donor_mode(tx)
        self.intra_epoch_order = _parse_intra_epoch_order(tx)
        self.intra_epoch_substeps = _parse_intra_epoch_substeps(tx)
        self.contamination_solver = _parse_contamination_solver(tx)
        self.hand_sequester_fill = _parse_hand_sequester_fill(tx)
        self.hand_residual_mouthing = _parse_hand_residual_mouthing(tx)
        if (
            self.hand_residual_mouthing != "pickup_only"
            and self.contamination_solver == "continuous"
        ):
            warnings.warn(
                "transmission.hand_residual_mouthing='per_epoch' is a "
                "no-op under the continuous solver (its mouth term is "
                "already integrated); use it with 'discrete'",
                stacklevel=2,
            )
        # EXTERNAL-SEQUESTER audit witnesses (spec section 6): cumulative
        # hand-reservoir mass partition (sources/sinks/internal flows per
        # pathogen) and per-(pathogen, host) provenance of protected mass.
        # Counters are RNG-free bookkeeping; every arm is witnessed.
        self.hand_partition: dict[str, dict[str, float]] = {}
        self.hand_provenance: dict[str, dict[int, dict[str, bool]]] = {}
        # CARRIER-DISTRIBUTE witness: calls/mass moved by non-shedder
        # depositors (surfaces/food/sanitary) and hand->hand donors, per
        # pathogen, so the readout can show the mechanism fired.
        self.hand_carrier_activity: dict[str, dict[str, Any]] = {}
        self._ordered_hygiene_occupants: dict[str, dict[str, list]] = {}
        self._book_epoch: int | None = None
        # Served zone id -> {"male"/"female"/"any": head zone id}, from the
        # layout's per-head ``serves`` lists.
        self.sanitary_zone_map = sanitary_zone_map or {}
        # The visit draw gets its own stream (``sanitary_visits``), spawned
        # the same way the initiation screen stream is, so the arm pairs
        # exactly on matched seeds and ``none`` stays bit-identical.
        self._sanitary_visits_rng = (
            np.random.default_rng(self.rng.bit_generator.seed_seq.spawn(1)[0])
            if self.sanitary_visit_mode != "none"
            else None
        )
        # Confined-cabin fomite draws run on a dedicated stream, spawned the
        # same way ``sanitary_visits`` is, so the new scope never reorders
        # the shared stream.
        self._cabin_fomite_rng = np.random.default_rng(
            self.rng.bit_generator.seed_seq.spawn(1)[0]
        )
        self._sanitary_epoch = -1
        self._sanitary_visits: dict[int, list[str]] = {}
        self._sanitary_agent_dwell: dict[int, float] = {}
        self._sanitary_stool_venues: dict[str, dict[int, str]] = {}
        self._sanitary_stool_exposed: dict[str, set[int]] = {}
        self._sanitary_epoch_hours: float | None = None
        self.flush_aerosol_fraction = _parse_flush_aerosol_fraction(tx)
        self.flush_surface_deposition_fraction = (
            _parse_flush_surface_deposition_fraction(tx)
        )
        self.flush_cabin_emission = _parse_flush_cabin_emission(tx)
        self.flush_cabin_wet_unit_exhaust = (
            _parse_flush_cabin_wet_unit_exhaust(tx)
        )
        self.formed_stool_bowl_dispersion_fraction = (
            _parse_formed_stool_bowl_dispersion_fraction(tx)
        )
        self.flush_aerosol_exhaust_overboard = (
            _parse_flush_aerosol_exhaust_overboard(tx)
        )
        self.sanitary_exit_hand_wash = _parse_sanitary_exit_hand_wash(tx)
        self.sanitary_exit_door_recontamination_prob = (
            _parse_sanitary_exit_door_recontamination_prob(tx)
        )
        self._sanitary_exit_wash_rng = (
            self._derive_sanitary_exit_wash_rng(self.rng)
            if self.sanitary_exit_hand_wash
            else None
        )
        self._sanitary_exit_wash_compliance: dict[int, float] = {}
        self.high_touch_area_scale = _parse_high_touch_area_scale(tx)
        self.high_touch_area_scale_by_zone_class = (
            _parse_high_touch_area_scale_by_zone_class(tx)
        )
        # NORO-FOMITE-DISAGG-01: absent or ``pooled`` leaves every surface
        # hook inert (``self._per_surface is None`` guards), so the shipped
        # path is bit-identical to the pre-change tree.
        self.diagnostic_ablations = parse_diagnostic_ablations(tx)
        self.per_surface_config = parse_per_surface_config(tx)
        if (
            self.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge
            and self.per_surface_config is not None
        ):
            self.per_surface_config = replace(
                self.per_surface_config,
                cleaning_coverage_by_item_class={
                    k: 1.0 for k in self.per_surface_config.cleaning_coverage_by_item_class
                },
            )
        self._per_surface = None
        if self.per_surface_config is not None:
            state_cls = (
                ItemInstanceFomiteState
                if self.per_surface_config.representation
                == "item_instances"
                else PerSurfaceFomiteState
            )
            self._per_surface = state_cls(self.per_surface_config)
        if self.intra_epoch_substeps > 1 and self.intra_epoch_order != "ordered":
            raise ValueError(
                "transmission.intra_epoch_substeps > 1 requires "
                "transmission.intra_epoch_causal_order = 'ordered'",
            )
        self.fomite_representation = (
            self.per_surface_config.representation
            if self.per_surface_config is not None
            else "pooled"
        )
        if (
            self.sanitary_exit_hand_wash
            and "sanitary_exit_door_recontamination_prob" in tx
            and self.fomite_representation == "pooled"
        ):
            raise ValueError(
                "transmission.sanitary_exit_door_recontamination_prob requires "
                "fixture-level sanitary surfaces "
                "(transmission.fomite_representation in {'per_surface', "
                "'item_instances'}) when transmission.sanitary_exit_hand_wash=True; "
                "pooled sanitary surfaces have no door_lever fixture identity.",
            )
        # The blackwater tank reads mass that is otherwise dropped (the
        # non-aerosolised bowl share and emesis ``non_touchable``) and
        # consumes no RNG, so the off path is bit-identical.
        self.blackwater_tank = _parse_blackwater_plumbing(tx)
        # Two-channel emission, same structure as the emesis route:
        # ``pending`` drains into the zone airborne reservoir once at the
        # epoch boundary; ``emitted`` carries this epoch's in-room dose
        # and is popped whole by ``_pathway_flush_aerosol``.
        self.flush_aerosol_pending_by_pathogen: dict[str, dict[str, float]] = {}
        self._flush_aerosol_emitted_by_pathogen: dict[
            str, dict[str, list[tuple[KorkinAgent, float]]]
        ] = {}
        # ADV-116: per-pathogen, per-cabin wet-unit-only aerosol residual carried
        # across consecutive epochs (never sleeping-cabin living air or HVAC).
        self._cabin_wet_unit_residual_by_pathogen: dict[str, dict[str, float]] = {}
        self.sanitary_telemetry: dict[str, float] = {
            "visits": 0,
            "person_seconds": 0.0,
            "stool_visits": 0,
            "unresolved": 0,
            # Bookkeeping only: dose handed to the fomite dose ledger at a
            # sanitary venue (copies of the credited hand-to-mouth dose), and
            # susceptible pickup *events* there -- events, not distinct
            # agents, so a repeat visitor counts once per pickup.
            "dose_delivered": 0.0,
            "recipients": 0,
            # Flush-emission witness, bookkeeping only: emission events,
            # aerosolised copies emitted, susceptible pickup *events*
            # dosed (events, not distinct agents), and the credited dose
            # sum. All zero under the default-off fraction, so an all-zero
            # witness distinguishes "flush off" from "witness missing".
            "flush_events": 0,
            "flush_aerosol_emitted": 0.0,
            "flush_recipients": 0,
            "flush_dose_delivered": 0.0,
            "flush_surface_events": 0,
            "flush_surface_deposited": 0.0,
            "flush_aerosol_exhausted_overboard": 0.0,
            "cabin_wet_unit_flush_events": 0,
            "cabin_wet_unit_aerosol_exhausted": 0.0,
            "cabin_living_air_aerosol_dumped": 0.0,
            "exit_wash_events": 0,
            "exit_wash_mass_removed": 0.0,
            "exit_door_recontamination_events": 0,
            "exit_door_recontamination_mass": 0.0,
        }

    def _init_cleaning_config(self, tx: dict[str, Any]) -> None:
        self.density_cfg: dict[str, float] = _parse_density_cfg(tx)
        cleaning_cfg = _parse_surface_cleaning_cfg(tx)
        self.surface_cleaning_enabled = bool(cleaning_cfg["enabled"])
        self.routine_cleaning_coverage = float(cleaning_cfg["routine_coverage"])
        self.routine_cleaning_log10_reduction = float(
            cleaning_cfg["routine_log10_reduction"],
        )
        self.routine_cleaning_events_per_day = float(
            cleaning_cfg["routine_events_per_day"],
        )
        self.routine_cleaning_by_zone_class: dict[str, dict[str, float]] = (
            cleaning_cfg["routine_by_zone_class"]
        )
        # Ship-function capacity arm (ship_functions.cleaning_coverage_scale
        # feedback): degraded housekeeping multiplies every zone's routine
        # coverage by this. Identity at 1.0 — written inputs, never physics.
        self.cleaning_coverage_scale = 1.0
        self.outbreak_cleaning_coverage = float(
            cleaning_cfg["outbreak_coverage"],
        )
        self.outbreak_cleaning_log10_reduction = float(
            cleaning_cfg["outbreak_log10_reduction"],
        )
        self.outbreak_cleaning_events_per_day = float(
            cleaning_cfg["outbreak_events_per_day"],
        )
        self.outbreak_cleaning_by_zone_class: dict[str, dict[str, float]] = (
            cleaning_cfg["outbreak_by_zone_class"]
        )
        if getattr(self, "diagnostic_ablations", None) is None:
            self.diagnostic_ablations = parse_diagnostic_ablations(tx)
        if self.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge:
            self.routine_cleaning_coverage = 1.0
            self.outbreak_cleaning_coverage = 1.0
            for sched in self.routine_cleaning_by_zone_class.values():
                sched["coverage"] = 1.0
            for sched in self.outbreak_cleaning_by_zone_class.values():
                sched["coverage"] = 1.0
        # Dining-type zones or Galley IDs: crew contact multiplier applies here
        self._service_zones: set[str] = {
            z
            for z, t in self.zone_types.items()
            if t == "Dining" or "Galley" in z
        }
        (
            self.heterogeneous_sigma_by_zone_type,
            self.heterogeneous_sigma_service,
            self.heterogeneous_sigma_default,
        ) = _parse_heterogeneous_sigma(tx)

    def _init_pool_state(self) -> None:
        # Persistent state: surface fomite pools per zone per pathogen
        # {pathogen_id: {zone: mass}}
        self.surface_pools: dict[str, float] = {}  # aggregate (legacy)
        self.surface_pools_by_pathogen: dict[str, dict[str, float]] = {}
        self.surface_pools_cleanable_by_pathogen: dict[str, dict[str, float]] = {}
        self.surface_pools_outbreak_extra_by_pathogen: dict[str, dict[str, float]] = {}
        # Localised emesis patches per unit key per pathogen: the touchable
        # share of an emesis bolus stays in its footprint rather than
        # joining the zone-wide pool. Continuous hand deposition still uses
        # ``surface_pools_by_pathogen``.
        self.emesis_patch_pools_by_pathogen: dict[
            str, dict[str, list[EmesisPatch]],
        ] = {}
        self._routine_cleaning_accumulators: dict[str, float] = {}
        self._routine_cleaning_event_counts: dict[str, int] = {}
        # Outbreak-response pass meter, same discrete-event contract as the
        # routine accumulators: a pass is a housekeeping event, not an epoch
        # action. ``_outbreak_disinfection_in_force`` is the SOP's log10
        # reduction while active, None while cleared.
        self._outbreak_cleaning_accumulators: dict[str, float] = {}
        self._outbreak_cleaning_event_counts: dict[str, int] = {}
        self._outbreak_disinfection_in_force: float | None = None
        self._outbreak_pass_pending: bool = False
        self._outbreak_rising_edge_pending: bool = False
        self._surface_last_deposition_epoch: dict[str, int] = {}

        # Persistent state: airborne aerosol pools per zone per pathogen
        self.aerosol_pools: dict[str, float] = {}  # aggregate (legacy)
        self.aerosol_pools_by_pathogen: dict[str, dict[str, float]] = {}
        self.emesis_aerosol_pending_by_pathogen: dict[str, dict[str, float]] = {}
        # ADV-010: per-challenge FUT2 non-secretor receptor penetrance (1.0 for
        # secretor-positive or non-class-gated challenges), applied to infection
        # probability rather than multiplying raw dose under Beta-Poisson.
        self._challenge_secretor_penetrance: dict[tuple[int, str], float] = {}
        # ADV-041: summed final per-challenge infection probabilities before
        # the RNG infection draw. Bookkeeping only; no behavior or transmission
        # update reads it.
        self.lambda_total_by_pathogen: dict[str, float] = {}
        self.lambda_challenge_count_by_pathogen: dict[str, int] = {}
        # ADV-011: Sukhrie 2012 R_asym / R_sym source-illness transmission counts.
        self.source_illness_transmissions_by_pathogen: dict[
            str, dict[str, int]
        ] = {}
        self._secondary_counts_by_source: dict[str, dict[int, int]] = {}
        # This epoch's emesis aerosol, per emitting zone as
        # (emitter, mass, event fraction inside this epoch): the source-zone
        # pathway doses it in the event epoch, and the per-emitter weight is
        # what the strain attribution shares over.
        self._emesis_aerosol_emitted_by_pathogen: dict[
            str, dict[str, list[tuple[KorkinAgent, float, float]]],
        ] = {}

        # Pathway 5: food contamination pools per Dining zone per pathogen
        self.food_pools: dict[str, dict[str, float]] = {}

        # Pathway 6: environmental contamination load per pathogen
        self.environmental_load: dict[str, float] = {}
        # Zone-scoped environmental reservoirs {pid: {zone: mass}}
        self.env_contamination: dict[str, dict[str, float]] = {}

        # Previous epoch's zone occupancy (for fomite trailing detection)
        self._prev_zone_occupants: dict[str, set[int]] = {}

        # Previous epoch's zone shedders per pathogen
        self._prev_zone_shedders: dict[str, list[int]] = {}
        self._prev_zone_shedders_by_pathogen: dict[str, dict[str, list[int]]] = {}
        # Per-epoch route cache, initialized before any direct helper call.
        self._last_pathogen_route_doses: dict[str, dict[int, dict[str, float]]] = {}

    # ── Strain attribution (variant surveillance) ────────────────────

    def _init_strain_tracking(
        self,
        cfg: dict[str, Any] | None,
        strain_registry: StrainRegistry | None,
    ) -> None:
        """Set up the strain-resolved dose ledger when the flag is on.

        With ``variant_surveillance.enabled`` false there is no registry, every
        attribution hook short-circuits, and no RNG draw is added — so a run is
        bit-identical to the pre-strain engine.
        """
        vs = (cfg or {}).get("variant_surveillance", {}) or {}
        enabled = bool(vs.get("enabled", False))
        self.strain_registry: StrainRegistry | None = strain_registry or (
            StrainRegistry() if enabled else None
        )
        self.strain_configs: dict[str, StrainEvolutionConfig] = {}
        for pid, profile in self.pathogen_profiles.items():
            config = self._strain_config_for_profile(pid, profile)
            if config is not None:
                self.strain_configs[pid] = config
        self.mutation_operator: MutationOperator | None = (
            MutationOperator(self.strain_registry, self.strain_configs)
            if self.strain_registry is not None
            else None
        )
        # Strain composition of the lagged pools (air, surfaces, food, environment)
        self._reservoir = ReservoirComposition()
        self._passive_reservoir = ReservoirComposition()
        # Founder strain of each pathogen's environmental reservoir
        self._env_strain_ids: dict[str, str] = {}
        # Per-epoch strain-resolved dose: {agent: {pathogen: {contributor: dose}}}
        self._strain_doses: dict[int, dict[str, dict[Contributor, float]]] = {}
        self._last_pathogen_doses: dict[int, dict[str, float]] = {}
        self._last_pathogen_route_doses: dict[
            str, dict[int, dict[str, float]]
        ] = {}
        # Raw dose credited this epoch by supply-chain common-source
        # pans ({pathogen: {agent: dose}}) — the supply subset of
        # ``_last_pathogen_route_doses``'s ``common_source_food`` rows,
        # split by pan ``source_kind`` at credit time.
        self._cs_supply_doses: dict[str, dict[int, float]] = {}

    def _strain_config_for_profile(
        self,
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> StrainEvolutionConfig | None:
        config = StrainEvolutionConfig.from_profile(
            {**profile, "pathogen_id": pathogen_id},
        )
        if config is None:
            return None
        raw = profile.get("strain_evolution", {})
        if (
            "within_host_mutation_rate_per_day" in raw
            or "within_host_mutation_rate" in raw
        ):
            config = replace(
                config,
                within_host_mutation_rate=self.clock.probability_per_epoch(
                    config.within_host_mutation_rate,
                ),
            )
        if "recombination_rate_per_day" in raw or "recombination_rate" in raw:
            config = replace(
                config,
                recombination_rate=self.clock.probability_per_epoch(
                    config.recombination_rate,
                ),
            )
        return config

    @property
    def service_zones(self) -> frozenset[str]:
        """Zones where a crew member is doing food service.

        The same set the crew contact multiplier, the service-surface contact
        rate and the food-handler multiplier key off, exposed read-only so a
        consumer cannot silently disagree with the transmission model about
        who is a food employee.
        """
        return frozenset(self._service_zones)

    def _scheduled_activity(self, agent: KorkinAgent, epoch: int) -> str:
        """The schedule token governing *agent* where it currently stands.

        The engine records the token it placed the agent by, and that record
        is the activity: it and ``current_location`` were resolved for the
        same hour, whereas the core's *epoch* counter need not agree with the
        engine's. Re-deriving the hour from *epoch* is the fallback for an
        agent nothing has placed yet.
        """
        recorded = getattr(agent, "current_activity", "")
        if recorded:
            return str(recorded)
        schedule = getattr(agent, "schedule", None)
        if not schedule:
            return ""
        hour = self.clock.hour_of_day(epoch)
        return str(schedule[hour % len(schedule)])

    def _on_service_duty(
        self,
        agent: KorkinAgent,
        zone_name: str,
        epoch: int,
    ) -> bool:
        """True when *agent* is an on-duty food employee on shift in *zone_name*.

        Presence in a service zone is not the food-handler channel. Every crew
        member eats three times a day, ``CrewMess`` is a Dining zone on every
        hull, and dining zones are drawn across the whole Dining set, so a
        role-and-location test makes an engineer at lunch a galley worker. The
        channel is a duty state: the zone is this agent's own work zone, the
        schedule has it working rather than eating or off watch, and the crew
        member is not off duty under VSP duty exclusion or confinement.
        """
        return (
            not self._is_duty_excluded(agent)
            and zone_name in self._service_zones
            and is_food_employee(agent, self._service_zones)
            and getattr(agent, "work_zone", "") == zone_name
            and self._scheduled_activity(agent, epoch) == "Work"
        )

    @property
    def strain_tracking(self) -> bool:
        """True when doses are attributed to strains."""
        return self.strain_registry is not None

    def _transmissibility(self, strain_id: str) -> float:
        if self.strain_registry is None or strain_id == UNRESOLVED_STRAIN:
            return 1.0
        return self.strain_registry.get(strain_id).transmissibility_multiplier

    def _phenotype(self, strain_id: str | None) -> Phenotype | None:
        """Heritable effects of a strain, cached onto the infection record.

        The shedding and incubation axes are read outside transmission (by the
        shedding curve and the epoch's illness draw), so they travel with the
        infection rather than requiring those call sites to hold a registry.
        """
        if self.strain_registry is None or not strain_id:
            return None
        return Phenotype.of(self.strain_registry.get(strain_id))

    def _founder_genotype(self, pathogen_id: str) -> str:
        """Draw a founder genotype from the pathogen's prior distribution."""
        config = self.strain_configs.get(pathogen_id)
        if config is None or not config.prior_genotype_distribution:
            return ""
        genotypes = tuple(config.prior_genotype_distribution)
        probs = [config.prior_genotype_distribution[g] for g in genotypes]
        return str(self.rng.choice(genotypes, p=probs))

    def _founder_phenotype(self, pathogen_id: str, genotype: str) -> Phenotype:
        """Class-declared phenotype offsets for a founder of *genotype*.

        The class-structure ruling draws the class at the founder, where
        between-voyage strain variability mechanically lives: every
        descendant inherits these offsets through ``Phenotype.of`` unless a
        mutation perturbs them inside the declared window. A genotype
        unclaimed by any class mints the neutral phenotype as before.
        """
        config = self.strain_configs.get(pathogen_id)
        if config is None:
            return Phenotype()
        return config.class_phenotype(genotype)

    def _resident_strain_id(self, agent: KorkinAgent, pathogen_id: str) -> str | None:
        """Strain an agent is shedding, minting a founder for seeded infections.

        Seeded and pre-existing infections predate any strain, so the first time
        one is used as a source it is assigned a founder lineage — which is also
        how the introduced-diversity regime gets its diversity.
        """
        if self.strain_registry is None or pathogen_id == "_default":
            return None
        strain_id = agent.strain_id_for(pathogen_id)
        if strain_id is not None:
            return strain_id
        if pathogen_id not in agent.infections:
            return None
        genotype = self._founder_genotype(pathogen_id)
        founder = self.strain_registry.mint(
            pathogen_id,
            genotype=genotype,
            origin="founder",
            phenotype=self._founder_phenotype(pathogen_id, genotype),
        )
        agent.assign_strain(
            pathogen_id, founder.strain_id, Phenotype.of(founder),
        )
        return founder.strain_id

    @staticmethod
    def _derive_passive_telemetry_rng(
        rng: np.random.Generator,
    ) -> np.random.Generator:
        """Isolated generator for passive infector attribution (ADV-036).

        Reads the parent seed sequence entropy without calling ``spawn``,
        so neither the parent stream nor its spawn counter is touched.
        """
        spawn_key = 98317
        seed_seq = getattr(rng.bit_generator, "seed_seq", None)
        if isinstance(seed_seq, np.random.SeedSequence):
            child = np.random.SeedSequence(
                seed_seq.entropy,
                spawn_key=(*seed_seq.spawn_key, spawn_key),
            )
            return np.random.default_rng(child)
        return np.random.default_rng(spawn_key)

    @staticmethod
    def _derive_sanitary_exit_wash_rng(
        rng: np.random.Generator,
    ) -> np.random.Generator:
        """Isolated generator for enteric exit hand-wash & door-touch draws (ADV-089).

        Reads the parent seed sequence entropy without calling ``spawn``,
        so toggling ``sanitary_exit_hand_wash`` neither advances the shared
        generator nor mutates its spawn counter.
        """
        spawn_key = 98321
        seed_seq = getattr(rng.bit_generator, "seed_seq", None)
        if isinstance(seed_seq, np.random.SeedSequence):
            child = np.random.SeedSequence(
                seed_seq.entropy,
                spawn_key=(*seed_seq.spawn_key, spawn_key),
            )
            return np.random.default_rng(child)
        return np.random.default_rng(spawn_key)

    def cabin_roster(self) -> list[dict[str, Any]]:
        """Return deterministic 100%-embarked cabin roster sorted by agent_id."""
        return [
            dict(self._passive_cabin_roster[aid])
            for aid in sorted(self._passive_cabin_roster)
        ]

    def register_cabin_berths(self, agents: Iterable[KorkinAgent]) -> None:
        """Record the berthing plan: berths per stateroom and per block.

        Read once from the roster, after cabin mates are assigned, so a
        stateroom's share of its block's air volume is the same on an epoch
        when half the block is at dinner as on an epoch when nobody is.
        """
        self._cabin_berths = {}
        self._block_berths = {}
        self._block_cabins = {}
        self._stateroom_air_shares_cache: dict[str, dict[str, float]] = {}
        self._stateroom_air_shares_sig: tuple[int, int, int, int] = (-1, -1, -1, -1)
        self._agents_by_home_zone: dict[str, list[KorkinAgent]] = {}
        self._passive_cabin_roster = {}
        for agent in agents:
            self._agent_by_id[agent.agent_id] = agent
            zone = agent.home_zone
            self._agents_by_home_zone.setdefault(str(zone or ""), []).append(agent)
            is_corridor = self.zone_types.get(zone) == "Cabin_Corridor"
            cabin_id = (
                self._cabin_compartment_key(zone, agent)
                if is_corridor
                else str(zone)
            )
            self._passive_cabin_roster[int(agent.agent_id)] = {
                "agent_id": int(agent.agent_id),
                "role": str(getattr(agent, "role", "")),
                "age_band": str(getattr(agent, "age_band", "")),
                "home_zone": str(zone),
                "cabin_id": str(cabin_id),
                "cabin_mate_ids": sorted(int(m) for m in agent.cabin_mate_ids),
            }
            if not is_corridor or cabin_id in self._cabin_berths:
                continue
            berths = len(set(agent.cabin_mate_ids) | {agent.agent_id})
            self._cabin_berths[cabin_id] = berths
            self._block_berths[zone] = self._block_berths.get(zone, 0) + berths
            self._block_cabins[zone] = self._block_cabins.get(zone, 0) + 1

    def register_seeded_founders(self, agents: Iterable[KorkinAgent]) -> None:
        """Assign founder strains and generation-0 passive marks to founders.

        Seeded infections have a genome before they become shedders.  Register
        those founders eagerly so short runs still expose their lineage census.
        """
        for agent in agents:
            self._agent_by_id.setdefault(agent.agent_id, agent)
            for pathogen_id, infection in agent.infections.items():
                if infection.get("status") != InfectionStatus.INFECTED:
                    continue
                self._passive_infection_generation[
                    (pathogen_id, int(agent.agent_id))
                ] = 0
                if self.strain_registry is not None:
                    self._resident_strain_id(agent, pathogen_id)

    def _environmental_strain_id(self, pathogen_id: str) -> str | None:
        """Founder strain of a pathogen's environmental reservoir."""
        if self.strain_registry is None or pathogen_id == "_default":
            return None
        strain_id = self._env_strain_ids.get(pathogen_id)
        if strain_id is None:
            genotype = self._founder_genotype(pathogen_id)
            founder = self.strain_registry.mint(
                pathogen_id,
                genotype=genotype,
                origin="founder",
                phenotype=self._founder_phenotype(pathogen_id, genotype),
            )
            strain_id = founder.strain_id
            self._env_strain_ids[pathogen_id] = strain_id
        return strain_id

    def _shed_masses(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        emitted: float,
    ) -> list[tuple[str, float]]:
        """One host's emitted mass, split among the lineages it carries.

        A co-infected host emits a mixture, so its onward transmissions are
        attributable to either lineage in proportion to what it is shedding.
        """
        shares = agent.strain_shedding_shares(
            pathogen_id, self.pathogen_profiles.get(pathogen_id, {}),
        )
        if not shares:
            strain_id = (
                self._resident_strain_id(agent, pathogen_id)
                or agent.hand_strain_by_pathogen.get(pathogen_id)
                or UNRESOLVED_STRAIN
            )
            return [(strain_id, emitted)]
        return [(sid, emitted * share) for sid, share in shares.items()]

    @staticmethod
    def _biological_source_agent_id(
        agent: KorkinAgent,
        pathogen_id: str,
        donor_source0: dict[int, int | None] | None = None,
        *,
        direct_shedding: bool = False,
    ) -> int | None:
        """Originating infected host id, tracing through hand-carried mass."""
        if not direct_shedding:
            if donor_source0 is not None and agent.agent_id in donor_source0:
                return donor_source0[agent.agent_id]
            hand_src = agent.hand_source_agent_by_pathogen.get(pathogen_id)
            if hand_src is not None:
                return hand_src
        inf = agent.infections.get(pathogen_id)
        if inf is not None and inf.get("status") == InfectionStatus.INFECTED:
            return agent.agent_id
        if not agent.infections and agent.is_infected:
            return agent.agent_id
        return None

    def _emissions(
        self,
        weighted_shedders: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
        *,
        direct_shedding: bool = True,
    ) -> list[EmissionContribution]:
        contributions: list[EmissionContribution] = []
        for agent, emitted in weighted_shedders:
            source_id = self._biological_source_agent_id(
                agent, pathogen_id, direct_shedding=direct_shedding,
            )
            for strain_id, mass in self._shed_masses(agent, pathogen_id, emitted):
                contributions.append(EmissionContribution(
                    strain_id=strain_id,
                    source_agent_id=source_id,
                    emitted=mass,
                    transmissibility=self._transmissibility(strain_id),
                ))
        return contributions

    def _shedder_mix(
        self,
        shedders: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
        *,
        direct_shedding: bool = True,
    ) -> EmissionMix | None:
        """Emission mix of the strains shed into one zone."""
        if self.strain_registry is None:
            return None
        return build_emission_mix(
            self._emissions(shedders, pathogen_id, direct_shedding=direct_shedding),
        )

    def _direct_contact_mix(
        self,
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
        zone_mix: EmissionMix | None,
        epoch: int,
    ) -> EmissionMix | None:
        """Direct-contact mix for one target.

        ``zone_mix`` serves every target in a well-mixed zone; under cabin
        confinement each pair has its own contact factor, so the shares are
        rebuilt per target.
        """
        if zone_mix is not None or self.strain_registry is None:
            return zone_mix
        return self._shedder_mix(
            [
                (
                    shedder,
                    emitted * self._cabin_pair_contact_factor(
                        shedder, target, epoch,
                    ),
                )
                for shedder, emitted in shedders
            ],
            pathogen_id,
        )

    def _min_strain_fraction(self, pathogen_id: str) -> float:
        """Frequency floor below which a pool's lineages are lumped."""
        config = self.strain_configs.get(pathogen_id)
        return 0.0 if config is None else config.min_strain_fraction

    def _provenance_reservoir(self) -> ReservoirComposition:
        """Active lagged reservoir tracking host/lineage shares."""
        if self.strain_registry is not None:
            return self._reservoir
        return self._passive_reservoir

    def _decay_provenance_reservoir(self, factor: float, key: Any) -> None:
        """Scale lagged reservoir shares across strain and passive ledgers."""
        self._reservoir.decay(factor, key)
        if self.strain_registry is None:
            self._passive_reservoir.decay(factor, key)

    @staticmethod
    def _mix_source_weights(
        mix: EmissionMix | None,
        exclude_agent_id: int | None = None,
    ) -> dict[int, float]:
        """Aggregate positive biological-source weights from an EmissionMix."""
        if mix is None or not mix.shares:
            return {}
        weights: dict[int, float] = {}
        for (_strain_id, source_id), share in mix.shares.items():
            if source_id is None or share <= 0.0:
                continue
            sid = int(source_id)
            if exclude_agent_id is not None and sid == exclude_agent_id:
                continue
            weights[sid] = weights.get(sid, 0.0) + float(share)
        return weights

    def _reservoir_mix(
        self, kind: str, pathogen_id: str, zone_name: str,
    ) -> EmissionMix | None:
        """Emission mix of a pool's current strain/source composition."""
        if self.strain_registry is None and kind == ENV_RESERVOIR:
            return None
        reservoir = self._provenance_reservoir()
        key = ReservoirComposition.key(kind, pathogen_id, zone_name)
        contributors = reservoir.contributors(key)
        if not contributors:
            return None
        multipliers = {
            strain_id: self._transmissibility(strain_id)
            for strain_id, _ in contributors
        }
        return reservoir.mix(key, multipliers)

    def _deposit_reservoir_strains(
        self,
        kind: str,
        pathogen_id: str,
        zone_name: str,
        deposits: list[tuple[KorkinAgent, float]],
        *,
        direct_shedding: bool = False,
    ) -> None:
        """Record who deposited what into a lagged pool."""
        if self.strain_registry is None and kind == ENV_RESERVOIR:
            return
        reservoir = self._provenance_reservoir()
        key = ReservoirComposition.key(kind, pathogen_id, zone_name)
        for agent, mass in deposits:
            if mass <= 0.0:
                continue
            source_id = self._biological_source_agent_id(
                agent, pathogen_id, direct_shedding=direct_shedding,
            )
            if self.strain_registry is None:
                if source_id is not None:
                    reservoir.deposit(key, (UNRESOLVED_STRAIN, source_id), mass)
                continue
            for strain_id, strain_mass in self._shed_masses(agent, pathogen_id, mass):
                reservoir.deposit(
                    key, (strain_id, source_id), strain_mass,
                )
        lump_floor = (
            self._min_strain_fraction(pathogen_id)
            if self.strain_registry is not None
            else 0.001
        )
        reservoir.lump(lump_floor, key)

    def surface_lineage_masses(
        self,
        pathogen_id: str,
        zone_name: str,
    ) -> dict[str, float]:
        """Return current surface mass grouped by reportable genotype."""
        if self.strain_registry is None:
            return {}
        key = ReservoirComposition.key(SURFACE_RESERVOIR, pathogen_id, zone_name)
        grouped: dict[str, float] = {}
        for (strain_id, _source_agent_id), mass in self._reservoir.contributors(key).items():
            if strain_id == UNRESOLVED_STRAIN:
                genotype = UNRESOLVED_STRAIN
            else:
                genotype = self.strain_registry.get(strain_id).genotype or UNRESOLVED_STRAIN
            grouped[genotype] = grouped.get(genotype, 0.0) + float(mass)
        return grouped

    def surface_epochs_since_deposition(
        self,
        pathogen_id: str,
        zone_name: str,
        current_epoch: int,
    ) -> int | None:
        """Return elapsed epochs since the last positive surface deposit."""
        if self.strain_registry is None:
            return None
        key = ReservoirComposition.key(SURFACE_RESERVOIR, pathogen_id, zone_name)
        deposited = self._surface_last_deposition_epoch.get(key)
        if deposited is None:
            return None
        return max(int(current_epoch) - deposited, 0)

    def _seed_environmental_composition(
        self,
        pathogen_id: str,
        zone_name: str,
        level: float,
    ) -> None:
        """Give a reservoir its founder lineage the first time it is read.

        A reservoir that predates the run (spa biofilm, spore load) has a
        lineage no host deposited, so it is minted once at the pool's own mass
        and then competes with host deposits like any other contributor. An
        empty reservoir is not seeded: its composition is whatever hosts put in
        it.
        """
        key = ReservoirComposition.key(ENV_RESERVOIR, pathogen_id, zone_name)
        if level <= 0.0 or self._reservoir.contributors(key):
            return
        strain_id = self._environmental_strain_id(pathogen_id)
        if strain_id is None:
            return
        self._reservoir.deposit(key, (strain_id, None), level)

    def _environmental_attribution(
        self,
        ledger: StrainDoseLedger | None,
        pathogen_id: str,
        zone_name: str = SHIP_WIDE_ZONE,
        level: float = 0.0,
    ) -> DoseAttribution | None:
        """Attribution for reservoir-only exposure (no shedder to name)."""
        if self.strain_registry is None or pathogen_id == "_default":
            return None
        self._seed_environmental_composition(pathogen_id, zone_name, level)
        mix = self._reservoir_mix(ENV_RESERVOIR, pathogen_id, zone_name)
        if mix is None:
            return None
        return attribution(ledger, mix)

    def _update_env_reservoir_strains(
        self,
        pathogen_id: str,
        zone_name: str,
        level: float,
        factor: float,
        occupants: list[KorkinAgent],
        profile: dict[str, Any],
    ) -> float:
        """Age a zone reservoir's composition and add host shedding to it.

        Returns the mass deposited, which is added to the scalar reservoir too so
        the pool and its composition describe the same thing.
        """
        if self.strain_registry is None or pathogen_id == "_default":
            return 0.0
        key = ReservoirComposition.key(ENV_RESERVOIR, pathogen_id, zone_name)
        self._seed_environmental_composition(pathogen_id, zone_name, level)
        self._reservoir.decay(factor, key)
        deposits = [
            (agent, sv * ENV_HOST_DEPOSITION_FRACTION_OF_EMISSION)
            for agent, sv in self._get_shedders(occupants, pathogen_id, profile)
        ]
        self._deposit_reservoir_strains(
            ENV_RESERVOIR, pathogen_id, zone_name, deposits,
        )
        return sum(mass for _, mass in deposits)

    def _airborne_composition(
        self,
        pathogen_id: str,
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
    ) -> None:
        """Age each zone's aerosol composition, then add this epoch's shedding.

        Read before the deposit, so a downstream pickup is attributed to the air
        that is already in the zone rather than to whoever is shedding upstream
        right now — the composition is the lag the scalar pool does not carry.
        """
        reservoir = self._provenance_reservoir()
        reservoir.decay_kind(
            self._airborne_survival(pathogen_id),
            f"{AIRBORNE_RESERVOIR}|{pathogen_id}",
        )
        for zone_name, shedders in zone_shedders.items():
            self._deposit_reservoir_strains(
                AIRBORNE_RESERVOIR, pathogen_id, zone_name, list(shedders),
                direct_shedding=True,
            )
        if self.strain_registry is None:
            reservoir.drop_empty(POOL_EXTINCTION_MASS)

    def _airborne_provenance_zones(self, pathogen_id: str) -> set[str]:
        """Zones holding decaying airborne provenance above the extinction floor."""
        reservoir = self._provenance_reservoir()
        prefix = f"{AIRBORNE_RESERVOIR}|{pathogen_id}|"
        zones: set[str] = set()
        for key in reservoir.keys():
            if not key.startswith(prefix):
                continue
            if reservoir.total_mass(key) > POOL_EXTINCTION_MASS:
                zones.add(key[len(prefix):])
        return zones

    def _airborne_upstream_mix(
        self,
        pathogen_id: str,
        source_zones: list[str],
    ) -> EmissionMix | None:
        """Combined strain EmissionMix across upstream airborne provenance pools."""
        if self.strain_registry is None or not source_zones:
            return None
        combined: dict[Contributor, float] = {}
        for src_zone in source_zones:
            key = ReservoirComposition.key(AIRBORNE_RESERVOIR, pathogen_id, src_zone)
            for contributor, mass in self._reservoir.contributors(key).items():
                if mass > 0.0:
                    combined[contributor] = combined.get(contributor, 0.0) + float(mass)
        if not combined:
            return None
        return build_emission_mix(
            EmissionContribution(
                strain_id=strain_id,
                source_agent_id=source_id,
                emitted=mass,
                transmissibility=self._transmissibility(strain_id),
            )
            for (strain_id, source_id), mass in combined.items()
        )

    def _decay_surface_composition(self) -> None:
        """Age surface strain composition with the surface pools it shadows."""
        reservoir = self._provenance_reservoir()
        for pathogen_id, profile in self.pathogen_profiles.items():
            reservoir.decay_kind(
                self._surface_survival(profile),
                f"{SURFACE_RESERVOIR}|{pathogen_id}",
            )
        if self.strain_registry is None:
            reservoir.drop_empty(POOL_EXTINCTION_MASS)

    def _age_aerosol_pools(self) -> None:
        """Age telemetry aerosol pools once before this epoch's deposits.

        The aggregate pool is rebuilt from the per-pathogen sums wherever a
        zone is tracked per pathogen, so the two views cannot drift when
        pathogens carry different airborne half-lives. A zone written only
        into the aggregate ages at the default half-life.
        """
        for pathogen_id, pools in self.aerosol_pools_by_pathogen.items():
            survival = self._airborne_survival(pathogen_id)
            for zone_name in pools:
                pools[zone_name] = max(0.0, pools[zone_name] * survival)
        default_survival = self.clock.survival_from_half_life(
            DEFAULT_AIRBORNE_HALF_LIFE_HOURS,
        )
        for zone_name in self.aerosol_pools:
            tracked = [
                pools[zone_name]
                for pools in self.aerosol_pools_by_pathogen.values()
                if zone_name in pools
            ]
            self.aerosol_pools[zone_name] = max(
                0.0,
                sum(tracked) if tracked
                else self.aerosol_pools[zone_name] * default_survival,
            )

    @staticmethod
    def _bounded_fraction(value: float) -> float:
        return max(0.0, min(1.0, float(value)))

    def _deposit_surface_mass(
        self,
        pathogen_id: str,
        zone_name: str,
        mass: float,
        placement: tuple[Any, float] | None = None,
    ) -> None:
        """Add surface mass to the aggregate and cleanable compartments.

        ``placement`` is ``(rng, contacts)`` from a touch-stream callsite;
        under the ``item_instances`` arm it places the mass on the discrete
        items those touches sampled. Other callsites leave it ``None`` and
        the mass spreads share-wise over the unit's instances.
        """
        mass = float(mass)
        if not math.isfinite(mass) or mass <= 0.0:
            return
        coverage, _ = self._routine_cleaning_schedule(zone_name)
        outbreak_nom = self._outbreak_cleaning_nominal_coverage(zone_name)
        outbreak_extra_frac = max(0.0, outbreak_nom - coverage)
        self.surface_pools[zone_name] = (
            self.surface_pools.get(zone_name, 0.0) + mass
        )
        pools = self.surface_pools_by_pathogen.setdefault(pathogen_id, {})
        new_pool_total = pools.get(zone_name, 0.0) + mass
        pools[zone_name] = new_pool_total
        cleanable = self.surface_pools_cleanable_by_pathogen.setdefault(
            pathogen_id, {},
        )
        ob_extra = self.surface_pools_outbreak_extra_by_pathogen.setdefault(
            pathogen_id, {},
        )
        if coverage >= 1.0 - 1e-12:
            cleanable[zone_name] = new_pool_total
            ob_extra[zone_name] = 0.0
        elif outbreak_nom >= 1.0 - 1e-12:
            cleanable[zone_name] = min(
                new_pool_total,
                cleanable.get(zone_name, 0.0) + mass * coverage,
            )
            ob_extra[zone_name] = max(0.0, new_pool_total - cleanable[zone_name])
        else:
            cleanable[zone_name] = min(
                new_pool_total,
                cleanable.get(zone_name, 0.0) + mass * coverage,
            )
            ob_extra[zone_name] = min(
                max(0.0, new_pool_total - cleanable[zone_name]),
                ob_extra.get(zone_name, 0.0) + mass * outbreak_extra_frac,
            )
        self._routine_cleaning_accumulators.setdefault(zone_name, 0.0)
        if self._per_surface is None:
            return
        inv = self._per_surface_inventory(
            zone_name, self._fomite_surface_area_pooled(zone_name),
        )
        if (
            isinstance(self._per_surface, ItemInstanceFomiteState)
            and placement is not None
        ):
            rng, n_touches = placement
            self._per_surface.deposit_instances(
                zone_name, pathogen_id, mass, inv, n_touches, rng,
                outbreak_coverage=outbreak_nom,
            )
            return
        self._per_surface.deposit(
            zone_name, pathogen_id, mass, inv,
            outbreak_coverage=outbreak_nom,
        )

    def _deposit_surface_mass_to_classes(
        self,
        pathogen_id: str,
        zone_name: str,
        class_masses: dict[str, float],
    ) -> float:
        """Deposit fixture-scoped mass onto named item classes (ADV-008).

        Under ``per_surface`` / ``item_instances`` the mass lands strictly on
        the named fixture classes (e.g. ``toilet_seat``, ``flush_actuator``)
        rather than diluting across the room's touch-share vector, while the
        zone aggregate and cleanable mirrors stay conserved to exact precision.
        Under explicit ``pooled`` mode the same total lands in the zone pool.
        """
        total_mass = sum(
            float(m) for m in class_masses.values()
            if math.isfinite(float(m)) and float(m) > 0.0
        )
        if total_mass <= 0.0:
            return 0.0
        if self._per_surface is None:
            self._deposit_surface_mass(pathogen_id, zone_name, total_mass)
            return total_mass
        inv = self._per_surface_inventory(
            zone_name, self._fomite_surface_area_pooled(zone_name),
        )
        outbreak_nom = self._outbreak_cleaning_nominal_coverage(zone_name)
        deposited = self._per_surface.deposit_to_classes(
            zone_name, pathogen_id, class_masses, inv,
            outbreak_coverage=outbreak_nom,
        )
        if deposited <= 0.0:
            return 0.0
        self.surface_pools[zone_name] = (
            self.surface_pools.get(zone_name, 0.0) + deposited
        )
        pools = self.surface_pools_by_pathogen.setdefault(pathogen_id, {})
        pools[zone_name] = self._per_surface.total(zone_name, pathogen_id)
        cleanable = self.surface_pools_cleanable_by_pathogen.setdefault(
            pathogen_id, {},
        )
        cleanable[zone_name] = min(
            pools[zone_name],
            self._per_surface.cleanable_total(zone_name, pathogen_id),
        )
        ob_extra = self.surface_pools_outbreak_extra_by_pathogen.setdefault(
            pathogen_id, {},
        )
        ob_extra[zone_name] = min(
            max(0.0, pools[zone_name] - cleanable[zone_name]),
            self._per_surface.outbreak_extra_total(zone_name, pathogen_id),
        )
        self._routine_cleaning_accumulators.setdefault(zone_name, 0.0)
        return deposited

    def _scale_surface_mass(
        self,
        pathogen_id: str,
        zone_name: str,
        factor: float,
    ) -> None:
        """Scale one pathogen's total and cleanable surface mass together."""
        factor = self._bounded_fraction(factor)
        pools = self.surface_pools_by_pathogen.get(pathogen_id)
        if pools is None or zone_name not in pools:
            if pathogen_id == "_default" and zone_name in self.surface_pools:
                self.surface_pools[zone_name] = floor_surface_residue(
                    self.surface_pools[zone_name] * factor,
                )
            return
        previous = max(0.0, float(pools[zone_name]))
        remaining = floor_surface_residue(previous * factor)
        pools[zone_name] = remaining
        aggregate = max(0.0, float(self.surface_pools.get(zone_name, 0.0)))
        self.surface_pools[zone_name] = max(
            0.0, aggregate - previous + remaining,
        )
        cleanable = self.surface_pools_cleanable_by_pathogen.setdefault(
            pathogen_id, {},
        )
        ob_extra = self.surface_pools_outbreak_extra_by_pathogen.setdefault(
            pathogen_id, {},
        )
        old_clean = min(previous, max(0.0, float(cleanable.get(zone_name, 0.0))))
        old_extra = min(
            max(0.0, previous - old_clean),
            max(0.0, float(ob_extra.get(zone_name, 0.0))),
        )
        zero_refuge = (previous - old_clean - old_extra) <= 0.0
        if old_clean >= previous and previous > 0.0:
            cleanable[zone_name] = remaining
            ob_extra[zone_name] = 0.0
        else:
            cleanable[zone_name] = min(remaining, old_clean * factor)
            rem_after_clean = max(0.0, remaining - cleanable[zone_name])
            ob_extra[zone_name] = (
                rem_after_clean
                if zero_refuge and old_extra > 0.0
                else min(rem_after_clean, old_extra * factor)
            )
        if self._per_surface is not None:
            self._per_surface.scale(zone_name, pathogen_id, factor)

    def _routine_cleaning_event(self, zone_name: str) -> None:
        """Apply one routine pass to the cleanable compartment in a zone (ADV-161)."""
        multiplier = 10.0 ** -max(
            0.0, float(self.routine_cleaning_log10_reduction),
        )
        if self._per_surface is not None:
            self._routine_cleaning_event_by_class(zone_name, multiplier)
        else:
            self._routine_cleaning_event_pooled(zone_name, multiplier)
        # Emesis patches sit on high-touch surface, so a routine pass sees
        # them as cleanable at the zone's routine coverage.
        coverage = self._routine_cleaning_schedule(zone_name)[0]
        retention = (
            multiplier
            if coverage >= 1.0 - 1e-12
            else 1.0 - coverage * (1.0 - multiplier)
        )
        for patches_by_unit in self.emesis_patch_pools_by_pathogen.values():
            patches = patches_by_unit.get(zone_name)
            if not patches:
                continue
            patches_by_unit[zone_name] = [
                p for p in patches
                if self._scale_emesis_patch(p, retention) > 0.0
            ]

    def _routine_cleaning_event_pooled(
        self,
        zone_name: str,
        multiplier: float,
    ) -> None:
        """Routine pass over pooled surface compartments in a zone (ADV-161)."""
        for pathogen_id, pools in self.surface_pools_by_pathogen.items():
            total = max(0.0, float(pools.get(zone_name, 0.0)))
            if total <= 0.0:
                continue
            cleanable = (
                self.surface_pools_cleanable_by_pathogen.setdefault(
                    pathogen_id, {},
                )
            )
            ob_extra = (
                self.surface_pools_outbreak_extra_by_pathogen.setdefault(
                    pathogen_id, {},
                )
            )
            old_cleanable = min(
                total, max(0.0, float(cleanable.get(zone_name, 0.0))),
            )
            old_uncleaned = max(0.0, total - old_cleanable)
            old_extra = min(
                old_uncleaned,
                max(0.0, float(ob_extra.get(zone_name, 0.0))),
            )
            zero_refuge = (old_uncleaned - old_extra) <= 0.0
            new_cleanable = old_cleanable * multiplier
            new_total = floor_surface_residue(new_cleanable + old_uncleaned)
            retention = new_total / total
            pools[zone_name] = new_total
            aggregate = max(0.0, float(self.surface_pools.get(zone_name, 0.0)))
            self.surface_pools[zone_name] = max(
                0.0, aggregate - total + new_total,
            )
            cleanable[zone_name] = min(new_total, new_cleanable)
            rem = max(0.0, new_total - cleanable[zone_name])
            ob_extra[zone_name] = (
                rem
                if zero_refuge and old_extra > 0.0
                else min(rem, old_extra)
            )
            self._decay_provenance_reservoir(
                retention,
                ReservoirComposition.key(
                    SURFACE_RESERVOIR, pathogen_id, zone_name,
                ),
            )

    def _routine_cleaning_event_by_class(
        self,
        zone_name: str,
        multiplier: float,
    ) -> None:
        """Routine pass over the per-item-class sub-pools (per-surface arm).

        The class retentions roll up to one zone retention applied to the
        pooled compartments, so the unit cleans exactly the mass the pooled
        path would clean at its effective coverage. ``_scale_surface_mass``
        is deliberately not called -- it would re-scale the classes.
        """
        for pathogen_id, pools in self.surface_pools_by_pathogen.items():
            total = max(0.0, float(pools.get(zone_name, 0.0)))
            if total <= 0.0:
                continue
            retention = self._per_surface.routine_clean(
                zone_name, pathogen_id, multiplier,
            )
            self._roll_up_per_surface_zone(
                pathogen_id, zone_name, total, retention,
                decay_requires_registry=True,
            )

    def _roll_up_per_surface_zone(
        self,
        pathogen_id: str,
        zone_name: str,
        previous_total: float,
        retention: float,
        *,
        decay_requires_registry: bool,
    ) -> float:
        """Fold per-class totals back into the pooled compartment mirrors.

        Shared by routine cleaning, outbreak disinfection and pickup
        consumption: each mutates the class masses, then the zone pool,
        aggregate and cleanable roll to the new class totals, and the
        strain reservoir decays by the caller's retention -- unless the
        caller only decays under a strain registry.
        """
        new_total = self._per_surface.total(zone_name, pathogen_id)
        pools = self.surface_pools_by_pathogen.setdefault(pathogen_id, {})
        pools[zone_name] = new_total
        self.surface_pools[zone_name] = max(
            0.0,
            float(self.surface_pools.get(zone_name, 0.0))
            - previous_total
            + new_total,
        )
        cleanable = self.surface_pools_cleanable_by_pathogen.setdefault(
            pathogen_id, {},
        )
        cleanable[zone_name] = min(
            new_total,
            self._per_surface.cleanable_total(zone_name, pathogen_id),
        )
        ob_extra = self.surface_pools_outbreak_extra_by_pathogen.setdefault(
            pathogen_id, {},
        )
        ob_extra[zone_name] = min(
            max(0.0, new_total - cleanable[zone_name]),
            self._per_surface.outbreak_extra_total(zone_name, pathogen_id),
        )
        self._decay_provenance_reservoir(
            retention,
            ReservoirComposition.key(
                SURFACE_RESERVOIR, pathogen_id, zone_name,
            ),
        )
        return new_total

    def _scale_emesis_patch(self, patch: EmesisPatch, factor: float) -> float:
        """Scale one patch's mass by a decay/cleaning retention; drop at ~0."""
        patch.mass = max(0.0, patch.mass * self._bounded_fraction(factor))
        return patch.mass

    def _step_routine_surface_cleaning(self) -> None:
        """Advance daily housekeeping accumulators and fire discrete passes."""
        if not self.surface_cleaning_enabled:
            return
        zones = set(self._routine_cleaning_accumulators)
        zones.update(self.surface_pools)
        for pools in self.surface_pools_by_pathogen.values():
            zones.update(pools)
        for pools in self.emesis_patch_pools_by_pathogen.values():
            zones.update(pools)
        for zone_name in zones:
            events_per_day = self._routine_cleaning_schedule(zone_name)[1]
            increment = (
                max(0.0, events_per_day)
                * self.clock.day_fraction_per_epoch
            )
            if increment <= 0.0:
                continue
            self._routine_cleaning_accumulators.setdefault(zone_name, 0.0)
            accumulator = self._routine_cleaning_accumulators[zone_name] + increment
            while accumulator + 1e-12 >= 1.0:
                self._routine_cleaning_event(zone_name)
                self._routine_cleaning_event_counts[zone_name] = (
                    self._routine_cleaning_event_counts.get(zone_name, 0) + 1
                )
                accumulator -= 1.0
            accumulator = max(0.0, accumulator)
            self._routine_cleaning_accumulators[zone_name] = accumulator

    def disinfect_surfaces(self, log10_reduction: float, coverage: float) -> None:
        """Apply nested outbreak-response disinfection to surface compartments."""
        reduction = max(0.0, float(log10_reduction))
        coverage = self._bounded_fraction(coverage)
        kill_multiplier = 10.0 ** -reduction
        zone_names = {
            zone_name
            for pools in self.surface_pools_by_pathogen.values()
            for zone_name in pools
        }
        patch_zones = {
            zone_name
            for pools in self.emesis_patch_pools_by_pathogen.values()
            for zone_name in pools
        }
        zone_names.update(patch_zones)
        for zone_name in zone_names:
            self._disinfect_zone(zone_name, coverage, kill_multiplier)

    def _disinfect_zone(
        self,
        zone_name: str,
        coverage: float,
        kill_multiplier: float,
    ) -> None:
        """Apply one 3-compartment nested outbreak pass to a zone (ADV-148)."""
        routine_cov = self._routine_cleaning_schedule(zone_name)[0]
        outbreak_nom = self._outbreak_cleaning_nominal_coverage(zone_name)
        clean_f, extra_f, refuge_f = self._nested_disinfection_factors_3comp(
            routine_cov, outbreak_nom, coverage, kill_multiplier,
        )
        if self._per_surface is not None:
            self._disinfect_zone_by_class(
                zone_name, clean_f, extra_f, refuge_f,
            )
        else:
            self._disinfect_zone_pools(
                zone_name, clean_f, extra_f, refuge_f,
            )
        for _pid, patches_by_unit in (
            self.emesis_patch_pools_by_pathogen.items()
        ):
            patches = patches_by_unit.get(zone_name)
            if not patches:
                continue
            patches_by_unit[zone_name] = [
                p for p in patches
                if self._scale_emesis_patch(p, clean_f) > 0.0
            ]

    def _disinfect_zone_pools(
        self,
        zone_name: str,
        cleanable_factor: float,
        extra_factor: float,
        refuge_factor: float = 1.0,
    ) -> None:
        """Pooled 3-compartment outbreak pass conserving uncleaned refuge (ADV-148 / ADV-161)."""
        for pathogen_id, pools in self.surface_pools_by_pathogen.items():
            value = pools.get(zone_name)
            total = max(0.0, float(value)) if value is not None else 0.0
            if total <= 0.0:
                continue
            cleanable = self.surface_pools_cleanable_by_pathogen.setdefault(
                pathogen_id, {},
            )
            ob_extra = self.surface_pools_outbreak_extra_by_pathogen.setdefault(
                pathogen_id, {},
            )
            old_cleanable = min(
                total, max(0.0, float(cleanable.get(zone_name, 0.0))),
            )
            old_extra = min(
                max(0.0, total - old_cleanable),
                max(0.0, float(ob_extra.get(zone_name, 0.0))),
            )
            old_refuge = max(0.0, total - old_cleanable - old_extra)
            new_cleanable = old_cleanable * cleanable_factor
            new_extra = old_extra * extra_factor
            new_refuge = old_refuge * refuge_factor
            new_total = floor_surface_residue(new_cleanable + new_extra + new_refuge)
            retention = new_total / total
            pools[zone_name] = new_total
            aggregate = max(0.0, float(self.surface_pools.get(zone_name, 0.0)))
            self.surface_pools[zone_name] = max(
                0.0, aggregate - total + new_total,
            )
            cleanable[zone_name] = min(new_total, new_cleanable)
            rem = max(0.0, new_total - cleanable[zone_name])
            ob_extra[zone_name] = (
                rem if new_refuge <= 0.0 else min(rem, new_extra)
            )
            self._decay_provenance_reservoir(
                retention,
                ReservoirComposition.key(
                    SURFACE_RESERVOIR, pathogen_id, zone_name,
                ),
            )

    def _disinfect_zone_by_class(
        self,
        zone_name: str,
        cleanable_factor: float,
        extra_factor: float,
        refuge_factor: float = 1.0,
    ) -> None:
        """Outbreak pass over the per-item-class sub-pools (per-surface arm)."""
        for pathogen_id, pools in self.surface_pools_by_pathogen.items():
            total = max(0.0, float(pools.get(zone_name, 0.0)))
            if total <= 0.0:
                continue
            retention = self._per_surface.disinfect(
                zone_name, pathogen_id,
                cleanable_factor, extra_factor, refuge_factor,
            )
            self._roll_up_per_surface_zone(
                pathogen_id, zone_name, total, retention,
                decay_requires_registry=True,
            )

    def diagnostic_ablation_witness(self) -> dict[str, Any]:
        """Expose active non-operating diagnostic ablation status (fail-closed witness)."""
        return self.diagnostic_ablations.to_witness()

    def _outbreak_cleaning_nominal_coverage(self, zone_name: str) -> float:
        """Return unscaled outbreak surface coverage for a zone's physical geometry."""
        if self.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge:
            return 1.0
        zone_class = self._fomite_zone_class(zone_name)
        schedule = self.outbreak_cleaning_by_zone_class.get(zone_class)
        raw = (
            self.outbreak_cleaning_coverage
            if schedule is None
            else schedule["coverage"]
        )
        return self._bounded_fraction(raw)

    def _outbreak_cleaning_schedule(self, zone_name: str) -> tuple[float, float]:
        """Return labor-scaled outbreak coverage and passes-per-day for a zone (ADV-148)."""
        zone_class = self._fomite_zone_class(zone_name)
        schedule = self.outbreak_cleaning_by_zone_class.get(zone_class)
        events = (
            self.outbreak_cleaning_events_per_day
            if schedule is None
            else schedule["events_per_day"]
        )
        if self.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge:
            return 1.0, events
        scale = self.cleaning_coverage_scale
        cov = self.outbreak_cleaning_coverage if schedule is None else schedule["coverage"]
        return self._bounded_fraction(cov * scale), events

    def _outbreak_cleaning_event(self, zone_name: str) -> None:
        """Apply one metered outbreak pass to a single zone."""
        reduction = max(0.0, float(self._outbreak_disinfection_in_force or 0.0))
        coverage = self._outbreak_cleaning_schedule(zone_name)[0]
        self._disinfect_zone(
            zone_name,
            coverage,
            10.0 ** -reduction,
        )

    def _outbreak_cleaning_active_zones(self) -> set[str]:
        zones = set(self._outbreak_cleaning_accumulators)
        for pools in self.surface_pools_by_pathogen.values():
            zones.update(pools)
        for pools in self.emesis_patch_pools_by_pathogen.values():
            zones.update(pools)
        return zones

    def _step_outbreak_surface_cleaning(self) -> None:
        """Execute pending outbreak passes after same-epoch deposition (ADV-148)."""
        if (
            not self._outbreak_pass_pending
            or self._outbreak_disinfection_in_force is None
        ):
            return
        is_rising_edge = self._outbreak_rising_edge_pending
        self._outbreak_pass_pending = False
        self._outbreak_rising_edge_pending = False
        for zone_name in self._outbreak_cleaning_active_zones():
            events_per_day = self._outbreak_cleaning_schedule(zone_name)[1]
            increment = (
                max(0.0, events_per_day)
                * self.clock.day_fraction_per_epoch
            )
            if is_rising_edge:
                self._outbreak_cleaning_event(zone_name)
                self._outbreak_cleaning_event_counts[zone_name] = (
                    self._outbreak_cleaning_event_counts.get(zone_name, 0) + 1
                )
                if increment <= 0.0:
                    self._outbreak_cleaning_accumulators[zone_name] = 0.0
                    continue
                accumulator = -1.0 + increment
            else:
                if increment <= 0.0:
                    continue
                accumulator = (
                    self._outbreak_cleaning_accumulators.get(zone_name, 0.0)
                    + increment
                )
            while accumulator + 1e-12 >= 1.0:
                self._outbreak_cleaning_event(zone_name)
                self._outbreak_cleaning_event_counts[zone_name] = (
                    self._outbreak_cleaning_event_counts.get(zone_name, 0) + 1
                )
                accumulator -= 1.0
            self._outbreak_cleaning_accumulators[zone_name] = accumulator

    def set_outbreak_disinfection(
        self,
        log10_reduction: float | None,
        *,
        defer_pass: bool = False,
    ) -> None:
        """Arm or clear the outbreak-response pass meter for this epoch (ADV-148)."""
        if log10_reduction is None:
            if self._outbreak_disinfection_in_force is not None:
                self._outbreak_disinfection_in_force = None
                self._outbreak_cleaning_accumulators.clear()
            self._outbreak_pass_pending = False
            self._outbreak_rising_edge_pending = False
            return
        if self._outbreak_disinfection_in_force is None:
            self._outbreak_rising_edge_pending = True
        self._outbreak_disinfection_in_force = float(log10_reduction)
        self._outbreak_pass_pending = True
        if not defer_pass:
            self._step_outbreak_surface_cleaning()

    @classmethod
    def _nested_disinfection_factors_3comp(
        cls,
        routine_coverage: float,
        nominal_outbreak_coverage: float,
        coverage: float,
        kill_multiplier: float,
    ) -> tuple[float, float, float]:
        """Return ``(cleanable_f, outbreak_extra_f, refuge_f)`` for 3-compartment mass balance (ADV-161)."""
        c_r = cls._bounded_fraction(routine_coverage)
        c_hi = max(c_r, cls._bounded_fraction(nominal_outbreak_coverage))
        cov = cls._bounded_fraction(coverage)
        k = cls._bounded_fraction(kill_multiplier)
        if cov >= 1.0 - 1e-12:
            return k, k, k
        p_r = min(cov, c_r) / c_r if c_r > 0.0 else 0.0
        w_o = c_hi - c_r
        p_o = max(0.0, min(cov, c_hi) - c_r) / w_o if w_o > 0.0 else 0.0
        w_u = 1.0 - c_hi
        if w_u <= 1e-12:
            p_u = 1.0 if cov >= c_hi - 1e-12 else 0.0
        else:
            p_u = max(0.0, cov - c_hi) / w_u
        clean_f = k if (c_r > 0.0 and cov >= c_r - 1e-12) else cls._bounded_fraction(1.0 - p_r * (1.0 - k))
        extra_f = k if (w_o > 0.0 and cov >= c_hi - 1e-12) else cls._bounded_fraction(1.0 - p_o * (1.0 - k))
        refuge_f = k if p_u >= 1.0 - 1e-12 else cls._bounded_fraction(1.0 - p_u * (1.0 - k))
        return clean_f, extra_f, refuge_f

    @classmethod
    def _nested_disinfection_factors(
        cls,
        routine_coverage: float,
        coverage: float,
        kill_multiplier: float,
    ) -> tuple[float, float]:
        routine_coverage = cls._bounded_fraction(routine_coverage)
        if coverage > routine_coverage and routine_coverage < 1.0:
            # Grade C assumption: outbreak coverage nests routine coverage.
            nested_fraction = (coverage - routine_coverage) / (
                1.0 - routine_coverage
            )
            cleanable_factor = kill_multiplier
            missed_factor = 1.0 - nested_fraction * (1.0 - kill_multiplier)
        elif routine_coverage > 0.0:
            cleanable_factor = 1.0 - (
                coverage / routine_coverage
            ) * (1.0 - kill_multiplier)
            missed_factor = 1.0
        else:
            cleanable_factor = 1.0
            missed_factor = 1.0
        return (
            cls._bounded_fraction(cleanable_factor),
            cls._bounded_fraction(missed_factor),
        )

    def _surface_survival(self, profile: dict[str, Any] | None = None) -> float:
        """Return one-epoch surface survival for a pathogen profile.

        Every source measures surface inactivation as a log10 reduction per day,
        so ``surface_decay_log10_per_day`` is the only key; a profile without it
        falls back to ``DEFAULT_SURFACE_DECAY_LOG10_PER_DAY``, not to another
        spelling. The conversion to the fractional daily loss the clock consumes
        is ``surface_fraction_per_day``, the single place it is expressed.
        """
        prof = profile or {}
        log10_per_day = float(prof.get(
            "surface_decay_log10_per_day",
            DEFAULT_SURFACE_DECAY_LOG10_PER_DAY,
        ))
        per_day = surface_fraction_per_day(log10_per_day)
        return 1.0 - self.clock.decay_per_epoch(per_day)

    def _airborne_survival(self, pathogen_id: str) -> float:
        """Return one-epoch aerosol survival from the pathogen half-life."""
        profile = self.pathogen_profiles.get(pathogen_id, {})
        half_life = float(profile.get("airborne_half_life_hours", 1.1))
        return self.clock.survival_from_half_life(half_life)

    def collect_extinct_strains(self, agents: list[KorkinAgent]) -> tuple[str, ...]:
        """Drop registry entries no host and no pool still references.

        Live means carried by an infection (any resident lineage of a
        co-infection, not just the record's primary) or standing in a pool above
        :data:`POOL_EXTINCTION_MASS`; the registry additionally keeps the
        ancestry of what is live, so a lineage's parents stay callable after the
        lineage itself dies out. The environmental founders are held too — one
        per pathogen, reused whenever a reservoir is re-seeded.
        """
        if self.strain_registry is None:
            return ()
        self._reservoir.drop_empty(POOL_EXTINCTION_MASS)
        live: set[str] = set(self._env_strain_ids.values())
        live |= self._reservoir.strain_ids()
        for agent in agents:
            for infection in agent.infections.values():
                strain_id = infection.get("strain_id")
                if strain_id is not None:
                    live.add(str(strain_id))
                residents = infection.get("strains")
                if isinstance(residents, dict):
                    live |= {str(sid) for sid in residents}
        return self.strain_registry.collect(live)

    def _accumulate(
        self,
        target_id: int,
        pathway: str,
        dose: float,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        attribution_: DoseAttribution | None = None,
    ) -> float:
        """Add one exposure's dose, scaled by emission-side transmissibility.

        Returns the dose actually credited, which is what the tracing record
        should report.
        """
        if attribution_ is not None:
            dose *= attribution_.emission_factor
        agent_doses[target_id] = agent_doses.get(target_id, 0.0) + dose
        if agent_pathway_doses is not None:
            pw = agent_pathway_doses.setdefault(target_id, {})
            pw[pathway] = pw.get(pathway, 0.0) + dose
        if attribution_ is not None:
            attribution_.record(target_id, pathway, dose)
        return dose

    def _fold_strain_doses(
        self,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
        weights: dict[str, float],
        susceptibility: dict[int, float],
        npi: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """Merge one pathogen pass's ledger into the epoch's strain doses.

        The strain shadow is scaled by the same per-route factors the doses
        were, so a host's NPIs shift attribution exactly as they shift the
        dose rather than leaving the shadow at the unreduced shares.
        """
        if ledger is None:
            return
        pathway_weights = self._efficiency_pathway_weights(weights)
        for agent_id in ledger.agent_ids():
            mult = susceptibility.get(agent_id, 1.0)
            by_pathogen = self._strain_doses.setdefault(agent_id, {})
            bucket = by_pathogen.setdefault(pathogen_id, {})
            for contributor, dose in ledger.strain_doses(
                agent_id,
                self._host_pathway_weights(
                    pathway_weights, (npi or {}).get(agent_id),
                ),
            ).items():
                bucket[contributor] = bucket.get(contributor, 0.0) + dose * mult

    @staticmethod
    def _host_pathway_weights(
        pathway_weights: dict[str, float],
        reductions: dict[str, float] | None,
    ) -> dict[str, float]:
        """Fold one host's NPI multipliers into the pathway weights."""
        if not reductions:
            return pathway_weights
        return {
            pathway: weight * float(
                reductions.get(
                    PATHWAY_EFFICIENCY_KEYS.get(pathway, pathway), 1.0,
                ),
            )
            for pathway, weight in pathway_weights.items()
        }

    @staticmethod
    def _efficiency_pathway_weights(weights: dict[str, float]) -> dict[str, float]:
        """Route efficiencies remapped onto the ledger's pathway keys."""
        return {
            pathway: float(
                weights.get(PATHWAY_EFFICIENCY_KEYS.get(pathway, pathway), 1.0),
            )
            for pathway in PATHWAY_EFFICIENCY_KEYS
        }

    def _strain_secretor_rel(
        self,
        config,
        strain_id: str,
        flat: float,
    ) -> float:
        """Secretor-negative susceptibility a challenge by *strain_id* carries."""
        if (
            strain_id == UNRESOLVED_STRAIN
            or self.strain_registry is None
            or strain_id not in self.strain_registry
        ):
            return flat
        rel = config.class_secretor_rel(
            self.strain_registry.get(strain_id).genotype,
        )
        return flat if rel is None else rel

    def _class_gate_rel(
        self,
        agent: KorkinAgent | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
        weights: dict[str, float] | None,
        npi: dict[int, dict[str, float]] | None = None,
    ) -> float | None:
        """Class-split secretor-negative susceptibility for one challenge.

        FUT2 non-secretor status is a host trait drawn at initialization, but
        its *effect* depends on which genotype class challenges the host — the
        class-structure ruling's split gate (Kambhampati OR 9.9 GII.4 vs 2.2
        non-GII.4). With a gate declared, initialization skips the flat bake
        and each exposure applies the dose-share-weighted class value —
        algebraically identical to scaling each contributor's dose by its own
        class factor. Challenges without a resolvable strain mix fall back to
        the profile's flat value; returns ``None`` when no gate applies.
        """
        if agent is None or not agent.secretor_negative_by_pathogen.get(
            pathogen_id,
        ):
            return None
        config = self.strain_configs.get(pathogen_id)
        if config is None or not config.has_class_secretor_gate:
            return None
        profile = self.pathogen_profiles.get(pathogen_id, {})
        flat = float(
            profile.get("secretor_negative_relative_susceptibility", 0.0) or 0.0,
        )
        if ledger is None or weights is None:
            return flat
        shares = ledger.strain_doses(
            agent.agent_id,
            self._host_pathway_weights(
                self._efficiency_pathway_weights(weights),
                (npi or {}).get(agent.agent_id),
            ),
        )
        total = sum(shares.values())
        if total <= 0.0:
            return flat
        rel = 0.0
        for (strain_id, _source), dose in shares.items():
            rel += (dose / total) * self._strain_secretor_rel(
                config, strain_id, flat,
            )
        return rel

    def _draw_source(self, agent_id: int, pathogen_id: str) -> Contributor:
        """Draw the parent strain (and its shedder) from the dose shares.

        A draw that lands on the unresolved bin of a pool returns no parent: the
        acquiring host carries a lineage the pool could not resolve, and is
        minted its own founder if it ever sheds.
        """
        shares = self._strain_doses.get(agent_id, {}).get(pathogen_id, {})
        if not shares:
            return ("", None)
        contributor = draw_contributor(shares, self.rng)
        if contributor is None or contributor[0] == UNRESOLVED_STRAIN:
            return ("", None)
        return contributor

    def _embarkation_genotype(
        self, agent: KorkinAgent, pathogen_id: str,
    ) -> str | None:
        """Genotype an agent immune at embarkation is immune *against*.

        Drawn once from ``prior_genotype_distribution`` and cached, because
        pre-existing immunity has to be against something before a challenge
        genotype can escape it. Also written to the immune history, so standing
        immunity and immunity earned aboard read the same way downstream.
        """
        if not _agent_is_embarkation_immune(agent, pathogen_id):
            return None
        cached = agent.prior_genotypes.get(pathogen_id)
        if cached is None:
            cached = self._founder_genotype(pathogen_id)
            agent.prior_genotypes[pathogen_id] = cached
            if cached:
                agent.record_immunity(ImmuneRecord(
                    pathogen_id=pathogen_id,
                    genotype=cached,
                    origin=IMMUNITY_AT_EMBARKATION,
                ))
        return cached or None

    def _resolved_exposure_ages(
        self, agent: KorkinAgent, pathogen_id: str, epoch: int,
    ) -> dict[str, float]:
        """Days of natural history since each genotype's exposure resolved.

        The most recent record wins for a genotype met more than once, and the
        conversion from epochs runs through the run's clock, so a refractory
        window written in days means the same thing on any epoch grid.

        Only exposures resolved aboard have a resolution time. An embarkation
        prior was raised at an unknown point before the voyage, so it is left
        ageless rather than dated to epoch 0, which would hand a host whose
        infection was years ago a fresh refractory window.
        """
        ages: dict[str, float] = {}
        for record in agent.immune_history:
            if record.pathogen_id != pathogen_id or not record.genotype:
                continue
            if record.origin != IMMUNITY_FROM_INFECTION:
                continue
            days = self.clock.days_elapsed(max(0, epoch - record.epoch))
            prior = ages.get(record.genotype)
            if prior is None or days < prior:
                ages[record.genotype] = days
        return ages

    def _prior_exposures(
        self, agent: KorkinAgent, pathogen_id: str, epoch: int,
    ) -> dict[str, float | None]:
        """Prior genotypes mapped to the age of the exposure that raised them.

        ``None`` marks an exposure with no resolution time on this voyage: a
        lineage still resident (interference from an ongoing infection, which is
        not memory) or an embarkation prior. Both keep the declared
        ``cross_immunity`` value, neither gains a refractory window. A genotype
        the host has both resolved and re-acquired keeps its resolved age, since
        the memory is the thing a challenge of that genotype meets first.
        """
        ages = self._resolved_exposure_ages(agent, pathogen_id, epoch)
        exposures: dict[str, float | None] = {
            genotype: ages.get(genotype)
            for genotype in self._prior_genotypes(agent, pathogen_id)
        }
        return exposures

    def _prior_genotypes(
        self, agent: KorkinAgent, pathogen_id: str,
    ) -> tuple[str, ...]:
        """Every genotype this agent's standing immunity was raised against.

        Three sources: exposures resolved aboard (the immune history, which is a
        snapshot and so survives the lineage being collected), lineages still
        resident — an ongoing infection interferes with a challenge of its own
        genotype before it has cleared — and, for an agent immune at
        embarkation, the drawn prior. A host that has resolved two genotypes is
        protected by both, so the challenge is scored against the best match
        rather than the most recent exposure.
        """
        if self.strain_registry is None:
            return ()
        priors: dict[str, None] = dict.fromkeys(
            agent.immune_genotypes(pathogen_id),
        )
        for strain_id in agent.resident_strains(pathogen_id):
            if strain_id in self.strain_registry:
                genotype = self.strain_registry.get(strain_id).genotype
                if genotype:
                    priors.setdefault(genotype, None)
        embarked = self._embarkation_genotype(agent, pathogen_id)
        if embarked:
            priors.setdefault(embarked, None)
        return tuple(priors)

    def _unlabeled_resolution_protection(
        self, agent: KorkinAgent, pathogen_id: str, epoch: int,
    ) -> float:
        """Genotype-blind protection from every resolved infection-origin
        exposure of this host to this pathogen.

        The refractory window is non-specific by construction, so a record
        with an empty genotype — written when no strain registry tracked the
        cleared lineage — protects exactly as a named one does. This is the
        only immunity channel that exists when ``variant_surveillance`` is off;
        with a registry it mirrors what ``_nonspecific_protection`` already
        contributes through the genotyped records.
        """
        config = self.strain_configs.get(pathogen_id)
        if config is None:
            return 0.0
        return max(
            (
                config.immune_waning.protection_at(
                    0.0,
                    self.clock.days_elapsed(max(0, epoch - record.epoch)),
                    0.0,
                )
                for record in agent.immune_history
                if record.pathogen_id == pathogen_id
                and record.origin == IMMUNITY_FROM_INFECTION
            ),
            default=0.0,
        )

    def _challenge_protection(
        self, agent: KorkinAgent, pathogen_id: str, epoch: int = 0,
    ) -> float:
        """Protection against this epoch's challenge, in [0, 1].

        Absolute (1.0) for an agent immune at embarkation, which reproduces the
        legacy behaviour exactly whenever variant surveillance is off or the
        pathogen declares no ``cross_immunity``. With genotype-aware immunity
        configured, protection instead becomes specific and breachable: the
        dose-share-weighted mean of ``effective_protection`` over the strains
        challenging this agent, so a heterologous or escape mutant gets through
        an immunity that a homologous strain would not.
        """
        config = self.strain_configs.get(pathogen_id)
        legacy = 1.0 if _agent_is_embarkation_immune(agent, pathogen_id) else 0.0
        legacy = max(
            legacy,
            self._unlabeled_resolution_protection(agent, pathogen_id, epoch),
        )
        if self.strain_registry is None or config is None or not config.cross_immunity:
            return legacy
        priors = self._prior_exposures(agent, pathogen_id, epoch)
        if not priors:
            return 0.0
        shares = self._strain_doses.get(agent.agent_id, {}).get(pathogen_id, {})
        total = sum(shares.values())
        if total <= 0.0:
            return legacy
        # Unattributed dose — no strain, or a pool's sub-floor tail — carries no
        # genotype to be recognised, so it earns only the *non*-specific part of
        # the host's immunity: the refractory window, which is genotype-blind by
        # construction, and nothing from the matched cross-immunity matrix. It
        # stays in the denominator either way, so after the window it is
        # unprotected dose as before.
        unnamed = _nonspecific_protection(config, priors)
        weighted = sum(
            dose * (
                _best_protection(config, priors, self.strain_registry.get(sid))
                if sid and sid != UNRESOLVED_STRAIN else unnamed
            )
            for (sid, _source), dose in shares.items()
        )
        return max(0.0, min(1.0, weighted / total))

    def _dose_response_model(self, pathogen_id: str) -> str:
        """The declared dose-response model for one pathogen, validated."""
        dr = self.pathogen_profiles.get(pathogen_id, {}).get(
            "dose_response", {},
        )
        model = dr.get("model", "beta_poisson")
        if model not in _DOSE_RESPONSE_MODELS:
            raise ValueError(
                f"{pathogen_id}: unknown dose_response.model {model!r}",
            )
        return model

    def _dose_response(self, pathogen_id: str, dose: float) -> float:
        """Probability one epoch's dose of a pathogen establishes an infection.

        Under ``cooperative_packet`` a bare scalar dose is a bolus-class
        challenge — one carrier delivers it whole — so the marginal
        probability keeps the baseline beta-Poisson form.
        """
        dr = self.pathogen_profiles.get(pathogen_id, {}).get("dose_response", {})
        if self._dose_response_model(pathogen_id) == "exponential":
            return 1.0 - math.exp(-dr.get("k", 0.01) * dose)
        scale = self._beta_poisson_susceptibility_scale(pathogen_id, dr)
        return 1.0 - math.pow(
            1.0 + scale * dose / dr.get("beta", BETA), -dr.get("alpha", ALPHA),
        )

    def _beta_poisson_susceptibility_scale(
        self,
        pathogen_id: str,
        dose_response: dict,
    ) -> float:
        """Return the declared scale for a beta-Poisson host draw."""
        scale = float(dose_response.get("susceptibility_scale", 1.0))
        if not math.isfinite(scale) or scale <= 0.0:
            raise ValueError(
                f"{pathogen_id}: susceptibility_scale must be finite and > 0",
            )
        return scale

    def _dose_response_susceptibility(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> float:
        """Return the host's persistent dose-response susceptibility.

        ``dose_response.susceptibility_by_age_band`` multiplies the stored
        value by the host's band — an exact-label lookup like the severity
        ladder, where a band the profile does not name multiplies by 1.0. The
        multiplier is deterministic, so the beta draw's position in the RNG
        stream is unchanged; what moves is the value each challenged host
        carries. Retired ``susceptibility_age_mode: "flat"`` fails closed;
        omitted or ``"by_age_band"`` applies the declared exact-label lookup.
        """
        existing = agent.dose_response_susceptibility.get(pathogen_id)
        if existing is not None:
            return existing
        profile = self.pathogen_profiles.get(pathogen_id, {})
        dr = profile.get("dose_response", {})
        if self._dose_response_model(pathogen_id) == "exponential":
            susceptibility = float(dr.get("k", 0.01))
        else:
            draw = float(
                self.rng.beta(dr.get("alpha", ALPHA), dr.get("beta", BETA)),
            )
            susceptibility = (
                draw * self._beta_poisson_susceptibility_scale(pathogen_id, dr)
            )
        susceptibility *= _age_band_multiplier(dr, agent, profile)
        agent.dose_response_susceptibility[pathogen_id] = susceptibility
        return susceptibility

    def _hazard_frailty_multiplier(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> float:
        """The host's persistent frailty multiplier; exactly 1.0 unarmed.

        Drawn lazily on the host's first challenge on the dedicated frailty
        stream — the same laziness convention as the beta susceptibility
        draw, so challenged hosts are exactly the hosts carrying one. The
        draw families pin the mean at 1.0: a ``cv`` declares dispersion
        only, never a shift of the cell's mean hazard.
        """
        existing = agent.frailty_multiplier.get(pathogen_id)
        if existing is not None:
            return existing
        spec = self._hazard_frailty.get(pathogen_id)
        if spec is None:
            return 1.0
        cv = spec["cv"]
        if cv <= 0.0:
            frailty = 1.0
        elif spec["distribution"] == "gamma":
            # Gamma(k, theta) with k*theta = 1: k = 1/cv^2, theta = cv^2.
            frailty = float(
                self._frailty_rng.gamma(1.0 / (cv * cv), cv * cv),
            )
        else:
            # Lognormal(mu, sigma): mean-pinned at mu = -sigma^2/2 with
            # sigma^2 = ln(1 + cv^2).
            sigma2 = math.log1p(cv * cv)
            frailty = float(
                self._frailty_rng.lognormal(
                    -0.5 * sigma2, math.sqrt(sigma2),
                ),
            )
        agent.frailty_multiplier[pathogen_id] = frailty
        return frailty

    def _dose_adjustment_challenge_scale(self, pathogen_id: str) -> float:
        """Recipient-boundary GEC->infectious-unit scale from dose_adjustment.

        ADV-041: preserves upstream physical environmental/hand GEC masses
        bit-identically (and is exactly 1.0 when dose_adjustment equals
        dose_adjustment_reference or when no reference is declared), while
        giving dose_adjustment monotonic leverage at the recipient boundary:
        scale = 10^(dose_adjustment_reference - dose_adjustment).
        """
        profile = self.pathogen_profiles.get(pathogen_id, {})
        ref = profile.get("dose_adjustment_reference")
        if ref is None:
            return 1.0
        adj = environmental_release_log10_per_day(profile)
        delta = float(ref) - float(adj)
        if abs(delta) <= 1e-12:
            return 1.0
        return math.pow(10.0, delta)

    def _dose_response_hazard(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        effective_dose: float,
    ) -> float:
        """Compute one epoch's hazard from persistent host susceptibility."""
        susceptibility = self._dose_response_susceptibility(agent, pathogen_id)
        frailty = self._hazard_frailty_multiplier(agent, pathogen_id)
        return -math.expm1(-susceptibility * frailty * effective_dose)

    def _superinfection_susceptibility(self, pathogen_id: str) -> float:
        """How much of a naive host's susceptibility an infected host retains.

        Homotypic interference: an established infection occupies the niche, so
        a second lineage of the same pathogen faces a discounted challenge. This
        is the *non*-genotype-specific part — genotype-specific interference
        already arrives through ``cross_immunity``, which sees the resident
        strain as the host's prior exposure.
        """
        config = self.strain_configs.get(pathogen_id)
        if config is None:
            return 0.0
        return max(0.0, min(1.0, config.superinfection_susceptibility))

    def _superinfection_open(self, pathogen_id: str) -> bool:
        """True when a second lineage of this pathogen can establish at all.

        False without strain tracking, which is what keeps an already-infected
        agent skipped exactly as before.
        """
        if self.strain_registry is None:
            return False
        return self._superinfection_susceptibility(pathogen_id) > 0.0

    def _establish(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        acquired_strain_id: str,
        dose: float,
        epoch: int,
        *,
        resident: bool,
        acquired_particles_by_route: dict[str, float] | None = None,
    ) -> bool:
        """Install an acquired strain, as a new infection or a co-resident.

        False when nothing new established — re-exposure of a host that already
        carries this very lineage, whose inoculum is absorbed rather than
        counted as a transmission event.
        """
        if _agent_is_embarkation_immune(agent, pathogen_id) and not resident:
            # Breakthrough: genotype-specific immunity was breached for this
            # pathogen only; clear pathogen-scoped immunity without bleeding
            # onto co-circulating pathogens (ADV-147).
            agent.clear_pathogen_embarkation_immunity(pathogen_id)
            if agent.infection_status == InfectionStatus.IMMUNE:
                agent.infection_status = InfectionStatus.SUSCEPTIBLE
        if resident:
            strain_id = acquired_strain_id or self._unresolved_founder(pathogen_id)
            established = agent.superinfect_with_strain(
                pathogen_id,
                strain_id,
                dose,
                epoch,
                phenotype=self._phenotype(strain_id),
                acquired_particles_by_route=acquired_particles_by_route,
            )
            return established
        agent.infect_with_pathogen(
            pathogen_id,
            dose,
            epoch,
            rng=self.rng,
            profile=self.pathogen_profiles.get(pathogen_id, {}),
            strain_id=acquired_strain_id or None,
            strain_phenotype=self._phenotype(acquired_strain_id),
            acquired_particles_by_route=acquired_particles_by_route,
        )
        return True

    def _unresolved_founder(self, pathogen_id: str) -> str:
        """Founder for a superinfection whose parent the pool could not resolve.

        A co-resident lineage has to be nameable: the census counts it and every
        assay reads it back, so an acquisition drawn from a sub-floor pool bin
        founds its own lineage here — the same contract
        :meth:`_resident_strain_id` applies when such a host first sheds. Before
        this, an unresolved superinfection installed a resident keyed on the
        empty string, which the lineage census then failed to look up.
        """
        if self.strain_registry is None:
            return ""
        genotype = self._founder_genotype(pathogen_id)
        founder = self.strain_registry.mint(
            pathogen_id,
            genotype=genotype,
            origin="founder",
            phenotype=self._founder_phenotype(pathogen_id, genotype),
        )
        return founder.strain_id

    def _inherit_strain(self, parent_strain_id: str) -> str:
        """Strain a new infection acquires: the parent's, or a mutant of it.

        Mutation is drawn once per infection event, so a lineage label means one
        genome rather than one infection.
        """
        if self.mutation_operator is None or not parent_strain_id:
            return parent_strain_id
        return self.mutation_operator.on_transmission(parent_strain_id, self.rng)

    def apply_within_host_mutations(self, agents: list[KorkinAgent]) -> None:
        """Draw one within-host mutation chance per resident lineage-epoch.

        Off unless a pathogen sets ``within_host_mutation_rate`` > 0, which is
        the only mutational supply available to the de novo regime when a voyage
        is too short for transmission chains to supply it (plan §0 decision 2).
        Untracked infections are left alone rather than minted a founder here:
        founders appear when an agent first sheds, so enabling the within-host
        source cannot change who is a founder. In a co-infected host each
        lineage mutates on its own, replacing itself rather than the mixture, so
        a mutation in one strain never erases its co-resident.
        """
        if self.mutation_operator is None:
            return
        rates = {
            pid: cfg.within_host_mutation_rate
            for pid, cfg in self.strain_configs.items()
            if cfg.within_host_mutation_rate > 0.0
        }
        if not rates:
            return
        for agent in agents:
            for pathogen_id in rates:
                for strain_id in tuple(agent.resident_strains(pathogen_id)):
                    mutated = self.mutation_operator.within_host(strain_id, self.rng)
                    if mutated != strain_id:
                        agent.replace_strain(
                            pathogen_id, strain_id, mutated,
                            self._phenotype(mutated),
                        )

    def apply_recombination(self, agents: list[KorkinAgent]) -> None:
        """Draw one recombination chance per co-infected agent-epoch.

        Recombination is the only evolutionary source that needs two parents in
        one place, which is why it could not exist before co-infection did. It
        runs after within-host mutation so a lineage that mutated this epoch is
        already the thing that recombines, and it is off unless a pathogen sets
        ``recombination_rate`` > 0.

        The recombinant *replaces the lineage it arose in* and the donor stays
        resident, so one event leaves a host's resident count unchanged:
        reassortment happens in place, and only superinfection widens a mixture.
        Over a voyage the population still diversifies, since a recombinant is a
        new lineage that can superinfect a host already carrying both parents.
        """
        if self.mutation_operator is None:
            return
        pathogens = tuple(
            pid for pid, cfg in self.strain_configs.items()
            if cfg.recombination_rate > 0.0
        )
        if not pathogens:
            return
        for agent in agents:
            for pathogen_id in pathogens:
                self._recombine_in_host(agent, pathogen_id)

    def _recombine_in_host(self, agent: KorkinAgent, pathogen_id: str) -> None:
        """One recombination draw for one host's residents of one pathogen."""
        if self.mutation_operator is None:
            return
        residents = tuple(agent.resident_strains(pathogen_id))
        if len(residents) < 2:
            return
        outcome = self.mutation_operator.recombine(residents, self.rng)
        if outcome is None:
            return
        replaced, recombinant = outcome
        agent.replace_strain(
            pathogen_id, replaced, recombinant, self._phenotype(recombinant),
        )

    def _aerosol_ventilation_factor(self, zone_name: str) -> float:
        """Retained as 1.0; balcony outdoor-air exchange enters _unit_air_exchange_rate (ADV-017)."""
        _ = zone_name
        return 1.0

    def _direct_contact_zone_factor(self, zone_name: str) -> float:
        if self._is_cabin_compartment(zone_name):
            return 1.0
        if self.zone_types.get(zone_name) == "Cabin_Corridor":
            return self.corridor_direct_contact_factor
        return 1.0

    @staticmethod
    def _is_cabin_compartment(zone_name: str) -> bool:
        return CABIN_COMPARTMENT_SEPARATOR in zone_name

    @staticmethod
    def compartment_parent(zone_name: str) -> str:
        """The ship zone a compartment key belongs to (identity for zones)."""
        return zone_name.split(CABIN_COMPARTMENT_SEPARATOR, 1)[0]

    def _cabin_compartment_key(self, zone_name: str, agent: KorkinAgent) -> str:
        mates = agent.cabin_mate_ids
        label = min(agent.agent_id, min(mates)) if mates else agent.agent_id
        key = f"{zone_name}{CABIN_COMPARTMENT_SEPARATOR}{label}"
        if key not in self.zone_types:
            self.zone_types[key] = "Cabin_Corridor"
        return key

    def _emesis_deposit_unit(self, agent: KorkinAgent) -> str | None:
        """The pool key an emesis event in the host's own quarters files under.

        A stateroom on a Cabin_Corridor hull: the compartment the berth
        plan split would file a home emit under — the confined host is
        physically in that room even while its location sentinel drops it
        out of every occupancy unit. Any other home zone files under the
        zone itself. ``None`` when the host has no quarters to file under.
        """
        unit = getattr(agent, "home_zone", None)
        if not unit or self._is_cabin_compartment(unit):
            return None
        if self.zone_types.get(unit) == "Cabin_Corridor":
            return self._cabin_compartment_key(unit, agent)
        return unit

    def airborne_deposit_key(self, agent: KorkinAgent, zone_name: str) -> str:
        """The airborne pool a host's continuous emission enters.

        Its own stateroom under ``cabin_compartment`` while it is in its own
        cabin block, and the ship zone everywhere else.
        """
        if (
            self.zone_types.get(zone_name) != "Cabin_Corridor"
            or self._is_cabin_compartment(zone_name)
            or zone_name != agent.home_zone
        ):
            return zone_name
        return self._cabin_compartment_key(zone_name, agent)

    def _ensure_stateroom_air_shares_cache(self) -> dict[str, dict[str, float]]:
        sig = (
            len(self._cabin_berths),
            len(self._block_cabins),
            sum(self._block_cabins.values()),
            sum(self._block_berths.values()),
        )
        cache = getattr(self, "_stateroom_air_shares_cache", None)
        if cache is not None and getattr(self, "_stateroom_air_shares_sig", None) == sig:
            return cache
        grouped: dict[str, dict[str, float]] = {}
        for key, berths in sorted(self._cabin_berths.items()):
            if berths <= 0:
                continue
            block = self.compartment_parent(key)
            block_cabins = self._block_cabins.get(block, 0)
            if block_cabins > 0:
                grouped.setdefault(block, {})[key] = 1.0 / block_cabins
            else:
                block_berths = self._block_berths.get(block, 0)
                if block_berths > 0:
                    grouped.setdefault(block, {})[key] = berths / block_berths
        self._stateroom_air_shares_cache = grouped
        self._stateroom_air_shares_sig = sig
        return grouped

    def stateroom_air_shares(self, block: str) -> dict[str, float]:
        """Physical stateroom share of a cabin block's air held by each stateroom."""
        if self._block_cabins.get(block, 0) <= 0 and self._block_berths.get(block, 0) <= 0:
            return {}
        shares = self._ensure_stateroom_air_shares_cache().get(block)
        return dict(shares) if shares else {}

    def stateroom_air_shares_by_block(self) -> dict[str, dict[str, float]]:
        """Every registered cabin block's stateroom shares."""
        shares = {
            block: self.stateroom_air_shares(block)
            for block in sorted(self._block_berths)
        }
        return {block: s for block, s in shares.items() if s}

    def _cabin_compartments(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
    ) -> dict[str, list[KorkinAgent]]:
        """Split each Cabin_Corridor's occupants into staterooms.

        Other zones pass through unchanged. An agent with no cabin mates is a
        single cabin. The corridor itself is not returned: hallway encounters
        are the direct-contact residual, handled by ``_direct_contact_units``.
        """
        out: dict[str, list[KorkinAgent]] = {}
        for zone_name, occupants in zone_occupants.items():
            if (
                self.zone_types.get(zone_name) != "Cabin_Corridor"
                or self._is_cabin_compartment(zone_name)
            ):
                out[zone_name] = occupants
                continue
            for agent in occupants:
                key = self._cabin_compartment_key(zone_name, agent)
                out.setdefault(key, []).append(agent)
        return out

    def _cabin_air_units(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
    ) -> dict[str, list[KorkinAgent]]:
        """Air compartments the short-range route runs on this epoch.

        Under sole-active ``cabin_compartment`` each Cabin_Corridor's
        occupants are split into their staterooms, exactly as the
        direct-contact and fomite routes already split them.
        """
        if not self._cabin_berths:
            return zone_occupants
        return self._cabin_compartments(zone_occupants)

    def _air_unit_volume(self, unit_name: str) -> float:
        """Volume a unit's aerosol is diluted into.

        A stateroom takes one physical-cabin share (``block_volume /
        block_cabins``) of the cabin block it sits in, conserving the block's
        declared volume without inflating Pullman/sofa 3-4 berth cabins
        relative to 1-2 berth cabins in the same hull geometry. A block whose
        berthing plan was never registered falls back to its own volume.
        """
        if not self._is_cabin_compartment(unit_name):
            return self.zone_volumes.get(unit_name, 100.0)
        parent = self.compartment_parent(unit_name)
        block_volume = self.zone_volumes.get(parent, 100.0)
        berths = self._cabin_berths.get(unit_name, 0)
        if berths <= 0:
            return block_volume
        block_cabins = self._block_cabins.get(parent, 0)
        if block_cabins > 0:
            return block_volume / block_cabins
        block_berths = self._block_berths.get(parent, 0)
        if block_berths <= 0:
            return block_volume
        return block_volume * berths / block_berths

    def zone_surface_keys(self, zone_name: str) -> list[str]:
        """A zone's own surface key plus every cabin compartment within it."""
        if CABIN_COMPARTMENT_SEPARATOR in zone_name:
            return [zone_name]
        prefix = zone_name + CABIN_COMPARTMENT_SEPARATOR
        keys = {zone_name}
        keys.update(k for k in self.surface_pools if k.startswith(prefix))
        for pools in self.surface_pools_by_pathogen.values():
            keys.update(k for k in pools if k.startswith(prefix))
        for pools in self.emesis_patch_pools_by_pathogen.values():
            keys.update(k for k in pools if k.startswith(prefix))
        return sorted(keys)

    @staticmethod
    def _accumulate_surface_masses_by_parent(
        totals: dict[str, float], pools: dict[str, float],
    ) -> None:
        sep = CABIN_COMPARTMENT_SEPARATOR
        for key, mass in pools.items():
            parent = key.split(sep, 1)[0] if sep in key else key
            if parent in totals:
                totals[parent] += mass

    @staticmethod
    def _accumulate_patch_masses_by_parent(
        totals: dict[str, float], patch_map: dict[str, list[EmesisPatch]],
    ) -> None:
        sep = CABIN_COMPARTMENT_SEPARATOR
        for key, patches in patch_map.items():
            parent = key.split(sep, 1)[0] if sep in key else key
            if parent in totals:
                totals[parent] += sum(patch.mass for patch in patches)

    def all_zone_surface_masses(
        self,
        zone_names: list[str] | tuple[str, ...],
        pathogen_id: str | None = None,
    ) -> dict[str, float]:
        """Single-pass surface mass (including emesis patches) per parent zone."""
        totals: dict[str, float] = dict.fromkeys(zone_names, 0.0)
        pools = (
            self.surface_pools if pathogen_id is None
            else self.surface_pools_by_pathogen.get(pathogen_id, {})
        )
        self._accumulate_surface_masses_by_parent(totals, pools)
        patch_pools = (
            self.emesis_patch_pools_by_pathogen.values()
            if pathogen_id is None
            else (self.emesis_patch_pools_by_pathogen.get(pathogen_id, {}),)
        )
        for p_map in patch_pools:
            self._accumulate_patch_masses_by_parent(totals, p_map)
        return totals

    def get_pathogen_surface_mass(self, pathogen_id: str) -> dict[str, float]:
        """Per-zone deposited surface mass for one pathogen, as a copy."""
        return dict(self.surface_pools_by_pathogen.get(pathogen_id, {}))

    def zone_high_touch_area_cm2(self, zone_name: str) -> float:
        """A zone's touchable surface area in cm².

        The same denominator ``_fomite_pickup_request`` divides by, so the
        density a swab measures is the density a host picks up from.
        """
        return self._fomite_surface_area(zone_name) * 1.0e4

    def zone_surface_mass(self, zone_name: str, pathogen_id: str | None = None) -> float:
        """Surface mass on a zone plus every cabin compartment within it.

        Includes live emesis patch mass so the mass stays visible to the
        surface-swab observer and to mass accounting; the patch's mass is
        spread over the zone's high-touch area in the swab density, which
        under-reads a targeted swab of the patch itself (EMESIS-FOOTPRINT-01).
        """
        pools = (
            self.surface_pools if pathogen_id is None
            else self.surface_pools_by_pathogen.get(pathogen_id, {})
        )
        zone_keys = self.zone_surface_keys(zone_name)
        total = sum(pools.get(key, 0.0) for key in zone_keys)
        patch_pools = (
            self.emesis_patch_pools_by_pathogen.values()
            if pathogen_id is None
            else (self.emesis_patch_pools_by_pathogen.get(pathogen_id, {}),)
        )
        for pools in patch_pools:
            for key in zone_keys:
                total += sum(
                    patch.mass for patch in pools.get(key, ())
                )
        return total

    def zone_surface_lineage_masses(
        self,
        pathogen_id: str,
        zone_name: str,
    ) -> dict[str, float]:
        """Genotype composition pooled over a zone and its cabin compartments."""
        grouped: dict[str, float] = {}
        for key in self.zone_surface_keys(zone_name):
            for genotype, mass in self.surface_lineage_masses(pathogen_id, key).items():
                grouped[genotype] = grouped.get(genotype, 0.0) + mass
        return grouped

    def zone_surface_epochs_since_deposition(
        self,
        pathogen_id: str,
        zone_name: str,
        current_epoch: int,
    ) -> int | None:
        """Epochs since the freshest deposit on a zone or any cabin within it."""
        ages = [
            age for age in (
                self.surface_epochs_since_deposition(pathogen_id, key, current_epoch)
                for key in self.zone_surface_keys(zone_name)
            )
            if age is not None
        ]
        return min(ages) if ages else None

    def _is_quarantined(self, agent: KorkinAgent) -> bool:
        return agent.agent_id in self._quarantined_ids

    def _is_duty_excluded(self, agent: KorkinAgent) -> bool:
        """True when a crew member is off duty via VSP exclusion or confinement."""
        if getattr(agent, "role", "") != "crew":
            return False
        return (
            agent.agent_id in self._excluded_crew_ids
            or agent.agent_id in self._quarantined_ids
            or getattr(agent, "current_location", "") == "Isolated_In_Quarters"
        )

    def _duty_excluded_zone_blocked(
        self,
        agent: KorkinAgent,
        zone_name: str,
    ) -> bool:
        """True when an off-duty crew member may not deposit into *zone_name*."""
        if not self._is_duty_excluded(agent):
            return False
        if not self._is_cabin_compartment(zone_name):
            return True
        own_unit = self._cabin_compartment_key(
            getattr(agent, "home_zone", None), agent,
        )
        return zone_name != own_unit

    def _surface_unit_blocked(
        self, agent: KorkinAgent, unit_name: str,
    ) -> bool:
        """Return True when confinement or crew duty exclusion blocks *unit_name*."""
        if (
            self._cabin_confinement_active(agent)
            and not self._cabin_fomite_scoped(agent, unit_name)
        ):
            return True
        return self._duty_excluded_zone_blocked(agent, unit_name)

    def _cabin_confinement_active(self, agent: KorkinAgent) -> bool:
        """Cabin-corridor confinement rules apply only in Cabin_Corridor zones."""
        if agent.agent_id not in self._quarantined_ids:
            return False
        return self.zone_types.get(agent.current_location) == "Cabin_Corridor"

    def _confinement_factor(self, agent: KorkinAgent) -> float:
        if self._cabin_confinement_active(agent):
            return self.confinement_isolation_factor
        return 1.0

    def _cabin_fomite_scoped(
        self,
        agent: KorkinAgent,
        unit_name: str,
    ) -> bool:
        """The confinement surface gate narrows to the pair's own cabin.

        A compartment unit holds exactly one stateroom's members, so a
        confined agent in scope touches only the fittings pool it actually
        shares — the route the confinement literature carries norovirus
        on (NORO-CABIN-01). Every other unit's pool — the corridor's,
        another cabin's — stays gated exactly as before.
        """
        return (
            self._cabin_confinement_active(agent)
            and self._is_cabin_compartment(unit_name)
        )

    def _fomite_rng(
        self,
        agent: KorkinAgent,
        unit_name: str,
    ) -> np.random.Generator:
        """Stream a unit's confined-scope fomite draws come from.

        Confined-in-cabin interactions are draws the pre-change code never
        made; running them on the dedicated spawned stream keeps the shared
        stream bit-identical on matched seeds.
        """
        if self._cabin_fomite_scoped(agent, unit_name):
            return self._cabin_fomite_rng
        return self.rng

    def _exercise_transit_split(
        self, agent: KorkinAgent, epoch: int,
    ) -> tuple[float, float, str | None]:
        """Split an exercise_transit epoch into ``(cabin_frac, transit_frac, corridor)``."""
        sched = self._event_schedule
        if sched is None:
            return 1.0, 0.0, None
        hour = int(self.clock.hour_of_day(epoch))
        if hasattr(sched, "exercise_transit_split"):
            cabin_f, transit_f, zone = sched.exercise_transit_split(agent, hour)
            return float(cabin_f), float(transit_f), zone
        if hasattr(sched, "transit_dwell_fraction"):
            cabin_f = min(max(float(sched.transit_dwell_fraction(agent, hour)), 0.0), 1.0)
            transit_f = 1.0 - cabin_f
            zone = getattr(agent, "home_zone", None) if transit_f > 0.0 else None
            return cabin_f, transit_f, zone
        return 1.0, 0.0, None

    def _epoch_dwell_fraction(self, agent: KorkinAgent, epoch: int) -> float:
        """Stateroom residence dwell fraction during an exercise_transit hour (ADV-075)."""
        cabin_frac, _transit_frac, _zone = self._exercise_transit_split(agent, epoch)
        return cabin_frac

    def _transit_egress_fraction(self, agent: KorkinAgent, epoch: int) -> float:
        """Deck-corridor egress dwell fraction during an exercise_transit hour (ADV-075)."""
        _cabin_frac, transit_frac, _zone = self._exercise_transit_split(agent, epoch)
        return transit_frac

    def _unit_dwell_weight(
        self,
        agent: KorkinAgent,
        unit_name: str,
        epoch: int,
        *,
        corridor_egress: bool = False,
    ) -> float:
        """Dwell weight for *agent* in *unit_name* conserving cabin + corridor == 1.0."""
        cabin_frac, transit_frac, transit_zone = self._exercise_transit_split(
            agent, epoch,
        )
        if transit_frac <= 0.0:
            return 1.0
        if corridor_egress:
            return transit_frac if unit_name == transit_zone else 1.0
        if self._is_cabin_compartment(unit_name) or unit_name == transit_zone:
            return cabin_frac
        return 1.0

    def _fomite_transit_corridor_active(
        self, agent: KorkinAgent, unit_name: str, epoch: int,
    ) -> bool:
        """True when *agent* is transiting the unsplit corridor *unit_name* this epoch."""
        if self._is_cabin_compartment(unit_name):
            return False
        _cab, transit_frac, transit_zone = self._exercise_transit_split(agent, epoch)
        return transit_frac > 0.0 and unit_name == transit_zone

    def _fomite_unit_blocked(
        self, agent: KorkinAgent, unit_name: str, epoch: int,
    ) -> bool:
        """Surface confinement/exclusion gate allowing 1/6 h corridor egress (ADV-075)."""
        if (
            self._cabin_confinement_active(agent)
            and not self._cabin_fomite_scoped(agent, unit_name)
            and not self._fomite_transit_corridor_active(agent, unit_name, epoch)
        ):
            return True
        return self._duty_excluded_zone_blocked(agent, unit_name)

    def _fomite_unit_presence(
        self, agent: KorkinAgent, unit_name: str, epoch: int,
    ) -> float:
        """Surface contact presence weight conserving 5/6 cabin + 1/6 corridor dwell."""
        cabin_frac, transit_frac, transit_zone = self._exercise_transit_split(
            agent, epoch,
        )
        if transit_frac > 0.0:
            if not self._is_cabin_compartment(unit_name) and unit_name == transit_zone:
                return transit_frac
            if self._is_cabin_compartment(unit_name):
                return self._cabin_presence_share(agent, epoch) * cabin_frac
        return self._cabin_presence_share(agent, epoch)

    def _corridor_egress_occupants(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        epoch: int,
        *,
        transiting_only: bool = False,
    ) -> dict[str, list[KorkinAgent]]:
        """Corridors hosting confined agents on sub-hour exercise_transit egress."""
        egress: dict[str, list[KorkinAgent]] = {}
        for zone_name, occupants in zone_occupants.items():
            if self.zone_types.get(zone_name) != "Cabin_Corridor":
                continue
            transiting = [
                a for a in occupants
                if self._fomite_transit_corridor_active(a, zone_name, epoch)
            ]
            if not transiting:
                continue
            if transiting_only:
                egress[zone_name] = transiting
                continue
            seen = {a.agent_id for a in transiting}
            corridor_occ = list(transiting)
            for agent in occupants:
                if agent.agent_id not in seen and not self._cabin_confinement_active(agent):
                    corridor_occ.append(agent)
                    seen.add(agent.agent_id)
            egress[zone_name] = corridor_occ
        return egress

    def confinement_emission_factor(self, agent: KorkinAgent) -> float:
        """Scale emission into shared pools for cabin-confined agents."""
        if self._cabin_confinement_active(agent):
            return self.confinement_isolation_factor
        return 1.0

    def _droplet_emission_fraction(self, profile: dict | None) -> float:
        """Single mass-conserving continuous airborne emission fraction (ADV-017).

        An ``emesis_conditioned`` arm emits zero continuous respiratory
        aerosol. Continuous arms read their profile's declared
        ``airborne_emission_fraction`` (clamped to [0, 1]), falling back to
        ``DROPLET_AEROSOL_FRACTION`` only when the profile omits the field.
        """
        prof = profile or {}
        if prof.get("airborne_emission_mode") == "emesis_conditioned":
            return 0.0
        declared = prof.get("airborne_emission_fraction")
        if declared is not None:
            return max(0.0, min(1.0, float(declared)))
        return DROPLET_AEROSOL_FRACTION

    def airborne_emission_budget(self, profile: dict | None) -> dict[str, float]:
        """Return mass-conserving partition of airborne emission fraction (ADV-017)."""
        total = self._droplet_emission_fraction(profile)
        if total <= 0.0:
            return {"total": 0.0, "near_field": 0.0, "far_field": 0.0, "settled": 0.0}
        if self._near_field_admits(profile):
            near_f = total * self.droplet_field_split.near_field_share
            far_f = total * self.droplet_field_split.far_field_share
            settled_f = total * self.droplet_field_split.settled_share
        else:
            near_f, far_f, settled_f = 0.0, total, 0.0
        return {
            "total": total,
            "near_field": near_f,
            "far_field": far_f,
            "settled": settled_f,
        }

    def bind_air_exchange_builder(
        self,
        builder: Callable[[float | None], dict[str, float]],
        *,
        initial_filter_efficiency: float | None = None,
    ) -> None:
        """Register a zone air-exchange map builder for runtime HVAC filter updates (ADV-151)."""
        self._air_exchange_builder = builder
        self._current_hvac_filter_efficiency = (
            None
            if initial_filter_efficiency is None
            else min(max(float(initial_filter_efficiency), 0.0), 1.0)
        )

    def set_hvac_filter_efficiency(
        self,
        filter_efficiency: float | None,
    ) -> None:
        """Update intra-room clean-air removal rates when HVAC filtration changes (ADV-151)."""
        if self._air_exchange_builder is None:
            return
        eff = (
            None
            if filter_efficiency is None
            else min(max(float(filter_efficiency), 0.0), 1.0)
        )
        if eff == self._current_hvac_filter_efficiency:
            return
        self.zone_air_exchange_per_hour = self._air_exchange_builder(eff)
        self._current_hvac_filter_efficiency = eff

    def set_epoch_airborne_deposits(
        self,
        pathogen_id: str,
        deposits: Mapping[str, float],
    ) -> None:
        """Record current-epoch continuous airborne deposits for ADV-169 decoupling.

        ``orchestrator_epoch._accumulate_pathogen_zone_mass`` adds current-epoch
        continuous emission to ``zone_pathogen_mass`` before ``execute_transmission``
        so the post-transmission CONTAM transport step moves both standing and
        newly emitted mass. Recording the current-epoch deposit here allows
        ``_pathway_hvac_airborne`` to expose strictly pre-epoch standing mass
        ``M_standing`` (integrated with ``continuous=False``, ``f(x)``) while
        ``_pathway_droplet`` integrates current-epoch emission ``E_zone`` with
        ``continuous=True``, ``g(x)``, eliminating multi-room AHU double-dosing.
        """
        self._epoch_airborne_deposits[pathogen_id] = {
            str(zone): float(mass)
            for zone, mass in deposits.items()
            if float(mass) > 0.0
        }

    def _unit_air_exchange_rate(self, unit_name: str) -> float:
        """First-order air-removal rate (changes/hour) for an air unit (ADV-017).

        Combines declared AHU rate (or sanitary exhaust for staterooms) with
        additive outdoor-air exchange on ``balcony_partial`` corridors so
        ventilation enters the room-air ODE once without multiplicative
        0.5 stacking.
        """
        zone_name = self.compartment_parent(unit_name)
        rate = float(
            self.zone_air_exchange_per_hour.get(
                zone_name, self.room_air_removal.default_ach_per_hour,
            )
        )
        if self._is_cabin_compartment(unit_name):
            exhaust = SANITARY_EXHAUST_M3H_PER_WC / max(
                self._air_unit_volume(unit_name), 1.0,
            )
            rate = max(rate, exhaust)
        if self.zone_ventilation.get(zone_name, "") == "balcony_partial":
            rate += self.room_air_removal.balcony_outdoor_air_exchange_per_hour
        return rate

    def _room_air_residence_factor(
        self, unit_name: str, *, continuous: bool = True,
    ) -> float:
        """Exact epoch-mean ODE residence factor (ADV-017).

        For continuous respiratory emission (``continuous=True``), integrates
        ``dC/dt = E/V - lambda*C`` over ``[0, dt]`` from ``C(0)=0``:
        ``g(x) = (x - (1 - e^-x)) / x^2`` (limit 0.5 as x -> 0).
        For instantaneous pulses (flush aerosol, standing HVAC mass,
        ``continuous=False``), integrates ``e^(-lambda*t)``:
        ``f(x) = (1 - e^-x) / x`` (limit 1.0 as x -> 0).
        """
        x = (
            self._unit_air_exchange_rate(unit_name)
            * self.clock.hours_per_epoch
        )
        if continuous:
            if x <= 0.0:
                return 0.5
            if x < 1e-4:
                return 0.5 - x / 6.0 + (x * x) / 24.0  # clock-exempt: 4! Taylor coefficient
            return (x + math.expm1(-x)) / (x * x)
        if x <= 0.0:
            return 1.0
        return -math.expm1(-x) / x

    def _awake_epochs_per_day(self, agent: KorkinAgent) -> float:
        """Non-Sleep tokens in the agent's day schedule."""
        schedule = getattr(agent, "schedule", None) or []
        awake = sum(
            1 for token in schedule
            if str(token).split(":", 1)[0] != "Sleep"
        )
        # A schedule with no readable tokens still owns a waking day; 15 h
        # is the waking day behind a declared 8 h night.
        return float(awake) if awake else 15.0

    def _cabin_presence_share(self, agent: KorkinAgent, epoch: int) -> float:
        """Share of the epoch a cabin occupant breathes its cabin air.

        Only a confined agent carries the share — a free agent's location
        is resolved each epoch already. Asleep tokens keep presence at 1.0
        (nobody leaves the cabin mid-sleep); awake tokens lose the declared
        ``confined_absence_hours_per_day`` spread evenly across the day's
        awake epochs — the DP confinement record's deck rotations and
        balcony air, a composite ~1 h/day (Grade C declared axis).
        """
        if not self._cabin_confinement_active(agent):
            return 1.0
        if self._scheduled_activity(agent, epoch).split(":", 1)[0] == "Sleep":
            return 1.0
        awake = self._awake_epochs_per_day(agent)
        return max(
            0.0,
            1.0 - self.cabin_cooccupancy.confined_absence_hours_per_day
            / max(awake, 1.0),
        )

    def _cabin_pair_copresence(
        self,
        shedder: KorkinAgent,
        target: KorkinAgent,
        epoch: int,
    ) -> float:
        """Co-presence share of a cabin-mate pair this epoch."""
        return (
            self._cabin_presence_share(shedder, epoch)
            * self._cabin_presence_share(target, epoch)
        )

    def _cabin_pair_asleep(
        self,
        shedder: KorkinAgent,
        target: KorkinAgent,
        epoch: int,
    ) -> bool:
        """Both mates on a Sleep token this epoch."""
        return (
            self._scheduled_activity(shedder, epoch).split(":", 1)[0]
            == "Sleep"
            and self._scheduled_activity(target, epoch).split(":", 1)[0]
            == "Sleep"
        )

    def _cabin_mate_near_weight(
        self,
        shedder: KorkinAgent,
        target: KorkinAgent,
        epoch: int,
    ) -> float:
        """Breathing-zone weight for a cabin-mate pair (CABIN-OCC-01).

        Sole-active ``time_partitioned`` scales
        the ring by the pair's co-presence share and the state share of
        that presence — asleep pairs meet the plume at
        ``sleep_plume_share``, awake pairs at ``awake_plume_share``. The
        partition subsumes the partner draw for the pair: a cabin mate
        drawn into the proximity set does not lift the weight above it.
        """
        share = (
            self.cabin_cooccupancy.sleep_plume_share
            if self._cabin_pair_asleep(shedder, target, epoch)
            else self.cabin_cooccupancy.awake_plume_share
        )
        return self._cabin_pair_copresence(shedder, target, epoch) * share

    def _cabin_mate_droplet_addback(
        self,
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        volume: float,
        vent_factor: float,
        target_factor: float,
        emission_fraction: float,
        epoch: int,
        residence_factor: float,
        target_dwell_frac: float = 1.0,
        *,
        source_doses: dict[int, float] | None = None,
    ) -> float:
        """Restore withheld emission for cabin mates sharing the cabin.

        Under CABIN-OCC-01 the restored share is scaled by the pair's
        co-presence, under ROOM-AIR-01 by the room's air-exchange residence
        factor, and under ADV-075 by both hosts' stateroom dwell fractions so
        near-field, far-field, and addback scale identically across
        ``exercise_transit``.
        """
        addback = 0.0
        for shedder, shedding in shedders:
            if shedder.agent_id not in target.cabin_mate_ids:
                continue
            pair_dwell = (
                self._epoch_dwell_fraction(shedder, epoch) * target_dwell_frac
            )
            unattenuated = (
                shedding * emission_fraction
                / max(volume, 1.0)
                * self.inhaled_air_volume_m3_per_epoch
                * self.droplet_scalar
                * vent_factor
                * residence_factor
                * self._cabin_pair_copresence(shedder, target, epoch)
                * pair_dwell
            )
            pair_addback = unattenuated * (
                1.0
                - self.confinement_emission_factor(shedder)
                * target_factor
            )
            addback += pair_addback
            if source_doses is not None and pair_addback > 0.0:
                sid = int(shedder.agent_id)
                source_doses[sid] = source_doses.get(sid, 0.0) + pair_addback
        return addback

    def _near_field_unit(
        self,
        zone_name: str,
        target: KorkinAgent,
        shedder: KorkinAgent,
        epoch: int,
        proximity_ids: frozenset[int] | None = None,
    ) -> float | None:
        """Return the near-field weight for a co-located shedding partner.

        The declared rings, strongest first: cabin mate in a Cabin_Corridor
        (1.0), same meal table (1.0), adjacent table (rho), and under
        AERO-SPLIT-01 a shedder drawn into the target's partner-bounded
        proximity set this epoch (1.0) — a sampled partner stands in the
        breathing zone whatever the venue's fixed rings say. Without a
        proximity set the weights are exactly the pre-partition rings.
        """
        near = self.near_field_air
        if shedder.agent_id == target.agent_id:
            return None
        weight: float | None
        mate_pair = shedder.agent_id in target.cabin_mate_ids
        if mate_pair:
            if self.zone_types.get(zone_name) != "Cabin_Corridor":
                weight = None
            else:
                weight = self._cabin_mate_near_weight(shedder, target, epoch)
        else:
            table = self._table_party(zone_name, target, epoch)
            if (
                table is None
                or self._table_party(zone_name, shedder, epoch) is None
            ):
                weight = None
            elif shedder.agent_id in table[0]:
                weight = 1.0
            elif self._adjacent_table(target, shedder, epoch):
                weight = near.neighbour_table_ratio
            else:
                weight = None
        if (
            proximity_ids is not None
            and shedder.agent_id in proximity_ids
            and not mate_pair
        ):
            weight = 1.0
        return weight

    def _table_party(
        self,
        zone_name: str,
        target: KorkinAgent,
        epoch: int,
    ) -> tuple[frozenset[int], int] | None:
        """Return a target's fixed or per-meal table in this venue."""
        if (
            zone_name == target.dining_zone
            and target.dining_party_ids
        ):
            return target.dining_party_ids, target.dining_table_index
        dealt = self._meal_tables.get((zone_name, epoch), {})
        entry = dealt.get(target.agent_id)
        if entry is None:
            return None
        table_index, party_ids = entry
        return party_ids, table_index

    def _deal_meal_tables(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        epoch: int,
    ) -> None:
        """Deal buffet and crew-mess diners into random per-meal tables.

        Crew-mess diners are dealt within department (work zone): crew eat
        with the team they work with (Pung et al. 2022, Nat Commun, DOI
        10.1038/s41467-022-29522-y — crew contacts cluster by department,
        10 unique close contacts/day IQR 6–18 vs 20 for passengers; Grade B:
        measured under COVID-era work bubbles). Buffet diners are dealt across
        the sitting (Read 2008: casual contacts random-mixing-like). No
        numeric constant; the venue far-field pool is unchanged.
        """
        if (
            self._dining_service_type(zone_name)
            not in PER_MEAL_TABLE_DINING_SERVICE_TYPES
        ):
            return None
        diners = [
            agent for agent in occupants
            if self._scheduled_activity(agent, epoch).split(":", 1)[0]
            not in {"Work", "Sleep"}
            and not self._on_service_duty(agent, zone_name, epoch)
        ]
        ordered = seated_diners_in_booking_order(diners)
        by_id = {agent.agent_id: agent for agent in diners}
        groups: list[list[KorkinAgent]] = []
        seen: set[int] = set()
        for agent in ordered:
            if agent.agent_id in seen:
                continue
            group = [
                by_id[member_id]
                for member_id in (agent.agent_id, *sorted(agent.cabin_mate_ids))
                if member_id in by_id and member_id not in seen
            ]
            seen.update(member.agent_id for member in group)
            groups.append(group)
        groups = self._ordered_meal_groups(zone_name, groups)
        dealt: dict[int, tuple[int, frozenset[int]]] = {}
        tables: list[list[KorkinAgent]] = []
        table: list[KorkinAgent] = []
        for group in groups:
            if table and len(table) + len(group) > DEFAULT_DINING_TABLE_SIZE:
                tables.append(table)
                table = []
            table.extend(group)
        if table:
            tables.append(table)
        for table_index, table in enumerate(tables):
            table_ids = frozenset(agent.agent_id for agent in table)
            for agent in table:
                dealt[agent.agent_id] = (
                    table_index,
                    table_ids - {agent.agent_id},
                )
        self._meal_tables[(zone_name, epoch)] = dealt
        cutoff = epoch - 1
        self._meal_tables = {
            key: value for key, value in self._meal_tables.items()
            if key[1] >= cutoff
        }

    def _ordered_meal_groups(
        self,
        zone_name: str,
        groups: list[list[KorkinAgent]],
    ) -> list[list[KorkinAgent]]:
        """Order booking groups for the venue's declared seating structure."""
        service_type = self._dining_service_type(zone_name)
        if service_type not in DEPARTMENT_TABLE_DINING_SERVICE_TYPES:
            self.rng.shuffle(groups)
            return groups
        by_department: dict[str, list[list[KorkinAgent]]] = {}
        for group in groups:
            department = group[0].work_zone
            by_department.setdefault(department, []).append(group)
        departments = sorted(by_department)
        self.rng.shuffle(departments)
        ordered: list[list[KorkinAgent]] = []
        for department in departments:
            department_groups = by_department[department]
            self.rng.shuffle(department_groups)
            ordered.extend(department_groups)
        return ordered

    def _adjacent_table(
        self,
        target: KorkinAgent,
        shedder: KorkinAgent,
        epoch: int,
    ) -> bool:
        """Whether the two are seated at neighbouring tables in one sitting.

        Declared topology, not a distance kernel: tables are dealt in
        consecutive slices of a sitting, so consecutive indices are the pair the
        dining record calls adjacent, and no third ring exists.
        """
        target_table = self._table_party(target.current_location, target, epoch)
        shedder_table = self._table_party(shedder.current_location, shedder, epoch)
        if target_table is None or shedder_table is None:
            return False
        index = target_table[1]
        other = shedder_table[1]
        return (
            index >= 0
            and other >= 0
            and abs(index - other) == 1
            and shedder.current_location == target.current_location
        )

    def _near_field_admits(self, profile: dict | None) -> bool:
        """Whether this pathogen's continuous emission may take a near field.

        The near field concentrates *continuous respiratory* emission, and an
        ``emesis_conditioned`` arm has none: the record supports norovirus in
        air only from a vomiting episode (tranche 36 §5), so enhancing that
        arm's continuous droplet term would amplify a route the literature does
        not license at any magnitude. Such an arm now has no continuous far
        field either — ``_droplet_emission_fraction`` gives it a zero emission
        share — so this gate is the second of two independent refusals rather
        than the only one. Its emesis-aerosol near field is a separate item.
        """
        return (profile or {}).get(
            "airborne_emission_mode",
        ) != "emesis_conditioned"

    def _near_field_flushed_volume(self, zone_name: str) -> float:
        """Epoch-flushed near-field volume (m^3), adding Q_wind on weather decks (ADV-052)."""
        near = self.near_field_air
        flushed_m3 = float(self.near_field_flushed_volume_m3_per_epoch)
        parent = self.compartment_parent(zone_name)
        zone_exposure = getattr(self, "zone_exposure", None) or {}
        zone_wind = getattr(self, "zone_wind_speed_m_s", None) or {}
        is_weather = (
            zone_exposure.get(parent) == "weather"
            or parent in zone_wind
        )
        if is_weather:
            wind_m_s = float(
                zone_wind.get(
                    parent, DEFAULT_WEATHER_DECK_WIND_SPEED_M_S,
                )
            )
            if wind_m_s > 0.0:
                clock = getattr(self, "clock", None)
                if clock is not None:
                    hours_per_epoch = float(clock.hours_per_epoch)
                elif near.interzonal_airflow_m3_per_hour > 0.0:
                    hours_per_epoch = flushed_m3 / float(near.interzonal_airflow_m3_per_hour)
                else:
                    hours_per_epoch = 0.0
                flushed_m3 += (
                    wind_m_s * NEAR_FIELD_CROSS_SECTION_M2 * 3600.0 * hours_per_epoch
                )
        return flushed_m3

    def _near_field_pair_emission(
        self,
        shedder: KorkinAgent,
        emitted: float,
        target: KorkinAgent,
        target_factor: float,
        corridor_egress: bool,
    ) -> tuple[float, float]:
        """Restore unattenuated cabinmate emission and factor for a near-field pair."""
        if corridor_egress or shedder.agent_id not in target.cabin_mate_ids:
            return emitted, target_factor
        shedder_factor = self.confinement_emission_factor(shedder)
        if shedder_factor > 0.0:
            emitted /= shedder_factor
        return emitted, 1.0

    @staticmethod
    def _near_field_gain(
        flushed_vol: float,
        volume: float,
        near_share: float | None,
    ) -> float:
        """Concentration gain factor for pre-partition or split near-field plumes."""
        if near_share is None:
            return 1.0 / max(flushed_vol, 1.0) - 1.0 / max(volume, 1.0)
        return near_share / max(flushed_vol, 1.0)

    def _near_field_droplet_dose(
        self,
        zone_name: str,
        target: KorkinAgent,
        emitted_shedders: list[tuple[KorkinAgent, float]],
        volume: float,
        target_factor: float,
        emission_fraction: float,
        epoch: int,
        *,
        proximity_ids: frozenset[int] | None = None,
        near_share: float | None = None,
        corridor_egress: bool = False,
        source_doses: dict[int, float] | None = None,
    ) -> float:
        """AERO-NEAR-02 two-box excess, or the AERO-SPLIT-01 plume share.

        Pre-partition form (``near_share`` None): the difference-of-
        concentrations excess of the near-field concentration over the far
        field's, added on top of a pool that already carries the whole
        continuous share. Partition form: the near share of each shedder's
        spray delivered at plume concentration — the pool then carries only
        the far share, so the near field is a partition of mass, not an
        excess on top of it.
        """
        if not self.near_field_air.active:
            return 0.0
        gain = self._near_field_gain(
            self._near_field_flushed_volume(zone_name), volume, near_share,
        )
        if gain <= 0.0:
            return 0.0
        scale = emission_fraction * gain * self.inhaled_air_volume_m3_per_epoch * self.droplet_scalar
        dose = 0.0
        for shedder, emitted in emitted_shedders:
            weight = self._near_field_unit(
                zone_name, target, shedder, epoch, proximity_ids,
            )
            if weight is None or weight <= 0.0:
                continue
            pair_emitted, pair_factor = self._near_field_pair_emission(
                shedder, emitted, target, target_factor, corridor_egress,
            )
            pair_dose = weight * pair_emitted * scale * pair_factor
            dose += pair_dose
            if source_doses is not None and pair_dose > 0.0:
                sid = int(shedder.agent_id)
                source_doses[sid] = source_doses.get(sid, 0.0) + pair_dose
        return dose

    def _proximity_contact_draw(
        self,
        agent: KorkinAgent,
        unit_name: str,
        zone_name: str,
        epoch: int,
    ) -> int:
        """Breathing-zone partner count draw for near-field droplet sampling."""
        if self.activity_contacts is not None:
            return self._activity_contact_draw(
                agent, unit_name, zone_name, False, epoch,
            )
        mean = self.clock.amount_per_epoch(POLYMOD_CONTACTS_PER_DAY)
        mean *= float(self.voyage_contact_multiplier)
        return max(0, int(self.rng.poisson(mean)))

    def _dining_server_proximity(
        self,
        occupants: list[KorkinAgent],
        shedders: list[tuple[KorkinAgent, float]],
        unit_name: str,
        zone_name: str,
        epoch: int,
    ) -> tuple[dict[int, frozenset[int]], frozenset[int]]:
        """Reciprocal server->diner breathing-zone shedders in seated dining (ADV-016)."""
        if (
            self.dining_party_contact_share <= 0.0
            or self.zone_types.get(zone_name) != "Dining"
        ):
            return {}, frozenset()
        seated_ids, staff = self._partition_seated_dining(
            occupants, zone_name, epoch,
        )
        if not seated_ids or not staff:
            return {}, frozenset()
        staff_ids = frozenset(a.agent_id for a in staff)
        shedder_ids = {s.agent_id for s, _ in shedders}
        by_diner: dict[int, set[int]] = {}
        n_occ = max(len(occupants), 1)
        for server in sorted(staff, key=lambda a: a.agent_id):
            if server.agent_id not in shedder_ids:
                continue
            k = self._proximity_contact_draw(server, unit_name, zone_name, epoch)
            others = [(a, 1.0) for a in occupants if a.agent_id != server.agent_id]
            chosen, _ = self._sample_contact_partners(
                others, n_occ, k, self._pool_class_counts(occupants, server),
            )
            for partner, _ in chosen:
                if partner.agent_id in seated_ids:
                    by_diner.setdefault(partner.agent_id, set()).add(
                        server.agent_id,
                    )
        return (
            {did: frozenset(sids) for did, sids in by_diner.items()},
            staff_ids,
        )

    def _proximity_shedder_ids(
        self,
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        n_occupants: int,
        unit_name: str,
        zone_name: str,
        epoch: int,
        *,
        occupants: tuple[KorkinAgent, ...] = (),
        present_ids: frozenset[int] = frozenset(),
        server_proximity_by_diner: dict[int, frozenset[int]] | None = None,
        dining_staff_ids: frozenset[int] = frozenset(),
    ) -> frozenset[int]:
        """The shedders sharing the target's breathing zone this epoch.

        AERO-SPLIT-01's partner bound is the contact draw the direct-contact
        path already samples: the CONTACT-ARCH-01 partner count is a >=3-word
        conversation or touch (Pung 2022), i.e. inside the breathing zone the
        near field represents. Honours seated dining-party clustering,
        class-directed contact weighting, and reciprocal dining-server edges
        (ADV-016/ADV-038) while keeping the RNG stream independent of direct
        contact.
        """
        partner_draw = self._proximity_contact_draw(
            target, unit_name, zone_name, epoch,
        )
        occ_list = list(occupants)
        seated = (
            self._seated_partner_sample(
                target, shedders, occ_list, present_ids,
                partner_draw, zone_name, epoch,
                exclude_floor_ids=dining_staff_ids,
            )
            if occ_list
            else None
        )
        if seated is not None:
            partners, _drawn = seated
            ids = {shedder.agent_id for shedder, _sv in partners}
            if server_proximity_by_diner:
                ids.update(server_proximity_by_diner.get(target.agent_id, ()))
            return frozenset(ids)
        class_counts = (
            self._pool_class_counts(occ_list, target) if occ_list else None
        )
        partners, _drawn = self._sample_contact_partners(
            shedders, n_occupants, partner_draw, class_counts,
        )
        return frozenset(
            shedder.agent_id for shedder, _sv in partners
        )

    def _cabin_pair_contact_factor(
        self,
        shedder: KorkinAgent,
        target: KorkinAgent,
        epoch: int,
        *,
        hallway: bool = False,
    ) -> float:
        """Scale direct-contact dose for cabin-corridor confinement pairs."""
        if self.zone_types.get(target.current_location) != "Cabin_Corridor":
            return 1.0
        if shedder.agent_id in target.cabin_mate_ids:
            if hallway:
                return (
                    self._transit_egress_fraction(shedder, epoch)
                    * self._transit_egress_fraction(target, epoch)
                )
            # Awake co-presence contacts at the full share; both asleep
            # the declared asleep share — zero shipped, hand-mediated
            # transfer needs a waking contact (CABIN-OCC-01 / ADV-075).
            share = (
                self.cabin_cooccupancy.asleep_contact_share
                if self._cabin_pair_asleep(shedder, target, epoch)
                else 1.0
            )
            pair_dwell = (
                self._epoch_dwell_fraction(shedder, epoch)
                * self._epoch_dwell_fraction(target, epoch)
            )
            return (
                self._cabin_pair_copresence(shedder, target, epoch)
                * share
                * pair_dwell
            )
        confined_target = self._cabin_confinement_active(target)
        confined_shedder = self._cabin_confinement_active(shedder)
        if not confined_target and not confined_shedder:
            return 1.0
        out_s = (
            1.0
            if not confined_shedder
            else self._transit_egress_fraction(shedder, epoch)
        )
        out_t = (
            1.0
            if not confined_target
            else self._transit_egress_fraction(target, epoch)
        )
        corridor_overlap = out_s * out_t
        return (
            corridor_overlap
            + (1.0 - corridor_overlap) * NON_MATE_CONFINEMENT_CONTACT_FACTOR
        )

    def initialize_zones(self, zone_names: list[str]) -> None:
        """Set up pools for all zones."""
        for z in zone_names:
            self.surface_pools.setdefault(z, 0.0)
            self.aerosol_pools.setdefault(z, 0.0)
            self._prev_zone_occupants.setdefault(z, set())
            self._prev_zone_shedders.setdefault(z, [])
            self._routine_cleaning_accumulators.setdefault(z, 0.0)
            self._routine_cleaning_event_counts.setdefault(z, 0)
            self._outbreak_cleaning_accumulators.setdefault(z, 0.0)
            self._outbreak_cleaning_event_counts.setdefault(z, 0)
        # Identify Dining-type zones for food contamination
        dining_zones = [
            z for z in zone_names
            if self.zone_types.get(z, "") == "Dining"
        ]
        for pid, profile in self.pathogen_profiles.items():
            self._initialize_pathogen_zone_pools(pid, zone_names)
            self._initialize_food_pools(pid, profile, dining_zones)
            self._initialize_environmental_load(pid, profile, zone_names)

    def _initialize_pathogen_zone_pools(
        self, pid: str, zone_names: list[str],
    ) -> None:
        """Zero one pathogen's surface, cleanable-surface and aerosol pools."""
        self.surface_pools_by_pathogen.setdefault(pid, {})
        self.surface_pools_cleanable_by_pathogen.setdefault(pid, {})
        self.aerosol_pools_by_pathogen.setdefault(pid, {})
        self._prev_zone_shedders_by_pathogen.setdefault(pid, {})
        for z in zone_names:
            self.surface_pools_by_pathogen[pid].setdefault(z, 0.0)
            self.surface_pools_cleanable_by_pathogen[pid].setdefault(z, 0.0)
            self.aerosol_pools_by_pathogen[pid].setdefault(z, 0.0)
            self._prev_zone_shedders_by_pathogen[pid].setdefault(z, [])

    def _initialize_food_pools(
        self, pid: str, profile: dict, dining_zones: list[str],
    ) -> None:
        """Food contamination pools for Dining zones (profile-gated)."""
        fc = profile.get("food_contamination", {})
        if not fc.get("enabled", False):
            return
        food_zones = fc.get("food_zones", dining_zones)
        self.food_pools.setdefault(pid, {})
        for fz in food_zones:
            self.food_pools[pid].setdefault(fz, 0.0)

    def _initialize_environmental_load(
        self, pid: str, profile: dict, zone_names: list[str],
    ) -> None:
        """Baseline environmental load and source-zone seeding (profile-gated)."""
        ec = profile.get("environmental_contamination", {})
        if not ec.get("enabled", False):
            return
        baseline = float(ec.get("baseline_environmental_load", 0.0))
        self.environmental_load[pid] = baseline
        source_zones = self._env_source_zone_patterns(pid, ec.get("source_zones"))
        if not source_zones:
            return
        self.env_contamination.setdefault(pid, {})
        for z in zone_names:
            if self._zone_matches(z, source_zones):
                self.env_contamination[pid].setdefault(z, baseline)

    def execute_transmission(
        self,
        epoch: int,
        agents: list[KorkinAgent],
        zone_pathogen_mass: dict[str, float],
        hvac_downstream_zones: dict[str, list[str]] | None = None,
        multi_pathogen_mass: dict[str, dict[str, float]] | None = None,
        quarantined_ids: set[int] | None = None,
        excluded_crew_ids: set[int] | None = None,
    ) -> tuple[ContactTracingMatrix, list[TransmissionEvent]]:
        """Run all four transmission pathways for one epoch.

        Parameters
        ----------
        epoch : int
            Current epoch number.
        agents : list[KorkinAgent]
            All agents (locations already updated for this epoch).
        zone_pathogen_mass : dict
            Current aggregate airborne pathogen mass per zone.
        hvac_downstream_zones : dict, optional
            Map of zone → list of downstream zones receiving its air.
        multi_pathogen_mass : dict, optional
            Per-pathogen mass pools: {pathogen_id: {zone: mass}}.
        quarantined_ids : set[int], optional
            Agents confined to quarters; receive reduced direct contact / droplet
            and, in cabin-corridor platforms, fomite access scoped to their
            own stateroom's pool (``transmission.cabin_confined_fomite``;
            retired ``off`` fails closed).

        Returns
        -------
        (ContactTracingMatrix, list[TransmissionEvent])
            The tracing matrix and list of actual infections.
        """
        matrix = ContactTracingMatrix(epoch=epoch)
        events: list[TransmissionEvent] = []
        self._quarantined_ids = set(quarantined_ids or ())
        self._excluded_crew_ids = set(excluded_crew_ids or ())
        self._agents_by_id = {a.agent_id: a for a in agents}
        self._challenge_secretor_penetrance.clear()
        self.apply_within_host_mutations(agents)
        self.apply_recombination(agents)
        self._age_aerosol_pools()

        # Build zone occupancy maps
        zone_occupants = self._epoch_zone_occupants(agents, epoch)
        self._tally_zone_occupancy_person_time(epoch, agents)

        # Emitters deposit their epoch output into the zone pools first, so
        # the growth pass and exposure read the same level the scalar arm
        # would have carried. The write is deterministic — zero RNG draws —
        # which is what keeps an unarmed run bit-identical.
        self._deposit_hazard_sources(epoch)

        # Per-agent accumulated dose across all pathways (aggregate)
        agent_doses: dict[int, float] = {}
        # Track per-agent per-pathway dose breakdown for attribution
        agent_pathway_doses: dict[int, dict[str, float]] = {}
        # Per-agent per-pathogen dose accumulator
        agent_pathogen_doses: dict[int, dict[str, float]] = {}
        # Per-agent cooperative carrier-class doses (dry/wet split of the
        # droplet lump); populated only while a cooperative_packet profile
        # is armed
        agent_coop_doses: dict[int, dict[str, float]] = {}
        # Strain-resolved shadow of the same doses (empty when flag is off);
        # the pooled doses are kept so the shadow can be checked against the
        # dose that actually drove the draw
        self._strain_doses = {}
        self._last_pathogen_doses = agent_pathogen_doses
        self._last_pathogen_route_doses = {}
        self._cs_supply_doses = {}
        self._passive_caregiver_doses = {}
        self._passive_caregiver_unattributed = {}
        self._passive_hand_mouth_doses = {}

        # Determine which pathogens are active this epoch
        active_pathogens = list(self.pathogen_profiles.keys()) if self.pathogen_profiles else ["_default"]

        self._tally_room_air_witness_occupancy(zone_occupants, active_pathogens)

        self._epoch_shedding_cache = {}
        try:
            for pathogen_id in active_pathogens:
                self._execute_pathogen_pathways(
                    epoch, agents, zone_occupants, zone_pathogen_mass,
                    hvac_downstream_zones, multi_pathogen_mass,
                    pathogen_id, agent_doses, agent_pathway_doses, agent_pathogen_doses,
                    matrix, events,
                    agent_coop_doses=agent_coop_doses,
                )
        finally:
            self._epoch_shedding_cache = None

        self._tally_room_air_witness_dose(zone_occupants, agent_pathway_doses)

        # ── Apply combined dose-response per pathogen ───────────────
        for agent in agents:
            if agent.has_departed(epoch):
                # A host who left the ship cannot acquire aboard; dropping it
                # from the loop entirely keeps a zero-dose challenge from
                # quietly becoming a reachable defect later.
                continue
            for pathogen_id in active_pathogens:
                self._resolve_pathogen_challenge(
                    epoch, agent, pathogen_id,
                    agent_pathogen_doses, agent_pathway_doses,
                    matrix, events,
                    agent_coop_doses=agent_coop_doses,
                )

        # ── Per-zone contact summary (occupancy map used for doses) ──
        matrix.zone_contact_summary = self._build_zone_contact_summary(
            zone_occupants, matrix, active_pathogens,
        )

        # ── Update persistent state for next epoch ───────────────────
        self._update_surface_pools(zone_occupants)
        self._update_prev_occupancy(zone_occupants)
        self.collect_extinct_strains(agents)

        return matrix, events

    def _tally_room_air_witness_occupancy(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        active_pathogens: list[str],
    ) -> None:
        """Add this epoch's susceptible person-hours in the changed zones.

        A host counts once per epoch when any active pathogen can still
        challenge it, read before this epoch's challenges resolve. Pure
        bookkeeping with zero RNG draws.
        """
        if not self.room_air_changed_zones:
            return
        hosts: set[int] = set()
        for location, occupants in zone_occupants.items():
            if self.compartment_parent(location) not in self.room_air_changed_zones:
                continue
            for pathogen_id in active_pathogens:
                hosts.update(
                    agent.agent_id
                    for agent in self._get_susceptible(occupants, pathogen_id)
                )
        self._room_air_witness_person_hours += (
            len(hosts) * self.clock.hours_per_epoch
        )

    def _tally_zone_occupancy_person_time(
        self,
        epoch: int,
        agents: list[KorkinAgent],
    ) -> None:
        """Accumulate observational passenger vs. crew person-hours by zone group (zero RNG)."""
        accumulate_epoch_zone_occupancy(
            self.zone_occupancy_person_time_telemetry,
            epoch=epoch,
            hours_per_epoch=self.clock.hours_per_epoch,
            agents=agents,
            caregiver_absorbed_ids=self._cg_absorbed_ids,
            resolve_hub=self._spatial_hub_label,
            resolve_zone_type=lambda z: self.zone_types.get(z, ""),
        )

    def _tally_room_air_witness_dose(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """Add this epoch's airborne-pathway dose, hull-wide and in changed zones.

        Read from the per-host pathway doses after every pathway has run
        and its route-efficiency and NPI factors are applied, summed over
        the active pathogens. The changed-zone part is every airborne-pathway dose to a
        host located in a changed zone, near-field dose included. It is an
        unbounded proxy for the room-pool share: no bound on the design's Q
        is established. Zero RNG draws.
        """
        if not self.room_air_changed_zones:
            return
        in_changed = {
            agent.agent_id
            for location, occupants in zone_occupants.items()
            if self.compartment_parent(location) in self.room_air_changed_zones
            for agent in occupants
        }
        for agent_id, pathway_doses in agent_pathway_doses.items():
            # A named pathogen's keys are ``<pathway>:<pathogen_id>``.
            airborne = 0.0
            for key, dose in pathway_doses.items():
                pathway = pathway_family_from_key(key)
                if pathway in ROOM_AIR_WITNESS_AIRBORNE_PATHWAYS:
                    airborne += dose
                elif pathway in ROOM_AIR_WITNESS_CAREGIVER_PATHWAYS:
                    self._room_air_witness_caregiver_dose += dose
            self._room_air_witness_airborne_dose += airborne
            if agent_id in in_changed:
                self._room_air_witness_airborne_dose_changed += airborne

    def room_air_witness(self) -> dict[str, float]:
        """Whole-hull running totals of the room-air encounter witness."""
        total = self._room_air_witness_airborne_dose
        changed = self._room_air_witness_airborne_dose_changed
        return {
            "changed_zone_count": len(self.room_air_changed_zones),
            "susceptible_person_hours_changed_zones": (
                self._room_air_witness_person_hours
            ),
            "airborne_dose_all_zones": total,
            "airborne_dose_changed_zones": changed,
            # Unbounded proxy for the design's Q (not a bound on it); 0.0
            # when no airborne dose was delivered anywhere. The
            # caregiver-channel total below is dose the proxy leaves out.
            "airborne_dose_share_changed_zones_proxy": (
                changed / total if total > 0.0 else 0.0
            ),
            "caregiver_channel_dose_all_zones": (
                self._room_air_witness_caregiver_dose
            ),
        }

    def _epoch_zone_occupants(
        self,
        agents: list[KorkinAgent],
        epoch: int,
    ) -> dict[str, list[KorkinAgent]]:
        """Zone → agents aboard this epoch; deals Dining meal tables."""
        zone_occupants: dict[str, list[KorkinAgent]] = {}
        for agent in agents:
            loc = agent.current_location
            if loc in (
                "Isolated_In_Quarters",
                "Ashore",
                "Departed",
                "Not_Yet_Boarded",
            ):
                continue
            if getattr(agent, "ashore", False) or agent.has_departed(epoch):
                continue
            if agent.agent_id in self._cg_absorbed_ids:
                # CAREGIVER-V1 reallocate arm: the tending caregiver's
                # hours are in the host's cabin, so the venue pools are
                # what they left — their dose arrives through the
                # caregiver channel instead.
                continue
            zone_occupants.setdefault(loc, []).append(agent)
        for zone_name, occupants in zone_occupants.items():
            if self.zone_types.get(zone_name) == "Dining":
                self._deal_meal_tables(zone_name, occupants, epoch)
        return zone_occupants

    def _resolve_pathogen_challenge(
        self,
        epoch: int,
        agent: KorkinAgent,
        pathogen_id: str,
        agent_pathogen_doses: dict[int, dict[str, float]],
        agent_pathway_doses: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        agent_coop_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """Dose-response draw for one agent against one pathogen this epoch.

        Books the effective dose into the agent's cumulative and per-route
        exposure ledgers, then draws infection; on establishment the ledgers
        are cleared and the event is recorded on ``matrix`` and ``events``.
        """
        resident = agent.is_infected_with(pathogen_id)
        if resident and not self._superinfection_open(pathogen_id):
            return
        p_dose = agent_pathogen_doses.get(agent.agent_id, {}).get(pathogen_id, 0.0)
        if p_dose <= 0:
            return
        protection = self._challenge_protection(agent, pathogen_id, epoch)
        if protection >= 1.0:
            return

        effective_dose = (
            p_dose
            * (1.0 - protection)
            * self._dose_adjustment_challenge_scale(pathogen_id)
        )
        if resident:
            effective_dose *= self._superinfection_susceptibility(pathogen_id)
        if effective_dose <= 0.0:
            return
        model = self._dose_response_model(pathogen_id)

        cumulative_dose = (
            agent.cumulative_exposure.get(pathogen_id, 0.0)
            + effective_dose
        )
        route_doses = self._effective_route_doses(
            agent.agent_id,
            pathogen_id,
            effective_dose,
        )
        agent.cumulative_exposure[pathogen_id] = cumulative_dose
        route_ledger = agent.cumulative_exposure_by_route.setdefault(
            pathogen_id, {},
        )
        for route, route_dose in route_doses.items():
            route_ledger[route] = route_ledger.get(route, 0.0) + route_dose
        current_supply_dose = self._effective_supply_dose(
            agent.agent_id, pathogen_id, effective_dose,
        )
        agent.cumulative_supply_exposure[pathogen_id] = (
            agent.cumulative_supply_exposure.get(pathogen_id, 0.0)
            + current_supply_dose
        )
        if model == CUMULATIVE_TOXICITY_MODEL:
            self._resolve_toxicity_challenge(
                agent, pathogen_id, cumulative_dose, epoch,
            )
            return
        if model == COOP_MODEL:
            inf_prob = self._cooperative_hazard(
                agent, pathogen_id, p_dose, effective_dose,
                agent_pathway_doses, agent_coop_doses,
            )
        else:
            inf_prob = self._dose_response_hazard(
                agent, pathogen_id, effective_dose,
            )
        penetrance = self._challenge_secretor_penetrance.get(
            (agent.agent_id, pathogen_id), 1.0,
        )
        inf_prob = min(1.0, max(0.0, inf_prob * penetrance))
        self.lambda_total_by_pathogen[pathogen_id] = (
            self.lambda_total_by_pathogen.get(pathogen_id, 0.0) + inf_prob
        )
        self.lambda_challenge_count_by_pathogen[pathogen_id] = (
            self.lambda_challenge_count_by_pathogen.get(pathogen_id, 0) + 1
        )

        if self.rng.random() >= inf_prob:
            return
        parent_strain_id, source_agent_id = self._draw_source(
            agent.agent_id, pathogen_id,
        )
        acquired_strain_id = self._inherit_strain(parent_strain_id)
        if not self._establish(
            agent, pathogen_id, acquired_strain_id, cumulative_dose, epoch,
            resident=resident,
            acquired_particles_by_route=dict(route_ledger),
        ):
            return
        supply_dose = agent.cumulative_supply_exposure.pop(
            pathogen_id, 0.0,
        )
        agent.cumulative_exposure[pathogen_id] = 0.0
        agent.cumulative_exposure_by_route.pop(pathogen_id, None)
        self._record_infection_with_passive_tree(
            epoch, agent, pathogen_id, p_dose, resident,
            parent_strain_id, source_agent_id, dict(route_ledger),
            supply_dose,
            agent_pathway_doses.get(agent.agent_id, {}),
            matrix, events,
            current_supply_dose=current_supply_dose,
        )

    def _resolve_toxicity_challenge(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        cumulative_dose: float,
        epoch: int,
    ) -> None:
        """Non-infectious onset for the cumulative-toxicity arm (spec §8).

        The Haber c·t declaration is a deterministic threshold law on the
        agent's ``cumulative_exposure`` ledger: the first crossing records
        the onset epoch and, when the declaration says the hazard presents
        symptomatically, flips the §7 symptomatic-presentation flag. It
        draws nothing — a threshold crossing is not a stochastic event —
        and it never touches ``illness_status``, ``infections``, or the
        shedding machinery, so the host presents without ever becoming a
        source.
        """
        if pathogen_id in agent.hazard_onset_epochs:
            return
        spec = cumulative_toxicity_spec(
            self.pathogen_profiles.get(pathogen_id, {}),
        )
        if spec is None or cumulative_dose < spec["haber_ct_threshold"]:
            return
        agent.hazard_onset_epochs[pathogen_id] = epoch
        if spec["symptomatic"]:
            agent.hazard_symptomatic_active = True

    def _cooperative_hazard(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        p_dose: float,
        effective_dose: float,
        agent_pathway_doses: dict[int, dict[str, float]],
        agent_coop_doses: dict[int, dict[str, float]] | None,
    ) -> float:
        """Packet-weighted hazard for the cooperative dose-law arm.

        Each carrier class's dose is weighted by the share of its copies
        arriving inside >= n_star packets; the host's persistent beta
        frailty draw scales the packet-arrival rate exactly as it scales
        the independent-action rate in the baseline, so the A/B isolates
        the dose law alone.
        """
        dr = self.pathogen_profiles.get(pathogen_id, {}).get(
            "dose_response", {},
        )
        weights = coop_class_weights(dr)
        classes = classify_pathway_doses(
            agent_pathway_doses.get(agent.agent_id, {}),
            pathogen_id,
            (agent_coop_doses or {}).get(agent.agent_id),
            p_dose,
        )
        post_factor = effective_dose / p_dose
        lam = sum(
            classes.get(cls, 0.0) * post_factor * weights[cls]
            for cls in COOP_CLASSES
        )
        susceptibility = self._dose_response_susceptibility(
            agent, pathogen_id,
        )
        frailty = self._hazard_frailty_multiplier(agent, pathogen_id)
        return -math.expm1(-susceptibility * frailty * lam)

    def _record_sukhrie_source_attribution(
        self,
        pathogen_id: str,
        source_agent_id: int | None,
        *,
        emitter_class: str = "",
    ) -> None:
        """Record source host illness state for Sukhrie 2012 R_asym/R_sym telemetry (ADV-011)."""
        counts = self.source_illness_transmissions_by_pathogen.setdefault(
            pathogen_id,
            {
                "symptomatic": 0,
                "asymptomatic": 0,
                "recovered_shedding": 0,
                "common_source_food": 0,
                "unknown": 0,
            },
        )
        if source_agent_id is None:
            if emitter_class == "common_source_food":
                counts["common_source_food"] = counts.get("common_source_food", 0) + 1
            else:
                counts["unknown"] += 1
            return
        resolved_id = self._resolve_sukhrie_source_host(pathogen_id, source_agent_id)
        if resolved_id is None:
            counts["unknown"] += 1
            return
        src_agent = (
            self._agents_by_id.get(resolved_id)
            or self._agent_by_id.get(resolved_id)
        )
        if src_agent is None:
            counts["unknown"] += 1
            return
        inf = src_agent.infections.get(pathogen_id)
        if inf is None:
            counts["unknown"] += 1
            return
        per_src = self._secondary_counts_by_source.setdefault(pathogen_id, {})
        per_src[resolved_id] = per_src.get(resolved_id, 0) + 1
        illness = inf.get("illness")
        if illness == IllnessStatus.SYMPTOMATIC:
            counts["symptomatic"] += 1
        elif illness == IllnessStatus.RECOVERED:
            counts["recovered_shedding"] += 1
        else:
            counts["asymptomatic"] += 1

    @staticmethod
    def _source_ever_symptomatic(inf: dict[str, Any]) -> bool:
        """True if an infection record reached symptomatic presentation (ADV-081)."""
        if inf.get("illness") == IllnessStatus.SYMPTOMATIC:
            return True
        if inf.get("presented") is True:
            return True
        severity = inf.get("symptom_severity_peak") or inf.get("symptom_severity")
        if severity in (None, "", "asymptomatic"):
            return False
        onset = inf.get("onset_time_infected")
        if onset is None:
            return True
        return float(inf.get("time_infected", 0)) >= float(onset)

    @staticmethod
    def _source_resolved_asymptomatic(inf: dict[str, Any]) -> bool:
        """True if an infection resolved as asymptomatic rather than still incubating."""
        if TransmissionCore._source_ever_symptomatic(inf):
            return False
        if inf.get("symptom_severity") == "asymptomatic":
            return True
        if inf.get("presentation_drawn") is True:
            return True
        return inf.get("status") == InfectionStatus.RECOVERED

    def _sukhrie_cohort_totals(
        self,
        pathogen_id: str,
        agents: Iterable[KorkinAgent],
        per_src: dict[int, int],
    ) -> tuple[int, int, int, int, int, int, int]:
        """Count symptomatic, resolved-asymptomatic, and still-incubating cohorts.

        Every recorded human-to-human secondary edge in ``per_src`` is partitioned
        exhaustively into ever-symptomatic, resolved-asymptomatic, incubating-source
        (infected hosts still right-censored at disembarkation), or unmapped
        orphan-source counts so zero secondary edges are silently dropped (ADV-094).
        """
        sym_hosts = 0
        asym_hosts = 0
        inc_hosts = 0
        sec_sym = 0
        sec_asym = 0
        sec_inc = 0
        accounted_src_ids: set[int] = set()
        for ag in agents:
            inf = ag.infections.get(pathogen_id)
            if inf is None:
                continue
            aid = int(ag.agent_id)
            accounted_src_ids.add(aid)
            n_sec = int(per_src.get(aid, 0))
            if self._source_ever_symptomatic(inf):
                sym_hosts += 1
                sec_sym += n_sec
            elif self._source_resolved_asymptomatic(inf):
                asym_hosts += 1
                sec_asym += n_sec
            else:
                inc_hosts += 1
                sec_inc += n_sec
        sec_unmapped = sum(
            int(cnt) for src_id, cnt in per_src.items()
            if int(src_id) not in accounted_src_ids
        )
        return sym_hosts, asym_hosts, inc_hosts, sec_sym, sec_asym, sec_inc, sec_unmapped

    def sukhrie_transmission_summary(
        self,
        pathogen_id: str,
        agents: Iterable[KorkinAgent],
    ) -> dict[str, Any]:
        """Compute cohort-aligned R_asym/R_sym vs Sukhrie et al. 2012 (0.52 [0.32, 0.67])."""
        counts = dict(
            self.source_illness_transmissions_by_pathogen.get(
                pathogen_id,
                {"symptomatic": 0, "asymptomatic": 0, "recovered_shedding": 0, "unknown": 0},
            )
        )
        per_src = self._secondary_counts_by_source.get(pathogen_id, {})
        (
            sym_hosts,
            asym_hosts,
            inc_hosts,
            sec_sym_c,
            sec_asym_c,
            sec_inc_c,
            sec_unmapped,
        ) = self._sukhrie_cohort_totals(pathogen_id, agents, per_src)
        sec_unknown = int(counts.get("unknown", 0))
        if per_src:
            sec_sym, sec_asym, sec_inc = sec_sym_c, sec_asym_c, sec_inc_c
            sec_unknown += sec_unmapped
        else:
            sec_sym = counts["symptomatic"] + counts["recovered_shedding"]
            sec_asym = counts["asymptomatic"]
            sec_inc = 0
        total_human_secondaries = sec_sym + sec_asym + sec_inc + sec_unknown
        resolved_hosts = sym_hosts + asym_hosts
        resolved_a2 = (sym_hosts / resolved_hosts) if resolved_hosts > 0 else None
        r_sym = sec_sym / sym_hosts if sym_hosts > 0 else None
        r_asym = sec_asym / asym_hosts if asym_hosts > 0 else None
        ratio = (
            r_asym / r_sym
            if (r_sym is not None and r_sym > 0.0 and r_asym is not None)
            else None
        )
        return {
            "pathogen_id": pathogen_id,
            "secondary_from_symptomatic": sec_sym,
            "secondary_from_asymptomatic": sec_asym,
            "secondary_from_incubating_source": sec_inc,
            "secondary_from_recovered_shedding": counts["recovered_shedding"],
            "primary_from_common_source_food": int(counts.get("common_source_food", 0)),
            "secondary_from_unknown": sec_unknown,
            "total_human_secondaries": total_human_secondaries,
            "symptomatic_source_hosts": sym_hosts,
            "asymptomatic_source_hosts": asym_hosts,
            "incubating_source_hosts": inc_hosts,
            "resolved_a2_clinical_fraction": resolved_a2,
            "r_sym": r_sym,
            "r_asym": r_asym,
            "r_asym_over_r_sym": ratio,
            "sukhrie_2012_benchmark_point": SUKHRIE_2012_R_ASYM_OVER_R_SYM_POINT,
            "sukhrie_2012_benchmark_ci95": list(SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95),
            "within_sukhrie_upper_bound": (
                ratio <= SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95[1]
                if ratio is not None
                else None
            ),
        }

    def _record_passive_caregiver_dose(
        self,
        pathogen_id: str,
        target_id: int,
        source_id: int,
        dose: float,
    ) -> None:
        """Book one caregiver/service emitter contribution for passive edges."""
        if dose <= 0.0 or int(source_id) == int(target_id):
            return
        bucket = self._passive_caregiver_doses.setdefault(
            (pathogen_id, int(target_id)), {},
        )
        src = int(source_id)
        bucket[src] = bucket.get(src, 0.0) + float(dose)

    @staticmethod
    def _combine_hand_source_weights(
        hand: float,
        prev_src: int | None,
        new_weights: dict[int, float],
    ) -> dict[int, float]:
        combined: dict[int, float] = {}
        if hand > 0.0 and prev_src is not None:
            combined[int(prev_src)] = float(hand)
        for src_id, weight in new_weights.items():
            if weight > 0.0:
                sid = int(src_id)
                combined[sid] = combined.get(sid, 0.0) + float(weight)
        return combined

    def _update_combined_hand_source(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        hand: float,
        prev_src: int | None,
        new_weights: dict[int, float],
        total_load: float,
    ) -> None:
        """Keep dominant attributed source without masking dominant unattributed load."""
        combined = self._combine_hand_source_weights(hand, prev_src, new_weights)
        if not combined:
            return
        dominant_src, dominant_w = min(
            combined.items(), key=lambda kv: (-kv[1], kv[0]),
        )
        unattributed_mass = max(0.0, float(total_load) - sum(combined.values()))
        if dominant_w >= unattributed_mass:
            agent.hand_source_agent_by_pathogen[pathogen_id] = int(dominant_src)

    def _record_passive_combined_caregiver_dose(
        self,
        pathogen_id: str,
        target_id: int,
        credited: float,
        *,
        hand: float,
        prev_src: int | None,
        new_weights: dict[int, float],
        total_load: float,
    ) -> None:
        """Split caregiver/service credit across prior hand load, new pickups, and unattributed mass."""
        if credited <= 0.0 or total_load <= 0.0:
            return
        combined = self._combine_hand_source_weights(hand, prev_src, new_weights)
        for src_id, weight in sorted(combined.items()):
            self._record_passive_caregiver_dose(
                pathogen_id, target_id, src_id, credited * (weight / total_load),
            )
        unattributed_mass = max(0.0, float(total_load) - sum(combined.values()))
        if unattributed_mass > 0.0:
            key = (pathogen_id, int(target_id))
            self._passive_caregiver_unattributed[key] = (
                self._passive_caregiver_unattributed.get(key, 0.0)
                + credited * (unattributed_mass / total_load)
            )

    @staticmethod
    def _extract_exposure_sources(
        rec: dict[str, Any], source_key: str, target_id: int,
    ) -> list[int]:
        raw_sources = rec.get(source_key)
        if isinstance(raw_sources, int):
            return [raw_sources] if raw_sources != target_id else []
        if isinstance(raw_sources, (list, tuple, set)):
            return [int(s) for s in raw_sources if int(s) != target_id]
        return []

    _PASSIVE_DIRECT_SHEDDING_ROUTES = frozenset({
        "droplet",
        "hvac_airborne",
        "emesis_aerosol",
        "flush_aerosol",
    })

    @staticmethod
    def _shedder_emission_weights(
        shedders: list[tuple[KorkinAgent, float]],
    ) -> dict[int, float]:
        """Aggregate positive direct-emission weights by shedding host id."""
        weights: dict[int, float] = {}
        for shedder, emitted in shedders:
            if emitted > 0.0:
                sid = int(shedder.agent_id)
                weights[sid] = weights.get(sid, 0.0) + float(emitted)
        return weights

    def _record_passive_hand_mouth_dose(
        self,
        pathogen_id: str,
        target_id: int,
        source_id: int | None,
        dose: float,
    ) -> None:
        """Book residual hand-to-mouth emitter contribution for passive edges."""
        if dose <= 0.0 or source_id is None:
            return
        resolved = self._resolve_passive_biological_source(
            pathogen_id, int(source_id),
        )
        if resolved is None or int(resolved) == int(target_id):
            return
        bucket = self._passive_hand_mouth_doses.setdefault(
            (pathogen_id, int(target_id)), {},
        )
        src = int(resolved)
        bucket[src] = bucket.get(src, 0.0) + float(dose)

    def _resolve_sukhrie_source_host(
        self, pathogen_id: str, source_agent_id: int,
    ) -> int | None:
        """Resolve a candidate source host id to an infected host when chained via hand carriage."""
        src_agent = (
            self._agents_by_id.get(source_agent_id)
            or self._agent_by_id.get(source_agent_id)
        )
        if src_agent is None:
            return None
        if src_agent.infections.get(pathogen_id) is not None:
            return int(source_agent_id)
        resolved = self._resolve_passive_biological_source(
            pathogen_id, int(source_agent_id),
        )
        return int(resolved) if resolved is not None else None

    def _passive_agent_by_id(self, agent_id: int) -> KorkinAgent | None:
        return (
            self._agent_by_id.get(agent_id)
            or self._agents_by_id.get(agent_id)
        )

    def _next_passive_hand_source(
        self, pathogen_id: str, current: int,
    ) -> tuple[int | None, bool]:
        """Advance one hop along hand-carried passive provenance."""
        src_agent = self._passive_agent_by_id(current)
        if src_agent is None:
            return current, True
        if pathogen_id in src_agent.infections:
            return int(src_agent.agent_id), True
        next_src = src_agent.hand_source_agent_by_pathogen.get(pathogen_id)
        if next_src is None:
            next_src = self._biological_source_agent_id(src_agent, pathogen_id)
        if next_src is None:
            return None, True
        next_id = int(next_src)
        return next_id, next_id == current

    def _trace_passive_hand_source_chain(
        self, pathogen_id: str, src_id: int,
    ) -> int | None:
        """Follow hand-carried passive source links up to 4 hops without cycles."""
        current: int | None = int(src_id)
        seen: set[int] = set()
        for _ in range(4):
            if current is None or current in seen:
                return None
            seen.add(current)
            nxt, done = self._next_passive_hand_source(pathogen_id, current)
            if done:
                return nxt
            current = nxt
        return None

    def _resolve_passive_biological_source(
        self,
        pathogen_id: str,
        src_id: int,
        *,
        direct_shedding: bool = False,
    ) -> int | None:
        """Resolve a passive exposure source id to its originating infected host."""
        if direct_shedding:
            src_agent = (
                self._agent_by_id.get(src_id)
                or self._agents_by_id.get(src_id)
            )
            if src_agent is None:
                return src_id
            resolved = self._biological_source_agent_id(
                src_agent, pathogen_id, direct_shedding=True,
            )
            if resolved is not None:
                return resolved
            return src_agent.agent_id if pathogen_id in src_agent.infections else None
        return self._trace_passive_hand_source_chain(pathogen_id, int(src_id))

    def _add_weighted_exposure_sources(
        self,
        rec_weights: dict[int, float],
        pathogen_id: str,
        target_id: int,
        dose: float,
        weights: dict[int, float],
    ) -> bool:
        # ``source_weights`` keys are already resolved biological source host ids
        # (from direct emission or reservoir deposition), so never re-chase
        # carried hand provenance on them (ADV-029).
        resolved_weights: dict[int, float] = {}
        total_w = 0.0
        for raw_src, w in rec_weights.items():
            if w <= 0.0:
                continue
            resolved = self._resolve_passive_biological_source(
                pathogen_id, int(raw_src), direct_shedding=True,
            )
            if resolved is None or resolved == target_id:
                continue
            resolved_weights[resolved] = resolved_weights.get(resolved, 0.0) + float(w)
            total_w += float(w)
        if total_w <= 0.0:
            return False
        for src, w in resolved_weights.items():
            weights[src] = weights.get(src, 0.0) + dose * (w / total_w)
        return True

    def _add_single_exposure_weight(
        self,
        rec: dict[str, Any],
        pathogen_id: str,
        target_id: int,
        source_key: str,
        dose: float,
        weights: dict[int, float],
        *,
        direct_shedding: bool = False,
    ) -> None:
        rec_weights = rec.get("source_weights")
        if isinstance(rec_weights, dict) and rec_weights and self._add_weighted_exposure_sources(
            rec_weights, pathogen_id, target_id, dose, weights,
        ):
            return
        raw_list = self._extract_exposure_sources(rec, source_key, target_id)
        src_list = [
            resolved
            for src in raw_list
            if (resolved := self._resolve_passive_biological_source(
                pathogen_id, src, direct_shedding=direct_shedding,
            ))
            is not None
            and resolved != target_id
        ]
        if not src_list:
            return
        share = dose / float(len(src_list))
        for src in src_list:
            weights[src] = weights.get(src, 0.0) + share

    def _add_exposure_list_weights(
        self,
        entries: list[dict[str, Any]],
        pathogen_id: str,
        target_id: int,
        source_key: str,
        weights: dict[int, float],
        scale: float = 1.0,
        *,
        direct_shedding: bool = False,
    ) -> None:
        if scale <= 0.0:
            return
        for rec in entries:
            rec_pid = rec.get("pathogen_id")
            dose = float(rec.get("dose") or 0.0) * scale
            if (
                rec.get("target_id") != target_id
                or (rec_pid is not None and rec_pid != pathogen_id)
                or dose <= 0.0
            ):
                continue
            self._add_single_exposure_weight(
                rec, pathogen_id, target_id, source_key, dose, weights,
                direct_shedding=direct_shedding,
            )

    def _indexed_matrix_exposures(
        self,
        matrix: ContactTracingMatrix,
    ) -> list[tuple[dict[int, list[dict[str, Any]]], str, str]]:
        specs = (
            (matrix.shared_room_exposures, "source_ids", "direct_contact"),
            (matrix.droplet_exposures, "source_ids", "droplet"),
            (matrix.hvac_downstream_exposures, "source_agent_ids", "hvac_airborne"),
            (matrix.fomite_trailing_exposures, "prev_shedder_ids", "fomite"),
            (matrix.food_contamination_exposures, "source_ids", "food"),
            (matrix.common_source_exposures, "source_agent_id", "common_source_food"),
            (matrix.emesis_aerosol_exposures, "source_agent_ids", "emesis_aerosol"),
            (matrix.flush_aerosol_exposures, "source_agent_ids", "flush_aerosol"),
        )
        sig = (id(matrix), tuple(len(e) for e, _, _ in specs))
        cached = getattr(self, "_passive_matrix_index_cache", None)
        if cached is not None and cached[0] == sig:
            return cached[1]
        indexed: list[tuple[dict[int, list[dict[str, Any]]], str, str]] = []
        for entries, key, route_name in specs:
            by_target: dict[int, list[dict[str, Any]]] = {}
            for rec in entries:
                tid = rec.get("target_id")
                if tid is not None:
                    by_target.setdefault(tid, []).append(rec)
            indexed.append((by_target, key, route_name))
        self._passive_matrix_index_cache = (sig, indexed)
        return indexed

    def _passive_route_scale(
        self,
        route_weights: dict[str, float],
        npi_reductions: dict[str, float],
        route_name: str,
    ) -> float:
        wkey = PATHWAY_EFFICIENCY_KEYS.get(route_name, route_name)
        return float(route_weights.get(wkey, 1.0)) * float(
            npi_reductions.get(wkey, 1.0),
        )

    def _passive_target_route_scales(
        self, pathogen_id: str, target_id: int,
    ) -> tuple[dict[str, float], dict[str, float]]:
        profile = self.pathogen_profiles.get(pathogen_id)
        route_weights = self._route_efficiencies(profile)
        target_agent = self._passive_agent_by_id(target_id)
        npi_reductions = (
            getattr(target_agent, "dose_reduction_multipliers", None) or {}
        )
        return route_weights, npi_reductions

    def _add_passive_dose_map_weights(
        self,
        dose_map: dict[tuple[str, int], dict[int, float]],
        pathogen_id: str,
        target_id: int,
        scale: float,
        weights: dict[int, float],
    ) -> None:
        """Add scaled per-source passive weights from an auxiliary dose map."""
        if scale <= 0.0:
            return
        for src, dose in (dose_map.get((pathogen_id, target_id)) or {}).items():
            scaled = float(dose) * scale
            if scaled <= 0.0:
                continue
            resolved = self._resolve_passive_biological_source(
                pathogen_id, int(src),
            )
            if resolved is not None and resolved != target_id:
                weights[resolved] = weights.get(resolved, 0.0) + scaled

    def _passive_source_weights(
        self,
        pathogen_id: str,
        target_id: int,
        matrix: ContactTracingMatrix,
    ) -> dict[int, float]:
        weights: dict[int, float] = {}
        route_weights, npi_reductions = self._passive_target_route_scales(
            pathogen_id, target_id,
        )
        for by_target, key, route_name in self._indexed_matrix_exposures(matrix):
            entries = by_target.get(target_id)
            if not entries:
                continue
            scale = self._passive_route_scale(
                route_weights, npi_reductions, route_name,
            )
            self._add_exposure_list_weights(
                entries, pathogen_id, target_id, key, weights, scale=scale,
                direct_shedding=(route_name in self._PASSIVE_DIRECT_SHEDDING_ROUTES),
            )
        self._add_passive_dose_map_weights(
            self._passive_caregiver_doses,
            pathogen_id,
            target_id,
            self._passive_route_scale(route_weights, npi_reductions, "caregiver"),
            weights,
        )
        self._add_passive_dose_map_weights(
            self._passive_hand_mouth_doses,
            pathogen_id,
            target_id,
            self._passive_route_scale(route_weights, npi_reductions, "fomite"),
            weights,
        )
        return weights

    def _passive_supply_food_weight(
        self,
        pathogen_id: str,
        target_id: int,
        matrix: ContactTracingMatrix,
        current_supply_dose: float,
    ) -> float:
        """Current-epoch scaled passive weight from provisioned common-source food lots."""
        route_weights, npi_reductions = self._passive_target_route_scales(
            pathogen_id, target_id,
        )
        cs_scale = self._passive_route_scale(
            route_weights, npi_reductions, "common_source_food",
        )
        total = 0.0
        if cs_scale > 0.0:
            for rec in matrix.common_source_exposures:
                if (
                    rec.get("target_id") == target_id
                    and rec.get("pathogen_id") == pathogen_id
                    and rec.get("source_kind") in _CS_SUPPLY_SOURCE_KINDS
                    and rec.get("source_agent_id") is None
                ):
                    total += max(0.0, float(rec.get("dose") or 0.0)) * cs_scale
        if total > 0.0:
            return total
        raw_supply = float(
            self._cs_supply_doses.get(pathogen_id, {}).get(target_id, 0.0),
        )
        if raw_supply > 0.0 and cs_scale > 0.0:
            return raw_supply * cs_scale
        return max(0.0, float(current_supply_dose))

    def _passive_unattributed_caregiver_weight(
        self, pathogen_id: str, target_id: int,
    ) -> float:
        """Scaled current-epoch caregiver mass from unattributed prior hand load."""
        raw = float(
            self._passive_caregiver_unattributed.get((pathogen_id, target_id), 0.0),
        )
        if raw <= 0.0:
            return 0.0
        route_weights, npi_reductions = self._passive_target_route_scales(
            pathogen_id, target_id,
        )
        cg_scale = self._passive_route_scale(
            route_weights, npi_reductions, "caregiver",
        )
        return raw * cg_scale if cg_scale > 0.0 else 0.0

    def _draw_passive_source_id(
        self, weights: dict[int, float],
    ) -> int | None:
        if not weights:
            return None
        ordered = sorted(weights.items())
        total = sum(w for _, w in ordered)
        if total <= 0.0:
            return None
        threshold = self._passive_telemetry_rng.random() * total
        acc = 0.0
        for src, w in ordered:
            acc += w
            if threshold < acc:
                return int(src)
        return int(ordered[-1][0])

    def _draw_passive_edge_source(
        self,
        pathogen_id: str,
        target_id: int,
        source_agent_id: int | None,
        matrix: ContactTracingMatrix,
        supply_dose: float,
    ) -> tuple[int | None, bool]:
        """Select passive infector id and whether a provisioned food lot won."""
        if source_agent_id is not None:
            return int(source_agent_id), False
        weights = self._passive_source_weights(pathogen_id, target_id, matrix)
        supply_w = self._passive_supply_food_weight(
            pathogen_id, target_id, matrix, supply_dose,
        )
        unattributed_w = self._passive_unattributed_caregiver_weight(
            pathogen_id, target_id,
        )
        human_w = sum(w for w in weights.values() if w > 0.0)
        total_w = human_w + supply_w + unattributed_w
        if supply_w > 0.0 or unattributed_w > 0.0:
            roll = self._passive_telemetry_rng.random() * total_w
            if roll < supply_w:
                return None, True
            if roll < supply_w + unattributed_w:
                return None, False
        return self._draw_passive_source_id(weights), False

    def _classify_passive_emitter(
        self, passive_src: int | None, supply_food_primary: bool,
    ) -> str:
        """Classify passive infector id into role/common_source_food/environmental."""
        if passive_src is not None:
            src_agent = self._passive_agent_by_id(passive_src)
            if src_agent is not None:
                return str(getattr(src_agent, "role", "unknown"))
            return "unknown"
        return "common_source_food" if supply_food_primary else "environmental"

    def _resolve_passive_edge(
        self,
        pathogen_id: str,
        target_id: int,
        source_agent_id: int | None,
        matrix: ContactTracingMatrix,
        *,
        resident: bool,
        supply_dose: float = 0.0,
    ) -> tuple[int | None, int | None, str]:
        passive_src, supply_food_primary = self._draw_passive_edge_source(
            pathogen_id, target_id, source_agent_id, matrix, supply_dose,
        )
        emitter_class = self._classify_passive_emitter(
            passive_src, supply_food_primary,
        )
        parent_gen = (
            self._passive_infection_generation.get((pathogen_id, passive_src))
            if passive_src is not None
            else None
        )
        generation = (parent_gen + 1) if parent_gen is not None else 1
        if not resident:
            self._passive_infection_generation[(pathogen_id, target_id)] = (
                generation
            )
        return passive_src, generation, emitter_class

    @staticmethod
    def _canonical_dominant_route(
        route_ledger: Mapping[str, float],
        fallback_pathway: str,
    ) -> str:
        """Return dominant route on the cumulative acquired-dose ledger.

        Matches ``orchestrator_init._accumulate_route_attribution_event`` so
        ``common_source_telemetry``, ``secondary_fomite_cascade_telemetry``,
        and ``infections_by_dominant_route`` share one canonical attribution
        basis with zero single-epoch vs. cumulative divergence.
        """
        if route_ledger and sum(route_ledger.values()) > 0.0:
            return str(max(route_ledger, key=route_ledger.get))
        return str(fallback_pathway)

    def _record_infection_with_passive_tree(
        self,
        epoch: int,
        agent: KorkinAgent,
        pathogen_id: str,
        p_dose: float,
        resident: bool,
        parent_strain_id: str,
        source_agent_id: int | None,
        route_ledger: dict[str, float],
        supply_dose: float,
        pw_doses: dict[str, float],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        *,
        current_supply_dose: float | None = None,
    ) -> None:
        """Resolve passive lineage edge, archive it, and emit the event."""
        dominant = max(pw_doses, key=pw_doses.get) if pw_doses else "unknown"
        passive_supply_dose = (
            supply_dose if current_supply_dose is None else current_supply_dose
        )
        passive_src, generation, emitter_class = self._resolve_passive_edge(
            pathogen_id,
            int(agent.agent_id),
            source_agent_id,
            matrix,
            resident=resident,
            supply_dose=passive_supply_dose,
        )
        self._record_sukhrie_source_attribution(
            pathogen_id,
            source_agent_id if source_agent_id is not None else passive_src,
            emitter_class=emitter_class,
        )
        self.passive_transmission_tree.append({
            "epoch": int(epoch),
            "pathogen_id": str(pathogen_id),
            "source_agent_id": passive_src,
            "target_agent_id": int(agent.agent_id),
            "dominant_pathway": str(dominant),
            "zone": str(agent.current_location),
            "generation": generation,
            "emitter_class": emitter_class,
            "superinfection": bool(resident),
        })
        self._record_transmission_event(
            epoch, agent, pathogen_id, p_dose, resident,
            parent_strain_id, source_agent_id, route_ledger,
            supply_dose, pw_doses, matrix, events,
            passive_edge=(passive_src, generation, emitter_class),
        )
        if not resident:
            comp_doses = self._obs_cum_fomite_compartment_dose.pop(
                (int(agent.agent_id), pathogen_id), None,
            )
            canonical_dominant = self._canonical_dominant_route(
                route_ledger, dominant,
            )
            canonical_family = pathway_family_from_key(canonical_dominant)
            if canonical_family == "common_source_food":
                self.common_source_telemetry["infections"] += 1
            elif canonical_family in ("food", "food_contamination"):
                self.common_source_telemetry["handler_food_infections"] += 1
            else:
                resolved_src = (
                    source_agent_id if source_agent_id is not None else passive_src
                )
                self._record_secondary_fomite_cascade_event(
                    epoch,
                    str(agent.current_location),
                    canonical_dominant,
                    susceptible_role=str(getattr(agent, "role", "unknown") or "unknown"),
                    source_role=self._resolve_obs_source_role(resolved_src, emitter_class),
                    compartment_doses=comp_doses,
                )

    @staticmethod
    def _record_transmission_event(
        epoch: int,
        agent: KorkinAgent,
        pathogen_id: str,
        p_dose: float,
        resident: bool,
        parent_strain_id: str,
        source_agent_id: int | None,
        route_ledger: dict[str, float],
        supply_dose: float,
        pw_doses: dict[str, float],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        *,
        passive_edge: tuple[int | None, int | None, str] | None = None,
    ) -> None:
        """Append one established infection to ``events`` and ``matrix``."""
        dominant = max(pw_doses, key=pw_doses.get) if pw_doses else "unknown"
        passive_src, generation, emitter_class = (
            passive_edge if passive_edge is not None else (None, None, "")
        )
        events.append(TransmissionEvent(
            epoch=epoch,
            pathway=dominant,
            source_agent_id=source_agent_id,
            target_agent_id=agent.agent_id,
            zone=agent.current_location,
            dose=p_dose,
            source_strain_id=parent_strain_id or None,
            acquired_particles_by_route=route_ledger,
            acquired_supply_chain_dose=supply_dose,
            passive_source_agent_id=passive_src,
            generation=generation,
            emitter_class=emitter_class,
        ))
        matrix.transmission_events.append({
            "target_id": agent.agent_id,
            "zone": agent.current_location,
            "pathogen_id": pathogen_id,
            "dominant_pathway": dominant,
            "total_dose": float(p_dose),
            "superinfection": resident,
            "pathway_breakdown": {
                k: float(v)
                for k, v in pw_doses.items()
                if pathogen_id in k or pathogen_id == "_default"
            },
        })

    def _merge_pathogen_doses(
        self,
        agents: list[KorkinAgent],
        pathogen_id: str,
        p_agent_doses: dict[int, float],
        agent_doses: dict[int, float],
        agent_pathogen_doses: dict[int, dict[str, float]],
        ledger: StrainDoseLedger | None = None,
        weights: dict[str, float] | None = None,
        npi: dict[int, dict[str, float]] | None = None,
    ) -> dict[int, float]:
        """Scale one pathogen's doses by susceptibility and merge them in.

        Returns the per-agent susceptibility multipliers, so the strain-resolved
        shadow can be scaled by exactly the same factors. When the pathogen
        declares a class secretor gate, a non-secretor host's factor comes
        from the challenge's strain mix rather than the init-time flat bake.
        """
        susceptibility: dict[int, float] = {}
        agents_by_id = {a.agent_id: a for a in agents}
        for aid, dose in p_agent_doses.items():
            agent_obj = agents_by_id.get(aid)
            mult = (
                agent_obj.susceptibility_multiplier.get(pathogen_id, 1.0)
                if agent_obj is not None else 1.0
            )
            gate_rel = self._class_gate_rel(
                agent_obj, pathogen_id, ledger, weights, npi,
            )
            if gate_rel is not None:
                # ADV-010: separate FUT2 non-secretor receptor-penetrance
                # protection from raw physical dose scaling so Beta-Poisson
                # sublinearity does not compress GII.4 vs non-GII.4 B/A
                # discrimination and breakthrough acquired_particles stay
                # unattenuated.
                self._challenge_secretor_penetrance[(aid, pathogen_id)] = (
                    gate_rel
                )
            susceptibility[aid] = mult
            scaled_dose = dose * mult
            agent_doses[aid] = agent_doses.get(aid, 0.0) + scaled_dose
            apd = agent_pathogen_doses.setdefault(aid, {})
            apd[pathogen_id] = apd.get(pathogen_id, 0.0) + scaled_dose
        return susceptibility

    def _effective_route_doses(
        self,
        agent_id: int,
        pathogen_id: str,
        effective_dose: float,
    ) -> dict[str, float]:
        """Return this epoch's effective dose split by transmission route."""
        raw = self._last_pathogen_route_doses.get(pathogen_id, {}).get(
            agent_id, {},
        )
        raw_total = sum(raw.values())
        if raw_total <= 0.0:
            return {}
        route_doses = {
            route: dose * effective_dose / raw_total
            for route, dose in raw.items()
        }
        dominant = max(route_doses, key=route_doses.get)
        route_doses[dominant] += effective_dose - sum(route_doses.values())
        return route_doses

    def _effective_supply_dose(
        self,
        agent_id: int,
        pathogen_id: str,
        effective_dose: float,
    ) -> float:
        """Supply-chain share of this epoch's effective dose.

        The supply subset of the raw credited dose (``_cs_supply_doses``)
        scaled by the same share rule ``_effective_route_doses`` applies,
        so supply + aboard exactly covers ``effective_dose``.
        """
        raw = self._last_pathogen_route_doses.get(pathogen_id, {}).get(
            agent_id, {},
        )
        raw_total = sum(raw.values())
        if raw_total <= 0.0:
            return 0.0
        supply_raw = self._cs_supply_doses.get(pathogen_id, {}).get(
            agent_id, 0.0,
        )
        return effective_dose * supply_raw / raw_total

    def _run_p2p_pathways_before_hvac(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        p_agent_doses: dict[int, float],
        p_agent_pw: dict[int, dict[str, float]],
        p_agent_coop: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
        coop_arm: bool,
    ) -> None:
        self._pathway_direct_contact(
            epoch, zone_occupants, p_agent_doses, matrix, events,
            p_agent_pw, pathogen_id=pathogen_id, profile=profile,
            ledger=ledger,
        )
        self._pathway_droplet(
            epoch, zone_occupants, p_agent_doses, matrix, events,
            p_agent_pw, pathogen_id=pathogen_id, profile=profile,
            ledger=ledger,
            agent_coop_doses=p_agent_coop if coop_arm else None,
        )

    def _run_p2p_pathways_after_hvac(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        p_agent_doses: dict[int, float],
        p_agent_pw: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
    ) -> None:
        self._pathway_fomite(
            epoch, zone_occupants, p_agent_doses, matrix, events,
            p_agent_pw, pathogen_id=pathogen_id, profile=profile,
            ledger=ledger,
        )
        self._pathway_emesis_aerosol(
            epoch, zone_occupants, p_agent_doses, matrix,
            p_agent_pw, pathogen_id=pathogen_id, profile=profile,
            ledger=ledger,
        )
        self._pathway_flush_aerosol(
            epoch, zone_occupants, p_agent_doses, matrix,
            p_agent_pw, pathogen_id=pathogen_id,
            ledger=ledger,
        )

    def _run_supplemental_pathogen_pathways(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        p_agent_doses: dict[int, float],
        p_agent_pw: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        pathogen_id: str,
        profile: dict[str, Any],
        ec: dict[str, Any],
        ledger: StrainDoseLedger | None,
        run_food: bool = True,
    ) -> None:
        disable_sec = (
            self.diagnostic_ablations.non_operating_disable_secondary_transmission
        )
        fc = profile.get("food_contamination", {})
        if not disable_sec and run_food and fc.get("enabled", False):
            self._pathway_food_contamination(
                epoch, zone_occupants, p_agent_doses, matrix,
                p_agent_pw, pathogen_id=pathogen_id, profile=profile,
                ledger=ledger,
            )
        if profile.get("common_source_events", {}).get("enabled", False):
            self._pathway_common_source(
                epoch, zone_occupants, p_agent_doses, matrix,
                p_agent_pw, pathogen_id=pathogen_id, profile=profile,
                ledger=ledger,
            )
        if not disable_sec and ec.get("enabled", False):
            self._pathway_environmental(
                zone_occupants, p_agent_doses, matrix,
                p_agent_pw, pathogen_id=pathogen_id, profile=profile,
                ledger=ledger,
            )
        if not disable_sec and self.caregiver_mode == "on":
            self._caregiver_pathogen_epoch(
                epoch,
                pathogen_id,
                profile,
                p_agent_doses,
                p_agent_pw,
            )

    def _execute_pathogen_pathways(
        self,
        epoch: int,
        agents: list[KorkinAgent],
        zone_occupants: dict[str, list[KorkinAgent]],
        zone_pathogen_mass: dict[str, float],
        hvac_downstream_zones: dict[str, list[str]] | None,
        multi_pathogen_mass: dict[str, dict[str, float]] | None,
        pathogen_id: str,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
        agent_pathogen_doses: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        agent_coop_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        profile = self.pathogen_profiles.get(pathogen_id, {})
        p_mass = (multi_pathogen_mass or {}).get(pathogen_id, zone_pathogen_mass)
        p_agent_doses: dict[int, float] = {}
        p_agent_pw: dict[int, dict[str, float]] = {}
        p_agent_coop: dict[int, dict[str, float]] = {}
        coop_arm = (
            profile.get("dose_response", {}).get("model") == COOP_MODEL
        )
        ledger = StrainDoseLedger() if self.strain_tracking else None
        ec = profile.get("environmental_contamination", {})
        person_to_person = ec.get("person_to_person", True)

        disable_sec = (
            self.diagnostic_ablations.non_operating_disable_secondary_transmission
        )
        if disable_sec:
            use_flow, use_substeps = False, False
        else:
            if person_to_person:
                self._run_p2p_pathways_before_hvac(
                    epoch, zone_occupants, p_agent_doses, p_agent_pw,
                    p_agent_coop, matrix, events, pathogen_id, profile,
                    ledger, coop_arm,
                )

            self._pathway_hvac_airborne(
                epoch, zone_occupants, p_mass,
                hvac_downstream_zones or {},
                p_agent_doses, matrix, events,
                p_agent_pw, pathogen_id=pathogen_id, ledger=ledger,
            )

            use_flow, use_substeps = self._run_post_hvac_p2p_pathways(
                epoch, zone_occupants, p_agent_doses, p_agent_pw,
                matrix, events, pathogen_id, profile, ledger,
                person_to_person=person_to_person,
            )

        self._run_supplemental_pathogen_pathways(
            epoch, zone_occupants, p_agent_doses, p_agent_pw,
            matrix, pathogen_id, profile, ec, ledger,
            run_food=not (use_substeps or use_flow),
        )

        self._apply_route_efficiencies(profile, p_agent_doses, p_agent_pw)
        npi = self._npi_route_multipliers(agents)
        self._apply_npi_dose_reduction(npi, p_agent_doses, p_agent_pw)

        route_weights = self._route_efficiencies(profile)
        susceptibility = self._merge_pathogen_doses(
            agents, pathogen_id, p_agent_doses,
            agent_doses, agent_pathogen_doses,
            ledger=ledger, weights=route_weights, npi=npi,
        )

        self._fold_strain_doses(
            pathogen_id, ledger, route_weights, susceptibility,
            npi,
        )
        self._last_pathogen_route_doses[pathogen_id] = {
            aid: dict(pw) for aid, pw in p_agent_pw.items()
        }
        self._merge_pathogen_pathway_doses(
            p_agent_pw, pathogen_id, agent_pathway_doses,
        )

        self._merge_coop_class_doses(
            p_agent_coop, pathogen_id, agent_coop_doses,
            route_weights, npi, susceptibility,
        )

    def _run_post_hvac_p2p_pathways(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        p_agent_doses: dict[int, float],
        p_agent_pw: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        events: list[TransmissionEvent],
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
        *,
        person_to_person: bool,
    ) -> tuple[bool, bool]:
        """Dispatch post-HVAC person-to-person pathways (flow, substeps, or direct)."""
        if not person_to_person:
            return False, False
        use_flow = self._use_contamination_flow(pathogen_id, profile)
        use_substeps = self.intra_epoch_substeps > 1 and not use_flow
        if not use_flow and not use_substeps:
            self._run_p2p_pathways_after_hvac(
                epoch, zone_occupants, p_agent_doses, p_agent_pw,
                matrix, events, pathogen_id, profile, ledger,
            )
            return False, False
        if use_flow:
            self._pathway_contamination_flow(
                epoch, zone_occupants, p_agent_doses, matrix,
                p_agent_pw, pathogen_id, profile, ledger,
            )
        else:
            self._pathway_contamination_substeps(
                epoch, zone_occupants, p_agent_doses, matrix,
                p_agent_pw, pathogen_id, profile, ledger,
            )
        self._pathway_emesis_aerosol(
            epoch, zone_occupants, p_agent_doses, matrix,
            p_agent_pw, pathogen_id=pathogen_id, profile=profile,
            ledger=ledger,
        )
        self._pathway_flush_aerosol(
            epoch, zone_occupants, p_agent_doses, matrix,
            p_agent_pw, pathogen_id=pathogen_id,
            ledger=ledger,
        )
        return use_flow, use_substeps

    @staticmethod
    def _merge_pathogen_pathway_doses(
        p_agent_pw: dict[int, dict[str, float]],
        pathogen_id: str,
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """Fold one pathogen's per-route doses into the cross-pathogen ledger."""
        suffix = f":{pathogen_id}" if pathogen_id != "_default" else ""
        for aid, pw in p_agent_pw.items():
            merged = agent_pathway_doses.setdefault(aid, {})
            for pw_name, pw_dose in pw.items():
                key = f"{pw_name}{suffix}"
                merged[key] = merged.get(key, 0.0) + pw_dose

    @staticmethod
    def _merge_coop_class_doses(
        p_agent_coop: dict[int, dict[str, float]],
        pathogen_id: str,
        agent_coop_doses: dict[int, dict[str, float]] | None,
        route_weights: dict[str, float],
        npi: dict[int, dict[str, float]],
        susceptibility: dict[int, float],
    ) -> None:
        """Fold the droplet class split through the droplet route's factors.

        The cooperative terms are recorded raw at the droplet site, so the
        merged class doses pick up the same route efficiency, NPI and host
        susceptibility multipliers the lump received — keeping class doses
        on the ``p_dose`` scale for the arm's hazard.
        """
        if not p_agent_coop or agent_coop_doses is None:
            return
        droplet_key = PATHWAY_EFFICIENCY_KEYS["droplet"]
        for aid, terms in p_agent_coop.items():
            npi_w = float((npi.get(aid) or {}).get(droplet_key, 1.0))
            factor = (
                float(route_weights.get(droplet_key, 1.0))
                * npi_w
                * susceptibility.get(aid, 1.0)
            )
            merged = agent_coop_doses.setdefault(aid, {})
            for cls, cls_dose in terms.items():
                key = (
                    f"{cls}:{pathogen_id}"
                    if pathogen_id != "_default" else cls
                )
                merged[key] = merged.get(key, 0.0) + cls_dose * factor

    def _route_efficiencies(
        self, profile: dict[str, Any] | None,
    ) -> dict[str, float]:
        """Resolve route_efficiency_multipliers (identity default).

        ``transmission_route_weights`` is the deprecated alias for the same
        numbers. Nothing here normalises them: they are independent per-route
        dose multipliers.

        This is the sole owner of per-route efficiency (#25). A second
        multiplier standing on one route occupies the same position in the
        product and only the product is identifiable, which is why the retired
        ``contact_transfer_fraction`` is refused at load rather than defaulted
        (#22).
        """
        raw = (profile or {}).get("route_efficiency_multipliers")
        if not isinstance(raw, dict) or not raw:
            raw = (profile or {}).get("transmission_route_weights")
        if not isinstance(raw, dict) or not raw:
            return dict(DEFAULT_ROUTE_EFFICIENCY)
        weights = dict(DEFAULT_ROUTE_EFFICIENCY)
        for key in DEFAULT_ROUTE_EFFICIENCY:
            if key in raw:
                weights[key] = float(raw[key])
        return weights

    def _apply_route_efficiencies(
        self,
        profile: dict[str, Any] | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """Scale each pathway's dose by the pathogen's route efficiency."""
        weights = self._route_efficiencies(profile)
        if all(abs(weights[k] - 1.0) < 1e-15 for k in DEFAULT_ROUTE_EFFICIENCY):
            return
        for aid, pw in agent_pathway_doses.items():
            total = 0.0
            for pw_name, pw_dose in pw.items():
                wkey = PATHWAY_EFFICIENCY_KEYS.get(pw_name, pw_name)
                w = float(weights.get(wkey, 1.0))
                scaled = pw_dose * w
                pw[pw_name] = scaled
                total += scaled
            agent_doses[aid] = total

    @staticmethod
    def _npi_route_multipliers(
        agents: list[KorkinAgent],
    ) -> dict[int, dict[str, float]]:
        """Collect the hosts whose declared NPIs reduce an incoming dose.

        Empty when no measure was declared, which is what keeps a run
        without an ``non_pharmaceutical_interventions`` block identical.
        """
        return {
            agent.agent_id: agent.dose_reduction_multipliers
            for agent in agents
            if agent.dose_reduction_multipliers
        }

    @staticmethod
    def _apply_npi_dose_reduction(
        npi: dict[int, dict[str, float]],
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """Scale each host's pathway doses by its own NPI multipliers.

        Applied after route efficiency and before susceptibility, gastric
        survival and cumulative exposure, per formal_spec_v2 §3.7: route
        efficiency is how well the route delivers to a portal, and an NPI
        is what the operator put between the two.
        """
        for aid, pw in agent_pathway_doses.items():
            reductions = npi.get(aid)
            if not reductions:
                continue
            total = 0.0
            for pw_name, pw_dose in pw.items():
                wkey = PATHWAY_EFFICIENCY_KEYS.get(pw_name, pw_name)
                scaled = pw_dose * float(reductions.get(wkey, 1.0))
                pw[pw_name] = scaled
                total += scaled
            agent_doses[aid] = total

    # Deprecated method aliases: external probes and tests still call these.
    _route_weights = _route_efficiencies
    _apply_route_weights = _apply_route_efficiencies

    # ── Pathway 1: Direct Contact ────────────────────────────────────

    def _zone_has_cabin_confinement(
        self,
        zone_name: str,
        shedders: list[tuple[KorkinAgent, float]],
        susceptible: list[KorkinAgent],
    ) -> bool:
        if self.zone_types.get(zone_name) != "Cabin_Corridor":
            return False
        if any(self._cabin_confinement_active(s) for s, _ in shedders):
            return True
        return any(self._cabin_confinement_active(t) for t in susceptible)

    def _direct_contact_dose(
        self,
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        total_shedding: float,
        n_occupants: int,
        r0_draw: int,
        cabin_confinement: bool,
        pathogen_id: str,
        epoch: int,
        *,
        hallway: bool = False,
    ) -> float:
        if self.contact_mode == "per_partner_contact":
            sampled, _ = self._sample_contact_partners(
                shedders, n_occupants, r0_draw,
            )
            dose, _moved = self._per_partner_contact_dose(
                target, sampled, cabin_confinement, pathogen_id, epoch,
                hallway=hallway,
            )
            return dose
        if cabin_confinement:
            dose = 0.0
            for shedder, sv in shedders:
                pair_factor = self._cabin_pair_contact_factor(
                    shedder, target, epoch, hallway=hallway,
                )
                dose += sv * pair_factor / n_occupants * r0_draw
            return dose
        dose = total_shedding / n_occupants * r0_draw
        return dose * self._confinement_factor(target)

    def _sample_contact_partners(
        self,
        shedders: list[tuple[KorkinAgent, float]],
        n_occupants: int,
        r0_draw: int,
        class_counts: dict[str, int] | None = None,
    ) -> tuple[list[tuple[KorkinAgent, float]], int]:
        """Sample distinct shedding partners for one target.

        With ``contact_class_exponent`` at its default 0 the draw is uniform
        over the other occupants, which is the shipped model; *class_counts* is
        then ignored and this method is entered and left on the same path as
        before. Non-zero phi routes through ``_sample_partners_by_class``,
        which divides the *same* draw between the classes present.
        """
        if class_counts and self._class_directed_contacts:
            return self._sample_partners_by_class(
                shedders, class_counts, r0_draw,
            )
        eligible = max(n_occupants - 1, 0)
        k = min(max(int(r0_draw), 0), eligible)
        if eligible <= 0 or k <= 0 or not shedders:
            return [], k
        n_shedders = min(len(shedders), eligible)
        n_non_shedders = eligible - n_shedders
        sampled_shedders = int(
            self.rng.hypergeometric(n_shedders, n_non_shedders, k),
        )
        if sampled_shedders <= 0:
            return [], k
        indices = self.rng.choice(
            len(shedders), size=sampled_shedders, replace=False,
        )
        return [shedders[int(index)] for index in np.atleast_1d(indices)], k

    def _class_draw_weights(self, class_counts: dict[str, int]) -> list[float]:
        """Share of a contact draw each class receives, in key order.

        Contacts directed at a class scale as ``N_class ** phi`` (Shirreff
        2024), and the draw is renormalised over the classes present so its
        total is unchanged — the aggregate stays frequency-dependent, which is
        what that study measures. The per-class share is therefore
        ``N_c ** (1 + phi)`` normalised, since a class of ``N_c`` eligible
        partners already receives ``N_c`` of the uniform draw's weight.
        """
        power = 1.0 + self.contact_class_exponent
        raw = [float(max(n, 0)) ** power for n in class_counts.values()]
        total = sum(raw)
        if total <= 0.0:
            return [0.0 for _ in raw]
        return [w / total for w in raw]

    def _sample_partners_by_class(
        self,
        shedders: list[tuple[KorkinAgent, float]],
        class_counts: dict[str, int],
        r0_draw: int,
    ) -> tuple[list[tuple[KorkinAgent, float]], int]:
        """Split one contact draw between classes, then sample within each.

        The number of contacts is not touched: ``r0_draw`` is allocated over
        the classes present by ``_class_draw_weights`` and each class's share
        is sampled from that class's own pool by the unchanged hypergeometric
        draw. A class's allocation is capped by its eligible pool exactly as a
        whole-room draw is capped by the room.
        """
        k = max(int(r0_draw), 0)
        weights = self._class_draw_weights(class_counts)
        if k <= 0 or sum(weights) <= 0.0:
            return [], 0
        allocation = self.rng.multinomial(k, weights)
        sampled: list[tuple[KorkinAgent, float]] = []
        drawn = 0
        for (role, n_class), k_class in zip(
            class_counts.items(), allocation, strict=True,
        ):
            class_shedders = [
                (s, sv) for s, sv in shedders if s.role == role
            ]
            partners, n_drawn = self._sample_contact_partners(
                class_shedders, int(n_class) + 1, int(k_class),
            )
            sampled.extend(partners)
            drawn += n_drawn
        return sampled, drawn

    def _pool_class_counts(
        self,
        occupants: Iterable[KorkinAgent],
        target: KorkinAgent,
    ) -> dict[str, int] | None:
        """Eligible partners in a pool by role, or None when there is nothing to divide.

        None keeps the caller on the uniform draw without iterating the pool,
        so the default run does no extra work and consumes no extra RNG.
        """
        if not self._class_directed_contacts:
            return None
        counts: dict[str, int] = {}
        for agent in occupants:
            counts[agent.role] = counts.get(agent.role, 0) + 1
        counts[target.role] = counts.get(target.role, 1) - 1
        present = {role: n for role, n in counts.items() if n > 0}
        # One class present is one class to allocate to: the exponent has
        # nothing to divide, so the pool keeps the uniform draw and its RNG.
        return present if len(present) > 1 else None

    def _seated_partner_sample(
        self,
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        occupants: list[KorkinAgent],
        present_ids: frozenset[int],
        r0_draw: int,
        zone_name: str,
        epoch: int,
        *,
        exclude_floor_ids: frozenset[int] = frozenset(),
    ) -> tuple[list[tuple[KorkinAgent, float]], int] | None:
        """Partners for a diner seated with its table party, or None.

        A diner at its own venue's table splits its contact draw between the
        party present at the table and the rest of the room by
        ``dining_party_contact_share``; the draw itself is unchanged, only who
        it lands on. Anyone without a party in this venue (staff on shift,
        buffet diners) keeps the venue-wide draw, as does every diner when the
        share is 0. Each of the two pools then divides its own share between
        the classes sitting in it, under ``contact_class_exponent``.
        """
        table = self._table_party(zone_name, target, epoch)
        party = table[0] if table is not None else frozenset()
        share = self.dining_party_contact_share
        if not party or share <= 0.0:
            return None
        n_occupants = max(len(occupants), 1)
        n_party = 1 + len(party & present_ids)
        k = max(int(r0_draw), 0)
        if share >= 1.0 or k == 0:
            k_party = k
        else:
            k_party = int(self.rng.binomial(k, share))
        party_shedders = [(s, sv) for s, sv in shedders if s.agent_id in party]
        floor_shedders = [
            (s, sv) for s, sv in shedders
            if s.agent_id not in party and s.agent_id not in exclude_floor_ids
        ]
        n_excluded = len(exclude_floor_ids & present_ids)
        at_table, n_table = self._sample_contact_partners(
            party_shedders, n_party, k_party,
            self._pool_class_counts(
                (a for a in occupants if a.agent_id in party), target,
            ),
        )
        on_floor, n_floor = self._sample_contact_partners(
            floor_shedders,
            max(1, n_occupants - n_party - n_excluded + 1),
            k - k_party,
            self._pool_class_counts(
                (
                    a for a in occupants
                    if a.agent_id not in party
                    and a.agent_id not in exclude_floor_ids
                ),
                target,
            ),
        )
        return at_table + on_floor, n_table + n_floor

    def _hand_contact_transfers(
        self,
        target: KorkinAgent,
        sampled_shedders: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
        cabin_confinement: bool,
        epoch: int,
        *,
        hallway: bool = False,
    ) -> list[tuple[KorkinAgent, float]]:
        """Debit each donor's hand and return what each moved to the recipient.

        The donor's reservoir is finite and shared: N partners in one epoch draw
        down the same pair of hands, so the route cannot deliver more than the
        donor is carrying however many contacts it makes.
        """
        moved: list[tuple[KorkinAgent, float]] = []
        for shedder, _shedding in sampled_shedders:
            donor = shedder.hand_load_by_pathogen.get(pathogen_id, 0.0)
            if donor <= 0.0:
                continue
            fraction = self.rng.uniform(
                *HAND_TO_HAND_TRANSFER_RANGE,
            ) * self._hand_deposit_factor(shedder, pathogen_id)
            if cabin_confinement:
                fraction *= self._cabin_pair_contact_factor(
                    shedder, target, epoch, hallway=hallway,
                )
            amount = min(donor, donor * fraction)
            if amount <= 0.0:
                continue
            shedder.hand_load_by_pathogen[pathogen_id] = donor - amount
            self._hand_partition_add(
                pathogen_id, "internal_host_transfer", amount,
            )
            if _shedding <= 0.0:
                # A zero-shedding donor is a carrier admitted by
                # ``hand_donor_mode='carriers'``: witness the hop.
                self._hand_prov_note(shedder, pathogen_id, "donated_carrier")
                self._hand_carrier_activity_add(
                    pathogen_id, "donate", shedder, amount,
                )
            moved.append((shedder, amount))
        return moved

    def _per_partner_contact_dose(
        self,
        target: KorkinAgent,
        sampled_shedders: list[tuple[KorkinAgent, float]],
        cabin_confinement: bool,
        pathogen_id: str,
        epoch: int,
        *,
        hallway: bool = False,
    ) -> tuple[float, list[tuple[KorkinAgent, float]]]:
        """Compose interpersonal contact through the donor's hand reservoir.

        Hand-mediated close contact -- a handshake is the iconic instance, not the
        only one -- moves a measured fraction of the donor's *hand* load onto the
        recipient's hand, which then reaches the mouth through the same
        hand-to-mouth process the fomite chain uses. Droplet, emesis aerosol,
        fomite and food keep their own pathways and are not folded in here.
        """
        moved = self._hand_contact_transfers(
            target, sampled_shedders, pathogen_id, cabin_confinement, epoch,
            hallway=hallway,
        )
        acquired = sum(amount for _, amount in moved)
        if acquired <= 0.0:
            return 0.0, moved
        hand = target.hand_load_by_pathogen.get(pathogen_id, 0.0)
        target.hand_load_by_pathogen[pathogen_id] = hand + acquired
        self._hand_partition_add(
            pathogen_id, "internal_host_transfer_received", acquired,
        )
        self._hand_prov_note(target, pathogen_id, "acquired")
        if moved:
            donor, _amount = max(moved, key=lambda item: item[1])
            strain_id = (
                donor.hand_strain_by_pathogen.get(pathogen_id)
                or self._resident_strain_id(donor, pathogen_id)
            )
            if strain_id:
                target.hand_strain_by_pathogen[pathogen_id] = strain_id
            source_id = self._biological_source_agent_id(donor, pathogen_id)
            if source_id is not None:
                target.hand_source_agent_by_pathogen[pathogen_id] = source_id
        dose = self._hand_to_mouth_dose(target, epoch, hand + acquired)
        target.hand_load_by_pathogen[pathogen_id] = hand + acquired - dose
        self._hand_partition_add(
            pathogen_id, "sink_mouth_pickup", dose,
        )
        return dose * self._confinement_factor(target), moved

    def _effective_contacts(
        self,
        n_occupants: int,
        agent: KorkinAgent,
        epoch: int,
    ) -> int:
        """Occupancy-scaled contact draw for density_dependent contact_mode.

        contacts ≈ base * (n / ref)^α, optionally multiplied for a food
        employee working its service zone, capped, then Poisson-sampled.
        """
        cfg = self.density_cfg
        ref = max(float(cfg["reference_occupancy"]), 1e-9)
        base = self.clock.amount_per_epoch(float(cfg["base_contacts_per_day"]))
        alpha = float(cfg["exponent"])
        max_c = self.clock.amount_per_epoch(float(cfg["max_contacts_per_day"]))

        raw = base * (max(n_occupants, 0) / ref) ** alpha
        loc = getattr(agent, "current_location", None) or ""
        if self._on_service_duty(agent, loc, epoch):
            raw *= float(cfg.get("crew_contact_multiplier", 1.0))
        raw *= float(self.voyage_contact_multiplier)

        mean_contacts = min(raw, max_c)
        if mean_contacts <= 0.0:
            return 0
        draw = max(0, int(self.rng.poisson(mean_contacts)))
        # In sub-day runs max_contacts caps the mean, not each draw. A
        # per-epoch integer cap would make a daily cap bind 24 times.
        if self.clock.mode == LEGACY_EPOCH_DAY:
            return min(math.ceil(max_c), draw)
        return draw

    def _contact_activity(
        self,
        target: KorkinAgent,
        unit_name: str,
        zone_name: str,
        hallway: bool,
        epoch: int,
    ) -> str:
        """The contact activity a target is in, for one mixing unit (CONTACT-ARCH-01).

        Resolved from state the engine already holds -- the unit the
        architecture placed the target in, the zone's type, the schedule token
        and the duty state -- so role enters through the schedule and the
        duty assignment, not through the role label.
        """
        if hallway:
            return "corridor"
        if unit_name != zone_name:
            return "cabin"
        token = self._scheduled_activity(target, epoch).split(":", 1)[0]
        if token == "Sleep":
            return "cabin"
        if token == "Work":
            # Working is what the schedule says a host is doing, whatever the
            # room is for: a crew member in a Dining zone who is not a food
            # employee on shift there is at work, not at a meal.
            return (
                "work_service"
                if self._on_service_duty(target, zone_name, epoch)
                else "work_other"
            )
        # A meal is a meal wherever it is taken, and a Dining zone is a meal
        # for whoever is in it off `Work` and off `Sleep`.
        if token == "Meal" or self.zone_types.get(zone_name) == "Dining":
            if self._table_party(zone_name, target, epoch) is not None:
                return "dining_table"
            return "dining_venue"
        if token == "Free":
            return "leisure"
        return "other"

    def _activity_contact_draw(
        self,
        target: KorkinAgent,
        unit_name: str,
        zone_name: str,
        hallway: bool,
        epoch: int,
    ) -> int:
        """Contact draw from the declared per-activity rate (CONTACT-ARCH-01)."""
        rates = self.activity_contacts or {}
        activity = self._contact_activity(
            target, unit_name, zone_name, hallway, epoch,
        )
        by_role = rates[activity]
        if target.role not in by_role:
            raise ValueError(
                f"activity_contacts has no rate for role {target.role!r} in "
                f"activity {activity!r}",
            )
        per_hour = by_role[target.role]
        tau = self.activity_saturation_hours.get(activity)
        if tau is None:
            mean = self.clock.amount_per_epoch(per_hour * HOURS_PER_DAY)
        else:
            mean = self._saturated_visit_contacts(target, per_hour, tau)
        mean *= float(self.voyage_contact_multiplier)
        if mean <= 0.0:
            return 0
        return max(0, int(self.rng.poisson(mean)))

    def _saturated_visit_contacts(
        self,
        target: KorkinAgent,
        per_hour: float,
        tau: float,
    ) -> float:
        """Expected new contacts this epoch, *tau* hours into saturation.

        Cumulative contacts over a visit of ``t`` hours are
        ``per_hour * tau * (1 - exp(-t / tau))``; this epoch's share is that
        curve's increment over the hours the epoch spans, from the dwell the
        engine has recorded for the target (CONTACT-ARCH-02).
        """
        dwelt = self.clock.hours_elapsed(target.dwell_epochs)
        span = self.clock.hours_per_epoch
        return per_hour * tau * (
            math.exp(-dwelt / tau) - math.exp(-(dwelt + span) / tau)
        )

    def _draw_contact_multiplier(
        self,
        n_occupants: int,
        target: KorkinAgent,
        epoch: int,
    ) -> int:
        """Return r0_draw for direct contact under the active contact_mode."""
        if self.contact_mode in ("density_dependent", "heterogeneous_zone_dose"):
            return self._effective_contacts(n_occupants, target, epoch)
        mean = self.clock.amount_per_epoch(POLYMOD_CONTACTS_PER_DAY)
        mean *= float(self.voyage_contact_multiplier)
        return max(0, int(self.rng.poisson(mean)))

    def _zone_exposure_sigma(self, zone_name: str) -> float:
        """Log-sigma for within-zone exposure heterogeneity."""
        # Galley / service names: high heterogeneity (plume / sequential contact).
        if "Galley" in zone_name:
            return max(0.0, self.heterogeneous_sigma_service)
        ztype = self.zone_types.get(zone_name, "")
        return max(
            0.0,
            float(
                self.heterogeneous_sigma_by_zone_type.get(
                    ztype,
                    self.heterogeneous_sigma_default,
                ),
            ),
        )

    def _zone_exposure_factor(self, zone_name: str) -> float:
        """Mean-1 lognormal within-zone exposure multiplier.

        Draws ``exp(N(-σ²/2, σ))`` so ``E[factor] = 1`` and the density-
        dependent mean dose is preserved in expectation.
        """
        sigma = self._zone_exposure_sigma(zone_name)
        if sigma <= 0.0:
            return 1.0
        mu = -0.5 * sigma * sigma
        return float(math.exp(self.rng.normal(mu, sigma)))

    def _pathway_direct_contact(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        _events: list[TransmissionEvent],
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Person-to-person transmission via close contact in shared rooms.

        A ``Cabin_Corridor`` is not one room. Its occupants meet their own
        cabin at full strength (one compartment per stateroom) and the rest of
        the corridor only as the hallway residual, scaled by
        ``corridor_direct_contact_factor`` and excluding cabin mates already
        met inside.

        A table-service dining room is one room, but a seated diner's contact
        draw lands on its own table party by ``dining_party_contact_share``
        (``_seated_partner_sample``, ``per_partner_contact`` mode only).

        Within whichever pool a target draws from, ``contact_class_exponent``
        sets how the same draw divides between the classes in it: 0, the
        default, is the uniform draw this model has always made.
        """
        for unit_name, occupants, hallway in self._direct_contact_units(
            zone_occupants,
        ):
            self._direct_contact_unit(
                epoch, unit_name, occupants, hallway, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, profile, ledger,
            )

    def _direct_contact_units(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
    ) -> list[tuple[str, list[KorkinAgent], bool]]:
        """Mixing units for direct contact: (name, occupants, is_hallway)."""
        units: list[tuple[str, list[KorkinAgent], bool]] = []
        for zone_name, occupants in zone_occupants.items():
            if self.zone_types.get(zone_name) != "Cabin_Corridor":
                units.append((zone_name, occupants, False))
                continue
            cabins = self._cabin_compartments({zone_name: occupants})
            units.extend(
                (key, members, False)
                for key, members in cabins.items()
                if len(members) > 1
            )
            units.append((zone_name, occupants, True))
        return units

    @staticmethod
    def _hallway_shedders(
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        *,
        transiting_ids: set[int] | None = None,
    ) -> list[tuple[KorkinAgent, float]]:
        """Shedders a target can meet in the corridor: non-mates plus transiting roommates."""
        target_transit = (
            transiting_ids is not None and target.agent_id in transiting_ids
        )
        return [
            (s, sv) for s, sv in shedders
            if (
                s.agent_id not in target.cabin_mate_ids
                or (
                    target_transit
                    and transiting_ids is not None
                    and s.agent_id in transiting_ids
                )
            )
        ]

    def _hallway_shedders_at(
        self,
        target: KorkinAgent,
        shedders: list[tuple[KorkinAgent, float]],
        epoch: int,
    ) -> list[tuple[KorkinAgent, float]]:
        """Epoch-aware hallway shedders admitting transiting roommates."""
        transiting_ids: set[int] | None = None
        if self._transit_egress_fraction(target, epoch) > 0.0:
            transiting_ids = {target.agent_id}
            transiting_ids.update(
                s.agent_id for s, _ in shedders
                if self._transit_egress_fraction(s, epoch) > 0.0
            )
        return self._hallway_shedders(
            target, shedders, transiting_ids=transiting_ids,
        )

    def _direct_contact_unit(
        self,
        epoch: int,
        unit_name: str,
        occupants: list[KorkinAgent],
        hallway: bool,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Direct-contact doses for every susceptible in one mixing unit."""
        use_het = self.contact_mode == "heterogeneous_zone_dose"
        use_partner = self.contact_mode == "per_partner_contact"
        shedders = self._get_shedders(occupants, pathogen_id, profile)
        donors = self._get_hand_donors(occupants, shedders, pathogen_id)
        susceptible = self._get_susceptible(occupants, pathogen_id)
        if not donors or not susceptible:
            return

        zone_name = self.compartment_parent(unit_name)
        total_shedding = sum(sv for _, sv in shedders)
        shedder_ids = [s.agent_id for s, _ in shedders]
        n_occupants = max(len(occupants), 1)
        zone_dc_factor = self._direct_contact_zone_factor(unit_name)
        cabin_confinement = self._zone_has_cabin_confinement(
            zone_name, shedders, susceptible,
        )
        zone_mix = (
            None if cabin_confinement
            else self._shedder_mix(shedders, pathogen_id)
        )
        present_ids = frozenset(a.agent_id for a in occupants)
        ctx = _ContactUnitCtx(
            epoch=epoch,
            unit_name=unit_name,
            zone_name=zone_name,
            hallway=hallway,
            occupants=occupants,
            shedders=shedders,
            donors=donors,
            shedder_ids=shedder_ids,
            total_shedding=total_shedding,
            n_occupants=n_occupants,
            present_ids=present_ids,
            cabin_confinement=cabin_confinement,
            zone_mix=zone_mix,
            zone_dc_factor=zone_dc_factor,
            use_partner=use_partner,
            by_activity=use_partner and self.activity_contacts is not None,
            use_het=use_het,
            pathogen_id=pathogen_id,
        )

        ordered_targets = sorted(susceptible, key=lambda a: a.agent_id)
        if use_partner:
            self._direct_contact_unit_partner(
                ctx, ordered_targets, agent_doses, matrix,
                agent_pathway_doses, ledger,
            )
            return
        for target in ordered_targets:
            r0_draw = self._contact_count_draw(ctx, target)
            dose, moved, sampled_shedders, n_contacts = (
                self._direct_contact_target_dose(ctx, target, r0_draw)
            )
            self._book_direct_contact_target(
                ctx, target, dose, r0_draw, moved, sampled_shedders,
                n_contacts, agent_doses, matrix, agent_pathway_doses, ledger,
            )

    def _partition_seated_dining(
        self,
        occupants: list[KorkinAgent],
        zone_name: str,
        epoch: int,
    ) -> tuple[frozenset[int], list[KorkinAgent]]:
        """Return (seated_diner_ids, dining_staff) for a seated dining room."""
        seated: set[int] = set()
        staff: list[KorkinAgent] = []
        for agent in occupants:
            table = self._table_party(zone_name, agent, epoch)
            if table is not None and table[0]:
                seated.add(agent.agent_id)
            elif agent.role == "crew":
                staff.append(agent)
        return frozenset(seated), staff

    def _dining_server_contacts(
        self,
        ctx: _ContactUnitCtx,
    ) -> tuple[
        dict[int, tuple[int, list[tuple[KorkinAgent, float]], int]],
        dict[int, list[tuple[KorkinAgent, float]]],
        dict[int, int],
        frozenset[int],
    ]:
        """Build undirected server<->seated-diner edges in dining zones (ADV-016).

        Seated diners under ``dining_party_contact_share > 0`` restrict
        diner-to-diner contacts to their table party, which previously made
        ``crew -> pax`` contacts zero while dining staff sampled passengers
        freely (``pax -> crew`` > 0). Realizing each server's room draw as
        undirected bipartite edges makes ``crew -> pax`` and ``pax -> crew``
        strictly reciprocal while keeping cross-table diner sealing intact.
        """
        if (
            ctx.hallway
            or self.dining_party_contact_share <= 0.0
            or self.zone_types.get(ctx.zone_name) != "Dining"
        ):
            return {}, {}, {}, frozenset()
        seated_ids, staff = self._partition_seated_dining(
            ctx.occupants, ctx.zone_name, ctx.epoch,
        )
        if not seated_ids or not staff:
            return {}, {}, {}, frozenset()
        staff_ids = frozenset(a.agent_id for a in staff)
        donor_by_id = {d.agent_id: (d, sv) for d, sv in ctx.donors}
        staff_sampled: dict[int, tuple[int, list[tuple[KorkinAgent, float]], int]] = {}
        server_donors_for_diner: dict[int, list[tuple[KorkinAgent, float]]] = {}
        server_count_for_diner: dict[int, int] = {}
        ordered_occ = sorted(ctx.occupants, key=lambda a: a.agent_id)
        for server in sorted(staff, key=lambda a: a.agent_id):
            r0_srv = self._contact_count_draw(ctx, server)
            others = [(a, 1.0) for a in ordered_occ if a.agent_id != server.agent_id]
            chosen, n_srv = self._sample_contact_partners(
                others, ctx.n_occupants, r0_srv,
                self._pool_class_counts(ordered_occ, server),
            )
            srv_donors = [
                donor_by_id[a.agent_id] for a, _ in chosen
                if a.agent_id in donor_by_id
            ]
            staff_sampled[server.agent_id] = (r0_srv, srv_donors, n_srv)
            srv_donor_entry = donor_by_id.get(server.agent_id)
            for partner, _ in chosen:
                if partner.agent_id not in seated_ids:
                    continue
                server_count_for_diner[partner.agent_id] = (
                    server_count_for_diner.get(partner.agent_id, 0) + 1
                )
                if srv_donor_entry is not None:
                    server_donors_for_diner.setdefault(
                        partner.agent_id, [],
                    ).append(srv_donor_entry)
        return (
            staff_sampled,
            server_donors_for_diner,
            server_count_for_diner,
            staff_ids,
        )

    def _propose_hand_transfers(
        self,
        target: KorkinAgent,
        sampled_shedders: list[tuple[KorkinAgent, float]],
        donor_hand0: dict[int, float],
        pathogen_id: str,
        cabin_confinement: bool,
        epoch: int,
        *,
        hallway: bool = False,
    ) -> list[tuple[KorkinAgent, float, float]]:
        """Propose per-donor hand transfers against pre-epoch snapshots (ADV-016)."""
        proposals: list[tuple[KorkinAgent, float, float]] = []
        for shedder, shedding in sampled_shedders:
            donor = donor_hand0.get(shedder.agent_id, 0.0)
            if donor <= 0.0:
                continue
            fraction = self.rng.uniform(
                *HAND_TO_HAND_TRANSFER_RANGE,
            ) * self._hand_deposit_factor(shedder, pathogen_id)
            if cabin_confinement:
                fraction *= self._cabin_pair_contact_factor(
                    shedder, target, epoch, hallway=hallway,
                )
            amount = min(donor, donor * fraction)
            if amount > 0.0:
                proposals.append((shedder, shedding, amount))
        return proposals

    def _sample_partner_target(
        self,
        ctx: _ContactUnitCtx,
        target: KorkinAgent,
        ordered_donors: list[tuple[KorkinAgent, float]],
        staff_sampled: dict[int, tuple[int, list[tuple[KorkinAgent, float]], int]],
        server_donors_for_diner: dict[int, list[tuple[KorkinAgent, float]]],
        server_count_for_diner: dict[int, int],
        staff_ids: frozenset[int],
    ) -> tuple[int, list[tuple[KorkinAgent, float]], int]:
        """Sample partners for one target in per-partner direct-contact mode."""
        pre = staff_sampled.get(target.agent_id)
        if pre is not None:
            return pre
        r0_draw = self._contact_count_draw(ctx, target)
        donors = [d for d in ordered_donors if d[0].agent_id != target.agent_id]
        seated = self._seated_partner_sample(
            target, donors, ctx.occupants, ctx.present_ids,
            r0_draw, ctx.zone_name, ctx.epoch,
            exclude_floor_ids=staff_ids,
        )
        if seated is not None:
            sampled, n_contacts = seated
            extra = server_donors_for_diner.get(target.agent_id)
            if extra:
                sampled = sampled + extra
            n_contacts += server_count_for_diner.get(target.agent_id, 0)
        else:
            sampled, n_contacts = self._sample_contact_partners(
                donors, ctx.n_occupants, r0_draw,
                self._pool_class_counts(ctx.occupants, target),
            )
        if ctx.hallway:
            sampled = self._hallway_shedders_at(target, sampled, ctx.epoch)
        return r0_draw, sampled, n_contacts

    def _direct_contact_unit_partner(
        self,
        ctx: _ContactUnitCtx,
        ordered_targets: list[KorkinAgent],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Simultaneous, order-independent partner-mode hand transfers (ADV-016)."""
        ordered_donors = sorted(ctx.donors, key=lambda d: d[0].agent_id)
        donor_by_id = {d.agent_id: d for d, _ in ordered_donors}
        donor_hand0 = {
            d.agent_id: d.hand_load_by_pathogen.get(ctx.pathogen_id, 0.0)
            for d, _ in ordered_donors
        }
        donor_strain0 = {
            d.agent_id: (
                d.hand_strain_by_pathogen.get(ctx.pathogen_id)
                or self._resident_strain_id(d, ctx.pathogen_id)
            )
            for d, _ in ordered_donors
        }
        donor_source0 = {
            d.agent_id: self._biological_source_agent_id(d, ctx.pathogen_id)
            for d, _ in ordered_donors
        }
        (
            staff_sampled,
            server_donors_for_diner,
            server_count_for_diner,
            staff_ids,
        ) = self._dining_server_contacts(ctx)

        # Pass 1: collect proposals against immutable pre-epoch donor snapshots.
        target_plans: list[
            tuple[
                KorkinAgent,
                int,
                list[tuple[KorkinAgent, float]],
                int,
                list[tuple[KorkinAgent, float, float]],
            ]
        ] = []
        total_req: dict[int, float] = {}
        for target in ordered_targets:
            r0_draw, sampled, n_contacts = self._sample_partner_target(
                ctx, target, ordered_donors, staff_sampled,
                server_donors_for_diner, server_count_for_diner, staff_ids,
            )
            proposals = self._propose_hand_transfers(
                target, sampled, donor_hand0,
                ctx.pathogen_id, ctx.cabin_confinement, ctx.epoch,
                hallway=ctx.hallway,
            )
            for shedder, _sv, amt in proposals:
                total_req[shedder.agent_id] = (
                    total_req.get(shedder.agent_id, 0.0) + amt
                )
            target_plans.append((target, r0_draw, sampled, n_contacts, proposals))

        # Pass 2: proportional donor scaling so total debits never exceed hand0.
        donor_scale: dict[int, float] = {}
        for d_id, req in total_req.items():
            h0 = donor_hand0.get(d_id, 0.0)
            if req > h0 and h0 > 0.0:
                donor_scale[d_id] = h0 / req
                debited = h0
            else:
                donor_scale[d_id] = 1.0
                debited = min(h0, req)
            donor_by_id[d_id].hand_load_by_pathogen[ctx.pathogen_id] = max(
                0.0, h0 - debited,
            )

        # Pass 3: credit each recipient and book hand-to-mouth doses using
        # starting-epoch donor lineages so simultaneous transfers never leak
        # newly credited lineages onto outgoing transfers.
        for target, r0_draw, sampled, n_contacts, proposals in target_plans:
            dose, moved = self._credit_partner_target(
                ctx, target, proposals, donor_scale, donor_strain0, donor_source0,
            )
            self._book_direct_contact_target(
                ctx, target, dose, r0_draw, moved, sampled,
                n_contacts, agent_doses, matrix, agent_pathway_doses, ledger,
                donor_strain0=donor_strain0,
                donor_source0=donor_source0,
            )

    def _partner_shedder_mix(
        self,
        moved: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
        donor_strain0: dict[int, str | None] | None,
        donor_source0: dict[int, int | None] | None = None,
    ) -> EmissionMix | None:
        """Emission mix for simultaneous hand transfers using starting donor lineages."""
        if self.strain_registry is None:
            return None
        if donor_strain0 is None:
            return self._shedder_mix(moved, pathogen_id, direct_shedding=False)
        contributions: list[EmissionContribution] = []
        for agent, emitted in moved:
            source_id = self._biological_source_agent_id(
                agent, pathogen_id, donor_source0,
            )
            shares = agent.strain_shedding_shares(
                pathogen_id, self.pathogen_profiles.get(pathogen_id, {}),
            )
            if shares:
                items = [(sid, emitted * share) for sid, share in shares.items()]
            else:
                sid = (
                    donor_strain0.get(agent.agent_id)
                    or self._resident_strain_id(agent, pathogen_id)
                    or UNRESOLVED_STRAIN
                )
                items = [(sid, emitted)]
            for strain_id, mass in items:
                contributions.append(EmissionContribution(
                    strain_id=strain_id,
                    source_agent_id=source_id,
                    emitted=mass,
                    transmissibility=self._transmissibility(strain_id),
                ))
        return build_emission_mix(contributions)

    def _credit_partner_target(
        self,
        ctx: _ContactUnitCtx,
        target: KorkinAgent,
        proposals: list[tuple[KorkinAgent, float, float]],
        donor_scale: dict[int, float],
        donor_strain0: dict[int, str | None] | None = None,
        donor_source0: dict[int, int | None] | None = None,
    ) -> tuple[float, list[tuple[KorkinAgent, float]]]:
        """Apply scaled donor transfers to one recipient and draw mouth dose."""
        pid = ctx.pathogen_id
        moved: list[tuple[KorkinAgent, float]] = []
        for shedder, shedding, raw_amt in proposals:
            amount = raw_amt * donor_scale.get(shedder.agent_id, 1.0)
            if amount <= 0.0:
                continue
            self._hand_partition_add(pid, "internal_host_transfer", amount)
            if shedding <= 0.0:
                self._hand_prov_note(shedder, pid, "donated_carrier")
                self._hand_carrier_activity_add(pid, "donate", shedder, amount)
            moved.append((shedder, amount))
        acquired = sum(amount for _, amount in moved)
        if acquired <= 0.0:
            return 0.0, moved
        hand = target.hand_load_by_pathogen.get(pid, 0.0)
        target.hand_load_by_pathogen[pid] = hand + acquired
        self._hand_partition_add(
            pid, "internal_host_transfer_received", acquired,
        )
        self._hand_prov_note(target, pid, "acquired")
        donor, _amount = max(moved, key=lambda item: item[1])
        strain_id = (
            donor_strain0.get(donor.agent_id)
            if donor_strain0 is not None
            else (
                donor.hand_strain_by_pathogen.get(pid)
                or self._resident_strain_id(donor, pid)
            )
        )
        if strain_id:
            target.hand_strain_by_pathogen[pid] = strain_id
        source_id = self._biological_source_agent_id(donor, pid, donor_source0)
        if source_id is not None:
            target.hand_source_agent_by_pathogen[pid] = source_id
        dose = self._hand_to_mouth_dose(target, ctx.epoch, hand + acquired)
        target.hand_load_by_pathogen[pid] = hand + acquired - dose
        self._hand_partition_add(pid, "sink_mouth_pickup", dose)
        return dose * self._confinement_factor(target), moved

    def _book_direct_contact_target(
        self,
        ctx: _ContactUnitCtx,
        target: KorkinAgent,
        dose: float,
        r0_draw: int,
        moved: list[tuple[KorkinAgent, float]],
        sampled_shedders: list[tuple[KorkinAgent, float]],
        n_contacts: int,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
        donor_strain0: dict[int, str | None] | None = None,
        donor_source0: dict[int, int | None] | None = None,
    ) -> None:
        """Scale, attribute, accumulate, and log one direct-contact target."""
        dose *= self.direct_contact_scalar
        dose *= ctx.zone_dc_factor
        exposure_factor = 1.0
        if ctx.use_het:
            exposure_factor = self._zone_exposure_factor(ctx.zone_name)
            dose *= exposure_factor
        mix = (
            self._partner_shedder_mix(
                moved, ctx.pathogen_id, donor_strain0, donor_source0,
            )
            if ctx.use_partner
            else self._direct_contact_mix(
                target, sampled_shedders, ctx.pathogen_id,
                ctx.zone_mix, ctx.epoch,
            )
        )
        dose = self._accumulate(
            target.agent_id, "direct_contact", dose,
            agent_doses, agent_pathway_doses,
            attribution(ledger, mix),
        )
        self._record_shared_room_exposure(
            ctx, matrix, target, dose, r0_draw, moved, n_contacts,
            exposure_factor,
        )

    def _contact_count_draw(
        self,
        ctx: _ContactUnitCtx,
        target: KorkinAgent,
    ) -> int:
        """The r0_draw for one target under the active contact mode."""
        if ctx.by_activity:
            return self._activity_contact_draw(
                target, ctx.unit_name, ctx.zone_name, ctx.hallway, ctx.epoch,
            )
        return self._draw_contact_multiplier(
            ctx.n_occupants, target, ctx.epoch,
        )

    def _direct_contact_target_dose(
        self,
        ctx: _ContactUnitCtx,
        target: KorkinAgent,
        r0_draw: int,
    ) -> tuple[
        float,
        list[tuple[KorkinAgent, float]],
        list[tuple[KorkinAgent, float]],
        int,
    ]:
        """Unit dose for one target; also the partners actually contacted."""
        moved: list[tuple[KorkinAgent, float]] = []
        n_contacts = r0_draw
        # A contact draw pairs the target with someone else; exclude self
        # from the direct-contact donor pool under sole active ``carriers``
        # relay physics (ADV-038).
        donors = [
            donor for donor in ctx.donors
            if donor[0].agent_id != target.agent_id
        ]
        sampled_shedders = donors
        if ctx.use_partner:
            seated = self._seated_partner_sample(
                target, donors, ctx.occupants, ctx.present_ids,
                r0_draw, ctx.zone_name, ctx.epoch,
            )
            sampled_shedders, n_contacts = (
                seated if seated is not None
                else self._sample_contact_partners(
                    donors, ctx.n_occupants, r0_draw,
                    self._pool_class_counts(ctx.occupants, target),
                )
            )
            if ctx.hallway:
                sampled_shedders = self._hallway_shedders_at(
                    target, sampled_shedders, ctx.epoch,
                )
            dose, moved = self._per_partner_contact_dose(
                target, sampled_shedders, ctx.cabin_confinement,
                ctx.pathogen_id, ctx.epoch, hallway=ctx.hallway,
            )
        else:
            unit_shedders = donors
            unit_shedding = ctx.total_shedding
            if ctx.hallway:
                unit_shedders = self._hallway_shedders_at(
                    target, donors, ctx.epoch,
                )
                unit_shedding = sum(sv for _, sv in unit_shedders)
            dose = self._direct_contact_dose(
                target, unit_shedders, unit_shedding, ctx.n_occupants,
                r0_draw, ctx.cabin_confinement, ctx.pathogen_id, ctx.epoch,
                hallway=ctx.hallway,
            )
        return dose, moved, sampled_shedders, n_contacts

    def _record_shared_room_exposure(
        self,
        ctx: _ContactUnitCtx,
        matrix: ContactTracingMatrix,
        target: KorkinAgent,
        dose: float,
        r0_draw: int,
        moved: list[tuple[KorkinAgent, float]],
        n_contacts: int,
        exposure_factor: float,
    ) -> None:
        """Append one target's direct-contact exposure record to the matrix."""
        rec: dict[str, Any] = {
            "target_id": target.agent_id,
            "zone": ctx.zone_name,
            "source_ids": ctx.shedder_ids,
            "pathogen_id": ctx.pathogen_id,
            "dose": float(dose),
            "occupant_count": len(ctx.occupants),
            "r0_draw": r0_draw,
        }
        if ctx.unit_name != ctx.zone_name:
            rec["compartment"] = ctx.unit_name
        if ctx.use_partner:
            rec["source_ids"] = [
                shedder.agent_id for shedder, _ in moved
            ]
            rec["n_contacts"] = n_contacts
        if ctx.use_het:
            rec["zone_exposure_factor"] = float(exposure_factor)
        matrix.shared_room_exposures.append(rec)

    # ── Pathway 2: Short-Range Droplet ───────────────────────────────

    def _pathway_droplet(
        self,
        _epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        _events: list[TransmissionEvent],
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
        agent_coop_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """Immediate aerosol exposure from shedders sharing the same air.

        The unit of air is the zone, except under ``cabin_air_mode:
        cabin_compartment``, where a Cabin_Corridor's occupants breathe the
        stateroom they share. The drift route reads the transported pools
        after the short-range route has credited each emitting unit.
        """
        near_field_on = self._near_field_admits(profile)
        emission_fraction = self._droplet_emission_fraction(profile)
        for unit_name, occupants in self._cabin_air_units(zone_occupants).items():
            shedders = self._get_shedders(occupants, pathogen_id, profile)
            susceptible = self._get_susceptible(occupants, pathogen_id)
            if not shedders or not susceptible:
                continue
            self._droplet_unit_doses(
                _epoch, unit_name, shedders, susceptible,
                agent_doses, matrix, agent_pathway_doses,
                pathogen_id, ledger,
                near_field_on=near_field_on,
                emission_fraction=emission_fraction,
                agent_coop_doses=agent_coop_doses,
                occupants=occupants,
            )
        self._apply_droplet_corridor_egress(
            _epoch, zone_occupants, agent_doses, matrix,
            agent_pathway_doses, pathogen_id, profile, ledger,
            near_field_on=near_field_on,
            emission_fraction=emission_fraction,
            agent_coop_doses=agent_coop_doses,
        )

    def _apply_droplet_corridor_egress(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict[str, Any] | None,
        ledger: StrainDoseLedger | None,
        *,
        near_field_on: bool,
        emission_fraction: float,
        agent_coop_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """Apply 1/6 h corridor egress droplet doses without U->U double counting."""
        for corridor_name, egress_occ in self._corridor_egress_occupants(
            zone_occupants, epoch,
        ).items():
            transiting = [
                a for a in egress_occ
                if self._fomite_transit_corridor_active(a, corridor_name, epoch)
            ]
            transiting_ids = {a.agent_id for a in transiting}
            unconfined = [a for a in egress_occ if a.agent_id not in transiting_ids]
            pairs = (
                (
                    self._get_shedders(transiting, pathogen_id, profile),
                    self._get_susceptible(egress_occ, pathogen_id),
                ),
                (
                    self._get_shedders(unconfined, pathogen_id, profile),
                    self._get_susceptible(transiting, pathogen_id),
                ),
            )
            for shedders, susceptible in pairs:
                if not shedders or not susceptible:
                    continue
                self._droplet_unit_doses(
                    epoch, corridor_name, shedders, susceptible,
                    agent_doses, matrix, agent_pathway_doses,
                    pathogen_id, ledger,
                    near_field_on=near_field_on,
                    emission_fraction=emission_fraction,
                    agent_coop_doses=agent_coop_doses,
                    occupants=egress_occ,
                    corridor_egress=True,
                )

    def _droplet_unit_doses(
        self,
        epoch: int,
        unit_name: str,
        shedders: list[tuple[KorkinAgent, float]],
        susceptible: list[KorkinAgent],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
        *,
        near_field_on: bool,
        emission_fraction: float,
        agent_coop_doses: dict[int, dict[str, float]] | None = None,
        occupants: list[KorkinAgent] | None = None,
        corridor_egress: bool = False,
    ) -> None:
        """One air unit's shedders dosing its own susceptibles."""
        n_occupants = len(occupants) if occupants else 0
        zone_name = self.compartment_parent(unit_name)
        emitted_shedders = [
            (
                shedder,
                sv
                * (1.0 if corridor_egress else self.confinement_emission_factor(shedder))
                * self._unit_dwell_weight(
                    shedder, unit_name, epoch, corridor_egress=corridor_egress,
                ),
            )
            for shedder, sv in shedders
        ]
        # AERO-SPLIT-01: under the partition the room pool receives only the
        # declared far-field share; the near share reaches the unit's
        # susceptibles through the partner-bounded plume alone. Profiles the
        # near-field gate excludes keep the whole pool share here (an
        # emesis-conditioned arm's continuous emission is zero independently).
        pool_share = (
            self.droplet_field_split.far_field_share if near_field_on else 1.0
        )
        total_aerosol = (
            sum(
                emitted * emission_fraction
                for _, emitted in emitted_shedders
            )
            * pool_share
        )

        self.aerosol_pools[zone_name] = (
            self.aerosol_pools.get(zone_name, 0.0) + total_aerosol
        )
        self.aerosol_pools_by_pathogen.setdefault(
            pathogen_id, {},
        )[zone_name] = (
            self.aerosol_pools_by_pathogen.get(pathogen_id, {}).get(
                zone_name, 0.0,
            )
            + total_aerosol
        )

        in_compartment = self._is_cabin_compartment(unit_name)
        volume = self._air_unit_volume(unit_name)
        concentration = total_aerosol / max(volume, 1.0)
        shedder_ids = [s.agent_id for s, _ in shedders]
        vent_factor = self._aerosol_ventilation_factor(zone_name)
        residence = self._room_air_residence_factor(unit_name)
        mix = self._shedder_mix(emitted_shedders, pathogen_id)
        pool_recipients: frozenset[int] | None = None
        pool_aerosol_by_target: dict[int, float] | None = None
        pool_source_aerosol_by_target: dict[int, dict[int, float]] | None = None
        # ADV-051: Private staterooms (in_compartment) are universally exempt
        # from personal exposure_cap budgets; public venues attribute each
        # shedder's far-field aerosol individually for O(S) scaling (ADV-012).
        if (
            self._exposure_cap_active
            and total_aerosol > 0.0
            and not in_compartment
        ):
            pool_source_aerosol_by_target = {}
            pool_aerosol_by_target = self._exposure_cap_target_aerosol(
                [
                    (shedder, unit_name, zone_name, emitted)
                    for shedder, emitted in emitted_shedders
                    if emitted > 0.0
                ],
                susceptible,
                epoch,
                pathogen_id,
                emission_fraction=emission_fraction,
                pool_share=pool_share,
                source_aerosol_by_target=pool_source_aerosol_by_target,
            )
            pool_recipients = frozenset(pool_aerosol_by_target)
        st = _DropletUnitState(
            epoch=epoch,
            unit_name=unit_name,
            zone_name=zone_name,
            shedders=shedders,
            emitted_shedders=emitted_shedders,
            shedder_ids=shedder_ids,
            pathogen_id=pathogen_id,
            n_occupants=n_occupants,
            volume=volume,
            concentration=concentration,
            total_aerosol=total_aerosol,
            vent_factor=vent_factor,
            residence=residence,
            mix=mix,
            emission_fraction=emission_fraction,
            pool_share=pool_share,
            near_field_on=near_field_on,
            in_compartment=in_compartment,
            pool_recipients=pool_recipients,
            pool_aerosol_by_target=pool_aerosol_by_target,
            pool_source_aerosol_by_target=pool_source_aerosol_by_target,
            occupants=tuple(occupants) if occupants else (),
            present_ids=(
                frozenset(a.agent_id for a in occupants)
                if occupants
                else frozenset()
            ),
            corridor_egress=corridor_egress,
            shedder_weights=(
                self._shedder_emission_weights(emitted_shedders)
                or self._shedder_emission_weights(shedders)
            ),
            **self._droplet_server_proximity_kwargs(
                near_field_on, occupants, shedders, unit_name, zone_name, epoch,
            ),
        )

        for target in susceptible:
            addback_sources: dict[int, float] = {}
            near_sources: dict[int, float] = {}
            dose, near_dose, pool_dose, addback_dose = (
                self._droplet_target_dose(
                    st, target,
                    addback_source_doses=addback_sources,
                    near_source_doses=near_sources,
                )
            )
            source_attribution = attribution(ledger, st.mix)
            dose = self._accumulate(
                target.agent_id, "droplet", dose,
                agent_doses, agent_pathway_doses,
                source_attribution,
            )
            source_weights = self._droplet_source_weights(
                st, target, pool_dose, addback_sources, near_sources,
            )
            self._record_droplet_exposure(
                st, matrix, target, dose, near_dose,
                source_weights=source_weights,
            )
            self._record_droplet_coop_dose(
                agent_coop_doses, st, target.agent_id, source_attribution,
                pool_dose, near_dose, addback_dose,
            )

    def _droplet_server_proximity_kwargs(
        self,
        near_field_on: bool,
        occupants: list[KorkinAgent] | None,
        shedders: list[tuple[KorkinAgent, float]],
        unit_name: str,
        zone_name: str,
        epoch: int,
    ) -> dict[str, Any]:
        if not (near_field_on and occupants):
            return {}
        prox, staff_ids = self._dining_server_proximity(
            occupants, shedders, unit_name, zone_name, epoch,
        )
        return {"server_proximity_by_diner": prox, "dining_staff_ids": staff_ids}

    @staticmethod
    def _record_droplet_coop_dose(
        agent_coop_doses: dict[int, dict[str, float]] | None,
        st: _DropletUnitState,
        target_id: int,
        source_attribution: Any,
        pool_dose: float,
        near_dose: float,
        addback_dose: float,
    ) -> None:
        if agent_coop_doses is None:
            return
        emission = (
            source_attribution.emission_factor
            if source_attribution is not None else 1.0
        )
        slot = agent_coop_doses.setdefault(target_id, {})
        pool_cls = "wet" if st.in_compartment else "dry"
        slot[pool_cls] = slot.get(pool_cls, 0.0) + pool_dose * emission
        slot["wet"] = slot.get("wet", 0.0) + (addback_dose + near_dose) * emission

    def _droplet_target_dose(
        self,
        st: _DropletUnitState,
        target: KorkinAgent,
        *,
        addback_source_doses: dict[int, float] | None = None,
        near_source_doses: dict[int, float] | None = None,
    ) -> tuple[float, float, float, float]:
        """Pooled-air plus near-field dose for one target, with the parts.

        Returns ``(dose, near_dose, pool_dose, addback_dose)`` — the
        pooled corridor/compartment term and the cabin-mate addback
        separately, so the cooperative arm can class the pool term by
        whether the emitting unit is a compartment (wet) or a corridor
        (dry) without reconstructing it downstream.
        """
        if st.pool_aerosol_by_target is not None:
            target_aerosol = st.pool_aerosol_by_target.get(target.agent_id, 0.0)
            conc = target_aerosol / max(st.volume, 1.0)
        else:
            conc = st.concentration
        dose = conc * self.inhaled_air_volume_m3_per_epoch
        dose *= self.droplet_scalar
        dose *= st.vent_factor
        dose *= st.residence
        target_factor = (
            1.0 if st.corridor_egress else self._confinement_factor(target)
        )
        presence = (
            1.0 if st.corridor_egress else self._cabin_presence_share(target, st.epoch)
        )
        dwell_frac = self._unit_dwell_weight(
            target, st.unit_name, st.epoch, corridor_egress=st.corridor_egress,
        )
        dose *= target_factor
        dose *= presence
        dose *= dwell_frac
        if (
            st.pool_aerosol_by_target is None
            and st.pool_recipients is not None
            and target.agent_id not in st.pool_recipients
        ):
            dose = 0.0
        pool_dose = dose
        if not st.corridor_egress:
            dose += self._cabin_mate_droplet_addback(
                target, st.shedders, st.volume, st.vent_factor, target_factor,
                st.emission_fraction * st.pool_share, st.epoch, st.residence,
                target_dwell_frac=dwell_frac,
                source_doses=addback_source_doses,
            )
        addback_dose = dose - pool_dose
        near_dose = (
            self._droplet_near_dose(
                st, target, target_factor, source_doses=near_source_doses,
            )
            * dwell_frac
        )
        if near_source_doses:
            for sid in list(near_source_doses):
                scaled = near_source_doses[sid] * dwell_frac
                if scaled > 0.0:
                    near_source_doses[sid] = scaled
                else:
                    del near_source_doses[sid]
        dose += near_dose
        return dose, near_dose, pool_dose, addback_dose

    def _droplet_near_dose(
        self,
        st: _DropletUnitState,
        target: KorkinAgent,
        target_factor: float,
        *,
        source_doses: dict[int, float] | None = None,
    ) -> float:
        """The near-field dose term, 0.0 when the profile gate excludes it."""
        if not st.near_field_on:
            return 0.0
        proximity_ids = self._proximity_shedder_ids(
            target, st.shedders, st.n_occupants,
            st.unit_name, st.zone_name, st.epoch,
            occupants=st.occupants,
            present_ids=st.present_ids,
            server_proximity_by_diner=st.server_proximity_by_diner,
            dining_staff_ids=st.dining_staff_ids,
        )
        return self._near_field_droplet_dose(
            st.zone_name, target, st.emitted_shedders, st.volume,
            target_factor, st.emission_fraction, st.epoch,
            proximity_ids=proximity_ids,
            near_share=self.droplet_field_split.near_field_share,
            corridor_egress=st.corridor_egress,
            source_doses=source_doses,
        )

    @staticmethod
    def _add_positive_source_weights(
        weights: dict[int, float],
        source_map: dict[int, float],
        scale: float = 1.0,
    ) -> None:
        """Accumulate positive per-source contributions scaled by ``scale``."""
        for sid, contrib in source_map.items():
            if contrib > 0.0:
                weights[sid] = weights.get(sid, 0.0) + contrib * scale

    @staticmethod
    def _droplet_source_weights(
        st: _DropletUnitState,
        target: KorkinAgent,
        pool_dose: float,
        addback_sources: dict[int, float],
        near_sources: dict[int, float],
    ) -> dict[int, float]:
        """Combine far-field pool, cabinmate addback, and near-field per-source doses."""
        weights: dict[int, float] = {}
        if pool_dose > 0.0:
            pool_shares = (
                st.pool_source_aerosol_by_target.get(target.agent_id, {})
                if st.pool_source_aerosol_by_target is not None
                else st.shedder_weights
            )
            pool_total = sum(pool_shares.values())
            if pool_total > 0.0:
                TransmissionCore._add_positive_source_weights(
                    weights, pool_shares, pool_dose / pool_total,
                )
        TransmissionCore._add_positive_source_weights(weights, addback_sources)
        TransmissionCore._add_positive_source_weights(weights, near_sources)
        return weights

    def _record_droplet_exposure(
        self,
        st: _DropletUnitState,
        matrix: ContactTracingMatrix,
        target: KorkinAgent,
        dose: float,
        near_dose: float,
        *,
        source_weights: dict[int, float] | None = None,
    ) -> None:
        """Append one target's droplet exposure record to the matrix."""
        exposure: dict[str, Any] = {
            "target_id": target.agent_id,
            "zone": st.zone_name,
            "source_ids": st.shedder_ids,
            "pathogen_id": st.pathogen_id,
            "dose": float(dose),
            "aerosol_mass": float(st.total_aerosol),
            "concentration_per_m3": float(st.concentration),
        }
        if st.in_compartment:
            # Air-unit provenance for a compartment-resolved dose.
            exposure["air_unit"] = st.unit_name
        table = self._table_party(st.zone_name, target, st.epoch)
        if st.near_field_on and table is not None:
            exposure["meal_table_index"] = table[1]
        if near_dose > 0.0:
            # Written only when the target received partner-bounded near-field dose.
            exposure["near_field_dose"] = float(near_dose)
        resolved_weights = (
            source_weights if source_weights is not None else st.shedder_weights
        )
        if resolved_weights:
            exposure["source_weights"] = dict(resolved_weights)
        matrix.droplet_exposures.append(exposure)

    # ── EXPO-CAP-01: per-shedder exposure-reach budget ────────────────

    def _exposure_cap_rate(
        self,
        shedder: KorkinAgent,
        unit_name: str,
        zone_name: str,
        epoch: int,
    ) -> float:
        """The shedder's per-epoch contact-budget mean.

        The same rate its own partner draw would use in this unit this
        epoch — the CONTACT-ARCH-01 activity rate when the block is
        declared, the uniform POLYMOD draw otherwise — so the bound on a
        shedder's dose-forming reach is the bound the contact
        architecture already samples.
        """
        if self.activity_contacts is not None:
            activity = self._contact_activity(
                shedder, unit_name, zone_name, False, epoch,
            )
            per_hour = self.activity_contacts[activity][shedder.role]
            tau = self.activity_saturation_hours.get(activity)
            mean = (
                self._saturated_visit_contacts(shedder, per_hour, tau)
                if tau is not None
                else self.clock.amount_per_epoch(per_hour * HOURS_PER_DAY)
            )
        else:
            mean = self.clock.amount_per_epoch(POLYMOD_CONTACTS_PER_DAY)
        return mean * float(self.voyage_contact_multiplier)

    def _exposure_cap_budget(
        self,
        shedder: KorkinAgent,
        unit_name: str,
        zone_name: str,
        epoch: int,
        pathogen_id: str,
    ) -> int:
        """The shedder's remaining dose-forming reach this epoch."""
        if self._exposure_budget_epoch != epoch:
            self._exposure_budget_epoch = epoch
            self._exposure_budgets.clear()
        key = (epoch, pathogen_id, shedder.agent_id)
        budget = self._exposure_budgets.get(key)
        if budget is None:
            mean = self._exposure_cap_rate(
                shedder, unit_name, zone_name, epoch,
            )
            budget = max(0, int(self._exposure_cap_rng.poisson(mean)))
            if self._exposure_cap_include_fixed_rings:
                # RING-CAP-V1: pre-committed ring deals spend first; the
                # pooled cohort draws only what is left.
                budget = max(
                    0,
                    budget
                    - len(
                        self._fixed_ring_contacts(
                            shedder, epoch, pathogen_id,
                        )
                    ),
                )
            self._exposure_budgets[key] = budget
        return budget

    def _ring_partner_open(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        epoch: int,
    ) -> bool:
        """Whether a fixed-ring partner can still form dose this epoch."""
        return (
            not _agent_is_embarkation_immune(agent, pathogen_id)
            and not agent.is_infected_with(pathogen_id)
            and not agent.has_departed(epoch)
            and not getattr(agent, "ashore", False)
            and getattr(agent, "current_location", "")
            != "Isolated_In_Quarters"
        )

    def _fixed_ring_table_ids(
        self,
        shedder: KorkinAgent,
        epoch: int,
    ) -> frozenset[int]:
        """The shedder's same-table partners when it dines this epoch.

        A dealt entry exists only for a diner the venue deal seated this
        epoch; a fixed dining party (mdr/specialty seating) co-sits when
        the shedder stands on a Meal token.
        """
        zone = getattr(shedder, "dining_zone", "") or ""
        if not zone:
            return frozenset()
        dealt = self._meal_tables.get((zone, epoch), {}).get(
            shedder.agent_id,
        )
        if dealt is not None:
            return dealt[1]
        if (
            getattr(shedder, "dining_party_ids", None)
            and self._scheduled_activity(shedder, epoch).split(":", 1)[0]
            == "Meal"
        ):
            return shedder.dining_party_ids
        return frozenset()

    def _fixed_ring_contacts(
        self,
        shedder: KorkinAgent,
        epoch: int,
        pathogen_id: str,
    ) -> set[int]:
        """The shedder's dose-forming fixed-ring contacts this epoch.

        Cabin mates sharing the cabin's air (any co-presence share) plus
        same-table dining partners — distinct, still-susceptible partners
        the ring routes deliver dose to outside the pooled budget.
        Adjacent-table neighbours stay inside the pooled reach: that
        deal is venue structure, not a pre-committed ring.
        """
        contacts: set[int] = set()
        for mate_id in getattr(shedder, "cabin_mate_ids", ()) or ():
            mate = self._agent_by_id.get(mate_id)
            if (
                mate is not None
                and self._ring_partner_open(mate, pathogen_id, epoch)
                and self._cabin_pair_copresence(shedder, mate, epoch)
                > 0.0
            ):
                contacts.add(mate_id)
        for partner_id in self._fixed_ring_table_ids(shedder, epoch):
            partner = self._agent_by_id.get(partner_id)
            if partner is not None and self._ring_partner_open(
                partner, pathogen_id, epoch,
            ):
                contacts.add(partner_id)
        return contacts

    def _exposure_cap_cohort(
        self,
        shedder_ctx: list[tuple[KorkinAgent, str, str]],
        susceptible: list[KorkinAgent],
        epoch: int,
        pathogen_id: str,
    ) -> set[int]:
        """The dose-forming cohort of one air unit under EXPO-CAP-01.

        The union over shedders of each shedder's sampled reach — at most
        its remaining per-epoch contact budget of this unit's
        susceptibles — the shedder-side reading of the same bound the
        partner draw applies target-side. A susceptible outside the union
        receives no pooled dose from this unit this epoch.
        """
        cohort: set[int] = set()
        n = len(susceptible)
        if n == 0:
            return cohort
        for shedder, unit_name, zone_name in shedder_ctx:
            remaining = self._exposure_cap_budget(
                shedder, unit_name, zone_name, epoch, pathogen_id,
            )
            if remaining <= 0:
                continue
            k = min(remaining, n)
            picked = self._exposure_cap_rng.choice(n, size=k, replace=False)
            cohort.update(
                susceptible[int(i)].agent_id for i in np.atleast_1d(picked)
            )
            self._exposure_budgets[
                (epoch, pathogen_id, shedder.agent_id)
            ] = remaining - k
        return cohort

    def _exposure_cap_target_aerosol(
        self,
        shedder_entries: list[tuple[KorkinAgent, str, str, float]],
        susceptible: list[KorkinAgent],
        epoch: int,
        pathogen_id: str,
        *,
        emission_fraction: float,
        pool_share: float,
        source_aerosol_by_target: dict[int, dict[int, float]] | None = None,
    ) -> dict[int, float]:
        """Per-shedder far-field aerosol attribution for O(S) scaling (ADV-012)."""
        attributed: dict[int, float] = {}
        n = len(susceptible)
        if n == 0:
            return attributed
        for shedder, unit_name, zone_name, emitted in shedder_entries:
            remaining = self._exposure_cap_budget(
                shedder, unit_name, zone_name, epoch, pathogen_id,
            )
            if remaining <= 0:
                continue
            k = min(remaining, n)
            picked = self._exposure_cap_rng.choice(n, size=k, replace=False)
            shedder_aerosol = emitted * emission_fraction * pool_share
            sid = int(shedder.agent_id)
            for idx in np.atleast_1d(picked):
                tid = susceptible[int(idx)].agent_id
                attributed[tid] = attributed.get(tid, 0.0) + shedder_aerosol
                if source_aerosol_by_target is not None and shedder_aerosol > 0.0:
                    by_src = source_aerosol_by_target.setdefault(tid, {})
                    by_src[sid] = by_src.get(sid, 0.0) + shedder_aerosol
            self._exposure_budgets[
                (epoch, pathogen_id, shedder.agent_id)
            ] = remaining - k
        return attributed

    # ── Pathway 3: Long-Range Airborne (HVAC Drift) ──────────────────

    def _apply_hvac_downstream_doses(
        self,
        target_zone: str,
        source_zones: list[str],
        shedder_ids: list[int],
        mass_in_target: float,
        occupants: list[KorkinAgent],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        source_attribution: DoseAttribution | None = None,
        air_unit: str | None = None,
        epoch: int = 0,
        shedder_ctx: list[tuple[KorkinAgent, str, str]] | None = None,
        corridor_egress: bool = False,
        source_weights: dict[int, float] | None = None,
    ) -> None:
        unit_name = air_unit or target_zone
        volume = self._air_unit_volume(unit_name)
        concentration = mass_in_target / max(volume, 1.0)
        susceptible = self._get_susceptible(occupants, pathogen_id)
        if not susceptible:
            return
        # ADV-012 / ADV-169: Physical ducted HVAC airborne drift is decoupled from
        # personal contact budgets and ASCII zone-name sort order, and integrates
        # pre-epoch standing HVAC mass M_standing over [0, dt] with continuous=False
        # (f(x) = (1 - e^-x) / x, matching _room_air_residence_factor L8060), while
        # current-epoch emission E_zone is integrated in _droplet_unit_doses with
        # continuous=True (g(x)).
        _ = shedder_ctx
        residence = self._room_air_residence_factor(unit_name, continuous=False)

        sorted_sources = sorted(source_zones)
        sorted_shedders = sorted(shedder_ids)
        vent_factor = self._aerosol_ventilation_factor(target_zone)
        for target in susceptible:
            dose = concentration * self.inhaled_air_volume_m3_per_epoch
            dose *= self.hvac_airborne_scalar
            dose *= vent_factor
            dose *= residence
            dwell_w = self._unit_dwell_weight(
                target, unit_name, epoch, corridor_egress=corridor_egress,
            )
            if corridor_egress:
                dose *= dwell_w
            else:
                dose *= self._confinement_factor(target)
                dose *= self._cabin_presence_share(target, epoch)
                dose *= dwell_w
            dose = self._accumulate(
                target.agent_id, "hvac_airborne", dose,
                agent_doses, agent_pathway_doses, source_attribution,
            )

            exposure: dict[str, Any] = {
                "target_id": target.agent_id,
                "target_zone": target_zone,
                "source_zones": sorted_sources.copy(),
                "source_agent_ids": sorted_shedders.copy(),
                "pathogen_id": pathogen_id,
                "dose": float(dose),
                "airborne_mass": float(mass_in_target),
                "concentration_per_m3": float(concentration),
            }
            if unit_name != target_zone:
                # Written only under the compartment mode, so a zone-pool
                # run's payload is the pre-change payload.
                exposure["air_unit"] = unit_name
            if source_weights:
                exposure["source_weights"] = dict(source_weights)
            matrix.hvac_downstream_exposures.append(exposure)

    def _hvac_emitted_shedders(
        self,
        shedders: list[tuple[KorkinAgent, float]],
    ) -> list[tuple[KorkinAgent, float]]:
        """Confinement-attenuated upstream emissions matching airborne deposition."""
        emitted: list[tuple[KorkinAgent, float]] = []
        for shedder, sv in shedders:
            attenuated = sv * self.confinement_emission_factor(shedder)
            if attenuated > 0.0:
                emitted.append((shedder, attenuated))
        return emitted

    def _hvac_source_weights(
        self,
        pathogen_id: str,
        target_zone: str,
        source_zones: list[str],
        shedders: list[tuple[KorkinAgent, float]],
    ) -> dict[int, float]:
        """Confinement-attenuated and decayed upstream airborne source weights."""
        weights: dict[int, float] = {}
        reservoir = self._provenance_reservoir()
        survival = self._airborne_survival(pathogen_id)
        for src_zone in source_zones:
            key = ReservoirComposition.key(AIRBORNE_RESERVOIR, pathogen_id, src_zone)
            for (_strain_id, source_id), mass in reservoir.contributors(key).items():
                if source_id is not None and mass > 0.0:
                    sid = int(source_id)
                    weights[sid] = weights.get(sid, 0.0) + float(mass) * survival
        for shedder, emitted in self._hvac_emitted_shedders(shedders):
            sid = int(shedder.agent_id)
            weights[sid] = weights.get(sid, 0.0) + float(emitted)
        if weights:
            return weights
        target_weights = self._mix_source_weights(
            self._reservoir_mix(AIRBORNE_RESERVOIR, pathogen_id, target_zone),
        )
        return target_weights or self._shedder_emission_weights(shedders)

    @staticmethod
    def _hvac_upstream_sources(
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        hvac_downstream_zones: dict[str, list[str]],
        provenance_zones: set[str] | None = None,
    ) -> dict[str, list[str]]:
        upstream: dict[str, set[str]] = {}
        candidate_sources = set(zone_shedders)
        if provenance_zones:
            candidate_sources.update(provenance_zones)
        for source_zone in candidate_sources:
            route_source = source_zone.split(
                CABIN_COMPARTMENT_SEPARATOR, 1,
            )[0]
            for target_zone in hvac_downstream_zones.get(route_source, []):
                if target_zone != route_source:
                    upstream.setdefault(target_zone, set()).add(route_source)
            # ADV-151 / ADV-169: pre-epoch standing airborne mass M_standing in
            # an HVAC-served room (tracked via provenance_zones and decoupled
            # from current-epoch emission E_zone in _pathway_hvac_airborne)
            # remains inhalable via f(x) whether or not an active shedder is
            # also emitting E_zone via _pathway_droplet (g(x)).
            if (
                provenance_zones
                and route_source in provenance_zones
                and route_source in hvac_downstream_zones
            ):
                upstream.setdefault(route_source, set()).add(route_source)
        return {
            target_zone: sorted(source_zones)
            for target_zone, source_zones in upstream.items()
        }

    def _is_cabin_block(self, zone_name: str) -> bool:
        return (
            self.zone_types.get(zone_name) == "Cabin_Corridor"
            and not self._is_cabin_compartment(zone_name)
        )

    def _cabin_block_air_units(
        self,
        block: str,
        upstream: dict[str, list[str]],
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        units: dict[str, list[KorkinAgent]],
        zone_pathogen_mass: dict[str, float],
        shedding_by_parent: dict[str, set[str]] | None = None,
        mass_keys_by_parent: dict[str, list[str]] | None = None,
        provenance_zones: set[str] | None = None,
    ) -> list[tuple[str, str, list[str]]]:
        """One cabin block's stateroom targets, their block and their sources."""
        shedding_units = (
            shedding_by_parent.get(block, set())
            if shedding_by_parent is not None
            else {
                unit for unit in zone_shedders
                if self.compartment_parent(unit) == block
            }
        )
        sources = set(upstream.get(block, []))
        if shedding_units or (provenance_zones and block in provenance_zones):
            sources.add(block)
        if not self.stateroom_air_shares(block):
            return [(block, block, sorted(sources))]
        if not sources:
            return []
        ordered_sources = sorted(sources)
        if mass_keys_by_parent is not None:
            candidate_keys = mass_keys_by_parent.get(block, ())
        else:
            prefix = block + CABIN_COMPARTMENT_SEPARATOR
            candidate_keys = sorted(
                key for key in zone_pathogen_mass if key.startswith(prefix)
            )
        return [
            (unit, block, ordered_sources)
            for unit in candidate_keys
            if unit not in shedding_units and units.get(unit)
        ]

    def _hvac_air_units(
        self,
        upstream: dict[str, list[str]],
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        units: dict[str, list[KorkinAgent]],
        zone_pathogen_mass: dict[str, float],
        provenance_zones: set[str] | None = None,
    ) -> list[tuple[str, str, list[str]]]:
        """The (air unit, ship zone, source zones) triples dosed this epoch."""
        blocks = set(upstream) | {
            zone for zone in zone_shedders if self._is_cabin_block(zone)
        }
        if provenance_zones:
            blocks |= {
                zone for zone in provenance_zones if self._is_cabin_block(zone)
            }
        shedding_by_parent: dict[str, set[str]] = {}
        for unit in zone_shedders:
            parent = self.compartment_parent(unit)
            shedding_by_parent.setdefault(parent, set()).add(unit)
            if self._is_cabin_compartment(unit):
                blocks.add(parent)
        mass_keys_by_parent: dict[str, list[str]] = {}
        for key in zone_pathogen_mass:
            if CABIN_COMPARTMENT_SEPARATOR in key:
                mass_keys_by_parent.setdefault(
                    self.compartment_parent(key), [],
                ).append(key)
        for keys in mass_keys_by_parent.values():
            keys.sort()
        jobs: list[tuple[str, str, list[str]]] = []
        for zone in sorted(blocks):
            if not self._is_cabin_block(zone):
                jobs.append((zone, zone, upstream[zone]))
                continue
            jobs.extend(self._cabin_block_air_units(
                zone, upstream, zone_shedders, units, zone_pathogen_mass,
                shedding_by_parent=shedding_by_parent,
                mass_keys_by_parent=mass_keys_by_parent,
                provenance_zones=provenance_zones,
            ))
        return jobs

    def _airborne_composition_sources(
        self,
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
    ) -> dict[str, list[tuple[KorkinAgent, float]]]:
        grouped: dict[str, list[tuple[KorkinAgent, float]]] = {}
        for unit, shedders in zone_shedders.items():
            grouped.setdefault(self.compartment_parent(unit), []).extend(shedders)
        return grouped

    def _standing_hvac_mass(
        self,
        pathogen_id: str,
        zone_pathogen_mass: dict[str, float],
    ) -> dict[str, float]:
        """Return pre-epoch standing HVAC mass M_standing (ADV-169).

        Removes current-epoch continuous airborne deposits already dosed via
        ``_pathway_droplet`` (``g(x)``) so ``_pathway_hvac_airborne`` doses
        strictly standing mass (``f(x)``) with zero double-dosing on single-
        or multi-room AHUs.
        """
        deposits = self._epoch_airborne_deposits.pop(pathogen_id, None)
        if not deposits:
            return zone_pathogen_mass
        return {
            unit: max(0.0, float(mass) - float(deposits.get(unit, 0.0)))
            for unit, mass in zone_pathogen_mass.items()
        }

    def _pathway_hvac_airborne(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        zone_pathogen_mass: dict[str, float],
        hvac_downstream_zones: dict[str, list[str]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        _events: list[TransmissionEvent],
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Exposure from airborne pathogen drifted via HVAC from upstream zones.

        The pre-epoch standing mass ``M_standing`` in each target zone is
        inhaled once per epoch with ``continuous=False`` (``f(x)``), decoupled
        from current-epoch emission ``E_zone`` dosed via ``_pathway_droplet``
        (``continuous=True``, ``g(x)``). The pool is transported, so upstream
        sources are already integrated into that mass; upstream shedders only
        gate the route and provide an attribution fallback when the reservoir
        has no composition.

        Under ``cabin_air_mode: cabin_compartment`` the unit that inhales
        inside a cabin block is the stateroom, which holds its own share of
        the block's air; a stateroom hosting a shedder is left to the
        short-range route, as an upstream zone's own occupants already are.
        """
        standing_mass = self._standing_hvac_mass(pathogen_id, zone_pathogen_mass)
        units = self._cabin_air_units(zone_occupants)
        zone_shedders = self._hvac_zone_shedders(units, pathogen_id)
        shedders_by_parent = self._airborne_composition_sources(zone_shedders)
        provenance_zones = self._airborne_provenance_zones(pathogen_id)
        upstream = self._hvac_upstream_sources(
            zone_shedders, hvac_downstream_zones,
            provenance_zones=provenance_zones,
        )
        source_cache: dict[
            tuple[str, ...], tuple[list[tuple[KorkinAgent, float]], list[int]]
        ] = {}
        attr_cache: dict[
            tuple[str, tuple[str, ...]],
            tuple[list[int], dict[int, float], EmissionMix | None],
        ] = {}
        for air_unit, target_zone, source_zones in self._hvac_air_units(
            upstream, zone_shedders, units, standing_mass,
            provenance_zones=provenance_zones,
        ):
            mass_in_target = standing_mass.get(air_unit, 0.0)
            if mass_in_target <= 0:
                continue
            occupants = units.get(air_unit, [])
            if not self._get_susceptible(occupants, pathogen_id):
                continue

            effective_shedders, source_weights, mix = self._resolve_hvac_attribution(
                pathogen_id, target_zone, source_zones,
                zone_shedders, shedders_by_parent, source_cache, attr_cache,
            )
            self._apply_hvac_downstream_doses(
                target_zone, source_zones,
                effective_shedders,
                mass_in_target,
                occupants, agent_doses, matrix,
                agent_pathway_doses, pathogen_id,
                attribution(ledger, mix),
                air_unit=air_unit,
                epoch=epoch,
                source_weights=source_weights,
            )

        self._apply_hvac_corridor_egress(
            epoch, zone_occupants, standing_mass, upstream,
            zone_shedders, shedders_by_parent, source_cache,
            agent_doses, matrix, agent_pathway_doses, pathogen_id, ledger,
            provenance_zones=provenance_zones,
            attr_cache=attr_cache,
        )

        emitted_by_parent = {
            parent: emitted
            for parent, sh in shedders_by_parent.items()
            if (emitted := self._hvac_emitted_shedders(sh))
        }
        self._airborne_composition(pathogen_id, emitted_by_parent)

    def _resolve_hvac_attribution(
        self,
        pathogen_id: str,
        target_zone: str,
        source_zones: list[str],
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        shedders_by_parent: dict[str, list[tuple[KorkinAgent, float]]],
        source_cache: dict[
            tuple[str, ...], tuple[list[tuple[KorkinAgent, float]], list[int]]
        ],
        attr_cache: dict[
            tuple[str, tuple[str, ...]],
            tuple[list[int], dict[int, float], EmissionMix | None],
        ],
    ) -> tuple[list[int], dict[int, float], EmissionMix | None]:
        """Resolve and cache upstream shedder ids, weights, and strain mix per target zone."""
        key = tuple(source_zones)
        akey = (target_zone, key)
        resolved = attr_cache.get(akey)
        if resolved is not None:
            return resolved
        cached = source_cache.get(key)
        if cached is None:
            shedders = self._hvac_source_shedders(
                source_zones, zone_shedders, shedders_by_parent=shedders_by_parent,
            )
            cached = (shedders, [s.agent_id for s, _ in shedders])
            source_cache[key] = cached
        shedders, shedder_ids = cached
        source_weights = self._hvac_source_weights(
            pathogen_id, target_zone, source_zones, shedders,
        )
        effective_shedders = (
            sorted(set(shedder_ids) | set(source_weights))
            if source_weights
            else shedder_ids
        )
        mix = (
            self._reservoir_mix(AIRBORNE_RESERVOIR, pathogen_id, target_zone)
            or self._shedder_mix(
                self._hvac_emitted_shedders(shedders) or shedders, pathogen_id,
            )
            or self._airborne_upstream_mix(pathogen_id, source_zones)
        )
        resolved = (effective_shedders, source_weights, mix)
        attr_cache[akey] = resolved
        return resolved

    def _corridor_airborne_mass(
        self,
        target_zone: str,
        zone_pathogen_mass: dict[str, float],
    ) -> float:
        """Return block airborne mass, folding partitioned stateroom pools if zeroed."""
        direct = zone_pathogen_mass.get(target_zone, 0.0)
        if direct > 0.0 or not self._is_cabin_block(target_zone):
            return direct
        prefix = target_zone + CABIN_COMPARTMENT_SEPARATOR
        return sum(
            mass for key, mass in zone_pathogen_mass.items()
            if key.startswith(prefix) and mass > 0.0
        )

    def _corridor_hvac_sources(
        self,
        target_zone: str,
        upstream: dict[str, list[str]],
        shedders_by_parent: dict[str, list[tuple[KorkinAgent, float]]],
        provenance_zones: set[str] | None = None,
    ) -> list[str]:
        """Upstream and intra-block airborne sources for corridor egress dosing."""
        sources = set(upstream.get(target_zone, ()))
        if self._is_cabin_block(target_zone) and (
            shedders_by_parent.get(target_zone)
            or (provenance_zones and target_zone in provenance_zones)
        ):
            sources.add(target_zone)
        return sorted(sources)

    def _apply_hvac_corridor_egress(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        zone_pathogen_mass: dict[str, float],
        upstream: dict[str, list[str]],
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        shedders_by_parent: dict[str, list[tuple[KorkinAgent, float]]],
        source_cache: dict[
            tuple[str, ...], tuple[list[tuple[KorkinAgent, float]], list[int]]
        ],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
        *,
        provenance_zones: set[str] | None = None,
        attr_cache: dict[
            tuple[str, tuple[str, ...]],
            tuple[list[int], dict[int, float], EmissionMix | None],
        ] | None = None,
    ) -> None:
        """Apply 1/6 h deck-corridor HVAC inhalation for exercise_transit hosts."""
        cache = attr_cache if attr_cache is not None else {}
        egress = self._corridor_egress_occupants(
            zone_occupants, epoch, transiting_only=True,
        )
        for target_zone, transiting in egress.items():
            mass_in_target = self._corridor_airborne_mass(
                target_zone, zone_pathogen_mass,
            )
            source_zones = self._corridor_hvac_sources(
                target_zone, upstream, shedders_by_parent,
                provenance_zones=provenance_zones,
            )
            if mass_in_target <= 0.0 or not source_zones:
                continue
            if not self._get_susceptible(transiting, pathogen_id):
                continue
            effective_shedders, source_weights, mix = self._resolve_hvac_attribution(
                pathogen_id, target_zone, source_zones,
                zone_shedders, shedders_by_parent, source_cache, cache,
            )
            self._apply_hvac_downstream_doses(
                target_zone, source_zones,
                effective_shedders,
                mass_in_target,
                transiting, agent_doses, matrix,
                agent_pathway_doses, pathogen_id,
                attribution(ledger, mix),
                air_unit=target_zone,
                epoch=epoch,
                corridor_egress=True,
                source_weights=source_weights,
            )

    def _hvac_zone_shedders(
        self,
        units: dict[str, list[KorkinAgent]],
        pathogen_id: str,
    ) -> dict[str, list[tuple[KorkinAgent, float]]]:
        """Emitters per air unit, for upstream routing and attribution."""
        profile = self.pathogen_profiles.get(pathogen_id)
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]] = {}
        for zone_name, occupants in units.items():
            shedders = self._get_shedders(occupants, pathogen_id, profile)
            if shedders:
                zone_shedders[zone_name] = shedders
        return zone_shedders

    def _cabin_block_shedders(
        self,
        source_zone: str,
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        shedders_by_parent: dict[str, list[tuple[KorkinAgent, float]]] | None,
    ) -> list[tuple[KorkinAgent, float]]:
        if shedders_by_parent is not None:
            return list(shedders_by_parent.get(source_zone, ()))
        matched: list[tuple[KorkinAgent, float]] = []
        for unit, unit_shedders in zone_shedders.items():
            if self.compartment_parent(unit) == source_zone:
                matched.extend(unit_shedders)
        return matched

    def _hvac_source_shedders(
        self,
        source_zones: list[str],
        zone_shedders: dict[str, list[tuple[KorkinAgent, float]]],
        shedders_by_parent: dict[str, list[tuple[KorkinAgent, float]]] | None = None,
    ) -> list[tuple[KorkinAgent, float]]:
        """Emitters feeding one target unit, direct or via a cabin block."""
        shedders: list[tuple[KorkinAgent, float]] = []
        for source_zone in source_zones:
            if source_zone in zone_shedders:
                shedders.extend(zone_shedders[source_zone])
            elif self._is_cabin_block(source_zone):
                shedders.extend(
                    self._cabin_block_shedders(
                        source_zone, zone_shedders, shedders_by_parent,
                    )
                )
        return shedders

    # ── Pathway 4: Fomite Deposition & Surface Touch ─────────────────

    def _resolve_zone_function(self, zone_name: str) -> str:
        """Return normalized zone_function from zone_functions or zone_metadata."""
        zf = str(getattr(self, "zone_functions", {}).get(zone_name, "") or "").strip()
        if not zf:
            parent = self.compartment_parent(zone_name)
            meta = self.zone_metadata.get(zone_name) or self.zone_metadata.get(parent) or {}
            zf = str(meta.get("zone_function") or "").strip()
        return zf.lower()

    def _fomite_zone_class(self, zone_name: str) -> str:
        """Map an existing ship zone classification to the fomite table (ADV-157)."""
        zone_type = self.zone_types.get(zone_name, "")
        zone_func = self._resolve_zone_function(zone_name)
        lowered = zone_name.lower()
        if zone_func == "galley" or "galley" in lowered or "service" in lowered:
            return "galley"
        if (
            zone_func == "crew_mess"
            or ("crew" in lowered and ("mess" in lowered or "berth" in lowered))
        ):
            return "crew_mess"
        if zone_type == "Cabin_Corridor" or zone_type == "Room":
            return "cabin"
        if zone_type == "Dining":
            return "dining"
        if zone_type == "Sanitary" or zone_func.startswith("sanitary"):
            return "sanitary"
        return "public"

    def _routine_cleaning_schedule(self, zone_name: str) -> tuple[float, float]:
        """Return routine coverage and frequency for a zone."""
        zone_class = self._fomite_zone_class(zone_name)
        schedule = self.routine_cleaning_by_zone_class.get(zone_class)
        events = (
            self.routine_cleaning_events_per_day
            if schedule is None
            else schedule["events_per_day"]
        )
        if self.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge:
            return 1.0, events
        scale = self.cleaning_coverage_scale
        cov = self.routine_cleaning_coverage if schedule is None else schedule["coverage"]
        return self._bounded_fraction(cov * scale), events

    def _spatial_hub_label(self, zone_name: str) -> str:
        """Return spatial hub label distinguishing crew vs passenger sanitary heads (ADV-134)."""
        zf = str(getattr(self, "zone_functions", {}).get(zone_name, "") or "").strip()
        if zf:
            return zf
        parent = self.compartment_parent(zone_name)
        zone_meta = self.zone_metadata.get(zone_name) or self.zone_metadata.get(parent) or {}
        zf = str(zone_meta.get("zone_function") or "").strip()
        if zf:
            return zf
        return self._fomite_zone_class(zone_name)

    def _effective_cleaning_telemetry(self, zone_name: str) -> tuple[str, str]:
        """Return ``(cadence_key, outbreak_state_key)`` reflecting active outbreak disinfection."""
        if not self.surface_cleaning_enabled:
            return "cleaning_disabled", "cleaning_disabled"
        if self._outbreak_disinfection_in_force is not None:
            outbreak_cov, outbreak_ev = self._outbreak_cleaning_schedule(zone_name)
            red = float(self._outbreak_disinfection_in_force)
            key = f"outbreak:{outbreak_ev:.2f}/day|cov={outbreak_cov:.2f}|log10={red:.2f}"
            return key, key
        cov, ev_per_day = self._routine_cleaning_schedule(zone_name)
        return f"{ev_per_day:.2f}/day|cov={cov:.2f}", "routine_only"

    @staticmethod
    def _bump_cascade_bucket(
        container: dict[str, dict[str, Any]],
        key: str,
        in_day3_6: bool,
        defaults: dict[str, Any] | None = None,
    ) -> None:
        base = {"total": 0, "day3_6": 0}
        if defaults:
            base.update(defaults)
        bucket = container.setdefault(key, base)
        bucket["total"] += 1
        if in_day3_6:
            bucket["day3_6"] += 1

    def _resolve_obs_source_role(
        self,
        source_agent_id: int | None,
        emitter_class: str,
    ) -> str:
        """Resolve observational source role for secondary cascade attribution (zero RNG)."""
        if source_agent_id is not None:
            src_agent = self._agents_by_id.get(int(source_agent_id))
            if src_agent is not None:
                return str(getattr(src_agent, "role", "unknown") or "unknown")
        ec = str(emitter_class or "").strip().lower()
        if ec in ("supply_chain", "environmental"):
            return ec
        return "unattributed"

    def _obs_credit_fomite_compartment_dose(
        self,
        agent_id: int,
        pathogen_id: str,
        credited_dose: float,
        shares: dict[str, float] | None,
    ) -> None:
        """Credit observational ADV-148 surface compartment shares on fomite dose."""
        dose = float(credited_dose)
        if not math.isfinite(dose) or dose <= 0.0:
            return
        bucket = self._obs_cum_fomite_compartment_dose.setdefault(
            (int(agent_id), pathogen_id), {},
        )
        if not shares:
            bucket[SURFACE_COMPARTMENT_UNATTRIBUTED] = (
                bucket.get(SURFACE_COMPARTMENT_UNATTRIBUTED, 0.0) + dose
            )
            return
        for comp, frac in shares.items():
            if frac > 0.0:
                bucket[comp] = bucket.get(comp, 0.0) + dose * float(frac)

    def _surface_key_compartment_masses(
        self,
        pathogen_id: str,
        skey: str,
    ) -> tuple[float, float, float]:
        """Return ``(routine_cleanable, outbreak_extra, uncleaned_refuge)`` masses (ADV-161)."""
        unit_name = skey.split(self._FLOW_CLASS_SEP, 1)[0]
        if self._per_surface is not None and self._FLOW_CLASS_SEP in skey:
            _, item_class = skey.split(self._FLOW_CLASS_SEP, 1)
            key = (unit_name, pathogen_id, item_class)
            m_tot = max(0.0, float(self._per_surface.mass.get(key, 0.0)))
            m_r = min(m_tot, max(0.0, float(self._per_surface.cleanable.get(key, 0.0))))
            m_o = min(
                max(0.0, m_tot - m_r),
                max(0.0, float(self._per_surface.outbreak_extra.get(key, 0.0))),
            )
            inv = self._per_surface.inventory(unit_name)
            c_r = (
                inv.coverage.get(item_class, inv.mean_coverage)
                if inv is not None
                else self._routine_cleaning_schedule(unit_name)[0]
            )
        elif self._per_surface is not None:
            m_tot = max(0.0, float(self._per_surface.total(skey, pathogen_id)))
            m_r = min(m_tot, max(0.0, float(self._per_surface.cleanable_total(skey, pathogen_id))))
            m_o = min(
                max(0.0, m_tot - m_r),
                max(0.0, float(self._per_surface.outbreak_extra_total(skey, pathogen_id))),
            )
            inv = self._per_surface.inventory(unit_name)
            c_r = (
                min(inv.coverage.values())
                if inv is not None and inv.coverage
                else self._routine_cleaning_schedule(unit_name)[0]
            )
        else:
            m_tot = max(
                0.0,
                float(self.surface_pools_by_pathogen.get(pathogen_id, {}).get(skey, 0.0)),
            )
            m_r = min(
                m_tot,
                max(
                    0.0,
                    float(
                        self.surface_pools_cleanable_by_pathogen.get(
                            pathogen_id, {},
                        ).get(skey, 0.0),
                    ),
                ),
            )
            m_o = min(
                max(0.0, m_tot - m_r),
                max(
                    0.0,
                    float(
                        self.surface_pools_outbreak_extra_by_pathogen.get(
                            pathogen_id, {},
                        ).get(skey, 0.0),
                    ),
                ),
            )
            c_r = self._routine_cleaning_schedule(unit_name)[0]
        c_hi = max(c_r, self._outbreak_cleaning_nominal_coverage(unit_name))
        if (
            self.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge
            or c_r >= 1.0 - 1e-12
        ):
            return m_tot, 0.0, 0.0
        if c_hi >= 1.0 - 1e-12:
            return m_r, max(0.0, m_tot - m_r), 0.0
        return m_r, m_o, max(0.0, m_tot - m_r - m_o)

    def _surface_unit_compartment_shares(
        self,
        pathogen_id: str,
        unit_name: str | None,
    ) -> dict[str, float]:
        if not unit_name:
            return {}
        m_r, m_o, m_u = self._surface_key_compartment_masses(pathogen_id, unit_name)
        return normalize_compartment_shares(m_r, m_o, m_u)

    def _clean_subpool_routine_extra_fractions(
        self,
        skey: str,
    ) -> tuple[float, float]:
        """Split clean ODE sub-node mass between routine_cleanable and outbreak_extra."""
        if self._per_surface is not None and self._FLOW_CLASS_SEP in skey:
            unit_name, item_class = skey.split(self._FLOW_CLASS_SEP, 1)
            inv = self._per_surface.inventory(unit_name)
            c_r = (
                inv.coverage.get(item_class, inv.mean_coverage)
                if inv is not None
                else self._routine_cleaning_schedule(unit_name)[0]
            )
        else:
            unit_name = skey
            c_r = self._routine_cleaning_schedule(unit_name)[0]
        c_extra = max(0.0, self._outbreak_cleaning_nominal_coverage(unit_name) - c_r)
        denom = c_r + c_extra
        if denom <= 0.0:
            return 1.0, 0.0
        return c_r / denom, c_extra / denom

    def _compute_flow_pickup_compartment_shares(
        self,
        pathogen_id: str,
        ode_pickup: dict[tuple[int, str], float],
        ode_surface0: dict[str, float],
        result_surface: dict[str, float],
        split_keys: dict[str, tuple[str, str]],
    ) -> dict[int, dict[str, float]]:
        """Compute flux-weighted ADV-148 surface compartment shares per agent (zero RNG)."""
        clean_node_to_base = {ckey: skey for skey, (ckey, _rkey) in split_keys.items()}
        refuge_nodes = {rkey for _ckey, rkey in split_keys.values()}
        acc: dict[int, list[float]] = {}
        for (agent_id, ode_key), rate in ode_pickup.items():
            if rate <= 0.0:
                continue
            mid = 0.5 * (
                max(0.0, float(ode_surface0.get(ode_key, 0.0)))
                + max(0.0, float(result_surface.get(ode_key, 0.0)))
            )
            flux = float(rate) * mid
            if flux <= 0.0:
                continue
            vec = acc.setdefault(agent_id, [0.0, 0.0, 0.0])
            if ode_key in refuge_nodes:
                vec[2] += flux
            elif ode_key in clean_node_to_base:
                f_r, f_o = self._clean_subpool_routine_extra_fractions(
                    clean_node_to_base[ode_key],
                )
                vec[0] += flux * f_r
                vec[1] += flux * f_o
            else:
                m_r, m_o, m_u = self._surface_key_compartment_masses(pathogen_id, ode_key)
                shares = normalize_compartment_shares(m_r, m_o, m_u)
                if shares:
                    vec[0] += flux * shares[SURFACE_COMPARTMENT_ROUTINE_CLEANABLE]
                    vec[1] += flux * shares[SURFACE_COMPARTMENT_OUTBREAK_EXTRA]
                    vec[2] += flux * shares[SURFACE_COMPARTMENT_UNCLEANED_REFUGE]
        return {
            aid: normalize_compartment_shares(vec[0], vec[1], vec[2])
            for aid, vec in acc.items()
            if (vec[0] + vec[1] + vec[2]) > 0.0
        }

    def _record_secondary_fomite_cascade_event(
        self,
        epoch: int,
        zone_name: str,
        dominant_pathway: str,
        *,
        susceptible_role: str = "unknown",
        source_role: str = "unattributed",
        compartment_doses: dict[str, float] | None = None,
    ) -> None:
        """Accumulate Days 3-6 secondary fomite cascade by spatial hub, role, & compartment."""
        pathway_family = pathway_family_from_key(dominant_pathway)
        if pathway_family in SECONDARY_CASCADE_FOOD_PATHWAY_FAMILIES:
            return
        tel = self.secondary_fomite_cascade_telemetry
        day = self.clock.days_elapsed(epoch)
        day_idx = int(self.clock.day_index(epoch))
        in_day3_6 = 3.0 <= day < 7.0
        tel["total_secondary_events"] += 1
        if in_day3_6:
            tel["day3_6_secondary_events"] += 1
        self._bump_cascade_bucket(tel["by_pathway"], dominant_pathway, in_day3_6)
        self._bump_cascade_bucket(tel["by_pathway_family"], pathway_family, in_day3_6)
        accumulate_secondary_role_and_day(
            tel,
            day_index=day_idx,
            in_day3_6=in_day3_6,
            pathway_family=pathway_family,
            susceptible_role=susceptible_role,
            source_role=source_role,
        )
        if pathway_family not in SECONDARY_CASCADE_FOMITE_FLUSH_PATHWAY_FAMILIES:
            return
        tel["total_fomite_flush_events"] += 1
        if in_day3_6:
            tel["day3_6_fomite_flush_events"] += 1
        hub = self._spatial_hub_label(zone_name)
        cov, ev_per_day = self._routine_cleaning_schedule(zone_name)
        self._bump_cascade_bucket(
            tel["by_spatial_hub"],
            hub,
            in_day3_6,
            defaults={
                "fomite_zone_class": self._fomite_zone_class(zone_name),
                "routine_events_per_day": float(ev_per_day),
                "routine_coverage": float(cov),
            },
        )
        self._bump_cascade_bucket(
            tel["by_zone"], zone_name, in_day3_6, defaults={"spatial_hub": hub},
        )
        cadence_key, outbreak_key = self._effective_cleaning_telemetry(zone_name)
        self._bump_cascade_bucket(tel["by_cleaning_cadence"], cadence_key, in_day3_6)
        self._bump_cascade_bucket(
            tel.setdefault("by_outbreak_disinfection_state", {}),
            outbreak_key,
            in_day3_6,
        )
        zgroup = classify_zone_group(
            zone_name, hub, str(self.zone_types.get(zone_name, "")),
        )
        accumulate_fomite_surface_compartment(
            tel,
            pathway_family=pathway_family,
            in_day3_6=in_day3_6,
            zone_group=zgroup,
            outbreak_state_key=outbreak_key,
            compartment_doses=compartment_doses,
        )

    def _fomite_surface_area(self, zone_name: str) -> float:
        pooled = self._fomite_surface_area_pooled(zone_name)
        if self._per_surface is None:
            return pooled
        return self._per_surface_inventory(zone_name, pooled).total_area_m2

    def _emesis_touchable_area_m2(self, zone_name: str) -> float:
        """Touchable surface area intercepting projectile emesis in a zone.

        Booth (2014, DOI 10.1177/1757177414545390) measured the 7.8 m2 splash
        footprint in an empty chamber and explicitly noted that seated venues
        (tables, chairs) intercept substantially more material than bare floors.
        For seated zone classes (``dining``, ``crew_mess``, ``public``) whose
        declared ``max_occupancy`` is provided by the spatial layout, add the
        per-occupant furniture area from ``ZONE_ITEM_SETS[zone_class]
        ["shared_per_occupant"]`` (table top + chair pan/back/arms or lounge
        seating) to the fixed hardware area so emesis in a 400-seat dining room
        is not 98.4% lost to an empty floor. Sparse rooms (e.g. engine room)
        and tests without declared capacities retain the fixed hardware area.
        """
        base_area = self._fomite_surface_area(zone_name)
        zone_class = self._fomite_zone_class(zone_name)
        per_occ = ZONE_ITEM_SETS.get(zone_class, {}).get("shared_per_occupant")
        capacity = self.zone_capacities.get(zone_name, 0)
        if not per_occ or capacity <= 0:
            return base_area
        seating_per_seat = sum(
            float(count) * ITEM_AREA_M2[item][0]
            for item, count in per_occ.items()
        )
        return (
            base_area
            + capacity
            * seating_per_seat
            * self._high_touch_area_effective_scale(zone_class)
        )

    def _per_surface_inventory(
        self,
        zone_name: str,
        pooled_area_m2: float,
    ) -> UnitInventory:
        """Register (idempotently) and return the unit's item inventory."""
        zone_class = self._fomite_zone_class(zone_name)
        water_closets = 1
        if zone_class == "sanitary":
            declared = self.zone_floor_areas.get(zone_name)
            if declared is not None:
                water_closets = max(
                    1,
                    round(float(declared) / SANITARY_FLOOR_AREA_M2_PER_WC),
                )
        return self._per_surface.register_unit(
            zone_name,
            zone_class,
            pooled_area_m2,
            water_closets,
            self._routine_cleaning_schedule(zone_name)[0],
            area_scale=self._high_touch_area_effective_scale(zone_class),
        )

    def _fomite_surface_area_pooled(self, zone_name: str) -> float:
        zone_class = self._fomite_zone_class(zone_name)
        if zone_class == "sanitary":
            # Touchable surface is hardware, not footprint: water closets
            # back-computed from the declared floor area scale the per-WC
            # hardware constant. floor at 1 -- a head with fixtures never
            # presents less than a single fixture's hardware.
            declared = self.zone_floor_areas.get(zone_name)
            if declared is not None:
                water_closets = max(
                    1, round(float(declared) / SANITARY_FLOOR_AREA_M2_PER_WC),
                )
                return (
                    SANITARY_HIGH_TOUCH_AREA_M2_PER_WC
                    * water_closets
                    * self._high_touch_area_effective_scale(zone_class)
                )
        return (
            HIGH_TOUCH_AREA_M2[zone_class]
            * self._high_touch_area_effective_scale(zone_class)
        )

    def _high_touch_area_effective_scale(self, zone_class: str) -> float:
        """Global sweep axis composed with the per-class multiplier."""
        return (
            self.high_touch_area_scale
            * self.high_touch_area_scale_by_zone_class.get(zone_class, 1.0)
        )

    def _zone_floor_area_m2(self, unit_name: str) -> float:
        """Declared deck area, else the unit's air volume over a deck height.

        Sanitary zones declare ``floor_area_m2`` on the layout. Everything
        else derives a floor area from ``_air_unit_volume`` -- which already
        resolves a cabin compartment to its berth share of the block, so a
        stateroom gets a per-stateroom floor area with no new partition --
        over ``PASSENGER_DECK_HEIGHT_M``. A unit with no positive area
        resolves to ``EMESIS_DEPOSITION_AREA_M2`` so the caller degrades to
        the bolus footprint rather than dividing by zero.
        """
        declared = self.zone_floor_areas.get(unit_name)
        if declared is not None and float(declared) > 0.0:
            return float(declared)
        volume = self._air_unit_volume(unit_name)
        if not math.isfinite(volume) or volume <= 0.0:
            return EMESIS_DEPOSITION_AREA_M2
        area = volume / PASSENGER_DECK_HEIGHT_M
        if not math.isfinite(area) or area <= 0.0:
            return EMESIS_DEPOSITION_AREA_M2
        return area

    def _fomite_surface_contacts(
        self,
        zone_name: str,
        agent: KorkinAgent | None,
        epoch: int,
    ) -> float:
        if agent is not None and self._on_service_duty(agent, zone_name, epoch):
            # SURF-KO-01 knocks the shift out, not the zone: an on-duty food
            # employee takes the diner rate Jin measured in the same
            # restaurant in the same hour, rather than falling back on its
            # zone's class -- a service zone classes as ``galley``, which is
            # the staff rate again and would knock nothing out.
            hourly = (
                SURFACE_CONTACTS_PER_HOUR["dining"]
                if self.service_surface_knockout
                else CREW_SERVICE_SURFACE_CONTACTS_PER_HOUR
            )
        else:
            hourly = SURFACE_CONTACTS_PER_HOUR[self._fomite_zone_class(zone_name)]
        return hourly * self.clock.hours_per_epoch

    def _fomite_is_eating(self, target: KorkinAgent, epoch: int) -> bool:
        return self._scheduled_activity(target, epoch).startswith("Meal")

    def _fomite_mouth_contacts(
        self,
        target: KorkinAgent,
        epoch: int,
        rng: np.random.Generator | None = None,
        *,
        contact_scale: float = 1.0,
        allow_eating_rate: bool = True,
    ) -> float:
        source = self.rng if rng is None else rng
        mean, sd = (
            EATING_MOUTH_CONTACTS_PER_HOUR
            if (allow_eating_rate and self._fomite_is_eating(target, epoch))
            else NON_EATING_MOUTH_CONTACTS_PER_HOUR
        )
        return max(
            0.0,
            float(source.normal(mean, sd))
            * self.clock.hours_per_epoch
            * max(0.0, float(contact_scale)),
        )

    def _draw_surface_to_hand(
        self,
        rng: np.random.Generator,
    ) -> tuple[float, float, float]:
        """The three surface->hand draws, in the pooled order."""
        hand_area = rng.uniform(*HAND_AREA_CM2_RANGE) / 1.0e4
        used_fraction = rng.uniform(*SURFACE_CONTACT_FRACTION_RANGE)
        transfer_efficiency = min(
            1.0,
            max(0.0, float(rng.lognormal(*SURFACE_TO_HAND_LOGNORMAL))),
        )
        return hand_area, used_fraction, transfer_efficiency

    def _fomite_pickup_request(
        self,
        target: KorkinAgent,
        zone_name: str,
        surface_mass: float,
        epoch: int,
    ) -> float:
        """Mass one target transfers from surface to hands."""
        return self._fomite_pickup_request_for_area(
            target,
            zone_name,
            surface_mass,
            self._fomite_surface_area(zone_name),
            epoch,
        )

    def _fomite_pickup_request_for_area(
        self,
        target: KorkinAgent,
        zone_name: str,
        surface_mass: float,
        surface_area_m2: float,
        epoch: int,
    ) -> float:
        """Mass one target transfers to hands from a mass spread over an area.

        Shared by the zone-wide pool (``_fomite_pickup_request``, area =
        the unit's high-touch inventory) and the localised emesis patch
        (area = the patch's share of that inventory), so the transfer chain
        is identical in both and only the areal denominator differs.
        """
        if (
            self._cabin_confinement_active(target)
            and not self._cabin_fomite_scoped(target, zone_name)
            and not self._fomite_transit_corridor_active(target, zone_name, epoch)
        ):
            return 0.0
        hand_area, used_fraction, transfer_efficiency = (
            self._draw_surface_to_hand(self._fomite_rng(target, zone_name))
        )
        request = (
            self._fomite_surface_contacts(zone_name, target, epoch)
            * self._fomite_unit_presence(target, zone_name, epoch)
            * (used_fraction * hand_area / surface_area_m2)
            * transfer_efficiency
            * surface_mass
        )
        return min(surface_mass, max(0.0, request))

    def _fomite_pickup_requests_by_class(
        self,
        target: KorkinAgent,
        zone_name: str,
        epoch: int,
        pathogen_id: str,
    ) -> dict[str, float] | None:
        """One target's per-item-class pickup requests (per-surface arm).

        ``None`` for a confined target out of its own cabin's scope — no
        draws, exactly as the pooled request's 0.0. Under ``own_cabin`` an
        in-scope confined target takes its three surface->hand draws off
        the dedicated cabin stream, so out-of-scope confined targets consume
        no extra shared-stream draws.
        """
        if (
            self._cabin_confinement_active(target)
            and not self._cabin_fomite_scoped(target, zone_name)
            and not self._fomite_transit_corridor_active(target, zone_name, epoch)
        ):
            return None
        hand_area, used_fraction, transfer_efficiency = (
            self._draw_surface_to_hand(self._fomite_rng(target, zone_name))
        )
        contacts = (
            self._fomite_surface_contacts(zone_name, target, epoch)
            * self._fomite_unit_presence(target, zone_name, epoch)
        )
        inv = self._per_surface_inventory(
            zone_name, self._fomite_surface_area_pooled(zone_name),
        )
        return self._per_surface.pickup_requests(
            inv, zone_name, pathogen_id, contacts,
            used_fraction, hand_area, transfer_efficiency,
        )

    def _fomite_pickup_requests_by_instance(
        self,
        target: KorkinAgent,
        zone_name: str,
        epoch: int,
        pathogen_id: str,
    ) -> dict[tuple[str, str, str, int], float] | None:
        """One target's per-instance pickup requests (item_instances arm).

        Each contact draws one reachable instance from the resolved
        inventory (class by ``touch_share``, then a uniform instance).
        A hit on an instance below the one-copy gate contributes no
        request and consumes no transfer draws (TOUCH-PATCH spec 3.3);
        a hit above it requests at that instance's own areal density,
        ``used_fraction * hand_area / area(instance) * transfer_eff *
        mass(instance)`` capped at the instance mass, and takes the
        three surface->hand draws. Fractional contact counts resolve by
        stochastic rounding on the same stream. ``None`` for a confined
        target out of scope, exactly as the by-class request.
        """
        if (
            self._cabin_confinement_active(target)
            and not self._cabin_fomite_scoped(target, zone_name)
            and not self._fomite_transit_corridor_active(target, zone_name, epoch)
        ):
            return None
        state = self._per_surface
        rng = self._fomite_rng(target, zone_name)
        contacts = (
            self._fomite_surface_contacts(zone_name, target, epoch)
            * self._fomite_unit_presence(target, zone_name, epoch)
        )
        inv = self._per_surface_inventory(
            zone_name, self._fomite_surface_area_pooled(zone_name),
        )
        stats = state.touch_stats.setdefault(
            (zone_name, pathogen_id), {"touches": 0, "hits": 0},
        )
        n_touches = int(contacts)
        if rng.uniform() < contacts - n_touches:
            n_touches += 1
        requests: dict[tuple[str, str, str, int], float] = {}
        for _ in range(n_touches):
            stats["touches"] += 1
            key = state.sample_touch(inv, zone_name, pathogen_id, rng)
            instance_mass = state.mass.get(key, 0.0)
            if not pickup_gate_open(instance_mass):
                continue
            stats["hits"] += 1
            hand_area, used_fraction, transfer_efficiency = (
                self._draw_surface_to_hand(rng)
            )
            request = (
                used_fraction
                * hand_area
                / state.instance_area(inv, key[2], key[3])
                * transfer_efficiency
                * instance_mass
            )
            requests[key] = requests.get(key, 0.0) + min(
                instance_mass, max(0.0, request),
            )
        return requests

    @staticmethod
    def _hand_to_surface_drying(profile: dict | None) -> float:
        """Drying-state multiplier on hand -> surface transfer efficiency.

        Neutral (1.0) unless a profile opts in, and it draws nothing: which
        drying state applies to a continuously recontaminated hand is not
        measured, so the axis is swept rather than valued.
        """
        value = (profile or {}).get(
            "hand_to_surface_drying_multiplier",
            HAND_TO_SURFACE_DRYING_MULTIPLIER,
        )
        return min(1.0, max(0.0, float(value)))

    def _hand_inactivation_rate(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
    ) -> float:
        existing = agent.hand_inactivation_rate_by_pathogen.get(pathogen_id)
        if existing is not None:
            return existing
        configured = (profile or {}).get("hand_inactivation_rate_per_hour")
        if isinstance(configured, (list, tuple)) and len(configured) >= 2:
            rate = float(self.rng.uniform(float(configured[0]), float(configured[1])))
        elif configured is None:
            rate = float(self.rng.uniform(*HAND_INACTIVATION_RATE_PER_HOUR_RANGE))
        else:
            rate = float(configured)
        agent.hand_inactivation_rate_by_pathogen[pathogen_id] = max(rate, 0.0)
        return agent.hand_inactivation_rate_by_pathogen[pathogen_id]

    def _hand_carriage_propensity(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> float:
        """This host's probability that a defecation contaminates its hand.

        A per-host-per-infection beta-binomial draw (Liu 2013 Table 3): some
        infected hosts never carry at all, which a per-event common rate
        cannot express.
        """
        existing = agent.hand_carriage_propensity_by_pathogen.get(pathogen_id)
        if existing is not None:
            return existing
        propensity = float(self.rng.beta(*HAND_CARRIAGE_PROPENSITY_BETA))
        agent.hand_carriage_propensity_by_pathogen[pathogen_id] = propensity
        return propensity

    def _hand_hygiene_efficacy(self, profile: dict | None) -> float:
        configured = (profile or {}).get(
            "hand_hygiene_efficacy_log10_reduction",
        )
        if isinstance(configured, (list, tuple)) and len(configured) >= 4:
            mean, sd, low, high = map(float, configured[:4])
        elif isinstance(configured, (list, tuple)) and len(configured) >= 2:
            mean, sd = map(float, configured[:2])
            low, high = 0.0, 1.89
        else:
            mean, sd, low, high = HAND_HYGIENE_EFFICACY_LOG10
        return float(np.clip(self.rng.normal(mean, sd), low, high))

    def _replenish_hand(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
        zone_name: str | None = None,
    ) -> None:
        """Relax one host's hand load over one epoch.

        A profile declaring ``stool_events_per_day`` runs the event-driven
        arm; a profile without that declaration keeps the continuous
        relaxation toward the ceiling. The event-driven arm splits on
        ``hand_reservoir_mode``: ``hygiene_cycle`` runs the practice cycle
        of tranche 51 (compliance-gated washes, routine washes, self-contact
        re-loading, post-wash wet window). The pre-repair ``wash_reuptake``
        and ``spike_decay`` modes were retired in PR-06 and fail closed.
        """
        target = agent.get_pathogen_hand_target(pathogen_id, profile or {})
        current = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
        pending_held = agent.hand_protected_pending_by_pathogen.get(
            pathogen_id, 0.0,
        )
        if (
            target <= 0.0
            and current <= 0.0
            and not (
                self.hand_sequester_fill == "any_load" and pending_held > 0.0
            )
        ):
            return
        rate = self._hand_inactivation_rate(agent, pathogen_id, profile)
        survival = math.exp(-rate * self.clock.hours_per_epoch)
        events_per_day = self._stool_event_rate_per_day(
            agent, pathogen_id, profile,
        )
        if events_per_day is None:
            # Continuous-arm profiles still practise routine hygiene:
            # non-bathroom washes suppress the relaxed accessible load
            # (the protected compartment floors every wash),
            # self-contact ticks reload from the own-environment pool,
            # and every wash act marks the wet window.
            practice = self._hand_practice(agent, pathogen_id)
            protected, accessible = self._hand_protected_decay(
                agent, pathogen_id, current, practice,
            )
            self._hand_partition_add(
                pathogen_id, "sink_inactivation",
                accessible * (1.0 - survival),
            )
            self._hand_partition_add(
                pathogen_id, "source_relaxation",
                target * (1.0 - survival),
            )
            accessible = target + (accessible - target) * survival
            accessible = self._hand_external_sequester(
                agent, pathogen_id, protected, accessible,
            )
            accessible, wet_seconds = self._hand_practice_epoch(
                agent, pathogen_id, profile, target, practice,
                accessible,
            )
            agent.hand_load_by_pathogen[pathogen_id] = (
                accessible + protected
            )
            agent.hand_protected_load_by_pathogen[pathogen_id] = (
                protected
            )
            self._set_hand_wet_factor(agent, pathogen_id, wet_seconds)
            return
        self._replenish_hand_hygiene_cycle(
            agent, pathogen_id, profile, zone_name, target, current,
            rate, survival, events_per_day,
        )

    def _hand_practice(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> dict[str, float]:
        """This host's persistent hygiene-practice traits (hygiene_cycle).

        Drawn once per infection: post-visit wash compliance, the routine
        non-bathroom wash rate, and the self-contact re-loading tick rate.
        """
        existing = agent.hand_practice_by_pathogen.get(pathogen_id)
        if existing is not None:
            return existing
        practice = {
            "wash_compliance": float(
                self.rng.uniform(*HAND_WASH_COMPLIANCE_RANGE),
            ),
            "routine_washes_per_day": float(
                self.rng.uniform(*ROUTINE_WASHES_PER_DAY_RANGE),
            ),
            "self_contacts_per_day": float(
                self.rng.uniform(*SELF_CONTACT_TICKS_PER_DAY_RANGE),
            ),
            # Sheltered inactivation of the wash-resistant protected
            # compartment (NORO-HAND-CARRIAGE-01 ii).
            "protected_inactivation_per_hour": float(
                self.rng.uniform(
                    *HAND_PROTECTED_INACTIVATION_PER_HOUR_RANGE,
                ),
            ),
            # Settling rate at which a contaminating event's queued
            # sequester draw reaches the protected sites (iii).
            "protected_sequester_per_hour": 1.0
            / float(
                self.rng.uniform(*HAND_PROTECTED_SEQUESTER_HOURS_RANGE),
            ),
        }
        agent.hand_practice_by_pathogen[pathogen_id] = practice
        return practice

    def _hand_wash_act(self) -> tuple[float, float]:
        """One wash act: (log10 efficacy drawn, wet seconds marked).

        Soap use is drawn per act at the observed share, then efficacy from
        that act's family (tranche 51 section 3). The wet seconds are the
        residual-moisture window Patrick 1997 showed controls deposit-side
        translocation.
        """
        mean, sd, low, high = (
            HAND_WASH_EFFICACY_SOAP_LOG10
            if self.rng.random() < HAND_WASH_SOAP_SHARE
            else HAND_WASH_EFFICACY_WATER_LOG10
        )
        efficacy = float(np.clip(self.rng.normal(mean, sd), low, high))
        wet = float(self.rng.uniform(*HAND_WET_SECONDS_RANGE))
        return efficacy, wet

    def _hand_protected_decay(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        current: float,
        practice: dict[str, float],
    ) -> tuple[float, float]:
        """Decay the protected compartment; returns (protected, accessible).

        The recorded ``hand_load`` is the rinse's total -- accessible plus
        the wash-resistant part sequestered in subungual/crease sites
        (NORO-HAND-CARRIAGE-01). External draws (deposits, pickups) act on
        the total, so the protected share is clamped to what remains;
        everything above it is the compartment washes can reach. Sheltered
        material decays at its own per-infection rate, an order below the
        fingertip-pad inactivation the accessible part sees, and gains the
        epoch's settled share of the queued sequester draws -- fresh
        event contamination takes days to become wash-proof, so until it
        settles it is neither accessible nor counted in the rinse.
        """
        stored = agent.hand_protected_load_by_pathogen.get(
            pathogen_id, 0.0,
        )
        protected = min(stored, current)
        protected *= math.exp(
            -practice["protected_inactivation_per_hour"]
            * self.clock.hours_per_epoch
        )
        # Sheltered decay returns the lost share to the accessible side of
        # the same rinse total -- the shipped split is a leak, not a kill.
        self._hand_partition_add(
            pathogen_id, "internal_protected_leak",
            min(stored, current) - protected,
        )
        accessible = max(0.0, current - protected)
        pending = agent.hand_protected_pending_by_pathogen.get(
            pathogen_id, 0.0,
        )
        if pending > 0.0:
            settle = pending * (
                1.0
                - math.exp(
                    -practice["protected_sequester_per_hour"]
                    * self.clock.hours_per_epoch
                )
            )
            protected += settle
            agent.hand_protected_pending_by_pathogen[pathogen_id] = (
                pending - settle
            )
            self._hand_partition_add(
                pathogen_id, "internal_sequester_settled", settle,
            )
        if protected > 0.0 or (
            agent.hand_protected_pending_by_pathogen.get(pathogen_id, 0.0)
            > 0.0
        ):
            self._hand_prov_note(agent, pathogen_id, "holds_protected")
        return protected, accessible

    def _hand_practice_epoch(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
        target: float,
        practice: dict[str, float],
        accessible: float,
    ) -> tuple[float, float]:
        """One epoch's routine washes and own-environment self-contact ticks.

        Returns ``(accessible_load, wet_seconds)``; the wash acts strip
        only the accessible part (the protected compartment is
        unreachable, NORO-HAND-CARRIAGE-01 iii). Each self-contact tick
        draws a measured surface->hand fraction of the host's own-
        environment pool -- the concentrated personal reservoir its own
        deposits built (own cabin fittings/home zone, bookkept by
        ``_credit_own_environment_pool`` and decaying at the profile's
        surface inactivation rate) -- rather than a fixed propensity-
        scaled increment.
        """
        wet_seconds = 0.0
        routine = max(0, int(self.rng.poisson(
            practice["routine_washes_per_day"]
            * self.clock.day_fraction_per_epoch,
        )))
        for _ in range(routine):
            efficacy, wet = self._hand_wash_act()
            stripped = accessible * math.pow(10.0, -efficacy)
            self._hand_partition_add(
                pathogen_id, "sink_wash_routine", accessible - stripped,
            )
            accessible = stripped
            wet_seconds += wet
        pool = (
            agent.hand_self_pool_by_pathogen.get(pathogen_id, 0.0)
            * self._surface_survival(profile)
        )
        ticks = max(0, int(self.rng.poisson(
            practice["self_contacts_per_day"]
            * self.clock.day_fraction_per_epoch,
        )))
        for _ in range(ticks):
            if pool <= 0.0:
                break
            uptake = min(
                1.0,
                max(0.0, float(self.rng.lognormal(*SURFACE_TO_HAND_LOGNORMAL))),
            )
            gain = min(pool, pool * uptake)
            before = accessible
            if target > 0.0:
                accessible = min(target, accessible + gain)
            else:
                # A non-shedding carrier has no stool-linked target ceiling;
                # self-contact moves own-environment mass onto the hand.
                accessible += gain
            delta = accessible - before
            self._hand_partition_add(
                pathogen_id, "source_self_reload", max(0.0, delta),
            )
            # A tick on an over-target load clips down to the ceiling --
            # a real loss, not a reload.
            self._hand_partition_add(
                pathogen_id, "sink_self_clip", max(0.0, -delta),
            )
            pool -= gain
        agent.hand_self_pool_by_pathogen[pathogen_id] = pool
        return accessible, wet_seconds

    def _credit_own_environment_pool(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        unit_name: str,
        deposit: float,
    ) -> None:
        """Bookkeep a hand deposit on the host's own environment.

        The own-environment pool (NORO-HAND-CARRIAGE-01 iv) counts only
        what this host put on its own fittings -- its own cabin
        compartment key, or its ``home_zone`` on hulls without cabin
        compartments. A deposit on any other unit belongs to someone
        else's environment and stays only in the shared surface pool.
        """
        if deposit <= 0.0:
            return
        own = unit_name == agent.home_zone
        if not own and self._is_cabin_compartment(unit_name):
            parent = self.compartment_parent(unit_name)
            own = (
                parent == agent.home_zone
                and unit_name
                == self._cabin_compartment_key(parent, agent)
            )
        if not own:
            return
        agent.hand_self_pool_by_pathogen[pathogen_id] = (
            agent.hand_self_pool_by_pathogen.get(pathogen_id, 0.0)
            + deposit
        )

    def _set_hand_wet_factor(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        wet_seconds: float,
    ) -> None:
        """Epoch deposit-side drying blend for this host (PRACTICE-01 iv).

        The shipped hand->surface distribution is a wet-contact
        parameterisation; a hand is wet for ``wet_seconds`` of the epoch and
        dry otherwise, when it deposits at ``dry`` times that calibration.
        The expected blend applies to every donor-hand deposit path.
        """
        epoch_seconds = self.clock.hours_per_epoch * 3600.0
        wet_share = min(1.0, max(0.0, wet_seconds) / max(epoch_seconds, 1.0))
        dry = float(self.rng.uniform(*HAND_DRY_TRANSFER_MULTIPLIER_RANGE))
        agent.hand_wet_transfer_by_pathogen[pathogen_id] = (
            wet_share + (1.0 - wet_share) * dry
        )

    def _hand_deposit_factor(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> float:
        """Wet/dry deposit multiplier; 1.0 outside the hygiene_cycle arm."""
        return agent.hand_wet_transfer_by_pathogen.get(pathogen_id, 1.0)

    def _replenish_hand_hygiene_cycle(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
        zone_name: str | None,
        target: float,
        current: float,
        inactivation_rate: float,
        survival: float,
        events_per_day: float,
    ) -> None:
        """Practice-cycle arm of ``_replenish_hand`` (NORO-HAND-PRACTICE-01).

        A stool event is a bathroom visit: the hand contaminates when the
        host's carriage propensity fires, and the visit ends in a wash only
        when this host's compliance draw fires -- a coin flip, not a
        certainty. Routine non-bathroom washes run as their own Poisson
        stream, and routine self-contact ticks reload the hand between
        visits at a propensity-scaled increment capped at the visit ceiling.
        Every wash act marks a residual-moisture window that drives the
        epoch's deposit-side drying blend.

        At epoch granularity the placement of events inside the hour is
        unidentifiable; the declared order is decay, then the visit's
        contaminate-then-maybe-wash, then routine washes, then ticks --
        so an event row reads the post-visit residual and a routine row
        reads the tick equilibrium.
        """
        wet_seconds = 0.0
        if pathogen_id not in agent.hand_load_by_pathogen:
            propensity = self._hand_carriage_propensity(agent, pathogen_id)
            current = self._stationary_hand_load(
                target, inactivation_rate,
                events_per_day * propensity,
            )
            efficacy, wet = self._hand_wash_act()
            current *= math.pow(10.0, -efficacy)
            wet_seconds += wet
            if current > 0.0 and target > 0.0:
                agent.hand_source_agent_by_pathogen[pathogen_id] = agent.agent_id
            self._hand_partition_add(
                pathogen_id, "source_priming", current,
            )
        practice = self._hand_practice(agent, pathogen_id)
        protected, accessible = self._hand_protected_decay(
            agent, pathogen_id, current, practice,
        )
        stripped = accessible * survival
        self._hand_partition_add(
            pathogen_id, "sink_inactivation", accessible - stripped,
        )
        accessible = self._hand_external_sequester(
            agent, pathogen_id, protected, stripped,
        )
        propensity = self._hand_carriage_propensity(agent, pathogen_id)
        if self._stool_event_occurs(events_per_day):
            accessible, visit_wet = self._apply_stool_visit_hand_event(
                agent, pathogen_id, profile, zone_name,
                target, accessible, propensity, practice,
            )
            wet_seconds += visit_wet
        accessible, wet = self._hand_practice_epoch(
            agent, pathogen_id, profile, target, practice, accessible,
        )
        wet_seconds += wet
        agent.hand_load_by_pathogen[pathogen_id] = accessible + protected
        agent.hand_protected_load_by_pathogen[pathogen_id] = protected
        self._set_hand_wet_factor(agent, pathogen_id, wet_seconds)

    def _apply_stool_visit_hand_event(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
        zone_name: str | None,
        target: float,
        accessible: float,
        propensity: float,
        practice: dict[str, Any],
    ) -> tuple[float, float]:
        """Apply one bathroom stool event: hand contamination, wash, and flush."""
        wet_seconds = 0.0
        if self.rng.random() < propensity:
            accessible = self._contaminate_hand_from_stool_visit(
                agent, pathogen_id, target, accessible,
            )
        if self.rng.random() < practice["wash_compliance"]:
            efficacy, wet = self._hand_wash_act()
            stripped = accessible * math.pow(10.0, -efficacy)
            self._hand_partition_add(
                pathogen_id, "sink_wash_visit", accessible - stripped,
            )
            accessible = stripped
            wet_seconds += wet
        self._route_stool_event_venue(agent, pathogen_id, profile, zone_name)
        return accessible, wet_seconds

    def _contaminate_hand_from_stool_visit(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        target: float,
        accessible: float,
    ) -> float:
        """Top up accessible hand load and queue stool-linked subungual mass."""
        if target > accessible and target > 0.0:
            agent.hand_source_agent_by_pathogen[pathogen_id] = agent.agent_id
        self._hand_partition_add(
            pathogen_id, "source_stool_topup", max(0.0, target - accessible),
        )
        accessible = max(accessible, target)
        sequestered = math.pow(
            10.0,
            self.rng.uniform(
                math.log10(HAND_PROTECTED_SEQUESTER_GEC_RANGE[0]),
                math.log10(HAND_PROTECTED_SEQUESTER_GEC_RANGE[1]),
            ),
        )
        # Only a shedding target can queue stool-linked protected mass;
        # target <= 0 hosts consume the draw without producing copies.
        if target <= 0.0:
            return accessible
        # Liu 2013 Table 3 measured post-bathroom protected loads (50-3200 GEC)
        # on symptomatic gastroenteritis hosts. For non-symptomatic formed-stool
        # shedding, bound queued protected mass by that visit's stool target
        # so low-titre shedding cannot exceed the contaminating event (McNeil 2001).
        inf_rec = agent.infections.get(pathogen_id)
        is_symptomatic_host = (
            inf_rec is not None
            and inf_rec.get("illness") == IllnessStatus.SYMPTOMATIC
        )
        queued = sequestered if is_symptomatic_host else min(sequestered, target)
        pending = agent.hand_protected_pending_by_pathogen.get(pathogen_id, 0.0)
        agent.hand_protected_pending_by_pathogen[pathogen_id] = pending + queued
        self._hand_partition_add(pathogen_id, "source_stool_draw", queued)
        self._hand_prov_note(agent, pathogen_id, "fill_stool")
        return accessible

    def _route_stool_event_venue(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
        zone_name: str | None,
    ) -> None:
        """Route one defecation event's venue to its two consumers.

        The event's location resolves through the same structural rule as
        every other sanitary visit (home -> own fittings, otherwise the
        serving head). The venue is resolved at every event regardless of
        which consumer is on -- ``_sanitary_venue`` is deterministic and
        consumes no RNG -- and the consumers gate independently: visit
        mode gates the fomite reroute, the flush route gates on its own
        fraction.
        """
        venue = (
            self._sanitary_venue(zone_name, agent)
            if zone_name is not None
            else None
        )
        if self.sanitary_visit_mode != "none" and venue is not None:
            self._sanitary_stool_venues.setdefault(
                pathogen_id, {},
            )[agent.agent_id] = venue
        # ``zone_name`` here is the already-compartmented cabin key, which
        # ``_sanitary_venue`` cannot match to a corridor-named ``home_zone``;
        # the compartment IS the own-fittings venue that home resolves to.
        flush_venue = venue
        if (
            flush_venue is None
            and zone_name is not None
            and self._is_cabin_compartment(zone_name)
        ):
            flush_venue = zone_name
        if flush_venue is None:
            return
        # Strict 3-way bowl mass conservation (ADV-008):
        #   aerosol_load + fixture_surface_deposited + blackwater == bowl_copies
        bowl_copies = self._stool_bowl_copies(agent, pathogen_id, profile)
        if bowl_copies is None:
            return
        dispersion = self._flush_dispersion_fraction(agent, pathogen_id)
        dispersed_copies = bowl_copies * dispersion
        aerosol_load = 0.0
        if self.flush_aerosol_fraction > 0.0 and (
            self.zone_types.get(flush_venue) == "Sanitary"
            or self.flush_cabin_emission
        ):
            aerosol_load = self._emit_flush(
                agent, pathogen_id, profile, flush_venue,
                bowl_copies=dispersed_copies,
            )
        remaining_frac = (
            max(0.0, 1.0 - aerosol_load / dispersed_copies)
            if dispersed_copies > 0.0
            else 0.0
        )
        surface_deposited = self._emit_flush_surface(
            agent, pathogen_id, flush_venue, dispersed_copies, remaining_frac,
        )
        self.blackwater_tank.add_copies(
            pathogen_id,
            max(0.0, bowl_copies - aerosol_load - surface_deposited),
            "stool",
        )

    def _stationary_hand_load(
        self,
        target: float,
        inactivation_rate_per_hour: float,
        events_per_day: float,
    ) -> float:
        """Hand load for a host first seen mid-illness.

        A host that has been shedding since before this epoch has already
        defecated; starting its hand at zero would make every host's first
        exposure depend on when the first event happens to fall. The backward
        recurrence time of a Poisson process is exponential with the same
        rate, so the load is the ceiling decayed over that draw.
        """
        rate = max(events_per_day, 1e-9)
        since_days = float(self.rng.exponential(1.0 / rate))
        return target * math.exp(
            -inactivation_rate_per_hour * since_days * HOURS_PER_DAY,
        )

    def _stool_event_occurs(self, events_per_day: float) -> bool:
        """Whether at least one defecation event falls in this epoch."""
        expected = max(0.0, events_per_day) * self.clock.day_fraction_per_epoch
        probability = 1.0 - math.exp(-expected)
        return bool(self.rng.random() < probability)

    def _stool_event_rate_per_day(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
    ) -> float | None:
        """Defecation events per day for one host, or ``None``.

        ``None`` means the profile declares no stool-event arms, so this host's
        hand is maintained by the continuous path instead.
        """
        arms = (profile or {}).get("stool_events_per_day")
        if not isinstance(arms, dict):
            return None
        baseline = float(arms.get(
            "baseline", BASELINE_STOOL_EVENTS_PER_DAY,
        ))
        if not self._diarrhoea_active(agent, pathogen_id, profile or {}):
            return baseline
        return float(arms.get(
            "diarrhoeal", DIARRHOEAL_STOOL_EVENTS_PER_DAY,
        ))

    def _diarrhoea_active(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict,
    ) -> bool:
        """Whether this host is passing diarrhoeal stool in this epoch.

        Three conditions, all independent of the RNA it emits: the host is
        currently symptomatic, its drawn symptom axes include diarrhoea, and
        the phase its infection age falls in declares the diarrhoeal feature.
        A never-symptomatic, incubating or convalescent host therefore sheds
        RNA on its own curve while defecating at the non-diarrhoeal rate.
        """
        eligible = self._symptomatic_phase(agent, pathogen_id, profile)
        if eligible is None:
            return False
        phase, _ = eligible
        if not has_symptom_axis(
            agent.infections.get(pathogen_id) or {}, DIARRHOEA_AXIS,
        ):
            return False
        features = set(phase.get("features", []))
        return bool(features & DIARRHOEAL_PHASE_FEATURES)

    def _apply_hand_hygiene(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """Apply the configured hygiene event after hand relaxation."""
        hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
        if hand <= 0.0:
            return
        hygiene_rate = float((profile or {}).get(
            "hand_hygiene_rate_per_hour",
            HAND_HYGIENE_RATE_PER_HOUR_DEFAULT,
        ))
        event_probability = 1.0 - math.exp(
            -max(hygiene_rate, 0.0) * self.clock.hours_per_epoch,
        )
        if event_probability > 0.0 and self.rng.random() < event_probability:
            # The wash acts on the accessible part only: the protected
            # compartment (always zero outside hygiene_cycle, where the
            # arithmetic below is identical to multiplying the whole
            # load) floors the act (NORO-HAND-CARRIAGE-01 iii).
            protected = min(
                agent.hand_protected_load_by_pathogen.get(pathogen_id, 0.0),
                hand,
            )
            accessible = max(0.0, hand - protected)
            stripped = protected + accessible * math.pow(
                10.0, -self._hand_hygiene_efficacy(profile),
            )
            self._hand_partition_add(
                pathogen_id, "sink_wash_epoch", hand - stripped,
            )
            hand = stripped
        agent.hand_load_by_pathogen[pathogen_id] = max(hand, 0.0)

    def _hand_partition_add(
        self,
        pathogen_id: str,
        key: str,
        amount: float,
    ) -> None:
        """One cumulative hand-reservoir mass-ledger entry (audit only).

        The EXTERNAL-SEQUESTER (spec section 6) mass partition counts every
        mutation of ``hand_load + pending`` as a source, a sink, or an
        internal flow; the readout closes ``sources = sinks + residual``.
        """
        if not amount:
            return
        bucket = self.hand_partition.setdefault(pathogen_id, {})
        bucket[key] = bucket.get(key, 0.0) + float(amount)

    def _hand_prov_note(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        key: str,
    ) -> None:
        """Mark a carrier-provenance fact for the audit's fill witness."""
        entry = self.hand_provenance.setdefault(pathogen_id, {}).setdefault(
            agent.agent_id, {},
        )
        entry[key] = True

    def _hand_sequester_capacity(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> float:
        """This host's protected-compartment capacity, drawn once lazily.

        The same log-uniform 50--3200 GEC family the shipped per-event
        stool sequester draw uses, re-read as the compartment's total
        room rather than an event payload (EXTERNAL-SEQUESTER section 3.1,
        declared Grade C there).
        """
        capacity = agent.hand_sequester_capacity_by_pathogen.get(
            pathogen_id,
        )
        if capacity is None:
            capacity = math.pow(
                10.0,
                self.rng.uniform(
                    math.log10(HAND_PROTECTED_SEQUESTER_GEC_RANGE[0]),
                    math.log10(HAND_PROTECTED_SEQUESTER_GEC_RANGE[1]),
                ),
            )
            agent.hand_sequester_capacity_by_pathogen[pathogen_id] = (
                capacity
            )
        return capacity

    def _hand_external_sequester(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        protected: float,
        accessible: float,
    ) -> float:
        """Queue acquired accessible mass for the protected sites.

        ``hand_sequester_fill: any_load`` (EXTERNAL-SEQUESTER section 3.1):
        the shipped arm lets only propensity-fired stool-linked draws
        reach the wash-proof compartment; this arm lets externally
        acquired load migrate too, bounded by the host's drawn capacity
        and what pending has already claimed. Placed after the epoch's
        sheltered decay and before routine washes/ticks, per the spec's
        declared order. Returns the accessible remainder.
        """
        if self.hand_sequester_fill != "any_load" or accessible <= 0.0:
            return accessible
        pending = agent.hand_protected_pending_by_pathogen.get(
            pathogen_id, 0.0,
        )
        migrate = min(
            max(
                0.0,
                self._hand_sequester_capacity(agent, pathogen_id)
                - protected
                - pending,
            ),
            accessible,
        )
        if migrate <= 0.0:
            return accessible
        agent.hand_protected_pending_by_pathogen[pathogen_id] = (
            pending + migrate
        )
        self._hand_partition_add(
            pathogen_id, "internal_sequester_migrated", migrate,
        )
        self._hand_prov_note(agent, pathogen_id, "fill_external")
        return accessible - migrate

    def _hand_residual_mouth_sweep(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
    ) -> None:
        """Per-epoch residual hand->mouth draw for susceptible carriers.

        ``hand_residual_mouthing: per_epoch`` (EXTERNAL-SEQUESTER
        section 3.3): under the discrete arm the shipped mouth step
        fires only at pickup instants, so mass that survives on the
        hand is never re-exposed to a swallow. Each susceptible host
        holding load books the shipped
        ``contacts x f x e x hand_load`` draw once per epoch -- the
        counterpart of the continuous solver's integrated mouth term --
        and loses the mouthed dose exactly as a pickup delivery does.
        """
        if self.hand_residual_mouthing != "per_epoch":
            return
        seen: set[int] = set()
        for zone_name, occupants in zone_occupants.items():
            for agent in occupants:
                if agent.agent_id in seen:
                    continue
                seen.add(agent.agent_id)
                self._hand_residual_mouth_agent(
                    agent, epoch, zone_name, pathogen_id,
                    agent_doses, agent_pathway_doses,
                )

    def _hand_residual_mouth_agent(
        self,
        agent: KorkinAgent,
        epoch: int,
        zone_name: str,
        pathogen_id: str,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
    ) -> None:
        hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
        if hand <= 0.0:
            return
        if agent not in self._get_susceptible([agent], pathogen_id):
            return
        dose = self._hand_to_mouth_dose(
            agent, epoch, hand,
            self._fomite_rng(agent, zone_name),
        )
        if dose <= 0.0:
            return
        agent.hand_load_by_pathogen[pathogen_id] = hand - dose
        credited = self._accumulate(
            agent.agent_id, "fomite", dose,
            agent_doses, agent_pathway_doses,
        )
        self._obs_credit_fomite_compartment_dose(
            agent.agent_id,
            pathogen_id,
            credited,
            self._obs_hand_surface_compartments.get((agent.agent_id, pathogen_id)),
        )
        if agent.hand_load_by_pathogen.get(pathogen_id, 0.0) <= 0.0:
            self._obs_hand_surface_compartments.pop((agent.agent_id, pathogen_id), None)
        self._record_passive_hand_mouth_dose(
            pathogen_id,
            agent.agent_id,
            agent.hand_source_agent_by_pathogen.get(pathogen_id),
            credited,
        )
        self._hand_partition_add(
            pathogen_id, "sink_mouth_residual", dose,
        )

    @staticmethod
    def _emesis_range(
        profile: dict | None,
        key: str,
        default: tuple[float, float],
    ) -> tuple[float, float]:
        value = (profile or {}).get(key)
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            low, high = float(value[0]), float(value[1])
            if low > 0.0 and high >= low:
                return low, high
        return default

    @staticmethod
    def _log_uniform_mean(low: float, high: float) -> float:
        """Arithmetic mean of a log-uniform variate on [low, high]."""
        return (high - low) / math.log(high / low)

    def _emesis_host_titre(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict,
    ) -> float:
        """This host's per-illness emesis titre in GEC/mL.

        The identified quantity is the per-sample titre, drawn once per
        illness in :func:`draw_emesis_schedule` (censored illnesses draw from
        the below-LOD interval); each episode multiplies it by that event's
        drawn volume. A harness that writes a schedule directly never made
        that draw, so it falls back to the log-uniform mean of the detectable
        interval; the fallback consumes no RNG.
        """
        stored = getattr(
            agent, "emesis_titre_gec_per_ml_by_pathogen", {},
        ).get(pathogen_id)
        if stored is not None:
            return float(stored)
        low, high = self._emesis_range(
            profile, "emesis_titre_gec_per_ml_range", EMESIS_TITRE_GEC_PER_ML_RANGE,
        )
        return self._log_uniform_mean(low, high)

    @staticmethod
    def _symptomatic_phase(
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict,
    ) -> tuple[dict, float] | None:
        """The clinical phase one currently symptomatic host sits in."""
        inf = agent.infections.get(pathogen_id)
        if (
            inf is None
            or inf.get("status") != InfectionStatus.INFECTED
            or inf.get("illness") != IllnessStatus.SYMPTOMATIC
        ):
            return None
        age, _ = KorkinAgent._shedding_age(
            int(inf.get("time_infected") or 0), inf, profile, agent.clock,
        )
        if age < 0.0:
            return None
        phase = resolve_phase(
            profile.get("clinical_presentation", {}),
            math.floor(age),
        )
        if phase is None:
            return None
        return phase, age

    def _emesis_phase(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict,
    ) -> tuple[dict, float] | None:
        eligible = self._symptomatic_phase(agent, pathogen_id, profile)
        if eligible is None:
            return None
        phase, age = eligible
        if "vomiting" not in phase.get("features", []):
            return None
        return phase, age

    def _emesis_due_split(
        self,
        due: list[float],
        post_prandial: bool | None,
    ) -> tuple[list[float], list[float]]:
        """SHIP-RHYTHM-02 §4.5: post-prandial hazard gate on pending episodes.

        ``post_prandial`` is None under the labelled baseline (the rhythm
        layer is off and never touches the flag): the due set fires verbatim.
        Inside a post-meal window the hazard multiplier saturates and every
        due episode fires; outside it each defers with probability
        1 - 1/multiplier, re-attempted on later epochs while the emetic
        phase lasts. Episodes still pending at phase exit flush on the first
        epoch the phase is inactive — deferral shifts timing, never count.
        """
        if post_prandial is not False:
            return list(due), []
        fired: list[float] = []
        held: list[float] = []
        for event_age in due:
            if self.rng.random() < self._rhythm_pp_outside:
                fired.append(event_age)
            else:
                held.append(event_age)
        return fired, held

    def _resolve_due_emesis_episodes(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict,
    ) -> tuple[list[float], list[float], tuple[Any, float] | None]:
        """Partition scheduled emesis ages into episodes due now vs. deferred."""
        post_prandial = getattr(agent, "_rhythm_post_prandial", None)
        schedule = agent.emesis_episode_schedule_by_pathogen.get(
            pathogen_id, [],
        )
        eligible = self._emesis_phase(agent, pathogen_id, profile)
        if eligible is None:
            if post_prandial is None or not schedule:
                return [], list(schedule), None
            return list(schedule), [], None
        _, age = eligible
        due, remaining = self._emesis_due_split(
            [event_age for event_age in schedule if event_age <= age],
            post_prandial,
        )
        remaining += [event_age for event_age in schedule if event_age > age]
        return due, remaining, eligible

    def _emesis_subepoch_fraction(
        self,
        eligible: tuple[Any, float] | None,
        event_age: float,
    ) -> float:
        """Compute sub-epoch timestamp fraction for an emitted emesis episode."""
        if eligible is None:
            return 0.5
        _, current_age_days = eligible
        lag_epochs = self.clock.epochs_for_days(max(
            0.0, current_age_days - float(event_age),
        ))
        event_fraction = 1.0 - lag_epochs
        # A post-prandial deferral emits later than its drawn infection-age
        # timestamp; the deferral carries no sub-epoch time, so use midpoint.
        return event_fraction if 0.0 <= event_fraction <= 1.0 else 0.5

    def _record_emesis_patch_and_drain(
        self,
        pathogen_id: str,
        zone_name: str,
        epoch: int,
        surface_load: float,
        pool_gain: float,
        footprint_share: float,
        high_touch_area_m2: float,
        *,
        source_agent_id: int | None = None,
    ) -> None:
        """Register an emesis surface patch and credit sewage drain capture."""
        if pool_gain > 0.0:
            patch_pools = self.emesis_patch_pools_by_pathogen.setdefault(
                pathogen_id, {},
            )
            patch_pools.setdefault(zone_name, []).append(EmesisPatch(
                mass=pool_gain,
                high_touch_area_m2=footprint_share * high_touch_area_m2,
                occupant_share=footprint_share,
                epoch=int(epoch),
                source_agent_id=source_agent_id,
            ))
            self._routine_cleaning_accumulators.setdefault(zone_name, 0.0)
            self._outbreak_cleaning_accumulators.setdefault(zone_name, 0.0)
        # The deposited share outside the high-touch footprint is cleaned up
        # into the sewage stream at the declared capture fraction.
        self.blackwater_tank.add_copies(
            pathogen_id,
            (surface_load - pool_gain)
            * self.blackwater_tank.emesis_drain_capture_fraction,
            "emesis",
        )

    def _emit_emesis(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict,
        zone_name: str,
        epoch: int,
        agent_doses: dict[int, float] | None = None,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
    ) -> float:
        due, remaining, eligible = self._resolve_due_emesis_episodes(
            agent, pathogen_id, profile,
        )
        if not due:
            return 0.0
        agent.emesis_episode_schedule_by_pathogen[pathogen_id] = remaining
        volume_low, volume_high = self._emesis_range(
            profile, "emesis_volume_ml_range", EMESIS_VOLUME_ML_RANGE,
        )
        aerosol_low, aerosol_high = self._emesis_range(
            profile,
            "emesis_aerosol_fraction_range",
            EMESIS_AEROSOL_FRACTION_RANGE,
        )
        host_titre = self._emesis_host_titre(agent, pathogen_id, profile)
        censored = agent.emesis_censored_below_lod_by_pathogen.get(
            pathogen_id, False,
        )
        area = float(profile.get(
            "emesis_deposition_area_m2", EMESIS_DEPOSITION_AREA_M2,
        ))
        floor_area_m2 = self._zone_floor_area_m2(zone_name)
        high_touch_area_m2 = self._emesis_touchable_area_m2(zone_name)
        touchable_fraction = min(
            1.0, high_touch_area_m2 / max(floor_area_m2, area),
        )
        footprint_share = min(1.0, area / floor_area_m2)
        records = agent.emesis_deposition_records_by_pathogen.setdefault(
            pathogen_id, [],
        )
        pending = self.emesis_aerosol_pending_by_pathogen.setdefault(
            pathogen_id, {},
        )
        emitted = self._emesis_aerosol_emitted_by_pathogen.setdefault(
            pathogen_id, {},
        )
        pool_gain_total = 0.0
        base_fomite_area_m2 = self._fomite_surface_area(zone_name)
        coarse_table_share = (
            max(0.0, high_touch_area_m2 - base_fomite_area_m2) / high_touch_area_m2
            if high_touch_area_m2 > 0.0
            else 0.0
        )
        room_volume_m3 = max(self._air_unit_volume(zone_name), 1.0)
        room_ach = self._unit_air_exchange_rate(zone_name)
        for event_age in due:
            volume = math.exp(self.rng.uniform(
                math.log(volume_low), math.log(volume_high),
            ))
            aerosol_fraction = math.exp(self.rng.uniform(
                math.log(aerosol_low), math.log(aerosol_high),
            ))
            episode_load = volume * host_titre
            surface_load = episode_load * (1.0 - aerosol_fraction)
            aerosol_load = episode_load * aerosol_fraction
            event_fraction = self._emesis_subepoch_fraction(
                eligible, event_age,
            )
            t_rem_hours = (
                (1.0 - self._emesis_event_epoch_fraction(event_fraction))
                * self.clock.hours_per_epoch
            )
            plume = solve_two_zone_emesis_plume(
                aerosol_load=aerosol_load,
                room_volume_m3=room_volume_m3,
                local_volume_m3=self.emesis_event_plume.local_volume_m3,
                adjacent_volume_m3=self.emesis_event_plume.adjacent_volume_m3,
                ach_per_hour=room_ach,
                air_speed_m_per_hour=self.emesis_event_plume.air_speed_m_per_hour,
            )
            mass_balance = plume.mass_balance(t_rem_hours)
            # ADV-039: drain ONLY surviving end-of-epoch airborne carryover
            # M_NF(T_rem) + M_FF(T_rem) into the HVAC reservoir (zero double-injection).
            pending[zone_name] = (
                pending.get(zone_name, 0.0) + mass_balance.aerosol_carryover
            )
            emitted.setdefault(zone_name, []).append(
                (agent, aerosol_load, event_fraction),
            )
            caregiver_contacted = self._caregiver_response(
                agent, pathogen_id, epoch, zone_name, surface_load, area,
                agent_doses, agent_pathway_doses,
            )
            pool_gain = max(
                0.0,
                surface_load * touchable_fraction - caregiver_contacted,
            )
            coarse_table_deposition = pool_gain * coarse_table_share
            records.append({
                "epoch": int(epoch),
                "zone": zone_name,
                "volume_ml": volume,
                "titre_gec_per_ml": host_titre,
                "censored_below_lod": bool(censored),
                "episode_load": episode_load,
                "surface_load": surface_load,
                "aerosol_load": aerosol_load,
                "aerosol_carryover": mass_balance.aerosol_carryover,
                "aerosol_mass_balance": mass_balance.as_dict(),
                "pool_gain": pool_gain,
                "coarse_table_deposition_gec": coarse_table_deposition,
                "fixed_hardware_deposition_gec": pool_gain - coarse_table_deposition,
                "non_touchable": surface_load - pool_gain,
                "touchable_fraction": touchable_fraction,
                "caregiver_contacted": caregiver_contacted,
            })
            emesis_src_id = (
                self._biological_source_agent_id(
                    agent, pathogen_id, direct_shedding=True,
                )
                or int(agent.agent_id)
            )
            self._record_emesis_patch_and_drain(
                pathogen_id, zone_name, epoch, surface_load, pool_gain,
                footprint_share, high_touch_area_m2,
                source_agent_id=emesis_src_id,
            )
            pool_gain_total += pool_gain
        return pool_gain_total

    def drain_emesis_aerosol(self, pathogen_id: str) -> dict[str, float]:
        """Per-zone airborne mass from this epoch's emesis events, once.

        The emesis path emits to air per event, at a fraction of the expelled
        bolus, so the quantity cannot be carried as a fraction of continuous
        shedding. It is drained rather than read: the caller adds it to the
        zone reservoir exactly once per epoch.
        """
        return self.emesis_aerosol_pending_by_pathogen.pop(pathogen_id, {})

    def _flush_dispersion_fraction(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
    ) -> float:
        """Flush water-column dispersion factor: watery diarrhoea vs formed stool."""
        inf = agent.infections.get(pathogen_id)
        if inf is None:
            return self.formed_stool_bowl_dispersion_fraction
        if inf.get("illness") == IllnessStatus.SYMPTOMATIC and has_symptom_axis(
            inf, DIARRHOEA_AXIS,
        ):
            return 1.0
        return self.formed_stool_bowl_dispersion_fraction

    def _emit_flush(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
        venue: str,
        *,
        bowl_copies: float | None = None,
    ) -> float:
        """Aerosolised copies one defecation event's flush puts into a venue.

        The bowl deposit is the stool itself -- ``FLUSH_STOOL_MASS_G`` at
        the host's current shedding-curve titre -- NOT the continuous
        environmental release, so the ``environmental_release_log10_per_day``
        offset ``get_pathogen_shedding`` applies is deliberately absent
        (the two are different physical masses by six orders of magnitude).
        Host and strain multipliers apply as in the shedding path.

        One flush is emitted per event-epoch even when more than one event
        fell in it (``_stool_event_occurs`` is a >=1 draw): at 5.63
        events/day and 1-h epochs the expected count is 0.23 and P(>=2) is
        ~3%, so this is an undercount of multi-event epochs, recorded here
        rather than claimed to model them. Consumes no RNG.

        Confinement is not gated, matching ``_emit_emesis``: the emesis
        path emits regardless of confinement (confinement attenuates only
        continuous shedding, via ``confinement_emission_factor``), so a
        flush in a confined cabin emits the same way.
        """
        if bowl_copies is None:
            raw_copies = self._stool_bowl_copies(agent, pathogen_id, profile)
            if raw_copies is None:
                return 0.0
            bowl_copies = raw_copies * self._flush_dispersion_fraction(
                agent, pathogen_id,
            )
        aerosol_load = bowl_copies * self.flush_aerosol_fraction
        if aerosol_load <= 0.0:
            return 0.0
        # ADV-116: cabin flushes under en-suite negative-pressure wet-unit
        # exhaust vent directly overboard rather than entering the inter-zone
        # cabin-corridor HVAC supply drain.
        is_cabin_wet_unit = (
            self.flush_cabin_wet_unit_exhaust
            and self.zone_types.get(venue) != "Sanitary"
        )
        if not is_cabin_wet_unit:
            pending = self.flush_aerosol_pending_by_pathogen.setdefault(
                pathogen_id, {},
            )
            pending[venue] = pending.get(venue, 0.0) + aerosol_load
        emitted = self._flush_aerosol_emitted_by_pathogen.setdefault(
            pathogen_id, {},
        )
        emitted.setdefault(venue, []).append((agent, aerosol_load))
        self.sanitary_telemetry["flush_events"] += 1
        self.sanitary_telemetry["flush_aerosol_emitted"] += aerosol_load
        return aerosol_load

    def _emit_flush_surface(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        venue: str,
        bowl_copies: float,
        max_fraction: float,
    ) -> float:
        """Deposit toilet-flush droplet fallout onto fixture surfaces (ADV-008).

        Applies ``flush_surface_deposition_fraction`` (copies per 100 cm2 per
        bowl copy; Goforth et al. 2024 Table 1 / Sassi et al. 2018) to one
        flushed toilet's measured ``toilet_seat`` (700 cm2, Park 2015) and
        ``flush_actuator`` (10 cm2, Gerba 2025) areas, capped by
        ``max_fraction`` so ``aerosol + fixture_surface + blackwater ==
        bowl_copies``. Consumes no RNG.
        """
        if (
            self.flush_surface_deposition_fraction <= 0.0
            or bowl_copies <= 0.0
            or max_fraction <= 0.0
        ):
            return 0.0
        zone_class = self._fomite_zone_class(venue)
        shared_fixed = ZONE_ITEM_SETS.get(zone_class, {}).get(
            "shared_fixed", {},
        )
        targets = [
            cls for cls in FLUSH_SURFACE_TARGET_CLASSES if cls in shared_fixed
        ]
        if not targets:
            return 0.0
        raw_fracs = {
            cls: (
                self.flush_surface_deposition_fraction
                * (ITEM_AREA_M2[cls][0] / FLUSH_SURFACE_REF_AREA_M2)
            )
            for cls in targets
        }
        total_frac = sum(raw_fracs.values())
        if total_frac <= 0.0:
            return 0.0
        scale = min(1.0, max_fraction / total_frac)
        class_masses = {
            cls: bowl_copies * frac * scale for cls, frac in raw_fracs.items()
        }
        deposited = self._deposit_surface_mass_to_classes(
            pathogen_id, venue, class_masses,
        )
        if deposited > 0.0:
            self._deposit_reservoir_strains(
                SURFACE_RESERVOIR, pathogen_id, venue, [(agent, deposited)],
                direct_shedding=True,
            )
            self._credit_own_environment_pool(
                agent, pathogen_id, venue, deposited,
            )
            self.sanitary_telemetry["flush_surface_events"] += 1
            self.sanitary_telemetry["flush_surface_deposited"] += deposited
        return deposited

    def _stool_bowl_copies(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
    ) -> float | None:
        """Copies one defecation event deposits in the bowl.

        The bowl deposit is the stool itself -- ``FLUSH_STOOL_MASS_G`` at
        the host's current shedding-curve titre with host and strain
        multipliers -- shared by the flush aerosol channel and the
        blackwater tank so their two shares sum to the deposit.
        """
        titre_log10 = agent.get_pathogen_stool_titre_log10(
            pathogen_id, profile or {},
        )
        if titre_log10 is None:
            return None
        inf = agent.infections.get(pathogen_id) or {}
        return (
            math.pow(10.0, titre_log10)
            * float(inf.get("shedding_multiplier", 1.0))
            * float(inf.get("strain_shedding_multiplier", 1.0))
            * FLUSH_STOOL_MASS_G
        )

    def drain_flush_aerosol(self, pathogen_id: str) -> dict[str, float]:
        """Per-zone airborne mass from this epoch's flush events, once.

        Same drain-once contract as ``drain_emesis_aerosol``. When
        ``flush_aerosol_exhaust_overboard`` is True (USPH VSP / ISO 7547 /
        ASHRAE 170 100% overboard head exhaust, ADV-007), the pending
        aerosol is exhausted overboard and ``{}`` is returned so zero flush
        aerosol enters downstream cabin-corridor HVAC branches while local
        in-restroom exposure stays intact.
        """
        pending = self.flush_aerosol_pending_by_pathogen.pop(pathogen_id, {})
        if self.flush_aerosol_exhaust_overboard:
            if pending:
                self.sanitary_telemetry["flush_aerosol_exhausted_overboard"] += (
                    sum(pending.values())
                )
            return {}
        return pending

    @staticmethod
    def _emesis_event_epoch_fraction(event_fraction: float | None) -> float:
        """Event position inside the emitting epoch, with deferral midpoint."""
        if event_fraction is None:
            return 0.5
        return max(0.0, min(float(event_fraction), 1.0))

    def _emesis_opportunity_windows(
        self,
        target: KorkinAgent,
        zone_name: str,
        epoch: int,
        event_fraction: float,
    ) -> list[tuple[float, float]]:
        """Recipient presence segments in minutes after the event.

        Each ``(entry, exit)`` is relative to emission and clipped to the
        declared pulse; disjoint segments cover a recipient who leaves and
        returns inside one pulse. A rhythm commitment supplies minute-
        resolution ingress and egress; an empty list means the commitment
        affirmatively places the recipient elsewhere. Without one, an
        epoch-resolved occupant is the coarse fallback: present for the
        whole pulse.
        """
        pulse = self.emesis_event_plume.pulse_minutes
        frac = self._emesis_event_epoch_fraction(event_fraction)
        offset = frac * self.clock.hours_per_epoch * 60.0
        t_rem_minutes = emesis_epoch_remaining_minutes(
            frac, self.clock.hours_per_epoch,
        )
        horizon = max(0.0, min(pulse, t_rem_minutes))
        if horizon <= 0.0:
            return []
        schedule = self._event_schedule
        if (
            schedule is not None
            and hasattr(schedule, "presence_overlap_window")
            and not getattr(target, "_rhythm_confinement_overrode", False)
        ):
            windows = schedule.presence_overlap_window(
                target,
                zone_name,
                self.clock.hour_of_day(epoch),
                offset,
                horizon,
            )
            if windows is not None:
                return clip_opportunity_windows_to_epoch(
                    windows,
                    pulse_minutes=pulse,
                    t_rem_minutes=t_rem_minutes,
                )
        return clip_opportunity_windows_to_epoch(
            [(0.0, pulse)],
            pulse_minutes=pulse,
            t_rem_minutes=t_rem_minutes,
        )

    def _emesis_table_distance_class(
        self,
        zone_name: str,
        target: KorkinAgent,
        emitter: KorkinAgent,
        epoch: int,
    ) -> str | None:
        """Classify seated dining pairs into local, adjacent, or room."""
        fixed_pair = (
            zone_name == target.dining_zone == emitter.dining_zone
            and bool(target.dining_party_ids)
            and bool(emitter.dining_party_ids)
        )
        if fixed_pair and target.meal_seating != emitter.meal_seating:
            return "room"
        target_table = self._table_party(zone_name, target, epoch)
        emitter_table = self._table_party(zone_name, emitter, epoch)
        if target_table is None or emitter_table is None:
            return None
        t_idx, e_idx = target_table[1], emitter_table[1]
        if t_idx < 0:
            return "room"
        if t_idx == e_idx:
            return "local"
        return "adjacent" if abs(t_idx - e_idx) == 1 else "room"

    def _emesis_plume_distance_class(
        self,
        zone_name: str,
        target: KorkinAgent,
        emitter: KorkinAgent,
        epoch: int,
    ) -> str:
        """Coarse declared exposure class: local, adjacent, or room."""
        zone_type = self.zone_types.get(zone_name, "")
        if zone_type == "Cabin_Corridor" or self._is_cabin_compartment(zone_name):
            return "local" if emitter.agent_id in target.cabin_mate_ids else "room"
        table_cls = self._emesis_table_distance_class(zone_name, target, emitter, epoch)
        if table_cls is not None:
            return table_cls
        if zone_type not in ("", "Room", "Cabin_Corridor"):
            # ADV-039: density-grounded local/adjacent bystander assignment
            # in non-dining enclosed public venues (Booth 2014 footprint).
            return classify_public_bystander_distance(
                epoch,
                zone_name,
                emitter.agent_id,
                target.agent_id,
                self._zone_floor_area_m2(zone_name),
            )
        return "room"

    def _emesis_plume_receiving_volume(
        self,
        zone_name: str,
        distance_class: str,
    ) -> float:
        room_volume = max(self._air_unit_volume(zone_name), 1.0)
        if distance_class == "local":
            return min(self.emesis_event_plume.local_volume_m3, room_volume)
        if distance_class == "adjacent":
            return min(self.emesis_event_plume.adjacent_volume_m3, room_volume)
        return room_volume

    def _emesis_candidate_eligible(
        self,
        agent: KorkinAgent,
        epoch: int,
        occupant_ids: set[int],
    ) -> bool:
        """Whether a non-occupant can qualify via rhythm-schedule overlap."""
        if agent.agent_id in occupant_ids or agent.agent_id in self._cg_absorbed_ids:
            return False
        if getattr(agent, "_rhythm_confinement_overrode", False):
            return False
        if getattr(agent, "ashore", False) or agent.has_departed(epoch):
            return False
        return getattr(agent, "current_location", "") != "Isolated_In_Quarters"

    def _emesis_candidate_overlaps_entries(
        self,
        schedule: Any,
        agent: KorkinAgent,
        zone_name: str,
        entries: list[tuple[KorkinAgent, float, float | None]],
        epoch: int,
    ) -> bool:
        """True if *agent*'s scheduled presence overlaps any emesis pulse."""
        hour = self.clock.hour_of_day(epoch)
        epoch_minutes = self.clock.hours_per_epoch * 60.0
        pulse_minutes = self.emesis_event_plume.pulse_minutes
        for _emitter, _load, event_fraction in entries:
            offset = self._emesis_event_epoch_fraction(event_fraction) * epoch_minutes
            windows = schedule.presence_overlap_window(
                agent, zone_name, hour, offset, pulse_minutes,
            )
            if windows and any(exit_min > entry_min for entry_min, exit_min in windows):
                return True
        return False

    def _emesis_schedule_candidates(
        self,
        zone_name: str,
        entries: list[tuple[KorkinAgent, float, float | None]],
        epoch: int,
        occupant_ids: set[int],
    ) -> list[KorkinAgent]:
        """Rhythm-committed recipients outside this epoch's occupant list.

        This catches the pre-egress part of an exit hour and arrivals inside a
        short pulse. Confinement, ashore/departed state, and isolation still
        refuse the booking.
        """
        schedule = self._event_schedule
        if schedule is None or not hasattr(schedule, "presence_overlap_window"):
            return []
        agents_by_id = getattr(self, "_agents_by_id", {})
        home_index = getattr(self, "_agents_by_home_zone", None)
        if home_index and hasattr(schedule, "zone_candidate_agent_ids"):
            cand_ids = set(schedule.zone_candidate_agent_ids(zone_name))
            for home_agent in home_index.get(str(zone_name), ()):
                cand_ids.add(home_agent.agent_id)
            pool = [agents_by_id[aid] for aid in sorted(cand_ids) if aid in agents_by_id]
        else:
            pool = list(agents_by_id.values())
        return [
            agent
            for agent in pool
            if self._emesis_candidate_eligible(agent, epoch, occupant_ids)
            and self._emesis_candidate_overlaps_entries(
                schedule, agent, zone_name, entries, epoch,
            )
        ]

    @staticmethod
    def _first_order_exposure_hours(
        entry_minutes: float,
        exit_minutes: float,
        removal_per_hour: float,
    ) -> float:
        """Integral of exp(-lambda t) over a recipient presence window."""
        if exit_minutes <= entry_minutes:
            return 0.0
        entry_h = entry_minutes / 60.0
        exit_h = exit_minutes / 60.0
        if removal_per_hour <= 0.0:
            return exit_h - entry_h
        return (
            math.exp(-removal_per_hour * entry_h)
            - math.exp(-removal_per_hour * exit_h)
        ) / removal_per_hour

    def _pathway_emesis_aerosol(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Airborne dose in the zone an emesis event happened in, that epoch.

        ``_pathway_hvac_airborne`` skips ``target_zone == source_zone``, so
        without this pathway the most concentrated emission in the model
        dosed only HVAC-downstream zones and never the room it happened in.
        The mass is read from ``_emesis_aerosol_emitted_by_pathogen``, which
        ``_emit_emesis`` fills during ``_pathway_fomite`` and this pathway
        pops whole: a zone's entry lives exactly one epoch and cannot dose
        again. The same mass still stands in ``emesis_aerosol_pending_by_
        pathogen`` for the next epoch's drain into the zone reservoir — that
        is transport of one mass, not two emissions: inhalation nowhere
        depletes a zone reservoir, and continuous shedding is treated the
        same way (it doses locally through the droplet route while also
        loading the reservoir for downstream).

        The source zone gets no ``hvac_airborne_scalar``: that scalar is
        duct-transport attenuation and does not apply to the room the bolus
        was expelled in.
        """
        emitted = self._emesis_aerosol_emitted_by_pathogen.pop(
            pathogen_id, {},
        )
        if not emitted:
            return
        # The aerosol arm exists only on an emesis_conditioned profile — the
        # same gate the orchestrator's drain applies downstream.
        if (profile or {}).get("airborne_emission_mode") != "emesis_conditioned":
            return
        # Emission is keyed by the compartment the event happened in, so the
        # occupants are looked up in the compartmented map a cabin corridor
        # produces; a compartment takes its berth share of the declared block
        # volume (_air_unit_volume), and ventilation resolves through the
        # parent zone below.
        units = self._cabin_compartments(zone_occupants)
        for zone_name, raw_entries in emitted.items():
            self._dose_emesis_aerosol_zone(
                zone_name, raw_entries, units, epoch, pathogen_id,
                agent_doses, agent_pathway_doses, matrix, ledger,
            )

    @staticmethod
    def _normalize_emesis_aerosol_entries(
        raw_entries: list[tuple[Any, ...]],
    ) -> list[tuple[KorkinAgent, float, float | None]]:
        """Normalize legacy 2-tuple and timestamped 3-tuple emesis entries."""
        entries: list[tuple[KorkinAgent, float, float | None]] = []
        for entry in raw_entries:
            if len(entry) == 3:
                entries.append((entry[0], entry[1], entry[2]))
            else:  # direct unit-test fixtures predate sub-epoch timestamps
                entries.append((entry[0], entry[1], None))
        return entries

    def _dose_emesis_aerosol_zone(
        self,
        zone_name: str,
        raw_entries: list[tuple[Any, ...]],
        units: dict[str, list[KorkinAgent]],
        epoch: int,
        pathogen_id: str,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        matrix: ContactTracingMatrix,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Apply single-zone emesis aerosol plume exposure to susceptible hosts."""
        entries = self._normalize_emesis_aerosol_entries(raw_entries)
        if sum(load for _, load, _ in entries) <= 0.0:
            return
        occupants = units.get(zone_name, [])
        susceptible = self._get_susceptible(occupants, pathogen_id)
        extra = self._emesis_schedule_candidates(
            zone_name, entries, epoch, {agent.agent_id for agent in occupants},
        )
        susceptible += self._get_susceptible(extra, pathogen_id)
        if not susceptible:
            return
        ventilation = self._aerosol_ventilation_factor(
            self.compartment_parent(zone_name),
        )
        breathing_m3_per_hour = (
            self.inhaled_air_volume_m3_per_epoch / self.clock.hours_per_epoch
        )
        conditions = _EmesisAirConditions(
            breathing_m3_per_hour=breathing_m3_per_hour,
            removal_per_hour=self._unit_air_exchange_rate(zone_name),
            ventilation=ventilation,
        )
        for target in susceptible:
            presence_share = self._cabin_presence_share(target, epoch)
            for emitter, load, event_age in entries:
                self._apply_emesis_aerosol_target_exposure(
                    zone_name=zone_name,
                    target=target,
                    emitter=emitter,
                    load=load,
                    event_age=event_age,
                    epoch=epoch,
                    pathogen_id=pathogen_id,
                    conditions=conditions,
                    presence_share=presence_share,
                    agent_doses=agent_doses,
                    agent_pathway_doses=agent_pathway_doses,
                    matrix=matrix,
                    ledger=ledger,
                )

    def _apply_emesis_aerosol_target_exposure(
        self,
        *,
        zone_name: str,
        target: KorkinAgent,
        emitter: KorkinAgent,
        load: float,
        event_age: float | None,
        epoch: int,
        pathogen_id: str,
        conditions: _EmesisAirConditions,
        presence_share: float,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        matrix: ContactTracingMatrix,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Compute and record one (target, emesis_event) aerosol plume dose."""
        distance_class = self._emesis_plume_distance_class(
            zone_name, target, emitter, epoch,
        )
        receiving_volume = self._emesis_plume_receiving_volume(
            zone_name, distance_class,
        )
        event_fraction = self._emesis_event_epoch_fraction(event_age)
        windows = self._emesis_opportunity_windows(
            target, zone_name, epoch, event_fraction,
        )
        room_volume = max(self._air_unit_volume(zone_name), 1.0)
        plume = solve_two_zone_emesis_plume(
            aerosol_load=load,
            room_volume_m3=room_volume,
            local_volume_m3=self.emesis_event_plume.local_volume_m3,
            adjacent_volume_m3=self.emesis_event_plume.adjacent_volume_m3,
            ach_per_hour=conditions.removal_per_hour,
            air_speed_m_per_hour=self.emesis_event_plume.air_speed_m_per_hour,
        )
        integrated_conc = sum(
            plume.integrated_concentration(distance_class, entry_min, exit_min)
            for entry_min, exit_min in windows
        )
        opportunity_minutes = sum(
            exit_min - entry_min for entry_min, exit_min in windows
        )
        exposure_hours = opportunity_minutes / 60.0
        concentration = (
            integrated_conc / exposure_hours if exposure_hours > 0.0 else 0.0
        )
        dose = (
            integrated_conc
            * conditions.breathing_m3_per_hour
            * conditions.ventilation
            * presence_share
        )
        if dose <= 0.0:
            return
        emitter_attribution = attribution(
            ledger, self._shedder_mix([(emitter, load)], pathogen_id),
        )
        dose = self._accumulate(
            target.agent_id, "emesis_aerosol", dose,
            agent_doses, agent_pathway_doses, emitter_attribution,
        )
        matrix.emesis_aerosol_exposures.append({
            "target_id": target.agent_id,
            "target_zone": zone_name,
            "source_zone": zone_name,
            "source_agent_ids": [emitter.agent_id],
            "pathogen_id": pathogen_id,
            "dose": float(dose),
            "airborne_mass": float(load),
            "concentration_per_m3": float(concentration),
            "exposure_model": "event_pulse",
            "plume_transport": "two_zone_nf_ff_ode",
            "distance_class": distance_class,
            "receiving_volume_m3": float(receiving_volume),
            "local_volume_bracket_m3": list(EMESIS_LOCAL_VOLUME_BRACKET_M3),
            "beta_m3_per_hour": float(plume.beta_m3_per_hour),
            "k_settle_per_hour": float(EMESIS_RESPIRABLE_SETTLING_PER_H),
            "event_epoch_fraction": float(event_fraction),
            "opportunity_windows": [
                [float(entry_min), float(exit_min)]
                for entry_min, exit_min in windows
            ],
            "opportunity_minutes": float(opportunity_minutes),
            "removal_per_hour": float(conditions.removal_per_hour),
            "exposure_hours": float(exposure_hours),
            "presence_share": float(presence_share),
        })

    def _sanitary_exhaust_ach(self, _venue: str) -> float:
        """Air changes per hour of a sanitary venue, from the provisioning
        derivation: the per-fixture code exhaust over one fixture's floor
        footprint at deckhead height, so it is independent of block size
        (118.9 / (2.7 x 2.3) = 19.2). A method so a future per-block value
        can override it. Johnson 2013's experimental water closet ran at
        ~18 ACH, so the measured setting and the modelled head are
        ventilation-comparable without anything arranged to make them so.
        """
        return SANITARY_EXHAUST_M3H_PER_WC / (
            SANITARY_FLOOR_AREA_M2_PER_WC * SANITARY_CEILING_HEIGHT_M
        )

    def _sanitary_visit_share(self, agent: KorkinAgent, n_visits: int) -> float:
        """Fraction of this epoch ``agent`` spends in a venue it visits
        ``n_visits`` times -- the same dwell share the fomite path uses.
        """
        dwell = SANITARY_DWELL_SECONDS * (
            SANITARY_DWELL_FEMALE_MULTIPLIER
            if agent.gender == "female" else 1.0
        )
        epoch_hours = (
            self._sanitary_epoch_hours
            if self._sanitary_epoch_hours is not None
            else self.clock.hours_per_epoch
        )
        epoch_seconds = epoch_hours * 3600.0
        return min(1.0, n_visits * dwell / epoch_seconds)

    def _pathway_flush_aerosol(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Inhalation dose at the venue a flush event aerosolised into.

        Filled by ``_emit_flush`` inside ``_replenish_hand`` (which runs in
        ``_pathway_fomite``) and popped whole here: a venue's mass doses
        exactly once. The same mass still stands in
        ``flush_aerosol_pending_by_pathogen`` for the epoch-boundary drain
        into the zone reservoir -- transport of one mass, not two
        emissions, exactly as the emesis route accounts it.

        Two venue kinds deliberately differ:

        * A ``Sanitary`` venue is visited, not occupied: a visitor arrives
          at a uniformly random time in the epoch and stays ~155 s, so it
          meets the time-averaged concentration of a ventilating pool,
          ``C0 * f_vent``, and inhales for its dwell share only. ``f_vent
          = (1 - exp(-x))/x`` at x = ACH * T is the mean of e^(-ACH*t)
          over a uniform arrival; at 19.2 ACH and a 1-h epoch it is
          0.052, a ~19x reduction against a naive mass/V that would
          silently treat a code-ventilated head as a sealed box.
        * A cabin venue (own fittings -- a compartment key or a
          non-Sanitary home zone) inherits the emesis treatment: the
          whole-epoch occupants inhale mass/V for the full epoch. No
          cabin bathroom volume exists anywhere in the platform data
          (open ledger item 31), so this is one air volume where reality
          has two and the bias is downward -- recorded, not corrected.
        """
        emitted = self._flush_aerosol_emitted_by_pathogen.pop(
            pathogen_id, {},
        )
        processed_cabin_venues: set[str] = set()
        if emitted:
            agents = {
                a.agent_id: a
                for occ in zone_occupants.values()
                for a in occ
            }
            visits_at_venue = self._flush_visits_at_venue(pathogen_id, agents)
            units = self._cabin_compartments(zone_occupants)
            for venue, entries in emitted.items():
                mass = sum(load for _, load in entries)
                if mass <= 0.0:
                    continue
                source_attribution = attribution(
                    ledger, self._shedder_mix(entries, pathogen_id),
                )
                source_ids = [agent.agent_id for agent, _ in entries]
                if self.zone_types.get(venue) == "Sanitary":
                    self._dose_flush_sanitary(
                        venue, mass, source_ids, source_attribution, agents,
                        visits_at_venue.get(venue, {}), pathogen_id,
                        agent_doses, agent_pathway_doses, matrix,
                    )
                else:
                    processed_cabin_venues.add(venue)
                    self._dose_flush_cabin(
                        venue, mass, source_ids, source_attribution, units,
                        pathogen_id, agent_doses, agent_pathway_doses, matrix,
                        epoch,
                    )
        if self.flush_cabin_wet_unit_exhaust:
            self._exhaust_pending_cabin_wet_units(
                pathogen_id, exclude_venues=processed_cabin_venues,
            )

    def _flush_visits_at_venue(
        self,
        pathogen_id: str,
        agents: dict[int, KorkinAgent] | None = None,
    ) -> dict[str, dict[int, int]]:
        """Visitor counts per venue from the per-epoch caches.

        Drawn visits plus stool events, the set _sanitary_fomite_exposure
        calls its records. Empty when the visit mode is off -- a sanitary
        flush then emits into a room no one enters and doses nobody.
        """
        self._enforce_sanitary_records_budget(pathogen_id, agents)
        visits_at_venue: dict[str, dict[int, int]] = {}
        for aid, venues in self._sanitary_visits.items():
            for venue in venues:
                counts = visits_at_venue.setdefault(venue, {})
                counts[aid] = counts.get(aid, 0) + 1
        for aid, venue in self._sanitary_stool_venues.get(
            pathogen_id, {},
        ).items():
            counts = visits_at_venue.setdefault(venue, {})
            counts[aid] = counts.get(aid, 0) + 1
        return visits_at_venue

    def _dose_flush_sanitary(
        self,
        venue: str,
        mass: float,
        source_ids: list[int],
        source_attribution: DoseAttribution | None,
        agents: dict[int, KorkinAgent],
        venue_visits: dict[int, int],
        pathogen_id: str,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """Dwell-weighted inhalation dose to a head's epoch visitors.

        The visitor meets the time-averaged concentration of a ventilating
        pool, ``C0 * f_vent``, and inhales for its dwell share only.
        """
        volume = max(self.zone_volumes.get(venue, 0.0), 1.0)
        concentration = mass / volume
        x = self._sanitary_exhaust_ach(venue) * self.clock.hours_per_epoch
        f_vent = (1.0 - math.exp(-x)) / x
        target_shares = [
            (agent, self._sanitary_visit_share(agent, n))
            for aid, n in venue_visits.items()
            if (agent := agents.get(aid)) is not None
        ]
        susceptible = {
            t.agent_id
            for t in self._get_susceptible(
                [a for a, _ in target_shares], pathogen_id,
            )
        }
        for target, share in target_shares:
            if target.agent_id not in susceptible or share <= 0.0:
                continue
            dose = self._accumulate(
                target.agent_id, "flush_aerosol",
                concentration
                * f_vent
                * self.inhaled_air_volume_m3_per_epoch
                * share,
                agent_doses, agent_pathway_doses, source_attribution,
            )
            self._record_flush_exposure(
                matrix, target, venue, source_ids, pathogen_id,
                dose, mass, concentration, "sanitary",
            )

    def cabin_wet_unit_residual_mass(
        self,
        pathogen_id: str,
        venue: str | None = None,
    ) -> float:
        """Return remaining aerosol mass inside wet-unit-only state (ADV-116)."""
        residual_map = self._cabin_wet_unit_residual_by_pathogen.get(pathogen_id)
        if not residual_map:
            return 0.0
        if venue is not None:
            return float(residual_map.get(venue, 0.0))
        return float(sum(residual_map.values()))

    def _exhaust_cabin_wet_unit(
        self,
        pathogen_id: str,
        venue: str,
        new_mass: float,
    ) -> None:
        """Advance one cabin wet unit by one epoch of overboard exhaust (ADV-116).

        Combines any prior-epoch wet-unit residual with ``new_mass``, partitions
        into overboard exhaust and end-of-epoch wet-unit residual via
        ``cabin_wet_unit_mass_balance``, and keeps all residual mass strictly
        inside wet-unit-only state (never sleeping-cabin living air or HVAC).
        """
        residual_map = self._cabin_wet_unit_residual_by_pathogen.get(pathogen_id)
        carry = residual_map.pop(venue, 0.0) if residual_map is not None else 0.0
        total_mass = carry + new_mass
        if total_mass <= 0.0:
            if residual_map is not None and not residual_map:
                self._cabin_wet_unit_residual_by_pathogen.pop(pathogen_id, None)
            return
        mb = cabin_wet_unit_mass_balance(
            total_mass, hours=self.clock.hours_per_epoch,
        )
        if new_mass > 0.0:
            self.sanitary_telemetry["cabin_wet_unit_flush_events"] += 1
        self.sanitary_telemetry["cabin_wet_unit_aerosol_exhausted"] += (
            mb["exhausted_overboard"]
        )
        self.sanitary_telemetry["cabin_living_air_aerosol_dumped"] += (
            mb["living_air_dumped"]
        )
        residual = mb["residual_wet_unit_end"]
        if residual > 0.0:
            self._cabin_wet_unit_residual_by_pathogen.setdefault(
                pathogen_id, {},
            )[venue] = residual
        elif residual_map is not None and not residual_map:
            self._cabin_wet_unit_residual_by_pathogen.pop(pathogen_id, None)

    def _exhaust_pending_cabin_wet_units(
        self,
        pathogen_id: str,
        *,
        exclude_venues: set[str],
    ) -> None:
        """Continue exhausting prior-epoch wet-unit residuals on zero-flush epochs."""
        residual_map = self._cabin_wet_unit_residual_by_pathogen.get(pathogen_id)
        if not residual_map:
            return
        for venue in list(residual_map.keys()):
            if venue not in exclude_venues:
                self._exhaust_cabin_wet_unit(pathogen_id, venue, 0.0)

    def _dose_flush_cabin(
        self,
        venue: str,
        mass: float,
        source_ids: list[int],
        source_attribution: DoseAttribution | None,
        units: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        matrix: ContactTracingMatrix,
        epoch: int,
    ) -> None:
        """En-suite wet-unit exhaust mass balance for stateroom toilet flushes (ADV-116).

        Under default ``flush_cabin_wet_unit_exhaust=True`` (ISO 7547 / USPH
        VSP / ASHRAE 170), cabin toilet flushes enter the prefabricated
        negative-pressure en-suite wet unit (~4.5 m^3, 118.9 m^3/h = 26.42 ACH
        direct overboard exhaust) where door undercut make-up air flows into
        the wet unit -> ``0.0`` direct dump into sleeping-cabin living air and
        ``0.0`` sleeping-cabin living-air inhalation dose. Setting
        ``flush_cabin_wet_unit_exhaust=False`` explicitly restores the legacy
        unpartitioned whole-cabin dilution treatment for backward comparison.
        """
        if self.flush_cabin_wet_unit_exhaust:
            self._exhaust_cabin_wet_unit(pathogen_id, venue, mass)
            return
        self.sanitary_telemetry["cabin_living_air_aerosol_dumped"] += mass
        susceptible = self._get_susceptible(
            units.get(venue, []), pathogen_id,
        )
        if not susceptible:
            return
        volume = max(self._air_unit_volume(venue), 1.0)
        concentration = mass / volume
        ventilation = self._aerosol_ventilation_factor(
            self.compartment_parent(venue),
        )
        residence = self._room_air_residence_factor(venue, continuous=False)
        for target in susceptible:
            dose = self._accumulate(
                target.agent_id, "flush_aerosol",
                concentration
                * self.inhaled_air_volume_m3_per_epoch
                * ventilation
                * residence
                * self._cabin_presence_share(target, epoch),
                agent_doses, agent_pathway_doses, source_attribution,
            )
            self._record_flush_exposure(
                matrix, target, venue, source_ids, pathogen_id,
                dose, mass, concentration, "cabin",
            )

    def _record_flush_exposure(
        self,
        matrix: ContactTracingMatrix,
        target: KorkinAgent,
        venue: str,
        source_ids: list[int],
        pathogen_id: str,
        dose: float,
        mass: float,
        concentration: float,
        venue_kind: str,
    ) -> None:
        matrix.flush_aerosol_exposures.append({
            "target_id": target.agent_id,
            "target_zone": venue,
            "source_zone": venue,
            "source_agent_ids": source_ids,
            "pathogen_id": pathogen_id,
            "dose": float(dose),
            "airborne_mass": float(mass),
            "concentration_per_m3": float(concentration),
            "venue_kind": venue_kind,
        })
        if dose > 0.0:
            self.sanitary_telemetry["flush_recipients"] += 1
            self.sanitary_telemetry["flush_dose_delivered"] += dose

    def _responder_available(self, agent: KorkinAgent, epoch: int) -> bool:
        """Aboard, on duty, unconfined, and able to physically reach the emitter."""
        return (
            agent.agent_id not in self._quarantined_ids
            and agent.agent_id not in self._excluded_crew_ids
            and not agent.has_departed(epoch)
            and not getattr(agent, "ashore", False)
            and agent.current_location
            not in ("Isolated_In_Quarters", "Departed")
        )

    def _caregiver_ring_member_present(
        self,
        emitter: KorkinAgent,
        candidate: KorkinAgent,
        zone_name: str,
    ) -> bool:
        """Whether the ring member was physically at the emitted event.

        CAREGIVER-V1 §11.3: the family draw requires a ring member
        *present* at the episode — same stateroom when the bolus lands in
        a cabin block, same zone anywhere else. A member elsewhere on the
        ship cannot respond; the steward channel answers instead.
        """
        if candidate.current_location != zone_name:
            return False
        if self.zone_types.get(zone_name) != "Cabin_Corridor":
            return True
        return self._cabin_compartment_key(
            zone_name, candidate
        ) == self._cabin_compartment_key(zone_name, emitter)

    def _draw_caregiver_responder(
        self,
        emitter: KorkinAgent,
        epoch: int,
        zone_name: str,
    ) -> KorkinAgent | None:
        """Pick the responder: present ring member first, steward fallback.

        The host-age multiplier skews the response draw U-shaped (§11.6
        host side); the member draw itself is adult-weighted (§11.6
        caregiver side); the steward draw answers wherever the family
        draw did not.
        """
        by_id = self._agents_by_id
        mult = self._cg_age_mult.get(self._cg_age_key(emitter), 1.0)
        candidates = [
            by_id[i]
            for i in set(emitter.party_member_ids) | set(emitter.cabin_mate_ids)
            if i in by_id
            and self._responder_available(by_id[i], epoch)
            and self._caregiver_ring_member_present(
                emitter, by_id[i], zone_name
            )
        ]
        if candidates and self.rng.random() < min(
            1.0, self.rng.uniform(*self._cg_cleanup["response_probability"])
            * mult,
        ):
            pick = self._weighted_caregiver_pick(candidates)
            if pick is not None:
                self.caregiver_telemetry["caregiver_responses"] += 1
                self.caregiver_telemetry["cleanup_responses"] += 1
                return pick
            # A ring with no capable responder (e.g. only children) does
            # not answer — the steward channel below does.
        if not self._cg_cleanup["steward_fallback"]:
            return None
        if self.rng.random() >= min(
            1.0,
            self.rng.uniform(
                *self._cg_cleanup["steward_response_probability"]
            )
            * mult,
        ):
            return None
        steward = self._draw_cleanup_steward(emitter, epoch)
        if steward is None:
            return None
        self.caregiver_telemetry["steward_responses"] += 1
        self.caregiver_telemetry["cleanup_steward_responses"] += 1
        if self._is_galley_crew(steward):
            self.caregiver_telemetry["galley_crew_emesis_cleanups"] += 1
        return steward

    _HOTEL_SERVICE_ZONE_FUNCTIONS: frozenset[str] = frozenset({
        "crew_service", "crew_mess",
        "dining_mdr", "dining_buffet", "dining_specialty",
        "cabin_passenger", "cabin_crew",
    })

    def _is_galley_crew(self, agent: KorkinAgent) -> bool:
        """True for galley food-handlers barred from cabin delivery/cleanup (ADV-078)."""
        if str(getattr(agent, "agent_class", "") or "").lower() == "crew_galley":
            return True
        meta = self.zone_metadata.get(getattr(agent, "work_zone", "")) or {}
        return str(meta.get("zone_function") or "").lower() == "galley"

    def _select_service_stewards(
        self, pool: list[KorkinAgent],
    ) -> list[KorkinAgent]:
        """Select cabin-service stewards, preferring Hotel_Steward and excluding galley."""
        non_galley = [a for a in pool if not self._is_galley_crew(a)]
        classes = {
            str(c) for c in (self._cg_service.get("service_function_classes") or ())
        }
        if not classes:
            return non_galley
        preferred = [a for a in non_galley if a.agent_class in classes]
        if not preferred:
            preferred = [
                a for a in non_galley
                if str(
                    (self.zone_metadata.get(getattr(a, "work_zone", "")) or {}).get("zone_function")
                    or ""
                ) in self._HOTEL_SERVICE_ZONE_FUNCTIONS
            ]
        return preferred or non_galley

    def _draw_cleanup_steward(
        self,
        emitter: KorkinAgent,
        epoch: int,
    ) -> KorkinAgent | None:
        """Select an available non-galley crew steward for R1 emesis cleanup (ADV-078)."""
        raw_pool = [
            a
            for a in self._agents_by_id.values()
            if a.role == "crew" and self._responder_available(a, epoch)
        ]
        if self._cg_service.get("service_responder_mode") == "section":
            stewards = self._select_service_stewards(raw_pool)
            return self._service_section_steward_draw(emitter, epoch, stewards)
        stewards = [a for a in raw_pool if not self._is_galley_crew(a)]
        if not stewards:
            return None
        return stewards[int(self.rng.integers(len(stewards)))]

    def _caregiver_response(
        self,
        emitter: KorkinAgent,
        pathogen_id: str,
        epoch: int,
        zone_name: str,
        surface_load: float,
        deposition_area_m2: float,
        agent_doses: dict[int, float] | None,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
    ) -> float:
        """One party member or steward answering an emesis event.

        NORO-CAREGIVER-01 / CAREGIVER-V1 R1. The responder's hand takes
        ``cleanup_contacts`` touches off the bolus footprint at the
        episode's own areal density; the delivered mass leaves the surface
        (returned so the caller nets it from the patch deposit), the usual
        hand→mouth chain doses the responder — discounted by the
        responder class's ``responder_protection_factor`` (the steward's
        gloves and procedure attenuate pickup where the family napkin
        does not) — and the dose is credited through the standard
        accumulators under route ``caregiver`` — the epoch's challenge
        then resolves infection and strain/route attribution like any
        other pathway. The responder's discovery may stamp
        ``caregiver_report_due_epoch`` on the emitter, which the
        syndromic pass reads as a report event.
        """
        if (
            self.caregiver_mode != "on"
            or surface_load <= 0.0
            or agent_doses is None
            or not self._agents_by_id
        ):
            return 0.0
        responder = self._draw_caregiver_responder(emitter, epoch, zone_name)
        if responder is None:
            return 0.0
        hand_area, used_fraction, transfer_efficiency = (
            self._draw_surface_to_hand(self.rng)
        )
        contacts = int(
            self.rng.integers(
                self._cg_cleanup["cleanup_contacts"][0],
                self._cg_cleanup["cleanup_contacts"][1] + 1,
            )
        )
        contacted = min(
            surface_load,
            contacts
            * surface_load
            * used_fraction
            * hand_area
            / max(deposition_area_m2, 1e-9)
            * transfer_efficiency,
        )
        if contacted <= 0.0:
            return 0.0
        # The surface loses what the responder picked up regardless of
        # class; the responder's own pickup is what the protection factor
        # discounts — the gloved steward keeps less of the touched mass
        # on their hand.
        protection = (
            self.rng.uniform(*self._cg_protect_steward)
            if responder.role == "crew"
            else self._cg_protect_family
        )
        picked = contacted * protection
        emitter_src_id = (
            self._biological_source_agent_id(
                emitter, pathogen_id, direct_shedding=True,
            )
            or int(emitter.agent_id)
        )
        hand = responder.hand_load_by_pathogen.get(pathogen_id, 0.0)
        prev_src = responder.hand_source_agent_by_pathogen.get(pathogen_id)
        total_load = hand + picked
        new_weights = {int(emitter_src_id): picked} if picked > 0.0 else {}
        dose = self._hand_to_mouth_dose(responder, epoch, total_load)
        responder.hand_load_by_pathogen[pathogen_id] = total_load - dose
        self._update_combined_hand_source(
            responder, pathogen_id, hand, prev_src, new_weights, total_load,
        )
        if picked > 0.0:
            self._hand_prov_note(responder, pathogen_id, "acquired")
        self._hand_partition_add(
            pathogen_id, "source_delivered", picked,
        )
        self._hand_partition_add(
            pathogen_id, "sink_mouth_pickup", dose,
        )
        self.caregiver_telemetry["caregiver_dose_delivered"] += dose
        self.caregiver_telemetry["cleanup_dose_delivered"] += dose
        if dose > 0.0 and responder in self._get_susceptible(
            [responder], pathogen_id
        ):
            credited = self._accumulate(
                responder.agent_id,
                "caregiver",
                dose,
                agent_doses,
                agent_pathway_doses,
            )
            self.caregiver_telemetry["caregiver_dose_credited"] += credited
            self.caregiver_telemetry["cleanup_dose_credited"] += credited
            self._record_passive_combined_caregiver_dose(
                pathogen_id,
                responder.agent_id,
                credited,
                hand=hand,
                prev_src=prev_src,
                new_weights=new_weights,
                total_load=total_load,
            )
        if (
            emitter.caregiver_report_due_epoch is None
            and self.rng.random() < self.rng.uniform(
                *self._cg_cleanup["report_probability"]
            )
        ):
            emitter.caregiver_report_due_epoch = int(epoch)
            self.caregiver_telemetry["caregiver_reports"] += 1
            self.caregiver_telemetry["cleanup_reports"] += 1
        return contacted

    # ── CAREGIVER-V1: course-bound tending (R2) and cabin service (R3) ────

    def caregiver_epoch_setup(
        self,
        epoch: int,
        agents: list[KorkinAgent],
    ) -> dict[int, str]:
        """Refresh designations and return this epoch's tending moves.

        Runs before the engine resolves this epoch's locations. Under
        ``budget_mode=reallocate`` the designated caregiver's schedule
        draw is replaced by the host's cabin — the tending hours are the
        hours not spent in the venue draws (§6) — and the absorbed-id set
        keeps them out of the standard occupancy pools so their dose
        arrives only through the caregiver channel rather than
        double-counting through the unit pools. ``additive`` is the
        labelled alternative arm: no move, no removal, the tending dose
        layers on top.
        """
        self._cg_tending_epoch = {}
        self._cg_absorbed_ids = set()
        if self.caregiver_mode != "on" or not agents:
            return {}
        by_id = {a.agent_id: a for a in agents}
        self._retire_designations(by_id, epoch)
        for host in agents:
            self._maybe_designate(host, by_id, epoch)
        relocations: dict[int, str] = {}
        for (host_id, _pid), des in sorted(self._cg_designations.items()):
            self._activate_tending_designation(
                host_id, des, by_id, relocations,
            )
        return relocations

    def _activate_tending_designation(
        self,
        host_id: int,
        des: dict[str, Any],
        by_id: dict[int, KorkinAgent],
        relocations: dict[int, str],
    ) -> None:
        """Evaluate one active caregiver designation for tending this epoch."""
        if des["refused"]:
            return
        host = by_id.get(host_id)
        if host is None or host.current_location != host.home_zone:
            # The ward and the shore end the visit: tending only exists where
            # the pair can share the cabin's air.
            return
        awake = self._awake_epochs_per_day(host)
        span = max(awake * self.clock.hours_per_epoch, 1e-9)
        des["tending_epoch"] = self.rng.random() < min(
            1.0, des["hours"] / span
        )
        if not des["tending_epoch"]:
            return
        cg_id = des["caregiver_id"]
        if cg_id in self._cg_tending_epoch:
            return  # one person, one bedside this epoch
        self._cg_tending_epoch[cg_id] = (host_id, des["mult"])
        self.caregiver_telemetry["tending_epochs"] += 1
        if self.caregiver_budget_mode == "reallocate":
            relocations[cg_id] = host.home_zone
            self._cg_absorbed_ids.add(cg_id)

    @staticmethod
    def _care_eligible_course(inf: dict[str, Any]) -> bool:
        """§11.2 trigger floor: any symptomatic presenting course."""
        return (
            inf.get("status") == InfectionStatus.INFECTED
            and inf.get("will_present") is True
            and inf.get("illness") == IllnessStatus.SYMPTOMATIC
        )

    def _retire_designations(
        self,
        by_id: dict[int, KorkinAgent],
        epoch: int,
    ) -> None:
        """End designations: host recovery/departure, the caregiver's own
        symptomatic onset, or any state that makes the responder
        unreachable. A refused draw holds for the host's whole course —
        the skew lives in the one-time draw, not retries."""
        drop = []
        for key, des in self._cg_designations.items():
            host_id, pid = key
            host = by_id.get(host_id)
            inf = (host.infections or {}).get(pid) if host else None
            host_active = (
                host is not None
                and inf is not None
                and self._care_eligible_course(inf)
                and not host.has_departed(epoch)
            )
            if not host_active:
                drop.append(key)
                continue
            if des["refused"]:
                continue
            cg = by_id.get(des["caregiver_id"])
            if (
                cg is None
                or cg.is_symptomatic
                or not self._responder_available(cg, epoch)
            ):
                drop.append(key)
        for key in drop:
            self._cg_designations.pop(key, None)

    def _maybe_designate(
        self,
        host: KorkinAgent,
        by_id: dict[int, KorkinAgent],
        epoch: int,
    ) -> None:
        """First symptomatic epoch of a care-eligible course: draw once."""
        for pid, inf in (host.infections or {}).items():
            if not self._cg_role_enabled(self._cg_tending, pid):
                continue
            if not self._care_eligible_course(inf):
                continue
            key = (host.agent_id, pid)
            if key in self._cg_designations:
                continue
            self._cg_designations[key] = self._draw_designation(
                host, pid, by_id, epoch,
            )

    def _draw_designation(
        self,
        host: KorkinAgent,
        pid: str,
        by_id: dict[int, KorkinAgent],
        epoch: int,
    ) -> dict[str, Any]:
        """The one-time responder draw at symptom onset (§11.1–11.2).

        Family-only pool (§11.2 — crew does not respond to a coughing
        person), susceptible members only, adult-weighted. On success the
        per-designation report draw may stamp the host immediately: the
        attendant's evidence reaches medical attention once, at
        designation, or not at all this course.
        """
        mult_age = self._cg_age_mult.get(self._cg_age_key(host), 1.0)
        p = self.rng.uniform(*self._cg_tending["response_probability"])
        if self.rng.random() >= min(1.0, p * mult_age):
            self.caregiver_telemetry["tending_refusals"] += 1
            return {"refused": True}
        ring = [
            by_id[i]
            for i in set(host.party_member_ids) | set(host.cabin_mate_ids)
            if i in by_id
            and by_id[i].role != "crew"
            and self._responder_available(by_id[i], epoch)
            and not by_id[i].is_symptomatic
        ]
        pool = self._get_susceptible(ring, pid)
        caregiver = self._weighted_caregiver_pick(pool) if pool else None
        if caregiver is None:
            # Nobody susceptible, or nobody capable (the adult-weighted
            # draw weights children at zero) — the steward does not tend.
            self.caregiver_telemetry["tending_refusals"] += 1
            return {"refused": True}
        if (
            host.caregiver_report_due_epoch is None
            and self.rng.random() < self.rng.uniform(
                *self._cg_tending["report_probability"]
            )
        ):
            host.caregiver_report_due_epoch = int(epoch)
            self.caregiver_telemetry["tending_reports"] += 1
            self.caregiver_telemetry["caregiver_reports"] += 1
        self.caregiver_telemetry["tending_designations"] += 1
        return {
            "refused": False,
            "caregiver_id": caregiver.agent_id,
            "mult": float(
                self.rng.uniform(
                    *self._cg_tending["tending_copresence_multiplier"]
                )
            ),
            "hours": float(
                self.rng.uniform(*self._cg_tending["tending_hours_per_day"])
            ),
            "tending_epoch": False,
        }

    def _weighted_caregiver_pick(
        self,
        pool: list[KorkinAgent],
    ) -> KorkinAgent | None:
        """Adult-weighted responder draw (§11.6 caregiver side).

        ``None`` when the pool is empty or no member carries draw weight —
        a child-only ring cannot answer a call for care.
        """
        weights = [
            self._cg_draw_wt.get(self._cg_age_key(a), 1.0) for a in pool
        ]
        total = sum(weights)
        if not pool or total <= 0.0:
            return None
        roll = self.rng.random() * total
        for agent, weight in zip(pool, weights):
            roll -= weight
            if roll <= 0.0:
                return agent
        return pool[-1]

    def _caregiver_pair_emission_addback(
        self,
        emitted: list[tuple[KorkinAgent, float]],
        _target: KorkinAgent,
        *,
        emission_fraction: float,
        pool_share: float,
        volume: float,
        inhaled: float,
        vent: float,
        residence: float,
        target_factor: float,
        presence: float,
    ) -> float:
        addback = 0.0
        for shedder, shedding in emitted:
            unattenuated = (
                shedding
                * emission_fraction
                * pool_share
                / max(volume, 1.0)
                * inhaled
                * self.droplet_scalar
                * vent
                * residence
                * presence
            )
            addback += unattenuated * (
                1.0
                - self.confinement_emission_factor(shedder)
                * target_factor
            )
        return addback

    def _caregiver_pair_near_field_dose(
        self,
        emitted: list[tuple[KorkinAgent, float]],
        *,
        emission_fraction: float,
        inhaled: float,
        plume_weight: float,
    ) -> float:
        near = 0.0
        if plume_weight <= 0.0:
            return near
        gain = self.droplet_field_split.near_field_share / max(
            self.near_field_flushed_volume_m3_per_epoch, 1.0
        )
        if gain <= 0.0:
            return near
        for shedder, shedding in emitted:
            shedder_factor = self.confinement_emission_factor(shedder)
            if shedder_factor > 0.0:
                shedding /= shedder_factor
            near += (
                plume_weight
                * shedding
                * emission_fraction
                * gain
                * inhaled
                * self.droplet_scalar
            )
        return near

    def _caregiver_pair_dose(
        self,
        host: KorkinAgent,
        target: KorkinAgent,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        *,
        presence: float,
        plume_weight: float,
        site: KorkinAgent | None = None,
    ) -> float:
        """The R2/R3 pair dose — the cabin-mate channel math computed
        explicitly for one visitor so the credit lands under route
        ``caregiver``.

        Same terms ``_droplet_target_dose`` assembles for an occupant of
        the host's unit: the compartment-pool term and the withheld-
        emission restore at ``presence`` (the share of the epoch the
        visitor breathes the cabin air — for R2 the pair's co-presence
        share upgraded by the tending multiplier, for R3 the 5-minute
        service share), and the near-field plume at ``plume_weight``
        (R2: ``min(1, awake_plume_share × mult)`` — the multiplier
        saturates the attenuated sub-1.0 share toward the full-presence
        ceiling, which is what "bounded above by the check" means at the
        dose end; R3: the service share itself). The plume un-attenuates
        the host's emitted mass like a cabin mate's does: a bedside
        visitor stands in the breathing zone the withheld share came
        from.
        """
        emitted = self._get_shedders([host], pathogen_id, profile)
        if not emitted:
            return 0.0
        if presence <= 0.0 and plume_weight <= 0.0:
            return 0.0
        # ``site`` is whose cabin the contact happens in — the emitter's
        # own cabin for the shipped responder pickup, the CONFINED
        # host's cabin for the SVC_DIR roles-swap (the delivery is at
        # the host's door, so the host's unit carries the volume,
        # ventilation and residence terms either way).
        contact_site = host if site is None else site
        zone_name = contact_site.home_zone
        unit_name = self._cabin_compartment_key(zone_name, contact_site)
        volume = self._air_unit_volume(unit_name)
        vent = self._aerosol_ventilation_factor(zone_name)
        residence = self._room_air_residence_factor(unit_name)
        emission_fraction = self._droplet_emission_fraction(profile)
        target_factor = self._confinement_factor(target)
        pool_share = self.droplet_field_split.far_field_share
        inhaled = self.inhaled_air_volume_m3_per_epoch
        concentration = (
            sum(sv * emission_fraction for _, sv in emitted)
            * pool_share
            / max(volume, 1.0)
        )
        pool_term = (
            concentration
            * inhaled
            * self.droplet_scalar
            * vent
            * residence
            * target_factor
            * presence
        )
        addback = self._caregiver_pair_emission_addback(
            emitted,
            target,
            emission_fraction=emission_fraction,
            pool_share=pool_share,
            volume=volume,
            inhaled=inhaled,
            vent=vent,
            residence=residence,
            target_factor=target_factor,
            presence=presence,
        )
        near = self._caregiver_pair_near_field_dose(
            emitted,
            emission_fraction=emission_fraction,
            inhaled=inhaled,
            plume_weight=plume_weight,
        )
        return pool_term + addback + near

    def _caregiver_service_share(self) -> float:
        """The 5-minute delivery as a fraction of the epoch."""
        epoch_minutes = self.clock.hours_per_epoch * 60.0
        return min(
            1.0,
            float(self._cg_service["service_episode_minutes"])
            / max(epoch_minutes, 1e-9),
        )

    def _draw_service_responder(
        self,
        epoch: int,
        host: KorkinAgent | None = None,
    ) -> KorkinAgent | None:
        """Cabin-service crew first, uniform-crew fallback (§11.4).

        The declared ``service_function_classes`` names the cabin-service
        roster when a population carries one; none of the shipped
        populations declares a steward class today, so the uniform crew
        draw is what fires — the function-first arm is the grammar, not
        a currently-populated pool.

        Under ``service_responder_mode: "section"`` (MEAL-SVC-01 SVC_SECT)
        the host's cabin section returns its bound steward instead —
        drawn once on the dedicated section stream and reused, so the
        per-delivery lottery never fires and the voyage stream is
        untouched.
        """
        raw_pool = [
            a
            for a in self._agents_by_id.values()
            if a.role == "crew" and self._responder_available(a, epoch)
        ]
        pool = self._select_service_stewards(raw_pool)
        if (
            self._cg_service.get("service_responder_mode") == "section"
            and host is not None
        ):
            return self._service_section_steward_draw(host, epoch, pool)
        if not pool:
            return None
        return pool[int(self.rng.integers(len(pool)))]

    def _build_service_sections(self) -> None:
        """Partition the cabin deck into steward sections (SVC_SECT).

        Every ``Cabin_Corridor`` unit (stateroom) is enumerated once,
        sorted so sections are contiguous cabin blocks, and chunked by a
        per-section size drawn from the declared
        ``service_section_cabins`` interval on the dedicated stream.
        Built lazily at the first section-mode delivery —
        ``_agents_by_id`` only populates inside ``propagate``.
        """
        if self._service_section_built:
            return
        self._service_section_built = True
        rng = self._service_section_rng or self.rng
        units = sorted({
            self._cabin_compartment_key(a.home_zone, a)
            for a in self._agents_by_id.values()
            if self.zone_types.get(getattr(a, "home_zone", None))
            == "Cabin_Corridor"
        })
        lo, hi = self._cg_service["service_section_cabins"]
        index = 0
        while index < len(units):
            size = int(rng.integers(lo, hi + 1))
            for unit in units[index:index + size]:
                self._service_section_by_unit[unit] = (
                    self._service_section_count
                )
            index += size
            self._service_section_count += 1

    def _service_section_steward_draw(
        self,
        host: KorkinAgent,
        epoch: int,
        pool: list[KorkinAgent],
    ) -> KorkinAgent | None:
        """The bound steward for the host's cabin section (SVC_SECT).

        One steward per section, drawn once on the dedicated stream at
        the section's first delivery and reused while they stay
        available; an unavailable bound steward (confined, ashore,
        departed) is replaced by one sticky re-draw, so a confined host
        sees ~1-2 distinct stewards across the window.
        """
        self._build_service_sections()
        unit = self._cabin_compartment_key(host.home_zone, host)
        sid = self._service_section_by_unit.get(unit)
        if sid is None:
            # A unit absent from the deck partition (unexpected):
            # deterministic own-section rather than a silent no-op.
            sid = self._service_section_count
            self._service_section_by_unit[unit] = sid
            self._service_section_count += 1
        bound_id = self._service_section_steward.get(sid)
        bound = (
            self._agents_by_id.get(bound_id)
            if bound_id is not None
            else None
        )
        if bound is not None and self._responder_available(bound, epoch):
            return bound
        if not pool:
            return None
        rng = self._service_section_rng or self.rng
        pick = pool[int(rng.integers(len(pool)))]
        self._service_section_steward[sid] = pick.agent_id
        self.caregiver_telemetry["service_section_steward_draws"] += 1
        return pick

    def cabin_block_for_agent(self, agent: KorkinAgent) -> int | None:
        """Return the cabin-section ID for *agent*'s home stateroom, or None."""
        self._build_service_sections()
        unit = self._cabin_compartment_key(
            getattr(agent, "home_zone", None), agent,
        )
        return self._service_section_by_unit.get(unit)

    def assigned_steward_for_agent(
        self,
        agent: KorkinAgent,
        epoch: int,
    ) -> KorkinAgent | None:
        """Return the currently bound available steward for *agent*'s block."""
        sid = self.cabin_block_for_agent(agent)
        if sid is None:
            return None
        bound_id = self._service_section_steward.get(sid)
        if bound_id is None:
            return None
        bound = self._agents_by_id.get(bound_id)
        if bound is None or not self._responder_available(bound, epoch):
            return None
        return bound

    def steward_assigned_cabin_units(self, steward_id: int) -> list[str]:
        """Return sorted cabin compartment units assigned to *steward_id*."""
        section_ids = {
            sid for sid, bound_id in self._service_section_steward.items()
            if bound_id == steward_id
        }
        if not section_ids:
            return []
        return sorted(
            unit for unit, sid in self._service_section_by_unit.items()
            if sid in section_ids
        )

    def _caregiver_service_dose(
        self,
        host: KorkinAgent,
        steward: KorkinAgent,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        contact_factor: float | None = None,
    ) -> float:
        """One delivery's dose under the pathogen's own channels.

        Respiratory pathogens: the 5-minute near-field/droplet share of
        the pair dose. Emetic pathogens (no continuous emission to stand
        in): a bounded surface pickup off the host's cabin emesis
        deposits — the emetic equivalent of the declared near-field
        episode. The delivery is a door-drop, not an entry: the
        ``service.contact_factor`` discount applies to whichever dose the
        channel produces — scaled pair dose here, limited pickup below.
        The caller may pass the delivery's already-drawn factor so both
        directions of one door-drop share the same contact realization.
        """
        factor = (
            self._service_contact_factor()
            if contact_factor is None
            else contact_factor
        )
        if (
            str((profile or {}).get("airborne_emission_mode"))
            == "emesis_conditioned"
        ):
            return self._caregiver_service_surface_dose(
                host, steward, epoch, pathogen_id, contact_factor=factor
            )
        share = self._caregiver_service_share()
        return factor * self._caregiver_pair_dose(
            host,
            steward,
            epoch,
            pathogen_id,
            profile,
            presence=share,
            plume_weight=share,
        )

    def _record_passive_service_attribution(
        self,
        pathogen_id: str,
        steward_id: int,
        host_id: int,
        credited: float,
    ) -> None:
        """Book R3 cabin-service dose across prior hand load and patch emitters."""
        hand, prev_src, total_load = self._last_service_hand_context
        if total_load > 0.0:
            self._record_passive_combined_caregiver_dose(
                pathogen_id,
                steward_id,
                credited,
                hand=hand,
                prev_src=prev_src,
                new_weights=self._last_service_source_weights,
                total_load=total_load,
            )
            return
        self._record_passive_caregiver_dose(
            pathogen_id, steward_id, host_id, credited,
        )

    def _caregiver_service_surface_dose(
        self,
        host: KorkinAgent,
        steward: KorkinAgent,
        epoch: int,
        pathogen_id: str,
        contact_factor: float = 1.0,
    ) -> float:
        """Noro-side service pickup: bounded touches off cabin deposits."""
        self._last_service_source_weights = {}
        self._last_service_hand_context = (0.0, None, 0.0)
        pools = self.emesis_patch_pools_by_pathogen.get(pathogen_id) or {}
        unit = self._emesis_deposit_unit(host)
        patches = list(pools.get(unit, ())) if unit else []
        if not patches:
            return 0.0
        hand_area, used_fraction, transfer_efficiency = (
            self._draw_surface_to_hand(self.rng)
        )
        lo, hi = self._cg_service["service_touches"]
        touches = int(self.rng.integers(lo, hi + 1))
        picked = 0.0
        src_weights: dict[int, float] = {}
        fallback_src = self._biological_source_agent_id(host, pathogen_id)
        for patch in patches:
            take = min(
                patch.mass,
                touches
                * patch.mass
                * used_fraction
                * hand_area
                / max(patch.high_touch_area_m2, 1e-9)
                * transfer_efficiency
                * contact_factor,
            )
            patch.mass = max(0.0, patch.mass - take)
            picked += take
            patch_src = patch.source_agent_id if patch.source_agent_id is not None else fallback_src
            if patch_src is not None and take > 0.0:
                src_weights[int(patch_src)] = src_weights.get(int(patch_src), 0.0) + take
        if picked <= 0.0:
            return 0.0
        hand = steward.hand_load_by_pathogen.get(pathogen_id, 0.0)
        prev_src = steward.hand_source_agent_by_pathogen.get(pathogen_id)
        total_load = hand + picked
        self._last_service_source_weights = src_weights
        self._last_service_hand_context = (hand, prev_src, total_load)
        dose = self._hand_to_mouth_dose(steward, epoch, total_load)
        steward.hand_load_by_pathogen[pathogen_id] = total_load - dose
        self._update_combined_hand_source(
            steward, pathogen_id, hand, prev_src, src_weights, total_load,
        )
        self._hand_prov_note(steward, pathogen_id, "acquired")
        self._hand_partition_add(
            pathogen_id, "source_delivered", picked,
        )
        self._hand_partition_add(
            pathogen_id, "sink_mouth_pickup", dose,
        )
        return dose

    def _is_confined_meal_host(
        self,
        host: KorkinAgent,
        epoch: int,
        hour: int,
    ) -> bool:
        """True when *host* is confined aboard and scheduled for a Meal token."""
        confined = (
            host.agent_id in self._quarantined_ids
            or host.agent_id in self._excluded_crew_ids
            or host.current_location == "Isolated_In_Quarters"
        )
        if not confined or host.has_departed(epoch):
            return False
        # Confined hosts hold no ``current_activity``, so read the raw schedule.
        return host.scheduled_token(hour, host.phase_jitter).startswith("Meal")

    def _deliver_confined_meal_service(
        self,
        host: KorkinAgent,
        steward: KorkinAgent,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """Execute one door-drop delivery between *steward* and *host*."""
        self.caregiver_telemetry["service_deliveries"] += 1
        if self._is_galley_crew(steward):
            self.caregiver_telemetry["galley_crew_cabin_deliveries"] += 1
        self._service_stewards_by_host.setdefault(
            host.agent_id, set(),
        ).add(steward.agent_id)
        self._last_service_source_weights = {}
        self._last_service_hand_context = (0.0, None, 0.0)
        factor = self._service_contact_factor()
        dose = self._caregiver_service_dose(
            host, steward, epoch, pathogen_id, profile,
            contact_factor=factor,
        )
        self.caregiver_telemetry["service_dose_delivered"] += dose
        if dose > 0.0 and steward in self._get_susceptible(
            [steward], pathogen_id
        ):
            credited = self._accumulate(
                steward.agent_id,
                "caregiver",
                dose,
                agent_doses,
                agent_pathway_doses,
            )
            self.caregiver_telemetry["service_dose_credited"] += credited
            self._record_passive_service_attribution(
                pathogen_id, steward.agent_id, host.agent_id, credited,
            )
        self._credit_service_to_host(
            host, steward, epoch, pathogen_id, profile,
            agent_doses, agent_pathway_doses,
            contact_factor=factor,
        )
        inf = (host.infections or {}).get(pathogen_id) or {}
        if (
            self._care_eligible_course(inf)
            and host.caregiver_report_due_epoch is None
            and self.rng.random() < self.rng.uniform(
                *self._cg_service["report_probability"]
            )
        ):
            host.caregiver_report_due_epoch = int(epoch)
            self.caregiver_telemetry["service_reports"] += 1
            self.caregiver_telemetry["caregiver_reports"] += 1

    def _caregiver_service_epoch(
        self,
        epoch: int,
        agents: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """R3: a crew delivery per Meal token to each confined host."""
        hour = self.clock.hour_of_day(epoch)
        for host in agents:
            if not self._is_confined_meal_host(host, epoch, hour):
                continue
            steward = self._draw_service_responder(epoch, host)
            if steward is None:
                continue
            self._deliver_confined_meal_service(
                host, steward, epoch, pathogen_id, profile,
                agent_doses, agent_pathway_doses,
            )

    def _credit_service_to_host(
        self,
        host: KorkinAgent,
        steward: KorkinAgent,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
        contact_factor: float = 1.0,
    ) -> None:
        """SVC_DIR: the steward's own emission delivered to the host.

        ``direction: "both"`` adds the missing half of the R3 pair — the
        roles-swap of the same 5-minute near-field/droplet dose, with
        the steward emitting and the confined host inhaling at its own
        cabin door (``site=host`` carries the host unit's volume,
        ventilation and residence). ``contact_factor`` is this
        delivery's shared door-drop discount — the same realization the
        steward-side dose took, not a second draw — unless
        ``contact_factor_to_host`` declares the host direction its own
        corner/interval (MEAL-SVC-02), resolved here on the dedicated
        host-factor spawn. The credit lands
        under route ``service_to_host`` beside the steward-side
        ``caregiver`` tally. Emetic profiles have no continuous
        emission to inhale (the surface channel is steward-pickup
        only), so the reverse dose is 0 by construction.
        """
        if self._cg_service.get("direction") != "both":
            return
        host_factor = self._service_host_contact_factor(contact_factor)
        dose = 0.0
        if (
            str((profile or {}).get("airborne_emission_mode"))
            != "emesis_conditioned"
        ):
            share = self._caregiver_service_share()
            dose = host_factor * self._caregiver_pair_dose(
                steward,
                host,
                epoch,
                pathogen_id,
                profile,
                presence=share,
                plume_weight=share,
                site=host,
            )
        self.caregiver_telemetry["service_dose_to_host_delivered"] += dose
        if dose > 0.0 and host in self._get_susceptible(
            [host], pathogen_id
        ):
            credited_host = self._accumulate(
                host.agent_id,
                "service_to_host",
                dose,
                agent_doses,
                agent_pathway_doses,
            )
            self.caregiver_telemetry[
                "service_dose_to_host_credited"
            ] += credited_host
            self._record_passive_caregiver_dose(
                pathogen_id, host.agent_id, steward.agent_id, credited_host,
            )

    def _caregiver_tending_pathogen_epoch(
        self,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """R2 tending dose for one pathogen this epoch."""
        for (host_id, pid), des in self._cg_designations.items():
            if (
                pid != pathogen_id
                or des["refused"]
                or not des["tending_epoch"]
            ):
                continue
            host = self._agents_by_id.get(host_id)
            cg = self._agents_by_id.get(des["caregiver_id"])
            if host is None or cg is None:
                continue
            copresence = self._cabin_pair_copresence(host, cg, epoch)
            plume_base = self.cabin_cooccupancy.awake_plume_share
            dose = self._caregiver_pair_dose(
                host,
                cg,
                epoch,
                pathogen_id,
                profile,
                presence=min(1.0, copresence * des["mult"]),
                plume_weight=min(1.0, plume_base * des["mult"]),
            )
            self.caregiver_telemetry["tending_dose_delivered"] += dose
            if dose > 0.0 and cg in self._get_susceptible(
                [cg], pathogen_id
            ):
                credited_cg = self._accumulate(
                    cg.agent_id,
                    "caregiver",
                    dose,
                    agent_doses,
                    agent_pathway_doses,
                )
                self.caregiver_telemetry["tending_dose_credited"] += credited_cg
                self._record_passive_caregiver_dose(
                    pathogen_id, cg.agent_id, host.agent_id, credited_cg,
                )

    def _caregiver_pathogen_epoch(
        self,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
    ) -> None:
        """Caregiver dose for one pathogen this epoch (R2 + R3)."""
        if self._cg_role_enabled(self._cg_tending, pathogen_id):
            self._caregiver_tending_pathogen_epoch(
                epoch, pathogen_id, profile, agent_doses, agent_pathway_doses,
            )
        if self._cg_role_enabled(self._cg_service, pathogen_id):
            self._caregiver_service_epoch(
                epoch,
                list(self._agents_by_id.values()),
                pathogen_id,
                profile,
                agent_doses,
                agent_pathway_doses,
            )

    def _isolated_quarters_deposits(
        self,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float] | None = None,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """ISO-QUARTERS-01: emesis from hosts held at Isolated_In_Quarters.

        The sentinel drops the host out of every occupancy unit before
        the deposit pass, so its emesis landed nowhere — physically it is
        still in its stateroom, where the bolus lands. ``deposits_only``
        files the emit into the quarters' own pool
        (``_emesis_deposit_unit``) while the host stays out of every
        pickup and contact draw. Draws run on the dedicated spawned stream so
        the new emits never reorder the shared stream, and a voyage with no
        isolated host consumes no extra draws; retired ``off`` fails closed.
        """
        isolated = [
            agent
            for agent in (getattr(self, "_agents_by_id", None) or {}).values()
            if agent.current_location == "Isolated_In_Quarters"
        ]
        if not isolated:
            return
        rng = self._isolated_deposit_rng or self.rng
        previous, self.rng = self.rng, rng
        try:
            for agent in isolated:
                unit = self._emesis_deposit_unit(agent)
                if unit is None:
                    continue
                self._deposit_emesis(
                    agent, pathogen_id, unit, epoch, profile or {},
                    agent_doses, agent_pathway_doses,
                )
        finally:
            self.rng = previous

    def _deposit_emesis(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        zone_name: str,
        epoch: int,
        profile: dict,
        agent_doses: dict[int, float] | None = None,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
    ) -> float:
        pool_gain = self._emit_emesis(
            agent,
            pathogen_id,
            profile,
            zone_name,
            epoch,
            agent_doses,
            agent_pathway_doses,
        )
        if pool_gain <= 0.0:
            return 0.0
        # The touchable mass was filed as an EmesisPatch inside
        # _emit_emesis -- localised to the bolus footprint, not the
        # zone-wide pool. Only the strain attribution records it here.
        self._deposit_reservoir_strains(
            SURFACE_RESERVOIR, pathogen_id, zone_name, [(agent, pool_gain)],
            direct_shedding=True,
        )
        if self.strain_registry is not None:
            key = ReservoirComposition.key(
                SURFACE_RESERVOIR, pathogen_id, zone_name,
            )
            self._surface_last_deposition_epoch[key] = int(epoch)
        return pool_gain

    def _deliver_fomite_requests(
        self,
        requests: list[tuple[KorkinAgent, float]],
        zone_name: str,
        surface_mass: float,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
        *,
        is_emesis_patch: bool = False,
    ) -> float:
        """Scale simultaneous requests to the mass and deliver to hands.

        Each dose is computed from the same start-of-epoch mass; the whole
        set is scaled together when demand exceeds supply. Returns the
        delivered total so the caller decrements the pool or patch it drew
        against.
        """
        scale = self._delivery_scale(
            sum(mass for _, mass in requests), surface_mass,
        )
        delivered_total = 0.0
        for target, requested in requests:
            delivered = requested * scale
            if delivered <= 0.0:
                continue
            self._deliver_one_pickup(
                target, delivered, zone_name, surface_mass, epoch,
                prev_occupant_ids, prev_shedders,
                agent_doses, matrix, agent_pathway_doses, pathogen_id,
                surface_attribution,
                is_emesis_patch=is_emesis_patch,
            )
            delivered_total += delivered
        # A pool whose demand exceeds its supply is emptied exactly: the
        # consumption total is the whole mass rather than the scaled
        # request sum, which lands within an ulp of it either way.
        if scale < 1.0:
            delivered_total = surface_mass
        return delivered_total

    def _record_hand_strain(
        self,
        target: KorkinAgent,
        pathogen_id: str,
        surface_attribution: DoseAttribution | EmissionMix | None,
        *,
        overwrite_source: bool = True,
    ) -> None:
        """Remember the lineage and biological source of mass just added to a hand."""
        if surface_attribution is None:
            return
        mix = (
            surface_attribution.mix
            if isinstance(surface_attribution, DoseAttribution)
            else surface_attribution
        )
        if not mix.shares:
            return
        (strain_id, source_id), _weight = max(
            mix.shares.items(), key=lambda item: item[1],
        )
        if strain_id and strain_id != UNRESOLVED_STRAIN and (
            overwrite_source or pathogen_id not in target.hand_strain_by_pathogen
        ):
            target.hand_strain_by_pathogen[pathogen_id] = strain_id
        if source_id is not None and (
            overwrite_source
            or pathogen_id not in target.hand_source_agent_by_pathogen
        ):
            target.hand_source_agent_by_pathogen[pathogen_id] = int(source_id)

    def _deliver_one_pickup(
        self,
        target: KorkinAgent,
        delivered: float,
        zone_name: str,
        surface_mass: float,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
        *,
        is_emesis_patch: bool = False,
    ) -> float:
        """Hand one target its delivered mass and ingest the hand->mouth dose.

        Returns the ingested dose so callers with per-event telemetry can
        book it; the pooled caller ignores it.
        """
        hand = target.hand_load_by_pathogen.get(pathogen_id, 0.0)
        target.hand_load_by_pathogen[pathogen_id] = hand + delivered
        self._hand_prov_note(target, pathogen_id, "acquired")
        surf_mix = (
            surface_attribution.mix
            if surface_attribution is not None
            else self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, zone_name)
        )
        self._record_hand_strain(
            target, pathogen_id, surf_mix,
            overwrite_source=delivered >= hand,
        )
        dose = self._hand_to_mouth_dose(
            target, epoch, hand + delivered,
            self._fomite_rng(target, zone_name),
        )
        target.hand_load_by_pathogen[pathogen_id] = (
            hand + delivered - dose
        )
        new_shares = (
            {SURFACE_COMPARTMENT_EMESIS_PATCH: 1.0}
            if is_emesis_patch
            else self._surface_unit_compartment_shares(pathogen_id, zone_name)
        )
        hand_key = (target.agent_id, pathogen_id)
        blended = blend_compartment_shares(
            self._obs_hand_surface_compartments.get(hand_key),
            hand,
            new_shares,
            delivered,
        )
        if target.hand_load_by_pathogen[pathogen_id] <= 0.0:
            self._obs_hand_surface_compartments.pop(hand_key, None)
        elif blended:
            self._obs_hand_surface_compartments[hand_key] = blended
        self._hand_partition_add(
            pathogen_id, "source_delivered", delivered,
        )
        self._hand_partition_add(
            pathogen_id, "sink_mouth_pickup", dose,
        )
        self._record_fomite_pickup(
            target, zone_name, surface_mass, delivered, dose,
            prev_occupant_ids, prev_shedders,
            agent_doses, matrix, agent_pathway_doses, pathogen_id,
            surface_attribution,
            surface_mix=surf_mix,
        )
        return dose

    def _deliver_fomite_requests_by_class(
        self,
        requests: list[tuple[KorkinAgent, dict[str, float]]],
        zone_name: str,
        surface_mass: float,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
    ) -> dict[str, float]:
        """Scale per-class requests to each class pool and deliver to hands.

        Demand exceeding one class's mass scales down only that class --
        the per-class analogue of the pooled ``_delivery_scale``. Returns
        the delivered mass per item class.
        """
        classes = {c for _, req in requests for c in req}
        scales = {
            c: self._delivery_scale(
                sum(req.get(c, 0.0) for _, req in requests),
                self._per_surface.mass.get((zone_name, pathogen_id, c), 0.0),
            )
            for c in classes
        }
        delivered_by_class = dict.fromkeys(classes, 0.0)
        for target, request in requests:
            delivered = sum(request.get(c, 0.0) * scales[c] for c in classes)
            if delivered <= 0.0:
                continue
            self._deliver_one_pickup(
                target, delivered, zone_name, surface_mass, epoch,
                prev_occupant_ids, prev_shedders,
                agent_doses, matrix, agent_pathway_doses, pathogen_id,
                surface_attribution,
            )
            for c in classes:
                delivered_by_class[c] += request.get(c, 0.0) * scales[c]
        # A class whose demand exceeds its supply is emptied exactly: the
        # consumption total is the class mass itself, matching the pooled
        # path where a capped pool subtracts its whole previous mass.
        for c in classes:
            if scales[c] < 1.0:
                delivered_by_class[c] = self._per_surface.mass.get(
                    (zone_name, pathogen_id, c), 0.0,
                )
        return delivered_by_class

    def _consume_surface_mass_by_class(
        self,
        pathogen_id: str,
        zone_name: str,
        delivered_by_class: dict[str, float],
        previous_mass: float,
    ) -> None:
        """Per-class analogue of ``_consume_surface_mass``."""
        if previous_mass <= 0.0 or not any(
            delivered > 0.0 for delivered in delivered_by_class.values()
        ):
            return
        self._per_surface.consume(zone_name, pathogen_id, delivered_by_class)
        pools = self.surface_pools_by_pathogen.setdefault(pathogen_id, {})
        tracked = max(0.0, float(pools.get(zone_name, 0.0)))
        self._roll_up_per_surface_zone(
            pathogen_id,
            zone_name,
            tracked,
            self._per_surface.total(zone_name, pathogen_id) / previous_mass,
            decay_requires_registry=False,
        )

    def _emesis_child_keys_by_parent(
        self,
        pathogen_id: str,
        patches_by_unit: dict[str, list[EmesisPatch]],
    ) -> dict[str, set[str]]:
        sep = CABIN_COMPARTMENT_SEPARATOR
        pid_pools = self.surface_pools_by_pathogen.get(pathogen_id, {})
        child_keys: dict[str, set[str]] = {}
        for key in (*pid_pools, *patches_by_unit):
            if sep in key:
                child_keys.setdefault(key.split(sep, 1)[0], set()).add(key)
        return child_keys

    @staticmethod
    def _emesis_unit_surface_keys(
        unit_name: str, child_keys_by_parent: dict[str, set[str]],
    ) -> tuple[str, ...]:
        if (
            CABIN_COMPARTMENT_SEPARATOR in unit_name
            or unit_name not in child_keys_by_parent
        ):
            return (unit_name,)
        return (unit_name, *child_keys_by_parent[unit_name])

    def _emesis_patch_pickup(
        self,
        epoch: int,
        pickup_units: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Expose only the occupants an emesis patch's footprint reaches.

        A unit with no patches draws no RNG here, so a voyage without emesis
        episodes is bit-identical to the pre-patch stream.
        """
        patches_by_unit = self.emesis_patch_pools_by_pathogen.get(pathogen_id)
        if not patches_by_unit:
            return
        child_keys_by_parent = self._emesis_child_keys_by_parent(
            pathogen_id, patches_by_unit,
        )
        for unit_name, occupants in pickup_units.items():
            patches = patches_by_unit.get(unit_name)
            if not patches:
                continue
            targets = self._hand_carriage_pickup_targets(
                occupants, pathogen_id,
            )
            if not targets:
                continue
            prev_occupant_ids = self._prev_zone_occupants.get(unit_name, set())
            prev_shedders = self._prev_zone_shedders.get(unit_name, [])
            surface_attribution = attribution(
                ledger,
                self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, unit_name),
            )
            kept: list[EmesisPatch] = []
            unit_surface_keys = self._emesis_unit_surface_keys(
                unit_name, child_keys_by_parent,
            )
            for patch in patches:
                delivered = self._emesis_patch_pickup_one(
                    patch, targets, unit_name, epoch,
                    prev_occupant_ids, prev_shedders,
                    agent_doses, matrix, agent_pathway_doses, pathogen_id,
                    surface_attribution,
                    unit_surface_keys=unit_surface_keys,
                )
                patch.mass = max(0.0, patch.mass - delivered)
                if patch.mass > 0.0:
                    kept.append(patch)
            patches_by_unit[unit_name] = kept

    def _emesis_patch_pickup_one(
        self,
        patch: EmesisPatch,
        targets: list[KorkinAgent],
        unit_name: str,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
        unit_surface_keys: tuple[str, ...] | None = None,
    ) -> float:
        """Deliver one patch to the occupants its footprint covers."""
        exposed = [
            target for target in targets
            if self.rng.random() < patch.occupant_share
        ]
        if not exposed:
            return 0.0
        requests = [
            (
                target,
                self._fomite_pickup_request_for_area(
                    target, unit_name, patch.mass,
                    patch.high_touch_area_m2, epoch,
                ),
            )
            for target in exposed
        ]
        if unit_surface_keys is None:
            total = self.zone_surface_mass(unit_name, pathogen_id)
        else:
            pid_pools = self.surface_pools_by_pathogen.get(pathogen_id, {})
            pid_patches = self.emesis_patch_pools_by_pathogen.get(pathogen_id, {})
            total = sum(pid_pools.get(k, 0.0) for k in unit_surface_keys)
            for k in unit_surface_keys:
                total += sum(p.mass for p in pid_patches.get(k, ()))
        delivered = self._deliver_fomite_requests(
            requests, unit_name, patch.mass, epoch,
            prev_occupant_ids, prev_shedders,
            agent_doses, matrix, agent_pathway_doses, pathogen_id,
            surface_attribution,
            is_emesis_patch=True,
        )
        if delivered > 0.0 and total > 0.0:
            # The unit's composition bucket holds the zone pool's deposits as
            # well as this patch's, so it is scaled by the delivered share of
            # the unit's total surface mass, not of the patch alone.
            self._decay_provenance_reservoir(
                max(0.0, (total - delivered) / total),
                ReservoirComposition.key(
                    SURFACE_RESERVOIR, pathogen_id, unit_name,
                ),
            )
        return delivered

    def _hand_to_mouth_dose(
        self,
        target: KorkinAgent,
        epoch: int,
        hand_load: float,
        rng: np.random.Generator | None = None,
        *,
        contact_scale: float | None = None,
        allow_eating_rate: bool = True,
    ) -> float:
        if hand_load <= 0.0:
            return 0.0
        source = self.rng if rng is None else rng
        used_fraction = source.uniform(*MOUTH_CONTACT_FRACTION_RANGE)
        transfer_efficiency = float(np.clip(
            source.normal(*HAND_TO_MOUTH_NORMAL), 0.0, 1.0,
        ))
        if contact_scale is None and allow_eating_rate:
            mouth_contacts = self._fomite_mouth_contacts(target, epoch, source)
        else:
            mouth_contacts = self._fomite_mouth_contacts(
                target,
                epoch,
                source,
                contact_scale=1.0 if contact_scale is None else contact_scale,
                allow_eating_rate=allow_eating_rate,
            )
        dose = mouth_contacts * used_fraction * transfer_efficiency * hand_load
        return min(hand_load, max(0.0, dose))

    @staticmethod
    def _delivery_scale(requested_total: float, pool_mass: float) -> float:
        """Scale simultaneous deliveries so their sum cannot exceed the pool.

        Everyone in the zone is exposed to the same pool at the same time, so
        each dose is computed from the start-of-epoch mass and the whole set is
        scaled down together when demand exceeds supply. Doing it per target in
        list order would privilege whoever the occupant list happens to name
        first.
        """
        if requested_total <= 0.0 or requested_total <= pool_mass:
            return 1.0
        return pool_mass / requested_total

    def _record_fomite_pickup(
        self,
        target: KorkinAgent,
        zone_name: str,
        surface_mass: float,
        _delivered: float,
        dose: float,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None = None,
        *,
        surface_mix: EmissionMix | None = None,
    ) -> None:
        # Every occupant picks mass up in the sole-active hygiene-cycle
        # reservoir, but only a challengeable target can be dosed: reservoir
        # pickups draw and carry mass like any other yet book nothing -- no
        # challenge dose, no trailing exposure.
        if target not in self._get_susceptible([target], pathogen_id):
            return
        credited_dose = self._accumulate(
            target.agent_id, "fomite", dose,
            agent_doses, agent_pathway_doses, surface_attribution,
        )
        obs_shares = (
            self._obs_hand_surface_compartments.get((target.agent_id, pathogen_id))
            or self._surface_unit_compartment_shares(pathogen_id, zone_name)
        )
        self._obs_credit_fomite_compartment_dose(
            target.agent_id, pathogen_id, credited_dose, obs_shares,
        )

        is_trailing = (
            target.agent_id not in prev_occupant_ids
            and len(prev_shedders) > 0
        )
        resolved_mix = (
            surface_mix
            if surface_mix is not None
            else (surface_attribution.mix if surface_attribution is not None else None)
        )
        source_weights = self._mix_source_weights(resolved_mix, target.agent_id)
        record: dict[str, Any] = {
            "target_id": target.agent_id,
            "zone": self.compartment_parent(zone_name),
            # The pickup unit itself — a cabin compartment key when the
            # mass came off the stateroom's own pool — so the pair-challenge
            # ledger can attribute stateroom fomite dose to the pair.
            "unit": zone_name,
            "pathogen_id": pathogen_id,
            "surface_mass": float(surface_mass),
            "dose": float(credited_dose),
            "is_trailing": is_trailing,
            "prev_shedder_ids": prev_shedders if is_trailing else [],
        }
        if source_weights:
            record["source_weights"] = source_weights
        matrix.fomite_trailing_exposures.append(record)

    def _consume_surface_mass(
        self,
        pathogen_id: str,
        zone_name: str,
        delivered: float,
        previous_mass: float,
    ) -> None:
        """Remove delivered fomite mass and scale its strain composition."""
        if delivered <= 0.0 or previous_mass <= 0.0:
            return
        remaining = max(0.0, previous_mass - delivered)
        self._scale_surface_mass(
            pathogen_id, zone_name, remaining / previous_mass,
        )
        self._decay_provenance_reservoir(
            remaining / previous_mass,
            ReservoirComposition.key(SURFACE_RESERVOIR, pathogen_id, zone_name),
        )

    def _fomite_pickup_by_class(
        self,
        zone_name: str,
        targets: list[KorkinAgent],
        surface_mass: float,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
    ) -> None:
        """Per-item-class request/deliver/consume for one zone (per-surface arm).

        Confined targets contribute no request -- the pooled arm includes
        them at request 0.0 and the delivery loop skips them, so draw order
        is unchanged.
        """
        requests = []
        for target in targets:
            request = self._fomite_pickup_requests_by_class(
                target, zone_name, epoch, pathogen_id,
            )
            if request is not None:
                requests.append((target, request))
        delivered_by_class = self._deliver_fomite_requests_by_class(
            requests, zone_name, surface_mass, epoch,
            prev_occupant_ids, prev_shedders,
            agent_doses, matrix, agent_pathway_doses, pathogen_id,
            surface_attribution,
        )
        self._consume_surface_mass_by_class(
            pathogen_id, zone_name, delivered_by_class, surface_mass,
        )

    def _deliver_fomite_requests_by_instance(
        self,
        requests: list[
            tuple[KorkinAgent, dict[tuple[str, str, str, int], float]]
        ],
        zone_name: str,
        surface_mass: float,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
    ) -> dict[tuple[str, str, str, int], float]:
        """Scale per-instance requests to each instance and deliver.

        Requests sharing one instance are scaled together by
        ``_delivery_scale`` on the instance's own mass, so simultaneous
        hits split it without exceeding it (TOUCH-PATCH spec 3.3); the
        unit aggregate stays within supply because instances partition
        the pool. Returns the delivered mass per instance key.
        """
        keys = {key for _, req in requests for key in req}
        scales = {
            key: self._delivery_scale(
                sum(req.get(key, 0.0) for _, req in requests),
                self._per_surface.mass.get(key, 0.0),
            )
            for key in keys
        }
        delivered_by_instance = dict.fromkeys(keys, 0.0)
        for target, request in requests:
            delivered = sum(
                request.get(key, 0.0) * scales[key] for key in keys
            )
            if delivered <= 0.0:
                continue
            self._deliver_one_pickup(
                target, delivered, zone_name, surface_mass, epoch,
                prev_occupant_ids, prev_shedders,
                agent_doses, matrix, agent_pathway_doses, pathogen_id,
                surface_attribution,
            )
            for key in keys:
                served = request.get(key, 0.0) * scales[key]
                delivered_by_instance[key] += served
                if served > 0.0:
                    self._per_surface.record_served(key, target.agent_id)
        # An instance whose demand exceeds its supply is emptied exactly,
        # matching the by-class and pooled delivery paths.
        for key in keys:
            if scales[key] < 1.0:
                delivered_by_instance[key] = self._per_surface.mass.get(
                    key, 0.0,
                )
        return delivered_by_instance

    def _consume_surface_mass_by_instance(
        self,
        pathogen_id: str,
        zone_name: str,
        delivered_by_instance: dict[tuple[str, str, str, int], float],
        previous_mass: float,
    ) -> None:
        """Per-instance analogue of ``_consume_surface_mass``."""
        if previous_mass <= 0.0 or not any(
            delivered > 0.0 for delivered in delivered_by_instance.values()
        ):
            return
        self._per_surface.consume_instances(
            zone_name, pathogen_id, delivered_by_instance,
        )
        pools = self.surface_pools_by_pathogen.setdefault(pathogen_id, {})
        tracked = max(0.0, float(pools.get(zone_name, 0.0)))
        self._roll_up_per_surface_zone(
            pathogen_id,
            zone_name,
            tracked,
            self._per_surface.total(zone_name, pathogen_id) / previous_mass,
            decay_requires_registry=False,
        )

    def _fomite_pickup_by_instance(
        self,
        zone_name: str,
        targets: list[KorkinAgent],
        surface_mass: float,
        epoch: int,
        prev_occupant_ids: set[int],
        prev_shedders: list[int],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
    ) -> None:
        """Per-instance request/deliver/consume for one unit (item_instances)."""
        requests = []
        for target in targets:
            request = self._fomite_pickup_requests_by_instance(
                target, zone_name, epoch, pathogen_id,
            )
            if request is not None:
                requests.append((target, request))
        delivered_by_instance = self._deliver_fomite_requests_by_instance(
            requests, zone_name, surface_mass, epoch,
            prev_occupant_ids, prev_shedders,
            agent_doses, matrix, agent_pathway_doses, pathogen_id,
            surface_attribution,
        )
        self._consume_surface_mass_by_instance(
            pathogen_id, zone_name, delivered_by_instance, surface_mass,
        )

    def _pathway_fomite_legacy_default(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Preserve the unprofiled legacy harness fomite semantics."""
        self._legacy_fomite_deposits(epoch, zone_occupants, pathogen_id)

        for zone_name, occupants in zone_occupants.items():
            surface_mass = self.surface_pools_by_pathogen.get(
                pathogen_id, {},
            ).get(zone_name, self.surface_pools.get(zone_name, 0.0))
            if not pickup_gate_open(surface_mass):
                continue
            self._legacy_fomite_zone_pickup(
                zone_name, occupants, surface_mass,
                agent_doses, matrix, agent_pathway_doses,
                pathogen_id, ledger,
            )
        self._hand_residual_mouth_sweep(
            epoch, zone_occupants, agent_doses, agent_pathway_doses,
            pathogen_id,
        )

    def _legacy_fomite_deposits(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
    ) -> None:
        """Deposit shedders' surface mass into each zone's pool."""
        profile = self.pathogen_profiles.get(pathogen_id)
        for zone_name, occupants in zone_occupants.items():
            shedders = self._get_shedders(occupants, pathogen_id, profile)
            deposits: list[tuple[KorkinAgent, float]] = []
            for agent, shedding in shedders:
                if self._cabin_confinement_active(agent):
                    continue
                deposit = shedding * SURFACE_DEPOSITION_FRACTION
                deposits.append((agent, deposit))
                self._deposit_surface_mass(pathogen_id, zone_name, deposit)
            self._deposit_reservoir_strains(
                SURFACE_RESERVOIR, pathogen_id, zone_name, deposits,
            )
            if self.strain_registry is not None and deposits:
                key = ReservoirComposition.key(
                    SURFACE_RESERVOIR, pathogen_id, zone_name,
                )
                self._surface_last_deposition_epoch[key] = int(epoch)

    def _legacy_fomite_zone_pickup(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        surface_mass: float,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Scale and deliver legacy pickup requests for one zone's pool."""
        susceptible = self._get_susceptible(occupants, pathogen_id)
        if not susceptible:
            return
        prev_shedders = self._prev_zone_shedders.get(zone_name, [])
        prev_occupants = self._prev_zone_occupants.get(zone_name, set())
        surf_mix = self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, zone_name)
        surface_attribution = attribution(ledger, surf_mix)
        requests = [
            (
                target,
                self._legacy_fomite_pickup_request(
                    target, zone_name, surface_mass,
                ),
            )
            for target in susceptible
        ]
        scale = self._delivery_scale(
            sum(mass for _, mass in requests), surface_mass,
        )
        delivered_total = 0.0
        for target, requested in requests:
            delivered = requested * scale
            if delivered <= 0.0:
                continue
            self._record_fomite_pickup(
                target, zone_name, surface_mass, delivered, delivered,
                prev_occupants, prev_shedders, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, surface_attribution,
                surface_mix=surf_mix,
            )
            delivered_total += delivered
        self._consume_surface_mass(
            pathogen_id, zone_name, delivered_total, surface_mass,
        )

    def _legacy_fomite_pickup_request(
        self,
        target: KorkinAgent,
        zone_name: str,
        surface_mass: float,
    ) -> float:
        if self._cabin_confinement_active(target):
            return 0.0
        if self.rng.random() > FOMITE_PICKUP_PROBABILITY:
            return 0.0
        area = max(self.zone_volumes.get(zone_name, 100.0), 0.0)
        area /= DECK_HEIGHT_M
        if area <= 0.0:
            return 0.0
        return min(
            surface_mass,
            surface_mass / area * FOMITE_CONTACT_AREA_M2
            * FOMITE_TRANSFER_FRACTION,
        )

    # ── Sanitary visits ─────────────────────────────────────────────

    def _is_passenger_only_sanitary_head(self, head_name: str) -> bool:
        """True when a sanitary head is explicitly designated for passengers (VSP §5.3.1)."""
        meta = self.zone_metadata.get(head_name) or {}
        return str(meta.get("zone_function") or "").lower() == "sanitary_passenger"

    def _sanitary_options_for_zone(
        self, zone_name: str, agent: KorkinAgent,
    ) -> list[str]:
        """Candidate sanitary head IDs serving ``(zone_name, agent.gender)``."""
        options = self.sanitary_zone_map.get(zone_name)
        if not options:
            return []
        raw = (
            options.get(agent.gender)
            or options.get("any")
            or next(iter(options.values()), None)
        )
        if raw is None:
            return []
        if isinstance(raw, (list, tuple)):
            return [str(item) for item in raw if item]
        return [str(raw)]

    @staticmethod
    def _pick_sanitary_option(
        candidates: list[str],
        agent: KorkinAgent,
        rng: np.random.Generator | None,
    ) -> str | None:
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]
        if rng is not None:
            return candidates[int(rng.integers(len(candidates)))]
        return candidates[int(agent.agent_id) % len(candidates)]

    def _crew_eligible_sanitary_options(
        self, candidates: list[str], agent: KorkinAgent,
    ) -> list[str]:
        """Exclude passenger-only heads for crew, falling back to crew heads."""
        non_pax = [
            head for head in candidates
            if not self._is_passenger_only_sanitary_head(head)
        ]
        if non_pax:
            return non_pax
        return self._crew_designated_sanitary_options(agent)

    def _crew_designated_sanitary_options(self, agent: KorkinAgent) -> list[str]:
        """Resolve non-passenger crew sanitary heads from work/dining zones (VSP §5.3.1)."""
        for fallback_zone in (
            getattr(agent, "work_zone", None),
            getattr(agent, "dining_zone", None),
        ):
            if not fallback_zone:
                continue
            crew_heads = [
                head
                for head in self._sanitary_options_for_zone(str(fallback_zone), agent)
                if not self._is_passenger_only_sanitary_head(head)
            ]
            if crew_heads:
                return crew_heads
        return []

    def _sanitary_venue(
        self,
        zone_name: str,
        agent: KorkinAgent,
        *,
        rng: np.random.Generator | None = None,
    ) -> str | None:
        """Where this host's sanitary visit this epoch happens (ADV-045 / VSP §5.3.1).

        At home, resolves to the host's own cabin fittings; elsewhere,
        resolves across all sibling heads serving ``(zone_name, sex)`` so
        no head block is stranded by scalar overwrite. On vessels with
        explicit passenger-designated heads (``sanitary_passenger``), crew
        use their crew-designated work/mess heads (or crew cabin fittings)
        rather than passenger public restrooms (CDC VSP 2018 §5.3.1 / §7.2.3).
        """
        if zone_name == agent.home_zone:
            return self._sanitary_occupancy_key(zone_name, agent)
        candidates = self._sanitary_options_for_zone(zone_name, agent)
        if not candidates:
            return None
        if agent.role == "crew":
            candidates = self._crew_eligible_sanitary_options(candidates, agent)
            if not candidates:
                return (
                    self._sanitary_occupancy_key(agent.home_zone, agent)
                    if agent.home_zone
                    else None
                )
        return self._pick_sanitary_option(candidates, agent, rng)

    def _sanitary_occupancy_key(self, zone_name: str, agent: KorkinAgent) -> str:
        """The venue key the agent's whole-epoch occupancy already covers."""
        if self.zone_types.get(zone_name) == "Cabin_Corridor":
            return self._cabin_compartment_key(zone_name, agent)
        return zone_name

    def _draw_sanitary_visits(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
    ) -> dict[int, list[str]]:
        """Poisson sanitary visits per agent for this epoch, by venue.

        Drawn once per epoch from the dedicated ``sanitary_visits`` stream:
        the Chung voiding rate while awake, the nightly rate while the
        schedule token is ``Sleep``. A host whose current zone is its home
        resolves to its own cabin fittings, which its whole-epoch occupancy
        already covers -- those visits count in telemetry but add no fomite
        exposure. Returns agent_id -> venue ids (one entry per visit).
        """
        if self._sanitary_epoch == epoch:
            return self._sanitary_visits
        self._sanitary_epoch = epoch
        self._sanitary_visits = {}
        self._sanitary_agent_dwell = {}
        self._sanitary_stool_venues.clear()
        self._sanitary_stool_exposed.clear()
        agents_by_id: dict[int, KorkinAgent] = {}
        for zone_name, occupants in zone_occupants.items():
            if self._is_cabin_compartment(zone_name):
                continue
            for agent in occupants:
                agents_by_id[agent.agent_id] = agent
                self._sanitary_agent_dwell[agent.agent_id] = (
                    self._sanitary_dwell_seconds(agent)
                )
                self._draw_agent_sanitary_visits(zone_name, agent)
        self._cap_sanitary_venue_visits(agents_by_id)
        return self._sanitary_visits

    def _sanitary_stall_budget_seconds(self, venue: str) -> float | None:
        """Total physical WC stall-seconds per epoch at a Sanitary head (ADV-072)."""
        if self.zone_types.get(venue) != "Sanitary":
            return None
        declared = self.zone_floor_areas.get(venue)
        if declared is None:
            return None
        water_closets = max(
            1,
            int(math.floor(float(declared) / SANITARY_FLOOR_AREA_M2_PER_WC + 0.5)),
        )
        return self.clock.hours_per_epoch * 3600.0 * water_closets

    def _sanitary_stall_capacity(self, venue: str) -> int | None:
        """Nominal male-dwell visits per epoch a Sanitary head can serve (ADV-072)."""
        budget = self._sanitary_stall_budget_seconds(venue)
        if budget is None:
            return None
        return max(1, int(math.floor(budget / SANITARY_DWELL_SECONDS)))

    def _sanitary_visit_dwell_seconds(
        self,
        agent_id: int,
        agents: dict[int, KorkinAgent] | None = None,
    ) -> float:
        """Per-visit dwell duration in seconds for one visitor."""
        if agents is not None and agent_id in agents:
            return self._sanitary_dwell_seconds(agents[agent_id])
        cached = self._sanitary_agent_dwell.get(agent_id)
        if cached is not None:
            return cached
        return SANITARY_DWELL_SECONDS

    def _select_within_stall_budget(
        self,
        entries: list[tuple[Any, float]],
        budget_seconds: float,
    ) -> set[int]:
        """Randomly admit visits whose cumulative dwell fits ``budget_seconds``."""
        if not entries or budget_seconds <= 0.0:
            return set()
        if sum(dwell for _, dwell in entries) <= budget_seconds + 1e-9:
            return set(range(len(entries)))
        order = self._sanitary_visits_rng.permutation(len(entries)).tolist()
        kept: set[int] = set()
        used = 0.0
        for pos in order:
            dwell = entries[pos][1]
            if used + dwell <= budget_seconds + 1e-9:
                kept.add(pos)
                used += dwell
        return kept

    def _drop_sanitary_visit_keys(self, dropped: set[tuple[int, int]]) -> None:
        """Remove overflowed ``(agent_id, visit_idx)`` entries from drawn visits."""
        for agent_id in list(self._sanitary_visits):
            kept = [
                venue
                for idx, venue in enumerate(self._sanitary_visits[agent_id])
                if (agent_id, idx) not in dropped
            ]
            if kept:
                self._sanitary_visits[agent_id] = kept
            else:
                del self._sanitary_visits[agent_id]

    def _collect_overflow_sanitary_visits(
        self,
        agents: dict[int, KorkinAgent] | None = None,
    ) -> set[tuple[int, int]]:
        """Identify (agent_id, visit_idx) pairs exceeding each head's stall-seconds."""
        by_venue: dict[str, list[tuple[tuple[int, int], float]]] = {}
        for agent_id in sorted(self._sanitary_visits):
            dwell = self._sanitary_visit_dwell_seconds(agent_id, agents)
            for idx, venue in enumerate(self._sanitary_visits[agent_id]):
                by_venue.setdefault(venue, []).append(((agent_id, idx), dwell))
        dropped: set[tuple[int, int]] = set()
        for venue, entries in by_venue.items():
            budget = self._sanitary_stall_budget_seconds(venue)
            if budget is None:
                continue
            keep = self._select_within_stall_budget(entries, budget)
            if len(keep) == len(entries):
                continue
            dropped.update(
                key for pos, (key, _) in enumerate(entries) if pos not in keep
            )
        return dropped

    def _cap_sanitary_venue_visits(
        self,
        agents: dict[int, KorkinAgent] | None = None,
    ) -> None:
        """Overflow visits exceeding a head's physical WC throughput to own fittings."""
        if not self._sanitary_visits:
            return
        dropped = self._collect_overflow_sanitary_visits(agents)
        if not dropped:
            return
        self.sanitary_telemetry["stall_overflow"] = (
            self.sanitary_telemetry.get("stall_overflow", 0) + len(dropped)
        )
        self._drop_sanitary_visit_keys(dropped)

    def _trim_venue_visits_to_budget(
        self,
        venue: str,
        pathogen_id: str,
        budget_seconds: float,
        agents: dict[int, KorkinAgent] | None,
    ) -> int:
        """Enforce stall-seconds at one venue, prioritizing urgent stool visits."""
        stool_map = self._sanitary_stool_venues.get(pathogen_id, {})
        stool_entries = [
            (aid, self._sanitary_visit_dwell_seconds(aid, agents))
            for aid in sorted(stool_map)
            if stool_map[aid] == venue
        ]
        routine_entries = [
            ((aid, idx), self._sanitary_visit_dwell_seconds(aid, agents))
            for aid in sorted(self._sanitary_visits)
            for idx, v in enumerate(self._sanitary_visits[aid])
            if v == venue
        ]
        total_dwell = (
            sum(d for _, d in stool_entries) + sum(d for _, d in routine_entries)
        )
        if total_dwell <= budget_seconds + 1e-9:
            return 0
        kept_stool = self._select_within_stall_budget(stool_entries, budget_seconds)
        dropped_stools = [
            stool_entries[pos][0]
            for pos in range(len(stool_entries))
            if pos not in kept_stool
        ]
        for aid in dropped_stools:
            del stool_map[aid]
        stool_used = sum(stool_entries[pos][1] for pos in kept_stool)
        rem_budget = max(0.0, budget_seconds - stool_used)
        kept_routine = self._select_within_stall_budget(routine_entries, rem_budget)
        dropped_routine = {
            routine_entries[pos][0]
            for pos in range(len(routine_entries))
            if pos not in kept_routine
        }
        if dropped_routine:
            self._drop_sanitary_visit_keys(dropped_routine)
        return len(dropped_stools) + len(dropped_routine)

    def _enforce_sanitary_records_budget(
        self,
        pathogen_id: str,
        agents: dict[int, KorkinAgent] | None = None,
    ) -> None:
        """Ensure drawn plus stool sanitary visits fit every head's stall budget."""
        stool_map = self._sanitary_stool_venues.get(pathogen_id)
        if not stool_map:
            return
        dropped_total = 0
        for venue in sorted(set(stool_map.values())):
            budget = self._sanitary_stall_budget_seconds(venue)
            if budget is None:
                continue
            dropped_total += self._trim_venue_visits_to_budget(
                venue, pathogen_id, budget, agents,
            )
        if dropped_total > 0:
            self.sanitary_telemetry["stall_overflow"] = (
                self.sanitary_telemetry.get("stall_overflow", 0) + dropped_total
            )

    def _schedule_wake_sleep_hours(self, schedule: list[Any]) -> tuple[float, float]:
        sched_key = tuple(schedule)
        cache = getattr(self, "_schedule_sleep_hours_cache", None)
        if cache is None:
            cache = {}
            self._schedule_sleep_hours_cache = cache
        cached = cache.get(sched_key)
        if cached is not None:
            return cached
        n_slots = len(sched_key)
        sleep_slots = sum(
            1 for tok in sched_key
            if str(tok).split(":", 1)[0] == "Sleep"
        )
        sleep_hours = (sleep_slots / n_slots) * HOURS_PER_DAY
        cached = (HOURS_PER_DAY - sleep_hours, sleep_hours)
        cache[sched_key] = cached
        return cached

    def _sanitary_epoch_expected_voids(self, agent: KorkinAgent) -> float:
        """Chung 2009 wake/sleep-normalized expected voids per epoch (ADV-045).

        Distributes ``SANITARY_VOIDS_PER_DAY`` (6.0) across the host's awake
        hours and ``SANITARY_VOIDS_PER_NIGHT`` (0.5) across its sleep hours so
        every mixed wake/sleep schedule totals 6.5 voids/day.
        """
        hours = self.clock.hours_per_epoch
        if hours >= HOURS_PER_DAY:
            return (
                SANITARY_VOIDS_PER_DAY + SANITARY_VOIDS_PER_NIGHT
            ) * self.clock.day_fraction_per_epoch
        schedule = getattr(agent, "schedule", None) or []
        if schedule:
            awake_hours, sleep_hours = self._schedule_wake_sleep_hours(schedule)
        else:
            awake_hours, sleep_hours = 16.0, 8.0
        act = getattr(agent, "current_activity", "")
        if type(act) is str:
            is_sleep = act == "Sleep" or act.startswith("Sleep:")
        else:
            is_sleep = str(act).split(":", 1)[0] == "Sleep"
        if is_sleep:
            denom = sleep_hours if sleep_hours > 0.0 else HOURS_PER_DAY
            return SANITARY_VOIDS_PER_NIGHT * (hours / denom)
        denom = awake_hours if awake_hours > 0.0 else HOURS_PER_DAY
        return SANITARY_VOIDS_PER_DAY * (hours / denom)

    def _draw_agent_sanitary_visits(
        self, zone_name: str, agent: KorkinAgent,
    ) -> None:
        """One host's Poisson visit count this epoch, booked by venue."""
        n = int(self._sanitary_visits_rng.poisson(
            self._sanitary_epoch_expected_voids(agent),
        ))
        if n <= 0:
            return
        own_key = self._sanitary_occupancy_key(zone_name, agent)
        resolved = 0
        for _ in range(n):
            venue = self._sanitary_venue(
                zone_name, agent, rng=self._sanitary_visits_rng,
            )
            if venue is None:
                self.sanitary_telemetry["unresolved"] += 1
                continue
            resolved += 1
            parent_venue = self.compartment_parent(venue)
            accumulate_sanitary_visit_person_time(
                self.zone_occupancy_person_time_telemetry,
                role=str(getattr(agent, "role", "unknown") or "unknown"),
                venue_zone=parent_venue,
                spatial_hub=self._spatial_hub_label(parent_venue),
                zone_type=str(self.zone_types.get(parent_venue, "")),
                dwell_seconds=self._sanitary_dwell_seconds(agent),
            )
            if venue != own_key:
                self._sanitary_visits.setdefault(
                    agent.agent_id, [],
                ).append(venue)
        if resolved <= 0:
            return
        self.sanitary_telemetry["visits"] += resolved
        self.sanitary_telemetry["person_seconds"] += (
            resolved * self._sanitary_dwell_seconds(agent)
        )

    @staticmethod
    def _sanitary_dwell_seconds(agent: KorkinAgent) -> float:
        return SANITARY_DWELL_SECONDS * (
            SANITARY_DWELL_FEMALE_MULTIPLIER
            if agent.gender == "female" else 1.0
        )

    def _sanitary_fomite_exposure(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Fomite deposit and pickup at visit venues, dwell-weighted.

        Each visit is a fraction of the epoch -- dwell seconds over epoch
        seconds -- so every contact count and requested mass is scaled by
        that share. Stool events rerouted through ``_replenish_hand`` land
        in the same venue list as drawn visits, not in a parallel draw.
        """
        agents = {
            a.agent_id: a for occ in zone_occupants.values() for a in occ
        }
        records = self._sanitary_visit_records(epoch, zone_occupants, pathogen_id)
        if not records:
            return
        self._sanitary_fomite_exposure_records(
            records, agents, epoch, agent_doses, matrix,
            agent_pathway_doses, pathogen_id, profile, ledger,
        )

    def _sanitary_fomite_exposure_records(
        self,
        records: dict[tuple[int, str], int],
        agents: dict[int, KorkinAgent],
        epoch: int,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Deposit and pickup for an already-resolved visit record set."""
        # Deposit from shedding visitors.
        self._sanitary_venue_deposits(
            records, agents, epoch, pathogen_id, profile,
        )

        # Pickup by susceptible visitors, grouped per venue pool.
        if isinstance(self._per_surface, ItemInstanceFomiteState):
            self._sanitary_pickup_by_instance(
                records, agents, epoch, pathogen_id,
                agent_doses, matrix, agent_pathway_doses, ledger,
            )
            return
        if self._per_surface is not None:
            self._sanitary_pickup_by_class(
                records, agents, epoch, pathogen_id,
                agent_doses, matrix, agent_pathway_doses, ledger,
            )
            return
        self._sanitary_pickup_pooled(
            records, agents, epoch, pathogen_id,
            agent_doses, matrix, agent_pathway_doses, ledger,
        )

    def _sanitary_visit_records(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
    ) -> dict[tuple[int, str], int]:
        """(agent, venue) → visit count, drawn visits plus rerouted stools."""
        drawn = self._draw_sanitary_visits(epoch, zone_occupants)
        agents = {
            a.agent_id: a for occ in zone_occupants.values() for a in occ
        }
        self._enforce_sanitary_records_budget(pathogen_id, agents)
        records: dict[tuple[int, str], int] = {}
        for aid, venues in drawn.items():
            for venue in venues:
                records[(aid, venue)] = records.get((aid, venue), 0) + 1
        exposed = self._sanitary_stool_exposed.setdefault(pathogen_id, set())
        for aid, venue in self._sanitary_stool_venues.get(pathogen_id, {}).items():
            if aid in exposed:
                continue
            exposed.add(aid)
            records[(aid, venue)] = records.get((aid, venue), 0) + 1
            self.sanitary_telemetry["stool_visits"] += 1
        return records

    def _sanitary_venue_deposits(
        self,
        records: dict[tuple[int, str], int],
        agents: dict[int, KorkinAgent],
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """Deposit hand load at each venue a shedding visitor used."""
        share_of = self._sanitary_visit_share
        deposits_by_venue: dict[str, list[tuple[KorkinAgent, float]]] = {}
        for (aid, venue), n in records.items():
            agent = agents.get(aid)
            if agent is None or self._cabin_confinement_active(agent):
                continue
            deponents = self._get_hand_depositors(
                [agent], pathogen_id, profile,
            )
            if not deponents:
                continue
            sv = deponents[0][1]
            share = share_of(agent, n)
            hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
            used_fraction = self.rng.uniform(*SURFACE_CONTACT_FRACTION_RANGE)
            transfer_efficiency = min(
                1.0,
                max(0.0, float(self.rng.lognormal(*HAND_TO_SURFACE_LOGNORMAL))),
            ) * self._hand_to_surface_drying(profile)
            contacts = (
                self._fomite_surface_contacts(venue, agent, epoch) * share
            )
            requested = contacts * used_fraction * transfer_efficiency * hand
            deposit = min(hand, max(0.0, requested))
            agent.hand_load_by_pathogen[pathogen_id] = hand - deposit
            self._hand_partition_add(
                pathogen_id, "sink_redeposited", deposit,
            )
            deposits_by_venue.setdefault(venue, []).append((agent, deposit))
            if sv <= 0.0 and deposit > 0.0:
                self._hand_prov_note(agent, pathogen_id, "deposited_carrier")
                self._hand_carrier_activity_add(
                    pathogen_id, "deposit", agent, deposit,
                )
            self._deposit_surface_mass(
                pathogen_id, venue, deposit,
                placement=(self.rng, contacts),
            )
            self._credit_own_environment_pool(
                agent, pathogen_id, venue, deposit,
            )
        for venue, deposits in deposits_by_venue.items():
            self._deposit_reservoir_strains(
                SURFACE_RESERVOIR, pathogen_id, venue, deposits,
            )

    def _venue_surface_mass(
        self,
        venue: str,
        pathogen_id: str,
    ) -> float:
        """The standing fomite mass at one sanitary venue."""
        path_pools = self.surface_pools_by_pathogen.get(pathogen_id)
        return (
            path_pools.get(venue, 0.0)
            if path_pools is not None
            else self.surface_pools.get(venue, 0.0)
        )

    def _sanitary_pickup_by_class(
        self,
        records: dict[tuple[int, str], int],
        agents: dict[int, KorkinAgent],
        epoch: int,
        pathogen_id: str,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Per-surface pickup: class-scaled requests delivered per venue."""
        share_of = self._sanitary_visit_share
        class_requests: dict[
            str, list[tuple[KorkinAgent, dict[str, float], float]]
        ] = {}
        for (aid, venue), n in records.items():
            agent = agents.get(aid)
            if agent is None or agent not in self._hand_carriage_pickup_targets(
                [agent], pathogen_id,
            ):
                continue
            surface_mass = self._venue_surface_mass(venue, pathogen_id)
            if not pickup_gate_open(surface_mass):
                continue
            request = self._fomite_pickup_requests_by_class(
                agent, venue, epoch, pathogen_id,
            )
            if request is None:
                continue
            share = share_of(agent, n)
            scaled = {c: value * share for c, value in request.items()}
            if any(value > 0.0 for value in scaled.values()):
                class_requests.setdefault(venue, []).append(
                    (agent, scaled, share),
                )
        for venue, requests in class_requests.items():
            self._deliver_sanitary_requests_by_class(
                requests, venue, epoch, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, ledger,
            )

    def _sanitary_pickup_pooled(
        self,
        records: dict[tuple[int, str], int],
        agents: dict[int, KorkinAgent],
        epoch: int,
        pathogen_id: str,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Pooled pickup: dwell-scaled requests scaled down to each pool."""
        share_of = self._sanitary_visit_share
        requests_by_venue: dict[str, list[tuple[KorkinAgent, float, float]]] = {}
        for (aid, venue), n in records.items():
            agent = agents.get(aid)
            if agent is None or agent not in self._hand_carriage_pickup_targets(
                [agent], pathogen_id,
            ):
                continue
            surface_mass = self._venue_surface_mass(venue, pathogen_id)
            if not pickup_gate_open(surface_mass):
                continue
            share = share_of(agent, n)
            request = (
                self._fomite_pickup_request(agent, venue, surface_mass, epoch)
                * share
            )
            if request > 0.0:
                requests_by_venue.setdefault(venue, []).append(
                    (agent, request, share),
                )
        for venue, requests in requests_by_venue.items():
            surface_mass = self._venue_surface_mass(venue, pathogen_id)
            scale = self._delivery_scale(
                sum(m for _, m, _ in requests), surface_mass,
            )
            surface_attribution = attribution(
                ledger,
                self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, venue),
            )
            delivered_total = self._deliver_sanitary_pooled_requests(
                requests, venue, surface_mass, scale, epoch,
                agent_doses, matrix, agent_pathway_doses, pathogen_id,
                surface_attribution,
            )
            # A venue whose demand exceeds its supply is emptied exactly,
            # matching _deliver_fomite_requests.
            if scale < 1.0:
                delivered_total = surface_mass
            self._consume_surface_mass(
                pathogen_id, venue, delivered_total, surface_mass,
            )

    def _is_enteric_pathogen(self, pathogen_id: str) -> bool:
        """Schema-native enteric pathogen-family predicate (ADV-089).

        Consults ``self.pathogen_profiles[pathogen_id]`` first (category,
        transmission/shedding routes, ``stool_events_per_day``, or
        ``emesis_conditioned`` airborne mode), falling back to the shipped
        pathogen catalog when no explicit non-enteric category is declared.
        Ensures ``sars_cov2_resp`` and ``influenza_a`` always return ``False``.
        """
        profile = self.pathogen_profiles.get(pathogen_id)
        if isinstance(profile, dict):
            if _profile_is_enteric(profile):
                return True
            if (
                profile.get("stool_events_per_day") is not None
                or str(profile.get("airborne_emission_mode") or "").lower()
                == "emesis_conditioned"
            ):
                return True
            if profile.get("category"):
                return False
        shipped = _shipped_pathogen_profiles().get(pathogen_id)
        return isinstance(shipped, dict) and _profile_is_enteric(shipped)

    def _draw_exit_door_touch_occurs(self) -> bool:
        """Whether an exiting visitor contacts the bare restroom exit door handle."""
        prob = self.sanitary_exit_door_recontamination_prob
        if prob <= 0.0:
            return False
        if prob >= 1.0:
            return True
        wash_rng = self._sanitary_exit_wash_rng
        rng = wash_rng if wash_rng is not None else self.rng
        return bool(rng.random() < prob)

    def _apply_sanitary_exit_hand_wash(
        self,
        agent: KorkinAgent,
        pre_wash_hand: float,
        pathogen_id: str,
    ) -> float:
        """Apply Hilton (2025) field LRV hand wash to enteric pre-wash hand load."""
        if pre_wash_hand <= 0.0:
            return pre_wash_hand
        wash_rng = self._sanitary_exit_wash_rng
        assert wash_rng is not None
        compliance = self._sanitary_exit_wash_compliance.get(agent.agent_id)
        if compliance is None:
            compliance = float(
                wash_rng.uniform(*HAND_WASH_COMPLIANCE_RANGE),
            )
            self._sanitary_exit_wash_compliance[agent.agent_id] = compliance
        if wash_rng.random() >= compliance:
            return pre_wash_hand
        lrv = float(
            wash_rng.uniform(*HAND_WASH_FIELD_EFFICACY_LOG10_RANGE),
        )
        retained = pre_wash_hand * math.pow(10.0, -lrv)
        washed_mass = pre_wash_hand - retained
        self._hand_partition_add(pathogen_id, "sink_wash_epoch", washed_mass)
        self.sanitary_telemetry["exit_wash_events"] += 1
        self.sanitary_telemetry["exit_wash_mass_removed"] += washed_mass
        return retained

    def _handle_suppressed_sanitary_pickup(
        self,
        agent: KorkinAgent,
        venue: str,
        epoch: int,
        share: float,
        pathogen_id: str,
        *,
        door_suppressed: bool,
    ) -> None:
        """Wash existing enteric hand load and keep CRN parity on suppressed door pickup (ADV-089).

        When a visitor arrives with existing hand load, declines the exit door
        handle (hands-free/towel exit), and has zero pre-wash fixture pickup:
        1) Their existing hand load still receives exit handwashing via
           ``_apply_sanitary_exit_hand_wash`` (exact EXTERNAL-SEQUESTER
           conservation via ``sink_wash_epoch``, zero spurious surface transfer).
        2) If an exit-door pickup was suppressed (``door_suppressed=True``),
           consume the exact parity mouth-contact draws on ``_fomite_rng`` and
           discard the dummy return value so downstream respiratory pathogens in
           mixed multi-pathogen runs see the bit-identical RNG state.
        """
        existing_hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
        if existing_hand > 0.0:
            post_wash = self._apply_sanitary_exit_hand_wash(
                agent, existing_hand, pathogen_id,
            )
            agent.hand_load_by_pathogen[pathogen_id] = post_wash
        if door_suppressed:
            self._hand_to_mouth_dose(
                agent,
                epoch,
                1.0,
                self._fomite_rng(agent, venue),
                contact_scale=share,
                allow_eating_rate=False,
            )

    def _deliver_one_sanitary_pickup(
        self,
        agent: KorkinAgent,
        delivered: float,
        share: float,
        ctx: _SanitaryPickupContext,
        *,
        post_wash_recontamination: float = 0.0,
    ) -> float:
        """Deliver dwell-scaled sanitary hand pickup and non-eating mouth ingestion (ADV-089).

        ``sanitary_exit_hand_wash`` is strictly scoped to enteric pathogen
        families via ``_is_enteric_pathogen`` (0.0% dose drift on
        ``sars_cov2_resp`` and ``influenza_a``). When active for an enteric
        pathogen, ``delivered`` represents pre-wash fixture pickup (attenuated
        by exit handwashing) and ``post_wash_recontamination`` represents
        post-wash exit ``door_lever`` pickup added after washing, preserving
        exact ``EXTERNAL-SEQUESTER`` hand-mass conservation.
        """
        total_delivered = delivered + post_wash_recontamination
        hand = agent.hand_load_by_pathogen.get(ctx.pathogen_id, 0.0)
        agent.hand_load_by_pathogen[ctx.pathogen_id] = hand + total_delivered
        self._hand_prov_note(agent, ctx.pathogen_id, "acquired")
        surf_mix = (
            ctx.surface_attribution.mix
            if ctx.surface_attribution is not None
            else self._reservoir_mix(SURFACE_RESERVOIR, ctx.pathogen_id, ctx.venue)
        )
        self._record_hand_strain(
            agent, ctx.pathogen_id, surf_mix,
            overwrite_source=total_delivered >= hand,
        )
        if self.sanitary_exit_hand_wash and self._is_enteric_pathogen(
            ctx.pathogen_id,
        ):
            post_wash_hand = self._apply_sanitary_exit_hand_wash(
                agent, hand + delivered, ctx.pathogen_id,
            )
            if post_wash_recontamination > 0.0:
                post_wash_hand += post_wash_recontamination
                self.sanitary_telemetry["exit_door_recontamination_events"] += 1
                self.sanitary_telemetry["exit_door_recontamination_mass"] += (
                    post_wash_recontamination
                )
        else:
            post_wash_hand = hand + total_delivered
        rng = self._fomite_rng(agent, ctx.venue) if ctx.use_zone_rng else None
        dose = self._hand_to_mouth_dose(
            agent,
            ctx.epoch,
            post_wash_hand,
            rng,
            contact_scale=share,
            allow_eating_rate=False,
        )
        agent.hand_load_by_pathogen[ctx.pathogen_id] = post_wash_hand - dose
        self._hand_partition_add(
            ctx.pathogen_id, "source_delivered", total_delivered,
        )
        self._hand_partition_add(ctx.pathogen_id, "sink_mouth_pickup", dose)
        self._record_fomite_pickup(
            agent, ctx.venue, ctx.surface_mass, total_delivered, dose,
            set(), [], ctx.agent_doses, ctx.matrix, ctx.agent_pathway_doses,
            ctx.pathogen_id, ctx.surface_attribution,
            surface_mix=surf_mix,
        )
        if agent in self._get_susceptible([agent], ctx.pathogen_id):
            self.sanitary_telemetry["dose_delivered"] += dose
            self.sanitary_telemetry["recipients"] += 1
        return dose

    def _deliver_sanitary_pooled_requests(
        self,
        requests: list[tuple[KorkinAgent, float, float]],
        venue: str,
        surface_mass: float,
        scale: float,
        epoch: int,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        surface_attribution: DoseAttribution | None,
    ) -> float:
        """Deliver scaled pickup requests at one venue; returns mass removed."""
        ctx = _SanitaryPickupContext(
            venue=venue,
            surface_mass=surface_mass,
            epoch=epoch,
            agent_doses=agent_doses,
            matrix=matrix,
            agent_pathway_doses=agent_pathway_doses,
            pathogen_id=pathogen_id,
            surface_attribution=surface_attribution,
            use_zone_rng=False,
        )
        delivered_total = 0.0
        for agent, requested, share in requests:
            delivered = requested * scale
            if delivered <= 0.0:
                continue
            self._deliver_one_sanitary_pickup(agent, delivered, share, ctx)
            delivered_total += delivered
        return delivered_total

    def _is_partially_bypassed_exit_door(
        self,
        surface_class: str,
        split_exit_door: bool,
    ) -> bool:
        """Whether an exit-door pool may retain mass because some visitors bypass it."""
        return (
            split_exit_door
            and surface_class in SANITARY_EXIT_DOOR_SURFACE_CLASSES
            and self.sanitary_exit_door_recontamination_prob < 1.0
        )

    def _dispatch_split_sanitary_pickup(
        self,
        agent: KorkinAgent,
        pre_wash: float,
        door_taken: float,
        share: float,
        ctx: _SanitaryPickupContext,
        *,
        split_exit_door: bool,
        door_suppressed: bool,
    ) -> None:
        """Deliver non-zero fixture pickup or wash existing hand load on suppressed exit."""
        if pre_wash + door_taken <= 0.0:
            if split_exit_door:
                self._handle_suppressed_sanitary_pickup(
                    agent, ctx.venue, ctx.epoch, share, ctx.pathogen_id,
                    door_suppressed=door_suppressed,
                )
            return
        self._deliver_one_sanitary_pickup(
            agent, pre_wash, share, ctx,
            post_wash_recontamination=door_taken,
        )

    def _partition_class_sanitary_request(
        self,
        request: dict[str, float],
        classes: set[str],
        scales: dict[str, float],
        delivered_by_class: dict[str, float],
        split_exit_door: bool,
    ) -> tuple[float, float, bool]:
        """Split one visitor's per-class sanitary request into pre-wash and post-wash door mass."""
        pre_wash = 0.0
        door_items: list[tuple[str, float]] = []
        for c in classes:
            served = request.get(c, 0.0) * scales[c]
            if split_exit_door and c in SANITARY_EXIT_DOOR_SURFACE_CLASSES:
                if served > 0.0:
                    door_items.append((c, served))
            else:
                pre_wash += served
                delivered_by_class[c] += served
        if not door_items:
            return pre_wash, 0.0, False
        if not self._draw_exit_door_touch_occurs():
            return pre_wash, 0.0, True
        door_taken = 0.0
        for c, served in door_items:
            door_taken += served
            delivered_by_class[c] += served
        return pre_wash, door_taken, False

    def _partition_instance_sanitary_request(
        self,
        agent_id: int,
        request: dict[tuple[str, str, str, int], float],
        keys: set[tuple[str, str, str, int]],
        scales: dict[tuple[str, str, str, int], float],
        delivered_by_instance: dict[tuple[str, str, str, int], float],
        split_exit_door: bool,
    ) -> tuple[float, float, bool]:
        """Split one visitor's per-instance sanitary request into pre-wash and post-wash door mass."""
        pre_wash = 0.0
        door_keys: list[tuple[tuple[str, str, str, int], float]] = []
        for key in keys:
            served = request.get(key, 0.0) * scales[key]
            if split_exit_door and key[2] in SANITARY_EXIT_DOOR_SURFACE_CLASSES:
                if served > 0.0:
                    door_keys.append((key, served))
                continue
            pre_wash += served
            delivered_by_instance[key] += served
            if served > 0.0:
                self._per_surface.record_served(key, agent_id)
        if not door_keys:
            return pre_wash, 0.0, False
        if not self._draw_exit_door_touch_occurs():
            return pre_wash, 0.0, True
        door_taken = 0.0
        for key, served in door_keys:
            door_taken += served
            delivered_by_instance[key] += served
            self._per_surface.record_served(key, agent_id)
        return pre_wash, door_taken, False

    def _deliver_sanitary_requests_by_class(
        self,
        requests: list[tuple[KorkinAgent, dict[str, float], float]],
        venue: str,
        epoch: int,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Per-class delivery at one sanitary venue (per-surface arm).

        Same shape as the pooled venue loop: per-class ``_delivery_scale``
        against each class's mass, then dwell-scaled non-eating hand->mouth
        dose and telemetry.
        """
        path_pools = self.surface_pools_by_pathogen.get(pathogen_id)
        surface_mass = (
            path_pools.get(venue, 0.0)
            if path_pools is not None
            else self.surface_pools.get(venue, 0.0)
        )
        classes = {c for _, req, _ in requests for c in req}
        scales = {
            c: self._delivery_scale(
                sum(req.get(c, 0.0) for _, req, _ in requests),
                self._per_surface.mass.get((venue, pathogen_id, c), 0.0),
            )
            for c in classes
        }
        surface_attribution = attribution(
            ledger,
            self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, venue),
        )
        ctx = _SanitaryPickupContext(
            venue=venue,
            surface_mass=surface_mass,
            epoch=epoch,
            agent_doses=agent_doses,
            matrix=matrix,
            agent_pathway_doses=agent_pathway_doses,
            pathogen_id=pathogen_id,
            surface_attribution=surface_attribution,
            use_zone_rng=True,
        )
        split_exit_door = (
            self.sanitary_exit_hand_wash
            and self._is_enteric_pathogen(pathogen_id)
        )
        delivered_by_class = dict.fromkeys(classes, 0.0)
        for agent, request, share in requests:
            pre_wash, door_taken, door_suppressed = (
                self._partition_class_sanitary_request(
                    request, classes, scales, delivered_by_class,
                    split_exit_door,
                )
            )
            self._dispatch_split_sanitary_pickup(
                agent, pre_wash, door_taken, share, ctx,
                split_exit_door=split_exit_door,
                door_suppressed=door_suppressed,
            )
        # A class whose demand exceeds its supply is emptied exactly, as
        # in _deliver_fomite_requests_by_class (except door_lever when some
        # visitors avoided bare-handle contact via hands-free/towel exit).
        for c in classes:
            if scales[c] < 1.0 and not self._is_partially_bypassed_exit_door(
                c, split_exit_door,
            ):
                delivered_by_class[c] = self._per_surface.mass.get(
                    (venue, pathogen_id, c), 0.0,
                )
        self._consume_surface_mass_by_class(
            pathogen_id, venue, delivered_by_class, surface_mass,
        )

    def _sanitary_pickup_by_instance(
        self,
        records: dict[tuple[int, str], int],
        agents: dict[int, KorkinAgent],
        epoch: int,
        pathogen_id: str,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Per-instance pickup at sanitary venues (item_instances arm).

        Same shape as ``_sanitary_pickup_by_class``: each record's
        per-instance requests are dwell-share scaled and grouped per
        venue before delivery.
        """
        share_of = self._sanitary_visit_share
        requests_by_venue: dict[
            str,
            list[tuple[KorkinAgent, dict[tuple[str, str, str, int], float], float]],
        ] = {}
        for (aid, venue), n in records.items():
            agent = agents.get(aid)
            if agent is None or agent not in self._hand_carriage_pickup_targets(
                [agent], pathogen_id,
            ):
                continue
            surface_mass = self._venue_surface_mass(venue, pathogen_id)
            if not pickup_gate_open(surface_mass):
                continue
            request = self._fomite_pickup_requests_by_instance(
                agent, venue, epoch, pathogen_id,
            )
            if request is None:
                continue
            share = share_of(agent, n)
            scaled = {key: value * share for key, value in request.items()}
            if any(value > 0.0 for value in scaled.values()):
                requests_by_venue.setdefault(venue, []).append(
                    (agent, scaled, share),
                )
        for venue, requests in requests_by_venue.items():
            self._deliver_sanitary_requests_by_instance(
                requests, venue, epoch, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, ledger,
            )

    def _deliver_sanitary_requests_by_instance(
        self,
        requests: list[
            tuple[KorkinAgent, dict[tuple[str, str, str, int], float], float]
        ],
        venue: str,
        epoch: int,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Per-instance delivery at one sanitary venue (item_instances)."""
        path_pools = self.surface_pools_by_pathogen.get(pathogen_id)
        surface_mass = (
            path_pools.get(venue, 0.0)
            if path_pools is not None
            else self.surface_pools.get(venue, 0.0)
        )
        keys = {key for _, req, _ in requests for key in req}
        scales = {
            key: self._delivery_scale(
                sum(req.get(key, 0.0) for _, req, _ in requests),
                self._per_surface.mass.get(key, 0.0),
            )
            for key in keys
        }
        surface_attribution = attribution(
            ledger,
            self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, venue),
        )
        ctx = _SanitaryPickupContext(
            venue=venue,
            surface_mass=surface_mass,
            epoch=epoch,
            agent_doses=agent_doses,
            matrix=matrix,
            agent_pathway_doses=agent_pathway_doses,
            pathogen_id=pathogen_id,
            surface_attribution=surface_attribution,
            use_zone_rng=True,
        )
        split_exit_door = (
            self.sanitary_exit_hand_wash
            and self._is_enteric_pathogen(pathogen_id)
        )
        delivered_by_instance = dict.fromkeys(keys, 0.0)
        for agent, request, share in requests:
            pre_wash, door_taken, door_suppressed = (
                self._partition_instance_sanitary_request(
                    agent.agent_id, request, keys, scales,
                    delivered_by_instance, split_exit_door,
                )
            )
            self._dispatch_split_sanitary_pickup(
                agent, pre_wash, door_taken, share, ctx,
                split_exit_door=split_exit_door,
                door_suppressed=door_suppressed,
            )
        for key in keys:
            if scales[key] < 1.0 and not self._is_partially_bypassed_exit_door(
                key[2], split_exit_door,
            ):
                delivered_by_instance[key] = self._per_surface.mass.get(
                    key, 0.0,
                )
        self._consume_surface_mass_by_instance(
            pathogen_id, venue, delivered_by_instance, surface_mass,
        )

    def _pathway_fomite(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        _events: list[TransmissionEvent],
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Surface contamination from shedders; stochastic pickup by later visitors.

        In a ``Cabin_Corridor`` a shedder's hands touch the stateroom's own
        surfaces (its toilet and fittings), so each cabin compartment carries
        its own pool. Occupants pick up from their cabin's pool and from any
        mass already on the corridor itself (emesis, an environmental source),
        so a contaminated hallway still reaches the cabins along it.
        """
        if pathogen_id == "_default" and not self.pathogen_profiles:
            # Deprecated compatibility path for unprofiled legacy harnesses;
            # delete once those harnesses migrate to pathogen profiles.
            self._pathway_fomite_legacy_default(
                epoch, zone_occupants, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, ledger,
            )
            return
        if self.intra_epoch_order == "ordered":
            self._pathway_fomite_ordered(
                epoch, zone_occupants, pathogen_id, profile,
                agent_doses, matrix, agent_pathway_doses, ledger,
            )
            return
        pickup_units = dict(zone_occupants)
        # Sanitary visit draws happen before any _replenish_hand call so the
        # stool venues they record this epoch are not cleared by the epoch
        # rollover inside _draw_sanitary_visits.
        if self.sanitary_visit_mode != "none":
            self._draw_sanitary_visits(epoch, pickup_units)
        zone_occupants = self._cabin_compartments(zone_occupants)
        pickup_units.update(zone_occupants)
        # a) Deposit new fomite mass from current shedders (not confined to cabin)
        self._fomite_hand_deposits(
            epoch, zone_occupants, pathogen_id, profile,
            agent_doses, agent_pathway_doses,
        )
        for corridor_name, transiting in self._corridor_egress_occupants(
            pickup_units, epoch, transiting_only=True,
        ).items():
            self._fomite_surface_deposits(
                corridor_name, transiting, epoch, pathogen_id, profile,
            )

        # a2) Hosts at ``Isolated_In_Quarters`` occupy no unit — physically
        # they are still in their stateroom, where the bolus lands — so
        # under ``deposits_only`` their emesis files into the stateroom's
        # own pool without joining any pickup or contact draw.
        self._isolated_quarters_deposits(
            epoch, pathogen_id, profile,
            agent_doses, agent_pathway_doses,
        )

        # b) Fomite trailing detection + pickup
        for zone_name, occupants in pickup_units.items():
            self._fomite_zone_pickup(
                zone_name, occupants, epoch,
                agent_doses, matrix, agent_pathway_doses, pathogen_id, ledger,
            )

        # b2) Emesis patches: the same transfer chain as the zone pool, but
        # only the occupants the bolus footprint can reach are exposed --
        # the patch's areal density is unchanged, its extent is not.
        self._emesis_patch_pickup(
            epoch, pickup_units, pathogen_id, agent_doses, matrix,
            agent_pathway_doses, ledger,
        )

        # c) Sanitary visits: dwell-weighted fomite contact at head venues.
        # Runs off the original (unsplit) occupancy; under the default
        # ``none`` mode the whole block is a no-op.
        if self.sanitary_visit_mode != "none":
            self._sanitary_fomite_exposure(
                epoch, pickup_units, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, profile, ledger,
            )

        self._hand_residual_mouth_sweep(
            epoch, zone_occupants, agent_doses, agent_pathway_doses,
            pathogen_id,
        )

        self._fomite_hygiene(zone_occupants, pathogen_id, profile)

    def _pathway_fomite_ordered(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Causal M=1 order: pickups before redeposition, food before hygiene."""
        pickup_units = dict(zone_occupants)
        # Sanitary visit draws happen before any _replenish_hand call so the
        # stool venues they record this epoch are not cleared by rollover.
        if self.sanitary_visit_mode != "none":
            self._draw_sanitary_visits(epoch, pickup_units)
        zone_occupants = self._cabin_compartments(zone_occupants)
        pickup_units.update(zone_occupants)
        for zone_name, occupants in zone_occupants.items():
            self._fomite_hand_maintenance_zone(
                zone_name, occupants, pathogen_id, profile, epoch,
                agent_doses, agent_pathway_doses,
            )
        self._isolated_quarters_deposits(
            epoch, pathogen_id, profile, agent_doses, agent_pathway_doses,
        )
        if self.sanitary_visit_mode != "none":
            self._sanitary_fomite_exposure(
                epoch, pickup_units, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, profile, ledger,
            )
        self._emesis_patch_pickup(
            epoch, pickup_units, pathogen_id, agent_doses, matrix,
            agent_pathway_doses, ledger,
        )
        for zone_name, occupants in zone_occupants.items():
            self._fomite_surface_deposits(
                zone_name, occupants, epoch, pathogen_id, profile,
            )
        for corridor_name, transiting in self._corridor_egress_occupants(
            pickup_units, epoch, transiting_only=True,
        ).items():
            self._fomite_surface_deposits(
                corridor_name, transiting, epoch, pathogen_id, profile,
            )
        for zone_name, occupants in pickup_units.items():
            self._fomite_zone_pickup(
                zone_name, occupants, epoch,
                agent_doses, matrix, agent_pathway_doses, pathogen_id, ledger,
            )
        self._hand_residual_mouth_sweep(
            epoch, zone_occupants, agent_doses, agent_pathway_doses,
            pathogen_id,
        )
        if self._defer_ordered_hand_hygiene(profile):
            self._ordered_hygiene_occupants[pathogen_id] = zone_occupants
        else:
            self._fomite_hygiene(zone_occupants, pathogen_id, profile)

    _FLOW_CLASS_SEP: str = "\x1f"

    def _use_contamination_flow(
        self,
        pathogen_id: str,
        profile: dict[str, Any] | None,
    ) -> bool:
        """Whether this pathogen epoch uses the continuous flow solver (ADV-058).

        Runs natively on both pooled and ``PerSurfaceFomiteState`` pools;
        only discrete ``ItemInstanceFomiteState`` (TOUCH-PATCH) stays on the
        touch-instance discrete step.
        """
        del profile  # The solver reads the same profile through helpers.
        return (
            self.contamination_solver == "continuous"
            and not isinstance(self._per_surface, ItemInstanceFomiteState)
            and pathogen_id != "_default"
        )

    def _flow_hand_depositors(
        self,
        agents: list[KorkinAgent],
        pathogen_id: str,
        profile: dict[str, Any] | None,
    ) -> list[tuple[KorkinAgent, float]]:
        """Hand depositors under the configured redeposition arm."""
        return self._get_hand_depositors(agents, pathogen_id, profile)

    def _pathway_contamination_flow(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Epoch-once contamination events, then the continuous flow solve."""
        pickup_units = dict(zone_occupants)
        if self.sanitary_visit_mode != "none":
            self._draw_sanitary_visits(epoch, pickup_units)
        units = self._cabin_compartments(zone_occupants)
        pickup_units.update(units)
        for unit_name, occupants in units.items():
            self._fomite_hand_maintenance_zone(
                unit_name, occupants, pathogen_id, profile, epoch,
                agent_doses, agent_pathway_doses,
            )
        self._isolated_quarters_deposits(
            epoch, pathogen_id, profile, agent_doses, agent_pathway_doses,
        )
        if self.sanitary_visit_mode != "none":
            self._sanitary_fomite_exposure(
                epoch, pickup_units, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, profile, ledger,
            )
        self._emesis_patch_pickup(
            epoch, pickup_units, pathogen_id, agent_doses, matrix,
            agent_pathway_doses, ledger,
        )
        self._contamination_flow_epoch(
            epoch, zone_occupants, units, pickup_units,
            agent_doses, matrix, agent_pathway_doses,
            pathogen_id, profile, ledger,
        )
        self._fomite_hygiene(units, pathogen_id, profile)

    def _contamination_flow_epoch(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        units: dict[str, list[KorkinAgent]],
        pickup_units: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Build per-epoch flow rates, integrate, and book the result."""
        agents_by_id: dict[int, KorkinAgent] = {}
        primary_unit: dict[int, str] = {}
        for unit_name, occupants in units.items():
            for agent in occupants:
                agents_by_id.setdefault(agent.agent_id, agent)
                primary_unit.setdefault(agent.agent_id, unit_name)

        deposit_units = dict(units)
        for corridor_name, transiting in self._corridor_egress_occupants(
            zone_occupants, epoch, transiting_only=True,
        ).items():
            deposit_units[corridor_name] = transiting
        surface_deposit = self._flow_surface_deposit_rates(
            epoch, deposit_units, pathogen_id, profile, agents_by_id, primary_unit,
        )
        surface_pickup = self._flow_surface_pickup_rates(
            epoch, pickup_units, pathogen_id, agents_by_id, primary_unit,
            surface_deposit=surface_deposit,
        )
        food = self._flow_food_edges(
            epoch, zone_occupants, pathogen_id, profile,
        )
        primary_food_zone: dict[int, str] = {}
        for zone_name, occupants in food["zone_occupants"].items():
            for agent in occupants:
                agents_by_id.setdefault(agent.agent_id, agent)
                primary_food_zone.setdefault(agent.agent_id, zone_name)
        for agent_id, agent in agents_by_id.items():
            primary_unit.setdefault(agent_id, primary_food_zone.get(agent_id, ""))

        mouth_rate = self._flow_mouth_rates(
            epoch, agents_by_id, primary_unit, pathogen_id,
        )
        agent_ids = list(agents_by_id)
        hand0 = {
            agent_id: agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
            for agent_id, agent in agents_by_id.items()
        }
        surface_units = sorted({
            unit
            for _agent, unit in list(surface_deposit) + list(surface_pickup)
        })
        surface0 = self._flow_initial_surface_masses(
            pathogen_id, surface_units,
        )
        food_zones = list(food["zones"])
        food_pools = self.food_pools.get(pathogen_id, {})
        food0 = {zone: float(food_pools.get(zone, 0.0)) for zone in food_zones}
        hours = self.clock.hours_per_epoch
        steps = max(8, min(48, int(math.ceil(24.0 * hours))))  # clock-exempt: RK4 substep density, not time conversion
        (
            ode_units,
            ode_surface0,
            ode_deposit,
            ode_pickup,
            ode_removal,
            split_keys,
        ) = self._prepare_outbreak_split_flow(
            pathogen_id, surface_units, surface0, surface_deposit, surface_pickup,
        )
        result = integrate_hand_flow(
            hours=hours,
            agent_ids=agent_ids,
            surface_units=ode_units,
            food_zones=food_zones,
            hand0=hand0,
            surface0=ode_surface0,
            food0=food0,
            rates=HandFlowRates(
                surface_deposit=ode_deposit,
                surface_pickup=ode_pickup,
                food_deposit=food["deposits"],
                mouth_rate=mouth_rate,
                food_growth_rate=food["growth"],
                food_removal_rate=food["removal"],
                food_dose_rate=food["dose"],
                food_dose_denominator=food["denominator"],
                surface_removal_rate=ode_removal,
            ),
            steps=steps,
        )
        self._obs_flow_pickup_compartments = (
            self._compute_flow_pickup_compartment_shares(
                pathogen_id, ode_pickup, ode_surface0, result.surface, split_keys,
            )
        )
        surface_clean_end = self._merge_outbreak_split_flow(result, split_keys)
        self._deposit_flow_reservoir_strains(
            pathogen_id, surface_deposit, food["deposits"],
            agents_by_id, hand0, result.hand, hours,
        )
        pickup_unit = self._flow_primary_pickup_units(
            surface_pickup, surface0, primary_unit,
        )
        self._apply_contamination_flow(
            pathogen_id, profile, ledger, agent_doses, matrix,
            agent_pathway_doses, result, agents_by_id, primary_unit,
            primary_food_zone, surface0, food0, food["zone_occupants"],
            pickup_unit=pickup_unit,
            surface_clean_end=surface_clean_end,
        )

    _FLOW_CLEAN_SUFFIX: str = "\x1eclean"
    _FLOW_REFUGE_SUFFIX: str = "\x1erefuge"

    def _outbreak_within_epoch_removal_rate(self, unit_name: str) -> tuple[float, float]:
        """Return ``(covered_fraction, clean_removal_rate_per_hour)`` while outbreak SOP is active."""
        if self._outbreak_disinfection_in_force is None or self.clock.hours_per_epoch <= 0.0:
            return 0.0, 0.0
        cov_o, events_per_day = self._outbreak_cleaning_schedule(unit_name)
        if cov_o <= 0.0 or events_per_day <= 0.0:
            return 0.0, 0.0
        kill = 1.0 - 10.0 ** -max(0.0, float(self._outbreak_disinfection_in_force))
        passes_per_hour = (
            max(0.0, events_per_day) * self.clock.day_fraction_per_epoch
        ) / self.clock.hours_per_epoch
        return cov_o, passes_per_hour * kill

    def _initial_clean_subpool_mass(
        self,
        pathogen_id: str,
        skey: str,
        m_total: float,
        cov_o: float,
    ) -> float:
        """Initial mass residing on the outbreak-covered surface fraction ``[0, cov_o]``."""
        if m_total <= 0.0 or cov_o <= 0.0:
            return 0.0
        if self._per_surface is not None and self._FLOW_CLASS_SEP in skey:
            unit_name, item_class = skey.split(self._FLOW_CLASS_SEP, 1)
            key = (unit_name, pathogen_id, item_class)
            m_r = min(m_total, max(0.0, float(self._per_surface.cleanable.get(key, 0.0))))
            m_o = min(
                m_total - m_r,
                max(0.0, float(self._per_surface.outbreak_extra.get(key, 0.0))),
            )
            inv = self._per_surface.inventory(unit_name)
            c_r = (
                inv.coverage.get(item_class, inv.mean_coverage)
                if inv is not None
                else self._routine_cleaning_schedule(unit_name)[0]
            )
            c_hi = max(c_r, self._outbreak_cleaning_nominal_coverage(unit_name))
        else:
            unit_name = skey
            m_r = min(
                m_total,
                max(
                    0.0,
                    float(
                        self.surface_pools_cleanable_by_pathogen.get(
                            pathogen_id, {},
                        ).get(unit_name, 0.0),
                    ),
                ),
            )
            m_o = min(
                m_total - m_r,
                max(
                    0.0,
                    float(
                        self.surface_pools_outbreak_extra_by_pathogen.get(
                            pathogen_id, {},
                        ).get(unit_name, 0.0),
                    ),
                ),
            )
            c_r = self._routine_cleaning_schedule(unit_name)[0]
            c_hi = max(c_r, self._outbreak_cleaning_nominal_coverage(unit_name))
        if cov_o >= 1.0 - 1e-12:
            return m_total
        if cov_o <= c_r:
            return m_r * (cov_o / c_r) if c_r > 0.0 else 0.0
        if cov_o <= c_hi:
            w_o = c_hi - c_r
            return m_r + (m_o * ((cov_o - c_r) / w_o) if w_o > 0.0 else 0.0)
        w_u = 1.0 - c_hi
        m_u = max(0.0, m_total - m_r - m_o)
        return m_r + m_o + (m_u * ((cov_o - c_hi) / w_u) if w_u > 0.0 else 0.0)

    def _prepare_outbreak_split_flow(
        self,
        pathogen_id: str,
        surface_units: list[str],
        surface0: dict[str, float],
        surface_deposit: dict[tuple[int, str], float],
        surface_pickup: dict[tuple[int, str], float],
    ) -> tuple[
        list[str],
        dict[str, float],
        dict[tuple[int, str], float],
        dict[tuple[int, str], float],
        dict[str, float],
        dict[str, tuple[str, str]],
    ]:
        """Split active-outbreak surface nodes into cleanable + refuge ODE nodes (ADV-148 / ADV-161)."""
        if self._outbreak_disinfection_in_force is None or not surface_units:
            return surface_units, surface0, surface_deposit, surface_pickup, {}, {}
        ode_units: list[str] = []
        ode_surface0: dict[str, float] = {}
        ode_removal: dict[str, float] = {}
        split_keys: dict[str, tuple[str, str]] = {}
        cov_by_skey: dict[str, float] = {}
        for skey in surface_units:
            unit_name = skey.split(self._FLOW_CLASS_SEP, 1)[0]
            cov_o, k_clean = self._outbreak_within_epoch_removal_rate(unit_name)
            if k_clean <= 0.0:
                ode_units.append(skey)
                ode_surface0[skey] = surface0.get(skey, 0.0)
                continue
            ckey = f"{skey}{self._FLOW_CLEAN_SUFFIX}"
            rkey = f"{skey}{self._FLOW_REFUGE_SUFFIX}"
            split_keys[skey] = (ckey, rkey)
            unity_cov = cov_o >= 1.0 - 1e-12
            cov_by_skey[skey] = 1.0 if unity_cov else cov_o
            m_tot = max(0.0, float(surface0.get(skey, 0.0)))
            m_clean = (
                m_tot
                if unity_cov
                else min(m_tot, self._initial_clean_subpool_mass(pathogen_id, skey, m_tot, cov_o))
            )
            ode_units.extend((ckey, rkey))
            ode_surface0[ckey] = m_clean
            ode_surface0[rkey] = 0.0 if unity_cov else max(0.0, m_tot - m_clean)
            ode_removal[ckey] = k_clean
            ode_removal[rkey] = k_clean if unity_cov else 0.0
        if not split_keys:
            return surface_units, surface0, surface_deposit, surface_pickup, {}, {}
        ode_deposit = self._split_flow_rates(surface_deposit, split_keys, cov_by_skey, is_deposit=True)
        ode_pickup = self._split_flow_rates(surface_pickup, split_keys, cov_by_skey, is_deposit=False)
        return ode_units, ode_surface0, ode_deposit, ode_pickup, ode_removal, split_keys

    @staticmethod
    def _split_flow_rates(
        rates: dict[tuple[int, str], float],
        split_keys: dict[str, tuple[str, str]],
        cov_by_skey: dict[str, float],
        *,
        is_deposit: bool,
    ) -> dict[tuple[int, str], float]:
        out: dict[tuple[int, str], float] = {}
        for (aid, skey), rate in rates.items():
            pair = split_keys.get(skey)
            if pair is None:
                out[(aid, skey)] = rate
            elif is_deposit:
                cov_o = cov_by_skey[skey]
                if cov_o >= 1.0 - 1e-12:
                    out[(aid, pair[0])] = rate
                    out[(aid, pair[1])] = 0.0
                else:
                    out[(aid, pair[0])] = rate * cov_o
                    out[(aid, pair[1])] = rate * (1.0 - cov_o)
            else:
                out[(aid, pair[0])] = rate
                out[(aid, pair[1])] = rate
        return out

    @staticmethod
    def _merge_outbreak_split_flow(
        result: Any,
        split_keys: dict[str, tuple[str, str]],
    ) -> dict[str, float] | None:
        """Recombine split ODE surface endpoints and return cleanable sub-totals."""
        if not split_keys:
            return None
        clean_end: dict[str, float] = {}
        for skey, (ckey, rkey) in split_keys.items():
            m_clean = max(0.0, float(result.surface.pop(ckey, 0.0)))
            m_refuge = max(0.0, float(result.surface.pop(rkey, 0.0)))
            result.surface[skey] = m_clean + m_refuge
            clean_end[skey] = m_clean
        return clean_end

    def _flow_surface_deposit_rates(
        self,
        epoch: int,
        units: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict[str, Any],
        agents_by_id: dict[int, KorkinAgent],
        primary_unit: dict[int, str],
    ) -> dict[tuple[int, str], float]:
        """Hand-to-surface deposit rates (fraction of hand per hour)."""
        rates: dict[tuple[int, str], float] = {}
        hours = self.clock.hours_per_epoch
        for unit_name, occupants in units.items():
            deponents = self._flow_hand_depositors(
                occupants, pathogen_id, profile,
            )
            for agent, _sv in deponents:
                agents_by_id.setdefault(agent.agent_id, agent)
                primary_unit.setdefault(agent.agent_id, unit_name)
                if self._fomite_unit_blocked(agent, unit_name, epoch):
                    continue
                rng = self._fomite_rng(agent, unit_name)
                used_fraction = rng.uniform(*SURFACE_CONTACT_FRACTION_RANGE)
                transfer = min(
                    1.0,
                    max(0.0, float(rng.lognormal(*HAND_TO_SURFACE_LOGNORMAL))),
                ) * self._hand_to_surface_drying(profile)
                transfer *= self._hand_deposit_factor(agent, pathogen_id)
                contacts = (
                    self._fomite_surface_contacts(unit_name, agent, epoch)
                    * self._fomite_unit_presence(agent, unit_name, epoch)
                    / hours
                )
                rate = contacts * used_fraction * transfer
                self._record_flow_surface_deposit(
                    rates, agent.agent_id, unit_name, rate,
                )
        return rates

    def _record_flow_surface_deposit(
        self,
        rates: dict[tuple[int, str], float],
        agent_id: int,
        unit_name: str,
        rate: float,
    ) -> None:
        """Add one agent's deposit rate to pooled or per-class flow keys."""
        if self._per_surface is None:
            rates[(agent_id, unit_name)] = rate
            return
        inv = self._per_surface_inventory(
            unit_name, self._fomite_surface_area_pooled(unit_name),
        )
        for item_class, share in inv.touch_share.items():
            if share > 0.0:
                key = f"{unit_name}{self._FLOW_CLASS_SEP}{item_class}"
                rates[(agent_id, key)] = rate * share

    def _flow_unit_max_deposit(
        self,
        surface_deposit: dict[tuple[int, str], float] | None,
        agents_by_id: dict[int, KorkinAgent],
        pathogen_id: str,
        hours: float,
    ) -> dict[str, float]:
        """Upper-bound within-epoch hand-to-surface deposit per unit (GEC)."""
        totals: dict[str, float] = {}
        if not surface_deposit:
            return totals
        by_agent_unit: dict[tuple[int, str], float] = {}
        for (aid, key), rate in surface_deposit.items():
            if rate <= 0.0:
                continue
            unit = key.split(self._FLOW_CLASS_SEP, 1)[0]
            by_agent_unit[(aid, unit)] = by_agent_unit.get((aid, unit), 0.0) + rate
        for (aid, unit), rate in by_agent_unit.items():
            agent = agents_by_id.get(aid)
            if agent is None:
                continue
            hand0 = float(agent.hand_load_by_pathogen.get(pathogen_id, 0.0))
            if hand0 <= 0.0:
                continue
            dep = hand0 * (-math.expm1(-rate * hours))
            totals[unit] = totals.get(unit, 0.0) + dep
        return totals

    def _flow_surface_pickup_rates(
        self,
        epoch: int,
        pickup_units: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        agents_by_id: dict[int, KorkinAgent],
        primary_unit: dict[int, str],
        *,
        surface_deposit: dict[tuple[int, str], float] | None = None,
    ) -> dict[tuple[int, str], float]:
        """Surface-to-hand pickup rates (fraction of pool per hour)."""
        rates: dict[tuple[int, str], float] = {}
        hours = self.clock.hours_per_epoch
        max_dep = self._flow_unit_max_deposit(
            surface_deposit, agents_by_id, pathogen_id, hours,
        )
        for unit_name, occupants in pickup_units.items():
            unit_mass = self._venue_surface_mass(unit_name, pathogen_id)
            if not pickup_gate_open(unit_mass + max_dep.get(unit_name, 0.0)):
                continue
            targets = self._hand_carriage_pickup_targets(occupants, pathogen_id)
            area = self._fomite_surface_area(unit_name)
            if area <= 0.0:
                continue
            for target in targets:
                agents_by_id.setdefault(target.agent_id, target)
                primary_unit.setdefault(target.agent_id, unit_name)
                if self._fomite_unit_blocked(target, unit_name, epoch):
                    continue
                rng = self._fomite_rng(target, unit_name)
                hand_area, used_fraction, transfer = (
                    self._draw_surface_to_hand(rng)
                )
                contacts = (
                    self._fomite_surface_contacts(unit_name, target, epoch)
                    * self._fomite_unit_presence(target, unit_name, epoch)
                    / hours
                )
                self._record_flow_surface_pickup(
                    rates, target.agent_id, unit_name, area,
                    contacts, used_fraction, hand_area, transfer,
                )
        return rates

    def _record_flow_surface_pickup(
        self,
        rates: dict[tuple[int, str], float],
        agent_id: int,
        unit_name: str,
        pooled_area: float,
        contacts: float,
        used_fraction: float,
        hand_area: float,
        transfer: float,
    ) -> None:
        """Add one target's pickup rate to pooled or per-class flow keys."""
        if self._per_surface is None:
            rates[(agent_id, unit_name)] = (
                contacts * (used_fraction * hand_area / pooled_area) * transfer
            )
            return
        inv = self._per_surface_inventory(
            unit_name, self._fomite_surface_area_pooled(unit_name),
        )
        for item_class, count in inv.counts.items():
            share = inv.touch_share.get(item_class, 0.0)
            class_area = count * inv.area_each_m2[item_class]
            if share > 0.0 and class_area > 0.0:
                key = f"{unit_name}{self._FLOW_CLASS_SEP}{item_class}"
                rates[(agent_id, key)] = (
                    contacts
                    * (used_fraction * hand_area / class_area)
                    * transfer
                    * share
                )

    def _flow_initial_surface_masses(
        self,
        pathogen_id: str,
        surface_units: list[str],
    ) -> dict[str, float]:
        """Initial surface masses for RK4 (per-class or pooled)."""
        if self._per_surface is None:
            path_pools = self.surface_pools_by_pathogen.get(pathogen_id)
            return {
                unit: (
                    path_pools.get(unit, 0.0)
                    if path_pools is not None
                    else self.surface_pools.get(unit, 0.0)
                )
                for unit in surface_units
            }
        flow_surface0: dict[str, float] = {}
        for key in surface_units:
            unit_name, item_class = key.split(self._FLOW_CLASS_SEP, 1)
            flow_surface0[key] = float(
                self._per_surface.mass.get((unit_name, pathogen_id, item_class), 0.0),
            )
        return flow_surface0

    def _flow_food_zone_deposits(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        epoch: int,
        hours: float,
        pathogen_id: str,
        profile: dict[str, Any],
        fc: dict[str, Any],
        deposits: dict[tuple[int, str], float],
    ) -> None:
        """Populate per-agent hand-to-food deposit rates for one dining zone."""
        for agent, _sv in self._flow_hand_depositors(
            occupants, pathogen_id, profile,
        ):
            if self._cabin_confinement_active(agent) or self._is_duty_excluded(agent):
                continue
            transfer = (
                self.rng.uniform(*HAND_TO_FOOD_TRANSFER_FRACTION_RANGE)
                * self._hand_deposit_factor(agent, pathogen_id)
            )
            contacts = (
                self._food_hand_contacts(zone_name, agent, fc, epoch) / hours
            )
            deposits[(agent.agent_id, zone_name)] = contacts * transfer

    def _flow_food_zone_edges(
        self,
        zone_name: str,
        pool: float,
        occupants: list[KorkinAgent],
        epoch: int,
        hours: float,
        net_growth: float,
        pathogen_id: str,
        profile: dict[str, Any],
        fc: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        """Populate contamination-flow food coefficients for one zone."""
        if pool <= 0.0 and not occupants:
            return
        result["zones"].append(zone_name)
        result["zone_occupants"][zone_name] = occupants
        result["growth"][zone_name] = net_growth
        result["denominator"][zone_name] = float(max(1, len(occupants)))
        if not occupants:
            result["removal"][zone_name] = 0.0
            return
        fraction = min(
            0.999999,
            self._food_ingestion_per_epoch(fc)
            * self._food_zone_multiplier(zone_name),
        )
        removal = -math.log1p(-fraction) / hours if fraction > 0.0 else 0.0
        result["removal"][zone_name] = removal
        for agent in self._get_susceptible(occupants, pathogen_id):
            result["dose"][(agent.agent_id, zone_name)] = removal
        self._flow_food_zone_deposits(
            zone_name, occupants, epoch, hours, pathogen_id, profile, fc,
            result["deposits"],
        )

    def _flow_food_edges(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> dict[str, Any]:
        """Food-pool deposit, growth, removal, and dose-rate coefficients."""
        fc = (profile or {}).get("food_contamination", {})
        result: dict[str, Any] = {
            "zones": [],
            "zone_occupants": {},
            "deposits": {},
            "growth": {},
            "removal": {},
            "dose": {},
            "denominator": {},
        }
        if not fc.get("enabled", False):
            return result
        food_pools = self.food_pools.get(pathogen_id, {})
        hours = self.clock.hours_per_epoch
        growth_factor, decay_factor = self._food_rate_factors(fc)
        net_growth = math.log(max(growth_factor * decay_factor, 1e-300)) / hours
        for zone_name, pool in food_pools.items():
            self._flow_food_zone_edges(
                zone_name, pool, zone_occupants.get(zone_name, []),
                epoch, hours, net_growth, pathogen_id, profile, fc, result,
            )
        return result

    def _flow_mouth_rates(
        self,
        epoch: int,
        agents_by_id: dict[int, KorkinAgent],
        primary_unit: dict[int, str],
        pathogen_id: str,
    ) -> dict[int, float]:
        """Hand-to-mouth dose rates (fraction of hand per hour)."""
        rates: dict[int, float] = {}
        hours = self.clock.hours_per_epoch
        eligible_ids = {
            a.agent_id
            for a in self._hand_carriage_pickup_targets(
                list(agents_by_id.values()), pathogen_id,
            )
        }
        m_lo, m_hi = MOUTH_CONTACT_FRACTION_RANGE
        h_mu, h_sd = HAND_TO_MOUTH_NORMAL
        for agent_id, agent in agents_by_id.items():
            zone_name = primary_unit.get(agent_id)
            if not zone_name or agent_id not in eligible_ids:
                continue
            if self._surface_unit_blocked(agent, zone_name):
                continue
            rng = self._fomite_rng(agent, zone_name)
            used_fraction = rng.uniform(m_lo, m_hi)
            raw_transfer = float(rng.normal(h_mu, h_sd))
            transfer = min(1.0, max(0.0, raw_transfer))
            contacts = (
                self._fomite_mouth_contacts(agent, epoch, rng) / hours
            )
            rates[agent_id] = contacts * used_fraction * transfer
        return rates

    def _deposit_flow_edges(
        self,
        kind: str,
        pathogen_id: str,
        edges: dict[tuple[int, str], float],
        agents_by_id: dict[int, KorkinAgent],
        hand0: dict[int, float],
        result_hand: dict[int, float],
        hours: float,
        *,
        strip_class_sep: bool,
    ) -> None:
        """Record hand-to-reservoir strain/source deposits from RK4 edges."""
        sep = self._FLOW_CLASS_SEP
        by_target: dict[str, list[tuple[KorkinAgent, float]]] = {}
        for (agent_id, raw_key), rate in edges.items():
            if rate <= 0.0:
                continue
            agent = agents_by_id.get(agent_id)
            if agent is None:
                continue
            hand_mid = 0.5 * (
                hand0.get(agent_id, 0.0) + max(0.0, result_hand.get(agent_id, 0.0))
            )
            mass = hand_mid * rate * hours
            if mass <= 0.0:
                continue
            target = raw_key.split(sep, 1)[0] if strip_class_sep and sep in raw_key else raw_key
            by_target.setdefault(target, []).append((agent, mass))
        for target_name, deposits in by_target.items():
            self._deposit_reservoir_strains(kind, pathogen_id, target_name, deposits)

    def _deposit_flow_reservoir_strains(
        self,
        pathogen_id: str,
        surface_deposit: dict[tuple[int, str], float],
        food_deposits: dict[tuple[int, str], float],
        agents_by_id: dict[int, KorkinAgent],
        hand0: dict[int, float],
        result_hand: dict[int, float],
        hours: float,
    ) -> None:
        """Populate lagged surface and food reservoirs from RK4 hand deposits."""
        self._deposit_flow_edges(
            SURFACE_RESERVOIR, pathogen_id, surface_deposit,
            agents_by_id, hand0, result_hand, hours, strip_class_sep=True,
        )
        self._deposit_flow_edges(
            FOOD_RESERVOIR, pathogen_id, food_deposits,
            agents_by_id, hand0, result_hand, hours, strip_class_sep=False,
        )

    def _flow_primary_pickup_units(
        self,
        surface_pickup: dict[tuple[int, str], float],
        surface0: dict[str, float],
        primary_unit: dict[int, str],
    ) -> dict[int, str]:
        """Select each agent's highest-flux surface pickup unit."""
        sep = self._FLOW_CLASS_SEP
        best: dict[int, tuple[float, str]] = {}
        for (agent_id, raw_key), rate in surface_pickup.items():
            flux = rate * float(surface0.get(raw_key, 0.0))
            unit = raw_key.split(sep, 1)[0] if sep in raw_key else raw_key
            prev = best.get(agent_id)
            if prev is None or flux > prev[0]:
                best[agent_id] = (flux, unit)
        resolved = dict(primary_unit)
        for agent_id, (_flux, unit) in best.items():
            resolved[agent_id] = unit
        return resolved

    def _hand_source_mix(
        self, agent: KorkinAgent, pathogen_id: str,
    ) -> EmissionMix | None:
        """Build an EmissionMix for virus already carried on an agent's hands."""
        source_id = self._biological_source_agent_id(agent, pathogen_id)
        if source_id is None:
            return None
        if self.strain_registry is None:
            return build_emission_mix([
                EmissionContribution(
                    strain_id=UNRESOLVED_STRAIN,
                    source_agent_id=source_id,
                    emitted=1.0,
                    transmissibility=1.0,
                ),
            ])
        contributions = [
            EmissionContribution(
                strain_id=strain_id,
                source_agent_id=source_id,
                emitted=mass,
                transmissibility=self._transmissibility(strain_id),
            )
            for strain_id, mass in self._shed_masses(agent, pathogen_id, 1.0)
        ]
        return build_emission_mix(contributions)

    @staticmethod
    def _accumulate_weighted_mix(
        weighted: dict[tuple[str, int | None], float],
        mix_obj: EmissionMix,
        raw_mass: float,
    ) -> float:
        """Add one transmissibility-weighted EmissionMix into ``weighted``."""
        eff_mass = raw_mass * mix_obj.emission_factor
        if eff_mass <= 0.0:
            return 0.0
        for key, share in mix_obj.shares.items():
            if share > 0.0:
                weighted[key] = weighted.get(key, 0.0) + eff_mass * share
        return eff_mass

    def _blend_flow_mouth_mix(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        unit_name: str | None,
        previous_hand: float,
        net_acquired: float,
    ) -> EmissionMix | None:
        """Blend carried hand provenance with newly picked-up surface composition."""
        hand_mix = (
            self._hand_source_mix(agent, pathogen_id) if previous_hand > 0.0 else None
        )
        surf_mix = (
            self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, unit_name)
            if unit_name
            else None
        )
        if hand_mix is None:
            return surf_mix
        if surf_mix is None or net_acquired <= 0.0:
            return hand_mix
        total_mass = previous_hand + net_acquired
        if total_mass <= 0.0:
            return None
        weighted: dict[tuple[str, int | None], float] = {}
        total_eff = (
            self._accumulate_weighted_mix(weighted, hand_mix, previous_hand)
            + self._accumulate_weighted_mix(weighted, surf_mix, net_acquired)
        )
        if total_eff <= 0.0 or not weighted:
            return None
        return EmissionMix(
            shares={key: val / total_eff for key, val in weighted.items()},
            emission_factor=total_eff / total_mass,
        )

    def _apply_contamination_flow(
        self,
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        result: Any,
        agents_by_id: dict[int, KorkinAgent],
        primary_unit: dict[int, str],
        primary_food_zone: dict[int, str],
        surface0: dict[str, float],
        food0: dict[str, float],
        food_zone_occupants: dict[str, list[KorkinAgent]],
        *,
        pickup_unit: dict[int, str] | None = None,
        surface_clean_end: dict[str, float] | None = None,
    ) -> None:
        """Write integrated masses back and book mouth/food doses."""
        del profile, food_zone_occupants
        active_pickup = pickup_unit if pickup_unit is not None else primary_unit
        book_surface0 = self._flow_booking_surface_totals(pathogen_id, surface0)
        for agent_id, agent in agents_by_id.items():
            previous = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
            resolved = max(0.0, result.hand.get(agent_id, 0.0))
            mouth = max(0.0, result.mouth_dose.get(agent_id, 0.0))
            net_acquired = max(0.0, resolved + mouth - previous)
            self._book_flow_mouth_dose(
                agent, agent_id, pathogen_id, mouth,
                active_pickup.get(agent_id), book_surface0, agent_doses, matrix,
                agent_pathway_doses, ledger,
                previous_hand=previous, net_acquired=net_acquired,
            )
            self._book_flow_food_dose(
                agent_id, pathogen_id, result.food_dose.get(agent_id, 0.0),
                primary_food_zone.get(agent_id),
                food0.get(primary_food_zone.get(agent_id, ""), 0.0),
                agent_doses, matrix, agent_pathway_doses, ledger,
            )
        self._write_flow_surface(
            pathogen_id, result.surface, surface0,
            surface_clean_end=surface_clean_end,
        )
        self._write_flow_food(pathogen_id, result.food, food0)
        self._update_flow_agent_hands(
            pathogen_id, result, agents_by_id, active_pickup,
        )

    def _flow_booking_surface_totals(
        self,
        pathogen_id: str,
        surface0: dict[str, float],
    ) -> dict[str, float]:
        """Resolve per-unit initial surface totals for mouth-dose booking."""
        if self._per_surface is None:
            return surface0
        sep = self._FLOW_CLASS_SEP
        unit_names = {
            key.split(sep, 1)[0] if sep in key else key
            for key in surface0
        }
        return {
            unit: self._per_surface.total(unit, pathogen_id)
            for unit in unit_names
        }

    def _update_flow_agent_hands(
        self,
        pathogen_id: str,
        result: Any,
        agents_by_id: dict[int, KorkinAgent],
        active_pickup: dict[int, str],
    ) -> None:
        """Write resolved hand loads and update hand strain/source provenance."""
        for agent_id, agent in agents_by_id.items():
            previous = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
            resolved = max(0.0, result.hand.get(agent_id, 0.0))
            mouth = max(0.0, result.mouth_dose.get(agent_id, 0.0))
            net_acquired = max(0.0, resolved + mouth - previous)
            agent.hand_load_by_pathogen[pathogen_id] = resolved
            self._record_flow_hand_pickup_source(
                agent, pathogen_id, active_pickup.get(agent_id),
                previous, net_acquired,
            )
            self._record_flow_hand_partition(
                agent, pathogen_id, previous, resolved,
            )
            hand_key = (agent_id, pathogen_id)
            if resolved <= 0.0:
                self._obs_hand_surface_compartments.pop(hand_key, None)
            else:
                pickup_shares = self._obs_flow_pickup_compartments.get(agent_id)
                if not pickup_shares:
                    pickup_shares = self._surface_unit_compartment_shares(
                        pathogen_id, active_pickup.get(agent_id),
                    )
                blended = blend_compartment_shares(
                    self._obs_hand_surface_compartments.get(hand_key),
                    previous,
                    pickup_shares,
                    net_acquired,
                )
                if blended:
                    self._obs_hand_surface_compartments[hand_key] = blended

    def _record_flow_hand_pickup_source(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        unit_name: str | None,
        previous: float,
        net_acquired: float,
    ) -> None:
        if net_acquired <= 0.0 or not unit_name:
            return
        surf_mix = self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, unit_name)
        if surf_mix is not None:
            self._record_hand_strain(
                agent, pathogen_id, surf_mix,
                overwrite_source=net_acquired >= previous,
            )

    def _record_flow_hand_partition(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        previous: float,
        resolved: float,
    ) -> None:
        if resolved >= previous:
            self._hand_partition_add(
                pathogen_id, "source_flow_net", resolved - previous,
            )
            if resolved > 0.0:
                self._hand_prov_note(agent, pathogen_id, "acquired")
            return
        self._hand_partition_add(
            pathogen_id, "sink_flow_net", previous - resolved,
        )

    def _write_flow_surface_per_class(
        self,
        pathogen_id: str,
        final: dict[str, float],
        initial: dict[str, float],
        *,
        surface_clean_end: dict[str, float] | None = None,
    ) -> None:
        """Write per-class RK4 surface endpoints back and roll up unit mirrors."""
        grouped: dict[str, dict[str, tuple[float, float]]] = {}
        clean_grouped: dict[str, dict[str, float]] = {}
        for key, final_mass in final.items():
            unit_name, item_class = key.split(self._FLOW_CLASS_SEP, 1)
            grouped.setdefault(unit_name, {})[item_class] = (
                float(initial.get(key, 0.0)),
                float(final_mass),
            )
            if surface_clean_end is not None and key in surface_clean_end:
                clean_grouped.setdefault(unit_name, {})[item_class] = (
                    float(surface_clean_end[key])
                )
        for unit_name, class_updates in grouped.items():
            previous_total = self._per_surface.total(unit_name, pathogen_id)
            inv = self._per_surface_inventory(
                unit_name, self._fomite_surface_area_pooled(unit_name),
            )
            self._per_surface.apply_flow_update(
                unit_name, pathogen_id, class_updates, inv,
                outbreak_coverage=self._outbreak_cleaning_nominal_coverage(unit_name),
                class_clean_totals=clean_grouped.get(unit_name),
            )
            new_total = self._per_surface.total(unit_name, pathogen_id)
            retention = (
                new_total / previous_total
                if previous_total > 0.0 and new_total < previous_total
                else 1.0
            )
            self._roll_up_per_surface_zone(
                pathogen_id, unit_name, previous_total, retention,
                decay_requires_registry=True,
            )

    def _sync_pooled_clean_split(
        self,
        pathogen_id: str,
        unit_name: str,
        clean_end_mass: float,
    ) -> None:
        pools = self.surface_pools_by_pathogen.setdefault(pathogen_id, {})
        actual_end = max(0.0, float(pools.get(unit_name, 0.0)))
        c_r = self._routine_cleaning_schedule(unit_name)[0]
        c_extra = max(0.0, self._outbreak_cleaning_nominal_coverage(unit_name) - c_r)
        denom = c_r + c_extra
        clean_tot = (
            actual_end
            if denom >= 1.0 - 1e-12
            else min(actual_end, max(0.0, float(clean_end_mass)))
        )
        cleanable = self.surface_pools_cleanable_by_pathogen.setdefault(
            pathogen_id, {},
        )
        ob_extra = self.surface_pools_outbreak_extra_by_pathogen.setdefault(
            pathogen_id, {},
        )
        if c_r >= 1.0 - 1e-12:
            cleanable[unit_name] = actual_end
            ob_extra[unit_name] = 0.0
        elif denom > 0.0:
            c_part = min(clean_tot, clean_tot * (c_r / denom))
            cleanable[unit_name] = c_part
            ob_extra[unit_name] = max(0.0, clean_tot - c_part)
        else:
            cleanable[unit_name] = 0.0
            ob_extra[unit_name] = 0.0

    def _write_flow_surface(
        self,
        pathogen_id: str,
        final: dict[str, float],
        initial: dict[str, float],
        *,
        surface_clean_end: dict[str, float] | None = None,
    ) -> None:
        if self._per_surface is not None:
            self._write_flow_surface_per_class(
                pathogen_id, final, initial,
                surface_clean_end=surface_clean_end,
            )
            return
        for unit_name, final_mass in final.items():
            start = max(0.0, float(initial.get(unit_name, 0.0)))
            end = max(0.0, float(final_mass))
            if end <= start:
                if start <= 0.0:
                    continue
                factor = end / start
                self._scale_surface_mass(pathogen_id, unit_name, factor)
                self._decay_provenance_reservoir(
                    factor,
                    ReservoirComposition.key(
                        SURFACE_RESERVOIR, pathogen_id, unit_name,
                    ),
                )
            else:
                delta = end - start
                self._deposit_surface_mass(pathogen_id, unit_name, delta)
            if surface_clean_end is not None and unit_name in surface_clean_end:
                self._sync_pooled_clean_split(
                    pathogen_id, unit_name, surface_clean_end[unit_name],
                )

    def _write_flow_food(
        self,
        pathogen_id: str,
        final: dict[str, float],
        initial: dict[str, float],
    ) -> None:
        food_zones = self.food_pools.setdefault(pathogen_id, {})
        for zone_name, final_mass in final.items():
            start = max(0.0, float(initial.get(zone_name, 0.0)))
            end = max(0.0, float(final_mass))
            food_zones[zone_name] = end
            if start > 0.0 and end < start:
                self._decay_provenance_reservoir(
                    end / start,
                    ReservoirComposition.key(FOOD_RESERVOIR, pathogen_id, zone_name),
                )

    def _book_flow_mouth_dose(
        self,
        agent: KorkinAgent,
        agent_id: int,
        pathogen_id: str,
        dose: float,
        unit_name: str | None,
        surface0: dict[str, float],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
        *,
        previous_hand: float = 0.0,
        net_acquired: float = 0.0,
    ) -> None:
        if dose <= 0.0:
            return
        if agent not in self._get_susceptible([agent], pathogen_id):
            return
        mix = self._blend_flow_mouth_mix(
            agent, pathogen_id, unit_name, previous_hand, net_acquired,
        )
        source_attribution = attribution(ledger, mix)
        credited = self._accumulate(
            agent_id, "fomite", dose, agent_doses, agent_pathway_doses,
            source_attribution,
        )
        pickup_shares = self._obs_flow_pickup_compartments.get(agent_id)
        if not pickup_shares:
            pickup_shares = self._surface_unit_compartment_shares(pathogen_id, unit_name)
        blended_shares = blend_compartment_shares(
            self._obs_hand_surface_compartments.get((agent_id, pathogen_id)),
            previous_hand,
            pickup_shares,
            net_acquired,
        )
        self._obs_credit_fomite_compartment_dose(
            agent_id, pathogen_id, credited, blended_shares,
        )
        source_weights = self._mix_source_weights(mix, agent_id)
        record: dict[str, Any] = {
            "target_id": agent_id,
            "zone": self.compartment_parent(unit_name) if unit_name else "",
            "unit": unit_name or "",
            "pathogen_id": pathogen_id,
            "surface_mass": float(
                surface0.get(unit_name or "", 0.0)
            ),
            "dose": float(credited),
            "is_trailing": False,
            "prev_shedder_ids": sorted(source_weights),
        }
        if source_weights:
            record["source_weights"] = source_weights
        matrix.fomite_trailing_exposures.append(record)

    def _book_flow_food_dose(
        self,
        agent_id: int,
        pathogen_id: str,
        dose: float,
        zone_name: str | None,
        food_pool_mass: float,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        ledger: StrainDoseLedger | None,
    ) -> None:
        if dose <= 0.0 or zone_name is None:
            return
        pool_before = float(food_pool_mass)
        food_mix = self._reservoir_mix(FOOD_RESERVOIR, pathogen_id, zone_name)
        food_attribution = attribution(ledger, food_mix)
        credited = self._accumulate(
            agent_id, "food", dose, agent_doses, agent_pathway_doses,
            food_attribution,
        )
        source_weights = self._mix_source_weights(food_mix, agent_id)
        record: dict[str, Any] = {
            "target_id": agent_id,
            "zone": zone_name,
            "pathogen_id": pathogen_id,
            "food_pool_mass": float(pool_before),
            "food_zone_multiplier": self._food_zone_multiplier(zone_name),
            "dose": float(credited),
        }
        if source_weights:
            record["source_weights"] = source_weights
        matrix.food_contamination_exposures.append(record)

    def _get_hand_depositors(
        self,
        agents: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None = None,
    ) -> list[tuple[KorkinAgent, float]]:
        """Shedders plus non-shedding whole-copy hand carriers (ADV-038)."""
        shedders = self._get_shedders(agents, pathogen_id, profile)
        return shedders + self._loaded_carriers(
            agents, shedders, pathogen_id,
        )

    def _loaded_carriers(
        self,
        agents: list[KorkinAgent],
        shedders: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
    ) -> list[tuple[KorkinAgent, float]]:
        """Non-shedder occupants whose hand load passes the pickup gate."""
        shedder_ids = {agent.agent_id for agent, _ in shedders}
        return [
            (agent, 0.0)
            for agent in agents
            if agent.agent_id not in shedder_ids
            and pickup_gate_open(
                agent.hand_load_by_pathogen.get(pathogen_id, 0.0),
            )
        ]

    def _get_hand_donors(
        self,
        occupants: list[KorkinAgent],
        shedders: list[tuple[KorkinAgent, float]],
        pathogen_id: str,
    ) -> list[tuple[KorkinAgent, float]]:
        """Direct-contact donor pool: shedders plus gated loaded carriers.

        Non-shedder occupants whose hand load passes ``pickup_gate_open`` join
        the sampling pool as ``(agent, 0.0)`` -- the transfer debit in
        ``_hand_contact_transfers`` reads the donor's hand load and never the
        shedding value (ADV-038).
        """
        return shedders + self._loaded_carriers(
            occupants, shedders, pathogen_id,
        )

    def _hand_carrier_activity_add(
        self,
        pathogen_id: str,
        key: str,
        agent: KorkinAgent,
        amount: float,
    ) -> None:
        """Witness a non-shedder moving retained mass (CARRIER-DISTRIBUTE)."""
        bucket = self.hand_carrier_activity.setdefault(
            pathogen_id,
            {
                "deposit_calls": 0,
                "deposit_gec": 0.0,
                "deposit_hosts": set(),
                "donate_calls": 0,
                "donate_gec": 0.0,
                "donate_hosts": set(),
            },
        )
        bucket[f"{key}_calls"] += 1
        bucket[f"{key}_gec"] += float(amount)
        bucket[f"{key}_hosts"].add(agent.agent_id)

    def _fomite_hand_deposits(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float] | None = None,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """Hand maintenance, emesis, and hand-to-surface deposit per unit."""
        for zone_name, occupants in zone_occupants.items():
            self._fomite_hand_maintenance_zone(
                zone_name, occupants, pathogen_id, profile, epoch,
                agent_doses, agent_pathway_doses,
            )
            self._fomite_surface_deposits(
                zone_name, occupants, epoch, pathogen_id, profile,
            )

    def _fomite_hand_maintenance_zone(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        epoch: int,
        agent_doses: dict[int, float] | None = None,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
    ) -> None:
        """Hand maintenance and emesis for one mixing unit."""
        for agent in occupants:
            self._replenish_hand(agent, pathogen_id, profile, zone_name)
            self._deposit_emesis(
                agent, pathogen_id, zone_name, epoch, profile or {},
                agent_doses, agent_pathway_doses,
            )

    def _fomite_surface_deposits(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """Hand-to-surface deposit and reservoir attribution for one unit."""
        deponents = self._get_hand_depositors(occupants, pathogen_id, profile)
        deposits = self._shedder_surface_deposits(
            zone_name, deponents, epoch, pathogen_id, profile,
        )
        self._deposit_reservoir_strains(
            SURFACE_RESERVOIR, pathogen_id, zone_name, deposits,
        )
        deposited_mass = sum(mass for _, mass in deposits)
        if self.strain_registry is not None and deposited_mass > 0.0:
            key = ReservoirComposition.key(
                SURFACE_RESERVOIR, pathogen_id, zone_name,
            )
            self._surface_last_deposition_epoch[key] = int(
                self._book_epoch if self._book_epoch is not None else epoch
            )

    def _shedder_surface_deposits(
        self,
        zone_name: str,
        shedders: list[tuple[KorkinAgent, float]],
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
    ) -> list[tuple[KorkinAgent, float]]:
        """Each shedder touches the unit's surfaces and loses the deposit."""
        deposits: list[tuple[KorkinAgent, float]] = []
        for agent, _sv in shedders:
            if self._fomite_unit_blocked(agent, zone_name, epoch):
                continue
            rng = self._fomite_rng(agent, zone_name)
            hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
            used_fraction = rng.uniform(*SURFACE_CONTACT_FRACTION_RANGE)
            transfer_efficiency = min(
                1.0,
                max(0.0, float(rng.lognormal(*HAND_TO_SURFACE_LOGNORMAL))),
            ) * self._hand_to_surface_drying(
                profile,
            ) * self._hand_deposit_factor(agent, pathogen_id)
            contacts = (
                self._fomite_surface_contacts(zone_name, agent, epoch)
                * self._fomite_unit_presence(agent, zone_name, epoch)
            )
            requested = contacts * used_fraction * transfer_efficiency * hand
            deposit = min(hand, max(0.0, requested))
            agent.hand_load_by_pathogen[pathogen_id] = hand - deposit
            self._hand_partition_add(
                pathogen_id, "sink_redeposited", deposit,
            )
            deposits.append((agent, deposit))
            if _sv <= 0.0 and deposit > 0.0:
                self._hand_prov_note(agent, pathogen_id, "deposited_carrier")
                self._hand_carrier_activity_add(
                    pathogen_id, "deposit", agent, deposit,
                )
            self._deposit_surface_mass(
                pathogen_id, zone_name, deposit,
                placement=(rng, contacts),
            )
            self._credit_own_environment_pool(
                agent, pathogen_id, zone_name, deposit,
            )
        return deposits

    def _hand_carriage_pickup_targets(
        self,
        occupants: list[KorkinAgent],
        pathogen_id: str,
    ) -> list[KorkinAgent]:
        """Occupants whose hands can carry mass picked up from a surface.

        Infection-state susceptibility gates dose accounting, not the
        physical surface->hand transfer. Sole-active hygiene_cycle uses
        every occupant; the pre-repair challengeable-only spelling was
        retired in PR-06 and fails closed.
        """
        del pathogen_id
        return occupants

    def _fomite_zone_pickup(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        epoch: int,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Pick up from one unit's pool: per-surface or pooled requests."""
        path_pools = self.surface_pools_by_pathogen.get(pathogen_id)
        if path_pools is None:
            surface_mass = self.surface_pools.get(zone_name, 0.0)
        else:
            surface_mass = path_pools.get(zone_name, 0.0)
        # NORO-GATE-FLOOR-01: sub-copy pools consume no pickup RNG.
        if not pickup_gate_open(surface_mass):
            return

        # NORO-HAND-RECONTACT-01: surface->hand transfer is a physical
        # contact act, so the default hygiene_cycle requester set is every
        # occupant. Dose bookkeeping stays challengeable-only inside
        # _record_fomite_pickup.
        targets = self._hand_carriage_pickup_targets(occupants, pathogen_id)
        if not targets:
            return

        # Identify trailing: agent was NOT in this zone last epoch
        # but a shedder WAS here last epoch
        prev_shedders = self._prev_zone_shedders.get(zone_name, [])
        prev_occupant_ids = self._prev_zone_occupants.get(zone_name, set())
        surface_attribution = attribution(
            ledger,
            self._reservoir_mix(SURFACE_RESERVOIR, pathogen_id, zone_name),
        )

        if isinstance(self._per_surface, ItemInstanceFomiteState):
            self._fomite_pickup_by_instance(
                zone_name, targets, surface_mass, epoch,
                prev_occupant_ids, prev_shedders,
                agent_doses, matrix, agent_pathway_doses, pathogen_id,
                surface_attribution,
            )
            return
        if self._per_surface is not None:
            self._fomite_pickup_by_class(
                zone_name, targets, surface_mass, epoch,
                prev_occupant_ids, prev_shedders,
                agent_doses, matrix, agent_pathway_doses, pathogen_id,
                surface_attribution,
            )
            return

        requests = [
            (
                target,
                self._fomite_pickup_request(
                    target, zone_name, surface_mass, epoch,
                ),
            )
            for target in targets
        ]
        delivered_total = self._deliver_fomite_requests(
            requests, zone_name, surface_mass, epoch,
            prev_occupant_ids, prev_shedders,
            agent_doses, matrix, agent_pathway_doses, pathogen_id,
            surface_attribution,
        )
        self._consume_surface_mass(
            pathogen_id, zone_name, delivered_total, surface_mass,
        )

    def _fomite_hygiene(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """End-of-epoch hand hygiene for every occupant of every unit."""
        for occupants in zone_occupants.values():
            for agent in occupants:
                self._apply_hand_hygiene(agent, pathogen_id, profile)

    def _defer_ordered_hand_hygiene(self, profile: dict | None) -> bool:
        """Food deposits must see post-pickup, pre-hygiene hands in ordered mode."""
        return bool(
            (profile or {}).get("food_contamination", {}).get("enabled", False),
        )

    def _flush_ordered_hand_hygiene(
        self,
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """Run fomite hygiene deferred until after food deposits."""
        occupants = self._ordered_hygiene_occupants.pop(pathogen_id, None)
        if occupants is not None:
            self._fomite_hygiene(occupants, pathogen_id, profile)

    def zone_item_class_state(
        self,
        zone_name: str,
        pathogen_id: str,
    ) -> dict[str, dict[str, float]]:
        """Read-only per-item-class surface state for a unit.

        Empty under the pooled representation; otherwise each class reports
        its mass, enumerated area, item count, areal density and touch
        share, for the readout tool and tests.
        """
        if self._per_surface is None:
            return {}
        inv = self._per_surface.inventory(zone_name)
        if inv is None:
            return {}
        density = self._per_surface.class_density_per_m2(
            zone_name, pathogen_id,
        )
        masses = self._per_surface.class_masses(zone_name, pathogen_id)
        state: dict[str, dict[str, float]] = {}
        for item_class, count in inv.counts.items():
            state[item_class] = {
                "mass": masses.get(item_class, 0.0),
                "area_m2": count * inv.area_each_m2[item_class],
                "count": count,
                "density_per_m2": density.get(item_class, 0.0),
                "touch_share": inv.touch_share[item_class],
            }
        return state

    # ── Pathway 5: Food Contamination ────────────────────────────────

    def _pathway_contamination_substeps(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Repeat the hand-mediated contamination cycle ``M`` times per epoch.

        Pooled fomite, dwell-weighted sanitary visits, emesis-patch pickup,
        and food-pool hand contacts are substepped. The sanitary visit
        schedule is drawn once per epoch; emesis deposition, isolated-quarter
        deposits, aerosol routes, common-source events, and the epoch-boundary
        infection challenge stay outside the loop.
        """
        substeps = self.intra_epoch_substeps
        sanitary_enabled = self.sanitary_visit_mode != "none"
        if sanitary_enabled:
            self._draw_sanitary_visits(epoch, zone_occupants)
        zone_units = self._cabin_compartments(zone_occupants)
        pickup_units = dict(zone_occupants)
        pickup_units.update(zone_units)
        self._contamination_epoch_once(
            epoch, zone_units, pathogen_id, profile,
            agent_doses, agent_pathway_doses,
        )
        fc = (profile or {}).get("food_contamination", {})
        food_zones = self.food_pools.get(pathogen_id, {})
        food_enabled = bool(fc.get("enabled", False)) and bool(food_zones)
        previous_clock = self.clock
        previous_book_epoch = self._book_epoch
        previous_sanitary_epoch_hours = self._sanitary_epoch_hours
        self.clock = SimClock(
            epoch_duration_hours=previous_clock.hours_per_epoch / substeps,
            mode=HOURS,
        )
        self._sanitary_epoch_hours = (
            previous_clock.hours_per_epoch if sanitary_enabled else None
        )
        self._book_epoch = epoch
        try:
            growth_factor = decay_factor = 1.0
            if food_enabled:
                growth_factor, decay_factor = self._food_rate_factors(fc)
            for index in range(substeps):
                sub_epoch = epoch * substeps + index
                self._contamination_surface_substep(
                    epoch, sub_epoch, zone_units, pickup_units, agent_doses,
                    matrix, agent_pathway_doses, pathogen_id, ledger,
                )
                if food_enabled:
                    self._contamination_food_substep(
                        sub_epoch, zone_occupants, food_zones, fc,
                        growth_factor, decay_factor, agent_doses, matrix,
                        agent_pathway_doses, pathogen_id, ledger,
                    )
                self._fomite_hygiene(zone_units, pathogen_id, profile)
        finally:
            self.clock = previous_clock
            self._book_epoch = previous_book_epoch
            self._sanitary_epoch_hours = previous_sanitary_epoch_hours
        self._hand_residual_mouth_sweep(
            epoch, zone_units, agent_doses, agent_pathway_doses, pathogen_id,
        )

    def _contamination_epoch_once(
        self,
        epoch: int,
        zone_units: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict[str, Any],
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
    ) -> None:
        """Epoch-once emesis bookkeeping for the substep contamination loop."""
        self._isolated_quarters_deposits(
            epoch, pathogen_id, profile, agent_doses, agent_pathway_doses,
        )
        for zone_name, occupants in zone_units.items():
            for agent in occupants:
                self._deposit_emesis(
                    agent, pathogen_id, zone_name, epoch, profile or {},
                    agent_doses, agent_pathway_doses,
                )

    def _contamination_surface_substep(
        self,
        epoch: int,
        sub_epoch: int,
        zone_units: dict[str, list[KorkinAgent]],
        pickup_units: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """One substep of hand maintenance, sanitary, patch, deposit, pickup."""
        profile = self.pathogen_profiles.get(pathogen_id, {})
        for zone_name, occupants in zone_units.items():
            for agent in occupants:
                self._replenish_hand(agent, pathogen_id, profile, zone_name)
        if self.sanitary_visit_mode != "none":
            self._contamination_sanitary_substep(
                epoch, sub_epoch, pickup_units, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, profile, ledger,
            )
        self._emesis_patch_pickup(
            sub_epoch, pickup_units, pathogen_id, agent_doses, matrix,
            agent_pathway_doses, ledger,
        )
        for zone_name, occupants in zone_units.items():
            self._fomite_surface_deposits(
                zone_name, occupants, sub_epoch, pathogen_id, profile,
            )
        for zone_name, occupants in pickup_units.items():
            self._fomite_zone_pickup(
                zone_name, occupants, sub_epoch, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, ledger,
            )

    def _contamination_sanitary_substep(
        self,
        epoch: int,
        sub_epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None,
    ) -> None:
        """One substep of dwell-weighted sanitary visit deposit/pickup."""
        agents = {
            a.agent_id: a for occ in zone_occupants.values() for a in occ
        }
        records = self._sanitary_visit_records(epoch, zone_occupants, pathogen_id)
        if not records:
            return
        self._sanitary_fomite_exposure_records(
            records, agents, sub_epoch, agent_doses, matrix,
            agent_pathway_doses, pathogen_id, profile, ledger,
        )

    def _contamination_food_substep(
        self,
        sub_epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        food_zones: dict[str, float],
        fc: dict[str, Any],
        growth_factor: float,
        decay_factor: float,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """One substep of food-pool hand deposits, growth, and ingestion."""
        profile = self.pathogen_profiles.get(pathogen_id, {})
        for zone_name in food_zones:
            occupants = zone_occupants.get(zone_name, [])
            deposits = self._food_deposits(
                zone_name, occupants, pathogen_id, profile, fc, sub_epoch,
            )
            self._deposit_reservoir_strains(
                FOOD_RESERVOIR, pathogen_id, zone_name, deposits,
            )
            self._add_food_deposits(food_zones, zone_name, deposits)
            self._grow_food_pool(
                food_zones, zone_name, growth_factor, decay_factor, pathogen_id,
            )
            if food_zones[zone_name] <= 0 or not occupants:
                continue
            self._food_ingestion(
                zone_name, occupants, food_zones, fc, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, ledger,
            )

    def _pathway_food_contamination(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Food contamination in Dining-type zones.

        Contamination enters through hands, one contact at a time: a shedder
        present in a food zone touches communal food, transfers a measured
        fraction of what is on the hand, and loses it off the hand. Susceptible
        agents eating in the zone receive an ingestion dose from the standing
        pool, which grows and decays between epochs.
        """
        fc = (profile or {}).get("food_contamination", {})
        if not fc.get("enabled", False):
            self._flush_ordered_hand_hygiene(pathogen_id, profile)
            return

        food_zones = self.food_pools.get(pathogen_id, {})
        if not food_zones:
            self._flush_ordered_hand_hygiene(pathogen_id, profile)
            return

        growth_factor, decay_factor = self._food_rate_factors(fc)
        # The fomite pathway owns hand relaxation and hygiene for every
        # occupant of every zone, and runs before this one, so this route
        # deposits from post-hygiene hands. It runs under the same
        # ``person_to_person`` switch; when that is off, this route still needs
        # a hand to deposit from, so it maintains the hands it uses itself.
        owns_hands = not (profile or {}).get(
            "environmental_contamination", {},
        ).get("person_to_person", True)

        for zone_name in food_zones:
            occupants = zone_occupants.get(zone_name, [])
            if owns_hands:
                self._replenish_food_zone_hands(
                    occupants, zone_name, pathogen_id, profile,
                )

            deposits = self._food_deposits(
                zone_name, occupants, pathogen_id, profile, fc, epoch,
            )
            self._deposit_reservoir_strains(
                FOOD_RESERVOIR, pathogen_id, zone_name, deposits,
            )
            self._add_food_deposits(food_zones, zone_name, deposits)

            # Net growth (reproduction minus decay), applied to the pool and to
            # its composition together so the two stay proportional
            self._grow_food_pool(
                food_zones, zone_name, growth_factor, decay_factor, pathogen_id,
            )

            if food_zones[zone_name] <= 0:
                continue

            if not occupants:
                continue

            self._food_ingestion(
                zone_name, occupants, food_zones, fc, agent_doses, matrix,
                agent_pathway_doses, pathogen_id, ledger,
            )

        if owns_hands:
            self._food_zone_hygiene(
                food_zones, zone_occupants, pathogen_id, profile,
            )
        self._flush_ordered_hand_hygiene(pathogen_id, profile)

    def _replenish_food_zone_hands(
        self,
        occupants: list[KorkinAgent],
        zone_name: str,
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """Maintain the hands this route deposits from."""
        for agent in occupants:
            self._replenish_hand(agent, pathogen_id, profile, zone_name)

    def _add_food_deposits(
        self,
        food_zones: dict[str, float],
        zone_name: str,
        deposits: list[tuple[KorkinAgent, float]],
    ) -> None:
        """Add this epoch's hand contacts to the zone's food pool."""
        for _agent, deposit in deposits:
            food_zones[zone_name] += deposit

    def _grow_food_pool(
        self,
        food_zones: dict[str, float],
        zone_name: str,
        growth_factor: float,
        decay_factor: float,
        pathogen_id: str,
    ) -> None:
        """Apply net growth/decay to a food pool and its composition."""
        pool = food_zones[zone_name]
        if pool > 0:
            pool *= growth_factor * decay_factor
            food_zones[zone_name] = max(pool, 0.0)
            self._decay_provenance_reservoir(
                growth_factor * decay_factor,
                ReservoirComposition.key(
                    FOOD_RESERVOIR, pathogen_id, zone_name,
                ),
            )

    def _food_zone_hygiene(
        self,
        food_zones: dict[str, float],
        zone_occupants: dict[str, list[KorkinAgent]],
        pathogen_id: str,
        profile: dict | None,
    ) -> None:
        """End-of-epoch hand hygiene for food-zone occupants this route owns."""
        for zone_name in food_zones:
            for agent in zone_occupants.get(zone_name, []):
                self._apply_hand_hygiene(agent, pathogen_id, profile)

    def _food_ingestion(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        food_zones: dict[str, float],
        fc: dict[str, Any],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Eat one zone's standing food pool down, and dose whoever it can.

        Every diner present takes an equal share of the pool off it, because a
        share eaten by an immune or already-infected diner is eaten, not left
        on the buffet for the next epoch; only a susceptible diner's share
        becomes a dose. Removing only the susceptible shares made a zone's
        pool -- and so every remaining susceptible's dose -- rise with the
        immune fraction, on top of the rise deposition already gives it.
        """
        susceptible = self._get_susceptible(occupants, pathogen_id)
        zone_mult = self._food_zone_multiplier(zone_name)
        food_mix = self._reservoir_mix(FOOD_RESERVOIR, pathogen_id, zone_name)
        food_attribution = attribution(ledger, food_mix)
        n_occupants = len(occupants)
        pool_before = food_zones[zone_name]
        per_head = (
            pool_before
            / n_occupants
            * self._food_ingestion_per_epoch(fc)
            * zone_mult
        )
        eaten_each = per_head * self._delivery_scale(
            per_head * n_occupants, pool_before,
        )
        for target in susceptible:
            dose = self._accumulate(
                target.agent_id, "food", eaten_each,
                agent_doses, agent_pathway_doses, food_attribution,
            )
            source_weights = self._mix_source_weights(food_mix, target.agent_id)
            record: dict[str, Any] = {
                "target_id": target.agent_id,
                "zone": zone_name,
                "pathogen_id": pathogen_id,
                "food_pool_mass": float(pool_before),
                "food_zone_multiplier": zone_mult,
                "dose": float(dose),
            }
            if source_weights:
                record["source_weights"] = source_weights
            matrix.food_contamination_exposures.append(record)
        remaining = max(0.0, pool_before - eaten_each * n_occupants)
        food_zones[zone_name] = remaining
        if pool_before > 0.0 and remaining < pool_before:
            self._decay_provenance_reservoir(
                remaining / pool_before,
                ReservoirComposition.key(
                    FOOD_RESERVOIR, pathogen_id, zone_name,
                ),
            )

    def _food_deposits(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        food_cfg: dict[str, Any],
        epoch: int,
    ) -> list[tuple[KorkinAgent, float]]:
        """Hand-borne deposits into one zone's food pool, depleting the hands.

        Composed the way the fomite deposit is — contacts x per-contact
        transfer x what is on the hand — rather than as a share of the
        depositor's whole emission, which no assay measures and which let a
        hygiene lever pass straight through this route (FOOD-ARCH-01).
        """
        deposits: list[tuple[KorkinAgent, float]] = []
        for agent, _sv in self._get_hand_depositors(
            occupants, pathogen_id, profile,
        ):
            if self._cabin_confinement_active(agent) or self._is_duty_excluded(agent):
                continue
            hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
            if hand <= 0.0:
                continue
            transfer = self.rng.uniform(
                *HAND_TO_FOOD_TRANSFER_FRACTION_RANGE,
            ) * self._hand_deposit_factor(agent, pathogen_id)
            requested = (
                self._food_hand_contacts(zone_name, agent, food_cfg, epoch)
                * transfer
                * hand
            )
            deposit = min(hand, max(0.0, requested))
            if deposit <= 0.0:
                continue
            agent.hand_load_by_pathogen[pathogen_id] = hand - deposit
            self._hand_partition_add(
                pathogen_id, "sink_redeposited", deposit,
            )
            if _sv <= 0.0:
                self._hand_prov_note(agent, pathogen_id, "deposited_carrier")
                self._hand_carrier_activity_add(
                    pathogen_id, "deposit", agent, deposit,
                )
            deposits.append((agent, deposit))
        return deposits

    def _food_hand_contacts(
        self,
        zone_name: str,
        agent: KorkinAgent,
        food_cfg: dict[str, Any],
        epoch: int,
    ) -> float:
        """Bare-hand food contacts this agent makes in this zone this epoch.

        A count per day of presence, so it divides across the day's epochs. A
        food employee on shift in its own service zone is the food-handler
        channel and takes the handler multiplier; a crew member eating in a
        dining zone is a diner and does not.
        """
        per_day = float(food_cfg.get(
            "hand_food_contacts_per_day", FOOD_HAND_CONTACTS_PER_DAY,
        ))
        if self._on_service_duty(agent, zone_name, epoch):
            per_day *= float(food_cfg.get(
                "food_handler_contact_multiplier",
                FOOD_HANDLER_CONTACT_MULTIPLIER,
            ))
        return self.clock.amount_per_epoch(max(per_day, 0.0))

    def _food_ingestion_per_epoch(self, food_cfg: dict[str, Any]) -> float:
        """Share of the standing pool eaten per agent per epoch.

        A removal from a stock, so it compounds within the day. Overridable
        per profile because it is food-service turnover rather than virology
        and has to be swept (tranche 29 §3).
        """
        configured = food_cfg.get("ingestion_fraction_per_day")
        if configured is None:
            return self.clock.decay_per_epoch(FOOD_INGESTION_FRACTION_PER_DAY)
        return self.clock.decay_per_epoch(max(float(configured), 0.0))

    def _food_rate_factors(self, food_cfg: dict[str, Any]) -> tuple[float, float]:
        growth = food_cfg.get(
            "growth_rate_per_day",
            food_cfg.get("growth_rate_per_epoch", 0.0),
        )
        decay = food_cfg.get(
            "decay_rate_per_day",
            food_cfg.get("decay_rate_per_epoch", 0.1),
        )
        growth_factor = self.clock.growth_factor_per_epoch(1.0 + float(growth))
        decay_factor = 1.0 - self.clock.decay_per_epoch(float(decay))
        return growth_factor, decay_factor

    # ── Pathway 5b: Common-source foodborne events ───────────────────
    # FOOD-COMMON-SOURCE-01: one contaminated pan at one Dining zone in
    # one meal window. The event is the missing cohort-exposure draw —
    # how many hosts ate the same pan at the same service — which no
    # per-host draw or standing pool can express. Per-pathogen
    # ``common_source_events`` arms it; ``transmission.common_source.mode``
    # gates it. The window/cohort/witness scaffolding is generic so the
    # declared non-goal sibling (shared-air mass-gathering events) can
    # attach later without reshaping it.

    def _pathway_common_source(
        self,
        epoch: int,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Run the common-source event logic for one pathogen epoch."""
        cs = (profile or {}).get("common_source_events", {})
        if not cs.get("enabled", False) or self._cs_rng is None:
            return
        if self._cs_lot_mode == "independent":
            self._cs_plan_lots()
        else:
            self._cs_plan_objects()
        self._cs_expire_windows(epoch, pathogen_id)
        day = self.clock.day_index(epoch)
        if not self.diagnostic_ablations.non_operating_disable_secondary_transmission and (
            self._cs_handler_mode == "object"
            or self._cs_diner_mode == "object"
        ):
            self._cs_update_agent_spans(
                epoch, pathogen_id, profile, matrix,
            )
        members_by_zone = self._cs_zone_members(epoch)
        for zone_name in self._cs_dining_zones:
            members = members_by_zone.get(zone_name, [])
            occupants = zone_occupants.get(zone_name, [])
            for token in self._cs_window_tokens(members, epoch):
                self._cs_window_step(
                    epoch, day, zone_name, token, members, occupants,
                    pathogen_id, profile, agent_doses,
                    agent_pathway_doses, matrix, ledger,
                )

    def _cs_window_step(
        self,
        epoch: int,
        day: int,
        zone_name: str,
        token: str,
        members: list[KorkinAgent],
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        matrix: ContactTracingMatrix,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Advance one (zone, meal token, day) window this epoch.

        Order inside a window: every live contamination object bound
        to this zone serves once (lot objects demand-gated, handler/
        diner objects emitting their one pan when the source agent
        works or passes the window), then the ``"independent"``-armed
        v1 arms draw — a scheduled lot, then handler, then diner — at
        most one first-fired v1 event per window, then every pending
        pan credits its takers on presence. The v1 "first fired source
        wins" exclusivity never extended to objects: several pans may
        land in one (zone, window) under object semantics.
        """
        key = (pathogen_id, zone_name, token, day)
        state = self._cs_windows.get(key)
        if state is None:
            state = self._cs_open_window(key, epoch, day, members)
            self._cs_windows[key] = state
        self._cs_objects_serve_window(
            state, epoch, day, zone_name, token,
            members, occupants, pathogen_id, profile, matrix,
        )
        if state.get("event") is None:
            source = self._cs_draw_source(
                key, state, epoch, zone_name, token,
                occupants, pathogen_id, profile,
            )
            if source is not None:
                self._cs_fire(
                    source, state, epoch, zone_name, token,
                    members, pathogen_id, profile, matrix,
                )
        self._cs_credit_pending(
            state, occupants, agent_doses,
            agent_pathway_doses, matrix, pathogen_id, ledger,
        )

    def _cs_plan_lots(self) -> None:
        """Draw this voyage's lot plan once the roster exists.

        Runs at the first armed epoch — agents are registered by then, so
        the meal windows each Dining zone actually serves are enumerable
        and the two-stage draw (uniform Dining zone with a served window,
        then uniform (meal token, day) inside the embarkation span) never
        schedules a pan where no meal is ever served.
        """
        if self._cs_lot_plan_done:
            return
        self._cs_lot_plan_done = True
        served = self._cs_served_windows()
        lot_factor = (
            self._cs_posture if self._cs_lot_posture_coupling else 1.0
        )
        for pid, rates in self._cs_rates.items():
            if self._cs_rng.random() >= rates[
                "lot_event_probability"
            ] * lot_factor:
                continue
            days = int(round(self._cs_draw(
                "embarkation_lot_window_days", pid,
            )))
            windows = [
                w for w in served
                if w[0] in self._cs_dining_zones and w[2] < days
            ]
            if not windows:
                continue
            pick = self._cs_rng.integers(len(windows))
            zone, token, day = windows[int(pick)]
            self._cs_lot_plan[pid] = (zone, token, day)

    def _cs_plan_objects(self) -> None:
        """Draw this voyage's provisioned-lot objects once the roster
        exists — the ``lot_mode: "object"`` counterpart of
        ``_cs_plan_lots``, run at the same scheduling point (the first
        armed epoch, when every served window is enumerable).

        One Bernoulli on ``lot_object_probability`` gates the voyage —
        decoupled from ``food_safety_posture`` unless
        ``lot_posture_coupling`` is on, since the lot boards contaminated
        upstream of galley practice. Conditional on >=1, the count
        K = 1 + extra with each extra object an independent Bernoulli on
        ``extra_lot_probability`` — the geometric tail the design asks
        for: one object rare, several very very rare.
        """
        if self._cs_lot_plan_done:
            return
        self._cs_lot_plan_done = True
        cells = self._cs_served_windows()
        zones = [
            zone for zone in self._cs_dining_zones
            if any(cell[0] == zone for cell in cells)
        ]
        if not zones:
            return
        self._cs_plan_provisioned_source_objects(zones, cells)

    def _cs_station_census(
        self,
        zones: list[str],
    ) -> list[tuple[str, str]]:
        """The PROVISIONED-SOURCE-01 station census (contract §1.2/§2).

        Served Dining venues in ``_cs_dining_zones`` order x
        ``COMMON_SOURCE_LOT_ITEM_LINES`` in declaration order — the
        canonical order the per-station Bernoulli uniforms are
        consumed in, so shared seeds put the same uniform on the same
        station and contaminated-station sets nest across q rungs.
        """
        return [
            (zone, item)
            for zone in zones
            for item in COMMON_SOURCE_LOT_ITEM_LINES
        ]

    def _cs_plan_provisioned_source_objects(
        self,
        zones: list[str],
        cells: list[tuple[str, str, int]],
    ) -> None:
        """Route PROVISIONED-SOURCE-01 census objects by lot layer."""
        if (
            self._cs_ss_active
            and self._cs_ps_lot_layer_mode in {
                "single_line_receipt",
                "declared_receipts",
            }
        ):
            raise ValueError(
                "SUPPLY-STRUCTURE-01 v1 arms are defined on the station "
                "census; receipt-layer composition is not implemented",
            )
        if self._cs_ps_lot_layer_mode in {
            "single_line_receipt",
            "declared_receipts",
        }:
            self._cs_plan_receipt_objects(zones, cells)
        else:
            self._cs_plan_provisioned_objects(zones, cells)

    def _cs_provisioned_contaminated_stations(
        self,
        stations: list[tuple[str, str]],
        q: float,
        cluster_order: list[tuple[str, ...]],
        clusters: dict[tuple[str, ...], list[tuple[str, str]]],
    ) -> list[tuple[str, str]]:
        if cluster_order:
            contaminated_set = set()
            for key in cluster_order:
                if self._cs_rng.random() < q:
                    contaminated_set.update(clusters[key])
            return [
                station for station in stations
                if station in contaminated_set
            ]
        return [
            station for station in stations
            if self._cs_rng.random() < q
        ]

    def _cs_place_provisioned_stations(
        self,
        contaminated: list[tuple[str, str]],
        pin: list[str] | None,
    ) -> list[tuple[str, str]]:
        placed = (
            self._cs_place_pinned_stations(contaminated)
            if pin else contaminated
        )
        if self._cs_ss_active:
            placed = [
                station for station in placed
                if self._cs_supply_structure_menu_allows(*station)
            ]
        return placed

    def _cs_provisioned_source_witness(
        self,
        q: float,
        stations: list[tuple[str, str]],
        contaminated: list[tuple[str, str]],
        bound: list[dict[str, Any]],
        pin: list[str] | None,
    ) -> dict[str, Any]:
        witness = {
            "source_id": self._cs_ps_source_id,
            "q_source_drawn": q,
            "n_stations": len(stations),
            "n_contaminated": len(contaminated),
            "station_zone_pin": list(pin) if pin else None,
            "station_zone_pin_weights": (
                list(self._cs_ps_station_zone_weights)
                if self._cs_ps_station_zone_weights else None
            ),
            "source_venue_arm": self._cs_ps_venue_arm,
            "n_lots_placed": len(bound),
            "actual_venues_used": sorted({o["zone"] for o in bound}),
        }
        if self._cs_ss_active:
            witness.update({
                "supply_structure": self._cs_supply_structure_echo(),
                "n_service_eligible_stations": sum(
                    1 for _zone, item in stations
                    if item in _SUPPLY_STRUCTURE_MENU_ITEM_LINES
                ),
                **self._cs_supply_structure_counts(bound),
            })
        return witness

    def _cs_plan_provisioned_objects(
        self,
        zones: list[str],
        cells: list[tuple[str, str, int]],
    ) -> None:
        """Mint every contaminated station's lot object once
        (PROVISIONED-SOURCE-01 contract §2.2/§2.4).

        One Bernoulli ``u_s < q_source`` per station on the shared
        ``_cs_rng`` stream, in canonical census order; every
        contaminated station mints exactly one object bound to that
        (zone, item) pair — the zone/item uniforms the archived fiat grammar
        consumed are never drawn.

        ``provisioned_source.station_zone_pin`` (Phase-2 venue
        counterfactual): after the Bernoulli draws, each minted
        station's zone is re-mapped onto the declared pin set —
        round-robin over a multi-zone pin, in census order. The
        census is never restricted and no extra uniforms are drawn,
        so n_lots and the non-placement draw stream stay seed-paired
        with the unpinned baseline arm."""
        stations = self._cs_supply_structure_stations(
            self._cs_station_census(zones),
        )
        pin = self._cs_ps_station_zone_pin
        use_clusters = (
            self._cs_ss_active
            and self._cs_ss_source_cluster
            != SUPPLY_STRUCTURE_SOURCE_CLUSTER_ABSENT
        )
        cluster_order: list[tuple[str, ...]] = []
        clusters: dict[tuple[str, ...], list[tuple[str, str]]] = {}
        if use_clusters:
            cluster_order, clusters = self._cs_supply_structure_clusters(
                stations,
            )
        for pid, rates in self._cs_rates.items():
            q = rates["q_source"]
            contaminated = self._cs_provisioned_contaminated_stations(
                stations, q, cluster_order, clusters,
            )
            self._cs_contaminated_stations[pid] = set(contaminated)
            placed = self._cs_place_provisioned_stations(contaminated, pin)
            pre = len(self._cs_objects.get(pid, []))
            for station in placed:
                self._cs_realize_lot_object(
                    pid, cells, zones, station=station,
                )
            bound = self._cs_objects.get(pid, [])[pre:]
            self._cs_provisioned_source[pid] = (
                self._cs_provisioned_source_witness(
                    q, stations, contaminated, bound, pin,
                )
            )

    def _cs_receipt_draw_spec(self, spec: Any) -> float:
        """Draw a scalar|[lo,hi] supply spec on the shared stream."""
        if isinstance(spec, (list, tuple)) and len(spec) == 2:
            lo, hi = float(spec[0]), float(spec[1])
            lo = max(0.0, lo)
            hi = max(lo, hi)
            return float(self._cs_rng.uniform(lo, hi))
        try:
            return max(0.0, float(spec))
        except (TypeError, ValueError):
            return 0.0

    def _cs_receipt_count_draw(self, spec: Any) -> int:
        """Draw a positive receipt count (scalar or inclusive interval)."""
        if isinstance(spec, (list, tuple)) and len(spec) == 2:
            lo, hi = int(float(spec[0])), int(float(spec[1]))
            lo, hi = max(1, lo), max(lo, hi)
            return int(self._cs_rng.integers(lo, hi + 1))
        try:
            return max(1, int(float(spec)))
        except (TypeError, ValueError):
            return 1

    def _cs_receipt_venue_sets(
        self,
        zones: list[str],
        count: int,
    ) -> list[list[str]]:
        zones = list(zones)
        count = max(1, int(count))
        if not zones:
            return [[] for _ in range(count)]
        return [zones[i::count] for i in range(count)]

    def _cs_receipt_line_specs(
        self,
        rates: dict[str, float],
    ) -> tuple[dict[str, float], float]:
        scale = self._cs_receipt_draw_spec(self._cs_ps_prevalence_scale)
        specs: dict[str, float] = {}
        if self._cs_ps_q_by_item_line is not None:
            for item in COMMON_SOURCE_LOT_ITEM_LINES:
                entry = self._cs_ps_q_by_item_line.get(item)
                if not isinstance(entry, dict):
                    continue
                prevalence = entry.get("prevalence")
                try:
                    share = max(
                        0.0, float(entry.get("implicated_share", 1.0)),
                    )
                except (TypeError, ValueError):
                    share = 0.0
                specs[item] = (
                    self._cs_receipt_draw_spec(prevalence) * share * scale
                )
        else:
            q = float(rates.get("q_source", 0.0)) * scale
            specs = dict.fromkeys(COMMON_SOURCE_LOT_ITEM_LINES, q)
        return specs, scale

    def _cs_plan_receipt_line(
        self,
        pid: str,
        item: str,
        q: float,
        mode: str,
        zones: list[str],
        scale: float,
    ) -> tuple[
        list[dict[str, Any]],
        list[tuple[dict[str, Any], dict[str, Any]]],
    ]:
        """Draw one item line's receipt uniforms before any lot realization.

        FOOD-SUPPLY-01 keeps every receipt Bernoulli ahead of object draws
        so ``prevalence_scale`` sweeps nest contaminated receipts at a
        seed instead of re-rolling later uniforms.
        """
        meta = _COMMON_SOURCE_ITEM_LINE_META[item]
        service_eligible = (
            meta["preparation_class"] == "raw_or_rte_no_kill"
        )
        count = (
            1
            if mode == "single_line_receipt"
            else self._cs_receipt_count_draw(
                self._cs_ps_receipts_per_item_line,
            )
        )
        rows: list[dict[str, Any]] = []
        pending: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for index, venues in enumerate(
            self._cs_receipt_venue_sets(zones, count),
        ):
            contamination_uniform = float(self._cs_rng.random())
            contaminated = contamination_uniform < q
            state = "none"
            if contaminated:
                state = (
                    "infectious"
                    if service_eligible
                    else "rna_positive_noninfectious"
                )
            self._cs_receipt_counter += 1
            receipt_id = f"csr-{pid}-{self._cs_receipt_counter}"
            row = {
                "receipt_id": receipt_id,
                "pathogen_id": pid,
                "source_id": self._cs_ps_source_id,
                "supply_stratum": meta["supply_stratum"],
                "item_line": item,
                "scale_class": meta["scale_class"],
                "preparation_class": meta["preparation_class"],
                "quantity_servings": None,
                "quantity_g": None,
                "venues_served": list(venues),
                "contamination": state,
                "contamination_draw_uniform": contamination_uniform,
                "lot_id": None,
                "q_line": q,
                "prevalence_scale": scale,
                "receipt_index": index,
            }
            rows.append(row)
            if contaminated and service_eligible and venues:
                receipt = {
                    "receipt_id": receipt_id,
                    "pathogen_id": pid,
                    "item_label": item,
                    "venues_served": list(venues),
                    "supply_stratum": meta["supply_stratum"],
                    "preparation_class": meta["preparation_class"],
                    "scale_class": meta["scale_class"],
                    "preparation_survival_mode": (
                        self._cs_ps_preparation_survival_mode
                    ),
                    "service_eligible": True,
                    "receipt_index": index,
                }
                pending.append((row, receipt))
        return rows, pending

    def _cs_plan_receipt_for_pathogen(
        self,
        pid: str,
        rates: dict[str, Any],
        mode: str,
        venue_zones: list[str],
    ) -> dict[str, Any]:
        """Plan receipt rows and pending contaminated receipts for one pathogen."""
        specs, scale = self._cs_receipt_line_specs(rates)
        rows: list[dict[str, Any]] = []
        pending: list[tuple[dict[str, Any], dict[str, Any]]] = []
        by_item: dict[str, int] = {}
        by_prep: dict[str, int] = {}
        for item in COMMON_SOURCE_LOT_ITEM_LINES:
            line_rows, line_pending = self._cs_plan_receipt_line(
                pid, item, specs.get(item, 0.0), mode, venue_zones, scale,
            )
            rows.extend(line_rows)
            pending.extend(line_pending)
            for row in line_rows:
                if row["contamination"] == "none":
                    continue
                by_item[item] = by_item.get(item, 0) + 1
                prep = row["preparation_class"]
                by_prep[prep] = by_prep.get(prep, 0) + 1
        return {
            "pid": pid,
            "rates": rates,
            "specs": specs,
            "scale": scale,
            "rows": rows,
            "pending": pending,
            "by_item": by_item,
            "by_prep": by_prep,
            "n_lots": 0,
        }

    def _cs_build_provisioned_source_summary(
        self,
        plan: dict[str, Any],
        bound: list[dict[str, Any]],
        zones: list[str],
        mode: str,
        pin: list[str] | None,
    ) -> dict[str, Any]:
        """Build the provisioned-source telemetry summary for one pathogen."""
        specs = plan["specs"]
        q_equiv = (
            sum(specs.values()) / len(COMMON_SOURCE_LOT_ITEM_LINES)
            if specs else 0.0
        )
        return {
            "source_id": self._cs_ps_source_id,
            "q_source_drawn": plan["rates"].get("q_source"),
            "q_source_equivalent": q_equiv,
            "lot_layer_mode": mode,
            "lot_servings_scale_mode": self._cs_ps_lot_servings_scale_mode,
            "lot_servings_complement_factor": (
                float(
                    len(self._agents_by_id)
                    / COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT
                )
                if self._cs_ps_lot_servings_scale_mode == "complement_scaled"
                and self._agents_by_id
                else 1.0
            ),
            "preparation_survival_mode": self._cs_ps_preparation_survival_mode,
            "prevalence_scale": plan["scale"],
            "receipts_per_item_line": (
                self._cs_ps_receipts_per_item_line
                if mode == "declared_receipts" else 1
            ),
            "n_stations": len(zones) * len(COMMON_SOURCE_LOT_ITEM_LINES),
            "n_receipts": len(plan["rows"]),
            "n_lots": plan["n_lots"],
            "n_lots_placed": plan["n_lots"],
            "n_contaminated": sum(plan["by_item"].values()),
            "contaminated_by_item_line": plan["by_item"],
            "contaminated_by_preparation_class": plan["by_prep"],
            "station_zone_pin": list(pin) if pin else None,
            "station_zone_pin_weights": (
                list(self._cs_ps_station_zone_weights)
                if self._cs_ps_station_zone_weights else None
            ),
            "source_venue_arm": self._cs_ps_venue_arm,
            "actual_venues_used": sorted({
                venue
                for o in bound
                for venue in (o.get("venues_served") or (o["zone"],))
            }),
        }

    def _cs_build_receipt_planner_witness(
        self,
        plan: dict[str, Any],
        mode: str,
    ) -> dict[str, Any]:
        """Build the compact deterministic witness for one receipt plan.

        The witness is computed before lot realization mutates receipt rows
        with object ids or quantities: it proves the pre-voyage planner ran and
        preserves digests of every positive and non-positive receipt draw
        without archiving the full row set in compact evidence artifacts.
        """
        rows = list(plan["rows"])
        pending_ids = {
            str(receipt.get("receipt_id"))
            for _row, receipt in plan["pending"]
        }
        positive_rows = [
            row for row in rows
            if str(row.get("receipt_id")) in pending_ids
        ]
        negative_rows = [
            row for row in rows
            if str(row.get("receipt_id")) not in pending_ids
        ]
        positive_lines = sorted(
            {str(row.get("item_line")) for row in positive_rows},
            key=COMMON_SOURCE_LOT_ITEM_LINES.index,
        )
        draw_payload = {
            "pathogen_id": plan["pid"],
            "mode": mode,
            "rates": plan["rates"],
            "specs": plan["specs"],
            "scale": plan["scale"],
            "rows": rows,
            "positive_receipt_ids": sorted(pending_ids),
        }
        return {
            "witness_schema": "crusher/receipt-planner-witness/v1",
            "planner_executed": True,
            "pathogen_id": str(plan["pid"]),
            "rng_stream_key": hex(_COMMON_SOURCE_STREAM_KEY),
            "source_id": self._cs_ps_source_id,
            "lot_layer_mode": str(mode),
            "preparation_survival_mode": self._cs_ps_preparation_survival_mode,
            "prevalence_scale": float(plan["scale"]),
            "n_receipts": len(rows),
            "n_positive_receipts": len(positive_rows),
            "n_negative_receipts": len(negative_rows),
            "n_contaminated_receipts": sum(
                1 for row in rows if row.get("contamination") != "none"
            ),
            "n_rna_positive_noninfectious_receipts": sum(
                1 for row in rows
                if row.get("contamination") == "rna_positive_noninfectious"
            ),
            "positive_item_lines": positive_lines,
            "first_canonical_positive_item_line": (
                positive_lines[0] if positive_lines else None
            ),
            "negative_receipt_definition": (
                "receipt not carrying an infectious, service-eligible lot "
                "with an available service venue"
            ),
            "receipt_rows_sha256": sha256_json_lines(rows),
            "positive_receipt_rows_sha256": sha256_json_lines(positive_rows),
            "negative_receipt_rows_sha256": sha256_json_lines(negative_rows),
            "planner_draws_sha256": sha256_canonical_json(draw_payload),
            "n_lots_realized": 0,
        }

    def _cs_realize_planned_receipts(
        self,
        plan: dict[str, Any],
        cells: list[tuple[str, str, int]],
        venue_zones: list[str],
        zones: list[str],
        mode: str,
        pin: list[str] | None,
    ) -> None:
        """Realize lot objects for one pathogen's planned receipts and record metadata."""
        pid = plan["pid"]
        witness = self._cs_build_receipt_planner_witness(plan, mode)
        self.common_source_receipt_planner_witness[pid] = witness
        for row, receipt in plan["pending"]:
            obj = self._cs_realize_lot_object(
                pid, cells, venue_zones, receipt=receipt,
            )
            if obj is None:
                continue
            obj["lot_id"] = obj["object_id"]
            row["lot_id"] = obj["object_id"]
            row["quantity_servings"] = obj.get("quantity_servings")
            row["quantity_g"] = obj.get("quantity_g")
            plan["n_lots"] += 1
        witness["n_lots_realized"] = int(plan["n_lots"])
        self._cs_receipt_log.extend(plan["rows"])
        bound = self._cs_objects.get(pid, [])
        self._cs_contaminated_stations[pid] = {
            (venue, o["item_label"])
            for o in bound
            for venue in (o.get("venues_served") or (o["zone"],))
        }
        self._cs_provisioned_source[pid] = (
            self._cs_build_provisioned_source_summary(
                plan, bound, zones, mode, pin,
            )
        )

    def _cs_plan_receipt_objects(
        self,
        zones: list[str],
        cells: list[tuple[str, str, int]],
    ) -> None:
        """Mint FOOD-SUPPLY-01 receipt/lot objects once the roster exists."""
        mode = self._cs_ps_lot_layer_mode
        pin = self._cs_ps_station_zone_pin
        pinned = set(pin) if pin else None
        venue_zones = (
            [zone for zone in zones if zone in pinned] if pinned else zones
        )
        planned = [
            self._cs_plan_receipt_for_pathogen(pid, rates, mode, venue_zones)
            for pid, rates in self._cs_rates.items()
        ]
        for plan in planned:
            self._cs_realize_planned_receipts(
                plan, cells, venue_zones, zones, mode, pin,
            )

    def _cs_place_pinned_stations(
        self,
        contaminated: list[tuple[str, str]],
    ) -> list[tuple[str, str]]:
        """Re-map each minted station's zone onto the pin set.

        Bare pin: deterministic round-robin in census order
        (PROVISIONED-VENUE-01). ``station_zone_pin_weights``: one
        weighted pick per station on a dedicated placement stream — a
        ``SeedSequence`` parallel to the census stream on the same
        voyage entropy (spawn_key ``(STREAM_KEY, "venue_pin")``), so
        placement varies per voyage without consuming ``_cs_rng``
        draws or shifting ``_cs_seed_seq``'s spawn counter — n_lots
        and the shared stream stay seed-paired. An entropy-less
        parent rng falls back to the shared stream (bit-identity is
        already unavailable there)."""
        pin = self._cs_ps_station_zone_pin
        weights = self._cs_ps_station_zone_weights
        if weights is None:
            return [
                (pin[i % len(pin)], item)
                for i, (_zone, item) in enumerate(contaminated)
            ]
        if self._cs_venue_pin_rng is None:
            placement_seq = (
                np.random.SeedSequence(
                    self._cs_seed_seq.entropy,
                    spawn_key=(
                        _COMMON_SOURCE_STREAM_KEY,
                        _VENUE_PIN_STREAM_KEY,
                    ),
                )
                if self._cs_seed_seq is not None else None
            )
            self._cs_venue_pin_rng = (
                np.random.default_rng(placement_seq)
                if placement_seq is not None else self._cs_rng
            )
        probs = np.asarray(weights, dtype=float)
        probs = probs / probs.sum()
        picks = self._cs_venue_pin_rng.choice(
            len(pin), size=len(contaminated), p=probs,
        )
        return [
            (pin[int(pick)], item)
            for pick, (_zone, item) in zip(picks, contaminated)
        ]

    def _cs_resolve_lot_station_and_pool(
        self,
        zones: list[str],
        station: tuple[str, str] | None,
        receipt: dict[str, Any] | None,
    ) -> tuple[str, list[str]]:
        """Resolve item label and candidate venue pool for a new lot object."""
        if receipt is not None:
            return (
                receipt["item_label"],
                list(receipt.get("venues_served") or zones),
            )
        if station is None:
            # Fiat grammar — zone then item, preserving v1 RNG draw order.
            zone = zones[int(self._cs_rng.integers(len(zones)))]
            item = COMMON_SOURCE_LOT_ITEM_LINES[
                int(self._cs_rng.integers(len(COMMON_SOURCE_LOT_ITEM_LINES)))
            ]
            return item, [zone]
        zone, item = station
        return item, [zone]

    def _cs_draw_lot_servings_and_extent(
        self,
        pathogen_id: str,
        cs_block: dict[str, Any],
        receipt: dict[str, Any] | None,
    ) -> tuple[int, int | None, float | None, float | None, int | None, int | None, np.random.Generator | None]:
        """Draw lot servings, mass, extent windows, and optional redraw stream."""
        servings = max(1, int(round(self._cs_draw(
            "lot_servings", pathogen_id, cs_block,
        ))))
        if (
            receipt is not None
            and self._cs_ps_lot_servings_scale_mode == "complement_scaled"
            and self._agents_by_id
        ):
            factor = (
                len(self._agents_by_id)
                / COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT
            )
            servings = max(1, int(round(servings * factor)))
        if not math.isclose(
            self._cs_ss_lot_servings_multiplier, 1.0,
            rel_tol=0.0, abs_tol=1e-12,
        ):
            servings = max(
                1, int(round(servings * self._cs_ss_lot_servings_multiplier)),
            )
        quantity_servings = servings if receipt is not None else None
        serving_mass_g = (
            self._cs_draw("serving_mass_g", pathogen_id, cs_block)
            if receipt is not None else None
        )
        quantity_g = (
            servings * serving_mass_g if serving_mass_g is not None else None
        )
        extent_windows: int | None = None
        window_serving_cap: int | None = None
        if self._cs_lot_extent_mode == "declared":
            extent_windows = max(1, int(round(self._cs_draw(
                "lot_extent_windows", pathogen_id, cs_block,
            ))))
            window_serving_cap = servings // extent_windows
        redraw_rng: np.random.Generator | None = None
        if self._cs_lot_state_redraw == "per_window":
            redraw_rng = (
                np.random.default_rng(self._cs_seed_seq.spawn(1)[0])
                if self._cs_seed_seq is not None else self._cs_rng
            )
        return (
            servings, quantity_servings, quantity_g, serving_mass_g,
            extent_windows, window_serving_cap, redraw_rng,
        )

    def _cs_attach_supply_structure_fields(
        self,
        row: dict[str, Any],
        zone: str,
        item: str,
        station: tuple[str, str] | None,
        receipt: dict[str, Any] | None,
    ) -> None:
        """Attach optional supply-structure telemetry fields to a lot object."""
        if not self._cs_ss_active or (station is None and receipt is None):
            return
        row["servings_multiplier"] = self._cs_ss_lot_servings_multiplier
        row["menu_mask"] = self._cs_ss_venue_menu_mask
        row["menu_service_type"] = self._cs_supply_structure_service_type(zone)
        row["source_cluster_id"] = (
            self._cs_supply_structure_cluster_id(
                self._cs_supply_structure_cluster_key(zone, item),
            )
            if station is not None else "independent"
        )

    def _cs_realize_lot_object(
        self,
        pathogen_id: str,
        cells: list[tuple[str, str, int]],
        zones: list[str],
        station: tuple[str, str] | None = None,
        receipt: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Draw one lot object's single realized contamination state."""
        cs_block = (self.pathogen_profiles or {}).get(
            pathogen_id, {},
        ).get("common_source_events", {})
        receipt_meta = receipt or {}
        item, zone_pool = self._cs_resolve_lot_station_and_pool(
            zones, station, receipt,
        )
        days = int(round(self._cs_draw(
            "embarkation_lot_window_days", pathogen_id,
        )))
        zone_cells = [
            cell for cell in cells
            if cell[0] in zone_pool and cell[2] < days
        ]
        if not zone_cells:
            return None
        zone, token, start_day = zone_cells[
            int(self._cs_rng.integers(len(zone_cells)))
        ]
        (
            servings, quantity_servings, quantity_g, serving_mass_g,
            extent_windows, window_serving_cap, redraw_rng,
        ) = self._cs_draw_lot_servings_and_extent(pathogen_id, cs_block, receipt)
        mix = self._cs_lot_mix(
            pathogen_id, source_location=self._cs_ps_source_id,
        )
        self._cs_object_counter += 1
        row = {
            "object_id": f"cso-{pathogen_id}-{self._cs_object_counter}",
            "pathogen_id": pathogen_id,
            "source_kind": "provisioned_lot",
            "provisioned_source_id": (
                self._cs_ps_source_id
                if station is not None or receipt is not None else None
            ),
            "zone": zone,
            "item_label": item,
            "receipt_id": receipt_meta.get("receipt_id"),
            "lot_id": None,
            "supply_stratum": receipt_meta.get("supply_stratum"),
            "preparation_class": receipt_meta.get("preparation_class"),
            "scale_class": receipt_meta.get("scale_class"),
            "quantity_servings": quantity_servings,
            "quantity_g": quantity_g,
            "serving_mass_g": serving_mass_g,
            "venues_served": (
                list(receipt_meta.get("venues_served") or ())
                if receipt is not None else None
            ),
            "preparation_survival_mode": receipt_meta.get(
                "preparation_survival_mode",
            ),
            "service_eligible": receipt_meta.get("service_eligible"),
            "start_token": token,
            "start_day": start_day,
            "seeded_epoch": None,
            "active": False,
            "closed": False,
            "lot_servings": servings,
            "servings_remaining": servings,
            "lot_titre_gec_per_g": self._cs_draw(
                self._cs_titre_spec("provisioned_lot"), pathogen_id, cs_block,
            ),
            "take_share": self._cs_draw(
                "item_take_share", pathogen_id, cs_block,
            ),
            "shelf_life_days": int(round(self._cs_draw(
                "lot_shelf_life_days", pathogen_id, cs_block,
            ))),
            "mix": mix,
            "strain_id": mix.contributors[0][0] if mix is not None else None,
            "extent_mode": self._cs_lot_extent_mode,
            "redraw": self._cs_lot_state_redraw,
            "extent_windows": extent_windows,
            "window_serving_cap": window_serving_cap,
            "redraw_rng": redraw_rng,
            "windows_covered": 0,
            "pans_emitted": 0,
            "pan_serial": 0,
            "servings_served": 0,
            "dose_credited": 0.0,
        }
        self._cs_objects.setdefault(pathogen_id, []).append(row)
        self._cs_attach_supply_structure_fields(
            row, zone, item, station, receipt,
        )
        self.common_source_telemetry["objects_minted"] += 1
        self.common_source_telemetry["objects_provisioned_lot"] += 1
        self.common_source_telemetry["lots_minted"] += 1
        item_key = str(row.get("item_line") or item or "unknown")
        self.common_source_lots_by_item_line[item_key] = (
            int(self.common_source_lots_by_item_line.get(item_key, 0)) + 1
        )
        return row

    def _cs_served_windows(self) -> list[tuple[str, str, int]]:
        """(zone, meal token, day) cells a venue's cohort serves.

        A venue serves the meal tokens its assigned diners' schedules
        contain, so galley blocks with cooks but no dining cohort never
        enter the lot draw. Days need only span the longest embarkation
        window the spec can draw.
        """
        days = int(round(
            _COMMON_SOURCE_SPECS["embarkation_lot_window_days"][0][1],
        ))
        tokens_by_zone: dict[str, set[str]] = {}
        for agent in self._agents_by_id.values():
            zone = getattr(agent, "dining_zone", "")
            if not zone or zone not in self._cs_dining_zones:
                continue
            schedule = getattr(agent, "schedule", ()) or ()
            for token in {str(t) for t in schedule}:
                if token.startswith(MEAL_PREFIX):
                    tokens_by_zone.setdefault(zone, set()).add(token)
        return [
            (zone, token, day)
            for zone in self._cs_dining_zones
            for token in sorted(tokens_by_zone.get(zone, ()))
            for day in range(days)
        ]

    def _cs_zone_members(
        self,
        epoch: int,
    ) -> dict[str, list[KorkinAgent]]:
        """Dining-zone → assigned agents, rebuilt once per epoch."""
        if self._cs_members_epoch == epoch:
            return self._cs_members
        members: dict[str, list[KorkinAgent]] = {}
        for agent in self._agents_by_id.values():
            zone = getattr(agent, "dining_zone", "")
            if zone:
                members.setdefault(zone, []).append(agent)
        self._cs_members_epoch = epoch
        self._cs_members = members
        return members

    def _cs_window_tokens(
        self,
        members: list[KorkinAgent] | None,
        epoch: int,
    ) -> list[str]:
        """Meal tokens the zone's assigned cohort is dining on this epoch.

        Returned in sorted order: the caller consumes ``_cs_rng`` once per
        window, so the iteration order must not depend on ``PYTHONHASHSEED``.
        """
        tokens: set[str] = set()
        for agent in members or ():
            activity = self._scheduled_activity(agent, epoch)
            if activity.startswith(MEAL_PREFIX):
                tokens.add(activity)
        return sorted(tokens)

    def _cs_open_window(
        self,
        key: tuple[str, str, str, int],
        epoch: int,
        day: int,
        members: list[KorkinAgent],
    ) -> dict[str, Any]:
        """Open a window's state: draw ledgers plus the fired pan slots.

        ``event`` is the v1 exclusivity slot — at most one first-fired
        independent-lot/handler/diner event per window. ``pans`` holds
        every emitted pan's pending credit (object pans and the v1 event
        pan alike): v1's "first fired source wins" exclusivity was a
        single-pan construction and does not extend to objects.
        """
        return {
            "key": key,
            "start_epoch": epoch,
            "end_epoch": self._cs_window_end_epoch(
                key[2], epoch, day, members,
            ),
            "handlers_drawn": set(),
            "diners_drawn": set(),
            "event": None,
            "pans": [],
            "pan_count": 0,
            "objects_served": set(),
        }

    def _cs_window_end_epoch(
        self,
        token: str,
        epoch: int,
        day: int,
        members: list[KorkinAgent],
    ) -> int:
        """Last epoch the window's contiguous Meal token can still run.

        The window is the contiguous block of that meal token the zone's
        cohort carries; a later seating with the same token extends it.
        """
        hours_per_epoch = self.clock.epochs_per_day / HOURS_PER_DAY
        hour = self.clock.hour_of_day(epoch)
        max_end_hour = hour + 1
        for agent in members:
            schedule = getattr(agent, "schedule", ()) or ()
            if not schedule:
                continue
            if schedule[hour % len(schedule)] != token:
                continue
            h = hour + 1
            while h < 24 and schedule[h % len(schedule)] == token:
                h += 1
            max_end_hour = max(max_end_hour, h)
        start_epoch = day * int(round(self.clock.epochs_per_day))
        return int(round(start_epoch + max_end_hour * hours_per_epoch)) - 1

    def _cs_expire_windows(self, epoch: int, pathogen_id: str) -> None:
        """Close windows whose last epoch has passed."""
        dead = [
            key for key, state in self._cs_windows.items()
            if key[0] == pathogen_id and epoch > state["end_epoch"]
        ]
        for key in dead:
            del self._cs_windows[key]

    def _cs_objects_serve_window(
        self,
        state: dict[str, Any],
        epoch: int,
        day: int,
        zone_name: str,
        token: str,
        members: list[KorkinAgent],
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """Each live contamination object bound to this zone serves
        this window once — the space-time autocorrelation the redesign
        asks for: contiguous windows, one station, one contamination
        state. A lot object serves demand-gated; a handler/diner object
        emits its one pan when the source agent works or passes this
        window (the pan they work / the pan they take, spec §Leg 2)."""
        occupant_ids = {a.agent_id for a in occupants}
        for obj in self._cs_objects.get(pathogen_id, ()):
            served_zones = obj.get("venues_served") or (obj["zone"],)
            if (
                obj["closed"]
                or zone_name not in served_zones
                or obj["object_id"] in state["objects_served"]
            ):
                continue
            if obj["source_kind"] != "provisioned_lot":
                self._cs_agent_object_serve(
                    obj, state, epoch, zone_name, token, occupant_ids,
                    members, pathogen_id, profile, matrix,
                )
                continue
            self._cs_serve_provisioned_lot_object(
                obj, state, epoch, day, zone_name, token,
                members, pathogen_id, profile, matrix,
            )

    def _cs_serve_provisioned_lot_object(
        self,
        obj: dict[str, Any],
        state: dict[str, Any],
        epoch: int,
        day: int,
        zone_name: str,
        token: str,
        members: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """Check perishability/activation and serve one provisioned-lot object."""
        if day > obj["start_day"] + obj["shelf_life_days"]:
            # Perishability: residual servings are discarded and no
            # pan lands after start_day + lot_shelf_life_days.
            self._cs_close_object(obj, epoch, "perished", matrix)
            return
        if not obj["active"]:
            if (token, day) != (obj["start_token"], obj["start_day"]):
                return
            obj["active"] = True
            obj["seeded_epoch"] = state["start_epoch"]
        state["objects_served"].add(obj["object_id"])
        self._cs_object_serve(
            state, obj, epoch, zone_name, token,
            members, pathogen_id, profile, matrix,
        )

    def _cs_agent_object_serve(
        self,
        obj: dict[str, Any],
        state: dict[str, Any],
        epoch: int,
        zone_name: str,
        token: str,
        occupant_ids: set,
        members: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """One live handler/diner object emits its one pan for this
        window when the source agent works or passes it (the pan they
        work / the pan they take, spec §Leg 2)."""
        if self.diagnostic_ablations.non_operating_disable_secondary_transmission:
            return
        if not self._cs_agent_passes(obj, epoch, token, occupant_ids):
            return
        state["objects_served"].add(obj["object_id"])
        self._cs_fire(
            (obj["source_kind"], obj["agent"]), state,
            epoch, zone_name, token, members,
            pathogen_id, profile, matrix, obj=obj,
        )

    def _cs_object_serve(
        self,
        state: dict[str, Any],
        obj: dict[str, Any],
        epoch: int,
        zone_name: str,
        token: str,
        members: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """One live lot object serves this window.

        Demand is the same cohort/take-share machinery as v1 — a
        Binomial over the present cohort at the object's take-share —
        and the pan count EMERGES from lot extent, cohort demand and
        window cadence; it is never drawn. Demand zero leaves the lot
        intact to wait for the next service.
        """
        cs_block = (profile or {}).get("common_source_events", {})
        if obj.get("redraw_rng") is not None:
            # ``lot_state_redraw: "per_window"`` — the lot's
            # contamination state re-mints at each served window off
            # the object's own partition, in the mint's draw order
            # (titre, then take-share); extent is untouched. The titre
            # re-mint resolves through the same ``_cs_titre_spec`` site
            # rule as the mint — a ``provisioned_lot`` object is the
            # implicated denominator under ``two_mode``. The shared
            # stream consumes no draw here.
            obj["lot_titre_gec_per_g"] = self._cs_draw(
                self._cs_titre_spec("provisioned_lot"),
                pathogen_id, cs_block,
                rng=obj["redraw_rng"],
            )
            obj["take_share"] = self._cs_draw(
                "item_take_share", pathogen_id, cs_block,
                rng=obj["redraw_rng"],
            )
        cohort = self._cs_cohort(members, token, epoch)
        demand = int(self._cs_rng.binomial(len(cohort), obj["take_share"]))
        pan_servings = max(1, int(round(self._cs_draw(
            "pan_servings", pathogen_id, cs_block,
        ))))
        serving_cap = obj["servings_remaining"]
        extent_windows = obj.get("extent_windows")
        if (
            extent_windows is not None
            and obj["windows_covered"] + 1 < extent_windows
        ):
            # Declared extent: uniform per-window serving cap until the
            # last declared window, which may serve the leftover.
            serving_cap = min(
                serving_cap, obj["window_serving_cap"],
            )
        servings_served = min(demand, serving_cap)
        if servings_served > 0:
            self._cs_object_emit_pans(
                state, obj, epoch, zone_name, token, cohort,
                servings_served, pan_servings, pathogen_id, cs_block,
                matrix,
            )
            obj["servings_served"] += servings_served
            obj["servings_remaining"] -= servings_served
            self.common_source_telemetry["servings_served"] += int(servings_served)
            self.common_source_telemetry["servings_served_provisioned_lot"] += int(
                servings_served,
            )
        obj["windows_covered"] += 1
        self.common_source_telemetry["object_windows"] += 1
        if obj["servings_remaining"] <= 0:
            self._cs_close_object(obj, epoch, "exhausted", matrix)
        elif (
            obj.get("extent_windows") is not None
            and obj["windows_covered"] >= obj["extent_windows"]
        ):
            # The declared span is spent: the lot leaves the line with
            # whatever servings remain — the extent arm's signature.
            self._cs_close_object(obj, epoch, "extent_met", matrix)

    def _cs_object_emit_pans(
        self,
        state: dict[str, Any],
        obj: dict[str, Any],
        epoch: int,
        zone_name: str,
        token: str,
        cohort: list[KorkinAgent],
        servings_served: int,
        pan_servings: int,
        pathogen_id: str,
        cs_block: dict[str, Any],
        matrix: ContactTracingMatrix,
    ) -> None:
        """Emit ceil(servings/pan) pans for one object's window service.

        Takers are a uniform subset of the cohort sized by the demand
        draw; each pan's takers are a disjoint chunk of it, so an agent
        holds at most one serving per pan (two different pans of the
        same object in two windows may still dose the same agent twice —
        they ate the item twice, which is physically right). Every pan
        is one witness row crediting its takers through the presence-
        staggered path; per-serving dose is the object's titre times a
        per-pan serving mass, as v1 drew per event.
        """
        if servings_served >= len(cohort):
            takers = list(cohort)
        else:
            picks = self._cs_rng.choice(
                len(cohort), size=servings_served, replace=False,
            )
            takers = [cohort[int(i)] for i in picks]
        titre = obj["lot_titre_gec_per_g"]
        n_pans = -(-servings_served // pan_servings)
        for pan_idx in range(n_pans):
            pan_takers = takers[
                pan_idx * pan_servings:(pan_idx + 1) * pan_servings
            ]
            serving_mass = obj.get("serving_mass_g")
            if serving_mass is None:
                serving_mass = self._cs_draw(
                    "serving_mass_g", pathogen_id, cs_block,
                )
            per_serving = titre * serving_mass
            obj["pan_serial"] += 1
            self._cs_event_counter += 1
            event = {
                "event_id": f"cs-{pathogen_id}-{self._cs_event_counter}",
                "pathogen_id": pathogen_id,
                "zone": zone_name,
                "meal": token,
                "service_type": resolve_dining_service_type(
                    {"name": zone_name},
                ),
                "source_kind": "provisioned_lot",
                "source_agent_id": None,
                "object_id": obj["object_id"],
                "pan_serial": obj["pan_serial"],
                "food_safety_posture": self._cs_posture,
                "start_epoch": epoch,
                "end_epoch": state["end_epoch"],
                "pan_mass": float(per_serving * pan_servings),
                "per_serving_dose": float(per_serving),
                "cohort_size": len(cohort),
                "servings_taken": len(pan_takers),
                "taker_ids": sorted(a.agent_id for a in pan_takers),
                "lot_titre_gec_per_g": float(titre),
            }
            matrix.common_source_events.append(event)
            self._cs_event_log.append(event)
            state["pans"].append({
                "event": event,
                "pending": {a.agent_id for a in pan_takers},
                "mix": obj["mix"],
                "per_serving": per_serving,
                "object": obj,
            })
            obj["pans_emitted"] += 1
            self.common_source_telemetry["events_provisioned_lot"] += 1
            self._cs_count_pan(state)

    def _cs_count_pan(self, state: dict[str, Any]) -> None:
        """Count one emitted pan row; flag the window's second pan."""
        state["pan_count"] += 1
        self.common_source_telemetry["pans_emitted"] += 1
        if state["pan_count"] == 2:
            self.common_source_telemetry["multi_pan_windows"] += 1

    def _cs_close_object(
        self,
        obj: dict[str, Any],
        epoch: int,
        reason: str,
        matrix: ContactTracingMatrix | None,
    ) -> None:
        """Finalize the object's witness row onto the epoch matrix and
        the permanent voyage log."""
        if obj["closed"]:
            return
        obj["closed"] = True
        row = {
            "object_id": obj["object_id"],
            "pathogen_id": obj["pathogen_id"],
            "source_kind": obj["source_kind"],
            "source_agent_id": obj.get("source_agent_id"),
            "provisioned_source_id": obj.get("provisioned_source_id"),
            "zone": obj["zone"],
            "item_label": obj["item_label"],
            "receipt_id": obj.get("receipt_id"),
            "lot_id": obj.get("lot_id"),
            "supply_stratum": obj.get("supply_stratum"),
            "preparation_class": obj.get("preparation_class"),
            "scale_class": obj.get("scale_class"),
            "quantity_servings": obj.get("quantity_servings"),
            "quantity_g": (
                float(obj["quantity_g"])
                if obj.get("quantity_g") is not None else None
            ),
            "venues_served": obj.get("venues_served"),
            "preparation_survival_mode": obj.get(
                "preparation_survival_mode",
            ),
            "service_eligible": obj.get("service_eligible"),
            "seeded_epoch": obj["seeded_epoch"],
            "exhausted_epoch": None if reason == "voyage_end" else epoch,
            "end_reason": reason,
            "windows_covered": obj["windows_covered"],
            "pans_emitted": obj["pans_emitted"],
            "servings_served": obj["servings_served"],
            "dose_credited": float(obj["dose_credited"]),
            "lot_servings": obj["lot_servings"],
            "lot_titre_gec_per_g": (
                float(obj["lot_titre_gec_per_g"])
                if obj["lot_titre_gec_per_g"] is not None else None
            ),
            "strain_id": obj["strain_id"],
            # NORO-CS-EXTENT witnesses: the configured arm knobs and the
            # minted declared extent (None on agent objects / emergent).
            "extent_mode": obj.get("extent_mode"),
            "redraw": obj.get("redraw"),
            "extent_windows": obj.get("extent_windows"),
        }
        if self._cs_ss_active:
            row.update({
                "source_cluster_id": obj.get("source_cluster_id"),
                "menu_service_type": obj.get("menu_service_type"),
                "menu_mask": obj.get("menu_mask"),
                "servings_multiplier": obj.get("servings_multiplier"),
            })
        if matrix is not None:
            matrix.common_source_objects.append(row)
        self._cs_object_log.append(row)
        if reason == "exhausted":
            self.common_source_telemetry["objects_exhausted"] += 1
        elif reason == "perished":
            self.common_source_telemetry["objects_perished"] += 1

    def _cs_close_voyage(
        self,
        epoch: int,
        matrix: ContactTracingMatrix | None,
    ) -> None:
        """Close every surviving object at voyage end.

        Called once on the voyage's final-epoch matrix: objects still
        alive when the voyage ends record ``end_reason: voyage_end``
        (and a null ``exhausted_epoch``). A no-op for ``mode: off`` or
        unarmed profiles — they hold no objects.
        """
        if self._cs_voyage_closed:
            return
        self._cs_voyage_closed = True
        for objects in self._cs_objects.values():
            for obj in objects:
                self._cs_close_object(obj, epoch, "voyage_end", matrix)

    def _cs_update_agent_spans(
        self,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """Advance every agent's handler/diner spans one epoch — the
        leg-2 seeding scan, run once per armed epoch (the same
        scheduling point as ``_cs_zone_members``). A span that newly
        holds takes its ONE seeding draw; a span that broke closes its
        object before the span record drops."""
        for agent in self._agents_by_id.values():
            self._cs_agent_span_epoch(
                agent, epoch, pathogen_id, profile, matrix,
            )

    def _cs_agent_span_epoch(
        self,
        agent: KorkinAgent,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """Advance one agent's object-mode span kinds one epoch."""
        if self._cs_handler_mode == "object":
            self._cs_span_step(
                agent, "ill_handler", epoch,
                pathogen_id, profile, matrix,
            )
        if self._cs_diner_mode == "object":
            self._cs_span_step(
                agent, "ill_diner", epoch,
                pathogen_id, profile, matrix,
            )

    def _cs_span_step(
        self,
        agent: KorkinAgent,
        kind: str,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
    ) -> None:
        """One (agent, kind) span transition for this epoch.

        A span is the maximal contiguous run the arm's eligibility
        holds — the v1 eligibility (shedding now, not quarantined, not
        confined) plus the arm's station test: on-duty at one work zone
        for a handler, the assigned self-serve venue for a diner. The
        span start takes the ONE seeding draw the span is allowed; a
        break (eligibility lost or station change) closes the object,
        and a later eligible span re-seeds on a fresh draw. One
        physical event = one realized draw: the draw lands once per
        span, not per window.
        """
        station, eligible = self._cs_span_eligibility(
            agent, kind, epoch, pathogen_id, profile,
        )
        key = (pathogen_id, agent.agent_id, kind)
        span = self._cs_spans.get(key)
        if span is not None and (
            not eligible or span["station"] != station
        ):
            obj = span["object"]
            if obj is not None:
                self._cs_close_object(
                    obj, epoch,
                    self._cs_span_end_reason(
                        agent, pathogen_id, profile,
                    ),
                    matrix,
                )
            del self._cs_spans[key]
            span = None
        if not eligible or span is not None:
            return
        span = {"station": station, "object": None}
        self._cs_spans[key] = span
        rate = self._cs_rates.get(pathogen_id, {}).get(
            _COMMON_SOURCE_SPAN_RATES[kind], 0.0,
        )
        if rate > 0.0 and self._cs_rng.random() < rate * self._cs_posture:
            span["object"] = self._cs_realize_agent_object(
                agent, kind, station, epoch, pathogen_id,
            )

    def _cs_span_eligibility(
        self,
        agent: KorkinAgent,
        kind: str,
        epoch: int,
        pathogen_id: str,
        profile: dict | None,
    ) -> tuple[str, bool]:
        """(station, eligible) — the span's bound station and whether
        the arm's criteria hold this epoch. The cheap structural test
        runs first so the shedding query is paid only for agents that
        can sit at a contamination-relevant station."""
        if kind == "ill_handler":
            station = str(getattr(agent, "work_zone", "") or "")
            return station, (
                self._on_service_duty(agent, station, epoch)
                and self._cs_source_eligible(agent, pathogen_id, profile)
            )
        station = str(getattr(agent, "dining_zone", "") or "")
        return station, (
            self._cs_venue_self_serve(station)
            and self._cs_source_eligible(agent, pathogen_id, profile)
        )

    def _cs_venue_self_serve(self, zone_name: str) -> bool:
        """The diner venue gate — the agent's ``dining_zone`` resolves
        to a per-meal-table self-serve service type — cached per venue
        name (the same resolution v1 ran on the window zone)."""
        cached = self._cs_venue_selfserve.get(zone_name)
        if cached is None:
            cached = (
                self._dining_service_type(zone_name)
                in PER_MEAL_TABLE_DINING_SERVICE_TYPES
            )
            self._cs_venue_selfserve[zone_name] = cached
        return cached

    def _cs_span_end_reason(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
    ) -> str:
        """Why the just-broken span ended — exclusion (quarantine,
        confinement, off-duty, station/venue change) vs the shedding
        course running out — evaluated before the span record drops."""
        if (
            agent.agent_id in self._quarantined_ids
            or self._cabin_confinement_active(agent)
        ):
            return "source_excluded"
        if agent.get_pathogen_shedding(pathogen_id, profile or {}) <= 0.0:
            return "shedding_ended"
        return "source_excluded"

    def _cs_realize_agent_object(
        self,
        agent: KorkinAgent,
        kind: str,
        station: str,
        epoch: int,
        pathogen_id: str,
    ) -> dict[str, Any]:
        """Mint one seeded handler/diner contamination object.

        The object's ONE realized state is fixed here: the emit zone
        its pan stream lands at (the handler's Dining work zone, or one
        Dining zone drawn once for a galley-typed station — the
        declared galley→venue simplification) and the strain mix taken
        once through the resident-strain ``_emissions`` path — the
        shedder's strain does not change inside a span, so the mix is
        minted once and every pan shares it. Everything else stays a
        per-window draw — take-share, pan size, contacts, transfer are
        service and shedder-hand properties per the draw discipline.
        """
        emit_zone = (
            self._cs_handler_emit_zone(station)
            if kind == "ill_handler" else station
        )
        mix = (
            build_emission_mix(
                self._emissions([(agent, 1.0)], pathogen_id),
            )
            if self.strain_registry is not None else None
        )
        self._cs_object_counter += 1
        obj = {
            "object_id": f"cso-{pathogen_id}-{self._cs_object_counter}",
            "pathogen_id": pathogen_id,
            "source_kind": kind,
            "source_agent_id": agent.agent_id,
            "agent": agent,
            "zone": emit_zone,
            "item_label": station,
            "station": station,
            "start_token": None,
            "start_day": None,
            "seeded_epoch": epoch,
            "active": True,
            "closed": False,
            "lot_servings": None,
            "servings_remaining": 0,
            "lot_titre_gec_per_g": None,
            "take_share": None,
            "shelf_life_days": None,
            "mix": mix,
            "strain_id": (
                mix.contributors[0][0] if mix is not None else None
            ),
            # The lot-only NORO-CS-EXTENT knobs do not apply to agent
            # objects — their rows witness them as None.
            "extent_mode": None,
            "redraw": None,
            "extent_windows": None,
            "window_serving_cap": None,
            "redraw_rng": None,
            "windows_covered": 0,
            "pans_emitted": 0,
            "pan_serial": 0,
            "servings_served": 0,
            "dose_credited": 0.0,
        }
        self._cs_objects.setdefault(pathogen_id, []).append(obj)
        self.common_source_telemetry["objects_minted"] += 1
        self.common_source_telemetry[f"objects_{kind}"] += 1
        return obj

    def _cs_handler_emit_zone(self, station: str) -> str | None:
        """Where a handler object's pans land.

        A Dining work zone IS the pan's station (the v1 scope); a
        galley-typed station feeds one Dining zone's pan stream, drawn
        once per object — the declared simplification (no galley→venue
        wiring exists in the platform model). The ``None`` return is
        unreachable: ``_on_service_duty`` already confines stations to
        service zones, which are exactly Dining ∪ Galley-typed.
        """
        if station in self._cs_dining_zones:
            return station
        if "Galley" in station and self._cs_dining_zones:
            pick = int(
                self._cs_rng.integers(len(self._cs_dining_zones)),
            )
            return self._cs_dining_zones[pick]
        return None

    def _cs_agent_passes(
        self,
        obj: dict[str, Any],
        epoch: int,
        token: str,
        occupant_ids: set[int],
    ) -> bool:
        """Whether the object's source agent works/passes this window
        NOW — the emission-time test: a handler emits the pan while on
        duty at the span's station inside the window; a diner emits
        while their meal pass at the venue is in progress (they are
        dining on this token and standing in the zone)."""
        agent = obj["agent"]
        if obj["source_kind"] == "ill_handler":
            return self._on_service_duty(agent, obj["station"], epoch)
        return (
            self._scheduled_activity(agent, epoch) == token
            and agent.agent_id in occupant_ids
        )

    def _cs_draw_source(
        self,
        key: tuple[str, str, str, int],
        state: dict[str, Any],
        epoch: int,
        zone_name: str,
        token: str,
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
    ) -> tuple[str, KorkinAgent | None] | None:
        """The per-window source draw — first fired source wins.

        Order is the design's: a provisioned lot scheduled for this window
        fires deterministically (its Bernoulli was the voyage draw), then
        each shedding on-duty handler present draws once per window, then
        each shedding self-serve diner present draws once per window. A
        scheduled lot still lets the other arms draw: the pan is theirs
        only if the lot did not take it.
        """
        if self._cs_lot_plan.get(pathogen_id) == (
            zone_name, token, key[3],
        ):
            return ("provisioned_lot", None)
        if self.diagnostic_ablations.non_operating_disable_secondary_transmission:
            return None
        rates = self._cs_rates.get(pathogen_id, {})
        source = None
        if self._cs_handler_mode == "independent":
            source = self._cs_draw_handler_source(
                state, epoch, zone_name, occupants,
                pathogen_id, profile,
                rates.get("handler_event_probability", 0.0),
            )
        if source is None and self._cs_diner_mode == "independent":
            source = self._cs_draw_diner_source(
                state, epoch, zone_name, token, occupants,
                pathogen_id, profile,
                rates.get("diner_event_probability", 0.0),
            )
        return source

    def _cs_draw_handler_source(
        self,
        state: dict[str, Any],
        epoch: int,
        zone_name: str,
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        rate: float,
    ) -> tuple[str, KorkinAgent | None] | None:
        """One Bernoulli per (shedding on-duty handler, window)."""
        if rate <= 0.0:
            return None
        for agent in occupants:
            if agent.agent_id in state["handlers_drawn"]:
                continue
            if not self._on_service_duty(agent, zone_name, epoch):
                continue
            if not self._cs_source_eligible(agent, pathogen_id, profile):
                continue
            state["handlers_drawn"].add(agent.agent_id)
            if self._cs_rng.random() < rate * self._cs_posture:
                return ("ill_handler", agent)
        return None

    def _cs_draw_diner_source(
        self,
        state: dict[str, Any],
        epoch: int,
        zone_name: str,
        token: str,
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        rate: float,
    ) -> tuple[str, KorkinAgent | None] | None:
        """One Bernoulli per (shedding diner, self-serve meal window)."""
        if rate <= 0.0:
            return None
        if (
            self._dining_service_type(zone_name)
            not in PER_MEAL_TABLE_DINING_SERVICE_TYPES
        ):
            return None
        for agent in occupants:
            if agent.agent_id in state["diners_drawn"]:
                continue
            if self._scheduled_activity(agent, epoch) != token:
                continue
            if not self._cs_source_eligible(agent, pathogen_id, profile):
                continue
            state["diners_drawn"].add(agent.agent_id)
            if self._cs_rng.random() < rate * self._cs_posture:
                return ("ill_diner", agent)
        return None

    def _cs_source_eligible(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        profile: dict | None,
    ) -> bool:
        """True when the agent can source an event this epoch.

        The eligibility is shedding-now and not already excluded: a
        reported symptomatic handler or diner sits in ``quarantined_ids``
        under the shipped duty-exclusion policy and never sources (the
        residual source pool is asymptomatic, pre-symptomatic and
        unreported shedders — the documented hole, not a defect).
        """
        if agent.agent_id in self._quarantined_ids:
            return False
        if self._cabin_confinement_active(agent):
            return False
        return bool(
            agent.get_pathogen_shedding(pathogen_id, profile or {}) > 0.0,
        )

    def _cs_cohort(
        self,
        members: list[KorkinAgent],
        token: str,
        epoch: int,
    ) -> list[KorkinAgent]:
        """The window's dining cohort: assigned, dining, aboard."""
        return [
            agent for agent in members
            if self._scheduled_activity(agent, epoch) == token
            and agent.agent_id not in self._quarantined_ids
            and not getattr(agent, "ashore", False)
            and not agent.has_departed(epoch)
        ]

    def _cs_lot_mix(
        self,
        pathogen_id: str,
        *,
        source_location: str = SHIP_LOCATION,
    ) -> EmissionMix | None:
        """Mint the lot's imported lineage; the provisioning supply
        carries its own genotype, tagged ``imported:lot``. The
        ``source_location`` records which upstream provisioning source
        the lot boarded from — the resolved source id under
        ``lot_mint_model: "provisioned_source"``; the archived fiat grammar
        used ``SHIP_LOCATION`` (issue #1004)."""
        if self.strain_registry is None or pathogen_id == "_default":
            return None
        config = self.strain_configs.get(pathogen_id)
        genotype = ""
        source_mix = self._cs_ps_genotype_distribution.get(pathogen_id)
        if source_mix:
            genotypes = tuple(source_mix)
            probs = [float(source_mix[g]) for g in genotypes]
            genotype = str(self._cs_rng.choice(genotypes, p=probs))
        elif config is not None and config.prior_genotype_distribution:
            genotypes = tuple(config.prior_genotype_distribution)
            probs = [
                config.prior_genotype_distribution[g] for g in genotypes
            ]
            genotype = str(self._cs_rng.choice(genotypes, p=probs))
        strain = self.strain_registry.mint(
            pathogen_id,
            genotype=genotype,
            origin="imported:lot",
            source_location=source_location,
            phenotype=self._founder_phenotype(pathogen_id, genotype),
        )
        return single_strain_mix(
            strain.strain_id,
            source_agent_id=NO_SOURCE_AGENT,
            transmissibility=strain.transmissibility_multiplier,
        )

    def _handler_acute_lapse_gec(
        self,
        agent: KorkinAgent,
        pathogen_id: str,
        deposit_factor: float,
        profile: dict[str, Any] | None,
    ) -> float:
        """Liu 2013 stool-titre-scaled acute hygiene-lapse transfer (ADV-040 / ADV-083)."""
        if deposit_factor <= 0.0:
            return 0.0
        resolved = profile if profile is not None else self.pathogen_profiles.get(pathogen_id) or {}
        titre_log10 = agent.get_pathogen_stool_titre_log10(pathogen_id, resolved)
        if titre_log10 is None:
            return 0.0
        inf = agent.infections.get(pathogen_id) or {}
        host_mult = float(inf.get("shedding_multiplier", 1.0))
        strain_mult = float(inf.get("strain_shedding_multiplier", 1.0))
        if host_mult <= 0.0 or strain_mult <= 0.0:
            return 0.0
        base_gec = math.pow(
            10.0,
            float(self._cs_rng.uniform(*HANDLER_LAPSE_DEPOSIT_LOG10_GEC_RANGE)),
        )
        titre_scale = (
            math.pow(10.0, float(titre_log10) - HAND_LOAD_REFERENCE_PEAK_LOG10)
            * host_mult
            * strain_mult
        )
        return base_gec * titre_scale * deposit_factor

    def _cs_pan_deposit(
        self,
        source: tuple[str, KorkinAgent | None],
        state: dict[str, Any],
        pathogen_id: str,
        pan_servings: int,
        cs_block: dict[str, Any] | None,
        mix: EmissionMix | None | object = _MIX_UNSET,
        profile: dict[str, Any] | None = None,
    ) -> tuple[float, float, float | None, EmissionMix | None]:
        """(per-serving dose, pan mass, lot titre, strain mix).

        Lot pans carry the drawn item titre times a drawn serving mass;
        handler/diner pans carry the shedder's deposit composed exactly
        as ``_food_deposits`` composes it — contacts x per-contact
        transfer x hand load, depleting the hand. Pan→serving transfer
        is lossless (the declared conservative bound), so Σ credited can
        never exceed the pan mass either way. The titre slot is ``None``
        for shedder-sourced pans.

        ``mix`` is ``_MIX_UNSET`` for the v1 path (the pan's mix is built
        fresh from this pan's deposit); a contamination object passes
        the mix minted at its creation — possibly ``None`` — so the
        object's strain is taken once and never re-derived mid-span.
        """
        kind, agent = source
        if kind == "provisioned_lot":
            titre = self._cs_draw(
                self._cs_titre_spec(kind), pathogen_id, cs_block,
            )
            serving_mass = self._cs_draw(
                "serving_mass_g", pathogen_id, cs_block,
            )
            per_serving = titre * serving_mass
            return per_serving, per_serving * pan_servings, titre, (
                self._cs_lot_mix(pathogen_id)
            )
        hand = agent.hand_load_by_pathogen.get(pathogen_id, 0.0)
        deposit_factor = self._hand_deposit_factor(agent, pathogen_id)
        transfer = float(self._cs_rng.uniform(
            *HAND_TO_FOOD_TRANSFER_FRACTION_RANGE,
        )) * deposit_factor
        contacts = self._cs_source_contacts(
            kind, state, pathogen_id, cs_block,
        )
        steady_deposit = min(hand, max(0.0, contacts * transfer * hand))
        if kind == "ill_handler":
            # ADV-040 / ADV-083: scale acute post-defecation/emesis food-handler
            # hygiene-lapse seeding monotonically by host stool shedding titre
            # anchored at Liu et al. 2013 (10^2-10^3 GEC at reference peak 11.0
            # log10 GEC/g) and close the hand mass ledger via source_acute_lapse.
            lapse_gec = self._handler_acute_lapse_gec(
                agent, pathogen_id, deposit_factor, profile,
            )
            deposit = max(lapse_gec, steady_deposit)
            hand_debit = min(hand, deposit)
            lapse_credit = max(0.0, deposit - hand_debit)
        else:
            deposit = steady_deposit
            hand_debit = deposit
            lapse_credit = 0.0
        if lapse_credit > 0.0:
            self._hand_partition_add(
                pathogen_id, "source_acute_lapse", lapse_credit,
            )
        if hand_debit > 0.0:
            agent.hand_load_by_pathogen[pathogen_id] = hand - hand_debit
        if deposit > 0.0:
            self._hand_partition_add(
                pathogen_id, "sink_redeposited", deposit,
            )
        if mix is _MIX_UNSET:
            mix = (
                build_emission_mix(
                    self._emissions([(agent, deposit)], pathogen_id),
                )
                if self.strain_registry is not None
                else None
            )
        return deposit / max(pan_servings, 1), deposit, None, mix

    def _cs_source_contacts(
        self,
        kind: str,
        state: dict[str, Any],
        pathogen_id: str,
        cs_block: dict[str, Any] | None,
    ) -> float:
        """Contacts that formed the pan deposit, pro-rated to the window."""
        if kind == "ill_diner":
            return float(int(round(self._cs_draw(
                "diner_contacts_per_event", pathogen_id, cs_block,
            ))))
        window_epochs = state["end_epoch"] - state["start_epoch"] + 1.0
        day_share = window_epochs / max(self.clock.epochs_per_day, 1e-9)
        return (
            FOOD_HAND_CONTACTS_PER_DAY
            * FOOD_HANDLER_CONTACT_MULTIPLIER
            * day_share
        )

    def _cs_fire(
        self,
        source: tuple[str, KorkinAgent | None],
        state: dict[str, Any],
        epoch: int,
        zone_name: str,
        token: str,
        members: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
        matrix: ContactTracingMatrix,
        obj: dict[str, Any] | None = None,
    ) -> None:
        """Serve the pan: draw takers, fix the witness, queue the doses.

        The take-share draw decides who took a serving of this pan — a
        property of the item, drawn once per event — and the crowded-
        service bound caps servings at the pan's size. Every taker is
        then credited the first epoch they stand in the zone inside the
        window, which is also the honesty this mechanism needs: a dose
        only exists where the diner actually ate.

        ``obj`` is the contamination object emitting this pan when the
        emission is object-sourced (leg 2): the pan carries the object's
        id and serial, its mix is the object's single realized
        contamination state, and the v1 "first fired source wins"
        exclusivity slot is not taken — several objects may emit into
        the same (zone, window). Per-pan draws (take-share, pan size,
        contacts, transfer) stay per-window draws — service and
        shedder-hand properties, not the contamination event.
        """
        kind, source_agent = source
        cs_block = (profile or {}).get("common_source_events", {})
        take_share = self._cs_draw("item_take_share", pathogen_id, cs_block)
        pan_servings = max(1, int(round(self._cs_draw(
            "pan_servings", pathogen_id, cs_block,
        ))))
        cohort = self._cs_cohort(members, token, epoch)
        takers = [
            a for a in cohort if self._cs_rng.random() < take_share
        ]
        if len(takers) > pan_servings:
            idx = self._cs_rng.choice(
                len(takers), size=pan_servings, replace=False,
            )
            takers = [takers[int(i)] for i in idx]
        per_serving, pan_mass, lot_titre, mix = self._cs_pan_deposit(
            source, state, pathogen_id, pan_servings, cs_block,
            mix=_MIX_UNSET if obj is None else obj["mix"],
            profile=profile,
        )
        if obj is not None:
            obj["pan_serial"] += 1
        self._cs_event_counter += 1
        event = {
            "event_id": f"cs-{pathogen_id}-{self._cs_event_counter}",
            "pathogen_id": pathogen_id,
            "zone": zone_name,
            "meal": token,
            "service_type": self._dining_service_type(zone_name),
            "source_kind": kind,
            "source_agent_id": (
                source_agent.agent_id if source_agent is not None else None
            ),
            "object_id": obj["object_id"] if obj is not None else None,
            "pan_serial": obj["pan_serial"] if obj is not None else None,
            "food_safety_posture": self._cs_posture,
            "start_epoch": epoch,
            "end_epoch": state["end_epoch"],
            "pan_mass": float(pan_mass),
            "per_serving_dose": float(per_serving),
            "cohort_size": len(cohort),
            "servings_taken": len(takers),
            "taker_ids": sorted(a.agent_id for a in takers),
        }
        if lot_titre is not None:
            event["lot_titre_gec_per_g"] = float(lot_titre)
        matrix.common_source_events.append(event)
        self._cs_event_log.append(event)
        if obj is None:
            state["event"] = event
        state["pans"].append({
            "event": event,
            "pending": {a.agent_id for a in takers},
            "mix": mix,
            "per_serving": per_serving,
            "object": obj,
        })
        if obj is not None:
            obj["pans_emitted"] += 1
            obj["windows_covered"] += 1
            obj["servings_served"] += len(takers)
            self.common_source_telemetry["servings_served"] += int(len(takers))
            served_key = f"servings_served_{kind}"
            if served_key in self.common_source_telemetry:
                self.common_source_telemetry[served_key] += int(len(takers))
            self.common_source_telemetry["object_windows"] += 1
        self.common_source_telemetry[f"events_{kind}"] += 1
        self._cs_count_pan(state)

    def _cs_credit_pending(
        self,
        state: dict[str, Any],
        occupants: list[KorkinAgent],
        agent_doses: dict[int, float],
        agent_pathway_doses: dict[int, dict[str, float]],
        matrix: ContactTracingMatrix,
        pathogen_id: str,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Credit every pan's pending takers the epoch they appear in
        the zone.

        A meal's seating stagger means a taker may not stand in the zone
        at the epoch the pan is emitted; the serving is credited on
        first presence inside the window and each taker is dosed at most
        once PER PAN — a window now holds one pending set per pan, since
        a provisioned-lot object emits several pans into the same zone
        over its life (and several may share a window).
        """
        pans = state.get("pans")
        if not pans:
            return
        present = {a.agent_id for a in occupants}
        for pan in pans:
            due = sorted(
                aid for aid in pan["pending"] if aid in present
            )
            if not due:
                continue
            dose = pan["per_serving"]
            mix = pan["mix"]
            event = pan["event"]
            obj = pan.get("object")
            for aid in due:
                credited_dose = self._accumulate(
                    aid, "common_source_food", dose,
                    agent_doses, agent_pathway_doses,
                    attribution(ledger, mix),
                )
                if event["source_kind"] in _CS_SUPPLY_SOURCE_KINDS:
                    supply = self._cs_supply_doses.setdefault(
                        pathogen_id, {},
                    )
                    supply[aid] = supply.get(aid, 0.0) + credited_dose
                matrix.common_source_exposures.append({
                    "target_id": aid,
                    "zone": event["zone"],
                    "pathogen_id": pathogen_id,
                    "event_id": event["event_id"],
                    "object_id": event.get("object_id"),
                    "source_kind": event["source_kind"],
                    "source_agent_id": event.get("source_agent_id"),
                    "dose": float(credited_dose),
                })
                self.common_source_telemetry["takers_served"] += 1
                self.common_source_telemetry["exposures"] += 1
                self.common_source_telemetry[
                    "dose_credited"
                ] += credited_dose
                if obj is not None:
                    obj["dose_credited"] += credited_dose
                pan["pending"].discard(aid)

    # ── Pathway 6: Environmental Source ─────────────────────────────

    def _zone_matches(self, zone_name: str, patterns: list[str]) -> bool:
        """True if zone_name matches any exact or fnmatch-style pattern."""
        for pat in patterns:
            if zone_name == pat or fnmatch.fnmatch(zone_name, pat):
                return True
        return False

    def _food_zone_multiplier(self, zone_name: str) -> float:
        """Food contamination dose multiplier for a Dining zone."""
        if zone_name in self.food_zone_multipliers:
            return float(self.food_zone_multipliers[zone_name])
        # Infer from dining_service_type if catalogued via zone name heuristics
        return 1.0

    def _pathway_environmental(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None = None,
        pathogen_id: str = "_default",
        profile: dict | None = None,
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Environmental source pathway (HVAC-systemic or zone-scoped).

        Legacy mode (no ``source_zones``): ship-wide HVAC biofilm load
        delivers to every zone. Zone-scoped mode: per-zone reservoirs in
        matching source zones with probabilistic exposure.
        """
        ec = (profile or {}).get("environmental_contamination", {})
        if not ec.get("enabled", False):
            return

        source_zones = self._env_source_zone_patterns(
            pathogen_id, ec.get("source_zones"),
        )
        if source_zones:
            self._pathway_environmental_zone_scoped(
                zone_occupants, agent_doses, matrix, agent_pathway_doses,
                source_zones=source_zones,
                pathogen_id=pathogen_id, profile=profile or {}, ledger=ledger,
            )
            return

        load = self.environmental_load.get(pathogen_id, 0.0)
        if "colonization_rate_per_day" in ec:
            col_factor = self.clock.growth_factor_per_epoch(
                1.0 + float(ec["colonization_rate_per_day"]),
            )
        else:
            col_factor = self.clock.growth_factor_per_epoch(
                1.0 + float(ec.get("colonization_rate_per_epoch", 0.0)),
            )

        # Grow the HVAC biofilm load
        load *= col_factor
        self.environmental_load[pathogen_id] = load

        if load <= 0:
            return

        env_attribution = self._environmental_attribution(
            ledger, pathogen_id, SHIP_WIDE_ZONE, load,
        )

        # Deliver to all zones (environmental pathogen is HVAC-systemic)
        for zone_name, occupants in zone_occupants.items():
            volume = self.zone_volumes.get(zone_name, 100.0)
            delivered = load * self.env_delivery_fraction_per_epoch
            concentration = delivered / max(volume, 1.0)

            susceptible = self._get_susceptible(occupants, pathogen_id)
            for target in susceptible:
                dose = concentration * self.inhaled_air_volume_m3_per_epoch
                dose *= self.hvac_airborne_scalar
                dose = self._accumulate(
                    target.agent_id, "environmental", dose,
                    agent_doses, agent_pathway_doses, env_attribution,
                )

                matrix.environmental_exposures.append({
                    "target_id": target.agent_id,
                    "zone": zone_name,
                    "pathogen_id": pathogen_id,
                    "environmental_load": float(load),
                    "delivered_mass": float(delivered),
                    "dose": float(dose),
                })

    def _env_source_zone_patterns(
        self,
        pathogen_id: str,
        declared: Any,
    ) -> list[str]:
        """Declared source patterns plus every zone a hazard emitter covers
        targeting this id, and — for armed substances — every zone already
        holding pool mass (transported fields reach zones no emitter named).
        """
        patterns = [str(p) for p in (declared or [])]
        model = self.hazard_model
        if model is None:
            return patterns
        extra = set(model.emitter_zones_for(pathogen_id))
        if model.is_substance(pathogen_id):
            # A substance's transported pool reaches zones no emitter named.
            extra |= set(self.env_contamination.get(pathogen_id) or {})
        for zone in sorted(extra):
            if not self._zone_matches(zone, patterns):
                patterns.append(zone)
        return patterns

    def _deposit_hazard_sources(self, epoch: int) -> None:
        """Add each armed emitter's epoch output to its zone pool."""
        model = self.hazard_model
        if model is None:
            return
        for pid, deposits in model.epoch_deposits(epoch).items():
            pool = self.env_contamination.setdefault(pid, {})
            for zone_name, mass in deposits.items():
                pool[zone_name] = pool.get(zone_name, 0.0) + mass

    def _pathway_environmental_zone_scoped(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        *,
        source_zones: list[str],
        pathogen_id: str,
        profile: dict[str, Any],
        ledger: StrainDoseLedger | None = None,
    ) -> None:
        """Per-zone environmental reservoirs (Legionella spa / C.diff spores)."""
        ec = profile.get("environmental_contamination", {})
        emission, p_expose, spore_decay, col_factor = self._env_zone_rates(ec)
        reservoirs = self.env_contamination.setdefault(pathogen_id, {})

        # Grow / decay matching zones; ensure keys exist for occupied matches
        self._grow_env_reservoirs(
            zone_occupants, source_zones, reservoirs, ec,
            col_factor * max(0.0, 1.0 - spore_decay), pathogen_id, profile,
        )

        for zone_name, occupants in zone_occupants.items():
            if not self._zone_matches(zone_name, source_zones):
                continue
            contamination = float(reservoirs.get(zone_name, 0.0))
            if contamination <= 0.0:
                continue
            self._env_zone_exposure(
                zone_name, occupants, contamination, emission, p_expose,
                agent_doses, matrix, agent_pathway_doses, pathogen_id, ledger,
            )

    def _env_zone_rates(
        self,
        ec: dict[str, Any],
    ) -> tuple[float, float, float, float]:
        """(emission, p_expose, spore_decay, col_factor) for this epoch."""
        emission = self.clock.amount_per_epoch(
            float(
                ec.get(
                    "base_emission_rate_per_day",
                    ec.get("base_emission_rate", 0.001),
                ),
            ),
        )
        p_expose = (
            self.clock.probability_per_epoch(float(ec["exposure_probability_per_day"]))
            if "exposure_probability_per_day" in ec
            else self.clock.probability_per_epoch(
                float(ec.get("exposure_probability_per_epoch", 0.1)),
            )
        )
        spore_decay = (
            self.clock.decay_per_epoch(float(ec["spore_decay_rate_per_day"]))
            if "spore_decay_rate_per_day" in ec
            else self.clock.decay_per_epoch(
                float(ec.get("spore_decay_rate_per_epoch", 0.0)),
            )
        )
        col_factor = (
            self.clock.growth_factor_per_epoch(
                1.0 + float(ec["colonization_rate_per_day"]),
            )
            if "colonization_rate_per_day" in ec
            else self.clock.growth_factor_per_epoch(
                1.0 + float(ec.get("colonization_rate_per_epoch", 0.0)),
            )
        )
        return emission, p_expose, spore_decay, col_factor

    def _grow_env_reservoirs(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        source_zones: list[str],
        reservoirs: dict[str, float],
        ec: dict[str, Any],
        factor: float,
        pathogen_id: str,
        profile: dict[str, Any],
    ) -> None:
        """Grow/decay each matching zone's reservoir by its factor.

        Armed hazard substances also iterate zones that already carry pool
        mass — an emitter's or a transported field's zone decays whether or
        not anyone occupies it this epoch.
        """
        zone_names: Iterable[str] = zone_occupants
        model = self.hazard_model
        if model is not None and model.is_substance(pathogen_id):
            zone_names = set(zone_occupants) | set(reservoirs)
        for zone_name in zone_names:
            if not self._zone_matches(zone_name, source_zones):
                continue
            level = float(reservoirs.get(zone_name, 0.0))
            if level <= 0.0 and zone_name not in reservoirs:
                level = float(ec.get("baseline_environmental_load", 0.0))
            deposited = self._update_env_reservoir_strains(
                pathogen_id, zone_name, level, factor,
                zone_occupants.get(zone_name, []), profile,
            )
            reservoirs[zone_name] = max(level * factor + deposited, 0.0)

    def _env_zone_exposure(
        self,
        zone_name: str,
        occupants: list[KorkinAgent],
        contamination: float,
        emission: float,
        p_expose: float,
        agent_doses: dict[int, float],
        matrix: ContactTracingMatrix,
        agent_pathway_doses: dict[int, dict[str, float]] | None,
        pathogen_id: str,
        ledger: StrainDoseLedger | None,
    ) -> None:
        """Draw each susceptible's exposure against one zone's reservoir."""
        susceptible = self._get_susceptible(occupants, pathogen_id)
        env_attribution = self._environmental_attribution(
            ledger, pathogen_id, zone_name, contamination,
        )
        for target in susceptible:
            if self.rng.random() >= p_expose:
                continue
            dose = self._accumulate(
                target.agent_id, "environmental", contamination * emission,
                agent_doses, agent_pathway_doses, env_attribution,
            )
            matrix.environmental_exposures.append({
                "target_id": target.agent_id,
                "zone": zone_name,
                "pathogen_id": pathogen_id,
                "environmental_load": float(contamination),
                "dose": float(dose),
                "zone_scoped": True,
            })

    # ── Multi-pathogen shedder/susceptible helpers ─────────────────────

    def _get_shedders(
        self,
        occupants: list[KorkinAgent],
        pathogen_id: str,
        profile: dict | None,
    ) -> list[tuple[KorkinAgent, float]]:
        """Return (agent, shedding_value) for agents shedding this pathogen."""
        if pathogen_id == "_default":
            return [
                (a, a.current_shedding)
                for a in occupants
                if a.is_infected and a.current_shedding > 0
            ]
        prof = profile or {}
        cache = self._epoch_shedding_cache
        if cache is None:
            return [
                (a, sv)
                for a in occupants
                if (sv := a.get_pathogen_shedding(pathogen_id, prof)) > 0
            ]
        prof_key = id(profile) if profile else 0
        result = []
        for a in occupants:
            if not a.infections or pathogen_id not in a.infections:
                continue
            ckey = (a.agent_id, pathogen_id, prof_key)
            sv = cache.get(ckey)
            if sv is None:
                sv = a.get_pathogen_shedding(pathogen_id, prof)
                cache[ckey] = sv
            if sv > 0:
                result.append((a, sv))
        return result

    def _get_susceptible(
        self,
        occupants: list[KorkinAgent],
        pathogen_id: str,
    ) -> list[KorkinAgent]:
        """Return agents this pathogen can still challenge.

        Naive agents always. Additionally, once variant surveillance is on: an
        already-infected agent when a second lineage can establish, and an
        immune agent when the pathogen has a ``cross_immunity`` matrix — an
        escape mutant that never reaches an immune host can never be seen to
        escape anything.
        """
        result = []
        challengeable = pathogen_id != "_default" and self.strain_registry is not None
        for a in occupants:
            if _agent_is_embarkation_immune(a, pathogen_id) and not (
                challengeable and self._genotype_aware(pathogen_id)
            ):
                continue
            if pathogen_id == "_default":
                if a.infection_status == InfectionStatus.SUSCEPTIBLE:
                    result.append(a)
            elif not a.is_infected_with(pathogen_id) or (
                challengeable and self._superinfection_open(pathogen_id)
            ):
                result.append(a)
        return result

    def _genotype_aware(self, pathogen_id: str) -> bool:
        """True when this pathogen's immunity is genotype-specific."""
        config = self.strain_configs.get(pathogen_id)
        return config is not None and bool(config.cross_immunity)

    # ── Per-zone contact summary ─────────────────────────────────────

    def _build_zone_contact_summary(
        self,
        zone_occupants: dict[str, list[KorkinAgent]],
        matrix: ContactTracingMatrix,
        active_pathogens: list[str],
    ) -> list[dict[str, Any]]:
        """Summarize epoch occupancy and contact intensity per zone.

        Surfaces the same ``zone_occupants`` map used for transmission so
        analysis can verify mixing (e.g. Medical zones are not a sick-call
        gathering point — sick-call is roster-only).
        """
        shared_by_zone: dict[str, int] = {}
        for row in matrix.shared_room_exposures:
            z = row.get("zone", "")
            shared_by_zone[z] = shared_by_zone.get(z, 0) + 1

        droplet_by_zone: dict[str, int] = {}
        for row in matrix.droplet_exposures:
            z = row.get("zone", "")
            droplet_by_zone[z] = droplet_by_zone.get(z, 0) + 1

        infection_by_zone: dict[str, int] = {}
        for row in matrix.transmission_events:
            z = row.get("zone", "")
            infection_by_zone[z] = infection_by_zone.get(z, 0) + 1

        summary: list[dict[str, Any]] = []
        for zone_name in sorted(zone_occupants.keys()):
            occupants = zone_occupants[zone_name]
            if not occupants:
                continue
            occupant_ids = sorted(a.agent_id for a in occupants)
            shedder_ids: set[int] = set()
            for pathogen_id in active_pathogens:
                profile = self.pathogen_profiles.get(pathogen_id, {})
                for agent, _sv in self._get_shedders(
                    occupants, pathogen_id, profile or None,
                ):
                    shedder_ids.add(agent.agent_id)
            sorted_shedders = sorted(shedder_ids)
            summary.append({
                "zone": zone_name,
                "occupant_count": len(occupant_ids),
                "occupant_ids": occupant_ids,
                "shedder_count": len(sorted_shedders),
                "shedder_ids": sorted_shedders,
                "shared_room_exposure_count": shared_by_zone.get(zone_name, 0),
                "droplet_exposure_count": droplet_by_zone.get(zone_name, 0),
                "infection_count": infection_by_zone.get(zone_name, 0),
            })
        return summary

    # ── State management ─────────────────────────────────────────────

    def _update_surface_pools(
        self, _zone_occupants: dict[str, list[KorkinAgent]],
    ) -> None:
        """Apply surface decay after fomite interactions."""
        for pathogen_id, pools in self.surface_pools_by_pathogen.items():
            survival = self._surface_survival(
                self.pathogen_profiles.get(pathogen_id),
            )
            for zone_name in pools:
                self._scale_surface_mass(pathogen_id, zone_name, survival)
        # Emesis patches see the same one-epoch survival as the zone pool --
        # same surface, same decay -- then drop anything that fell to ~0.
        for pathogen_id, patches_by_unit in (
            self.emesis_patch_pools_by_pathogen.items()
        ):
            survival = self._surface_survival(
                self.pathogen_profiles.get(pathogen_id),
            )
            for zone_name, patches in list(patches_by_unit.items()):
                kept = [
                    p for p in patches
                    if self._scale_emesis_patch(p, survival) > 0.0
                ]
                if kept:
                    patches_by_unit[zone_name] = kept
                else:
                    del patches_by_unit[zone_name]
        tracked_zones = {
            zone_name
            for pools in self.surface_pools_by_pathogen.values()
            for zone_name in pools
        }
        default_survival = self._surface_survival()
        for zone_name in self.surface_pools:
            if zone_name not in tracked_zones:
                self._scale_surface_mass(
                    "_default", zone_name, default_survival,
                )
        self._decay_surface_composition()
        self._step_routine_surface_cleaning()
        self._step_outbreak_surface_cleaning()

    def _update_prev_occupancy(
        self, zone_occupants: dict[str, list[KorkinAgent]],
    ) -> None:
        """Snapshot current occupancy for next epoch's fomite trailing."""
        self._prev_zone_occupants = {}
        self._prev_zone_shedders = {}
        snapshot = dict(zone_occupants)
        snapshot.update(self._cabin_compartments(zone_occupants))
        for zone_name, occupants in snapshot.items():
            self._prev_zone_occupants[zone_name] = {
                a.agent_id for a in occupants
            }
            self._prev_zone_shedders[zone_name] = [
                a.agent_id for a in occupants
                if a.is_infected and a.current_shedding > 0
            ]


def build_hvac_downstream_map(
    airflow_paths: dict[str, Any],
    passive_link_mode: str = "bidirectional",
) -> dict[str, list[str]]:
    """Build a map of zone → downstream zones from air_flow_paths.json.

    A zone B is downstream of zone A if there is any airflow path
    (HVAC recirculation, cross-zone link, or adjacency) from A → B.

    ``passive_link_mode`` follows ``hvac.passive_link_mode``
    (CONTAM-BIDIR-01): under the default ``"bidirectional"`` a passive
    cross-zone link adds reverse edges too — matching the ContamX
    orifice it exports as and the native bridge's own paths — while
    ``"oneway"`` restores the labelled pre-change baseline.
    """
    from engines.py_contam_bridge import cross_zone_link_bidirectional

    downstream: dict[str, list[str]] = {}

    # From HVAC zones: rooms within the same HVAC zone are all mutually downstream
    for hvac_zone in airflow_paths.get("hvac_zones", []):
        rooms = hvac_zone.get("rooms", [])
        for room in rooms:
            others = [r for r in rooms if r != room]
            downstream.setdefault(room, []).extend(others)

    # From cross-zone links: map HVAC zone → rooms, then add downstream
    zone_rooms: dict[str, list[str]] = {}
    for hvac_zone in airflow_paths.get("hvac_zones", []):
        zone_rooms[hvac_zone["id"]] = hvac_zone.get("rooms", [])

    for link in airflow_paths.get("cross_zone_links", []):
        # A non-group endpoint is a bare room id, matching both the export
        # lane (a ContamX zone is a room) and the native bridge's
        # _get_zone_rooms resolution (CONTAM-XZONE-01).
        from_rooms = zone_rooms.get(link["from"], [link["from"]])
        to_rooms = zone_rooms.get(link["to"], [link["to"]])
        room_pairs = [(fr, tr) for fr in from_rooms for tr in to_rooms]
        if cross_zone_link_bidirectional(link, passive_link_mode):
            room_pairs += [(tr, fr) for fr in from_rooms for tr in to_rooms]
        for fr, tr in room_pairs:
            downstream.setdefault(fr, []).append(tr)

    # From adjacency: direct room-to-room connections
    for adj in airflow_paths.get("adjacency", []):
        downstream.setdefault(adj["from"], []).append(adj["to"])
        downstream.setdefault(adj["to"], []).append(adj["from"])

    # Deduplicate
    for zone in downstream:
        downstream[zone] = list(set(downstream[zone]))

    return downstream


def _ambient_opening_exchange_rate(
    record: dict[str, Any],
    axis: Mapping[str, float],
) -> float:
    """Native exchange rate of one ambient opening: record, then type axis."""
    declared = record.get("exchange_m3h")
    if declared is not None:
        return float(declared)
    opening_type = str(record["type"])
    if opening_type not in axis:
        raise ValueError(
            "ambient_openings entry for "
            f"{record['zone']!r} declares no exchange_m3h and "
            f"hvac.ambient_exchange_m3h has no rate for type "
            f"{opening_type!r}",
        )
    return float(axis[opening_type])


def _ambient_opening_ach_contributions(
    airflow_paths: dict[str, Any],
    zone_volumes: Mapping[str, float] | None,
    ambient_exchange_m3h: Mapping[str, float] | None,
) -> dict[str, float]:
    """Room -> ACH contributed by positive ambient-opening exchange.

    ``exchange_m3h = 0.0`` records contribute nothing and never create a
    map entry, so a zero make-up louvre cannot override the zone's declared
    HVAC rate or its undeclared-zone fallback.
    """
    from engines.py_contam_bridge import ambient_opening_records

    axis = dict(ambient_exchange_m3h or {})
    exchange_by_zone: dict[str, float] = {}
    for record in ambient_opening_records(airflow_paths):
        rate = _ambient_opening_exchange_rate(record, axis)
        if rate <= 0.0:
            continue
        zone = str(record["zone"])
        exchange_by_zone[zone] = exchange_by_zone.get(zone, 0.0) + rate

    volumes = dict(zone_volumes or {})
    rates: dict[str, float] = {}
    for zone, exchange in exchange_by_zone.items():
        volume = float(volumes.get(zone, 0.0))
        if not math.isfinite(volume) or volume <= 0.0:
            raise ValueError(
                "ambient_openings positive exchange needs a positive "
                f"volume_m3 for {zone!r}, got {volumes.get(zone)!r}",
            )
        rates[zone] = exchange / volume
    return rates


def room_air_changed_zones(
    airflow_paths: dict[str, Any],
    zone_volumes: Mapping[str, float] | None = None,
    ambient_exchange_m3h: Mapping[str, float] | None = None,
) -> frozenset[str]:
    """Zones whose positive openings change the room-air exchange map.

    The sole-active ``ambient_on`` map is the AHU-only contribution plus each
    zone's positive opening exchange, so the witness set is exactly where
    that opening contribution is positive.
    """
    return frozenset(
        zone
        for zone, opening_ach in _ambient_opening_ach_contributions(
            airflow_paths, zone_volumes, ambient_exchange_m3h,
        ).items()
        if opening_ach > 0.0
    )


def _hvac_zone_clean_air_rate(
    hvac_zone: Mapping[str, Any],
    *,
    default_duty: float,
    default_oa: float,
    default_filter: float,
    outdoor_air_fraction_override: float | None,
    filter_efficiency: float | None,
) -> float:
    """Return the clean-air removal rate declared by one HVAC zone."""
    ach = float(hvac_zone.get("ach", 6.0))
    duty = max(float(hvac_zone.get("hvac_duty", default_duty)), 0.0)
    declared_oa = float(hvac_zone.get("oa_fraction", default_oa))
    if duty <= 0.0:
        return ach if declared_oa >= 1.0 else 0.0
    oa_raw = (
        outdoor_air_fraction_override
        if outdoor_air_fraction_override is not None
        else declared_oa
    )
    oa = min(max(float(oa_raw), 0.0), 1.0)
    eff_raw = (
        filter_efficiency
        if filter_efficiency is not None
        else hvac_zone.get("filter_efficiency", default_filter)
    )
    eff = min(max(float(eff_raw), 0.0), 1.0)
    clean_air_fraction = oa + (1.0 - oa) * eff
    return ach * duty * clean_air_fraction


def build_zone_air_exchange_map(
    airflow_paths: dict[str, Any],
    zone_volumes: Mapping[str, float] | None = None,
    ambient_exchange_m3h: Mapping[str, float] | None = None,
    *,
    map_arm: str = DEFAULT_ROOM_AIR_MAP_ARM,
    outdoor_air_fraction_override: float | None = None,
    filter_efficiency: float | None = None,
) -> dict[str, float]:
    """Room -> clean air changes removed per hour, from platform airflow data.

    For an AHU with supply turnover ``ach * hvac_duty`` (``Q_supply / V_zone``),
    recirculated return air returns ``(1 - oa_fraction) * (1 - filter_efficiency)``
    of suspended aerosol back into the room. The net intra-room clean-air
    removal rate is therefore (ADV-151 / ADV-139):

        ``ach * hvac_duty * (oa_fraction + (1 - oa_fraction) * filter_efficiency)``

    matching ``Q_supply * (oa + (1 - oa) * eta) / V_zone`` with zero mass-balance
    error against the CONTAM return/supply split (``_build_one_hvac_zone_paths``).
    A branch declaring ``hvac_duty: 0`` with ``oa_fraction: 1.0`` is a dedicated
    exhaust fan (sanitary extract): it is not on the AHU duty cycle, is not
    retyped by ``outdoor_air_fraction_override``, and removes room air at ``ach``.
    Positive ``ambient_openings`` exchange adds ``sum(exchange_m3h) / volume_m3``
    on top (ROOM-AIR-01-AMBIENT-EXCHANGE-01); zero-exchange records add nothing.
    Balcony outdoor-air exchange (``Q_balcony / V_zone``) is added in
    ``_unit_air_exchange_rate`` for ``balcony_partial`` corridors. Rooms with no
    HVAC entry and no positive opening get no entry, and the engine reads absence
    as zero declared ventilation.

    Sole-active ``map_arm="ambient_on"`` adds positive declared opening
    exchange; retired ``ambient_off`` fails closed.
    """
    if map_arm not in ROOM_AIR_MAP_ARMS:
        raise ValueError(
            f"map_arm={map_arm!r} is retired or unsupported "
            "(see git tag pre-legacy-toggle-cleanup); only 'ambient_on' is supported",
        )
    default_duty = float(airflow_paths.get("hvac_duty", 1.0))
    default_oa = float(airflow_paths.get("oa_fraction", 0.2))
    default_filter = float(airflow_paths.get("filter_efficiency", 0.0))
    rates: dict[str, float] = {}
    for hvac_zone in airflow_paths.get("hvac_zones", []):
        rate = _hvac_zone_clean_air_rate(
            hvac_zone,
            default_duty=default_duty,
            default_oa=default_oa,
            default_filter=default_filter,
            outdoor_air_fraction_override=outdoor_air_fraction_override,
            filter_efficiency=filter_efficiency,
        )
        for room in hvac_zone.get("rooms", []):
            rates[room] = rate
    opening_ach_by_zone = _ambient_opening_ach_contributions(
        airflow_paths,
        zone_volumes,
        ambient_exchange_m3h,
    )
    for zone, opening_ach in opening_ach_by_zone.items():
        rates[zone] = rates.get(zone, 0.0) + opening_ach
    return rates
