"""Render the actual message builders on fictional data. No ticket, provider or write."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.db import Database
from app.library.service import check_product
from app.planning import prompt as planning
from app.planning.schemas import Brief as PlanBrief
from app.review.models import Revision
from app.writing import prompt as writing
from app.writing.schemas import Brief, Channel, Excerpt, PositiveID

from .schemas import Scope
from .service import current

router = APIRouter(prefix="/api/products/{product_id}/prompts")
TOPIC = "断网时怎么记笔记？"
TEXT = "松页笔记支持离线编辑，笔记仅保存在当前设备，可手动导出 Markdown。"


class Example(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    scope: Scope
    channel: Channel = "小红书"
    content: str = Field(max_length=600)


@router.post("/example")
def example(product_id: PositiveID, data: Example, db: Database) -> list[dict[str, str]]:
    check_product(db, product_id)
    if data.scope == "planning":
        article = Revision(title=TOPIC, body=TEXT, audience="大学生")
        spec = PlanBrief(revision=1, event_id=0, count=4, style="清新自然的插画")
        return planning.messages(article, TOPIC, spec, data.content)

    brief = Brief(
        product="松页笔记",
        topic=TOPIC,
        audience="大学生",
        kind="短帖",
        channel=data.channel,
        excerpts=[Excerpt(line=1, text=TEXT)],
    )
    if data.scope == "writing":
        platform = current(db, product_id, "platform", data.channel)
        return writing.messages(brief, data.content, platform.content)
    style = current(db, product_id, "writing")
    return writing.messages(brief, style.content, data.content)
