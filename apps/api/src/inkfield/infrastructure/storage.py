"""The only code that touches stored files, so another kind of storage can replace it."""

import os
import tempfile
from pathlib import Path

# On Linux this keeps other users out. Python (3.12.4+) applies matching Windows permissions.
_PRIVATE = 0o700


class StorageUnavailable(Exception):
    pass


class FileStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._files = root / "files"
        self._tmp = root / "tmp"
        self._prepared = False

    def prepare(self) -> None:
        """Create the folders. Called once at startup, never later."""
        self.root.mkdir(parents=True, exist_ok=True)
        for folder in (self._files, self._tmp):
            folder.mkdir(mode=_PRIVATE, exist_ok=True)
            if os.name != "nt":
                folder.chmod(_PRIVATE)
        self._prepared = True  # Not reached if privacy could not be set.

    def require(self) -> None:
        try:
            ready = self._prepared and self._files.is_dir() and self._tmp.is_dir()
        except OSError as error:
            raise StorageUnavailable from error
        if not ready:
            raise StorageUnavailable

    def new_temp(self) -> Path:
        self.require()
        try:
            handle, name = tempfile.mkstemp(dir=self._tmp)
            os.close(handle)
        except OSError as error:
            raise StorageUnavailable from error
        return Path(name)

    def find(self, name: str) -> Path | None:
        """A stored file, or None if it is not there. Needs no prepare() and creates nothing."""
        try:
            if not self._files.is_dir():
                raise StorageUnavailable
            path = self._files / name
            return path if path.is_file() else None
        except OSError as error:
            raise StorageUnavailable from error

    def read_head(self, temporary: Path) -> bytes:
        """The first bytes, which identify the type of file."""
        try:
            with temporary.open("rb") as file:
                return file.read(8)
        except OSError as error:  # For example, removed by antivirus.
            raise StorageUnavailable from error

    def keep(self, temporary: Path, name: str) -> None:
        try:
            temporary.replace(self._files / name)
        except OSError as error:
            raise StorageUnavailable from error

    def remove(self, name: str) -> None:
        """Delete a stored file. One that is already missing is not an error."""
        self.require()
        try:
            (self._files / name).unlink(missing_ok=True)
        except OSError as error:
            raise StorageUnavailable from error
