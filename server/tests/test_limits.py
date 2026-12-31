"""Limits for requests without an account."""

import pytest
from bibliograph.limits import RateLimit, network_of


def test_count(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 100.0
    monkeypatch.setattr("bibliograph.limits.time.monotonic", lambda: now)
    limit = RateLimit(60)
    assert [limit.count("a", 2) for _ in range(3)] == [True, True, False]
    assert limit.count("b", 2)
    now += 60
    assert limit.count("a", 2)
    now += 61
    assert limit.count("c", 2)
    assert set(limit._counted) == {"c"}, "Nothing is kept of those who have left"


def test_network() -> None:
    assert network_of("192.0.2.1") == "192.0.2.1"
    assert network_of("2001:db8::1") == network_of("2001:db8::2") != network_of("2001:db8:0:1::1")
    assert network_of("testclient") == "testclient"
