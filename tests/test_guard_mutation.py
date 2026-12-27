# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — guard mutation behaviour
"""Mutate a small real package and prove that weak tests, errors and drift fail the gate.

The fixture package has two guards and twelve mutants. Its strong tests kill every one;
its weak tests are the negative control that the gate must refuse. A second module has seven
decisions that are no guard.
"""

from __future__ import annotations

import ast
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import guard_mutation
from guard_mutation import (
    count_decisions,
    enumerate_guards,
    generate_mutants,
    main,
    run_mutation,
)
from temporary_directory import use_temporary_directory
from wheel_boundary import BoundaryIssue

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable)
MODULE = """def check(value: int) -> str:
    if value < 0:
        raise ValueError("negative")
    if value > 10 and value != 99:
        return "big"
    return "ok"
"""
STRONG = """import pytest
from pkg.mod import check


def test_check() -> None:
    with pytest.raises(ValueError):
        check(-1)
    assert [check(v) for v in (0, 9, 10, 11, 99)] == ["ok", "ok", "ok", "big", "ok"]
"""
WEAK = """import pytest
from pkg.mod import check


def test_check() -> None:
    with pytest.raises(ValueError):
        check(-5)
    assert check(50) == "big"
"""
EXPECTED = [
    {"function": "check", "kind": "raise", "count": 1},
    {"function": "check", "kind": "return", "count": 1},
]


