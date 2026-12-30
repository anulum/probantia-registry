# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — closed members of small documents
"""Read small JSON documents whose members are all known and whose bytes have one form."""

from __future__ import annotations

import re
from collections.abc import Callable

from probantia_admission.payload import RecordError

from probantia_registry._strict_json import (
    JsonValue,
    StrictJsonError,
    canonical_bytes,
    parse_strict,
)

_DIGEST = re.compile(r"[0-9a-f]{64}")


def members(value: JsonValue, names: tuple[str, ...], where: str) -> list[JsonValue]:
    """Return the values of an object that has exactly the named members."""
    if not isinstance(value, dict):
        raise RecordError("wrong_type", f"{where} is no object")
    if value.keys() - set(names):
        raise RecordError("unexpected_field", f"{where} has a member that it does not know")
    if set(names) - value.keys():
        raise RecordError("missing_field", f"{where} needs the members: {', '.join(names)}")
    return [value[name] for name in names]


def digest(value: JsonValue, where: str) -> str:
    """Return a value that is a lowercase SHA-256."""
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise RecordError("invalid_value", f"{where} is no lowercase SHA-256")
    return value


def one_of[Word: str](value: JsonValue, words: tuple[Word, ...], where: str) -> Word:
    """Return a value that is one of the words."""
    for word in words:
        if value == word:
            return word
    raise RecordError("invalid_value", f"{where} is none of: {', '.join(words)}")


def whole(value: JsonValue, least: int, where: str) -> int:
    """Return a value that is a whole number and not below the least one."""
    if not isinstance(value, int) or isinstance(value, bool) or value < least:
        raise RecordError("invalid_value", f"{where} is no whole number from {least}")
    return value


def listed(value: JsonValue, where: str) -> list[JsonValue]:
    """Return the members of a value that is an array."""
    if not isinstance(value, list):
        raise RecordError("wrong_type", f"{where} is no array")
    return value


def read_strictly(data: bytes, max_bytes: int) -> JsonValue:
    """Return the value of strict JSON bytes in any form."""
    try:
        return parse_strict(data, max_bytes=max_bytes)
    except StrictJsonError as error:
        raise RecordError(error.code, error.detail) from None


def read_one_form[Document](
    data: bytes, max_bytes: int, read: Callable[[JsonValue], Document], what: str
) -> Document:
    """Return the document of bytes that are the RFC 8785 form of its value."""
    value = read_strictly(data, max_bytes)
    document = read(value)
    if canonical_bytes(value) != data:
        raise RecordError("record_not_canonical", f"the bytes are not the one form of {what}")
    return document
