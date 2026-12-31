# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — tests of the graph command
"""Take whole graphs from drafts into a store, and refuse what is wrong with one or the other."""

from __future__ import annotations

import copy
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from probantia_admission.record import record_bytes

from campaign_records import campaign
from graph_drafts import draft_of, name_of, write_draft
from probantia_registry.graph_command import main
from probantia_registry.graph_draft import DraftError, DraftFileError, read_draft
from probantia_registry.validation import validate_store
from study_records import RECEIVED, Study, digest, study


@pytest.fixture
def store(tmp_path: Path) -> Path:
    """Return the folder of an empty store."""
    made = tmp_path / "records"
    made.mkdir()
    return made


def run(*arguments: object) -> tuple[int, dict[str, Any]]:
    """Return the exit code and the report of the command."""
    output = io.StringIO()
    code = main([str(argument) for argument in arguments], output=output)
    return code, json.loads(output.getvalue())


def held(root: Path) -> dict[str, bytes]:
    """Return the content of every file of a store by its path."""
    return {
        str(one.relative_to(root)): one.read_bytes() for one in root.rglob("*") if one.is_file()
    }


def small() -> dict[str, Any]:
    """Return a draft with a frame, a request and the edge between them, the request first."""
    made = draft_of(study())
    nodes = {name: made["nodes"][name] for name in ("request", "frame")}
    edges = [one for one in made["edges"] if (one["from"], one["to"]) == ("request", "frame")]
    return {**made, "nodes": nodes, "edges": edges, "originals": []}


def written(folder: Path, draft: Any) -> Path:
    """Write a draft without any file beside it."""
    return write_draft(folder / "draft", Study(), draft)


@pytest.mark.parametrize("make", [study, campaign])
def test_a_draft_gives_the_store_that_the_same_records_give(
    store: Path, tmp_path: Path, make: Callable[[], Study]
) -> None:
    """Compare with every file laid by hand, for all 21 kinds of node and every kind of edge."""
    made = make()
    draft = write_draft(tmp_path / "draft", made, draft_of(made))
    other = tmp_path / "other"
    other.mkdir()
    made.events = []
    made.lay(other)
    code, checked = run("check", store, draft)
    assert (code, checked["status"], held(store)) == (0, "sound", {})
    code, added = run("add", store, draft)
    assert (code, added["status"], held(store)) == (0, "added", held(other))
    for status, entries in (("new", checked["entries"]), ("stored", added["entries"])):
        assert [one.pop("state") for one in entries] == [status] * len(entries)
    assert added == {**checked, "status": "added"}
    for action, status in (("check", "sound"), ("add", "added")):
        again = [{**one, "state": "found"} for one in checked["entries"]]
        assert run(action, store, draft) == (0, {"status": status, "entries": again})


def test_the_report_names_each_record_as_its_author_does(store: Path, tmp_path: Path) -> None:
    """Put the originals first, a node after those that it names, and the edges last."""
    made = study()
    draft = draft_of(made)
    entries = run("check", store, write_draft(tmp_path / "draft", made, draft))[1]["entries"]
    where = [one["where"] for one in entries]
    assert where[: len(made.originals)] == [f"originals.{at}" for at in range(len(made.originals))]
    assert where[-len(made.edges) :] == [f"edges.{at}" for at in range(len(made.edges))]
    assert sorted(where[len(made.originals) : -len(made.edges)]) == sorted(
        f"nodes.{name}" for name in draft["nodes"]
    )
    digests = {one["where"]: one["sha256"] for one in entries}
    assert {f"nodes.{name_of(title)}": made.sha(title) for title in made.nodes}.items() <= (
        digests.items()
    )
    assert digests["originals.0"] == digest(made.originals[0])
    for one in entries:
        assert one["path"].split("/")[1].removesuffix(".json") == one["sha256"]


