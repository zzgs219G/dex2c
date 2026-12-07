#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dex2C 回归测试入口。

    python3 tests/run.py                 # 跑全部
    python3 tests/run.py -v              # 逐条
    python3 tests/run.py --update-golden # 重新生成 golden（改引擎后必做，然后 review diff）

为什么是 stdlib unittest 而不是 pytest：
    CI（ubuntu-latest + pip install -r requirements.txt）和 Termux 都不该为了
    跑转译回归而多装一个包。requirements.txt 里没有 pytest，也不该为测试加。

为什么把 sys.path 手动指到仓库根：
    仓库 vendored 了一份 androguard（8.5MB，带 amimo 的异常分析补丁，
    见提交 237ee90）。site-packages 里若也装了 androguard，必须让 vendored
    的那份优先，否则测的就不是发布物里的代码了。
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 插到最前：vendored androguard / dex2c 必须压过 site-packages
sys.path.insert(0, REPO_ROOT)

import unittest  # noqa: E402

TESTS_DIR = os.path.join(REPO_ROOT, "tests")
sys.path.insert(0, TESTS_DIR)


def main():
    argv = sys.argv[1:]
    update_golden = "--update-golden" in argv
    argv = [a for a in argv if a != "--update-golden"]

    # 通过环境变量传给各用例：不污染 unittest 的命令行解析
    if update_golden:
        os.environ["D2C_UPDATE_GOLDEN"] = "1"

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in argv else 1)
    result = runner.run(suite)

    if update_golden and result.wasSuccessful():
        print("\n⚠️  golden 已更新。提交前必须逐条 review `git diff tests/golden/`，")
        print("    确认每一处变化都是你这次改动的预期结果 —— 这是唯一能区分")
        print("    「修复」和「改坏了」的环节。")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
