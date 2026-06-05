"""
tests/test_phase1.py
─────────────────────────────────────────────────────────
Phase 1 tests — verifies the foundation is working:
  - Intent detection
  - Token counting and cost estimation
  - Message building logic
  - Error response formatting

Run with: pytest tests/ -v
─────────────────────────────────────────────────────────
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../function_app"))

import pytest
from ConversationHandler.intent_detector import detect_intent
from ConversationHandler.token_counter import count_tokens, estimate_cost, format_cost_summary
from ConversationHandler.prompts import get_system_prompt


# ─────────────────────────────────────────────
# Intent Detection Tests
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

    def test_detects_conversational_casual(self):
        assert detect_intent("Tell me a joke") == "conversational"

    def test_handles_empty_string(self):
        assert detect_intent("") == "conversational"

    def test_case_insensitive(self):
        assert detect_intent("HELP ME WITH AN ERROR") == "support"

    def test_punctuation_stripped(self):
        assert detect_intent("Help!!! I have a problem!!!") == "support"


# ─────────────────────────────────────────────
# Token Counter Tests
# ─────────────────────────────────────────────

class TestTokenCounter:

    def test_count_tokens_returns_total(self):
        usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        assert count_tokens(usage) == 150

    def test_count_tokens_handles_missing_key(self):
        assert count_tokens({}) == 0

    def test_estimate_cost_is_positive(self):
        usage = {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700}
        cost = estimate_cost(usage)
        assert cost > 0

    def test_estimate_cost_calculation(self):
        # 1000 input tokens  = $0.005
        # 1000 output tokens = $0.015
        usage = {"prompt_tokens": 1000, "completion_tokens": 1000, "total_tokens": 2000}
        cost = estimate_cost(usage)
        assert abs(cost - 0.02) < 0.0001  # Should be $0.02

    def test_format_cost_summary_returns_string(self):
        usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        summary = format_cost_summary(usage)
        assert isinstance(summary, str)
        assert "tokens" in summary


# ─────────────────────────────────────────────
# Prompts Tests
# ─────────────────────────────────────────────

class TestPrompts:

    def test_support_prompt_is_not_empty(self):
        prompt = get_system_prompt("support")
        assert len(prompt) > 0

    def test_technical_prompt_is_not_empty(self):
        prompt = get_system_prompt("technical")
        assert len(prompt) > 0

    def test_conversational_prompt_is_not_empty(self):
        prompt = get_system_prompt("conversational")
        assert len(prompt) > 0

    def test_unknown_intent_returns_conversational(self):
        prompt = get_system_prompt("unknown_intent")
        default = get_system_prompt("conversational")
        assert prompt == default

    def test_support_prompt_mentions_ticket(self):
        prompt = get_system_prompt("support")
        assert "ticket" in prompt.lower() or "escalat" in prompt.lower()

    def test_technical_prompt_mentions_azure(self):
        prompt = get_system_prompt("technical")
        assert "azure" in prompt.lower()
