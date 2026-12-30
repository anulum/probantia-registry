<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — chronology reference
-->

# The order of a registration and an opening

A forecast counts for more when it was registered before anybody saw the outcomes. A submission to [Probantia Admission](https://github.com/anulum/probantia-admission) states how that is known: an anchor tier, and whether the order is resolved. This part of the package derives both from a [store](store.md), so that nobody states more than the evidence shows:

```text
probantia-registry query chronology STORE FORECAST TRUST [COMMIT]
```

- `FORECAST` is the digest of the record of the forecast.
- `TRUST` is a file of yours, outside the store. It is described [below](#what-the-reader-brings).
- With `COMMIT` the answer is that of the store as it stood at that commit.

## What shows an order

| Evidence | Order | Tier |
| --- | --- | --- |
| Two readings of the steady clock of one computer within one start of it | by the reading | `author_clock` |
| Two numbers of one journal within one start of it | by the number | `same_host_hub_sequence` |
| The registration is an entry of a log under a head, and the opening names this head | the registration came first, because the opening could not name a head that did not exist yet | the tier that you grant the head |

Everything else leaves the order open. A time of day orders nothing, whatever wrote it. Two starts of a computer or of a journal count anew, so their numbers are not compared.

## What has to lie in the store

- **The events.** The reference beside a forecast or an opening names an event by digest. The bytes of the event are archived as an original. The event has to name the same record and to say the same about it, and the event of an opening has to name the event of the registration. Without that, an old event of something else could stand for the registration.
- **The evidence.** The anchor of the reference names one of four small documents, archived in the same way: a clock reading, a journal position, an inclusion in a log, or the head of a log. `evidence_bytes` writes them and `parse_evidence` reads them.
- **The head that the opening names.** For a log, the anchor inside the record of the opening names the document of the head. It has to be the very head under which the registration was included.

The entries of a log are the bytes of the events. The tree over them is that of RFC 6962, and the proof is followed as RFC 9162 describes it.

## What the reader brings

No store can show that the head of a log was published. The reader names the heads that they got from the place of publication:

```json
{
  "event_edition": "example.event.v1",
  "heads": [
    {
      "root_sha256": "5feceb66ffc86f38d952786c6d696c79c2dbc239dd4e91b46729d73a27fb57e9",
      "tree_size": 1284,
      "tier": "external_independent"
    }
  ]
}
```

- `event_edition` is the value of `schema` in the events that are accepted.
- `tier` is `external_independent` for a head that was published outside the organisation, and `isolated_internal_anchor` for one that was put where the author cannot write.

A head that is not in the file shows nothing. The tier that a record states for its own anchor counts for nothing.

## The answer

| Member | Meaning |
| --- | --- |
| `opening` | `sealed_until_after_registration` when every opening is shown to have come later, `opened_before_registration` when one is shown to have come first, `missing` without any opening, and null when it is not known |
| `anchor_tier` | The weakest tier among the openings; `author_clock` as soon as one of them has no shown order |
| `chronology_order` | `resolved` when the order is shown for every opening, else `unresolved` |
| `openings` | Every opening with its own side and tier, or with the ground that kept its order from being shown and the digest to which the ground belongs |

An outcome that was opened for another forecast is open for this one too. So the answer counts every opening that shares an outcome with an opening of this forecast.

While the order is unresolved, the ceiling of a claim is the same whatever a submission says about the opening. A piece of evidence that is taken away never makes a claim stronger.

## The grounds

| Ground | What is missing or wrong |
| --- | --- |
| `no_event` | The store has no reference to an event beside the record. |
| `event_absent` | The bytes of the event are not archived. |
| `event_refused` | The event has another form or another edition. |
| `event_disagrees` | The event names another record or says something else about it. |
| `evidence_absent` | The document that an anchor names is not archived. |
| `evidence_refused` | The document is none of the four. |
| `evidence_of_another_event` | The document speaks of another event. |
| `evidence_not_comparable` | The two events have evidence of different kinds, or a head stands where the place of an event is needed. |
| `another_boot` | The two readings belong to two starts of a computer. |
| `another_journal` | The two numbers belong to two journals. |
| `journal_began_anew` | The two numbers belong to two starts of one journal. |
| `same_moment` | The two readings or numbers are equal. |
| `another_head` | The opening names something else than the head that covers the registration. |
| `proof_fails` | The inclusion does not lead to the root of its head. |
| `head_not_trusted` | The reader did not name the head. |

## What the answer does not say

- That a head was published before the opening is the word of the reader who trusts it.
- That the record of an opening was written when the outcomes were opened is the word of their custodian. How far the custodian stands from the author is weighed by the ceiling, not here.
- Signatures of a log are not checked, and two heads of one log are not compared with each other.
- An opening that nobody recorded is missing without a trace.

## The report

The command prints one line of JSON, as for the [questions](questions.md#the-report). Three codes are its own:

| Code | Exit code | Meaning |
| --- | --- | --- |
| `other_node_kind` | 2 | The digest belongs to a record that is no forecast. |
| `missing_field`, `invalid_value` and the other refusals of a document | 2 | The file `TRUST` has another form. |
| `not_regular_file`, `not_single_link`, `file_too_large` | 2 | The file `TRUST` is a link, a pipe or a folder, has a second name, or is longer than 16 MiB. |
| `trust_unavailable` | 3 | The file `TRUST` cannot be read. |

::: probantia_registry.chronology

::: probantia_registry.evidence
