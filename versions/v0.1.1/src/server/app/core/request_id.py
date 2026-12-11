"""请求 ID 生成与传播。

- 每个请求生成 UUID4 request_id；
- 若客户端/网关已提供合法 X-Request-ID，则沿用（便于跨层追踪）；
- 响应写入 X-Request-ID 头，并写入日志上下文。
"""

from __future__ import annotations

import uuid

from app.core.constants import REQUEST_ID_HEADER

# request_id 长度上限：沿用外部 ID 时防止头部过大
_MAX_EXTERNAL_ID_LENGTH = 128

# 允许沿用的外部 ID 字符集（字母数字、连字符、下划线）
_ALLOWED_ID_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)


def generate_request_id() -> str:
    """生成新的请求 ID（UUID4 字符串）。"""
    return str(uuid.uuid4())


def normalize_external_request_id(value: str | None) -> str | None:
    """校验外部提供的请求 ID，合法则返回，否则返回 None。"""
    if not value:
        return None
    stripped = value.strip()
    if not stripped or len(stripped) > _MAX_EXTERNAL_ID_LENGTH:
        return None
    if any(ch not in _ALLOWED_ID_CHARS for ch in stripped):
        return None
    return stripped


def resolve_request_id(incoming_header: str | None) -> str:
    """解析请求 ID：优先沿用合法外部 ID，否则生成 UUID。"""
    external = normalize_external_request_id(incoming_header)
    return external if external is not None else generate_request_id()


__all__ = [
    "REQUEST_ID_HEADER",
    "generate_request_id",
    "normalize_external_request_id",
    "resolve_request_id",
]
