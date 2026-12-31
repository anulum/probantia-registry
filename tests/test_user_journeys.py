# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — journeys of a user, a peer system, an author, a keeper of records, a visitor and a contributor
"""Follow six people from their first step to their last, with real commands, files, processes and HTTP.

A journey takes its commands from the page the person reads, so the page and the behaviour cannot drift apart. Every step
uses what the step before it left behind. Nothing comes from the network: files that the locked environment and the
checkout already hold take the place of the package index and of the tool downloads.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from urllib.request import urlopen

import probantia_admission
import pytest

from project_environment import environment_executable

ROOT = Path(__file__).resolve().parents[1]
ENVIRONMENT = ROOT / environment_executable("python").parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
IDENTITY = {
    "GIT_AUTHOR_NAME": "Journey",
    "GIT_AUTHOR_EMAIL": "journey@example.invalid",
    "GIT_COMMITTER_NAME": "Journey",
    "GIT_COMMITTER_EMAIL": "journey@example.invalid",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
}
#: What a second system runs: it knows the two documents and nothing of the package.
PEER = """
import json, sys
report, design = (json.load(open(name, encoding="utf-8")) for name in sys.argv[1:])
design["capabilities"] = [entry["capability_id"] for entry in design["capabilities"]]
pairs = {"repository": "repository_name", "public_remote": "public_remote", "lifecycle": "lifecycle",
         "evidence_maturity": "evidence_maturity", "capabilities": "capabilities", "claims": "claims",
         "qualified_owned_schema_ids": "qualified_owned_schema_ids",
         "planned_owned_schema_ids": "planned_owned_schema_ids"}
differing = sorted(name for name, source in pairs.items() if report[name] != design[source])
print(json.dumps(differing))
raise SystemExit(1 if differing else 0)
"""
#: What the keeper's own program does: it writes a hypothesis into the store, and a frame and the edge between them
#: into files that the printed command adds.
KEEPER = """
import json, pathlib
from probantia_admission.payload import Hypothesis, ProtocolFrame, ReplayCapsule
from probantia_admission.record import ArtifactIdentity, Edge, Node, record_bytes, record_sha256
from probantia_registry.store import Store
author = ArtifactIdentity("example-producer", "1.0.0", "0" * 40, "role-a1")
capsule = ReplayCapsule("wheelhouse", "3" * 64, 315532800, "1.0.0")
store = Store(pathlib.Path("records"))
idea = store.write_record(Node(author, Hypothesis("The mode is damped.", "One model.", "A review.")))
frame = Node(author, ProtocolFrame("0.1", "1" * 64, "2" * 64, (), capsule))
edge = Edge(author, "frames", idea.sha256, record_sha256(frame), None)
pathlib.Path("proposal.json").write_bytes(record_bytes(frame))
pathlib.Path("edge.json").write_bytes(record_bytes(edge))
print(json.dumps({"hypothesis": idea.sha256}))
"""

#: What the author's own program does: it writes the plan of an experiment and the draft of its records.
AUTHOR = """
import json, pathlib
pathlib.Path("plan.md").write_text("Drive the mode ten times.")
capsule = {"environment_kind": "wheelhouse", "environment_sha256": "3" * 64,
           "source_date_epoch": 315532800, "schema_version": "1.0.0"}
