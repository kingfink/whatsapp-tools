from whatsapp_tools import names


def test_to_unix_adds_cocoa_epoch():
    assert names.to_unix(0).timestamp() == 978307200
    assert names.to_unix(100).tzinfo is not None


def test_type_label_known_and_unknown():
    assert names.type_label(0) == "text"
    assert names.type_label(7) == "link"
    assert names.type_label(43) == "other(43)"


def test_resolve_sender_prefers_push_name_and_treats_empty_as_absent():
    m = {"15550001111@s.whatsapp.net": "Dana"}
    assert (
        names.resolve_sender(
            from_me=True, push_name="x", from_jid=None, member_name=None, pushname_map=m
        )
        == "Me"
    )
    assert (
        names.resolve_sender(
            from_me=False,
            push_name="",
            from_jid="15550001111@s.whatsapp.net",
            member_name="",
            pushname_map=m,
        )
        == "Dana"
    )
    assert (
        names.resolve_sender(
            from_me=False,
            push_name="",
            from_jid="999@s.whatsapp.net",
            member_name="",
            pushname_map=m,
        )
        == "999"
    )


def test_resolve_mentions_maps_known_leaves_unknown():
    m = {"247137333989523@s.whatsapp.net": "Sam"}
    assert names.resolve_mentions("hi @247137333989523 and @999", m) == "hi @Sam and @999"
