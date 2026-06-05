"""
ConversationHandler/intent_detector.py
─────────────────────────────────────────────────────────
Classifies user input into one of three bot modes:
  - support:       Help requests, issues, FAQs, tickets
  - technical:     Cloud architecture, Azure questions
  - conversational: General chat (default)

Phase 1 uses keyword matching — fast, free, no API call.
Phase 3 will upgrade this to GPT-based classification
for higher accuracy on ambiguous inputs.
─────────────────────────────────────────────────────────
"""

import re
import logging

logger = logging.getLogger(__name__)

# ── Keyword lists ─────────────────────────────────────────
# Order matters: more specific patterns should come first.
INTENT_KEYWORDS = {
    "support": [
        "help", "problem", "issue", "error", "bug", "broken",
        "not working", "can't", "cannot", "failed", "failure",
        "ticket", "support", "billing", "charge", "refund",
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


def detect_intent(message: str) -> str:
    """
    Classify a user message into support / technical / conversational.

    Args:
        message: Raw user input text.

    Returns:
        One of: "support", "technical", "conversational"
    """
    normalized = message.lower().strip()
    normalized = re.sub(r"[^\w\s]", " ", normalized)  # Remove punctuation

    # ── Check each intent in priority order ──────────────
    for intent, keywords in INTENT_KEYWORDS.items():
        matched = [kw for kw in keywords if kw in normalized]
        if matched:
            logger.info(f"Intent '{intent}' matched on keywords: {matched}")
            return intent

    # ── Default: conversational ───────────────────────────
    logger.info("No keyword match — defaulting to 'conversational'")
    return "conversational"
