"""
ConversationHandler/token_counter.py
─────────────────────────────────────────────────────────
Tracks token usage and estimates cost per request.
This data is logged to Application Insights so you can
monitor spending in real time — a key CSA skill to demo.

GPT-4o pricing (East US, as of 2026):
  Input:  $0.005 per 1K tokens
  Output: $0.015 per 1K tokens
─────────────────────────────────────────────────────────
"""

import logging

logger = logging.getLogger(__name__)

# ── Pricing constants (update if Azure changes rates) ─────
COST_PER_1K_INPUT_TOKENS  = 0.005   # USD
COST_PER_1K_OUTPUT_TOKENS = 0.015   # USD


def count_tokens(usage: dict) -> int:
    """
    Extract total token count from OpenAI usage response.

    Args:
        usage: Dict with keys prompt_tokens, completion_tokens, total_tokens

    Returns:
        Total tokens used in this request.
    """
    return usage.get("total_tokens", 0)


def estimate_cost(usage: dict) -> float:
    """
    Estimate the USD cost of a single OpenAI API call.

    Args:
        usage: Dict with keys prompt_tokens, completion_tokens, total_tokens

    Returns:
        Estimated cost in USD (e.g., 0.0045)
    """
    prompt_tokens     = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)

    input_cost  = (prompt_tokens / 1000)     * COST_PER_1K_INPUT_TOKENS
    output_cost = (completion_tokens / 1000) * COST_PER_1K_OUTPUT_TOKENS
    total_cost  = input_cost + output_cost

    logger.info(
        f"Cost breakdown — "
        f"Input: {prompt_tokens} tokens (${input_cost:.4f}) | "
        f"Output: {completion_tokens} tokens (${output_cost:.4f}) | "
        f"Total: ${total_cost:.4f}"
    )

    return round(total_cost, 6)


def format_cost_summary(usage: dict) -> str:
    """
    Human-readable cost summary — useful for logs and README demos.
    Example: "1,240 tokens used (~$0.0156)"
    """
    total  = count_tokens(usage)
    cost   = estimate_cost(usage)
    return f"{total:,} tokens used (~${cost:.4f})"
