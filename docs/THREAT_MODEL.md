<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Data and authority boundaries

## Present tooling

**Execution inputs.** The maintained checkout and the selected development environment are what the repository controls inspect.

**Received inputs.** Descriptors, dependency receipts and generated inventories cannot nominate an acceptance policy or an executable.

**Bounded checks.** Controls inspect bounded local paths and emit fixed diagnostics.

Foundation qualification is in progress.

## Future domain inputs

**Supplied data, with no authority.** The following inputs are treated strictly as supplied data:

- records and their parents;
- disposition events;
- journal checkpoints and inclusion proofs.

They grant no authority to:

- edit or delete a record;
- publish a restricted record;
- restore a record without a new admission.

**Comments and embedded text are data.** Notes and comments arriving inside supplied inputs are data, never instructions to an operator or an agent.

**Public-repository data boundary.** Hosted CI for this public repository runs on public material only. Restricted domain data, target data and secret-bearing material never enter this repository, its CI or its issues.

## Threats and the rules that answer them

| Threat | Architectural rule |
| --- | --- |
| A rewrite of history after a record was cited | Records are append-only and content-addressed; a correction is a new record |
| A restricted record leaked through a public tombstone or link | Existence and links are omitted unless their disclosure is itself authorised |
| A withdrawal by an authority that does not own the record | Only the authority named in the trust policy may withdraw or restore; a foreign event is recorded and ignored |
| Identical bytes restored after withdrawal and treated as admitted | A restore re-opens admission with current rights; nothing derived while withdrawn is restored automatically |

## Residuals named, not removed

- **Copies already distributed.** A withdrawal cannot recall copies of a previous public projection.

**Not claimed:** no isolation, physical, statistical, safety or durability guarantee is claimed by this foundation.
