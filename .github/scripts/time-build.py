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

    # ── 阶段 3: 生成工程文件 ─────────────────────────────────────
    import shutil
    import tempfile
    proj = tempfile.mkdtemp(prefix="d2c-time-")
    shutil.rmtree(proj)
    shutil.copytree(os.path.join(REPO, "project"), proj)
    dcc.write_compiled_methods(proj, compiled)
    if not args.static:
        dcc.write_dynamic_register(proj, compiled, protos)
    else:
        dcc.write_dummy_dynamic_register(proj)
    if args.string_table:
        dcc.write_string_table(proj)
    t.mark("生成工程文件（%d 个 cpp）" % len(
        [n for n in os.listdir(os.path.join(proj, "jni", "nc"))
         if n.endswith(".cpp")]
    ))

    # ── 阶段 4: ndk-build ────────────────────────────────────────
    ndk = os.environ.get("ANDROID_NDK_LATEST_HOME") or os.environ.get("ANDROID_NDK_HOME")
    if not ndk:
        print("⚠️  没有 NDK 环境变量，跳过编译阶段计时", file=sys.stderr)
    else:
        log = "/tmp/time-build-ndk.log"
        with open(log, "w") as fp:
            r = subprocess.run(
                [os.path.join(ndk, "ndk-build"), "-C", proj,
                 "-j%d" % (os.cpu_count() or 2)],
                stdout=fp, stderr=subprocess.STDOUT,
            )
        t.mark("ndk-build（rc=%d）" % r.returncode)
        if r.returncode != 0:
            print("❌ ndk-build 失败，最后 40 行：", file=sys.stderr)
            with open(log) as fp:
                print("".join(fp.readlines()[-40:]), file=sys.stderr)
            return 1

        # ── 阶段 5: 回编 APK ─────────────────────────────────────
        decompiled = dcc.ApkEditor.decompile(args.inp)
        t.mark("APK 解包（apkeditor decompile）")

        dcc.native_compiled_dexes(decompiled, compiled)
        dcc.copy_compiled_libs(proj, decompiled)
        t.mark("改写 dex + 放入 so")

        # 加载器注入与 dcc_main 一致
        unsigned = dcc.ApkEditor.compile(decompiled)
        t.mark("回编 APK（apkeditor compile）")

        # ── 阶段 6: 对齐 + 签名 ─────────────────────────────────
        dcc.zipalign(unsigned, args.out)
        t.mark("zipalign")

        dcc.sign(args.out, args.out)
        t.mark("签名")
    t.report()

    if os.path.exists(args.out):
        print("产物: %s（%d B）" % (args.out, os.path.getsize(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
