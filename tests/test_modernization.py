# -*- coding: utf-8 -*-
"""代码现代化的回归：py2 兼容残留不得回流。

## 背景

引擎继承自 amimo/dcc（2019），带着一堆 Python 2 兼容层：

    from builtins import object    # 依赖 future 包
    from __future__ import print_function
    from __future__ import division

这些在 py3 下**完全无用**（py3 的 object/range/str/zip 就是内建），
但 `from builtins import ...` 需要 `future` 这个已归档停更的包，
等于为了几行死代码背一个依赖。

2026-12 已全部删除（6 个文件 15 处），requirements.txt 同步移除 future。
这个文件钉住清理结果，防止后续从上游 cherry-pick 或手滑带回。

## 为什么值得测

纯风格改动通常不值得写测试。这里例外：`future` 是**依赖**，不是风格。
残留一行 `from builtins import object` 就等于 requirements 必须留着 future，
删了依赖却没删干净 → 干净环境直接 ImportError。
"""

import os
import re
import unittest

import d2c_testlib as lib

PY2_RESIDUE = [
    (r"^from builtins import \w+", "`from builtins import` 是 py2 兼容层（依赖 future 包）"),
    (r"^from __future__ import print_function", "py2 的 print 语句兼容,py3 无意义"),
    (r"^from __future__ import division", "py3 除法已是真除法"),
    (r"^from __future__ import unicode_literals", "py3 str 已是 unicode"),
    (r"\.has_key\(", "py2 dict 方法,py3 用 `in`"),
    (r"^\s*print\s+['\"]", "py2 print 语句"),
]


class TestNoPy2Residue(unittest.TestCase):
    def test_engine_has_no_py2_shims(self):
        """dex2c/ 与 dcc.py 里不得有 py2 兼容残留。"""
        targets = [os.path.join(lib.REPO_ROOT, "dcc.py")]
        engine = os.path.join(lib.REPO_ROOT, "dex2c")
        for name in sorted(os.listdir(engine)):
            if name.endswith(".py"):
                targets.append(os.path.join(engine, name))

        problems = []
        for path in targets:
            with open(path, encoding="utf-8") as fp:
                for lineno, line in enumerate(fp, 1):
                    for pattern, why in PY2_RESIDUE:
                        if re.search(pattern, line):
                            problems.append(
                                "%s:%d  %s\n    %s"
                                % (os.path.relpath(path, lib.REPO_ROOT),
                                   lineno, why, line.rstrip())
                            )
        self.assertEqual(
            problems, [],
            "发现 Python 2 兼容残留（py3 下无意义，且 `from builtins` 会"
            "强制依赖已停更的 future 包）：\n" + "\n".join(problems)
        )


class TestRequirementsHygiene(unittest.TestCase):
    def test_future_not_required(self):
        """requirements.txt 不该再要 future。"""
        path = os.path.join(lib.REPO_ROOT, "requirements.txt")
        with open(path, encoding="utf-8") as fp:
            content = fp.read()

        # 只看未注释的行
        active = [
            line.strip() for line in content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        names = [re.split(r"[<>=!~]", l)[0].strip().lower() for l in active]
        self.assertNotIn("future", names,
                         "requirements.txt 仍要求 future —— py2 残留已清理，"
                         "这个包 2021 年已归档停更")
        self.assertNotIn("pydot", names,
                         "pydot 只用于 DEBUG 画图，应为可选依赖"
                         "（dex2c/graph.py 的 draw() 已改成延迟 import + 友好报错）")

    def test_lower_bounds_are_recent(self):
        """版本下限不能是"上古版本"。

        历史教训：曾写 lxml>=4.3.0、asn1crypto>=0.24.0（都是 2018 年的），
        一旦 pip 环境被别的包降级就会装到 8 年前的版本而没人发现。
        """
        path = os.path.join(lib.REPO_ROOT, "requirements.txt")
        with open(path, encoding="utf-8") as fp:
            lines = [l.strip() for l in fp if l.strip() and not l.strip().startswith("#")]

        ancient = {"lxml": "4.9", "asn1crypto": "1.5", "networkx": "3.0"}
        for line in lines:
            name = re.split(r"[<>=!~]", line)[0].strip().lower()
            if name not in ancient:
                continue
            m = re.search(r">=\s*([\d.]+)", line)
            self.assertIsNotNone(m, f"{name} 应写下限，实际: {line}")
            got = m.group(1)
            need = ancient[name]
            self.assertGreaterEqual(
                tuple(int(x) for x in got.split(".")[:2]),
                tuple(int(x) for x in need.split(".")[:2]),
                f"{name}>={got} 低于建议下限 {need}（那已是多年前的版本）"
            )


class TestEngineImportsWithoutFuture(unittest.TestCase):
    def test_modules_import_when_future_and_pydot_blocked(self):
        """future / pydot 不可用时，引擎模块必须仍能导入。

        ⚠️ 这是"删了 builtins 却没删干净"的唯一可靠检验方式 ——
        光看 grep 结果不够，导入链会暴露间接依赖。
        """
        import subprocess
        import sys

        script = r'''
import sys
class Blocker:
    def find_module(self, name, path=None):
        return self if name in ("future", "pydot", "past") else None
    def load_module(self, name):
        raise ImportError("blocked: " + name)
sys.meta_path.insert(0, Blocker())
for m in list(sys.modules):
    if m.startswith(("future", "past", "pydot")):
        del sys.modules[m]
sys.path.insert(0, "__REPO_ROOT__")
import importlib
for mod in ["dex2c.basic_blocks", "dex2c.graph", "dex2c.compiler",
            "dex2c.instruction", "dex2c.opcode_ins", "dex2c.writer",
            "dex2c.strings", "dex2c.util"]:
    importlib.import_module(mod)
print("OK")
'''.replace("__REPO_ROOT__", lib.REPO_ROOT)

        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(
            result.returncode, 0,
            "屏蔽 future/pydot 后引擎导入失败（说明还有隐藏依赖）：\n"
            + result.stdout + result.stderr
        )


if __name__ == "__main__":
    unittest.main()
