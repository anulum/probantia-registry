# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — accessibility check contract tests
"""Drive the accessibility check with a scripted browser through every result, refusal and failure.

The script stands for Chrome only where a sound Chrome cannot give the answer: a crash, silence, a truncated or
contradictory result, a page that asked for a remote resource. The nearest real test is ``make accessibility``, which
the documentation workflow runs with the installed Chrome over every built page, after the installed Chrome has reported
both faults of the planted page.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import cast

import pytest

import check_accessibility
from check_accessibility import AXE, SITE, main, site_pages
from check_accessibility import check_accessibility as check

SOURCE = Path(__file__).resolve().parents[1]
BROWSER = """#!{python}
import json, sys
from pathlib import Path
from urllib.parse import unquote, urlparse
here = Path(__file__).resolve().parent
page = Path(unquote(urlparse(sys.argv[-1]).path))
with (here / "calls.jsonl").open("a") as calls:
    calls.write(json.dumps({{"argv": sys.argv[1:], "text": page.read_text(), "tmpdir": __import__("os").environ.get("TMPDIR")}}) + "\\n")
plan = json.loads((here / "plan.json").read_text())
step = plan.get(page.parent.name + "/" + page.name, plan["planted" if page.name == "planted.html" else "default"])
attempt = len([1 for line in (here / "calls.jsonl").read_text().splitlines() if json.loads(line)["argv"][-1] == sys.argv[-1]])
reply = step["replies"][min(attempt, len(step["replies"])) - 1]
sys.stdout.write("<html><body></body>" + (reply["comment"] or "") + "</html>")
sys.stderr.write(reply.get("stderr", ""))
sys.exit(reply.get("status", 0))
"""
PAGE = '<!doctype html><html lang="en"><head><title>t</title></head><body><main><h1>t</h1>{}</main></body></html>'


def _comment(
    remote: list[str] | None = None,
    violations: list[object] | None = None,
    unloaded: list[str] | None = None,
) -> str:
    document = {"remote": remote or [], "unloaded": unloaded or [], "violations": violations or []}
    return "<!--AXE-RESULT " + json.dumps(document).replace("-", "\\u002d") + "-->"


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Supply a built two-page site, the selected axe-core and a scripted browser that passes every page."""
    root = tmp_path / "checkout"
    site = root / SITE
    (site / "guide").mkdir(parents=True)
    (site / "guide/index.html").write_text(PAGE.format('<a href="/assets/x.css">x</a>'))
    (site / "404.html").write_text(
        PAGE.format(
            '<link rel="stylesheet" href="/probantia-registry/assets/x.css"><img src="//cdn.invalid/x.png" alt="x">'
            '<a href="/elsewhere/">x</a>'
        )
    )
    (root / AXE).parent.mkdir(parents=True)
    shutil.copyfile(SOURCE / AXE, root / AXE)
    browser = tmp_path / "browser" / "chrome"
    browser.parent.mkdir()
    browser.write_text(BROWSER.format(python=sys.executable))
    browser.chmod(0o755)
    _plan(browser.parent, {"default": {"replies": [{"comment": _comment()}]}})
    monkeypatch.setattr(check_accessibility, "CHROME", str(browser))
    return root


def _plan(directory: Path, plan: dict[str, object]) -> None:
    sound = _comment(
        unloaded=["absent.css"],
        violations=[{"id": "image-alt", "impact": "critical", "targets": ["img"]}],
    )
    planted = {"planted": {"replies": [{"comment": sound}]}}
    (directory / "plan.json").write_text(json.dumps(planted | plan))


def _browser() -> Path:
    return Path(check_accessibility.CHROME).parent


def _calls() -> list[dict[str, object]]:
    path = _browser() / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _codes(root: Path) -> tuple[int, set[str]]:
    report = check(root)
    return report.exit_code, {issue.code for issue in report.reasons}


