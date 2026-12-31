"""Temporary accounts for visitors, for a public demo."""

import ipaddress
import secrets
import sqlite3
import threading
import time
from collections import deque

from bibliograph.plugin_api import (
    KEY_LETTERS,
    ExternalUser,
    File,
    Forbidden,
    GuestLogin,
    PluginContext,
    PluginSettings,
    SettingField,
    TooManyAttempts,
    User,
    UserDeleted,
    migration,
    on,
    on_start,
    provides,
)
from bibliograph.plugin_api import Plugin as BasePlugin

CHECK_INTERVAL = 600.0
"""Seconds between two searches for guests to delete"""
HOUR = 3600.0
DAY = 24 * HOUR
MEGABYTE = 1_000_000

FIELDS = [
    SettingField(
        id="days",
        labels={"en": "Days until a guest is deleted", "de": "Tage, bis ein Gast gelöscht wird"},
        help={
            "en": "They count from the last visit. Guests who log out are deleted soon after, because they cannot return.",
            "de": "Sie zählen ab dem letzten Besuch. Gäste, die sich abmelden, werden bald danach gelöscht, weil sie nicht zurückkommen können.",
        },
        kind="number",
        default=7,
        minimum=1,
        maximum=365,
    ),
    SettingField(
        id="guests",
        labels={"en": "Guests at the same time", "de": "Gäste zur gleichen Zeit"},
        help={
            "en": "If there are so many, others have to wait until one is deleted.",
            "de": "Wenn es so viele gibt, müssen andere warten, bis einer gelöscht wird.",
        },
        kind="number",
        default=200,
        minimum=1,
        maximum=10_000,
    ),
    SettingField(
        id="per_hour",
        labels={
            "en": "New guests per hour from the same network address",
            "de": "Neue Gäste pro Stunde von derselben Netzwerkadresse",
        },
        help={
            "en": "The computers of an institution often share one address. Increase the number before a course.",
            "de": "Die Computer einer Einrichtung haben oft dieselbe Adresse. Erhöhen Sie die Zahl vor einem Kurs.",
        },
        kind="number",
        default=5,
        minimum=1,
        maximum=10_000,
    ),
    SettingField(
        id="megabytes",
        labels={"en": "Megabytes that a guest can upload", "de": "Megabyte, die ein Gast hochladen kann"},
        help={
            "en": "In total. Everything that a guest sends to the server counts, also changes of items.",
            "de": "Insgesamt. Alles zählt, was ein Gast an den Server sendet, auch Änderungen an Einträgen.",
        },
        kind="number",
        default=20,
        minimum=1,
        maximum=10_000,
    ),
]


class Guests(GuestLogin):
    """Creates guests, within the limits of the settings."""

    def __init__(self, context: PluginContext, settings: PluginSettings):
        self._context = context
        self._settings = settings
        self._arrivals: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def notice(self) -> dict[str, str]:
        """How long the account lasts."""
        days = self._settings.number("days")
        return {
            "en": f"This is a demo. You get an account of your own, which is deleted {_days(days, 'day', 'days')} after your last visit, or when you log out.",
            "de": f"Dies ist eine Demo. Sie bekommen ein eigenes Konto, das {_days(days, 'Tag', 'Tage')} nach Ihrem letzten Besuch gelöscht wird, oder wenn Sie sich abmelden.",
        }

    def admit(self, client: str) -> ExternalUser:
        """A guest with a random name."""
        self.delete_old()
        if len(self._context.access.guests(self._context.plugin_id)) >= self._settings.number("guests"):
            raise TooManyAttempts("There are too many guests at the moment, please try again later")
        self._count_arrival(client)
        name = "".join(secrets.choice(KEY_LETTERS) for _ in range(8)).lower()
        return ExternalUser(username=f"guest-{name}", name="Guest")

    def _count_arrival(self, client: str) -> None:
        now = time.monotonic()
        for network, arrivals in list(self._arrivals.items()):
            while arrivals and arrivals[0] <= now - HOUR:
                arrivals.popleft()
            if not arrivals:
                del self._arrivals[network]
        arrivals = self._arrivals.setdefault(_network(client), deque())
        if len(arrivals) >= self._settings.number("per_hour"):
            raise TooManyAttempts("There were too many new guests from your network, please try again in an hour")
        arrivals.append(now)

    def count_upload(self, user: User, size: int) -> None:
        """Add up what a guest sends."""
        limit = self._settings.number("megabytes")
        with self._context.database.write() as connection:
            row = connection.execute("SELECT size FROM guest_login_uploads WHERE user_id = ?", (user.id,)).fetchone()
            total = size + (row["size"] if row else 0)
            if total > limit * MEGABYTE:
                raise Forbidden(f"Guests can send at most {limit} MB to the server")
            connection.execute(
                "INSERT INTO guest_login_uploads VALUES (?, ?) ON CONFLICT (user_id) DO UPDATE SET size = excluded.size",
                (user.id, total),
            )

    def delete_old(self) -> None:
        """Delete the guests who were not here for a long time, or who cannot return."""
        access = self._context.access
        oldest = time.time() - self._settings.number("days") * DAY
        # The thread of the plugin and a new guest can come here at the same time
        with self._lock:
            for guest in access.guests(self._context.plugin_id):
                if guest.last_used is None or guest.last_used < oldest:
                    access.delete_user(guest.user.id)
                    self._context.logger.info("Deleted the guest '%s'", guest.user.username)


class Plugin(BasePlugin):
    """The server side of the plugin."""

    @migration(File.APP, 1)
    def create_table(self, connection: sqlite3.Connection) -> None:
        """How much each guest has sent."""
        connection.execute("CREATE TABLE guest_login_uploads (user_id TEXT PRIMARY KEY, size INTEGER NOT NULL)")

    def __init__(self, context: PluginContext):
        super().__init__(context)
        self._settings = PluginSettings(context.plugin_id, context.settings, FIELDS)
        self._guests = Guests(context, self._settings)

    @provides(PluginSettings)
    def plugin_settings(self) -> PluginSettings:
        """The limits."""
        return self._settings

    @provides(GuestLogin)
    def guest_login(self) -> GuestLogin:
        """Lets visitors in."""
        return self._guests

    @on_start
    def start(self) -> None:
        """Start the thread that deletes guests."""
        self._stopped = threading.Event()
        thread = threading.Thread(target=self._run, name="guest_login", daemon=True)
        self.context.on_stop(lambda: thread.join(timeout=10))
        self.context.on_stop(self._stopped.set)
        thread.start()

    @on(UserDeleted)
    def forget_user(self, event: UserDeleted) -> None:
        """Forget how much a guest has sent."""
        with self.context.database.write() as connection:
            connection.execute("DELETE FROM guest_login_uploads WHERE user_id = ?", (event.user,))

    def _run(self) -> None:
        while not self._stopped.wait(CHECK_INTERVAL):
            try:
                self._guests.delete_old()
            except Exception:
                self.context.logger.exception("Old guests could not be deleted")


def _days(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def _network(client: str) -> str:
    """The address, or for IPv6 the network, of which one visitor has all addresses."""
    try:
        address = ipaddress.ip_address(client)
    except ValueError:
        return client
    return client if address.version == 4 else str(ipaddress.ip_network((address, 64), strict=False))
