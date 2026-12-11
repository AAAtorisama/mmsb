"""章节结构操作（M2）：按标题拆分、与下一章合并、调整书脊顺序。

只负责生成变更（文本），最终落盘仍走统一 save（write 只重写变更条目）。
结构改动会同步更新 OPF 的 manifest 与 spine；TOC(nav/NCX) 不在本阶段自动重建（可在目录面板手动编辑）。
"""

from __future__ import annotations

import posixpath
from copy import deepcopy

from lxml import etree

from app.editor import metadata
from app.editor.errors import EditorError
from app.editor.session import OpenedBook, read_entry_text

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


def _local(el) -> str:
    try:
        return etree.QName(el).localname
    except (ValueError, TypeError):
        return ""


def _parse_xhtml(text: str):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
    return etree.fromstring(text.encode("utf-8"), parser)


def _serialize_xhtml(root) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + etree.tostring(root, encoding="unicode", method="xml")


def _body(root):
    return root.find("{*}body")


def _join(opf_dir: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir else posixpath.normpath(href)


def list_headings(book: OpenedBook, path: str) -> list[dict]:
    root = _parse_xhtml(read_entry_text(book, path))
    body = _body(root)
    if body is None:
        return []
    out: list[dict] = []
    idx = 0
    for child in body:
        ln = _local(child)
        if ln in HEADINGS:
            out.append({"index": idx, "level": int(ln[1]), "text": "".join(child.itertext()).strip()})
            idx += 1
    return out


def _unique_path(book: OpenedBook, source_path: str) -> str:
    directory = posixpath.dirname(source_path)
    stem, ext = posixpath.splitext(posixpath.basename(source_path))
    existing = set(book.entry_names)
    n = 2
    while True:
        name = f"{stem}_{n}{ext}"
        candidate = posixpath.join(directory, name) if directory else name
        if candidate not in existing:
            return candidate
        n += 1


def _src_manifest_id(book: OpenedBook, opf_root, path: str) -> str | None:
    manifest = opf_root.find("{*}manifest")
    if manifest is None:
        return None
    for item in manifest.findall("{*}item"):
        href = item.get("href") or ""
        if _join(book.opf_dir, href) == path:
            return item.get("id")
    return None


def _add_manifest_item(manifest, ns: str, item_id: str, href: str, media_type: str) -> None:
    tag = f"{{{ns}}}item" if ns else "item"
    item = etree.SubElement(manifest, tag)
    item.set("id", item_id)
    item.set("href", href)
    item.set("media-type", media_type)


def split_chapter(book: OpenedBook, path: str, heading_index: int) -> dict:
    source_text = read_entry_text(book, path)
    opf_text = read_entry_text(book, book.opf_path)

    root1 = _parse_xhtml(source_text)
    body1 = _body(root1)
    if body1 is None:
        raise EditorError("E_SPLIT", "当前文件没有 body，无法拆分", 400)
    children = list(body1)
    heading_positions = [i for i, c in enumerate(children) if _local(c) in HEADINGS]
    if heading_index < 0 or heading_index >= len(heading_positions):
        raise EditorError("E_SPLIT", "拆分位置无效（请选择一个标题）", 400)
    split_idx = heading_positions[heading_index]
    if split_idx == 0:
        raise EditorError("E_SPLIT", "不能在章节开头拆分，请选择更靠后的标题", 400)

    root2 = deepcopy(root1)
    body2 = _body(root2)
    for c in list(body2)[:split_idx]:
        body2.remove(c)
    for c in children[split_idx:]:
        body1.remove(c)

    part1 = _serialize_xhtml(root1)
    part2 = _serialize_xhtml(root2)
    new_path = _unique_path(book, path)

    # 更新 OPF：新增 manifest 条目 + 在源 itemref 之后插入 spine
    opf_root = metadata._parse(opf_text)
    ns = metadata._ns(opf_root)
    manifest = opf_root.find("{*}manifest")
    spine = opf_root.find("{*}spine")
    if manifest is None or spine is None:
        raise EditorError("E_SPLIT", "OPF 结构异常，无法拆分", 400)
    src_id = _src_manifest_id(book, opf_root, path)
    if not src_id:
        raise EditorError("E_SPLIT", "未在 manifest 中找到当前章节", 400)
    new_id = "sec_" + posixpath.splitext(posixpath.basename(new_path))[0].replace("-", "_")
    existing_ids = {i.get("id") for i in manifest.findall("{*}item")}
    base_id = new_id
    k = 2
    while new_id in existing_ids:
        new_id = f"{base_id}_{k}"
        k += 1
    href_rel = posixpath.relpath(new_path, book.opf_dir) if book.opf_dir else new_path
    _add_manifest_item(manifest, ns, new_id, href_rel, "application/xhtml+xml")

    tag = f"{{{ns}}}itemref" if ns else "itemref"
    new_ref = etree.Element(tag)
    new_ref.set("idref", new_id)
    for ref in list(spine):
        if _local(ref) == "itemref" and ref.get("idref") == src_id:
            ref.addnext(new_ref)
            break
    else:
        spine.append(new_ref)

    new_opf = metadata._serialize(opf_root)
    return {
        "changes": [
            {"path": path, "content": part1},
            {"path": new_path, "content": part2},
            {"path": book.opf_path, "content": new_opf},
        ],
        "newPath": new_path,
    }


def merge_with_next(book: OpenedBook, path: str) -> dict:
    spine_paths = [s.path for s in book.spine]
    if path not in spine_paths:
        raise EditorError("E_MERGE", "当前文件不在书脊中，无法合并", 400)
    i = spine_paths.index(path)
    if i >= len(spine_paths) - 1:
        raise EditorError("E_MERGE", "已经是最后一章，没有下一章可合并", 400)
    next_path = spine_paths[i + 1]

    root1 = _parse_xhtml(read_entry_text(book, path))
    root2 = _parse_xhtml(read_entry_text(book, next_path))
    body1 = _body(root1)
    body2 = _body(root2)
    if body1 is None or body2 is None:
        raise EditorError("E_MERGE", "章节缺少 body，无法合并", 400)
    for child in list(body2):
        body1.append(deepcopy(child))
    merged = _serialize_xhtml(root1)

    opf_text = read_entry_text(book, book.opf_path)
    opf_root = metadata._parse(opf_text)
    manifest = opf_root.find("{*}manifest")
    spine = opf_root.find("{*}spine")
    next_id = _src_manifest_id(book, opf_root, next_path)
    if manifest is not None:
        for item in list(manifest.findall("{*}item")):
            if (item.get("id") == next_id) or (_join(book.opf_dir, item.get("href") or "") == next_path):
                manifest.remove(item)
    if spine is not None:
        for ref in list(spine):
            if _local(ref) == "itemref" and ref.get("idref") == next_id:
                spine.remove(ref)
    new_opf = metadata._serialize(opf_root)

    return {
        "changes": [
            {"path": path, "content": merged},
            {"path": next_path, "deleted": True},
            {"path": book.opf_path, "content": new_opf},
        ],
        "removedPath": next_path,
    }


def reorder_spine(book: OpenedBook, order: list[str]) -> dict:
    opf_text = read_entry_text(book, book.opf_path)
    opf_root = metadata._parse(opf_text)
    ns = metadata._ns(opf_root)
    manifest = opf_root.find("{*}manifest")
    spine = opf_root.find("{*}spine")
    if manifest is None or spine is None:
        raise EditorError("E_REORDER", "OPF 结构异常", 400)
    id_to_path = {}
    for item in manifest.findall("{*}item"):
        id_to_path[item.get("id")] = _join(book.opf_dir, item.get("href") or "")
    refs = [r for r in list(spine) if _local(r) == "itemref"]
    path_to_ref = {id_to_path.get(r.get("idref")): r for r in refs}

    desired = [p for p in order if p in path_to_ref]
    if not desired:
        raise EditorError("E_REORDER", "顺序列表无效", 400)
    remaining = [r for r in refs if id_to_path.get(r.get("idref")) not in desired]
    for r in refs:
        spine.remove(r)
    for p in desired:
        spine.append(path_to_ref[p])
    for r in remaining:
        spine.append(r)

    new_opf = metadata._serialize(opf_root)
    return {"changes": [{"path": book.opf_path, "content": new_opf}]}
