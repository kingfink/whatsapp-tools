from whatsapp_tools import names


def test_to_unix_adds_cocoa_epoch():
    assert names.to_unix(0).timestamp() == 978307200
    assert names.to_unix(100).tzinfo is not None


def test_type_label_known_and_unknown():
    assert names.type_label(0) == "text"
    assert names.type_label(7) == "link"
    assert names.type_label(43) == "other(43)"


def test_resolve_sender_order_and_empty_as_absent():
    profiles = {"444@lid": "Dana"}

    def sender(jid, contact_name=None, from_me=False):
        return names.resolve_sender(
            from_me=from_me, jid=jid, contact_name=contact_name, pushname_map=profiles
        )

    assert sender("444@lid", from_me=True) == "Me"
    assert sender("444@lid", contact_name="Contact") == "Dana"
    assert sender("999@lid", contact_name="Contact") == "Contact"
    assert sender("999@lid", contact_name="") == "999"
    assert sender(None) == "Unknown"


def test_resolve_mentions_maps_lid_and_phone_ids_and_leaves_unknown():
    profiles = {"247137333989523@lid": "Sam", "15550001111@s.whatsapp.net": "Dana"}
    assert (
        names.resolve_mentions("hi @247137333989523, @15550001111 and @999", profiles)
        == "hi @Sam, @Dana and @999"
    )
