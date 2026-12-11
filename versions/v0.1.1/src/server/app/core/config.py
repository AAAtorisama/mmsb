"""阶段 1 应用配置读取（只读环境变量，不输出其值）。

职责边界（契约“应用与配置”）：
- 生产 Socket 路径来自 TRIM_APPDEST；
- 本地测试可用 FNMMEB_SOCKET_PATH 指定临时 Socket，不得用作生产替代；
- 静态目录来自 FNMMEB_STATIC_DIR，生产对应 ${TRIM_APPDEST}/www。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.core.constants import APP_NAME, APP_VERSION

# fnOS 提供的应用安装目录环境变量（任务书 18.3）
ENV_TRIM_APPDEST = "TRIM_APPDEST"

# 本地测试 Socket 覆盖变量（契约：不得用作生产替代配置）
ENV_FNMMEB_SOCKET_PATH = "FNMMEB_SOCKET_PATH"

# 静态资源目录环境变量（契约“静态页面边界”）
ENV_FNMMEB_STATIC_DIR = "FNMMEB_STATIC_DIR"

# Socket 文件名（任务书 18.2：gatewaySocket 为 app.sock）
SOCKET_FILENAME = "app.sock"

# 静态产物子目录名（生产：${TRIM_APPDEST}/www）
STATIC_DIR_NAME = "www"


class ConfigError(RuntimeError):
    """配置缺失或非法。"""


@dataclass(frozen=True)
class SocketSettings:
    """Uvicorn 监听设置（仅 Unix Socket，无 TCP）。"""

    socket_path: str

    @property
    def uvicorn_config(self) -> dict[str, object]:
        """构造 Uvicorn 配置项：仅 Unix Socket，无 host/port TCP 绑定。"""
        return {"uds": self.socket_path, "workers": 1}


def socket_path_from_env(
    env: dict[str, str] | None = None,
) -> str:
    """解析 Socket 路径。

    优先级：
    1. TRIM_APPDEST 存在（生产）：${TRIM_APPDEST}/app.sock；
    2. FNMMEB_SOCKET_PATH（仅本地测试覆盖）；
    两者都缺失时抛出 ConfigError，禁止静默启动到网关无法发现的临时路径。

    不读取其他环境变量值，也不在异常消息中回显环境变量内容。
    """
    env_map = os.environ if env is None else env
    appdest = env_map.get(ENV_TRIM_APPDEST, "").strip()
    if appdest:
        return _join_unix_path(appdest, SOCKET_FILENAME)
    override = env_map.get(ENV_FNMMEB_SOCKET_PATH, "").strip()
    if override:
        return override
    raise ConfigError("缺少 TRIM_APPDEST；本地测试须显式设置 FNMMEB_SOCKET_PATH")


def static_dir_from_env(
    env: dict[str, str] | None = None,
    require: bool = False,
) -> str | None:
    """解析静态资源目录。

    - FNMMEB_STATIC_DIR 存在时返回其值；
    - 否则若 TRIM_APPDEST 存在（生产）返回 ${TRIM_APPDEST}/www；
    - require=True 且两者都缺失时抛出 ConfigError。
    """
    env_map = os.environ if env is None else env
    static_dir = env_map.get(ENV_FNMMEB_STATIC_DIR, "").strip()
    if static_dir:
        return static_dir
    appdest = env_map.get(ENV_TRIM_APPDEST, "").strip()
    if appdest:
        return _join_unix_path(appdest, STATIC_DIR_NAME)
    if require:
        raise ConfigError("静态资源目录未配置")
    return None


def _join_unix_path(base: str, name: str) -> str:
    """以 POSIX 方式拼接路径（Socket 运行于 Linux fnOS）。"""
    base = base.rstrip("/")
    if not base:
        return f"/{name}"
    return f"{base}/{name}"


def service_identity() -> dict[str, str]:
    """服务标识信息（用于 /health data）。"""
    return {"service": APP_NAME, "version": APP_VERSION}
