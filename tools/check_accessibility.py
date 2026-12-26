# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — accessibility check of the built documentation
"""Check every page of the built documentation against WCAG 2 A and AA with axe-core in headless Chrome.

A temporary copy of the built site receives the selected axe-core and a small runner in every page. Chrome renders
each page once, through the repository's process launcher, with every host name unresolvable, and dumps the page's
DOM; the runner leaves its results there as a comment under a mark drawn anew for every check, so no page can carry a
result of its own in its text. Any violation, whatever its impact, is refused, and so is a page
whose load still asked for a remote resource or whose stylesheet did not load, because axe-core would then judge the
browser's defaults instead of the theme. A planted page with an absent stylesheet and an image without text comes first:
a browser that does not report both could let every page pass. Chrome itself is the host's; its absence or failure is
unavailable, never a pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, TextIO

from command_runner import ChildUnavailableError, run_child
from documentation_policy import SITE_PATH
from process_exit import run_main

SITE = ".tool-cache/site"
AXE = "vendor/axe-core-4.14.1/axe.min.js"
#: axe-core 4.14.1, package/axe.min.js of the npm tarball (708405 bytes, sha256 e6b0ce02…), vendored byte for byte; MPL-2.0.
AXE_BYTES = 653780
AXE_SHA256 = "29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c"
CHROME = "google-chrome"
TAGS = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa")
MAX_PAGES = 500
#: Longest path of a Unix socket (sun_path holds 108 bytes with the terminating NUL). Chrome creates its singleton
#: socket in a new directory under its TMPDIR, so the browser runs with TMPDIR set to a short directory.
SOCKET_PATH_LIMIT = 107
#: The socket's path below a base: this check's directory, Chrome's directory and the socket's name.
PROFILE_SUFFIX = len(
    "/accessibility-profile-12345678/.org.chromium.Chromium.123456/SingletonSocket"
)
#: Bytes of a failed browser run's standard error that are reported.
DIAGNOSTIC_BYTES = 4096
MAX_PAGE_BYTES = 8_388_608
ATTEMPTS = 3
TIMEOUT_SECONDS = 120.0
#: The first element of the page's head. An absent stylesheet still has an empty sheet object in Chrome, so only the error
#: event, which does not bubble and is therefore captured, tells that it did not load.
LISTENER = (
    "window.unloadedStylesheets=[];window.addEventListener('error',function(e){var t=e.target;"
    "if(t instanceof HTMLLinkElement&&t.relList.contains('stylesheet'))"
    "{window.unloadedStylesheets.push(t.getAttribute('href'));}},true);"
)
#: Judged before the site, by the same browser and axe-core.
PLANTED = (
    '<!doctype html><html lang="en"><head><title>planted</title><link rel="stylesheet" href="absent.css"></head>'
    '<body><main><h1>planted</h1><img src="absent.png"></main></body></html>'
)
PLANTED_PAGE = "planted.html"
#: The word of the runner that ``instrument`` replaces by the mark of the check.
MARK = "@MARK@"
#: The runner starts one second after the load event: started earlier, axe occasionally failed while the theme's own
#: scripts were still changing the page.
RUNNER = (
    "function report(text){document.documentElement.appendChild(document.createComment(text));}"
    "function go(){axe.run(document,{runOnly:{type:'tag',values:"
    + json.dumps(list(TAGS))
    + "}}).then(function(r){"
    "var remote=performance.getEntriesByType('resource').map(function(e){return e.name;})"
    ".filter(function(n){return n.indexOf('file:')!==0;});"
    f"report('AXE-RESULT {MARK} '+JSON.stringify("
    "{remote:remote,unloaded:window.unloadedStylesheets,"
    "violations:r.violations.map(function(v){"
    "return {id:v.id,impact:v.impact,targets:v.nodes.map(function(n){return n.target.join(' ');})};})})"
    ".replace(/-/g,'\\\\u002d'));}).catch(function(){report('AXE-ERROR');});}"
    "window.addEventListener('load',function(){setTimeout(go,1000);});"
)
_ROOT_ABSOLUTE = re.compile(r'((?:href|src)=")' + re.escape(SITE_PATH))


@dataclass(frozen=True)
class AccessibilityIssue:
    """Describe one failure of the check with fixed text.

    Parameters
    ----------
    path : str
        Site-relative page or fixed input name.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input or browser (3), or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class AccessibilityFinding:
    """Name one axe rule a page violates.

    Parameters
    ----------
    page : str
        Site-relative page.
    rule : str
        The axe rule identifier.
    impact : str
        The impact axe reports.
    targets : tuple of str
        Selectors of the failing elements, as axe writes them.
    """

    page: str
    rule: str
    impact: str
    targets: tuple[str, ...]


