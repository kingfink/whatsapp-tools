# Project Notes

- whatsapp-tools is macOS-only and reads a local, **read-only** copy of the
  WhatsApp desktop database. Never open or write the live DB, and never send
  chat data off the machine.
- Do not commit real WhatsApp data: database files (`*.sqlite*` are gitignored),
  message exports, screenshots with private chats, phone numbers, or
  machine-specific config. Tests use synthetic fixtures only.
- Names: repo/package `whatsapp-tools`, Python package `whatsapp_tools`, command
  `wa`.
- Keep changes tight: prefer modifying existing code/tests over new scaffolding,
  and add tests only for meaningful behavior or regression risk. Write the
  failing test first.
- `docs/` is local-only and gitignored (design specs, plans). Never force-add or
  commit files under `docs/`.
- Use `uv`: set up with `uv sync --extra dev`. Checks are
  `git ls-files '*.py' -z | xargs -0 python3 -m py_compile`,
  `uv run --extra dev ruff check .`, `uv run --extra dev ruff format --check .`,
  and `uv run --frozen --extra dev pytest -q`. Keep `uv.lock` tracked for frozen
  CI.
- The approved-chats allowlist (`allowed_chats.json`) gates `read`/`search`. When
  it is root-owned, approving is human-only via `sudo wa allow <jid>`; approve by
  JID so the reader never runs as root against the backup.
