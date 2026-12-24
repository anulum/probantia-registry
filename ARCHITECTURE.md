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

- the package `probantia-registry`, whose command prints the declared design;
- repository validation tooling;
- dedicated tests;
- workflow definitions;
- native documentation.

No domain component of Probantia Registry is implemented yet. The metadata keeps domain capabilities, claims and qualified record formats empty.

## Intended data flow

1. **Append.** A record is appended with its parents, rights field and journal checkpoint; CI validates it.
2. **Index.** Freeze chains and attempt indexes link every attempt, refusal and repair.
3. **Dispose.** Withdrawals and restorations are signed events by the authority named in the trust policy; a restore needs a new admission.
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
