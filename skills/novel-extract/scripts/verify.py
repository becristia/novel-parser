#!/usr/bin/env python3
"""校验 novel-parser 输出的 <前缀>.txt 与 <前缀>.epub 是否一致且 EPUB 结构合法。"""

import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

XHTML = "{http://www.w3.org/1999/xhtml}"
OPF = "{http://www.idpf.org/2007/opf}"
ARABIC_TITLE_RE = re.compile(r"^第\s*(\d+)\s*章")


def fail(msg):
    raise ValueError(msg)


def parse_txt(path):
    # WriteTXT 以 "\n\n" 分隔块：可选头部块 + 每章（单行标题块、正文块）。
    blocks = path.read_text(encoding="utf-8").split("\n\n")
    offset = 1 if len(blocks) % 2 == 1 else 0
    if (len(blocks) - offset) == 0 or (len(blocks) - offset) % 2 != 0:
        fail(f"TXT 块结构异常: 共 {len(blocks)} 块")
    chapters = []
    for i in range(offset, len(blocks), 2):
        title_block, text_block = blocks[i], blocks[i + 1]
        if "\n" in title_block:
            fail(f"TXT 标题块不是单行: {title_block[:60]!r}")
        title = title_block.strip()
        paras = [line.strip() for line in text_block.split("\n") if line.strip()]
        chapters.append((title, paras))

    nums = []
    for title, _ in chapters:
        m = ARABIC_TITLE_RE.match(title)
        if not m:
            break
        nums.append(int(m.group(1)))
    if len(nums) == len(chapters) and len(nums) > 1:
        for a, b in zip(nums, nums[1:]):
            if b <= a:
                fail(f"TXT 章节编号未单调递增: 第 {a} 章后出现第 {b} 章")
    return chapters


def parse_epub(path):
    with zipfile.ZipFile(path) as zf:
        infos = zf.infolist()
        if not infos or infos[0].filename != "mimetype":
            fail("EPUB 首个条目不是 mimetype")
        if infos[0].compress_type != zipfile.ZIP_STORED:
            fail("EPUB mimetype 未使用 STORED 存储")
        if zf.read("mimetype") != b"application/epub+zip":
            fail("EPUB mimetype 内容错误")
        bad = []
        for name in zf.namelist():
            if name.endswith((".xml", ".opf", ".xhtml")):
                try:
                    ET.fromstring(zf.read(name))
                except ET.ParseError as e:
                    bad.append(f"{name}: {e}")
        if bad:
            fail("EPUB XML 不良构: " + "; ".join(bad[:3]))

        opf = ET.fromstring(zf.read("OEBPS/content.opf"))
        manifest = {item.attrib["id"]: item.attrib["href"] for item in opf.iter(OPF + "item")}
        spine = [item.attrib["idref"] for item in opf.iter(OPF + "itemref")]
        chapters = []
        for idref in spine:
            href = manifest.get(idref)
            if not href:
                fail(f"EPUB spine 引用了不存在的 manifest 项: {idref}")
            root = ET.fromstring(zf.read("OEBPS/" + href))
            h2 = next(root.iter(XHTML + "h2"), None)
            title = "".join(h2.itertext()).strip() if h2 is not None else ""
            paras = ["".join(p.itertext()).strip() for p in root.iter(XHTML + "p")]
            chapters.append((title, [p for p in paras if p]))
        return chapters


def main():
    if len(sys.argv) != 2:
        print("用法: verify.py <输出前缀>", file=sys.stderr)
        return 2
    raw = Path(sys.argv[1])
    prefix = raw.with_suffix("") if raw.suffix in (".txt", ".epub") else raw
    txt_path = Path(str(prefix) + ".txt")
    epub_path = Path(str(prefix) + ".epub")
    try:
        if not txt_path.is_file():
            fail(f"TXT 不存在: {txt_path}")
        if not epub_path.is_file():
            fail(f"EPUB 不存在: {epub_path}")
        txt_chapters = parse_txt(txt_path)
        epub_chapters = parse_epub(epub_path)
        if len(txt_chapters) != len(epub_chapters):
            fail(f"章节数不一致: TXT {len(txt_chapters)}，EPUB {len(epub_chapters)}")
        for i, ((tt, tp), (et, ep)) in enumerate(zip(txt_chapters, epub_chapters), 1):
            if tt != et:
                fail(f"第 {i} 章标题不一致: TXT {tt!r} / EPUB {et!r}")
            if tp != ep:
                fail(f"第 {i} 章段落不一致: TXT {len(tp)} 段 / EPUB {len(ep)} 段")
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        print(f"校验失败: {e}", file=sys.stderr)
        return 1
    print(
        f"校验通过: {len(txt_chapters)} 章，EPUB XML 全部良构且 mimetype 为首个 STORED 条目，"
        "TXT 与 EPUB 章节/标题/段落一致"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
