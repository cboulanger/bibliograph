"""Settings of the core, which administrators change in the client."""

from bibliograph.access import LoginRules
from bibliograph.plugin_settings import PluginSettings, SettingField
from bibliograph.schema import CORE
from bibliograph.settings_store import SettingsStore

FIELDS = [
    SettingField(
        id="login_message",
        labels={"en": "Message on the login page", "de": "Hinweis auf der Anmeldeseite"},
        help={
            "en": "Everybody can read it, also without login. Addresses that start with https:// become links.",
            "de": "Alle können ihn lesen, auch ohne Anmeldung. Adressen, die mit https:// beginnen, werden zu Links.",
        },
        kind="long",
    ),
    SettingField(
        id="session_days",
        labels={"en": "Days until an unused session ends", "de": "Tage, bis eine ungenutzte Sitzung endet"},
        help={
            "en": "A shorter time also ends sessions that already exist.",
            "de": "Eine kürzere Zeit beendet auch Sitzungen, die es schon gibt.",
        },
        kind="number",
        default=14,
        minimum=1,
        maximum=365,
    ),
    SettingField(
        id="login_attempts",
        labels={"en": "Failed logins until a pause", "de": "Fehlgeschlagene Anmeldungen bis zu einer Pause"},
        help={
            "en": "They count for the same user name and the same network address.",
            "de": "Sie zählen für denselben Benutzernamen und dieselbe Netzwerkadresse.",
        },
        kind="number",
        default=10,
        minimum=3,
        maximum=1000,
    ),
    SettingField(
        id="login_minutes",
        labels={"en": "Minutes until a failed login is forgotten", "de": "Minuten, bis ein Fehlversuch vergessen ist"},
        kind="number",
        default=5,
        minimum=1,
        maximum=1440,
    ),
    SettingField(
        id="new_users_create",
        labels={"en": "New users may create libraries", "de": "Neue Benutzer dürfen Bibliotheken anlegen"},
        help={
            "en": "This applies to users who are added from now on, also with their first login through another system. You can change it for each user in “Users and projects”.",
            "de": "Das gilt für Benutzer, die ab jetzt dazukommen, auch durch ihre erste Anmeldung über ein anderes System. Für einzelne Benutzer können Sie es unter „Benutzer und Projekte“ ändern.",
        },
        kind="boolean",
        default=False,
    ),
]


class CoreSettings(PluginSettings):
    """The settings of the core. They are read each time they are needed, so changes apply at once."""

    def __init__(self, store: SettingsStore):
        super().__init__(CORE, store, FIELDS)

    def login_rules(self) -> LoginRules:
        """The rules for logins and sessions."""
        return LoginRules(
            session_lifetime=self.number("session_days") * 24 * 3600.0,
            attempts=self.number("login_attempts"),
            window=self.number("login_minutes") * 60.0,
        )

    def new_users_create(self) -> bool:
        """Whether users who are added now may create libraries."""
        return self.flag("new_users_create")

    def login_message(self) -> str:
        """Plain text for the login page."""
        return self.text("login_message")
