"""
ConversationHandler/conversation_handler.py
─────────────────────────────────────────────────────────
Core request handler. Orchestrates:
  1. Parse and validate incoming request
  2. Load conversation history from Cosmos DB
  3. Detect intent (support / technical / conversational)
  4. Route to appropriate handler
  5. Save response to Cosmos DB
  6. Return response to caller
─────────────────────────────────────────────────────────
"""

import json
import logging
import azure.functions as func

from ConversationHandler.cosmos_client import load_conversation_history, save_message
from ConversationHandler.openai_client import generate_response
from ConversationHandler.intent_detector import detect_intent
from ConversationHandler.token_counter import count_tokens, estimate_cost
from ConversationHandler.prompts import get_system_prompt
from ConversationHandler.session import resolve_session_id

logger = logging.getLogger(__name__)

# Every character here is billed as input tokens on a public, anonymous
# endpoint, so the cap is a cost control as much as a validation rule.
MAX_MESSAGE_CHARS = 2000

# How many past messages to replay to the model. Also bounds input cost.
HISTORY_LIMIT = 10


def handle(req: func.HttpRequest) -> func.HttpResponse:
    """
    Main handler. Called by function_app.py on every POST /api/chat.
    """
    # ── 1. Parse and validate ────────────────────────────
    try:
        body = req.get_json()
    except ValueError:
        return _error_response("Request body must be valid JSON.", 400)

    if not isinstance(body, dict):
        return _error_response("Request body must be a JSON object.", 400)

    raw_message = body.get("message")
    if not isinstance(raw_message, str):
        # Previously this was body.get("message", "").strip(), which threw
        # AttributeError -> HTTP 500 for any non-string value.
        return _error_response("Field 'message' is required and must be a string.", 400)

    user_message = raw_message.strip()
    if not user_message:
        return _error_response("Field 'message' is required and cannot be empty.", 400)

    if len(user_message) > MAX_MESSAGE_CHARS:
        return _error_response(
            f"Message is too long ({len(user_message)} characters). "
            f"This demo accepts up to {MAX_MESSAGE_CHARS}.",
            413,
        )

    # Never trust a caller-supplied conversation key: an unguessable ID is
    # the only thing standing between one visitor and another's history.
    user_id = resolve_session_id(body.get("userId"))

    # Log the length, not the text. This is a public endpoint and the
    # traces land in Application Insights.
    logger.info("[%s] Message received (%d chars)", user_id[:8], len(user_message))

    # ── 2. Load conversation history ─────────────────────
    try:
        history = load_conversation_history(user_id, limit=HISTORY_LIMIT)
    except Exception as e:
        logger.error("[%s] Failed to load history: %s", user_id[:8], e)
        history = []  # Degrade gracefully — continue without history

    # ── 3. Detect intent ─────────────────────────────────
    intent = detect_intent(user_message)
    logger.info("[%s] Intent detected: %s", user_id[:8], intent)

    # ── 4. Build prompt & generate response ──────────────
    system_prompt = get_system_prompt(intent)
    conversation_messages = _build_messages(history, user_message)

    try:
        response_text, usage = generate_response(system_prompt, conversation_messages)
    except Exception as e:
        logger.error("[%s] OpenAI call failed: %s", user_id[:8], e)
        return _error_response("The AI service is temporarily unavailable. Please try again.", 503)

    # ── 5. Log token usage & estimated cost ──────────────
    tokens_used = count_tokens(usage)
    cost_estimate = estimate_cost(usage)
    logger.info(
        "[%s] Tokens used: %d | Estimated cost: $%.4f", user_id[:8], tokens_used, cost_estimate
    )

    # ── 6. Save to Cosmos DB ─────────────────────────────
    try:
        save_message(user_id, "user", user_message)
        save_message(user_id, "assistant", response_text)
    except Exception as e:
        # Log the error but don't fail the request — user still gets their response
        logger.warning("[%s] Failed to save to Cosmos DB: %s", user_id[:8], e)

    # ── 7. Return response ────────────────────────────────
    # userId is echoed back so a first-time caller learns the ID the
    # server minted for them and can send it on the next turn.
    return func.HttpResponse(
        json.dumps({
            "response": response_text,
            "intent": intent,
            "userId": user_id,
            "tokensUsed": tokens_used,
            "estimatedCostUSD": cost_estimate,
            "truncated": bool(usage.get("truncated"))
        }),
        mimetype="application/json",
        status_code=200
    )


def _build_messages(history: list, new_message: str) -> list:
    """
    Convert Cosmos DB history records into the format OpenAI expects:
    [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}, ...]
    """
    messages = [
        {"role": item["role"], "content": item["message"]}
        for item in history
        if item.get("role") and item.get("message")
    ]
    messages.append({"role": "user", "content": new_message})
    return messages


def _error_response(message: str, status_code: int) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"error": message}),
        mimetype="application/json",
        status_code=status_code
    )
