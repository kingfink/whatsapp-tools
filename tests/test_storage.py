from pathlib import Path

from whatsapp_tools import storage


def test_paths_are_under_app_support():
    base = storage.app_support_dir()
    assert base.name == "whatsapp-tools"
    assert storage.backups_dir() == base / "backups"
    assert storage.backup_db_path() == base / "backups" / "ChatStorage.sqlite"
    assert storage.backup_metadata_path() == base / "backups" / "metadata.json"
    assert storage.allowlist_path() == base / "allowed_chats.json"


def test_source_db_path_points_at_whatsapp_group_container():
    p = storage.source_db_path()
    assert p.name == "ChatStorage.sqlite"
    assert "group.net.whatsapp.WhatsApp.shared" in str(p)


def test_home_uses_sudo_uid_when_set(monkeypatch):
    monkeypatch.setenv("SUDO_UID", "4242")
    fake = type("Pw", (), {"pw_dir": "/tmp/invokinguser"})()
    monkeypatch.setattr(storage.pwd, "getpwuid", lambda uid: fake)
    assert str(storage.app_support_dir()).startswith("/tmp/invokinguser")
    assert str(storage.source_db_path()).startswith("/tmp/invokinguser")


def test_home_falls_back_without_sudo_uid(monkeypatch):
    monkeypatch.delenv("SUDO_UID", raising=False)
    assert storage.app_support_dir() == (
        Path.home() / "Library" / "Application Support" / "whatsapp-tools"
    )
