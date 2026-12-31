# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — folders and files of a store
"""Open the folders of a store without following a link, read whole files and write each one once.

Every access goes through the open folder, so that nobody can exchange a folder on the way to the
file. Only a regular file with one name is read: a link, a pipe, a device or a file with a second
name could change behind the name.
"""

from __future__ import annotations

import errno
import os
import stat
from collections.abc import Generator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from probantia_registry.findings import StoreError

# The envelope boundary of a record, which archived bytes share.
MAX_FILE_BYTES = 16 * 1024 * 1024
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_UNNAMED = os.O_WRONLY | os.O_TMPFILE | os.O_CLOEXEC


def shown(name: str) -> str:
    """Return a file name as text for a report; a byte that is no UTF-8 becomes an escape."""
    return name.encode("utf-8", "backslashreplace").decode("utf-8")


def _read(name: str | Path, folder: int | None, place: str) -> bytes:
    """Return the content of a regular file with one name, looked up in an open folder or as given."""
    try:
        descriptor = os.open(name, _FILE, dir_fd=folder)
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENXIO):  # a link, or a socket
            raise StoreError("not_regular_file", place) from error
        raise
    try:
        found = os.fstat(descriptor)
        if not stat.S_ISREG(found.st_mode):
            raise StoreError("not_regular_file", place)
        if found.st_nlink != 1:
            raise StoreError("not_single_link", place)
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    finally:
        os.close(descriptor)
    if len(data) > MAX_FILE_BYTES:
        raise StoreError("file_too_large", place)
    return data


def read_outside(path: Path) -> bytes:
    """Return the content of a file that lies outside a store, under the rules for one inside.

    The refusals are those of :meth:`Folder.read`, with the name of the file as their path. A link
    among the folders before the file is followed.
    """
    return _read(path, None, shown(path.name))


@dataclass(frozen=True, slots=True)
class Folder:
    """One open folder of a store, with its path inside the store; the store's own is empty."""

    descriptor: int
    path: str

    def place(self, name: str) -> str:
        """Return the path of an entry inside the store, for a report."""
        return f"{self.path}/{shown(name)}" if self.path else shown(name)

    def read(self, name: str) -> bytes:
        """Return the content of one file.

        A name that is no regular file with one name, or a file that is longer than a record may
        be, is refused with :class:`StoreError`. A file that is not there or cannot be read raises
        ``OSError``.
        """
        return _read(name, self.descriptor, self.place(name))

    def put(self, name: str, data: bytes) -> bool:
        """Store bytes under a new name, whole or not at all, and say whether the name was free.

        The bytes are written and synchronised in a file that has no name yet, and a link then
        gives it the asked name. Whatever stops the program before leaves nothing. The new name
        outlives a crash of the system after :meth:`synchronise`.
        """
        unnamed = os.open(".", _UNNAMED, 0o666, dir_fd=self.descriptor)
        with os.fdopen(unnamed, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            source = f"/proc/self/fd/{handle.fileno()}"
            try:
                os.link(source, name, dst_dir_fd=self.descriptor, follow_symlinks=True)
            except FileExistsError:
                return False
        return True

    def synchronise(self) -> None:
        """Bring the names in the folder to the disk, also those that another program gave."""
        os.fsync(self.descriptor)

    @contextmanager
    def folder(self, name: str, *, make: bool = False) -> Generator[Folder]:
        """Open a folder in this one, after making it when that is asked and it is not there."""
        if make:
            with suppress(FileExistsError):
                os.mkdir(name, dir_fd=self.descriptor)
            self.synchronise()
        try:
            descriptor = os.open(name, _FOLDER, dir_fd=self.descriptor)
        except OSError as error:
            if error.errno in (errno.ELOOP, errno.ENOTDIR):  # a link, or no folder
                raise StoreError("not_a_folder", self.place(name)) from error
            raise
        try:
            yield Folder(descriptor, self.place(name))
        finally:
            os.close(descriptor)


@contextmanager
def open_store(root: Path) -> Generator[Folder]:
    """Open the folder of a store; a path that is itself a link or no folder raises ``OSError``."""
    descriptor = os.open(root, _FOLDER)
    try:
        yield Folder(descriptor, "")
    finally:
        os.close(descriptor)


def read_below(root: Path, path: str) -> bytes:
    """Return the content of a file at a path below a folder, under the rules for one in a store.

    The path has slashes and no part that leads back. No folder on the way may be a link; such a
    folder is refused like one inside a store.
    """
    *folders, name = path.split("/")
    with ExitStack() as opened:
        place = opened.enter_context(open_store(root))
        for folder in folders:
            place = opened.enter_context(place.folder(folder))
        return place.read(name)
