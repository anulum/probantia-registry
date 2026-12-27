# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — strict JSON and RFC 8785 behaviour
"""Exercise strict parsing and canonical bytes against independent reference vectors.

The expected bytes below were produced by an ECMAScript ``JSON.stringify`` serialiser
with UTF-16 key sorting, outside this package, and are fixed here as literals.
"""

from __future__ import annotations

import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from typing import cast

import pytest
from typeguard import suppress_type_checks

from probantia_registry._strict_json import (
    I_JSON_MAX,
    MAX_DEPTH,
    JsonValue,
    StrictJsonError,
    canonical_bytes,
    canonical_sha256,
    parse_strict,
)

REFERENCE_VECTORS: list[tuple[JsonValue, str, str]] = [
    (
        {
            "€": "Euro Sign",
            "\r": "Carriage Return",
            "דּ": "Hebrew Letter Dalet With Dagesh",
            "1": "One",
            "\U0001f600": "Emoji: Grinning Face",
            "\u0080": "Control",
            "ö": "Latin Small Letter O With Diaeresis",
        },
        "7b225c72223a2243617272696167652052657475726e222c2231223a224f6e65222c22c280223a22436f"
        "6e74726f6c222c22c3b6223a224c6174696e20536d616c6c204c6574746572204f205769746820446961"
        "657265736973222c22e282ac223a224575726f205369676e222c22f09f9880223a22456d6f6a693a2047"
        "72696e6e696e672046616365222c22efacb3223a22486562726577204c65747465722044616c65742057"
        "69746820446167657368227d",
        "5e321556d22018a9656991a9e94f77ec175fa193e52a2429d312f8419ec8b08c",
    ),
    (
        {"s": '\u0000\u001f"\\\b\f\n\r\t\u007f €\U0001f600'},
        "7b2273223a225c75303030305c75303031665c225c5c5c625c665c6e5c725c747fe280a8e282acf09f98"
        "80227d",
        "dfe6eafad7a9c7f51f6ce211677d900cc38a7eed72d988491d20931198ba4bb3",
    ),
    (
        [I_JSON_MAX, -I_JSON_MAX, 0, -1, True, False, None],
        "5b393030373139393235343734303939312c2d393030373139393235343734303939312c302c2d312c74"
        "7275652c66616c73652c6e756c6c5d",
        "61457cd22e87bc6ece051fba4a597c4593ec382bfaa03276cf6fd9136151b6f5",
    ),
    (
        {
            "b": [{"z": 1, "a": {"y": [], "x": {}}}],
            "a": "",
            "\U0001f600": "emoji sorts before U+E000",
        },
        "7b2261223a22ee8080222c2262223a5b7b2261223a7b2278223a7b7d2c2279223a5b5d7d2c227a223a31"
        "7d5d2c22f09f9880223a22656d6f6a6920736f727473206265666f726520552b45303030227d",
        "3c6391c14efc4937de2b10e8dbf9db6ceae5c9b96a6dd479a8978383e820a75f",
    ),
]


@pytest.mark.parametrize(("value", "expected_hex", "expected_sha256"), REFERENCE_VECTORS)
def test_reference_vectors(value: JsonValue, expected_hex: str, expected_sha256: str) -> None:
    """Match the independent serialiser byte for byte, including UTF-16 key order."""
    expected = bytes.fromhex(expected_hex)
    assert canonical_bytes(value) == expected
    assert canonical_sha256(value) == expected_sha256 == hashlib.sha256(expected).hexdigest()
    assert parse_strict(expected, max_bytes=len(expected)) == value


def _random_value(rng: random.Random, depth: int) -> JsonValue:
    kind = rng.randrange(7 if depth < 4 else 4)
    if kind == 0:
        return None
    if kind == 1:
        return rng.random() < 0.5
    if kind == 2:
        return rng.randint(-I_JSON_MAX, I_JSON_MAX)
    if kind == 3:
        alphabet = 'aZ09 "\\\n\t\u0001é€\U0001f600 '
        return "".join(rng.choice(alphabet) for _ in range(rng.randrange(6)))
    if kind in (4, 5):
        return [_random_value(rng, depth + 1) for _ in range(rng.randrange(4))]
    # A set would order the keys by their hash, which every process salts anew.
    keys = dict.fromkeys(str(_random_value(rng, 4)) for _ in range(rng.randrange(5)))
    return {key: _random_value(rng, depth + 1) for key in keys}


def _permuted(value: JsonValue, rng: random.Random) -> JsonValue:
    if isinstance(value, list):
        return [_permuted(item, rng) for item in value]
    if isinstance(value, dict):
        keys = list(value)
        rng.shuffle(keys)
        return {key: _permuted(value[key], rng) for key in keys}
    return value


def test_property_round_trip_idempotence_and_key_permutation() -> None:
    """Hold three invariants over a fixed-seed corpus of 400 random values."""
    rng = random.Random(20261204)
    for _ in range(400):
        value = _random_value(rng, 0)
        data = canonical_bytes(value)
        reparsed = parse_strict(data, max_bytes=len(data))
        assert reparsed == value
        assert canonical_bytes(reparsed) == data
        assert canonical_bytes(_permuted(value, rng)) == data


