"""响应构造工具：统一成功/失败负载与 request_id。

所有阶段 1 API 响应都通过本模块构造，保证：
- 字段固定为 success / data / error / request_id；
- 每个响应携带非空 request_id；
- 成功时 error=null，失败时 data=null。
"""

from __future__ import annotations

from typing import Any

from app.core.constants import REQUEST_ID_HEADER
from app.core.errors import ErrorBody, UnifiedResponse


def success_payload(data: Any, request_id: str) -> dict[str, Any]:
    """构造成功响应负载。"""
    return UnifiedResponse(
        success=True, data=data, error=None, request_id=request_id
    ).model_dump()


def error_payload(
    code: str, message: str, request_id: str
) -> dict[str, Any]:
    """构造失败响应负载（data 恒为 null）。"""
    return UnifiedResponse(
        success=False,
        data=None,
        error=ErrorBody(code=code, message=message),
        request_id=request_id,
    ).model_dump()


def with_request_id_header(headers: dict[str, str], request_id: str) -> dict[str, str]:
    """附加 X-Request-ID 响应头。"""
    merged = dict(headers)
    merged[REQUEST_ID_HEADER] = request_id
    return merged
