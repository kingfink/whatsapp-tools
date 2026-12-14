# Contributing

Thanks for helping improve whatsapp-tools.

## Privacy

Do not commit real WhatsApp database files, message exports, screenshots
containing private chats, phone numbers, or machine-specific config. Tests must
use synthetic data only.

## Local Setup

```bash
uv sync --extra dev
```

Run the CLI from your checkout:

```bash
uv run wa doctor
```

Install the CLI from a checkout:

```bash
uv tool install --editable .
uv tool update-shell
```

Reading chats requires Full Disk Access for the terminal (or host) running the
command — see the README.

## Checks

Run these before opening a pull request:

```bash
git ls-files '*.py' -z | xargs -0 python3 -m py_compile
uv run --extra dev ruff check .
uv run --extra dev ruff format --check .
uv run --frozen --extra dev pytest -q
```

## Pull Requests

Keep changes focused, include tests for behavior changes (write the failing test
first), and update the README when install or usage instructions change. Keep
`uv.lock` in sync (`uv lock`) so frozen CI stays green.
