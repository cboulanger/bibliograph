"""Lets users of an application create keys at zotero.org, or confirm who they are, with OAuth 1.0a.

Zotero describes this in https://www.zotero.org/support/dev/web_api/v3/oauth. Requests are signed here, because this needs
only a few lines, and only one of the methods of OAuth.
"""

import base64
import hashlib
import hmac
import re
import secrets
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import parse_qsl, quote, urlencode

import httpx2

from .errors import AccessDenied, ReplicaError, Unavailable
from .model import LibraryId
from .remote import ENDPOINT, TIMEOUT, Remote

WEBSITE = "https://www.zotero.org"
REGISTRATION_PAGE = f"{WEBSITE}/oauth/apps"
"""Where developers register an application, and get its key and secret"""


@dataclass(frozen=True)
class App:
    """An application that is registered at Zotero."""

    key: str
    secret: str = field(repr=False)


@dataclass(frozen=True)
class KeyRequest:
    """What the form for the new key contains at first. The user can change all of it there."""

    name: str
    library: bool = True
    """Whether the user's own library can be read"""
    notes: bool = True
    write: bool = False
    """Whether the user's own library can be changed"""
    groups: Literal["none", "read", "write"] = "none"


@dataclass(frozen=True)
class Token:
    """Stands for one request of a user. Keep the secret until the user comes back."""

    value: str
    secret: str = field(repr=False)


@dataclass(frozen=True)
class Identity:
    """Who the user is."""

    user_id: int
    """The number in the addresses of Zotero. It never changes, other than the name"""
    username: str
    api_key: str = field(default="", repr=False)
    """The new key, if one was requested"""


class OAuth:
    """The way of a user to Zotero and back:

    1. `begin` announces the request
    2. The browser opens `address`, where the user signs in and agrees
    3. Zotero opens the callback address with the parameters `oauth_token` and `oauth_verifier`
    4. `finish` exchanges them for the result
    """

    def __init__(self, app: App, *, website: str = WEBSITE, client: httpx2.Client | None = None):
        """
        Args:
            app: The application
            website: Address of Zotero's web site, for another server with the same interface
            client: Sends the requests. None: a new one for each request
        """
        self._app = app
        self._website = website.rstrip("/")
        self._client = client

    def begin(self, callback: str) -> Token:
        """Announce that a user will come.

        Args:
            callback: Where Zotero sends the user afterwards

        Raises:
            AccessDenied: If Zotero does not know the application
        """
        answer = self._request("request", {"oauth_callback": callback})
        return Token(_text(answer, "oauth_token"), _text(answer, "oauth_token_secret"))

    def address(self, token: Token, key: KeyRequest | None = None) -> str:
        """The page to open in the browser of the user.

        Args:
            token: From `begin`
            key: The key to create. None: Zotero only confirms who the user is, and creates none
        """
        parameters = {"oauth_token": token.value}
        if key is None:
            parameters["identity"] = "1"
        else:
            parameters |= {
                "name": key.name,
                "library_access": str(int(key.library)),
                "notes_access": str(int(key.notes)),
                "write_access": str(int(key.write)),
                "all_groups": key.groups,
            }
        return f"{self._website}/oauth/authorize?{urlencode(parameters)}"

    def finish(self, token: Token, verifier: str) -> Identity:
        """What the user has agreed to. This works once.

        Args:
            token: From `begin`
            verifier: The parameter `oauth_verifier` of the callback address

        Raises:
            AccessDenied: If the request is too old, or was not approved
        """
        answer = self._request("access", {"oauth_token": token.value, "oauth_verifier": verifier}, token.secret)
        user_id = _text(answer, "userID")
        if not (user_id.isascii() and user_id.isdigit()):
            raise Unavailable("Zotero has sent an answer that cannot be understood")
        return Identity(int(user_id), answer.get("username", ""), answer.get("oauth_token_secret", ""))

    def _request(self, step: str, parameters: Mapping[str, str], token_secret: str = "") -> dict[str, str]:
        address = f"{self._website}/oauth/{step}"
        signed = {
            "oauth_consumer_key": self._app.key,
            "oauth_nonce": secrets.token_hex(16),
            "oauth_signature_method": "HMAC-SHA1",
            "oauth_timestamp": str(int(time.time())),
            "oauth_version": "1.0",
            **parameters,
        }
        signed["oauth_signature"] = signature("POST", address, signed, self._app.secret, token_secret)
        header = "OAuth " + ", ".join(f'{_encoded(name)}="{_encoded(value)}"' for name, value in signed.items())
        send = self._client.post if self._client else httpx2.post
        try:
            response = send(address, headers={"Authorization": header}, timeout=TIMEOUT)
        except httpx2.HTTPError as error:
            raise Unavailable("Zotero cannot be reached at the moment") from error
        if response.status_code in (400, 401, 403):
            problem = dict(parse_qsl(response.text)).get("oauth_problem", "")
            raise AccessDenied(_PROBLEMS.get(problem, "Zotero has refused the request. Please try again"))
        if not response.is_success:
            raise Unavailable("Zotero cannot be reached at the moment")
        return dict(parse_qsl(response.text))


