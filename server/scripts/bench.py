"""性能基准：生成样本 EPUB，测量 打开 / 读取 / 全书搜索 / 另存 的耗时。

运行（在 server 目录）：
    ./.venv/Scripts/python.exe scripts/bench.py
输出：<project>/docs/reports/bench/bench.json 并打印摘要。
"""

from __future__ import annotations

import json
import os
import random
import sys
import tempfile
import time

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_DIR = os.path.dirname(SERVER_DIR)
sys.path.insert(0, SERVER_DIR)

from app.editor import search, session, writer  # noqa: E402
from tests._epubgen import build_epub  # noqa: E402

_RNG = random.Random(20241210)
_POOL = [chr(0x4E00 + i) for i in range(0, 600)]


def _gen(n: int) -> str:
    """生成近似随机的中文正文（压缩比接近真实，避免重复段落被高压缩）。"""
    return "".join(_RNG.choice(_POOL) for _ in range(n))


def make_book(path: str, chapters: int) -> None:
    chs = [(f"ch{i}.xhtml", f"第{i}章", _gen(1800)) for i in range(1, chapters + 1)]
    build_epub(path, title="性能基准书", chapters=chs)


def bench_one(path: str, label: str) -> dict:
    size_mb = os.path.getsize(path) / (1024 * 1024)

    t = time.perf_counter()
    book = session.open_book(path)
    open_ms = (time.perf_counter() - t) * 1000

    ch = book.spine[0].path
    t = time.perf_counter()
    text = session.read_entry_text(book, ch)
    read_ms = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    result = search.search(book, "第100章", scope="spine")
    search_ms = (time.perf_counter() - t) * 1000

    edited = text.replace("正文内容", "正文内容X", 1)
    t = time.perf_counter()
    writer.save_book(book, "copy", [{"path": ch, "content": edited}])
    save_ms = (time.perf_counter() - t) * 1000

    return {
        "label": label,
        "sizeMB": round(size_mb, 2),
        "chapters": len(book.spine),
        "openMs": round(open_ms, 1),
        "readFirstChapterMs": round(read_ms, 1),
        "searchHits": result["total"],
        "searchMs": round(search_ms, 1),
        "saveCopyMs": round(save_ms, 1),
    }


def main() -> None:
    out_dir = os.path.join(PROJECT_DIR, "docs", "reports", "bench")
    os.makedirs(out_dir, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for label, chapters in (("~1MB/200章", 200), ("~5MB/1000章", 1000)):
            path = os.path.join(tmp, f"bench_{chapters}.epub")
            make_book(path, chapters)
            results.append(bench_one(path, label))

    payload = {"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "results": results}
    out_path = os.path.join(out_dir, "bench.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    print("=== 性能基准 ===")
    for r in results:
        print(
            f"{r['label']} ({r['sizeMB']}MB, {r['chapters']}章): "
            f"打开 {r['openMs']}ms | 读首章 {r['readFirstChapterMs']}ms | "
            f"搜索 {r['searchMs']}ms({r['searchHits']}处) | 另存 {r['saveCopyMs']}ms"
        )
    print("written:", out_path)


if __name__ == "__main__":
    main()
