#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跑一次完整构建，分阶段计时，输出耗时构成。

## 为什么需要

"构建慢"是个模糊的判断。要先知道时间花在哪，才谈得上优化。
本地实测过一次（Termux，样本.apk 抽 97 方法）：

    androguard 分析    92.9s   83.6%   ← 改按需分析后几乎为 0
    读 dex             11.5s   10.3%
    dex2c 转译          5.3s    4.8%

但那是 Python 层的构成。**完整构建还有 ndk-build / 回编 / 签名 / zipalign**，
这些在本地测不准（Termux 的 ndk-build 慢且吃满 CPU）。

本脚本在 CI 里跑，分阶段计时，把真实构成打出来。

用法：
    python3 .github/scripts/time-build.py --in APK --out APK --filter F [--static]
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Timer:
    def __init__(self):
        self.marks = []
        self.t0 = time.time()

    def mark(self, label):
        now = time.time()
        self.marks.append((label, now - self.t0))
        print("  [%6.1fs] %s" % (now - self.t0, label), flush=True)
        return now - self.t0

    def report(self):
        total = self.marks[-1][1] if self.marks else 0
        print("\n" + "=" * 62)
        print("构建耗时构成")
        print("=" * 62)
        print("%-34s %9s %7s" % ("阶段", "耗时", "占比"))
        print("-" * 62)
        prev = 0.0
        rows = []
        for label, t in self.marks:
            delta = t - prev
            prev = t
            pct = (delta / total * 100) if total else 0
            rows.append((label, delta, pct))
            print("%-34s %8.1fs %6.1f%%" % (label, delta, pct))
        print("-" * 62)
        print("%-34s %8.1fs" % ("总计", total))
        print()
        # 机器可读，便于 CI 里汇总/对比
        print("D2C_TIMING_JSON=" + json.dumps(
            {"total": round(total, 2),
             "phases": [{"name": n, "sec": round(d, 2), "pct": round(p, 1)}
                        for n, d, p in rows]},
            ensure_ascii=False))
        return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", dest="out", required=True)
    ap.add_argument("--filter", required=True)
    ap.add_argument("--static", action="store_true",
                    help="静态注册（默认动态）")
    ap.add_argument("--string-table", action="store_true")
    args = ap.parse_args()

    os.chdir(REPO)
    sys.path.insert(0, REPO)

    t = Timer()
    t.mark("启动")

    import logging
    import importlib.util
    spec = importlib.util.spec_from_file_location("dcc", os.path.join(REPO, "dcc.py"))
    dcc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dcc)
    dcc.show_logging(level=logging.ERROR)
    t.mark("加载 dcc.py + androguard（import 开销）")

    # ── 阶段 1: 读 dex ────────────────────────────────────────────
    dex_files = dcc.auto_vm(args.inp)
    t.mark("读 dex（auto_vm，%d 个 dex）" % len(dex_files))

    # ── 阶段 2: 转译（含按需分析）────────────────────────────────
    from dex2c import strings as d2c_strings
    d2c_strings.reset()
    d2c_strings.enable(args.string_table)

    compiled, protos, errors = dcc.compile_dex(
        args.inp, args.filter, False,
        not args.static,          # dynamic_register
        True,                     # allow_global（CI 里 filter 已收窄）
        obfuscate_strings=args.string_table,
    )
    t.mark("转译（含 androguard 分析，%d 个方法）" % len(compiled))

    if errors:
        print("⚠️  转译错误 %d 条，前 3 条：" % len(errors), file=sys.stderr)
        for e in errors[:3]:
            print("   ", e, file=sys.stderr)
    if not compiled:
        print("❌ 没抽到方法", file=sys.stderr)
        return 1

    # ── 阶段 3+: 交给 dcc_main 跑完整流程 ─────────────────────────
    #
    # ⚠️ 不自己拼"生成工程 → ndk-build → 回编 → 签名"这条链。
    # dcc_main 里还有加载器注入、manifest 改写、smali 复制等步骤，
    # 漏掉任何一步都会产出起不来的包（so 从未被 loadLibrary）。
    # 计时工具不该和生产路径走两套流程 —— 那样测出来的也不是真实耗时。
    #
    # 代价：dcc_main 内部不再细分阶段。但 Python 层的细分已经在上面
    # 测到了（读 dex / 转译 / 生成工程），剩下的整块就是"编译+回编+签名"，
    # 对"要不要优化 ndk-build"这个判断已经够用。
    # ⚠️ .tmp 目录必须自己建：create_tmp_directory() 是 dcc.py 的
    # __main__ 分支里调的，直接 import dcc_main 不会执行到那里。
    # 不建的话 adjust_application_mk 会 FileNotFoundError。
    dcc.create_tmp_directory()

    import shutil
    import tempfile
    proj = tempfile.mkdtemp(prefix="d2c-time-")
    shutil.rmtree(proj)
    shutil.copytree(os.path.join(REPO, "project"), proj)

    rc = 0
    try:
        dcc.dcc_main(
            args.inp,
            False,                    # obfus
            args.filter,
            "amimo.dcc.DccApplication",
            args.out,
            proj,
            do_compile=True,
            source_archive="",
            dynamic_register=not args.static,
            disable_signing=False,
            allow_global=True,
            enable_ollvm=False,
            ollvm_flags="",
            obfuscate_strings=args.string_table,
            # 复用上面已经跑过的转译结果，避免 dcc_main 内部再转一遍
            # （否则"转译"这段会被计两次，耗时构成失真）
            precompiled=(compiled, protos, errors),
        )
    except Exception as e:
        print("❌ dcc_main 失败: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        rc = 1
    t.mark("完整构建（ndk-build + 回编 + 对齐 + 签名）")

    # 清理 .tmp（dcc.py 的 __main__ 里 finally 会做）
    try:
        dcc.clean_tmp_directory()
    except Exception:
        pass

    t.report()

    if rc == 0 and os.path.exists(args.out):
        print("产物: %s（%d B）" % (args.out, os.path.getsize(args.out)))
    return rc


if __name__ == "__main__":
    sys.exit(main())
