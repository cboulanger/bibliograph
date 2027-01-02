"""Settings that can change while the application runs, as JSON values in `app.db`."""

import json

from pydantic import JsonValue

from bibliograph.database import Database


class SettingsStore:
    """Settings of one owner: the core or a plugin. The keys of different owners cannot collide."""

    def __init__(self, database: Database, owner: str):
        self._database = database
        self._owner = owner

    def get(self, key: str, default: JsonValue = None) -> JsonValue:
        """The value of a setting, or the default if it was never set."""
        with self._database.read() as connection:
            row = connection.execute("SELECT value FROM settings WHERE key = ?", (self._key(key),)).fetchone()
        if row is None:
            return default
        value: JsonValue = json.loads(row["value"])
        return value

    def set(self, key: str, value: JsonValue) -> None:
        """Store a setting."""
        with self._database.write() as connection:
            connection.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (self._key(key), json.dumps(value)),
            )

    def delete(self, key: str) -> None:
        """Remove a setting, so that the default applies again."""
        with self._database.write() as connection:
            connection.execute("DELETE FROM settings WHERE key = ?", (self._key(key),))

    def find(self, prefix: str) -> dict[str, JsonValue]:
        """All settings that begin with a prefix, by the rest of their keys."""
        start = self._key(prefix)
        with self._database.read() as connection:
            rows = connection.execute(
                "SELECT key, value FROM settings WHERE substr(key, 1, ?) = ?", (len(start), start)
            ).fetchall()
        return {row["key"].removeprefix(start): json.loads(row["value"]) for row in rows}

    def _key(self, key: str) -> str:
        return f"{self._owner}.{key}"
