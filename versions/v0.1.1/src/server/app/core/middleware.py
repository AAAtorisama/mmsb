"""请求 ID 中间件。

- 每个请求解析/生成 request_id；
- 写入 X-Request-ID 响应头；
- 记录最小化访问日志（不含查询串等敏感内容）。
"""

from __future__ import annotations

import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.constants import REQUEST_ID_HEADER
from app.core.request_id import resolve_request_id

logger = logging.getLogger("fnmmeb.access")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """为每个请求附加 request_id 并写入响应头。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # 未捕获异常交由 exception handler 统一包装；
            # 此处只保证日志关联 request_id，不向客户端暴露细节。
            logger.exception(
                "unhandled exception method=%s path=%s request_id=%s",
                request.method,
                request.url.path,
                request_id,
            )
            raise
        duration_ms = (time.perf_counter() - started) * 1000.0
        response.headers[REQUEST_ID_HEADER] = request_id
        logger.info(
            "request completed method=%s path=%s status=%s duration_ms=%.1f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response
