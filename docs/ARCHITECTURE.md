<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Repository architecture

## Current executable tooling

**What it contains:** the repository's metadata, source-provenance, workflow, dependency-alignment, documentation, inventory and preflight controls.

**What each control does:** it inspects its fixed, declared local scope.

**What received metadata cannot do:** select another acceptance policy or grant domain authority.

Foundation qualification is in progress.

## Intended domain boundaries

| Record | Responsibility | Required evidence |
| --- | --- | --- |
| Record node | One record | Digest, parents, rights field, journal checkpoint |
| Freeze chain | A protocol's history | Freeze and amendments linked by digest |
| Attempt index | Every attempt | Failures and refusals included |
| Disposition event | Withdraw or restore | Signature of the named authority; restore by the same authority |
| Intake provenance | Who brought an artefact | Signer, key and retention |
| Roster | Every attempted case | Scope digest and registry head |
| Public projection | What the public may see | Three states, rights per audience, sealed snapshot digest |

## Isolation

- **Data, not code.** The repository holds records; its code is limited to CI validation, intake provenance, the projection generator and the command that prints the declared design.
- **Low-entropy restricted material** is published only as salted or keyed digests.
- **Dependencies.** A dependency between the group's repositories is a pinned local release (a wheel and its digest), never a sibling path or an editable install, and it points one way only.

## Planned record schemas

- `probantia_registry.record_node.v1`
- `probantia_registry.freeze_chain.v1`
- `probantia_registry.attempt_index.v1`
- `probantia_registry.disposition_event.v1`
- `probantia_registry.intake_provenance.v1`
- `probantia_registry.roster.v1`
- `probantia_registry.public_projection.v1`

These are planned identifiers. None of them is registered or qualified here.

Read [validation tooling](validation-tooling.md) for the executable repository interfaces.
