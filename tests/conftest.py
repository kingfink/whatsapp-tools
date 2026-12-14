"""Shared test fixtures: a synthetic, real-shaped ChatStorage.sqlite.

`make_chatstorage` builds a database with the same tables and columns the
reader queries, populated with a small deterministic dataset, and returns the
open connection. The connection is kept open so the WAL sibling files persist
on disk (SQLite checkpoints and removes them on final close) — this mirrors
WhatsApp holding the live DB open with a live -wal.

Times are Cocoa seconds (seconds since 2001-01-01); production adds 978307200.
"""

import sqlite3

import pytest

from whatsapp_tools import storage

# Identifiers the reader/cli tests rely on.
GROUP_PK = 1  # "Baby Gear", jid 123@g.us
GEAR_CHAT_PK = 2  # "Gear Chat", jid 222@g.us
INDIV_PK = 3  # "Baby Chat", jid 333@s.whatsapp.net
COMMUNITY_PK = 4  # "Community Hub", jid 777@g.us, ZSESSIONTYPE=4
GROUP_JID = "123@g.us"

DANA_JID = "444@lid"
SAM_JID = "247137333989523@lid"
UNNAMED_JID = "555@lid"  # a group member with no profile name

# WhatsApp desktop fills these name-looking columns with encoded data.
OPAQUE_PUSH = "IAA="  # ZWAMESSAGE.ZPUSHNAME
OPAQUE_FIRST = "+ABcdEfGH"  # ZWAGROUPMEMBER.ZFIRSTNAME

_SCHEMA = """
create table ZWACHATSESSION (
    Z_PK integer primary key,
    ZCONTACTJID text,
    ZPARTNERNAME text,
    ZSESSIONTYPE integer,
    ZLASTMESSAGEDATE real
);
create table ZWAMESSAGE (
    Z_PK integer primary key,
    ZCHATSESSION integer,
    ZMESSAGEDATE real,
    ZISFROMME integer,
    ZTEXT text,
    ZMESSAGETYPE integer,
    ZSTANZAID text,
    ZMEDIAITEM integer,
    ZGROUPMEMBER integer,
    ZFROMJID text,
    ZPUSHNAME text
);
create table ZWAMEDIAITEM (
    Z_PK integer primary key,
    ZMESSAGE integer,
    ZMEDIALOCALPATH text,
    ZTITLE text
);
create table ZWAGROUPMEMBER (
    Z_PK integer primary key,
    ZCHATSESSION integer,
    ZMEMBERJID text,
    ZCONTACTNAME text,
    ZFIRSTNAME text
);
create table ZWAPROFILEPUSHNAME (
    Z_PK integer primary key,
    ZJID text,
    ZPUSHNAME text
);
"""


def make_chatstorage(path, *, wal: bool = True) -> sqlite3.Connection:
    con = sqlite3.connect(str(path))
    if wal:
        con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)

    con.executemany(
        "insert into ZWACHATSESSION (Z_PK, ZCONTACTJID, ZPARTNERNAME, ZSESSIONTYPE,"
        " ZLASTMESSAGEDATE) values (?,?,?,?,?)",
        [
            (GROUP_PK, GROUP_JID, "Baby Gear", 1, 400.0),
            (GEAR_CHAT_PK, "222@g.us", "Gear Chat", 1, 300.0),
            (INDIV_PK, "333@s.whatsapp.net", "Baby Chat", 0, 200.0),
            (COMMUNITY_PK, "777@g.us", "Community Hub", 4, 150.0),
        ],
    )
    con.executemany(
        "insert into ZWAPROFILEPUSHNAME (Z_PK, ZJID, ZPUSHNAME) values (?,?,?)",
        [(1, DANA_JID, "Dana"), (2, SAM_JID, "Sam")],
    )
    con.executemany(
        "insert into ZWAGROUPMEMBER (Z_PK, ZCHATSESSION, ZMEMBERJID, ZCONTACTNAME, ZFIRSTNAME)"
        " values (?,?,?,?,?)",
        [
            (1, GROUP_PK, DANA_JID, "", OPAQUE_FIRST),
            (2, GROUP_PK, UNNAMED_JID, "", OPAQUE_FIRST),
        ],
    )
    # messages: (pk, chat, date, fromme, text, type, stanza, mediaitem, groupmember, fromjid, push)
    con.executemany(
        "insert into ZWAMESSAGE (Z_PK, ZCHATSESSION, ZMESSAGEDATE, ZISFROMME, ZTEXT,"
        " ZMESSAGETYPE, ZSTANZAID, ZMEDIAITEM, ZGROUPMEMBER, ZFROMJID, ZPUSHNAME)"
        " values (?,?,?,?,?,?,?,?,?,?,?)",
        [
            (
                1,
                GROUP_PK,
                100.0,
                0,
                "Looking for a stokke insert",
                0,
                "s1",
                None,
                1,
                GROUP_JID,
                OPAQUE_PUSH,
            ),
            (2, GROUP_PK, 200.0, 0, None, 1, "s2", 1, 1, GROUP_JID, OPAQUE_PUSH),
            (3, GROUP_PK, 250.0, 0, None, 6, "s3", None, 1, GROUP_JID, ""),
            (4, GROUP_PK, 260.0, 0, None, 10, "s4", None, 1, GROUP_JID, ""),
            (
                5,
                GROUP_PK,
                300.0,
                0,
                "ping @247137333989523 about it",
                0,
                "s5",
                None,
                2,
                GROUP_JID,
                OPAQUE_PUSH,
            ),
            (6, INDIV_PK, 150.0, 1, "hello direct", 0, "s6", None, None, None, OPAQUE_PUSH),
            (
                7,
                INDIV_PK,
                160.0,
                0,
                "no match here",
                0,
                "s7",
                None,
                None,
                "333@s.whatsapp.net",
                OPAQUE_PUSH,
            ),
        ],
    )
    con.executemany(
        "insert into ZWAMEDIAITEM (Z_PK, ZMESSAGE, ZMEDIALOCALPATH, ZTITLE) values (?,?,?,?)",
        [(1, 2, "Media/stokke.jpg", "stokke insert.jpg")],
    )
    con.commit()
    return con


@pytest.fixture
def redirect_storage(tmp_path, monkeypatch):
    """Point every whatsapp-tools write path at a temp dir."""
    app = tmp_path / "app"
    monkeypatch.setattr(storage, "app_support_dir", lambda: app)
    return app


@pytest.fixture
def source_db(tmp_path):
    """A synthetic source DB named like the real one, kept open for the WAL."""
    path = tmp_path / "ChatStorage.sqlite"
    con = make_chatstorage(path)
    yield path, con
    con.close()


@pytest.fixture
def con(redirect_storage, source_db):
    """A read-only connection to a freshly refreshed backup of the source DB."""
    from whatsapp_tools import backup

    src_path, _ = source_db
    backup.refresh_backup(source=src_path, force=True)
    read_con = backup.connect(source=src_path)
    yield read_con
    read_con.close()
