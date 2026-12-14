"""Public data shapes returned by the reader and serialized by the CLI."""

from datetime import datetime

from pydantic import BaseModel


class Chat(BaseModel):
    pk: int
    jid: str
    name: str
    is_group: bool
    kind: str  # "dm", "group", "community", or "other" (from ZSESSIONTYPE)
    last_message_at: datetime | None


class Message(BaseModel):
    pk: int
    chat_pk: int
    sent_at: datetime
    from_me: bool
    sender: str
    type: str
    text: str | None
    media_path: str | None
    media_title: str | None
    stanza_id: str | None
