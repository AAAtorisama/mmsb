"""Uvicorn Unix Socket 运行入口（生产与本地测试共用）。

契约要求：
- 生产 Socket 为 ${TRIM_APPDEST}/app.sock；
- 不得监听 TCP 端口或 0.0.0.0；
- Uvicorn 单 worker；
- 本地测试可用 FNMMEB_SOCKET_PATH 指定临时 Socket。
"""

from __future__ import annotations

import os

import uvicorn

from app.core.config import SocketSettings, socket_path_from_env
from app.core.constants import APP_NAME
from app.platform.fnos.environment import is_fnos_environment


def resolve_socket_settings(
    env: dict[str, str] | None = None,
) -> SocketSettings:
    """解析 Socket 设置（见 core.config.socket_path_from_env）。"""
    return SocketSettings(socket_path=socket_path_from_env(env))


def build_uvicorn_config(
    socket_path: str,
    app_path: str = "app.main:app",
    log_level: str = "info",
) -> uvicorn.Config:
    """构造仅监听 Unix Socket 的 Uvicorn 配置（单 worker，无 TCP）。"""
    return uvicorn.Config(
        app=app_path,
        uds=socket_path,
        workers=1,
        log_level=log_level,
        # 不提供 host/port：任何 TCP 监听配置都不应出现
    )


def run_server(
    env: dict[str, str] | None = None,
    app_path: str = "app.main:app",
    log_level: str = "info",
) -> None:
    """启动 Uvicorn 服务（仅 Unix Socket）。

    生产入口由 FPK 生命周期脚本调用；本地测试建议直接调用
    build_uvicorn_config 断言配置，不真正启动服务。
    """
    settings = resolve_socket_settings(env)
    # 确保父目录存在并清理过期 Socket 文件（任务书 18.3 start 职责的
    # 服务端部分；完整生命周期由 FPK cmd 脚本负责）
    _ensure_parent_dir(settings.socket_path)
    _remove_stale_socket(settings.socket_path)
    server = uvicorn.Server(build_uvicorn_config(settings.socket_path, app_path, log_level))
    server.run()


def _ensure_parent_dir(socket_path: str) -> None:
    """确保 Socket 父目录存在（仅在路径可用时创建）。"""
    parent = os.path.dirname(socket_path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _remove_stale_socket(socket_path: str) -> None:
    """清除已存在但无监听的过期 Socket 文件。"""
    if os.path.exists(socket_path) and not _is_socket_alive(socket_path):
        os.unlink(socket_path)


def _is_socket_alive(socket_path: str) -> bool:
    """探测 Socket 文件是否为活跃 Unix Socket。

    Windows 本地无 AF_UNIX 时返回 False（视为过期文件，可清理）。
    """
    try:
        import socket as socket_module

        client = socket_module.socket(socket_module.AF_UNIX, socket_module.SOCK_STREAM)
    except (AttributeError, OSError):
        return False
    try:
        client.settimeout(0.5)
        client.connect(socket_path)
        return True
    except OSError:
        return False
    finally:
        client.close()


def describe_runtime() -> dict[str, object]:
    """运行时描述（用于诊断日志，不含安装路径值）。"""
    fnos = is_fnos_environment()
    return {
        "app": APP_NAME,
        "mode": "fnos" if fnos else "local",
        "transport": "unix-socket",
    }


if __name__ == "__main__":
    # 本地/生命周期脚本直接启动：python -m app.platform.fnos.server
    run_server()
