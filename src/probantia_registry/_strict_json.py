# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — strict JSON parsing and RFC 8785 canonical bytes
"""Parse JSON strictly and serialise the float-free value space as RFC 8785 bytes.

The value space is null, booleans, I-JSON integers, strings, arrays and objects. Exact
non-integers travel as decimal strings, so a binary float is refused instead of being
canonicalised.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal, NoReturn, cast

type JsonValue = None | bool | int | str | list[JsonValue] | dict[str, JsonValue]

I_JSON_MAX = 2**53 - 1
MAX_DEPTH = 64

type StrictJsonCode = Literal[
    "byte_order_mark",
    "document_too_large",
    "duplicate_key",
    "float_not_allowed",
    "integer_out_of_range",
    "invalid_unicode",
    "nesting_too_deep",
    "non_finite_number",
    "not_json",
    "not_utf8",
    "unsupported_value",
]


class StrictJsonError(ValueError):
    """Refusal of a document or value outside the strict JSON value space.

    Parameters
    ----------
    code : StrictJsonCode
        Stable refusal code.
    detail : str
        Bounded human-readable context that never echoes document content.
    """

    def __init__(self, code: StrictJsonCode, detail: str) -> None:
        super().__init__(code, detail)
        self.code: StrictJsonCode = code
        self.detail = detail

    def __str__(self) -> str:
        """Return the code and the detail in one line."""
        return f"{self.code}: {self.detail}"


def _pairs(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in pairs:
        if key in result:
            raise StrictJsonError("duplicate_key", "an object repeats a key")
        result[key] = value
    return result


def _refuse_float(_: str) -> NoReturn:
    raise StrictJsonError("float_not_allowed", "exact non-integers travel as decimal strings")


def _refuse_constant(_: str) -> NoReturn:
    raise StrictJsonError("non_finite_number", "NaN and infinities are not JSON numbers")


def _bounded_int(text: str) -> int:
    digits = text.removeprefix("-")
    if len(digits) > len(str(I_JSON_MAX)):
        raise StrictJsonError("integer_out_of_range", "an integer exceeds the I-JSON range")
    value = int(text)
    if not -I_JSON_MAX <= value <= I_JSON_MAX:
        raise StrictJsonError("integer_out_of_range", "an integer exceeds the I-JSON range")
    return value


def _check_text(text: str) -> None:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise StrictJsonError("invalid_unicode", "a string holds a lone surrogate") from None


def _check_tree(value: JsonValue) -> None:
    stack: list[tuple[JsonValue, int]] = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise StrictJsonError("nesting_too_deep", f"nesting exceeds {MAX_DEPTH} levels")
        if isinstance(item, str):
            _check_text(item)
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)
        elif isinstance(item, dict):
            for key, child in item.items():
                _check_text(key)
                stack.append((child, depth + 1))


def parse_strict(data: bytes, *, max_bytes: int) -> JsonValue:
    """Parse one bounded UTF-8 JSON document in the strict value space.

    Parameters
    ----------
    data : bytes
        The exact received bytes.
    max_bytes : int
        Largest accepted document size, checked before decoding.

    Returns
    -------
    JsonValue
        The parsed value.

    Raises
    ------
    StrictJsonError
        For oversize input, invalid UTF-8, a byte order mark, malformed JSON,
        duplicate keys, floats, non-finite constants, integers outside I-JSON,
        lone surrogates or nesting deeper than ``MAX_DEPTH``.
    """
    if len(data) > max_bytes:
        raise StrictJsonError("document_too_large", f"the document exceeds {max_bytes} bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise StrictJsonError("not_utf8", "the document is not valid UTF-8") from None
    if text.startswith("﻿"):
        raise StrictJsonError("byte_order_mark", "the document starts with a byte order mark")
    try:
        value: JsonValue = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_float=_refuse_float,
            parse_int=_bounded_int,
            parse_constant=_refuse_constant,
        )
    except RecursionError:
        raise StrictJsonError(
            "nesting_too_deep", "the parser's nesting limit was reached"
        ) from None
    except json.JSONDecodeError:
        raise StrictJsonError("not_json", "the document is not one JSON value") from None
    _check_tree(value)
    return value


_ESCAPED = re.compile(r'["\\\x00-\x1f]')
_SHORT = {
    '"': '\\"',
    "\\": "\\\\",
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


def _escape(found: re.Match[str]) -> str:
    return _SHORT.get(found[0], f"\\u{ord(found[0]):04x}")


def _string(text: str) -> str:
    _check_text(text)
    return f'"{_ESCAPED.sub(_escape, text)}"'


def _scalar(value: object) -> str | None:
    """Return the text of a null, boolean, integer or string, and None for any other value."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if type(value) is int:
        if not -I_JSON_MAX <= value <= I_JSON_MAX:
            raise StrictJsonError("integer_out_of_range", "an integer exceeds the I-JSON range")
        return str(value)
    return _string(value) if type(value) is str else None


def _members(value: dict[object, object]) -> list[tuple[str, object]]:
    """Return an object's members sorted by the UTF-16 code units of their keys."""
    members: list[tuple[str, object]] = []
    for key, item in value.items():
        if type(key) is not str:
            raise StrictJsonError("unsupported_value", "object keys must be strings")
        members.append((key, item))
    return sorted(members, key=lambda member: _utf16_order(member[0]))


def _serialise(value: object, depth: int, out: list[str]) -> None:
    if depth > MAX_DEPTH:
        raise StrictJsonError("nesting_too_deep", f"nesting exceeds {MAX_DEPTH} levels")
    scalar = _scalar(value)
    if scalar is not None:
        out.append(scalar)
    elif type(value) is list:
        out.append("[")
        for index, item in enumerate(cast("list[object]", value)):
            out.append("," if index else "")
            _serialise(item, depth + 1, out)
        out.append("]")
    elif type(value) is dict:
        out.append("{")
        for index, (key, item) in enumerate(_members(cast("dict[object, object]", value))):
            out.append(("," if index else "") + _string(key) + ":")
            _serialise(item, depth + 1, out)
        out.append("}")
    elif type(value) is float:
        raise StrictJsonError("float_not_allowed", "exact non-integers travel as decimal strings")
    else:
        raise StrictJsonError("unsupported_value", f"{type(value).__name__} is not a JSON value")


def _utf16_order(key: str) -> bytes:
    _check_text(key)
    return key.encode("utf-16-be")


def canonical_bytes(value: JsonValue) -> bytes:
    """Return the RFC 8785 serialisation of a value in the strict space.

    Parameters
    ----------
    value : JsonValue
        Null, a boolean, an I-JSON integer, a string, a list or a string-keyed dict.

    Returns
    -------
    bytes
        UTF-8 bytes with members sorted by UTF-16 code units and no whitespace.

    Notes
    -----
    Floats, out-of-range integers, lone surrogates, non-string keys, unsupported
    types and nesting deeper than ``MAX_DEPTH`` are refused with ``StrictJsonError``.
    """
    out: list[str] = []
    _serialise(value, 1, out)
    return "".join(out).encode("utf-8")


def canonical_sha256(value: JsonValue) -> str:
    """Return the lowercase SHA-256 of a value's RFC 8785 bytes.

    Parameters
    ----------
    value : JsonValue
        A value in the strict space.

    Returns
    -------
    str
        Sixty-four lowercase hexadecimal characters.
    """
    return hashlib.sha256(canonical_bytes(value)).hexdigest()
