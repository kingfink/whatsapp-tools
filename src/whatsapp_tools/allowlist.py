"""The approved-chats allowlist and chat resolution.

`read`/`search` may only touch chats the user has approved. The allowlist is a
JSON array of chat JIDs under Application Support.
"""

import json
import sqlite3

from . import reader, storage
from .models import Chat


class AmbiguousChat(LookupError):
    """A name token matched more than one chat."""

    def __init__(self, token: str, candidates: list[str]) -> None:
        self.candidates = candidates
        super().__init__(
            f"{token!r} matches multiple chats: {', '.join(candidates)}. Be more specific."
        )


class NotAllowed(PermissionError):
    """The chat is not on the approved allowlist."""


def load_allowlist() -> list[str]:
    path = storage.allowlist_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return []
    return [str(jid) for jid in data] if isinstance(data, list) else []


def add_to_allowlist(jid: str) -> None:
    jids = load_allowlist()
    if jid not in jids:
        jids.append(jid)
    path = storage.allowlist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jids, indent=2) + "\n")


def resolve_chat(con: sqlite3.Connection, token: str) -> Chat:
    """Resolve a chat by exact JID, else case-insensitive name substring."""
    chats = reader.list_chats(con)
    for chat in chats:
        if chat.jid == token:
            return chat
    matches = [chat for chat in chats if token.lower() in chat.name.lower()]
    if not matches:
        raise LookupError(f"No chat matches {token!r}.")
    if len(matches) > 1:
        raise AmbiguousChat(token, [chat.name for chat in matches])
    return matches[0]


def require_allowed(chat: Chat) -> None:
    if chat.jid not in load_allowlist():
        raise NotAllowed(
            f"Chat {chat.name!r} ({chat.jid}) is not approved. "
            f"Run: wa allow {chat.jid!r}"
        )
