#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 dcc.cfg 的 ndk_dir / apkeditor 改成云端可用的 POSIX 路径。

仓库里的 dcc.cfg 默认带 Windows 路径（`C:\\AndroidSDK\\ndk\\...`），
dcc.py 的 normalize_path() 只统一分隔符，**修不了盘符** —— 云端该路径
不存在，会静默回退 PATH。

用法：python3 patch-dcc-cfg.py <NDK目录>
"""

import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    if len(sys.argv) != 2:
        print("用法: patch-dcc-cfg.py <NDK目录>", file=sys.stderr)
        return 2
    ndk = sys.argv[1]

    if not os.path.isdir(ndk):
        print("❌ NDK 目录不存在: %s" % ndk, file=sys.stderr)
        return 1
    ndk_build = os.path.join(ndk, "ndk-build")
    if not os.path.exists(ndk_build):
        print("❌ NDK 里没有 ndk-build: %s" % ndk_build, file=sys.stderr)
        return 1

    cfg_path = os.path.join(REPO, "dcc.cfg")
    with open(cfg_path, encoding="utf-8") as fp:
        cfg = json.load(fp)

    cfg["ndk_dir"] = ndk
    # POSIX 分隔符；dcc.py 的 normalize_path 会再处理一遍
    cfg["apkeditor"] = "tools/apkeditor.jar"

    with open(cfg_path, "w", encoding="utf-8") as fp:
        json.dump(cfg, fp, indent=4, ensure_ascii=False)

    print("✅ dcc.cfg 已更新")
    print(json.dumps(cfg, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
