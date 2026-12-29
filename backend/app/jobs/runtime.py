"""One local worker per resource. Only safe metadata goes into the durable journal."""

from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import BoundedSemaphore, Lock
from time import monotonic, sleep

from fastapi import HTTPException, Response
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from app.events.catalog import job_source
from app.events.failures import database_failure, job_failure
from app.events.store import Journal
from app.providers.client import REJECTED, rejection

from .models import Job
from .state import ACTIVE, Cancelled, record, recover, settle

TERMINAL = {
    "succeeded": "job_completed",
    "partial": "job_partial",
    "interrupted": "job_interrupted",
    "cancelled": "job_cancelled",
    "failed": "job_failed",
}


@dataclass
class Outcome:
    message: str
    preview: Response | None = None
    status: str = "succeeded"
    event_code: str | None = None


@dataclass
class Work:
    kind: str
    run: Callable[[Session, int], Outcome]
    total: int = 1
    run_id: int | None = None
    revision: int | None = None
    selection: dict | None = None
    submitted: float = field(default_factory=monotonic)
    trace_id: str | None = None
    local_model: bool = False


def paid_problem(detail: str) -> str:
    # Match only known, fixed diagnostics. Never copy untrusted response text.
    for code in REJECTED:
        message = rejection(code)
        if message in detail:
            return message
    for reason in (
        "等待文本服务超时",
        "连接文本服务失败",
        "生成超过长度限制",
        "模型返回的策划格式或张数不符",
        "今日可用预算不足",
        "本月可用预算不足",
        "模型或预算已调整",
        "提示词已变化，请重新预览并确认",
        "项目设置已变化，请重新预览并确认",
        "用量回执超过本次预留，已停止后续写稿",
    ):
        if reason in detail:
            return reason + "。"
    return "模型未能完成任务，请核对输入和模型服务。"


