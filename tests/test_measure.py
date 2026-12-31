# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — report of the timing program
"""Check that the timing program times equal work and reports where its figures come from."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from command_runner import run_child
from measure import (
    CPU_INFORMATION,
    HYPOTHESES,
    RECORDS,
    REQUESTS,
    Operation,
    fill_order,
    fill_store,
    first_value,
    main,
    measure,
    operations,
    order_operations,
    revision,
    store_operations,
    summary,
)
from probantia_registry import __version__
from probantia_registry.chronology import chronology
from probantia_registry.records import read_records
from probantia_registry.validation import StoreReport

ROOT = Path(__file__).resolve().parents[1]
FEW = ["--warm-up", "1", "--samples", "4", "--rounds", "2"]


def test_both_implementations_do_the_same_work(tmp_path: Path) -> None:
    """Return the same value and the same bytes from both implementations of every document."""
    rows = operations(tmp_path)
    drafts = 4 * len(RECORDS) + 2 * len(REQUESTS)
    assert len(rows) == drafts + 4 * len(HYPOTHESES) + 2
    assert {row.name for row in rows[4 * len(RECORDS) : drafts]} == {"resolve"}
    assert {row.name for row in rows[drafts:]} == {"validate", "ask", "order"}
    assert len({(row.name, row.implementation, row.document_bytes) for row in rows}) == len(rows)
    rows = rows[:drafts]
    for package, standard in zip(rows[::2], rows[1::2], strict=True):
        assert (package.name, package.document_bytes) == (standard.name, standard.document_bytes)
        assert (package.implementation, standard.implementation) == ("package", "standard library")
        assert package.call() == standard.call()


def test_a_whole_sound_store_is_checked(tmp_path: Path) -> None:
    """Time a check that finds nothing beside the digests of the same files, and a question by both ways."""
    for hypotheses in HYPOTHESES:
        root = tmp_path / str(hypotheses)
        root.mkdir()
        fill_store(root, hypotheses)
        package, standard, *asked = store_operations(root)
        assert package.call() == StoreReport(hypotheses + 1, hypotheses, 0, 0, 0, ())
        files = sorted(path for path in root.rglob("*") if path.is_file())
        read = [hashlib.sha256(path.read_bytes()).digest() for path in files]
        assert standard.call() == read and len(read) == 2 * (2 * hypotheses + 1)
        size = sum(path.stat().st_size for path in files)
        assert package.document_bytes == standard.document_bytes == size
        hypothesis_names = sorted(path.stem for path in root.glob("hypothesis/*.json"))
        assert [one.call() for one in asked] == [tuple(hypothesis_names)] * 2
        assert len(hypothesis_names) == hypotheses


def test_an_order_is_derived_and_its_proof_followed(tmp_path: Path) -> None:
    """Time a registration that a log covers: resolved by the package, and led to its root by both."""
    forecast, trust = fill_order(tmp_path)
    found = chronology(read_records(tmp_path), forecast, trust)
    assert (found.opening, found.anchor_tier) == (
        "sealed_until_after_registration",
        "external_independent",
    )
    root = tmp_path.with_name("order")
    root.mkdir()
    rows = order_operations(root)
    assert [row.implementation for row in rows] == ["package", "standard library"]
    assert [row.call() for row in rows] == [True, True]
    size = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    assert [row.document_bytes for row in rows] == [size, size]


def test_every_call_is_made_and_only_the_kept_ones_are_timed() -> None:
    """Let the first two calls of each round return at once and every other one last a millisecond."""
    calls = 0

    def call() -> None:
        nonlocal calls
        calls += 1
        if calls % 5 not in (1, 2):
            time.sleep(0.001)

    row = measure(Operation("read", "package", 7, call), warm_up=2, samples=3, rounds=4)
    assert calls == 4 * (2 + 3)
    least = row["minimum_ns"]
    assert isinstance(least, int) and least >= 1_000_000
    assert (row["operation"], row["document_bytes"]) == ("read", 7)


def test_the_summary_of_known_samples() -> None:
    """Compute each figure of a hundred and one known samples in two rounds."""
    values = list(range(0, 1010, 10))
    assert summary([values[:51], values[51:]]) == {
        "minimum_ns": 0,
        "p50_ns": 500,
        "p95_ns": 950,
        "p99_ns": 990,
        "mean_ns": 500,
        "mean_standard_uncertainty_ns": 252.5,
        "maximum_ns": 1000,
        "calls_per_second": 2_000_000.0,
        "round_p50_ns": [250, 755],
    }


def test_the_report_names_its_origin(tmp_path: Path) -> None:
    """Write a real report with the command, the commit, the machine, the settings and every row."""
    output = tmp_path / "report.json"
    started = datetime.now(UTC).replace(microsecond=0)
    assert main(["--output", str(output), *FEW]) == 0
    report: dict[str, Any] = json.loads(output.read_text(encoding="utf-8"))
    assert {name: report[name] for name in ("commit", "modified")} == revision(ROOT)
    assert started <= datetime.fromisoformat(report["measured_at"]) <= datetime.now(UTC)
    assert report["command"] == ["benchmarks/measure.py", "--output", str(output), *FEW]
    assert report["package_version"] == __version__
    assert report["settings"] == {"warm_up": 1, "samples": 4, "rounds": 2}
    machine = report["machine"]
    assert machine["isolated"] is False
    assert machine["cpu_model"] == first_value(CPU_INFORMATION, "model name")
    assert machine["processors"] and machine["platform"] and machine["architecture"]
    assert machine["python"].startswith("CPython 3.")
    assert len(machine["load_before"]) == len(machine["load_after"]) == 3
    assert len(report["rows"]) == 4 * len(RECORDS) + 2 * len(REQUESTS) + 4 * len(HYPOTHESES) + 2
    for row in report["rows"]:
        order = ["minimum_ns", "p50_ns", "p95_ns", "p99_ns", "maximum_ns"]
        figures = [row[name] for name in order]
        assert figures == sorted(figures) and figures[0] > 0
        assert len(row["round_p50_ns"]) == 2
        assert 0 <= row["mean_standard_uncertainty_ns"] <= row["maximum_ns"]


@pytest.mark.parametrize("arguments", [["--samples", "1"], ["--rounds", "1"], ["--warm-up", "-1"]])
def test_counts_that_give_no_summary_are_refused(
    tmp_path: Path, arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse the invocation and write no report."""
    output = tmp_path / "report.json"
    with pytest.raises(SystemExit) as stopped:
        main(["--output", str(output), *arguments])
    assert stopped.value.code == 2
    assert "at least two samples" in capsys.readouterr().err
    assert not output.exists()


