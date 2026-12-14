"""Queries over the read-only backup: list chats, read a chat, search.

Group events (types 6 and 10) are excluded everywhere. Sender names and @-
mentions are resolved through the profile push-name map; direct chats fall back
to the chat's name. Message rows are built the same way for every query via
``_message_from_row``.

Two name-looking columns are deliberately unused because WhatsApp desktop fills
them with encoded data: ZWAMESSAGE.ZPUSHNAME and ZWAGROUPMEMBER.ZFIRSTNAME.
"""

import sqlite3
from collections.abc import Collection
from datetime import datetime

from . import names
from .models import Chat, Message

_MESSAGE_SELECT = """
select
    m.Z_PK           as pk,
    m.ZCHATSESSION   as chat_pk,
    m.ZMESSAGEDATE   as date,
    m.ZISFROMME      as from_me,
    m.ZTEXT          as text,
    m.ZMESSAGETYPE   as type,
    m.ZSTANZAID      as stanza_id,
    -- In groups ZFROMJID is the group itself; the sender is the group member.
    coalesce(nullif(gm.ZMEMBERJID, ''), m.ZFROMJID) as sender_jid,
    med.ZMEDIALOCALPATH          as media_path,
    med.ZTITLE                   as media_title,
    coalesce(
        nullif(gm.ZCONTACTNAME, ''),
        case when s.ZCONTACTJID not like '%@g.us' then s.ZPARTNERNAME end
    ) as contact_name
from ZWAMESSAGE m
left join ZWACHATSESSION s on s.Z_PK = m.ZCHATSESSION
left join ZWAMEDIAITEM med on med.ZMESSAGE = m.Z_PK
left join ZWAGROUPMEMBER gm on gm.Z_PK = m.ZGROUPMEMBER
"""


# ZSESSIONTYPE → human label (worked out from the data, not documented).
_KIND = {0: "dm", 1: "group", 4: "community"}


def _pushname_map(con: sqlite3.Connection) -> dict[str, str]:
    rows = con.execute(
        "select ZJID as jid, ZPUSHNAME as name from ZWAPROFILEPUSHNAME"
        " where nullif(ZJID,'') is not null and nullif(ZPUSHNAME,'') is not null"
    ).fetchall()
    return {row["jid"]: row["name"] for row in rows}


def _cocoa(since: datetime) -> float:
    return since.timestamp() - names.COCOA_EPOCH


def _message_from_row(row: sqlite3.Row, pushname_map: dict[str, str]) -> Message:
    from_me = bool(row["from_me"])
    text = row["text"]
    if text:
        text = names.resolve_mentions(text, pushname_map)
    return Message(
        pk=row["pk"],
        chat_pk=row["chat_pk"],
        sent_at=names.to_unix(row["date"] or 0),
        from_me=from_me,
        sender=names.resolve_sender(
            from_me=from_me,
            jid=row["sender_jid"],
            contact_name=row["contact_name"],
            pushname_map=pushname_map,
        ),
        type=names.type_label(row["type"]),
        text=text,
        media_path=row["media_path"],
        media_title=row["media_title"],
        stanza_id=row["stanza_id"],
    )


def list_chats(con: sqlite3.Connection) -> list[Chat]:
    rows = con.execute(
        "select Z_PK as pk, ZCONTACTJID as jid, nullif(ZPARTNERNAME,'') as name,"
        " ZSESSIONTYPE as session_type, ZLASTMESSAGEDATE as last_date from ZWACHATSESSION"
        " where nullif(ZCONTACTJID,'') is not null"
        " order by ZLASTMESSAGEDATE desc"
    ).fetchall()
    chats = []
    for row in rows:
        jid = row["jid"]
        chats.append(
            Chat(
                pk=row["pk"],
                jid=jid,
                name=row["name"] or jid.split("@", 1)[0],
                is_group=jid.endswith("@g.us"),
                kind=_KIND.get(row["session_type"], "other"),
                last_message_at=names.to_unix(row["last_date"]) if row["last_date"] else None,
            )
        )
    return chats


def read_messages(
    con: sqlite3.Connection,
    chat_pk: int,
    *,
    since: datetime | None = None,
    limit: int = 50,
) -> list[Message]:
    """Most recent ``limit`` messages for a chat, returned oldest -> newest."""
    sql = _MESSAGE_SELECT + " where m.ZCHATSESSION = ? and m.ZMESSAGETYPE not in (6, 10)"
    params: list[object] = [chat_pk]
    if since is not None:
        sql += " and m.ZMESSAGEDATE >= ?"
        params.append(_cocoa(since))
    sql += " order by m.ZMESSAGEDATE desc limit ?"
    params.append(limit)
    pushname_map = _pushname_map(con)
    rows = con.execute(sql, params).fetchall()
    messages = [_message_from_row(row, pushname_map) for row in rows]
    messages.reverse()
    return messages


def search_messages(
    con: sqlite3.Connection,
    query: str,
    *,
    chat_pks: Collection[int] | None = None,
    since: datetime | None = None,
    limit: int = 100,
) -> list[Message]:
    """Search message bodies and media captions/titles, newest -> oldest.

    ``chat_pks`` restricts the search inside the query, so ``limit`` counts only
    hits from those chats.
    """
    sql = _MESSAGE_SELECT + (
        " where m.ZMESSAGETYPE not in (6, 10)"
        " and (lower(m.ZTEXT) like ? or lower(med.ZTITLE) like ?)"
    )
    pattern = f"%{query.lower()}%"
    params: list[object] = [pattern, pattern]
    if chat_pks is not None:
        sql += f" and m.ZCHATSESSION in ({','.join('?' * len(chat_pks))})"
        params.extend(chat_pks)
    if since is not None:
        sql += " and m.ZMESSAGEDATE >= ?"
        params.append(_cocoa(since))
    sql += " order by m.ZMESSAGEDATE desc limit ?"
    params.append(limit)
    pushname_map = _pushname_map(con)
    rows = con.execute(sql, params).fetchall()
    return [_message_from_row(row, pushname_map) for row in rows]