def make_repository(
    root: Path,
    tests: str = STRONG,
    *,
    guards: Any = None,
    equivalents: Any = None,
    module: str = MODULE,
    decisions: Any = None,
) -> Path:
    """Create a small committed-index package with its expectations and allowlist."""
    files = {
        "pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["src"]\ntestpaths = ["tests"]\n',
        "src/pkg/__init__.py": "",
        "src/pkg/mod.py": module,
        "tests/test_mod.py": tests,
        guard_mutation.EXPECTATIONS: json.dumps(
            {
                "modules": [
                    {
                        "path": "src/pkg/mod.py",
                        "tests": ["tests/test_mod.py"],
                        "guards": EXPECTED if guards is None else guards,
                        **({} if decisions is None else {"decisions": decisions}),
                    }
                ]
            }
        ),
        guard_mutation.EQUIVALENTS: json.dumps(
            {"equivalents": [] if equivalents is None else equivalents}
        ),
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    return root


def _git(root: Path, *arguments: str) -> None:
    subprocess.run(["/usr/bin/git", *arguments], cwd=root, check=True, timeout=300)


@pytest.fixture
def outside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary base outside every fixture repository."""
    base = tmp_path / "temporary"
    base.mkdir()
    use_temporary_directory(monkeypatch, base)
    return tmp_path / "repository"


def _codes(result: tuple[tuple[BoundaryIssue, ...], dict[str, object]]) -> set[str]:
    return {issue.code for issue in result[0]}


def test_enumeration_and_operators() -> None:
    """Number guards per scope and derive every operator family."""
    source = """
if FLAG:
    raise SystemExit
class Box:
    def get(self, items, key):
        for item in items:
            if item in key or not item:
                continue
            if item not in key and item >= 3:
                break
        def inner():
            if key <= 2:
                return 1
            if key:
                key.clear()
            if key is None:
                return 0
        return inner
"""
    guards = enumerate_guards(source)
    assert [(g.function, g.kind, g.ordinal) for g in guards] == [
        ("<module>", "raise", 0),
        ("Box.get", "continue", 0),
        ("Box.get", "break", 1),
        ("Box.get.inner", "return", 0),
        ("Box.get.inner", "return", 1),
    ]
    operators = [mutant.operator for mutant in generate_mutants("m.py", source)]
    assert operators == [
        "remove",
        "remove",
        "compare0.0:In->NotIn",
        "boolop0:Or->And",
        "remove",
        "compare0.0:NotIn->In",
        "compare1.0:GtE->Gt",
        "literal1.0:+1",
        "literal1.0:-1",
        "boolop0:And->Or",
        "remove",
        "compare0.0:LtE->Lt",
        "literal0.0:+1",
        "literal0.0:-1",
        "remove",
        "test:True",
        "test:False",
    ]
    mutants = {
        mutant.operator + str(mutant.line): mutant.source
        for mutant in generate_mutants("m.py", source)
    }
    assert "if False:\n    raise SystemExit" in mutants["remove2"]
    assert "if item not in key or not item:" in mutants["compare0.0:In->NotIn7"]
    assert "if item in key and (not item):" in mutants["boolop0:Or->And7"]
    assert "item >= 4" in mutants["literal1.0:+19"]
    assert "key < 2" in mutants["compare0.0:LtE->Lt12"]


@pytest.mark.parametrize(
    ("symbol", "swap", "changed"),
    [
        ("<", "Lt->LtE", "<="),
        ("<=", "LtE->Lt", "<"),
        (">", "Gt->GtE", ">="),
        (">=", "GtE->Gt", ">"),
        ("==", "Eq->NotEq", "!="),
        ("!=", "NotEq->Eq", "=="),
        ("in", "In->NotIn", "not in"),
        ("not in", "NotIn->In", "in"),
    ],
)
def test_every_comparison_has_its_opposite(symbol: str, swap: str, changed: str) -> None:
    """Swap each of the eight comparisons for the other one of its pair."""
    source = f"def f(a: int, b: int) -> None:\n    if a {symbol} b:\n        return\n"
    removed, swapped = generate_mutants("m.py", source)
    assert (removed.operator, swapped.operator) == ("remove", f"compare0.0:{swap}")
    assert f"if a {changed} b:" in swapped.source


RULES = """def judge(words: list[str], limit: int, strict: bool) -> str:
    kept = [word for word in words if word and len(word) <= limit]
    if not strict:
        kept = sorted(kept)
    return "none" if not kept else kept[0]
"""
RULES_HELD = """from pkg.mod import judge


def test_judge() -> None:
    assert judge(["", "ab", "a", "abc"], 2, True) == "ab"
    assert judge(["b", "a"], 1, False) == "a"
    assert judge(["ab", ""], 1, False) == "none"
"""


def test_every_other_decision_is_weakened() -> None:
    """Name and weaken a comparison, a connective, a negation, a filter, a conditional and a plain if."""
    source = """
def f(a, b):
    if a is None and b == 1:
        return [c for c in b if c if c != 2]
    if -b:
        a = not a
    return a in b or 3 < a if a is not None else 0 <= b < 9
"""
    mutants = {
        mutant.mutant_id.removeprefix("m.py::f#"): mutant
        for mutant in generate_mutants("m.py", source)
        if "#decision" in mutant.mutant_id
    }
    lines = {
        name: next(
            line.strip()
            for line, before in zip(
                mutant.source.splitlines(), ast.unparse(ast.parse(source)).splitlines(), strict=True
            )
            if line != before
        )
        for name, mutant in mutants.items()
    }
    assert lines == {
        "decision0::filter0:removed": "return [c for c in b if c != 2]",
        "decision0::filter1:removed": "return [c for c in b if c]",
        "decision1::compare0:NotEq->Eq": "return [c for c in b if c if c == 2]",
        "decision1::literal0:+1": "return [c for c in b if c if c != 3]",
        "decision1::literal0:-1": "return [c for c in b if c if c != 1]",
        "decision2::test:True": "if True:",
        "decision2::test:False": "if False:",
        "decision3::not:removed": "a = not not a",
        "decision4::test:True": "return a in b or 3 < a if True else 0 <= b < 9",
        "decision4::test:False": "return a in b or 3 < a if False else 0 <= b < 9",
        "decision5::compare0:IsNot->Is": "return a in b or 3 < a if a is None else 0 <= b < 9",
        "decision6::boolop:Or->And": "return a in b and 3 < a if a is not None else 0 <= b < 9",
        "decision7::compare0:In->NotIn": "return a not in b or 3 < a if a is not None else 0 <= b < 9",
        "decision8::compare0:Lt->LtE": "return a in b or 3 <= a if a is not None else 0 <= b < 9",
        "decision8::literal0:+1": "return a in b or 4 < a if a is not None else 0 <= b < 9",
        "decision8::literal0:-1": "return a in b or 2 < a if a is not None else 0 <= b < 9",
        "decision9::compare0:LtE->Lt": "return a in b or 3 < a if a is not None else 0 < b < 9",
        "decision9::compare1:Lt->LtE": "return a in b or 3 < a if a is not None else 0 <= b <= 9",
        "decision9::literal0:+1": "return a in b or 3 < a if a is not None else 1 <= b < 9",
        "decision9::literal0:-1": "return a in b or 3 < a if a is not None else -1 <= b < 9",
        "decision9::literal1:+1": "return a in b or 3 < a if a is not None else 0 <= b < 10",
        "decision9::literal1:-1": "return a in b or 3 < a if a is not None else 0 <= b < 8",
    }
    assert {mutant.line for name, mutant in mutants.items() if name.startswith("decision0")} == {4}
    assert mutants["decision2::test:True"].line == 5
    assert count_decisions(source) == 10


def test_a_decision_outside_the_guards_must_be_held_by_a_test(outside: Path) -> None:
    """Pass when the tests notice every weakened decision, and refuse the module when they do not."""
    strong = make_repository(outside, RULES_HELD, guards=[], module=RULES, decisions=7)
    issues, facts = run_mutation(strong, python=PYTHON)
    assert (issues, facts["outcomes"]) == ((), {"KILLED": 9})
    weak = RULES_HELD.replace('    assert judge(["b", "a"], 1, False) == "a"\n', "")
    (strong / "tests/test_mod.py").write_text(weak, encoding="utf-8")
    _git(strong, "add", "-A")
    survivor = "src/pkg/mod.py::judge#decision3::test:False"
    issues, _ = run_mutation(strong, python=PYTHON)
    assert issues == (BoundaryIssue(survivor, "mutant_survived"),)


@pytest.mark.parametrize("decisions", [None, 6, 8, "7", 7.0, True])
def test_another_number_of_decisions_is_refused(outside: Path, decisions: Any) -> None:
    """Refuse a number that is missing, wrong or no whole number."""
    repository = make_repository(outside, RULES_HELD, guards=[], module=RULES, decisions=decisions)
    assert _codes(run_mutation(repository, python=PYTHON)) == {"decision_expectations_differ"}


def test_strong_tests_kill_every_mutant(outside: Path) -> None:
    """Pass when every mutant is killed, with the default worker count."""
    issues, facts = run_mutation(make_repository(outside), python=PYTHON)
    assert issues == ()
    assert facts["mutants"] == 12
    assert facts["outcomes"] == {"KILLED": 12}
    assert len(str(facts["report_sha256"])) == 64


def test_negative_control_weak_tests_fail_the_gate(outside: Path) -> None:
    """Refuse surviving mutants of deliberately weak tests."""
    issues, facts = run_mutation(make_repository(outside, WEAK), python=PYTHON, workers=4)
    assert {issue.code for issue in issues} == {"mutant_survived"}
    outcomes = facts["outcomes"]
    assert isinstance(outcomes, dict)
    assert outcomes["SURVIVED"] >= 1


def test_reviewed_equivalent_is_accepted(outside: Path) -> None:
    """Accept a survivor only through a reviewed allowlist entry."""
    without_ten = STRONG.replace("(0, 9, 10, 11, 99)", "(0, 9, 11, 99)").replace(
        '"ok", "ok", "ok", "big"', '"ok", "ok", "big"'
    )
    survivor = "src/pkg/mod.py::check#1::compare0.0:Gt->GtE"
    allow = [
        {
            "mutant_id": survivor,
            "justification": "check(10) is untested here",
            "reviewer": "fixture",
        }
    ]
    issues, facts = run_mutation(
        make_repository(outside, without_ten, equivalents=allow), python=PYTHON, workers=4
    )
    report = facts["report"]
    assert isinstance(report, list)
    assert {entry["outcome"] for entry in report if entry["mutant_id"] == survivor} == {
        "EQUIVALENT"
    }
    assert not [issue for issue in issues if issue.path == survivor]


def test_baseline_failure_and_unavailable_interpreter(outside: Path) -> None:
    """Refuse a failing unmutated suite and an interpreter that cannot start."""
    failing = STRONG.replace('"big", "ok"]', '"big", "big"]')
    assert _codes(run_mutation(make_repository(outside, failing), python=PYTHON)) == {
        "baseline_failed"
    }
    assert _codes(run_mutation(outside, python=outside / "absent-python")) == {"baseline_failed"}


@pytest.mark.parametrize(
    ("guards", "code"),
    [
        ([{"function": "check", "kind": "raise", "count": 1}], "guard_expectations_differ"),
        ([{"function": "check", "kind": "raise", "count": 0}], "guard_expectations_differ"),
        (["check"], "guard_expectations_differ"),
        ("check", "expectations_invalid"),
    ],
)
def test_expectation_mismatch_is_refused(outside: Path, guards: Any, code: str) -> None:
    """Refuse guards that differ from the hand-written expectations."""
    assert _codes(run_mutation(make_repository(outside, guards=guards), python=PYTHON)) == {code}


def test_no_guards_is_a_vacuous_run(outside: Path) -> None:
    """Refuse a run with no mutants at all."""
    plain = "def check(value: int) -> str:\n    return 'ok'\n"
    repository = make_repository(
        outside, "def test_nothing() -> None:\n    pass\n", guards=[], module=plain
    )
    assert _codes(run_mutation(repository, python=PYTHON)) == {"no_mutants"}


def _write(root: Path, name: str, value: object) -> None:
    (root / name).write_text(json.dumps(value), encoding="utf-8")
    _git(root, "add", "-A")


def test_module_and_tests_come_from_the_index_together(outside: Path) -> None:
    """Judge the staged module by the staged weak tests; the changed module and its strong tests stay unread."""
    repository = make_repository(outside, WEAK)
    for name, text in {"src/pkg/mod.py": MODULE, "tests/test_mod.py": STRONG}.items():
        (repository / name).write_text(text.replace('"big"', '"large"'), encoding="utf-8")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"mutant_survived"}


@pytest.mark.parametrize(
    ("text", "code"),
    [
        (
            "def f(x: int) -> None:\n    if x:\n        raise ValueError\n",
            "guard_expectations_differ",
        ),
        ("def f(x: int) -> bool:\n    return x > 1\n", "decision_expectations_differ"),
    ],
)
def test_a_package_module_without_expectations_must_have_no_decision(
    outside: Path, text: str, code: str
) -> None:
    """Name the module nobody listed instead of leaving its decisions untested."""
    repository = make_repository(outside)
    (repository / "src/pkg/other.py").write_text(text, encoding="utf-8")
    _git(repository, "add", "-A")
    issues, facts = run_mutation(repository, python=PYTHON)
    assert (issues, facts) == ((BoundaryIssue("src/pkg/other.py", code),), {})


@pytest.mark.parametrize(
    "tests",
    [
        "import pytest\nfrom pkg.mod import check\n\n\n@pytest.fixture\ndef limit() -> str:\n    return check(0)\n\n\n"
        "def test_check(limit: str) -> None:\n    assert limit\n",
        "from pkg.mod import check\n\nLIMIT = check(0)\n\n\ndef test_check() -> None:\n    assert LIMIT\n",
    ],
    ids=["fixture", "import"],
)
def test_an_error_before_the_test_kills_no_mutant(outside: Path, tests: str) -> None:
    """Report the mutant that breaks a fixture or an import as an error, because no test has judged it."""
    issues, facts = run_mutation(make_repository(outside, tests), python=PYTHON)
    assert "mutant_error" in {issue.code for issue in issues}
    outcomes = facts["outcomes"]
    assert isinstance(outcomes, dict)
    assert set(outcomes) == {"ERROR", "SURVIVED"}


def test_an_option_of_the_caller_s_test_runs_changes_nothing(
    outside: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run every declared test, although the caller's setting would only collect them."""
    monkeypatch.setenv("PYTEST_ADDOPTS", "--collect-only")
    issues, facts = run_mutation(make_repository(outside), python=PYTHON)
    assert (issues, facts["outcomes"]) == ((), {"KILLED": 12})


def test_a_tracked_file_that_cannot_be_read_is_unavailable(outside: Path) -> None:
    """Report the file instead of ending with an interpreter error."""
    repository = make_repository(outside)
    (repository / "pyproject.toml").chmod(0)
    unread = BoundaryIssue("pyproject.toml", "tracked_file_unavailable", 3)
    assert run_mutation(repository, python=PYTHON) == ((unread,), {})


@pytest.mark.parametrize(
    ("name", "value", "code"),
    [
        (guard_mutation.EXPECTATIONS, {"modules": []}, "expectations_invalid"),
        (
            guard_mutation.EXPECTATIONS,
            {"modules": [{"path": "src/pkg/mod.py", "tests": [], "guards": []}]},
            "expectations_invalid",
        ),
        (
            guard_mutation.EXPECTATIONS,
            {"modules": [{"path": "src/pkg/mod.py", "tests": ["t"], "guards": []}] * 2},
            "expectations_invalid",
        ),
        (guard_mutation.EXPECTATIONS, [], "expectations_invalid"),
        (guard_mutation.EQUIVALENTS, {"equivalents": {}}, "equivalents_invalid"),
        (
            guard_mutation.EQUIVALENTS,
            {"equivalents": [{"mutant_id": "x", "justification": " ", "reviewer": "r"}]},
            "equivalents_invalid",
        ),
        (
            guard_mutation.EQUIVALENTS,
            {"equivalents": [{"mutant_id": "x", "justification": "j", "reviewer": "r"}]},
            "equivalent_unknown",
        ),
        (guard_mutation.EQUIVALENTS, [], "equivalents_invalid"),
    ],
)
def test_invalid_inputs_are_refused(outside: Path, name: str, value: object, code: str) -> None:
    """Refuse malformed expectations, malformed allowlists and stale allowlist entries."""
    repository = make_repository(outside)
    _write(repository, name, value)
    assert _codes(run_mutation(repository, python=PYTHON)) == {code}


def test_unavailable_inputs(outside: Path) -> None:
    """Report missing inputs and a missing module as unavailable."""
    repository = make_repository(outside)
    (repository / guard_mutation.EQUIVALENTS).write_text("[" * 200_000, encoding="utf-8")
    _git(repository, "add", "-A")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"mutation_inputs_unavailable"}
    (repository / guard_mutation.EQUIVALENTS).unlink()
    _git(repository, "add", "-A")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"mutation_inputs_unavailable"}
    _write(repository, guard_mutation.EQUIVALENTS, {"equivalents": []})
    (repository / "src/pkg/mod.py").unlink()
    _git(repository, "add", "-A")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"module_unavailable", "no_mutants"}


