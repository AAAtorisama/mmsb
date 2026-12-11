"""咩咩书编 FastAPI 应用入口（ASGI: app.main:app）。

精简版：无数据库、无书库；仅编辑器 API + 同源静态前端 + 健康检查。
API 同时注册在 /api/v1 与 /app/fnmmeb/api/v1（统一网关原样转发，不去前缀）。
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.editor import router as editor_router
from app.core.constants import GATEWAY_PREFIX
from app.core.exception_handlers import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.health import get_health
from app.core.logging_setup import configure_logging
from app.core.middleware import RequestIDMiddleware


def create_app(*, static_dir: str | None = None, env: dict[str, str] | None = None) -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="咩咩书编",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False, "auto_configure": False},
    )

    app.state.health_env = dict(env) if env is not None else None
    app.add_middleware(RequestIDMiddleware)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    for api_prefix in ("/api/v1", f"{GATEWAY_PREFIX}/api/v1"):
        app.include_router(editor_router, prefix=api_prefix)

    app.add_api_route("/health", get_health, methods=["GET"], include_in_schema=False)
    app.add_api_route(f"{GATEWAY_PREFIX}/health", get_health, methods=["GET"], include_in_schema=False)

    resolved_static = _resolve_static_dir(static_dir, env)
    _register_static(app, resolved_static)

    return app


def _resolve_static_dir(static_dir: str | None, env: dict[str, str] | None) -> str | None:
    if static_dir is not None:
        return static_dir
    from app.core.config import static_dir_from_env

    return static_dir_from_env(env)


def _find_index(static_dir: str | None) -> str | None:
    if not static_dir:
        return None
    index_path = os.path.join(static_dir, "index.html")
    return index_path if os.path.isfile(index_path) else None


def _register_static(app: FastAPI, static_dir: str | None) -> None:
    index_path = _find_index(static_dir)
    if index_path is None:
        return

    def _index() -> FileResponse:
        return FileResponse(index_path, media_type="text/html")

    for route in ("/", GATEWAY_PREFIX, f"{GATEWAY_PREFIX}/"):
        app.get(route, include_in_schema=False)(_index)

    from starlette.staticfiles import StaticFiles

    assets_dir = os.path.join(static_dir, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
        app.mount(f"{GATEWAY_PREFIX}/assets", StaticFiles(directory=assets_dir), name="gateway-assets")


app = create_app()
