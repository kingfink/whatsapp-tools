# WhatsApp Reader CLI — Design

Date: 2026-12-14
Status: proposed

## Intent / why

A local-only, read-only CLI that lets the agent (Claude) read WhatsApp chats
the user has approved, pulling from the WhatsApp **desktop app's own SQLite
database**. There is no official WhatsApp API for a personal number, so reading
the local DB is the only path.

The driving use case: the user pings the agent to go look at a large group for
something specific ("is the Stokke high-chair infant insert available in group
X?"). The agent runs the CLI, reads recent/searched messages, and reports back.

Everything runs on this Mac. Nothing leaves the machine.

## Goals

- Read-only. Never open or write the live DB.
- Copy `ChatStorage.sqlite` **plus `-wal` and `-shm`** to a staging dir, then
  read the copy. Recent messages live in `-wal` until WhatsApp checkpoints, so
  the main file alone can be hours stale.
- Run the copy step in a **subprocess with a timeout** — without Full Disk
  Access the read hangs on a hidden permission prompt instead of failing.
- Commands to: list chats, read a chat's recent messages, and search text.
- Resolve human names (push names + group member names), decode message types,
  include media captions/filenames, and resolve `@id` mentions to names.
- An **approved-chats allowlist**: `read`/`search` only touch chats the user has
  explicitly approved. Listing chats (metadata only) is always allowed.

## Non-goals

- Sending/writing WhatsApp messages (impossible read-only, and out of scope).
- Scheduling / watching / notifications — deferred; the user pings manually for
  now, automation comes later.
- Extracting or opening media files; we report the media path/caption, no more.
- An MCP server. CLI only for v1 (the agent shells out to it). MCP can wrap it
  later if useful.

## Anti-goals (would make this a failure even if it "works")

- Touching the live DB directly, or any write to WhatsApp's data.
- Hanging indefinitely on a Full Disk Access prompt.
- Any chat content leaving the machine, or being read for a chat the user never
  approved.

## Approaches considered

- **A — Reader CLI, agent does the watching (chosen).** Stateless read commands;
  "keep an eye" is the user pinging the agent, who runs the CLI and judges.
  Simplest, matches the read-tool framing, defers all scheduling.
- **B — Reader + watch state** (per-chat cursors, `watch`/`check`). More tool,
  not needed while the agent re-reads on demand. Revisit when scheduling lands.
- **C — Standalone notifying daemon.** Heaviest, and takes the agent's judgment
  out of the loop. Rejected for this use case.

## How it gets built (agent's calls)

Mirrors the `~/2do-tools` house pattern:

- Python ≥3.11, `uv` + hatchling. Package `src/whatsapp_tools/`. CLI command
  `wa`.
- `storage.py`: paths under `~/Library/Application Support/whatsapp-tools/`
  (`backups/` for the staged DB copy, `allowed_chats.json` for the allowlist).
- Copy step: copy the `ChatStorage.sqlite*` family (`.sqlite`, `-wal`, `-shm`)
  into a `.incoming-<token>` staging dir with in-process `shutil.copy2`,
  integrity-check (`PRAGMA integrity_check`) + required-table check, then promote
  into `backups/` — the same `_copy_candidate_db_to_staging` /
  `_validate_backup_db` / `_promote_backup_db` flow as 2do-tools. Reads use
  `_connect()` (`file:...?mode=ro`, `uri=True`, `row_factory=Row`). No subprocess:
  2do-tools copies in-process from the same TCC-protected Group Containers class
  (`EKT6323JY3.com.guidedways`) and works.
- Full Disk Access handling (the "fail, don't hang" intent of the original
  spec): a CLI without FDA gets `PermissionError` on the copy, not a hang (the
  blocking TCC prompt is GUI-app behavior). Catch it and surface a clear "grant
  Full Disk Access to your terminal/MCP host" message. `wa doctor` checks access
  up front so the failure mode is obvious before any read command.
- Refresh only when the source changed: reuse 2do's mtime-skip
  (`_tracked_source_db_is_unchanged` + a metadata file recording the source
  path). A `--refresh` flag forces a re-copy. The WAL bumps mtime constantly, so
  this still re-copies whenever there's new activity, and skips cleanly when idle.
- CLI uses `argparse` (matching 2do-tools), with a `render.py` for text tables.
- Timestamps: `ZMESSAGEDATE + 978307200` → Unix.
- Message types: 0 text, 1 image, 2 video, 3 audio, 4 contact, 5 location,
  7 link, 8 document, 14 deleted, 15 sticker; skip 6 and 10 (group events).
- Names: `ZWAPROFILEPUSHNAME` (ZJID→ZPUSHNAME) preferred; fall back to
  `ZWAGROUPMEMBER` (`nullif(x,'')` on the empty-string fields). Mentions
  (`@247137...`) resolved through the same name map.
- Output: human-readable text by default; `--json` for structured output (like
  2do-tools).

### Commands (v1)

- `wa doctor` — check Full Disk Access, DB present, copy + integrity-check work.
- `wa chats [--json]` — list chats (name, jid, group?, last-message time).
  Metadata only; always allowed so the user can see what to approve.
- `wa allow <name|jid>` / `wa allowed` — manage/list the approved-chats allowlist.
- `wa read <chat> [--since <when>] [--limit N] [--json]` — messages with sender,
  time, type, text/caption. Requires the chat to be approved.
- `wa search <query> [--chat <name|jid>] [--since <when>] [--json]` — text search
  over approved chats (or one approved chat). Requires approval.

Chat is addressable by partner name (substring match) or JID; ambiguous names
error with the candidates.

## Left to the builder

- `--since` input format (ISO date, relative like `2h`/`3d`, or both).
- Exact SQL and row→model shapes; pydantic models for JSON output.
- Tests against a small synthetic SQLite fixture (never real chat data).
