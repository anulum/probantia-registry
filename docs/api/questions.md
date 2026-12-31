<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — question reference
-->

# Questions to a store

Whoever has a [store](store.md) can ask it what became of a hypothesis, how often an experiment was tried, on what a version of a model rests, and what depends on a single record. The `query` group of the [`probantia-registry` command](command.md) answers from the records alone:

```text
probantia-registry query hypothesis STORE SHA256 [COMMIT]
probantia-registry query experiment STORE SHA256 [COMMIT]
probantia-registry query model STORE MODEL VERSION [COMMIT]
probantia-registry query support STORE SHA256 [COMMIT]
```

- `hypothesis` takes the digest of any version of a hypothesis.
- `experiment` takes the digest of any version of the frame of a protocol.
- `model` takes the name of a model and its version, as the proposals for it write them.
- `support` takes the digest of a record of any kind, or of a file that records state, and is described [below](#what-a-record-rests-on).

The group has one more question, about the [order of a registration and an opening](chronology.md). It has a page of its own, because its answer also rests on what the reader brings.

With `COMMIT` the answer is that of the store as it stood at that commit.

## What stands in every answer

An attempt that failed, a request that was declined, a verdict against the hypothesis, a refusal and a withdrawn record stand in the answer like everything else. Four rules hold that together:

- **A store with a fault gives no answer.** The question first checks the store as [`validate`](store.md#what-validate-asks) does. A record that cannot be read could be the failure that is missing from the answer. The report then gives the number of findings, and `store validate` names them.
- **Versions belong together.** A new version of a hypothesis or of a frame does not hide what was tried under the old one. Whichever version is asked about, all of them answer.
- **What a record says of itself counts.** A request names its frame and a freeze names its frame. They are found also when nobody wrote the edge that says the same.
- **What nothing connects is listed.** Every answer names, under `unjoined`, the records of the whole store that no other record connects to an experiment: attempts without a request, verdicts about such attempts, frames that belong to no hypothesis, and so on. The store cannot say whether they belong to the question. A reader who counts has to look at them.

The answer names each record by its digest and repeats the words that matter to a reader. The verdict and the end of an attempt are the words of their domain. This package never says that a hypothesis is supported or refuted, and it does not say which of several verdicts is the last one, because a verdict states no time.

## The state of a hypothesis

The answer derives one word for each version of a hypothesis, from its frames in their newest versions:

| State | Meaning |
| --- | --- |
| `open` | No frame tests it. |
| `framed` | A frame tests it and is not frozen. |
| `frozen` | A frame that tests it is frozen, and no attempt under it has a verdict. |
| `tested` | An attempt under such a frame has a verdict, whatever the verdict says. |

When several frames test a hypothesis, the one that came furthest counts. A hypothesis whose tested frame was replaced is `framed` again until the new frame is frozen.

## The counts

A record that stands under two requests counts once. The parts of each count add up to it:

| Count | Its parts |
| --- | --- |
| `requests` | `accepted`, `declined`, `deferred`, `answered_differently` and `unanswered` |
| `attempts` | the numbers in `ends`; also `with_verdict` and `without_verdict`; also `submitted` and `never_submitted` |
| `outcomes` | `available` and the numbers in `unavailable` |
| `receipts` | `admitted`, the numbers in `refused` and in `pending`, and `not_submitted` |

- A request with two different answers is `answered_differently`, because an answer states no time.
- An attempt is `submitted` when a receipt decides on it or on an evaluation of one of its outcomes.
- A refusal that was repaired later still counts as a refusal, beside the admission that followed it.
- `withdrawn` counts the records that were withdrawn at least once. They stay in every other count, and a restoration does not take them out.

## What a record rests on

A result is withdrawn: which decisions stood on it? A decision is doubted: which plan, attempt and outcome are behind it? `support` follows the records from one of them in both directions, as far as they go.

| Direction | Kinds of edge |
| --- | --- |
| The source rests on the target | `admits`, `attempts`, `bundles`, `chains`, `decides`, `derives`, `evaluates`, `forecasts`, `freezes`, `holds`, `judges`, `opened_in`, `opens`, `proposes`, `references`, `refuses`, `requests` |
| The target rests on the source | `frames`, `produces` |
| The edge carries nothing | `costs`, `disposes`, `grants`, `repairs`, `reviews`, `supersedes` |

So an outcome rests on its attempt, the attempt on its request, the request on its frame and the frame on its hypothesis; a decision about a model rests on the proposal, on the receipts behind it and on what they admitted. The last row holds what is said about a record without being its ground: a new version does not rest on the old one, and a repaired submission does not rest on its refusal. A join counts also when only the record states it and nobody wrote the edge.

The answer has the `dispositions` of what was asked about; the `records` with which it began; `rests_on` and `supports`, the records on the two sides; and the `joins`, each with a record, the kind of the edge and the record on which it rests. Every record stands with its kind and with each withdrawal, restoration and replacement that was recorded for it.

The digest of a file, such as a plan, a wheel or the received form of a result, is no record. The answer then begins with every record that states it, but for grants and dispositions, which are only about it. A digest that no record states is `unknown_record`.

The answer does not say that anything is wrong. Whether a decision still holds when something below it was withdrawn is for the party that made it.

## The store at a commit

Records are only ever added, so the store at a commit is a part of the folder on the disk. That holds only when nothing was taken away. The question therefore checks the whole history up to `HEAD` as [`check`](store.md#what-check-asks-of-the-history) does, before the commit and after it, and asks that the folder is the newest state. Then it reads the files of that commit alone and validates them alone.

A question about the folder without a commit cannot see that a record was deleted, unless another record still names it. Whoever needs to know asks with `HEAD`.

## What an answer does not say

- It gives no order in time beyond the times that receipts and dispositions state. Whether a freeze is older than an attempt is not checked. The order of a forecast and its opening is a [question of its own](chronology.md).
- It does not say whether a record may still be used. A withdrawal stands with its record, and the reader decides.
- Rights grants, replication bundles and the references to a hypothesis or a freeze that a domain keeps are not part of the answers.
- An answer shows everything to whoever has the store. It is no selection for the public.

## The report

The command prints one line of JSON. An answer has the `status` `answered`, the `commit` or null, and the `answer`, whose members are the fields of the classes below.

| Status or code | Exit code | Meaning |
| --- | --- | --- |
| `answered` | 0 | The store holds what the question is about. |
| `unknown_record` | 2 | No node of the store has the digest and, for `support`, none states it. |
| `other_node_kind` | 2 | The node is no hypothesis, or no frame. |
| `unknown_model` | 2 | No proposal names the model and the version. |
| `findings` | 2 | The store, or its history, has a fault. The report has the numbers of `findings` and `changes`. |
| `store_unavailable` | 3 | The folder, or something in it, is absent or cannot be read. |
| `store_too_large` | 3 | The store has more than a million entries. |
| `git_failed`, `history_too_large`, `shallow_history`, `unknown_commit` | 3 | The history cannot be read, as in the [store reference](store.md#the-report). |
| `invalid_arguments` | 4 | The arguments are none of the forms above. |

::: probantia_registry.questions

::: probantia_registry.answers

::: probantia_registry.records

::: probantia_registry.query_command
