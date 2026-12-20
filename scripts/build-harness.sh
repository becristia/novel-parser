#!/usr/bin/env bash
# 从 Java 源码编译设备端解密 harness dex（随 Python 包分发）。
# 需要 JDK javac 与 Android SDK build-tools 中的 d8。
set -euo pipefail
cd "$(dirname "$0")/.."

JAVAC="${JAVAC:-$(command -v javac || true)}"
if [ -z "$JAVAC" ]; then
  echo "未找到 javac：请安装 JDK 17+ 并加入 PATH" >&2
  exit 1
fi

D8="${D8:-$(command -v d8 || true)}"
if [ -z "$D8" ]; then
  for base in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" "$HOME/Library/Android/sdk" "$HOME/Android/Sdk"; do
    [ -n "$base" ] && [ -d "$base/build-tools" ] || continue
    candidate=$(ls -1d "$base"/build-tools/*/d8 2>/dev/null | sort -V | tail -n 1 || true)
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      D8="$candidate"
      break
    fi
  done
fi
if [ -z "$D8" ]; then
  echo "未找到 d8：请安装 Android SDK build-tools 并设置 ANDROID_HOME" >&2
  exit 1
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/classes"

"$JAVAC" --release 8 -Xlint:-options -encoding UTF-8 \
  -d "$WORK/classes" novel_parser/fanqie/harness/FanqieDecrypt.java
"$D8" --min-api 21 --output "$WORK" "$WORK"/classes/*.class
cp "$WORK/classes.dex" novel_parser/fanqie/harness/decrypt.dex
echo "已生成 novel_parser/fanqie/harness/decrypt.dex ($(wc -c < novel_parser/fanqie/harness/decrypt.dex) 字节)"
