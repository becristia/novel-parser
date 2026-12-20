"""七猫章节文件格式解析与解密。

文件结构（com.kmxs.reader v8.13 实证）:
    文件内容 = Base64 文本
    Base64 解码后 = [16 字节 ASCII IV] + [AES-128-CBC 密文, PKCS7 填充]

密钥 ``242ccb8230d709e1`` 的获取路径（逆向结论）:
    libcommon-encryption.so 中 AKeyGenerator::init() 将内嵌 SegmentE 数据
    "242ccb82" 与立即数 "d709e1" 拼接为 16 字符串，native decode() 再回调
    Java 层 com.km.encryption.aes.AESManager.decrypt(byte[], String) 完成解密。
"""

from __future__ import annotations

import base64
import re

from Crypto.Cipher import AES

# AES-128-CBC 密钥（ASCII 原始字节）
CHAPTER_KEY = b"242ccb8230d709e1"

_IV_LEN = 16
_BLOCK = 16


class ChapterDecryptError(Exception):
    """章节文件解密失败。"""


def _pkcs7_unpad(data: bytes) -> bytes:
    if not data:
        raise ChapterDecryptError("空明文")
    n = data[-1]
    if not (1 <= n <= _BLOCK) or data[-n:] != bytes([n]) * n:
        raise ChapterDecryptError(
            f"PKCS7 填充非法 (末字节 {n})，密钥或格式可能已变更"
        )
    return data[:-n]


def decrypt_chapter_bytes(raw: bytes) -> bytes:
    """解密单个章节文件的原始字节（Base64 文本），返回 UTF-8 明文字节。"""
    try:
        cleaned = b"".join(raw.split())
        data = base64.b64decode(cleaned, validate=True)
    except Exception as e:
        raise ChapterDecryptError(f"Base64 解码失败: {e}") from e
    if len(data) <= _IV_LEN or (len(data) - _IV_LEN) % _BLOCK != 0:
        raise ChapterDecryptError(
            f"数据长度异常: 总长 {len(data)}，密文段 {len(data) - _IV_LEN} 非 16 对齐"
        )
    iv, ciphertext = data[:_IV_LEN], data[_IV_LEN:]
    plain = AES.new(CHAPTER_KEY, AES.MODE_CBC, iv=iv).decrypt(ciphertext)
    return _pkcs7_unpad(plain)


def decrypt_chapter_file(path: str) -> str:
    """读取并解密章节文件，返回文本。失败抛 ChapterDecryptError。"""
    with open(path, "rb") as f:
        raw = f.read()
    plain = decrypt_chapter_bytes(raw)
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ChapterDecryptError(
            "解密结果不是合法 UTF-8，密钥或格式可能已变更"
        ) from e


# 章标题行：第X章/节/回/篇（中文或阿拉伯数字编号）
_TITLE_RE = re.compile(
    r"^\s*第[0-9零一二三四五六七八九十百千万两]+[章节回篇][^\n]{0,50}$"
)


def guess_title(text: str, fallback: str) -> str:
    """从正文开头猜测章节标题；找不到时返回 fallback。"""
    for line in text.split("\n")[:3]:
        line = line.strip()
        if _TITLE_RE.match(line):
            return line
        if line:
            break  # 第一行非空且不是标题，认为无标题行
    return fallback
