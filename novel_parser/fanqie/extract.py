"""番茄整书提取流程：设备缓存、MMKV 密钥、native 解密与正文解析。"""

from __future__ import annotations

import json
import os
import posixpath
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..adb import AdbError, run_adb, shell_quote
from ..book import Failure
from .chapter import (
    Chapter,
    ChapterCache,
    decode_chapter_content,
    load_chapter_caches,
)
from .device import resolve_apk_path, resolve_lib_path
from .harness import (
    HarnessRuntime,
    new_harness_runtime,
    parse_harness_results,
    pull_file,
    push_file,
    run_decrypt_batch,
)
from .mmkv import parse_mmkv, select_decrypt_key

_BOOK_ID_RE = re.compile(r"^[0-9]+$")


@dataclass
class Result:
    book_name: str = ""
    chapters: List[Chapter] = field(default_factory=list)
    failures: List[Failure] = field(default_factory=list)


@dataclass(frozen=True)
class _KeySpec:
    key: str
    meta: int


def _write_private(path: str, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def _chapter_failure_name(cache: ChapterCache) -> str:
    if cache.name:
        return cache.name
    if cache.filename:
        return cache.filename
    return cache.chapter_id


def extract_book(adb_path: str, pkg: str, book_id: str) -> Result:
    """读取指定番茄书籍的离线缓存、MMKV 密钥并解密为章节列表。"""
    if not _BOOK_ID_RE.match(book_id):
        raise ValueError(
            f"bookId 必须是纯数字: {json.dumps(book_id, ensure_ascii=False)}"
        )

    tmp_dir = tempfile.mkdtemp(prefix="fanqie-extract-")
    try:
        return _extract_book(adb_path, pkg, book_id, tmp_dir)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _extract_book(adb_path: str, pkg: str, book_id: str, tmp_dir: str) -> Result:
    remote_book = posixpath.join(
        f"/data/data/{pkg}/files/0", "prefix_public_" + book_id
    )
    try:
        run_adb(adb_path, "shell", "test", "-d", shell_quote(remote_book))
    except AdbError as e:
        raise RuntimeError(
            f"设备上不存在该书离线缓存目录 {remote_book}（请先在番茄 App 内下载并打开书籍）"
        ) from e

    chapters_dir = os.path.join(tmp_dir, "chapters")
    os.makedirs(chapters_dir, exist_ok=True)
    try:
        run_adb(adb_path, "pull", remote_book + "/.", chapters_dir)
    except AdbError as e:
        raise RuntimeError(f"拉取章节缓存失败: {e}") from e

    remote_kv = f"/data/data/{pkg}/files/mmkv/prefix_public_crypt_key_kv_0"
    local_kv = os.path.join(tmp_dir, "crypt_key_kv_0")
    try:
        run_adb(adb_path, "pull", remote_kv, local_kv)
    except AdbError as e:
        raise RuntimeError(
            f"读取 MMKV 密钥文件 {remote_kv} 失败: {e}"
            "（请先打开番茄 App 同步章节密钥）"
        ) from e
    try:
        with open(local_kv, "rb") as f:
            kv_bytes = f.read()
        key_entries = parse_mmkv(kv_bytes)
    except (OSError, ValueError) as e:
        raise RuntimeError(f"解析 MMKV 密钥文件失败: {e}") from e

    caches, failures = load_chapter_caches(chapters_dir)
    if not caches:
        if failures:
            return Result(failures=failures)
        raise RuntimeError(
            f"离线缓存目录 {remote_book} 中没有找到可解密的章节文件"
        )

    result = Result(failures=list(failures))
    for cache in caches:
        if cache.book_name:
            result.book_name = cache.book_name
            break

    apk_path = resolve_apk_path(adb_path, pkg)
    lib_path = resolve_lib_path(adb_path, apk_path)
    runtime = new_harness_runtime(adb_path, apk_path, lib_path, tmp_dir)
    try:
        _decrypt_chapters(
            adb_path, tmp_dir, runtime, key_entries, caches, result
        )
    finally:
        runtime.close()
    return result


def _decrypt_chapters(
    adb_path: str,
    tmp_dir: str,
    runtime: HarnessRuntime,
    key_entries: Dict[str, str],
    caches: List[ChapterCache],
    result: Result,
) -> None:
    key_cache: Dict[int, _KeySpec] = {}
    groups: Dict[_KeySpec, List[int]] = {}
    group_order: List[_KeySpec] = []
    for index, cache in enumerate(caches):
        spec = key_cache.get(cache.key_version)
        if spec is None:
            try:
                key, meta = select_decrypt_key(
                    key_entries, cache.key_version, runtime.max_meta
                )
            except ValueError as e:
                result.failures.append(
                    Failure(name=_chapter_failure_name(cache), error=e)
                )
                continue
            spec = _KeySpec(key=key, meta=meta)
            key_cache[cache.key_version] = spec
        if "\n" in cache.content or "\r" in cache.content:
            result.failures.append(
                Failure(
                    name=_chapter_failure_name(cache),
                    error=RuntimeError("content 含换行，无法批量传输"),
                )
            )
            continue
        if not spec.key:
            result.failures.append(
                Failure(
                    name=_chapter_failure_name(cache),
                    error=RuntimeError("空密钥"),
                )
            )
            continue
        if spec not in groups:
            groups[spec] = []
            group_order.append(spec)
        groups[spec].append(index)

    group_order.sort(key=lambda s: (s.meta, s.key))
    decoded: List[Optional[Chapter]] = [None] * len(caches)

    for group_index, spec in enumerate(group_order):
        indices = groups[spec]
        payload = "".join(caches[index].content + "\n" for index in indices)
        local_in = os.path.join(tmp_dir, f"input_{group_index}.txt")
        _write_private(local_in, payload.encode("utf-8"))
        remote_in = posixpath.join(runtime.work_dir, f"input_{group_index}.txt")
        remote_out = posixpath.join(runtime.work_dir, f"output_{group_index}.bin")
        try:
            push_file(adb_path, local_in, remote_in)
        except AdbError as e:
            raise RuntimeError(f"上传解密输入失败: {e}") from e
        run_decrypt_batch(
            adb_path,
            runtime.dex_remote,
            runtime.apk_path,
            runtime.lib_path,
            spec.key,
            spec.meta,
            remote_in,
            remote_out,
        )
        local_out = os.path.join(tmp_dir, f"output_{group_index}.bin")
        try:
            pull_file(adb_path, remote_out, local_out)
        except AdbError as e:
            raise RuntimeError(f"拉取解密结果失败: {e}") from e
        with open(local_out, "rb") as f:
            out_bytes = f.read()
        batch_results, batch_errors = parse_harness_results(
            out_bytes, len(indices)
        )
        for n, cache_index in enumerate(indices):
            cache = caches[cache_index]
            if batch_errors[n] is not None:
                result.failures.append(
                    Failure(
                        name=_chapter_failure_name(cache),
                        error=RuntimeError(
                            f"native decrypt 失败: {batch_errors[n]}"
                        ),
                    )
                )
                continue
            raw_result = batch_results[n]
            try:
                chapter = decode_chapter_content(
                    raw_result if raw_result is not None else b"", cache
                )
            except Exception as e:
                result.failures.append(
                    Failure(name=_chapter_failure_name(cache), error=e)
                )
                continue
            decoded[cache_index] = chapter

    for chapter in decoded:
        if chapter is not None:
            result.chapters.append(chapter)
