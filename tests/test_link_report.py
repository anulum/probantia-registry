# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — external link report verdict tests
"""Judge what the external link checker wrote about links that failed.

The entries are those of lychee 0.25.0, recorded on 29 December 2026 from a local server that
gave each of these answers, with the addresses of real links put in. The check itself asks
outside sites and runs in its own hosted job, which ends with this command.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from link_report import FUNDING_PAGE, main

ROOT = Path(__file__).resolve().parents[1]
#: The targets of the external link check: what both share, the strict one and the hosted one.
TARGETS = ("link-checker", "link-check", "hosted-link-check")
FORBIDDEN: dict[str, object] = {"text": "Rejected status code: 403 Forbidden", "code": 403}
MISSING: dict[str, object] = {"text": "Rejected status code: 404 Not Found", "code": 404}
BROKEN: dict[str, object] = {"text": "Rejected status code: 500 Internal Server Error", "code": 500}
NO_SERVER: dict[str, object] = {
    "text": "Network error: Connection refused - server may be down or port blocked"
    " (error sending request for url (https://buymeacoffee.com/anulum))",
    "details": "Connection refused - server may be down or port blocked",
}
TIMEOUT: dict[str, object] = {"text": "Timeout", "details": "Request timed out"}


def _link(url: str, status: dict[str, object], line: int = 20) -> dict[str, object]:
    """Return one recorded entry of a failed link."""
    return {
        "url": url,
        "status": status,
        "span": {"line": line, "column": 1},
        "duration": {"secs": 0, "nanos": 250041409},
    }


def _report(*errors: dict[str, object], timeouts: tuple[dict[str, object], ...] = ()) -> Any:
    """Return a whole report of README.md with 29 answered and 36 skipped links beside the failed."""
    return {
        "total": 65 + len(errors) + len(timeouts),
        "unique": 43,
        "successful": 29,
        "unknown": 0,
        "unsupported": 0,
        "timeouts": len(timeouts),
        "redirects": 6,
        "remaps": 1,
        "excludes": 36,
        "errors": len(errors),
        "cached": 0,
        "success_map": {},
        "error_map": {"README.md": list(errors)} if errors else {},
        "timeout_map": {"README.md": list(timeouts)} if timeouts else {},
        "suggestion_map": {},
        "redirect_map": {},
        "excluded_map": {},
        "unsupported_map": {},
        "duration": {"secs": 3, "nanos": 600000000},
        "detailed_stats": False,
    }


def _judge(place: Path, document: object) -> tuple[int, dict[str, Any]]:
    text = document if isinstance(document, str) else json.dumps(document)
    (place / "report.json").write_bytes(text.encode())
    stream = io.StringIO()
    code = main(["--report", str(place / "report.json")], output=stream)
    result = json.loads(stream.getvalue())
    assert result.pop("gate") == "external_links"
    return code, result


def test_a_check_without_a_failed_link_passes(tmp_path: Path) -> None:
    """Pass when every link was answered, and name nothing as not verified."""
    assert _judge(tmp_path, _report()) == (
        0,
        {"status": "pass", "links": 65, "not_verified": [], "findings": []},
    )


def test_a_refusal_by_the_funding_page_is_named_as_not_verified(tmp_path: Path) -> None:
    """Pass with the place of the link in the verdict, so that the refusal stays visible."""
    code, result = _judge(tmp_path, _report(_link(FUNDING_PAGE, FORBIDDEN)))
    assert (code, result["status"], result["findings"]) == (0, "pass", [])
    assert result["not_verified"] == [
        {"path": "README.md", "line": 20, "url": FUNDING_PAGE, "answer": 403}
    ]


@pytest.mark.parametrize(("status", "answer"), [(MISSING, 404), (BROKEN, 500), (NO_SERVER, None)])
def test_every_other_failure_of_the_funding_page_is_refused(
    tmp_path: Path, status: dict[str, object], answer: int | None
) -> None:
    """Refuse a page that is gone, a server error and a server that does not answer."""
    code, result = _judge(tmp_path, _report(_link(FUNDING_PAGE, status)))
    assert (code, result["status"], result["not_verified"]) == (2, "refused", [])
    assert [link["answer"] for link in result["findings"]] == [answer]


def test_a_time_out_of_the_funding_page_is_refused(tmp_path: Path) -> None:
    """Refuse a page that does not answer in time, which the checker lists apart from the errors."""
    code, result = _judge(tmp_path, _report(timeouts=(_link(FUNDING_PAGE, TIMEOUT),)))
    assert (code, result["status"], result["not_verified"]) == (2, "refused", [])
    assert [link["url"] for link in result["findings"]] == [FUNDING_PAGE]


@pytest.mark.parametrize(
    "address",
    [
        "https://buymeacoffee.com/",
        "https://buymeacoffee.com/anulum/",
        "https://buymeacoffee.com/anulum?via=readme",
        "https://buymeacoffee.com/another",
        "http://buymeacoffee.com/anulum",
        "https://www.buymeacoffee.com/anulum",
        "https://github.com/sponsors/anulum",
    ],
)
def test_a_403_of_any_other_address_is_refused(tmp_path: Path, address: str) -> None:
    """Refuse it beside a refusal by the funding page, which does not excuse another link."""
    document = _report(_link(FUNDING_PAGE, FORBIDDEN), _link(address, FORBIDDEN, 21))
    code, result = _judge(tmp_path, document)
    assert (code, result["status"], len(result["not_verified"])) == (2, "refused", 1)
    assert result["findings"] == [{"path": "README.md", "line": 21, "url": address, "answer": 403}]


def _with(member: str, value: object) -> dict[str, Any]:
    """Return a report of one refusal by the funding page with one member replaced."""
    return {**_report(_link(FUNDING_PAGE, FORBIDDEN)), member: value}


@pytest.mark.parametrize(
    ("document", "reason"),
    [
        ("", "report_unreadable"),
        ("{", "report_unreadable"),
        ("[" * 200_000, "report_unreadable"),
        ("[]", "report_malformed"),
        ("{}", "report_malformed"),
        (_with("error_map", None), "report_malformed"),
        (_with("error_map", {"README.md": [{"url": FUNDING_PAGE}]}), "report_malformed"),
        ({**_report(), "total": 0, "successful": 0, "excludes": 0}, "no_link_was_checked"),
        (
            {**_with("successful", 0), "excludes": 65},
            "no_link_was_checked",
        ),
        ({**_report(), "successful": 0, "excludes": 65}, "no_link_was_checked"),
        ({**_report(), "successful": 0, "unsupported": 29}, "no_link_was_checked"),
        (_with("total", 67), "report_incomplete"),
        (_with("error_map", {}), "report_incomplete"),
        (_with("timeout_map", {"README.md": [_link(FUNDING_PAGE, TIMEOUT)]}), "report_incomplete"),
    ],
)
def test_a_report_that_is_not_whole_never_passes(
    tmp_path: Path, document: object, reason: str
) -> None:
    """End with 3 for a broken report and for one whose counters and lists disagree."""
    assert _judge(tmp_path, document) == (3, {"status": "unavailable", "reason": reason})


def test_no_report_and_one_that_is_too_large(tmp_path: Path) -> None:
    """End with 3 when the checker wrote no report and when the file is no report of this check."""
    place = tmp_path / "report.json"
    for reason in ("report_unreadable", "report_too_large"):
        stream = io.StringIO()
        assert main(["--report", str(place)], output=stream) == 3
        assert json.loads(stream.getvalue())["reason"] == reason
        with place.open("wb") as file:
            file.truncate(8_388_609)


def test_an_invalid_invocation_and_a_refused_output(tmp_path: Path) -> None:
    """End with 4 for arguments it does not know, and with 3 when the verdict cannot be written."""
    for arguments in ([], ["--report"], ["--report", "report.json", "--other"]):
        stream = io.StringIO()
        assert main(arguments, output=stream) == 4
        assert json.loads(stream.getvalue())["status"] == "invalid"
    (tmp_path / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    closed = io.StringIO()
    closed.close()
    assert main(["--report", str(tmp_path / "report.json")], output=closed) == 3


def test_the_hosted_run_opens_the_published_documentation() -> None:
    """Run the recipe's own line for the two addresses, and hand both to the checker beside the documents."""
    recipe = (ROOT / "Makefile").read_text(encoding="utf-8").split("\nhosted-link-check: ")[1]
    line = recipe.partition("\tsite=")[2].partition("; \\\n")[0]
    command = line.replace("$(PROJECT_ENVIRONMENT)/bin/python", sys.executable).replace("$$", "$")
    printed = subprocess.run(
        ["/bin/bash", "-euc", f'site={command}; echo "$site"'],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    ).stdout
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    start = f"https://anulum.github.io/{project['name']}/"
    assert printed.split() == [start, start + ".".join(project["version"].split(".")[:2]) + "/"]
    assert " -- $$documents $$site || test $$? -eq 2\n" in recipe


