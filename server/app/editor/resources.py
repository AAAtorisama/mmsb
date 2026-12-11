"""资源管理（图片/字体/其它包内文件）：列出、添加、替换、删除，并同步 OPF manifest。"""

from __future__ import annotations

import posixpath
import re
import uuid
import zipfile

from lxml import etree

from app.editor import metadata
from app.editor.errors import EditorError
from app.editor.session import OpenedBook, read_entry_text

_IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp", "svg", "bmp"}
_FONT_EXT = {"ttf", "otf", "woff", "woff2"}


def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _media_type(ext: str) -> str:
    return metadata.MEDIA_TYPES.get(ext, "application/octet-stream")


def list_resources(book: OpenedBook) -> list[dict]:
    sizes: dict[str, int] = {}
    with zipfile.ZipFile(book.source_path, "r") as archive:
        for info in archive.infolist():
            sizes[info.filename] = info.file_size
    out = []
    for r in book.resources:
        out.append(
            {
                "id": r.id,
                "path": r.path,
                "mediaType": r.media_type,
                "properties": r.properties,
                "size": sizes.get(r.path, 0),
            }
        )
    return out


def _href_for(book: OpenedBook, path: str) -> str:
    return posixpath.relpath(path, book.opf_dir) if book.opf_dir else path


def _unique_id(manifest, base: str) -> str:
    ids = {i.get("id") for i in manifest.findall("{*}item")}
    cand = re.sub(r"[^A-Za-z0-9_]", "_", base) or "res"
    if cand not in ids:
        return cand
    n = 2
    while f"{cand}_{n}" in ids:
        n += 1
    return f"{cand}_{n}"


def _unique_path(book: OpenedBook, directory: str, file_name: str) -> str:
    existing = set(book.entry_names)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", file_name) or "file"
    base, ext = posixpath.splitext(safe)
    directory = directory or ""
    candidate = posixpath.join(directory, safe) if directory else safe
    n = 2
    while candidate in existing:
        candidate = posixpath.join(directory, f"{base}_{n}{ext}") if directory else f"{base}_{n}{ext}"
        n += 1
    return candidate


def add_resource(book: OpenedBook, file_name: str, data_base64: str, media_type: str | None = None) -> dict:
    ext = _ext(file_name)
    if media_type and media_type.startswith("image/"):
        sub = "images"
    elif ext in _IMAGE_EXT:
        sub = "images"
    elif ext in _FONT_EXT:
        sub = "fonts"
    else:
        sub = "misc"
    directory = posixpath.join(book.opf_dir, sub) if book.opf_dir else sub
    new_path = _unique_path(book, directory, file_name)
    mt = media_type or _media_type(ext)

    opf_text = read_entry_text(book, book.opf_path)
    root = metadata._parse(opf_text)
    ns = metadata._ns(root)
    manifest = root.find("{*}manifest")
    if manifest is None:
        raise EditorError("E_EPUB_INVALID", "OPF 缺少 manifest", 400)
    tag = f"{{{ns}}}item" if ns else "item"
    item = etree.SubElement(manifest, tag)
    item.set("id", _unique_id(manifest, "res_" + posixpath.splitext(posixpath.basename(new_path))[0]))
    item.set("href", _href_for(book, new_path))
    item.set("media-type", mt)
    new_opf = metadata._serialize(root)

    return {
        "path": new_path,
        "changes": [
            {"path": new_path, "contentBase64": data_base64},
            {"path": book.opf_path, "content": new_opf},
        ],
    }


def replace_resource(book: OpenedBook, path: str, data_base64: str) -> dict:
    if path not in book.entry_names:
        raise EditorError("E_PATH_FORBIDDEN", f"资源不存在：{path}", 404)
    return {"changes": [{"path": path, "contentBase64": data_base64}]}


def delete_resource(book: OpenedBook, path: str) -> dict:
    if path not in book.entry_names:
        raise EditorError("E_PATH_FORBIDDEN", f"资源不存在：{path}", 404)
    # 不允许删除正文（书脊）或 OPF/导航
    if any(s.path == path for s in book.spine):
        raise EditorError("E_RESOURCE", "不能删除正文章节（请用结构操作）", 400)
    if path in (book.opf_path, book.navigation_path):
        raise EditorError("E_RESOURCE", "不能删除 OPF/导航文件", 400)

    opf_text = read_entry_text(book, book.opf_path)
    root = metadata._parse(opf_text)
    manifest = root.find("{*}manifest")
    removed = False
    if manifest is not None:
        for item in list(manifest.findall("{*}item")):
            if _href_for(book, posixpath.normpath(posixpath.join(book.opf_dir, item.get("href") or ""))) == path or posixpath.normpath(posixpath.join(book.opf_dir, item.get("href") or "")) == path:
                manifest.remove(item)
                removed = True
    new_opf = metadata._serialize(root)
    return {
        "removedFromManifest": removed,
        "changes": [
            {"path": path, "deleted": True},
            {"path": book.opf_path, "content": new_opf},
        ],
    }
