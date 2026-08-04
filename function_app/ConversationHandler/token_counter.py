"""
ConversationHandler/token_counter.py
─────────────────────────────────────────────────────────
Tracks token usage and estimates cost per request.
This data is logged to Application Insights so spend can be
monitored per request, per hour, and per day.

⚠️  PRICING NEEDS VERIFICATION — see PRICING_SOURCE below.
    These rates are not updated automatically. They carry forward
    the values originally hardcoded here, which appear to predate
    Azure's current GPT-4o pricing. Treat the output as indicative,
    not billing-accurate, until PRICING_LAST_VERIFIED is set.
─────────────────────────────────────────────────────────
"""

import logging

logger = logging.getLogger(__name__)

# ── Pricing constants ─────────────────────────────────────
# Azure quotes GPT-4o per 1M tokens, so we store it that way — the numbers
# can be pasted straight off the pricing page without unit conversion.
#
# TODO: verify against PRICING_SOURCE and set PRICING_LAST_VERIFIED.
#       Rates vary by region and by deployment type (Global / Regional /
#       Provisioned), so record which one these reflect.
PRICING_SOURCE        = "https://azure.microsoft.com/pricing/details/cognitive-services/openai-service/"
PRICING_LAST_VERIFIED = None      # set to an ISO date once checked
PRICING_MODEL         = "gpt-4o"

COST_PER_1M_INPUT_TOKENS  = 5.00    # USD — UNVERIFIED, see above
COST_PER_1M_OUTPUT_TOKENS = 15.00   # USD — UNVERIFIED, see above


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
        Estimated cost in USD (e.g., 0.0045). Indicative only — see the
        module docstring on pricing accuracy.
    """
    prompt_tokens     = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)

    input_cost  = (prompt_tokens / 1_000_000)     * COST_PER_1M_INPUT_TOKENS
    output_cost = (completion_tokens / 1_000_000) * COST_PER_1M_OUTPUT_TOKENS
    total_cost  = input_cost + output_cost

    logger.info(
        "Cost breakdown — Input: %d tokens ($%.6f) | Output: %d tokens ($%.6f) | Total: $%.6f",
        prompt_tokens, input_cost, completion_tokens, output_cost, total_cost,
    )

    return round(total_cost, 6)
