from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .accounts.api import router as accounts_router
from .config import DIST, Settings
from .db import connect, migrate
from .library.api import router
from .library.demo import seed_examples
from .library.markdown import MAX_BYTES
from .planning.api import router as planning_router
from .planning.brand import router as brand_router
from .planning.service import Prepared as PreparedPlan
from .publishing.api import router as publishing_router
from .review.api import router as review_router
from .review.covers import MAX_COVER_BYTES
from .review.covers import router as cover_router
from .review.lettering import router as lettering_router
from .review.schemas import MAX_IMAGES
from .writing.api import router as writing_router
from .writing.confirmations import Confirmations, TicketStore


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def create_app(settings: Settings | None = None) -> FastAPI:
    current = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        engine = connect(current.data_dir)
        try:
            migrate(engine)
            if current.demo:
                seed_examples(engine)
            application.state.engine = engine
            application.state.settings = current
            application.state.reload_writing = settings is None
            application.state.confirmations = Confirmations()
            application.state.plan_confirmations = TicketStore[PreparedPlan]()
            application.state.art_receipts = deque(maxlen=64)
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="MarketFlow", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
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
            is_cover = path.endswith(("/cover", "/cover/scan", "/cover/typeset", "/cover/batch"))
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

        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; connect-src 'self'; img-src 'self' blob:"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _exc: RequestValidationError):
        if "/publishing" in request.url.path:
            fields = {err["loc"][-1] for err in _exc.errors() if err["loc"]}
            if "checked" in fields:
                return error(422, "请确认已在小红书手动发布这篇笔记。")
            if "note_url" in fields:
                return error(422, "请输入小红书网页版笔记长链接，不支持短链接或分享文案。")
            if request.url.path.rstrip("/").endswith("/metrics"):
                return error(422, "请核对记录版本，单篇数据需至少填写一项非负整数。")
            return error(422, "请核对稿件、批准版本和账号信息。")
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
        if request.url.path == "/api/products":
            return error(422, "产品名称请填写 1 至 60 个有效字符。")
        return error(422, "请检查文件、版本号及来源说明，来源说明至多 300 字。")

    @app.exception_handler(IntegrityError)
    async def conflict(_request: Request, _exc: IntegrityError):
        if "/publishing" in _request.url.path:
            return error(409, "发布记录已变化，请刷新后核对。")
        if "/plan" in _request.url.path:
            return error(409, "图文策划已变化，请刷新后核对。")
        return error(409, "资料已被改动，请刷新后重试。")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": "MarketFlow"}

    app.include_router(router)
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
