import sqlite3

import pytest

from whatsapp_tools import backup


def test_refresh_copies_whole_family_including_wal(redirect_storage, source_db):
    src_path, _ = source_db
    assert backup.refresh_backup(source=src_path, force=True) is True
    names = {p.name for p in (redirect_storage / "backups").glob("ChatStorage.sqlite*")}
    assert "ChatStorage.sqlite" in names
    assert "ChatStorage.sqlite-wal" in names  # freshness depends on this


def test_refresh_skips_when_source_unchanged(redirect_storage, source_db):
    src_path, _ = source_db
    assert backup.refresh_backup(source=src_path, force=True) is True
    assert backup.refresh_backup(source=src_path) is False


def test_connect_is_readonly(redirect_storage, source_db):
    src_path, _ = source_db
    backup.refresh_backup(source=src_path, force=True)
    con = backup.connect(source=src_path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("create table t(x)")
    finally:
        con.close()


def test_missing_required_table_raises_backup_error(redirect_storage, tmp_path):
    bad = tmp_path / "ChatStorage.sqlite"
    con = sqlite3.connect(str(bad))
    con.execute("create table ZWACHATSESSION (Z_PK integer)")  # missing ZWAMESSAGE etc.
    con.commit()
    con.close()
    with pytest.raises(backup.BackupError):
        backup.refresh_backup(source=bad, force=True)


def test_permission_error_becomes_access_error(redirect_storage, source_db, monkeypatch):
    src_path, _ = source_db

    def boom(*args, **kwargs):
        raise PermissionError("no Full Disk Access")

    monkeypatch.setattr(backup.shutil, "copy2", boom)
    with pytest.raises(backup.AccessError):
        backup.refresh_backup(source=src_path, force=True)
