# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — accessibility check contract tests
"""Drive the accessibility check with the installed Chrome through every result, refusal and failure.

Every page is a real page and every result is what the browser and the vendored axe-core made of it; a page that must
leave no result, or a wrong one, changes the functions of its own window, as a faulty page would. The tests need the
browser the check needs, so they fail where none is installed.
"""

from __future__ import annotations

import http.client
import io
import json
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

import check_accessibility
from check_accessibility import (
    ATTEMPTS,
    AXE,
    DIAGNOSTIC_BYTES,
    LISTENER,
    MAX_PAGE_BYTES,
    MAX_PAGES,
    SITE,
    AccessibilityIssue,
    AccessibilityReport,
    check_page,
    check_planted,
    instrument,
    main,
    profile_base,
    site_pages,
    system_temporary_directory,
)
from check_accessibility import check_accessibility as check
from documentation_policy import SITE_PATH
from temporary_directory import use_temporary_directory

SOURCE = Path(__file__).resolve().parents[1]
MARK = "0123456789abcdef"
PIXEL = "data:image/gif;base64,R0lGODlhAQABAAAAACw="


def _page(body: str = "", head: str = "") -> str:
    return (
        f'<!doctype html><html lang="en"><head><title>t</title>{head}</head>'
        f"<body><main><h1>t</h1>{body}</main></body></html>"
    )


def _writing(result: str) -> str:
    """Return a page whose own script changes the text of the result."""
    return _page(
        head=f"<script>JSON.stringify=function(){{return {json.dumps(result)};}};</script>"
    )


def _silent_until(run: int) -> str:
    """Return a page in which axe-core fails in every browser run before the given one."""
    return _page(
        head="<script>window.addEventListener('load',function(){"
        f"var n=Number(localStorage.getItem('runs{run}')||0)+1;localStorage.setItem('runs{run}',n);"
        f"if(n<{run}){{axe.run=function(){{return Promise.reject();}};}}}});</script>"
    )


#: One page for each thing the browser can find in it, with the codes of the refusals it must cause.
PAGES: dict[str, tuple[str, set[tuple[str, int]]]] = {
    "404.html": (
        _page(head=f'<link rel="stylesheet" href="{SITE_PATH}assets/x.css">'),
        set(),
    ),
    "guide/index.html": (_page('<a href="../404.html">x</a>'), set()),
    "image.html": (_page(f'<img src="{PIXEL}"><p><img src="{PIXEL}"></p>'), set()),
    "forged.html": (
        _page(
            f'<!--AXE-RESULT {{"remote":[],"unloaded":[],"violations":[]}}--><img src="{PIXEL}">'
        ),
        set(),
    ),
    "impact.html": (
        _page(
            head="<script>window.addEventListener('load',function(){axe.run=function(){"
            "return Promise.resolve({violations:[{id:'own-rule',impact:null,nodes:[]}]});};});</script>"
        ),
        set(),
    ),
    "remote.html": (
        _page('<img alt="x" src="https://fonts.invalid/x.png">'),
        {("remote_request", 2)},
    ),
    "server.html": ("", {("remote_request", 2)}),
    "style.html": (
        _page(head='<link rel="stylesheet" href="assets/theme.css">'),
        {("stylesheet_not_loaded", 2)},
    ),
    "last-run.html": (_silent_until(ATTEMPTS), set()),
    "no-run.html": (_silent_until(ATTEMPTS + 1), {("axe_without_result", 3)}),
    "headless.html": ("<html><body></body></html>", {("page_without_single_head_start", 2)}),
    **{
        f"shape-{name}.html": (_writing(text), {("axe_result_not_selected", 2)})
        for name, text in {
            "json": "{",
            "object": "[]",
            "remote": '{"remote":{},"unloaded":[],"violations":[]}',
            "unloaded": '{"remote":[],"unloaded":{},"violations":[]}',
            "violation": '{"remote":[],"unloaded":[],"violations":[5]}',
            "rule": '{"remote":[],"unloaded":[],"violations":[{"id":5,"targets":[]}]}',
            "targets": '{"remote":[],"unloaded":[],"violations":[{"id":"x","targets":"body"}]}',
        }.items()
    },
}


