import io
import os
import sqlite3
import subprocess
import sys
import tarfile
from contextlib import closing
from pathlib import Path

import pytest
from bibliograph.copying import read_archive, write_archive
from bibliograph.errors import Conflict, InvalidRequest


def archive_of(data_dir: Path) -> bytes:
    target = io.BytesIO()
    write_archive(data_dir, target)
    return target.getvalue()


def test_archive_of_data_in_use(tmp_path: Path) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    (source / "libraries").mkdir(parents=True)
    (source / "files" / "books").mkdir(parents=True)
    (source / "files" / "books" / "a.pdf").write_bytes(b"%PDF")
    with closing(sqlite3.connect(source / "libraries" / "books.db")) as writer:
        writer.execute("PRAGMA journal_mode = WAL")
        writer.execute("CREATE TABLE items (title TEXT)")
        writer.execute("INSERT INTO items VALUES ('saved')")
        writer.commit()
        writer.execute("INSERT INTO items VALUES ('not yet saved')")
        assert (source / "libraries" / "books.db-wal").stat().st_size
        content = archive_of(source)

    with tarfile.open(fileobj=io.BytesIO(content)) as archive:
        assert archive.getnames() == ["libraries/books.db", "files/books/a.pdf"]
    read_archive(io.BytesIO(content), target)
    assert (target / "files" / "books" / "a.pdf").read_bytes() == b"%PDF"
    with closing(sqlite3.connect(target / "libraries" / "books.db")) as reader:
        assert reader.execute("SELECT title FROM items").fetchall() == [("saved",)]


def test_restore_overwrites_nothing(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("content")
    with pytest.raises(Conflict):
        read_archive(io.BytesIO(archive_of(tmp_path)), tmp_path)


def test_incomplete_archive(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "file").write_bytes(b"x" * 5000)
    with pytest.raises(InvalidRequest):
        read_archive(io.BytesIO(archive_of(source)[:3000]), tmp_path / "target")
    with pytest.raises(InvalidRequest):
        read_archive(io.BytesIO(b"no archive" * 100), tmp_path / "other")


def test_commands(tmp_path: Path) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    (source / "file").write_text("content")

    def run(command: str, data_dir: Path, content: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        environment = {**os.environ, "BIBLIOGRAPH_DATA_DIR": str(data_dir), "PYTHONPATH": os.pathsep.join(sys.path)}
        return subprocess.run(
            [sys.executable, "-m", "bibliograph", command],
            check=False,
            input=content,
            capture_output=True,
            env=environment,
        )

    backup = run("backup", source)
    assert backup.returncode == 0
    assert run("restore", target, backup.stdout).returncode == 0
    assert (target / "file").read_text() == "content"
    again = run("restore", target, backup.stdout)
    assert again.returncode == 1
    assert b"not empty" in again.stderr
