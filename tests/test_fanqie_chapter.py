import gzip
import json
import os
import tempfile
import unittest

from novel_parser.fanqie.chapter import (
    ChapterCache,
    NotChapterCacheError,
    decode_chapter_content,
    load_chapter_caches,
    parse_chapter_cache_bytes,
    parse_chapter_xml,
)


class ParseChapterXMLTest(unittest.TestCase):
    def test_article_structure(self):
        xml = (
            '<header></header><article><h1 class="chapterTitle1">'
            '<blk p_idx="1">第1章 标题</blk></h1>'
            '<p idx="0"><blk>第一段</blk></p><p idx="1"><blk>第二段</blk></p>'
            "</article>"
        )
        title, paragraphs, p_count = parse_chapter_xml(xml.encode("utf-8"))
        self.assertEqual(title, "第1章 标题")
        self.assertEqual(paragraphs, ["第一段", "第二段"])
        self.assertEqual(p_count, 2)

    def test_html_structure_with_empty_and_image_paragraphs(self):
        xml = (
            '<?xml version="1.0" encoding="utf-8" standalone="no"?> '
            '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
            '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">'
            '<html><head></head><body idx="40000"><h1 class="chapterTitle1">'
            "<blk>第2章 图文</blk></h1><p p_idx=\"40000\"></p>"
            '<p class="picture"><img src="http://example.invalid/a&amp;b.jpg"/></p>'
            '<p idx="2"><blk>正文</blk></p></body></html>'
        )
        title, paragraphs, p_count = parse_chapter_xml(xml.encode("utf-8"))
        self.assertEqual(title, "第2章 图文")
        self.assertEqual(paragraphs, ["正文"])
        self.assertEqual(p_count, 3)

    def test_malformed_xml(self):
        with self.assertRaisesRegex(ValueError, "正文 XML 解析失败"):
            parse_chapter_xml("<html><body><p><blk>未闭合</p></body></html>".encode("utf-8"))


class DecodeChapterContentTest(unittest.TestCase):
    def test_paragraph_count_includes_non_text_p(self):
        xml = (
            "<html><body><h1><blk>第3章 校验</blk></h1>"
            "<p></p><p><img src=\"x\"/></p><p><blk>正文</blk></p></body></html>"
        )
        gz = gzip.compress(xml.encode("utf-8"))
        cache = ChapterCache(chapter_id="c3", name="第3章 校验", paragraphs_num=3)
        chapter = decode_chapter_content(gz, cache)
        self.assertEqual(chapter.text, "正文")

        cache.paragraphs_num = 2
        with self.assertRaisesRegex(ValueError, "段落数不一致"):
            decode_chapter_content(gz, cache)

    def test_title_mismatch(self):
        gz = gzip.compress("<html><body><h1><blk>第4章</blk></h1></body></html>".encode("utf-8"))
        cache = ChapterCache(name="第5章")
        with self.assertRaisesRegex(ValueError, "标题不一致"):
            decode_chapter_content(gz, cache)


class ChapterCacheTest(unittest.TestCase):
    def make_cache(self, chapter_id, name, book_name="书名"):
        obj = {
            "book_id": "1001",
            "book_name": book_name,
            "chapter_id": chapter_id,
            "name": name,
            "content": "QUJD",
            "content_md5": "abc",
            "key_version": 173757319,
            "paragraphs_num": 2,
        }
        return b"1797673404636-86400000 \xac\xed\x00\x05t\x19\xb1" + json.dumps(
            obj, ensure_ascii=False
        ).encode("utf-8")

    def test_parse_with_java_prefix_and_trailing_bytes(self):
        raw = self.make_cache("c1", "第1章 开始") + b"\x00\xff"
        cache = parse_chapter_cache_bytes(raw)
        self.assertEqual(cache.chapter_id, "c1")
        self.assertEqual(cache.name, "第1章 开始")
        self.assertEqual(cache.book_name, "书名")
        self.assertEqual(cache.key_version, 173757319)
        self.assertEqual(cache.paragraphs_num, 2)

    def test_non_chapter_and_invalid_json(self):
        with self.assertRaises(NotChapterCacheError):
            parse_chapter_cache_bytes(b"not a chapter")
        with self.assertRaisesRegex(ValueError, "章节 JSON 解析失败"):
            parse_chapter_cache_bytes(b'{"book_id":')

    def test_load_and_sort_skips_non_chapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in (
                ("c10", self.make_cache("c10", "第10章 十")),
                ("c2", self.make_cache("c2", "第2章 二")),
                ("junk", b"junk"),
                ("bad", b'{"book_id":'),
            ):
                with open(os.path.join(tmp, name), "wb") as f:
                    f.write(data)
            caches, failures = load_chapter_caches(tmp)
            self.assertEqual([c.name for c in caches], ["第2章 二", "第10章 十"])
            self.assertEqual([f.name for f in failures], ["bad"])


if __name__ == "__main__":
    unittest.main()
