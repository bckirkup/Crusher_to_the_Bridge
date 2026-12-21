# Influenza-A fit: open ledger

> **Status:** Living. Head commit of record: `7e9134c52cde8f9f4a4443b6348454424dc8a84c` (`PR #1531`, merging `FLU-P5-SMOKE-01` at `88d42c94c7071d0b0ed51dbdff375547fb2a702e`). If that is not the
> current head, treat every number here as unverified.

What is currently withdrawn on the `influenza_a` arm, what the last
measurement of record is, and what is outstanding. The permanent defect and
measurement record is `docs/ledger/` (entries tagged `influenza_a` or `all`);
the scored observables live in `data/observation/flu_fit_targets.json`;
readouts live in `docs/flu/`.

Read this before quoting any SAR, presentation, or route-share figure for
the flu arm.

**PR-06 control-arm caveat:** historical entries below may describe a then-live
“labelled baseline.” Several of those spellings now fail closed on current
`main`; the executable/retired inventory is in
[`docs/OPERATORS_MANUAL_SHIP.md`](../OPERATORS_MANUAL_SHIP.md#retired-pre-change-spellings). Treat those
entries as measurements at their cited revisions, not as current configuration
instructions.

---

## 1. Currently withdrawn

**`STAGE2C-ADV002-ADV003-ADV014` (closed ledger entry): every pre-ADV-014 symptomatic-host location, contact, and outbreak measurement remains historical on the voluntary cabin-withdrawal channel.** ADV-014 is default-on from the independent top-level `symptom_withdrawal` block and applies whether rhythm is enabled or not; the labelled pre-change baseline is `symptom_withdrawal.enabled: false`. The [closed ledger entry](../ledger/STAGE2C-ADV002-ADV003-ADV014.md) cross-links [DP-UNION-03](../covid/covid_dp_union_03_readout.md) (`116` post-review audit-clean SARS-CoV-2 artifacts on engine SHA `c6037d8`) and the cross-pathogen rhythm-on/off withdrawal parity invariant covering `influenza_a`; the pre-repair Stage-2C decomposition remains diagnostic context, not current effect estimates.

**`CONTAM-SANITARY-DIR-01` (ledger entry): every airborne/downstream-map
dose figure measured before this change on a hull with `Sanitary_Makeup`
links is historical on the reverse-sanitary-edge channel.** The 585 links
now declare `direction: "oneway"`; native `build_hvac_downstream_map` no
longer carries sanitary head-to-served-space reverse edges. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`a4a12227`, fix `fc858d1c`.

**`CONTAM-FORCED-EXHAUST-GALLEY-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the nine hulls carrying the
galley links authored there are historical on the galley
direction/filtration channel.** The links now declare one-way
prescribed-flow make-up/return semantics; the two Enterprise
`Galley_Service_Exhaust` senses are flipped to mess → galley, and the San
Antonio galley return carries no filtration/recirculation credit. Native
exact material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-GALLEY-01.md`, measured at `28f2fc68`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `ac5cec46`, authoring
commit `28f2fc68`.

**`CONTAM-FORCED-EXHAUST-DOORS-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the four hulls carrying the
pressure-directed door/stairwell links authored there are historical on the
door/stairwell pressure-directed channel.** The seven links now declare
one-way `pressure_opening` semantics in the stated pressure-regime sense:
medical/MedBay leakage is inward to negative-pressure medical spaces,
crew-to-engine stairwells draw crew accommodation toward engine negative
pressure, and the destroyer boiler trunk runs boiler rooms → second-deck
berthing. Native exact material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-DOORS-01.md`, measured at `541b9f4f`);
frozen E-lane caches are unchanged. Figures not resting on that channel stand
at their own `Measured at` SHAs; baseline `01a3482e`, authoring commit
`541b9f4f`.

**`CONTAM-FORCED-EXHAUST-DUCTED-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the two hulls carrying the
medical exhaust links authored there are historical on the medical-exhaust
filtration channel.** The two `medical_exhaust` links now declare
`filtered: false` as once-through independent exhaust with no
recirculation-filter credit; the other 43 ducted relief links in the row-5
class were reviewed and keep their declared filtration. Native exact
material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-DUCTED-01.md`, measured at `e56172a8`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `d038bc3c`, authoring
commit `e56172a8`.

