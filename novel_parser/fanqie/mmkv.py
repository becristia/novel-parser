"""番茄 crypt_key MMKV 文件解析与密钥选择。"""

from __future__ import annotations

import struct
from typing import Dict, Optional, Tuple

# 番茄 crypt_key MMKV 文件在头 8 字节（4 字节 actualSize + 4 字节标志）后，
# 以追加方式存放变长条目：[keyLen varint][key][valueLen varint][value]。
# 同一个 key 出现多次时，文件末尾的条目为最新值（v7.4.5.32 实证）。
MMKV_HEADER_LEN = 8


def read_varint(data: bytes) -> Optional[Tuple[int, int]]:
    """读取 protobuf 风格的无符号变长整数，返回 (值, 消耗字节数)。"""
    value = 0
    shift = 0
    for i in range(min(len(data), 10)):
        byte = data[i]
        if shift >= 64 or (shift == 63 and byte > 1):
            return None
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            if value > 0x7FFFFFFFFFFFFFFF:
                return None
            return value, i + 1
        shift += 7
    return None


def parse_mmkv(data: bytes) -> Dict[str, str]:
    """解析 MMKV 数据文件，返回每个 key 的最新值。"""
    if len(data) < MMKV_HEADER_LEN:
        raise ValueError(f"MMKV 文件过短（{len(data)} 字节）")

    declared = struct.unpack_from("<I", data, 0)[0]
    if declared != 0 and declared > len(data):
        raise ValueError(f"MMKV 声明大小 {declared} 超过文件长度 {len(data)}")

    entries: Dict[str, str] = {}
    pos = MMKV_HEADER_LEN
    while pos < len(data):
        if data[pos] == 0:
            break  # 文件尾部零填充

        parsed = read_varint(data[pos:])
        if parsed is None:
            raise ValueError(f"MMKV 键长度解析失败（偏移 {pos}）")
        klen, consumed = parsed
        pos += consumed
        if klen <= 0 or klen > len(data) - pos:
            raise ValueError(f"MMKV 键长度非法（偏移 {pos}，长度 {klen}）")
        key = data[pos:pos + klen].decode("utf-8", errors="surrogateescape")
        pos += klen

        parsed = read_varint(data[pos:])
        if parsed is None:
            raise ValueError(f"MMKV 值长度解析失败（key {key!r}，偏移 {pos}）")
        vlen, consumed = parsed
        pos += consumed
        if vlen < 0 or vlen > len(data) - pos:
            raise ValueError(f"MMKV 值长度非法（key {key!r}，长度 {vlen}）")
        value = data[pos:pos + vlen].decode("utf-8", errors="surrogateescape")
        pos += vlen
        entries[key] = value  # 后写入覆盖先写入

    if not entries:
        raise ValueError("MMKV 文件中没有可解析的条目")
    return entries


def clean_mmkv_key(value: str) -> str:
    """去掉 MMKV 值中的 '@' 前缀，得到传给 native decrypt 的密钥。"""
    value = value.strip()
    if value.startswith("@"):
        value = value[1:]
    if not value:
        raise ValueError("密钥为空")
    return value


def select_decrypt_key(
    entries: Dict[str, str], key_version: int, max_meta: int
) -> Tuple[str, int]:
    """按 App 规则选择 key_v2_<keyVersion>_<metaVersion>。"""
    exact = f"key_v2_{key_version}_{max_meta}"
    if exact in entries:
        try:
            return clean_mmkv_key(entries[exact]), max_meta
        except ValueError as e:
            raise ValueError(f"{exact} 值无效: {e}") from e

    prefix = f"key_v2_{key_version}_"
    best_meta = -1
    best_value = ""
    for key, value in entries.items():
        if not key.startswith(prefix):
            continue
        try:
            meta = int(key[len(prefix):], 10)
        except ValueError:
            continue
        if meta > max_meta or meta <= best_meta:
            continue
        best_meta, best_value = meta, value
    if best_meta < 0:
        raise ValueError(
            f"MMKV 中未找到 key_v2_{key_version}_{max_meta}（请先打开番茄 App 同步章节密钥后再试）"
        )
    try:
        key = clean_mmkv_key(best_value)
    except ValueError as e:
        raise ValueError(f"key_v2_{key_version}_{best_meta} 值无效: {e}") from e
    return key, best_meta
