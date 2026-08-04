"""
ConversationHandler/cosmos_client.py
─────────────────────────────────────────────────────────
Handles all Cosmos DB operations:
  - Save messages (user + assistant turns)
  - Load conversation history
─────────────────────────────────────────────────────────
"""

import os
import uuid
import logging
import threading
from datetime import datetime, timezone
from azure.cosmos import CosmosClient, exceptions

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────
DATABASE_NAME           = "chatbot-db"
CONVERSATIONS_CONTAINER = "conversations"

# ── Cached client ─────────────────────────────────────────
# A CosmosClient owns a connection pool and does its own auth. Building
# one per call meant a fresh TLS handshake on every operation — three
# per chat request — which burns latency and exhausts SNAT ports under
# load. Build it once per worker process instead.
_client = None
_client_lock = threading.Lock()


def _get_client() -> CosmosClient:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:  # re-check: another thread may have won the race
                connection_string = os.getenv("COSMOS_DB_CONNECTION_STRING")
                if not connection_string:
                    raise ValueError(
                        "COSMOS_DB_CONNECTION_STRING not set. "
                        "Check your local.settings.json (local) or Function App config (Azure)."
                    )
                _client = CosmosClient.from_connection_string(connection_string)
    return _client


def _get_container(container_name: str):
    """Returns a Cosmos DB container client from the cached connection."""
    db = _get_client().get_database_client(DATABASE_NAME)
    return db.get_container_client(container_name)


def save_message(user_id: str, role: str, message: str) -> None:
    """
    Save a single message turn to Cosmos DB.

    Args:
        user_id: Unique identifier for the user (partition key).
        role:    "user" or "assistant".
        message: The message text.
    """
    container = _get_container(CONVERSATIONS_CONTAINER)

    item = {
        "id":        str(uuid.uuid4()),   # Cosmos DB requires a unique 'id' field
        "userId":    user_id,             # Partition key
        "role":      role,
        "message":   message,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    container.create_item(body=item)
    logger.info("Saved %s message for user %s", role, user_id[:8])


def load_conversation_history(user_id: str, limit: int = 10) -> list:
    """
    Load the most recent N messages for a user, in chronological order.

    Args:
        user_id: The user's unique ID.
        limit:   Max number of messages to return (default 10 = 5 turns).
                 Keep this low to control token costs.

    Returns:
        List of message dicts: [{"role": ..., "message": ..., "timestamp": ...}]
    """
    container = _get_container(CONVERSATIONS_CONTAINER)

    # OFFSET/LIMIT rather than "SELECT TOP @limit": parameterised TOP is not
    # reliably supported, and the caller swallows query failures into an empty
    # history — so a broken query here would silently disable conversation
    # memory with nothing in the logs to show for it. See tests/test_cosmos_query.py.
    query = """
        SELECT c.role, c.message, c.timestamp
        FROM c
        WHERE c.userId = @userId
        ORDER BY c.timestamp DESC
        OFFSET 0 LIMIT @limit
    """

    try:
        items = list(container.query_items(
            query=query,
            parameters=[
                {"name": "@userId", "value": user_id},
                {"name": "@limit",  "value": limit}
            ],
            partition_key=user_id  # scoped to one partition — no cross-partition fan-out
        ))

        # Reverse to get chronological order (oldest first)
        items.reverse()
        logger.info("Loaded %d messages for user %s", len(items), user_id[:8])
        return items

    except exceptions.CosmosHttpResponseError as e:
        # Loud on purpose: this is the failure mode that silently removes the
        # product's headline feature.
        logger.error("Cosmos DB history query FAILED for user %s: %s", user_id[:8], e)
        return []  # Return empty history rather than crashing
