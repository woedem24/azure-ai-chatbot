"""
tests/test_session.py
─────────────────────────────────────────────────────────
Session ID handling.

The conversation ID is the only thing gating access to a thread's
history on an anonymous endpoint, so these are security tests.
─────────────────────────────────────────────────────────
"""

from ConversationHandler.session import (
    new_session_id,
    is_valid_session_id,
    resolve_session_id,
)


class TestNewSessionId:

    def test_is_long_enough_to_resist_enumeration(self):
        # secrets.token_urlsafe(32) -> 43 chars. The old client-side IDs
        # were 8 chars of base36 (~41 bits) and enumerable.
        assert len(new_session_id()) >= 40

    def test_ids_are_unique(self):
        assert len({new_session_id() for _ in range(500)}) == 500

    def test_own_ids_validate(self):
        assert is_valid_session_id(new_session_id())


class TestValidation:

    def test_rejects_short_legacy_client_ids(self):
        # This is exactly the shape the browser used to mint.
        assert not is_valid_session_id("web-a3f9c2d1")

    def test_rejects_empty_and_none(self):
        assert not is_valid_session_id("")
        assert not is_valid_session_id(None)

    def test_rejects_non_string_types(self):
        for value in (123, [], {}, True):
            assert not is_valid_session_id(value)

    def test_rejects_characters_outside_url_safe_alphabet(self):
        assert not is_valid_session_id("../../etc/passwd" + "a" * 30)
        assert not is_valid_session_id("a" * 20 + "'; DROP TABLE--" + "b" * 20)

    def test_rejects_absurdly_long_input(self):
        assert not is_valid_session_id("a" * 5000)


class TestResolve:

    def test_keeps_a_well_formed_id(self):
        existing = new_session_id()
        assert resolve_session_id(existing) == existing

    def test_replaces_a_guessable_id(self):
        resolved = resolve_session_id("web-a3f9c2d1")
        assert resolved != "web-a3f9c2d1"
        assert is_valid_session_id(resolved)

    def test_mints_one_when_absent(self):
        assert is_valid_session_id(resolve_session_id(None))