class Workers:
    def __init__(self, engine: Engine, journal: Journal):
        self.engine = engine
        self.journal = journal
        self.submit_lock = Lock()
        self.capacity = BoundedSemaphore(32)
        self._waiting: dict[int, Work] = {}
        self._waiting_lock = Lock()
        self._text = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mf-text")
        self._image = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mf-art")
        self._results: OrderedDict[int, Response] = OrderedDict()
        self._results_lock = Lock()

    def preview(self, job_id: int) -> Response | None:
        with self._results_lock:
            return self._results.get(job_id)

    def _remember(self, job_id: int, response: Response) -> None:
        with self._results_lock:
            self._results[job_id] = response
            while (
                len(self._results) > 32
                or sum(len(obj.body) for obj in self._results.values()) > 64 * 1024 * 1024
            ):
                self._results.popitem(last=False)

    def schedule(self, job_id: int, work: Work) -> None:
        pool = self._image if work.kind == "image" else self._text
        # The executor only holds IDs. Cancelling queued work immediately drops
        # the captured prompts, settings and queue slot, even if the GPU is busy.
        with self._waiting_lock:
            self._waiting[job_id] = work
            try:
                pool.submit(self._process, job_id)
            except RuntimeError:
                del self._waiting[job_id]
                raise

    def withdraw(self, job_id: int) -> str | None:
        with self._waiting_lock:
            work = self._waiting.pop(job_id, None)
            if work is not None:
                self.capacity.release()
                return work.trace_id
        return None

    def _execute(self, job_id: int, work: Work) -> Outcome | None:
        with Session(self.engine, expire_on_commit=False) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            job = db.get(Job, job_id)
            if job.status != "queued":
                return None
            if work.kind in ("writing", "plan") and monotonic() - work.submitted >= 300:
                record(job, "failed", "排队超过 5 分钟，未调用模型。请重新预览并确认。")
                db.commit()
                self.journal.emit(
                    job_source(work.kind), "job_expired", trace_id=work.trace_id, job_id=job_id
                )
                return None
            record(
                job,
                "running",
                {
                    "template": "正在生成本机模板草稿。",
                    "writing": "正在核对调用预算。",
                    "plan": "正在生成策划建议。",
                    "image": "正在本机生成图片。",
                }[work.kind],
            )
            db.commit()
            self.journal.emit(
                job_source(work.kind), "job_started", trace_id=work.trace_id, job_id=job_id
            )
            return work.run(db, job_id)

    def _finish(self, job_id: int, outcome: Outcome) -> tuple[str, ...]:
        with Session(self.engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            job = db.get(Job, job_id)
            if job.status not in ACTIVE:
                return ()
            if job.status == "cancelling":
                if job.kind == "image":
                    outcome = Outcome("已取消，未保留本次图片。", status="cancelled")
                elif job.kind == "writing" and job.completed < job.total:
                    outcome = Outcome(
                        "已停止后续写稿。已发出的请求可能计费，请核对用量。"
                        if job.sent
                        else "已取消，未发送请求。",
                        status="cancelled",
                    )
                elif job.kind == "plan" and outcome.preview is not None:
                    outcome = Outcome("取消前已发出请求，策划已完成，尚未采用。", outcome.preview)
            if outcome.preview is not None:
                self._remember(job_id, outcome.preview)
            settle(db, job, outcome.status, outcome.message)
            status = job.status
            db.commit()
            # Report what was committed. A cancellation may supersede the
            # supplied outcome, and saved drafts may turn a failure into partial success.
            if outcome.event_code and status == "partial":
                return outcome.event_code, "job_partial"
            if outcome.event_code and status == "failed":
                return (outcome.event_code,)
            return (TERMINAL[status],)

    def _process(self, job_id: int) -> None:
        with self._waiting_lock:
            work = self._waiting.pop(job_id, None)
        if work is None:
            return
        started = monotonic()
        source = job_source(work.kind)

        def emit(code: str):
            self.journal.emit(
                "database" if code.startswith("database_") else source,
                code,
                trace_id=work.trace_id,
                job_id=job_id,
                elapsed_ms=round((monotonic() - started) * 1000),
            )

        try:
            try:
                result = self._execute(job_id, work)
            except Cancelled:
                result = Outcome("已取消，未发送请求。", status="cancelled")
            except HTTPException as exc:
                # Only our own fixed messages are stored. Never log provider text,
                # request contents, environment variables or exception tracebacks.
                message = {
                    403: "当前设置已停用本机绘图。"
                    if work.kind == "image"
                    else "当前设置不允许本次调用。",
                    409: "版本、配置或预算已变化，请刷新核对后重新操作。",
                    503: "本机服务暂时不可用，请检查配置或本机绘图组件。",
                    504: "本机绘图超时，请释放显存后重试。",
                }.get(exc.status_code, "任务失败，请检查输入或模型服务。")
                if work.kind in ("writing", "plan") and (
                    exc.status_code == 502
                    or "可用预算不足" in str(exc.detail)
                    or "提示词已变化" in str(exc.detail)
                    or "项目设置已变化" in str(exc.detail)
                ):
                    message = paid_problem(str(exc.detail))
                result = Outcome(
                    message,
                    status="failed",
                    event_code=job_failure(work.kind, exc.status_code, exc.detail),
                )
            except DBAPIError as exc:
                result = Outcome(
                    "数据库操作失败，请先核对任务结果。",
                    status="failed",
                    event_code=database_failure(exc),
                )
            except Exception:
                result = Outcome(
                    "任务执行异常，已停止。", status="failed", event_code="unexpected_error"
                )
            if result is not None:
                if result.status == "failed" and work.kind in ("writing", "plan"):
                    result.message += (
                        " 本机推理未自动重试。"
                        if work.local_model
                        else " 未自动重试，请先核对费用。"
                    )
                # Retry the local metadata commit only, never the expensive work.
                for attempt in range(3):
                    try:
                        codes = self._finish(job_id, result)
                        break
                    except OperationalError:
                        if attempt == 2:
                            raise
                        sleep(0.1 * (attempt + 1))
                for code in codes:
                    emit(code)
        except Exception:
            # Futures have no observer. Record the failure without a raw traceback.
            emit("job_finalize_failed")
        finally:
            self.capacity.release()

    def close(self):
        try:
            self._stop_pending()
        finally:
            self._text.shutdown(wait=True, cancel_futures=True)
            self._image.shutdown(wait=True, cancel_futures=True)
            self._waiting.clear()
            self._results.clear()

    def _stop_pending(self):
        interrupted = []
        with Session(self.engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            for job in db.scalars(select(Job).where(Job.status.in_(("queued", "running")))):
                if job.status == "queued":
                    record(job, "interrupted", "服务已停止，未开始执行。")
                    interrupted.append((job.id, job.kind))
                else:
                    record(job, "cancelling", "服务正在停止，等待当前步骤结束。")
            db.commit()
        for job_id, kind in interrupted:
            self.journal.emit(
                job_source(kind), "job_interrupted", trace_id=self.withdraw(job_id), job_id=job_id
            )


@contextmanager
def running_workers(engine: Engine, journal: Journal):
    with Session(engine) as db:
        recovered = recover(db)
    for job_id, kind, status in recovered:
        journal.emit(job_source(kind), TERMINAL[status], job_id=job_id)
    workers = Workers(engine, journal)
    try:
        yield workers
    finally:
        workers.close()
        journal.emit("system", "service_stopped")
