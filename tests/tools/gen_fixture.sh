#!/usr/bin/env bash
# 从 Java 源重新生成 fixture.dex。
#
# 这是**维护者工具**，不是测试的一部分：tests/run.py 只读现成的 fixture.dex，
# 不依赖 java/dx。理由——CI 与 Termux 都不该为跑转译回归装上 JDK + dx，
# 而 fixture 只在"要覆盖新指令"时才需要重新生成。
#
# 依赖（三者缺一不可）：
#   javac  --release 8   必须 ≤ 8：dx 不认 class file version 52 以上
#                        （实测 javac 21 默认 65.0 → "unsupported class file version 65.0"）
#   dx.jar 或 d8         本仓库不带。任选其一，从已安装的 build-tools 取：
#                          $ANDROID_HOME/build-tools/<ver>/lib/dx.jar
#                          $ANDROID_HOME/build-tools/<ver>/lib/d8.jar
#                        通过环境变量 DX_JAR 指定，或放在 PATH 里叫 dx。
#
# 用法：
#   DX_JAR=/path/to/dx.jar ./tests/tools/gen_fixture.sh
#
# 生成后必做：
#   1) 更新 fixtures/fixture.dex.sha256（脚本会打印新值）
#   2) 重生成 golden：python3 tests/run.py --update-golden
#   3) 把 golden 的 diff 逐条看过再提交 —— 这是唯一能确认"变化是预期的"的环节
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
FIXTURES="$HERE/../fixtures"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if ! command -v javac >/dev/null 2>&1; then
  echo "❌ 需要 javac（任意 JDK 8+，但必须支持 --release 8）" >&2
  exit 1
fi

# --release 8 是关键：class file version 必须 ≤ 52，否则 dx 直接拒绝
javac --release 8 -nowarn -d "$WORK/classes" "$FIXTURES"/src/com/fixture/*.java

# dx 或 d8 二选一
if [[ -n "${DX_JAR:-}" && -f "${DX_JAR}" ]]; then
  java -cp "$DX_JAR" com.android.dx.command.Main --dex --output="$WORK/fixture.dex" "$WORK/classes"
elif command -v d8 >/dev/null 2>&1; then
  d8 --min-api 21 --output "$WORK" "$WORK"/classes/com/fixture/*.class
  mv "$WORK/classes.dex" "$WORK/fixture.dex"
elif command -v dx >/dev/null 2>&1; then
  dx --dex --output="$WORK/fixture.dex" "$WORK/classes"
else
  echo "❌ 找不到 dx/d8。设置 DX_JAR=/path/to/dx.jar 后重试。" >&2
  echo "   ($ANDROID_HOME/build-tools/<ver>/lib/dx.jar)" >&2
  exit 1
fi

cp "$WORK/fixture.dex" "$FIXTURES/fixture.dex"

# 记录 opcode 覆盖：fixture 的价值全在这个数字上，
# 换成"改了但覆盖退化"的样本必须立刻看得出来。
python3 - "$FIXTURES/fixture.dex" <<'PY'
import sys, hashlib, os
p = sys.argv[1]
data = open(p, 'rb').read()
print("✅ %s  (%d B)" % (p, len(data)))
print("   sha256 = %s" % hashlib.sha256(data).hexdigest())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(p)), '..', '..'))
try:
    from androguard.core.bytecodes import dvm
    vm = dvm.DalvikVMFormat(data)
    ops = set()
    for m in vm.get_methods():
        code = m.get_code()
        if not code:
            continue
        for ins in code.get_bc().get_instructions():
            ops.add(ins.get_name())
    ops = {o for o in ops if 'payload' not in o}
    print("   opcode 覆盖 = %d 种" % len(ops))
except Exception as e:
    print("   ⚠️ 统计 opcode 覆盖失败（不影响生成）: %s: %s" % (type(e).__name__, e))
PY

echo
echo "下一步："
echo "  1) 把上面的 sha256 写进 $FIXTURES/fixture.dex.sha256"
echo "  2) python3 tests/run.py --update-golden"
echo "  3) 逐条 review golden 的 diff 后再提交"
