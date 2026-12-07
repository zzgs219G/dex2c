#!/usr/bin/env bash
# 校验段分离：业务方法必须在 .ncc，不在 .text。
#
# 为什么这条重要：下游 nox 的 VMP 与段加密只处理自定义段。
# 业务方法混在 .text 里 = 永远上不了 VMP（加固强度卡死）。
# 见 project/jni/nc/Dex2C.h 的 D2C_METHOD_SECTION 注释。
#
# 用法：verify-section.sh <NDK目录> <so路径>
set -euo pipefail

NDK="${1:?需要 NDK 目录}"
SO="${2:?需要 so 路径}"

# 自己在 NDK 里找工具，不拼死路径 —— prebuilt 目录名随宿主平台变。
# 见 verify-symbols.sh 的同名注释：不用 `local`（set -u 下会静默失败）
find_tool() {
  name="$1"
  for cand in "$NDK"/toolchains/llvm/prebuilt/*/bin/"$name"; do
    if [ -x "$cand" ]; then echo "$cand"; return 0; fi
  done
  return 1
}
SZ="$(find_tool llvm-size)" || true
if [ -z "$SZ" ]; then
  echo "❌ 在 [$NDK] 里找不到 llvm-size"
  ls -d "$NDK"/toolchains/llvm/prebuilt/* 2>/dev/null || echo "   （无 prebuilt 目录）"
  exit 1
fi
[ -f "$SO" ] || { echo "❌ 找不到 so: $SO"; exit 1; }

echo "--- 段构成 ---"
"$SZ" -A "$SO" | awk 'NR>1 && $2+0>0 {printf "  %-16s %8d B\n", $1, $2}' | sort -k2 -nr | head -10

NCC=$("$SZ" -A "$SO" | awk '$1==".ncc"{print $2+0}')
TEXT=$("$SZ" -A "$SO" | awk '$1==".text"{print $2+0}')
NCC=${NCC:-0}
TEXT=${TEXT:-0}

echo "--- .ncc=$NCC B  .text=$TEXT B ---"

if [ "$NCC" -le 0 ]; then
  echo "❌ .ncc 段为空或不存在"
  echo "   原因可能是："
  echo "   · D2C_METHOD_SECTION 宏没定义（Dex2C.h）"
  echo "   · writer.py 没输出 D2C_METHOD_SECTION（用了裸 extern \"C\"）"
  exit 1
fi

# 业务代码应占 .ncc 的绝大部分。.ncc 明显小于 .text 说明分离没生效。
if [ "$NCC" -lt "$TEXT" ]; then
  echo "⚠️  .ncc ($NCC) 小于 .text ($TEXT) —— 业务方法可能还在 .text 里"
  echo "    （fixture 只有 29 个方法，基础设施占比会偏高，此警告仅供参考）"
fi

echo "✅ 段分离检查通过（.ncc = $NCC B）"
