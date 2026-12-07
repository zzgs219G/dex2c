# -*- coding: utf-8 -*-
"""androguard 版本兼容层。

## 背景

vendored 3.3.5 与主线 4.x 的 API 差异实测只有三处：

  · `core.bytecodes.apk`  → `core.apk`
  · `core.bytecodes.dvm`  → `core.dex`
  · `androconf.show_logging` **已删除**

`Analysis` / `MethodAnalysis` / `ClassAnalysis` / `Exceptions` 接口一致，
`Analysis.add(vm)` 签名未变（早期以为是 `add(exceptions, basic_blocks)`，
那是 `BasicBlocks.add` 的方法，读源码时看串了）。

## 这个文件测什么

  · 当前环境（vendored 3.3.5）能正确识别版本
  · 兼容层把 6 个符号都暴露出来，dcc.py 能照常 import
  · 4.x 路径能路由（用假包模拟，不依赖真的装 4.x）
  · show_logging 在 4.x 下走 logging 兜底而不是崩
"""

import importlib
import os
import sys
import tempfile
import unittest

import d2c_testlib as lib

REQUIRED_SYMBOLS = ["apk", "dvm", "analysis", "show_logging", "read"]


class TestCurrentEnvironment(unittest.TestCase):
    def test_reports_vendored_version(self):
        """当前环境应识别为 vendored 3.3.5（3.x 路径）。"""
        lib.load_dcc()
        import androguard_compat as compat

        self.assertEqual(compat.version(), "3.3.5",
                         "仓库 vendored 的是 3.3.5，见 tests/test_fixture_integrity.py")
        self.assertFalse(compat.is_v4(), "3.3.5 不该被判为 4.x")

    def test_exports_all_symbols(self):
        lib.load_dcc()
        import androguard_compat as compat

        for name in REQUIRED_SYMBOLS:
            self.assertTrue(
                hasattr(compat, name),
                "androguard_compat 缺符号 %s —— dcc.py 依赖它" % name
            )

    def test_symbols_actually_usable(self):
        """导出的不只是名字，要真能用。"""
        lib.load_dcc()
        import androguard_compat as compat

        self.assertTrue(hasattr(compat.apk, "APK"))
        self.assertTrue(hasattr(compat.dvm, "DalvikVMFormat"))
        self.assertTrue(hasattr(compat.analysis, "Analysis"))
        self.assertIsNotNone(compat.analysis.MethodAnalysis)
        self.assertTrue(callable(compat.read))
        self.assertTrue(callable(compat.show_logging))

    def test_dcc_imports_from_compat_not_directly(self):
        """dcc.py 不该再直接 import androguard —— 必须走兼容层。

        否则换版本时改一处漏一处，回到"散落的 import 路径"状态。
        """
        path = os.path.join(lib.REPO_ROOT, "dcc.py")
        with open(path, encoding="utf-8") as fp:
            lines = fp.read().splitlines()

        # ⚠️ 不能用 startswith("from androguard") —— 会误匹配
        # "from androguard_compat"，而后者正是我们想要的。
        import re
        pat = re.compile(r"^(from|import)\s+androguard(?![_\w])")
        direct = [
            (i + 1, l) for i, l in enumerate(lines) if pat.match(l)
        ]
        self.assertEqual(
            direct, [],
            "dcc.py 仍有直接 import androguard（应改为 androguard_compat）：\n"
            + "\n".join("  行 %d: %s" % (n, l) for n, l in direct)
        )


class TestV4Routing(unittest.TestCase):
    """用假包模拟 4.x 结构，验证兼容层能路由。

    不依赖真的装 4.1.4（本机 Python 3.14 装不了它的原生依赖）。
    """

    def _fake_v4(self):
        root = tempfile.mkdtemp(prefix="fake-ag4-")
        pkg = os.path.join(root, "androguard")
        core = os.path.join(pkg, "core")
        os.makedirs(os.path.join(core, "analysis"))
        open(os.path.join(pkg, "__init__.py"), "w").write('__version__ = "4.1.4"\n')
        open(os.path.join(core, "__init__.py"), "w").write("")
        open(os.path.join(core, "apk.py"), "w").write("class APK: pass\n")
        open(os.path.join(core, "dex.py"), "w").write(
            "class DEX: pass\nDalvikVMFormat = DEX\n")
        open(os.path.join(core, "androconf.py"), "w").write(
            "def is_android(f): return None\n")
        open(os.path.join(core, "analysis", "__init__.py"), "w").write("")
        open(os.path.join(core, "analysis", "analysis.py"), "w").write(
            "class Analysis: pass\nclass MethodAnalysis: pass\n")
        open(os.path.join(pkg, "util.py"), "w").write(
            "def read(f):\n    return open(f, 'rb').read()\n")
        return root

    def test_routes_to_v4_modules(self):
        root = self._fake_v4()
        saved_path = list(sys.path)
        saved_mods = {k: v for k, v in sys.modules.items()
                      if k.startswith("androguard")}
        try:
            sys.path = [root, lib.REPO_ROOT] + [
                p for p in sys.path if p not in ("", ".")]
            for k in list(sys.modules):
                if k.startswith("androguard") or k == "androguard_compat":
                    del sys.modules[k]

            compat = importlib.import_module("androguard_compat")
            self.assertEqual(compat.version(), "4.1.4")
            self.assertTrue(compat.is_v4())
            # 4.x 路径：core.apk / core.dex
            self.assertTrue(hasattr(compat.apk, "APK"))
            self.assertTrue(hasattr(compat.dvm, "DalvikVMFormat"))
            self.assertTrue(hasattr(compat.analysis, "Analysis"))
        finally:
            sys.path = saved_path
            for k in list(sys.modules):
                if k.startswith("androguard") or k == "androguard_compat":
                    del sys.modules[k]
            sys.modules.update(saved_mods)

    def test_show_logging_falls_back_on_v4(self):
        """4.x 没有 show_logging，必须走 logging 兜底而不是 AttributeError。"""
        root = self._fake_v4()
        saved_path = list(sys.path)
        saved_mods = {k: v for k, v in sys.modules.items()
                      if k.startswith("androguard")}
        try:
            sys.path = [root, lib.REPO_ROOT] + [
                p for p in sys.path if p not in ("", ".")]
            for k in list(sys.modules):
                if k.startswith("androguard") or k == "androguard_compat":
                    del sys.modules[k]
            compat = importlib.import_module("androguard_compat")
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                compat.show_logging()   # 不该抛异常
        finally:
            sys.path = saved_path
            for k in list(sys.modules):
                if k.startswith("androguard") or k == "androguard_compat":
                    del sys.modules[k]
            sys.modules.update(saved_mods)


class TestAminoPatchWarning(unittest.TestCase):
    def test_documents_patch_gap(self):
        """兼容层必须写明 4.x 缺 amimo 补丁这件事。

        这是升级唯一的真实行为风险，不能只活在 commit message 里。
        """
        path = os.path.join(lib.REPO_ROOT, "androguard_compat.py")
        with open(path, encoding="utf-8") as fp:
            body = fp.read()
        self.assertIn("may_throw_ops", body)
        self.assertIn("amimo", body)
        # 触发时要有 RuntimeWarning，不能静默
        self.assertIn("RuntimeWarning", body)


if __name__ == "__main__":
    unittest.main()
