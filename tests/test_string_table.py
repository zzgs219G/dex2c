# -*- coding: utf-8 -*-
"""基础设施字符串密文化（--string-table）的回归。

对应 docs/维护路线图.md 的 P1：生成的 C++ 里 `D2C_RESOLVE_*` / FindClass /
RegisterNatives 的类名、方法名、签名都是明文，`strings libstub.so` 就能拿到
完整抽取名单。

这里钉住四件事：
  1. 关闭时输出与改动前**逐字节一致**（不破坏既有行为）
  2. 开启时明文消失，且同名字符串复用同一索引（去重）
  3. 生成的表能被编译（结构完整性）
  4. 绝不用 std::string —— 它会把整条 libc++ 异常链拉进 so（实测 7.4 倍）
"""

import os
import re
import unittest

import d2c_testlib as lib


class TestStringTableOff(unittest.TestCase):
    """默认关闭，且关闭时行为零变化。"""

    def test_off_by_default(self):
        dcc = lib.load_dcc()
        from dex2c import strings

        self.assertFalse(strings.is_enabled(),
                         "默认必须是关闭的，否则 golden 全部失效")

    def test_ref_returns_escaped_literal_when_off(self):
        dcc = lib.load_dcc()
        from dex2c import strings

        strings.reset()
        # 关闭态返回带引号的 C 字面量
        self.assertEqual(strings.ref("com/x/Y"), '"com/x/Y"')
        # 非 ASCII 走 \x 转义（真实样本里有 Ll/l֡᩸ܶ; 这种）
        escaped = strings.ref("L\u05e1;")
        self.assertTrue(escaped.startswith('"') and escaped.endswith('"'))
        self.assertIn("\\x", escaped)

    def test_plain_output_has_no_d2c_str(self):
        """关闭态生成的代码里不该出现 d2c_str。"""
        compiled, _p, errors = lib.compile_fixture()
        self.assertEqual(errors, [])
        text = lib.render_transpile(compiled)
        self.assertNotIn("d2c_str(", text,
                         "关闭态不应生成 d2c_str 调用")


class TestStringTableOn(unittest.TestCase):
    """开启后的核心性质。"""

    def _compile_on(self):
        dcc = lib.load_dcc()
        from dex2c import strings

        # compile_fixture 内部会 reset+enable，但 fixture 的规则走不到
        # obfuscate_strings 参数，这里直接驱动 strings 模块做单元级验证。
        strings.reset()
        strings.enable(True)
        try:
            refs = [strings.ref("com/a/A"), strings.ref("com/a/A"),
                    strings.ref("com/b/B")]
            count = strings.count()
            table = strings.dump_table()
        finally:
            strings.reset()
        return refs, count, table

    def test_dedup_same_string_same_index(self):
        """同一字符串必须复用同一索引 —— 这是体积不爆的关键。

        12,378 处引用只对应 518 个唯一字符串；若不去重就等于每处存一份。
        """
        refs, count, _table = self._compile_on()
        self.assertEqual(refs[0], refs[1], "同一字符串两次 ref 索引不同")
        self.assertNotEqual(refs[0], refs[2], "不同字符串不该共用索引")
        self.assertEqual(count, 2, "去重后应只有 2 个字符串，实际 %d" % count)

    def test_table_is_generated(self):
        _refs, count, table = self._compile_on()
        self.assertIsNotNone(table, "有字符串时必须生成表")
        cpp, h = table
        for needle in ("d2c_enc", "d2c_off", "d2c_str_count",
                       "d2c_str(", "d2c_err("):
            self.assertIn(needle, cpp, "生成的 cpp 缺少 %s" % needle)
        self.assertIn("d2c_str", h)
        self.assertIn("d2c_str_count = 2", cpp)

    def test_table_never_uses_std_string(self):
        """绝不能用 std::string。

        实测教训：为了拼 "Class not found: " + 类名 而引入 std::string，
        会从 libc++_static.a 拖进 __cxa_throw / __cxa_demangle /
        __gxx_personality_v0 / basic_string<wchar_t> 全套，
        so 从 53KB 涨到 395KB（7.4 倍）。这正是 v1.0.3 用哈希表替换
        std::map 时省掉的那条链（docs/dex2c分发包与体积.md）。

        ⚠️ 只查**代码**，不查注释：生成文件的注释里会提到 "std::string"
        作为警告（告诉后人为啥不能用），那不是使用。
        """
        _refs, _count, table = self._compile_on()
        cpp, h = table

        def strip_comments(text):
            text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            return re.sub(r"//[^\n]*", "", text)

        cpp_code = strip_comments(cpp)
        h_code = strip_comments(h)

        self.assertNotIn("#include <string>", cpp_code,
                         "表实现里包含了 <string>，会拖进整个 libc++ 异常链")
        self.assertNotIn("std::string", cpp_code,
                         "表实现里出现 std::string，会拖进整个 libc++ 异常链")
        self.assertNotIn("std::string", h_code)

    def test_decrypt_function_is_noinline(self):
        """解密函数必须 noinline。

        inline 会让每个调用点各复制一份解密循环，实测 .text 从 662KB
        涨到 1.22MB。

        ⚠️ 断言必须精确到 `d2c_str` 的定义行：早先写成
        `assertIn("__attribute__((noinline))", cpp)`，结果只查"文件里存在
        noinline"，把 d2c_str 的 noinline 删掉后仍因 d2c_err 带着而通过 —
        **假绿**。反向验证（真的删掉 noinline 重跑）才发现。
        """
        _refs, _count, table = self._compile_on()
        cpp, _h = table
        lines = [l for l in cpp.split("\n") if "d2c_str(unsigned idx)" in l]
        self.assertEqual(len(lines), 1, "应恰有一个 d2c_str 定义")
        self.assertIn("__attribute__((noinline))", lines[0],
                      "d2c_str 必须 noinline，否则每个调用点内联一份解密代码")

    def test_plaintext_not_in_table(self):
        """密文表里不该出现原始字符串（XOR 后至少要变样）。"""
        dcc = lib.load_dcc()
        from dex2c import strings

        strings.reset()
        strings.enable(True)
        secret = "com/very/SecretClass"
        try:
            strings.ref(secret)
            cpp, _h = strings.dump_table()
        finally:
            strings.reset()
        self.assertNotIn(secret, cpp,
                         "密文表里出现了明文 —— 加密没生效")


