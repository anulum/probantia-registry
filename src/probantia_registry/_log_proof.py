# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — inclusion proofs of a log
"""Follow an inclusion proof from one entry of a log to the root of the log's tree.

The tree is the one of RFC 6962: an entry and an inner node are hashed with different first bytes,
so neither can stand for the other. The way up is the calculation of RFC 9162, section 2.1.3.2.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

_ENTRY, _INNER = b"\x00", b"\x01"


def _above(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(_INNER + left + right).digest()


def implied_root(entry: bytes, index: int, tree_size: int, path: Iterable[bytes]) -> bytes | None:
    """Return the root that the path leads to, or ``None`` for a path of another length.

    ``index`` counts from zero and is smaller than ``tree_size``.
    """
    place, last = index, tree_size - 1
    root = hashlib.sha256(_ENTRY + entry).digest()
    for beside in path:
        if last == 0:
            return None
        if place % 2 or place == last:
            root = _above(beside, root)
            # Neither number is zero here. The place moves up until it is odd: by its zero bits at the end.
            zeros = (place & -place).bit_length() - 1
            place, last = place >> zeros, last >> zeros
        else:
            root = _above(root, beside)
        place, last = place // 2, last // 2
    return root if last == 0 else None
