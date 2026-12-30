# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — a registration and an opening of the tests
"""State a forecast, an opening of its outcomes, their events, and the evidence for their order.

The events and the evidence are written by the standard library alone, so a test never asks the
package for the bytes that the package then reads.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from probantia_admission.payload import (
    Anchor,
    AnchorTier,
    Forecast,
    OpeningRecord,
    ProtocolFrame,
    ReplayCapsule,
)

from kept_log import head, inclusion
from probantia_registry.chronology import HeadTier, Trust, TrustedHead
from probantia_registry.event_reference import EventKind, EventReference
from probantia_registry.evidence import ClockReading, Evidence, JournalPosition, LogHead
from probantia_registry.records import Records, read_records
from study_records import Study, digest

EDITION = "example.event.v1"
BOOT, JOURNAL, START = digest("boot"), digest("journal"), digest("start")
OUTCOMES = (digest("first outcome"), digest("second outcome"))
NOBODY = Trust(EDITION, ())


def encode(value: object) -> bytes:
    """Return the canonical bytes of a document of ASCII texts and whole numbers."""
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def document(evidence: Evidence) -> bytes:
    """Return the bytes of a piece of evidence."""
    return encode({"kind": evidence.kind, **asdict(evidence)})


def plan(made: Study, name: str = "forecast", count: int = 12) -> str:
    """Add a set of forecasts under a frame of its own and return its identity."""
    capsule = ReplayCapsule("wheelhouse", digest("wheels"), 315532800, "1.0.0")
    frame = ProtocolFrame(f"{name} frame", digest(name), digest("choices"), (), capsule)
    under = made.add(f"{name} frame", frame)
    return made.add(name, Forecast(under, count, digest(f"{name} set"), "role-au1"))


def opened(
    made: Study,
    name: str = "opening",
    of: str = "forecast",
    outcomes: tuple[str, ...] = OUTCOMES,
    anchor: Anchor | None = None,
) -> str:
    """Add an opening of outcomes for a forecast and return its identity."""
    named = Anchor("author_clock", digest("nothing")) if anchor is None else anchor
    return made.add(name, OpeningRecord(made.sha(of), outcomes, "role-cu1", named))


def registration(made: Study, name: str = "forecast", /, **changes: object) -> bytes:
    """Return the event that announces a forecast, with some members changed."""
    forecast = made.nodes[name].payload
    assert isinstance(forecast, Forecast)
    return encode(
        {
            "schema": EDITION,
            "kind": "forecast_registered",
            "experiment_id": "example-1",
            "node_kind": "forecast",
            "node_sha256": made.sha(name),
            "actor_role": "author",
            "frame_sha256": forecast.frame_sha256,
            "forecast_count": forecast.forecast_count,
            **changes,
        }
    )


def opening(made: Study, registered: bytes, name: str = "opening", /, **changes: object) -> bytes:
    """Return the event that announces an opening, with some members changed."""
    return encode(
        {
            "schema": EDITION,
            "kind": "first_opening_recorded",
            "experiment_id": "example-1",
            "node_kind": "opening_record",
            "node_sha256": made.sha(name),
            "actor_role": "custodian",
            "forecast_event_sha256": digest(registered),
            **changes,
        }
    )


def announce(
    made: Study, name: str, event: bytes, evidence: bytes, tier: AnchorTier = "author_clock"
) -> None:
    """Archive an event and its evidence, and refer to the event beside the node."""
    kinds: dict[str, EventKind] = {
        "forecast": "forecast_registered",
        "opening_record": "first_opening_recorded",
    }
    kind = kinds[made.nodes[name].payload.kind]
    made.originals += [event, evidence]
    anchor = Anchor(tier, digest(evidence))
    made.events.append(EventReference(made.sha(name), kind, digest(event), anchor))


def reading(event: bytes, microseconds: int, boot: str = BOOT) -> bytes:
    """Return what the steady clock showed at an event."""
    return document(ClockReading(digest(event), boot, microseconds))


def position(event: bytes, sequence: int, journal: str = JOURNAL, start: str = START) -> bytes:
    """Return the number that a journal gave to an event."""
    return document(JournalPosition(digest(event), journal, start, sequence))


def told_twice(first: int, second: int, *, by_clock: bool = False) -> Study:
    """Return a forecast and an opening with two numbers of one journal, or of one clock."""
    made = Study()
    plan(made)
    opened(made)
    registered = registration(made)
    at_opening = opening(made, registered)
    place = reading if by_clock else position
    announce(made, "forecast", registered, place(registered, first))
    announce(made, "opening", at_opening, place(at_opening, second))
    return made


def in_a_log(
    before: int = 2, after: int = 3, named: LogHead | None = None
) -> tuple[Study, LogHead, bytes]:
    """Return a forecast in a log whose head the opening names, the head, and the proof.

    ``named`` is another head for the opening to name.
    """
    made = Study()
    plan(made)
    registered = registration(made)
    entries = [f"entry {number}".encode() for number in range(before + after)]
    entries.insert(before, registered)
    covering, proof = head(entries), document(inclusion(entries, before))
    announce(made, "forecast", registered, proof, "external_independent")
    said = document(covering if named is None else named)
    made.originals.append(said)
    opened(made, anchor=Anchor("external_independent", digest(said)))
    return made, covering, proof


def trusting(*heads: LogHead, external: bool = True) -> Trust:
    """Return the trust of a reader who got the heads from where they were published."""
    tier: HeadTier = "external_independent" if external else "isolated_internal_anchor"
    return Trust(EDITION, tuple(TrustedHead(one, tier) for one in heads))


def read(made: Study, folder: Path) -> Records:
    """Lay the records in a folder with plain file operations and read them as a sound store."""
    folder.mkdir(exist_ok=True)
    made.lay(folder)
    return read_records(folder)
