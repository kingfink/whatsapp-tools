import json

import pytest

from whatsapp_tools import cli, storage


@pytest.fixture
def cli_env(redirect_storage, source_db, monkeypatch):
    src_path, _ = source_db
    monkeypatch.setattr(storage, "source_db_path", lambda: src_path)
    return src_path


def test_chats_lists_without_allowlist(cli_env, capsys):
    assert cli.main(["chats", "--json"]) == 0
    assert "@g.us" in capsys.readouterr().out


def test_read_requires_allowlist_then_works(cli_env, capsys):
    assert cli.main(["read", "Baby Gear"]) != 0  # not approved yet
    capsys.readouterr()
    assert cli.main(["allow", "Baby Gear"]) == 0
    capsys.readouterr()
    assert cli.main(["read", "Baby Gear", "--limit", "5"]) == 0


def test_search_json_shape(cli_env, capsys):
    cli.main(["allow", "Baby Gear"])
    capsys.readouterr()
    assert cli.main(["search", "stokke", "--json"]) == 0
    assert isinstance(json.loads(capsys.readouterr().out), list)


def test_parse_since_relative_and_iso():
    assert cli.parse_since("3d").tzinfo is not None
    assert cli.parse_since("2026-12-01").year == 2026


def test_doctor_reports_access_and_counts(cli_env, capsys):
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "Full Disk Access" in out or "OK" in out
