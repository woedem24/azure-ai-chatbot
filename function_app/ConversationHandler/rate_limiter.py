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
instance count. That's acceptable for a portfolio demo. A
production system would enforce limits at the edge — e.g. Azure
API Management, Front Door rate-limit rules, or a shared store
like Redis.
─────────────────────────────────────────────────────────
"""

import time
import logging
from collections import defaultdict, deque

logger = logging.getLogger(__name__)

# ── Tunables ──────────────────────────────────────────────
WINDOW_SECONDS      = 60     # sliding window length
MAX_PER_IP          = 12     # requests per IP per window
MAX_GLOBAL          = 45     # total requests (all IPs) per window — backstop

# ── State (per instance) ──────────────────────────────────
_ip_hits: dict[str, deque] = defaultdict(deque)
_global_hits: deque = deque()


def client_ip(req) -> str:
    """
    Best-effort client IP. Azure Functions puts the caller IP in
    X-Forwarded-For (may be a comma-separated list with ports).
    """
    xff = req.headers.get("X-Forwarded-For", "") or ""
    first = xff.split(",")[0].strip()
    if first:
        return first.rsplit(":", 1)[0] if first.count(":") == 1 else first
    return "unknown"


def _prune(dq: deque, now: float) -> None:
    cutoff = now - WINDOW_SECONDS
    while dq and dq[0] < cutoff:
        dq.popleft()


def allow(ip: str) -> bool:
    """
    Returns True if this request is within limits, False if it should
    be rejected with HTTP 429.
    """
    now = time.time()

    _prune(_global_hits, now)
    if len(_global_hits) >= MAX_GLOBAL:
        logger.warning("Global rate limit hit (%d/%ds)", MAX_GLOBAL, WINDOW_SECONDS)
        return False

    hits = _ip_hits[ip]
    _prune(hits, now)
    if len(hits) >= MAX_PER_IP:
        logger.warning("Per-IP rate limit hit for %s (%d/%ds)", ip, MAX_PER_IP, WINDOW_SECONDS)
        return False

    hits.append(now)
    _global_hits.append(now)
    return True
