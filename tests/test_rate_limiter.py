"""
tests/test_rate_limiter.py
─────────────────────────────────────────────────────────
Tests for the public-demo rate limiter.
─────────────────────────────────────────────────────────
"""

import pytest

from ConversationHandler import rate_limiter


@pytest.fixture(autouse=True)
def reset_limiter_state():
    """Clear module-level state before every test (it is global by design)."""
    rate_limiter._ip_hits.clear()
    rate_limiter._global_hits.clear()
    yield
    rate_limiter._ip_hits.clear()
    rate_limiter._global_hits.clear()


class _FakeReq:
    def __init__(self, xff=None):
        self.headers = {"X-Forwarded-For": xff} if xff is not None else {}


class TestLimits:

    def test_allows_requests_under_the_per_ip_limit(self):
        ip = "203.0.113.10"
        for _ in range(rate_limiter.MAX_PER_IP):
            assert rate_limiter.allow(ip) is True

    def test_blocks_when_per_ip_limit_exceeded(self):
        ip = "203.0.113.20"
        for _ in range(rate_limiter.MAX_PER_IP):
            rate_limiter.allow(ip)
        assert rate_limiter.allow(ip) is False

    def test_separate_ips_have_separate_budgets(self):
        for _ in range(rate_limiter.MAX_PER_IP):
            rate_limiter.allow("198.51.100.1")
        assert rate_limiter.allow("198.51.100.2") is True

    def test_global_limit_backstops_distinct_ips(self):
        """Many distinct IPs must still hit the global circuit breaker."""
        allowed = sum(
            1 for i in range(rate_limiter.MAX_GLOBAL + 25)
            if rate_limiter.allow("198.51.100.%d" % (i % 254))
        )
        assert allowed <= rate_limiter.MAX_GLOBAL


class TestClientIp:
    """
    REGRESSION: the parser took X-Forwarded-For[0], which the caller fully
    controls. Sending a fresh forged value per request walked straight past
    the per-IP cap. Azure *appends* the real caller, so the last entry is
    the trustworthy one.
    """

    def test_uses_last_entry_not_first(self):
        req = _FakeReq("1.1.1.1, 2.2.2.2, 203.0.113.5")
        assert rate_limiter.client_ip(req) == "203.0.113.5"

    def test_spoofed_prefix_cannot_create_new_identities(self):
        real = "203.0.113.9"
        seen = {
            rate_limiter.client_ip(_FakeReq("10.0.0.%d, %s" % (i, real)))
            for i in range(50)
        }
        assert seen == {real}, "forged XFF prefixes must not yield distinct IPs"

    def test_strips_ipv4_port(self):
        assert rate_limiter.client_ip(_FakeReq("203.0.113.5:54321")) == "203.0.113.5"

    def test_preserves_bare_ipv6(self):
        addr = "2001:db8::1"
        assert rate_limiter.client_ip(_FakeReq(addr)) == addr

    def test_strips_port_from_bracketed_ipv6(self):
        assert rate_limiter.client_ip(_FakeReq("[2001:db8::1]:443")) == "2001:db8::1"

    def test_defaults_when_missing(self):
        assert rate_limiter.client_ip(_FakeReq()) == "unknown"

    def test_defaults_when_blank(self):
        assert rate_limiter.client_ip(_FakeReq("   ")) == "unknown"


class TestMemoryBounds:
    """
    REGRESSION: _ip_hits was a defaultdict whose keys were never removed.
    Combined with spoofable IPs, that let a caller grow the table without
    limit until the worker ran out of memory.
    """

    def test_expired_entries_are_evicted(self, monkeypatch):
        base = 1_000_000.0
        monkeypatch.setattr(rate_limiter.time, "time", lambda: base)
        monkeypatch.setattr(rate_limiter, "MAX_GLOBAL", 10_000)
        for i in range(200):
            rate_limiter.allow("198.51.100.%d" % i)
        assert len(rate_limiter._ip_hits) == 200

        # Jump past the window; the next call should sweep the stale keys.
        monkeypatch.setattr(
            rate_limiter.time, "time", lambda: base + rate_limiter.WINDOW_SECONDS + 1
        )
        rate_limiter.allow("203.0.113.1")
        assert len(rate_limiter._ip_hits) == 1

    def test_table_never_exceeds_ceiling(self, monkeypatch):
        base = 1_000_000.0
        monkeypatch.setattr(rate_limiter.time, "time", lambda: base)
        monkeypatch.setattr(rate_limiter, "MAX_TRACKED_IPS", 50)
        monkeypatch.setattr(rate_limiter, "MAX_GLOBAL", 10_000)
        for i in range(500):
            rate_limiter.allow("ip-%d" % i)
        assert len(rate_limiter._ip_hits) <= 51
