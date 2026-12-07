#!/usr/bin/env bash
# 校验 so 的导出符号。
#
# ⚠️ 两种注册模式的导出面**不同**，不能一刀切：
#
#   --dynamic-register（默认，流水线用）
#       生成 `void Java_xxx(...)`，不带 JNIEXPORT → 受 -fvisibility=hidden
#       支配 → 变 hidden → 不导出。改由 DynamicRegister.cpp 的
#       RegisterNatives 表在 JNI_OnLoad 里注册。
#       预期导出面只有：JNI_OnLoad + Java_amimo_dcc_DccApplication_init__
#
#   静态短名（--dex2c-static-register，为 VMP 让路）
#       生成 `extern "C" JNIEXPORT ... Java_xxx` → 全部导出。
#       预期导出面：JNI_OnLoad + 所有 Java_xxx
#
# 所以本脚本检查的是**共性**：
#   1. JNI_OnLoad 必须在
#   2. 不能出现 _Z 前缀（C++ 名字修饰 = D2C_METHOD_SECTION 宏丢了 extern "C"）
#   3. 加载器符号（Java_..._init__）必须在
# 静态模式下额外要求有业务 Java_ 导出；动态模式下则要求**没有**。
#
# 用法：verify-symbols.sh <NDK目录> <so路径> [--dynamic|--static]
set -euo pipefail

NDK="${1:?需要 NDK 目录}"
SO="${2:?需要 so 路径}"
MODE="${3:---dynamic}"

# 诊断：CI 上明明传了路径却报"目录不存在"时，先确认传进来的到底是什么。
# `| cat -A` 能暴露前导空格 / 隐藏字符 —— 这类问题肉眼看不出来。
echo "参数诊断："
echo "  1(NDK) = [$NDK]"
printf '  1 原始字节: '; printf '%s' "$NDK" | cat -A
echo "  2(SO)  = [$SO]"
echo "  3(MODE)= [$MODE]"

# 自己在 NDK 里找工具，不拼死路径 —— prebuilt 目录名随宿主平台变
# （linux-x86_64 / darwin-x86_64 / linux-aarch64），钉死会在换平台时失败。
# ⚠️ 不用 `local name="$1" cand` —— `set -u` 下未赋值的 local 变量
# 在某些 bash 版本会报 unbound variable，导致函数静默返回空
# （CI 上实测：诊断信息里 "$NDK" 展开成两个空格，说明整个函数没跑对）。
find_tool() {
  name="$1"
  for cand in "$NDK"/toolchains/llvm/prebuilt/*/bin/"$name"; do
    if [ -x "$cand" ]; then echo "$cand"; return 0; fi
  done
  return 1
}
NM="$(find_tool llvm-nm)" || true
if [ -z "$NM" ]; then
  echo "❌ 在 [$NDK] 里找不到 llvm-nm"
  echo "   NDK 目录存在吗：$([ -d "$NDK" ] && echo 是 || echo 否)"
  echo "   各层结构："
  ls -d "$NDK" 2>/dev/null
  ls -d "$NDK"/toolchains 2>/dev/null
  ls -d "$NDK"/toolchains/llvm 2>/dev/null
  ls -d "$NDK"/toolchains/llvm/prebuilt/* 2>/dev/null
  echo "   或者直接用 PATH 里的：$(command -v llvm-nm || echo 无)"
  exit 1
fi
[ -f "$SO" ] || { echo "❌ 找不到 so: $SO"; exit 1; }

OUT=$(mktemp)
"$NM" -D --defined-only "$SO" > "$OUT"
echo "--- 导出符号（共 $(wc -l < "$OUT") 个）---"
cat "$OUT"

fail=0

if ! grep -q "JNI_OnLoad" "$OUT"; then
  echo "❌ 缺 JNI_OnLoad"
  echo "   实际导出（全部）："
  cat "$OUT"
  fail=1
fi

if ! grep -q "T Java_.*_init__" "$OUT"; then
  echo "❌ 缺加载器符号 Java_..._init__"
  echo "   这是 loader/DccApplication.smali 里 init() 的 JNI 入口，"
  echo "   缺了会 UnsatisfiedLinkError"
  echo "   实际导出（全部）："
  cat "$OUT"
  fail=1
fi

# D2C_METHOD_SECTION 宏必须含 extern "C"，否则这里会冒出 _Z 修饰名
if grep -qE " (T|W) _Z" "$OUT"; then
  echo "❌ 出现 C++ 名字修饰（_Z 前缀）"
  echo "   原因：D2C_METHOD_SECTION 宏缺 extern \"C\"（见 project/jni/nc/Dex2C.h）"
  grep -E " (T|W) _Z" "$OUT" | head -5
  fail=1
fi

# 业务方法导出面随注册模式变化
BIZ=$(grep -c " T Java_com_fixture_\| T Java_com_materialkolor_" "$OUT" || true)
BIZ=${BIZ:-0}

if [ "$MODE" = "--static" ]; then
  if [ "$BIZ" -le 0 ]; then
    echo "❌ 静态注册模式下应有业务方法导出（Java_com_*），实际 0 个"
    fail=1
  else
    echo "✅ 静态注册：业务方法导出 $BIZ 个"
  fi
else
  if [ "$BIZ" -gt 0 ]; then
    echo "❌ 动态注册模式下业务方法不该导出（会进 .dynsym，等于告诉逆向者"
    echo "   加固了哪些方法），实际有 $BIZ 个"
    echo "   原因：writer.py 的 dynamic_register 分支没去掉 JNIEXPORT"
    fail=1
  else
    echo "✅ 动态注册：业务方法 0 个导出（符合预期）"
  fi
fi

if [ "$fail" -eq 0 ]; then
  echo "✅ 导出符号检查通过（mode=$MODE）"
fi
rm -f "$OUT"
exit "$fail"
