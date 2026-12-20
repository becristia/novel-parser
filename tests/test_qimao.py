import base64
import os
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

from Crypto.Cipher import AES

from novel_parser.book import Chapter, write_epub, write_txt
from novel_parser.qimao.book import load_book
from novel_parser.qimao.chapter import (
    CHAPTER_KEY,
    decrypt_chapter_bytes,
    guess_title,
)
from novel_parser.qimao.cli import main


def encrypt_chapter(text: str) -> bytes:
    iv = b"0123456789abcdef"
    plain = text.encode("utf-8")
    pad = 16 - len(plain) % 16
    plain += bytes([pad]) * pad
    ciphertext = AES.new(CHAPTER_KEY, AES.MODE_CBC, iv=iv).encrypt(plain)
    return base64.b64encode(iv + ciphertext)


class QimaoChapterTest(unittest.TestCase):
    def test_decrypt_roundtrip_ignores_base64_whitespace(self):
        raw = encrypt_chapter("第1章 标题\n\n正文")
        wrapped = b"\n".join(raw[i:i + 20] for i in range(0, len(raw), 20))
        self.assertEqual(decrypt_chapter_bytes(wrapped).decode("utf-8"), "第1章 标题\n\n正文")

    def test_guess_title(self):
        self.assertEqual(
            guess_title("\n第12章 风起\n正文", fallback="第 1 章"),
            "第12章 风起",
        )
        self.assertEqual(guess_title("正文\n第2章 标题", fallback="第 1 章"), "第 1 章")
        self.assertEqual(guess_title("第3章", fallback="第 1 章"), "第3章")
        self.assertEqual(guess_title("序章", fallback="第 1 章"), "第 1 章")

    def test_load_book_sort_and_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (
                ("10.txt", "第10章 十"),
                ("2.txt", "第2章 二"),
                ("a.txt", "无标题正文"),
            ):
                with open(os.path.join(tmp, name), "wb") as f:
                    f.write(encrypt_chapter(text))
            with open(os.path.join(tmp, "bad.txt"), "wb") as f:
                f.write(b"not base64!")
            chapters, failures = load_book(tmp)
            self.assertEqual([c.name for c in chapters], ["2", "10", "a"])
            self.assertEqual([c.title for c in chapters], ["第2章 二", "第10章 十", "第 3 章"])
            self.assertEqual([f.name for f in failures], ["bad.txt"])


class BookOutputTest(unittest.TestCase):
    def test_write_txt_exact_format(self):
        chapters = [Chapter("1", "第1章 开始", "第一段\n第二段")]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.txt")
            write_txt(chapters, path, "书名", "作者")
            with open(path, "r", encoding="utf-8", newline="") as f:
                self.assertEqual(f.read(), "书名　作者\n\n第1章 开始\n\n第一段\n第二段\n")

    def test_write_epub_structure_and_identifier(self):
        chapters = [Chapter("1", "第1章 开始", "第一段\n\n第二段")]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.epub")
            write_epub(chapters, path, "书名", "作者", "zh", "fanqie")
            with zipfile.ZipFile(path) as zf:
                infos = zf.infolist()
                self.assertEqual(infos[0].filename, "mimetype")
                self.assertEqual(infos[0].compress_type, zipfile.ZIP_STORED)
                self.assertEqual(zf.read("mimetype"), b"application/epub+zip")
                for name in zf.namelist():
                    if name.endswith((".xml", ".opf", ".xhtml")):
                        ET.fromstring(zf.read(name))
                opf = zf.read("OEBPS/content.opf").decode("utf-8")
                self.assertIn('<dc:identifier id="bookid">fanqie-', opf)
                chapter = zf.read("OEBPS/text/ch0001.xhtml").decode("utf-8")
                self.assertIn("<p>第一段</p>", chapter)
                self.assertIn("<p>第二段</p>", chapter)


class QimaoCLITest(unittest.TestCase):
    def test_extract_outputs_and_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "book")
            os.makedirs(source)
            with open(os.path.join(source, "1.txt"), "wb") as f:
                f.write(encrypt_chapter("第1章 标题\n\n正文"))
            prefix = os.path.join(tmp, "out")
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    ["extract", source, "-o", prefix, "--title", "书名", "--author", "作者"]
                )
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertTrue(os.path.isfile(prefix + ".txt"))
            self.assertTrue(os.path.isfile(prefix + ".epub"))
            self.assertIn("完成: 1 章", stdout.getvalue())

    def test_version(self):
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = main(["version"])
        self.assertEqual(code, 0)
        self.assertRegex(stdout.getvalue(), r"^qimao-extract \d+\.\d+\.\d+\n$")


if __name__ == "__main__":
    unittest.main()
