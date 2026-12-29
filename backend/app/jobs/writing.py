"""Turn validated selections or single-use paid confirmations into work items."""

from sqlalchemy.orm import Session

from app.config import Settings
from app.events.failures import model_failure
from app.writing import service
from app.writing.confirmations import Prepared
from app.writing.schemas import Batch, Selection

from .runtime import Outcome, Work, paid_problem
from .submission import current_settings


def template(db: Session, product: int, data: Batch | Selection) -> Work:
    items = service.prepare(db, product, data)

    def run(session: Session, job_id: int) -> Outcome:
        service.template(session, items, job_id=job_id)
        return Outcome("已生成本地草稿。")

    return Work("template", run, total=len(items), selection=data.model_dump())


def paid(items: tuple[Prepared, ...], original: Settings, reload: bool) -> Work:
    def run(session: Session, job_id: int) -> Outcome:
        settings = current_settings(session, original, reload)
        result = service.generate(session, items, settings, job_id=job_id)
        if result.error:
            return Outcome(
                paid_problem(result.error),
                status="failed",
                event_code=model_failure(502, result.error),
            )
        return Outcome("已生成草稿。")

    return Work("writing", run, total=len(items), local_model=original.target().local)
