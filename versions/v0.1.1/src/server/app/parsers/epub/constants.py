"""EPUB 解析包内集中常量。

任务书 17.4.1 要求资源上限集中配置、不得散落在解析代码中。跨格式的公共
上限位于 ``app/parsers/limits.py``（S3-01 冻结契约，本包只读引用，禁止修改）。
本文件集中存放仅作用于 EPUB 解析过程的补充上限与约定值。
"""

from __future__ import annotations

from app.parsers.limits import MIB

#: 单个 XML 部件（container.xml、OPF、NCX、nav）的最大字节数。
EPUB_XML_MAX_BYTES: int = 16 * MIB

#: 封面图片的最大字节数（超出则跳过封面并记录问题，不视为致命错误）。
EPUB_COVER_MAX_BYTES: int = 32 * MIB

#: 封面图片头部探测读取的字节数：先读头部检查尺寸，再决定是否读取全图，
#: 全程不解码像素（任务书 17.4.2“先检查格式、尺寸和像素上限，再解码”）。
EPUB_COVER_HEAD_BYTES: int = 256 * 1024

#: 读取 ZIP 条目内容的分块字节数（流式读取，与契约哈希分块 1 MiB 一致）。
EPUB_READ_CHUNK_BYTES: int = MIB

#: EPUB 容器约定的 mimetype 值（OCF 规范）。
EPUB_MIMETYPE: str = "application/epub+zip"

#: 支持的 OPF package version 属性值（EPUB 2 / EPUB 3）。
SUPPORTED_OPF_VERSIONS: tuple[str, ...] = ("2.0", "3.0")

#: 多作者拼接分隔符：仅按原始顺序拼接，不合并、不去重、不规范化。
AUTHOR_JOIN_SEPARATOR: str = "、"

#: runner 兜底超时相对内部协作 deadline 的宽限秒数。
RUNNER_TIMEOUT_GRACE_SECONDS: float = 1.0
