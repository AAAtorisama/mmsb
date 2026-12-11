"""编辑器统一错误类型：携带稳定错误码与 HTTP 状态。"""

from __future__ import annotations


class EditorError(Exception):
    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
