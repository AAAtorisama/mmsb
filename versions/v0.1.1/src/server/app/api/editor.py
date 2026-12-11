"""编辑器 REST API。

统一响应结构：success / data / error / request_id（复用书阁 core.responses）。
业务错误经 EditorError 映射为稳定错误码 + 中文消息。
"""

from __future__ import annotations

import mimetypes
from typing import Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.core.constants import REQUEST_ID_HEADER
from app.core.responses import error_payload, success_payload
from app.editor import metadata, resources as resources_mod, restructure, search as search_mod, session, toc, validate, writer
from app.editor.errors import EditorError

router = APIRouter()


def _rid(request: Request) -> str:
    return getattr(request.state, "request_id", "") or ""


def _err(error: EditorError, request: Request) -> JSONResponse:
    request_id = _rid(request)
    return JSONResponse(
        status_code=error.status,
        content=error_payload(error.code, error.message, request_id),
        headers={REQUEST_ID_HEADER: request_id},
    )


class OpenRequest(BaseModel):
    path: str = Field(description="EPUB 绝对路径（来自文件入口 ?path= 或用户选择）")


class Change(BaseModel):
    path: str
    content: Optional[str] = None
    contentBase64: Optional[str] = None
    deleted: bool = False


class SaveRequest(BaseModel):
    mode: str = Field(default="copy", description="copy=另存副本；overwrite=覆盖原文件")
    changes: list[Change] = Field(default_factory=list)
    targetPath: Optional[str] = None


class MetadataRequest(BaseModel):
    title: Optional[str] = None
    authors: Optional[list[str]] = None
    language: Optional[str] = None
    description: Optional[str] = None


class CoverRequest(BaseModel):
    filename: str
    mediaType: Optional[str] = None
    dataBase64: str


class SearchRequest(BaseModel):
    query: str
    regex: bool = False
    caseSensitive: bool = False
    scope: str = "spine"


class ReplaceRequest(BaseModel):
    query: str
    replacement: str = ""
    regex: bool = False
    caseSensitive: bool = False
    scope: str = "spine"


class SplitRequest(BaseModel):
    path: str
    headingIndex: int


class MergeRequest(BaseModel):
    path: str


class ReorderRequest(BaseModel):
    order: list[str]


class ResourceAddRequest(BaseModel):
    fileName: str
    dataBase64: str
    mediaType: Optional[str] = None


class ResourceReplaceRequest(BaseModel):
    path: str
    dataBase64: str


class ResourcePathRequest(BaseModel):
    path: str


@router.post("/book/open")
async def book_open(body: OpenRequest, request: Request):
    try:
        book = session.open_book(body.path)
    except EditorError as error:
        return _err(error, request)
    return success_payload(book.to_summary(), _rid(request))


@router.get("/book/{book_id}/file")
async def book_file(book_id: str, request: Request, path: str = Query(...)):
    try:
        book = session.get_book(book_id)
        content = session.read_entry_text(book, path)
    except EditorError as error:
        return _err(error, request)
    return success_payload({"path": path, "content": content}, _rid(request))


@router.get("/book/{book_id}/asset")
async def book_asset(book_id: str, request: Request, path: str = Query(...)):
    try:
        book = session.get_book(book_id)
        data = session.read_entry_bytes(book, path)
    except EditorError as error:
        return _err(error, request)
    return Response(content=data, media_type=_guess_media_type(book, path))


