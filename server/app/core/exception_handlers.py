"""异常处理器：把 FastAPI/Starlette 异常统一包装为契约响应结构。

覆盖：
- HTTPException（含 404/405 等全部 HTTP 状态）-> 稳定小写错误码；
- RequestValidationError -> 422 validation_error，不泄漏堆栈；
- 未捕获异常 -> 500 internal_error，服务端日志按 request_id 关联。
"""

from __future__ import annotations

import logging

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.constants import REQUEST_ID_HEADER
from app.core.errors import (
    ERROR_INTERNAL,
    ERROR_VALIDATION,
    default_message_for_code,
    error_code_for_status,
    internal_safe_message,
)
from app.core.request_id import generate_request_id
from app.core.responses import error_payload, with_request_id_header

logger = logging.getLogger("fnmmeb.errors")


def _request_id_from(exc: Exception) -> str:
    """尝试从异常所属请求恢复 request_id，失败则生成新的。"""
    request = getattr(exc, "request", None) or getattr(exc, "_request", None)
    state = getattr(request, "state", None)
    request_id = getattr(state, "request_id", None)
    return request_id if request_id else generate_request_id()


def _resolve_request_id(request, exc) -> str:
    """优先使用请求上下文中的 request_id。"""
    state = getattr(request, "state", None)
    request_id = getattr(state, "request_id", None)
    return request_id if request_id else _request_id_from(exc)


def http_exception_handler(request, exc: StarletteHTTPException) -> JSONResponse:
    """HTTPException -> 统一 JSON 错误响应。"""
    request_id = _resolve_request_id(request, exc)
    code = error_code_for_status(exc.status_code)
    # 500 类错误不向客户端回显 exc.detail
    if exc.status_code >= 500:
        message = internal_safe_message()
    elif exc.status_code == 404:
        message = default_message_for_code(code)
    else:
        message = exc.detail if isinstance(exc.detail, str) and exc.detail else (
            default_message_for_code(code)
        )
    body = error_payload(code, message, request_id)
    return JSONResponse(
        status_code=exc.status_code,
        content=body,
        headers=with_request_id_header({}, request_id),
    )


def validation_exception_handler(request, exc: RequestValidationError) -> JSONResponse:
    """请求校验错误 -> 422 validation_error，不泄漏堆栈。"""
    request_id = _resolve_request_id(request, exc)
    body = error_payload(
        ERROR_VALIDATION,
        default_message_for_code(ERROR_VALIDATION),
        request_id,
    )
    return JSONResponse(
        status_code=422,
        content=body,
        headers=with_request_id_header({}, request_id),
    )


def unhandled_exception_handler(request, exc: Exception) -> JSONResponse:
    """未捕获异常 -> 500 internal_error，响应不含异常文本或堆栈。"""
    request_id = _resolve_request_id(request, exc)
    logger.error(
        "internal error method=%s path=%s exception=%s request_id=%s",
        getattr(request, "method", "-"),
        getattr(getattr(request, "url", None), "path", "-"),
        type(exc).__name__,
        request_id,
    )
    body = error_payload(
        ERROR_INTERNAL, internal_safe_message(), request_id
    )
    return JSONResponse(
        status_code=500,
        content=body,
        headers=with_request_id_header({}, request_id),
    )


__all__ = [
    "http_exception_handler",
    "validation_exception_handler",
    "unhandled_exception_handler",
]
