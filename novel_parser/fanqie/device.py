"""番茄设备侧 adb 操作：root、书目列表、APK 与 native 库定位。"""

from __future__ import annotations

import posixpath
import re
import time
from dataclasses import dataclass
from typing import List

from ..adb import AdbError, run_adb, run_adb_bytes, shell_quote
from .chapter import parse_chapter_cache_bytes

DEFAULT_PACKAGE = "com.dragon.read"

_BOOK_DIR_RE = re.compile(r"^prefix_public_([0-9]+)$")


@dataclass
class BookInfo:
    id: str
    chapters: int
    title: str


def _is_root(adb_path: str) -> bool:
    try:
        return run_adb(adb_path, "shell", "id", "-u").strip() == "0"
    except AdbError:
        return False


def ensure_root(adb_path: str) -> None:
    """确认 adb shell 具备 root 权限；模拟器/userdebug 上会尝试自动执行 adb root。"""
    if _is_root(adb_path):
        return
    try:
        run_adb(adb_path, "root")
    except AdbError:
        pass
    else:
        try:
            run_adb(adb_path, "wait-for-device")
        except AdbError:
            pass
        for _ in range(25):
            if _is_root(adb_path):
                return
            time.sleep(0.2)
    raise AdbError(
        "番茄离线缓存位于 /data/data/<包名>，需要 adb shell 具有 root 权限；"
        "模拟器/userdebug 构建可运行 adb root，或改用已 root 的调试设备"
    )


def list_chapter_files(adb_path: str, directory: str) -> List[str]:
    command = (
        "cd "
        + shell_quote(directory)
        + " && (grep -l '\"content_md5\"' ./* 2>/dev/null || true)"
    )
    out = run_adb(adb_path, "shell", command)
    files: List[str] = []
    for line in out.split("\n"):
        name = line.strip()
        if not name:
            continue
        if name.startswith("./"):
            name = name[2:]
        files.append(name)
    files.sort()
    return files


def read_device_file(adb_path: str, remote: str) -> bytes:
    return run_adb_bytes(adb_path, "exec-out", "cat", remote)


def list_books(adb_path: str, pkg: str) -> List[BookInfo]:
    """列出设备上具有章节缓存的番茄书籍。"""
    root = f"/data/data/{pkg}/files/0"
    try:
        out = run_adb(adb_path, "shell", "ls", shell_quote(root))
    except AdbError as e:
        raise AdbError(f"读取设备目录 {root} 失败: {e}") from e

    ids: List[str] = []
    for line in out.split("\n"):
        name = line.strip()
        match = _BOOK_DIR_RE.match(name)
        if match:
            ids.append(match.group(1))
    ids.sort()

    books: List[BookInfo] = []
    for book_id in ids:
        directory = posixpath.join(root, "prefix_public_" + book_id)
        try:
            files = list_chapter_files(adb_path, directory)
        except AdbError:
            continue
        if not files:
            continue
        title = "-"
        try:
            raw = read_device_file(adb_path, posixpath.join(directory, files[0]))
            cache = parse_chapter_cache_bytes(raw)
        except Exception:
            cache = None
        if cache is not None and cache.book_name:
            title = cache.book_name
        books.append(BookInfo(id=book_id, chapters=len(files), title=title))
    return books


def resolve_apk_path(adb_path: str, pkg: str) -> str:
    try:
        out = run_adb(adb_path, "shell", "pm", "path", shell_quote(pkg))
    except AdbError as e:
        raise AdbError(f"查询应用 {pkg} 的 APK 路径失败: {e}") from e

    apk = ""
    for line in out.split("\n"):
        line = line.strip()
        if not line.startswith("package:"):
            continue
        path = line[len("package:"):]
        if not path:
            continue
        if not apk:
            apk = path
        if path.endswith("/base.apk"):
            apk = path
            break
    if not apk:
        raise AdbError(f"设备上未找到已安装应用 {pkg}（请先安装番茄并下载书籍）")
    return apk


def abi_to_lib_dir(abi: str) -> str:
    return {
        "arm64-v8a": "arm64",
        "armeabi-v7a": "arm",
        "x86_64": "x86_64",
        "x86": "x86",
    }.get(abi.strip(), "")


def resolve_lib_path(adb_path: str, apk_path: str) -> str:
    base_dir = posixpath.dirname(apk_path)
    try:
        abi_out = run_adb(adb_path, "shell", "getprop", "ro.product.cpu.abi")
    except AdbError:
        abi_out = ""

    dirs: List[str] = []
    mapped = abi_to_lib_dir(abi_out)
    if mapped:
        dirs.append(mapped)
    for name in ("arm64", "arm", "x86_64", "x86"):
        if name not in dirs:
            dirs.append(name)

    for name in dirs:
        candidate = posixpath.join(base_dir, "lib", name, "libdragon_crypt.so")
        try:
            run_adb(adb_path, "shell", "test", "-f", shell_quote(candidate))
        except AdbError:
            continue
        return candidate
    raise AdbError(
        f"未在 {base_dir}/lib/*/ 找到 libdragon_crypt.so（当前仅验证 arm64-v8a 设备）"
    )
