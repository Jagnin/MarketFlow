"""Observe API results without reading request data or inspecting response bodies."""

from secrets import token_hex
from time import monotonic

from fastapi import HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .catalog import Source
from .failures import model_failure

# Only inspect the registered route pattern. A literal URL can include private input.
MODULES: tuple[tuple[str, Source], ...] = (
    ("/settings/backups", "backup"),
    ("/settings", "settings"),
    ("/health", "database"),
    ("/dashboard", "dashboard"),
    ("/assets", "assets"),
    ("/calendar", "calendar"),
    ("/campaigns", "campaigns"),
    ("/intelligence", "intelligence"),
    ("/prompts", "prompts"),
    ("/jobs", "jobs"),
    ("/accounts", "accounts"),
    ("/publishing", "publishing"),
    ("/cover", "image"),
    ("/plan", "planning"),
    ("/brand", "planning"),
    ("/review", "review"),
    ("/drafts", "writing"),
    ("/profile", "projects"),
    ("/products", "library"),
)


def module_for(route: str) -> Source:
    return next((area for marker, area in MODULES if marker in route), "api")


async def expected_problem(request: Request, exc: HTTPException):
    route = getattr(request.scope.get("route"), "path", "")
    if "/intelligence/feeds" in route:
        if exc.status_code == 502:
            request.state.event_code = "feed_failed"
    elif (
        module_for(route) in ("writing", "planning", "intelligence")
        or "/settings/providers/" in route
    ):
        request.state.event_code = model_failure(exc.status_code, exc.detail)
    return await http_exception_handler(request, exc)


def classify(request: Request, status: int) -> tuple[Source, str] | None:
    route = getattr(request.scope.get("route"), "path", "")
    source = module_for(route)
    code = getattr(request.state, "event_code", None)
    if code:
        return ("database" if code.startswith("database_") else source), code
    if route == "/api/settings/diagnostics":
        return "database", "diagnostics_passed" if status == 200 else "diagnostics_failed"
    if source == "backup":
        if status == 201:
            return source, "backup_created"
        if route.endswith("/verify") and status == 200:
            return source, "backup_verified"
        if status in (422, 503):
            return source, "backup_failed"
    if status < 400:
        return None
    if source == "database" and status >= 500:
        return source, "database_unavailable"
    if source == "image" and status in (502, 503):
        return source, "image_error"
    if source in ("writing", "planning", "intelligence") and status == 502:
        return source, "provider_error"
    code = {
        403: "operation_denied",
        404: "not_found",
        409: "record_conflict",
        410: "expired",
        413: "payload_too_large",
        422: "validation_failed",
        429: "queue_full",
        503: "service_unavailable",
        504: "timeout",
    }.get(status, "request_rejected" if status < 500 else "unexpected_error")
    return source, code


async def observe(request: Request, call_next, gate):
    api = request.url.path.startswith("/api/")
    trace = token_hex(8)
    request.state.trace_id = trace
    start = monotonic()
    try:
        response = gate(request)
        if response is None:
            response = await call_next(request)
        elif response.status_code == 403:
            request.state.event_code = "source_rejected"
    except Exception:
        if not api:
            raise
        # Catch before Starlette's server-error middleware can forward a raw
        # traceback to the console. Never include the exception object here.
        request.state.event_code = "unexpected_error"
        response = JSONResponse(
            {"detail": "本机服务遇到异常。请先核对操作结果，再到系统设置的运行日志中查看。"},
            status_code=500,
        )

    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'; connect-src 'self'; img-src 'self' blob:"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if api:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-MarketFlow-Trace"] = trace
        entry = classify(request, response.status_code)
        if entry:
            await run_in_threadpool(
                request.app.state.journal.emit,
                *entry,
                trace_id=trace,
                status=response.status_code,
                elapsed_ms=round((monotonic() - start) * 1000),
            )
    return response
