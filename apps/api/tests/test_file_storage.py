import os
import stat
import subprocess
from pathlib import Path

import pytest

from inkfield.infrastructure.storage import FileStore, StorageUnavailable


@pytest.fixture
def store(tmp_path: Path) -> FileStore:
    store = FileStore(tmp_path / "documents")
    store.prepare()
    return store


def assert_private(path: Path) -> None:
    if os.name == "nt":
        command = ["icacls", str(path)]
        listing = subprocess.run(command, capture_output=True, text=True, check=True).stdout  # noqa: S603
        entries = [line for line in listing.splitlines() if ":(" in line]
        # Owner, the system and administrators only. A folder here inherits nothing.
        assert len(entries) == 3, listing
        assert path.is_file() or "(I)" not in listing, listing
    else:
        assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def test_folders_and_stored_files_are_private(store: FileStore) -> None:
    temporary = store.new_temp()
    temporary.write_bytes(b"made up")

    assert temporary.parent == store.root / "tmp"
    assert_private(store.root / "tmp")
    assert_private(temporary)

    store.keep(temporary, "a.pdf")

    assert (store.root / "files" / "a.pdf").read_bytes() == b"made up"
    assert not temporary.exists()
    assert_private(store.root / "files")
    assert_private(store.root / "files" / "a.pdf")


@pytest.mark.skipif(os.name == "nt", reason="Windows permissions are set only at creation")
def test_permissions_are_applied_again_at_start(store: FileStore) -> None:
    (store.root / "files").chmod(0o755)

    store.prepare()

    assert_private(store.root / "files")


def test_removing_is_safe_to_repeat(store: FileStore) -> None:
    temporary = store.new_temp()
    store.keep(temporary, "a.png")

    store.remove("a.png")
    store.remove("a.png")

    assert not (store.root / "files" / "a.png").exists()


def test_a_folder_that_disappeared_is_not_recreated(tmp_path: Path) -> None:
    store = FileStore(tmp_path / "never-made")

    for call in (store.require, store.new_temp, lambda: store.remove("a.pdf")):
        with pytest.raises(StorageUnavailable):
            call()
    assert not store.root.exists()


def test_a_stored_file_can_be_found(tmp_path: Path) -> None:
    store = FileStore(tmp_path / "store")
    store.prepare()
    (tmp_path / "store" / "files" / "a.pdf").write_bytes(b"x")

    # A second process, such as the worker, never calls prepare().
    reader = FileStore(tmp_path / "store")

    assert reader.find("a.pdf") == tmp_path / "store" / "files" / "a.pdf"
    assert reader.find("missing.pdf") is None


def test_finding_creates_nothing_if_the_folders_are_absent(tmp_path: Path) -> None:
    store = FileStore(tmp_path / "wrong")

    with pytest.raises(StorageUnavailable):
        store.find("a.pdf")

    assert not (tmp_path / "wrong").exists()
