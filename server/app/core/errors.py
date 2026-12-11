"""稳定小写错误码与错误响应模型。

依据契约“错误处理”一节：
- not_found / validation_error / internal_error 为必测错误码；
- 其他 HTTP 异常也映射到稳定小写错误码，并使用统一响应结构。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# 稳定错误码（保持小写、稳定，不随版本变化）
ERROR_NOT_FOUND = "not_found"
ERROR_VALIDATION = "validation_error"
ERROR_INTERNAL = "internal_error"
ERROR_METHOD_NOT_ALLOWED = "method_not_allowed"
ERROR_BAD_REQUEST = "bad_request"
ERROR_CONFLICT = "conflict"
ERROR_TOO_MANY_REQUESTS = "too_many_requests"
ERROR_UNAUTHORIZED = "unauthorized"
ERROR_FORBIDDEN = "forbidden"
ERROR_REQUEST_TIMEOUT = "request_timeout"
ERROR_SERVICE_UNAVAILABLE = "service_unavailable"

# HTTP 状态码 -> 稳定错误码（未列出的状态码在响应时回退 internal_error）
_STATUS_CODE_MAP: dict[int, str] = {
    400: ERROR_BAD_REQUEST,
    401: ERROR_UNAUTHORIZED,
    403: ERROR_FORBIDDEN,
    404: ERROR_NOT_FOUND,
    405: ERROR_METHOD_NOT_ALLOWED,
    408: ERROR_REQUEST_TIMEOUT,
    409: ERROR_CONFLICT,
    422: ERROR_VALIDATION,
    429: ERROR_TOO_MANY_REQUESTS,
    500: ERROR_INTERNAL,
    503: ERROR_SERVICE_UNAVAILABLE,
}

# 错误码 -> 简洁可读默认消息（不包含堆栈或异常文本）
_DEFAULT_MESSAGES: dict[str, str] = {
    ERROR_NOT_FOUND: "资源不存在",
    ERROR_VALIDATION: "请求参数校验失败",
    ERROR_INTERNAL: "服务器内部错误",
    ERROR_METHOD_NOT_ALLOWED: "请求方法不被允许",
    ERROR_BAD_REQUEST: "请求格式错误",
    ERROR_CONFLICT: "请求冲突",
    ERROR_TOO_MANY_REQUESTS: "请求过于频繁",
    ERROR_UNAUTHORIZED: "未授权的请求",
    ERROR_FORBIDDEN: "拒绝访问",
    ERROR_REQUEST_TIMEOUT: "请求超时",
    ERROR_SERVICE_UNAVAILABLE: "服务暂不可用",
}

# 内部错误对外统一消息：绝不向客户端暴露异常文本或堆栈
_INTERNAL_SAFE_MESSAGE = "服务器内部错误"


class ErrorBody(BaseModel):
    """统一响应中的 error 对象。"""

    code: str = Field(description="稳定小写错误码")
    message: str = Field(description="简洁可读信息")


class UnifiedResponse(BaseModel):
    """所有阶段 1 API 响应的统一结构。"""

    success: bool = Field(default=True, description="请求是否成功")
    data: Any = Field(default=None, description="业务数据，失败时为 null")
    error: ErrorBody | None = Field(default=None, description="错误信息，成功时为 null")
    request_id: str = Field(description="本次请求的 UUID")


def error_code_for_status(status_code: int) -> str:
    """把 HTTP 状态码映射为稳定小写错误码。"""
    return _STATUS_CODE_MAP.get(status_code, ERROR_INTERNAL)


def default_message_for_code(code: str) -> str:
    """返回错误码对应的默认可读消息。"""
    return _DEFAULT_MESSAGES.get(code, _INTERNAL_SAFE_MESSAGE)


def internal_safe_message() -> str:
    """内部错误对客户端暴露的安全消息。"""
    return _INTERNAL_SAFE_MESSAGE
