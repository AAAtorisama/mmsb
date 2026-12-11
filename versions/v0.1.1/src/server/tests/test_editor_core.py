"""编辑器核心闭环测试：打开 -> 编辑 -> 另存/覆盖 -> 校验。"""

from __future__ import annotations

import zipfile

import pytest

from app.editor import session, validate, writer
from app.editor.errors import EditorError
from tests._epubgen import build_epub


@pytest.fixture()
def sample(tmp_path):
    path = tmp_path / "book.epub"
    build_epub(str(path))
    return path


def test_open_reports_structure(sample):
    book = session.open_book(str(sample))
    assert book.version.startswith("3")
    assert book.title == "测试书"
    assert book.authors == ("小羊咩咩",)
    assert len(book.spine) == 2
    assert book.spine[0].path == "OEBPS/ch1.xhtml"
    assert "OEBPS/style.css" in [r.path for r in book.resources]
    assert book.cover_path is None


def test_save_copy_roundtrip(sample):
    book = session.open_book(str(sample))
    ch1 = book.spine[0].path
    original = session.read_entry_text(book, ch1)
    assert "第一章的正文" in original

    edited = original.replace("这是第一章的正文内容。", "这是第一章的正文内容（已修改）。")
    result = writer.save_book(book, "copy", [{"path": ch1, "content": edited}])
    assert result["mode"] == "copy"
    assert result["savedPath"].endswith("(编辑).epub")

    reopened = session.open_book(result["savedPath"])
    assert "（已修改）" in session.read_entry_text(reopened, ch1)
    # 未改动条目内容一致
    ch2 = book.spine[1].path
    assert session.read_entry_text(reopened, ch2) == session.read_entry_text(book, ch2)
    # 原文件不变
    assert session.read_entry_text(session.open_book(str(sample)), ch1) == original


def test_saved_mimetype_first_and_stored(sample):
    book = session.open_book(str(sample))
    ch1 = book.spine[0].path
    result = writer.save_book(book, "copy", [{"path": ch1, "content": "x"}])
    with zipfile.ZipFile(result["savedPath"]) as archive:
        first = archive.infolist()[0]
        assert first.filename == "mimetype"
        assert first.compress_type == zipfile.ZIP_STORED
        assert archive.read("mimetype") == b"application/epub+zip"


def test_overwrite_makes_backup(sample):
    book = session.open_book(str(sample))
    ch1 = book.spine[0].path
    original = session.read_entry_text(book, ch1)
    result = writer.save_book(book, "overwrite", [{"path": ch1, "content": "覆盖后的内容"}])
    assert result["backupPath"] is not None
    # 备份为原文件副本（后缀 .epub.bak，直接读 zip 比对原始内容）
    with zipfile.ZipFile(result["backupPath"]) as backup_zip:
        assert backup_zip.read(ch1).decode("utf-8") == original
    assert "覆盖后的内容" in session.read_entry_text(session.open_book(str(sample)), ch1)


def test_reject_zip_slip_path(sample):
    book = session.open_book(str(sample))
    with pytest.raises(EditorError) as exc:
        writer.save_book(book, "copy", [{"path": "../evil.xhtml", "content": "x"}])
    assert exc.value.code == "E_PATH_FORBIDDEN"


def test_validate_clean_sample(sample):
    report = validate.validate_epub(sample)
    assert report["errors"] == []


def test_open_missing_file_raises(tmp_path):
    with pytest.raises(EditorError) as exc:
        session.open_book(str(tmp_path / "nope.epub"))
    assert exc.value.code == "E_PATH_FORBIDDEN"


def test_open_non_epub_raises(tmp_path):
    p = tmp_path / "bad.epub"
    p.write_bytes(b"not a zip")
    with pytest.raises(EditorError) as exc:
        session.open_book(str(p))
    assert exc.value.code == "E_EPUB_INVALID"
