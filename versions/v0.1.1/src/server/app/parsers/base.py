from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class ParseErrorCode(StrEnum):
    RESOURCE_LIMIT = "resource_limit_exceeded"
    SUSPICIOUS_ARCHIVE = "suspicious_archive"
    PARSE_TIMEOUT = "parse_timeout"
    UNSUPPORTED = "unsupported_or_corrupt_content"
    PERMISSION_DENIED = "permission_denied"
    IO_ERROR = "io_error"


@dataclass(frozen=True)
class ParseError(Exception):
    code: ParseErrorCode
    message: str
    path: Path | None = None

    def __str__(self) -> str:
        return f"{self.code.value}: {self.message}"


@dataclass(frozen=True)
class CoverData:
    content: bytes
    mime_type: str


@dataclass(frozen=True)
class ParsedBook:
    title: str
    format: str
    author_raw: str | None = None
    description: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)
    cover: CoverData | None = None
    encoding: str | None = None
    encoding_confidence: float | None = None


def normalize_tags(values: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """仅去首尾空白和完全重复项，保留原始顺序与文字。"""
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = value.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return tuple(result)
