#!/usr/bin/env bash
# 启动 novel-parser 的 Python 实现；按需选择 Python 3.9+ 与 pycryptodome。
# 用法: novel.sh <qimao|fanqie> [命令与参数...]
set -euo pipefail

usage() {
  echo "用法: $0 <qimao|fanqie> [命令与参数...]" >&2
  echo "示例: $0 qimao list" >&2
  echo "      $0 fanqie extract <bookId> -o './output/书名' --title '书名'" >&2
}

if [ $# -lt 1 ]; then
  usage
  exit 2
fi

kind=$1
shift
case "$kind" in
  qimao|fanqie) ;;
  *) usage; exit 2 ;;
esac

SCRIPT_DIR=$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SKILL_DIR=$(cd -P "$SCRIPT_DIR/.." && pwd)
REPO_ROOT=$(cd -P "$SKILL_DIR/../.." && pwd)

valid_python() {
  [ -n "${1:-}" ] || return 1
  command -v "$1" >/dev/null 2>&1 || return 1
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

find_venv_python() {
  for candidate in "$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/.venv/Scripts/python.exe"; do
    if [ -x "$candidate" ] && valid_python "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

PY=""
if [ -n "${NOVEL_PYTHON:-}" ]; then
  if valid_python "$NOVEL_PYTHON"; then
    PY="$NOVEL_PYTHON"
  else
    echo "NOVEL_PYTHON 不是可用的 Python 3.9+: $NOVEL_PYTHON" >&2
    exit 1
  fi
else
  if PY=$(find_venv_python); then
    :
  else
    PY=""
    for name in python3 python; do
      candidate=$(command -v "$name" 2>/dev/null || true)
      if [ -n "$candidate" ] && valid_python "$candidate"; then
        PY="$candidate"
        break
      fi
    done
  fi
fi

if [ -z "$PY" ]; then
  echo "未找到 Python 3.9+：请安装 Python 3.9 或更高版本后重试。" >&2
  exit 1
fi

if ! "$PY" -c 'import Crypto' >/dev/null 2>&1; then
  echo "未找到 pycryptodome，正在准备仓库本地 .venv 并安装依赖..." >&2
  VENV_PY=""
  if VENV_PY=$(find_venv_python); then
    :
  else
    VENV_PY=""
    if [ -e "$REPO_ROOT/.venv" ]; then
      echo "仓库 .venv 已存在但不是可用的 Python 3.9+ 环境，请手动修复或删除后重试。" >&2
      exit 1
    fi
    "$PY" -m venv "$REPO_ROOT/.venv" || {
      echo "创建 $REPO_ROOT/.venv 失败，请手动执行：$PY -m venv \"$REPO_ROOT/.venv\"" >&2
      exit 1
    }
    if ! VENV_PY=$(find_venv_python); then
      echo "创建虚拟环境后未找到 Python 解释器：$REPO_ROOT/.venv" >&2
      exit 1
    fi
  fi

  "$VENV_PY" -m pip install -r "$REPO_ROOT/requirements.txt" >&2 || {
    echo "安装依赖失败。请手动执行：" >&2
    echo "  \"$VENV_PY\" -m pip install -r \"$REPO_ROOT/requirements.txt\"" >&2
    exit 1
  }
  PY="$VENV_PY"
  if ! "$PY" -c 'import Crypto' >/dev/null 2>&1; then
    echo "依赖安装后仍无法导入 Crypto，请检查 pycryptodome 安装。" >&2
    exit 1
  fi
fi

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*|Windows_NT) pathsep=';' ;;
  *) pathsep=':' ;;
esac
export PYTHONPATH="$REPO_ROOT${PYTHONPATH:+$pathsep$PYTHONPATH}"
export PYTHONUTF8="${PYTHONUTF8:-1}"
exec "$PY" -m novel_parser "$kind" "$@"
