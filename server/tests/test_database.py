import sqlite3
import threading
from pathlib import Path

import pytest
from bibliograph.access import User
from bibliograph.database import Database, DatabaseError, Migration, sql
from bibliograph.errors import Conflict, InvalidRequest, LibraryUnavailable, NotFound
from bibliograph.libraries import Libraries
from bibliograph.schema import APP_MIGRATIONS

FIRST = sql("a", 1, "CREATE TABLE a (value TEXT)")
SECOND = sql("a", 2, "ALTER TABLE a ADD COLUMN other TEXT; INSERT INTO a VALUES ('x', 'y')")
OTHER = sql("b", 1, "CREATE TABLE b (value TEXT)")
BROKEN = sql("c", 1, "CREATE TABLE c (value TEXT); CREATE TABLE a (value TEXT)")


def tables(database: Database) -> set[str]:
    with database.read() as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name != 'schema_versions'")
        return {row["name"] for row in rows}


def test_each_component_has_its_own_version(tmp_path: Path) -> None:
    migrations = [FIRST]
    database = Database(tmp_path / "x.db", lambda: migrations)
    assert tables(database) == {"a"}
    migrations += [OTHER, SECOND]  # The open file is updated as well
    assert tables(database) == {"a", "b"}
    with database.read() as connection:
        assert tuple(connection.execute("SELECT * FROM a").fetchone()) == ("x", "y")
    migrations.remove(OTHER)  # Tables of a plugin that is gone stay
    assert tables(Database(tmp_path / "x.db", lambda: migrations)) == {"a", "b"}


def test_failed_migration_changes_nothing(tmp_path: Path) -> None:
    Database(tmp_path / "x.db", lambda: [FIRST]).migrate()
    with pytest.raises(DatabaseError):
        Database(tmp_path / "x.db", lambda: [FIRST, SECOND, BROKEN]).migrate()
    database = Database(tmp_path / "x.db", lambda: [FIRST])
    assert tables(database) == {"a"}


@pytest.mark.parametrize("migrations", [[SECOND], [FIRST, FIRST]])
def test_versions_have_no_gaps(tmp_path: Path, migrations: list[Migration]) -> None:
    with pytest.raises(DatabaseError, match="missing or defined twice"):
        Database(tmp_path / "x.db", lambda: migrations).migrate()


def test_refuses_files_of_newer_versions(tmp_path: Path) -> None:
    Database(tmp_path / "x.db", lambda: [FIRST, SECOND]).migrate()
    with pytest.raises(DatabaseError, match="newer version"):
        Database(tmp_path / "x.db", lambda: [FIRST]).migrate()


