# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the store
"""Write each kind of file once, read it back through the record package, and refuse every other state."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import resource
import signal
import socket
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import partial
from multiprocessing import get_context
from pathlib import Path

import pytest
from probantia_admission.payload import Hypothesis, RecordError
from probantia_admission.record import Node, record_bytes, record_sha256

import probantia_registry
from probantia_registry.findings import Finding, StoreError
from probantia_registry.store import Store, Stored
from study_records import ANCHOR, RECEIVED, digest, edge, node, put, study

LIMIT = 16 * 1024 * 1024
IDEA = node(Hypothesis("The mode is damped.", "One model.", "A review."))
OTHER = node(Hypothesis("The mode grows.", "One model.", "A review."))
SHA = record_sha256(IDEA)
NAME = f"hypothesis/{SHA}.json"


def content(root: Path) -> dict[str, bytes]:
    """Return every file below a folder with its bytes."""
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def refusal(action: Callable[[], object]) -> tuple[str, str, str | None]:
    """Return the reason, the path and the rest of the refusal that an action meets."""
    with pytest.raises(StoreError) as error:
        action()
    return error.value.reason, error.value.path, error.value.about


def test_every_kind_is_stored_once_and_read_back(tmp_path: Path) -> None:
    """Write 21 kinds of node, edges, references and received bytes, twice, and read each one."""
    whole = study()
    store = whole.write(tmp_path)
    before = content(tmp_path)
    assert {name.split("/")[0] for name in before} == {
        *(one.payload.kind for one in whole.nodes.values()),
        "edge",
        "event_reference",
        "original",
    }
    assert len(before) == 2 * (len(whole.nodes) + len(whole.edges) + len(whole.events) + 1)
    for made in whole.nodes.values():
        stored = store.write_record(made)
        assert stored == Stored(
            f"{made.payload.kind}/{record_sha256(made)}.json", record_sha256(made), "found"
        )
        assert store.read(made.payload.kind, stored.sha256) == made
    for joined in whole.edges:
        assert store.read("edge", store.write_record(joined).sha256) == joined
    for reference in whole.events:
        stored = store.write_event_reference(reference)
        assert stored.state == "found"
        assert store.read("event_reference", stored.sha256) == reference
    assert store.write_original(RECEIVED, digest(RECEIVED)).state == "found"
    assert store.read("original", digest(RECEIVED)) == RECEIVED
    assert content(tmp_path) == before


def test_the_usual_tool_checks_every_sidecar(tmp_path: Path) -> None:
    """Give each sidecar the line that ``sha256sum`` writes, so that no program of ours is needed."""
    study().write(tmp_path)
    for folder in sorted(tmp_path.iterdir()):
        sidecars = sorted(path.name for path in folder.glob("*.sha256"))
        assert len(sidecars) * 2 == len(os.listdir(folder))
        checked = subprocess.run(
            ["sha256sum", "--check", "--strict", "--quiet", *sidecars],
            cwd=folder,
            capture_output=True,
            check=False,
        )
        assert (checked.returncode, checked.stdout) == (0, b""), folder.name


def test_an_interrupted_writing_is_completed(tmp_path: Path) -> None:
    """Refuse to read a record without its sidecar until the same record is written again."""
    store = Store(tmp_path)
    assert store.write_record(IDEA).state == "stored"
    (tmp_path / f"{NAME}.sha256").unlink()
    assert refusal(partial(store.read, "hypothesis", SHA)) == ("missing_sidecar", NAME, None)
    assert store.write_record(IDEA) == Stored(NAME, SHA, "completed")
    assert store.read("hypothesis", SHA) == IDEA
    (tmp_path / NAME).unlink()
    with pytest.raises(FileNotFoundError):
        store.read("hypothesis", SHA)
    assert store.write_record(IDEA).state == "stored"


@pytest.mark.parametrize(
    ("file", "data", "reason"),
    [
        (NAME, record_bytes(OTHER), "name_is_not_digest"),
        (NAME, b"", "name_is_not_digest"),
        (f"{NAME}.sha256", b"", "wrong_sidecar"),
        (f"{NAME}.sha256", f"{SHA}  {SHA}.json".encode(), "wrong_sidecar"),
        (f"{NAME}.sha256", f"{digest('x')}  {SHA}.json\n".encode(), "wrong_sidecar"),
        (f"{NAME}.sha256", f"{SHA} *{SHA}.json\n".encode(), "wrong_sidecar"),
        (f"{NAME}.sha256", b"\xff" * 100, "wrong_sidecar"),
    ],
)
def test_other_bytes_under_the_name_stay_and_are_refused(
    tmp_path: Path, file: str, data: bytes, reason: str
) -> None:
    """Refuse to write and to read when a file says something else, and leave everything as it is."""
    store = Store(tmp_path)
    store.write_record(IDEA)
    (tmp_path / file).write_bytes(data)
    before = content(tmp_path)
    for action in (partial(store.write_record, IDEA), partial(store.read, "hypothesis", SHA)):
        assert refusal(action) == (reason, NAME, None)
    assert content(tmp_path) == before


def test_a_refused_writing_adds_nothing(tmp_path: Path) -> None:
    """Look at both files before the first one is written."""
    store = Store(tmp_path)
    folder = tmp_path / "hypothesis"
    folder.mkdir()
    (folder / f"{SHA}.json.sha256").write_bytes(b"something else\n")
    assert refusal(partial(store.write_record, IDEA)) == ("wrong_sidecar", NAME, None)
    assert os.listdir(folder) == [f"{SHA}.json.sha256"]


def test_a_node_of_another_kind_is_refused_in_a_folder(tmp_path: Path) -> None:
    """Refuse a sound record that lies where another kind belongs."""
    store = Store(tmp_path)
    store.write_record(IDEA)
    (tmp_path / "hypothesis").rename(tmp_path / "request")
    for file in (tmp_path / "request").iterdir():
        assert SHA in file.name
    assert refusal(lambda: store.read("request", SHA)) == (
        "wrong_folder",
        f"request/{SHA}.json",
        "hypothesis",
    )


@pytest.mark.parametrize("folder", ["hypothesis", "edge", "event_reference"])
@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"[", "not_json"),
        (b"[]", "wrong_type"),
        (json.dumps(json.loads(record_bytes(IDEA)), indent=1).encode(), None),
    ],
)
def test_only_a_record_is_read_as_a_record(
    tmp_path: Path, folder: str, data: bytes, code: str | None
) -> None:
    """Name the code of the refusal when the bytes under a right name are no record."""
    name = f"{digest(data)}.json"
    (tmp_path / folder).mkdir()
    (tmp_path / folder / name).write_bytes(data)
    (tmp_path / folder / f"{name}.sha256").write_text(f"{digest(data)}  {name}\n")
    other = "unexpected_field" if folder == "event_reference" else "record_not_canonical"
    assert refusal(partial(Store(tmp_path).read, folder, digest(data))) == (
        "refused_record",
        f"{folder}/{name}",
        code or other,
    )


def _link(path: Path) -> None:
    path.with_name("aside").write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(path.with_name("aside"))


def _dangling(path: Path) -> None:
    path.unlink()
    path.symlink_to("nowhere")


def _second_name(path: Path) -> None:
    os.link(path, path.with_name("aside"))


def _folder(path: Path) -> None:
    path.unlink()
    path.mkdir()


def _pipe(path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


def _socket(path: Path) -> None:
    path.unlink()
    before = Path.cwd()
    os.chdir(path.parent)  # the address of a socket holds only a short path
    try:
        with socket.socket(socket.AF_UNIX) as server:
            server.bind("s")
    finally:
        os.chdir(before)
    path.with_name("s").rename(path)


def _long(path: Path) -> None:
    with path.open("r+b") as handle:
        handle.truncate(1 << 40)  # a file with no content on the disk


@pytest.mark.parametrize("ending", ["", ".sha256"])
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_link, "not_regular_file"),
        (_dangling, "not_regular_file"),
        (_folder, "not_regular_file"),
        (_pipe, "not_regular_file"),
        (_socket, "not_regular_file"),
        (_second_name, "not_single_link"),
        (_long, "file_too_large"),
    ],
)
def test_only_a_regular_file_with_one_name_and_a_bounded_length_is_used(
    tmp_path: Path, change: Callable[[Path], None], reason: str, ending: str
) -> None:
    """Refuse whatever could change behind the name, for the record and for its sidecar."""
    store = Store(tmp_path)
    store.write_record(IDEA)
    change(tmp_path / (NAME + ending))
    for action in (partial(store.read, "hypothesis", SHA), partial(store.write_record, IDEA)):
        assert refusal(action) == (reason, NAME + ending, None)


def test_a_folder_that_is_a_link_or_a_file_is_refused(tmp_path: Path) -> None:
    """Follow no link inside the store, also when it leads to a folder with the right content."""
    root = tmp_path / "store"
    root.mkdir()
    store = Store(root)
    store.write_record(IDEA)
    (root / "hypothesis").rename(tmp_path / "elsewhere")
    (root / "hypothesis").symlink_to(tmp_path / "elsewhere")
    (root / "edge").write_bytes(b"")
    joined = edge("frames", digest("a"), digest("b"))
    for action, folder in (
        (partial(store.read, "hypothesis", SHA), "hypothesis"),
        (partial(store.write_record, OTHER), "hypothesis"),
        (partial(store.read, "edge", SHA), "edge"),
        (partial(store.write_record, joined), "edge"),
    ):
        assert refusal(action) == ("not_a_folder", folder, None)
    assert sorted(os.listdir(tmp_path / "elsewhere")) == [f"{SHA}.json", f"{SHA}.json.sha256"]


def test_the_folder_of_the_store_must_be_there_and_no_link(tmp_path: Path) -> None:
    """Raise the error of the operating system, and make no store by accident."""
    (tmp_path / "file").write_bytes(b"")
    (tmp_path / "folder").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "folder")
    for name, expected in (
        ("missing", FileNotFoundError),
        ("file", NotADirectoryError),
        ("link", NotADirectoryError),
    ):
        with pytest.raises(expected):
            Store(tmp_path / name).write_record(IDEA)
        with pytest.raises(expected):
            Store(tmp_path / name).read("hypothesis", SHA)
    assert sorted(os.listdir(tmp_path)) == ["file", "folder", "link"]
    assert os.listdir(tmp_path / "folder") == []


@pytest.mark.parametrize(
    ("folder", "name", "shown"),
    [
        ("claim", SHA, f"claim/{SHA}"),
        ("..", SHA, f"../{SHA}"),
        ("", SHA, f"/{SHA}"),
        ("hypothesis", SHA.upper(), f"hypothesis/{SHA.upper()}"),
        ("hypothesis", SHA[1:], f"hypothesis/{SHA[1:]}"),
        ("hypothesis", f"../hypothesis/{SHA}", f"hypothesis/../hypothesis/{SHA}"),
        ("original", f"{SHA}\n", f"original/{SHA}\n"),
        ("edge", "\udcff\ud800", "edge/\\udcff\\ud800"),
    ],
)
def test_a_name_that_no_store_has_is_refused_before_a_file_is_touched(
    tmp_path: Path, folder: str, name: str, shown: str
) -> None:
    """Take a folder of the layout and 64 lowercase hexadecimal digits, and nothing else."""
    store = Store(tmp_path)
    store.write_record(IDEA)
    assert refusal(partial(store.read, folder, name)) == ("unexpected_entry", shown, None)


def test_received_bytes_are_kept_under_the_digest_that_names_them(tmp_path: Path) -> None:
    """Refuse bytes with another digest and one byte too many; keep an empty and the longest file."""
    store = Store(tmp_path)
    path = f"original/{SHA}"
    assert refusal(partial(store.write_original, b"other", SHA)) == (
        "name_is_not_digest",
        path,
        None,
    )
    longest, longer = bytes(LIMIT), bytes(LIMIT + 1)
    assert refusal(partial(store.write_original, longer, digest(longer))) == (
        "file_too_large",
        f"original/{digest(longer)}",
        None,
    )
    assert os.listdir(tmp_path) == []
    for data in (b"", longest):
        assert store.write_original(data, digest(data)) == Stored(
            f"original/{digest(data)}", digest(data), "stored"
        )
        assert store.read("original", digest(data)) == data


def test_what_no_received_record_could_be_is_not_written(tmp_path: Path) -> None:
    """Leave the refusal of a record or a reference made by hand to its own rules."""
    store = Store(tmp_path)
    nobody = Node(replace(IDEA.artifact_identity, author_role_id="somebody"), IDEA.payload)
    reference = study().events[0]
    wrong = replace(reference, anchor=replace(ANCHOR, reference_sha256="head"))
    for action in (
        partial(store.write_record, nobody),
        partial(store.write_event_reference, wrong),
    ):
        with pytest.raises(RecordError) as error:
            action()
        assert error.value.code == "invalid_value"
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize(("mask", "rights"), [(0o027, 0o640), (0o002, 0o664), (0o077, 0o600)])
def test_a_store_follows_the_umask(tmp_path: Path, mask: int, rights: int) -> None:
    """Leave the rights of new files to the process, as for any file it writes."""
    before = os.umask(mask)
    try:
        Store(tmp_path).write_record(IDEA)
    finally:
        os.umask(before)
    for ending in ("", ".sha256"):
        assert (tmp_path / (NAME + ending)).stat().st_mode & 0o777 == rights


def test_a_writing_that_fails_leaves_no_file(tmp_path: Path) -> None:
    """Give no name to the part of a record that the system still took."""
    long = node(Hypothesis("x" * 100_000, "One model.", "A review."))
    limit = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (4096, limit[1]))
    try:
        with pytest.raises(OSError) as error:
            Store(tmp_path).write_record(long)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limit)
        signal.signal(signal.SIGXFSZ, handler)
    assert error.value.errno == errno.EFBIG
    assert content(tmp_path) == {}


#: Writes the study into the store that the first argument names, and prints what became of each file.
WRITER = """
import sys
from pathlib import Path
from probantia_registry.store import Store
from study_records import study
whole = study()
store = Store(Path(sys.argv[1]))
sys.stdin.readline()
for one in (*whole.nodes.values(), *whole.edges):
    stored = store.write_record(one)
    print(stored.path, stored.state)
