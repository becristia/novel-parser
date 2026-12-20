"""七猫 CLI：list / pull / extract。"""

from __future__ import annotations

import os
import sys
from typing import Optional, Sequence

from .. import __version__
from ..adb import AdbError, AdbUnavailableError, check_device, find_adb
from ..book import write_epub, write_txt
from ..cli_common import configure_stdio, parse_cli_args
from .book import load_book
from .device import DEFAULT_PACKAGE, list_books, pull_book

USAGE = """qimao-extract %s -- 七猫小说离线章节提取工具

用法:
  qimao-extract list                     列出手机上的离线书籍（需 USB 调试已开启）
  qimao-extract pull <bookId> -o <目录>   拉取指定书籍的章节文件到本地
  qimao-extract extract <章节目录> -o <输出前缀> [--title 书名] [--author 作者]
                                         解密章节并生成 <前缀>.txt 与 <前缀>.epub

示例:
  qimao-extract list
  qimao-extract pull <bookId> -o ./books
  qimao-extract extract ./books/<bookId> -o './output/<书名>' --title '<书名>' --author '<作者>'

仅限处理你本人设备上下载的书籍，用于个人备份与阅读。"""


def _resolve_adb() -> Optional[str]:
    """完成 adb 定位与设备检查，失败时返回 None。"""
    try:
        adb_path = find_adb()
    except AdbUnavailableError:
        return None
    try:
        check_device(adb_path)
    except AdbError as e:
        print(f"设备检查失败: {e}", file=sys.stderr)
        return None
    return adb_path


def _cmd_list(args: Sequence[str]) -> int:
    try:
        opts = parse_cli_args(args, DEFAULT_PACKAGE)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1

    adb_path = _resolve_adb()
    if adb_path is None:
        return 1
    try:
        books = list_books(adb_path, opts.package)
    except AdbError as e:
        print(f"列出书籍失败: {e}", file=sys.stderr)
        return 1

    if not books:
        print("没有找到任何离线书籍（先在七猫 App 里下载一本书）")
        return 0
    print(f"{'BOOK_ID':<12} {'章节数'}")
    for book in books:
        print(f"{book.id:<12} {book.chapters}")
    return 0


def _cmd_pull(args: Sequence[str]) -> int:
    try:
        opts = parse_cli_args(args, DEFAULT_PACKAGE)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if len(opts.positional) != 1 or not opts.output:
        print("用法: qimao-extract pull <bookId> -o <目录>", file=sys.stderr)
        return 1

    adb_path = _resolve_adb()
    if adb_path is None:
        return 1
    try:
        pull_book(adb_path, opts.package, opts.positional[0], opts.output)
    except (AdbError, OSError) as e:
        print(f"拉取失败: {e}", file=sys.stderr)
        return 1
    print("拉取完成")
    return 0


def _cmd_extract(args: Sequence[str]) -> int:
    try:
        opts = parse_cli_args(args, DEFAULT_PACKAGE)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if len(opts.positional) != 1 or not opts.output:
        print(
            "用法: qimao-extract extract <章节目录> -o <输出前缀> [--title 书名] [--author 作者]",
            file=sys.stderr,
        )
        return 1

    input_dir = opts.positional[0]
    try:
        chapters, failures = load_book(input_dir)
    except OSError as e:
        print(f"读取失败: {e}", file=sys.stderr)
        return 1
    if not chapters:
        print("全部章节解密失败，终止输出", file=sys.stderr)
        return 1

    epub_title = opts.title
    if not epub_title:
        epub_title = os.path.basename(os.path.abspath(input_dir))

    try:
        write_txt(chapters, opts.output + ".txt", opts.title, opts.author)
    except OSError as e:
        print(f"写入 TXT 失败: {e}", file=sys.stderr)
        return 1
    try:
        write_epub(chapters, opts.output + ".epub", epub_title, opts.author, "zh")
    except OSError as e:
        print(f"写入 EPUB 失败: {e}", file=sys.stderr)
        return 1

    total_chars = sum(len(ch.text) for ch in chapters)
    print(f"完成: {len(chapters)} 章, 共 {total_chars} 字")
    print(f"  TXT  -> {opts.output}.txt")
    print(f"  EPUB -> {opts.output}.epub")

    if failures:
        print(f"警告: {len(failures)} 个文件解密失败:", file=sys.stderr)
        for failure in failures[:20]:
            print(f"  {failure.name}: {failure.error}", file=sys.stderr)
        if len(failures) > 20:
            print(f"  ... 其余 {len(failures) - 20} 条省略", file=sys.stderr)
        return 2
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(USAGE % __version__)
        return 1

    command, rest = args[0], args[1:]
    if command in ("list", "list-books"):
        return _cmd_list(rest)
    if command == "pull":
        return _cmd_pull(rest)
    if command == "extract":
        return _cmd_extract(rest)
    if command in ("version", "-v", "--version"):
        print(f"qimao-extract {__version__}")
        return 0
    if command in ("help", "-h", "--help"):
        print(USAGE % __version__)
        return 0

    print(f"未知命令: {command}\n", file=sys.stderr)
    print(USAGE % __version__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
