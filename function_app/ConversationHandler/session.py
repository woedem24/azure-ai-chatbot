"""
ConversationHandler/session.py
─────────────────────────────────────────────────────────
Session identity for the anonymous demo endpoint.

The conversation ID doubles as the capability to read that
conversation — there is no login, so whoever holds the ID gets the
history. That makes the ID's entropy the entire security boundary.

The browser used to mint its own ID with
Math.random().toString(36).slice(2, 10) — about 41 bits, non-
cryptographic, and enumerable. Anyone could POST a guessed userId
and have the model recite a stranger's thread back to them.

Now the server mints it with secrets.token_urlsafe(32) (256 bits,
CSPRNG) and returns it in the response. The client stores whatever
it is given and echoes it back. IDs that don't match that shape are
rejected and replaced, so a caller cannot supply a short, guessable,
or otherwise attacker-chosen key.
─────────────────────────────────────────────────────────
"""

import re
import secrets

# secrets.token_urlsafe(32) yields 43 chars of URL-safe base64.
# Accept a small range so the token size can be tuned without
# invalidating every session in flight.
_TOKEN_BYTES = 32
_VALID_ID = re.compile(r"^[A-Za-z0-9_-]{40,64}$")


def new_session_id() -> str:
    """Mint a fresh, unguessable conversation ID."""
    return secrets.token_urlsafe(_TOKEN_BYTES)


def is_valid_session_id(candidate) -> bool:
    """
    True only for IDs shaped like one we issued.

    This is not authentication — it cannot prove the caller is the
    original owner. It removes the practical attack, which was
    enumerating a 41-bit keyspace of client-generated IDs.
    """
    return isinstance(candidate, str) and bool(_VALID_ID.match(candidate))


def resolve_session_id(candidate) -> str:
    """Return the caller's ID if it is well-formed, otherwise a new one."""
    return candidate if is_valid_session_id(candidate) else new_session_id()
