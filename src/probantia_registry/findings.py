# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — what can be wrong in a store
"""Name what is wrong in a store: a closed list of reasons, one finding, and what stops a check.

The reasons stand in the order in which a report lists them for one file. ``about`` holds what a
reason needs beside the file at fault: the code with which the record package refuses it, or the
digest of the other record.

Examples
--------
>>> finding = Finding("edge/9b.json", "absent_node", "4f")
>>> finding.reason, finding.about
('absent_node', '4f')
>>> str(StoreError("missing_sidecar", "original/9b"))
'missing_sidecar: original/9b'
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import ClassVar, Literal, get_args

__all__ = ["Finding", "HistoryUnavailableError", "StoreError", "StoreTooLargeError", "in_order"]

type Reason = Literal[
    "unexpected_entry",
    "not_a_folder",
    "not_regular_file",
    "not_single_link",
    "file_too_large",
    "name_is_not_digest",
    "missing_sidecar",
    "wrong_sidecar",
    "sidecar_without_record",
    "refused_record",
    "wrong_folder",
    "refused_edge",
    "absent_node",
    "other_node_kind",
    "unknown_artefact",
    "repeated_edge",
    "edge_on_cycle",
    "no_producing_attempt",
    "several_producing_attempts",
    "no_decision_edge",
    "several_decision_edges",
    "event_kind_mismatch",
    "repeated_event",
]

type HistoryCode = Literal[
    "git_failed",
    "history_too_large",
    "shallow_history",
    "unknown_commit",
]

#: Every reason, in the order of a report.
REASONS: tuple[Reason, ...] = get_args(Reason.__value__)
_RANK = {reason: rank for rank, reason in enumerate(REASONS)}


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing that is wrong: the file inside the store, the reason, and what it is about."""

    path: str
    reason: Reason
    about: str | None = None


class StoreError(ValueError):
    """Refusal of one file of a store.

    Parameters
    ----------
    reason : Reason
        Stable reason, from the same closed list as the findings of a whole store.
    path : str
        The file inside the store, such as ``edge/….json``.
    about : str | None
        What the reason needs beside the path, or ``None``.
    """

    def __init__(self, reason: Reason, path: str, about: str | None = None) -> None:
        super().__init__(reason, path, about)
        self.reason: Reason = reason
        self.path = path
        self.about = about

    @property
    def finding(self) -> Finding:
        """The refusal as the finding that a check of the whole store lists."""
        return Finding(self.path, self.reason, self.about)

    def __str__(self) -> str:
        """Return the reason, the path and what the reason is about in one line."""
        return f"{self.reason}: {self.path}" + ("" if self.about is None else f" ({self.about})")


class StoreTooLargeError(Exception):
    """The store has more entries than a check may look at, so nothing is known of it.

    Parameters
    ----------
    limit : int
        The number of entries that was allowed.

    Attributes
    ----------
    code : ClassVar[str]
        The word for this in the report of a command.
    """

    code: ClassVar[str] = "store_too_large"

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit

    def __str__(self) -> str:
        """Return the limit in words."""
        return f"the store has more than {self.limit} entries"


class HistoryUnavailableError(Exception):
    """The history of a store cannot be read, so nothing is known of it.

    Parameters
    ----------
    code : HistoryCode
        ``git_failed`` when git is missing, refuses the folder or does not end in time,
        ``unknown_commit`` for a name that leads to no commit, ``shallow_history`` when older
        commits were left out, and ``history_too_large`` for a longer answer than allowed.
    """

    def __init__(self, code: HistoryCode) -> None:
        super().__init__(code)
        self.code: HistoryCode = code

    def __str__(self) -> str:
        """Return the code."""
        return self.code


def in_order(findings: Iterable[Finding]) -> tuple[Finding, ...]:
    """Return findings in the one order of a report, each once.

    Parameters
    ----------
    findings : Iterable[Finding]
        Findings in any order.

    Returns
    -------
    tuple[Finding, ...]
        The findings by path, then by the order of the reasons, then by what they are about.

    Examples
    --------
    >>> late, early = Finding("b", "missing_sidecar"), Finding("a", "repeated_edge", "x")
    >>> [finding.path for finding in in_order([late, early, late])]
    ['a', 'b']
    """
    return tuple(
        sorted(set(findings), key=lambda one: (one.path, _RANK[one.reason], one.about or ""))
    )
