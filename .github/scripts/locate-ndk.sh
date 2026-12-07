#!/usr/bin/env bash
# 在 runner 上定位 NDK，输出其路径到 GITHUB_OUTPUT / GITHUB_PATH。
#
# ## 为什么单独抽出来
#
# 第一版直接在 workflow 里写：
#
#     NDK="$ANDROID_SDK_ROOT/ndk/29.0.14206865"
#
# CI 实测 `$ANDROID_SDK_ROOT` **是空的**，于是 NDK="/ndk/29.0.14206865"，
# 判断失败 → 回退到写死的 /usr/local/lib/android/sdk/... → 也不存在。
# 结果：Locate NDK 这一步表面"✓"，但 outputs.ndk 是死值，
# 下游 verify-symbols.sh 拿到一个不存在的目录，报
#   "NDK 目录存在吗：否"。
#
# 现在改成：从多个候选根 glob 找，找不到就列出实际结构再失败。
#
# ## 为什么优先 r29
#
# 消费方 artifact-pipeline 固定 r29（29.0.14206865），理由是它与
# tools/nox.zip 里的 libnox.a（Amice bundle 自带 r29 编）同版本，
# 消除跨版本混链。我们发的包最终要和消费方的产物链接，版本必须一致。
#
# 也顺带把 build-tools 加进 PATH —— zipalign 在那里，dcc.py 的
# find_zipalign() 只在 aarch64 上回退自带静态版，x86_64 会 Exec format error。
set -euo pipefail

PREFERRED_VER="29.0.14206865"

# 候选 SDK 根目录（runner 上位置随镜像变，全都试一遍）
ROOTS=(
  "/usr/local/lib/android/sdk"
  "${ANDROID_SDK_ROOT:-}"
  "${ANDROID_HOME:-}"
  "$HOME/android-sdk"
  "/opt/android-sdk"
)

NDK=""
for root in "${ROOTS[@]}"; do
  [ -n "$root" ] || continue
  [ -d "$root/ndk" ] || continue
  # 优先精确版本
  if [ -d "$root/ndk/$PREFERRED_VER" ]; then
    NDK="$root/ndk/$PREFERRED_VER"
    break
  fi
  # 其次任意版本（按版本号倒序取最新）
  cand="$(ls -d "$root"/ndk/*/ 2>/dev/null | sort -V | tail -1)"
  if [ -n "$cand" ] && [ -d "$cand" ]; then
    NDK="${cand%/}"
    echo "⚠️  没找到 r29（$PREFERRED_VER），回退到 $NDK"
    echo "   注意：与消费方 NDK 版本不一致可能导致链接期差异"
    break
  fi
done

if [ -z "$NDK" ] || [ ! -d "$NDK" ]; then
  echo "::error::runner 上找不到 NDK"
  echo "已尝试的根目录："
  for root in "${ROOTS[@]}"; do
    [ -n "$root" ] && echo "  $root : $([ -d "$root" ] && echo 存在 || echo 不存在)"
  done
  echo "实际可见的 SDK 结构："
  ls -d /usr/local/lib/android/sdk 2>/dev/null && ls -d /usr/local/lib/android/sdk/ndk/* 2>/dev/null
  ls -d "$ANDROID_HOME" 2>/dev/null && ls -d "$ANDROID_HOME"/ndk/* 2>/dev/null
  exit 1
fi

NKB="$NDK/ndk-build"
if [ ! -x "$NKB" ]; then
  echo "::error::$NDK 里没有可执行的 ndk-build"
  ls -la "$NDK" | head -20
  exit 1
fi

echo "NDK: $NDK"
"$NKB" --version | head -2 || true

# 输出给后续 step
if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "ndk=$NDK" >> "$GITHUB_OUTPUT"
else
  echo "（本地运行，跳过 GITHUB_OUTPUT）"
fi
if [ -n "${GITHUB_PATH:-}" ]; then
  echo "$NDK" >> "$GITHUB_PATH"
else
  export PATH="$NDK:$PATH"
fi

# ── build-tools（zipalign）─────────────────────────────────────────────
SDK_ROOT="$(dirname "$(dirname "$NDK")")"
BT=""
if [ -d "$SDK_ROOT/build-tools" ]; then
  BT="$(ls -d "$SDK_ROOT"/build-tools/*/ 2>/dev/null | sort -V | tail -1)"
  BT="${BT%/}"
fi

if [ -n "$BT" ] && [ -x "$BT/zipalign" ]; then
  echo "build-tools: $BT"
  if [ -n "${GITHUB_PATH:-}" ]; then
    echo "$BT" >> "$GITHUB_PATH"
  else
    export PATH="$BT:$PATH"
  fi
else
  echo "::warning::build-tools 里没有 zipalign（$SDK_ROOT/build-tools）"
  echo "   下一步 dcc.py 会回退自带的 aarch64 静态版 —— x86_64 上会 Exec format error"
fi
