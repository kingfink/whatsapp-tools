"""Decoding helpers: Cocoa timestamps, message-type labels, sender and mention
resolution. Pure functions, no I/O, so they are cheap to test in isolation.
"""

import re
from datetime import UTC, datetime

COCOA_EPOCH = 978307200  # seconds between 2001-01-01 (Cocoa) and 1970-01-01 (Unix)

TYPE_LABELS: dict[int, str] = {
    0: "text",
    1: "image",
    2: "video",
    3: "audio",
    4: "contact",
    5: "location",
    7: "link",
    8: "document",
    14: "deleted",
    15: "sticker",
}

# Group events; omitted from results entirely.
SKIP_TYPES: set[int] = {6, 10}

_MENTION_RE = re.compile(r"@(\d+)")


def to_unix(cocoa_seconds: float) -> datetime:
    """Convert a ZMESSAGEDATE/ZLASTMESSAGEDATE value to a UTC-aware datetime."""
    return datetime.fromtimestamp(cocoa_seconds + COCOA_EPOCH, tz=UTC)


def type_label(message_type: int) -> str:
    return TYPE_LABELS.get(message_type, f"other({message_type})")


def _first_nonempty(*values: str | None) -> str | None:
    for value in values:
        if value:
            return value
    return None


def resolve_sender(
    *,
    from_me: bool,
    push_name: str | None,
    from_jid: str | None,
    member_name: str | None,
    pushname_map: dict[str, str],
) -> str:
    """Best display name for a message sender.

    Order: "Me" when from_me; else the message push name, the profile push name
    for the jid, the group-member name, the jid's local part, else "Unknown".
    Empty strings are treated as absent (WhatsApp stores "" rather than NULL).
    """
    if from_me:
        return "Me"
    mapped = pushname_map.get(from_jid) if from_jid else None
    local = from_jid.split("@", 1)[0] if from_jid else None
    return _first_nonempty(push_name, mapped, member_name, local) or "Unknown"


def resolve_mentions(text: str, pushname_map: dict[str, str]) -> str:
    """Replace ``@<digits>`` mentions with ``@<name>`` when the jid is known."""

    def repl(match: re.Match[str]) -> str:
        digits = match.group(1)
        name = pushname_map.get(f"{digits}@s.whatsapp.net")
        return f"@{name}" if name else match.group(0)

    return _MENTION_RE.sub(repl, text)
