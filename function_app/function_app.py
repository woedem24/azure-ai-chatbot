"""
azure_chatbot/function_app.py
─────────────────────────────────────────────────────────
Entry point for the Azure Function App.
All routes are registered here and delegate to handlers.
─────────────────────────────────────────────────────────
"""

import azure.functions as func
import json
import logging

from ConversationHandler import conversation_handler
from ConversationHandler import rate_limiter

# ── Logging ──────────────────────────────────────────────
# Azure Functions sends these logs to Application Insights automatically.
logger = logging.getLogger(__name__)

# ── Function App ─────────────────────────────────────────
app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.route(route="chat", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
def chat(req: func.HttpRequest) -> func.HttpResponse:
    """
    POST /api/chat
    Body: { "message": "...", "userId": "..." }
    Returns: { "response": "...", "intent": "...", "userId": "..." }

    ANONYMOUS for the public portfolio demo (GitHub Pages web chat).
    Cost exposure is fenced: max 500 output tokens per reply, 10-message
    history window, and per-request cost logging to Application Insights.
    Switch back to AuthLevel.FUNCTION to key-protect the endpoint.
    """
    logger.info("Received chat request")

    # ── Rate limiting (public demo guardrail) ────────────
    ip = rate_limiter.client_ip(req)
    if not rate_limiter.allow(ip):
        return func.HttpResponse(
            json.dumps({"error": "Rate limit exceeded — please wait a moment and try again."}),
            mimetype="application/json",
            status_code=429,
        )

    return conversation_handler.handle(req)


@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    """
    GET /api/health
    Simple health check — useful for monitoring and demos.
    Anonymous (no key) so uptime monitors can reach it; the chat
    endpoint stays key-protected at FUNCTION auth level.
    """
    return func.HttpResponse(
        '{"status": "healthy", "service": "azure-chatbot"}',
        mimetype="application/json",
        status_code=200
    )
