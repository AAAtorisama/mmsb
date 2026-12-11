"""fnOS 环境变量读取。

任务书 18.3：脚本与运行时使用 TRIM_APPDEST、TRIM_PKGVAR、TRIM_PKGETC、
TRIM_PKGTMP、TRIM_DATA_ACCESSIBLE_PATHS 等环境变量，不硬编码安装卷路径。

本模块只判断“变量是否存在”，不在日志或响应中回显其值，避免泄露部署细节。
"""

from __future__ import annotations

import os

# fnOS 生命周期环境变量名（只声明名称，不回显值）
ENV_TRIM_APPDEST = "TRIM_APPDEST"
ENV_TRIM_PKGVAR = "TRIM_PKGVAR"
ENV_TRIM_PKGETC = "TRIM_PKGETC"
ENV_TRIM_PKGTMP = "TRIM_PKGTMP"
ENV_TRIM_DATA_ACCESSIBLE_PATHS = "TRIM_DATA_ACCESSIBLE_PATHS"

_ENV_NAMES = (
    ENV_TRIM_APPDEST,
    ENV_TRIM_PKGVAR,
    ENV_TRIM_PKGETC,
    ENV_TRIM_PKGTMP,
    ENV_TRIM_DATA_ACCESSIBLE_PATHS,
)


def env_names() -> tuple[str, ...]:
    """返回本阶段关注的 fnOS 环境变量名列表。"""
    return _ENV_NAMES


def is_fnos_environment(env: dict[str, str] | None = None) -> bool:
    """判断当前是否运行在 fnOS 生命周期环境（TRIM_* 变量存在）。"""
    env_map = os.environ if env is None else env
    return any(name in env_map for name in _ENV_NAMES)


def missing_required_envs(
    required: tuple[str, ...] = (ENV_TRIM_APPDEST,),
    env: dict[str, str] | None = None,
) -> tuple[str, ...]:
    """返回缺失的必需环境变量名（只返回变量名，不含值）。"""
    env_map = os.environ if env is None else env
    return tuple(name for name in required if not env_map.get(name, "").strip())


__all__ = [
    "ENV_TRIM_APPDEST",
    "ENV_TRIM_PKGVAR",
    "ENV_TRIM_PKGETC",
    "ENV_TRIM_PKGTMP",
    "ENV_TRIM_DATA_ACCESSIBLE_PATHS",
    "env_names",
    "is_fnos_environment",
    "missing_required_envs",
]