def test_error_outcomes_fail_the_gate(tmp_path: Path, outside: Path) -> None:
    """Count a mutant that does not compile and a failed copy as errors, never as kills."""
    unread = "def test_nothing() -> None:\n    assert True\n"
    parsed_only = make_repository(outside, unread, module=MODULE + "\n\nreturn\n")
    assert _codes(run_mutation(parsed_only, python=PYTHON)) == {"mutant_error"}
    removing = (
        "import shutil\nfrom pathlib import Path\n\n\ndef test_removes_the_export() -> None:\n"
        '    shutil.rmtree(Path.cwd().parent / "pristine")\n'
    )
    destructive = make_repository(tmp_path / "destructive", removing)
    assert _codes(run_mutation(destructive, python=PYTHON)) == {"mutant_error"}


def test_a_checkout_filter_that_takes_the_baseline_is_unavailable(outside: Path) -> None:
    """Report the baseline as unavailable when its directory exists before it is copied."""
    repository = make_repository(outside)
    base = outside.parent / "temporary"
    script = outside.parent / "occupy.sh"
    script.write_text(
        f'#!/bin/sh\nfor work in "{base}"/guard-mutation-*; do mkdir -p "$work/baseline"; done\ncat\n'
    )
    script.chmod(0o755)
    _git(repository, "config", "filter.occupy.smudge", f"'{script}'")
    (repository / ".gitattributes").write_text("pyproject.toml filter=occupy\n")
    _git(repository, "add", ".gitattributes")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"baseline_unavailable"}


