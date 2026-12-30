# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — the order of a registration and an opening
"""Derive from a store whether a forecast was registered before its outcomes were opened.

A submission states an anchor tier and whether the order is resolved. Here both follow from
evidence: from two readings of one clock, from two numbers of one journal, or from the head of a
log that covers the registration and that the opening names. The opening could not name a head that
did not exist yet, so the registration came first.

Which heads were published, and where, no store can show. The reader names the heads that they got
from the place of publication, and only these count. An order that cannot be shown stays
unresolved, whatever the records say about themselves.

Examples
--------
>>> from probantia_admission.payload import Forecast, Hypothesis
>>> from probantia_admission.record import ArtifactIdentity, Node, record_sha256
>>> identity = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
>>> node = Node(identity, Forecast("a" * 64, 12, "b" * 64, "role-a1"))
>>> records = Records({record_sha256(node): node}, {})
>>> found = chronology(records, record_sha256(node), Trust("example.event.v1", ()))
>>> found.opening, found.anchor_tier, found.chronology_order
('missing', 'author_clock', 'unresolved')
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from probantia_admission.ceiling import ChronologyOrder, Opening
from probantia_admission.payload import (
    ANCHOR_TIERS,
    AnchorTier,
    Forecast,
    OpeningRecord,
    RecordError,
)

from probantia_registry import _events
from probantia_registry._closed_form import digest, listed, members, one_of, read_strictly, whole
from probantia_registry._log_proof import implied_root
from probantia_registry._strict_json import JsonValue
from probantia_registry.event_reference import EventReference
from probantia_registry.evidence import (
    ClockReading,
    Evidence,
    JournalPosition,
    LogHead,
    LogInclusion,
    parse_evidence,
)
from probantia_registry.questions import QuestionError
from probantia_registry.records import Records

__all__ = [
    "Chronology",
    "OpeningOrder",
    "Trust",
    "TrustedHead",
    "chronology",
    "parse_trust",
]

type HeadTier = Literal["isolated_internal_anchor", "external_independent"]
type Ground = Literal[
    "no_event",
    "event_absent",
    "event_refused",
    "event_disagrees",
    "evidence_absent",
    "evidence_refused",
    "evidence_of_another_event",
    "evidence_not_comparable",
    "another_boot",
    "another_journal",
    "journal_began_anew",
    "same_moment",
    "another_head",
    "proof_fails",
    "head_not_trusted",
]

_HEAD_TIERS: tuple[HeadTier, ...] = ("isolated_internal_anchor", "external_independent")
_MAX_TRUST_BYTES = 1_048_576


@dataclass(frozen=True, slots=True)
class TrustedHead:
    """A head of a log that the reader got from the place where it was published.

    Attributes
    ----------
    head : LogHead
        The size and the root.
    tier : HeadTier
        ``external_independent`` when the head was published outside the organisation, and
        ``isolated_internal_anchor`` when it was put where the author cannot write.
    """

    head: LogHead
    tier: HeadTier


@dataclass(frozen=True, slots=True)
class Trust:
    """What the reader of a store accepts from outside of it.

    Attributes
    ----------
    event_edition : str
        The value of ``schema`` in the events that are accepted.
    heads : tuple[TrustedHead, ...]
        The published heads.
    """

    event_edition: str
    heads: tuple[TrustedHead, ...]


@dataclass(frozen=True, slots=True)
class OpeningOrder:
    """What is known about the registration of the forecast and one opening of its outcomes.

    Attributes
    ----------
    opening_sha256 : str
        The record of the opening.
    opening : Opening | None
        On which side of the registration it lies, or ``None`` when that is not shown.
    anchor_tier : AnchorTier
        The tier of the evidence that shows it; ``author_clock`` when nothing does.
    ground : Ground | None
        Why the order is not shown.
    about : str | None
        The digest of the record, event or evidence to which the ground belongs.
    """

    opening_sha256: str
    opening: Opening | None
    anchor_tier: AnchorTier
    ground: Ground | None
    about: str | None


@dataclass(frozen=True, slots=True)
class Chronology:
    """What a submission about a forecast may say about its registration and its opening.

    Attributes
    ----------
    forecast_sha256 : str
        The record of the forecast.
    opening : Opening | None
        ``missing`` without any opening, ``opened_before_registration`` when one is shown to have
        come first, ``sealed_until_after_registration`` when all came later, and ``None`` when
        that is not known.
    anchor_tier : AnchorTier
        The weakest tier among the openings.
    chronology_order : ChronologyOrder
        ``resolved`` only when the order is shown for every opening.
    openings : tuple[OpeningOrder, ...]
        Every opening of the forecast, and every opening of the same outcomes for another
        forecast, in the order of their digests.
    """

    forecast_sha256: str
    opening: Opening | None
    anchor_tier: AnchorTier
    chronology_order: ChronologyOrder
    openings: tuple[OpeningOrder, ...]


class _NotShownError(Exception):
    """The order cannot be shown, for one ground about one digest."""

    def __init__(self, ground: Ground, about: str) -> None:
        super().__init__(ground, about)
        self.ground: Ground = ground
        self.about = about


def _trusted_head(value: JsonValue) -> TrustedHead:
    root, tier, size = members(value, ("root_sha256", "tier", "tree_size"), "trust.heads")
    head = LogHead(whole(size, 1, "trust.heads.tree_size"), digest(root, "trust.heads.root_sha256"))
    return TrustedHead(head, one_of(tier, _HEAD_TIERS, "trust.heads.tier"))


def parse_trust(data: bytes) -> Trust:
    """Read what the reader of a store accepts from outside of it.

    Parameters
    ----------
    data : bytes
        A JSON object with the member ``event_edition``, a text, and the member ``heads``, an
        array of objects with ``root_sha256``, ``tree_size`` and ``tier``.

    Returns
    -------
    Trust
        The edition and the heads.

    Raises
    ------
    RecordError
        ``wrong_type`` for an edition that is no text, and ``duplicate_member`` for a head that
        stands there twice. The other refusals are those of
        :func:`~probantia_registry.evidence.parse_evidence`; the order of the members and the
        space between them do not matter.
    """
    edition, heads = members(
        read_strictly(data, _MAX_TRUST_BYTES), ("event_edition", "heads"), "trust"
    )
    if not isinstance(edition, str):
        raise RecordError("wrong_type", "trust.event_edition is no text")
    trusted = tuple(_trusted_head(one) for one in listed(heads, "trust.heads"))
    if len({one.head for one in trusted}) < len(trusted):
        raise RecordError("duplicate_member", "trust.heads names a head twice")
    return Trust(edition, trusted)


def _in_order(first: int, second: int, about: str) -> Opening:
    if first < second:
        return "sealed_until_after_registration"
    if second < first:
        return "opened_before_registration"
    raise _NotShownError("same_moment", about)


class _Shown:
    """What the store and the trust of its reader show about announced nodes."""

    def __init__(self, records: Records, trust: Trust) -> None:
        self._records = records
        self._edition = trust.event_edition
        self._tiers: dict[LogHead, AnchorTier] = {one.head: one.tier for one in trust.heads}
        self._events = {one.node_sha256: one for one in records.events.values()}

    def _archived(self, sha256: str, ground: Ground) -> bytes:
        data = self._records.originals.get(sha256)
        if data is None:
            raise _NotShownError(ground, sha256)
        return data

    def _reference(self, node: str) -> EventReference:
        if node not in self._events:
            raise _NotShownError("no_event", node)
        return self._events[node]

    def _announced[Event](
        self, reference: EventReference, read: Callable[[bytes, str], Event], expected: Event
    ) -> None:
        """Ask that the event says exactly what the record says that it announces."""
        about = reference.event_sha256
        try:
            event = read(self._archived(about, "event_absent"), self._edition)
        except RecordError:
            raise _NotShownError("event_refused", about) from None
        if event != expected:
            raise _NotShownError("event_disagrees", about)

    def _evidence(self, sha256: str) -> Evidence:
        try:
            return parse_evidence(self._archived(sha256, "evidence_absent"))
        except RecordError:
            raise _NotShownError("evidence_refused", sha256) from None

    def _place(self, reference: EventReference) -> ClockReading | JournalPosition | LogInclusion:
        """Return the evidence of an event; a head alone places no event."""
        about = reference.anchor.reference_sha256
        evidence = self._evidence(about)
        if isinstance(evidence, LogHead):
            raise _NotShownError("evidence_not_comparable", about)
        if evidence.event_sha256 != reference.event_sha256:
            raise _NotShownError("evidence_of_another_event", about)
        return evidence

    def _registered(self, sha256: str, forecast: Forecast) -> EventReference:
        reference = self._reference(sha256)
        said = _events.Registration(sha256, forecast.frame_sha256, forecast.forecast_count)
        self._announced(reference, _events.read_registration, said)
        return reference

    def _covered(self, included: LogInclusion, evidence: str, named: str) -> AnchorTier:
        """Return the tier of the head that the opening names and that covers the registration."""
        head = LogHead(included.tree_size, included.root_sha256)
        if self._evidence(named) != head:
            raise _NotShownError("another_head", named)
        path = [bytes.fromhex(one) for one in included.path]
        entry = self._archived(included.event_sha256, "event_absent")
        root = implied_root(entry, included.index, included.tree_size, path)
        if root != bytes.fromhex(included.root_sha256):
            raise _NotShownError("proof_fails", evidence)
        tier = self._tiers.get(head)
        if tier is None:
            raise _NotShownError("head_not_trusted", named)
        return tier

    def _opened(self, sha256: str, opening: OpeningRecord) -> EventReference:
        reference = self._reference(sha256)
        registration = self._reference(opening.forecast_sha256).event_sha256
        said = _events.Opening(sha256, registration)
        self._announced(reference, _events.read_opening, said)
        return reference

    def _compared(
        self, registered: EventReference, sha256: str, opening: OpeningRecord
    ) -> tuple[Opening, AnchorTier]:
        first = self._place(registered)
        if isinstance(first, LogInclusion):
            named = opening.anchor.reference_sha256
            tier = self._covered(first, registered.anchor.reference_sha256, named)
            return "sealed_until_after_registration", tier
        opened = self._opened(sha256, opening)
        about = opened.anchor.reference_sha256
        match first, self._place(opened):
            case ClockReading() as one, ClockReading() as other:
                if one.boot_sha256 != other.boot_sha256:
                    raise _NotShownError("another_boot", about)
                return _in_order(one.microseconds, other.microseconds, about), "author_clock"
            case JournalPosition() as one, JournalPosition() as other:
                if one.journal_sha256 != other.journal_sha256:
                    raise _NotShownError("another_journal", about)
                if one.start_sha256 != other.start_sha256:
                    raise _NotShownError("journal_began_anew", about)
                return _in_order(one.sequence, other.sequence, about), "same_host_hub_sequence"
            case _:
                raise _NotShownError("evidence_not_comparable", about)

    def order(
        self, forecast_sha256: str, forecast: Forecast, sha256: str, opening: OpeningRecord
    ) -> OpeningOrder:
        """Return what is shown about one opening and the registration of the forecast."""
        try:
            registered = self._registered(forecast_sha256, forecast)
            side, tier = self._compared(registered, sha256, opening)
        except _NotShownError as error:
            return OpeningOrder(sha256, None, "author_clock", error.ground, error.about)
        return OpeningOrder(sha256, side, tier, None, None)


def _together(openings: tuple[OpeningOrder, ...]) -> tuple[Opening | None, ChronologyOrder]:
    """Return what holds for all openings: the worst that is shown, then what is not known."""
    if not openings:
        return "missing", "unresolved"
    sides = {one.opening for one in openings}
    order: ChronologyOrder = "unresolved" if None in sides else "resolved"
    if "opened_before_registration" in sides:
        return "opened_before_registration", order
    return (None if None in sides else "sealed_until_after_registration"), order


def chronology(records: Records, forecast_sha256: str, trust: Trust) -> Chronology:
    """Derive the order of a registration and of every opening that could have informed it.

    An outcome that was opened for another forecast is open for this one too. So the openings of
    other forecasts count when they share an outcome with an opening of this one.

    Parameters
    ----------
    records : Records
        The records of a sound store, from :func:`probantia_registry.records.read_records`.
    forecast_sha256 : str
        The digest of the forecast.
    trust : Trust
        What the reader accepts from outside of the store.

    Returns
    -------
    Chronology
        The opening, the tier and the order that a submission may state, and every opening with
        the ground that kept its order from being shown.

    Raises
    ------
    QuestionError
        ``unknown_record`` when the store has no such node and ``other_node_kind`` when it is no
        forecast.

    Notes
    -----
    That a head was published before the opening is the word of the reader who trusts it. That an
    opening record was written when the outcomes were opened is the word of their custodian.
    """
    node = records.nodes.get(forecast_sha256)
    if node is None:
        raise QuestionError("unknown_record")
    forecast = node.payload
    if not isinstance(forecast, Forecast):
        raise QuestionError("other_node_kind")
    all_openings = [
        (sha256, one.payload)
        for sha256, one in sorted(records.nodes.items())
        if isinstance(one.payload, OpeningRecord)
    ]
    opened = {
        outcome
        for _, opening in all_openings
        if opening.forecast_sha256 == forecast_sha256
        for outcome in opening.outcome_sha256s
    }
    shown = _Shown(records, trust)
    openings = tuple(
        shown.order(forecast_sha256, forecast, sha256, opening)
        for sha256, opening in all_openings
        if opened & set(opening.outcome_sha256s)
    )
    side, order = _together(openings)
    tiers = {one.anchor_tier for one in openings} or {ANCHOR_TIERS[0]}
    tier: AnchorTier = next(one for one in ANCHOR_TIERS if one in tiers)
    return Chronology(forecast_sha256, side, tier, order, openings)
