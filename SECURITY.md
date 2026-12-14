# Security Policy

## Supported Versions

Security fixes are handled on the latest released version of `whatsapp-tools`.

## Reporting a Vulnerability

Please do not include private chat data, database files, screenshots with
message contents, phone numbers, or other sensitive information in public
issues.

If GitHub private vulnerability reporting is enabled for this repository, use
the repository's "Report a vulnerability" flow. Otherwise, open a public issue
with a minimal description that does not reveal exploit details or private data,
and the maintainer can coordinate next steps.

## Local Data Expectations

This project reads a local, read-only copy of the WhatsApp desktop app's
database on the Mac it runs on. It never writes to WhatsApp's data and sends
nothing off the machine. Reading requires Full Disk Access for the host process.

The approved-chats allowlist limits which chats `read`/`search` will touch. To
keep an agent from widening its own scope, make the allowlist root-owned so only
a human with `sudo` can change it (see the README). Note this is scoped to
mistakes: it does not contain an adversarial process that already has Full Disk
Access and a shell, which could read the database directly.
