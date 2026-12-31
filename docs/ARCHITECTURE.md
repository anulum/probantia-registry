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

**The package** holds six capabilities. [The store](api/store.md) writes and reads one record at a time, and its command takes files from outside. The check of a whole store reads every file and holds the records against each other. The check of the history compares every commit with its parents. [A draft](api/graph.md) holds many records under names; the package gives each its digest and adds all of them or none. [Questions](api/questions.md) find what became of a hypothesis, an experiment or a model version, and what rests on a single record, today or at an earlier commit. [The order](api/chronology.md) of a registration and an opening is derived from archived evidence and from the heads of logs that the reader trusts. The modules depend on each other in one direction only: the command, the draft in a store, the order, the questions, the checks, the rules between records, the files, the findings.

**What the tooling contains:** the repository's metadata, source-provenance, workflow, dependency-alignment, documentation, inventory and preflight controls.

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

The store holds what is there of these records today: nodes with their parents, freezes and their amendments, attempts, dispositions and receipts, in the form that Probantia Admission defines. The rights field, the journal checkpoint, the signature of an event and every record from the attempt index downwards that is a view or a schema of its own are planned.

## The store in one folder

- **One file, one name.** A file is named by the digest of its bytes, so two writers of one record write the same file, and other bytes cannot take its place unnoticed.
- **A sidecar beside every file.** It repeats the digest in a form that common tools read, and it makes an interrupted writing visible.
- **Edges are records.** Whoever wants to know what follows from a record reads the edges; a record never says what came after it.
- **Events stay outside.** A reference names the event that announced a node. The event does not replace the node.
- **Two checks, because each sees what the other cannot.** The files show that something named is absent. The history shows that something was there.

## Isolation

- **Data, not code.** The repository holds records; its code is limited to the store and its checks, intake provenance, the projection generator and the command that prints the declared state.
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