def test_every_page_passing_is_a_pass_with_the_selected_command(checkout: Path) -> None:
    """Pass a clean site, instrument each page once, and block every host name in the browser."""
    report = check(checkout)
    assert report.as_dict() == {
        "gate": "accessibility",
        "scope": "built_documentation_site",
        "status": "pass",
        "pages": 2,
        "findings": [],
        "reasons": [],
    }
    calls = _calls()
    assert len(calls) == 3
    argv = cast(list[str], calls[0]["argv"])
    assert argv[-1].endswith("/planted.html")
    assert "--host-resolver-rules=MAP * ~NOTFOUND" in argv
    assert "--dump-dom" in argv
    texts = {Path(cast(list[str], call["argv"])[-1]).name: str(call["text"]) for call in calls}
    assert texts["404.html"].count('href="./assets/x.css"') == 1
    assert 'src="//cdn.invalid/x.png"' in texts["404.html"]
    assert 'href="/elsewhere/"' in texts["404.html"]
    assert 'href="/assets/x.css"' in texts["index.html"]
    assert all("axe.run(document" in text for text in texts.values())
    assert all(
        text.count("<head><script>" + check_accessibility.LISTENER) == 1 for text in texts.values()
    )
    assert (checkout / SITE / "404.html").read_text().count("axe.run") == 0


def test_a_violation_of_any_impact_is_refused_with_its_targets(checkout: Path) -> None:
    """Refuse a page with a violation and name the rule, the impact and the failing elements."""
    violations = [
        {"id": "image-alt", "impact": "critical", "targets": ["main > img", "p > img"]},
        {"id": "region", "impact": None, "targets": ["body"]},
    ]
    _plan(
        _browser(),
        {
            "default": {"replies": [{"comment": _comment()}]},
            "guide/index.html": {"replies": [{"comment": _comment(violations=violations)}]},
        },
    )
    report = check(checkout)
    assert (report.exit_code, {x.code for x in report.reasons}) == (2, {"accessibility_violation"})
    assert report.as_dict()["findings"] == [
        {
            "page": "guide/index.html",
            "rule": "image-alt",
            "impact": "critical",
            "targets": ["main > img", "p > img"],
        },
        {"page": "guide/index.html", "rule": "region", "impact": "unknown", "targets": ["body"]},
    ]


def test_a_page_that_asked_for_a_remote_resource_is_refused(checkout: Path) -> None:
    """Refuse a page whose load requested a remote resource, even though the browser could not reach it."""
    _plan(
        _browser(),
        {"default": {"replies": [{"comment": _comment(remote=["https://fonts.invalid/x.css"])}]}},
    )
    assert _codes(checkout) == (2, {"remote_request"})


def test_a_page_whose_stylesheet_did_not_load_is_refused(checkout: Path) -> None:
    """Refuse a page judged on browser defaults because its theme stylesheet did not load."""
    _plan(
        _browser(), {"default": {"replies": [{"comment": _comment(unloaded=["assets/theme.css"])}]}}
    )
    assert _codes(checkout) == (2, {"stylesheet_not_loaded"})


@pytest.mark.parametrize(
    ("unloaded", "rule"),
    [([], "image-alt"), (["absent.css"], "region")],
    ids=["stylesheet", "violation"],
)
def test_a_browser_that_misses_a_planted_fault_judges_no_page(
    checkout: Path, unloaded: list[str], rule: str
) -> None:
    """Report the check as unavailable, before any page, when a planted fault stays unseen."""
    missed = _comment(
        unloaded=unloaded, violations=[{"id": rule, "impact": "critical", "targets": ["img"]}]
    )
    _plan(
        _browser(),
        {
            "default": {"replies": [{"comment": _comment()}]},
            "planted": {"replies": [{"comment": missed}]},
        },
    )
    report = check(checkout)
    assert [(x.path, x.code, x.exit_code) for x in report.reasons] == [
        ("planted.html", "planted_fault_not_reported", 3)
    ]
    assert (report.pages, len(_calls())) == (0, 1)


def test_a_run_without_result_is_retried_then_unavailable(checkout: Path) -> None:
    """Retry a run that left no result, and never pass a page whose runs all left none."""
    _plan(_browser(), {"default": {"replies": [{"comment": None}, {"comment": _comment()}]}})
    assert _codes(checkout) == (0, set())
    assert len(_calls()) == 5
    (_browser() / "calls.jsonl").unlink()
    _plan(_browser(), {"default": {"replies": [{"comment": "<!--AXE-ERROR-->"}]}})
    assert _codes(checkout) == (3, {"axe_without_result"})
    assert len(_calls()) == 1 + 2 * check_accessibility.ATTEMPTS


