# WhatsApp Reader CLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local, read-only macOS CLI (`wa`) that reads approved WhatsApp chats from the desktop app's SQLite database so the agent can list chats, read a chat's recent messages, and search text.

**Architecture:** Copy the `ChatStorage.sqlite*` family (incl. `-wal`/`-shm`) into a staging dir under Application Support, integrity-check, promote into `backups/`, and read the copy read-only — the 2do-tools copy/validate/promote/refresh flow. Pure query functions turn rows into pydantic models; name/mention/type/timestamp decoding lives in a side-effect-free module; an allowlist gates `read`/`search`. `argparse` CLI with text and `--json` output.

**Tech Stack:** Python ≥3.11, `uv` + hatchling, `pydantic`, stdlib `sqlite3`/`argparse`, `pytest`. No runtime deps beyond pydantic.

**Spec:** `docs/superpowers/specs/2026-12-14-whatsapp-reader-cli-design.md`

## Global Constraints

- macOS-only; Python ≥3.11; `uv` + hatchling build; package `src/whatsapp_tools/`; CLI command `wa`.
- Read-only always: open with `file:...?mode=ro`, `uri=True`, `row_factory=sqlite3.Row`. Never open or write the live DB; never write any WhatsApp data.
- No network access anywhere. Nothing leaves the machine.
- Source DB: `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite`.
- Cocoa→Unix epoch offset: `+978307200` seconds; timestamps are timezone-aware UTC.
- Group detection: `ZCONTACTJID` / jid ends with `@g.us` (individuals end `@s.whatsapp.net`). `ZSESSIONTYPE` is not a reliable group flag — do not use it.
- Message type labels: `0 text, 1 image, 2 video, 3 audio, 4 contact, 5 location, 7 link, 8 document, 14 deleted, 15 sticker`. Skip types `6` and `10` (group events). Any other type → `other(<n>)`.
- `read`/`search` require the chat to be on the allowlist; `chats`/`allow`/`allowed`/`doctor` do not.
- ruff: line-length 100, double quotes, lint `E,F,I,UP,B`.
- Tests use synthetic SQLite fixtures only — never real chat data, never committed DB files.

## Review Focus