def test_what_a_reference_stands_for(tmp_path: Path) -> None:
    """Give the digest of the bytes, of the value in its one form, and of the named record."""
    folder = tmp_path / "draft"
    (folder / "a/b").mkdir(parents=True)
    (folder / "a/b/plan.json").write_text('{"b": 1,\n "a": [true]}')
    draft = small()
    frame = draft["nodes"]["frame"]["payload"]
    frame["text_sha256"] = {"$file": "a/b/plan.json"}
    frame["domain_choices_sha256"] = {"$canonical": "a/b/plan.json"}
    draft["originals"] = ["a/b/plan.json"]
    draft["edges"][0]["anchor_reference"] = {
        "tier": "external_independent",
        "reference_sha256": {"$record": "frame"},
    }
    made = read_draft(write_draft(folder, Study(), draft))
    payload: Any = made.nodes["frame"].payload
    received = digest(b'{"b": 1,\n "a": [true]}')
    assert (payload.text_sha256, made.originals) == (received, {"a/b/plan.json": received})
    assert payload.domain_choices_sha256 == digest(b'{"a":[true],"b":1}')
    [edge] = made.edges
    assert edge.anchor_reference is not None
    named = digest(record_bytes(made.nodes["frame"]))
    assert edge.anchor_reference.reference_sha256 == named == edge.to_sha256


def test_a_file_may_bear_the_name_of_a_node(tmp_path: Path) -> None:
    """Take a path for a path, also when a node has the same name, or the node itself has it."""
    draft = small()
    draft["nodes"]["frame"]["payload"]["text_sha256"] = {"$file": "frame"}
    draft["nodes"]["frame"]["payload"]["domain_choices_sha256"] = {"$file": "request"}
    path = written(tmp_path, draft)
    for name in ("frame", "request"):
        path.with_name(name).write_text(name)
    payload: Any = read_draft(path).nodes["frame"].payload
    assert payload.text_sha256 == digest("frame")
    assert payload.domain_choices_sha256 == digest("request")


def test_an_edge_may_lead_to_a_record_of_the_store(store: Path, tmp_path: Path) -> None:
    """Take the digest of a node that lies there, and nothing that the store does not hold."""
    first, second = small(), small()
    del first["nodes"]["request"]
    first["edges"] = []
    assert run("add", store, written(tmp_path / "first", first))[0] == 0
    frame = digest(record_bytes(study().nodes["frame"]))
    del second["nodes"]["frame"]
    second["nodes"]["request"]["payload"]["frame_sha256"] = frame
    second["edges"][0]["to"] = frame
    path = written(tmp_path / "second", second)
    empty = tmp_path / "empty"
    empty.mkdir()
    absent = [
        {"where": where, "reason": "absent_node", "about": frame}
        for where in ("edges.0", "nodes.request")
    ]
    assert run("add", empty, path) == (2, {"status": "findings", "findings": absent})
    assert held(empty) == {}
    assert run("add", store, path)[0] == 0
    assert validate_store(store).sound


def test_a_store_that_would_not_be_sound_takes_nothing(store: Path, tmp_path: Path) -> None:
    """Name the record of the draft at fault, and what it is about by the name that it has there."""
    made = study()
    draft = draft_of(made)
    lost = [one for one in draft["edges"] if one["edge_kind"] != "produces"]
    turned = {**lost[0], "from": lost[0]["to"], "to": lost[0]["from"]}
    assert lost[0]["edge_kind"] == "supersedes"
    code, report = run(
        "add",
        store,
        write_draft(tmp_path / "draft", made, {**draft, "edges": [*lost, turned]}),
    )
    assert (code, report["status"], held(store)) == (2, "findings", {})
    found = {(one["where"], one["reason"], one["about"]) for one in report["findings"]}
    assert found == {
        ("nodes.outcome", "no_producing_attempt", None),
        ("nodes.derived-outcome", "no_producing_attempt", None),
        ("edges.0", "edge_on_cycle", "supersedes"),
        (f"edges.{len(lost)}", "edge_on_cycle", "supersedes"),
    }
    twice = {
        **draft,
        "edges": [
            *draft["edges"],
            {
                **draft["edges"][0],
                "anchor_reference": {
                    "tier": "external_independent",
                    "reference_sha256": digest("a head"),
                },
            },
        ],
    }
    _, report = run("check", store, write_draft(tmp_path / "twice", made, twice))
    pair = {"edges.0", f"edges.{len(draft['edges'])}"}
    assert {one["reason"] for one in report["findings"]} == {"repeated_edge"}
    assert {one["where"] for one in report["findings"]} == pair
    assert {one["about"] for one in report["findings"]} == pair