def test_a_report_that_cannot_be_written_ends_with_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Name the reason and end with 3 for a full device and for a directory that is not there."""
    for output in (Path("/dev/full"), tmp_path / "absent/report.json"):
        with pytest.raises(SystemExit) as stopped:
            main(["--output", str(output), *FEW])
        assert stopped.value.code == 3
        assert capsys.readouterr().err.endswith(": the report cannot be written\n")


def test_a_fact_the_machine_does_not_offer_stays_absent(tmp_path: Path) -> None:
    """Return None for a missing file, an empty file and a missing field, and else the first value."""
    source = tmp_path / "cpuinfo"
    assert first_value(source) is None
    source.write_bytes(b"")
    assert first_value(source) is None
    source.write_bytes(b"processor : 0\nmodel name\t: Example 1 @ 2:1\nmodel name\t: Example 2\n")
    assert first_value(source) == "processor : 0"
    assert first_value(source, "model name") == "Example 1 @ 2:1"
    assert first_value(source, "governor") is None


def test_the_revision_follows_the_checkout(tmp_path: Path) -> None:
    """Name the commit, notice a changed tracked file and claim nothing that Git does not answer."""
    environment = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "GIT_CONFIG_GLOBAL": "/dev/null",
    }

    def git(*arguments: str) -> str:
        code, output = run_child(
            ("/usr/bin/git", *arguments), cwd=checkout, timeout=300, environment=environment
        )
        assert code == 0
        return output.decode("utf-8").strip()

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    git("init", "--quiet")
    (checkout / "file").write_bytes(b"one\n")
    git("add", "file")
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
    git(*identity, "commit", "--quiet", "--message", "one")
    head = git("rev-parse", "HEAD")
    assert revision(checkout) == {"commit": head, "modified": False}
    (checkout / "untracked").write_bytes(b"")
    assert revision(checkout) == {"commit": head, "modified": False}
    (checkout / "file").write_bytes(b"two\n")
    assert revision(checkout) == {"commit": head, "modified": True}
    (checkout / ".git/index").write_bytes(b"no index\n")
    assert revision(checkout) == {"commit": head, "modified": None}
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_bytes(b"no repository\n")
    assert revision(broken) == {"commit": None, "modified": None}
    assert revision(tmp_path / "absent") == {"commit": None, "modified": None}


def test_the_program_runs_as_a_script(tmp_path: Path) -> None:
    """Exit zero when the file itself is run, with the search path the make target gives it."""
    output = tmp_path / "report.json"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=benchmarks",
            "benchmarks/measure.py",
            "--output",
            str(output),
            *FEW,
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src:tools"},
        capture_output=True,
        check=False,
        timeout=300,
    )
    assert completed.returncode == 0, completed.stderr
    assert output.is_file()