def test_only_the_hosted_run_makes_the_exception(tmp_path: Path) -> None:
    """Judge the report in the hosted target alone, by the command that target runs."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipes = {name: makefile.split(f"\n{name}: ")[1].split("\n\n")[0] for name in TARGETS}
    assert "link_report" not in recipes["link-check"] + recipes["link-checker"]
    command = "tools/link_report.py --report .tool-cache/link-check/report.json"
    assert recipes["hosted-link-check"].endswith(f"\n\t$(PROJECT_ENVIRONMENT)/bin/python {command}")
    asked = [
        line.partition("lychee --config lychee.toml ")[2].partition(" -- ")[0]
        for line in (recipes["link-check"] + "\n" + recipes["hosted-link-check"]).splitlines()
        if "--config" in line
    ]
    report = "--format json --output .tool-cache/link-check/report.json"
    assert asked == ["--no-progress", f"--no-progress {report}"]
    workflow = (ROOT / ".github/workflows/link-check.yml").read_text(encoding="utf-8")
    assert workflow.endswith("      run: make hosted-link-check\n")
    document = _report(_link(FUNDING_PAGE, MISSING))
    (tmp_path / "report.json").write_text(json.dumps(document), encoding="utf-8")
    measured = ["-m", "coverage", "run", "--parallel-mode", "--branch", "--source=tools"]
    completed = subprocess.run(
        [
            sys.executable,
            *measured,
            "tools/link_report.py",
            "--report",
            str(tmp_path / "report.json"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert (completed.returncode, completed.stderr) == (2, "")
    assert json.loads(completed.stdout)["findings"][0]["answer"] == 404