"""


def test_several_programs_write_one_store_at_the_same_time(tmp_path: Path) -> None:
    """Let one of four programs store each file, and the others find it."""
    paths = [str(Path(probantia_registry.__file__).parents[1]), str(Path(__file__).parent)]
    inherited = os.environ.get("PYTHONPATH", "").split(os.pathsep)
    variables = {**os.environ, "PYTHONPATH": os.pathsep.join(paths + inherited)}
    writers = [
        subprocess.Popen(
            [sys.executable, "-c", WRITER, str(tmp_path)],
            env=variables,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        for _ in range(4)
    ]
    states: dict[str, list[str]] = {}
    for writer in writers:
        assert writer.stdin is not None
        writer.stdin.write("\n")
        writer.stdin.flush()
    for writer in writers:
        output, _ = writer.communicate(timeout=600)
        assert writer.returncode == 0
        for line in output.splitlines():
            path, state = line.split(" ")
            states.setdefault(path, []).append(state)
    whole = study()
    assert len(states) == len(whole.nodes) + len(whole.edges)
    for path, seen in states.items():
        assert len(seen) == 4 and seen.count("stored") == 1, path


#: A program in whose way another one puts bytes under the name, after the look at it and before the link.
OVERTAKEN = """
import os, sys
from pathlib import Path
from probantia_registry.findings import StoreError
from probantia_registry.store import Store
from study_records import study

