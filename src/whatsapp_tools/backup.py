"""Copy the live WhatsApp database to a local backup and read it read-only.

The live DB is never opened directly. The whole ``ChatStorage.sqlite*`` family
(including ``-wal`` and ``-shm``, where recent messages live until WhatsApp
checkpoints) is copied into a staging dir, integrity-checked, and promoted into
``backups/``. Reads open the promoted copy with ``mode=ro``.

Without Full Disk Access the copy raises ``PermissionError``; it is surfaced as
``AccessError`` with guidance rather than a traceback or a hang.
"""

import json
import secrets
import shutil
import sqlite3
from pathlib import Path

from . import storage


class BackupError(RuntimeError):
    """The source DB could not be copied or validated."""


class AccessError(BackupError):
    """The source DB could not be read — most likely Full Disk Access."""


# Tables and the columns the reader queries; a valid backup must have them all.
REQUIRED_TABLES: dict[str, set[str]] = {
    "ZWACHATSESSION": {"Z_PK", "ZCONTACTJID", "ZPARTNERNAME", "ZLASTMESSAGEDATE"},
    "ZWAMESSAGE": {
        "Z_PK",
        "ZCHATSESSION",
        "ZMESSAGEDATE",
        "ZISFROMME",
        "ZTEXT",
        "ZMESSAGETYPE",
        "ZSTANZAID",
        "ZMEDIAITEM",
        "ZGROUPMEMBER",
        "ZFROMJID",
        "ZPUSHNAME",
    },
    "ZWAMEDIAITEM": {"Z_PK", "ZMESSAGE", "ZMEDIALOCALPATH", "ZTITLE"},
    "ZWAGROUPMEMBER": {"Z_PK", "ZMEMBERJID", "ZCONTACTNAME", "ZFIRSTNAME", "ZCHATSESSION"},
    "ZWAPROFILEPUSHNAME": {"ZJID", "ZPUSHNAME"},
}

_ACCESS_HINT = (
    "Could not read the WhatsApp database. Grant Full Disk Access to the terminal "
    "or MCP host running this tool (System Settings > Privacy & Security > Full Disk Access)."
)


def _family_mtimes(db_path: Path) -> dict[str, int]:
    return {
        p.name: p.stat().st_mtime_ns
        for p in db_path.parent.glob(f"{db_path.name}*")
    }


def _source_unchanged(source: Path) -> bool:
    db_path = storage.backup_db_path()
    meta_path = storage.backup_metadata_path()
    if not db_path.exists() or not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text())
    except (OSError, json.JSONDecodeError):
        return False
    if meta.get("source_db_path") != str(source):
        return False
    try:
        current = _family_mtimes(source)
    except OSError:
        return False
    return bool(current) and meta.get("mtimes") == current


def _validate(db_path: Path) -> None:
    if not db_path.exists():
        raise BackupError("No database was copied from the source.")
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as con:
            integrity = con.execute("PRAGMA integrity_check;").fetchone()
            if not integrity or integrity[0] != "ok":
                raise BackupError("Copied database failed its integrity check.")
            for table, required_columns in REQUIRED_TABLES.items():
                columns = {row[1] for row in con.execute(f"PRAGMA table_info({table});")}
                if not required_columns.issubset(columns):
                    raise BackupError(f"Copied database is missing columns in {table}.")
    except sqlite3.Error as exc:
        raise BackupError(f"Copied database could not be validated: {exc}") from exc


def refresh_backup(source: Path | None = None, *, force: bool = False) -> bool:
    """Copy the source DB family into ``backups/`` if it changed.

    Returns True when a fresh copy was promoted, False when the existing backup
    was already current. Raises AccessError on a permission failure and
    BackupError on a missing/invalid source.
    """
    source = source or storage.source_db_path()
    backups = storage.backups_dir()
    backups.mkdir(parents=True, exist_ok=True)

    if not force and _source_unchanged(source):
        return False

    staging = backups / f".incoming-{secrets.token_hex(8)}"
    try:
        staging.mkdir(parents=True, exist_ok=False)
        try:
            family = sorted(source.parent.glob(f"{source.name}*"))
            for src_file in family:
                shutil.copy2(src_file, staging / src_file.name)
        except PermissionError as exc:
            raise AccessError(_ACCESS_HINT) from exc
        except OSError as exc:
            raise BackupError(f"Could not copy the source database: {exc}") from exc

        staged_db = staging / source.name
        _validate(staged_db)

        # Record the SOURCE family's mtimes: comparing source-to-source on the
        # next run is exact, whereas copy2 does not preserve st_mtime_ns exactly.
        source_mtimes = _family_mtimes(source)

        db_path = storage.backup_db_path()
        for existing in backups.glob(f"{db_path.name}*"):
            existing.unlink()
        for staged_file in staging.glob(f"{source.name}*"):
            shutil.move(str(staged_file), db_path.parent / staged_file.name)

        storage.backup_metadata_path().write_text(
            json.dumps(
                {"source_db_path": str(source), "mtimes": source_mtimes},
                indent=2,
            )
            + "\n"
        )
        return True
    finally:
        for leftover in backups.glob(".incoming-*"):
            shutil.rmtree(leftover, ignore_errors=True)


def ensure_backup_current(source: Path | None = None) -> None:
    refresh_backup(source)


def connect(source: Path | None = None) -> sqlite3.Connection:
    ensure_backup_current(source)
    con = sqlite3.connect(f"file:{storage.backup_db_path()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con