@dataclass(frozen=True)
class AccessibilityReport:
    """Report the check of the built site.

    Parameters
    ----------
    reasons : tuple of AccessibilityIssue
        Every failure found.
    pages : int
        Number of pages checked.
    findings : tuple of AccessibilityFinding
        Every rule violation.
    """

    reasons: tuple[AccessibilityIssue, ...]
    pages: int = 0
    findings: tuple[AccessibilityFinding, ...] = field(default=())

    @property
    def exit_code(self) -> int:
        """Return invocation, availability, refusal, then success precedence."""
        return max((issue.exit_code for issue in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return a deterministic report of the pages and their violations."""
        return {
            "gate": "accessibility",
            "scope": "built_documentation_site",
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "pages": self.pages,
            "findings": [
                {"page": x.page, "rule": x.rule, "impact": x.impact, "targets": list(x.targets[:5])}
                for x in self.findings
            ],
            "reasons": [{"path": issue.path, "code": issue.code} for issue in self.reasons],
        }


def _read_axe(root: Path) -> bytes | AccessibilityIssue:
    path = root / AXE
    if path.is_symlink():
        return AccessibilityIssue(AXE, "axe_link_refused")
    try:
        with path.open("rb") as stream:
            data = stream.read(AXE_BYTES + 1)
    except OSError:
        return AccessibilityIssue(AXE, "axe_unavailable", 3)
    if len(data) != AXE_BYTES or hashlib.sha256(data).hexdigest() != AXE_SHA256:
        return AccessibilityIssue(AXE, "axe_not_selected")
    return data


def site_pages(site: Path) -> list[str] | AccessibilityIssue:
    """Return the site-relative HTML pages of a built site, in a fixed order.

    Parameters
    ----------
    site : pathlib.Path
        The built site directory.

    Returns
    -------
    list of str or AccessibilityIssue
        The pages; or the refusal of a missing, linked, empty or oversized site.
    """
    if site.is_symlink() or not site.is_dir():
        return AccessibilityIssue(SITE, "site_unavailable", 3)
    pages = sorted(path.relative_to(site).as_posix() for path in site.rglob("*.html"))
    if not pages:
        return AccessibilityIssue(SITE, "site_without_pages")
    if len(pages) > MAX_PAGES:
        return AccessibilityIssue(SITE, "site_too_large")
    return pages


def instrument(site: Path, page: str, axe: Path, mark: str) -> AccessibilityIssue | None:
    """Add the stylesheet listener, axe-core and the runner to one page of the site copy.

    Parameters
    ----------
    site : pathlib.Path
        The temporary copy of the site.
    page : str
        Site-relative page.
    axe : pathlib.Path
        The selected axe-core file in the temporary directory.
    mark : str
        The mark of this check, which the runner writes before its result.

    Returns
    -------
    AccessibilityIssue or None
        None when the page received the runner. The site's not-found page names its assets with the path the site
        has on its server; in the copy those names are mapped onto the site root.
    """
    path = site / page
    if path.is_symlink():
        return AccessibilityIssue(page, "page_link_refused")
    data = path.read_bytes()
    if len(data) > MAX_PAGE_BYTES:
        return AccessibilityIssue(page, "page_too_large")
    text = data.decode("utf-8", "replace")
    if text.count("</body>") != 1:
        return AccessibilityIssue(page, "page_without_single_body_end")
    if text.count("<head>") != 1:
        return AccessibilityIssue(page, "page_without_single_head_start")
    if page == "404.html":
        text = _ROOT_ABSOLUTE.sub(r"\1./", text)
    runner = RUNNER.replace(MARK, mark)
    scripts = f'<script src="{axe.as_uri()}"></script><script>{runner}</script>'
    text = text.replace("<head>", f"<head><script>{LISTENER}</script>")
    path.write_text(text.replace("</body>", scripts + "</body>"), encoding="utf-8")
    return None


def system_temporary_directory() -> Path:
    """Return the platform's own temporary directory, as Python finds it when no variable names one."""
    names = ("TMPDIR", "TEMP", "TMP")
    saved = {name: os.environ.pop(name) for name in names if name in os.environ}
    chosen, tempfile.tempdir = tempfile.tempdir, None
    try:
        return Path(tempfile.gettempdir())
    finally:
        os.environ.update(saved)
        tempfile.tempdir = chosen


def _profile_candidates() -> Iterator[Path]:
    """Name the possible bases in their order, up to the point where no temporary directory takes a file."""
    try:
        yield Path(tempfile.gettempdir())
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime:
            yield Path(runtime)
        yield system_temporary_directory()
    except FileNotFoundError:
        return


def profile_base() -> Path | None:
    """Return the first writable base whose browser socket path fits the Unix limit, or None.

    The candidates are the temporary directory, the user's runtime directory and the platform's own temporary
    directory, in this order. There is no base either when no temporary directory takes a file.
    """
    for base in _profile_candidates():
        if (
            len(str(base).encode("utf-8")) + PROFILE_SUFFIX <= SOCKET_PATH_LIMIT
            and base.is_dir()
            and os.access(base, os.W_OK | os.X_OK)
        ):
            return base
    return None


def _command(page: Path, profile: Path) -> list[str]:
    return [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        f"--user-data-dir={profile}",
        "--host-resolver-rules=MAP * ~NOTFOUND",
        "--virtual-time-budget=60000",
        "--dump-dom",
        page.as_uri(),
    ]


def _result(
    text: str, page: str, mark: str
) -> tuple[list[str], list[str], list[AccessibilityFinding]] | None:
    match = re.search(rf"<!--AXE-RESULT {re.escape(mark)} (.*?)-->", text, re.S)
    if match is None:
        return None
    try:
        document = json.loads(match[1])
    except ValueError:
        document = None
    remote = document.get("remote") if isinstance(document, dict) else None
    unloaded = document.get("unloaded") if isinstance(document, dict) else None
    violations = document.get("violations") if isinstance(document, dict) else None
    if (
        not isinstance(remote, list)
        or not isinstance(unloaded, list)
        or not isinstance(violations, list)
    ):
        raise ValueError("result shape")
    findings: list[AccessibilityFinding] = []
    for item in violations:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or not isinstance(item.get("targets"), list)
        ):
            raise ValueError("violation shape")
        impact = item.get("impact")
        findings.append(
            AccessibilityFinding(
                page,
                item["id"],
                impact if isinstance(impact, str) else "unknown",
                tuple(str(x) for x in item["targets"]),
            )
        )
    return [str(x) for x in remote], [str(x) for x in unloaded], findings


def _report_browser_failure(page: str, status: int, diagnostics: BinaryIO) -> None:
    """Write a failed browser run's exit status and the end of its standard error to standard error."""
    diagnostics.seek(0, 2)
    size = diagnostics.tell()
    diagnostics.seek(max(0, size - DIAGNOSTIC_BYTES))
    tail = diagnostics.read().decode("utf-8", "replace")
    sys.stderr.write(
        f"{page}: the browser exited with status {status}; end of its standard error:\n{tail}\n"
    )


def check_page(
    site: Path, page: str, profile: Path, mark: str
) -> tuple[list[AccessibilityIssue], list[AccessibilityFinding]]:
    """Render one instrumented page and read its result, retrying a run that left none.

    Parameters
    ----------
    site : pathlib.Path
        The temporary, instrumented site copy.
    page : str
        Site-relative page.
    profile : pathlib.Path
        A private browser profile directory.
    mark : str
        The mark the page was instrumented with; a result under any other is none.

    Returns
    -------
    tuple
        The failures (unavailable browser, no result after every attempt, a malformed result, a remote request, a
        stylesheet that did not load) and the violations.
    """
    for _ in range(ATTEMPTS):
        with tempfile.TemporaryFile() as diagnostics:
            try:
                status, output = run_child(
                    _command(site / page, profile),
                    cwd=site,
                    timeout=TIMEOUT_SECONDS,
                    environment={**os.environ, "TMPDIR": str(profile.parent)},
                    stderr=diagnostics,
                )
            except ChildUnavailableError:
                return [AccessibilityIssue(page, "browser_unavailable", 3)], []
            if status != 0:
                _report_browser_failure(page, status, diagnostics)
                return [AccessibilityIssue(page, "browser_failed", 3)], []
        try:
            parsed = _result(output.decode("utf-8", "replace"), page, mark)
        except ValueError:
            return [AccessibilityIssue(page, "axe_result_not_selected")], []
        if parsed is not None:
            remote, unloaded, findings = parsed
            issues = [AccessibilityIssue(page, "remote_request")] if remote else []
            issues += [AccessibilityIssue(page, "stylesheet_not_loaded")] if unloaded else []
            return issues, findings
    return [AccessibilityIssue(page, "axe_without_result", 3)], []


def check_planted(folder: Path, axe: Path, profile: Path, mark: str) -> list[AccessibilityIssue]:
    """Judge the planted page, whose two faults a sound browser and axe-core report.

    Parameters
    ----------
    folder : pathlib.Path
        A new directory for the page.
    axe : pathlib.Path
        The selected axe-core file in the temporary directory.
    profile : pathlib.Path
        A private browser profile directory.
    mark : str
        The mark of this check.

    Returns
    -------
    list of AccessibilityIssue
        Empty when both faults were reported; otherwise the browser's own failure or the missed fault.
    """
    folder.mkdir()
    (folder / PLANTED_PAGE).write_text(PLANTED, encoding="utf-8")
    instrument(folder, PLANTED_PAGE, axe, mark)
    issues, findings = check_page(folder, PLANTED_PAGE, profile, mark)
    if any(issue.exit_code == 3 for issue in issues):
        return issues
    if "stylesheet_not_loaded" in {issue.code for issue in issues} and "image-alt" in {
        finding.rule for finding in findings
    }:
        return []
    return [AccessibilityIssue(PLANTED_PAGE, "planted_fault_not_reported", 3)]


def check_accessibility(root: Path) -> AccessibilityReport:
    """Check every page of the checkout's built documentation site.

    Parameters
    ----------
    root : pathlib.Path
        Repository checkout with the built site and the selected axe-core.

    Returns
    -------
    AccessibilityReport
        The number of pages, every violation and every failure.
    """
    try:
        str(root).encode("utf-8")
        if "\0" in str(root):
            raise ValueError("invalid root")
    except ValueError:
        return AccessibilityReport((AccessibilityIssue("invocation", "invalid_root", 4),))
    axe = _read_axe(root)
    if isinstance(axe, AccessibilityIssue):
        return AccessibilityReport((axe,))
    pages = site_pages(root / SITE)
    if isinstance(pages, AccessibilityIssue):
        return AccessibilityReport((pages,))
    reasons: list[AccessibilityIssue] = []
    findings: list[AccessibilityFinding] = []
    base = profile_base()
    if base is None:
        return AccessibilityReport(
            (AccessibilityIssue("browser_profile", "profile_base_unavailable", 3),)
        )
    with (
        tempfile.TemporaryDirectory(prefix="accessibility-") as folder,
        tempfile.TemporaryDirectory(prefix="accessibility-profile-", dir=base) as profiles,
    ):
        copy = Path(folder) / "site"
        try:
            shutil.copytree(root / SITE, copy, symlinks=True)
        except OSError:
            return AccessibilityReport((AccessibilityIssue(SITE, "site_unavailable", 3),))
        axe_copy = Path(folder) / "axe.min.js"
        axe_copy.write_bytes(axe)
        mark, profile = secrets.token_hex(16), Path(profiles) / "profile"
        planted = check_planted(Path(folder) / "planted", axe_copy, profile, mark)
        if planted:
            return AccessibilityReport(tuple(planted))
        for page in pages:
            issue = instrument(copy, page, axe_copy, mark)
            if issue is not None:
                reasons.append(issue)
                continue
            issues, found = check_page(copy, page, profile, mark)
            reasons.extend(issues)
            findings.extend(found)
    if findings:
        reasons.append(AccessibilityIssue(SITE, "accessibility_violation"))
    return AccessibilityReport(tuple(reasons), len(pages), tuple(findings))


def main(argv: list[str] | None = None, *, stdout: TextIO | None = None) -> int:
    """Run the accessibility check with a bounded JSON or one-line report.

    Parameters
    ----------
    argv : list of str or None
        Explicit command arguments; None reads process arguments.
    stdout : typing.TextIO or None
        Caller report stream; None uses the process standard output.

    Returns
    -------
    int
        Zero only when every page passed without a remote request; 2 for a refusal, 3 for an unavailable site,
        axe-core or browser, 4 for an invalid invocation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 4
    report = check_accessibility(args.root.absolute())
    document = report.as_dict()
    text = (
        json.dumps(document, indent=2, ensure_ascii=True)
        if args.json
        else "Accessibility of the built documentation: " + str(document["status"])
    )
    try:
        output = sys.stdout if stdout is None else stdout
        output.write(text + "\n")
        output.flush()
    except (OSError, ValueError):
        return max(report.exit_code, 3)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
