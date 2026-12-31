from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import DBAPIError, IntegrityError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .accounts.api import router as accounts_router
from .assets.api import router as images_router
from .assets.templates import router as templates_router
from .briefings.api import router as briefings_router
from .briefings.generation import Prepared as PreparedBriefing
from .calendar.api import router as calendar_router
from .campaigns.api import router as campaigns_router
from .config import DIST, Settings
from .dashboard.api import router as dashboard_router
from .db import Database
from .events.api import router as logs_router
from .events.failures import database_failure
from .events.http import expected_problem, observe
from .feeds.api import router as feeds_router
from .intelligence.api import router as intelligence_router
from .intelligence.generation import Prepared as PreparedIdeas
from .jobs.api import router as jobs_router
from .jobs.workspace import workspace
from .library.api import router
from .library.demo import seed_examples
from .library.markdown import MAX_BYTES
from .planning.api import router as planning_router
from .planning.brand import router as brand_router
from .planning.service import Prepared as PreparedPlan
from .projects.api import router as projects_router
from .prompts.api import router as prompts_router
from .prompts.example import router as example_router
from .publishing.api import router as publishing_router
from .review.api import router as review_router
from .review.covers import MAX_COVER_BYTES
from .review.covers import router as cover_router
from .review.lettering import router as lettering_router
from .review.schemas import MAX_IMAGES
from .system.api import router as system_router
from .system.backups import router as backups_router
from .writing.api import router as writing_router
from .writing.confirmations import Confirmations, TicketStore


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def create_app(settings: Settings | None = None) -> FastAPI:
    current = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        with workspace(current.data_dir) as local:
            application.state.schema_version = local.schema
            if current.demo:
                seed_examples(local.engine)
            application.state.engine = local.engine
            application.state.settings = current
            application.state.reload_writing = settings is None
            application.state.confirmations = Confirmations()
            application.state.plan_confirmations = TicketStore[PreparedPlan]()
            application.state.intelligence_confirmations = TicketStore[PreparedIdeas]()
            application.state.briefing_confirmations = TicketStore[PreparedBriefing]()
            application.state.briefing_locks = local.briefing_locks
            application.state.art_receipts = deque(maxlen=64)
            application.state.jobs = local.jobs
            application.state.feeds = local.feeds
            application.state.writes = local.writes
            application.state.journal = local.journal
            yield

    app = FastAPI(
        title="MarketFlow", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    def check_local(request: Request):
        headers = request.headers
        origin = headers.get("origin")
        if origin and origin != f"http://{headers.get('host')}":
            return error(403, "仅允许通过本机工作区访问。")
        if request.method not in {"GET", "HEAD"}:
            if headers.get("x-marketflow") != "1" or headers.get("sec-fetch-site") == "cross-site":
                return error(403, "请求未通过本地来源检查。")
            size = headers.get("content-length", "")
            if not size.isdecimal() or "transfer-encoding" in headers:
                return error(411, "请使用带文件长度的请求。")
            path = request.url.path.rstrip("/")
            gate = request.app.state.writes
            if headers.get("x-marketflow-session", gate.session) != gate.session:
                return error(409, "工作区已重新启动，请保留未保存的内容并刷新页面后再操作。")
            if "/campaigns" in path and (len(size) > 5 or int(size) > 16384):
                return error(413, "活动请求过大，请缩短内容。")
            if "/calendar" in path and (len(size) > 5 or int(size) > 8192):
                return error(413, "排期请求过大，请缩短选题与备注。")
            if "/intelligence" in path and (len(size) > 5 or int(size) > 32768):
                return error(413, "情报请求过大，请缩短摘要后重试。")
            if (path == "/api/products" or "/profile" in path) and (
                len(size) > 5 or int(size) > 16384
            ):
                return error(413, "项目设置过大，请缩短内容。")
            if "/prompts" in path and (len(size) > 5 or int(size) > 8192):
                return error(413, "提示词请求过大，请缩短内容。")
            if path.startswith("/api/settings") and (len(size) > 5 or int(size) > 4096):
                return error(413, "设置请求过大，请核对提交内容。")
            is_cover = path.endswith(
                ("/cover", "/cover/scan", "/cover/typeset", "/cover/batch", "/assets/images")
            )
            limit = MAX_COVER_BYTES if is_cover else MAX_BYTES
            if path.endswith("/cover/typeset"):
                limit *= 2  # Both the untouched original and the rendered PNG.
            if path.endswith("/cover/batch"):
                limit *= MAX_IMAGES
            limit += 16 * 1024
            if path.endswith("/cover/series"):
                limit = 2 * MAX_IMAGES * MAX_COVER_BYTES + 96 * 1024
            if len(size) > 10 or int(size) > limit:
                if path.endswith(("/cover/batch", "/cover/series")):
                    return error(413, f"一次最多导入 {MAX_IMAGES} 张，每张不能超过 10 MiB。")
                if "/plan/" in path:
                    return error(413, "图文策划内容过长，请缩短文字后再试。")
                if path.endswith("/brand"):
                    return error(413, "品牌设置内容过长。")
                return error(
                    413,
                    "图片不能超过 10 MiB。" if is_cover else "每份 Markdown 文件不能超过 1 MiB。",
                )

            if path not in {"/api/settings/backups/cancel", "/api/settings/backups/verify"}:
                problem = gate.enter(path == "/api/settings/backups/restore")
                if problem:
                    return error(409, problem)
                request.state.writing = True
        return None

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        try:
            response = await observe(request, call_next, check_local)
            if request.url.path.startswith("/api/"):
                response.headers["X-MarketFlow-Session"] = request.app.state.writes.session
            return response
        finally:
            if getattr(request.state, "writing", False):
                request.app.state.writes.leave()

    app.add_exception_handler(HTTPException, expected_problem)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _exc: RequestValidationError):
        request.state.event_code = "validation_failed"
        if request.url.path.startswith("/api/settings/logs"):
            return error(422, "请核对日志筛选条件和诊断报告的导出确认。")
        if request.url.path.startswith("/api/settings/backups"):
            return error(422, "请核对备份文件和确认选项。时间应为整点，自动保留份数为 1 到 30。")
        if request.url.path.startswith("/api/settings/providers/"):
            return error(422, "请核对供应商、设置版本与查询确认。")
        if request.url.path.startswith("/api/settings"):
            return error(422, "请核对设置版本、生成方式、预算金额和绘图开关。")
        if "/jobs" in request.url.path:
            return error(422, "请检查项目与任务编号。")
        if "/campaigns" in request.url.path:
            return error(422, "请核对活动日期、平台、目标、金额和操作确认，勿填写凭据。")
        if "/intelligence/briefings" in request.url.path:
            return error(422, "请核对简报日期、版本、推荐序号或调用确认信息。")
        if "/intelligence/feeds" in request.url.path:
            return error(
                422, "请核对订阅设置。仅支持公开 HTTPS 订阅地址和默认端口，请勿填写凭据或私人链接。"
            )
        if "/intelligence" in request.url.path:
            return error(422, "请核对情报来源、日期、摘要、选题参数和版本，勿填写凭据。")
        if "/calendar" in request.url.path:
            return error(
                422,
                "请核对项目、稿件版本、时间和确认信息。计划日期限 2000 至 2099 年，选题限 1 至 120 字，备注最多 300 字。",
            )
        if "/prompts" in request.url.path:
            return error(
                422,
                "请检查适用范围和版本。名称限 1 至 40 字，提示词限 1 至 600 字纯文本，请勿填写密钥、密码或登录凭据。",
            )
        if "/assets/templates" in request.url.path:
            return error(422, "请检查模板名、品牌名称、字体、配色和确认状态。")
        if "/assets/images" in request.url.path:
            return error(422, "请核对素材名称、分类、图片、筛选条件或版本号。")
        if "/publishing" in request.url.path:
            fields = {err["loc"][-1] for err in _exc.errors() if err["loc"]}
            if "checked" in fields:
                return error(422, "请确认已在小红书手动发布这篇笔记。")
            if "note_url" in fields:
                return error(422, "请输入小红书网页版笔记长链接，不支持短链接或分享文案。")
            if request.url.path.rstrip("/").endswith("/metrics"):
                return error(422, "请核对记录版本，单篇数据需至少填写一项非负整数。")
            return error(422, "请核对稿件、批准版本和账号信息。")
        if "/dashboard" in request.url.path:
            return error(422, "请检查项目编号和统计时间范围，可选近 7 天或近 30 天。")
        if "/accounts" in request.url.path:
            return error(422, "请检查平台、账号名称、日期和各项非负整数。")
        if request.url.path.rstrip("/").endswith("/brand"):
            return error(422, "请核对品牌设置版本、字体与配色。品牌名最多 16 字，留空可隐藏。")
        if "/plan" in request.url.path:
            if request.url.path.rstrip("/").endswith("/confirm"):
                return error(422, "请核对图文策划的预览和付费确认信息。")
            if any(
                any(key in err["loc"] for key in ("brand", "points", "variant"))
                for err in _exc.errors()
            ):
                return error(
                    422, "请检查品牌、版式和要点。要点可留空，或填写 2 至 3 条，每条最多 10 字。"
                )
            return error(
                422,
                f"请核对稿件和策划版本。支持 1 至 {MAX_IMAGES} 张图片，画风、标题、副标题和画面描述须为单行纯文本，分别至多 80、24、40、480 字。",
            )
        if request.url.path.rstrip("/").endswith(("/cover/batch", "/cover/series")):
            return error(422, f"请检查稿件版本，并一次选择 1 至 {MAX_IMAGES} 张图片。")
        if "/cover" in request.url.path:
            return error(422, "请检查稿件版本、配图位置、文件或绘图描述。")
        if "/review" in request.url.path:
            if any("checked_images" in err["loc"] for err in _exc.errors()):
                return error(422, "请逐张核对并确认当前版本的全部配图。")
            return error(422, "请检查正文、稿件信息、资料选段与审核版本。")
        if "/drafts" in request.url.path:
            return error(422, "请检查写稿参数、资料选段或付费确认信息。")
        if request.url.path == "/api/products" or "/profile" in request.url.path:
            return error(422, "请检查项目名称（1 至 60 字）、场景、平台和偏好，勿填写密钥或凭据。")
        return error(422, "请检查文件、版本号及来源说明，来源说明至多 300 字。")

    @app.exception_handler(IntegrityError)
    async def conflict(_request: Request, _exc: IntegrityError):
        if _request.url.path == "/api/products" or "/profile" in _request.url.path:
            return error(409, "项目设置已变化或名称已占用，请重新核对。")
        if "/calendar" in _request.url.path:
            return error(409, "排期已变化，请刷新日历并核对。")
        if "/campaigns" in _request.url.path:
            return error(409, "活动重名或关联已变化，请刷新后核对。")
        if "/intelligence/briefings" in _request.url.path:
            return error(409, "简报或选题状态已变化，请刷新核对。")
        if "/intelligence/feeds" in _request.url.path:
            return error(409, "订阅或收件箱已变化，请刷新后核对。")
        if "/prompts" in _request.url.path:
            return error(409, "提示词已变化，请刷新后核对。")
        if "/publishing" in _request.url.path:
            return error(409, "发布记录已变化，请刷新后核对。")
        if "/plan" in _request.url.path:
            return error(409, "图文策划已变化，请刷新后核对。")
        return error(409, "资料已被改动，请刷新后重试。")

    @app.exception_handler(DBAPIError)
    async def database_error(request: Request, exc: DBAPIError):
        code = database_failure(exc)
        request.state.event_code = code
        if code == "database_busy":
            return error(503, "本地数据库正忙，请稍后刷新并核对操作结果。")
        if code == "database_write_failed":
            return error(503, "数据库无法写入，请检查本机磁盘空间和目录权限。")
        if request.url.path == "/api/health" or code == "database_unavailable":
            request.state.event_code = "database_unavailable"
            return error(503, "本地数据库不可用，请检查数据文件和备份。")
        return error(500, "数据库操作失败，请刷新后核对操作结果。")

    @app.get("/api/health")
    def health(db: Database):
        # Exercise real tables without returning user data or scanning image blobs.
        versions = (
            db.connection()
            .exec_driver_sql("SELECT version_num FROM alembic_version LIMIT 2")
            .scalars()
            .all()
        )
        if versions != [app.state.schema_version]:
            return error(503, "数据库版本异常，请检查数据文件和迁移记录。")
        db.connection().exec_driver_sql("SELECT 1 FROM products LIMIT 1").first()
        return {"status": "ok", "app": "MarketFlow"}

    app.include_router(router)
    app.include_router(system_router)
    app.include_router(logs_router)
    app.include_router(backups_router)
    app.include_router(jobs_router)
    app.include_router(dashboard_router)
    app.include_router(calendar_router)
    app.include_router(intelligence_router)
    app.include_router(briefings_router)
    app.include_router(campaigns_router)
    app.include_router(feeds_router)
    app.include_router(templates_router)
    app.include_router(images_router)
    app.include_router(projects_router)
    app.include_router(prompts_router)
    app.include_router(example_router)
    app.include_router(accounts_router)
    app.include_router(writing_router)
    app.include_router(review_router)
    app.include_router(planning_router)
    app.include_router(brand_router)
    app.include_router(publishing_router)
    app.include_router(cover_router)
    app.include_router(lettering_router)
    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
    return app
