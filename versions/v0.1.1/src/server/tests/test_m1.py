"""M1 功能测试：元数据、封面、查找替换、目录（模块级 + HTTP 端点）。"""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from app.editor import metadata, search, session, toc, writer
from app.main import create_app
from tests._epubgen import build_epub

# 1x1 透明 PNG
PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


@pytest.fixture()
def sample(tmp_path):
    path = tmp_path / "book.epub"
    build_epub(str(path))
    return path


def test_update_metadata_roundtrip(sample):
    book = session.open_book(str(sample))
    opf = session.read_entry_text(book, book.opf_path)
    new_opf = metadata.update_metadata(
        opf, title="新标题", authors=["作者A", "作者B"], language="en", description="简介X"
    )
    assert "新标题" in new_opf and "作者B" in new_opf
    result = writer.save_book(book, "copy", [{"path": book.opf_path, "content": new_opf}])
    reopened = session.open_book(result["savedPath"])
    assert reopened.title == "新标题"
    assert reopened.authors == ("作者A", "作者B")


def test_cover_replacement(sample):
    book = session.open_book(str(sample))
    opf = session.read_entry_text(book, book.opf_path)
    new_opf = metadata.update_cover(opf, "images/cover_x.png", "image/png")
    assert "cover-image" in new_opf
    cover_entry = "OEBPS/images/cover_x.png"
    result = writer.save_book(
        book,
        "copy",
        [
            {"path": book.opf_path, "content": new_opf},
            {"path": cover_entry, "contentBase64": PNG_B64},
        ],
    )
    reopened = session.open_book(result["savedPath"])
    assert reopened.cover_path == cover_entry
    assert session.read_entry_bytes(reopened, cover_entry)[:4] == b"\x89PNG"


def test_search_and_replace(sample):
    book = session.open_book(str(sample))
    found = search.search(book, "正文")
    assert found["total"] == 2
    assert len(found["files"]) == 2

    regex_found = search.search(book, r"第[一二]章", regex=True)
    assert regex_found["total"] >= 2
    assert len(regex_found["files"]) == 2

    replaced = search.replace(book, "正文", "CONTENT")
    assert replaced["total"] == 2
    assert len(replaced["changes"]) == 2
    assert "CONTENT" in replaced["changes"][0]["content"]


def test_parse_toc(sample):
    book = session.open_book(str(sample))
    result = toc.parse_toc(book)
    assert result["path"].endswith("nav.xhtml")
    assert len(result["items"]) == 2
    assert result["items"][0]["path"] == "OEBPS/ch1.xhtml"


def test_api_m1_endpoints(tmp_path):
    path = tmp_path / "book.epub"
    build_epub(str(path))
    client = TestClient(create_app())

    data = client.post("/api/v1/book/open", json={"path": str(path)}).json()["data"]
    bid = data["bookId"]

    md = client.post(f"/api/v1/book/{bid}/metadata", json={"title": "接口标题", "authors": ["X"]})
    assert md.json()["success"] is True
    assert "接口标题" in md.json()["data"]["content"]

    cover = client.post(
        f"/api/v1/book/{bid}/cover", json={"filename": "c.png", "dataBase64": PNG_B64}
    )
    assert cover.json()["success"] is True
    assert len(cover.json()["data"]["changes"]) == 2

    sr = client.post(f"/api/v1/book/{bid}/search", json={"query": "正文"})
    assert sr.json()["data"]["total"] == 2

    rp = client.post(f"/api/v1/book/{bid}/replace", json={"query": "正文", "replacement": "X"})
    assert rp.json()["data"]["total"] == 2

    toc_resp = client.get(f"/api/v1/book/{bid}/toc")
    assert toc_resp.json()["success"] is True
    assert len(toc_resp.json()["data"]["items"]) == 2
