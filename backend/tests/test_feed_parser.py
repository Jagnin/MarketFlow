import pytest

from app.feeds.parser import Entry, parse
from app.feeds.transport import MAX_BYTES, FeedError

URL = "https://updates.example.org/blog/feed.xml"


def rss(items):
    return f'<rss version="2.0"><channel>{items}</channel></rss>'.encode()


def test_rss_cdata_html_relative_links_tracking_and_date():
    body = rss("""
    <item>
        <guid isPermaLink="false">app-2026-2</guid>
        <title>笔记&#x200b;应用 &amp; 课程</title>
        <pubDate>Mon, 31 Aug 2026 19:00:00 GMT</pubDate>
        <link>../news?id=12&amp;utm_source=feed&amp;fbclid=demo#abc</link>
        <description><![CDATA[<p>新版<b>离线功能</b> 上线 &amp; 说明</p>
            <script>secret</script><style>secret</style><img src="/hidden"/>]]></description>
    </item>""")
    assert parse(body, URL) == [
        Entry(
            "笔记应用 & 课程",
            "新版 离线功能 上线 & 说明",
            "https://updates.example.org/news?id=12",
            "app-2026-2",
            "2026-09-01",
        )
    ]


def test_atom_nested_xhtml_prefers_published_and_alternate_link():
    xml = """
    <feed xmlns="http://www.w3.org/2005/Atom">
        <entry>
            <title>Title</title>
            <id>tag:updates.example.org,2026:4</id>
            <updated>2026-10-01T00:00:00Z</updated>
            <published>2026-08-31T17:00:00-03:00</published>
            <link rel="self" href="feed.xml"/>
            <link rel="enclosure" href="picture.jpg"/>
            <link rel="alternate" href="update/2"/>
            <content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml">
                Deep <em>text</em><script>secret</script> only.
            </div></content>
        </entry>
        <entry><title>Two</title><summary>Intro</summary><content>Long article</content></entry>
    </feed>"""
    first, second = parse(xml.encode(), URL)
    assert first == Entry(
        "Title",
        "Deep text only.",
        "https://updates.example.org/blog/update/2",
        "tag:updates.example.org,2026:4",
        "2026-09-01",
    )
    assert second == Entry("Two", "Intro", None, None, None)


def test_old_rdf_and_missing_fields_are_supported():
    body = b"""<rdf:RDF xmlns:rdf="urn:rdf" xmlns:dc="urn:dc" xmlns:content="urn:content">
        <channel><title>Channel</title></channel>
        <item><content:encoded>First</content:encoded><dc:date>2026-01-01</dc:date></item>
        <item><title>Second</title><dc:date>bad</dc:date></item>
        <item><title> </title><description></description></item>
    </rdf:RDF>"""
    assert parse(body, URL) == [
        Entry("First", "First", None, None, "2026-01-01"),
        Entry("Second", "Second", None, None, None),
    ]
    assert parse(rss(""), URL) == []


def test_links_never_visited_private_links_and_credentials_not_stored(monkeypatch):
    def no_lookup(*args):
        pytest.fail("No DNS for article links")

    monkeypatch.setattr("socket.getaddrinfo", no_lookup)
    for url in (
        "javascript:secret",
        "file:///secret",
        "https://secret@internal.example/",
        "https://127.0.0.1/",
        "https://host.example/path?token=secret",
        "https://[broken",
    ):
        body = rss(f"<item><title>Text</title><link>{url}</link></item>")
        assert parse(body, URL) == [Entry("Text", "Text", None, None, None)]
    assert parse(rss("<item><title>Password=secret</title></item>"), URL) == []


def test_max_entries_and_plain_text_limits():
    body = rss(
        "".join(
            f"<item><title>{i}-{'x' * 100}</title><description>{'a' * 2000}</description></item>"
            for i in range(60)
        )
    )
    entries = parse(body, URL)
    assert len(entries) == 50 and entries[-1].title.startswith("49-")
    assert all(len(item.title) == 100 and len(item.summary) == 1500 for item in entries)


def test_reject_doctype_including_utf16_and_unsupported_formats():
    doc = '<!DOCTYPE rss [<!ENTITY a "secret">]><rss><channel><item>&a;</item></channel></rss>'
    for bad in (
        doc.encode(),
        doc.encode("utf-16"),
        b"<!DOCTYPE rss SYSTEM 'file:///secret'><rss/>",
        b"<?xml version='1.0' encoding='unknown'?><feed/>",
        b"<rss/>",
        b"<html>secret</html>",
        b"<feed>",
        b"<channel/>",
        b"secret",
        b"",
    ):
        with pytest.raises(FeedError) as caught:
            parse(bad, URL)
        assert "secret" not in str(caught.value)


def test_reject_complex_xml_and_oversized_input():
    for body in (
        b"a" * (MAX_BYTES + 1),
        rss("<t>" * 41 + "</t>" * 41),
        rss('<item xmlns:x="' + "a" * 513 + '"><x:test/></item>'),
        rss("<item/>" * 12001),
        rss("<item " + " ".join(f'attr{i}="test"' for i in range(101)) + "/>"),
    ):
        with pytest.raises(FeedError):
            parse(body, URL)
