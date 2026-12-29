"""One queue and recovery pass per data directory, including in-process app instances."""

import os
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from sqlalchemy import Engine

from app.db import connect, migrate
from app.events.store import Journal, running_journal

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
class Workspace:
    engine: Engine
    schema: str
    jobs: Workers
    journal: Journal
    resources: ExitStack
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
                schema = migrate(engine)
                jobs = stack.enter_context(running_workers(engine, journal))
                journal.emit("system", "service_started")
                _open[folder] = Workspace(engine, schema, jobs, journal, stack.pop_all())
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
