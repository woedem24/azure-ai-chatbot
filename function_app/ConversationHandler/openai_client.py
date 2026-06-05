"""
ConversationHandler/openai_client.py
─────────────────────────────────────────────────────────
Handles all communication with Azure OpenAI.
Includes retry logic for rate limits and transient errors.
─────────────────────────────────────────────────────────
"""

import os
import time
import logging
from openai import AzureOpenAI, RateLimitError, APITimeoutError, APIConnectionError

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────
DEPLOYMENT_NAME = os.getenv("OPENAI_DEPLOYMENT_NAME", "gpt-4o")
MAX_TOKENS      = 500    # Keep responses concise — saves cost
TEMPERATURE     = 0.7    # Balanced: creative but consistent
MAX_RETRIES     = 3      # Retry up to 3 times on transient errors
RETRY_DELAY     = 2      # Seconds between retries (doubles each attempt)


def _get_client() -> AzureOpenAI:
    """
    Instantiate Azure OpenAI client.
    Credentials are pulled from environment variables
    (which are backed by Key Vault in production).
    """
    api_key  = os.getenv("OPENAI_API_KEY")
    endpoint = os.getenv("OPENAI_ENDPOINT")

    if not api_key or not endpoint:
        raise ValueError(
            "OPENAI_API_KEY and OPENAI_ENDPOINT must be set. "
            "Check your local.settings.json (local) or Function App config (Azure)."
        )

    return AzureOpenAI(
        api_key=api_key,
        api_version="2024-05-01-preview",
        azure_endpoint=endpoint
    )


def generate_response(system_prompt: str, conversation_messages: list) -> tuple[str, dict]:
    """
    Send messages to Azure OpenAI and return (response_text, usage_stats).

    Args:
        system_prompt:         The system instruction for the current bot mode.
        conversation_messages: List of {"role": ..., "content": ...} dicts,
                               including the latest user message at the end.

    Returns:
        (response_text, usage) where usage = {"prompt_tokens": N, "completion_tokens": N}

    Raises:
        Exception on non-retryable errors (propagates to handler for 503 response).
    """
    client = _get_client()

    messages = [
        {"role": "system", "content": system_prompt},
        *conversation_messages
    ]

    # ── Retry loop ────────────────────────────────────────
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info(f"OpenAI request attempt {attempt}/{MAX_RETRIES}")

            response = client.chat.completions.create(
                model=DEPLOYMENT_NAME,
                messages=messages,
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS
            )

            content = response.choices[0].message.content
            usage   = {
                "prompt_tokens":     response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens":      response.usage.total_tokens
            }

            logger.info(f"OpenAI response received. Tokens: {usage['total_tokens']}")
            return content, usage

        except RateLimitError:
            wait = RETRY_DELAY * (2 ** (attempt - 1))  # Exponential backoff
            logger.warning(f"Rate limit hit. Waiting {wait}s before retry {attempt}/{MAX_RETRIES}")
            if attempt < MAX_RETRIES:
                time.sleep(wait)
            else:
                raise

        except (APITimeoutError, APIConnectionError) as e:
            wait = RETRY_DELAY * attempt
            logger.warning(f"Transient error ({type(e).__name__}). Waiting {wait}s. Attempt {attempt}/{MAX_RETRIES}")
            if attempt < MAX_RETRIES:
                time.sleep(wait)
            else:
                raise

        except Exception as e:
            # Non-retryable error — log and propagate immediately
            logger.error(f"Non-retryable OpenAI error: {type(e).__name__}: {e}")
            raise
