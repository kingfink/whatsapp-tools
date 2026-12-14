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
