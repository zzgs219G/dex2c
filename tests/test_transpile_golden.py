# -*- coding: utf-8 -*-
"""黄金样本测试：转译输出逐字节比对。

这是整个回归网的核心。历史上的四次事故（`7769117` 白屏、`5ecda8d`
无限递归、`1bf55f3` 构造闪退、`e7f33e3` 链接失败）都是「修 A 打坏 B」
且无人察觉，根因是没有一层能拦住行为漂移的网。

前提是转译确定性 —— 实测 PYTHONHASHSEED 取 10 个不同值输出哈希一致
（docs/维护路线图.md §2.1）。若哪天这条测试因输出抖动而红，说明引擎里
引入了依赖 hash/set 迭代序的东西，那是真 bug，不要改测试来迁就它。
"""

import unittest

import d2c_testlib as lib


class TestGoldenTranspile(unittest.TestCase):
    """三种模式的输出基线。"""

    def test_default_mode(self):
        """默认模式：短 JNI 名导出。"""
        compiled, _protos, errors = lib.compile_fixture()
        self.assertEqual(errors, [], "fixture 转译不应产生任何错误")
        self.assertGreater(len(compiled), 0, "fixture 应该至少抽到一个方法")
        lib.check_golden(self, "transpile_default.cpp", lib.render_transpile(compiled))

    def test_obfuscate_mode(self):
        """--obfuscate：字符串常量走 AY_OBFUSCATE。

        与默认模式的 golden 分开存，这样「哪一模式变了」能直接从文件名看出，
        而不是在一份混合输出里靠人眼分辨。
        """
        compiled, _protos, errors = lib.compile_fixture(obfus=True)
        self.assertEqual(errors, [])
        lib.check_golden(self, "transpile_obfus.cpp", lib.render_transpile(compiled))

    def test_dynamic_register_mode(self):
        """--dynamic-register：RegisterNatives 导出（源码内容应与默认一致，仅导出方式不同）。"""
        compiled, _protos, errors = lib.compile_fixture(dynamic_register=True)
        self.assertEqual(errors, [])
        lib.check_golden(self, "transpile_dynamic.cpp", lib.render_transpile(compiled))


class TestPrecompiledPassthrough(unittest.TestCase):
    """dcc_main 的 precompiled 参数（给计时工具用）。

    没它的话，计时工具要先测转译、再让 dcc_main 走完整流程，
    结果转译被做两次 —— 耗时构成失真。

    ⚠️ 这个参数只在"调用方已跑过 compile_dex 并处理过字符串池"时安全。
    生产路径不传（默认 None），行为不变。
    """

    def test_default_is_none(self):
        import inspect
        dcc = lib.load_dcc()
        sig = inspect.signature(dcc.dcc_main)
        self.assertIn("precompiled", sig.parameters)
        self.assertIsNone(
            sig.parameters["precompiled"].default,
            "默认必须是 None —— 生产路径不能意外走到复用分支"
        )

    def test_production_path_still_calls_compile_dex(self):
        """不传 precompiled 时，dcc_main 仍要自己调 compile_dex。"""
        import inspect
        dcc = lib.load_dcc()
        src = inspect.getsource(dcc.dcc_main)
        self.assertIn("compiled_methods, method_prototypes, errors = compile_dex(",
                      src, "生产路径（precompiled=None）必须仍调用 compile_dex")


class TestTranspileDeterminism(unittest.TestCase):
    """转译必须确定性 —— golden 测试成立的前提。

    这条测试的价值不在当下（现在就是确定性的），而在于**锁住这个前提**：
    将来有人往 writer.py 里加了个 `for x in some_set:` 导致输出抖动，
    golden 会以"随机红"的形式报出来，难以归因；这条测试会直接指出
    "不确定性被引入了"，把归因成本从数小时降到一眼。
    """

    def test_same_input_same_output(self):
        first, _p1, e1 = lib.compile_fixture()
        second, _p2, e2 = lib.compile_fixture()
        self.assertEqual(e1, [])
        self.assertEqual(e2, [])

        text1 = lib.render_transpile(first)
        text2 = lib.render_transpile(second)
        self.assertEqual(
            text1, text2,
            "同一输入两次转译输出不一致 —— 引擎引入了非确定性，"
            "这会破坏 golden 测试，必须先修掉"
        )


if __name__ == "__main__":
    unittest.main()
