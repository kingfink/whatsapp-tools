"""Filesystem paths for whatsapp-tools.

All derived from the user's home directory. The source database lives in the
WhatsApp desktop app's shared Group Container; everything this tool writes
lives under its own Application Support directory.
"""

import os
import pwd
from pathlib import Path


def _home() -> Path:
    """The invoking user's home.

    Under ``sudo`` the process runs as root with ``$HOME`` reset, so
    ``Path.home()`` would point at root's home. When ``SUDO_UID`` is set we
    resolve the home of the user who ran ``sudo`` instead, so paths stay under
    the real user's Library.
    """
    sudo_uid = os.environ.get("SUDO_UID")
    if sudo_uid:
        try:
            return Path(pwd.getpwuid(int(sudo_uid)).pw_dir)
        except (KeyError, ValueError):
            pass
    return Path.home()


def app_support_dir() -> Path:
    return _home() / "Library" / "Application Support" / "whatsapp-tools"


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
        _home()
        / "Library"
        / "Group Containers"
        / "group.net.whatsapp.WhatsApp.shared"
        / "ChatStorage.sqlite"
    )
