"""
ConversationHandler/intent_detector.py
─────────────────────────────────────────────────────────
Classifies user input into one of three bot modes:
  - support:       Help requests, issues, FAQs, tickets
  - technical:     Cloud architecture, Azure questions
  - conversational: General chat (default)

Keyword scoring — fast, free, no API call. A production system
would use a dedicated classifier or a model call for ambiguous
input; see README "Design Decisions" for the trade-off.
─────────────────────────────────────────────────────────
"""

import re
import logging

logger = logging.getLogger(__name__)

# ── Keyword lists ─────────────────────────────────────────
# Multi-word phrases are matched as phrases. Keywords are normalised
# through the same filter as the input (see _normalise), so entries
# containing punctuation — "can't", "ci/cd" — still match. Previously
# they could not: punctuation was stripped from the message but not
# from the keyword, making those two entries permanently unreachable.
INTENT_KEYWORDS = {
    "support": [
        "help", "problem", "issue", "error", "bug", "broken",
        "not working", "can't", "cannot", "failed", "failure",
        "ticket", "support", "bill", "billing", "invoice", "charge", "refund",
        "password", "login", "access", "permission"
    ],
    "technical": [
        "azure", "aws", "cloud", "architecture", "deploy", "deployment",
        "kubernetes", "aks", "container", "docker", "terraform",
        "function", "serverless", "cosmos", "storage", "blob",
        "scale", "scaling", "load balancer", "traffic manager",
        "region", "failover", "availability", "latency",
        "microservice", "api", "endpoint", "vnet", "subnet",
        "iam", "rbac", "keyvault", "secret", "certificate",
        "ci/cd", "pipeline", "github actions", "devops",
        "monitor", "application insights", "alert", "metric",
        "cost", "pricing", "optimization", "performance"
    ]
}


def _normalise(text: str) -> str:
    """Lowercase, replace punctuation with spaces, collapse whitespace."""
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


# Common inflections, so "charge" still matches "charged" and "scale"
# still matches "scaling" without reintroducing substring matching.
_SUFFIX = r"(?:s|es|d|ed|ing)?"


def _compile(keywords: list) -> list:
    """
    Build word-boundary patterns from the keyword lists.

    Substring matching was the old behaviour and it misfired badly:
    "rapid" contains "api", "escalate" contains "scale", "costume"
    contains "cost". \\b anchors fix that while still matching
    multi-word phrases like "load balancer".

    The trailing suffix group keeps the useful half of substring
    matching: "charge" -> "charged" matches, but "cost" -> "costume"
    and "api" -> "rapid" still do not.
    """
    compiled = []
    for kw in keywords:
        norm = _normalise(kw)
        if not norm:
            continue
        compiled.append((kw, re.compile(r"\b" + re.escape(norm) + _SUFFIX + r"\b")))
    return compiled


_PATTERNS = {intent: _compile(words) for intent, words in INTENT_KEYWORDS.items()}


def detect_intent(message: str) -> str:
    """
    Classify a user message into support / technical / conversational.

    Scores every intent and takes the highest, rather than returning on
    the first dict entry that matched. First-match-wins made dict order
    the priority order, so "help me deploy to Azure" — three technical
    keywords against one support keyword — came back as support.

    Ties break toward "technical": "I need help deploying to AKS" is a
    question about the platform, not a support request.

    Returns:
        One of: "support", "technical", "conversational"
    """
    normalized = _normalise(message)
    if not normalized:
        return "conversational"

    scores = {}
    for intent, patterns in _PATTERNS.items():
        matched = [kw for kw, pat in patterns if pat.search(normalized)]
        if matched:
            scores[intent] = matched

    if not scores:
        logger.info("No keyword match — defaulting to 'conversational'")
        return "conversational"

    # Higher score wins; on a tie, lower priority number wins.
    priority = {"technical": 0, "support": 1}
    best = max(scores, key=lambda i: (len(scores[i]), -priority.get(i, 99)))

    logger.info("Intent '%s' matched on keywords: %s", best, scores[best])
    return best
