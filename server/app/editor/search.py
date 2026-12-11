"""全书查找 / 替换（普通或正则），范围可限定为书脊正文或全部文本资源。"""

from __future__ import annotations

import re

from app.editor.errors import EditorError
from app.editor.session import OpenedBook, read_entries_bytes

TEXTLIKE_SUFFIX = (".xhtml", ".html", ".css", ".opf", ".ncx", ".xml", ".txt", ".svg")


def _is_text(path: str) -> bool:
    return path.lower().endswith(TEXTLIKE_SUFFIX)


def _targets(book: OpenedBook, scope: str) -> list[str]:
    if scope == "all":
        return [r.path for r in book.resources if _is_text(r.path)]
    return [s.path for s in book.spine]


def _compile(query: str, regex: bool, case_sensitive: bool) -> re.Pattern:
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        return re.compile(query if regex else re.escape(query), flags)
    except re.error as error:
        raise EditorError("E_BAD_REGEX", f"正则表达式无效：{error}", 400)


def search(
    book: OpenedBook,
    query: str,
    regex: bool = False,
    case_sensitive: bool = False,
    scope: str = "spine",
    per_file_limit: int = 200,
) -> dict:
    if not query:
        return {"total": 0, "files": []}
    pattern = _compile(query, regex, case_sensitive)
    files: list[dict] = []
    total = 0
    targets = _targets(book, scope)
    data_map = read_entries_bytes(book, targets)
    for path in targets:
        raw = data_map.get(path)
        if raw is None:
            continue
        text = raw.decode("utf-8", errors="replace")
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        total += len(matches)
        snippets = []
        for m in matches[:per_file_limit]:
            start = max(0, m.start() - 30)
            end = min(len(text), m.end() + 30)
            snippets.append({"index": m.start(), "snippet": text[start:end]})
        files.append({"path": path, "count": len(matches), "matches": snippets})
    return {"total": total, "files": files}


def replace(
    book: OpenedBook,
    query: str,
    replacement: str,
    regex: bool = False,
    case_sensitive: bool = False,
    scope: str = "spine",
) -> dict:
    if not query:
        return {"total": 0, "changes": []}
    flags = 0 if case_sensitive else re.IGNORECASE
    if regex:
        pattern = _compile(query, True, case_sensitive)
        repl = replacement
    else:
        pattern = _compile(query, False, case_sensitive)
        repl = lambda m: replacement  # noqa: E731 字面替换，避免反斜杠被当作分组引用
    changes: list[dict] = []
    total = 0
    targets = _targets(book, scope)
    data_map = read_entries_bytes(book, targets)
    for path in targets:
        raw = data_map.get(path)
        if raw is None:
            continue
        text = raw.decode("utf-8", errors="replace")
        new_text, count = pattern.subn(repl, text)
        if count:
            changes.append({"path": path, "content": new_text, "count": count})
            total += count
    return {"total": total, "changes": changes}
