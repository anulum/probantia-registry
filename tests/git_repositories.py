# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — real git repositories for tests
"""Keep a store in a real git repository, with hooks and the settings of the user switched off."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from study_records import digest, put

#: No setting of this machine or its user, a fixed author, and no variable that leads elsewhere.
VARIABLES = {
    "PATH": os.environ["PATH"],
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "A tester",
    "GIT_AUTHOR_EMAIL": "tester@example.org",
    "GIT_AUTHOR_DATE": "1766822400 +0000",
    "GIT_COMMITTER_NAME": "A tester",
    "GIT_COMMITTER_EMAIL": "tester@example.org",
    "GIT_COMMITTER_DATE": "1766822400 +0000",
}


def git(folder: Path, *arguments: str, given: bytes | None = None) -> str:
    """Run git in a folder and return what it prints; a failure fails the test."""
    ended = subprocess.run(
        ["git", "-c", f"core.hooksPath={os.devnull}", *arguments],
        cwd=folder,
        env=VARIABLES,
        input=given,
        stdout=subprocess.PIPE,
        check=True,
    )
    return ended.stdout.decode().strip()


def outside(folder: Path) -> Path:
    """Make a folder that git counts to no repository, also when the tests run inside of one."""
    folder.mkdir()
    (folder / ".git").write_text("gitdir: gone\n", encoding="utf-8")
    return folder


class Repository:
    """A repository with a store in one folder of it."""

    def __init__(self, root: Path, store: str = "records", *options: str) -> None:
        self.root = root
        self.root.mkdir(exist_ok=True)
        git(root, "init", "--quiet", "--initial-branch=main", *options)
        self.store = root / store
        self.store.mkdir(exist_ok=True)

    def add(self, text: str) -> str:
        """Lay archived bytes with their sidecar, and return their path inside the store."""
        path = f"original/{digest(text)}"
        put(self.store, path, text.encode())
        return path

    def commit(self, message: str = "Change the store") -> str:
        """Commit everything as it lies on the disk, and return the commit."""
        git(self.root, "add", "--all")
        git(self.root, "commit", "--quiet", "--allow-empty", f"--message={message}")
        return self.head()

    def added(self, text: str) -> str:
        """Lay archived bytes and commit them; return their path."""
        path = self.add(text)
        self.commit(f"Add {text}")
        return path

    def head(self) -> str:
        """Return the newest commit."""
        return git(self.root, "rev-parse", "HEAD")

    def merge(self, *branches: str, change: Callable[[], object] = lambda: None) -> str:
        """Merge branches as they are, change something in the merge itself, and commit both."""
        git(self.root, "merge", "--quiet", "--no-commit", "--no-ff", *branches)
        change()
        return self.commit("Merge")
