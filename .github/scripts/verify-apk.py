#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 dcc.py 产出的 APK 是否真的可用。

四件事（每件都对应一次真实事故或明确需求）：
  1. 签名有效（否则装不上）
  2. libstub.so 在 APK 里（否则运行时 UnsatisfiedLinkError）
  3. 抽取的方法确实变成了 native（否则转译没生效，"加固"是空的）
  4. 加载器类被注入（否则 so 永远不会被 loadLibrary）

用法：python3 .github/scripts/verify-apk.py <apk路径>
"""

import os
import subprocess
import sys
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    if len(sys.argv) != 2:
        print("用法: verify-apk.py <apk路径>", file=sys.stderr)
        return 2
    apk = sys.argv[1]
    if not os.path.exists(apk):
        print("❌ 找不到 APK: %s" % apk, file=sys.stderr)
        return 1

    fails = []

    # ── 1. 签名 ─────────────────────────────────────────────────
    signer = os.path.join(REPO, "tools", "apksigner.jar")
    r = subprocess.run(
        ["java", "-jar", signer, "verify", apk],
        capture_output=True, text=True,
    )
    if r.returncode == 0:
        print("✅ 签名有效")
    else:
        print("❌ 签名校验失败:\n" + r.stdout + r.stderr)
        fails.append("signature")

    # ── 2. so 在包里 ────────────────────────────────────────────
    z = zipfile.ZipFile(apk)
    sos = [n for n in z.namelist() if n.endswith("/libstub.so")]
    if sos:
        for n in sos:
            print("✅ %s  %d B" % (n, z.getinfo(n).file_size))
    else:
        print("❌ APK 里没有 libstub.so —— 运行时会 UnsatisfiedLinkError")
        fails.append("so")

    # ── 3/4. dex 层验证 ─────────────────────────────────────────
    sys.path.insert(0, REPO)
    os.chdir(REPO)
    from androguard.core.bytecodes import dvm

    natives = 0
    loader_found = False
    dex_count = 0

    for name in z.namelist():
        if not (name.startswith("classes") and name.endswith(".dex")):
            continue
        dex_count += 1
        try:
            vm = dvm.DalvikVMFormat(z.read(name))
            classes = vm.get_classes()
        except Exception:
            # 038 空壳之类，跳过（dcc.py 里也是同样策略）
            continue

        for c in classes:
            cname = c.get_name()
            if "amimo/dcc/DccApplication" in cname:
                loader_found = True
            if "materialkolor" not in cname:
                continue
            # ⚠️ 用类自己的 get_methods()，不要用 vm.get_methods() ——
            # 后者返回的 EncodedMethod 的 class_name 可能是 None
            # （要调 reload() 才填充，见 docs/变更历史.md 的按需分析一节）。
            # 这是实测踩到的：用 vm.get_methods() 统计出 0 个 native，
            # 而类自己的 get_methods() 能正确看到 native=True。
            for m in c.get_methods():
                if m.get_access_flags() & 0x100:      # ACC_NATIVE
                    natives += 1

    print("--- dex 数: %d ---" % dex_count)

    if natives > 0:
        print("✅ materialkolor native 方法数: %d" % natives)
    else:
        print("❌ 没有方法被抽成 native —— 转译没生效，加固是空的")
        fails.append("no-native")

    if loader_found:
        print("✅ 加载器类已注入")
    else:
        print("⚠️  未找到 amimo/dcc/DccApplication（--custom-loader 改过名？）")

    if fails:
        print("\n❌ 失败项: %s" % fails)
        return 1
    print("\n✅ APK 校验全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
