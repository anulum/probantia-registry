<!--
SPDX-License-Identifier: AGPL-3.0-or-later
Commercial license available
© Concepts 1996–2026 Miroslav Šotek. All rights reserved.
© Code 2020–2026 Miroslav Šotek. All rights reserved.
ORCID: 0009-0009-3560-0851
Contact: www.anulum.li | protoscience@anulum.li
PROBANTIA-REGISTRY — chronology tutorial
-->

# Show that a forecast came first

This page takes a few minutes. It keeps a forecast and the opening of its outcomes in a store, places the registration in a log, and asks what a submission may say about the order. The checks of the repository run every example on this page and compare its output.

Read [Keep a store of records](keep-a-store.md) first. It explains the installation, the store and its files.

## Register a forecast

Everything here is invented. The forecast stands under the frame of a protocol.

```pycon
>>> import hashlib, json, tempfile
>>> from pathlib import Path
>>> from probantia_admission.payload import Anchor, Forecast, OpeningRecord
>>> from probantia_admission.payload import ProtocolFrame, ReplayCapsule
>>> from probantia_admission.record import ArtifactIdentity, Node
>>> from probantia_registry.event_reference import EventReference
>>> from probantia_registry.store import Store
>>> def digest(data):
...     return hashlib.sha256(data).hexdigest()
>>> author = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> folder = tempfile.TemporaryDirectory()
>>> root = Path(folder.name)
>>> store = Store(root)
>>> def keep(payload):
...     return store.write_record(Node(author, payload)).sha256
>>> def archive(data):
...     return store.write_original(data, digest(data)).sha256
>>> capsule = ReplayCapsule("wheelhouse", "3" * 64, 315532800, "1.0.0")
>>> frame = keep(ProtocolFrame("0.1", "1" * 64, "2" * 64, (), capsule))
>>> forecast = keep(Forecast(frame, 12, "4" * 64, "role-a1"))

```

The registration is announced by an event. The event names the forecast and repeats what decides about it.

```pycon
>>> event = json.dumps(
...     {
...         "actor_role": "author",
...         "experiment_id": "example-1",
...         "forecast_count": 12,
...         "frame_sha256": frame,
...         "kind": "forecast_registered",
...         "node_kind": "forecast",
...         "node_sha256": forecast,
...         "schema": "example.event.v1",
...     },
...     separators=(",", ":"),
... ).encode()

```

## Place it in a log

The operator of a log adds the event as an entry and publishes the head: how many entries there are, and the root of the tree over them. Here the log has two entries, so the proof is one digest long.

```pycon
>>> from probantia_registry.evidence import LogHead, LogInclusion, evidence_bytes
>>> older = hashlib.sha256(b"\x00" + b"an older entry").digest()
>>> ours = hashlib.sha256(b"\x00" + event).digest()
>>> published = LogHead(2, hashlib.sha256(b"\x01" + older + ours).hexdigest())
>>> proof = LogInclusion(digest(event), 1, 2, published.root_sha256, (older.hex(),))

```

The event and the proof are archived, and the reference beside the forecast names both.

```pycon
>>> anchor = Anchor("external_independent", archive(evidence_bytes(proof)))
>>> announced = EventReference(forecast, "forecast_registered", archive(event), anchor)
>>> store.write_event_reference(announced).state
'stored'

```

## Open the outcomes

Later the custodian opens the outcomes. The record of the opening names the published head, so it cannot be older than the head, and the head covers the forecast.

```pycon
>>> named = Anchor("external_independent", archive(evidence_bytes(published)))
>>> opening = keep(OpeningRecord(forecast, ("5" * 64,), "role-c1", named))

```

## Ask for the order

The reader brings the heads that they got from the place where the log publishes them.

```pycon
>>> from probantia_registry.chronology import Trust, TrustedHead, chronology
>>> from probantia_registry.records import read_records
>>> trust = Trust("example.event.v1", (TrustedHead(published, "external_independent"),))
>>> found = chronology(read_records(root), forecast, trust)
>>> found.opening, found.anchor_tier, found.chronology_order
('sealed_until_after_registration', 'external_independent', 'resolved')

```

## See what is not believed

A reader who never saw the head published learns nothing from the store, although every record claims the highest tier.

```pycon
>>> found = chronology(read_records(root), forecast, Trust("example.event.v1", ()))
>>> found.opening, found.anchor_tier, found.chronology_order
(None, 'author_clock', 'unresolved')
>>> found.openings[0].ground
'head_not_trusted'

```

Somebody opens one of the outcomes a second time and names no head that covers the forecast. One such opening leaves the whole order open.

```pycon
>>> nothing = Anchor("external_independent", "6" * 64)
>>> second = keep(OpeningRecord(forecast, ("5" * 64, "7" * 64), "role-c1", nothing))
>>> found = chronology(read_records(root), forecast, trust)
>>> found.opening, found.chronology_order
(None, 'unresolved')
>>> {one.opening_sha256 == second: one.ground for one in found.openings} == {
...     True: "evidence_absent",
...     False: None,
... }
True

```

The command says the same as one line of JSON. It refuses a file of the reader that has another form:

```pycon
>>> from probantia_registry.command import main
>>> brought = root.with_name(f"{root.name}-trust.json")
>>> brought.write_text("{}")
2
>>> main(["query", "chronology", str(root), forecast, str(brought)])
{"code": "missing_field", "status": "refused"}
2
>>> brought.unlink()
>>> folder.cleanup()

```

The [chronology reference](../api/chronology.md) lists what shows an order, every ground, and what the answer does not say.
