from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.intelligence.models import IntelCharge
from app.jobs import state as jobs
from app.library.markdown import read_blocks
from app.library.models import Document, Version
from app.library.service import get_version
from app.planning.models import PlanCharge
from app.projects.service import current as current_profile
from app.prompts.service import Active, current
from app.providers import client
from app.providers.catalog import TEMPLATE, Provider
from app.review.models import Revision
from app.system.preferences import check_billing

from . import prompt
from .confirmations import PROJECT_CHANGED, Prepared, check_prompts
from .models import DraftRun
from .schemas import (
    Batch,
    BatchResult,
    Brief,
    Budget,
    Draft,
    DraftInfo,
    Excerpt,
    Selection,
    SourceChoice,
    Target,
)

BEIJING = timezone(timedelta(hours=8))


def timestamp() -> str:
    return datetime.now(BEIJING).isoformat()


def source(db: Session, product_id: int, selection: SourceChoice) -> tuple[int, list[Excerpt]]:
    version = get_version(db, product_id, selection.document_id, selection.number)
    blocks = read_blocks(version.markdown)
    if selection.blocks[-1] >= len(blocks):
        raise HTTPException(422, "找不到选中的资料段落，请刷新页面。")
    excerpts = [Excerpt(line=blocks[i].line, text=blocks[i].text) for i in selection.blocks]
    if sum(len(e.text) for e in excerpts) > 4000:
        raise HTTPException(422, "所选段落共计不能超过 4,000 字，请缩短资料。")
    return version.id, excerpts


def prepare(
    db: Session, product_id: int, selection: Selection | Batch, provider: Provider = TEMPLATE
) -> tuple[Prepared, ...]:
    version_id, excerpts = source(db, product_id, selection)
    profile = current_profile(db, product_id)
    use_preferences = selection.project_revision is not None
    if use_preferences:
        if provider == TEMPLATE:
            raise HTTPException(422, "本地模板不使用模型写稿偏好。")
        if profile.revision != selection.project_revision:
            raise HTTPException(409, PROJECT_CHANGED)
    targets = (
        selection.targets
        if isinstance(selection, Batch)
        else [Target(kind=selection.kind, channel=selection.channel)]
    )
    result = []
    builtin = Active(0, 0, "")
    style = current(db, product_id, "writing") if provider != TEMPLATE else builtin
    for target in targets:
        brief = Brief(
            product=profile.name,
            topic=selection.topic,
            audience=selection.audience,
            kind=target.kind,
            channel=target.channel,
            excerpts=excerpts,
        )
        platform = (
            current(db, product_id, "platform", target.channel) if provider != TEMPLATE else builtin
        )
        messages = prompt.messages(
            brief,
            style.content,
            platform.content,
            project=profile.revision > 0,
            preferences=profile if use_preferences else None,
        )
        result.append(
            Prepared(
                product_id,
                version_id,
                brief,
                messages,
                provider.estimate(messages),
                style,
                platform,
                profile.revision,
                use_preferences,
            )
        )
    return tuple(result)


def monthly_charges(now: str, product_id: int | None = None):
    """One statement sees a consistent snapshot of all model attempts."""
    writing = select(DraftRun.cost_micro, DraftRun.input_tokens, DraftRun.created_at).where(
        DraftRun.created_at >= now[:7], DraftRun.model != "mock"
    )
    planning = select(PlanCharge.cost_micro, PlanCharge.input_tokens, PlanCharge.created_at).where(
        PlanCharge.created_at >= now[:7]
    )
    intelligence = select(
        IntelCharge.cost_micro, IntelCharge.input_tokens, IntelCharge.created_at
    ).where(IntelCharge.created_at >= now[:7])
    if product_id is not None:
        writing = writing.join(Version).join(Document).where(Document.product_id == product_id)
        planning = (
            planning.join(Revision)
            .join(Version)
            .join(Document)
            .where(Document.product_id == product_id)
        )
        intelligence = intelligence.where(IntelCharge.product_id == product_id)
    return writing.union_all(planning, intelligence).subquery()


def budget(db: Session, settings: Settings, now: str) -> Budget:
    # Across all products, including requests still in flight or missing a receipt.
    charges = monthly_charges(now).c
    cost = func.sum(charges.cost_micro)
    month, today, held = db.execute(
        select(
            cost,
            cost.filter(charges.created_at >= now[:10]),
            cost.filter(charges.input_tokens.is_(None)),
        )
    ).one()
    return Budget(
        daily_limit=settings.daily_budget,
        monthly_limit=settings.monthly_budget,
        today=today or 0,
        month=month or 0,
        held=held or 0,
    )


def check_budget(usage: Budget, estimate: int) -> None:
    if estimate == 0:
        return  # Local inference does not consume the shared cloud budget.
    if usage.today + estimate > usage.daily_limit:
        raise HTTPException(409, "今日可用预算不足，本次未调用模型。")
    if usage.month + estimate > usage.monthly_limit:
        raise HTTPException(409, "本月可用预算不足，本次未调用模型。")


