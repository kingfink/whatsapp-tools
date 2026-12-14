# whatsapp-tools

A local, **read-only** CLI (`wa`) for reading approved WhatsApp chats from the
macOS desktop app's own SQLite database. There is no official WhatsApp API for a
personal number, so this reads the app's local store directly.

Everything runs on this Mac. Nothing is sent anywhere.

## How it works

The live database is never opened. The `ChatStorage.sqlite` family (including the
`-wal` and `-shm` files, where recent messages live until WhatsApp checkpoints) is
copied into `~/Library/Application Support/whatsapp-tools/backups/`, integrity-
checked, and read read-only. The copy refreshes automatically when the source
changes.

Reading chats requires **Full Disk Access** for the terminal (or host) running
`wa` — System Settings → Privacy & Security → Full Disk Access. Run `wa doctor`
to check.

`read` and `search` only touch chats you have explicitly approved with `wa allow`.

## Install

Requires macOS and Python ≥3.11. Using [`uv`](https://docs.astral.sh/uv/):

```bash
uv tool install --from /Users/tim/whatsapp-tools whatsapp-tools
```

Or run from a clone without installing:

```bash
uv run wa doctor
```

## Usage

```bash
wa doctor                       # check Full Disk Access and count readable chats
wa chats                        # list chats (metadata only; --json for JSON)
wa allow "Baby Gear"            # approve a chat by name (substring) or JID
wa allowed                      # list approved chats
wa read "Baby Gear" --limit 50  # recent messages (oldest -> newest)
wa read "Baby Gear" --since 3d  # only the last 3 days (also 30m, 2h, or 2026-12-01)
wa search "stokke"              # search text across approved chats
wa search "stokke" --chat "Baby Gear" --json
```

## Privacy

The backup and any output contain your private messages, contact names, and
media file names. Keep them local: do not commit database files or exports (the
repo's `.gitignore` already excludes `*.sqlite*`).

## Development

```bash
uv sync --extra dev
uv run --extra dev pytest -q
uv run --extra dev ruff check . && uv run --extra dev ruff format --check .
```

Tests run entirely against synthetic fixtures — never real chat data.