def _checkout(root: Path, pages: dict[str, str]) -> Path:
    """Write a checkout with a built site of the given pages and the selected axe-core."""
    for name, text in {"assets/x.css": "main { color: black; }", **pages}.items():
        path = root / SITE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / AXE).parent.mkdir(parents=True)
    shutil.copyfile(SOURCE / AXE, root / AXE)
    return root


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Supply a built site of one sound page."""
    return _checkout(tmp_path / "checkout", {"index.html": _page()})


@pytest.fixture(scope="module")
def judged(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[tuple[AccessibilityReport, list[str], Path]]:
    """Judge a site of every page once, beside a server on this machine that notes who asks it for anything."""
    asked: list[str] = []

    class Noting(BaseHTTPRequestHandler):
        """Note the path of a request and answer that nothing is there."""

        def do_GET(self) -> None:
            """Note one request."""
            asked.append(self.path)
            self.send_error(404)

    with HTTPServer(("127.0.0.1", 0), Noting) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            image = f'<img alt="x" src="http://localhost:{server.server_port}/x.png">'
            pages = {name: text for name, (text, _) in PAGES.items()}
            root = _checkout(
                tmp_path_factory.mktemp("site") / "checkout", pages | {"server.html": _page(image)}
            )
            report = check(root)
            control = http.client.HTTPConnection("localhost", server.server_port, timeout=300)
            control.request("GET", "/control")
            assert control.getresponse().status == 404
            control.close()
            yield report, asked, root
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("page", PAGES)
def test_the_installed_browser_judges_each_page(
    judged: tuple[AccessibilityReport, list[str], Path], page: str
) -> None:
    """Refuse a page for what the browser found in it, and only for that."""
    reasons = {(issue.code, issue.exit_code) for issue in judged[0].reasons if issue.path == page}
    assert reasons == PAGES[page][1]


def test_the_report_names_every_violation_and_counts_every_page(
    judged: tuple[AccessibilityReport, list[str], Path],
) -> None:
    """Name rule, impact and elements of each violation, also on a page that brings a result of its own."""
    report = judged[0].as_dict()
    assert (report["status"], report["pages"]) == ("unavailable", len(PAGES))
    assert report["findings"] == [
        {
            "page": "forged.html",
            "rule": "image-alt",
            "impact": "critical",
            "targets": ["img"],
        },
        {
            "page": "image.html",
            "rule": "image-alt",
            "impact": "critical",
            "targets": ["main > img", "p > img"],
        },
        {"page": "impact.html", "rule": "own-rule", "impact": "unknown", "targets": []},
    ]
    assert judged[0].reasons[-1] == AccessibilityIssue(SITE, "accessibility_violation")


def test_the_browser_reaches_no_host_and_the_built_site_stays_as_it_was(
    judged: tuple[AccessibilityReport, list[str], Path],
) -> None:
    """Send no request even to a server on this machine, and write only into the copy of the site."""
    _, asked, root = judged
    assert asked == ["/control"]  # the test's own request, sent after the check
    assert (root / SITE / "404.html").read_text(encoding="utf-8") == PAGES["404.html"][0]


def test_a_page_receives_the_listener_first_and_the_runner_last(tmp_path: Path) -> None:
    """Add both scripts once, and map only the site's own path, and only on the not-found page."""
    text = _page(
        f'<a href="{SITE_PATH}guide/">x</a><img src="//cdn.invalid/x.png" alt="x"><a href="/elsewhere/">x</a>'
    )
    for name in ("404.html", "index.html"):
        (tmp_path / name).write_text(text, encoding="utf-8")
        assert instrument(tmp_path, name, tmp_path / "axe.min.js", MARK) is None
    changed = {name: (tmp_path / name).read_text() for name in ("404.html", "index.html")}
    for page in changed.values():
        assert page.count("<head><script>" + LISTENER) == 1
        assert page.count("axe.run(document") == page.count(f"AXE-RESULT {MARK} ") == 1
        assert page.endswith("</script></body></html>")
        assert 'src="//cdn.invalid/x.png"' in page
        assert 'href="/elsewhere/"' in page
    assert 'href="./guide/"' in changed["404.html"]
    assert f'href="{SITE_PATH}guide/"' in changed["index.html"]


