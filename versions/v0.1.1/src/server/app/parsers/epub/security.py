"""EPUB 安全防线：ZIP 中央目录检查、XML 实体拒绝与图片头探测。

对应任务书 7.2、17.4.2 与阶段 3 契约：

- 读取 ZIP 中央目录后先检查条目数量、压缩大小、解压大小、压缩比与路径，
  再决定是否读取任何条目内容；
- 拒绝绝对路径、``../``、反斜杠、NUL 字节与符号链接穿越；
- XML 解析拒绝一切实体声明（等效于 defusedxml 禁用外部实体，同时阻断
  billion laughs 内部实体展开）；XML 文档大小有明确上限；
- 图片只读文件头解析尺寸（PNG/GIF/JPEG/WebP），不做像素解码。
"""

from __future__ import annotations

import re
import stat
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from defusedxml import ElementTree as ET

from app.parsers.base import ParseError, ParseErrorCode
from app.parsers.limits import ResourceLimits

from app.parsers.epub.constants import (
    EPUB_READ_CHUNK_BYTES,
    EPUB_XML_MAX_BYTES,
)

#: 匹配 XML 实体声明（含参数实体），大小写不敏感。
_ENTITY_DECLARATION = re.compile(rb"<!\s*entity", re.IGNORECASE)

#: Windows 盘符形式的开头（``C:`` 等）。
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

#: JPEG SOF0..SOF15 中不属于 SOF 的标记（DHT/JPG/DAC）。
_NON_SOF_MARKERS = frozenset({0xC4, 0xC8, 0xCC})


@dataclass
class ExpansionBudget:
    """流式累计解压字节预算，超过 2 GiB 契约上限时立即停止。

    运行时逐块记账，与中央目录阶段的静态累计检查互为深度防御。
    """

    limits: ResourceLimits
    total: int = 0

    def charge(self, amount: int) -> None:
        self.total += amount
        self.limits.validate_expanded_total(self.total)


def check_deadline(deadline: float | None) -> None:
    """协作式超时检查点；deadline 为 ``time.monotonic()`` 秒。"""
    if deadline is not None and time.monotonic() > deadline:
        raise ParseError(ParseErrorCode.PARSE_TIMEOUT, "EPUB 解析超过时间上限")


def raise_for_os_error(error: OSError, path: Path | None) -> ParseError:
    if isinstance(error, PermissionError):
        return ParseError(ParseErrorCode.PERMISSION_DENIED, "无法读取原始 EPUB 文件", path)
    return ParseError(ParseErrorCode.IO_ERROR, f"读取 EPUB 文件时发生 I/O 错误：{error}", path)


def validate_entry_name(name: str) -> None:
    """检查单个 ZIP 条目名的路径安全性（中央目录阶段，读取内容之前）。"""
    if "\x00" in name:
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"ZIP 条目名包含 NUL 字节：{name!r}")
    if "\\" in name:
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"ZIP 条目名包含反斜杠：{name!r}")
    if name.startswith("/"):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"ZIP 条目为绝对路径：{name!r}")
    if _WINDOWS_DRIVE.match(name):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"ZIP 条目为盘符绝对路径：{name!r}")
    if any(part == ".." for part in name.split("/")):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"ZIP 条目包含目录穿越：{name!r}")


def validate_entry_mode(info: zipfile.ZipInfo) -> None:
    """拒绝 Unix 符号链接条目（external_attr 高 16 位为 mode）。"""
    mode = info.external_attr >> 16
    if mode and stat.S_ISLNK(mode):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"ZIP 条目为符号链接：{info.filename!r}")


def validate_internal_path(path: str, label: str) -> str:
    """规范化 EPUB 内部引用路径并拒绝穿越。

    用于 container.xml 的 ``full-path`` 与 OPF manifest href 解析结果：
    先做 URL 反转义，再按 POSIX 规则规范化，任何 ``..`` 残留、绝对形式、
    反斜杠或 NUL 都按可疑档案拒绝。
    """
    if not path:
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"{label} 路径为空")
    if "\\" in path or "\x00" in path:
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"{label} 路径包含反斜杠或 NUL：{path!r}")
    if path.startswith("/") or _WINDOWS_DRIVE.match(path):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"{label} 路径为绝对路径：{path!r}")
    parts = [part for part in path.split("/")]
    if any(part == ".." for part in parts):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"{label} 路径包含目录穿越：{path!r}")
    cleaned = [part for part in parts if part not in ("", ".")]
    return "/".join(cleaned)


