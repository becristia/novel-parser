"""七猫设备侧 adb 操作：书目列表与章节拉取。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List

from ..adb import AdbError, run_adb, run_adb_stream, shell_quote

DEFAULT_PACKAGE = "com.kmxs.reader"
BOOKS_ROOT_TEMPLATE = "/sdcard/Android/data/{pkg}/files/KmxsReader/books"


@dataclass
class BookInfo:
    id: str
    chapters: int


def list_books(adb_path: str, pkg: str) -> List[BookInfo]:
    """列出设备上指定 App 的全部离线书籍及其章节数。"""
    root = BOOKS_ROOT_TEMPLATE.format(pkg=pkg)
    try:
        out = run_adb(adb_path, "shell", "ls", shell_quote(root))
    except AdbError as e:
        if "No such file" in str(e):
            raise AdbError(
                f"设备上不存在目录 {root}（该 App 可能没有离线下载过书籍）"
            ) from e
        raise

    books: List[BookInfo] = []
    for book_id in out.split():
        book_id = book_id.rstrip("\r")
        if not book_id:
            continue
        list_out = run_adb(
            adb_path, "shell", "ls", "-1", shell_quote(root + "/" + book_id)
        )
        count = 0
        for line in list_out.split("\n"):
            name = line.strip()
            if name and name.lower().endswith(".txt"):
                count += 1
        books.append(BookInfo(id=book_id, chapters=count))
    return books


def pull_book(adb_path: str, pkg: str, book_id: str, out_dir: str) -> None:
    """把指定书籍的章节文件拉取到本地 out_dir/<bookID>/。"""
    root = BOOKS_ROOT_TEMPLATE.format(pkg=pkg)
    remote = root + "/" + book_id
    try:
        run_adb(adb_path, "shell", "test", "-d", shell_quote(remote))
    except AdbError as e:
        raise AdbError(
            f"设备上不存在书籍目录: {remote}（可先用 list 命令查看有哪些书）"
        ) from e

    local = os.path.join(out_dir, book_id)
    os.makedirs(local, exist_ok=True)
    print(f"正在拉取 {remote} → {local}")
    returncode = run_adb_stream(adb_path, "pull", remote + "/.", local)
    if returncode != 0:
        raise AdbError(f"exit status {returncode}")
