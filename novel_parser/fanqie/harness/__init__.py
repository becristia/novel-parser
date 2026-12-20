"""设备端 app_process harness 调度与二进制结果协议解析。"""

from __future__ import annotations

import json
import os
import posixpath
import re
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from ...adb import AdbError, run_adb, shell_quote

# decrypt.dex 由 scripts/build-harness.sh 从 FanqieDecrypt.java 编译，运行时推送到
# 设备 /data/local/tmp 并通过 app_process 调用。
DECRYPT_DEX_PATH = Path(__file__).resolve().parent / "decrypt.dex"

HARNESS_CLASS = "FanqieDecrypt"
_INT_RE = re.compile(r"^[+-]?[0-9]+$")


class HarnessProtocolError(ValueError):
    """设备端解密结果协议错误。"""


@dataclass
class HarnessRuntime:
    adb_path: str
    work_dir: str
    dex_remote: str
    apk_path: str
    lib_path: str
    max_meta: int = 0

    def close(self) -> None:
        try:
            run_adb(self.adb_path, "shell", "rm", "-rf", self.work_dir)
        except AdbError:
            pass


def push_file(adb_path: str, local: str, remote: str) -> None:
    run_adb(adb_path, "push", local, remote)


def pull_file(adb_path: str, remote: str, local: str) -> None:
    run_adb(adb_path, "pull", remote, local)


def harness_command(dex_remote: str, apk_path: str, subcmd: str) -> str:
    return (
        "CLASSPATH="
        + shell_quote(dex_remote + ":" + apk_path)
        + " app_process /system/bin "
        + HARNESS_CLASS
        + " "
        + subcmd
    )


def new_harness_runtime(
    adb_path: str, apk_path: str, lib_path: str, tmp_dir: str
) -> HarnessRuntime:
    """创建临时目录、推送 dex 并查询 native 支持的 meta key 版本。"""
    work_dir = posixpath.join(
        "/data/local/tmp", f"fanqie-extract-{os.getpid()}-{time.time_ns()}"
    )
    try:
        run_adb(adb_path, "shell", "mkdir", "-p", work_dir)
    except AdbError as e:
        raise RuntimeError(f"创建设备临时目录失败: {e}") from e

    runtime = HarnessRuntime(
        adb_path=adb_path,
        work_dir=work_dir,
        dex_remote=posixpath.join(work_dir, "decrypt.dex"),
        apk_path=apk_path,
        lib_path=lib_path,
    )
    try:
        try:
            dex_bytes = DECRYPT_DEX_PATH.read_bytes()
        except OSError as e:
            raise RuntimeError(f"读取内嵌解密 harness 失败: {e}") from e
        local_dex = os.path.join(tmp_dir, "decrypt.dex")
        fd = os.open(local_dex, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(dex_bytes)
        try:
            push_file(adb_path, local_dex, runtime.dex_remote)
        except AdbError as e:
            raise RuntimeError(f"推送设备端解密 harness 失败: {e}") from e
        runtime.max_meta = run_max_meta_version(
            adb_path, runtime.dex_remote, apk_path, lib_path
        )
    except Exception:
        runtime.close()
        raise
    return runtime


def run_max_meta_version(
    adb_path: str, dex_remote: str, apk_path: str, lib_path: str
) -> int:
    cmd = harness_command(dex_remote, apk_path, "maxver " + shell_quote(lib_path))
    try:
        out = run_adb(adb_path, "shell", cmd)
    except AdbError as e:
        raise RuntimeError(f"查询 native getMaxMetaKeyVersion 失败: {e}") from e

    for line in out.split("\n"):
        line = line.strip()
        if not line:
            continue
        if _INT_RE.match(line):
            return int(line, 10)
    raise RuntimeError(
        f"解析 getMaxMetaKeyVersion 输出失败: {json.dumps(out.strip(), ensure_ascii=False)}"
    )


def run_decrypt_batch(
    adb_path: str,
    dex_remote: str,
    apk_path: str,
    lib_path: str,
    key: str,
    meta_version: int,
    remote_in: str,
    remote_out: str,
) -> None:
    subcmd = (
        "decrypt "
        + shell_quote(lib_path)
        + " "
        + shell_quote(key)
        + " "
        + str(meta_version)
        + " "
        + shell_quote(remote_in)
        + " "
        + shell_quote(remote_out)
    )
    cmd = harness_command(dex_remote, apk_path, subcmd)
    try:
        run_adb(adb_path, "shell", cmd)
    except AdbError as e:
        raise RuntimeError(f"设备端 native 解密失败: {e}") from e


def parse_harness_results(
    data: bytes, expected: int
) -> Tuple[List[Optional[bytes]], List[Optional[BaseException]]]:
    """解析 FanqieDecrypt 的二进制输出协议。"""
    results: List[Optional[bytes]] = [None] * expected
    errors: List[Optional[BaseException]] = [None] * expected
    pos = 0
    total = len(data)
    for i in range(expected):
        if total - pos < 4:
            raise HarnessProtocolError(f"解密输出截断（第 {i + 1} 条）")
        length = struct.unpack_from(">i", data, pos)[0]
        pos += 4
        if length < 0:
            if total - pos < 4:
                raise HarnessProtocolError(f"解密错误帧截断（第 {i + 1} 条）")
            msg_len = struct.unpack_from(">i", data, pos)[0]
            pos += 4
            if msg_len < 0 or msg_len > total - pos:
                raise HarnessProtocolError(
                    f"解密错误信息截断（第 {i + 1} 条）"
                )
            errors[i] = RuntimeError(
                data[pos:pos + msg_len].decode("utf-8", errors="replace")
            )
            pos += msg_len
            continue
        if length > total - pos:
            raise HarnessProtocolError(f"解密结果截断（第 {i + 1} 条）")
        results[i] = data[pos:pos + length]
        pos += length
    if pos != total:
        raise HarnessProtocolError(f"解密输出存在多余数据（{total - pos} 字节）")
    return results, errors
