"""Encrypted storage of API keys and passwords, per user or for the whole installation."""

import logging
import os
import threading
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from bibliograph.access import User
from bibliograph.database import Database
from bibliograph.errors import Conflict, Forbidden, InvalidRequest, NotFound, SecretRequired

logger = logging.getLogger(__name__)

KEY_FILE = "secrets.key"


class SecretScope(StrEnum):
    """Who has the secret of a service."""

    USER = "user"
    """Each user has their own"""
    INSTALLATION = "installation"
    """There is one for everybody, which only administrators can change"""


@dataclass(frozen=True)
class SecretService:
    """A service that needs a secret."""

    id: str
    label: str
    """Name of the service, shown to the user"""
    scope: SecretScope = SecretScope.USER
    description: str = ""
    """What the secret is used for"""
    help_url: str = ""
    """Where the user can get one"""


class SecretStore:
    """Stores secrets in `app.db`. Values never appear in the API, in logs or in errors."""

    def __init__(self, database: Database, data_dir: Path, key: str):
        """
        Args:
            database: `app.db`
            data_dir: Directory for the key file, which is used if there is no key
            key: Fernet key from the environment, or empty
        """
        self._database = database
        self._key_file = data_dir / KEY_FILE
        self._key = key
        self._fernet: Fernet | None = None
        self._lock = threading.Lock()
        self._services: dict[str, SecretService] = {}

    def register(self, service: SecretService) -> None:
        """Announce a service."""
        if service.id in self._services:
            raise ValueError(f"The secret service '{service.id}' is registered twice")
        self._services[service.id] = service

    def unregister(self, service_id: str) -> None:
        """Forget a service. Its secrets stay stored."""
        self._services.pop(service_id, None)

    def services(self) -> list[SecretService]:
        """All services, sorted by label."""
        return sorted(self._services.values(), key=lambda service: service.label.casefold())

    def has(self, service_id: str, user: User) -> bool:
        """Whether there is a secret that applies to the user."""
        service = self._service(service_id)
        return self._token(service, self._owner(service, user)) is not None

    def get(self, service_id: str, user: User | None) -> str:
        """The secret that applies to the user.

        Args:
            service_id: The service
            user: The user on whose behalf the service is used, or None in code that runs for nobody in particular

        Raises:
            SecretRequired: If it is not stored. The client then asks for it
        """
        service = self._service(service_id)
        token = self._token(service, self._owner(service, user)) if user or self._is_shared(service) else None
        if token is None:
            raise SecretRequired(
                f"'{service.label}' needs a password or key that is not stored yet",
                service=service.id,
                label=service.label,
                description=service.description,
                help_url=service.help_url,
                can_store=bool(user and (user.is_admin or not self._is_shared(service))),
            )
        try:
            return self._cipher().decrypt(token.encode()).decode()
        except InvalidToken as error:
            raise Conflict(f"The secret for '{service.label}' cannot be read, please store it again") from error

    def set(self, service_id: str, user: User, value: str) -> None:
        """Store or replace a secret."""
        service = self._writable(service_id, user)
        if not value.strip():
            raise InvalidRequest("The value is empty")
        token = self._cipher().encrypt(value.strip().encode()).decode()
        with self._database.write() as connection:
            connection.execute(
                "INSERT INTO secrets VALUES (?, ?, ?) ON CONFLICT (service, owner) DO UPDATE SET token = excluded.token",
                (service.id, self._owner(service, user), token),
            )

    def delete(self, service_id: str, user: User) -> None:
        """Delete a secret. Nothing happens if there is none."""
        service = self._writable(service_id, user)
        with self._database.write() as connection:
            connection.execute(
                "DELETE FROM secrets WHERE service = ? AND owner = ?", (service.id, self._owner(service, user))
            )

    def _service(self, service_id: str) -> SecretService:
        service = self._services.get(service_id)
        if service is None:
            raise NotFound(f"There is no service '{service_id}'")
        return service

    def _writable(self, service_id: str, user: User) -> SecretService:
        service = self._service(service_id)
        if self._is_shared(service) and not user.is_admin:
            raise Forbidden("Only administrators can change this")
        return service

    def _is_shared(self, service: SecretService) -> bool:
        return service.scope is SecretScope.INSTALLATION

    def _owner(self, service: SecretService, user: User | None) -> str:
        return user.id if user and not self._is_shared(service) else ""

    def _token(self, service: SecretService, owner: str) -> str | None:
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT token FROM secrets WHERE service = ? AND owner = ?", (service.id, owner)
            ).fetchone()
        return str(row["token"]) if row else None

    def _cipher(self) -> Fernet:
        with self._lock:
            if self._fernet is None:
                self._fernet = Fernet((self._key or self._key_from_file()).encode())
            return self._fernet

    def _key_from_file(self) -> str:
        if not self._key_file.exists():
            self._key_file.parent.mkdir(parents=True, exist_ok=True)
            # Only the owner can read the file, from the moment it exists
            descriptor = os.open(self._key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w") as file:
                file.write(Fernet.generate_key().decode())
        logger.warning(
            "Secrets are encrypted with the key in %s. Backups of the data directory contain it too. Set BIBLIOGRAPH_SECRETS_KEY to keep the key elsewhere",
            self._key_file,
        )
        return self._key_file.read_text().strip()
