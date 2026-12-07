#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写 CI 用的过滤规则文件。

规则内容放脚本里而不是 workflow 的 YAML 字符串里 —— YAML 的多行字符串
处理缩进很容易出错（`${{ inputs.filter }}` 之类还会引入注入面）。

抽的这几个类都是 Material You 的纯计算类：颜色混合、HCT 色彩空间、
对比度、色温。刻意避开 Activity/Application，抽错也不影响启动。

用法：python3 .github/scripts/write-filter.py <输出路径>
"""

import sys

# 刻意选纯计算类，理由见上
RULES = [
    "Lcom/materialkolor/ktx/ColorKt;",
    "Lcom/materialkolor/ktx/HarmonizeKt;",
    "Lcom/materialkolor/ktx/ContrastKt;",
    "Lcom/materialkolor/ktx/TemperatureKt;",
    "Lcom/materialkolor/ktx/HctKt;",
]


def main():
    if len(sys.argv) != 2:
        print("用法: write-filter.py <输出路径>", file=sys.stderr)
        return 2
    path = sys.argv[1]
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("\n".join(RULES) + "\n")
    print("✅ filter 已写入 %s" % path)
    print("\n".join("  " + r for r in RULES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
