<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — package description
-->

# Probantia Registry

Probantia Registry is the repository of a part of the Probantia evidence programme. This package holds its first capabilities: a store that keeps scientific records as files named by their digests, the check of a whole store, the check that its git history only ever added records, a way to write many records as one draft, questions to the records, and the order of a registration and an opening. It is a prototype, and it judges neither what a record says nor any signature.

- The module `probantia_registry.store` writes and reads the nodes and edges of the record graph, references to the events that announced them, and archived bytes. It needs Linux and a file system that can hold a file without a name.
- The command `probantia-registry store add` takes files with records, event references or archived bytes into a store, all of them or, when one is refused, none.
- The command `probantia-registry graph add` takes many records from one draft, in which names stand where a record holds a digest. It computes the digests, and adds everything or, when the store would not be sound with it, nothing. `graph check` does the same without writing.
- The command `probantia-registry store validate` checks every file of a store and holds the records against each other: absent nodes, edges that contradict their nodes, repeated edges, circles and missing decisions.
- The command `probantia-registry store check` does the same and then compares every commit of the store's git history with its parents. It needs git at `/usr/bin/git`.
- The command `probantia-registry query` says what became of a hypothesis, what was tried in an experiment and on what a version of a model rests, today or at an earlier commit. Failures, refusals and verdicts against the hypothesis stand in every answer. `query support` says on what a single record or file rests and what rests on it. A store with a fault gives none. It exits 0 for an answer and 2 when the store cannot give one.
- The command `probantia-registry query chronology` derives whether a forecast was registered before its outcomes were opened, from archived evidence and from a file in which the reader names the published heads of logs. An order that the evidence does not show stays unresolved, whatever the records say about themselves.
- The three `store` commands exit 0 when everything was added or the store is sound, 2 for a refused file or for findings, 3 when a file, the store or its history could not be read or the report cannot be written, and 4 for an invalid invocation.
- The package reads records with `probantia_admission.record`. It needs `probantia-admission`, from 0.1.0 and below 0.2, which the installer brings with it.
- The command `probantia-registry describe` prints the declared state as one JSON report: the repository, the lifecycle, the prototype maturity, the implemented capabilities, no claim, one qualified and the eight planned schemas, the public remote and the concept DOI. It exits 0 when described, 2 when the packaged descriptor is refused, 3 when it is unavailable or the report cannot be written and 4 for an invalid invocation.
- The planned record schemas are declarations, not registered or qualified formats.

The package makes no claim about any result of the planned capabilities. Source, documentation, the validation gates and the archived releases are in the repository at <https://github.com/anulum/probantia-registry>. The licence is AGPL-3.0-or-later; a commercial licence is available.
