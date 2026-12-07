# -*- coding: utf-8 -*-
"""fixture 自身的健全性断言。

黄金样本测试有个软弱之处：**如果 fixture 退化了，golden 会跟着退化，
测试全绿但覆盖面已经没了**。这个文件把 fixture 的各种性质也当成被测对象。

典型事故场景：有人为了修一个问题改了 Sample.java，重新生成 dex 后
只跑了 `--update-golden` 就提交 —— 此时 golden 和 fixture 是"自洽"的，
但某个 opcode 的覆盖悄悄消失了，那条路径从此没有回归保护。
"""

import os
import unittest

import d2c_testlib as lib


class TestFixtureIntegrity(unittest.TestCase):
    def test_sha256_recorded_matches(self):
        """fixture.dex 与记录的 sha256 一致。

        不一致意味着 dex 被换了但 sha256 没更新 —— 说明有人绕过了
        tests/tools/gen_fixture.sh 直接替换了二进制。这时 golden 的
        可信度也无从谈起。
        """
        self.assertTrue(os.path.exists(lib.FIXTURE_SHA256_FILE),
                        "缺少 %s" % lib.FIXTURE_SHA256_FILE)
        with open(lib.FIXTURE_SHA256_FILE) as fp:
            expected = fp.read().strip()
        with open(lib.FIXTURE_DEX, "rb") as fp:
            data = fp.read()

        import hashlib
        actual = hashlib.sha256(data).hexdigest()
        self.assertEqual(
            expected, actual,
            "fixture.dex 的 sha256 与记录不符。\n"
            "若是有意更新 fixture：重跑 tests/tools/gen_fixture.sh 并更新 "
            "fixtures/fixture.dex.sha256，再 --update-golden。"
        )

    def test_opcode_coverage(self):
        """fixture 的 opcode 覆盖不低于基线。

        **只允许增长，不允许减少。** 减少意味着某条转译路径失去了回归保护，
        而这正是最容易在"修个 bug"时被顺手删掉的东西。

        基线数字的含义见 docs/维护路线图.md §2.3。
        """
        lib.load_dcc()  # 确保 REPO_ROOT 在 sys.path 上，vendored androguard 生效
        from androguard.core.bytecodes import dvm

        with open(lib.FIXTURE_DEX, "rb") as fp:
            vm = dvm.DalvikVMFormat(fp.read())

        opcodes = set()
        for m in vm.get_methods():
            code = m.get_code()
            if not code:
                continue
            for ins in code.get_bc().get_instructions():
                name = ins.get_name()
                # payload 伪指令（packed-switch-payload 等）不是真实 opcode
                if "payload" in name:
                    continue
                opcodes.add(name)

        # 基线：建 fixture 时实测 84 种（3964 B）。只准涨。
        self.assertGreaterEqual(
            len(opcodes), 84,
            "fixture 的 opcode 覆盖降到 %d 种（基线 84）。"
            "减少了说明有转译路径失去回归保护。覆盖到的是：\n%s"
            % (len(opcodes), "\n".join("  " + o for o in sorted(opcodes)))
        )

    def test_required_opcodes_present(self):
        """关键路径的 opcode 必须还在。

        数量够了不代表覆盖对 —— 有人可能删掉 invoke-super 的样本却加了
        十个算术指令，总数还涨了。这里点名要求历史上出过事的那几个。
        """
        lib.load_dcc()
        from androguard.core.bytecodes import dvm

        with open(lib.FIXTURE_DEX, "rb") as fp:
            vm = dvm.DalvikVMFormat(fp.read())

        opcodes = set()
        for m in vm.get_methods():
            code = m.get_code()
            if not code:
                continue
            for ins in code.get_bc().get_instructions():
                opcodes.add(ins.get_name())

        required = {
            # invoke-super：5ecda8d（无限递归）、7769117（白屏）两次事故的现场
            "invoke-super",
            # 异常处理：landing pad 生成，25377dc（Throwable 兜底被覆盖）
            "move-exception",
            # --obfuscate 的输入
            "const-string",
            # 特殊指令分派（basic_blocks.py:160 的 opcode == -1 分支）
            "packed-switch",
            "sparse-switch",
            "fill-array-data",
            # 数值 bitcast
            "int-to-long",
            "long-to-int",
            "double-to-float",
            # 字段/方法解析缓存
            "sget-object",
            "sput-object",
            "iget-wide",
            "invoke-static",
            "invoke-interface",
        }
        missing = required - opcodes
        self.assertEqual(
            missing, set(),
            "fixture 缺少关键 opcode：%s\n"
            "这些各自对应一条历史事故，删掉即等于删掉该路径的回归保护。"
            % sorted(missing)
        )

    def test_expected_methods_compiled(self):
        """关键方法必须真的被抽出来。

        opcode 在 dex 里 ≠ 方法被抽到 —— `should_compile` 会跳过 <init>/<clinit>/
        native/synthetic。这里点名要求那些对应事故路径的方法出现在转译结果里。
        """
        compiled, _protos, errors = lib.compile_fixture()
        self.assertEqual(errors, [])

        names = {key[1] for key in compiled}
        required = {
            "value",      # invoke-super 写法 ①
            "upLabel",    # invoke-super 引用型返回
            "greet",      # const-string + --obfuscate
            "guarded",    # 双 catch / landing pad
            "pick",       # packed-switch
            "sparse",     # sparse-switch
            "table",      # fill-array-data
            "callStatic", # invoke-static 跨类
            "sizeOf",     # invoke-interface
        }
        missing = required - names
        self.assertEqual(
            missing, set(),
            "这些方法没有被抽出来：%s\n"
            "实际抽到：%s" % (sorted(missing), sorted(names))
        )


