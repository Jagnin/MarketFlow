"""Playwright-only factory. Do not load the operator's .env or reload paid settings."""

from pathlib import Path
from tempfile import TemporaryDirectory

from app.config import Settings
from app.feeds import transport
from app.main import create_app

_UPDATES = """<rss version="2.0"><channel><title>松页更新日志</title>
<item><title>课堂笔记新增按章节导出的选项</title>
<link>https://updates.example.org/articles/export</link>
<description>支持将一门课程的笔记按章节分别导出，导出时可勾选章节，便于同学整理期末复习资料。</description>
<pubDate>Wed, 02 Sep 2026 08:20:00 GMT</pubDate></item>
<item><title>松页笔记发布离线编辑指南</title>
<link>https://updates.example.org/articles/guide</link>
<description>新版指南新增断网后的保存检查步骤，让用户了解本地草稿的位置与恢复方法。</description>
<pubDate>Tue, 01 Sep 2026 09:00:00 GMT</pubDate></item>
</channel></rss>"""
_CLASSROOM = """<feed xmlns="http://www.w3.org/2005/Atom"><title>校园观察周刊</title>
<entry><id>news-1</id><title>新生访谈中，如何整理课后笔记成为热门问题</title>
<link href="https://classroom.example.org/articles/study"/>
<summary>多位同学提到，课件、课堂记录和课后总结散落在不同文件夹，复习时需要反复查找。</summary>
<updated>2026-09-03T08:00:00Z</updated></entry></feed>"""


def _offline_feed(url, etag, modified):
    fixtures = {
        "https://updates.example.org/feed.xml": _UPDATES,
        "https://classroom.example.org/atom.xml": _CLASSROOM,
    }
    if url not in fixtures:
        raise transport.FeedError("测试订阅源不可用。")
    return transport.Downloaded(fixtures[url].encode(), None, None)


def create_workspace():
    # This process is dedicated to Playwright. No real DNS or HTTP for any feed.
    transport.fetch = _offline_feed
    workspace = TemporaryDirectory(prefix="marketflow-e2e-")
    app = create_app(Settings(Path(workspace.name)))
    # Keep the directory alive while the ASGI server owns the app.
    app.state.test_workspace = workspace
    return app
