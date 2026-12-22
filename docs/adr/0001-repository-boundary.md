<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Decision: keep the scientific record graph in Probantia Registry as an append-only data repository

## Context

Records have a lifecycle unlike code: they are appended, cited and withdrawn, never refactored. Keeping them with the code that produces them would let a code change rewrite history, and a public view held in a second store could drift from the private one.

## Decision

**What Probantia Registry owns:**

- record node;
- freeze chain;
- attempt index;
- disposition event;
- intake provenance;
- roster;
- public projection.

**What it imports:** only Probantia Admission and Congruentia Benchmark, for their validators in CI.

**Owned elsewhere:**

| Responsibility | Owner |
|---|---|
| validators for records and reports | Probantia Admission and Congruentia Benchmark |
| domain records | the domain projects, referenced by digest |
| the transparency log and the run journal | their operators outside this group |
| rendering the public view | the reading interface that consumes the sealed projection |

## Consequences

**What can be qualified now:** repository governance and validation tooling, before domain code exists.

**What it cannot qualify:** unimplemented schemas, checks or records.

**Architectural consequences:**

- CI validates every appended record with the admission and benchmark validators.
- The public view is generated from this repository at a head, so it cannot drift.
- A dependency between the group's repositories is a pinned local release (a wheel and its digest), never a sibling path or an editable install, and it points one way only.
