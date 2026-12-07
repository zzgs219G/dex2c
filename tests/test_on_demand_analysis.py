# -*- coding: utf-8 -*-
"""只给将被抽取的方法建 MethodAnalysis（2026-12 性能优化）。

## 背景

原先直接 `dex_analysis.add(dex)`，它无条件给【每个方法】构造
MethodAnalysis（解析基本块 + 异常表 + 可抛出指令扫描）。
实测样本 32,535 个方法要 18.9 s，而实际只抽 97 个。

改为「先筛后建」后：
    样本.apk（1 dex, 32535 方法）   26.3s → 5.2s   (5.1x)
    囧次元（25 dex, 1277 方法）    256.8s → 96.7s (2.7x)

## 两个必须钉住的坑

1. **必须先 reload()**
   DalvikVMFormat 刚构造时 EncodedMethod.class_name 全是 None，
   要靠 reload() 从 constant pool 取回类名/方法名/原型。
   原先这一步是 analysis.add() 的【隐藏副作用】触发的
   （MethodAnalysis.__init__ → method.get_code() → reload）。
   跳过整包 add 后它不再发生 → MethodFilter 在 `"".join(None)` 崩。

2. **必须先 should_compile 再算 JniLongName**
   dex.get_methods() 里有些方法没绑定类，JniShortName 会 assert
   类名以 'L' 开头 → TypeError。原代码靠 should_compile 先返回 False 短路。
"""

import inspect
import unittest

import d2c_testlib as lib


class TestOnDemandAnalysis(unittest.TestCase):
    def test_filter_works_without_full_analysis(self):
        """能在不调用 analysis.add(全部) 的情况下正常筛方法。

        这是回归的核心：如果 reload 或顺序出问题，MethodFilter 会直接崩。
        """
        compiled, _p, errors = lib.compile_fixture()
        self.assertEqual(errors, [], "按需分析路径不应产生错误")
        self.assertGreater(len(compiled), 0, "应正常抽到方法")

    def test_method_class_name_populated(self):
        """reload 后 class_name 必须被填充。

        未填充时 get_method_triple 返回 (None, ...)，下游 "".join 会崩。
        """
        lib.load_dcc()
        from androguard.core.bytecodes import dvm

        with open(lib.FIXTURE_DEX, "rb") as fp:
            vm = dvm.DalvikVMFormat(fp.read())

        methods = vm.get_methods()
        self.assertGreater(len(methods), 0)

        # 刚构造时应该至少有一个是 None（androguard 的行为，不是 bug）
        self.assertTrue(
            any(m.class_name is None for m in methods),
            "前提不成立：预期构造后部分方法的 class_name 为 None"
        )

        for m in methods:
            m.reload()
        unresolved = [m.get_name() for m in methods if not m.class_name]
        self.assertEqual(
            unresolved, [],
            "reload 后仍有方法 class_name 为空：%s" % unresolved[:5]
        )

    def test_analysis_is_on_demand_not_full(self):
        """源码层面钉住"按需"这个性质。

        若有人改回全量 add，功能测试不会红（属于静默的性能退化），
        这条会红。

        ⚠️ 检查前先剥注释：说明性注释里会引用 `dex_analysis.add(dex)`
        作为"不要这么做"的反例，那不是代码。
        """
        import re

        dcc = lib.load_dcc()
        src = inspect.getsource(dcc.compile_dex)

        def strip_comments(text):
            text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            return re.sub(r"#[^\n]*", "", text)

        code = strip_comments(src)

        self.assertIn("analysis.MethodAnalysis(dex, m)", code,
                      "应显式按方法建 MethodAnalysis")
        self.assertNotIn(
            "dex_analysis.add(dex)", code,
            "不应再对整个 dex 无条件 add"
            "（那会给全部方法建 MethodAnalysis，实测浪费 99.7%）"
        )

    def test_reload_called_before_filter(self):
        """reload 必须在 MethodFilter 之前。"""
        dcc = lib.load_dcc()
        src = inspect.getsource(dcc.compile_dex)

        i_reload = src.find("_m.reload()")
        i_filter = src.find("_f = MethodFilter(")
        self.assertGreater(i_reload, 0, "compile_dex 里应显式 reload 方法")
        self.assertGreater(i_filter, 0)
        self.assertLess(
            i_reload, i_filter,
            "reload 必须在 MethodFilter 之前 —— 否则 class_name 为 None，"
            "MethodFilter 在 \"\".join(None) 崩"
        )


if __name__ == "__main__":
    unittest.main()
