<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

# Probantia Registry

Probantia Registry is being built as the append-only, content-addressed record graph of the group's science, with signed dispositions, intake provenance, rosters and a generated public projection. Its current executable surface is the package `probantia-registry`, which holds the [store of records](api/store.md), the check of a whole store, the check of its git history, [many records from one draft](api/graph.md), [questions](api/questions.md) to its records and the [order of a registration and an opening](api/chronology.md), and repository validation tooling. It has no project or withdraw command, no registered record format and no stored record.

Records are never edited or deleted, and a restricted record's existence is omitted where its disclosure is not authorised.

Probantia Registry is part of the **Scientific Discovery and Experimentation** group (SCIENTIFIC-DISCOVERY-AND-EXPERIMENTATION). The [group and project map](https://github.com/anulum/probantia/blob/main/docs/ecosystem.md) shows the group's seven repositories, their dependencies and where this repository sits.

Read the [tutorial](tutorials/first-report.md), the [store tutorial](tutorials/keep-a-store.md), the [graph tutorial](tutorials/write-a-graph.md), the [question tutorial](tutorials/ask-a-store.md), the [chronology tutorial](tutorials/show-the-order.md), [Architecture](ARCHITECTURE.md), [validation tooling](validation-tooling.md), [data boundaries](THREAT_MODEL.md) and the [repository boundary decision](adr/0001-repository-boundary.md).
