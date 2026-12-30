<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — store reference
-->

# The store

A store is a folder that keeps scientific records. Each record is one file, named by the SHA-256 of its bytes, and is never changed or removed. The form of a record comes from the record package of Probantia Admission, `probantia_admission.record`; this package reads every record through it and adds no form of its own except the [event reference](#event-references). The `store` group of the [`probantia-registry` command](command.md) checks a store:

```text
probantia-registry store add STORE record|event_reference|original FILE...
probantia-registry store validate STORE
probantia-registry store check STORE HEAD [BASE]
```

- `add` takes files into the store. It is described [below](#adding-files).
- `validate` reads every file of the store and holds the records against each other.
- `check` does the same, then compares every commit up to `HEAD` with its parents and the folder on the disk with `HEAD`. With `BASE` it looks only at the commits that `BASE` does not contain.

A program can write too: the class `Store` writes and reads one record at a time.

## What lies where

| Folder | Holds | File |
| --- | --- | --- |
| one of the 21 kinds of node, such as `hypothesis` or `outcome_ref` | The nodes of that kind | `<sha256>.json` |
| `edge` | The edges between nodes, of every kind | `<sha256>.json` |
| `event_reference` | Which event announced a node | `<sha256>.json` |
| `original` | Bytes as they were received, such as a record that a domain sent | `<sha256>` |

Beside every file lies its sidecar, `<name>.sha256`, with the one line that `sha256sum` writes for the file. Whoever has only the folder can therefore check it with `sha256sum --check`. A store has no other file and no other folder. It is a folder of its own inside a repository, never the repository itself.

## Writing and reading

A file is written under a new name or not at all. The bytes go into a file without a name, which gets its name in one step when all of it is on the disk. The record comes first and its sidecar second, so a stop between the two leaves a record without a sidecar: the check names it `missing_sidecar`, and writing the same record again adds the sidecar. For the same reason a program that reads while another one writes can meet that state for a moment.

Writing a record that is there already changes nothing. Other bytes under the name, another sidecar, a link, a folder, a device or a file with a second name are refused, and nothing is written then. Reading verifies the file, its place and its sidecar each time.

The folder must lie on a Linux file system that can hold a file without a name, as ext4, XFS, Btrfs and tmpfs can. A file has at most 16 MiB. An edge is stored without a look at the nodes that it joins, and nothing is said then about the store as a whole; that is what `validate` is for.

## Adding files

```text
probantia-registry store add records record proposal.json edge.json
probantia-registry store add records original answer.bin
```

The second argument says what the files hold; nothing is guessed from their content. A `record` is a node or an edge and an `event_reference` a reference, each in its one form. An `original` is any bytes. Another program can have written the files, for example one that prepares a proposal.

- **All files are checked before the first is written.** One that is refused or missing keeps all of them out. The report names it with `argument`, its place in the command: the store is the first and the first file the third.
- **Nodes go before edges.** Otherwise the order is that of the command. Whatever stops the command leaves no edge without a node that was handed over with it.
- **Repeating is safe.** What is there already is `found`, and nothing is replaced.
- **A file is read again when its turn comes.** When it has changed or gone by then, or when the store cannot take it, the command ends there. `entries` lists what had been written, and the same command can go on later.

A file is read under the rules of a store: a regular file with one name and at most 16 MiB. The store as a whole is not judged, so run `validate` afterwards. The commit is yours to make.

| Code | Exit | Meaning |
| --- | --- | --- |
| `not_regular_file`, `not_single_link`, `file_too_large` | 2 | The file cannot be read as one. |
| the refusals of the record package | 2 | The file does not hold what the command says. |
| `name_is_not_digest`, `wrong_sidecar`, `not_a_folder` and the like, with a `path` | 2 | Something else is in the way inside the store. |
| `file_unavailable` | 3 | The file is not there or cannot be read. |
| `store_unavailable` | 3 | The store is not there or cannot be written. |

## Event references

The event that announced a node, such as a frozen protocol, is a record elsewhere. A node does not name it, and it does not replace the node. The store keeps beside the node one reference with four members: `node_sha256`, the `event_kind`, the digest of the event in `event_sha256`, and the `anchor` that gives the event a place in time. The event itself is not read, and the age of the anchor is not checked.

| Event | Announces |
| --- | --- |
| `admission_decided` | an admission receipt |
| `disposition_recorded` | a disposition or a rights grant |
| `first_opening_recorded` | an opening record |
| `forecast_registered` | a forecast |
| `model_decision_recorded` | a decision |
| `protocol_frozen` | a freeze record |

## What `validate` asks

The check lists everything that it finds and does not stop at the first finding. The findings stand in one order: by path, then in the order of this table. Each has the `path` of the file at fault, the `reason`, and in `about` what the last column says, or null.

| Reason | Meaning | About |
| --- | --- | --- |
| `unexpected_entry` | A file or folder that no store has. | |
| `not_a_folder` | A link or a file stands where a folder belongs. | |
| `not_regular_file` | A link, a folder, a pipe, a socket or a device stands where a file belongs. | |
| `not_single_link` | The file has a second name, through which it could change. | |
| `file_too_large` | The file is longer than 16 MiB. | |
| `name_is_not_digest` | The bytes have another digest than the name says. | |
| `missing_sidecar` | The sidecar is absent. | |
| `wrong_sidecar` | The sidecar says something else than the digest and the name of the file. | |
| `sidecar_without_record` | The sidecar is there and its file is not. | |
| `refused_record` | The bytes are no record in its one form. | the code of the record package |
| `wrong_folder` | The record belongs into another folder. | that folder |
| `refused_edge` | The edge contradicts its two nodes. | the code of the record package |
| `absent_node` | A node that the record names is not in the store. | the digest of the node |
| `other_node_kind` | A node that the record names is of another kind than its field asks for. | the digest of the node |
| `unknown_artefact` | A rights grant or a disposition is about an artefact that nothing else in the store knows. | the digest of the artefact |
| `repeated_edge` | Another edge has the same kind and the same two nodes. | the digest of that edge |
| `edge_on_cycle` | The edge lies on a circle, so a record would come before itself. | the kind of the edge |
| `no_producing_attempt` | No attempt produces the outcome. | |
| `several_producing_attempts` | More than one attempt produces the outcome. | the digest of each attempt |
| `no_decision_edge` | A receipt decides on a submission and is joined to no attempt or evaluation. | |
| `several_decision_edges` | A receipt is joined to more than one record that it decides on. | the digest of each of them |
| `event_kind_mismatch` | The event cannot have announced a node of this kind. | the kind of the node |
| `repeated_event` | Another reference has the same node or the same event. | the digest of that reference |

A record takes part in the checks between records only when its bytes are sound and lie at their place. A fault of its sidecar alone does not keep it out.

These readings are the strict ones among those that the design leaves open:

- An outcome needs exactly one attempt that produces it, so an outcome without one is a finding and not only an outcome with two.
- A receipt that admits, refuses or holds a submission needs exactly one edge `admits`, `refuses` or `holds`. A receipt with the status `not_submitted` needs none.
- Edges of the kinds `supersedes`, `repairs` and `chains` may form no circle. The edges are followed as they stand, also those that another check refuses.
- What a grant or a disposition is about must be known to the store: as a node, as archived bytes, or as a digest that a node of another kind states.
- The absence of any other edge is no finding, because no rule says that it must exist.

`counts` in the report says how many nodes, edges, event references and archived files could be used. `unarchived` counts the records of a domain that a node names and whose received bytes are not in `original`. That is no fault: such a record may have to stay with its domain. An archived file that no node names is no fault either.

## What `check` asks of the history

A folder cannot show that something was taken away. Its git history can. Between a parent and a commit only one thing may happen inside the store: a new regular file appears together with its sidecar. A merge is compared with each of its parents, so a change that a branch made and a merge hides is seen in the commit that made it.

| Change | Meaning | About |
| --- | --- | --- |
| `base_not_in_history` | `HEAD` does not contain `BASE`, so the history was replaced. | the commit `BASE` |
| `deleted` | The file is gone. | |
| `renamed` | The file is gone and its content appears under another name. | the new path |
| `rewritten` | The file has other bytes. | |
| `mode_changed` | The file has another mode. | the new mode |
| `type_changed` | The file has become a link, or the other way round. | the new mode |
| `wrong_mode` | A new entry is no regular file, or one that can be run. | its mode |
| `missing_sidecar` | A new file came without its sidecar. | |
| `sidecar_without_record` | A new sidecar came without its file. | |
| `not_on_disk` | `HEAD` has the file and the folder does not. | |
| `other_on_disk` | The folder has other content than `HEAD`. | |
| `not_committed` | The folder has a file that `HEAD` does not. | |

The older commits come first, and what is wrong in the folder comes last. A fault in the history stays there for good, also when a later commit puts it right. After somebody has looked at it, the check goes on from there with the faulty commit as `BASE`. `BASE` is trusted: the check does not ask what happened before it.

The check runs `/usr/bin/git` without the settings of the user or the machine, without a network and without replaced commits, and it writes nothing. It refuses a shallow clone, because older commits are missing there. It trusts the repository to hold its own objects, so run it in a fresh full clone when the repository itself is in doubt.

## What the checks cannot see

- There is no list of what must be in a store. A record that was deleted is an `absent_node` when another record names it. When nothing names it, only the history shows that it is gone, and a record that was never committed leaves no trace at all.
- The history is that of one folder. When a store moves to another path, its history begins there.
- Two edges that say the same are found by `validate` and not refused when they are written.
- The digest that a domain gives its own record is not computed again.
- A store that is sound is complete and consistent as far as this page says. Whether its records are true, whether a signature holds, whether an anchor is older than an edge, whether a receipt follows from its submission and whether a withdrawal was followed is not checked.

## The report

Each command prints one line of JSON and exits 0 when the `status` is `sound`, 2 for `findings`, 3 when the store or its history could not be read or the report cannot be written, and 4 for an invalid invocation. When only the history could not be read, the report still holds what was found in the files. An empty store is sound, and its counts say that it is empty.

| Code | Exit code | Meaning |
| --- | --- | --- |
| `store_unavailable` | 3 | The folder, or something in it, is absent or cannot be read, or the path of the store is itself a link. |
| `store_too_large` | 3 | The store has more than a million entries. |
| `git_failed` | 3 | Git is absent, refuses the folder or does not end within an hour. |
| `history_too_large` | 3 | An answer of git is longer than 256 MiB. |
| `shallow_history` | 3 | The clone does not have all commits. |
| `unknown_commit` | 3 | `HEAD` or `BASE` leads to no commit. |
| `invalid_arguments` | 4 | The arguments are none of the forms above. |

::: probantia_registry.store

::: probantia_registry.validation

::: probantia_registry.history

::: probantia_registry.event_reference

::: probantia_registry.findings

::: probantia_registry.store_command
