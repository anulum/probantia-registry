<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — repository foundation
-->

<p align="center">
  <img src="docs/assets/probantia_registry_header.png" width="1280" alt="Probantia Registry — append-only scientific record graph">
</p>

# Probantia Registry

[![Repository correctness](https://github.com/anulum/probantia-registry/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/anulum/probantia-registry/actions/workflows/ci.yml)
[![Documentation](https://github.com/anulum/probantia-registry/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/anulum/probantia-registry/actions/workflows/docs.yml)
[![Coverage](https://codecov.io/gh/anulum/probantia-registry/graph/badge.svg)](https://codecov.io/gh/anulum/probantia-registry)
[![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/anulum)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-anulum-ffdd00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/anulum)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![REUSE status](https://api.reuse.software/badge/github.com/anulum/probantia-registry)](https://api.reuse.software/info/github.com/anulum/probantia-registry)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17492/badge)](https://www.bestpractices.dev/projects/17492)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/anulum/probantia-registry/badge)](https://scorecard.dev/viewer/?uri=github.com/anulum/probantia-registry)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24906279.svg)](https://doi.org/10.5281/zenodo.24906279)

Probantia Registry is being built as the append-only, content-addressed record graph of the group's science: hypotheses, frozen protocols, attempts, admissions and refusals, model decisions and replication bundles, linked by digest and anchored by a transparency log. It covers:

- record nodes and the freeze chains and attempt indexes that link them;
- signed withdrawal and restoration events;
- the provenance of every intake: who signed, with which key, and how long it is kept;
- rosters of every attempted case in a scope;
- the generator of the public projection, which the public reads but never writes.

Probantia Registry is part of the **Scientific Discovery and Experimentation** group (SCIENTIFIC-DISCOVERY-AND-EXPERIMENTATION). The [group and project map](https://github.com/anulum/probantia/blob/main/docs/ecosystem.md) shows the group's seven repositories, their dependencies and where this repository sits.

**What this checkout holds:** the package `probantia-registry` with its first capabilities, the store of records, the check of a whole store, the check of its git history, questions to its records and the order of a registration and an opening, and the repository's validation tooling and documentation. The package is a prototype, and full foundation qualification is in progress.

There is no project or withdraw command, no registered record format, and no stored record, roster or public projection.

**What does not exist yet:**

- a CI job that checks a store in this repository;
- a check of receipts, signatures or the order in time;
- the effect of a withdrawal, or an intake-provenance record;
- a roster or public projection;
- a registered record schema;
- any stored record.

## The store

A store is a folder in which every record is one file, named by the SHA-256 of its bytes, beside a sidecar that `sha256sum --check` reads. Records are written once and never replaced. The command takes files into a store and checks the store and its git history; a program can write with `probantia_registry.store`:

```text
probantia-registry store add records record proposal.json edge.json
probantia-registry store validate records
probantia-registry store check records HEAD
```

`add` checks every file before it writes the first, and writes nodes before edges. `validate` reads every file, verifies every edge against its two nodes and names what is absent, repeated or runs in a circle. `check` also compares every commit with its parents and names each record that was ever rewritten, deleted, renamed or replaced by a link, also when a merge hides it. Both list everything they find and exit 0 when the store is sound, 2 for findings and 3 when something could not be read.

There is no list of what must be in a store. A record that was deleted and that nothing names can therefore be seen only in the history. The [store reference](docs/api/store.md) lists every reason and what the checks cannot see.

## A graph in one draft

An experiment has many records, and each names others by their digests. A draft holds them all in one JSON file, with a name wherever a record needs a digest:

```text
probantia-registry graph check records draft.json
probantia-registry graph add records draft.json
```

`check` computes every digest, holds the new records together with those of the store and prints where each one would lie. `add` does the same and writes them, all or none: a draft that would leave the store with a fault is refused, and the report has the author's name for the record at fault. The [graph reference](docs/api/graph.md) lists what a draft can say, and the [tutorial](docs/tutorials/write-a-graph.md) goes through one.

## The questions

A sound store answers what became of a hypothesis, what was tried in an experiment, and on what a version of a model rests:

```text
probantia-registry query hypothesis records SHA256
probantia-registry query hypothesis records SHA256 HEAD
```

`SHA256` is the digest of the hypothesis. The answer has all its versions, every request and attempt with its end, its verdicts in the words of their domain, the refusals and withdrawals, and counts that add up. It also lists what no record connects to an experiment. A store with a fault gives no answer, because the faulty record could be the failure that is missing. With a commit the whole history is checked first, and the answer is that of the store at that commit. The [question reference](docs/api/questions.md) explains every word and every count.

When a result or a file is withdrawn, one question shows what depends on it:

```text
probantia-registry query support records SHA256
```

The answer follows the records in both directions, from the hypothesis to the decision about a model, and shows every withdrawal among them. It does not judge whether a decision still holds.

## The order of a registration and an opening

A forecast counts for more when it was registered before anybody saw the outcomes. The store can say whether its evidence shows that:

```text
probantia-registry query chronology records SHA256 trust.json
```

`SHA256` is the digest of the forecast, and `trust.json` names the heads of logs that you got from the place where they were published. Two readings of one clock, two numbers of one journal, or a head that covers the registration and that the opening names show an order. Everything else leaves it unresolved, and the answer names the ground. What a record says about its own anchor counts for nothing. The [chronology reference](docs/api/chronology.md) explains the evidence, the file and every ground.

## Boundary

**What this project owns:**

| Record | Scope |
|---|---|
| Record node | One content-addressed record with its parents, its journal checkpoint and its rights field |
| Freeze chain | A protocol's freeze and every amendment, linked by digest |
| Attempt index | Every attempt of a protocol, including failures and refusals |
| Disposition event | A signed withdrawal, restoration or supersession by the authority named in the trust policy |
| Intake provenance | Who signed an artefact, with which key, and its retention |
| Roster | Every attempted case in a frozen scope at a registry head, inside a databank or outside it |
| Public projection | A sealed, generated view with three public states: public body, restricted shown by digest only, and absent |

**Static imports allowed by the design:** only Probantia Admission and Congruentia Benchmark, for their validators. The package imports the record package of Probantia Admission, which the installer brings with it, and nothing from Congruentia Benchmark yet. A dependency between the group's repositories is a pinned local release (a wheel and its digest), never a sibling path or an editable install, and it points one way only.

**Records read without importing their code:**

| Source | Records consumed |
|---|---|
| Domain projects | their records by digest; domain records are referenced, never copied |
| The transparency log and run journal | inclusion proofs and checkpoints, operated outside this group |

**Planned downstream:** Probantia and Probantia Agent Calibration read it by digest, never by import; the public projection is rendered read-only elsewhere.

**Explicit non-claims and operating boundaries:**

- Records are never edited or deleted; a correction is a new record that cites the old one.
- Domain records are referenced by digest and never copied or re-issued.
- A restricted record's existence or links are omitted where their disclosure is not itself authorised.
- The public projection is generated and sealed; it is not a second repository and no reader writes it.

## Current tooling

Repository controls inspect:

- metadata and source attribution;
- workflows and dependency alignment;
- native documentation and repository inventory;
- preflight orchestration.

Metadata declares the maturity of a prototype with six implemented capabilities and an empty claim inventory.

- Use the exact environment in [Contributing](CONTRIBUTING.md).
- Full CI and preflight belong in CI or in an explicitly admitted pre-push environment.
- See [Validation](VALIDATION.md) for the maintained validation scope.

## Intended evidence

Every record will be validated in CI by the admission and benchmark validators, and every record will carry the journal checkpoint it was appended under, so that its log inclusion can be checked without trusting the journal host.

None of the planned record schemas is registered or qualified by this foundation.

## Documentation and support

The [documentation](https://anulum.github.io/probantia-registry/) has five tutorials, the command, store, graph, question and chronology references and the validation tooling. Read also [Architecture](ARCHITECTURE.md), [support](SUPPORT.md), [security reporting](SECURITY.md) and [citation metadata](CITATION.cff). Each release is archived on Zenodo. The DOI badge links the concept DOI, which always resolves to the newest archived release.

**Not claimed:**

- a hosted service or a package on PyPI;
- a stored record, a roster or a public projection.

## Licence

Source is licensed under [AGPL-3.0-or-later](LICENSE). A commercial licence is available through the contact in [NOTICE](NOTICE.md).

<p align="center">
  <a href="https://www.anulum.li">
    <img src="docs/assets/protoscience_logo.png" height="44" alt="PROTOSCIENCE">
  </a>
  <br><br>
  <a href="https://www.anulum.li">
    <img src="docs/assets/brand/anulum_aaa_transparent.png" height="70" alt="ANULUM">
  </a>
  &nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.anulum.li">
    <img src="docs/assets/fortis_studio_logo.jpg" height="70" alt="Fortis Studio">
  </a>
  <br>
  <em>Developed by <a href="https://www.anulum.li">ANULUM</a> / Fortis Studio under PROTOSCIENCE</em>
</p>

## Text and data mining reservation

The rightsholder, Miroslav Šotek (ANULUM), expressly reserves the use of the
works in this repository for text and data mining, including the collection of
this content for, and its use in, training, fine-tuning or evaluating machine
learning and artificial intelligence models, in accordance with Article 4(3) of
Directive (EU) 2019/790 and the national provisions transposing it.

No permission for such use has been granted beyond what the licence in
`LICENSE` grants. This reservation does not change that licence: uses the
licence permits remain permitted on its terms, including its attribution and
share-alike conditions.

Reservation made on 2026-12-03. Requests for permission: contact the
rightsholder through the contact listed in this repository.
