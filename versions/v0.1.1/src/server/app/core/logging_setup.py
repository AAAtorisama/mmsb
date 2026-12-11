"""日志配置。

阶段 1 只输出最小化结构化日志：
- INFO 级记录请求结束（方法、路径、状态码、request_id）；
- ERROR 级记录未捕获异常（request_id + 异常类型），不打堆栈到响应。
- 不得输出 OAuth Token、完整小说正文或敏感路径内容（契约要求）。
"""

from __future__ import annotations

import logging
import sys


def configure_logging(level: int = logging.INFO) -> None:
    """配置根日志：精简格式，输出到 stderr。"""
    root = logging.getLogger()
    root.setLevel(level)
    # 清除可能存在的重复处理器（应用工厂多次调用时避免重复日志行）
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    root.addHandler(handler)


def request_log_extra(request_id: str) -> dict[str, str]:
    """构造日志附加字段：request_id。"""
    return {"request_id": request_id}
