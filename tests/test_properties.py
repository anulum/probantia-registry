# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — property tests
"""Hold the strict JSON reader and its canonical form to properties over generated values.

The oracle of the canonical form is the standard library's encoder: for keys without characters outside the basic
multilingual plane, its sorted, compact output is the same text.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir

from probantia_registry._strict_json import (
    I_JSON_MAX,
    JsonValue,
    StrictJsonError,
    canonical_bytes,
    canonical_sha256,
    parse_strict,
)
from probantia_registry.describe import DescriptorError, describe

# Hypothesis keeps its character tables in a directory; the ignored tool cache holds it, not the public tree.
set_hypothesis_home_dir(Path(__file__).resolve().parents[1] / ".tool-cache/hypothesis")
LIMIT = 1 << 20
#: No example database: a failure prints the example, and nothing depends on an earlier run.
PROFILE = settings(database=None, deadline=None, max_examples=200)
SCALARS = st.none() | st.booleans() | st.integers(-I_JSON_MAX, I_JSON_MAX) | st.text(max_size=12)


def _values(keys: st.SearchStrategy[str]) -> st.SearchStrategy[JsonValue]:
    return st.recursive(
        SCALARS,
        lambda inner: st.lists(inner, max_size=4) | st.dictionaries(keys, inner, max_size=4),
        max_leaves=20,
    )


@PROFILE
@given(_values(st.text(max_size=8)))
def test_the_canonical_form_reads_back_and_is_stable(value: JsonValue) -> None:
    """Read the canonical bytes back as the same value, whose canonical form is the same bytes."""
    data = canonical_bytes(value)
    read = parse_strict(data, max_bytes=LIMIT)
    assert repr(read) == repr(json.loads(data))
    assert read == value
    assert canonical_bytes(read) == data


@PROFILE
@given(_values(st.text(st.characters(max_codepoint=0xFFFF, exclude_categories=["Cs"]), max_size=8)))
def test_the_canonical_form_equals_an_independent_encoder(value: JsonValue) -> None:
    """Agree with the standard library's sorted, compact output where the two orders agree."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert canonical_bytes(value) == text.encode("utf-8")


@PROFILE
@given(_values(st.text(max_size=8)), st.integers(0, 4))
def test_layout_and_escapes_do_not_change_the_identity(value: JsonValue, indent: int) -> None:
    """Give a document written with other spacing and escapes the same digest."""
    data = json.dumps(value, indent=indent, ensure_ascii=True).encode("ascii")
    assert canonical_sha256(parse_strict(data, max_bytes=LIMIT)) == canonical_sha256(value)


@PROFILE
@example(b"0")
@given(
    st.binary(max_size=64) | st.text(alphabet='{}[]",:0123456789eE+-.nultrfas\\ ').map(str.encode)
)
def test_arbitrary_bytes_are_read_or_refused(data: bytes) -> None:
    """Refuse with the package's own error or return a value that has a canonical form."""
    try:
        value = parse_strict(data, max_bytes=LIMIT)
    except StrictJsonError as error:
        assert str(error).startswith(error.code + ": ")
    else:
        assert parse_strict(canonical_bytes(value), max_bytes=LIMIT) == value


@PROFILE
@given(st.binary(max_size=64) | _values(st.text(max_size=8)).map(canonical_bytes))
def test_an_unselected_document_is_refused_by_name(data: bytes) -> None:
    """Refuse every document that is not the package's, with a code and nothing else."""
    with pytest.raises(DescriptorError) as refused:
        describe(data)
    assert refused.value.code
