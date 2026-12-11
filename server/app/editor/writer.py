"""EPUB 写回：只重写变更条目、mimetype 规范、原子写、覆盖前备份。

设计要点（PRD §6.7 / FR-E）：
- 新建临时 zip，`mimetype` 必须是第一个条目且 STORED 不压缩（OCF 规范）；
- 按原条目顺序写回，未改动条目按原压缩类型复制（STORED 图片直拷不重压）；
- 用户提交的条目名一律经 security.validate_entry_name 校验，拒绝 zip slip；
- 变更内容支持文本（content）与二进制（contentBase64，封面图片等）；
- 写临时文件 -> testzip 校验 -> os.replace 原子替换；
- overwrite 模式先复制原文件为 `*.bak` 再替换。
"""

from __future__ import annotations

import base64
import os
import shutil
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from app.editor.errors import EditorError
from app.editor.session import OpenedBook
from app.parsers.base import ParseError
from app.parsers.epub.constants import EPUB_MIMETYPE
from app.parsers.epub.security import validate_entry_name


def _clone_info(info: zipfile.ZipInfo) -> zipfile.ZipInfo:
    clone = zipfile.ZipInfo(info.filename, date_time=info.date_time)
    clone.compress_type = info.compress_type
    clone.external_attr = info.external_attr
    clone.internal_attr = info.internal_attr
    clone.create_system = info.create_system
    return clone


def _payload(change: dict, original: bytes | None) -> bytes:
    b64 = change.get("contentBase64")
    if b64 is not None:
        try:
            return base64.b64decode(b64)
        except Exception:
            raise EditorError("E_SAVE_FAILED", "contentBase64 解码失败", 400)
    content = change.get("content")
    if content is not None:
        return content.encode("utf-8")
    if original is not None:
        return original
    return b""


def _ensure_writable(directory: Path) -> None:
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise EditorError("E_PATH_NOT_WRITABLE", f"目标目录不可写：{error}", 403)
    probe = directory / f".fnmmeb_probe_{uuid.uuid4().hex}"
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        raise EditorError("E_PATH_NOT_WRITABLE", "目标目录不可写", 403)


def _copy_target(source: Path) -> Path:
    base = source.with_name(f"{source.stem}(编辑){source.suffix}")
    if not base.exists():
        return base
    index = 2
    while True:
        candidate = source.with_name(f"{source.stem}(编辑{index}){source.suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def save_book(
    book: OpenedBook,
    mode: str,
    changes: list[dict],
    target_path: str | None = None,
) -> dict[str, object]:
    source = book.source_path

    change_map: dict[str, dict] = {}
    for change in changes:
        raw_path = (change.get("path") or "").replace("\\", "/").lstrip("/")
        if not raw_path:
            raise EditorError("E_SAVE_FAILED", "变更缺少 path", 400)
        try:
            validate_entry_name(raw_path)
        except ParseError:
            raise EditorError("E_PATH_FORBIDDEN", f"非法条目路径：{raw_path}", 400)
        change_map[raw_path] = change

    if mode == "copy":
        target = Path(target_path).expanduser() if target_path else _copy_target(source)
    elif mode == "overwrite":
        target = Path(target_path).expanduser() if target_path else source
    else:
        raise EditorError("E_SAVE_FAILED", f"未知保存模式：{mode}", 400)

    _ensure_writable(target.parent)

    timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    tmp = target.parent / f".fnmmeb_{uuid.uuid4().hex}.tmp"
    written: set[str] = set()
    try:
        with zipfile.ZipFile(source, "r") as zin, zipfile.ZipFile(
            tmp, "w", zipfile.ZIP_DEFLATED
        ) as zout:
            # OCF: mimetype 第一且 STORED
            zout.writestr(zipfile.ZipInfo("mimetype"), EPUB_MIMETYPE, compress_type=zipfile.ZIP_STORED)

            for info in zin.infolist():
                name = info.filename
                if name == "mimetype":
                    continue
                change = change_map.get(name)
                if change is not None:
                    if change.get("deleted"):
                        continue
                    zout.writestr(_clone_info(info), _payload(change, zin.read(name)))
                    written.add(name)
                else:
                    zout.writestr(_clone_info(info), zin.read(name))
                    written.add(name)

            # 新增条目（原包中不存在的路径）
            for path, change in change_map.items():
                if path in written or change.get("deleted"):
                    continue
                if change.get("content") is None and change.get("contentBase64") is None:
                    continue
                new_info = zipfile.ZipInfo(path)
                new_info.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(new_info, _payload(change, None))
                written.add(path)

        with zipfile.ZipFile(tmp, "r") as check:
            bad = check.testzip()
            if bad is not None:
                raise EditorError("E_SAVE_FAILED", f"保存后校验失败：{bad}", 500)

        backup: Path | None = None
        if mode == "overwrite":
            backup = source.with_name(f"{source.stem}.{timestamp}{source.suffix}.bak")
            shutil.copy2(source, backup)

        os.replace(tmp, target)
        return {
            "savedPath": str(target),
            "mode": mode,
            "backupPath": str(backup) if backup else None,
            "changedCount": len(change_map),
            "entryCount": len(written) + 1,
        }
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
