# NORO-CONTACT-OPP-PROBE-01

> **[SUBCRITICAL NON-FALSIFYING DEGENERACY PROBE (`ADV-041`)]**
> This 2-seed (`8105`/`8106`) raw-GEC witness probe ran inside the subcritical `adj = 7.57` regime paired with `NORO-CONTACT-OPP-01` (`0/144` VSP postings). Per `ADV-041`, 2-seed raw-GEC degeneracy probes inside a subcritical regime are **non-falsifying** for ship-scale epidemic identifiability and are superseded as pre-flight gates by `>= 10`-seed full-voyage summed-hazard (`|Delta Lambda| >= 2.0`) identifiability screening (`docs/ledger/NORO-POST-ADV014-COUNTERFACTUAL-01.md`).

**Date:** 2026-11-30
**Commit:** #1444
**Pathogens:** norwalk_gi
**Status:** measured — subcritical non-falsifying diagnostic probe (ADV-041)
**Measured at:** 7dbbdd752b7b28f329cc4d6edf81aa99adeacf4f

Short local degeneracy probe for the frozen contact/opportunity architecture
design. Probe rows carry `parameters.measured_at =
7dbbdd752b7b28f329cc4d6edf81aa99adeacf4f`; engine source and epidemiological
configuration were unchanged from `430869a0e459e847c4124bd52e4f5e4082306bbf`.
The committed probe
manifest is `picard_framework/runs/mega_cruise_campaign/noro_contact_opportunity_probe_v1_manifest.json`;
evidence is `docs/norovirus/noro_contact_opportunity_probe_v1_<axis>_summary.csv`
and `docs/norovirus/noro_contact_opportunity_probe_v1_<axis>_degeneracy.txt`.

Measured result: `expedition_cruise_450`, 168 epochs, seeds 8105/8106, fixed
`reportable` boarding, `syndromic_comp65`, fixed `sanitary_visit_mode: dwell_weighted`, and the shipped active-profile `adj`/`dose_adjustment` value 7.57. On the modern coordinate that value is a regime label, not a transmission-dose axis. The probe harness makes no engine
or epidemiological-constant change; it reads cumulative hand and pathway-dose
witnesses after each voyage.

- Activity-specific dwell saturation resolves all three nested rungs
  (`tau_off`, `tau_social1`, `tau_social1_service4`): resolved fraction 1.000.
  On seed 8106, summed direct-contact dose falls 0.06864 → 0.00555 → 0.00298
  across that ladder; seed 8105 is bit-identical across the ladder but carries
  nonzero direct-contact dose.
- Cabin co-occupancy `off` resolves from the shipped `time_partitioned` arm,
  while `sleep_plume_share` 0.5 and 1.0 collapse exactly. The binary partition
  architecture is dose-reaching; the numeric sleep-share extension is not.
- Dining-party share 0, 0.5 and 1.0 is probe-resolved (resolved fraction
  1.000), but the prior 1,536-voyage DINE-PARTY-01 fleet measurement already
  answers the outcome question as a null, so the design does not re-sweep it.
- Exposure-cap off/on/include-fixed-rings collapse completely on both seeds
  (resolved fraction 0.333) despite nonzero direct-contact and fomite dose.
  Droplet, HVAC-airborne and emesis-aerosol dose were all zero, so the
  cap-gated pathway itself never fired. The measured finding is therefore
  narrower than a dead-pathway claim: the axis is not demonstrated
  dose-reaching in this probe and is not a campaign axis.

No fitting, AWS submission, parameter, mechanism, or engine change occurred.
The frozen successor design is
`docs/norovirus/contact_opportunity_campaign_design_v1.md`.
