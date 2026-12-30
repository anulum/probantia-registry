# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — the package gives the answers of the functions that were proved
"""Give every case that the proofs answer to the functions of the package and compare the answers.

The proofs in ``proofs/`` speak about functions written in Lean. The same functions computed the
answers in ``proved_cases.json``, over small complete families of inputs. The hosted check computes
them again. This test needs no Lean.
"""

from __future__ import annotations

import contextlib
import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from probantia_registry import describe
from probantia_registry._strict_json import StrictJsonError, canonical_bytes, parse_strict
from probantia_registry.command import run

FILE = Path(__file__).with_name("proved_cases.json")
CASES: dict[str, list[tuple[Any, Any]]] = {}
for _case in json.loads(FILE.read_text(encoding="utf-8")):
    CASES.setdefault(_case["family"], []).append((_case["given"], _case["answer"]))
#: How many cases each family has: every order, integer or field that its description names.
SIZES = {
    "canonical": 83,
    "depth": 6,
    "integer": 26,
    "written": 9,
    "report": 8,
    "process": 6,
    "describe": 123,
}


def _built(value: Any) -> Any:
    """Return a value whose objects take their members in the order of the case."""
    if isinstance(value, dict):
        return {key: _built(item) for key, item in value["members"]}
    return [_built(item) for item in value] if isinstance(value, list) else value


def _canonical(given: Any) -> str | None:
    try:
        return canonical_bytes(_built(given)).decode("utf-8")
    except StrictJsonError:
        return None


def _depth(given: int) -> bool:
    value: Any = None
    for _ in range(given):
        value = [value]
    return _canonical(value) is not None


def _integer(given: str) -> object:
    try:
        return parse_strict(given.encode(), max_bytes=len(given))
    except StrictJsonError as error:
        return {"refused": error.code}


def _describe(given: Any) -> object:
    """Return the part of the report that the proofs speak about."""
    try:
        report = describe.describe(json.dumps(given).encode())
    except describe.DescriptorError as error:
        return {"refused": error.code}
    own = {"distribution", "version", "concept_doi", "statement"}
    assert own < set(report)
    return {name: value for name, value in report.items() if name not in own}


ANSWERS: dict[str, Callable[[Any], object]] = {
    "canonical": _canonical,
    "depth": _depth,
    "integer": _integer,
    "written": lambda given: _canonical(int(given)),
    "describe": _describe,
}


def test_the_file_holds_every_case_once() -> None:
    """Count the cases of each family, and find no question twice."""
    assert {family: len(cases) for family, cases in CASES.items()} == SIZES
    for family, cases in CASES.items():
        questions = {json.dumps(given, ensure_ascii=True) for given, _ in cases}
        assert len(questions) == len(cases), family
    assert set(ANSWERS) | {"report", "process"} == set(CASES)


@pytest.mark.parametrize("family", ANSWERS)
def test_the_package_answers_like_the_proved_function(family: str) -> None:
    """Compare every answer of a family; a failure names each question that is answered otherwise."""
    other = [
        (given, answer, found)
        for given, answer in CASES[family]
        if (found := ANSWERS[family](given)) != answer or type(found) is not type(answer)
    ]
    assert other == []


def test_a_report_that_is_not_written_ends_like_the_proved_function(tmp_path: Path) -> None:
    """Write each report into memory and to a device that is full."""
    refused, missing = tmp_path / "refused", tmp_path / "missing"
    refused.mkdir()
    (refused / "descriptor.json").write_bytes(b"[]")
    calls: dict[int, tuple[list[str], Path | None]] = {
        0: ([], None),
        2: ([], refused),
        3: ([], missing),
        4: (["unknown"], None),
    }
    for given, answer in CASES["report"]:
        words, package = calls[given["code"]]
        if given["written"]:
            assert describe.main(words, output=io.StringIO(), package=package) == answer, given
        else:
            with Path("/dev/full").open("wb", buffering=0) as device:
                full = io.TextIOWrapper(device, encoding="utf-8", write_through=True)
                assert describe.main(words, output=full, package=package) == answer, given


def test_the_installed_command_ends_like_the_proved_function(tmp_path: Path) -> None:
    """Run the function that the installed command starts: on no output, a full device and a file."""
    outputs = {"failing": Path("/dev/full"), "working": tmp_path / "report"}
    for given, answer in CASES["process"]:
        words = {0: ["describe"], 4: ["unknown"]}[given["code"]]
        if given["output"] == "absent":
            with contextlib.redirect_stdout(None):
                assert run(words) == answer, given
        else:
            with outputs[given["output"]].open("w", encoding="utf-8") as output:
                with contextlib.redirect_stdout(output):
                    assert run(words) == answer, given
