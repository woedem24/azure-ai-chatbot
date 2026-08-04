"""
tests/test_phase1.py
─────────────────────────────────────────────────────────
Intent detection and cost estimation.

These assert *behaviour that could regress*, not that constants
equal themselves. Cases marked REGRESSION cover bugs that were
live in production.

Run with: pytest tests/ -v
─────────────────────────────────────────────────────────
"""

import pytest

from ConversationHandler.intent_detector import detect_intent
from ConversationHandler.token_counter import count_tokens, estimate_cost


# ─────────────────────────────────────────────
# Intent Detection
# ─────────────────────────────────────────────

class TestIntentDetection:

    def test_detects_support_intent(self):
        assert detect_intent("I have a problem with my account") == "support"

    def test_detects_support_billing(self):
        assert detect_intent("I was charged twice on my bill") == "support"

    def test_detects_technical_azure(self):
        assert detect_intent("How do I deploy to Azure Functions?") == "technical"

    def test_detects_technical_architecture(self):
        assert detect_intent("What is the best architecture for a microservice?") == "technical"

    def test_detects_conversational_default(self):
        assert detect_intent("Hi, how are you?") == "conversational"

    def test_handles_empty_string(self):
        assert detect_intent("") == "conversational"

    def test_handles_whitespace_only(self):
        assert detect_intent("   \n\t ") == "conversational"

    def test_case_insensitive(self):
        assert detect_intent("HELP ME WITH AN ERROR") == "support"

    def test_punctuation_stripped(self):
        assert detect_intent("Help!!! I have a problem!!!") == "support"

    # ── REGRESSION: keywords containing punctuation were unreachable ──
    # Punctuation was stripped from the message but not from the keyword
    # list, so "can't" (-> "can t") and "ci/cd" (-> "ci cd") never matched.

    def test_apostrophe_keyword_matches(self):
        assert detect_intent("I can't log in") == "support"

    def test_slash_keyword_matches(self):
        assert detect_intent("How do I set up ci/cd?") == "technical"

    # ── REGRESSION: substring matching produced false positives ──
    # "rapid" contains "api"; "escalate" contains "scale";
    # "costume" contains "cost".

    @pytest.mark.parametrize("message", [
        "That was a rapid reply",
        "Please escalate this to your manager",
        "I need a costume for the party",
    ])
    def test_no_false_positive_from_substrings(self, message):
        assert detect_intent(message) != "technical"

    # ── REGRESSION: first-match-wins made dict order the priority order ──
    # "help" sent this to support even though three technical keywords hit.

    def test_mixed_message_scores_rather_than_first_match(self):
        assert detect_intent("Help me deploy my container to Azure") == "technical"

    def test_clear_support_still_wins(self):
        assert detect_intent("I was charged twice and need a refund on my bill") == "support"


# ─────────────────────────────────────────────
# Token Counter
# ─────────────────────────────────────────────

class TestTokenCounter:

    def test_count_tokens_returns_total(self):
        usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        assert count_tokens(usage) == 150

    def test_count_tokens_handles_missing_key(self):
        assert count_tokens({}) == 0

    def test_estimate_cost_is_positive(self):
        usage = {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700}
        assert estimate_cost(usage) > 0

    def test_estimate_cost_handles_empty_usage(self):
        assert estimate_cost({}) == 0

    def test_output_tokens_cost_more_than_input_tokens(self):
        """
        Asserts the relationship, not the magnitude. The old test asserted the
        module's own constants back at itself, so it passed regardless of
        whether the pricing was right — and the pricing is currently unverified.
        """
        n = 1000
        input_only  = estimate_cost({"prompt_tokens": n, "completion_tokens": 0})
        output_only = estimate_cost({"prompt_tokens": 0, "completion_tokens": n})
        assert output_only > input_only

    def test_cost_scales_linearly_with_tokens(self):
        one_x = estimate_cost({"prompt_tokens": 1000, "completion_tokens": 1000})
        two_x = estimate_cost({"prompt_tokens": 2000, "completion_tokens": 2000})
        assert two_x == pytest.approx(one_x * 2, rel=1e-6)
