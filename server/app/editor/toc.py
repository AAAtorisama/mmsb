"""解析 EPUB 目录（EPUB3 nav.xhtml 或 EPUB2 NCX）为只读树，供前端展示与定位。"""

from __future__ import annotations

import posixpath
from urllib.parse import unquote
from xml.sax.saxutils import escape

from lxml import etree

from app.editor.errors import EditorError
from app.editor.session import OpenedBook, read_entries_bytes, read_entry_text


def _resolve(base_dir: str, href: str | None) -> str | None:
    if not href:
        return None
    href = unquote(href.split("#")[0])
    return posixpath.normpath(posixpath.join(base_dir, href)) if base_dir else posixpath.normpath(href)


def _local(el) -> str:
    try:
        return etree.QName(el).localname
    except (ValueError, TypeError):
        return ""


def parse_toc(book: OpenedBook) -> dict:
    nav = book.navigation_path
    if not nav:
        return {"path": None, "items": []}
    text = read_entry_text(book, nav)
    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
    root = etree.fromstring(text.encode("utf-8"), parser)
    base_dir = posixpath.dirname(nav)

    if nav.lower().endswith(".ncx") or "ncx" in (_local(root) or "").lower():
        items = _parse_ncx(root, base_dir)
    else:
        items = _parse_nav(root, base_dir)
    return {"path": nav, "items": items}


def _parse_ncx(root, base_dir: str) -> list[dict]:
    nav_map = None
    for el in root.iter():
        if _local(el) == "navMap":
            nav_map = el
            break
    if nav_map is None:
        return []
    return _ncx_points(nav_map, base_dir)


def _ncx_points(parent, base_dir: str) -> list[dict]:
    out: list[dict] = []
    for np in parent:
        if _local(np) != "navPoint":
            continue
        label = ""
        src = ""
        for el in np.iter():
            ln = _local(el)
            if ln == "text" and not label and el.text:
                label = el.text.strip()
            elif ln == "content" and el.get("src"):
                src = el.get("src")
        out.append(
            {
                "title": label,
                "href": src,
                "path": _resolve(base_dir, src),
                "children": _ncx_points(np, base_dir),
            }
        )
    return out


def _parse_nav(root, base_dir: str) -> list[dict]:
    nav_el = None
    for el in root.iter():
        if _local(el) == "nav":
            t = el.get("{http://www.idpf.org/2007/ops}type") or el.get("type") or ""
            if "toc" in t:
                nav_el = el
                break
    if nav_el is None:
        for el in root.iter():
            if _local(el) == "nav":
                nav_el = el
                break
    if nav_el is None:
        return []
    ol = None
    for el in nav_el.iter():
        if _local(el) == "ol":
            ol = el
            break
    if ol is None:
        return []
    return _nav_li(ol, base_dir)


def _nav_li(ol, base_dir: str) -> list[dict]:
    out: list[dict] = []
    for li in ol:
        if _local(li) != "li":
            continue
        a = None
        subol = None
        for el in li:
            ln = _local(el)
            if ln == "a" and a is None:
                a = el
            elif ln == "ol" and subol is None:
                subol = el
        title = (a.text or "").strip() if a is not None else ""
        href = a.get("href") if a is not None else None
        out.append(
            {
                "title": title,
                "href": href,
                "path": _resolve(base_dir, href),
                "children": _nav_li(subol, base_dir) if subol is not None else [],
            }
        )
    return out


def _attr(value: str) -> str:
    return escape(value, {'"': "&quot;"})


def _first_heading_title(text: str, fallback: str) -> str:
    try:
        parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
        root = etree.fromstring(text.encode("utf-8"), parser)
        for el in root.iter():
            if _local(el) in ("h1", "h2", "h3", "h4", "h5", "h6"):
                t = "".join(el.itertext()).strip()
                if t:
                    return t
    except Exception:
        pass
    return fallback


def _build_nav(entries: list[tuple[str, str]]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!DOCTYPE html>",
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">',
        "<head><title>目录</title></head>",
        "<body>",
        '<nav epub:type="toc" id="toc"><h1>目录</h1>',
        "<ol>",
    ]
    for title, href in entries:
        lines.append(f'<li><a href="{_attr(href)}">{escape(title)}</a></li>')
    lines += ["</ol>", "</nav>", "</body>", "</html>"]
    return "\n".join(lines)


def _build_ncx(entries: list[tuple[str, str]], doc_title: str) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">',
        '<head><meta name="dtb:uid" content="fnmmeb-toc"/></head>',
        f"<docTitle><text>{escape(doc_title)}</text></docTitle>",
        "<navMap>",
    ]
    for i, (title, href) in enumerate(entries, 1):
        lines.append(
            f'<navPoint id="navPoint-{i}" playOrder="{i}">'
            f"<navLabel><text>{escape(title)}</text></navLabel>"
            f'<content src="{_attr(href)}"/></navPoint>'
        )
    lines += ["</navMap>", "</ncx>"]
    return "\n".join(lines)


def rebuild_navigation(book: OpenedBook) -> dict:
    """按当前书脊重建目录（nav.xhtml 或 NCX），返回单文件变更。"""
    nav = book.navigation_path
    if not nav:
        raise EditorError("E_TOC", "缺少导航文件，无法重建目录", 400)
    nav_dir = posixpath.dirname(nav)
    spine_paths = [s.path for s in book.spine]
    data = read_entries_bytes(book, spine_paths)
    entries: list[tuple[str, str]] = []
    for s in book.spine:
        raw = data.get(s.path)
        text = raw.decode("utf-8", errors="replace") if raw else ""
        fallback = posixpath.splitext(posixpath.basename(s.path))[0]
        title = _first_heading_title(text, fallback)
        href = posixpath.relpath(s.path, nav_dir) if nav_dir else s.path
        entries.append((title, href))
    if nav.lower().endswith(".ncx"):
        content = _build_ncx(entries, book.title or "目录")
    else:
        content = _build_nav(entries)
    return {"path": nav, "content": content}