@pytest.mark.parametrize(
    "comment",
    [
        "<!--AXE-RESULT {-->",
        "<!--AXE-RESULT []-->",
        "<!--AXE-RESULT " + json.dumps({"remote": {}, "unloaded": [], "violations": []}) + "-->",
        "<!--AXE-RESULT " + json.dumps({"remote": [], "unloaded": {}, "violations": []}) + "-->",
        "<!--AXE-RESULT " + json.dumps({"remote": [], "unloaded": [], "violations": [5]}) + "-->",
        "<!--AXE-RESULT "
        + json.dumps({"remote": [], "unloaded": [], "violations": [{"id": 5, "targets": []}]})
        + "-->",
        "<!--AXE-RESULT "
        + json.dumps({"remote": [], "unloaded": [], "violations": [{"id": "x", "targets": "body"}]})
        + "-->",
    ],
    ids=[
        "not-json",
        "not-object",
        "remote-shape",
        "unloaded-shape",
        "violation-shape",
        "id-shape",
        "targets-shape",
    ],
)
def test_a_result_without_the_selected_shape_is_refused(checkout: Path, comment: str) -> None:
    """Refuse a malformed or wrongly typed result."""
    _plan(_browser(), {"default": {"replies": [{"comment": comment}]}})
    assert _codes(checkout) == (2, {"axe_result_not_selected"})


def test_a_missing_or_failing_browser_is_unavailable(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report a browser that fails or does not start as unavailable."""
    _plan(
        _browser(),
        {
            "default": {
                "replies": [
                    {"comment": None, "status": 1, "stderr": "#" * 5000 + "No usable sandbox"}
                ]
            }
        },
    )
    assert _codes(checkout) == (3, {"browser_failed"})
    monkeypatch.setattr(check_accessibility, "CHROME", str(_browser() / "absent"))
    assert _codes(checkout) == (3, {"browser_unavailable"})


@pytest.mark.parametrize(
    ("mutation", "code", "exit_code"),
    [
        ("missing", "axe_unavailable", 3),
        ("link", "axe_link_refused", 2),
        ("changed", "axe_not_selected", 2),
    ],
)
def test_only_the_selected_axe_core_is_used(
    checkout: Path, mutation: str, code: str, exit_code: int
) -> None:
    """Refuse a missing, linked or changed axe-core before any page is rendered."""
    axe = checkout / AXE
    data = axe.read_bytes()
    axe.unlink()
    if mutation == "link":
        axe.symlink_to(SOURCE / AXE)
    elif mutation == "changed":
        axe.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    assert _codes(checkout) == (exit_code, {code})
    assert _calls() == []


def test_an_unusable_site_is_refused_or_unavailable(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse an empty or oversized site, and report a missing or linked one as unavailable."""
    site = checkout / SITE
    monkeypatch.setattr(check_accessibility, "MAX_PAGES", 1)
    assert _codes(checkout) == (2, {"site_too_large"})
    shutil.rmtree(site)
    site.mkdir()
    assert site_pages(site) == check_accessibility.AccessibilityIssue(SITE, "site_without_pages")
    site.rmdir()
    assert _codes(checkout) == (3, {"site_unavailable"})
    (tmp_path / "elsewhere").mkdir()
    site.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    assert _codes(checkout) == (3, {"site_unavailable"})


def test_unusable_pages_are_refused_and_the_others_still_checked(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse a linked page, a page without a single head or body end and an oversized page."""
    site = checkout / SITE
    (site / "linked.html").symlink_to(site / "404.html")
    (site / "bodiless.html").write_text("<html><head></head></html>")
    (site / "headless.html").write_text("<html><body></body></html>")
    report = check(checkout)
    assert {(x.path, x.code) for x in report.reasons} == {
        ("linked.html", "page_link_refused"),
        ("bodiless.html", "page_without_single_body_end"),
        ("headless.html", "page_without_single_head_start"),
    }
    assert len(_calls()) == 3
    monkeypatch.setattr(check_accessibility, "MAX_PAGE_BYTES", 10)
    assert "page_too_large" in _codes(checkout)[1]


def test_the_command_line_entry_point_reports_through_the_process_status(tmp_path: Path) -> None:
    """Run the tool as a script, as the Make target does: a root without axe-core is unavailable."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            "--branch",
            "--source=tools",
            str(SOURCE / "tools/check_accessibility.py"),
            "--root",
            str(tmp_path),
            "--json",
        ],
        cwd=SOURCE,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 3, result.stderr
    assert json.loads(result.stdout)["reasons"] == [{"path": AXE, "code": "axe_unavailable"}]


def test_public_cli_results_and_report_failures(checkout: Path, tmp_path: Path) -> None:
    """Exercise JSON and plain reports, parsing results and unusable report streams."""
    output = io.StringIO()
    assert main(["--root", str(checkout), "--json"], stdout=output) == 0
    assert json.loads(output.getvalue())["pages"] == 2
    plain = io.StringIO()
    assert main(["--root", str(checkout)], stdout=plain) == 0
    assert plain.getvalue() == "Accessibility of the built documentation: pass\n"
    assert main(["--help"], stdout=io.StringIO()) == 0
    assert main(["--unknown"], stdout=io.StringIO()) == 4
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(checkout)], stdout=closed) == 3
    file = tmp_path / "readonly"
    file.write_text("preserved")
    with file.open() as readonly:
        assert main(["--root", str(checkout)], stdout=readonly) == 3


