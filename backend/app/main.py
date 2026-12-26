from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import DIST, Settings
from .db import connect, migrate
from .library.api import router
from .library.demo import seed_examples
from .library.markdown import MAX_BYTES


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
            if len(size) > 10 or int(size) > MAX_BYTES + 16 * 1024:
                return error(413, "每份 Markdown 文件不能超过 1 MiB。")

        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; connect-src 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _exc: RequestValidationError):
        if request.url.path == "/api/products":
            return error(422, "产品名称请填写 1 至 60 个有效字符。")
        return error(422, "请检查文件、版本号及来源说明，来源说明至多 300 字。")

    @app.exception_handler(IntegrityError)
    async def conflict(_request: Request, _exc: IntegrityError):
        return error(409, "资料已被改动，请刷新后重试。")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": "MarketFlow"}

    app.include_router(router)
    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
    return app
