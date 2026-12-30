# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — a log of the tests
"""Keep a log as its operator does, and make the inclusion proofs that the package follows.

The tree is built downwards by the recursion of RFC 6962, section 2.1, taken over from
SCPN-STUDIO-PLATFORM. The package goes upwards by the calculation of RFC 9162, so the two share no
step.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from probantia_registry.evidence import LogHead, LogInclusion


def _split(size: int) -> int:
    """Return the largest power of two below the size."""
    return 1 << ((size - 1).bit_length() - 1)


def root(entries: Sequence[bytes]) -> bytes:
    """Return the root of the tree over at least one entry."""
    if len(entries) == 1:
        return hashlib.sha256(b"\x00" + entries[0]).digest()
    split = _split(len(entries))
    return hashlib.sha256(b"\x01" + root(entries[:split]) + root(entries[split:])).digest()


def path(entries: Sequence[bytes], index: int) -> list[bytes]:
    """Return what lies beside the way from an entry to the root, the lowest first."""
    if len(entries) == 1:
        return []
    split = _split(len(entries))
    if index < split:
        return [*path(entries[:split], index), root(entries[split:])]
    return [*path(entries[split:], index - split), root(entries[:split])]


def head(entries: Sequence[bytes]) -> LogHead:
    """Return the head over the entries."""
    return LogHead(len(entries), root(entries).hex())


def inclusion(entries: Sequence[bytes], index: int) -> LogInclusion:
    """Return the proof for one of the entries."""
    return LogInclusion(
        hashlib.sha256(entries[index]).hexdigest(),
        index,
        len(entries),
        root(entries).hex(),
        tuple(one.hex() for one in path(entries, index)),
    )
