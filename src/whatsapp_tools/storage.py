"""Filesystem paths for whatsapp-tools.

All derived from the user's home directory. The source database lives in the
WhatsApp desktop app's shared Group Container; everything this tool writes
lives under its own Application Support directory.
"""

from pathlib import Path


def app_support_dir() -> Path:
    return Path.home() / "Library" / "Application Support" / "whatsapp-tools"


def backups_dir() -> Path:
    return app_support_dir() / "backups"


def backup_db_path() -> Path:
    return backups_dir() / "ChatStorage.sqlite"


def backup_metadata_path() -> Path:
    return backups_dir() / "metadata.json"


def allowlist_path() -> Path:
    return app_support_dir() / "allowed_chats.json"


def source_db_path() -> Path:
    return (
        Path.home()
        / "Library"
        / "Group Containers"
        / "group.net.whatsapp.WhatsApp.shared"
        / "ChatStorage.sqlite"
    )
