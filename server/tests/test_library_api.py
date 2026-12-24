import time

from bibliograph.plugin_api import note_from_text, note_text


def test_text_of_notes() -> None:
    note = '<div data-schema-version="9"><h1>Title</h1>\n<p>One<br>two\n <em>three</em> &amp; &lt;b&gt;</p></div>'
    assert note_text(note) == "Title\nOne\ntwo three & <b>"
    assert note_text("<p>Text</p><script>alert(1)</script><style>p {}</style>") == "Text"
    assert note_text("1 < 2 & 3") == "1 < 2 & 3"


def test_notes_from_text() -> None:
    text = "First & <b>second</b>\n&lt; third"
    assert note_from_text(f"{text}\n\n") == "<p>First &amp; &lt;b&gt;second&lt;/b&gt;</p><p>&amp;lt; third</p>"
    assert note_text(note_from_text(text)) == text


def test_strange_notes_take_no_long_time() -> None:
    start = time.monotonic()
    for text in ("<p " * 50_000, "<!--" * 50_000, "<" * 200_000, "<script>" * 20_000, "&" * 200_000):
        note_text(text)
    assert time.monotonic() - start < 5
