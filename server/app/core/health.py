"""健康检查端点（无数据库依赖，编辑器不需要 SQLite）。"""

from __future__ import annotations

from fastapi import Request

from app.core.constants import APP_NAME, APP_VERSION
from app.core.responses import success_payload


def health_data(env: dict[str, str] | None = None) -> dict[str, object]:
    return {"service": APP_NAME, "status": "ok", "version": APP_VERSION}


async def get_health(request: Request) -> dict[str, object]:
    request_id = getattr(request.state, "request_id", None) or ""
    env = getattr(request.app.state, "health_env", None)
    return success_payload(health_data(env), request_id)