def test_transactions(tmp_path: Path) -> None:
    database = Database(tmp_path / "x.db", lambda: [FIRST])
    with pytest.raises(ValueError), database.write() as connection:
        connection.execute("INSERT INTO a VALUES ('lost')")
        raise ValueError
    with pytest.raises(sqlite3.OperationalError), database.read() as connection:
        connection.execute("INSERT INTO a VALUES ('lost')")

    def add() -> None:
        for _ in range(20):
            with database.write() as connection:
                count = connection.execute("SELECT count(*) FROM a").fetchone()[0]
                connection.execute("INSERT INTO a VALUES (?)", (count,))

    threads = [threading.Thread(target=add) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with database.read() as connection:
        assert connection.execute("SELECT count(DISTINCT value) FROM a").fetchone()[0] == 100


def test_backup(tmp_path: Path) -> None:
    database = Database(tmp_path / "x.db", lambda: [FIRST, SECOND])
    database.migrate()
    database.backup(tmp_path / "copy.db")
    copy = sqlite3.connect(tmp_path / "copy.db")
    assert copy.execute("SELECT * FROM a").fetchall() == [("x", "y")]
    copy.close()


def test_libraries(tmp_path: Path) -> None:
    app = Database(tmp_path / "app.db", lambda: APP_MIGRATIONS)
    libraries = Libraries(app, tmp_path / "libraries", lambda: [FIRST])
    libraries.add("one", "One")
    libraries.add("two", "Two")
    assert (tmp_path / "libraries" / "one.db").exists()
    with pytest.raises(Conflict):
        libraries.add("one", "Again")
    for wrong in ("../one", "", "A", "a/b"):
        with pytest.raises(InvalidRequest):
            libraries.add(wrong, "Wrong")
    with pytest.raises(NotFound):
        libraries.open("three")

    libraries.close(idle_for=0)
    libraries.delete("one")
    assert [library.id for library in libraries.list()] == ["two"]
    assert [path.name for path in (tmp_path / "libraries").glob("one*")] == []


def test_ids_from_names(tmp_path: Path) -> None:
    database = Database(tmp_path / "app.db", lambda: APP_MIGRATIONS)
    with database.write() as connection:
        connection.execute("INSERT INTO users (id, username, name) VALUES ('1', 'ann', 'Ann')")
    ann = User("1", "ann", "Ann", "", is_admin=False)
    libraries = Libraries(database, tmp_path / "libraries", list)
    names = ["Reading list", "Reading  list!", "Straße & Öffentlichkeit", "Βιβλία", "Книги", "x" * 100]
    ids = [libraries.add_for(ann, name).id for name in names]
    assert ids == ["reading-list", "reading-list-2", "strasse-offentlichkeit", "library", "library-2", "x" * 50]
    # A link to a deleted library never leads to another one
    libraries.delete("reading-list")
    assert libraries.add_for(ann, "Reading list").id == "reading-list-3"
    with pytest.raises(InvalidRequest):
        libraries.add_for(ann, " ")


def test_damaged_library_does_not_affect_others(tmp_path: Path) -> None:
    app = Database(tmp_path / "app.db", lambda: APP_MIGRATIONS)
    libraries = Libraries(app, tmp_path / "libraries", lambda: [FIRST])
    libraries.add("one", "One")
    libraries.add("two", "Two")
    libraries.close(idle_for=0)
    (tmp_path / "libraries" / "one.db").write_text("no database, but long enough to be one" * 100)
    libraries = Libraries(app, tmp_path / "libraries", lambda: [FIRST])
    with pytest.raises(LibraryUnavailable):
        libraries.open("one")
    assert tables(libraries.open("two")) == {"a"}


def keep(current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
    """Changes nothing."""


def values(database: Database) -> list[str]:
    with database.read() as connection:
        return [row[0] for row in connection.execute("SELECT value FROM a ORDER BY value")]


def test_replace_with_an_older_file(tmp_path: Path) -> None:
    migrations = [FIRST]
    database = Database(tmp_path / "x.db", lambda: migrations)
    with database.write() as connection:
        connection.execute("INSERT INTO a VALUES ('old')")
    database.backup(tmp_path / "old.db")
    migrations.append(OTHER)
    with database.write() as connection:
        connection.execute("UPDATE a SET value = 'new'")

    def adjust(current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
        text = current.execute("SELECT value FROM a").fetchone()[0]
        restored.execute("INSERT INTO a VALUES (?)", (f"after {text}",))

    with database.read() as reader:  # Goes on with the content that it has seen before
        assert reader.execute("SELECT value FROM a").fetchone()[0] == "new"
        database.replace(tmp_path / "old.db", adjust)
        assert reader.execute("SELECT value FROM a").fetchone()[0] == "new"
    assert values(database) == ["after new", "old"]
    assert tables(database) == {"a", "b"}
    assert values(Database(tmp_path / "x.db", lambda: migrations)) == ["after new", "old"]
    assert not list(tmp_path.glob("*.new*"))


def test_replace_with_a_file_that_cannot_be_used(tmp_path: Path) -> None:
    Database(tmp_path / "newer.db", lambda: [FIRST, SECOND]).migrate()
    (tmp_path / "damaged.db").write_bytes(b"no database" * 1000)
    database = Database(tmp_path / "x.db", lambda: [FIRST])
    with database.write() as connection:
        connection.execute("INSERT INTO a VALUES ('stays')")

    def fail(current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
        raise ValueError

    database.backup(tmp_path / "good.db")
    for name in ("newer.db", "damaged.db", "missing.db"):
        with pytest.raises(DatabaseError):
            database.replace(tmp_path / name, keep)
    with pytest.raises(ValueError):
        database.replace(tmp_path / "good.db", fail)
    assert values(database) == ["stays"]
    assert not list(tmp_path.glob("x.db.new*"))


def test_replace_while_others_write(tmp_path: Path) -> None:
    database = Database(tmp_path / "x.db", lambda: [FIRST])
    database.backup(tmp_path / "empty.db")
    done = threading.Event()
    errors: list[str] = []

    def write() -> None:
        while not done.is_set():
            try:
                with database.write() as connection:
                    connection.execute("INSERT INTO a VALUES ('x')")
                    connection.execute("INSERT INTO a VALUES ('y')")
                found = values(database)
                assert found.count("x") == found.count("y")
            except (sqlite3.Error, DatabaseError, AssertionError) as error:
                errors.append(repr(error))
                return

    threads = [threading.Thread(target=write) for _ in range(4)]
    for thread in threads:
        thread.start()
    for _ in range(20):
        database.replace(tmp_path / "empty.db", keep)
    done.set()
    for thread in threads:
        thread.join()
    assert not errors
    with database.read() as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
