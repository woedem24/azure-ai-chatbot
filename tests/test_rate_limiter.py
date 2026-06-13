"""
tests/test_rate_limiter.py
─────────────────────────────────────────────────────────
Tests for the public-demo rate limiter.
─────────────────────────────────────────────────────────
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../function_app"))

from ConversationHandler import rate_limiter


def _reset():
    rate_limiter._ip_hits.clear()
    rate_limiter._global_hits.clear()


class TestRateLimiter:

    def test_allows_requests_under_the_per_ip_limit(self):
        _reset()
        ip = "203.0.113.10"
        for _ in range(rate_limiter.MAX_PER_IP):
            assert rate_limiter.allow(ip) is True

    def test_blocks_when_per_ip_limit_exceeded(self):
        _reset()
        ip = "203.0.113.20"
        for _ in range(rate_limiter.MAX_PER_IP):
            rate_limiter.allow(ip)
        assert rate_limiter.allow(ip) is False

    def test_separate_ips_have_separate_budgets(self):
        _reset()
        for _ in range(rate_limiter.MAX_PER_IP):
            rate_limiter.allow("198.51.100.1")
        # A different IP should still be allowed
        assert rate_limiter.allow("198.51.100.2") is True

    def test_client_ip_parses_x_forwarded_for(self):
        class FakeReq:
            headers = {"X-Forwarded-For": "203.0.113.5:54321, 70.1.2.3"}
        assert rate_limiter.client_ip(FakeReq()) == "203.0.113.5"

    def test_client_ip_defaults_when_missing(self):
        class FakeReq:
            headers = {}
        assert rate_limiter.client_ip(FakeReq()) == "unknown"
