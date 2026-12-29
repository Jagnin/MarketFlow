"""Short-lived, single-use previews for the local single-worker server."""

from dataclasses import dataclass
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from fastapi import HTTPException

from app.config import Settings

from .schemas import Brief


@dataclass(frozen=True)
class Prepared:
    product_id: int
    version_id: int
    brief: Brief
    messages: list[dict[str, str]]
    estimate: int


class TicketStore[T]:
    """Use a separate instance per purpose, even for the same product and key."""

    def __init__(self):
        self._items: dict[str, tuple[float, T, Settings]] = {}
        self._lock = Lock()

    def issue(self, items: T, settings: Settings) -> str:
        with self._lock:
            now = monotonic()
            while self._items:
                oldest = next(iter(self._items))
                if len(self._items) < 64 and self._items[oldest][0] > now:
                    break
                del self._items[oldest]
            ticket = token_urlsafe(32)
            self._items[ticket] = (now + 300, items, settings)
            return ticket

    def consume(self, ticket: str, settings: Settings) -> T:
        with self._lock:
            record = self._items.pop(ticket, None)
            if (
                not record
                or record[0] <= monotonic()
                or record[2].deepseek_key != settings.deepseek_key
            ):
                raise HTTPException(409, "确认已失效或已使用，请先核对用量，再重新预览。")
            return record[1]


class Confirmations(TicketStore[tuple[Prepared, ...]]):
    def take(
        self, ticket: str, product_id: int, settings: Settings, *, batch: bool
    ) -> tuple[Prepared, ...]:
        items = self.consume(ticket, settings)
        if any(item.product_id != product_id for item in items) or (len(items) > 1) != batch:
            raise HTTPException(409, "确认与当前产品或写稿模式不符，请重新预览。")
        return items
