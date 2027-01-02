"""Keys and identities through OAuth."""

from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from zotero_replica import (
    AccessDenied,
    App,
    KeyRequest,
    OAuth,
    Token,
    delete_key,
    libraries_of_key,
    owner_of_key,
    profile_address,
)
from zotero_replica.oauth import signature
from zotero_replica.testing import FakeZotero

CALLBACK = "http://localhost/zotero/callback?a=ü"


@pytest.fixture
def zotero() -> Iterator[FakeZotero]:
    with FakeZotero("users/1", "groups/7") as server:
        yield server


def approve(address: str) -> str:
    """What the user does on the page, and the verifier that Zotero sends back."""
    answer = httpx2.get(f"{address}&save=1", follow_redirects=False)
    target = answer.headers["Location"]
    assert target.startswith("http://localhost/zotero/callback")
    return parse_qs(urlsplit(target).query)["oauth_verifier"][0]


def test_signature() -> None:
    """The example in appendix A of https://oauth.net/core/1.0/."""
    parameters = {
        "file": "vacation.jpg",
        "size": "original",
        "oauth_consumer_key": "dpf43f3p2l4k3l03",
        "oauth_token": "nnch734d00sl2jdk",
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": "1191242096",
        "oauth_nonce": "kllo9940pd9333jh",
        "oauth_version": "1.0",
    }
    found = signature("GET", "http://photos.example.net/photos", parameters, "kd94hf93k423kf44", "pfkkdhi9sl3r4s00")
    assert found == "tR3+Ty81lMeYAr/Fid0kMTYa/WM="


def test_create_and_delete_a_key(zotero: FakeZotero) -> None:
    oauth = OAuth(zotero.app, website=zotero.endpoint)
    token = oauth.begin(CALLBACK)
    verifier = approve(oauth.address(token, KeyRequest("Test", groups="read")))
    with pytest.raises(AccessDenied):
        oauth.finish(token, "wrong")
    identity = oauth.finish(token, verifier)
    assert (identity.user_id, identity.username) == (1, "ann")
    assert identity.api_key not in repr(identity) and token.secret not in repr(token)
    owner = owner_of_key(identity.api_key, endpoint=zotero.endpoint)
    assert (owner.user_id, profile_address(owner.username)) == (1, "https://www.zotero.org/ann")
    reached = libraries_of_key(identity.api_key, endpoint=zotero.endpoint)
    assert [(each.library.path, each.can_write) for each in reached.libraries] == [
        ("users/1", False),
        ("groups/7", False),
    ]
    with pytest.raises(AccessDenied):
        oauth.finish(token, verifier)

    delete_key(identity.api_key, endpoint=zotero.endpoint)
    delete_key(identity.api_key, endpoint=zotero.endpoint)
    with pytest.raises(AccessDenied):
        libraries_of_key(identity.api_key, endpoint=zotero.endpoint)


def test_identity_creates_no_key(zotero: FakeZotero) -> None:
    oauth = OAuth(zotero.app, website=zotero.endpoint)
    token = oauth.begin(CALLBACK)
    identity = oauth.finish(token, approve(oauth.address(token)))
    assert (identity.user_id, identity.api_key) == (1, "")
    assert zotero.new_keys == {}


def test_wrong_application(zotero: FakeZotero) -> None:
    for app, message in ((App("x", "client-secret"), "client key"), (App("client-key", "x"), "secret")):
        with pytest.raises(AccessDenied, match=message):
            OAuth(app, website=zotero.endpoint).begin(CALLBACK)
    with pytest.raises(AccessDenied):
        OAuth(zotero.app, website=zotero.endpoint).finish(Token("x", "y"), "z")
