"""Settings of the users. What they mean is known only to the plugins of the client that offer them."""

import json
import sqlite3
import threading

from bibliograph.plugin_api import (
    Access,
    ClientEvent,
    CurrentUser,
    File,
    InvalidRequest,
    Permission,
    PluginContext,
    User,
    UserDeleted,
    get,
    migration,
    on,
    put,
)
from bibliograph.plugin_api import Plugin as BasePlugin
from pydantic import BaseModel, Field, JsonValue

MAX_SETTINGS = 1000
MAX_LENGTH = 20_000

DEFAULTS = "defaults"


class Values(BaseModel):
    """Settings to change. Null removes a setting, so that the default applies again."""

    values: dict[str, JsonValue] = Field(max_length=100)


class UserValues(BaseModel):
    """What applies for a user: own settings, then the defaults of the administrators, then those in the code."""

    own: dict[str, JsonValue]
    """The settings that the user has changed"""
    defaults: dict[str, JsonValue]
    """The defaults that administrators have set for everybody"""


class DefaultsChanged(ClientEvent, name="preferences.defaults_changed"):
    """An administrator has changed defaults."""

    def visible_to(self, user: User, access: Access) -> bool:
        return True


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

    def __init__(self, context: PluginContext):
        super().__init__(context)
        self._defaults_lock = threading.Lock()

    @on(UserDeleted)
    def forget_user(self, event: UserDeleted) -> None:
        """Delete the settings of the user."""
        with self.context.database.write() as connection:
            connection.execute("DELETE FROM preferences_values WHERE user_id = ?", (event.user,))

    @get("/values", Permission.VISIT)
    def get_values(self, user: CurrentUser) -> UserValues:
        """The settings of the user, and the defaults for everybody."""
        with self.context.database.read() as connection:
            rows = connection.execute("SELECT key, value FROM preferences_values WHERE user_id = ?", (user.id,))
            own = {row["key"]: json.loads(row["value"]) for row in rows}
        return UserValues(own=own, defaults=self._defaults())

    @put("/values", status_code=204)
    def set_values(self, change: Values, user: CurrentUser) -> None:
        """Change settings."""
        texts = _to_texts(change)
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

    @put("/defaults", Permission.ADMIN, status_code=204)
    def set_defaults(self, change: Values) -> None:
        """Change the defaults for all users. They apply to everybody who has not chosen something else."""
        _to_texts(change)
        with self._defaults_lock:
            changed = {**self._defaults(), **change.values}
            defaults: dict[str, JsonValue] = {key: value for key, value in changed.items() if value is not None}
            if len(defaults) > MAX_SETTINGS:
                raise InvalidRequest("There are too many settings")
            self.context.settings.set(DEFAULTS, defaults)
        self.context.emit(DefaultsChanged())

    def _defaults(self) -> dict[str, JsonValue]:
        defaults = self.context.settings.get(DEFAULTS)
        return defaults if isinstance(defaults, dict) else {}


def _to_texts(change: Values) -> dict[str, str | None]:
    """The values as JSON, None for those that are removed.

    Raises:
        InvalidRequest: If one is too long
    """
    texts = {key: None if value is None else json.dumps(value) for key, value in change.values.items()}
    if any(len(key) > 200 or len(text or "") > MAX_LENGTH for key, text in texts.items()):
        raise InvalidRequest("This setting is too long")
    return texts
