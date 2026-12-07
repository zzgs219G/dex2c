#!/usr/bin/env bash
# 本地模拟 CI 的 skeleton job（有 NDK 时能完整跑通）。
#
# 用途：CI 红了但看不到日志时，先本地复现 —— 避免"改一次推一次再猜"。
# 本地没 NDK 时只做 Python 层（生成工程 + 断言生成内容），编译阶段跳过。
#
# 用法：.github/scripts/local-ci.sh [NDK目录]
set -uo pipefail

REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_DIR"

NDK="${1:-${ANDROID_NDK_HOME:-/data/data/com.termux/files/usr/opt/android-ndk-r29}}"
WORK="${TMPDIR:-$HOME/.d2c-local-ci}"
rm -rf "$WORK"; mkdir -p "$WORK"

fail=0
step() { printf "\n=== %s ===\n" "$1"; }
check() { if [ "$1" -eq 0 ]; then echo "✅ $2"; else echo "❌ $2"; fail=1; fi; }

step "1. 生成工程（动态注册）"
python3 .github/scripts/gen_project.py "$WORK/dyn"
check $? "gen_project --dynamic"

step "2. 生成工程（静态注册）"
python3 .github/scripts/gen_project.py "$WORK/static" --static
check $? "gen_project --static"

step "3. 断言生成内容（不需要 NDK）"
# 动态注册的 extern 必须是 extern "C"
if grep -qE '^extern [^"]' "$WORK/dyn/jni/nc/DynamicRegister.cpp"; then
  echo "❌ DynamicRegister.cpp 有裸 extern（应为 extern \"C\"）"
  grep -m3 '^extern [^"]' "$WORK/dyn/jni/nc/DynamicRegister.cpp"
  fail=1
else
  echo "✅ extern 都是 extern \"C\""
fi
# 函数定义带段属性
if grep -q "D2C_METHOD_SECTION" "$WORK/dyn/jni/nc/Java_com_fixture_Base_label__.cpp"; then
  echo "✅ 函数定义带 D2C_METHOD_SECTION"
else
  echo "❌ 函数定义缺 D2C_METHOD_SECTION"
  fail=1
fi

if [ -x "$NDK/ndk-build" ]; then
  for variant in dyn static; do
    step "4. ndk-build（$variant）"
    "$NDK/ndk-build" -C "$WORK/$variant" -j"$(nproc 2>/dev/null || echo 4)" \
      > "$WORK/build-$variant.log" 2>&1
    rc=$?
    if [ $rc -ne 0 ]; then
      echo "❌ ndk-build 失败（$variant），最后 40 行："
      tail -40 "$WORK/build-$variant.log"
      fail=1
      continue
    fi
    echo "✅ ndk-build（$variant）"
    SO="$WORK/$variant/libs/arm64-v8a/libstub.so"
    [ -f "$SO" ] && echo "   so: $(stat -c%s "$SO" 2>/dev/null || stat -f%z "$SO") B"

    step "5. 校验符号（$variant）"
    mode=$([ "$variant" = dyn ] && echo --dynamic || echo --static)
    bash .github/scripts/verify-symbols.sh "$NDK" "$SO" "$mode" | tail -4
    check $? "verify-symbols $mode"

    step "6. 校验段（$variant）"
    bash .github/scripts/verify-section.sh "$NDK" "$SO" | tail -3
    check $? "verify-section"
  done
else
  echo "⚠️  没有 NDK（$NDK），跳过编译与 so 校验"
  echo "   有 NDK 时传路径：$0 /path/to/ndk"
fi

step "结果"
if [ "$fail" -eq 0 ]; then
  echo "✅ 本地 CI 模拟全部通过"
else
  echo "❌ 本地 CI 模拟有失败项"
fi
exit "$fail"
