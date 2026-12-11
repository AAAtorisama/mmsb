"""打开会话：解析 EPUB 结构、按需读取条目、内存会话表。

复用书阁 parsers/epub 的解析与安全内核：
- locate_opf / read_opf：container.xml、OPF、manifest、spine、导航与元数据；
- ExpansionBudget：解压预算，防 zip bomb；
- security.validate_entry_name：校验用户提交的条目名（写回前）。
"""

from __future__ import annotations

import threading
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.editor.errors import EditorError
from app.parsers.base import ParseError
from app.parsers.epub.constants import EPUB_XML_MAX_BYTES
from app.parsers.epub.security import ExpansionBudget
from app.parsers.epub.structure import OpfStructure, join_package_path, locate_opf, read_opf
from app.parsers.limits import DEFAULT_LIMITS, ResourceLimits


@dataclass
class SpineItem:
    id: str
    href: str
    path: str
    media_type: str

    def as_dict(self) -> dict[str, str]:
        return {"id": self.id, "href": self.href, "path": self.path, "mediaType": self.media_type}


@dataclass
class ResourceItem:
    id: str
    href: str
    path: str
    media_type: str
    properties: str

    def as_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "href": self.href,
            "path": self.path,
            "mediaType": self.media_type,
            "properties": self.properties,
        }


@dataclass
class OpenedBook:
    book_id: str
    source_path: Path
    version: str
    opf_path: str
    opf_dir: str
    title: str | None
    authors: tuple[str, ...]
    description: str | None
    subjects: tuple[str, ...]
    navigation_path: str | None
    cover_path: str | None
    spine: list[SpineItem]
    resources: list[ResourceItem]
    entry_names: list[str]
    created_at: float

    def to_summary(self) -> dict[str, object]:
        return {
            "bookId": self.book_id,
            "path": str(self.source_path),
            "fileName": self.source_path.name,
            "version": self.version,
            "opfPath": self.opf_path,
            "navigationPath": self.navigation_path,
            "coverPath": self.cover_path,
            "metadata": {
                "title": self.title,
                "authors": list(self.authors),
                "description": self.description,
                "subjects": list(self.subjects),
            },
            "spine": [s.as_dict() for s in self.spine],
            "resources": [r.as_dict() for r in self.resources],
        }


_SESSIONS: dict[str, OpenedBook] = {}
_LOCK = threading.Lock()


def _resolve_cover_path(structure: OpfStructure) -> str | None:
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
    try:
        return join_package_path(structure.opf_dir, candidates[0])
    except ParseError:
        return None


def open_book(path: str, limits: ResourceLimits = DEFAULT_LIMITS) -> OpenedBook:
    source = Path(path)
    if not source.exists() or not source.is_file():
        raise EditorError("E_PATH_FORBIDDEN", "文件不存在或不可访问", 404)
    if source.suffix.lower() != ".epub":
        raise EditorError("E_EPUB_INVALID", "仅支持 .epub 文件", 400)
    try:
        limits.validate_source_size(source, "epub")
    except ParseError as error:
        raise EditorError("E_EPUB_UNSAFE", error.message, 400)

    try:
        with zipfile.ZipFile(source, "r") as archive:
            budget = ExpansionBudget(limits)
            deadline = time.monotonic() + limits.epub_parse_seconds
            opf_path = locate_opf(archive, budget, deadline)
            structure = read_opf(archive, opf_path, budget, deadline, EPUB_XML_MAX_BYTES)
            entry_names = archive.namelist()
    except ParseError as error:
        code = "E_EPUB_UNSAFE" if "SUSPICIOUS" in error.code.value.upper() or "LIMIT" in error.code.value.upper() else "E_EPUB_INVALID"
        raise EditorError(code, error.message, 400)
    except (zipfile.BadZipFile, OSError, KeyError):
        raise EditorError("E_EPUB_INVALID", "无法读取 EPUB（文件损坏或不是 ZIP）", 400)

    spine: list[SpineItem] = []
    for idref in structure.spine:
        item = structure.manifest.get(idref)
        if item is None:
            continue
        try:
            item_path = join_package_path(structure.opf_dir, item["href"])
        except ParseError:
            continue
        spine.append(SpineItem(id=idref, href=item["href"], path=item_path, media_type=item.get("media_type", "")))

    resources: list[ResourceItem] = []
    for rid, item in structure.manifest.items():
        try:
            item_path = join_package_path(structure.opf_dir, item["href"])
        except ParseError:
            continue
        resources.append(
            ResourceItem(
                id=rid,
                href=item["href"],
                path=item_path,
                media_type=item.get("media_type", ""),
                properties=item.get("properties", ""),
            )
        )

    book = OpenedBook(
        book_id=uuid.uuid4().hex,
        source_path=source,
        version=structure.version,
        opf_path=structure.opf_path,
        opf_dir=structure.opf_dir,
        title=structure.title,
        authors=structure.authors,
        description=structure.description,
        subjects=structure.subjects,
        navigation_path=structure.navigation_path,
        cover_path=_resolve_cover_path(structure),
        spine=spine,
        resources=resources,
        entry_names=list(entry_names),
        created_at=time.time(),
    )
    with _LOCK:
        _SESSIONS[book.book_id] = book
    return book


def get_book(book_id: str) -> OpenedBook:
    with _LOCK:
        book = _SESSIONS.get(book_id)
    if book is None:
        raise EditorError("E_SESSION_GONE", "编辑会话不存在或已关闭", 404)
    return book


def close_book(book_id: str) -> None:
    with _LOCK:
        _SESSIONS.pop(book_id, None)


def _ensure_entry(book: OpenedBook, path: str) -> str:
    normalized = path.replace("\\", "/").lstrip("/")
    if normalized not in book.entry_names:
        raise EditorError("E_PATH_FORBIDDEN", f"条目不存在：{path}", 404)
    return normalized


def read_entry_bytes(book: OpenedBook, path: str) -> bytes:
    entry = _ensure_entry(book, path)
    with zipfile.ZipFile(book.source_path, "r") as archive:
        return archive.read(entry)


def read_entry_text(book: OpenedBook, path: str) -> str:
    data = read_entry_bytes(book, path)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")


def read_entries_bytes(book: OpenedBook, paths: list[str]) -> dict[str, bytes]:
    """一次打开 zip 批量读取多个条目（搜索/批量处理用，避免逐条重开 zip）。"""
    result: dict[str, bytes] = {}
    names = set(book.entry_names)
    with zipfile.ZipFile(book.source_path, "r") as archive:
        for path in paths:
            if path in names:
                result[path] = archive.read(path)
    return result