place = Path(sys.argv[1], sys.argv[2])
def watch(event, arguments):
    if event == "os.link" and not place.exists():
        place.write_bytes(b"of another program")
sys.addaudithook(watch)
record = next(iter(study().nodes.values()))
try:
    print(Store(place.parents[1]).write_record(record).state)
except StoreError as refusal:
    print(refusal)
"""


@pytest.mark.parametrize(
    ("ending", "reason"), [("", "name_is_not_digest"), (".sha256", "wrong_sidecar")]
)
def test_a_writer_that_lost_the_race_looks_at_what_won(
    tmp_path: Path, ending: str, reason: str
) -> None:
    """Report no record as found when another program was faster and wrote other bytes."""
    first = next(iter(study().nodes.values()))
    name = f"{first.payload.kind}/{record_sha256(first)}.json"
    paths = [str(Path(probantia_registry.__file__).parents[1]), str(Path(__file__).parent)]
    inherited = os.environ.get("PYTHONPATH", "").split(os.pathsep)
    ended = subprocess.run(
        [sys.executable, "-c", OVERTAKEN, str(tmp_path), name + ending],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(paths + inherited)},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert (ended.returncode, ended.stderr) == (0, "")
    assert ended.stdout == f"{reason}: {name}\n"
    assert (tmp_path / (name + ending)).read_bytes() == b"of another program"


def test_reading_makes_no_folder(tmp_path: Path) -> None:
    """Leave an empty store empty when a record is asked for that it does not hold."""
    with pytest.raises(FileNotFoundError):
        Store(tmp_path).read("hypothesis", "0" * 64)
    assert list(tmp_path.iterdir()) == []


def test_a_refusal_crosses_a_process_boundary(tmp_path: Path) -> None:
    """Keep every part of a refusal of another process, and show all of them in one line."""
    lone, broken = record_bytes(IDEA), b"{"
    wrong = f"hypothesis/{hashlib.sha256(broken).hexdigest()}.json"
    put(tmp_path, wrong, broken)
    (tmp_path / NAME).write_bytes(lone)
    with ProcessPoolExecutor(1, get_context("spawn")) as pool:
        for path, expected, text in (
            (NAME, Finding(NAME, "missing_sidecar"), f"missing_sidecar: {NAME}"),
            (
                wrong,
                Finding(wrong, "refused_record", "not_json"),
                f"refused_record: {wrong} (not_json)",
            ),
        ):
            sha256 = Path(path).stem
            there = pool.submit(Store(tmp_path).read, "hypothesis", sha256).exception(timeout=300)
            assert isinstance(there, StoreError)
            assert (there.finding, str(there)) == (expected, text)
