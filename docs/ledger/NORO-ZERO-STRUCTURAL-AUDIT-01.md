# NORO-ZERO-STRUCTURAL-AUDIT-01
**Date:** 2026-12-05
**Commit:** 98787b35e3f6911826814a6623ea4aee1f7125fd
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 98787b35e3f6911826814a6623ea4aee1f7125fd

Structural audit of the five accumulated norovirus zeros Benjamin flagged:
"I'm fairly confused about the status of these zeros. It feels like a
structural defect." The verdict is mixed. Exactly one listed zero was a real
structural defect — the pre-repair empty-hand pan starvation — and it is
already repaired. The current-main zeros are not one hidden structural defect.
H1, the symptomatic-exclusion contradiction, is refuted both statically and by
natural-voyage execution witnesses.

## 1. Classification

| accumulated zero | classification | audit verdict |
|---|---|---|
| aboard-sourced common-source arms at probe seeds 8105/8106 | **upstream-starvation symptom** | Not empty by construction. The expedition probe seeds board no infected crew, while both arms on that hull need a shedding crew host (handler directly; diner through crew-mess assignment). Larger hulls produce natural overlaps and natural object/event firing. |
| declared `q_source = 0.0005` producing zero contaminated lots | **legitimately-rare-at-declared-value** | At 21 expedition stations the mean is 0.0105 contaminated station-lots per voyage; zero in both probe seeds has probability about 0.979 under the implemented independent-station draw. No `lots × q_source` contradiction exists. |
| 144-voyage contact/opportunity array with no outbreak or VSP posting | **legitimately-rare-at-declared-value** | This is an outcome-null, not a channel zero. Measured attack and reported-case rates sit orders below the 3% VSP posting denominators; nothing in the array proves an impossible gate. |
| zero emesis events on the probe seeds | **upstream-starvation symptom** | The starved population is the onboard residual acute-emetic window, not emesis machinery. Probe hosts either are not symptomatic onboard or have already passed their vomiting episodes ashore; spirit and mega voyages fire emesis naturally. |
| pre-repair pan starvation from empty hands | **structural-defect** | True defect, already diagnosed and repaired in PR #1456: surface-to-hand pickup was restricted to challengeable targets, leaving infected source hands artificially empty. |

## 2. Measurement coordinate

