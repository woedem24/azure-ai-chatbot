"""
ConversationHandler/cosmos_client.py
─────────────────────────────────────────────────────────
Handles all Cosmos DB operations:
  - Save messages (user + assistant turns)
  - Load conversation history
  - User profile management (Phase 3)
─────────────────────────────────────────────────────────
"""

import os
import uuid
import logging
from datetime import datetime, timezone
from azure.cosmos import CosmosClient, exceptions

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────
DATABASE_NAME           = "chatbot-db"
CONVERSATIONS_CONTAINER = "conversations"
PROFILES_CONTAINER      = "user_profiles"


def _get_container(container_name: str):
    """
    Returns a Cosmos DB container client.
    Connection string is loaded from environment variable (backed by Key Vault).
    """
    connection_string = os.getenv("COSMOS_DB_CONNECTION_STRING")
    if not connection_string:
        raise ValueError(
            "COSMOS_DB_CONNECTION_STRING not set. "
            "Check your local.settings.json (local) or Function App config (Azure)."
        )

    client = CosmosClient.from_connection_string(connection_string)
    db     = client.get_database_client(DATABASE_NAME)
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
    logger.info(f"Saved {role} message for user {user_id}")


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

    # Order by timestamp descending to get the latest N, then reverse for chronological order
    query = """
        SELECT TOP @limit c.role, c.message, c.timestamp
        FROM c
        WHERE c.userId = @userId
        ORDER BY c.timestamp DESC
    """

    try:
        items = list(container.query_items(
            query=query,
            parameters=[
                {"name": "@userId", "value": user_id},
                {"name": "@limit",  "value": limit}
            ],
            enable_cross_partition_query=False  # userId is our partition key — no cross-partition needed
        ))

        # Reverse to get chronological order (oldest first)
        items.reverse()
        logger.info(f"Loaded {len(items)} messages for user {user_id}")
        return items

    except exceptions.CosmosHttpResponseError as e:
        logger.error(f"Cosmos DB query failed for user {user_id}: {e}")
        return []  # Return empty history rather than crashing


def get_user_profile(user_id: str) -> dict:
    """
    Load a user's profile (preferences, bot mode, etc.).
    Returns empty dict if no profile exists yet.
    """
    container = _get_container(PROFILES_CONTAINER)

    try:
        profile = container.read_item(item=user_id, partition_key=user_id)
        return profile
    except exceptions.CosmosResourceNotFoundError:
        return {}  # New user — no profile yet
    except Exception as e:
        logger.error(f"Failed to load profile for {user_id}: {e}")
        return {}


def save_user_profile(user_id: str, profile_data: dict) -> None:
    """
    Create or update a user profile.
    """
    container = _get_container(PROFILES_CONTAINER)

    profile = {
        "id":        user_id,
        "userId":    user_id,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        **profile_data
    }

    container.upsert_item(body=profile)
    logger.info(f"Saved profile for user {user_id}")
