from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.parsers.base import ParseError, ParseErrorCode

MIB = 1024 * 1024
GIB = 1024 * MIB


@dataclass(frozen=True)
class ResourceLimits:
    epub_max_bytes: int = GIB
    epub_expanded_max_bytes: int = 2 * GIB
    zip_max_entries: int = 10_000
    zip_entry_max_bytes: int = 512 * MIB
    zip_max_ratio: float = 200.0
    image_max_pixels: int = 40_000_000
    image_max_edge: int = 12_000
    epub_parse_seconds: int = 120
    txt_max_bytes: int = 256 * MIB
    hash_chunk_bytes: int = MIB
    epub_workers: int = 2
    image_workers: int = 2

    def validate_source_size(self, path: Path, fmt: str) -> None:
        size = path.stat().st_size
        limit = self.epub_max_bytes if fmt.lower() == "epub" else self.txt_max_bytes
        if size > limit:
            raise ParseError(
                ParseErrorCode.RESOURCE_LIMIT,
                f"文件超过 {fmt} 大小上限",
                path,
            )

    def validate_zip_entry(self, name: str, compressed: int, expanded: int) -> None:
        if expanded > self.zip_entry_max_bytes:
            raise ParseError(ParseErrorCode.RESOURCE_LIMIT, "ZIP 条目超过解压大小上限")
        if expanded > 0 and compressed == 0:
            raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, "ZIP 零压缩大小异常")
        if expanded > 0 and expanded / compressed > self.zip_max_ratio:
            raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, "ZIP 压缩比异常")

    def validate_expanded_total(self, total: int) -> None:
        if total > self.epub_expanded_max_bytes:
            raise ParseError(ParseErrorCode.RESOURCE_LIMIT, "EPUB 累计解压大小超限")

    def validate_image(self, width: int, height: int) -> None:
        if width > self.image_max_edge or height > self.image_max_edge:
            raise ParseError(ParseErrorCode.RESOURCE_LIMIT, "图片边长超限")
        if width * height > self.image_max_pixels:
            raise ParseError(ParseErrorCode.RESOURCE_LIMIT, "图片像素总量超限")


DEFAULT_LIMITS = ResourceLimits()
