# COVID-AGANOVIC-RECONCILE-01
**Date:** 2026-12-01
**Commit:** a1a7ef8c
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** a1a7ef8c

Bounded reconciliation of Aganović 2026, *Mechanistic reconstruction as
complementary evidence for reported ancestral-lineage SARS-CoV-2 long-distance
airborne outbreaks* (*Indoor Environments*, DOI
[10.1016/j.indenv.2026.100198](https://doi.org/10.1016/j.indenv.2026.100198)),
with the existing COVID provenance register, the Zhou emitted-RNA source law,
and the Sender/Puhach infectious-conversion evidence. This entry is literature
reconciliation only: **no constant, profile field, engine behaviour, theta,
campaign cell, GM result, or H5 status changes.** GM remains held out; H5
remains held out forever.

## Verdict

Aganović 2026 does **not** invalidate the DP-UNION-02 pilot or
`DP-UNION-02-OBS-ATTRIB-01` measurements. Its numerical compatibility
frequencies are not transferable to Diamond Princess: the paper reconstructs
four short, single-exposure, non-ship events under a deliberately strict
pure-long-distance airborne hypothesis, with no close-contact, multi-day,
intervention, or ship-geometry reconstruction. It therefore does not measure
or bound the mixed-route cruise process represented in Crusher.

The paper does materially strengthen an already-recorded structural liability:
the active COVID arm uses emitted RNA as the upstream source while the only
identifiable transmission scale is the composite

\[
\Theta = \text{emission scale}\times\text{per-copy risk}.
\]

Aganović's source-to-deposition decomposition shows that viral-load
heterogeneity and the RNA-to-infectious-unit conversion basis can each change
mechanistic outbreak compatibility by orders of magnitude. That evidence does
not license a new constant, but it further weakens any interpretation of theta
as a physically separated emission scale, viable-virus scale, or susceptibility
scale. It also exposes a representational seam in the active arm: the persistent
high/low emitted-RNA multiplier is perfectly coupled to infectious hazard in
the implementation, because the same emitted mass is subsequently evaluated
under one fixed per-copy risk. Whether that coupling is intended as a
viable-weighted-emission approximation or is only an unmodelled RNA/infectivity
coupling defect is currently a design ambiguity, not a resolved fact.

## What Aganović actually did

The paper is a forward Monte Carlo mechanistic reconstruction, not a direct
measurement of outbreak route probability. For four ancestral/pre-Alpha events —
the Skagit and Wihr-au-Val choir rehearsals, the Hunan bus journey, and the
Vaud courtroom hearing — it propagated literature-derived distributions through
respiratory particle emission, wet-volume viral loading, RNA-to-infectious-unit
conversion, particle equilibration, single-zone room transport, removal, and
respiratory deposition. It deliberately applied no infection dose-response
function. A realization was "compatible" when at least the reported number of
susceptible occupants deposited at least one infectious-unit equivalent (IUE).

Measured or directly reported inputs in that framework include published event
geometry/occupancy/activity/ventilation, published viral-load datasets, paired
RNA/culture measurements compiled or re-curated from Sender et al. and Puhach
et al., and measured aerosol/emission benchmark studies. The compatibility
frequencies themselves are model outputs conditional on the reconstruction,
not measurements of historical causation, route probability, or individual
infection risk.

Important numerical results, exactly as paper outputs rather than Crusher
measurements:

- under the independently combined RNA-positive viral-load priors,
  scenario-cell average compatibility reached at most about **1.14%** for
  Skagit, **0.61%** for Wihr, **0.02%** for Hunan, and **0.04%** for Vaud;
- under the culture-positive Puhach prior paired independently with Sender
  conversion scenarios, the corresponding averages were about **18.56%**,
  **11.28%**, **0.43%**, and **0.86%**;
- under the matched Puhach RNA-FFU analysis, compatibility remained below
  **0.01%** in every cell and was exactly zero for all outbreaks except two
  Skagit deposition cells;
- compatible realizations were enriched for extreme viral-load draws:
  within-cell viral-load percentiles were about 99.2-100.0 for the broad
  RNA-positive priors, lower but still high under the already high-source
  Puhach prior;
- stricter deposited-IUE thresholds reduced compatibility monotonically;
  stronger conserved-dose spatial heterogeneity did not rescue the low-Hunan
  and low-Vaud baseline results.

The supplementary scripts add one important detail that is understated in the
main manuscript: in the 94-patient pre-VOC FFU-positive Puhach subset embedded
in the scripts, the reported correlation is
`r(log10 RNA, log10(RNA/FFU)) = +0.7597`. Because a larger RNA/FFU ratio means
a *lower* per-copy infectious fraction, the sign implies that higher RNA load
was associated with lower per-copy infectiousness in that selected cohort. The
matched primary analysis therefore resamples empirical `(RNA, FFU)` pairs rather
than independently combining their marginal distributions. This is evidence
about one selected culture-positive clinical cohort, not a general law of
infectious emission.

## Existing Crusher evidence chain

The repository already records most of the paper's central caveats, in some
cases more conservatively:

1. **Zhou 2023 is emitted RNA, not viable-virus-weighted emission.**
   `COVID-SHED-SHAPELIB-01` and `COVID-SHED-SHAPE-01` implement Zhou's
   zero-inflated onset-aligned exhaled-mask RNA shape. The persistent high/low
   mixture is derived from the report that two of 18 participants produced 86%
   of airborne viral RNA on three timepoints. Both entries explicitly mark the
   transfer to viable-virus-weighted transmission and the persistent
   whole-course two-class transfer as hypotheses/Grade-C assumptions.
2. **RNA and culture/infectious-virus clocks are already separated.**
   The COVID profile and shedding-interval evidence distinguish upper-airway
   RNA persistence from much shorter culture positivity. They do not treat RNA
   disappearance as infectiousness disappearance.
3. **No admissible copy-denominated SARS-CoV-2 dose-response exists in the
   register.** The active alpha/beta pair is Grade C, its historical attribution
   was withdrawn, and no central copies-per-infectious-unit conversion is
   licensed. The register's honest interval is about 2.7 log10 wide, setting-
   and assay-dependent, and explicitly not collapsible to a point.
4. **Theta is already labelled composite and fitted/identifiable only as a
   product.** The register does not claim that its emission and per-copy
   factors are separately identifiable. DP-UNION-02 inherits that composite
   and scans theta without fitting alpha/beta, shedding shape, emitter mixture,
   onset/incubation, testing behaviour, ship geometry, or interventions.
5. **The current Zhou implementation already departs from a mean-only source.**
   Daily occurrence is zero-inflated, conditional positive mass is episodic,
   and a persistent high/low host class supplies cross-host overdispersion.
   Aganović therefore does not introduce heterogeneity as a new concept to
   Crusher; it challenges whether the implemented heterogeneity is the right
   biological object.

## Reconciliation by claim

| Aganović claim/evidence | Existing Crusher position | Reconciled reading |
|---|---|---|
| Viral-load/source-population choice dominates mechanistic compatibility. | Zhou supplies an emitted-RNA shape and a two-class emitted-RNA mixture; theta carries the remaining scale. | Directionally agrees that mean emission is insufficient. It does **not** validate the exact 11.1% / 49.14x persistent two-class transfer, because Aganović uses continuous source-population priors for single-event reconstructions rather than persistent shipboard host classes. |
| RNA-to-infectious conversion is uncertain and framework-sensitive. | The register already refuses a central copies-per-infectious-unit value and marks the interval wide and assay-dependent. | Strong agreement. Aganović is corroborating methodological evidence, not a new constant source. |
| Sender re-curated log10 RNA:TCID50 priors are approximately 4.08, 4.10, and 4.18 with subset-specific dispersions. | The register records clinical respiratory/environmental copies-per-PFU evidence around 10^4.2-10^6.2 and assay/specimen dependence. | Broadly compatible in order of magnitude but not commensurable: RNA gene target, specimen type, TCID50 versus PFU/FFU endpoint, inclusion curation, and the TCID50-to-PFU conversion all differ. Neither may be collapsed into the other. |
| Matched Puhach RNA-FFU pairing gives much lower compatibility than independent Puhach RNA × Sender conversion. | No corresponding paired host-level RNA/infectiousness coupling exists in Crusher. | This is a genuine structural warning. The comparison is still not a precise measurement of the effect of correlation alone, because the two analyses use different infectious-unit bases that were not cross-calibrated. Use it as evidence of sensitivity to pairing/assay architecture, not as a quantified correlation effect. |
| High RNA and high per-copy infectiousness should not be independently combined into phantom extreme emitters. | The active implementation does not independently draw them; it scales emitted RNA mass by one persistent host multiplier and then applies one fixed per-copy risk. | Crusher avoids the paper's specific independent-marginal construction only by imposing the opposite extreme: perfect positive coupling between emitted-RNA class and infectious hazard. If the shape is truly RNA-only, that is not evidence-based; if it is intended as viable-weighted emission, the profile still mislabels the biological object and the conversion problem has been hidden rather than solved. |
| No validated ancestral dose-response links deposited IUE to infection probability. | The COVID provenance audit already withdraws the historical alpha/beta attribution and records that no measured copy-denominated ID50 exists. | Strong agreement. Aganović independently reinforces why theta must remain composite and why alpha/beta must not be silently reinterpreted as validated physical constants. |
| Pure long-distance airborne reproduction of the four events is possible but usually upper-tail-dependent. | DP-UNION-02 is a mixed-route, multi-day cruise reconstruction with close contact, room air, HVAC transport, interventions, and repeated exposure. | No direct transfer. The paper neither proves nor disproves long-distance airborne transmission aboard Diamond Princess and does not invalidate the pilot/observation-attribution measurements. |
| Conserved-dose spatial heterogeneity did not rescue Hunan/Vaud compatibility. | Crusher already represents ship geometry, cabin compartments, zonal airflow, near-field exposure, and HVAC transport at much higher structural resolution. | At most a weak methodological caution. The paper's single-zone/seat-field sensitivity is not evidence that Crusher's spatial resolution is wrong or unnecessary. |

## What changes in interpretation

**Measured consequences for existing repository statements:** none of the
DP-UNION-02 pilot or observation-attribution numbers move. They remain exact
measurements of the implemented source law at their committed revisions. In
particular, the observation-attribution result — theta `1e9` dominated by
capacity/eligibility starvation and theta `1e7` formally incomplete but with
passive preemption leading on valid seeds — is an ascertainment-architecture
measurement. Aganović does not change specimen counts, assay timing, roster
starvation, or passive preemption.

**Inference strengthened by the paper:** theta mis-scale is even less adequate
as a complete explanation of the post-shape union-arm failure than the pilot
alone suggested. A scalar theta lattice can rescale mean hazard, but it cannot
represent host-correlated RNA/infectiousness conversion, changes in the joint
source distribution, or the difference between emitted RNA and viable emitted
virus. This does not add a new measured mechanism; it narrows what theta
evidence can mean.

**Hypothesis now worth making explicit:** part of the post-shape union-arm
structural tension could be source-coupling mis-specification rather than only
timing/observation architecture. The current high/low emitted-RNA class can
create rare strong emitters, but because per-copy risk is fixed, high-RNA hosts
are also necessarily high-infectious-hazard hosts. The Puhach paired evidence
does not support assuming that perfect coupling as a biological truth. This is
a hypothesis about the model representation, not a measured property of
Diamond Princess.

## What the paper does not authorize

- no immediate change to alpha, beta, theta, the emission amplitude, the Zhou
  shape, or the high/low mixture;
- no adoption of Aganović's Sender re-curations, Puhach marginal distributions,
  IUE thresholds, or compatibility frequencies as Crusher constants;
- no claim that pure long-distance airborne transmission is impossible on a
  cruise ship;
- no claim that close contact, fomites, HVAC, or cabin compartments are
  unimportant;
- no rerun motivated by fitting the model to the four reconstructed outbreaks;
- no use of the paper as a dose-response source. Its central methodological
  choice is precisely to avoid imposing an unvalidated dose-response function.

## Single weakest-assumption next decision

Before any source-mechanism implementation or further theta interpretation,
make one representational decision: whether `emission_shape` is intended to be
strictly emitted RNA — in which case the missing host-correlated
RNA-to-infectious-virus conversion must be declared as an explicit unresolved
source-coupling seam — or whether it is intended as a viable-virus-weighted
source proxy — in which case the current documentation and Grade-C transfer
warnings understate the assumption and the perfect RNA/infectiousness coupling
must be justified as part of that proxy. The weakest-assumption next artifact
is therefore a bounded source-coupling design review, not new cells and not a
constant edit.

Until that decision is made, every DP-UNION-02 theta statement should be read
as a statement about the composite implemented source law, not about a
physically separated emission scale or per-copy infection probability.

## Postscript: decision resolved

On 2026-12-02 Benjamin selected the viable-virus-weighted source-proxy branch.
[COVID-SOURCE-PROXY-01](COVID-SOURCE-PROXY-01.md) records that decision and the
code-inspection result that no relabelling rerun is a distinct experiment: the
post-shape theta-normalized DP-UNION-02 cells had already tried the proxy. The
reconciliation above remains unchanged; the proxy closes the semantic fork by
declaration, not by new biological evidence.

## Sources

- Aganović, A. 2026. "Mechanistic reconstruction as complementary evidence for
  reported ancestral-lineage SARS-CoV-2 long-distance airborne outbreaks."
  *Indoor Environments* 3(4):100198. DOI
  [10.1016/j.indenv.2026.100198](https://doi.org/10.1016/j.indenv.2026.100198),
  including supplementary document `mmc1.docx` and analysis scripts
  `mmc2.py`-`mmc6.py`.
- Zhou et al. 2023, *The Lancet Microbe*, DOI
  [10.1016/S2666-5247(23)00101-5](https://doi.org/10.1016/S2666-5247(23)00101-5),
  as digitized in `COVID-SHED-SHAPELIB-01` and implemented in
  `COVID-SHED-SHAPE-01`.
- Sender et al. 2021, *PNAS*, DOI
  [10.1073/pnas.2024815118](https://doi.org/10.1073/pnas.2024815118), as used
  and re-curated by Aganović.
- Puhach et al. 2022, *Nature Medicine*, DOI
  [10.1038/s41591-022-01816-0](https://doi.org/10.1038/s41591-022-01816-0),
  including the selected ancestral/pre-VOC FFU-positive paired subset.
- Existing repository provenance: `docs/parameter_provenance_register.md`,
  `docs/covid/covid_parameter_provenance_audit.md`,
  `docs/ledger/COVID-SHED-SHAPELIB-01.md`,
  `docs/ledger/COVID-SHED-SHAPE-01.md`,
  `docs/ledger/COVID-SHED-INTERVALS-01.md`,
  `docs/ledger/DP-UNION-02-DESIGN-REVIEW-02.md`, and
  `docs/ledger/DP-UNION-02-OBS-ATTRIB-01.md`.
