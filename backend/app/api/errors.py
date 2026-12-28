import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import OperationalError, SQLAlchemyError, TimeoutError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.core.errors import Problem
from app.reports.parsers.base import ParseError

log = logging.getLogger(__name__)


def install(app: FastAPI):
    @app.exception_handler(Problem)
    async def problem(request, exc):
        return JSONResponse({"error": exc.error}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return await problem(
            request, Problem(422, "invalid_input", "請確認必填欄位、內容長度與資料型別")
        )

    @app.exception_handler(ParseError)
    async def parsing(request, exc):
        return await problem(request, Problem(422, "parse_failed", str(exc), line=exc.line))

    @app.exception_handler(HTTPException)
    async def http(request, exc):
        return await problem(
            request, Problem(exc.status_code, "http_error", "找不到資源或操作不支援")
        )

    @app.exception_handler(SQLAlchemyError)
    async def database(request, exc):
        args = getattr(getattr(exc, "orig", None), "args", ())
        errno = args[0] if args and isinstance(args[0], int) else None
        log.error("Database operation failed: %s (%s)", type(exc).__name__, errno)
        if isinstance(exc, (OperationalError, TimeoutError)):
            return await problem(
                request, Problem(503, "database_unavailable", "資料庫暫時無法使用，請稍後重試")
            )
        return await problem(request, Problem(500, "transaction_failed", "資料庫交易失敗，請重試"))

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        log.exception("Unhandled application error")
        return await problem(request, Problem(500, "internal_error", "服務發生錯誤，請聯絡管理員"))
