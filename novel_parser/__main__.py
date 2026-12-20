"""命令行总入口：python -m novel_parser <qimao|fanqie> [命令与参数...]"""

from __future__ import annotations

import sys
from typing import Optional, Sequence

from . import __version__
from .cli_common import configure_stdio

USAGE = """novel-parser %s -- 七猫 / 番茄免费小说离线章节提取工具

用法:
  python -m novel_parser qimao <命令与参数...>
  python -m novel_parser fanqie <命令与参数...>
  novel.sh qimao <命令与参数...>
  novel.sh fanqie <命令与参数...>

示例:
  python -m novel_parser qimao list
  python -m novel_parser qimao pull <bookId> -o ./books
  python -m novel_parser qimao extract ./books/<bookId> -o './output/<书名>' --title '<书名>' --author '<作者>'
  python -m novel_parser fanqie list
  python -m novel_parser fanqie extract <bookId> -o './output/<书名>' --title '<书名>'
"""


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(USAGE % __version__, file=sys.stderr, end="")
        return 2

    kind, rest = args[0], args[1:]
    if kind in ("help", "-h", "--help"):
        print(USAGE % __version__, end="")
        return 0
    if kind in ("version", "-v", "--version"):
        print(f"novel-parser {__version__}")
        return 0
    if kind == "qimao":
        from .qimao.cli import main as qimao_main

        return qimao_main(rest)
    if kind == "fanqie":
        from .fanqie.cli import main as fanqie_main

        return fanqie_main(rest)

    print(f"未知工具: {kind}\n", file=sys.stderr)
    print(USAGE % __version__, file=sys.stderr, end="")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
