"""番茄 CLI：list / extract。"""

from __future__ import annotations

import sys
from typing import Optional, Sequence

from .. import __version__
from ..adb import AdbError, AdbUnavailableError, check_device, find_adb
from ..book import Chapter as OutputChapter
from ..book import Failure, write_epub, write_txt
from ..cli_common import configure_stdio, parse_cli_args
from .device import DEFAULT_PACKAGE, ensure_root, list_books
from .extract import extract_book

USAGE = """fanqie-extract %s -- 番茄免费小说离线章节提取工具

用法:
  fanqie-extract list                           列出设备上已下载的书籍（需 adb root）
  fanqie-extract extract <bookId> -o <输出前缀> [--title 书名] [--author 作者]
                                                从设备读取缓存并解密，生成 <前缀>.txt 与 <前缀>.epub

可选参数:
  --package <包名>   番茄包名（默认 com.dragon.read）

示例:
  fanqie-extract list
  fanqie-extract extract <bookId> -o './output/<书名>' --title '<书名>'

说明:
  番茄离线缓存位于 /data/data/<包名>，需要 adb shell 具有 root 权限
  （模拟器/userdebug 构建会自动尝试 adb root）。

仅限处理你本人设备上下载的书籍，用于个人备份与阅读。"""


def _resolve_adb() -> Optional[str]:
    """完成 adb 定位、设备检查与 root 检查，失败时返回 None。"""
    try:
        adb_path = find_adb()
    except AdbUnavailableError:
        return None
    try:
        check_device(adb_path)
    except AdbError as e:
        print(f"设备检查失败: {e}", file=sys.stderr)
        return None
    try:
        ensure_root(adb_path)
    except AdbError as e:
        print(f"root 检查失败: {e}", file=sys.stderr)
        return None
    return adb_path


def _format_table(rows: Sequence[Tuple[str, str, str]]) -> List[str]:
    """复刻 Go tabwriter（minwidth=0, padding=2）的两列填充输出。"""
    width0 = max(len(row[0]) for row in rows) + 2
    width1 = max(len(row[1]) for row in rows) + 2
    return [
        f"{row[0]:<{width0}}{row[1]:<{width1}}{row[2]}" for row in rows
    ]


def _print_failures(failures: Sequence[Failure]) -> None:
    if not failures:
        return
    print(f"警告: {len(failures)} 个章节解密失败:", file=sys.stderr)
    for failure in failures[:20]:
        print(f"  {failure.name}: {failure.error}", file=sys.stderr)
    if len(failures) > 20:
        print(f"  ... 其余 {len(failures) - 20} 条省略", file=sys.stderr)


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
        print("没有找到任何离线下载的番茄书籍（先在番茄 App 里下载一本书）")
        return 0
    rows = [("BOOK_ID", "章节数", "书名")]
    rows.extend((book.id, str(book.chapters), book.title) for book in books)
    for line in _format_table(rows):
        print(line)
    return 0


def _cmd_extract(args: Sequence[str]) -> int:
    try:
        opts = parse_cli_args(args, DEFAULT_PACKAGE)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if len(opts.positional) != 1 or not opts.output:
        print(
            "用法: fanqie-extract extract <bookId> -o <输出前缀> [--title 书名] [--author 作者]",
            file=sys.stderr,
        )
        return 1

    adb_path = _resolve_adb()
    if adb_path is None:
        return 1
    try:
        result = extract_book(adb_path, opts.package, opts.positional[0])
    except Exception as e:
        print(f"提取失败: {e}", file=sys.stderr)
        return 1

    if not result.chapters:
        _print_failures(result.failures)
        print("全部章节解密失败，终止输出", file=sys.stderr)
        return 1

    epub_title = opts.title or result.book_name or opts.positional[0]
    chapters = [
        OutputChapter(name=ch.chapter_id, title=ch.title, text=ch.text)
        for ch in result.chapters
    ]
    try:
        write_txt(chapters, opts.output + ".txt", opts.title, opts.author)
    except OSError as e:
        print(f"写入 TXT 失败: {e}", file=sys.stderr)
        return 1
    try:
        write_epub(
            chapters,
            opts.output + ".epub",
            epub_title,
            opts.author,
            "zh",
            "fanqie",
        )
    except OSError as e:
        print(f"写入 EPUB 失败: {e}", file=sys.stderr)
        return 1

    total_chars = sum(len(ch.text) for ch in chapters)
    print(f"完成: {len(chapters)} 章, 共 {total_chars} 字")
    print(f"  TXT  -> {opts.output}.txt")
    print(f"  EPUB -> {opts.output}.epub")

    if result.failures:
        _print_failures(result.failures)
        return 2
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(USAGE % __version__)
        return 1

    command, rest = args[0], args[1:]
    if command == "list":
        return _cmd_list(rest)
    if command == "extract":
        return _cmd_extract(rest)
    if command in ("version", "-v", "--version"):
        print(f"fanqie-extract {__version__}")
        return 0
    if command in ("help", "-h", "--help"):
        print(USAGE % __version__)
        return 0

    print(f"未知命令: {command}\n", file=sys.stderr)
    print(USAGE % __version__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