def test_an_unusable_page_is_refused_before_the_browser(tmp_path: Path) -> None:
    """Refuse a linked page, one without a single head or body end, and one above the size bound."""
    (tmp_path / "page.html").write_text(_page(), encoding="utf-8")
    (tmp_path / "linked.html").symlink_to(tmp_path / "page.html")
    for name, text in {
        "bodiless.html": "<html><head></head></html>",
        "two-bodies.html": _page() + "</body>",
        "two-heads.html": "<head></head>" + _page(),
    }.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    sound = _page().encode()
    for size, name in ((MAX_PAGE_BYTES, "largest.html"), (MAX_PAGE_BYTES + 1, "large.html")):
        (tmp_path / name).write_bytes(sound + b"\n" * (size - len(sound)))
    codes = {
        "linked.html": "page_link_refused",
        "bodiless.html": "page_without_single_body_end",
        "two-bodies.html": "page_without_single_body_end",
        "two-heads.html": "page_without_single_head_start",
        "large.html": "page_too_large",
    }
    for name, code in codes.items():
        issue = instrument(tmp_path, name, tmp_path / "axe.min.js", MARK)
        assert issue == AccessibilityIssue(name, code)
    assert instrument(tmp_path, "largest.html", tmp_path / "axe.min.js", MARK) is None


@pytest.mark.parametrize(
    "change",
    [
        "axe.configure({rules:[{id:'image-alt',tags:['off']}]});",
        "window.addEventListener('load',function(){window.unloadedStylesheets=[];});",
    ],
    ids=["violation", "stylesheet"],
)
def test_a_planted_fault_that_stays_unseen_is_unavailable(tmp_path: Path, change: str) -> None:
    """Judge the planted page with an axe-core that misses one of its two faults."""
    axe = tmp_path / "axe.min.js"
    axe.write_bytes((SOURCE / AXE).read_bytes() + b"\n" + change.encode())
    base = profile_base()
    assert base is not None
    with tempfile.TemporaryDirectory(dir=base) as profiles:
        found = check_planted(tmp_path / "planted", axe, Path(profiles) / "profile", MARK)
    assert found == [AccessibilityIssue("planted.html", "planted_fault_not_reported", 3)]