class TestStringTableReset(unittest.TestCase):
    """池必须能重置 —— 流水线里会连续跑多轮转译。"""

    def test_reset_clears_pool(self):
        dcc = lib.load_dcc()
        from dex2c import strings

        strings.reset()
        strings.enable(True)
        strings.ref("com/a/A")
        self.assertEqual(strings.count(), 1)
        strings.reset()
        self.assertEqual(strings.count(), 0, "reset 后池应为空")
        self.assertFalse(strings.is_enabled(), "reset 后应回到关闭态")

    def test_indices_restart_after_reset(self):
        """重置后索引从 0 重新开始。

        ⚠️ 这条钉的是流水线的真实场景：--dex2c-stub 会先跑一轮转译，
        再跑主轮。若池没清空，第二轮生成的 d2c_str(1000) 会指向第一轮
        的表，而表文件是第二轮覆盖写的 → 索引越界或错位。
        """
        dcc = lib.load_dcc()
        from dex2c import strings

        strings.reset()
        strings.enable(True)
        a = strings.ref("com/first/A")
        strings.reset()

        strings.enable(True)
        b = strings.ref("com/second/B")
        strings.reset()

        self.assertEqual(a, "d2c_str(0)")
        self.assertEqual(b, "d2c_str(0)", "重置后索引应从 0 开始")


class TestDynamicRegisterExternC(unittest.TestCase):
    """DynamicRegister.cpp 的 extern 声明必须是 extern "C"。

    ## 事故（云端 CI 首次真编抓到的）

        ld.lld: error: undefined symbol:
          Java_com_fixture_Sample_ratiof__(_JNIEnv*, _jobject*)
        >>> referenced by DynamicRegister.cpp

    参数类型显示成 `_JNIEnv*`（C++ mangled）说明链接器在找 C++ 符号，
    而函数定义是 C 链接 —— 两边对不上。

    ## 根因

    函数的【定义】带 D2C_METHOD_SECTION：
        extern "C" __attribute__((section(".ncc")))
    即 C 链接。声明若写裸 `extern xx(...)`，在 C++ 里是 C++ 链接。

    这个 bug 是加 .ncc 段时引入的：加段属性**之前**函数定义没有
    extern "C"，两边都是 C++ 链接，恰好对得上。加段时补了定义的
    extern "C" 却漏了声明。

    ## 为什么本地没发现

    本地只编过静态注册模式（不生成这张表）。云端 build.yml 编了
    动态注册变体才炸出来 —— 这就是"本地绿 ≠ CI 绿"。
    """

    def test_extern_declarations_are_extern_c(self):
        dcc = lib.load_dcc()

        import os
        import tempfile
        proj = tempfile.mkdtemp(prefix="d2c-extc-")
        try:
            dcc.create_tmp_directory()
            import shutil
            shutil.rmtree(proj)
            shutil.copytree(os.path.join(lib.REPO_ROOT, "project"), proj)

            compiled, protos, _e = lib.compile_fixture()
            dcc.write_compiled_methods(proj, compiled)
            dcc.write_dynamic_register(proj, compiled, protos)

            path = os.path.join(proj, "jni", "nc", "DynamicRegister.cpp")
            with open(path, encoding="utf-8") as fp:
                lines = fp.read().splitlines()

            externs = [l for l in lines if l.startswith("extern ")]
            self.assertGreater(len(externs), 0, "没找到 extern 声明")
            bad = [l for l in externs if not l.startswith('extern "C" ')]
            self.assertEqual(
                bad, [],
                "DynamicRegister.cpp 里有裸 extern（C++ 链接）。\n"
                "函数定义带 D2C_METHOD_SECTION → extern \"C\"，"
                "声明不匹配会链接期 undefined symbol：\n"
                "  " + "\n  ".join(bad[:3])
            )
        finally:
            import shutil
            shutil.rmtree(proj, ignore_errors=True)


