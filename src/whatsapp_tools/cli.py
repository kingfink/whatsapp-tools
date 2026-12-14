"""The ``wa`` command: doctor, chats, allow, allowed, read, search.

Read-only. ``read`` and ``search`` require the chat to be on the allowlist;
``chats``/``allow``/``allowed``/``doctor`` do not. Errors print one line to
stderr and return a non-zero exit code.
"""

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta

from . import allowlist, backup, reader, render, storage
from .models import Chat, Message

_RELATIVE_RE = re.compile(r"^(\d+)([mhd])$")
_UNIT_SECONDS = {"m": 60, "h": 3600, "d": 86400}


def parse_since(value: str) -> datetime:
    """Parse ``--since`` as a relative span (30m/2h/3d) or an ISO date/datetime."""
    match = _RELATIVE_RE.match(value.strip())
    if match:
        amount, unit = int(match.group(1)), match.group(2)
        return datetime.now(tz=UTC) - timedelta(seconds=amount * _UNIT_SECONDS[unit])
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _print_chats(chats: list[Chat], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps([c.model_dump(mode="json") for c in chats], indent=2))
        return
    rows = [
        [
            render.Cell(render.truncate(c.name, 30)),
            render.Cell(c.jid),
            render.Cell(c.kind),
            render.Cell(c.last_message_at.isoformat() if c.last_message_at else ""),
        ]
        for c in chats
    ]
    for line in render.render_table(["Name", "JID", "Kind", "Last"], rows):
        print(line)


def _print_messages(messages: list[Message], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps([m.model_dump(mode="json") for m in messages], indent=2))
        return
    rows = []
    for m in messages:
        body = m.text or (f"[{m.type}: {m.media_title}]" if m.media_title else f"[{m.type}]")
        body = " ".join(body.split())  # multi-line messages must stay on one row
        rows.append(
            [
                render.Cell(m.sent_at.isoformat(sep=" ", timespec="minutes")),
                render.Cell(render.truncate(m.sender, 20)),
                render.Cell(render.truncate(body, render.terminal_width() - 45)),
            ]
        )
    for line in render.render_table(["Time", "Sender", "Message"], rows):
        print(line)


def _allowlist_status() -> str:
    path = storage.allowlist_path()
    if not path.exists():
        return f"Allowlist: {path} (none yet — approve with: sudo wa allow <chat>)"
    if os.access(path, os.W_OK):
        return f"Allowlist: {path} (writable — root-own it to lock approvals; see README)"
    return f"Allowlist: {path} (read-only — approvals require: sudo wa allow <chat>)"


def _cmd_doctor(args: argparse.Namespace) -> int:
    print(f"Source DB: {storage.source_db_path()}")
    print(f"Backups:   {storage.backups_dir()}")
    print(_allowlist_status())
    try:
        backup.refresh_backup()
    except backup.AccessError as exc:
        print(f"Access: FAILED — {exc}")
        print("Grant Full Disk Access to this terminal/host, then re-run.")
        return 0
    except backup.BackupError as exc:
        print(f"Backup: FAILED — {exc}")
        return 0
    with backup.connect() as con:
        chats = reader.list_chats(con)
    print(f"Access: OK ({len(chats)} chats readable)")
    return 0


def _cmd_chats(args: argparse.Namespace) -> int:
    with backup.connect() as con:
        _print_chats(reader.list_chats(con), as_json=args.json)
    return 0


def _cmd_allow(args: argparse.Namespace) -> int:
    token = args.chat
    if "@" in token:
        # Already a JID: approve without opening the database. This keeps
        # `sudo wa allow <jid>` from running the reader as root (which would
        # leave the backup root-owned and break later non-sudo reads).
        jid, label = token, token
    else:
        with backup.connect() as con:
            chat = allowlist.resolve_chat(con, token)
        jid, label = chat.jid, f"{chat.name} ({chat.jid})"
    try:
        allowlist.add_to_allowlist(jid)
    except PermissionError:
        print(
            f"error: approving a chat is human-only (the allowlist is not writable). "
            f"Run: sudo wa allow {token!r}",
            file=sys.stderr,
        )
        return 1
    print(f"Approved {label}.")
    return 0


def _cmd_allowed(args: argparse.Namespace) -> int:
    jids = allowlist.load_allowlist()
    if not jids:
        print("No chats approved yet. Use: wa allow <name|jid>")
        return 0
    with backup.connect() as con:
        names_by_jid = {c.jid: c.name for c in reader.list_chats(con)}
    for jid in jids:
        print(f"{names_by_jid.get(jid, '?')}  {jid}")
    return 0


def _cmd_read(args: argparse.Namespace) -> int:
    since = parse_since(args.since) if args.since else None
    with backup.connect() as con:
        chat = allowlist.resolve_chat(con, args.chat)
        allowlist.require_allowed(chat)
        messages = reader.read_messages(con, chat.pk, since=since, limit=args.limit)
    _print_messages(messages, as_json=args.json)
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    since = parse_since(args.since) if args.since else None
    with backup.connect() as con:
        if args.chat:
            chat = allowlist.resolve_chat(con, args.chat)
            allowlist.require_allowed(chat)
            chat_pks = [chat.pk]
        else:
            # Gate cross-chat search to approved chats only.
            allowed = set(allowlist.load_allowlist())
            chat_pks = [c.pk for c in reader.list_chats(con) if c.jid in allowed]
        hits = reader.search_messages(
            con, args.query, chat_pks=chat_pks, since=since, limit=args.limit
        )
    _print_messages(hits, as_json=args.json)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wa", description="Read approved WhatsApp chats locally.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Check access and report readable chats.").set_defaults(
        func=_cmd_doctor
    )

    p_chats = sub.add_parser("chats", help="List chats (metadata only).")
    p_chats.add_argument("--json", action="store_true")
    p_chats.set_defaults(func=_cmd_chats)

    p_allow = sub.add_parser("allow", help="Approve a chat for read/search.")
    p_allow.add_argument("chat", help="Chat name (substring) or JID.")
    p_allow.set_defaults(func=_cmd_allow)

    sub.add_parser("allowed", help="List approved chats.").set_defaults(func=_cmd_allowed)

    p_read = sub.add_parser("read", help="Read a chat's recent messages.")
    p_read.add_argument("chat", help="Chat name (substring) or JID.")
    p_read.add_argument("--since", help="ISO date/datetime or relative (30m, 2h, 3d).")
    p_read.add_argument("--limit", type=int, default=50)
    p_read.add_argument("--json", action="store_true")
    p_read.set_defaults(func=_cmd_read)

    p_search = sub.add_parser(
        "search", help="Search message text and media captions in approved chats."
    )
    p_search.add_argument("query")
    p_search.add_argument("--chat", help="Restrict to one chat (name or JID).")
    p_search.add_argument("--since", help="ISO date/datetime or relative (30m, 2h, 3d).")
    p_search.add_argument("--limit", type=int, default=100)
    p_search.add_argument("--json", action="store_true")
    p_search.set_defaults(func=_cmd_search)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (backup.AccessError, backup.BackupError, allowlist.NotAllowed, LookupError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
