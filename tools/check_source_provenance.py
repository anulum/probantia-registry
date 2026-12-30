# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — source and JSON attribution
"""Check native source attribution and selected original bytes without domain claims."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import NoReturn, TextIO

from check_repository_metadata import SCOPE
from process_exit import run_main
from repository_policy import CHANGELOG_FRAGMENT, RECORDED_TEXTS

LICENCE_TAG = "SPDX" + "-License-Identifier"
COPYRIGHT_TAG = "SPDX" + "-FileCopyrightText"
PROJECT_PREFIX = "PROBANTIA-REGISTRY — "
OWNER = "Miroslav Šotek <protoscience@anulum.li>"
# A file keeps the end year of its last change, so every year from the first header on stays valid.
FIRST_END_YEAR = 2026
MAX_SOURCE_BYTES = 4_194_304
MAX_TREE_ENTRIES = 512
EXCLUDED = frozenset(
    {
        ".git",
        ".venv",
        ".tool-cache",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "docs/internal",
        "site",
        "dist",
        "build",
        "node_modules",
        "target",
    }
)
SELECTED_ORIGINALS = {
    "LICENSES/MPL-2.0.txt": "af175b9d96ee93c21a036152e1b905b0b95304d4ae8c2c921c7609100ba8df7e",
    "vendor/axe-core-4.14.1/LICENSE": "af175b9d96ee93c21a036152e1b905b0b95304d4ae8c2c921c7609100ba8df7e",
    "vendor/axe-core-4.14.1/axe.min.js": "29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c",
    "LICENSE": "d8a6cc31abc16b6748c7a21f21611f5a1ec33f67d22ca23d7da1c19b95496bee",
    "LICENSES/AGPL-3.0-or-later.txt": "d8a6cc31abc16b6748c7a21f21611f5a1ec33f67d22ca23d7da1c19b95496bee",
    "LICENSES/LicenseRef-Owner-Supplied-Emblem.txt": "29eca90a884828796ba532486f3044d0cdc4523220ccde7e0d1b5d12d1076941",
    "REUSE.toml": "9ef38c14425498e9490dfdab844079be555281ea9672428a828180a1ecb8586a",
    "docs/assets/anulum_logo.png": "fe4b3b24226e87045d4aac09284f30ee8a83bd95f9af0509272a063e284067d3",
    "docs/assets/anulum_logo_company.jpg": "9da6307f95e6873a8cfd832711198585f3c941643ba34e294ecdee75c969ac98",
    "docs/assets/brand/PROTOSCIENCE.svg": "4e9ce3e8daad06abfd40adaacf6cc1eb0fb9d5de54ce870f6811716f6cba4763",
    "docs/assets/brand/PROTOSCIENCE_transparent.png": "fecb8c1947c3a766bd444aea120eef3fd86e28d9244943f843d935b727df1e79",
    "docs/assets/brand/SDE_emblem_color.svg": "9b9e3ba72ced09132762ea1b88ad957e725f504da5399f5de690d0ed00df8639",
    "docs/assets/brand/SDE_emblem_color_2048.png": "2e66c84ccb868601d3af82c764377d0026a5013f2db169b3fccf895ec8f9ca8d",
    "docs/assets/brand/SDE_emblem_white.svg": "a7ba140ff7866865cde8718b9bd32a7e658d7bb4c52889c19198662d6e8a0f0e",
    "docs/assets/brand/SDE_emblem_white_2048.png": "fe03f1b36215a2cedf431ce5350dd0a5e3653e97a53d8ec901c0a6670314787e",
    "docs/assets/brand/SDE_logo_color.svg": "281f05a299b88ea7060bad22f1e8ee8b182a48606945430aca7a495976cb6233",
    "docs/assets/brand/SDE_logo_color_2048.png": "d240b7e87261d17ad3f237d67ec0de7873b1c347571d6737d8444cf4b3d419fa",
    "docs/assets/brand/SDE_logo_white.svg": "e8c3cac13655c10a6d027ee5c4a52ab4caf3eaf657e81b6a05e705c385196aa7",
    "docs/assets/brand/SDE_logo_white_2048.png": "44037163492a030f72efedef9e5c5bdebaee7b4c0bda6c7ef54785bc7ea30cc2",
    "docs/assets/brand/anulum_aaa.svg": "350b0de8ade43bc49fcc36a3970f9fc6bbcc0e4f263f379d660f88e31cb30115",
    "docs/assets/brand/anulum_aaa_transparent.png": "2efb1126ed18f5999da8efc4863fd1acc56fe5cdebf809d398887066e7ad39fd",
    "docs/assets/fortis_studio_logo.jpg": "2ca030309b1c4a8dafcf0cf9de57d2b44fa6ff7725aa915ddb1bdd4718dc9b06",
    "docs/assets/probantia_registry_header.png": "f8bcab5004f79b944f81f44105d752c69c7fbf8d6dd26310f49ad8a00b75940f",
    "docs/assets/protoscience_logo.png": "2d6a47a48250952212f9502d1f74801f3911547650b0091826b9ae24b97b5550",
    # The one line that Lean reads as the name of a release; it admits no comment.
    "proofs/lean-toolchain": "8fb7c58358b1b6d48fcc33c9b1346e0b3e1e0fca517e1e3c0f8d36860b75c205",
    # The PEP 561 typing marker: exactly empty, so it carries no licence text and REUSE skips it.
    "src/probantia_registry/py.typed": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
}
COMMENT_SUFFIXES = frozenset(
    {".py", ".md", ".yml", ".yaml", ".toml", ".cff", ".in", ".txt", ".sh", ".ini", ".lean"}
)
COMMENT_NAMES = frozenset(
    {".editorconfig", ".gitattributes", ".gitignore", "Makefile", "CODEOWNERS", "Dockerfile"}
)


@dataclass(frozen=True)
class SourceIssue:
    """Locate a fixed source-provenance diagnostic.

    Parameters
    ----------
    path : str
        Repository-relative source name, or the fixed scope name.
    code : str
        Authored diagnostic identifier.
    exit_code : int
        Refusal (2), unavailable input (3), or invalid invocation (4).
    """

    path: str
    code: str
    exit_code: int = 2


@dataclass(frozen=True)
class SourceReport:
    """Retain the complete deterministic source-attribution outcome.

    Parameters
    ----------
    reasons : tuple of SourceIssue
        All diagnoses, without supplied file contents or absolute paths.
    """

    reasons: tuple[SourceIssue, ...]

    @property
    def exit_code(self) -> int:
        """Return configuration, availability, refusal, then success precedence."""
        return max((x.exit_code for x in self.reasons), default=0)

    def as_dict(self) -> dict[str, object]:
        """Return only the named local source-provenance gate and located reasons."""
        return {
            "gate": "source_provenance",
            "scope": SCOPE,
            "status": {0: "pass", 2: "refused", 3: "unavailable", 4: "invalid"}[self.exit_code],
            "reasons": [{"path": x.path, "code": x.code} for x in self.reasons],
        }


def _source_paths(root: Path) -> tuple[set[str], list[SourceIssue]]:
    names: set[str] = set()
    reasons: list[SourceIssue] = []
    directories = [root]
    seen = 0
    while directories:
        directory = directories.pop()
        try:
            entries: list[Path] = []
            for path in directory.iterdir():
                relative = path.relative_to(root).as_posix()
                if relative in EXCLUDED or path.name == "__pycache__":
                    continue
                seen += 1
                if seen > MAX_TREE_ENTRIES:
                    return names, [*reasons, SourceIssue("source_tree", "tree_limit_exceeded")]
                entries.append(path)
            for path in sorted(entries):
                relative = path.relative_to(root).as_posix()
                try:
                    relative.encode("utf-8")
                except UnicodeError:
                    reasons.append(SourceIssue("source_tree", "invalid_source_name"))
                    continue
                if path.is_symlink():
                    reasons.append(SourceIssue(relative, "source_link_refused"))
                elif path.is_dir():
                    directories.append(path)
                else:
                    names.add(relative)
        except OSError:
            relative = directory.relative_to(root).as_posix()
            reasons.append(SourceIssue(relative, "source_directory_unavailable", 3))
    return names, reasons


def _read(root: Path, name: str) -> bytes | SourceIssue:
    path = root / name
    try:
        mode = path.stat(follow_symlinks=False).st_mode
        if not stat.S_ISREG(mode):
            return SourceIssue(name, "source_not_regular")
        with path.open("rb") as stream:
            data = stream.read(MAX_SOURCE_BYTES + 1)
    except OSError:
        return SourceIssue(name, "source_unavailable", 3)
    if len(data) > MAX_SOURCE_BYTES:
        return SourceIssue(name, "source_limit_exceeded")
    return data


def _header(year: int) -> list[str]:
    return [
        f"{LICENCE_TAG}: AGPL-3.0-or-later",
        "Commercial license available",
        f"© Concepts 1996–{year} Miroslav Šotek. All rights reserved.",
        f"© Code 2020–{year} Miroslav Šotek. All rights reserved.",
        "ORCID: 0009-0009-3560-0851",
        "Contact: www.anulum.li | protoscience@anulum.li",
    ]


def _copyrights(year: int) -> list[str]:
    return [f"1996-{year} {OWNER} (concepts)", f"2020-{year} {OWNER} (code)"]


def _header_years(name: str, text: str, sidecar: bool, years: range) -> list[int]:
    """Return the one admitted end year of a valid header, or nothing."""
    lines = text.splitlines()
    if name.lower().endswith(".md"):
        if not lines or lines[0] != "<!--" or len(lines) < 9 or lines[8] != "-->":
            return []
        fields = lines[1:8]
    elif sidecar:
        fields = lines[:7]
    else:
        if lines and lines[0].startswith("#!"):
            lines = lines[1:]
        before = "-- " if name.endswith(".lean") else "# "
        if any(not line.startswith(before) for line in lines[:7]):
            return []
        fields = [line.removeprefix(before) for line in lines[:7]]
    if (
        len(fields) != 7
        or not fields[6].startswith(PROJECT_PREFIX)
        or len(fields[6]) == len(PROJECT_PREFIX)
    ):
        return []
    return [year for year in years if fields[:6] == _header(year)]


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def _nonfinite(_value: str) -> NoReturn:
    raise ValueError("nonfinite JSON constant")


def _json_document(data: bytes) -> object:
    value: object = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=_pairs,
        parse_constant=_nonfinite,
        parse_int=Decimal,
        parse_float=Decimal,
    )
    pending: list[object] = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str):
            item.encode("utf-8")
        elif isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return value


def _text_issues(name: str, text: str, years: range, *, sidecar: bool) -> list[SourceIssue]:
    reasons: list[SourceIssue] = []
    stated = _header_years(name, text, sidecar, years)
    if not stated:
        reasons.append(SourceIssue(name, "native_header_invalid"))
    # In Markdown a hash sign stands in headings and prose; a declaration there has its own line or its own comment.
    before = {".md": r"<!--\s*", ".lean": r"--\s*"}.get(Path(name).suffix.lower(), r"#\s*")
    declarations = re.findall(
        rf"(?m)(?:^\s*|{before}){re.escape(LICENCE_TAG)}:\s*(.+?)\s*(?:-->)?\s*$", text
    )
    if declarations != ["AGPL-3.0-or-later"]:
        reasons.append(SourceIssue(name, "licence_declaration_conflict"))
    if sidecar:
        records = re.findall(r"(?m)^" + re.escape(COPYRIGHT_TAG) + r":(.*)$", text)
        records = [record.strip() for record in records]
        if (
            sorted(record for record in records if OWNER in record)
            not in [_copyrights(year) for year in stated or years]
            or len(records) != len(set(records))
            or any(not record or COPYRIGHT_TAG in record for record in records)
        ):
            reasons.append(SourceIssue(name, "copyright_records_invalid"))
    return reasons


def validate_source_provenance(root: Path, *, now: datetime | None = None) -> SourceReport:
    """Inspect actual public source headers, JSON sidecars and selected originals.

    Parameters
    ----------
    root : pathlib.Path
        Caller-selected source tree, never changed by this check.
    now : datetime.datetime or None, optional
        An aware moment whose UTC year is the last admitted end year of a header, or the present one.

    Returns
    -------
    SourceReport
        All source-attribution diagnoses in deterministic relative-path order.

    Notes
    -----
    Fixed cache/build/private locations are outside this source cohort. This is
    not a Git-index, complete-tree, dependency, native REUSE or domain check.
    Every other entry is inspected; unknown formats and links refuse. There is
    a 512-entry tree limit and a four-MiB limit per regular source. Original
    licence, branding and attribution-recipe bytes are selected by source.
    Invalid UTF-8 or NUL-containing root names return an invocation diagnosis.
    A header and the records of a JSON sidecar state one end year, from 2026 to the
    present one. Which files a change must bring to the present year is not judged here.
    """
    try:
        str(root).encode("utf-8")
        if "\0" in str(root):
            raise ValueError("invalid root")
    except ValueError:
        return SourceReport((SourceIssue("invocation", "invalid_root", 4),))
    if root.is_symlink():
        return SourceReport((SourceIssue("source_tree", "source_link_refused"),))
    present = datetime.now(UTC) if now is None else now.astimezone(UTC)
    years = range(FIRST_END_YEAR, present.year + 1)
    names, reasons = _source_paths(root)
    for name in sorted(names | SELECTED_ORIGINALS.keys()):
        data = _read(root, name)
        if isinstance(data, SourceIssue):
            reasons.append(data)
            continue
        if name in SELECTED_ORIGINALS:
            if hashlib.sha256(data).hexdigest() != SELECTED_ORIGINALS[name]:
                reasons.append(SourceIssue(name, "selected_original_changed"))
            continue
        if name.startswith("LICENSES/"):
            reasons.append(SourceIssue(name, "original_source_not_selected"))
            continue
        path = Path(name)
        sidecar = name.lower().endswith(".json.license")
        if path.suffix.lower() == ".json":
            sibling = name + ".license"
            if sibling not in names:
                reasons.append(SourceIssue(name, "exact_sidecar_not_enrolled"))
            try:
                document = _json_document(data)
            except (UnicodeError, ValueError, RecursionError, DecimalException):
                reasons.append(SourceIssue(name, "invalid_source_json"))
            else:
                if isinstance(document, dict):
                    for key in (LICENCE_TAG, "spdx_license_identifier"):
                        if key in document and document[key] != "AGPL-3.0-or-later":
                            reasons.append(SourceIssue(name, "json_licence_conflict"))
            continue
        if sidecar and name[:-8] not in names:
            reasons.append(SourceIssue(name, "orphan_json_sidecar"))
        recorded = RECORDED_TEXTS.fullmatch(name) is not None
        commented = path.suffix.lower() in COMMENT_SUFFIXES or path.name in COMMENT_NAMES
        if not (sidecar or recorded or commented):
            reasons.append(SourceIssue(name, "source_format_not_selected"))
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeError:
            reasons.append(SourceIssue(name, "invalid_source_utf8"))
        else:
            if not recorded:
                reasons.extend(_text_issues(name, text, years, sidecar=sidecar))
            elif not text.startswith("# serializer version: 1\n# name: "):
                # The snapshot library writes the whole file; REUSE.toml attributes it.
                reasons.append(SourceIssue(name, "recorded_texts_invalid"))
            if CHANGELOG_FRAGMENT.fullmatch(name) and not text.partition("-->")[2].strip():
                # A release takes only the text after the header into the changelog.
                reasons.append(SourceIssue(name, "changelog_fragment_empty"))
    ordered = tuple(sorted(reasons, key=lambda x: (x.path, x.code, x.exit_code)))
    return SourceReport(ordered)


class _Arguments(argparse.Namespace):
    root: str
    json: bool


def main(argv: list[str] | None = None, *, output: TextIO | None = None) -> int:
    """Run the read-only source-provenance CLI with controlled diagnostics.

    Parameters
    ----------
    argv : list of str or None, optional
        Command arguments, or the current process arguments.
    output : text stream or None, optional
        Report destination, defaulting to standard output.

    Returns
    -------
    int
        Zero for this complete named source check, 2 for refusal, 3 for
        unavailable input/output, and 4 for invalid invocation. Help is an
        informational operation and does not validate sources.
    """
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument(
        "--root", default=".", help="Source root; source files are never rewritten."
    )
    parser.add_argument("--json", action="store_true", help="Emit the scoped JSON report.")
    try:
        args, unknown = parser.parse_known_args(argv, namespace=_Arguments())
    except argparse.ArgumentError:
        report = SourceReport((SourceIssue("invocation", "invalid_arguments", 4),))
        json_output = True
    else:
        json_output = args.json
        report = (
            SourceReport((SourceIssue("invocation", "unknown_arguments", 4),))
            if unknown
            else validate_source_provenance(Path(args.root))
        )
    document = report.as_dict()
    text = (
        json.dumps(document, ensure_ascii=True, sort_keys=True, indent=2) + "\n"
        if json_output
        else "source_provenance: "
        + str(document["status"])
        + "\n"
        + "".join(f"{x.path}: {x.code}\n" for x in report.reasons)
    )
    destination = sys.stdout if output is None else output
    try:
        destination.write(text)
        destination.flush()
    except (OSError, ValueError):
        return max(3, report.exit_code)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(run_main(main))
