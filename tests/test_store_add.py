# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of adding files to a store
"""Take the files of a whole study into a store from the command line, and refuse what does not fit."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from probantia_admission.record import Edge, Node, record_bytes, record_sha256

from probantia_registry.event_reference import event_reference_bytes
from probantia_registry.store_command import main
from study_records import digest, study

#: The installed command in a process that takes a file away as soon as the store gets its first one.
TAKEN_AWAY = """
import os, sys
victim = sys.argv.pop(1)
def watch(event, arguments):
    if event == "os.link" and os.path.exists(victim):
        os.remove(victim)
sys.addaudithook(watch)
from probantia_registry.command import run
sys.exit(run())
"""


def run(*arguments: object) -> tuple[int, dict[str, Any]]:
    """Return the exit code and the report of the command."""
    output = io.StringIO()
    code = main([str(argument) for argument in arguments], output=output)
    return code, json.loads(output.getvalue())


@pytest.fixture
def store(tmp_path: Path) -> Path:
    """Return the folder of an empty store."""
    made = tmp_path / "records"
    made.mkdir()
    return made


def laid(folder: Path, *contents: bytes) -> list[Path]:
    """Write contents into numbered files of a folder and return the files."""
    files = [folder / f"{at:03}.file" for at in range(len(contents))]
    for file, content in zip(files, contents, strict=True):
        file.write_bytes(content)
    return files


def two(folder: Path) -> list[Path]:
    """Return the files of two records of the study."""
    first, second, *_ = study().nodes.values()
    return laid(folder, record_bytes(first), record_bytes(second))


def held(store: Path) -> list[str]:
    """Return the path of every file in a store."""
    return sorted(str(path.relative_to(store)) for path in store.rglob("*") if path.is_file())


def test_a_whole_study_goes_into_a_store_file_by_file(store: Path, tmp_path: Path) -> None:
    """Hand over every record, reference and original, and find the store that a program lays."""
    whole, handed = study(), tmp_path / "handed"
    handed.mkdir()
    records: list[Node | Edge] = [*whole.edges, *whole.nodes.values()]
    for kind, contents in (
        ("record", [record_bytes(one) for one in records]),
        ("event_reference", [event_reference_bytes(one) for one in whole.events]),
        ("original", whole.originals),
    ):
        files = laid(handed, *contents)
        code, report = run("add", store, kind, *files)
        assert (code, report["status"], len(report["entries"])) == (0, "added", len(files))
        for entry in report["entries"]:
            assert entry["state"] == "stored"
            assert entry["sha256"] == digest(contents[entry["argument"] - 3])
            assert (store / entry["path"]).read_bytes() == contents[entry["argument"] - 3]
        again = [{**entry, "state": "found"} for entry in report["entries"]]
        assert run("add", store, kind, *files) == (0, {"status": "added", "entries": again})
    other = tmp_path / "other"
    other.mkdir()
    whole.lay(other)
    assert held(store) == held(other)
    assert run("validate", store)[0] == 0


def test_nodes_go_before_edges_and_keep_their_order(store: Path, tmp_path: Path) -> None:
    """Write no edge before the last node, whatever the order of the arguments is."""
    whole = study()
    nodes, edges = [*whole.nodes.values()][:3], whole.edges[:2]
    records: list[Node | Edge] = [edges[0], nodes[2], nodes[0], edges[1], nodes[1]]
    files = laid(tmp_path, *(record_bytes(one) for one in records))
    _, report = run("add", store, "record", *files)
    assert [entry["argument"] for entry in report["entries"]] == [4, 5, 7, 3, 6]
    assert [entry["sha256"] for entry in report["entries"]] == [
        record_sha256(one) for one in (nodes[2], nodes[0], nodes[1], edges[0], edges[1])
    ]


def _folder(path: Path) -> None:
    path.mkdir()


def _pipe(path: Path) -> None:
    os.mkfifo(path)


def _link(path: Path) -> None:
    path.symlink_to(path.with_name("000.file"))


def _second_name(path: Path) -> None:
    path.with_name("another.file").write_bytes(b"{}")
    os.link(path.with_name("another.file"), path)


def _too_long(path: Path) -> None:
    with path.open("wb") as file:
        file.truncate(16 * 1024 * 1024 + 1)


def _no_json(path: Path) -> None:
    path.write_bytes(b"{")


def _other_layout(path: Path) -> None:
    record = next(iter(study().nodes.values()))
    path.write_text(json.dumps(json.loads(record_bytes(record)), indent=2))


@pytest.mark.parametrize(
    ("make", "code"),
    [
        (_folder, "not_regular_file"),
        (_pipe, "not_regular_file"),
        (_link, "not_regular_file"),
        (_second_name, "not_single_link"),
        (_too_long, "file_too_large"),
        (_no_json, "not_json"),
        (_other_layout, "record_not_canonical"),
    ],
)
def test_one_refused_file_keeps_every_other_one_out(
    store: Path, tmp_path: Path, make: Callable[[Path], None], code: str
) -> None:
    """Name the first file at fault by its argument and write nothing, also not what stands before."""
    first, second = two(tmp_path)
    faulty = tmp_path / "faulty"
    make(faulty)
    refused = {"status": "refused", "code": code, "argument": 4, "entries": []}
    assert run("add", store, "record", first, faulty, second, tmp_path / "absent") == (2, refused)
    assert held(store) == []


def test_the_kind_is_what_the_caller_says(store: Path, tmp_path: Path) -> None:
    """Read a record neither as a reference nor the other way round, and take any bytes as bytes."""
    whole = study()
    record, reference = laid(
        tmp_path,
        record_bytes(next(iter(whole.nodes.values()))),
        event_reference_bytes(whole.events[0]),
    )
    for kind, file in (("event_reference", record), ("record", reference)):
        code, report = run("add", store, kind, file)
        assert (code, report["status"], report["argument"]) == (2, "refused", 3)
    code, report = run("add", store, "original", record)
    assert (code, report["entries"][0]["path"]) == (0, f"original/{digest(record.read_bytes())}")
    assert held(store) == sorted(
        f"original/{digest(record.read_bytes())}{end}" for end in ("", ".sha256")
    )


def test_what_is_not_there_is_unavailable(store: Path, tmp_path: Path) -> None:
    """Tell a file that is not there from a store that is not there, and write nothing."""
    first, second = two(tmp_path)
    second.unlink()
    unavailable = {"status": "unavailable", "code": "file_unavailable", "argument": 4}
    asked = ("record", first, second)
    assert run("add", store, *asked) == (3, {**unavailable, "entries": []})
    unavailable = {"status": "unavailable", "code": "store_unavailable", "argument": 3}
    assert run("add", tmp_path / "absent", "record", first) == (3, {**unavailable, "entries": []})
    assert held(store) == []


def test_a_name_with_other_bytes_ends_the_command_there(store: Path, tmp_path: Path) -> None:
    """Keep what was written before, name the file that is in the way and leave it as it is."""
    first, second = two(tmp_path)
    other = [*study().nodes.values()][1]
    place = f"{other.payload.kind}/{record_sha256(other)}.json"
    (store / other.payload.kind).mkdir()
    (store / place).write_bytes(b"other")
    code, report = run("add", store, "record", first, second)
    assert code == 2
    assert [entry["argument"] for entry in report.pop("entries")] == [3]
    refused = {"status": "refused", "code": "name_is_not_digest", "argument": 4, "path": place}
    assert report == refused
    assert (store / place).read_bytes() == b"other"


def test_a_file_that_goes_away_meanwhile_ends_the_command_there(
    store: Path, tmp_path: Path
) -> None:
    """Read a file again when its turn comes, and say what had been written before."""
    first, second = two(tmp_path)
    ended = subprocess.run(
        [sys.executable, "-c", TAKEN_AWAY, second, "store", "add", store, "record", first, second],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    report = json.loads(ended.stdout)
    assert (ended.returncode, ended.stderr) == (3, "")
    assert (report["code"], report["argument"]) == ("file_unavailable", 4)
    assert [entry["argument"] for entry in report["entries"]] == [3]
    assert len(held(store)) == 2
