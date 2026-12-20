"""番茄章节缓存 JSON、gzip 与正文 XML 解析。"""

from __future__ import annotations

import gzip
import json
import os
import re
import xml.parsers.expat
from dataclasses import dataclass
from typing import Dict, List, Tuple

from ..book import Failure


class NotChapterCacheError(Exception):
    """文件不是番茄章节缓存。"""


@dataclass
class ChapterCache:
    book_id: str = ""
    book_name: str = ""
    chapter_id: str = ""
    name: str = ""
    content: str = ""
    content_md5: str = ""
    content_type: int = 0
    compress_status: int = 0
    key_version: int = 0
    paragraphs_num: int = 0
    parse_mode: int = 0
    filename: str = ""


@dataclass
class Chapter:
    chapter_id: str
    title: str
    text: str


_CHAPTER_JSON_MARKER = b'{"book_id"'
_CHAPTER_NUMBER_RE = re.compile(r"^第([0-9]+)章")
_XML_DECL_RE = re.compile(rb"^\s*<\?xml(?=\s|\?).*?\?>", re.DOTALL | re.IGNORECASE)
_DOCTYPE_RE = re.compile(
    rb"^\s*<!DOCTYPE\b(?:[^>\[]|\[[^\]]*\])*>", re.DOTALL | re.IGNORECASE
)


def _json_str(obj: Dict[str, object], key: str) -> str:
    value = obj.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"字段 {key} 类型错误")
    return value


def _json_int(obj: Dict[str, object], key: str) -> int:
    value = obj.get(key)
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"字段 {key} 类型错误")
    return value


def parse_chapter_cache_bytes(raw: bytes) -> ChapterCache:
    """从原始文件内容中定位并解析章节 JSON。"""
    index = raw.find(_CHAPTER_JSON_MARKER)
    if index < 0:
        raise NotChapterCacheError("不是章节缓存文件")
    text = raw[index:].decode("utf-8", errors="replace")
    try:
        obj, _ = json.JSONDecoder().raw_decode(text)
    except ValueError as e:
        raise ValueError(f"章节 JSON 解析失败: {e}") from e
    if not isinstance(obj, dict):
        raise ValueError("章节 JSON 解析失败: 顶层不是对象")

    cache = ChapterCache(
        book_id=_json_str(obj, "book_id"),
        book_name=_json_str(obj, "book_name"),
        chapter_id=_json_str(obj, "chapter_id"),
        name=_json_str(obj, "name"),
        content=_json_str(obj, "content"),
        content_md5=_json_str(obj, "content_md5"),
        content_type=_json_int(obj, "content_type"),
        compress_status=_json_int(obj, "compress_status"),
        key_version=_json_int(obj, "key_version"),
        paragraphs_num=_json_int(obj, "paragraphs_num"),
        parse_mode=_json_int(obj, "parse_mode"),
    )
    if not cache.content:
        raise ValueError("章节 JSON 缺少 content")
    if not cache.name:
        raise ValueError("章节 JSON 缺少 name")
    return cache


def parse_chapter_cache_file(path: str) -> ChapterCache:
    """读取并解析单个缓存文件；非章节缓存抛 NotChapterCacheError。"""
    with open(path, "rb") as f:
        raw = f.read()
    cache = parse_chapter_cache_bytes(raw)
    cache.filename = os.path.basename(path)
    return cache


def chapter_order_key(cache: ChapterCache) -> Tuple[int, int, str]:
    """按标题中的“第N章”编号排序，无法识别编号时按标题排在后面。"""
    match = _CHAPTER_NUMBER_RE.match(cache.name)
    if match:
        return (0, int(match.group(1)), "")
    return (1, 0, cache.name)


def load_chapter_caches(
    directory: str,
) -> Tuple[List[ChapterCache], List[Failure]]:
    """解析目录下所有章节缓存并排序；非章节缓存文件被跳过。"""
    with os.scandir(directory) as entries:
        names = sorted(
            e.name for e in entries if not e.is_dir(follow_symlinks=False)
        )

    caches: List[ChapterCache] = []
    failures: List[Failure] = []
    for name in names:
        path = os.path.join(directory, name)
        try:
            cache = parse_chapter_cache_file(path)
        except NotChapterCacheError:
            continue
        except Exception as e:
            failures.append(Failure(name=name, error=e))
            continue
        caches.append(cache)

    caches.sort(
        key=lambda c: (
            chapter_order_key(c)[0],
            chapter_order_key(c)[1],
            chapter_order_key(c)[2],
            c.filename,
        )
    )
    return caches, failures