@pytest.mark.parametrize("value", ["bad\0root", "\ud800"])
def test_an_invalid_root_is_refused_before_any_page(value: str) -> None:
    """Classify an unusable root as an invalid invocation."""
    assert check(Path(value)).as_dict()["reasons"] == [
        {"path": "invocation", "code": "invalid_root"}
    ]
    assert main(["--root", value, "--json"], stdout=io.StringIO()) == 4


def test_a_failing_browser_reports_its_status_and_the_end_of_its_error(
    checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Write the browser's exit status and the last bytes of its standard error, never the whole stream."""
    _plan(
        _browser(),
        {
            "default": {
                "replies": [
                    {"comment": None, "status": 133, "stderr": "#" * 5000 + "No usable sandbox"}
                ]
            }
        },
    )
    assert _codes(checkout) == (3, {"browser_failed"})
    reported = capsys.readouterr().err
    blocks = reported.split("the browser exited with status 133")[1:]
    assert len(blocks) == 2  # one report per page of the fixture site
    assert all(0 < block.count("#") <= check_accessibility.DIAGNOSTIC_BYTES for block in blocks)
    assert all("No usable sandbox" in block for block in blocks)


def test_the_browser_profile_stays_under_the_unix_socket_limit(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep Chrome's singleton socket path short even when the temporary directory is deep, as on a CI runner."""
    deep = tmp_path / ("d" * 60) / ("e" * 60)
    deep.mkdir(parents=True)
    short = tmp_path.parent / "rt"
    short.mkdir(exist_ok=True)
    monkeypatch.setattr(tempfile, "tempdir", str(deep))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    base = check_accessibility.profile_base()
    assert base is not None
    assert (
        len(str(base)) + check_accessibility.PROFILE_SUFFIX <= check_accessibility.SOCKET_PATH_LIMIT
    )
    assert _codes(checkout) == (0, set())
    profiles = [cast(list[str], call["argv"]) for call in _calls()]
    assert profiles
    for argv in profiles:
        profile = next(
            a.removeprefix("--user-data-dir=") for a in argv if a.startswith("--user-data-dir=")
        )
        assert not profile.startswith(str(deep))
        socket = str(Path(profile).parent) + "/.org.chromium.Chromium.123456/SingletonSocket"
        assert len(socket.encode()) <= check_accessibility.SOCKET_PATH_LIMIT
    assert all(
        call["tmpdir"]
        == str(
            Path(
                next(
                    a.removeprefix("--user-data-dir=")
                    for a in cast(list[str], call["argv"])
                    if a.startswith("--user-data-dir=")
                )
            ).parent
        )
        for call in _calls()
    )


def test_without_a_runtime_directory_the_profile_falls_back_to_the_system_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Use the platform's temporary directory when TMPDIR is too deep and no user runtime directory is set."""
    deep = tmp_path / ("d" * 60) / ("e" * 60)
    deep.mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(deep))
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    system = check_accessibility.system_temporary_directory()
    assert check_accessibility.profile_base() == system
    assert not str(system).startswith(str(deep))
    assert tempfile.tempdir == str(deep)  # the caller's choice is restored


def test_no_short_profile_base_is_unavailable(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report the check as unavailable, before any browser run, when no base keeps the socket path short."""
    monkeypatch.setattr(check_accessibility, "SOCKET_PATH_LIMIT", 10)
    assert check_accessibility.profile_base() is None
    assert _codes(checkout) == (3, {"profile_path_too_long"})
    assert _calls() == []
