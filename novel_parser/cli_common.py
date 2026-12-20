"""CLI 公共参数解析与控制台 UTF-8 配置。"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import List, Optional, Sequence


@dataclass
class CLIOptions:
    positional: List[str] = field(default_factory=list)
    output: str = ""
    title: str = ""
    author: str = ""
    package: str = ""


def parse_cli_args(args: Sequence[str], default_package: str) -> CLIOptions:
    """解析支持任意顺序的公共参数；与旧版 Go CLI 的参数容错保持一致。"""
    opts = CLIOptions(package=default_package)
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            if i + 1 >= len(args):
                raise ValueError(f"参数 {a} 缺少值")
            i += 1
            opts.output = args[i]
        elif a.startswith("--output="):
            opts.output = a[len("--output="):]
        elif a == "--title":
            if i + 1 >= len(args):
                raise ValueError("参数 --title 缺少值")
            i += 1
            opts.title = args[i]
        elif a.startswith("--title="):
            opts.title = a[len("--title="):]
        elif a == "--author":
            if i + 1 >= len(args):
                raise ValueError("参数 --author 缺少值")
            i += 1
            opts.author = args[i]
        elif a.startswith("--author="):
            opts.author = a[len("--author="):]
        elif a == "--package":
            if i + 1 >= len(args):
                raise ValueError("参数 --package 缺少值")
            i += 1
            opts.package = args[i]
        elif a.startswith("--package="):
            opts.package = a[len("--package="):]
        elif a.startswith("-"):
            raise ValueError(f"未知参数: {a}")
        else:
            opts.positional.append(a)
        i += 1
    return opts


def configure_stdio() -> None:
    """保证中文输出在 Windows 控制台与重定向场景下使用 UTF-8。"""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
