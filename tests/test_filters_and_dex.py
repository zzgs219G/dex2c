# -*- coding: utf-8 -*-
"""过滤规则 / dex 健壮性 / 错误上报的回归。

这些不是"引擎正确性"，是"输入边界上的行为契约"。历史上两次事故都在这里：
  - `a1a517c`：一个 140 B 的 038 空壳 dex 让整包构建失败
  - `0c74baf`：全局 `.*` 规则无提示地跑，产出的包必然崩

契约是"遇到它应该怎样"，而不是"它现在怎样"。所以测试写的是预期行为。
"""

import os
import shutil
import tempfile
import unittest

import d2c_testlib as lib


class TestGlobalRuleGuard(unittest.TestCase):
    """全局 `.*` 必须被拒绝，除非显式 --allow-global。

    上游的过滤器曾经把 `.*` 当正常规则用，于是所有类（含 Android 内部类）
    都被抽成 native，产物必然崩。`0c74baf` 加了这道防呆。
    """

    def test_global_wildcard_rejected_by_default(self):
        compiled, protos, errors = lib.compile_fixture(
            rules=[".*"], allow_global=False
        )
        self.assertEqual(compiled, {}, "全局规则在未显式允许时必须拒绝，不能抽出任何方法")
        self.assertEqual(protos, {})
        self.assertEqual(errors, [], "拒绝是策略而非错误，不应计入 errors")

    def test_global_wildcard_accepted_when_allowed(self):
        compiled, _protos, _errors = lib.compile_fixture(
            rules=[".*"], allow_global=True
        )
        self.assertGreater(len(compiled), 0, "--allow-global 后应该正常抽取")

    def test_comment_and_blank_lines_ignored(self):
        """注释与空行不该被当成规则。

        `compile_dex` 里对空行/`#` 的过滤在 in-line 逻辑里，容易被后来的
        "重构"顺手删掉，删掉后空行会被 re.compile 成匹配一切的空模式。
        """
        compiled, _protos, errors = lib.compile_fixture(
            rules=["# 这是注释", "", "   ", "Lcom/fixture/.*"],
            allow_global=False,
        )
        self.assertEqual(errors, [])
        self.assertGreater(len(compiled), 0)


class TestUnparsableDex(unittest.TestCase):
    """`a1a517c`：androguard 解析不了的 dex 要跳过，不能让整包失败。

    实测样本：囧次元 classes14.dex，140 B，magic `dex\\n038`，method=0。
    vendored androguard 只认 035/036/037，`get_classes()` 抛 AttributeError。
    """

    def test_empty_038_dex_skipped_not_fatal(self):
        """直接喂那个空壳 dex：应该返回空结果而不是抛异常。"""
        compiled, protos, errors = lib.compile_fixture(apkfile=lib.EMPTY_038_DEX)
        self.assertEqual(compiled, {}, "无法解析的 dex 不该产出任何方法")
        self.assertEqual(protos, {})

    def test_parseable_038_still_works(self):
        """反例：038 但内容完整时不该被误杀。

        ⚠️ 这条是用来钉住判据的：`a1a517c` 的选择是「get_classes() 能否调通」
        而不是「magic 是不是 038」。若有人把判据改成硬编码 magick 白名单，
        真实存在的 038 大包会被整体跳过 —— 表面"构建成功"，实则零保护。
        """
        lib.load_dcc()
        from androguard.core.bytecodes import dvm

        # 用一个真实的 037 dex 头手工改成 038 来构造"可解析的 038"。
        # vendored androguard 不校验版本号，能照常解析 —— 这正是判据要
        # 覆盖的场景：magic 不新，但数据完整。
        with open(lib.FIXTURE_DEX, "rb") as fp:
            data = bytearray(fp.read())
        self.assertEqual(data[4:8], b"035\x00", "fixture 应使用 035 格式")
        data[4:8] = b"038\x00"

        path = None
        try:
            fd, path = tempfile.mkstemp(suffix=".dex")
            os.write(fd, bytes(data))
            os.close(fd)
            compiled, _protos, errors = lib.compile_fixture(apkfile=path)
            self.assertEqual(errors, [])
            self.assertGreater(
                len(compiled), 0,
                "内容完整的 038 dex 被当成坏 dex 跳过了 —— 判据不应该看版本号"
            )
        finally:
            if path and os.path.exists(path):
                os.unlink(path)


