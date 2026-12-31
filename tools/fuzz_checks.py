# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — properties a fuzzer holds the package to
"""Hold the strict JSON reader and the reader of drafts to their promises for one arbitrary document.

The fuzzing engine calls each check with bytes of its own making; the tests call it with the documents worth keeping.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from probantia_admission.record import Edge, Node, parse_record, record_bytes

from probantia_registry._strict_json import (
    JsonValue,
    StrictJsonError,
    canonical_bytes,
    parse_strict,
)
from probantia_registry.graph_draft import DraftError, GraphDraft, resolve_draft

#: The largest document the reader is given; the engine stays far below it.
MAX_DOCUMENT_BYTES = 1 << 16
#: A folder that is not there, so that no draft of the engine's making reads a file.
NOWHERE = Path("/proc/self/nowhere")


def require_canonical_form(value: JsonValue, canonical: bytes) -> None:
    """Require bytes to be the canonical form of a value.

    Parameters
    ----------
    value : JsonValue
        A value of the strict space.
    canonical : bytes
        The bytes said to be its canonical form.

    Raises
    ------
    AssertionError
        When the bytes do not read back as themselves, or differ from the independent encoder.
    """
    if canonical_bytes(parse_strict(canonical, max_bytes=MAX_DOCUMENT_BYTES)) != canonical:
        raise AssertionError("the canonical form does not read back as itself")
    # For ASCII text the standard library's sorted, compact output is an independent encoder of this form.
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if text.isascii() and text.encode("ascii") != canonical:
        raise AssertionError("the canonical form differs from the independent encoder")


def check_strict_json(data: bytes) -> None:
    """Require a refusal by name, or a value with a stable and independently confirmed canonical form.

    Any other exception passes through, so the engine reports it as a finding.

    Parameters
    ----------
    data : bytes
        One document, of any content.
    """
    try:
        value = parse_strict(data, max_bytes=MAX_DOCUMENT_BYTES)
    except StrictJsonError:
        return
    require_canonical_form(value, canonical_bytes(value))


def require_same_graph(first: GraphDraft, second: GraphDraft) -> None:
    """Require the same records from two layouts of one draft, each in its one form.

    Parameters
    ----------
    first, second : GraphDraft
        What the reader made of the draft as it was received and with its members turned round.

    Raises
    ------
    AssertionError
        When a record differs, or its bytes do not read back as itself.
    """
    if (dict(first.nodes), first.edges) != (dict(second.nodes), second.edges):
        raise AssertionError("the order of the members in a draft changes a record")
    records: list[Node | Edge] = [*first.nodes.values(), *first.edges]
    for record in records:
        if parse_record(record_bytes(record)) != record:
            raise AssertionError("a record of a draft does not read back as itself")


def _turned(value: JsonValue) -> JsonValue:
    """Return a value with the members of every object in the reverse order."""
    if isinstance(value, dict):
        return {name: _turned(value[name]) for name in reversed(value)}
    if isinstance(value, list):
        return [_turned(one) for one in value]
    return value


def check_graph_draft(data: bytes) -> None:
    """Require a refusal by name, or records that do not depend on the layout of the draft.

    Parameters
    ----------
    data : bytes
        One draft, of any content. The files that it names are never there.
    """
    if len(data) > MAX_DOCUMENT_BYTES:
        return
    try:
        graph = resolve_draft(data, NOWHERE)
    except DraftError:
        return
    turned = json.dumps(_turned(parse_strict(data, max_bytes=MAX_DOCUMENT_BYTES)), indent=1)
    require_same_graph(graph, resolve_draft(turned.encode(), NOWHERE))


def write_seeds(cases: Path, archive: Path) -> int:
    """Write the JSON files of the wheel check into the archive that the engine starts from.

    Parameters
    ----------
    cases : pathlib.Path
        The cases of the wheel check, each with the files of its folder.
    archive : pathlib.Path
        The archive, which must not exist.

    Returns
    -------
    int
        The number of different documents.
    """
    listed = json.loads(cases.read_bytes())["cases"]
    texts = {
        text for case in listed for name, text in case["files"].items() if name.endswith(".json")
    }
    with zipfile.ZipFile(archive, "x") as target:
        for number, text in enumerate(sorted(texts)):
            target.writestr(f"{number}.json", text)
    return len(texts)
