"""
ConversationHandler/conversation_handler.py
─────────────────────────────────────────────────────────
Core request handler. Orchestrates:
  1. Parse incoming request
  2. Load conversation history from Cosmos DB
  3. Detect intent (support / technical / conversational)
  4. Route to appropriate handler
  5. Save response to Cosmos DB
  6. Return response to caller
─────────────────────────────────────────────────────────
"""

import json
import uuid
import logging
import azure.functions as func

from ConversationHandler.cosmos_client import load_conversation_history, save_message
from ConversationHandler.openai_client import generate_response
from ConversationHandler.intent_detector import detect_intent
from ConversationHandler.token_counter import count_tokens, estimate_cost
from ConversationHandler.prompts import get_system_prompt

logger = logging.getLogger(__name__)


def handle(req: func.HttpRequest) -> func.HttpResponse:
    """
    Main handler. Called by function_app.py on every POST /api/chat.
    """
    # ── 1. Parse request ─────────────────────────────────
    try:
        body = req.get_json()
    except ValueError:
        return _error_response("Request body must be valid JSON.", 400)

    user_message = body.get("message", "").strip()
    user_id = body.get("userId") or str(uuid.uuid4())  # Generate ID if not provided

    if not user_message:
        return _error_response("Field 'message' is required and cannot be empty.", 400)

    logger.info(f"[{user_id}] Message received: {user_message[:80]}...")  # Truncate for logs

    # ── 2. Load conversation history ─────────────────────
    try:
        history = load_conversation_history(user_id, limit=10)
    except Exception as e:
        logger.error(f"[{user_id}] Failed to load history: {e}")
        history = []  # Degrade gracefully — continue without history

    # ── 3. Detect intent ─────────────────────────────────
    intent = detect_intent(user_message)
    logger.info(f"[{user_id}] Intent detected: {intent}")

    # ── 4. Build prompt & generate response ──────────────
    system_prompt = get_system_prompt(intent)
    conversation_messages = _build_messages(history, user_message)

    try:
        response_text, usage = generate_response(system_prompt, conversation_messages)
    except Exception as e:
        logger.error(f"[{user_id}] OpenAI call failed: {e}")
        return _error_response("The AI service is temporarily unavailable. Please try again.", 503)

    # ── 5. Log token usage & estimated cost ──────────────
    tokens_used = count_tokens(usage)
    cost_estimate = estimate_cost(usage)
    logger.info(f"[{user_id}] Tokens used: {tokens_used} | Estimated cost: ${cost_estimate:.4f}")

    # ── 6. Save to Cosmos DB ─────────────────────────────
    try:
        save_message(user_id, "user", user_message)
        save_message(user_id, "assistant", response_text)
    except Exception as e:
        # Log the error but don't fail the request — user still gets their response
        logger.warning(f"[{user_id}] Failed to save to Cosmos DB: {e}")

    # ── 7. Return response ────────────────────────────────
    return func.HttpResponse(
        json.dumps({
            "response": response_text,
            "intent": intent,
            "userId": user_id,
            "tokensUsed": tokens_used,
            "estimatedCostUSD": cost_estimate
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
    ]
    messages.append({"role": "user", "content": new_message})
    return messages


def _error_response(message: str, status_code: int) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"error": message}),
        mimetype="application/json",
        status_code=status_code
    )