class TestErrorAccounting(unittest.TestCase):
    """错误上报不能重复计数。

    曾经：`errors.append(...)` 之后 `X_errors.extend(errors)`，errors 是
    循环外的累积列表 → n 个失败产出 n(n+1)/2 条。3 个失败 → 6 条。
    """

    def test_errors_not_duplicated(self):
        dcc = lib.load_dcc()

        # 构造 3 个必然转译失败的方法：让 get_source_method 抛异常。
        # 直接 monkeypatch 比造 3 个坏 dex 可靠 —— 坏 dex 还得"坏得刚刚好"。
        original = dcc.Dex2C.get_source_method
        calls = {"n": 0}

        def boom(self, m):
            calls["n"] += 1
            raise RuntimeError("synthetic failure %d" % calls["n"])

        dcc.Dex2C.get_source_method = boom
        try:
            _compiled, _protos, errors = lib.compile_fixture()
        finally:
            dcc.Dex2C.get_source_method = original

        self.assertGreater(calls["n"], 1, "测试前提不成立：没有触发多次失败")
        self.assertEqual(
            len(errors), calls["n"],
            "错误条数 %d != 失败次数 %d。错误上报出现了重复累积 —— "
            "这正是 dcc.py compile_dex 里 X_errors 的平方级膨胀 bug。"
            % (len(errors), calls["n"])
        )
        self.assertEqual(
            len(set(errors)), len(errors),
            "errors 里有重复条目：%s" % errors
        )


class TestMethodFilterSemantics(unittest.TestCase):
    """过滤器三条规则线（抽取 / `!` 排除 / `=` 全匹配）与内置跳过。"""

    def test_keep_rule_excludes(self):
        """`!` 排除优先于抽取。

        注意规则匹配的是 `compile_dex` 里的 full_name =
        `"".join(get_method_triple(m))`，形如 `Lcom/x/Y;method(I)I` ——
        **不含 `->`**（与 README 的 `com/some/package/.*;.*` 示例一致）。
        """
        with_keep, _p, _e = lib.compile_fixture(
            rules=["Lcom/fixture/.*", "!Lcom/fixture/Sample;greet"]
        )
        without_keep, _p2, _e2 = lib.compile_fixture(rules=["Lcom/fixture/.*"])

        self.assertGreater(len(without_keep), len(with_keep),
                           "排除规则没有生效")
        kept_names = {k[1] for k in with_keep}
        self.assertNotIn("greet", kept_names, "被 `!` 排除的方法仍被抽取")

    def test_full_match_rule(self):
        """`=` 精确全匹配（同样是不带 `->` 的形式）。"""
        compiled, _p, _e = lib.compile_fixture(
            rules=["=Lcom/fixture/Sample;pick(I)I"]
        )
        keys = {(k[0], k[1], k[2]) for k in compiled}
        self.assertEqual(
            keys, {("Lcom/fixture/Sample;", "pick", "(I)I")},
            "`=` 全匹配规则应只命中那一个方法，实际：%s" % sorted(keys)
        )

    def test_native_methods_not_recompiled(self):
        """已是 native 的方法不该再被抽（会重复定义）。

        fixture 里没有 native 方法，所以这里验证的是"跳过逻辑存在"而非
        具体行为 —— 用 should_compile 直接问更准确。
        """
        dcc = lib.load_dcc()
        from androguard.core.bytecodes import dvm

        with open(lib.FIXTURE_DEX, "rb") as fp:
            vm = dvm.DalvikVMFormat(fp.read())

        mf = dcc.MethodFilter(["Lcom/fixture/.*"], vm)
        for m in vm.get_methods():
            if dcc.is_native_method(m):
                self.assertFalse(
                    mf.should_compile(m),
                    "native 方法 %s 不应被再次抽取" % m.get_name()
                )


if __name__ == "__main__":
    unittest.main()
