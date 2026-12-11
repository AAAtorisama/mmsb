"""EPUB 解析统一入口：结构、元数据、封面与安全预算。"""

from __future__ import annotations

import time
import zipfile
from pathlib import Path

from app.parsers.base import CoverData, ParsedBook, ParseError, ParseErrorCode
from app.parsers.epub.constants import (
    EPUB_COVER_HEAD_BYTES,
    EPUB_COVER_MAX_BYTES,
    EPUB_XML_MAX_BYTES,
)
from app.parsers.epub.security import (
    ExpansionBudget,
    inspect_zip,
    probe_image_dimensions,
    read_entry_bytes,
    read_entry_head,
)
from app.parsers.epub.structure import (
    OpfStructure,
    join_package_path,
    locate_opf,
    read_opf,
)
from app.parsers.limits import DEFAULT_LIMITS, ResourceLimits


def parse_epub(path: str | Path, *, limits: ResourceLimits = DEFAULT_LIMITS, deadline: float | None = None) -> ParsedBook:
    source = Path(path)
    limits.validate_source_size(source, "epub")
    actual_deadline = deadline if deadline is not None else time.monotonic() + limits.epub_parse_seconds
    archive = inspect_zip(source, limits, actual_deadline)
    try:
        budget = ExpansionBudget(limits)
        opf_path = locate_opf(archive, budget, actual_deadline)
        structure = read_opf(archive, opf_path, budget, actual_deadline, EPUB_XML_MAX_BYTES)
        cover = _extract_cover(archive, structure, budget, actual_deadline, limits)
        author = "、".join(structure.authors) or None
        return ParsedBook(
            title=source.stem,
            format="epub",
            author_raw=author,
            description=structure.description,
            tags=structure.subjects,
            cover=cover,
        )
    finally:
        archive.close()


def _extract_cover(
    archive: zipfile.ZipFile,
    structure: OpfStructure,
    budget: ExpansionBudget,
    deadline: float,
    limits: ResourceLimits,
) -> CoverData | None:
    href = _cover_href(structure)
    if href is None:
        return None
    try:
        head = read_entry_head(archive, href, EPUB_COVER_HEAD_BYTES, budget=budget, deadline=deadline)
        dimensions = probe_image_dimensions(head)
        if dimensions is None:
            return None
        limits.validate_image(dimensions.width, dimensions.height)
        info = archive.getinfo(href)
        if info.file_size > EPUB_COVER_MAX_BYTES:
            return None
        content = read_entry_bytes(
            archive,
            href,
            budget=budget,
            deadline=deadline,
            max_bytes=EPUB_COVER_MAX_BYTES,
        )
        media_type = _cover_mime_type(structure, href)
        return CoverData(content=content, mime_type=media_type)
    except ParseError as error:
        if error.code in (ParseErrorCode.RESOURCE_LIMIT, ParseErrorCode.UNSUPPORTED):
            return None
        raise
    except (KeyError, OSError, ValueError, zipfile.BadZipFile):
        # 缺失/损坏封面是单书可降级异常，不阻塞正文和元数据。
        return None


def _cover_href(structure: OpfStructure) -> str | None:
    candidates: list[str] = []
    if structure.metadata_cover_id:
        item = structure.manifest.get(structure.metadata_cover_id)
        if item:
            candidates.append(item["href"])
    for item in structure.manifest.values():
        if "cover-image" in item.get("properties", ""):
            candidates.append(item["href"])
    if structure.guide_cover_href:
        candidates.append(structure.guide_cover_href)
    if not candidates:
        return None
    return join_package_path(structure.opf_dir, candidates[0])


def _cover_mime_type(structure: OpfStructure, href: str) -> str:
    for item in structure.manifest.values():
        if join_package_path(structure.opf_dir, item["href"]) == href:
            return item.get("media_type") or "application/octet-stream"
    return "application/octet-stream"