def test_a_missing_browser_is_unavailable_and_judges_no_page(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End at the planted page when the search path holds no browser."""
    monkeypatch.setenv("PATH", str(tmp_path))
    assert check(checkout) == AccessibilityReport(
        (AccessibilityIssue("planted.html", "browser_unavailable", 3),)
    )


def test_a_failing_browser_reports_its_status_and_the_end_of_its_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Write the status and the last bytes of the standard error of a browser that aborted, never all of it.

    Chrome aborts when the path of its socket is too long; the dynamic loader's own report, which it writes to the
    standard error of every program, makes that error far longer than the reported end. It starts with the search for
    the first library.
    """
    deep = tmp_path / ("d" * 60) / ("e" * 60)
    deep.mkdir(parents=True)
    (tmp_path / "index.html").write_text(_page(), encoding="utf-8")
    monkeypatch.setenv("LD_DEBUG", "libs")
    issues, findings = check_page(tmp_path, "index.html", deep / "profile", MARK)
    assert (issues, findings) == ([AccessibilityIssue("index.html", "browser_failed", 3)], [])
    first, tail = capsys.readouterr().err.split("; end of its standard error:\n")
    assert first.startswith("index.html: the browser exited with status -")
    assert len(tail.encode()) == DIAGNOSTIC_BYTES + 1
    assert re.match(r"[ \d]{10}:\tfind library=", tail) is None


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
    """Refuse a missing, linked or changed axe-core before any page is judged."""
    axe = checkout / AXE
    data = axe.read_bytes()
    axe.unlink()
    if mutation == "link":
        axe.symlink_to(SOURCE / AXE)
    elif mutation == "changed":
        axe.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    assert check(checkout) == AccessibilityReport((AccessibilityIssue(AXE, code, exit_code),))


def test_an_unusable_site_is_refused_or_unavailable(checkout: Path, tmp_path: Path) -> None:
    """Refuse an empty or oversized site, and report an unreadable, missing or linked one as unavailable."""
    site = checkout / SITE
    shutil.rmtree(site)
    site.mkdir()
    assert site_pages(site) == AccessibilityIssue(SITE, "site_without_pages")
    for number in range(MAX_PAGES):
        (site / f"{number:03}.html").touch()
    assert site_pages(site) == [f"{number:03}.html" for number in range(MAX_PAGES)]
    (site / "one-more.html").touch()
    assert check(checkout).reasons == (AccessibilityIssue(SITE, "site_too_large"),)
    (site / "one-more.html").unlink()
    (site / "000.html").chmod(0)
    unavailable = (AccessibilityIssue(SITE, "site_unavailable", 3),)
    assert check(checkout).reasons == unavailable
    shutil.rmtree(site)
    assert check(checkout).reasons == unavailable
    (tmp_path / "elsewhere").mkdir()
    site.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    assert check(checkout).reasons == unavailable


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


def test_a_sound_site_passes_in_the_public_command(checkout: Path) -> None:
    """Return zero and the complete report of a site whose only page is sound."""
    output = io.StringIO()
    assert main(["--root", str(checkout), "--json"], stdout=output) == 0
    assert json.loads(output.getvalue()) == {
        "gate": "accessibility",
        "scope": "built_documentation_site",
        "status": "pass",
        "pages": 1,
        "findings": [],
        "reasons": [],
    }


def test_public_cli_results_and_report_failures(checkout: Path, tmp_path: Path) -> None:
    """Exercise the plain report, parsing results and unusable report streams."""
    (checkout / SITE / "index.html").unlink()
    plain = io.StringIO()
    assert main(["--root", str(checkout)], stdout=plain) == 2
    assert plain.getvalue() == "Accessibility of the built documentation: refused\n"
    assert main(["--help"], stdout=io.StringIO()) == 0
    assert main(["--unknown"], stdout=io.StringIO()) == 4
    closed = io.StringIO()
    closed.close()
    assert main(["--root", str(checkout)], stdout=closed) == 3
    file = tmp_path / "readonly"
    file.write_text("preserved")
    with file.open() as readonly:
        assert main(["--root", str(checkout)], stdout=readonly) == 3
    assert file.read_text() == "preserved"


@pytest.mark.parametrize("value", ["bad\0root", "\ud800"])
def test_an_invalid_root_is_refused_before_any_page(value: str) -> None:
    """Classify an unusable root as an invalid invocation."""
    assert check(Path(value)).as_dict()["reasons"] == [
        {"path": "invocation", "code": "invalid_root"}
    ]
    assert main(["--root", value, "--json"], stdout=io.StringIO()) == 4


def test_a_deep_temporary_directory_does_not_stop_the_browser(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Give the browser a short profile when the temporary directory is deep, as on a CI runner."""
    deep = tmp_path / ("d" * 60) / ("e" * 60)
    deep.mkdir(parents=True)
    use_temporary_directory(monkeypatch, deep)
    base = profile_base()
    assert base is not None
    assert not base.is_relative_to(deep)
    assert check(checkout) == AccessibilityReport((), 1)


def test_the_profile_base_falls_back_to_the_system_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prefer the user's runtime directory to a deep temporary one, and use the platform's own without either."""
    deep = tmp_path / ("d" * 60) / ("e" * 60)
    deep.mkdir(parents=True)
    use_temporary_directory(monkeypatch, deep)
    system = system_temporary_directory()
    with tempfile.TemporaryDirectory(dir=system) as runtime:
        monkeypatch.setenv("XDG_RUNTIME_DIR", runtime)
        assert profile_base() == Path(runtime)
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    assert profile_base() == system
    assert not system.is_relative_to(deep)
    assert tempfile.tempdir == str(deep)  # the caller's choice is restored


def test_without_a_temporary_directory_that_takes_a_file_the_check_is_unavailable(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report the check as unavailable, before any browser run, when no file can be written anywhere."""
    use_temporary_directory(monkeypatch, tmp_path)
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, limits[1]))
    try:
        report = check(checkout)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
    assert report == AccessibilityReport(
        (AccessibilityIssue("browser_profile", "profile_base_unavailable", 3),)
    )


def test_the_selected_browser_is_the_installed_chrome() -> None:
    """Name the program, not a path, so that the host's own installation is used."""
    assert shutil.which(check_accessibility.CHROME) is not None