class TestConstructorGuard(unittest.TestCase):
    """构造函数守卫 —— v1.0.0 事故的回归（提交 1bf55f3）。

    `docs/d2c对比与构造函数闪退分析.md` §2.4：引擎对 `invoke-direct {p0},
    Lsuper;-><init>()V` 发出 `CallVoidMethodA`，JNI 规范禁止；正确的
    `CallNonvirtual*` 分支只挂在 `invoke-super` 死代码上。所以"抽取构造函数"
    在当前引擎下不可能安全，`should_compile` 里的守卫是唯一防线。

    这条测试防的是：有人为了"更彻底的保护"把守卫注释掉（上游就是这么干的，
    直接导致 v1.0.0 崩）。
    """

    def test_init_not_compiled(self):
        compiled, _protos, errors = lib.compile_fixture()
        self.assertEqual(errors, [])
        ctors = [key for key in compiled if key[1] == "<init>"]
        self.assertEqual(
            ctors, [],
            "构造函数被抽成了 native —— 这会以 CallVoidMethodA 调用 <init>，"
            "违反 JNI 规范，app 启动即崩（v1.0.0 事故）。"
            "守卫在 dcc.py 的 MethodFilter.should_compile，不要删。"
        )

    def test_clinit_not_compiled(self):
        compiled, _protos, errors = lib.compile_fixture()
        self.assertEqual(errors, [])
        clinit = [key for key in compiled if key[1] == "<clinit>"]
        self.assertEqual(
            clinit, [],
            "静态构造函数被抽成了 native —— 类初始化时机与 VM 语义冲突，不要抽。"
        )


class TestVendoredAndroguard(unittest.TestCase):
    """必须使用仓库 vendored 的 androguard，而不是 site-packages 里装的那份。

    本地开发机上 site-packages 常常装着更新版 androguard。若测试跑在它上面，
    **测的就不是发布物里的代码** —— 而 vendored 那份带 amimo 的异常分析补丁
    （提交 237ee90 专门恢复过），两份行为不同。

    这条测试在本地与 CI 都要绿：CI 干净环境天然满足，本地则靠 tests/run.py
    开头把仓库根插到 sys.path[0]。
    """

    def test_uses_vendored_copy(self):
        lib.load_dcc()
        import androguard

        vendored = os.path.join(lib.REPO_ROOT, "androguard")
        actual = os.path.realpath(androguard.__file__)
        self.assertTrue(
            actual.startswith(os.path.realpath(vendored) + os.sep),
            "androguard 加载自 %s，不是仓库 vendored 的 %s。\n"
            "测错代码 = 测试结论不可信。" % (actual, vendored)
        )

    def test_vendored_version_pinned(self):
        """版本号变了必须显式改测试 —— 防止 vendored 副本被悄悄替换。"""
        lib.load_dcc()
        import androguard

        self.assertEqual(
            androguard.__version__, "3.3.5",
            "vendored androguard 版本变了。这是重大变更：\n"
            "  - 它的 opcode 表是 2019 年编号（见 docs/维护路线图.md §4）\n"
            "  - 它被 amimo 的异常分析补丁打过（237ee90）\n"
            "  - artifact-pipeline 的 4 个 python 脚本共用这份供应\n"
            "确认改动来源与影响面后再更新这里的期望值。"
        )


if __name__ == "__main__":
    unittest.main()