The new local evidence was measured with the committed harness
`tools/diag/noro_upstream_driver_audit.py`; its summary JSON is a reproducible
local artifact and is deliberately not committed (the clock-unit guard scans
every committed JSON, and this ledger's inline tables are the durable record).
The harness replays the frozen
`fl_probe_q_base` boarding/dose/surveillance coordinate on seeds 8105/8106 for
144 hourly epochs, re-sited to each catalogued cruise hull's declared total
population. One correction of record, caught in review and verified by direct
measurement: the re-siting moves only the total. Agent allocation runs on the
configured class fractions of the total
(`engines/infection_dynamics_bridge.py::_allocate_class_counts`, lines
2896–2905), so the `ship_graph.agent_roles.passenger_fraction` override the
harness sets is dead config — as is the frozen probe's own 0.70 override. The
realized role splits, measured from the instantiated agents, are 316/134 on
expedition_cruise_450, 1338/572 on classic_cruise_1900, 2100/900 on
spirit_cruise_3000, and 4900/2100 on mega_cruise_5000, not the nominal
complements (300/150, 1350/560, 2100/900, 5000/2000). The expedition rows
therefore share the frozen probe's own population structure exactly, which is
why their import counts reproduce the original probe measurements. Every
number in this entry is a measurement of the realized population as run; the
harness now reports `realized_passengers`/`realized_crew` in its payload. It
wraps execution witnesses without consuming RNG:
pre-transmission host-state census, common-source eligibility/object/event
counters, emesis deposition records, infection calls, provisioned-lot
witnesses, and summed naive hazard.

| hull | seed | boarded infected | onboard acquisitions | shedding host-epochs | symptomatic host-epochs | handler-eligible host-epochs | diner-eligible host-epochs | emesis episodes | common-source objects/events | contaminated lots | summed naive hazard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| expedition_cruise_450 | 8105 | 1 (0 crew) | 0 | 144 | 20 | 0 | 0 | 0 | 0/0 | 0 | 2.180270e-07 |
| expedition_cruise_450 | 8106 | 3 (0 crew) | 0 | 430 | 0 | 0 | 0 | 0 | 0/0 | 0 | 0.000372073 |
| classic_cruise_1900 | 8105 | 4 (1 crew) | 0 | 437 | 61 | 1 | 2 | 0 | 0/0 | 0 | 6.100217e-05 |
| classic_cruise_1900 | 8106 | 7 (0 crew) | 0 | 793 | 0 | 0 | 0 | 0 | 0/0 | 0 | 0.0696534 |
| spirit_cruise_3000 | 8105 | 10 (2 crew) | 1 | 1459 | 50 | 0 | 748 | 2 | 0/0 | 0 | 1.006146 |
| spirit_cruise_3000 | 8106 | 8 (1 crew) | 0 | 947 | 0 | 84 | 371 | 0 | 8/32 | 0 | 0.0279203 |
| mega_cruise_5000 | 8105 | 20 (3 crew) | 14 | 3493 | 557 | 155 | 1531 | 23 | 6/0 | 0 | 11.794904 |
| mega_cruise_5000 | 8106 | 21 (4 crew) | 0 | 2718 | 18 | 156 | 864 | 1 | 7/17 | 0 | 0.0361917 |

These are two paired reference seeds per hull, not incidence effect sizes. They
are sufficient as execution witnesses and as a smoke floor; they do not estimate
a rare-event frequency.

## 3. H1: symptomatic-exclusion contradiction is refuted

Static gate facts on the measured SHA:

- `engines/transmission_core.py::_cs_source_eligible` (lines 17044–17064)
  accepts positive shedding unless the host is in `_quarantined_ids` or active
  cabin confinement. It does **not** require symptomatic infection.
- `engines/transmission_core.py::_cs_span_eligibility` (lines 16783–16805)
  conjoins that source test with food-service duty for `ill_handler`, or with a
  self-serve dining assignment for `ill_diner`.
- `engines/transmission_core.py::_on_service_duty` (lines 4835–4855) requires
  a crew food employee, matching `work_zone`, and scheduled `Work`.
- `orchestrator_epoch.py::step_crew_duty_exclusion` (lines 1785–1825) excludes
  only a crew member who is both currently symptomatic and already in
  `ever_reported_ids`; `orchestrator_init.py::update_ever_reported_ids` (lines
  1081–1104) adds symptomatic agents only after syndromic true-positive
  identification. Symptom onset alone is not the eligibility inverse.
- The frozen probe coordinate does not enable `crew_duty_exclusion` at all. The
  operative exclusion in these voyages is ordinary onset detection/escort into
  quarantine. This does not rescue H1: even under the duty-exclusion machinery,
  symptomatic infection is not a required input to common-source eligibility.

Measured natural-execution facts:

- Classic seed 8105 boards one symptomatic infected food-service crew member.
  That host is handler-eligible at epoch 0 and diner-eligible at epochs 0–1,
  while symptomatic and before escort admission; from epoch 2 it is quarantined
  and source-ineligible. A symptomatic state therefore can satisfy the whole
  conjunction in a natural realization.
- Mega seed 8105 measures positive handler-eligible host-epochs in every
  current-state bucket used by the census: 14 symptomatic, 7 post-symptomatic,
  and 134 pre-or-never-symptomatic; diner-eligible counts are 155, 645, and
  731 respectively. The pre/never bucket is a current-state witness, not a
  prospective split of those two courses.
- Spirit seed 8106 naturally mints 8 aboard-sourced objects and fires 32
  common-source events with positive internal dose credit (a firing witness,
  not an anchor-validated dose magnitude). Mega seed 8106 naturally mints 7
  handler objects and fires 17 handler events.

Therefore the conjunction is not empty by construction. Excluding reported
symptomatic handlers is the intended control policy; the residual source pool
is asymptomatic, pre-symptomatic, unreported, and unconfined convalescent
shedders. The existing `NORO-CS-ABOARD-ELIGIBILITY-01` verdict is not rewritten:
the expedition probe realization is empty, but the reason is upstream crew
introduction plus expedition venue structure, not a logical impossibility.

## 4. H2: upstream starvation is real on the probe hull, not universal

The expedition pair boards 1 and 3 infected passengers and zero infected crew.
Expedition has no passenger buffet: its only self-serve diner venue is the crew
mess, while `_draw_dining_zone` (lines 2696–2708 in
`engines/infection_dynamics_bridge.py`) keeps passengers and crew on separate
dining catalogs. Handler eligibility is also crew-only. Both aboard-sourced
arms are thus simultaneously starved in exactly the two probe realizations.
Their summed naive hazards are 2.18e-07 and 3.72e-04, so zero onboard
acquisition is an ordinary draw.

The declared renewal arithmetic has the same scale. At incidence 39/1000
person-years, detectable duration 28 days, and never-symptomatic fraction
0.29, `_resolve_renewal` derives total prevalence

```text
(39/1000) / 0.71 × 28/365.25 = 0.0042108916 per person.
```

The symptomatic stream is a partition of that total, not an addition: mean
illness duration 2.5715 days gives symptomatic prevalence 0.000274575 and
non-symptomatic prevalence 0.003936317. Before the stationary-age `cleared`
boundary removes non-representable draws, the mean boarding cohort sizes are
therefore 1.895 on expedition_cruise_450, 8.043 on classic_cruise_1900,
12.633 on spirit_cruise_3000, and 29.476 on mega_cruise_5000. These are
pre-censoring cohort means, not exact active-import expectations.

For expedition's realized 134 crew, the probability of no drawn crew
prevalence cohort in one voyage is

```text
(1 - 0.000274575)^134 × (1 - 0.003936317)^134 = 0.568187.
```

Because `cleared` states can only remove introductions, zero **active**
infected crew is at least that likely; zero active infected crew in both probe
seeds therefore has probability at least about 0.323 under the cohort draw.

The measured 0 crew imports in both seeds are ordinary realization frequency
at the declared renewal incidence, not an anomalous gate.

The starvation does not generalize across hull scale. Classic seed 8105 boards
one infected food-service crew member and produces positive overlap. Spirit
boards 8–10 infected hosts, including crew, and seed 8106 fires the
aboard-sourced machinery. Mega boards 20–21 infected hosts, including 3–4 crew;
seed 8105 has 14 onboard acquisitions under summed naive hazard 11.794904,
while seed 8106 has zero acquisitions under summed naive hazard 0.0361917. That
paired contrast is a realization draw, not proof of a downstream blocker.

The correct framing is therefore narrower than "one upstream starvation, many
downstream zeros": upstream introduction starvation explains the expedition
probe's simultaneous channel zeros, but it is not a universal hull-scale
starvation and does not explain away the contact/opportunity outcome-null.

## 5. Contact/opportunity outcome-null arithmetic

The contact/opportunity ledger already measured low nonzero incidence rather
than a mechanically empty route. Those are quoted prior measurements, not new
audit voyages: the expedition stage was measured at
`c1d30d4b6c70b5bcfc8edda2a65d8575e3ad23f4`, the closed ledger is measured at
`56e03597a23306dad059f356ab79e1e35a4f6670`, and each six-arm hull stage used
seeds 8105, 8106, and 8201–8210. Using the nominal complements only to turn
those rates into person-count scales (the realized class-allocated splits are
within about 5% of nominal on every hull, so no order of magnitude moves):

- Expedition mean passenger infection attack rate A1 was 0.0031646, about
  0.95 passenger infection per 300-passenger voyage. The 3% passenger posting
  threshold is 9 passengers. Mean passenger reported A2 was 0.0002637, about
  0.079 reported passenger case per voyage against the same threshold of 9.
- Classic mean passenger A1 was 0.0023044–0.0023667, about 3.11–3.20 passenger
  infections per 1350-passenger voyage against a posting threshold of 40.5.
  Mean crew A1 was 0.0029138–0.0036422, about 1.63–2.04 crew infections per
  560-crew voyage against a threshold of 16.8. Mean passenger reported A2 was
  0.0001246, about 0.168 reported passenger case per voyage.

These are means over a bimodal process, not a Poisson outbreak probability.
They nevertheless show the scale of the measured outcome-null: the ordinary
voyage is one to a few infections, while posting requires tens of passengers or
about seventeen crew. Zero postings in 144 voyages is therefore legitimate
rarity at the declared incidence, not by itself evidence of an impossible
outbreak gate. The same array measured infections, so it is not a zero-dose
channel witness.

## 6. H3: `q_source` incidence arithmetic

Measured code structure:

- `q_source` is a voyage-scoped rate: the constant table (lines 1836–1839)
  declares it drawn once per voyage, and `_cs_draw_voyage_rates` (lines
  4266–4287) stores that one scalar for the pathogen/voyage. In the frozen
  probe the scalar is fixed at 0.0005, so no interval randomness remains.
- `_cs_station_census` (lines 15592–15608) is served Dining venues × seven
  nominal item lines.
- `_cs_plan_provisioned_objects` (lines 15705–15717) documents one Bernoulli
  per station; `_cs_provisioned_contaminated_stations` (lines 15635–15654)
  draws it against the voyage's scalar `q_source`. Each contaminated station
  can mint at most one lot object, subject to service-window placement.
- The frozen coordinate declares only `enabled: true` and `q_source: 0.0005`,
  so the supply-structure cluster arm is absent and the station Bernoullis are
  independent. It is not a single per-voyage Bernoulli. Measured station counts
  are 21, 35, 63, and 70 on expedition, classic, spirit, and mega respectively.

At the frozen probe's declared scalar `q_source = 0.0005`:

| hull | stations | mean contaminated stations/voyage | probability of at least one |
|---|---:|---:|---:|
| expedition_cruise_450 | 21 | 0.0105 | 0.010448 |
| classic_cruise_1900 | 35 | 0.0175 | 0.017352 |
| spirit_cruise_3000 | 63 | 0.0315 | 0.031017 |
| mega_cruise_5000 | 70 | 0.0350 | 0.034403 |

For the two expedition probe seeds the expected total is 0.021 contaminated
station-lots and the probability of at least one across both independent
voyages is about 0.0208. Observing zero is therefore the 0.979-probability
outcome. Across all eight audit voyages the expectation is 0.189 and zero
remains a common outcome (about 0.828 if independent). The measured zeros are
legitimate rarity at the declared value, not a defect candidate.

The current registry interval is wider, `q_source = [0.00086, 0.0047]`; the
probe's 0.0005 scalar is below its lower endpoint. At the registry upper endpoint
the same census predicts any-contaminated-station probabilities of roughly
9.4%, 15.2%, 25.7%, and 28.1% on the four hulls, consistent with the existing
FOOD-SUPPLY-01 seed scan. The registry construction averages the three measured
implicated item lines over all seven nominal lines; item labels are traceability
labels rather than independent physical rates.

`docs/norovirus/cruise_food_supply_sourcing_survey_2026_11_18.md` documents
very large port-call item movement — SeaTrade's roughly 15,000 items in one
six-hour port window, and Rispens 2020's nearly 22,000-pound frozen-raspberry
lot shared across ships. If those 15,000 **items** were independent Bernoulli
units, the declared scalar would imply a mean of 7.5 contaminated units per
port call and the observed zeros would indeed be a defect candidate. They are
not independent units: a lot/receipt aggregates many items, and the measured
Rispens event is evidence of positive sharing/correlation rather than
independent station draws.

The same survey does **not** measure cruise-specific lot/receipt counts,
per-venue menu incidence, vendor-sharing probabilities, shelf life, or
in-transit degradation. The implemented station census is therefore a
mean-introduction null over served venue × item-line stations, not a receipt
census or a fitted provisioning model. That is an abstraction limitation to
keep explicit, not a measured contradiction: no literature-backed independent
lot count currently implies O(1) contaminated lots per voyage at
`q_source = 0.0005`.

## 7. Emesis zeros

The exact probe mechanism is measured in the rerun initial host records:

- Expedition seed 8105 boards one symptomatic vomiting passenger already
  2.178787 days post onset. The acute vomiting episodes are before that elapsed
  age and are dropped as ashore events, leaving an empty onboard schedule; the
  host contributes 20 symptomatic host-epochs but zero emesis episodes.
- Expedition seed 8106 boards only never-symptomatic or convalescent hosts and
  has zero symptomatic host-epochs; no emesis opportunity exists.

The mechanism is not dead. Spirit seed 8105 boards a symptomatic vomiting
passenger 2.117720 days post onset with residual episode ages 2.119305 and
2.787647 days; those fire at epochs 1 and 18. The mega pair fires 23 and 1
emesis episodes. Thus the probe zeros are starvation of the onboard residual
acute-emetic window and onboard secondary onset population, not a structural
emesis gate defect.

## 8. The one real structural defect

The pre-repair pan starvation was real. The exact gate was the pre-repair
`engines/transmission_core.py::_fomite_zone_pickup` requester selection at
`3d527e8c^` lines 14797–14799:

```python
targets = occupants
if self.hand_reservoir_mode != "wash_reuptake":
    targets = self._get_susceptible(occupants, pathogen_id)
```

The same infection-state filter appeared in the emesis-patch requester at
lines 12928–12930. Under `hygiene_cycle`, `_get_susceptible` excluded infected,
non-challengeable source hands from reacquiring surface mass. The hand that had
to contaminate a serving pan could therefore be exact-zero at service time even
when the object and pan machinery were wired correctly.

The minimal repair was not a magnitude change: make the physical surface→hand
requester set all occupants under `hygiene_cycle` while leaving challenge dose
and trailing-exposure bookkeeping challengeable-only. PR #1456 implemented
exactly that repair as `_hand_carriage_pickup_targets` at current
`engines/transmission_core.py` lines 14782–14799 and the `all_hands` default.
This defect was hidden behind the same surface shape as legitimate emptiness
and is the reason the present audit does not treat any zero as benign by shape
alone.

## 9. Measured versus inferred

Measured on the stated SHA and seeds: every voyage count in §2, the natural
positive overlaps and object/event/emesis witnesses, the probe hosts' residual
emesis schedules, provisioned station counts and zero contaminated-lot counts,
and every summed naive hazard.

Static code facts on the stated SHA: the eligibility, duty-exclusion,
reporting, station-census, and per-station Bernoulli structure quoted above.

Derived arithmetic, not measurement: the renewal-prevalence scale and
zero-crew cohort inequality in §4, and the binomial `q_source` probabilities in
§6.

Inference, not measurement: the interpretation that expedition's zero is
introduction-driven rather than a gate defect; the independence approximation
used in multi-voyage `q_source` zero probabilities; and the statement that the
contact/opportunity outcome-null is expected at its measured incidence. The
last inference does not require a Poisson outbreak model — it rests on the
measured orders-of-magnitude gap between cumulative incidence and posting
denominators — but it is not a new outbreak-frequency estimate.

## 10. Single next decision (RETRACTED — Superseded by ADV-038 / ADV-058 / ADV-016)

> **Retraction Notice (PR-C3-05 / ADV-038):** The earlier conclusion of this
> section claiming that no current structural defect was measured is formally
> **retracted and superseded**. Subsequent multi-seat audits (`ADV-038`,
> `ADV-058`, `ADV-016`) demonstrated five structural defects in the audited
> regime: (1) asymmetric `shedders_only` hand-carrier gating stranding
> 266.7M–477.9M GEC (retired in PR-10 to `carriers`), (2) silent disablement
> of continuous RK4 hand-surface flow under `per_surface` fomites, (3)
> order-dependent sequential donor hand depletion, (4) one-way dining-table
> direct-contact sealing (`0%` crew->pax), and (5) silently ignored
> `ship_graph.agent_roles.passenger_fraction` overrides when `agent_classes`
> or `nominal_complement` applied. All five are remediated in PR-10 and
> PR-C3-05.

~~No minimal repair is proposed by this audit because no current structural
defect is measured.~~ Benjamin's single next decision is whether low boarding
introduction incidence itself should become a separately scoped validity
question (a sourced review of renewal incidence, detectable-duration use, and
preboarding filtering), or whether the zero cluster is closed as diagnosed.
That decision is upstream model-evidence scope, not a repair authorization.
