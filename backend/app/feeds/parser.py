"""Turn small RSS/Atom documents into text, without following links or loading media."""

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree as ET

from app.prompts.schemas import _CREDENTIAL

from .transport import MAX_BYTES, FeedError, validate_url

_BEIJING = timezone(timedelta(hours=8))
_INVALID = "无法解析订阅内容，请核对是否为有效的 RSS 或 Atom 文件。"
_HIDDEN = {"script", "style", "iframe", "object", "svg", "template", "noscript"}
_TRACKING = {"gclid", "fbclid", "mc_cid", "mc_eid"}


@dataclass(frozen=True)
class Entry:
    title: str
    summary: str
    link: str | None
    uid: str | None
    published_on: str | None


class _BoundedTree(ET.TreeBuilder):
    depth = nodes = 0

    def doctype(self, name, pubid, system):
        raise FeedError("订阅内容包含不支持的 DTD 声明。")

    def start_ns(self, prefix, uri):
        # A namespace URI becomes part of each qualified tag and attribute name.
        if len(uri) > 512:
            raise FeedError("订阅内容结构过于复杂。")

    def start(self, tag, attrs):
        self.nodes += 1
        self.depth += 1
        if self.nodes > 12_000 or self.depth > 40 or len(attrs) > 100:
            raise FeedError("订阅内容结构过于复杂。")
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


class _Plain(HTMLParser):
    """Strip escaped or CDATA HTML and skip hidden content, including script bodies."""

    def __init__(self):
        super().__init__()
        self.words = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in _HIDDEN:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.words.append(data)


def _tag(node: ET.Element) -> str:
    return node.tag.rsplit("}", 1)[-1].lower()


def _visible(node: ET.Element):
    if node.text:
        yield node.text
    for child in node:
        if _tag(child) not in _HIDDEN:
            yield from _visible(child)
        if child.tail:
            yield child.tail


def _text(node: ET.Element, limit: int) -> str:
    parser = _Plain()
    parser.feed(" ".join(_visible(node))[:16_384])
    parser.close()
    text = " ".join(" ".join(parser.words).split())
    clean = "".join(c for c in text if unicodedata.category(c) not in {"Cc", "Cf", "Cs"})
    return clean[:limit].strip()


def _field(item: ET.Element, limit: int, *tags: str) -> str:
    for tag in tags:
        for node in item:
            if _tag(node) == tag and (value := _text(node, limit)):
                return value
    return ""


def _date(value: str) -> str | None:
    if not value:
        return None
    try:
        try:
            stamp = datetime.fromisoformat(value)
        except ValueError:
            stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=_BEIJING)
        return stamp.astimezone(_BEIJING).date().isoformat()
    except ValueError, TypeError, OverflowError:
        return None


def _link(item: ET.Element, base: str) -> str | None:
    for node in item:
        if _tag(node) != "link" or node.get("rel", "alternate") != "alternate":
            continue
        raw = (node.get("href") or node.text or "").strip()
        if not raw or len(raw) > 2048:
            continue
        try:
            parts = urlsplit(urljoin(base, raw))
            if parts.scheme not in {"https", "http"}:
                continue
            query = []
            for pair in parts.query.split("&"):
                key = unquote(pair.partition("=")[0]).lower()
                if key not in _TRACKING and not key.startswith("utm_"):
                    query.append(pair)
            # Only store a public URL as plain text. Never resolve it.
            public = urlunsplit(("https", parts.netloc, parts.path, "&".join(query), ""))
            return parts.scheme + validate_url(public)[5:]
        except ValueError, FeedError:
            continue
    return None


def _entry(item: ET.Element, url: str) -> Entry | None:
    title = _field(item, 100, "title")
    summary = _field(item, 1500, "description", "summary", "encoded", "content")
    uid = _field(item, 500, "guid", "id")
    if not (title or summary):
        return None
    if any(_CREDENTIAL.search(unicodedata.normalize("NFKC", t)) for t in (title, summary, uid)):
        return None
    published = _date(_field(item, 128, "pubdate", "published", "date", "updated"))
    return Entry(
        title or summary[:100].rstrip(), summary or title, _link(item, url), uid or None, published
    )


def parse(body: bytes, url: str) -> list[Entry]:
    if len(body) > MAX_BYTES:
        raise FeedError("订阅内容超过 1 MiB，请换用精简订阅源。")
    try:
        root = ET.fromstring(body, parser=ET.XMLParser(target=_BoundedTree()))
        match _tag(root):
            case "feed":
                container, tag = root, "entry"
            case "rss":
                container = next((child for child in root if _tag(child) == "channel"), None)
                if container is None:
                    raise FeedError(_INVALID)
                tag = "item"
            case "rdf" if any(_tag(child) == "channel" for child in root):
                container, tag = root, "item"
            case _:
                raise FeedError(_INVALID)
        entries = []
        for node in container:
            if _tag(node) == tag and (entry := _entry(node, url)) is not None:
                entries.append(entry)
                if len(entries) == 50:
                    break
        return entries
    except ET.ParseError, LookupError, ValueError, TypeError, OverflowError, AssertionError:
        raise FeedError(_INVALID) from None