def delete_key(api_key: str, *, endpoint: str = ENDPOINT, client: httpx2.Client | None = None) -> None:
    """Delete a key at Zotero. It is no error if it does not exist any more.

    Args:
        api_key: The key
        endpoint: Address of the web API
        client: Sends the request. None: a new one
    """
    send = client.delete if client else httpx2.delete
    try:
        # With `current`, the key is not part of the address, which could be logged
        response = send(
            f"{endpoint.rstrip('/')}/keys/current",
            headers={"Zotero-API-Key": api_key, "Zotero-API-Version": "3"},
            timeout=TIMEOUT,
        )
    except httpx2.HTTPError as error:
        raise Unavailable("Zotero cannot be reached at the moment") from error
    if not response.is_success and response.status_code not in (403, 404):
        raise ReplicaError("Zotero has not deleted the key")


def signature(method: str, address: str, parameters: Mapping[str, str], app_secret: str, token_secret: str) -> str:
    """The signature of a request with the method HMAC-SHA1, see RFC 5849, section 3.4."""
    pairs = sorted((_encoded(name), _encoded(value)) for name, value in parameters.items())
    joined = "&".join(f"{name}={value}" for name, value in pairs)
    base = "&".join((method, _encoded(address), _encoded(joined)))
    key = f"{_encoded(app_secret)}&{_encoded(token_secret)}"
    return base64.b64encode(hmac.digest(key.encode(), base.encode(), hashlib.sha1)).decode()


_PROBLEMS = {
    "consumer_key_unknown": "Zotero does not know this application. Please check its client key",
    "signature_invalid": "Zotero does not accept the secret of this application. Please check it",
}


def _encoded(text: str) -> str:
    return quote(text, safe="~")


def _text(answer: Mapping[str, str], name: str) -> str:
    if not answer.get(name):
        raise Unavailable("Zotero has sent an answer that cannot be understood")
    return answer[name]


def owner_of_key(api_key: str, *, endpoint: str = ENDPOINT, client: httpx2.Client | None = None) -> Identity:
    """To whom a key belongs.

    Args:
        api_key: The key
        endpoint: See `Remote`
        client: See `Remote`

    Raises:
        AccessDenied: If the key does not exist
    """
    remote = Remote(LibraryId("user", 0), api_key, endpoint=endpoint, client=client)
    try:
        user_id, username = remote.owner()
    finally:
        remote.close()
    return Identity(user_id, username)


def profile_address(username: str) -> str:
    """Address of the page about a user at zotero.org, or an empty text if the name does not lead to one."""
    slug = re.sub(r"[^a-z0-9 ._-]", "", username.strip().lower()).replace(" ", "_")
    return f"{WEBSITE}/{slug}" if slug else ""
