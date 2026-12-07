#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 fixture dex 生成最小 NDK 工程，供云端 CI 真编验证。

不用真实 APK 的原因：APK 被 .gitignore 忽略（*.apk），不能入库；
而改 project/jni/nc/ 后必须证明"能编过"。fixture dex 覆盖 84 种 opcode，
足够触发所有代码生成路径。

两种注册模式都支持（导出面不同，CI 要分别验证）：

    python3 gen_project.py <输出目录>            # 动态注册（默认）
    python3 gen_project.py <输出目录> --static   # 静态短名

用法：python3 .github/scripts/gen_project.py <输出目录> [--static]
"""

import importlib.util
import logging
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_dcc():
    """加载仓库里的 dcc.py。

    ⚠️ 必须先把仓库根插到 sys.path[0] —— 否则本地开发机上 site-packages
    装的 androguard（4.x）会抢先，而 4.x 删了 `show_logging`，dcc.py 直接
    ImportError。CI 的干净环境天然满足，但本地跑这个脚本会踩到。
    """
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    # 清掉可能已被加载的 site-packages 版本
    for name in list(sys.modules):
        if name == "androguard" or name.startswith("androguard."):
            del sys.modules[name]

    os.chdir(REPO)
    spec = importlib.util.spec_from_file_location("dcc", os.path.join(REPO, "dcc.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.show_logging(level=logging.ERROR)
    return mod


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print("用法: gen_project.py <输出目录> [--static]", file=sys.stderr)
        return 2
    out = args[0]
    dynamic = "--static" not in sys.argv[1:]

    dcc = load_dcc()

    # 用 tempfile 而不是硬编码 /tmp —— Termux 上 /tmp 不可写（实测
    # PermissionError），CI 上可以。tempfile 两端都对。
    import tempfile
    fd, filter_path = tempfile.mkstemp(suffix="-d2c-ci-filter.txt")
    with os.fdopen(fd, "w", encoding="utf-8") as fp:
        fp.write("Lcom/fixture/.*\n")

    fixture = os.path.join(REPO, "tests", "fixtures", "fixture.dex")
    if not os.path.exists(fixture):
        print("❌ 缺 fixture: %s" % fixture, file=sys.stderr)
        return 1

    # dynamic_register 两种模式都要编：
    #   True  → 覆盖 RegisterNatives 生成路径（它的表也走 d2c_str，
    #           是字符串密文化的另一半）
    #   False → 覆盖 JNIEXPORT 静态短名路径，且这是唯一能上 VMP 的模式
    compiled, protos, errors = dcc.compile_dex(
        fixture, filter_path, False, dynamic, True
    )

    if errors:
        print("❌ 转译报错：", file=sys.stderr)
        for e in errors:
            print("   ", e, file=sys.stderr)
        return 1
    if not compiled:
        print("❌ 没抽到任何方法 —— filter 或 fixture 有问题", file=sys.stderr)
        return 1

    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(os.path.join(REPO, "project"), out)

    dcc.write_compiled_methods(out, compiled)
    if dynamic:
        dcc.write_dynamic_register(out, compiled, protos)
    else:
        dcc.write_dummy_dynamic_register(out)

    print("✅ 工程已生成: %s  (注册模式: %s)"
          % (out, "动态" if dynamic else "静态"))
    print("   方法数: %d" % len(compiled))
    print("   cpp 数: %d" % len(
        [n for n in os.listdir(os.path.join(out, "jni", "nc")) if n.endswith(".cpp")]
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
