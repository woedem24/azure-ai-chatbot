"""
ConversationHandler/openai_client.py
─────────────────────────────────────────────────────────
Handles all communication with Azure OpenAI.

Retries are delegated to the SDK, which understands Retry-After
headers and only retries what is actually retryable.
─────────────────────────────────────────────────────────
"""

import os
import logging
import threading
from openai import AzureOpenAI

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────
MAX_TOKENS      = 500    # Keep responses concise — saves cost
TEMPERATURE     = 0.7    # Balanced: creative but consistent
MAX_RETRIES     = 3      # Handled by the SDK, not by hand
REQUEST_TIMEOUT = 30.0   # Seconds. The SDK default is 600s, which would
                         # pin a Flex Consumption worker (and its bill)
                         # to a single hung request for ten minutes.

# ── Cached client ─────────────────────────────────────────
_client = None
_client_lock = threading.Lock()


def _deployment_name() -> str:
    # Read at call time, not import time, so an app-setting change takes
    # effect on the next request instead of requiring a restart.
    return os.getenv("OPENAI_DEPLOYMENT_NAME", "gpt-4o")


def _get_client() -> AzureOpenAI:
    """
    Return the cached Azure OpenAI client, building it on first use.

    The client owns an HTTP connection pool; rebuilding it per request
    threw that pool away every time and forced a new TLS handshake.
    """
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:  # re-check: another thread may have won the race
                api_key  = os.getenv("OPENAI_API_KEY")
                endpoint = os.getenv("OPENAI_ENDPOINT")

                if not api_key or not endpoint:
                    raise ValueError(
                        "OPENAI_API_KEY and OPENAI_ENDPOINT must be set. "
                        "Check your local.settings.json (local) or Function App config (Azure)."
                    )

                _client = AzureOpenAI(
                    api_key=api_key,
                    api_version="2024-10-21",  # latest GA; preview versions get retired
                    azure_endpoint=endpoint,
                    max_retries=MAX_RETRIES,
                    timeout=REQUEST_TIMEOUT,
                )
    return _client


def generate_response(system_prompt: str, conversation_messages: list) -> tuple:
    """
    Send messages to Azure OpenAI and return (response_text, usage_stats).

    Args:
        system_prompt:         The system instruction for the current bot mode.
        conversation_messages: List of {"role": ..., "content": ...} dicts,
                               including the latest user message at the end.

    Returns:
        (response_text, usage) where usage = {"prompt_tokens": N, "completion_tokens": N}

    Raises:
        Propagates SDK exceptions to the handler, which turns them into a 503.
    """
    client = _get_client()

    messages = [
        {"role": "system", "content": system_prompt},
        *conversation_messages
    ]

    # No hand-rolled retry loop here. The previous version wrapped three
    # attempts (with blocking time.sleep) around an SDK that already retries
    # internally — so a rate-limited request could fan out to 3x the SDK's own
    # attempts, while time.sleep held the worker idle on billable wall-clock.
    response = client.chat.completions.create(
        model=_deployment_name(),
        messages=messages,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )

    choice = response.choices[0]
    content = choice.message.content

    # content is None when a content filter fires or the model returns no
    # text. Previously that was handed back to the caller as JSON null.
    if not content:
        logger.warning("Empty completion (finish_reason=%s)", choice.finish_reason)
        content = (
            "I wasn't able to produce a response to that. Try rephrasing?"
        )
    elif choice.finish_reason == "length":
        logger.info("Response truncated at max_tokens=%d", MAX_TOKENS)

    usage = {
        "prompt_tokens":     response.usage.prompt_tokens,
        "completion_tokens": response.usage.completion_tokens,
        "total_tokens":      response.usage.total_tokens,
        # Surfaced to the client so a capped reply can say so, rather than
        # appearing to stop mid-sentence for no reason.
        "truncated":         choice.finish_reason == "length",
    }

    logger.info("OpenAI response received. Tokens: %d", usage["total_tokens"])
    return content, usage
