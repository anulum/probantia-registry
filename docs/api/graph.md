<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — graph reference
-->

# A graph in one draft

A record names other records by the digests of their bytes. A freeze names its frame, a request names the frame again, and an edge names both its ends. Whoever writes such records by hand has to make them in the right order and carry every digest over. A draft spares both: it is one JSON file in which each record has a name, and the names stand where a record holds a digest. The `graph` group of the [`probantia-registry` command](command.md) makes the records and takes them into a [store](store.md):

```text
probantia-registry graph check STORE DRAFT
probantia-registry graph add STORE DRAFT
```

- `check` makes every record and holds them together with the records of the store. It prints where each one would lie and writes nothing.
- `add` does the same and then writes them.

A second reader can therefore look at the digests before anything is written, and `add` gives the same ones.

## What a draft says

| Member | Holds |
| --- | --- |
| `schema_id` | `probantia_registry.graph_draft.v1` |
| `artifact_identity` | Who writes the records: `producer_distribution`, `producer_version`, `producer_commit_sha` and `author_role_id`. It goes into every record of the draft. |
| `nodes` | An object. Each member is a name that the author chooses, with the `node_kind` and the `payload` of the node. |
| `edges` | A list. Each edge has its `edge_kind`, its ends `from` and `to`, and `anchor_reference`, which is null or an anchor. |
| `originals` | A list of paths. The bytes of these files go into the store as they are. |

All five are always there; `nodes` can be an empty object and the two lists can be empty. A name has at most 63 lowercase letters, digits, dots, dashes and underscores and begins with a letter or a digit, so it is never a digest. An end of an edge is such a name, or the digest of a node that already lies in the store.

The payload is that of the [record package](https://github.com/anulum/probantia-admission/blob/main/docs/api/record.md), member for member. Nothing is added, guessed or repaired.

## References

Wherever a payload or an anchor holds a digest, the draft may have one of these objects instead:

| Reference | Stands for |
| --- | --- |
| `{"$record": "frame"}` | The digest of the node with this name in the draft. |
| `{"$file": "plan.md"}` | The digest of the bytes of a file. |
| `{"$canonical": "score.json"}` | The digest of the RFC 8785 form of the JSON value in a file. |

No record has a member that begins with a dollar sign, so a reference is never taken for content, and any other object with such a member is refused. The order of the nodes in the draft says nothing: the program finds an order in which every node comes after those that it names. Nodes that name each other in a circle have none and are refused.

A path leads to a file below the folder of the draft, with slashes. It is written in the one plain way, without `..`, and no folder and no file on it may be a link. The file is regular, has one name and at most 16 MiB. A reference to a file does not archive it; only `originals` does that.

A file behind `$canonical` must be strict JSON without fractions and exponents, because a number such as `0.50` has no single digest across programs. State the digest of such a document yourself.

## All or nothing

Before the first file is written, the store is judged as it would be with the draft, by the rules of [`validate`](store.md#what-validate-asks). It must be sound then. A draft may therefore bring what a store lacks, such as the attempt behind an outcome, and it is refused when the store has any other fault. The reports name a record of the draft by its place there, such as `nodes.frame`, `edges.0` or `originals.1`, counted from zero, and a record of the store by its path.

The files are written in the order of the report: the originals first, then the nodes, each after those that it names, then the edges. What is there already is `found`, and nothing is replaced, so the same command can be repeated. Something can still go wrong after the check: another program changes a file or the store, or the disk is full. The command then ends there, `entries` lists what had been written, and `add` with the same draft can go on later.

## The report

| Status | Code | Exit code | Meaning |
| --- | --- | --- | --- |
| `sound` | | 0 | `check`: the store would be sound. Each entry has `where`, `path`, `sha256` and the `state` `new` or `found`. |
| `added` | | 0 | `add`: everything lies in the store. The `state` is `stored`, `found` or `completed`, as in the [store](store.md#adding-files). |
| `findings` | | 2 | The store would have a fault. Each finding has `where`, the `reason` from the list of `validate`, and `about`. |
| `refused` | `invalid_name` | 2 | A name in `nodes` has another form. |
| `refused` | `invalid_reference` | 2 | An object with a dollar sign is none of the three references. |
| `refused` | `names_in_a_circle` | 2 | A node names itself through others. |
| `refused` | `path_outside` | 2 | A path is not a plain one below the folder of the draft. |
| `refused` | `repeated_record` | 2 | Two entries of the draft give the same record. |
| `refused` | `unknown_name` | 2 | A reference or an end names no node of the draft. |
| `refused` | `name_is_not_digest` | 2 | A file changed after the check, or other bytes lie in the store under the name. |
| `refused` | a code of the record package, or of a file that no store takes | 2 | What the draft says is no record, or a file cannot be read as one. |
| `unavailable` | `file_unavailable` | 3 | The draft or a file that it names is not there. |
| `unavailable` | `store_unavailable`, `store_too_large` | 3 | The store cannot be read, or has more than a million entries. |
| `unavailable` | `not_written` | 3 | The store did not take a file, or a file went away meanwhile. |
| `invalid_invocation` | `invalid_arguments` | 4 | The arguments are none of the forms above. |

A refusal has `where` and, before anything was written, `detail` with the rule that failed. It repeats names of members, never content.

## The schema

The JSON Schema `probantia_registry.graph_draft.v1` states the form of a draft, and the package ships it. It leaves to the command what one look at a value cannot show: whether a payload fits its kind, whether a name is known, whether names run in a circle, and where a path leads.

## What the command does not do

- It does not say whether a record is true, or whether a digest that the author wrote belongs to anything.
- It takes no [event references](store.md#event-references); those go in with `store add`.
- It makes no commit. The history of the store is yours to write and is checked by [`store check`](store.md#what-check-asks-of-the-history).

::: probantia_registry.graph_draft

::: probantia_registry.graph_command
