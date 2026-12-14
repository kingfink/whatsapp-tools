import pytest

from whatsapp_tools import allowlist
from whatsapp_tools.models import Chat


def test_add_and_load_allowlist_roundtrip(redirect_storage):
    allowlist.add_to_allowlist("123@g.us")
    allowlist.add_to_allowlist("123@g.us")
    assert allowlist.load_allowlist() == ["123@g.us"]


def test_resolve_chat_by_name_substring_and_jid(con):
    assert allowlist.resolve_chat(con, "Baby Gear").jid.endswith("@g.us")
    assert allowlist.resolve_chat(con, "123@g.us").jid == "123@g.us"


def test_resolve_chat_ambiguous_raises_with_candidates(con):
    with pytest.raises(allowlist.AmbiguousChat):
        allowlist.resolve_chat(con, "chat")  # matches "Gear Chat" and "Baby Chat"


def test_require_allowed_blocks_unapproved(redirect_storage):
    chat = Chat(pk=9, jid="999@g.us", name="X", is_group=True, kind="group", last_message_at=None)
    with pytest.raises(allowlist.NotAllowed):
        allowlist.require_allowed(chat)
