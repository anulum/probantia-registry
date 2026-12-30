# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — announcements of a registration and an opening
"""Read the two kinds of event that place a forecast and an opening of outcomes in time.

An event announces one node and repeats what decides about it. Its edition is what the reader of
the store accepts, so an event of another edition is refused and not guessed at.
"""

from __future__ import annotations

from dataclasses import dataclass

from probantia_admission.payload import RecordError

from probantia_registry._closed_form import digest, members, one_of, read_one_form, whole
from probantia_registry._strict_json import JsonValue

MAX_EVENT_BYTES = 4096
_COMMON = ("actor_role", "experiment_id", "kind", "node_kind", "node_sha256", "schema")


@dataclass(frozen=True, slots=True)
class Registration:
    """A forecast was registered: which node, under which frame, with how many forecasts."""

    node_sha256: str
    frame_sha256: str
    forecast_count: int


@dataclass(frozen=True, slots=True)
class Opening:
    """Outcomes were opened: which node says so, and which event had registered the forecast."""

    node_sha256: str
    forecast_event_sha256: str


def _announcement(
    value: JsonValue, words: tuple[str, str, str], edition: str, own: tuple[str, ...]
) -> tuple[str, list[JsonValue]]:
    """Return the announced node and the members that only this kind of event has.

    ``words`` are the kind of the event, the kind of the node and the role of the actor.
    """
    actor, experiment, kind, node_kind, node, schema, *rest = members(
        value, (*_COMMON, *own), "event"
    )
    one_of(schema, (edition,), "event.schema")
    for given, word, name in zip(
        (kind, node_kind, actor), words, ("kind", "node_kind", "actor_role"), strict=True
    ):
        one_of(given, (word,), f"event.{name}")
    if not isinstance(experiment, str):
        raise RecordError("wrong_type", "event.experiment_id is no text")
    return digest(node, "event.node_sha256"), rest


def read_registration(data: bytes, edition: str) -> Registration:
    """Return the event that announced a forecast; everything else raises ``RecordError``."""

    def read(value: JsonValue) -> Registration:
        words = ("forecast_registered", "forecast", "author")
        node, (count, frame) = _announcement(
            value, words, edition, ("forecast_count", "frame_sha256")
        )
        return Registration(
            node, digest(frame, "event.frame_sha256"), whole(count, 1, "event.forecast_count")
        )

    return read_one_form(data, MAX_EVENT_BYTES, read, "an event")


def read_opening(data: bytes, edition: str) -> Opening:
    """Return the event that announced an opening; everything else raises ``RecordError``."""

    def read(value: JsonValue) -> Opening:
        words = ("first_opening_recorded", "opening_record", "custodian")
        node, (event,) = _announcement(value, words, edition, ("forecast_event_sha256",))
        return Opening(node, digest(event, "event.forecast_event_sha256"))

    return read_one_form(data, MAX_EVENT_BYTES, read, "an event")
