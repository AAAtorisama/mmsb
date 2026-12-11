"""OPF 元数据与封面编辑（lxml，命名空间不敏感定位）。

复用书阁的打开解析得到结构；这里只做「生成新的 OPF 文本」，变更仍走统一 save 写回。
"""

from __future__ import annotations

import posixpath

from lxml import etree

DC_NS = "http://purl.org/dc/elements/1.1/"
OPF_NS = "http://www.idpf.org/2007/opf"


def _parse(opf_text: str) -> etree._Element:
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    return etree.fromstring(opf_text.encode("utf-8"), parser)


def _ns(root: etree._Element) -> str:
    tag = root.tag
    if isinstance(tag, str) and tag.startswith("{"):
        return tag[1:tag.index("}")]
    return ""


def _serialize(root: etree._Element) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + etree.tostring(root, encoding="unicode")


def _opf_tag(ns: str, local: str) -> str:
    return f"{{{ns}}}{local}" if ns else local


def _find(meta: etree._Element, local: str):
    for el in meta.findall("{*}" + local):
        return el
    return None


def update_metadata(
    opf_text: str,
    *,
    title: str | None = None,
    authors: list[str] | None = None,
    language: str | None = None,
    description: str | None = None,
) -> str:
    root = _parse(opf_text)
    meta = root.find("{*}metadata")
    if meta is None:
        raise ValueError("OPF 缺少 metadata 元素")

    if title is not None:
        el = _find(meta, "title")
        if el is None:
            el = etree.SubElement(meta, f"{{{DC_NS}}}title")
        el.text = title

    if language is not None:
        el = _find(meta, "language")
        if el is None:
            el = etree.SubElement(meta, f"{{{DC_NS}}}language")
        el.text = language

    if description is not None:
        el = _find(meta, "description")
        if el is None:
            el = etree.SubElement(meta, f"{{{DC_NS}}}description")
        el.text = description

    if authors is not None:
        for existing in meta.findall(f"{{{DC_NS}}}creator") + [
            e for e in meta.findall("{*}creator") if e.tag != f"{{{DC_NS}}}creator"
        ]:
            meta.remove(existing)
        for author in authors:
            if author is None:
                continue
            el = etree.SubElement(meta, f"{{{DC_NS}}}creator")
            el.text = author

    return _serialize(root)


def update_cover(opf_text: str, cover_href_rel: str, media_type: str, cover_id: str = "cover-image") -> str:
    root = _parse(opf_text)
    ns = _ns(root)
    manifest = root.find("{*}manifest")
    meta = root.find("{*}metadata")
    if manifest is None or meta is None:
        raise ValueError("OPF 缺少 manifest 或 metadata")

    # 清除其它条目的 cover-image 标记
    for item in manifest.findall("{*}item"):
        props = (item.get("properties") or "").split()
        if "cover-image" in props:
            props = [p for p in props if p != "cover-image"]
            item.set("properties", " ".join(props))

    # 新增/更新封面条目
    item = manifest.find(f'{{*}}item[@id="{cover_id}"]')
    if item is None:
        item = etree.SubElement(manifest, _opf_tag(ns, "item"))
        item.set("id", cover_id)
    item.set("href", cover_href_rel)
    item.set("media-type", media_type)
    item.set("properties", "cover-image")

    # <meta name="cover" content="cover-image"/>（EPUB2 兼容）
    for m in meta.findall("{*}meta"):
        if (m.get("name") or "") == "cover":
            meta.remove(m)
    m = etree.SubElement(meta, _opf_tag(ns, "meta"))
    m.set("name", "cover")
    m.set("content", cover_id)

    # guide reference type=cover（若存在 guide）
    guide = root.find("{*}guide")
    if guide is not None:
        updated = False
        for ref in guide.findall("{*}reference"):
            if (ref.get("type") or "").lower() in ("cover", "other.ms-coverimage-standard"):
                ref.set("href", cover_href_rel)
                updated = True
        if not updated:
            ref = etree.SubElement(guide, _opf_tag(ns, "reference"))
            ref.set("type", "cover")
            ref.set("title", "Cover")
            ref.set("href", cover_href_rel)

    return _serialize(root)


def cover_entry_path(opf_dir: str, ext: str) -> str:
    ext = ext.lower().lstrip(".")
    name = f"cover_{__import__('uuid').uuid4().hex[:8]}.{ext}"
    return posixpath.join(opf_dir, "images", name) if opf_dir else posixpath.join("images", name)


MEDIA_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "svg": "image/svg+xml",
}
