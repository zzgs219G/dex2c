#!/usr/bin/env bash
# 校验业务方法的段属性生效。
#
# ## 2026-12 重写原因（这是 Build workflow 一直红的真因）
#
# 段名从 `.ncc` 改成 `.text.ncc` 后，`.text.*` 会被链接器合并进 `.text`
# —— 最终 so 的段表里**根本没有 `.ncc` 段**。旧版脚本还在 `awk '$1==".ncc"'`，
# 永远拿到 0，于是每次 CI 都报"`.ncc` 段为空或不存在"。
#
# 而当时我在查 NDK 路径、PATH、local 变量……全找错方向了。
# 教训：CI 红了先看清**错误信息本身**说的是什么，别急着猜根因。
#
# ## 现在怎么验
#
# 段合并后无法从段表验证，改用两个层面：
#
#   ① 中间产物（obj/ 下未链接的 .o）里必须**有** `.text.ncc` 段
#      —— 证明 section 属性真的生效了
#   ② 最终 so 里不能出现 `ncc` 字样
#      —— 证明它被合并了、没有留指纹
#
# 这比旧版更好：同时验证"属性生效"和"指纹消除"两件事。
#
# 用法：verify-section.sh <NDK目录> <so路径> [obj目录]
set -euo pipefail

NDK="${1:?需要 NDK 目录}"
SO="${2:?需要 so 路径}"
OBJDIR="${3:-}"

# 自己在 NDK 里找工具，不拼死路径 —— prebuilt 目录名随宿主平台变
find_tool() {
  name="$1"
  for cand in "$NDK"/toolchains/llvm/prebuilt/*/bin/"$name"; do
    if [ -x "$cand" ]; then echo "$cand"; return 0; fi
  done
  return 1
}

SZ="$(find_tool llvm-size)" || true
READELF="$(find_tool llvm-readelf)" || true
if [ -z "$SZ" ] || [ -z "$READELF" ]; then
  echo "❌ 在 [$NDK] 里找不到 llvm-size / llvm-readelf"
  ls -d "$NDK"/toolchains/llvm/prebuilt/* 2>/dev/null || echo "   （无 prebuilt 目录）"
  exit 1
fi
[ -f "$SO" ] || { echo "❌ 找不到 so: $SO"; exit 1; }

fail=0

# ── ① 最终 so 的段构成 ────────────────────────────────────────────────
echo "--- 最终 so 段构成 ---"
"$SZ" -A "$SO" | awk 'NR>1 && $2+0>0 {printf "  %-16s %8d B\n", $1, $2}' \
  | sort -k2 -nr | head -10

TEXT=$("$SZ" -A "$SO" | awk '$1==".text"{print $2+0}')
TEXT=${TEXT:-0}
echo "--- .text = $TEXT B ---"

if [ "$TEXT" -le 0 ]; then
  echo "❌ .text 段为空 —— 编译或链接有问题"
  fail=1
fi

# ── ② 最终 so 里不得留 ncc 指纹 ───────────────────────────────────────
if "$READELF" -S "$SO" | grep -qE "\.ncc|ncc\b" ; then
  echo "❌ 最终 so 的段表里出现了 ncc 字样 —— 指纹没消除"
  "$READELF" -S "$SO" | grep -E "\.ncc|ncc\b"
  fail=1
else
  echo "✅ 最终 so 段表无 ncc 字样（已合并进 .text）"
fi

# ── ③ 中间产物里必须有 .text.ncc ──────────────────────────────────────
if [ -n "$OBJDIR" ] && [ -d "$OBJDIR" ]; then
  O=$(find "$OBJDIR" -name "*.o" | head -1)
  if [ -n "$O" ]; then
    if "$READELF" -S "$O" 2>/dev/null | grep -q "\.text\.ncc"; then
      echo "✅ 中间产物 .o 里有 .text.ncc 段（section 属性生效）"
    else
      echo "❌ 中间产物 .o 里没有 .text.ncc 段"
      echo "   section 属性没生效 —— 检查 Dex2C.h 的 D2C_METHOD_SECTION"
      "$READELF" -S "$O" 2>/dev/null | grep -E "\.text" | head -5
      fail=1
    fi
  fi
else
  echo "⚠️  未提供 obj 目录，跳过中间产物检查"
  echo "   （只有最终 so 时，无法区分"属性生效后被合并"和"属性压根没生效"）"
fi

if [ "$fail" -eq 0 ]; then
  echo "✅ 段检查通过"
fi
exit "$fail"
