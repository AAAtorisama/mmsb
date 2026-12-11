"""生成合法的最小 EPUB（EPUB3）用于测试。仅用标准库。"""

from __future__ import annotations

import zipfile

_CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

_NAV = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>目录</title></head>
<body>
  <nav epub:type="toc" id="toc"><h1>目录</h1><ol>
    {items}
  </ol></nav>
</body>
</html>
"""

_CHAP = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>{title}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>
<body><h1>{title}</h1><p>{body}</p></body>
</html>
"""

_CSS = "body { font-family: serif; line-height: 1.6; } h1 { color: #333; }"


def build_epub(path, title="测试书", author="小羊咩咩", chapters=None) -> str:
    chapters = chapters or [
        ("ch1.xhtml", "第一章", "这是第一章的正文内容。"),
        ("ch2.xhtml", "第二章", "这是第二章的正文内容。"),
    ]

    manifest_items = ['    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                      '    <item id="css" href="style.css" media-type="text/css"/>']
    spine_items = []
    nav_lis = []
    files: dict[str, str] = {}
    for idx, (fname, ctitle, cbody) in enumerate(chapters, start=1):
        cid = f"ch{idx}"
        manifest_items.append(f'    <item id="{cid}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine_items.append(f'    <itemref idref="{cid}"/>')
        nav_lis.append(f'      <li><a href="{fname}">{ctitle}</a></li>')
        files[f"OEBPS/{fname}"] = _CHAP.format(title=ctitle, body=cbody)

    opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">urn:uuid:12345678-1234-1234-1234-123456789abc</dc:identifier>
    <dc:title>{title}</dc:title>
    <dc:language>zh-CN</dc:language>
    <dc:creator>{author}</dc:creator>
  </metadata>
  <manifest>
{chr(10).join(manifest_items)}
  </manifest>
  <spine>
{chr(10).join(spine_items)}
  </spine>
</package>
"""

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        archive.writestr("META-INF/container.xml", _CONTAINER)
        archive.writestr("OEBPS/content.opf", opf)
        archive.writestr("OEBPS/nav.xhtml", _NAV.format(items="\n".join(nav_lis)))
        archive.writestr("OEBPS/style.css", _CSS)
        for name, content in files.items():
            archive.writestr(name, content)
    return str(path)
