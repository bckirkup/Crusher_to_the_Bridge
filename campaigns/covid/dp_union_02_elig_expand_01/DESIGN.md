# DP-UNION-02-ELIG-EXPAND-01 campaign registration

Frozen design of record: `docs/covid/covid_dp_union_02_elig_expand_01_design.md`.
Canonical ledger entry: `docs/ledger/DP-UNION-02-ELIG-EXPAND-01.md`.

This directory is the executable registration for that frozen design. It does not redefine the experiment.

## Frozen execution shape

- Arms: `record_control`, `elig_all_pubcap`, `pubtier_cap_ceiling`, `elig_all_cap_ceiling`.
- Theta: exactly `1e9`.
- Seeds: exactly `20200208`, `20200213`, `20200302`, `20200320`, `20200321`.
- Numerical replicas: 0/`c6i`, 1/`c7i`, 2/`c7a`.
- Validation: exactly three same-host four-arm jobs on seed `20200208`, one per pinned CPU family.
- Measurement: exactly 12 five-child arrays and 60 cells.
- Resources: exactly 1 vCPU and 4096 MiB per child.
- Prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/`.

`campaign.json` is the matrix of record for the generic `scripts/campaign` submitter. `entry.py` maps validation and measurement blocks to exact frozen artifact names. `cell.py` is the one-cell worker. `validate.py` is the same-host four-arm hard-gate harness. `readout.py` independently reduces downloaded artifacts. `LEDGER.md` records measured build, submission, validation, completion, checksum, and cost evidence.