def template_body(brief: Brief, *, project: bool = False) -> str:
    facts = (" " if brief.kind == "短帖" else "\n\n").join(e.text for e in brief.excerpts)
    topic = brief.topic
    heading = {
        "小红书": f"{topic}\n\n{brief.product}" + (" · 笔记" if project else "使用笔记"),
        "抖音": f"{topic}\n\n这条视频聊聊{brief.product}。",
        "B站": f"【{brief.product}动态】{topic}",
        "微信公众号": f"{topic}\n\n写给{brief.audience} · {brief.product}"
        if project
        else f"{topic}\n\n给{brief.audience}的{brief.product}使用说明",
        "X": f"{brief.product} · {topic}",
        "通用": f"{topic}\n\n{brief.product}",
    }[brief.channel]
    if brief.kind == "短文":
        return f"{heading}\n\n{facts}"
    return f"{heading}\n{facts}"


def save_initial(db: Session, run: DraftRun, body: str) -> None:
    run.state = "draft"
    run.body = body
    db.add(
        Revision(
            run_id=run.id,
            number=1,
            created_at=run.created_at,
            version_id=run.version_id,
            title="",
            body=body,
            channel=run.brief["channel"],
            kind=run.brief["kind"],
            audience=run.brief["audience"],
            excerpts=run.brief["excerpts"],
        )
    )


def create_runs(db: Session, items: tuple[Prepared, ...], model: str, now: str) -> list[DraftRun]:
    runs = []
    for item in items:
        run = DraftRun(
            version_id=item.version_id,
            created_at=now,
            model=model,
            state="pending",
            brief=item.brief.model_dump(),
            prompt_versions=None
            if model == "mock"
            else {
                "writing": item.style.number,
                "platform": item.platform.number,
                **({"project": item.profile_revision} if item.use_preferences else {}),
            },
            cost_micro=0 if model == "mock" else item.estimate,
        )
        db.add(run)
        runs.append(run)
    db.flush()
    for run in runs:
        run.topic_id = runs[0].id
    return runs


def template(db: Session, items: tuple[Prepared, ...], *, job_id: int | None = None) -> BatchResult:
    runs = create_runs(db, items, "mock", timestamp())
    for item, run in zip(items, runs, strict=True):
        save_initial(db, run, template_body(item.brief, project=item.profile_revision > 0))
    if job_id:
        jobs.saved(db, job_id, runs)
    db.commit()
    return BatchResult(drafts=[detail(db, run) for run in runs])


def generate(
    db: Session, items: tuple[Prepared, ...], settings: Settings, *, job_id: int | None = None
) -> BatchResult:
    # Reserve all selected calls atomically, then release the write lock before any I/O.
    db.execute(text("BEGIN IMMEDIATE"))
    check_billing(db, settings)
    check_prompts(db, items)
    now = timestamp()
    check_budget(budget(db, settings, now), sum(item.estimate for item in items))
    provider = settings.target()
    runs = create_runs(db, items, provider.record_name, now)
    if job_id:
        jobs.reserved(db, job_id, runs)
    db.commit()

    drafts = []
    overrun = False
    for item, run in zip(items, runs, strict=True):
        stopped = jobs.dispatch(db, job_id, runs, len(drafts), settings, item, overrun=overrun)
        if stopped:
            return BatchResult(drafts=drafts, skipped=len(runs) - len(drafts), error=stopped)
        result = client.complete(provider, item.messages)
        if result.usage:
            run.input_tokens = result.usage.prompt_tokens
            run.output_tokens = result.usage.completion_tokens
            run.cost_micro = result.usage.cost(provider)
            overrun = run.cost_micro > item.estimate
        if result.error or not result.body:
            run.state = "failed"
            skipped = runs[len(drafts) + 1 :]
            for remaining in skipped:
                remaining.state = "skipped"
                remaining.cost_micro = 0
            db.commit()
            note = "已按回执估算用量。" if result.usage else "无用量回执，保留预算预留。"
            if provider.local:
                note = "本机推理未计入云端费用。"
            return BatchResult(
                drafts=drafts,
                skipped=len(skipped),
                error=f"{item.brief.channel} · {item.brief.kind}：{result.error}{note}未自动重试。",
            )
        save_initial(db, run, result.body)
        if job_id:
            jobs.saved(db, job_id, [run])
        db.commit()
        drafts.append(detail(db, run))
        # detail() looks up source metadata. Do not hold a connection for the next call.
        db.commit()
    return BatchResult(drafts=drafts)


def drafts_for(product_id: int):
    return (
        select(DraftRun)
        .join(Version)
        .join(Document)
        .where(Document.product_id == product_id, DraftRun.state == "draft")
        .order_by(DraftRun.id.desc())
    )


def summary(run: DraftRun) -> DraftInfo:
    return DraftInfo(
        id=run.id,
        created_at=run.created_at,
        model=run.model,
        prompt_versions=run.prompt_versions,
        topic=run.brief["topic"],
        kind=run.brief["kind"],
        channel=run.brief["channel"],
    )


def detail(db: Session, run: DraftRun) -> Draft:
    version = db.get(Version, run.version_id)
    latest = db.scalar(
        select(func.max(Version.number)).where(Version.document_id == version.document_id)
    )
    return Draft(
        **summary(run).model_dump(),
        audience=run.brief["audience"],
        filename=version.filename,
        number=version.number,
        latest=latest,
        source=version.source,
        excerpts=run.brief["excerpts"],
        body=run.body,
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        cost_micro=run.cost_micro,
    )