nodes = {
    "request": ("request", {"frame_sha256": {"$record": "frame"}, "question": "Is it damped?",
                            "requested_adapter": "sweep", "expected_result_type": "a ratio"}),
    "frame": ("protocol_frame", {"version": "0.1", "text_sha256": {"$file": "plan.md"},
                                 "domain_choices_sha256": "2" * 64, "verdict_sha256s": [],
                                 "replay_capsule": capsule}),
    "idea": ("hypothesis", {"statement": "The mode is damped.", "scope": "One model.",
                            "origin": "A review."}),
}
joins = [("frames", "idea", "frame"), ("requests", "request", "frame")]
draft = {
    "schema_id": "probantia_registry.graph_draft.v1",
    "artifact_identity": {"producer_distribution": "example-producer", "producer_version": "1.0.0",
                          "producer_commit_sha": "0" * 40, "author_role_id": "role-a1"},
    "nodes": {name: {"node_kind": kind, "payload": said} for name, (kind, said) in nodes.items()},
    "edges": [{"edge_kind": kind, "from": source, "to": target, "anchor_reference": None}
              for kind, source, target in joins],
    "originals": ["plan.md"],
}
pathlib.Path("draft.json").write_text(json.dumps(draft, indent=2))
"""


def _run(
    command: list[str], cwd: Path, environment: dict[str, str], *, expected: int = 0
) -> subprocess.CompletedProcess[str]:
    """Run one step to its end and hold it to the exit code the person would see."""
    completed = subprocess.run(
        command, cwd=cwd, env=environment, capture_output=True, text=True, check=False, timeout=900
    )
    assert completed.returncode == expected, completed.stdout + completed.stderr
    return completed


def _checkout(directory: Path) -> Path:
    """Return a checkout of this version with a history of its own."""
    _run(
        ["/usr/bin/git", "checkout-index", "--all", f"--prefix={directory}/"],
        ROOT,
        dict(os.environ),
    )
    environment = {"PATH": "/usr/bin:/bin", "HOME": str(directory.parent), **IDENTITY}
    for arguments in (["init", "--quiet", "--initial-branch=main"], ["add", "--all"]):
        _run(["/usr/bin/git", *arguments], directory, environment)
    _run(
        ["/usr/bin/git", "commit", "--quiet", "--message", "chore: this version"],
        directory,
        environment,
    )
    return directory


def _printed_commands(page: str, heading: str) -> list[str]:
    """Return the lines of the first code block under one heading of a page."""
    section = (ROOT / page).read_text(encoding="utf-8").partition(f"\n## {heading}\n")[2]
    block = re.search(r"^```\w+\n(.*?)^```$", section, re.S | re.M)
    assert block is not None
    return block[1].splitlines()


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str], str]:
    """Follow the installation of the tutorial; return the checkout, the user's variables and the printed report."""
    base = tmp_path_factory.mktemp("reader")
    checkout = _checkout(base / "checkout")
    own = base / "environment"
    _run(
        [str(ENVIRONMENT / "bin/python"), "-m", "venv", str(own)],
        base,
        {"PATH": "/usr/bin:/bin", "HOME": str(base)},
    )
    # The index would serve the build backend that pyproject.toml names, and the release of the record package; the environment of the tests holds the same files.
    packages = next((own / "lib").glob("python3.*/site-packages"))
    locked = next((ENVIRONMENT / "lib").glob("python3.*/site-packages"))
    shutil.copytree(locked / "poetry/core", packages / "poetry/core")
    records = Path(probantia_admission.__file__).parent
    shutil.copytree(records, packages / records.name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("poetry_core", "probantia_admission"):
        for metadata in locked.glob(f"{name}-*.dist-info"):
            shutil.copytree(metadata, packages / metadata.name)
    variables = {
        "PATH": f"{own / 'bin'}:/usr/bin:/bin",
        "HOME": str(base),
        "TMPDIR": str(base),
        "PIP_NO_INDEX": "1",
        # pip reads this variable the other way round: 0 is what the option --no-build-isolation does.
        "PIP_NO_BUILD_ISOLATION": "0",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    }
    printed = ""
    for line in _printed_commands("docs/tutorials/first-report.md", "Install the package"):
        printed = _run(["/bin/bash", "-c", line], checkout, variables).stdout
    return checkout, variables, printed


def test_a_reader_installs_the_package_as_the_tutorial_says(
    installed: tuple[Path, dict[str, str], str],
) -> None:
    """Get this version's report from the printed commands, from an installation outside the checkout."""
    checkout, variables, printed = installed
    report = json.loads(printed)
    assert (report["status"], report["distribution"], report["version"]) == (
        "described",
        PROJECT["name"],
        PROJECT["version"],
    )
    command = shutil.which(PROJECT["name"], path=variables["PATH"])
    assert command is not None and not Path(command).is_relative_to(checkout)


def test_a_peer_system_checks_the_report_it_is_handed(
    installed: tuple[Path, dict[str, str], str], tmp_path: Path
) -> None:
    """Hand the report over as a file; the other side agrees, and it names the field that was changed on the way."""
    checkout, variables, _ = installed
    sender, receiver = tmp_path / "sender", tmp_path / "receiver"
    sender.mkdir()
    receiver.mkdir()
    _run(["/bin/bash", "-c", f"{PROJECT['name']} describe > report.json"], sender, variables)
    shutil.copyfile(sender / "report.json", receiver / "report.json")
    design = _run(
        ["/usr/bin/git", "show", "HEAD:repository-domain.json"], checkout, variables
    ).stdout
    (receiver / "design.json").write_text(design, encoding="utf-8")
    peer = [sys.executable, "-I", "-c", PEER, "report.json", "design.json"]
    assert json.loads(_run(peer, receiver, {}).stdout) == []
    report = json.loads((receiver / "report.json").read_bytes())
    report["planned_owned_schema_ids"].append("one.more/1")
    (receiver / "report.json").write_text(json.dumps(report), encoding="utf-8")
    assert json.loads(_run(peer, receiver, {}, expected=1).stdout) == ["planned_owned_schema_ids"]


def test_an_author_writes_an_experiment_as_one_draft(
    installed: tuple[Path, dict[str, str], str], tmp_path: Path
) -> None:
    """Check and add the draft of an experiment by the README, then ask what became of it."""
    _, variables, _ = installed
    check, add = _printed_commands("README.md", "A graph in one draft")
    ask, _ = _printed_commands("README.md", "The questions")
    python = str(shutil.which("python", path=variables["PATH"]))
    (tmp_path / "records").mkdir()
    _run([python, "-I", "-c", AUTHOR], tmp_path, variables)

    def reported(line: str, expected: int) -> dict[str, Any]:
        ended = _run(["/bin/bash", "-c", line], tmp_path, variables, expected=expected)
        report: dict[str, Any] = json.loads(ended.stdout)
        return report

    checked, added = reported(check, 0), reported(add, 0)
    assert [one.pop("state") for one in checked["entries"]] == ["new"] * 6
    assert [one.pop("state") for one in added["entries"]] == ["stored"] * 6
    assert added == {**checked, "status": "added"}
    digests = {one["where"]: one["sha256"] for one in added["entries"]}
    lineage = reported(ask.replace("SHA256", digests["nodes.idea"]), 0)["answer"]["lineage"]
    assert [one["sha256"] for one in lineage["frames"]] == [digests["nodes.frame"]]
    assert (lineage["counts"]["requests"], lineage["counts"]["unanswered"]) == (1, 1)
    draft = json.loads((tmp_path / "draft.json").read_text())
    draft["nodes"]["request"]["payload"]["question"] = "Is it damped at night?"
    draft["edges"][1]["from"] = "frame"
    (tmp_path / "draft.json").write_text(json.dumps(draft))
    assert reported(add, 2)["where"] == "edges.1"
    assert reported(ask.replace("SHA256", digests["nodes.idea"]), 0)["answer"]["lineage"] == lineage


def test_a_keeper_of_records_finds_what_somebody_deleted(
    installed: tuple[Path, dict[str, str], str], tmp_path: Path
) -> None:
    """Write a store, commit it, then check and ask it by the README, before and after a deletion."""
    _, variables, _ = installed
    variables = {**variables, **IDENTITY}
    add, validate, check = _printed_commands("README.md", "The store")
    questions = _printed_commands("README.md", "The questions")

    def reported(line: str, expected: int) -> dict[str, Any]:
        ended = _run(["/bin/bash", "-c", line], tmp_path, variables, expected=expected)
        report: dict[str, Any] = json.loads(ended.stdout)
        return report

    def commit(message: str) -> None:
        for arguments in (["add", "--all"], ["commit", "--quiet", "--message", message]):
            _run(["/usr/bin/git", *arguments], tmp_path, variables)

    (tmp_path / "records").mkdir()
    _run(["/usr/bin/git", "init", "--quiet"], tmp_path, variables)
    python = str(shutil.which("python", path=variables["PATH"]))
    written = json.loads(_run([python, "-I", "-c", KEEPER], tmp_path, variables).stdout)
    frame, edge = reported(add, 0)["entries"]
    assert [one["state"] for one in (frame, edge)] == ["stored", "stored"]
    commit("records: a hypothesis and its frame")
    assert reported(validate, 0)["counts"]["nodes"] == 2
    assert reported(check, 0)["history"]["commits"] == 1
    ask, ask_at = (line.replace("SHA256", written["hypothesis"]) for line in questions)
    for line in (ask, ask_at):
        lineage = reported(line, 0)["answer"]["lineage"]
        assert [one["state"] for one in lineage["hypotheses"]] == ["framed"]
        assert [one["sha256"] for one in lineage["frames"]] == [frame["sha256"]]
    for name in (frame["path"], f"{frame['path']}.sha256"):
        (tmp_path / "records" / name).unlink()
    [finding] = reported(validate, 2)["findings"]
    assert finding == {
        "path": edge["path"],
        "reason": "absent_node",
        "about": frame["sha256"],
    }
    assert reported(ask, 2) == {"status": "findings", "findings": 1, "changes": 0}
    commit("records: tidy up")
    assert reported(ask_at, 2) == {"status": "findings", "findings": 0, "changes": 2}
    changes = reported(check, 2)["history"]["changes"]
    assert [(one["path"], one["reason"]) for one in changes] == [
        (frame["path"], "deleted"),
        (f"{frame['path']}.sha256", "deleted"),
    ]


class _Page(HTMLParser):
    """The links of one page by the text a visitor reads, and where the page sends them on its own."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.links: dict[str, str] = {}
        self.forward: str | None = None
        self.words: list[str] = []
        self._open: str | None = None
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Remember an open link and a refresh of the page."""
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self._open = values["href"]
        if tag == "meta" and values.get("http-equiv") == "refresh":
            self.forward = str(values.get("content")).partition("url=")[2]

    def handle_endtag(self, tag: str) -> None:
        """Close the open link."""
        if tag == "a":
            self._open = None

    def handle_data(self, data: str) -> None:
        """Take the words of the page and the text of the open link."""
        words = " ".join(data.split())
        if words:
            self.words.append(words)
            if self._open is not None:
                self.links.setdefault(words, self._open)


@pytest.fixture
def public_address(tmp_path: Path) -> Iterator[str]:
    """Publish this version into a branch as the site workflow does, and serve the branch under its public path."""
    remote = tmp_path / "remote.git"
    checkout = _checkout(tmp_path / "checkout")
    git = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), **IDENTITY}
    _run(["/usr/bin/git", "init", "--quiet", "--bare", str(remote)], tmp_path, git)
    _run(["/usr/bin/git", "remote", "add", "origin", str(remote)], checkout, git)
    _run(
        ["/usr/bin/make", "site", f"PROJECT_ENVIRONMENT={ENVIRONMENT}"],
        checkout,
        {**git, "LANG": "C.UTF-8"},
    )
    bundle = checkout / ".tool-cache/site-bundle/site.bundle"
    served = tmp_path / "host" / PROJECT["name"]
    _run(
        ["/usr/bin/git", "clone", "--quiet", "--branch", "gh-pages", str(bundle), str(served)],
        tmp_path,
        git,
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-u",
            "-m",
            "http.server",
            "--bind",
            "127.0.0.1",
            "--directory",
            str(served.parent),
            "0",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        assert server.stdout is not None
        port = re.search(r"port (\d+)", server.stdout.readline())
        assert port is not None
        yield f"http://127.0.0.1:{port[1]}/{PROJECT['name']}/"
    finally:
        server.terminate()
        server.communicate(timeout=300)


def test_a_visitor_reaches_every_page_from_the_public_address(public_address: str) -> None:
    """Open the public address, be sent to the newest version, and follow the navigation to the tutorial's reference."""

    def visit(address: str) -> tuple[str, _Page]:
        with urlopen(address, timeout=300) as answer:
            assert answer.status == 200
            return answer.url, _Page(answer.read().decode("utf-8"))

    address, page = visit(public_address)
    assert page.forward is not None
    address, page = visit(urljoin(address, page.forward))
    newest = address
    assert newest == public_address + "latest/"
    navigation = dict(page.links)
    for label in ("Tutorial", "describe reference"):
        address, page = visit(urljoin(address, page.links[label]))
    assert "DescriptorError" in " ".join(page.words)
    assert {"Architecture", "Contributing", "Reporting a concern"} <= set(navigation)
    for label, target in navigation.items():
        if "://" not in target:
            assert visit(urljoin(newest, target))[1].words, label
    with urlopen(public_address + "versions.json", timeout=300) as answer:
        versions: list[dict[str, Any]] = json.load(answer)
    assert [entry["version"] for entry in versions] == [PROJECT["version"].rpartition(".")[0]]


def test_a_contributor_is_stopped_by_two_faults_and_then_commits(tmp_path: Path) -> None:
    """Prepare a checkout as the guide says, commit a spelling and a subject fault, and commit once both are gone."""
    checkout = _checkout(tmp_path / "checkout")
    guide = " ".join((ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8").split())
    install = re.search(r"commit-message hooks with \.venv/bin/(pre-commit install)\.", guide)
    assert install is not None and "Run make native-tools before hooks" in guide
    # The guide's own setting for one environment that serves several checkouts.
    assert "set PROJECT_ENVIRONMENT to that environment's path" in guide
    variables = {
        "PATH": f"{ENVIRONMENT / 'bin'}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "TMPDIR": str(tmp_path),
        "LANG": "C.UTF-8",
        "PROJECT_ENVIRONMENT": str(ENVIRONMENT),
        "PRE_COMMIT_HOME": str(tmp_path / "pre-commit"),
        **IDENTITY,
    }
    # The downloads the guide's command would fetch; it checks every one of them again.
    shutil.copytree(
        ROOT / ".tool-cache/native-downloads", checkout / ".tool-cache/native-downloads"
    )
    _run(["/usr/bin/make", "native-tools"], checkout, variables)
    _run([str(ENVIRONMENT / "bin" / install[1].split()[0]), "install"], checkout, variables)
    page = checkout / "docs/tutorials/first-report.md"
    text = page.read_text(encoding="utf-8")

    def commit(sentence: str, subject: str, expected: int) -> tuple[list[str], str]:
        """Record one change and return the names of the checks that refused it and everything printed."""
        page.write_text(f"{text}\n{sentence}\n", encoding="utf-8")
        _run(["/usr/bin/git", "add", "docs/tutorials/first-report.md"], checkout, variables)
        done = _run(
            ["/usr/bin/git", "commit", "--message", subject], checkout, variables, expected=expected
        )
        printed = done.stdout + done.stderr
        return re.findall(r"^(.+?)\.+Failed$", printed, re.MULTILINE), printed

    head = ["/usr/bin/git", "rev-list", "--count", "HEAD"]
    refused, printed = commit(
        "The color of the report does not matter.", "docs: name the format", 1
    )
    assert refused == ["Prose style"], printed
    assert "'colour', not 'color'" in printed
    refused, printed = commit("The report is one line of JSON.", "name the format", 1)
    assert refused == ["Conventional commit subject"], printed
    assert _run(head, checkout, variables).stdout == "1\n"
    refused, printed = commit("The report is one line of JSON.", "docs: name the format", 0)
    assert refused == [], printed
    assert _run(head, checkout, variables).stdout == "2\n"