@pytest.mark.parametrize("bound", [I_JSON_MAX, -I_JSON_MAX])
def test_integer_bounds_accepted(bound: int) -> None:
    """Accept both I-JSON extremes when parsing and serialising."""
    data = str(bound).encode()
    assert parse_strict(data, max_bytes=64) == bound
    assert canonical_bytes(bound) == data


@pytest.mark.parametrize("value", [I_JSON_MAX + 1, -I_JSON_MAX - 1, 10**40])
def test_integer_bounds_refused(value: int) -> None:
    """Refuse the first integers outside I-JSON and very long digit strings."""
    with pytest.raises(StrictJsonError) as parsed:
        parse_strict(str(value).encode(), max_bytes=64)
    assert parsed.value.code == "integer_out_of_range"
    with pytest.raises(StrictJsonError) as serialised:
        canonical_bytes(value)
    assert serialised.value.code == "integer_out_of_range"


def test_size_boundary() -> None:
    """Accept a document of exactly the bound and refuse one byte more."""
    data = b'"' + b"x" * 30 + b'"'
    assert parse_strict(data, max_bytes=len(data)) == "x" * 30
    with pytest.raises(StrictJsonError) as error:
        parse_strict(data, max_bytes=len(data) - 1)
    assert error.value.code == "document_too_large"
    assert "31 bytes" in error.value.detail


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"\xff", "not_utf8"),
        (b"\xef\xbb\xbf{}", "byte_order_mark"),
        (b"{", "not_json"),
        (b"{} {}", "not_json"),
        (b'{"a":1,"a":2}', "duplicate_key"),
        (b"1.5", "float_not_allowed"),
        (b"1e3", "float_not_allowed"),
        (b"NaN", "non_finite_number"),
        (b"-Infinity", "non_finite_number"),
        (b'"\\ud800"', "invalid_unicode"),
        (b'{"\\udfff":1}', "invalid_unicode"),
        (b"[" * (MAX_DEPTH + 1) + b"]" * (MAX_DEPTH + 1), "nesting_too_deep"),
        (b"[" * 200000 + b"]" * 200000, "nesting_too_deep"),
    ],
)
def test_parse_refusals(data: bytes, code: str) -> None:
    """Refuse each malformed or out-of-space document with its stable code."""
    with pytest.raises(StrictJsonError) as error:
        parse_strict(data, max_bytes=len(data))
    assert error.value.code == code
    assert str(error.value).startswith(f"{code}: ")


def test_every_character_is_written_as_the_standard_library_writes_it() -> None:
    """Compare a text of every character except the surrogates with an independent writer."""
    text = "".join(map(chr, [*range(0xD800), *range(0xE000, 0x110000)]))
    assert canonical_bytes(text) == json.dumps(text, ensure_ascii=False).encode()


def test_a_refusal_crosses_to_another_process() -> None:
    """Keep the code and the detail when a process of a pool refuses a document."""
    with ProcessPoolExecutor(1, get_context("spawn")) as pool:
        there = pool.submit(parse_strict, b"{", max_bytes=1).exception(timeout=300)
    assert isinstance(there, StrictJsonError)
    assert (there.code, there.detail) == ("not_json", "the document is not one JSON value")
    assert str(there) == "not_json: the document is not one JSON value"


def test_depth_limit_is_inclusive() -> None:
    """Accept exactly ``MAX_DEPTH`` levels when parsing and serialising."""
    data = b"[" * MAX_DEPTH + b"]" * MAX_DEPTH
    value = parse_strict(data, max_bytes=len(data))
    assert canonical_bytes(value) == data


@pytest.mark.parametrize(
    ("value", "code"),
    [
        (1.0, "float_not_allowed"),
        ({"a": [0.5]}, "float_not_allowed"),
        ((1, 2), "unsupported_value"),
        ({1: "x"}, "unsupported_value"),
        ("\ud800", "invalid_unicode"),
        ({"\udc00": 1}, "invalid_unicode"),
    ],
)
def test_serialise_refusals(value: object, code: str) -> None:
    """Refuse values outside the strict space instead of guessing a form."""
    with pytest.raises(StrictJsonError) as error, suppress_type_checks():
        canonical_bytes(cast("JsonValue", value))
    assert error.value.code == code


def test_serialise_depth_refusal() -> None:
    """Refuse a programmatic value nested deeper than ``MAX_DEPTH``."""
    value: JsonValue = []
    for _ in range(MAX_DEPTH):
        value = [value]
    with pytest.raises(StrictJsonError) as error:
        canonical_bytes(value)
    assert error.value.code == "nesting_too_deep"


def test_integer_longer_than_the_interpreter_limit() -> None:
    """Refuse a 5000-digit integer by its length, before the interpreter's own digit limit."""
    data = b"9" * 5000
    with pytest.raises(StrictJsonError) as error:
        parse_strict(data, max_bytes=len(data))
    assert error.value.code == "integer_out_of_range"
