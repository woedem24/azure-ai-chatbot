"""
ConversationHandler/rate_limiter.py
─────────────────────────────────────────────────────────
Lightweight in-memory rate limiter for the public demo.

Goal: stop a stranger (or a bot) from hammering the anonymous
/api/chat endpoint and running up the Azure OpenAI bill.

Two sliding-window limits per instance:
  - per-IP:  caps any single visitor
  - global:  a circuit breaker across all visitors

NOTE: Flex Consumption can run multiple instances, and this state
is per-instance (not shared), so the effective limit scales with
instance count. `maximum_instance_count` is deliberately held low
in terraform/main.tf to keep that multiplier small. A production
system would enforce limits at the edge — e.g. Azure API
Management, Front Door rate-limit rules, or a shared store like
Redis.
─────────────────────────────────────────────────────────
"""

import time
import logging
import threading
from collections import deque

logger = logging.getLogger(__name__)

# ── Tunables ──────────────────────────────────────────────
WINDOW_SECONDS      = 60     # sliding window length
MAX_PER_IP          = 12     # requests per IP per window
MAX_GLOBAL          = 45     # total requests (all IPs) per window — backstop
MAX_TRACKED_IPS     = 10_000 # hard ceiling on the per-IP table (see _evict)

# ── State (per instance) ──────────────────────────────────
# Plain dict, not defaultdict: entries are created explicitly so they
# can also be *removed* explicitly. An unbounded table is a memory-
# exhaustion vector when the client controls the key (see client_ip).
_ip_hits: dict[str, deque] = {}
_global_hits: deque = deque()
_lock = threading.Lock()


def client_ip(req) -> str:
    """
    Best-effort client IP.

    Azure *appends* the caller's address to X-Forwarded-For, so the
    LAST entry is the one added by the platform. The first entries are
    whatever the caller sent, which means taking [0] lets anyone forge
    a fresh identity per request and walk straight past the per-IP cap.
    """
    xff = req.headers.get("X-Forwarded-For", "") or ""
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if not parts:
        return "unknown"

    addr = parts[-1]

    # Strip a trailing :port from IPv4 ("1.2.3.4:5678"). Bare IPv6
    # contains many colons and must be left intact; bracketed IPv6
    # ("[::1]:443") is split on the closing bracket.
    if addr.startswith("["):
        return addr.split("]")[0].lstrip("[")
    if addr.count(":") == 1:
        return addr.rsplit(":", 1)[0]
    return addr


def _prune(dq: deque, now: float) -> None:
    cutoff = now - WINDOW_SECONDS
    while dq and dq[0] < cutoff:
        dq.popleft()


def _evict(now: float) -> None:
    """
    Drop IP entries whose window has fully expired.

    Without this the table grows forever — one key per distinct IP ever
    seen — and a caller who varies X-Forwarded-For can grow it as fast
    as they can send requests.
    """
    stale = [ip for ip, dq in _ip_hits.items() if not dq or dq[-1] < now - WINDOW_SECONDS]
    for ip in stale:
        del _ip_hits[ip]

    # Backstop: if we are still over the ceiling (a burst of distinct
    # IPs inside one window), drop the least recently active entries.
    if len(_ip_hits) > MAX_TRACKED_IPS:
        by_age = sorted(_ip_hits.items(), key=lambda kv: kv[1][-1] if kv[1] else 0)
        for ip, _ in by_age[: len(_ip_hits) - MAX_TRACKED_IPS]:
            del _ip_hits[ip]
        logger.warning("IP table exceeded %d entries — evicted oldest", MAX_TRACKED_IPS)


def allow(ip: str) -> bool:
    """
    Returns True if this request is within limits, False if it should
    be rejected with HTTP 429.
    """
    now = time.time()

    # The Python worker can serve requests on multiple threads, so the
    # read-check-append sequence below has to be atomic.
    with _lock:
        _prune(_global_hits, now)
        if len(_global_hits) >= MAX_GLOBAL:
            logger.warning("Global rate limit hit (%d/%ds)", MAX_GLOBAL, WINDOW_SECONDS)
            return False

        _evict(now)

        hits = _ip_hits.setdefault(ip, deque())
        _prune(hits, now)
        if len(hits) >= MAX_PER_IP:
            logger.warning("Per-IP rate limit hit for %s (%d/%ds)", ip, MAX_PER_IP, WINDOW_SECONDS)
            return False

        hits.append(now)
        _global_hits.append(now)
        return True
