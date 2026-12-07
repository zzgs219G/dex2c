# -*- coding: utf-8 -*-
"""文件读写必须显式指定 encoding（Windows 兼容性）。

## 事故（issue #1，2026-11-19，用户 swears 报告）

    windows环境下dcc.py第979行读取文件时报gbk编码错误。

## 根因

Windows 上 `open()` 不指定 `encoding` 时用**系统默认编码**（简体中文
系统上是 GBK/cp936），而仓库里的文件是 UTF-8：

    · `project/jni/nc/Dex2C.cpp` 有 41 处非 ASCII（中文注释）
    · smali 文件里有中文
    · `dcc.cfg` 可以是任意 UTF-8

用 GBK 读 UTF-8 → `UnicodeDecodeError: 'gbk' codec can't decode byte ...`

## 影响面比 issue 说的更广

issue 只点名了第 978/989 两行（`dex2c_cpp_path`）。实际扫出 **17 处**
缺 encoding 的 `open()`，覆盖：
  · 读 `dcc.cfg`（3 处，`__main__` + 两个函数）
  · 读写 Android.mk / Application.mk
  · 读写 smali（loader 注入、native 化改写）
  · 读 `Dex2C.cpp`（issue 报的那处）
  · 写生成的 cpp / 字符串表

## 为什么长期没被发现

Linux/Termux 的默认编码是 UTF-8，`open()` 不带 encoding 恰好能用。
**Windows 用户是唯一受害者**，且错误信息（GBK 解码失败）指向的位置
与真实原因（缺 encoding 参数）看起来很不一样，不好归因。
"""

import ast
import os
import unittest

import d2c_testlib as lib

# 允许不带 encoding 的情况：二进制模式、以及本身就返回 fd 的调用
ALLOWED_CALLS = {"mkstemp", "fdopen", "urlopen"}


def find_bare_open(path):
    """返回该文件里所有缺 encoding 的 open() 调用（行号, 源码片段）。"""
    with open(path, encoding="utf-8") as fp:
        source = fp.read()
    tree = ast.parse(source, filename=path)
    bare = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = getattr(func, "id", None) or getattr(func, "attr", None)
        if name != "open":
            continue
        if name in ALLOWED_CALLS:
            continue

        # 有 encoding 关键字 → 合格
        if any(kw.arg == "encoding" for kw in node.keywords):
            continue

        # 第二个位置参数是二进制模式 → 合格
        mode = None
        if len(node.args) >= 2:
            a = node.args[1]
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                mode = a.value
        if mode and "b" in mode:
            continue

        bare.append((node.lineno, ast.get_source_segment(source, node) or ""))
    return bare


class TestExplicitEncoding(unittest.TestCase):
    def test_dcc_py_opens_with_encoding(self):
        """dcc.py 里所有文本 open() 必须带 encoding。"""
        path = os.path.join(lib.REPO_ROOT, "dcc.py")
        bare = find_bare_open(path)
        self.assertEqual(
            bare, [],
            "dcc.py 有 %d 处 open() 缺 encoding —— Windows 上会用 GBK\n"
            "读 UTF-8 文件时 UnicodeDecodeError（issue #1）。\n"
            "出错位置：\n%s"
            % (len(bare),
               "\n".join("  行 %d: %s" % (ln, src.replace("\n", " ")[:70])
                         for ln, src in bare))
        )

    def test_engine_opens_with_encoding(self):
        """dex2c/ 下也要检查（当前没有 open()，但防止将来引入）。"""
        engine = os.path.join(lib.REPO_ROOT, "dex2c")
        problems = []
        for name in sorted(os.listdir(engine)):
            if not name.endswith(".py"):
                continue
            bare = find_bare_open(os.path.join(engine, name))
            for ln, src in bare:
                problems.append("dex2c/%s:%d  %s" % (name, ln, src[:60]))
        self.assertEqual(problems, [],
                         "dex2c/ 下有 open() 缺 encoding：\n" + "\n".join(problems))

    def test_dex2c_cpp_actually_needs_utf8(self):
        """前提校验：Dex2C.cpp 里确实有非 ASCII，否则这个 bug 测不出来。"""
        path = os.path.join(lib.REPO_ROOT, "project", "jni", "nc", "Dex2C.cpp")
        with open(path, "rb") as fp:
            data = fp.read()
        non_ascii = sum(1 for b in data if b > 0x7F)
        self.assertGreater(
            non_ascii, 0,
            "Dex2C.cpp 全是 ASCII 时，GBK 也能读，这个 bug 就复现不了"
        )

    def test_gbk_read_of_dex2c_cpp_fails(self):
        """反向验证：用 GBK 读 Dex2C.cpp 必须失败。

        这条钉住"bug 真实存在"这件事 —— 如果哪天 Dex2C.cpp 变成纯 ASCII
        了，上面的断言就失去意义，这条会提醒。
        """
        path = os.path.join(lib.REPO_ROOT, "project", "jni", "nc", "Dex2C.cpp")
        with self.assertRaises(UnicodeDecodeError):
            with open(path, "r", encoding="gbk") as fp:
                fp.read()


class TestRoundTripWithGbkDefault(unittest.TestCase):
    """在"默认编码 = GBK"的环境下跑一次转译，验证不崩。

    这是对 issue #1 最接近的复现：把 open() 的默认编码改成 GBK
    （模拟 Windows），然后跑真实转译流程。
    """

    def test_compile_fixture_under_gbk(self):
        import builtins

        real_open = builtins.open

        def gbk_default_open(file, mode="r", *a, **kw):
            # 只影响"调用方没显式指定 encoding"的场景 ——
            # 正是我们要测的那种情况
            if "b" not in mode and "encoding" not in kw:
                kw["encoding"] = "gbk"
            return real_open(file, mode, *a, **kw)

        real_getpref = None
        try:
            import locale
            real_getpref = locale.getpreferredencoding
            locale.getpreferredencoding = lambda do_setlocale=True: "gbk"
            builtins.open = gbk_default_open

            compiled, _protos, errors = lib.compile_fixture()
            self.assertEqual(errors, [], "GBK 默认编码下转译报错")
            self.assertGreater(len(compiled), 0, "GBK 默认编码下没抽到方法")
        finally:
            builtins.open = real_open
            if real_getpref is not None:
                import locale
                locale.getpreferredencoding = real_getpref


if __name__ == "__main__":
    unittest.main()
