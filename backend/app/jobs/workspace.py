"""One queue and recovery pass per data directory, including in-process app instances."""

import os
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_hex
from threading import Lock

from sqlalchemy import Engine

from app.briefings.rollover import running_rollover
from app.briefings.service import DayLocks
from app.db import connect, migrate
from app.events.store import Journal, running_journal
from app.feeds.collector import Collector
from app.feeds.schedule import running_feeds
from app.system.recovery import apply_pending
from app.system.schedule import running_schedule

from .runtime import Workers, running_workers


@contextmanager
def workspace_lock(folder: Path):
    # OS releases the lock even on a crash. A second process must never reclaim
    # reservations or mark live tasks "interrupted" in the first workspace.
    with (folder / ".jobs.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("该工作区正在使用中，请勿重复启动 MarketFlow。") from None
        yield


@dataclass
class WriteGate:
    """Exclude overlapping workspace changes while arming an offline restore."""

    session: str = field(default_factory=lambda: token_hex(16))
    pending: bool = False
    reserving: bool = False
    writers: int = 0
    lock: Lock = field(default_factory=Lock)

    def enter(self, restore: bool) -> str | None:
        with self.lock:
            if self.pending:
                return "工作区等待恢复。请先在系统设置的数据备份中取消恢复，或安全退出后重新启动。"
            if self.reserving or (restore and self.writers):
                return "工作区有其他操作正在进行，请稍后再试。"
            self.reserving = restore
            self.writers += 1
        return None

    def leave(self) -> None:
        with self.lock:
            self.writers -= 1
            self.reserving = False


@dataclass
class Workspace:
    engine: Engine
    schema: str
    jobs: Workers
    journal: Journal
    resources: ExitStack
    writes: WriteGate
    feeds: Collector
    briefing_locks: DayLocks
    clients: int = 0


_guard = Lock()
_open: dict[Path, Workspace] = {}


@contextmanager
def workspace(folder: Path):
    folder = folder.resolve()
    with _guard:
        if folder not in _open:
            with ExitStack() as stack:
                engine = connect(folder)
                stack.callback(engine.dispose)
                stack.enter_context(workspace_lock(folder))
                journal = stack.enter_context(running_journal(folder))
                apply_pending(folder, journal)
                schema = migrate(engine)
                jobs = stack.enter_context(running_workers(engine, journal))
                stack.enter_context(running_schedule(folder, journal))
                writes = WriteGate()
                feeds = stack.enter_context(running_feeds(engine, writes, journal))
                briefing_locks = DayLocks()
                stack.enter_context(running_rollover(engine, writes, briefing_locks, journal))
                journal.emit("system", "service_started")
                _open[folder] = Workspace(
                    engine, schema, jobs, journal, stack.pop_all(), writes, feeds, briefing_locks
                )
        current = _open[folder]
        current.clients += 1
    try:
        yield current
    finally:
        with _guard:
            current.clients -= 1
            if not current.clients:
                del _open[folder]
                current.resources.close()
