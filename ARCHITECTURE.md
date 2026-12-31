<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Architecture

## Current executable surface

The checkout contains:

- the package `probantia-registry` with the store of records, the check of a whole store, the check of its git history, many records from one draft, questions to its records and the order of a registration and an opening, and a command for all of them and the declared state;
- repository validation tooling;
- dedicated tests;
- workflow definitions;
- native documentation.

The six capabilities are prototypes. The metadata keeps the claims empty and names one qualified form, that of a draft; no record format is qualified.

## Intended data flow

1. **Append.** A record is appended with its parents, rights field and journal checkpoint; CI validates it. The [store](docs/api/store.md) writes a record and checks the whole, and a [draft](docs/api/graph.md) brings many records at once; the journal checkpoint and the CI job are planned.
2. **Index.** Freeze chains and attempt indexes link every attempt, refusal and repair. A [question](docs/api/questions.md) already finds them for one hypothesis, one experiment or one model version, and everything that rests on one record.
3. **Dispose.** The question what rests on a record shows how far a withdrawal reaches. Withdrawals and restorations are signed events by the authority named in the trust policy; a restore needs a new admission.
4. **Project.** A sealed public projection is generated at a registry head for each audience.

## Ownership

**This project owns** the planned Probantia Registry records and their boundary rules.

**Owned elsewhere:**

| Responsibility | Owner |
|---|---|
| validators for records and reports | Probantia Admission and Congruentia Benchmark |
| domain records | the domain projects, referenced by digest |
| the transparency log and the run journal | their operators outside this group |
| rendering the public view | the reading interface that consumes the sealed projection |

## Interpretation

- **Append-only.** History is kept, including refusals, failures and withdrawals.
- **Closure under reference.** A public record that cites a restricted one shows only its digest and a typed absence, or nothing where even that is not authorised.

Read [the documentation architecture](docs/ARCHITECTURE.md) for the planned records, domain rules and schema identifiers.
