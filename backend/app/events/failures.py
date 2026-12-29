"""Translate fixed local diagnostics into a small shared vocabulary."""

import sqlite3

from sqlalchemy.exc import DBAPIError

from app.providers.client import rejection


def model_failure(status: int, detail: object) -> str | None:
    # Only check our local response adapters' phrases. No free text is returned.
    text = detail if isinstance(detail, str) else ""
    if status == 409 and "可用预算不足" in text:
        return "budget_exceeded"
    if status != 502:
        return None
    if "用量回执超过本次预留" in text:
        return "provider_overrun"
    if "模型或预算已调整" in text or "提示词已变化" in text or "项目设置已变化" in text:
        return "job_conflict"
    if "等待文本服务超时" in text:
        return "timeout"
    if any(rejection(code) in text for code in (401, 403)):
        return "provider_auth"
    if rejection(402) in text:
        return "provider_balance"
    if rejection(429) in text:
        return "provider_limit"
    return "provider_error"


def database_failure(exc: DBAPIError) -> str:
    # SQLite extended error codes keep the primary code in the low byte.
    code = getattr(exc.orig, "sqlite_errorcode", 0) & 0xFF
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return "database_busy"
    if code in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_READONLY):
        return "database_write_failed"
    if code in (
        sqlite3.SQLITE_IOERR,
        sqlite3.SQLITE_CANTOPEN,
        sqlite3.SQLITE_CORRUPT,
        sqlite3.SQLITE_NOTADB,
    ):
        return "database_unavailable"
    return "database_error"


def job_failure(kind: str, status: int, detail: object) -> str:
    if kind in ("writing", "plan"):
        reason = model_failure(status, detail)
        if reason:
            return reason
    if status == 409:
        return "job_conflict"
    if status == 403:
        return "operation_denied"
    if status == 504:
        return "timeout"
    return "image_error" if kind == "image" else "job_failed"