def test_a_fault_of_the_store_itself_is_named_by_its_path(store: Path, tmp_path: Path) -> None:
    """Add nothing to a store with a fault, unless the draft is what it lacked."""
    made = study()
    outcome = made.nodes["outcome"]
    [produced] = [one for one in made.edges if one.edge_kind == "produces"][:1]
    made.events = []
    made.edges.remove(produced)
    made.lay(store)
    before = held(store)
    path = f"outcome_ref/{digest(record_bytes(outcome))}.json"
    lacking = {"where": path, "reason": "no_producing_attempt", "about": None}
    other = written(tmp_path / "other", {**small(), "edges": []})
    assert run("add", store, other) == (2, {"status": "findings", "findings": [lacking]})
    assert held(store) == before
    draft = small()
    edge = {
        "edge_kind": "produces",
        "from": produced.from_sha256,
        "to": produced.to_sha256,
        "anchor_reference": None,
    }
    whole = written(tmp_path / "whole", {**draft, "nodes": {}, "edges": [edge]})
    assert run("add", store, whole)[0] == 0
    assert validate_store(store).sound


def test_a_damaged_file_in_the_store_keeps_every_draft_out(store: Path, tmp_path: Path) -> None:
    """Name a file whose sidecar is gone and one that no store has, and write nothing."""
    whole = written(tmp_path, small())
    [frame] = [
        one for one in run("add", store, whole)[1]["entries"] if one["where"] == "nodes.frame"
    ]
    (store / f"{frame['path']}.sha256").unlink()
    (store / "notes.txt").write_text("Look here first.")
    before = held(store)
    later = written(tmp_path / "later", {**small(), "nodes": {}, "edges": []})
    findings = [
        {"where": "notes.txt", "reason": "unexpected_entry", "about": None},
        {"where": frame["path"], "reason": "missing_sidecar", "about": None},
    ]
    assert run("add", store, later) == (2, {"status": "findings", "findings": findings})
    assert held(store) == before


def test_a_grant_may_be_about_a_file_that_the_same_draft_archives(
    store: Path, tmp_path: Path
) -> None:
    """Count the files of the draft among what the store knows, and nothing that stays outside."""
    grant = draft_of(study())["nodes"]["grant"]
    grant["payload"]["artifact_sha256"] = {"$file": "scores.csv"}
    draft = {**small(), "nodes": {"grant": grant}, "edges": []}
    path = written(tmp_path, draft)
    path.with_name("scores.csv").write_text("1,0.5\n")
    unknown = {"where": "nodes.grant", "reason": "unknown_artefact", "about": digest("1,0.5\n")}
    assert run("add", store, path) == (2, {"status": "findings", "findings": [unknown]})
    path.write_text(json.dumps({**draft, "originals": ["scores.csv"]}))
    code, report = run("add", store, path)
    assert (code, [one["where"] for one in report["entries"]]) == (
        0,
        ["originals.0", "nodes.grant"],
    )
    assert validate_store(store).sound


