"""资源管理测试：列出 / 添加 / 替换 / 删除（含保存后重开校验）。"""

from __future__ import annotations

import base64

import pytest

from app.editor import resources, session, writer
from tests._epubgen import build_epub

PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


@pytest.fixture()
def sample(tmp_path):
    path = tmp_path / "book.epub"
    build_epub(str(path))
    return path


def test_list_resources(sample):
    book = session.open_book(str(sample))
    items = resources.list_resources(book)
    css = [r for r in items if r["path"].endswith("style.css")]
    assert css and css[0]["size"] > 0


def test_add_resource(sample, tmp_path):
    book = session.open_book(str(sample))
    result = resources.add_resource(book, "pic.png", PNG_B64, "image/png")
    new_path = result["path"]
    assert new_path.endswith("pic.png") and "images" in new_path
    out = tmp_path / "added.epub"
    writer.save_book(book, "copy", result["changes"], str(out))
    reopened = session.open_book(str(out))
    assert any(r.path == new_path for r in reopened.resources)
    assert session.read_entry_bytes(reopened, new_path)[:4] == b"\x89PNG"


def test_replace_resource(sample, tmp_path):
    book = session.open_book(str(sample))
    css_path = next(r.path for r in book.resources if r.path.endswith("style.css"))
    new_css = base64.b64encode(b"body{color:red}").decode()
    result = resources.replace_resource(book, css_path, new_css)
    out = tmp_path / "replaced.epub"
    writer.save_book(book, "copy", result["changes"], str(out))
    reopened = session.open_book(str(out))
    assert session.read_entry_text(reopened, css_path) == "body{color:red}"


def test_delete_resource(sample, tmp_path):
    book = session.open_book(str(sample))
    # 先添加再删除一张图片
    added = resources.add_resource(book, "tmp.png", PNG_B64, "image/png")
    path = added["path"]
    out1 = tmp_path / "add.epub"
    writer.save_book(book, "copy", added["changes"], str(out1))
    b1 = session.open_book(str(out1))

    deleted = resources.delete_resource(b1, path)
    out2 = tmp_path / "del.epub"
    writer.save_book(b1, "copy", deleted["changes"], str(out2))
    b2 = session.open_book(str(out2))
    assert path not in b2.entry_names
    assert all(r.path != path for r in b2.resources)


def test_cannot_delete_spine_chapter(sample):
    book = session.open_book(str(sample))
    from app.editor.errors import EditorError

    with pytest.raises(EditorError):
        resources.delete_resource(book, book.spine[0].path)
