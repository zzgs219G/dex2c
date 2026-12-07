# -*- coding: utf-8 -*-
"""打包一致性：make-zip.sh（本地）与 release.yml（发布）必须打同一份东西。

## 为什么这条重要

历史上出过事故：用 rsync **排除法**从工作区全量拷，排除项漏了
（`proj/`、`__pycache__/`、`build-tools/`、`platform-tools/`），
包从 9.5 MB 涨到 28 MB。

排除法的问题是：它要求你穷举**所有不该进包的东西**（无界）。
白名单只要求穷举**该进包的**（有限、明确）。

两处打包逻辑（`make-zip.sh` 的 bash 数组、`release.yml` 的 for 循环）
如果漂移，就会出现"本地验的包"和"发出去的包"不是同一个东西 ——
这种问题在发布后才发现，代价很高。

这里做机械校验：两者的白名单一致 + 都包含关键产物。
"""

import os
import re
import unittest

import d2c_testlib as lib

REPO = lib.REPO_ROOT
MAKE_ZIP = os.path.join(REPO, "make-zip.sh")
RELEASE = os.path.join(REPO, ".github", "workflows", "release.yml")

# 分发包必须带的目录 / 根文件（与 make-zip.sh 头注释一致）
REQUIRED_DIRS = ["androguard", "dex2c", "docs", "keystore", "loader", "project", "tools"]
REQUIRED_FILES = [
    "dcc.py", "dcc.cfg", "filter.txt", "requirements.txt",
    "README.md", "README.txt", "LICENSE", ".gitignore", "termux_install.sh",
]

# 消费方流水线跑起来必需的关键产物 —— 缺任何一个就断供
CRITICAL_ARTIFACTS = [
    "project/jni/Android.mk",
    "project/jni/Application.mk",
    "project/jni/nc/Dex2C.cpp",
    "project/jni/nc/Dex2C.h",
    "project/jni/nc/well_known_classes.cpp",
    "project/jni/nc/obfuscate.h",
    "dex2c/strings.py",
    "dcc.py",
]


class TestMakeZipWhitelist(unittest.TestCase):
    def test_make_zip_has_whitelist(self):
        """make-zip.sh 必须用白名单（DIRS/FILES 数组）。"""
        with open(MAKE_ZIP, encoding="utf-8") as fp:
            content = fp.read()

        self.assertIn("DIRS=(", content, "make-zip.sh 应有 DIRS 白名单数组")
        self.assertIn("FILES=(", content, "make-zip.sh 应有 FILES 白名单数组")
        self.assertNotIn(
            "rsync -a \\\n          --exclude", content,
            "make-zip.sh 不该退回 rsync 排除法"
        )

    def test_make_zip_lists_required_dirs(self):
        with open(MAKE_ZIP, encoding="utf-8") as fp:
            content = fp.read()
        m = re.search(r"DIRS=\(([^)]*)\)", content, re.S)
        self.assertIsNotNone(m, "找不到 DIRS=() 数组")
        listed = set(m.group(1).split())
        missing = [d for d in REQUIRED_DIRS if d not in listed]
        self.assertEqual(missing, [],
                         "make-zip.sh 的 DIRS 缺：%s" % missing)

    def test_make_zip_lists_required_files(self):
        with open(MAKE_ZIP, encoding="utf-8") as fp:
            content = fp.read()
        m = re.search(r"FILES=\(([^)]*)\)", content, re.S)
        self.assertIsNotNone(m, "找不到 FILES=() 数组")
        listed = set(m.group(1).split())
        missing = [f for f in REQUIRED_FILES if f not in listed]
        self.assertEqual(missing, [],
                         "make-zip.sh 的 FILES 缺：%s" % missing)


class TestReleaseWorkflowWhitelist(unittest.TestCase):
    """release.yml 必须与 make-zip.sh 用同一份白名单。"""

    def _release(self):
        with open(RELEASE, encoding="utf-8") as fp:
            return fp.read()

    def test_release_uses_whitelist_not_rsync_excludes(self):
        """不得使用 rsync --exclude 排除法。

        ⚠️ 检查前先剥 `#` 注释：说明性注释里会引用 `rsync --exclude`
        作为"不要这么做"的反例，那不是代码。
        """
        content = self._release()
        code = "\n".join(
            line for line in content.splitlines()
            if not line.lstrip().startswith("#")
        )
        self.assertNotIn(
            "--exclude", code,
            "release.yml 用了 rsync 排除法 —— 排除项漏一个包就会膨胀。"
            "改用白名单（见 make-zip.sh 的头注释：事故 9.5MB → 28MB）。"
        )

    def test_release_copies_required_dirs(self):
        content = self._release()
        # Stage 步骤里应出现 `for d in androguard dex2c ...`
        m = re.search(r"for d in ([^;]+);", content)
        self.assertIsNotNone(m, "release.yml 里找不到目录白名单循环")
        listed = set(m.group(1).split())
        missing = [d for d in REQUIRED_DIRS if d not in listed]
        self.assertEqual(
            missing, [],
            "release.yml 的目录白名单缺：%s（与 make-zip.sh 不一致）" % missing
        )

    def test_release_verifies_critical_artifacts(self):
        """发布前必须逐项断言关键产物在包里。"""
        content = self._release()
        missing = [a for a in CRITICAL_ARTIFACTS if a not in content]
        self.assertEqual(
            missing, [],
            "release.yml 的 Verify 步骤没断言这些关键产物：%s\n"
            "缺任何一个，消费方流水线就跑不起来。" % missing
        )

    def test_release_runs_regression(self):
        """发布前必须跑回归测试。"""
        content = self._release()
        self.assertIn("tests/run.py", content,
                      "release.yml 必须在发布前跑 python3 tests/run.py")


class TestNoBuildLeftovers(unittest.TestCase):
    """打包时不该带上本地构建残留。"""

    def test_make_zip_cleans_leftovers(self):
        with open(MAKE_ZIP, encoding="utf-8") as fp:
            content = fp.read()
        for pattern in ("__pycache__", "*.pyc"):
            self.assertIn(pattern, content,
                          "make-zip.sh 应清理 %s" % pattern)
        # 本地测试目录必须排除
        for d in ("proj", ".tmp"):
            self.assertIn(d, content,
                          "make-zip.sh 应排除本地测试目录 %s" % d)

    def test_release_cleans_leftovers(self):
        with open(RELEASE, encoding="utf-8") as fp:
            content = fp.read()
        for pattern in ("__pycache__", "*.pyc"):
            self.assertIn(pattern, content,
                          "release.yml 应清理 %s" % pattern)


if __name__ == "__main__":
    unittest.main()
