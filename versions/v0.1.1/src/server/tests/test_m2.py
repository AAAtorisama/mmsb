"""M2 结构操作测试：拆分 / 合并 / 重排（含保存后重开校验）。"""

from __future__ import annotations

import pytest

from app.editor import restructure, session, toc, writer
from tests._epubgen import build_epub


@pytest.fixture()
def sample(tmp_path):
    path = tmp_path / "book.epub"
    build_epub(str(path))
    return path


def _make_multisection(sample, tmp_path):
    book = session.open_book(str(sample))
    ch1 = book.spine[0].path
    text = session.read_entry_text(book, ch1)
    mixed = text.replace("</body>", "<h2>第二节</h2><p>第二节内容。</p></body>")
    out = tmp_path / "multi.epub"
    writer.save_book(book, "copy", [{"path": ch1, "content": mixed}], str(out))
    return str(out), ch1


def test_list_headings(sample, tmp_path):
    path, ch1 = _make_multisection(sample, tmp_path)
    book = session.open_book(path)
    headings = restructure.list_headings(book, ch1)
    assert len(headings) == 2
    assert headings[0]["text"] == "第一章"
    assert headings[1]["text"] == "第二节"


def test_split_chapter(sample, tmp_path):
    path, ch1 = _make_multisection(sample, tmp_path)
    book = session.open_book(path)
    result = restructure.split_chapter(book, ch1, 1)
    by_path = {c["path"]: c for c in result["changes"]}
    new_path = result["newPath"]
    assert new_path in by_path
    assert "第二节" in by_path[new_path]["content"]
    assert "第二节" not in by_path[ch1]["content"]

    out = tmp_path / "split.epub"
    writer.save_book(book, "copy", result["changes"], str(out))
    reopened = session.open_book(str(out))
    assert len(reopened.spine) == 3
    assert any("第二节" in session.read_entry_text(reopened, s.path) for s in reopened.spine)


def test_merge_with_next(sample, tmp_path):
    book = session.open_book(str(sample))
    ch1 = book.spine[0].path
    ch2 = book.spine[1].path
    result = restructure.merge_with_next(book, ch1)
    by_path = {c["path"]: c for c in result["changes"]}
    assert by_path[ch2].get("deleted") is True
    assert "第二章" in by_path[ch1]["content"]

    out = tmp_path / "merged.epub"
    writer.save_book(book, "copy", result["changes"], str(out))
    reopened = session.open_book(str(out))
    assert len(reopened.spine) == 1


def test_reorder_spine(sample, tmp_path):
    book = session.open_book(str(sample))
    p1 = book.spine[0].path
    p2 = book.spine[1].path
    result = restructure.reorder_spine(book, [p2, p1])
    out = tmp_path / "reorder.epub"
    writer.save_book(book, "copy", result["changes"], str(out))
    reopened = session.open_book(str(out))
    assert [s.path for s in reopened.spine][:2] == [p2, p1]


def test_toc_rebuild(sample, tmp_path):
    book = session.open_book(str(sample))
    nav = toc.rebuild_navigation(book)
    assert nav["path"] == book.navigation_path
    assert "第一章" in nav["content"] and "第二章" in nav["content"]
    out = tmp_path / "toc.epub"
    writer.save_book(book, "copy", [{"path": nav["path"], "content": nav["content"]}], str(out))
    reopened = session.open_book(str(out))
    assert len(toc.parse_toc(reopened)["items"]) == 2


def test_split_then_rebuild_toc(sample, tmp_path):
    path, ch1 = _make_multisection(sample, tmp_path)
    book = session.open_book(path)
    split = restructure.split_chapter(book, ch1, 1)
    out = tmp_path / "s1.epub"
    writer.save_book(book, "copy", split["changes"], str(out))
    b2 = session.open_book(str(out))
    nav = toc.rebuild_navigation(b2)
    out2 = tmp_path / "s2.epub"
    writer.save_book(b2, "copy", [{"path": nav["path"], "content": nav["content"]}], str(out2))
    b3 = session.open_book(str(out2))
    assert len(b3.spine) == 3
    assert len(toc.parse_toc(b3)["items"]) == 3
