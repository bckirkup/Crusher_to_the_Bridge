# DP-UNION-02-OBS-ATTRIB-02 execution ledger

Status: frozen design declared; no AWS validation or measurement cell has run
under this campaign. The frozen design of record is `DESIGN.md` in this
directory and `docs/ledger/DP-UNION-02-OBS-ATTRIB-02.md`.

Frozen scope: exactly three same-host validation jobs (theta `1e6` on `c6i`,
theta `1e7` on `c7i`, theta `1e9` on `c7a`, all seed `20200208`, each a
sequential control/instrumented pair in one container), then exactly 30
measurement cells: theta `1e7`/`1e9` x seeds `20200208`, `20200213`,
`20200302`, `20200320`, `20200321` x numerical replicas 0/1/2 preassigned to
`c6i`/`c7i`/`c7a`. Replicas are numerical robustness replicates, not biological
Monte Carlo seeds or new lattice positions.

Execution evidence will be appended only after the pinned image, job-definition
revisions, compute environments, queues, parent/child job IDs, S3 prefix, ETA,
failure classes, and artifact checksum are known. Legacy OBS-ATTRIB-01 artifacts
are not corrected measurements and are not reused as validation evidence here.
