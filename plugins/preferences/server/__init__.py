"""Settings of the users. What they mean is known only to the plugins of the client that offer them."""

import json
import sqlite3

from bibliograph.plugin_api import (
    Access,
    ClientEvent,
    CurrentUser,
    File,
    InvalidRequest,
    User,
    get,
    migration,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

MAX_SETTINGS = 1000
MAX_LENGTH = 20_000


class Values(BaseModel):
    """Settings to change. Null removes a setting, so that the default applies again."""

    values: dict[str, JsonValue] = Field(max_length=100)


class PreferencesChanged(ClientEvent, name="preferences.changed"):
    """A user has changed settings, perhaps in another window."""

    user: str

    def visible_to(self, user: User, access: Access) -> bool:
        return user.id == self.user


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.APP, 1)
    def create_table(self, connection: sqlite3.Connection) -> None:
        """One row for each setting that is not at its default."""
        connection.execute(
            "CREATE TABLE preferences_values "
            "(user_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (user_id, key))"
        )

    @get("/values")
    def get_values(self, user: CurrentUser) -> dict[str, JsonValue]:
        """The settings that the user has changed."""
        with self.context.database.read() as connection:
            rows = connection.execute("SELECT key, value FROM preferences_values WHERE user_id = ?", (user.id,))
            return {row["key"]: json.loads(row["value"]) for row in rows}

    @put("/values", status_code=204)
    def set_values(self, change: Values, user: CurrentUser) -> None:
        """Change settings."""
        texts = {key: None if value is None else json.dumps(value) for key, value in change.values.items()}
        if any(len(key) > 200 or len(text or "") > MAX_LENGTH for key, text in texts.items()):
            raise InvalidRequest("This setting is too long")
        with self.context.database.write() as connection:
            for key, text in texts.items():
                if text is None:
                    connection.execute("DELETE FROM preferences_values WHERE user_id = ? AND key = ?", (user.id, key))
                else:
                    connection.execute(
                        "INSERT INTO preferences_values VALUES (?, ?, ?) "
                        "ON CONFLICT (user_id, key) DO UPDATE SET value = excluded.value",
                        (user.id, key, text),
                    )
            [count] = connection.execute(
                "SELECT COUNT(*) FROM preferences_values WHERE user_id = ?", (user.id,)
            ).fetchone()
            if count > MAX_SETTINGS:
                raise InvalidRequest("There are too many settings")
        self.context.emit(PreferencesChanged(user=user.id))