@router.post("/book/{book_id}/save")
async def book_save(book_id: str, body: SaveRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = writer.save_book(book, body.mode, [c.model_dump() for c in body.changes], body.targetPath)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/validate")
async def book_validate(book_id: str, request: Request):
    try:
        book = session.get_book(book_id)
    except EditorError as error:
        return _err(error, request)
    return success_payload(validate.validate_epub(book.source_path), _rid(request))


@router.post("/book/{book_id}/metadata")
async def book_metadata(book_id: str, body: MetadataRequest, request: Request):
    try:
        book = session.get_book(book_id)
        opf_text = session.read_entry_text(book, book.opf_path)
        new_opf = metadata.update_metadata(
            opf_text,
            title=body.title,
            authors=body.authors,
            language=body.language,
            description=body.description,
        )
    except EditorError as error:
        return _err(error, request)
    except ValueError as error:
        return _err(EditorError("E_EPUB_INVALID", str(error), 400), request)
    return success_payload({"path": book.opf_path, "content": new_opf}, _rid(request))


@router.post("/book/{book_id}/cover")
async def book_cover(book_id: str, body: CoverRequest, request: Request):
    try:
        book = session.get_book(book_id)
        ext = (body.filename.rsplit(".", 1)[-1] if "." in body.filename else "").lower()
        if ext not in metadata.MEDIA_TYPES:
            return _err(EditorError("E_EPUB_INVALID", "封面仅支持 png/jpg/gif/webp/svg", 400), request)
        media_type = body.mediaType or metadata.MEDIA_TYPES[ext]
        cover_path = metadata.cover_entry_path(book.opf_dir, ext)
        import posixpath

        href_rel = posixpath.relpath(cover_path, book.opf_dir) if book.opf_dir else cover_path
        opf_text = session.read_entry_text(book, book.opf_path)
        new_opf = metadata.update_cover(opf_text, href_rel, media_type)
    except EditorError as error:
        return _err(error, request)
    except ValueError as error:
        return _err(EditorError("E_EPUB_INVALID", str(error), 400), request)
    return success_payload(
        {
            "coverPath": cover_path,
            "mediaType": media_type,
            "changes": [
                {"path": cover_path, "contentBase64": body.dataBase64},
                {"path": book.opf_path, "content": new_opf},
            ],
        },
        _rid(request),
    )


@router.post("/book/{book_id}/search")
async def book_search(book_id: str, body: SearchRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = search_mod.search(book, body.query, body.regex, body.caseSensitive, body.scope)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/replace")
async def book_replace(book_id: str, body: ReplaceRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = search_mod.replace(book, body.query, body.replacement, body.regex, body.caseSensitive, body.scope)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.get("/book/{book_id}/toc")
async def book_toc(book_id: str, request: Request):
    try:
        book = session.get_book(book_id)
        result = toc.parse_toc(book)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/toc/rebuild")
async def book_toc_rebuild(book_id: str, request: Request):
    try:
        book = session.get_book(book_id)
        result = toc.rebuild_navigation(book)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.get("/book/{book_id}/headings")
async def book_headings(book_id: str, request: Request, path: str = Query(...)):
    try:
        book = session.get_book(book_id)
        result = restructure.list_headings(book, path)
    except EditorError as error:
        return _err(error, request)
    return success_payload({"path": path, "headings": result}, _rid(request))


@router.post("/book/{book_id}/split")
async def book_split(book_id: str, body: SplitRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = restructure.split_chapter(book, body.path, body.headingIndex)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/merge")
async def book_merge(book_id: str, body: MergeRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = restructure.merge_with_next(book, body.path)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/reorder")
async def book_reorder(book_id: str, body: ReorderRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = restructure.reorder_spine(book, body.order)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.get("/book/{book_id}/resources")
async def book_resources(book_id: str, request: Request):
    try:
        book = session.get_book(book_id)
        result = resources_mod.list_resources(book)
    except EditorError as error:
        return _err(error, request)
    return success_payload({"resources": result}, _rid(request))


@router.post("/book/{book_id}/resource/add")
async def book_resource_add(book_id: str, body: ResourceAddRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = resources_mod.add_resource(book, body.fileName, body.dataBase64, body.mediaType)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/resource/replace")
async def book_resource_replace(book_id: str, body: ResourceReplaceRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = resources_mod.replace_resource(book, body.path, body.dataBase64)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/resource/delete")
async def book_resource_delete(book_id: str, body: ResourcePathRequest, request: Request):
    try:
        book = session.get_book(book_id)
        result = resources_mod.delete_resource(book, body.path)
    except EditorError as error:
        return _err(error, request)
    return success_payload(result, _rid(request))


@router.post("/book/{book_id}/close")
async def book_close(book_id: str, request: Request):
    session.close_book(book_id)
    return success_payload({"closed": True}, _rid(request))


def _guess_media_type(book, path: str) -> str:
    for resource in book.resources:
        if resource.path == path and resource.media_type:
            return resource.media_type
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"
