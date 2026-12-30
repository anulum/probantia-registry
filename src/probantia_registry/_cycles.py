# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — arrows that lie on a cycle
"""Find the arrows of a graph that lie on a cycle, in time that grows with their number only."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence


def _finished(
    follow: Mapping[str, Sequence[str]], starts: Iterable[str], places: int
) -> Iterator[list[str]]:
    """Yield, for each start not reached before, what is reached from it, in the order of leaving.

    ``places`` is the number of all places. Each is entered once and left once, and the start is
    entered before the first step, so no walk is longer than the range below.
    """
    seen: set[str] = set()
    for start in starts:
        if start in seen:
            continue
        seen.add(start)
        left: list[str] = []
        path = [(start, iter(follow.get(start, ())))]
        for _ in range(2 * places - 1):
            if not path:
                break
            place, rest = path[-1]
            onward = next((one for one in rest if one not in seen), None)
            if onward is None:
                left.append(place)
                path.pop()
            else:
                seen.add(onward)
                path.append((onward, iter(follow.get(onward, ()))))
        yield left


def arrows_on_cycles(arrows: Collection[tuple[str, str]]) -> set[tuple[str, str]]:
    """Return the arrows whose end leads back to their start.

    The places that lead to each other form groups; an arrow lies on a cycle when both its places
    are in one group. The groups are found by walking the graph forwards and then, in the reverse
    order of leaving, backwards (Kosaraju's algorithm). No call goes deeper with a longer path.

    Parameters
    ----------
    arrows : Collection[tuple[str, str]]
        Each arrow as its start and its end.

    Returns
    -------
    set[tuple[str, str]]
        The arrows on at least one cycle.
    """
    forwards: defaultdict[str, list[str]] = defaultdict(list)
    backwards: defaultdict[str, list[str]] = defaultdict(list)
    for start, end in arrows:
        forwards[start].append(end)
        backwards[end].append(start)
    places = len(forwards.keys() | backwards.keys())
    order = [place for left in _finished(forwards, list(forwards), places) for place in left]
    group = {
        place: number
        for number, members in enumerate(_finished(backwards, reversed(order), places))
        for place in members
    }
    return {(start, end) for start, end in arrows if group[start] == group[end]}