**`CONTAM-EXHAUST-SINK-03` (ledger entry): airborne/downstream-map dose
figures measured before this change on the two hulls carrying the
re-pointed exhaust links are historical on the exhaust-sink channel.** The
`legend_class_nsc` `medical_exhaust` link and the `san_antonio_class_lpd`
`medical_exhaust` / `galley_exhaust_to_mess` links now declare
`to: "ambient"` as once-through prescribed-flow sinks with unchanged
magnitudes; native exact material-times moved on affected endpoints and
former destination rooms (ledger `docs/ledger/CONTAM-EXHAUST-SINK-03.md`,
measured at `a0dad9ec`); frozen E-lane caches are unchanged. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`0b58f78d`, authoring commit `a0dad9ec`.

**`CONTAM-EXHAUST-SINK-04` (ledger entry): airborne/downstream-map dose
figures measured before this change on `mega_cruise_5000` and
`messy_cruise_500` are historical on the dining-transfer exhaust-sink
channel.** The `Dining_to_Galley_Transfer` links now declare
`to: "ambient"` as once-through prescribed-flow sinks with unchanged
15,000 m³/h magnitudes; native exact material-times moved on affected
source rooms and former `AHU_Dedicated_Service_Exhaust` destination rooms
(ledger `docs/ledger/CONTAM-EXHAUST-SINK-04.md`, measured at `2ef624db`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `c5640031`, authoring
commit `2ef624db`.

**`CONTAM-EXHAUST-SINK-05` (ledger entry): airborne/downstream-map dose
figures measured before this change on the seven hulls carrying the new
galley hood sinks are historical on the galley-exhaust channel.** The
`Galley_Hood_Exhaust` links now declare `to: "ambient"` as once-through
prescribed-flow sinks with unchanged Grade C magnitudes paired to the
existing galley make-up links; native exact material-times moved in the
galley boundary rooms (ledger `docs/ledger/CONTAM-EXHAUST-SINK-05.md`,
measured at `ecb7616d`); frozen E-lane caches are unchanged. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`42e07abc`, authoring commit `ecb7616d`.

**CABIN-OCC-01 + ROOM-AIR-01 (ledger entries tagged `all`): every
airborne-route dose figure on any hull that declares AHU rates, and every
confined-cabinmate figure, moves at `1b9d37ca`.** Room-pool inhalation routes
now dose the epoch-mean of a pool exchanging at the zone's declared
`ach × hvac_duty` (plus the stateroom bathroom-exhaust adder), and cabin-mate
plume/addback/confined-contact channels gate on time-partitioned
co-presence. Confined-SAR figures measured before that SHA — including the
FLU-RHYTHM-01 census at `07d9856c` and the FLU-PRESENT-RESCORE-01 paired
readout at `232292f2` — are historical on airborne and confined channels.

**HOST-AGE-02 + HOST-AGE-03 (declared 2026-10-05): presentation and severity
draws on `influenza_a` are age-graded as of these merges.** The arm now
carries `symptomatic_fraction_by_age_band` (Hoy 2022's ladder) and
`severity_model.base_probabilities_by_age_band` (CDC 2023-24 per-age severe
shares), shipped default-ON. Any flu figure conditioned on the presentation
or severity draws and measured on the flat draws is historical on an
age-structured hull; `presentation_age_mode: "flat"` and
`severity_age_mode: "flat"` are the labelled baselines for attribution, and
`FLU-PRESENT-RESCORE-01`'s "flag inert on this surface" finding still stands
on the mechanism it measured.

**CAREGIVER-SVC-01 (landed 2026-10-06): the R3 service channel now carries a
door-drop contact discount, `transmission.caregiver.service.contact_factor`
U[0.05,0.3] default-ON — every caregiver dose figure below is historical on
the un-discounted channel** (`contact_factor: 1.0` is the labelled baseline).
This is the fix for the serviced-quarantine crew bridge the FLU-VIS-01
attribution measured (§4 of that readout): on the paired 8-seed probe
(`ca775a0b`) the factor collapses the bridge sub-channel (median onboard
36→~7 on exp `r200_dec`), and a second confinement-mediated channel — a
passenger/droplet wave persisting at f=0 on a subset of seeds — is
attributed in `docs/ledger/FLU-SVC-RESIDUAL-01.md`: the named
co-confined cabin-mate pooling is confirmed but ~15% (post-confinement
tail, epochs ≥194); the dominant term is a free-pool droplet wave in
dining/social venues sustained by the admission lottery (refused
founders roam free at full strength; refusal realization scales with
order volume). The absorbing refusal behind the lottery is now
escalated — `docs/ledger/DEFIANT-ESC-01.md`: defiant refusers are
compelled after a declared 24 h hold-out (`enforced_confinement`), and
the probe re-run shows the 89-infection f=0 surplus gone on all three
seeds. Ledger:
`docs/ledger/CAREGIVER-SVC-01.md`.

**PR-C3-05 (`ADV-001` / `ADV-044` / `ADV-064`, post-`ADV-014` shipped-default regression check):** `influenza_a` now unclamps negative onset-relative shedding days (`presymptomatic_curve_log10: [6.2]`, onset-aligned `shedding_curve_log10` starting at `6.5` -> peak `7.2`, yielding presymptomatic emission share `0.0574 >= 0.05` and onset gap `0.70 log10 <= 3.0`), mean-normalizes shedding multipliers (`E[M] = 1.000`, `cap_sigma = 2.5`), synchronizes `edison_10pathogen_profiles.json` (`1.0000x` N50 and peak release parity), and ships with PR-09 cruise defaults (`crew_duty_exclusion.enabled: true`, `wearable_monitoring.enabled: false`, `fomite_representation: per_surface`, `fomite_area_basis: derived`, `fomite_touch_share: declared`, `service_responder_mode: section`). An 8-seed `classic_cruise_1900` (`288` epochs, `arm=on`, `confinement=declared`, `k = 0.0006`, seeds `8105, 8112, 8119, 8126, 8133, 8140, 8147, 8154`) regression smoke check yielded `12/102` confined cabin-mate secondaries (`11.76%`, Wilson 95% CI `[0.0686, 0.1945]`), strictly inside the `flu.F1` literature target band `[0.03, 0.38]` with zero runtime warnings.

## 2. Measurement status (pointers, not quotes)

| Entry | Status | Measured at | Surface |
|-------|--------|-------------|---------|
| FLU-DOSE-01 | measured | `f280e348` | delivered-dose chain |
| FLU-DELIVERY-01 | measured | `201835b2` | dose delivery stages; `k` sourced interval |
| FLU-RHYTHM-01 | measured | `07d9856c` | conditioned-cell confined SAR vs floor band |
| FLU-PRESENT-RESCORE-01 | measured | `232292f2` | F1 verdict **IN** at n=4 seeds; F5 check 0.18 vs ~0.08 |
| FLU-SOCIAL-01 | measured | `8c03e9d7` | social-layer readout |
| FLU-OPEN-01 | measured | `7f4702ef` | open-voyage census on all four classes; F5 above frame = declared observation vector |
| FLU-VIS-01 | measured | `ca775a0b` | observation-layer sweep (report scale × eligibility) on the open voyage; reporting saturates — big-hull Ward gap is incidence, not visibility |
| FLU-SVC-RESIDUAL-01 | measured | `02ab79b8` | f=0 surplus attribution: admission lottery (refused founders) dominant, co-confined pooling confirmed ~15% |
| DEFIANT-ESC-01 | measured | `19040166` | defiant→enforced escalation at declared 24 h; f=0 surplus 89→-25 pooled on 8112/8184/8120 |
| CONTAM-DIVERGENCE-01 | measured | `1ac4da8a` | native vs ContamX transport field: AHS terminal shunt is solver-decided (bracket 0.04×–2320× per-venue dose swing); local-dose anchors rise under substitution; permissible-region endorsement does not carry |
| FLU-CONTAMX-01 | measured | `d74365ba` | settled confined cell under `transport_engine: contamx`: verdict identical both lanes; `hvac` channel ~0.008 copies/34 slots — cell loads on plume+local pool, not the transported pool |
| FLU-P5-SMOKE-01 | measured | `88d42c94` (`PR #1531` merge `7e9134c5`) | 8-seed post-ADV-014/ADV-001/ADV-044 confined SAR `12/102 = 0.1176` (Wilson 95% CI `[0.0686, 0.1945]` inside `[0.03, 0.38]`) at `k=0.0006` |

Numbers are quoted from the entries above at their `Measured at` SHAs, never
from this page.
