"""adb 定位、设备检查与命令执行。"""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import List


class AdbError(RuntimeError):
    """adb 执行失败。"""


class AdbUnavailableError(AdbError):
    """未找到 adb 可执行文件。"""


def shell_quote(value: str) -> str:
    """用单引号安全包裹传给 adb shell 的参数。"""
    return "'" + value.replace("'", "'\\''") + "'"


def find_adb() -> str:
    """定位 adb；找不到时打印官方安装指引并抛出 AdbUnavailableError。"""
    path = shutil.which("adb")
    if path:
        return path

    print("未找到 adb，请先安装 Android Platform-Tools：", file=sys.stderr)
    if sys.platform == "darwin":
        print("  方式一: brew install --cask android-platform-tools", file=sys.stderr)
        print(
            "  方式二: 下载 https://dl.google.com/android/repository/platform-tools-latest-darwin.zip",
            file=sys.stderr,
        )
        print("          解压后把 platform-tools 目录加入 PATH", file=sys.stderr)
    elif sys.platform == "win32":
        print(
            "  下载 https://dl.google.com/android/repository/platform-tools-latest-windows.zip",
            file=sys.stderr,
        )
        print(
            "  解压到任意目录（如 C:\\platform-tools），再把该目录加入系统 PATH",
            file=sys.stderr,
        )
    else:
        print(
            "  下载 https://dl.google.com/android/repository/platform-tools-latest-linux.zip",
            file=sys.stderr,
        )
    raise AdbUnavailableError("adb 不可用")


def _run_error(args: tuple[str, ...], stderr: bytes, returncode: int) -> AdbError:
    msg = stderr.decode("utf-8", errors="replace").strip()
    if not msg:
        msg = f"exit status {returncode}"
    return AdbError(f"adb {' '.join(args)} 失败: {msg}")


def run_adb_bytes(adb_path: str, *args: str) -> bytes:
    """执行 adb 命令并返回原始标准输出字节。"""
    try:
        proc = subprocess.run(
            [adb_path, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as e:
        raise AdbError(f"adb {' '.join(args)} 失败: {e}") from e
    if proc.returncode != 0:
        raise _run_error(args, proc.stderr, proc.returncode)
    return proc.stdout


def run_adb(adb_path: str, *args: str) -> str:
    """执行 adb 命令并返回 UTF-8 标准输出文本。"""
    return run_adb_bytes(adb_path, *args).decode("utf-8", errors="replace")


def run_adb_stream(adb_path: str, *args: str) -> int:
    """执行 adb 命令并把输出直接透传到终端，返回退出码。"""
    try:
        proc = subprocess.run([adb_path, *args], check=False)
    except OSError as e:
        raise AdbError(f"adb {' '.join(args)} 失败: {e}") from e
    return proc.returncode


def check_device(adb_path: str) -> None:
    """检查 adb 设备状态，给出针对常见问题的中文指引。"""
    out = run_adb(adb_path, "devices")
    devices: List[str] = []
    unauthorized: List[str] = []
    for line in out.split("\n"):
        fields = line.split()
        if len(fields) != 2:
            continue
        serial, state = fields
        if state == "device":
            devices.append(serial)
        elif state == "unauthorized":
            unauthorized.append(serial)

    if unauthorized:
        raise AdbError(
            f"设备 {unauthorized[0]} 未授权：请查看手机屏幕上的「允许 USB 调试」弹窗并勾选确认"
        )
    if not devices:
        raise AdbError(
            "未检测到已授权设备：请确认 USB 已连接、手机已开启「开发者选项 → USB 调试」，并在弹窗中允许本电脑调试"
        )
    if len(devices) > 1:
        raise AdbError(
            f"检测到多台设备（{', '.join(devices)}），请先只保留一台连接"
        )
