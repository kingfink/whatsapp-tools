from whatsapp_tools import render


def test_truncate_adds_ellipsis_and_leaves_short_text():
    assert render.truncate("hello world", 8) == "hello..."
    assert render.truncate("short", 10) == "short"


def test_render_table_aligns_columns_to_widest_cell():
    rows = [
        [render.Cell("a"), render.Cell("bb")],
        [render.Cell("ccc"), render.Cell("d")],
    ]
    out = render.render_table(["H1", "H2"], rows)
    assert out == ["H1   H2", "---  --", "a    bb", "ccc  d"]
