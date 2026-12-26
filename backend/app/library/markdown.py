"""Read Markdown as untrusted text. We never render HTML or resolve URLs."""

import hashlib
import re
from dataclasses import dataclass

from fastapi import HTTPException
from markdown_it import MarkdownIt
from pydantic import BaseModel

MAX_BYTES = 1024 * 1024
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
parser = MarkdownIt("commonmark", {"html": False}).disable("inline")


class Block(BaseModel):
    kind: str
    text: str
    line: int


def read_blocks(markdown: str) -> list[Block]:
    """Keep the source line so later citations can point at an exact snapshot."""
    tokens = parser.parse(markdown)
    blocks = []
    for index, token in enumerate(tokens):
        if token.type == "inline":
            tag = tokens[index - 1].tag
            kind = tag if tag.startswith("h") else "p"
        elif token.type in {"fence", "code_block"}:
            kind = "code"
        else:
            continue
        if token.content.strip():
            blocks.append(Block(kind=kind, text=token.content, line=(token.map or [0])[0] + 1))
    return blocks or [Block(kind="p", text=markdown, line=1)]


@dataclass(frozen=True)
class Upload:
    filename: str
    source: str
    text: str
    size: int
    digest: str
    title: str
    sections: int


def parse_upload(filename: str, source: str, raw: bytes) -> Upload:
    filename = filename.strip()
    if (
        not filename.lower().endswith(".md")
        or not filename[:-3].strip(". ")
        or len(filename) > 200
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', filename)
    ):
        raise HTTPException(422, "请选择文件名有效的 .md 文件。")
    if len(source) > 300 or CONTROL.search(source):
        raise HTTPException(422, "来源说明请使用 300 字以内的文字。")
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "每份 Markdown 文件不能超过 1 MiB。")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise HTTPException(422, "文件编码无效，请另存为 UTF-8 后重试。") from error
    if not text.strip():
        raise HTTPException(422, "资料内容为空，请选择有正文的文件。")
    if CONTROL.search(text):
        raise HTTPException(422, "文件含有二进制数据，请选择 Markdown 文本。")

    # Treat CRLF and LF copies as duplicates, but keep the source text intact.
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    headings = [block for block in read_blocks(text) if block.kind.startswith("h")]
    title = headings[0].text[:120] if headings else filename[:-3]
    sections = sum(h.kind != "h1" for h in headings)
    return Upload(filename, source.strip(), text, len(raw), digest, title, sections)