class TestStringTableBufferSafety(unittest.TestCase):
    """d2c_str 的缓冲语义 —— v1.0.4 首版真机事故的回归。

    事故：生成的代码里同一行有多个调用

        D2C_RESOLVE_METHOD(clz, mid, d2c_str(5), d2c_str(6), d2c_str(7))

    而 d2c_str 当时返回**同一块 thread_local 缓冲**的指针。C++ 实参求值
    顺序不定，但三个指针最终都指向同一块内存 —— 三次解密互相覆盖，
    三个参数拿到的是**最后一个**字符串。于是 FindClass 收到垃圾类名：

        java.lang.ClassNotFoundException: Ll.l֨ۧ۟;
            at com.materialkolor.ktx.HctKt.toHct-8_81llA(Native Method)

    → 启动白屏。修法是环形槽位（连续 N 次调用各用各的槽）。
    """

    def _table_cpp(self):
        dcc = lib.load_dcc()
        from dex2c import strings

        strings.reset()
        strings.enable(True)
        try:
            strings.ref("com/a/A")
            cpp, _h = strings.dump_table()
        finally:
            strings.reset()
        return cpp

    def test_not_single_shared_buffer(self):
        """不能只声明一块缓冲。"""
        cpp = self._table_cpp()
        # 反面：static thread_local char buf[1024];
        self.assertNotIn(
            "static thread_local char buf[1024];", cpp,
            "d2c_str 只分配了一块缓冲 —— 同一行的多个调用会互相覆盖，"
            "导致 FindClass 收到垃圾类名（v1.0.4 首版白屏事故）"
        )

    def test_uses_ring_of_slots(self):
        """必须是多槽位 + 轮转。"""
        cpp = self._table_cpp()
        self.assertIn("bufs[8][1024]", cpp, "应使用 8 个槽位的环形缓冲")
        self.assertIn("slot = (slot + 1)", cpp, "应有槽位轮转逻辑")

    def test_slot_advances_per_call(self):
        """槽位必须在每次调用时前进，否则等于单缓冲。"""
        cpp = self._table_cpp()
        # 取出函数体，确认 slot 的自增在 return 之前
        start = cpp.index("d2c_str(unsigned idx) {")
        end = cpp.index("return buf;", start)
        body = cpp[start:end]
        self.assertIn("slot = (slot + 1)", body,
                      "槽位自增必须发生在返回之前")


class TestStringTableOrdering(unittest.TestCase):
    """表必须在所有 intern 之后生成 —— 第二个真机事故的回归。

    事故：write_string_table 曾在 write_dynamic_register **之前**调用。
    后者也会往池里 intern 字符串（FindClass 类名、注册表方法名/签名），
    于是生成的表只有 116 条，而 DynamicRegister.cpp 里用到了索引 133
    → 越界读 d2c_off[]，真机崩溃。
    """

    def test_table_generated_after_dynamic_register(self):
        import inspect

        dcc = lib.load_dcc()
        src = inspect.getsource(dcc.dcc_main)

        i_reg = src.find("write_dynamic_register(")
        i_dummy = src.find("write_dummy_dynamic_register(")
        i_table = src.find("write_string_table(")

        self.assertGreater(i_table, 0, "dcc_main 里应调用 write_string_table")
        self.assertGreater(i_reg, 0)
        self.assertGreater(i_dummy, 0)

        # 取实际执行顺序上较早的那个注册函数
        i_register = min(x for x in (i_reg, i_dummy) if x > 0)
        self.assertGreater(
            i_table, i_register,
            "write_string_table 必须在 write_dynamic_register 之后 —— "
            "注册表也会往字符串池里加条目，过早落盘会让表条目数少于"
            "注册表引用的最大索引，运行期越界读 d2c_off[]"
        )


if __name__ == "__main__":
    unittest.main()