def _changed(change: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    draft = small()
    change(draft)
    return draft


def _request(draft: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = draft["nodes"]["request"]["payload"]
    return payload


REFUSED: list[tuple[str, Callable[[dict[str, Any]], object], str, str]] = [
    ("another schema", lambda d: d.update(schema_id="x"), "wrong_schema", "draft"),
    ("a member too many", lambda d: d.update(more=1), "unexpected_field", "draft"),
    ("no edges", lambda d: d.pop("edges"), "missing_field", "draft"),
    ("nodes in a list", lambda d: d.update(nodes=[]), "wrong_type", "draft"),
    ("edges by name", lambda d: d.update(edges={}), "wrong_type", "draft"),
    ("one original", lambda d: d.update(originals="a"), "wrong_type", "draft"),
    ("a number as path", lambda d: d.update(originals=[1]), "wrong_type", "draft"),
    ("a path twice", lambda d: d.update(originals=["a", "a"]), "duplicate_member", "draft"),
    ("no role", lambda d: d["artifact_identity"].pop("author_role_id"), "missing_field", "draft"),
    (
        "a schema in the identity",
        lambda d: d["artifact_identity"].update(schema_id="x"),
        "unexpected_field",
        "draft",
    ),
    (
        "a role that is a name",
        lambda d: d["artifact_identity"].update(author_role_id="somebody"),
        "invalid_value",
        "nodes.frame",
    ),
    ("a node that is a text", lambda d: d["nodes"].update(a="b"), "wrong_type", "nodes.a"),
    (
        "a node with an identity",
        lambda d: d["nodes"]["frame"].update(artifact_identity={}),
        "unexpected_field",
        "nodes.frame",
    ),
    (
        "an unknown kind",
        lambda d: d["nodes"]["frame"].update(node_kind="idea"),
        "unknown_kind",
        "nodes.frame",
    ),
    (
        "a field of another kind",
        lambda d: _request(d).update(statement="It is damped."),
        "unexpected_field",
        "nodes.request",
    ),
    (
        "the same node twice",
        lambda d: d["nodes"].update(second=copy.deepcopy(d["nodes"]["frame"])),
        "repeated_record",
        "nodes.second",
    ),
    (
        "the same edge twice",
        lambda d: d["edges"].append(d["edges"][0]),
        "repeated_record",
        "edges.1",
    ),
    (
        "a name that nobody has",
        lambda d: _request(d).update(frame_sha256={"$record": "plan"}),
        "unknown_name",
        "nodes.request",
    ),
    (
        "a name in the place of a digest",
        lambda d: _request(d).update(frame_sha256="frame"),
        "invalid_value",
        "nodes.request",
    ),
    ("an end without a node", lambda d: d["edges"][0].update(to="plan"), "unknown_name", "edges.0"),
    ("an end that is a number", lambda d: d["edges"][0].update(to=7), "unknown_name", "edges.0"),
    (
        "an end with capital letters",
        lambda d: d["edges"][0].update(to="A" * 64),
        "unknown_name",
        "edges.0",
    ),
    (
        "an edge to itself",
        lambda d: d["edges"][0].update(to="request"),
        "edge_to_itself",
        "edges.0",
    ),
    ("an edge as a text", lambda d: d.update(edges=["requests"]), "wrong_type", "edges.0"),
    (
        "an unknown kind of edge",
        lambda d: d["edges"][0].update(edge_kind="likes"),
        "unknown_kind",
        "edges.0",
    ),
]


@pytest.mark.parametrize(
    ("change", "code", "where"),
    [one[1:] for one in REFUSED],
    ids=[one[0].replace(" ", "-") for one in REFUSED],
)
def test_what_is_wrong_with_a_draft_has_a_code_and_a_place(
    store: Path,
    tmp_path: Path,
    change: Callable[[dict[str, Any]], object],
    code: str,
    where: str,
) -> None:
    """Refuse the first fault, repeat none of the content and leave the store as it is."""
    path = written(tmp_path, _changed(change))
    exit_code, report = run("add", store, path)
    assert (exit_code, report["status"], report["code"]) == (2, "refused", code)
    assert report["where"] == where
    assert report.keys() == {"status", "code", "where", "detail"}
    with pytest.raises(DraftError) as refused:
        read_draft(path)
    assert str(refused.value) == f"{where}: {code}: {report['detail']}"
    assert held(store) == {}


@pytest.mark.parametrize(
    "reference",
    [
        {"$record": "frame", "$file": "plan.md"},
        {"$record": "frame", "version": "0.1"},
        {"$record": 1},
        {"$record": None},
        {"$node": "frame"},
        {"$": "frame"},
        {"$RECORD": "frame"},
    ],
)
def test_a_reference_has_one_known_form(
    store: Path, tmp_path: Path, reference: dict[str, Any]
) -> None:
    """Take no other object with a dollar sign for a reference, and none for content."""
    draft = small()
    _request(draft)["frame_sha256"] = reference
    _, report = run("check", store, written(tmp_path, draft))
    assert (report["code"], report["where"]) == ("invalid_reference", "nodes.request")


@pytest.mark.parametrize(
    "name", ["", "Frame", "a frame", "-frame", "f" * 64, "$frame", "rám", "a\n"]
)
def test_a_name_is_short_and_plain(store: Path, tmp_path: Path, name: str) -> None:
    """Refuse a name that a report could not show, or that could be a digest."""
    draft = small()
    draft["nodes"][name] = draft["nodes"].pop("frame")
    _, report = run("check", store, written(tmp_path, draft))
    assert (report["code"], report["where"]) == ("invalid_name", "draft")


@pytest.mark.parametrize("name", ["f" * 63, "0", "frame-0.1_b"])
def test_every_other_name_is_taken(store: Path, tmp_path: Path, name: str) -> None:
    """Take a name of digits, or one that is as long as allowed."""
    draft = small()
    draft["nodes"][name] = draft["nodes"].pop("frame")
    _request(draft)["frame_sha256"] = {"$record": name}
    draft["edges"][0]["to"] = name
    assert run("check", store, written(tmp_path, draft))[0] == 0


@pytest.mark.parametrize("length", [1, 2, 5])
def test_names_in_a_circle_are_found(store: Path, tmp_path: Path, length: int) -> None:
    """Refuse nodes that name each other round, because no digest can come first."""
    draft = small()
    chain = draft_of(study())["nodes"]["freeze"]
    for at in range(length):
        node = copy.deepcopy(chain)
        node["payload"]["frame_sha256"] = {"$record": "frame"}
        node["payload"]["previous_freeze_sha256"] = {"$record": f"freeze-{(at + 1) % length}"}
        draft["nodes"][f"freeze-{at}"] = node
    code, report = run("add", store, written(tmp_path, draft))
    assert (code, report["code"], report["where"]) == (2, "names_in_a_circle", "nodes.freeze-0")


@pytest.mark.parametrize(
    "path",
    [
        "",
        ".",
        "/etc/hostname",
        "../draft.json",
        "a/../plan.md",
        "a//plan.md",
        "./plan.md",
        "plan.md/",
        "a\0b",
    ],
)
def test_a_path_stays_below_the_folder_of_the_draft(store: Path, tmp_path: Path, path: str) -> None:
    """Refuse every path that leads out, and every second way to write one that does not."""
    folder = tmp_path / "draft"
    (folder / "a").mkdir(parents=True)
    for place in ("plan.md", "a/plan.md"):
        (folder / place).write_text("Measure it.")
    draft = small()
    draft["nodes"]["frame"]["payload"]["text_sha256"] = {"$file": path}
    _, report = run("add", store, written(tmp_path, draft))
    assert (report["code"], report["where"]) == ("path_outside", "nodes.frame")
    _, report = run("add", store, written(tmp_path, {**small(), "originals": [path]}))
    assert (report["code"], report["where"]) == ("path_outside", "originals.0")


def _link(folder: Path) -> None:
    (folder / "aside.md").write_text("Measure it.")
    (folder / "a/plan.md").symlink_to("../aside.md")


def _linked_folder(folder: Path) -> None:
    (folder / "aside").mkdir()
    (folder / "aside/plan.md").write_text("Measure it.")
    (folder / "a").rmdir()
    (folder / "a").symlink_to("aside")


def _file_as_folder(folder: Path) -> None:
    (folder / "a").rmdir()
    (folder / "a").write_text("no folder")


def _second_name(folder: Path) -> None:
    (folder / "aside.md").write_text("Measure it.")
    os.link(folder / "aside.md", folder / "a/plan.md")


def _pipe(folder: Path) -> None:
    os.mkfifo(folder / "a/plan.md")


@pytest.mark.parametrize(
    ("make", "code"),
    [
        (_link, "not_regular_file"),
        (_linked_folder, "not_a_folder"),
        (_file_as_folder, "not_a_folder"),
        (_second_name, "not_single_link"),
        (_pipe, "not_regular_file"),
    ],
)
def test_a_file_is_one_that_a_store_takes(
    store: Path, tmp_path: Path, make: Callable[[Path], None], code: str
) -> None:
    """Follow no link on the way to a file and read nothing that could change behind its name."""
    folder = tmp_path / "draft"
    (folder / "a").mkdir(parents=True)
    make(folder)
    code_, report = run("add", store, written(tmp_path, {**small(), "originals": ["a/plan.md"]}))
    assert (code_, report["status"], report["code"]) == (2, "refused", code)
    assert (report["where"], held(store)) == ("originals.0", {})


def test_a_canonical_form_needs_a_strict_document(store: Path, tmp_path: Path) -> None:
    """Refuse a number that could be written in two ways; the author then states the digest."""
    draft = small()
    draft["nodes"]["frame"]["payload"]["domain_choices_sha256"] = {"$canonical": "choices.json"}
    path = written(tmp_path, draft)
    path.with_name("choices.json").write_text('{"share": 0.5}')
    _, report = run("check", store, path)
    assert (report["code"], report["where"]) == ("float_not_allowed", "nodes.frame")


def test_what_is_not_there_is_unavailable(store: Path, tmp_path: Path) -> None:
    """Tell the draft, a file of it and the store from each other."""
    unavailable = {"status": "unavailable", "code": "file_unavailable"}
    absent = tmp_path / "absent"
    assert run("add", store, absent) == (3, {**unavailable, "where": "draft"})
    path = written(tmp_path, {**small(), "originals": ["plan.md"]})
    assert run("add", store, path) == (3, {**unavailable, "where": "originals.0"})
    with pytest.raises(DraftFileError):
        read_draft(path)
    path = written(tmp_path, small())
    assert run("add", absent, path) == (3, {"status": "unavailable", "code": "store_unavailable"})
    linked = tmp_path / "linked.json"
    linked.symlink_to(path)
    code, report = run("add", store, linked)
    assert (code, report["code"], report["where"]) == (2, "not_regular_file", "draft")
    path.write_text("{")
    code, report = run("add", store, path)
    assert (code, report["code"], report["where"]) == (2, "not_json", "draft")
    assert held(store) == {}


class _Moments:
    """Do something real once, at the moment when the program gives a file of the store its name.

    The interpreter tells it every call of the system. Coverage follows it only with the mark.
    """

    __cantrace__ = True

    def __init__(self) -> None:
        self.waiting: list[Callable[[], object]] = []

    def __call__(self, event: str, _arguments: object) -> None:
        """Look at one call, before it is made."""
        if event == "os.link" and self.waiting:
            self.waiting.pop()()


@pytest.fixture(scope="module")
def moments() -> _Moments:
    """Watch this process. Nothing can take such a watcher away again; without a task it does nothing."""
    made = _Moments()
    sys.addaudithook(made)
    return made


def test_a_file_that_changes_meanwhile_ends_the_command_there(
    store: Path, tmp_path: Path, moments: _Moments
) -> None:
    """Read a file again when its turn comes, and archive no other bytes than those of the check."""
    folder = tmp_path / "draft"
    folder.mkdir()
    for name in ("first", "second"):
        (folder / name).write_text(name)
    path = written(tmp_path, {**small(), "originals": ["first", "second"]})
    moments.waiting.append(lambda: (folder / "second").write_text("other"))
    code, report = run("add", store, path)
    [first] = report.pop("entries")
    refused = {"status": "refused", "code": "name_is_not_digest", "where": "originals.1"}
    assert (code, report) == (2, {**refused, "path": f"original/{digest('second')}"})
    assert (first["where"], first["state"]) == ("originals.0", "stored")
    assert held(store).keys() == {f"original/{digest('first')}{end}" for end in ("", ".sha256")}


def test_a_file_that_goes_away_meanwhile_ends_the_command_there(
    store: Path, tmp_path: Path, moments: _Moments
) -> None:
    """Say what had been written before, and that the rest could not be."""
    folder = tmp_path / "draft"
    folder.mkdir()
    for name in ("first", "second"):
        (folder / name).write_text(name)
    path = written(tmp_path, {**small(), "originals": ["first", "second"]})
    moments.waiting.append((folder / "second").unlink)
    code, report = run("add", store, path)
    assert [one["where"] for one in report.pop("entries")] == ["originals.0"]
    stopped = {"status": "unavailable", "code": "not_written", "where": "originals.1"}
    assert (code, report) == (3, stopped)


def test_the_usage(store: Path) -> None:
    """Print the two forms for help, and refuse every other invocation."""
    for arguments in (["--help"], ["-h"], ["check", "--help"], ["add", "-h"]):
        output = io.StringIO()
        assert main(arguments, output=output) == 0
        assert output.getvalue().startswith("usage: probantia-registry graph check STORE DRAFT\n")
    invalid = {"status": "invalid_invocation", "code": "invalid_arguments"}
    for wrong in (
        [],
        ["add"],
        ["add", store],
        ["take", store, "a"],
        ["add", store, "a", "b"],
        ["take", "-h"],
    ):
        assert run(*wrong) == (4, invalid)


def test_the_main_function_takes_the_arguments_and_the_output_of_its_process(
    store: Path, tmp_path: Path
) -> None:
    """Call it in a real process without an argument, as the entry point of a console script does."""
    called = subprocess.run(
        [
            sys.executable,
            "-c",
            "import probantia_registry.graph_command as m; raise SystemExit(m.main())",
            "check",
            str(store),
            str(written(tmp_path, small())),
        ],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert (called.returncode, called.stderr) == (0, "")
    assert json.loads(called.stdout)["status"] == "sound"


def test_the_received_bytes_are_those_of_the_study() -> None:
    """Hold the example of the tests to one archived file, so that no case passes on none."""
    assert study().originals == [RECEIVED]
