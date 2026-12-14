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

## Locking the allowlist (recommended)

The allowlist (`~/Library/Application Support/whatsapp-tools/allowed_chats.json`)
decides which chats `read`/`search` may touch. To keep an agent (or an injected
instruction) from approving chats on its own, make the file **root-owned** so only
you — via `sudo` — can change it. One-time setup:

```bash
sudo mkdir -p ~/Library/Application\ Support/whatsapp-tools
sudo touch ~/Library/Application\ Support/whatsapp-tools/allowed_chats.json
sudo chown root ~/Library/Application\ Support/whatsapp-tools/allowed_chats.json
sudo chmod 644 ~/Library/Application\ Support/whatsapp-tools/allowed_chats.json
```

After this, approving a chat is a deliberate human action. Find the chat's JID
with `wa chats`, then approve **by JID** under sudo:

```bash
wa chats                              # copy the JID of the chat you want
sudo wa allow 120363…@g.us            # prompts for your password
```

Approve by JID (not name) under sudo: a JID is added without opening the
database, so nothing runs as root against your message store. Approving by name
would make the reader run as root and leave the local backup root-owned, which
breaks later non-sudo reads. To approve several at once, loop — sudo caches your
password for a few minutes:

```bash
for jid in 120363…@g.us 120363…@g.us; do sudo wa allow "$jid"; done
```

A plain `wa allow` (or a direct edit of the file) then fails with a permission
error — the file is readable by everyone but writable only by root. This scopes
the protection to *mistakes*: a well-behaved agent reads through `wa` and cannot
widen its own scope. It does not stop an agent that has Full Disk Access and a
shell from reading the database directly; containing that needs a privileged
broker, which this tool does not provide. Run `wa doctor` to see whether the
allowlist is currently locked.

## Install

Requires macOS and Python ≥3.11. Using [`uv`](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/kingfink/whatsapp-tools
uv tool update-shell
```

Or run from a clone without installing:

```bash
git clone https://github.com/kingfink/whatsapp-tools
cd whatsapp-tools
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
wa search "stokke"              # search text + captions, approved chats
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
