<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — question tutorial
-->

# Ask a store what became of a hypothesis

This page takes a few minutes. It keeps the records of a small experiment with a refuted and a failed attempt, asks what became of the hypothesis, and shows why a store with a fault does not answer. The checks of the repository run every example on this page and compare its output.

Read [Keep a store of records](keep-a-store.md) first. It explains the installation, the store and its files.

## Keep the records of an experiment

Everything here is invented. The first records are a hypothesis, the frame that tests it, and a request to a domain under that frame.

```pycon
>>> import tempfile
>>> from pathlib import Path
>>> from probantia_admission.payload import Hypothesis, ProtocolFrame, ReplayCapsule, Request
>>> from probantia_admission.record import ArtifactIdentity, Edge, Node
>>> from probantia_registry.store import Store
>>> author = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> folder = tempfile.TemporaryDirectory()
>>> root = Path(folder.name)
>>> store = Store(root)
>>> def keep(payload):
...     return store.write_record(Node(author, payload)).sha256
>>> def join(kind, source, target):
...     return store.write_record(Edge(author, kind, source, target, None)).sha256
>>> hypothesis = keep(Hypothesis("The third mode is damped.", "One model.", "A review."))
>>> capsule = ReplayCapsule("wheelhouse", "3" * 64, 315532800, "1.0.0")
>>> frame = keep(ProtocolFrame("0.1", "1" * 64, "2" * 64, (), capsule))
>>> framed = join("frames", hypothesis, frame)
>>> request = keep(Request(frame, "Is the third mode damped?", "sweep", "a damping ratio"))

```

The domain tried twice. One attempt was stopped. The other one ended, and the domain wrote a verdict against the hypothesis. The domain keeps its own records; the store holds references to them.

```pycon
>>> from probantia_admission.payload import AttemptRef, DomainRecord, VerdictRef
>>> def of_the_domain(digit):
...     return DomainRecord("alpha-domain", "alpha.run.v1", digit * 64, digit * 64)
>>> stopped = keep(AttemptRef(of_the_domain("4"), "sweep-1", "stopped", (), "6" * 64, None))
>>> ended = keep(AttemptRef(of_the_domain("5"), "sweep-2", "completed", (), "6" * 64, None))
>>> joined = [join("attempts", attempt, request) for attempt in (stopped, ended)]
>>> said = VerdictRef(of_the_domain("7"), "/verdict", "REFUTED", "One day.", "the review board")
>>> verdict = keep(said)
>>> judged = join("judges", verdict, ended)

```

## Ask about the hypothesis

A question reads the whole store first. The answer has the versions of the hypothesis, everything under its frames, and the counts.

```pycon
>>> from probantia_registry.questions import Questions
>>> from probantia_registry.records import read_records
>>> answer = Questions(read_records(root)).hypothesis(hypothesis)
>>> [(one.statement, one.state) for one in answer.lineage.hypotheses]
[('The third mode is damped.', 'tested')]
>>> attempts = answer.lineage.frames[0].requests[0].attempts
>>> sorted((one.attempt_id, one.terminal_state, len(one.verdicts)) for one in attempts)
[('sweep-1', 'stopped', 0), ('sweep-2', 'completed', 1)]

```

`tested` says that an attempt has a verdict, not what the verdict says. The word of the domain stands with the attempt:

```pycon
>>> [verdict.verdict for one in attempts for verdict in one.verdicts]
['REFUTED']
>>> counts = answer.lineage.counts
>>> counts.attempts, counts.with_verdict, counts.without_verdict, counts.never_submitted
(2, 1, 1, 2)

```

## See what rests on a file

The wheels behind the frame turn out to be the wrong ones. Which records rest on them? The question takes the digest of the file and begins at each record that states it, here the frame.

```pycon
>>> support = Questions(read_records(root)).support("3" * 64)
>>> [one.kind for one in support.records], [one.kind for one in support.rests_on]
(['protocol_frame'], ['hypothesis'])
>>> sorted(one.kind for one in support.supports)
['attempt_ref', 'attempt_ref', 'request', 'verdict_ref']

```

Both attempts and the verdict stand on that frame. What follows from it is for the domain to say.

## See what nothing connects

Somebody keeps a third attempt and forgets to say which request it followed. No rule is broken, so the store is sound. The answer cannot know where the attempt belongs, and it says so.

```pycon
>>> third = keep(AttemptRef(of_the_domain("8"), "sweep-3", "completed", (), "6" * 64, None))
>>> answer = Questions(read_records(root)).hypothesis(hypothesis)
>>> answer.lineage.counts.attempts, answer.unjoined.attempts == (third,)
(2, True)

```

## See a store that does not answer

Without the stopped attempt the counts would look better. The edge still names it, so the store has a fault and gives no answer.

```pycon
>>> for name in (f"{stopped}.json", f"{stopped}.json.sha256"):
...     (root / "attempt_ref" / name).unlink()
>>> read_records(root)
Traceback (most recent call last):
...
probantia_registry.records.UnsoundStoreError: the store is not sound: 1 finding, 0 changes in its history

```

The command says the same as one line of JSON and exits 2:

```pycon
>>> from probantia_registry.command import main
>>> main(["query", "hypothesis", str(root), hypothesis])
{"changes": 0, "findings": 1, "status": "findings"}
2
>>> folder.cleanup()

```

Had the edge gone too, the folder alone could not show it. In a git repository the question can be asked with a commit, such as `HEAD`. The whole history is then checked first, and every deletion stops the answer. The [question reference](../api/questions.md) says what each word and each count means. [Show that a forecast came first](show-the-order.md) goes on with the order of a registration and an opening.
