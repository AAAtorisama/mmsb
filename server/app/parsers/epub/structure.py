"""EPUB 结构检查与 OPF 元数据提取（EPUB 2 / EPUB 3）。

按任务书 7.1 / 7.2 与阶段 3 契约实现：

- 解析前校验 ``META-INF/container.xml``、OPF、manifest、spine 与导航
  （EPUB 2 NCX 或 EPUB 3 ``nav.xhtml``）；
- 元数据只读取标题（仅用于文件名标题回退）、原始作者、简介与 Tag，
  不引入出版社/ISBN/出版日期/语言等业务字段；
- ``dc:subject`` 与 Calibre ``meta name="calibre:tags"`` 平级收集，
  仅去首尾空白与完全重复，不翻译不改写；
- 封面按 manifest ``cover`` id、``properties="cover-image"``（EPUB 3）、
  ``meta name="cover"``（EPUB 2）与 guide reference 多策略识别。
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from dataclasses import dataclass
from defusedxml import ElementTree as ET

from app.parsers.base import ParseError, ParseErrorCode, normalize_tags

from app.parsers.epub.constants import EPUB_XML_MAX_BYTES, SUPPORTED_OPF_VERSIONS
from app.parsers.epub.security import (
    ExpansionBudget,
    parse_xml,
    read_entry_bytes,
    validate_internal_path,
)

CONTAINER_PATH = "META-INF/container.xml"

#: container.xml 中默认根文件路径（OCF 规范 full-path 缺省约定）。
_DEFAULT_ROOTFILE = "OEBPS/content.opf"

_CONT_NS = "urn:oasis:names:tc:opendocument:xmlns:container"
_NCX_MEDIA_TYPE = "application/x-dtbncx+xml"

#: guide reference 常见封面 type 值。
_GUIDE_COVER_TYPES = frozenset({"cover", "other.ms-coverimage-standard"})


def _strip_namespace(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _local_name(element: ET.Element) -> str:
    return _strip_namespace(element.tag)


def _text_of(element: ET.Element) -> str:
    return "".join(element.itertext()).strip()


def _split_calibre_tags(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;|]", text) if part.strip()]


@dataclass
class OpfStructure:
    """从 container.xml 与 OPF 提取的规范化结构信息。"""

    opf_path: str
    version: str
    title: str | None
    authors: tuple[str, ...]
    description: str | None
    subjects: tuple[str, ...]
    calibre_tags: tuple[str, ...]
    manifest: dict[str, dict[str, str]]
    spine: tuple[str, ...]
    guide_cover_href: str | None
    metadata_cover_id: str | None
    navigation_path: str | None
    opf_dir: str


def join_package_path(base_dir: str, href: str) -> str:
    """将 OPF 相对 href 解析为包内路径（URL 已按规范字符解码转义）。

    EPUB href 使用 URL 百分号转义；``urllib.request.url2pathname`` 不适合
    对完整 href 应用，这里用 ``urllib.parse.unquote`` 处理转义序列后再做
    POSIX 规范化，随后仍会经 :func:`validate_internal_path` 安全检查。
    """
    from urllib.parse import unquote

    decoded = unquote(href)
    if not decoded:
        raise ParseError(ParseErrorCode.UNSUPPORTED, "manifest href 为空")
    return posixpath.normpath(posixpath.join(base_dir, decoded)) if base_dir else posixpath.normpath(decoded)


def locate_opf(archive: zipfile.ZipFile, budget: ExpansionBudget, deadline: float | None) -> str:
    """从 container.xml 定位并校验 OPF 路径。

    损坏的 container.xml、缺失的 rootfile 声明与缺失的 OPF 条目都给出
    ``unsupported_or_corrupt_content`` 与可读原因（任务书 7.2）。
    """
    if CONTAINER_PATH not in archive.namelist():
        raise ParseError(
            ParseErrorCode.UNSUPPORTED,
            "EPUB 缺少 META-INF/container.xml，不是合法的 OCF 容器",
        )
    raw = read_entry_bytes(
        archive,
        CONTAINER_PATH,
        budget=budget,
        deadline=deadline,
        max_bytes=EPUB_XML_MAX_BYTES,
    )
    root = parse_xml(raw, "container.xml")
    rootfile_path = None
    for element in root.iter(f"{{{_CONT_NS}}}rootfile"):
        rootfile_path = element.get("full-path") or _DEFAULT_ROOTFILE
        break
    if rootfile_path is None:
        OCF_ROOTFILE_MISSING = True
    else:
        OCF_ROOTFILE_MISSING = False
    if OCF_ROOTFILE_MISSING:
        raise ParseError(ParseErrorCode.UNSUPPORTED, "container.xml 缺少 rootfile 声明，无法定位 OPF")
    return validate_internal_path(rootfile_path, "OPF")


def read_opf(
    archive: zipfile.ZipFile,
    opf_path: str,
    budget: ExpansionBudget,
    deadline: float | None,
    xml_max_bytes: int,
) -> OpfStructure:
    """读取并解析 OPF，产出 manifest/spine/元数据。"""
    if opf_path not in archive.namelist():
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"EPUB 缺少 OPF 文件：{opf_path}")
    raw = read_entry_bytes(
        archive,
        opf_path,
        budget=budget,
        deadline=deadline,
        max_bytes=xml_max_bytes,
    )
    root = parse_xml(raw, "OPF", max_bytes=xml_max_bytes)
    if _strip_namespace(root.tag) != "package":
        raise ParseError(ParseErrorCode.UNSUPPORTED, "OPF 根元素不是 package")
    version = root.get("version") or ""
    if version not in SUPPORTED_OPF_VERSIONS:
        raise ParseError(
            ParseErrorCode.UNSUPPORTED,
            f"不支持的 OPF 版本：{version or '(缺失)'}（仅支持 EPUB 2/3）",
        )
    structure = _parse_opf_elements(root, opf_path)
    if structure.navigation_path not in archive.namelist():
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"EPUB 导航文件不存在：{structure.navigation_path}")
    navigation_raw = read_entry_bytes(
        archive,
        structure.navigation_path,
        budget=budget,
        deadline=deadline,
        max_bytes=xml_max_bytes,
    )
    parse_xml(navigation_raw, "导航目录", max_bytes=xml_max_bytes)
    return structure


def _parse_opf_elements(root: ET.Element, opf_path: str) -> OpfStructure:
    manifest_items: dict[str, dict[str, str]] = {}
    metadata_element: ET.Element | None = None
    spine_itemrefs: list[ET.Element] = []
    guide_cover_href: str | None = None
    package_version = root.get("version") or ""

    for child in root:
        local = _local_name(child)
        if local == "metadata":
            metadata_element = child
        elif local == "manifest":
            for item in child.iter():
                if _local_name(item) != "item":
                    continue
                item_id = item.get("id")
                href = item.get("href") or ""
                if item_id and href:
                    manifest_items[item_id] = {
                        "href": href,
                        "media_type": item.get("media-type") or "",
                        "properties": item.get("properties") or "",
                    }
        elif local == "spine":
            spine_attributes = child.attrib
            for itemref in child:
                if _local_name(itemref) == "itemref":
                    spine_itemrefs.append(itemref)
                elif _local_name(itemref) == "reference":
                    pass
            # guide 位于 package 级而非 spine 内，见下方循环。
            _ = spine_attributes
        else:
            for ref in child.iter():
                if _local_name(ref) == "reference" and ref.get("type", "").lower() in _GUIDE_COVER_TYPES:
                    href = ref.get("href")
                    if href:
                        guide_cover_href = href

    # guide 可作为 package 的子元素出现（EPUB 2 常见）。
    for guide in root:
        if _local_name(guide) == "guide":
            for ref in guide:
                if _local_name(ref) == "reference" and ref.get("type", "").lower() in _GUIDE_COVER_TYPES:
                    href = ref.get("href") or ""
                    if href:
                        guide_cover_href = href

    authors: list[str] = []
    subjects: list[str] = []
    calibre_tags: list[str] = []
    title: str | None = None
    description: str | None = None
    metadata_cover_id: str | None = None

    if metadata_element is not None:
        for element in metadata_element.iter():
            local = _local_name(element)
            text = _text_of(element)
            if local == "title" and title is None:
                title = text or None
            elif local == "creator" and text:
                authors.append(text)
            elif local == "description" and description is None and text:
                description = text
            elif local == "subject" and text:
                subjects.append(text)
            elif local == "meta":
                name = element.get("name") or ""
                if name == "cover":
                    metadata_cover_id = element.get("content")
                elif name == "calibre:tags":
                    calibre_tags.extend(_split_calibre_tags(element.get("content") or text))
                elif name == "calibre:series":
                    # Calibre 系列名平级保存为普通 Tag，不发明层级。
                    series = element.get("content") or text
                    if series:
                        calibre_tags.append(series)

    opf_dir = posixpath.dirname(opf_path)
    spine_ids = tuple(itemref.get("idref") or "" for itemref in spine_itemrefs)
    navigation_path = _resolve_navigation(manifest_items, spine_ids, package_version, opf_dir)

    return OpfStructure(
        opf_path=opf_path,
        version=package_version,
        title=title,
        authors=tuple(authors),
        description=description,
        subjects=normalize_tags(subjects + calibre_tags),
        calibre_tags=tuple(calibre_tags),
        manifest=manifest_items,
        spine=spine_ids,
        guide_cover_href=guide_cover_href,
        metadata_cover_id=metadata_cover_id,
        navigation_path=navigation_path,
        opf_dir=opf_dir,
    )


def _resolve_navigation(
    manifest_items: dict[str, dict[str, str]],
    spine_ids: tuple[str, ...],
    package_version: str,
    opf_dir: str,
) -> str:
    if not manifest_items:
        raise ParseError(ParseErrorCode.UNSUPPORTED, "EPUB 缺少 manifest")
    if not spine_ids:
        raise ParseError(ParseErrorCode.UNSUPPORTED, "EPUB 缺少 spine 阅读顺序")
    candidates: list[str] = []
    for item in manifest_items.values():
        properties = item.get("properties", "")
        media_type = item.get("media_type", "")
        if "nav" in properties or (package_version.startswith("2") and media_type == _NCX_MEDIA_TYPE):
            candidates.append(item["href"])
    if not candidates:
        raise ParseError(ParseErrorCode.UNSUPPORTED, "EPUB 缺少导航目录（NCX/nav.xhtml）")
    return validate_internal_path(join_package_path(opf_dir, candidates[0]), "导航目录")