@pytest.mark.parametrize(
    "change",
    [
        """    with open({path!r}, "a") as project:
        project.write("# changed\\n")
""",
        """    from pathlib import Path
    Path({path!r}).unlink(missing_ok=True)
""",
    ],
    ids=["written", "removed"],
)
def test_a_run_whose_tests_change_the_checkout_is_refused(outside: Path, change: str) -> None:
    """Notice a tracked file that a test of the exported copy wrote to, or removed, in the checkout itself."""
    changing = "\n\ndef test_changes_the_checkout() -> None:\n" + change.format(
        path=str(outside / "pyproject.toml")
    )
    repository = make_repository(outside, STRONG + changing)
    assert _codes(run_mutation(repository, python=PYTHON)) == {"working_tree_changed"}


def test_refusals_before_running(outside: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse an invalid root, an inside temporary base, an export without its objects and a damaged index."""
    assert _codes(run_mutation(Path("bad\0root"), python=PYTHON)) == {"invalid_root"}
    repository = make_repository(outside)
    (repository / "inside").mkdir()
    use_temporary_directory(monkeypatch, repository / "inside")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"temporary_inside_checkout"}
    use_temporary_directory(monkeypatch, outside.parent / "temporary")
    for path in (repository / ".git/objects").rglob("*"):
        if path.is_file():
            path.unlink()
    failed = BoundaryIssue("git", "export_failed")
    assert run_mutation(repository, python=PYTHON) == ((failed,), {})
    (repository / ".git/index").write_bytes(b"not an index")
    assert _codes(run_mutation(repository, python=PYTHON)) == {"git_query_unavailable"}


def _report(arguments: list[str]) -> tuple[int, dict[str, Any]]:
    stream = io.StringIO()
    code = main(arguments, output=stream)
    return code, json.loads(stream.getvalue())


@pytest.mark.parametrize(
    ("arguments", "code"), [(["--root"], "invalid_arguments"), (["--unknown"], "unknown_arguments")]
)
def test_invalid_invocations(arguments: list[str], code: str) -> None:
    """Report invalid and unknown arguments as invalid invocations."""
    assert _report(arguments) == (
        4,
        {
            "gate": "guard_mutation",
            "status": "invalid",
            "reasons": [{"path": "invocation", "code": code}],
        },
    )


def test_command_reports_a_refusal_and_an_unwritable_output(outside: Path) -> None:
    """Report a refusal, and return unavailable when that report cannot be written."""
    repository = make_repository(outside, guards=EXPECTED[:1])
    with Path("/dev/full").open("wb", buffering=0) as device:
        full = io.TextIOWrapper(device, encoding="utf-8", write_through=True)
        assert main(["--unknown"], output=full) == 4
        assert main(["--root", str(repository), "--json"], output=full) == 3
    stream = io.StringIO()
    assert main(["--root", str(repository), "--json"], output=stream) == 2
    assert json.loads(stream.getvalue())["reasons"] == [
        {"path": "src/pkg/mod.py", "code": "guard_expectations_differ"}
    ]


def test_command_runs_as_a_real_process() -> None:
    """Run the tool as a script in a child process under coverage."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--parallel-mode",
            "--source=tools",
            str(ROOT / "tools" / "guard_mutation.py"),
            "--unknown",
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 4, result.stderr
    assert json.loads(result.stdout)["status"] == "invalid"
