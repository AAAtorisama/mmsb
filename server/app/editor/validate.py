"""轻量自检（MVP 不引入 EPUBCheck / Java 运行时）。

检查项（PRD §6.10）：
- mimetype：存在、首个条目、STORED、内容正确、内容正确且正确；
- container.xml 存在、OPF 可定位可解析；
- manifest 引用文件存在；spine 指向 manifest 内条目；
- dc:title 存在（缺失为警告）。
"""

from __future__ import annotations

import time
import zipfile
from pathlib import Path

from app.parsers.base import ParseError
from app.parsers.epub.constants import EPUB_MIMETYPE, EPUB_XML_MAX_BYTES
from app.parsers.epub.security import ExpansionBudget
from app.parsers.epub.structure import join_package_path, locate_opf, read_opf
from app.parsers.limits import DEFAULT_LIMITS


def validate_epub(path: str | Path) -> dict[str, list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []

    try:
        archive = zipfile.ZipFile(path, "r")
    except (zipfile.BadZipFile, OSError):
        return {"errors": ["不是有效的 ZIP/EPUB 文件"], "warnings": warnings, "infos": infos}

    try:
        names = archive.namelist()

        if "mimetype" not in names:
            errors.append("缺少 mimetype 文件")
        else:
            first = archive.infolist()[0].filename
            if first != "mimetype":
                errors.append("mimetype 不是压缩包第一个条目")
            info = archive.getinfo("mimetype")
            if info.compress_type != zipfile.ZIP_STORED:
                warnings.append("mimetype 未以 STORED（不压缩）方式存储")
            if archive.read("mimetype") != EPUB_MIMETYPE.encode("ascii"):
                errors.append("mimetype 内容不是 application/epub+zip")

        if "META-INF/container.xml" not in names:
            errors.append("缺少 META-INF/container.xml，不是合法 OCF 容器")
            return {"errors": errors, "warnings": warnings, "infos": infos}

        budget = ExpansionBudget(DEFAULT_LIMITS)
        deadline = time.monotonic() + DEFAULT_LIMITS.epub_parse_seconds
        try:
            opf_path = locate_opf(archive, budget, deadline)
            structure = read_opf(archive, opf_path, budget, deadline, EPUB_XML_MAX_BYTES)
        except ParseError as error:
            errors.append(error.message)
            return {"errors": errors, "warnings": warnings, "infos": infos}

        for item in structure.manifest.values():
            try:
                item_path = join_package_path(structure.opf_dir, item["href"])
            except ParseError:
                continue
            if item_path not in names:
                errors.append(f"manifest 引用的文件缺失：{item_path}")

        for idref in structure.spine:
            if idref not in structure.manifest:
                errors.append(f"spine 指向 manifest 中不存在的 id：{idref}")

        if not structure.title:
            warnings.append("缺少 dc:title 元数据")
        if not structure.spine:
            errors.append("spine 为空，无法确定阅读顺序")

        infos.append(f"manifest {len(structure.manifest)} 项，spine {len(structure.spine)} 章")
        return {"errors": errors, "warnings": warnings, "infos": infos}
    finally:
        archive.close()
