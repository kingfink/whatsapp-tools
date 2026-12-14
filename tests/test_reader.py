from datetime import datetime

from conftest import GROUP_PK, INDIV_PK

from whatsapp_tools import names, reader

MIN = datetime.min.replace(tzinfo=names.UTC)


def test_list_chats_detects_groups_and_orders_by_recency(con):
    chats = reader.list_chats(con)
    groups = [c for c in chats if c.is_group]
    assert groups and groups[0].jid.endswith("@g.us")
    assert chats == sorted(chats, key=lambda c: c.last_message_at or MIN, reverse=True)


def test_list_chats_labels_kind_from_session_type(con):
    kinds = {c.name: c.kind for c in reader.list_chats(con)}
    assert kinds["Baby Gear"] == "group"
    assert kinds["Baby Chat"] == "dm"
    assert kinds["Community Hub"] == "community"


def test_read_messages_skips_group_events_and_resolves_sender_and_media(con):
    msgs = reader.read_messages(con, GROUP_PK, limit=10)
    assert all(m.type not in ("other(6)", "other(10)") for m in msgs)
    assert msgs == sorted(msgs, key=lambda m: m.sent_at)  # oldest -> newest
    img = [m for m in msgs if m.type == "image"][0]
    assert img.media_title == "stokke insert.jpg"
    assert img.sender == "Dana"


def test_senders_come_from_profile_names_not_encoded_columns(con):
    # Group messages carry the group's jid; the sender is the group member.
    group = {m.pk: m for m in reader.read_messages(con, GROUP_PK)}
    assert group[1].sender == "Dana"
    assert group[5].sender == "555"  # no profile name: the member's own id
    assert group[5].text == "ping @Sam about it"

    direct = {m.pk: m.sender for m in reader.read_messages(con, INDIV_PK)}
    assert direct == {6: "Me", 7: "Baby Chat"}


def test_read_messages_since_and_limit(con):
    cutoff = names.to_unix(250)
    recent = reader.read_messages(con, GROUP_PK, since=cutoff, limit=1)
    assert len(recent) == 1
    assert recent[0].sent_at >= cutoff


def test_search_matches_text_and_captions_case_insensitively(con):
    hits = reader.search_messages(con, "STOKKE")
    assert [h.pk for h in hits] == [2, 1]  # photo caption, then text; newest first


def test_search_restricts_to_given_chats(con):
    assert reader.search_messages(con, "stokke", chat_pks=[INDIV_PK]) == []
    assert reader.search_messages(con, "stokke", chat_pks=[]) == []
    assert len(reader.search_messages(con, "stokke", chat_pks=[GROUP_PK, INDIV_PK])) == 2
