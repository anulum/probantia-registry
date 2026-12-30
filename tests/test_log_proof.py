# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of inclusion proofs
"""Follow every proof of every small log to its root, and none that was changed."""

from __future__ import annotations

import hashlib

import pytest

from kept_log import path, root
from probantia_registry._log_proof import implied_root

ENTRIES = [f"entry {number}".encode() for number in range(64)]


@pytest.mark.parametrize("size", range(1, 65))
def test_every_entry_of_every_small_log_leads_to_the_root(size: int) -> None:
    """Agree with the tree that is built the other way round."""
    entries = ENTRIES[:size]
    expected = root(entries)
    for index, entry in enumerate(entries):
        assert implied_root(entry, index, size, path(entries, index)) == expected


def test_one_and_two_entries_are_hashed_as_the_standard_says() -> None:
    """State the first two trees without any helper."""
    first, second = (hashlib.sha256(b"\x00" + entry).digest() for entry in (b"a", b"b"))
    assert implied_root(b"a", 0, 1, []) == first
    both = hashlib.sha256(b"\x01" + first + second).digest()
    assert implied_root(b"a", 0, 2, [second]) == both
    assert implied_root(b"b", 1, 2, [first]) == both


@pytest.mark.parametrize("size", [1, 2, 3, 5, 7, 8, 13])
def test_a_path_of_another_length_leads_nowhere(size: int) -> None:
    """Refuse a path that lacks its last digest, and one with a digest more."""
    entries = ENTRIES[:size]
    for index, entry in enumerate(entries):
        right = path(entries, index)
        assert implied_root(entry, index, size, [*right, bytes(32)]) is None
        if right:
            assert implied_root(entry, index, size, right[:-1]) is None


@pytest.mark.parametrize("size", [2, 3, 6, 7, 11])
def test_one_changed_thing_leads_to_another_root(size: int) -> None:
    """Miss the root with another entry, another place, or one other bit in the path."""
    entries = ENTRIES[:size]
    expected = root(entries)
    for index, entry in enumerate(entries):
        right = path(entries, index)
        assert implied_root(b"other", index, size, right) != expected
        for other in set(range(size)) - {index}:
            assert implied_root(entry, other, size, right) != expected
        for step, beside in enumerate(right):
            wrong = bytes([beside[0] ^ 1]) + beside[1:]
            changed = [*right[:step], wrong, *right[step + 1 :]]
            assert implied_root(entry, index, size, changed) != expected


def test_an_inner_node_is_no_entry() -> None:
    """Give the two digests under an inner node as an entry, and miss the root of the short tree."""
    entries = ENTRIES[:4]
    left, right = (hashlib.sha256(b"\x00" + entry).digest() for entry in entries[:2])
    assert implied_root(left + right, 0, 2, [root(entries[2:])]) != root(entries)