def inspect_zip(
    path: Path,
    limits: ResourceLimits,
    deadline: float | None = None,
) -> zipfile.ZipFile:
    """打开 ZIP 并在读取任何条目内容前完成中央目录安全检查。

    - 魔数校验（本地文件头 / EOCD 签名）；
    - 损坏 ZIP → ``unsupported_or_corrupt_content``；
    - 加密条目（DRM/密码）→ 明确的“受保护/加密内容无法处理”；
    - 条目数、单条目解压大小、压缩比、累计解压大小按契约上限拒绝；
    - 每个条目名与符号链接模式按路径安全规则拒绝。
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(4)
    except PermissionError as error:
        raise ParseError(ParseErrorCode.PERMISSION_DENIED, "无法读取原始 EPUB 文件", path) from error
    except OSError as error:
        raise raise_for_os_error(error, path) from error
    if head not in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"):
        raise ParseError(ParseErrorCode.UNSUPPORTED, "文件不是有效的 ZIP/EPUB 容器", path)

    try:
        archive = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as error:
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"损坏的 ZIP 容器：{error}", path) from error
    except PermissionError as error:
        archive = None
        raise ParseError(ParseErrorCode.PERMISSION_DENIED, "无法读取原始 EPUB 文件", path) from error
    except OSError as error:
        archive = None
        raise raise_for_os_error(error, path) from error

    try:
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError) as error:
        archive.close()
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"无法读取 ZIP 中央目录：{error}", path) from error

    try:
        if "META-INF/encryption.xml" in archive.namelist():
            raise ParseError(
                ParseErrorCode.UNSUPPORTED,
                "受保护/加密内容无法处理：检测到 META-INF/encryption.xml 或 DRM",
                path,
            )
        if len(infos) > limits.zip_max_entries:
            raise ParseError(
                ParseErrorCode.RESOURCE_LIMIT,
                f"ZIP 条目数 {len(infos)} 超过上限 {limits.zip_max_entries}",
                path,
            )
        declared_total = 0
        for info in infos:
            check_deadline(deadline)
            validate_entry_name(info.filename)
            validate_entry_mode(info)
            if info.flag_bits & 0x1:
                raise ParseError(
                    ParseErrorCode.UNSUPPORTED,
                    "受保护/加密内容无法处理：EPUB 条目被加密",
                    path,
                )
            limits.validate_zip_entry(info.filename, info.compress_size, info.file_size)
            declared_total += info.file_size
        limits.validate_expanded_total(declared_total)
    except BaseException:
        archive.close()
        raise
    return archive


def read_entry_bytes(
    archive: zipfile.ZipFile,
    name: str,
    *,
    budget: ExpansionBudget,
    deadline: float | None,
    max_bytes: int,
) -> bytes:
    """流式读取整个条目，逐块执行超时、单项上限与累计解压预算。"""
    chunks: list[bytes] = []
    size = 0
    try:
        with archive.open(name) as handle:
            while True:
                check_deadline(deadline)
                chunk = handle.read(EPUB_READ_CHUNK_BYTES)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise ParseError(
                        ParseErrorCode.RESOURCE_LIMIT,
                        f"ZIP 条目 {name!r} 读取超过 {max_bytes} 字节上限",
                    )
                budget.charge(len(chunk))
                chunks.append(chunk)
    except zipfile.BadZipFile as error:
        raise ParseError(
            ParseErrorCode.UNSUPPORTED,
            f"ZIP 条目 {name!r} 损坏或 CRC 不符：{error}",
        ) from error
    except PermissionError as error:
        raise ParseError(ParseErrorCode.PERMISSION_DENIED, "无法读取 EPUB 条目") from error
    except OSError as error:
        raise raise_for_os_error(error, None) from error
    return b"".join(chunks)


def read_entry_head(
    archive: zipfile.ZipFile,
    name: str,
    head_bytes: int,
    *,
    budget: ExpansionBudget,
    deadline: float | None,
) -> bytes:
    """只读取条目前 ``head_bytes`` 字节（图片头探测用，不读全量）。"""
    try:
        with archive.open(name) as handle:
            check_deadline(deadline)
            head = handle.read(head_bytes)
    except zipfile.BadZipFile as error:
        raise ParseError(
            ParseErrorCode.UNSUPPORTED,
            f"ZIP 条目 {name!r} 损坏或 CRC 不符：{error}",
        ) from error
    except OSError as error:
        raise raise_for_os_error(error, None) from error
    budget.charge(len(head))
    return head


def parse_xml(data: bytes, label: str, max_bytes: int = EPUB_XML_MAX_BYTES) -> ET.Element:
    """安全解析 XML：拒绝实体声明、限制大小，失败给出可读原因。

    EPUB 的 container.xml / OPF / NCX / nav 均为无实体声明文档；出现任何
    ``<!ENTITY``（包括外部实体与内部参数实体）都按可疑档案拒绝，等效于
    defusedxml 的外部实体禁用并额外阻断 billion laughs。标准 DOCTYPE
    声明（EPUB 2 OPF / NCX 常见）不含实体时允许通过，ElementTree 不会
    加载外部 DTD。
    """
    if len(data) > max_bytes:
        raise ParseError(
            ParseErrorCode.RESOURCE_LIMIT,
            f"{label} 超过 XML 大小上限 {max_bytes} 字节",
        )
    if _ENTITY_DECLARATION.search(data):
        raise ParseError(ParseErrorCode.SUSPICIOUS_ARCHIVE, f"{label} 包含实体声明，已拒绝解析")
    if not data.strip():
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"{label} 为空")
    try:
        return ET.fromstring(data)
    except ET.ParseError as error:
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"{label} XML 结构损坏：{error}") from error
    except LookupError as error:
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"{label} 声明了不支持的字符编码：{error}") from error
    except UnicodeDecodeError as error:
        raise ParseError(ParseErrorCode.UNSUPPORTED, f"{label} 字节序列不是声明的编码：{error}") from error


@dataclass(frozen=True)
class ImageDimensions:
    width: int
    height: int


def probe_image_dimensions(head: bytes) -> ImageDimensions | None:
    """从图片文件头解析尺寸；不识别的格式返回 ``None``（不做像素解码）。"""
    if head.startswith(_PNG_SIGNATURE) and len(head) >= 24:
        width = int.from_bytes(head[16:20], "big")
        height = int.from_bytes(head[20:24], "big")
        return ImageDimensions(width, height)
    if head.startswith((b"GIF87a", b"GIF89a")) and len(head) >= 10:
        width = int.from_bytes(head[6:8], "little")
        height = int.from_bytes(head[8:10], "little")
        return ImageDimensions(width, height)
    if head.startswith(b"\xff\xd8"):
        return _jpeg_dimensions(head)
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return _webp_dimensions(head)
    return None


def _jpeg_dimensions(head: bytes) -> ImageDimensions | None:
    offset = 2
    limit = min(len(head), 256 * 1024)
    while offset + 9 < limit:
        if head[offset] != 0xFF:
            offset += 1
            continue
        marker = head[offset + 1]
        if marker in (0x00, 0x01) or 0xD0 <= marker <= 0xD9:
            offset += 2
            continue
        segment_length = int.from_bytes(head[offset + 2 : offset + 4], "big")
        if segment_length < 2:
            return None
        if 0xC0 <= marker <= 0xCF and marker not in _NON_SOF_MARKERS:
            height = int.from_bytes(head[offset + 5 : offset + 7], "big")
            width = int.from_bytes(head[offset + 7 : offset + 9], "big")
            return ImageDimensions(width, height)
        if marker in (0xDA, 0xD9):
            break
        offset += 2 + segment_length
    return None


def _webp_dimensions(head: bytes) -> ImageDimensions | None:
    if len(head) < 30:
        return None
    chunk = head[12:16]
    if chunk == b"VP8X":
        width = int.from_bytes(head[20:23], "little") + 1
        height = int.from_bytes(head[23:26], "little") + 1
        return ImageDimensions(width, height)
    if chunk == b"VP8 ":
        width = int.from_bytes(head[26:28], "little") & 0x3FFF
        height = int.from_bytes(head[28:30], "little") & 0x3FFF
        return ImageDimensions(width, height)
    if chunk == b"VP8L" and len(head) >= 25:
        packed = int.from_bytes(head[21:25], "little")
        width = (packed & 0x3FFF) + 1
        height = ((packed >> 14) & 0x3FFF) + 1
        return ImageDimensions(width, height)
    return None
