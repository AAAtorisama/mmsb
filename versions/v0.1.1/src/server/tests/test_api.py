"""HTTP 集成测试：通过 FastAPI TestClient 验证端点装配与网关双前缀。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from tests._epubgen import build_epub


def test_api_end_to_end(tmp_path):
    path = tmp_path / "book.epub"
    build_epub(str(path))
    client = TestClient(create_app())

    opened = client.post("/api/v1/book/open", json={"path": str(path)})
    assert opened.status_code == 200
    body = opened.json()
    assert body["success"] is True
    data = body["data"]
    book_id = data["bookId"]
    ch1 = data["spine"][0]["path"]

    read = client.get(f"/api/v1/book/{book_id}/file", params={"path": ch1})
    assert read.json()["success"] is True
    content = read.json()["data"]["content"]
    assert "第一章" in content

    saved = client.post(
        f"/api/v1/book/{book_id}/save",
        json={"mode": "copy", "changes": [{"path": ch1, "content": content + "<!--edited-->"}]},
    )
    assert saved.json()["success"] is True
    assert saved.json()["data"]["savedPath"].endswith("(编辑).epub")

    asset = client.get(f"/api/v1/book/{book_id}/asset", params={"path": "OEBPS/style.css"})
    assert asset.status_code == 200
    assert b"font-family" in asset.content

    report = client.post(f"/api/v1/book/{book_id}/validate")
    assert report.json()["success"] is True
    assert report.json()["data"]["errors"] == []

    # 网关前缀同源可达
    health = client.get("/app/fnmmeb/health")
    assert health.json()["success"] is True

    closed = client.post(f"/api/v1/book/{book_id}/close")
    assert closed.json()["success"] is True
