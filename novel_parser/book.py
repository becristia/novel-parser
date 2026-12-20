"""整书输出：TXT 与 EPUB 3 组装（七猫与番茄共用）。"""

from __future__ import annotations

import hashlib
import html
import zipfile
from dataclasses import dataclass
from typing import List, Sequence


@dataclass
class Chapter:
    name: str   # 源文件名或章节 ID
    title: str  # 章节标题
    text: str   # 正文（已去首尾空白）


@dataclass
class Failure:
    name: str
    error: BaseException


def write_txt(
    chapters: Sequence[Chapter],
    out_path: str,
    book_title: str = "",
    book_author: str = "",
) -> None:
    """合并输出纯文本：可选书名/作者头部 + 逐章标题与正文。"""
    parts: List[str] = []
    if book_title or book_author:
        head = "　".join(x for x in (book_title, book_author) if x)
        parts.append(head)
        parts.append("")
    for ch in chapters:
        parts.append(ch.title)
        parts.append("")
        parts.append(ch.text)
        parts.append("")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(parts))


_XHTML_HEAD = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">
<head><title>{title}</title></head>
<body>
<section epub:type="chapter">
<h2>{title}</h2>
{body}
</section>
</body>
</html>
"""


def _chapter_xhtml(ch: Chapter, lang: str) -> bytes:
    lines = [line.strip() for line in ch.text.split("\n")]
    paras = "\n".join(f"<p>{html.escape(line)}</p>" for line in lines if line)
    return _XHTML_HEAD.format(
        lang=lang, title=html.escape(ch.title), body=paras
    ).encode("utf-8")


def write_epub(
    chapters: Sequence[Chapter],
    out_path: str,
    book_title: str,
    book_author: str = "",
    lang: str = "zh",
    id_prefix: str = "qimao",
) -> None:
    """生成 EPUB 3（nav + spine，无外部 CSS，正文条目 Deflate 压缩）。"""
    title = book_title or "未命名书籍"
    book_id = hashlib.md5(title.encode("utf-8")).hexdigest()[:10]
    item_ids: List[str] = []
    manifest_items: List[str] = []
    spine_items: List[str] = []
    nav_entries: List[str] = []

    for i, ch in enumerate(chapters, 1):
        hid = f"ch{i:04d}"
        href = f"text/{hid}.xhtml"
        item_ids.append(href)
        manifest_items.append(
            f'<item id="{hid}" href="{href}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{hid}"/>')
        nav_entries.append(f'<li><a href="{href}">{html.escape(ch.title)}</a></li>')

    container_xml = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""
    creator_line = (
        f"<dc:creator>{html.escape(book_author)}</dc:creator>" if book_author else ""
    )
    content_opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="bookid">{id_prefix}-{book_id}</dc:identifier>
<dc:title>{html.escape(title)}</dc:title>
<dc:language>{lang}</dc:language>
{creator_line}
<meta property="dcterms:modified">2024-01-01T00:00:00Z</meta>
</metadata>
<manifest>
<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
{chr(10).join(manifest_items)}
</manifest>
<spine>
{chr(10).join(spine_items)}
</spine>
</package>
"""
    nav_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">
<head><title>目录</title></head>
<body>
<nav epub:type="toc" id="toc">
<h1>目录</h1>
<ol>
{chr(10).join(nav_entries)}
</ol>
</nav>
</body>
</html>
"""

    def fixed_info(name: str, compress_type: int) -> zipfile.ZipInfo:
        info = zipfile.ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
        info.compress_type = compress_type
        info.external_attr = 0o644 << 16
        return info

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # mimetype 必须第一个且以 STORED 方式存放
        zf.writestr(fixed_info("mimetype", zipfile.ZIP_STORED), "application/epub+zip")
        zf.writestr(
            fixed_info("META-INF/container.xml", zipfile.ZIP_DEFLATED), container_xml
        )
        zf.writestr(
            fixed_info("OEBPS/content.opf", zipfile.ZIP_DEFLATED), content_opf
        )
        zf.writestr(fixed_info("OEBPS/nav.xhtml", zipfile.ZIP_DEFLATED), nav_xhtml)
        for href, ch in zip(item_ids, chapters):
            zf.writestr(
                fixed_info(f"OEBPS/{href}", zipfile.ZIP_DEFLATED),
                _chapter_xhtml(ch, lang),
            )
