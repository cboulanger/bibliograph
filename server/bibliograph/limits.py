"""Limits for requests that come without an account. They count in memory only, so nobody's address is stored."""

import ipaddress
import threading
import time
from collections import deque


class RateLimit:
    """Counts what comes from the same network within a period."""

    def __init__(self, period: float):
        """
        Args:
            period: Seconds after which something no longer counts
        """
        self._period = period
        self._counted: dict[str, deque[float]] = {}
        self._cleaned = time.monotonic()
        self._lock = threading.Lock()

    def count(self, client: str, limit: int) -> bool:
        """Count one more, and return whether it is within the limit. What is refused does not count.

        Args:
            client: Address of the client
            limit: The highest number within the period
        """
        now = time.monotonic()
        with self._lock:
            if now - self._cleaned > self._period:
                self._cleaned = now
                for network in list(self._counted):
                    if not self._present(self._counted[network], now):
                        del self._counted[network]
            times = self._present(self._counted.setdefault(network_of(client), deque()), now)
            if len(times) >= limit:
                return False
            times.append(now)
            return True

    def _present(self, times: deque[float], now: float) -> deque[float]:
        while times and times[0] <= now - self._period:
            times.popleft()
        return times


def network_of(client: str) -> str:
    """The address, or for IPv6 the network, of which one visitor has all addresses."""
    try:
        address = ipaddress.ip_address(client)
    except ValueError:
        return client
    return client if address.version == 4 else str(ipaddress.ip_network((address, 64), strict=False))