- **Missing Full Disk Access** → the copy raises `PermissionError`; must surface as a clear `AccessError` ("grant Full Disk Access"), never a traceback or hang. (Task 2)
- **Empty-string vs NULL names** (`ZCONTACTNAME`/`ZFIRSTNAME`/`ZPUSHNAME` are often `''`, not NULL) → sender resolution must treat `''` as absent and fall through. (Task 3)
- **Mentions with no match** (`@<digits>` whose jid isn't in the push-name map) → left intact, not blanked or dropped. (Task 3)
- **Unknown / skipped message types** (12, 23, 43, … present in real data) → labeled `other(n)` without crashing; 6 and 10 omitted from results. (Task 3 label, Task 4 skip)
- **Reading a non-approved chat** → refused with a clear message, no rows returned. (Task 5)

---

### Task 1: Project scaffold + storage paths

**Files:**
- Create: `pyproject.toml`, `src/whatsapp_tools/__init__.py`, `src/whatsapp_tools/storage.py`
- Test: `tests/test_storage.py`

**Interfaces:**
- Produces: `app_support_dir() -> Path`, `backups_dir() -> Path`, `backup_db_path() -> Path`, `backup_metadata_path() -> Path`, `allowlist_path() -> Path`, `source_db_path() -> Path` (all in `whatsapp_tools.storage`).

- [ ] **Step 1: Write the failing test** in `tests/test_storage.py`

```python
from whatsapp_tools import storage


def test_paths_are_under_app_support():
    base = storage.app_support_dir()
    assert base.name == "whatsapp-tools"
    assert storage.backups_dir() == base / "backups"
    assert storage.backup_db_path() == base / "backups" / "ChatStorage.sqlite"
    assert storage.backup_metadata_path() == base / "backups" / "metadata.json"
    assert storage.allowlist_path() == base / "allowed_chats.json"


def test_source_db_path_points_at_whatsapp_group_container():
    p = storage.source_db_path()
    assert p.name == "ChatStorage.sqlite"
    assert "group.net.whatsapp.WhatsApp.shared" in str(p)
```

- [ ] **Step 2: Run test to verify it fails** — `uv run pytest tests/test_storage.py -v` → FAIL (module not found).
- [ ] **Step 3: Write `pyproject.toml`** (project `whatsapp-tools`, `requires-python>=3.11`, dep `pydantic`, dev deps `pytest`/`ruff`, script `wa = "whatsapp_tools.cli:main"`, hatch wheel packages `src/whatsapp_tools`, ruff config per Global Constraints), `src/whatsapp_tools/__init__.py` (empty), and the six path functions in `storage.py` using `pathlib.Path.home()`.
- [ ] **Step 4: Run tests to verify they pass** — `uv run pytest tests/test_storage.py -v` → PASS.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: scaffold package and storage paths"`

---

### Task 2: Backup copy / validate / promote / refresh + read-only connect

**Files:**
- Create: `src/whatsapp_tools/backup.py`
- Test: `tests/test_backup.py`, `tests/conftest.py` (synthetic-DB helper)

**Interfaces:**
- Consumes: `whatsapp_tools.storage` paths.
- Produces: `class BackupError(RuntimeError)`; `class AccessError(BackupError)`; `REQUIRED_TABLES: dict[str, set[str]]`; `refresh_backup(source: Path | None = None, *, force: bool = False) -> bool` (True = copied, False = skipped unchanged; raises `AccessError` on `PermissionError`, `BackupError` on missing source / failed integrity or table check); `ensure_backup_current(source: Path | None = None) -> None`; `connect(source: Path | None = None) -> sqlite3.Connection`.
- `conftest.py` produces `make_chatstorage(path: Path, *, rows: ...) -> None` building a minimal real-shaped `ChatStorage.sqlite` (tables `ZWACHATSESSION, ZWAMESSAGE, ZWAMEDIAITEM, ZWAGROUPMEMBER, ZWAPROFILEPUSHNAME` with the columns this plan queries) in WAL mode, used by Tasks 2/4/5/6.

Notes for the implementer: `refresh_backup` defaults `source` to `storage.source_db_path()` and the backup dir to `storage.backups_dir()`; tests pass a tmp source and monkeypatch `storage.backups_dir`/`storage.backup_db_path`/`storage.backup_metadata_path` to a tmp dir. Copy the whole family with `for f in source.parent.glob(source.name + "*")` into a `.incoming-<token>` dir, validate, then move into place and write `metadata.json` recording the source path + per-file mtimes. `REQUIRED_TABLES` lists each queried table with its queried columns.

- [ ] **Step 1: Write the failing tests** in `tests/test_backup.py`

```python
def test_refresh_copies_whole_family_including_wal(tmp_path, monkeypatch):
    # make_chatstorage writes .sqlite (+ -wal/-shm in WAL mode) at src
    # monkeypatch storage backup dirs -> tmp_path/"backups"
    copied = backup.refresh_backup(source=src, force=True)
    assert copied is True
    names = {p.name for p in (tmp_path / "backups").glob("ChatStorage.sqlite*")}
    assert "ChatStorage.sqlite" in names
    assert "ChatStorage.sqlite-wal" in names  # freshness depends on this


def test_refresh_skips_when_source_unchanged(tmp_path, monkeypatch):
    backup.refresh_backup(source=src, force=True)
    assert backup.refresh_backup(source=src) is False


def test_connect_is_readonly(tmp_path, monkeypatch):
    backup.refresh_backup(source=src, force=True)
    con = backup.connect(source=src)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("create table t(x)")


def test_missing_required_table_raises_backup_error(tmp_path, monkeypatch):
    # src is a sqlite file lacking ZWAMESSAGE
    with pytest.raises(backup.BackupError):
        backup.refresh_backup(source=bad_src, force=True)


def test_permission_error_becomes_access_error(tmp_path, monkeypatch):
    # monkeypatch shutil.copy2 to raise PermissionError
    with pytest.raises(backup.AccessError):
        backup.refresh_backup(source=src, force=True)
```

- [ ] **Step 2: Run tests to verify they fail** — `uv run pytest tests/test_backup.py -v` → FAIL.
- [ ] **Step 3: Implement `conftest.make_chatstorage` and `backup.py`** per the Interfaces notes. Validation runs `PRAGMA integrity_check` plus the `REQUIRED_TABLES` table/column check (via `PRAGMA table_info`). `refresh_backup` catches `PermissionError` → `AccessError`, any other `OSError`/`sqlite3.Error` on copy/validate → `BackupError`. Skip logic compares recorded source mtimes to current; `force=True` bypasses it.
- [ ] **Step 4: Run tests to verify they pass** — `uv run pytest tests/test_backup.py -v` → PASS.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: read-only DB backup copy/validate/refresh"`

---

### Task 3: Decoding — timestamps, type labels, sender & mention resolution

**Files:**
- Create: `src/whatsapp_tools/names.py`
- Test: `tests/test_names.py`

**Interfaces:**
- Produces: `COCOA_EPOCH = 978307200`; `to_unix(cocoa_seconds: float) -> datetime` (UTC-aware); `TYPE_LABELS: dict[int, str]`; `SKIP_TYPES: set[int] = {6, 10}`; `type_label(message_type: int) -> str`; `resolve_sender(*, from_me: bool, push_name: str | None, from_jid: str | None, member_name: str | None, pushname_map: dict[str, str]) -> str`; `resolve_mentions(text: str, pushname_map: dict[str, str]) -> str`.

Resolution order for `resolve_sender`: `"Me"` if `from_me`; else first non-empty of `push_name`, `pushname_map.get(from_jid)`, `member_name`, the local part of `from_jid`; else `"Unknown"`. Treat `""` as absent throughout. `resolve_mentions` replaces each `@<digits>` with `@<name>` when `f"{digits}@s.whatsapp.net"` is in `pushname_map`, otherwise leaves the token unchanged.

- [ ] **Step 1: Write the failing tests** in `tests/test_names.py`

```python
def test_to_unix_adds_cocoa_epoch():
    assert names.to_unix(0).timestamp() == 978307200
    assert names.to_unix(100).tzinfo is not None


def test_type_label_known_and_unknown():
    assert names.type_label(0) == "text"
    assert names.type_label(7) == "link"
    assert names.type_label(43) == "other(43)"


def test_resolve_sender_prefers_push_name_and_treats_empty_as_absent():
    m = {"15550001111@s.whatsapp.net": "Dana"}
    assert (
        names.resolve_sender(
            from_me=True, push_name="x", from_jid=None, member_name=None, pushname_map=m
        )
        == "Me"
    )
    assert (
        names.resolve_sender(
            from_me=False,
            push_name="",
            from_jid="15550001111@s.whatsapp.net",
            member_name="",
            pushname_map=m,
        )
        == "Dana"
    )
    assert (
        names.resolve_sender(
            from_me=False,
            push_name="",
            from_jid="999@s.whatsapp.net",
            member_name="",
            pushname_map=m,
        )
        == "999"
    )


def test_resolve_mentions_maps_known_leaves_unknown():
    m = {"247137333989523@s.whatsapp.net": "Sam"}
    assert names.resolve_mentions("hi @247137333989523 and @999", m) == "hi @Sam and @999"
```

- [ ] **Step 2: Run tests to verify they fail** — `uv run pytest tests/test_names.py -v` → FAIL.
- [ ] **Step 3: Implement `names.py`.** `to_unix` uses `datetime.fromtimestamp(cocoa_seconds + COCOA_EPOCH, tz=UTC)`. `resolve_mentions` uses `re.sub(r"@(\d+)", repl, text)`.
- [ ] **Step 4: Run tests to verify they pass** — `uv run pytest tests/test_names.py -v` → PASS.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: timestamp, type, sender and mention decoding"`

---

### Task 4: Models + reader queries (list_chats, read_messages, search_messages)

**Files:**
- Create: `src/whatsapp_tools/models.py`, `src/whatsapp_tools/reader.py`
- Test: `tests/test_reader.py`

**Interfaces:**
- Consumes: `backup.connect`, `names.*`, `conftest.make_chatstorage`.
- Produces models `Chat(pk:int, jid:str, name:str, is_group:bool, last_message_at:datetime|None)` and `Message(pk:int, chat_pk:int, sent_at:datetime, from_me:bool, sender:str, type:str, text:str|None, media_path:str|None, media_title:str|None, stanza_id:str|None)`; functions `list_chats(con) -> list[Chat]`; `read_messages(con, chat_pk:int, *, since:datetime|None=None, limit:int=50) -> list[Message]` (most-recent `limit`, returned oldest→newest); `search_messages(con, query:str, *, chat_pk:int|None=None, since:datetime|None=None, limit:int=100) -> list[Message]` (newest→oldest).

Query notes: `list_chats` selects `Z_PK, ZCONTACTJID, ZPARTNERNAME, ZLASTMESSAGEDATE` from `ZWACHATSESSION` where `ZCONTACTJID` is not null/`''`, ordered by `ZLASTMESSAGEDATE desc`; `is_group = jid.endswith("@g.us")`; `name = nullif(ZPARTNERNAME,'')` else the jid local part. Message queries join `ZWAMEDIAITEM` (on `ZWAMEDIAITEM.ZMESSAGE = ZWAMESSAGE.Z_PK`) for `ZMEDIALOCALPATH`/`ZTITLE` and `ZWAGROUPMEMBER` (on `ZWAMESSAGE.ZGROUPMEMBER = ZWAGROUPMEMBER.Z_PK`) for the member name; exclude `ZMESSAGETYPE in (6,10)`; `sender` via `names.resolve_sender`, `text` via `names.resolve_mentions`, built from a `pushname_map` read once from `ZWAPROFILEPUSHNAME` (`nullif` empties).

- [ ] **Step 1: Write the failing tests** in `tests/test_reader.py` (build a fixture DB with one `@g.us` group + one `@s.whatsapp.net` chat, a push-name row, a group member, messages of types 0/1/6/10, one with a media item, one with a mention)

```python
def test_list_chats_detects_groups_and_orders_by_recency():
    chats = reader.list_chats(con)
    g = [c for c in chats if c.is_group]
    assert g and g[0].jid.endswith("@g.us")
    assert chats == sorted(chats, key=lambda c: c.last_message_at or MIN, reverse=True)


def test_read_messages_skips_group_events_and_resolves_sender_and_media():
    msgs = reader.read_messages(con, group_pk, limit=10)
    assert all(m.type not in ("other(6)", "other(10)") for m in msgs)
    assert msgs == sorted(msgs, key=lambda m: m.sent_at)  # oldest->newest
    img = [m for m in msgs if m.type == "image"][0]
    assert img.media_title == "stokke insert.jpg"
    assert img.sender == "Dana"


def test_read_messages_since_and_limit():
    recent = reader.read_messages(con, group_pk, since=CUTOFF, limit=1)
    assert len(recent) == 1 and recent[0].sent_at >= CUTOFF


def test_search_matches_text_case_insensitively_across_or_within_chat():
    hits = reader.search_messages(con, "STOKKE")
    assert hits and all("stokke" in (h.text or "").lower() for h in hits)
    assert reader.search_messages(con, "stokke", chat_pk=indiv_pk) == []
```

- [ ] **Step 2: Run tests to verify they fail** — `uv run pytest tests/test_reader.py -v` → FAIL.
- [ ] **Step 3: Implement `models.py` then `reader.py`** per Interfaces. Read `pushname_map` once per call; convert `ZMESSAGEDATE` with `names.to_unix`; apply `since` as a `sent_at >= since` filter after conversion or an equivalent SQL bound.
- [ ] **Step 4: Run tests to verify they pass** — `uv run pytest tests/test_reader.py -v` → PASS.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: chat/message models and reader queries"`

---

### Task 5: Allowlist + chat resolution and gating

**Files:**
- Create: `src/whatsapp_tools/allowlist.py`
- Test: `tests/test_allowlist.py`

**Interfaces:**
- Consumes: `storage.allowlist_path`, `reader.list_chats`, `models.Chat`.
- Produces: `load_allowlist() -> list[str]` (jids; `[]` when the file is absent); `add_to_allowlist(jid: str) -> None` (idempotent, creates the file); `resolve_chat(con, token: str) -> Chat` (exact jid match, else case-insensitive substring over `Chat.name`; raises `LookupError` when none match and `AmbiguousChat` (subclass of `LookupError`, carrying the candidate names) when more than one does); `require_allowed(chat: Chat) -> None` (raises `NotAllowed(PermissionError)` naming the chat when `chat.jid` not in the allowlist).

- [ ] **Step 1: Write the failing tests** in `tests/test_allowlist.py`

```python
def test_add_and_load_allowlist_roundtrip(tmp_path, monkeypatch):
    allowlist.add_to_allowlist("123@g.us")
    allowlist.add_to_allowlist("123@g.us")
    assert allowlist.load_allowlist() == ["123@g.us"]


def test_resolve_chat_by_name_substring_and_jid():
    assert allowlist.resolve_chat(con, "Baby Gear").jid.endswith("@g.us")
    assert allowlist.resolve_chat(con, "123@g.us").jid == "123@g.us"


def test_resolve_chat_ambiguous_raises_with_candidates():
    with pytest.raises(allowlist.AmbiguousChat):
        allowlist.resolve_chat(con, "chat")  # matches two


def test_require_allowed_blocks_unapproved():
    with pytest.raises(allowlist.NotAllowed):
        allowlist.require_allowed(unapproved_chat)
```

- [ ] **Step 2: Run tests to verify they fail** — `uv run pytest tests/test_allowlist.py -v` → FAIL.
- [ ] **Step 3: Implement `allowlist.py`** (JSON list on disk; exception classes as specified).
- [ ] **Step 4: Run tests to verify they pass** — `uv run pytest tests/test_allowlist.py -v` → PASS.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: approved-chats allowlist and chat resolution"`

---

### Task 6: Render + CLI (`wa doctor|chats|allow|allowed|read|search`)

**Files:**
- Create: `src/whatsapp_tools/render.py` (ported from 2do-tools `render.py`), `src/whatsapp_tools/cli.py`
- Test: `tests/test_render.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `render.render_table(headers, rows, *, hyperlinks=False) -> list[str]` (+ `Cell`, `truncate`, `terminal_width`); `cli.main(argv: list[str] | None = None) -> int`; `cli.parse_since(value: str) -> datetime` (ISO date/datetime, or relative `\d+[mhd]`, UTC).
- Subcommands: `doctor`; `chats [--json]`; `allow <token>`; `allowed`; `read <token> [--since S] [--limit N] [--json]`; `search <query> [--chat token] [--since S] [--limit N] [--json]`. `read`/`search` call `allowlist.resolve_chat` then `require_allowed`; `NotAllowed`/`LookupError`/`AccessError`/`BackupError` print a one-line message to stderr and return a non-zero exit code. `doctor` attempts `refresh_backup`, reports access (FDA) status, the backups path, and the chat count.

- [ ] **Step 1: Write the failing tests**. `tests/test_render.py` mirrors the 2do render tests (alignment, truncation). `tests/test_cli.py` drives `cli.main([...])` with `storage` paths + source monkeypatched to a fixture DB, capturing stdout:

```python
def test_chats_lists_without_allowlist(capsys):
    assert cli.main(["chats", "--json"]) == 0
    assert "@g.us" in capsys.readouterr().out


def test_read_requires_allowlist_then_works(capsys):
    assert cli.main(["read", "Baby Gear"]) != 0  # not approved yet
    assert cli.main(["allow", "Baby Gear"]) == 0
    assert cli.main(["read", "Baby Gear", "--limit", "5"]) == 0


def test_search_json_shape(capsys):
    cli.main(["allow", "Baby Gear"])
    assert cli.main(["search", "stokke", "--json"]) == 0
    assert isinstance(json.loads(capsys.readouterr().out), list)


def test_parse_since_relative_and_iso():
    assert cli.parse_since("3d").tzinfo is not None
    assert cli.parse_since("2026-12-01").year == 2026


def test_doctor_reports_access_and_counts(capsys):
    assert cli.main(["doctor"]) == 0
    assert "Full Disk Access" in capsys.readouterr().out or "OK" in capsys.readouterr().out
```

- [ ] **Step 2: Run tests to verify they fail** — `uv run pytest tests/test_render.py tests/test_cli.py -v` → FAIL.
- [ ] **Step 3: Port `render.py` and implement `cli.py`.** JSON output uses `model_dump(mode="json")`; text output uses `render_table`. Exceptions map to stderr + exit code as specified.
- [ ] **Step 4: Run the full suite + lint** — `uv run pytest -q` → PASS; `uv run ruff check . && uv run ruff format --check .` → clean.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: render helpers and wa CLI"`

---

## Notes left to the builder

- `parse_since` accepts both ISO (`2026-12-01`, full ISO datetime) and relative (`30m`, `2h`, `3d`); relative is measured back from now (UTC).
- Exact text-table columns per command (chat: name / jid / group? / last; message: time / sender / type / text) and the width budget are presentation policy for `cli.py`.
- Whether `search` without `--chat` spans only allowlisted chats or all chats: default to only allowlisted (consistent with the gate); gate each result's `chat_pk` through the allowlist.
