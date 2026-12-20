"""七猫整书处理：批量解密、排序、TXT / EPUB 组装。"""

from __future__ import annotations

import os
from typing import List, Tuple

from ..book import Chapter, Failure
from .chapter import ChapterDecryptError, decrypt_chapter_file, guess_title


def _sort_key(name: str) -> Tuple[int, int, str]:
    """文件名排序：全数字命名按数值，否则按字典序排在后。"""
    stem = os.path.splitext(name)[0]
    if stem and all("0" <= ch <= "9" for ch in stem):
        return (0, int(stem), "")
    return (1, 0, stem)


def load_book(input_dir: str) -> Tuple[List[Chapter], List[Failure]]:
    """解密目录下全部 .txt 章节文件。

    返回 (chapters, failures)：chapters 按文件名顺序排列，failures 为解密失败清单。
    """
    with os.scandir(input_dir) as entries:
        files = sorted(
            e.name
            for e in entries
            if not e.is_dir(follow_symlinks=False) and e.name.lower().endswith(".txt")
        )
    if not files:
        raise FileNotFoundError(f"{input_dir} 下没有 .txt 章节文件")

    files.sort(key=_sort_key)
    chapters: List[Chapter] = []
    failures: List[Failure] = []
    for i, fname in enumerate(files, 1):
        path = os.path.join(input_dir, fname)
        try:
            text = decrypt_chapter_file(path)
        except (ChapterDecryptError, OSError) as e:
            failures.append(Failure(name=fname, error=e))
            continue
        title = guess_title(text, fallback=f"第 {i} 章")
        chapters.append(
            Chapter(
                name=os.path.splitext(fname)[0],
                title=title,
                text=text.strip(),
            )
        )
    return chapters, failures
