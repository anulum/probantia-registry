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

## The store

**Files.** Every file of a store is received data. The package opens each folder and file without following a link, reads only regular files with one name and at most 16 MiB, and parses them strictly. A finding names the file and a fixed reason; it repeats digests and names of kinds, never the content of a record. The name of a file that does not belong into a store is repeated in the report, with every byte that is no text escaped.

**Drafts.** A draft and the files that it names are received data, and somebody else can have written them. A path leads only below the folder of the draft, no link on it is followed, and a file is read under the rules of a store. Everything is checked before the first byte is written; then each file is read again and must still have its digest. A draft puts records into a store, so read the report of `graph check` before you add one that is not yours.

**History.** The check of the history starts one program, `/usr/bin/git`, with fixed arguments. The names of commits that a caller gives reach it on its standard input and are never options. The settings of the user and of the machine, replaced commits, grafts and the fetching of missing objects are switched off. The settings of the repository itself stay in force, so check a repository that somebody else prepared in a fresh clone of your own.

**Questions.** An answer is taken from the records of one sound store and shows all of them to whoever may read the store. It is no selection for a public, and it does not say whether a withdrawn record may be used. A record that lies there without a connection is listed, so nobody can hide a result by leaving out an edge. A record that was never written cannot be listed.

**Order.** Whoever writes records can write any time and any anchor tier into them. The answer about the order of a registration and an opening therefore rests on archived evidence only. A tier above the clock and the journal of one computer comes only from a head of a log that the reader names in a file of their own. The signatures of a log are not checked, and two heads of one log are not compared: a reader who trusts a head that nobody published is deceived by it.

**Who may write.** A store has no access control. Whoever may write to the folder can damage it, and the checks then name the damage. Whoever may replace the whole history can also replace what `HEAD` means; keep the commit that was checked last outside the repository and give it as `BASE`.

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
| A rewrite of history after a record was cited | Records are append-only and content-addressed; a correction is a new record. The [check of the history](api/store.md) names every record that was changed, removed or renamed |
| A restricted record leaked through a public tombstone or link | Existence and links are omitted unless their disclosure is itself authorised |
| A withdrawal by an authority that does not own the record | Only the authority named in the trust policy may withdraw or restore; a foreign event is recorded and ignored |
| Identical bytes restored after withdrawal and treated as admitted | A restore re-opens admission with current rights; nothing derived while withdrawn is restored automatically |

## Residuals named, not removed

- **No list of what must exist.** A deleted record that no other record names is seen only in the git history, and one that was never committed is not seen at all.
- **One path.** The history of a store that moves to another folder begins there.
- **Copies already distributed.** A withdrawal cannot recall copies of a previous public projection.

**Not claimed:** no isolation, physical, statistical, safety or durability guarantee is claimed by this foundation.