def _strip_xml_prolog(data: bytes) -> bytes:
    """去掉包裹解析前不允许出现在根节点内部的 XML 声明与 DOCTYPE。"""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    match = _XML_DECL_RE.match(data)
    if match:
        data = data[match.end():]
    match = _DOCTYPE_RE.match(data)
    if match:
        data = data[match.end():]
    return data


def parse_chapter_xml(data: bytes) -> Tuple[str, List[str], int]:
    """解析番茄正文 XML，返回标题、非空文本段落和全部 <p> 元素数量。

    实证存在两种外层结构：

        <header></header><article><h1 ...><blk>标题</blk></h1><p ...><blk>段落</blk></p>...</article>
        <?xml ...?><html><head></head><body><h1 ...>...</h1><p ...>...</p>...</body></html>

    空的占位 <p> 与只含 <img> 的图片段落计入 pCount 但不输出文本。原文件可能包含
    多个顶层元素，先去掉 XML 声明/DOCTYPE 再包一层 root 交给 expat 解析。
    """
    wrapped = b"<root>" + _strip_xml_prolog(data) + b"</root>"
    parser = xml.parsers.expat.ParserCreate()

    title_parts: List[str] = []
    paragraphs: List[str] = []
    p_blocks: List[str] = []
    blk_chunks: List[str] = []
    state = {
        "in_h1": False,
        "in_p": False,
        "in_blk": False,
        "p_count": 0,
    }

    def local_name(name: str) -> str:
        return name.rsplit(":", 1)[-1]

    def start_element(name: str, _attrs: Dict[str, str]) -> None:
        local = local_name(name)
        if local == "h1":
            state["in_h1"] = True
        elif local == "p":
            state["in_p"] = True
            state["p_count"] += 1
            p_blocks.clear()
        elif local == "blk":
            if state["in_h1"] or state["in_p"]:
                state["in_blk"] = True
                blk_chunks.clear()

    def char_data(text: str) -> None:
        if state["in_blk"]:
            blk_chunks.append(text)

    def end_element(name: str) -> None:
        local = local_name(name)
        if local == "blk":
            if not state["in_blk"]:
                return
            text = "".join(blk_chunks).strip()
            if state["in_h1"]:
                title_parts.append(text)
            elif state["in_p"] and text:
                p_blocks.append(text)
            state["in_blk"] = False
        elif local == "h1":
            state["in_h1"] = False
        elif local == "p":
            if state["in_p"]:
                paragraph = "".join(p_blocks).strip()
                if paragraph:
                    paragraphs.append(paragraph)
                state["in_p"] = False

    parser.StartElementHandler = start_element
    parser.EndElementHandler = end_element
    parser.CharacterDataHandler = char_data
    try:
        parser.Parse(wrapped, True)
    except xml.parsers.expat.ExpatError as e:
        raise ValueError(f"正文 XML 解析失败: {e}") from e
    return "".join(title_parts).strip(), paragraphs, state["p_count"]


def decode_chapter_content(gz_data: bytes, cache: ChapterCache) -> Chapter:
    """解压 native decrypt 返回的 gzip，解析 XML 并校验元数据。"""
    try:
        data = gzip.decompress(gz_data)
    except Exception as e:
        raise ValueError(f"解密结果不是有效 gzip: {e}") from e

    xml_title, paragraphs, p_count = parse_chapter_xml(data)
    if xml_title != cache.name:
        raise ValueError(
            f"标题不一致: 元数据 {json.dumps(cache.name, ensure_ascii=False)}，"
            f"正文 {json.dumps(xml_title, ensure_ascii=False)}"
        )
    # paragraphs_num 统计全部 <p>（包括空的占位 <p> 和只含 <img> 的图片段落），
    # 因此用 <p> 元素总数校验，而不是非空文本段落数。
    if cache.paragraphs_num > 0 and p_count != cache.paragraphs_num:
        raise ValueError(
            f"段落数不一致: 元数据 {cache.paragraphs_num}，正文 {p_count}"
        )
    return Chapter(
        chapter_id=cache.chapter_id,
        title=cache.name,
        text="\n".join(paragraphs),
    )
