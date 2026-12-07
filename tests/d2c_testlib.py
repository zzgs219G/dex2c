# -*- coding: utf-8 -*-
"""测试共用的装载器与工具。

`dcc.py` 是个脚本而非包（顶层无 `__init__.py`，`__main__` 里直接 argparse），
所以用 importlib 按路径加载，而不是 `import dcc`。
"""

import os
import sys
import importlib.util
import hashlib

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TESTS_DIR)
FIXTURES = os.path.join(TESTS_DIR, "fixtures")
GOLDEN = os.path.join(TESTS_DIR, "golden")

FIXTURE_DEX = os.path.join(FIXTURES, "fixture.dex")
EMPTY_038_DEX = os.path.join(FIXTURES, "empty-038.dex")
FIXTURE_SHA256_FILE = os.path.join(FIXTURES, "fixture.dex.sha256")

UPDATE_GOLDEN = os.environ.get("D2C_UPDATE_GOLDEN") == "1"

_dcc_module = None


def load_dcc():
    """按路径加载 dcc.py，返回模块对象（进程内缓存，只加载一次）。

    加载 dcc.py 会连带 import vendored androguard 与 dex2c，耗时约 1-2 秒，
    所以缓存。注意不能放在 import 期做 —— `dcc.py` 顶层会读 dcc.cfg 吗？
    不会（读 cfg 在 `__main__` 分支里），所以加载是安全的。
    """
    global _dcc_module
    if _dcc_module is not None:
        return _dcc_module

    if REPO_ROOT not in sys.path:
        sys.path.insert(0, REPO_ROOT)

    path = os.path.join(REPO_ROOT, "dcc.py")
    spec = importlib.util.spec_from_file_location("dcc_under_test", path)
    module = importlib.util.module_from_spec(spec)
    # cwd 影响 dcc.py 里相对路径（tools/、loader/）的解析；
    # compile_dex 这条路径不碰它们，但保持 cwd=仓库根最稳妥。
    cwd = os.getcwd()
    os.chdir(REPO_ROOT)
    try:
        spec.loader.exec_module(module)
    finally:
        os.chdir(cwd)

    # show_logging(INFO) 会把每个方法的 debug 日志全打出来，测试输出淹没
    from logging import ERROR
    module.show_logging(level=ERROR)

    _dcc_module = module
    return module


def write_filter(rules, directory=None):
    """把过滤规则写成临时文件，返回路径。

    `compile_dex` 只接受文件路径（它自己 open + 逐行 strip），
    没有接受列表的入口 —— 不要为了测试改它的签名。
    """
    import tempfile
    rules = list(rules)
    body = "\n".join(rules) + "\n"
    if directory:
        path = os.path.join(directory, "filter-%s.txt" % hashlib.sha256(body.encode()).hexdigest()[:12])
    else:
        fd, path = tempfile.mkstemp(suffix=".txt", prefix="d2c-filter-")
        os.close(fd)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(body)
    return path


def compile_fixture(rules=("Lcom/fixture/.*",), obfus=False, dynamic_register=False,
                    apkfile=None, allow_global=True):
    """跑一次转译，返回 (compiled_methods, prototypes, errors)。"""
    dcc = load_dcc()
    filter_path = write_filter(rules)
    try:
        return dcc.compile_dex(
            apkfile or FIXTURE_DEX,
            filter_path,
            obfus,
            dynamic_register,
            allow_global,
        )
    finally:
        try:
            os.unlink(filter_path)
        except OSError:
            pass


def render_transpile(compiled_methods):
    """把转译结果渲染成稳定、可读、可 diff 的文本。

    排序键显式化：`compile_dex` 返回的 dict 插入顺序已经是确定的（确定性
    实测见 docs/维护路线图.md §2.1），但 golden 不该依赖 dict 顺序 ——
    显式 sorted 让「输出稳定」这一性质由测试保证，而不是由 CPython 的实现细节保证。

    ⚠️ 不要在这里自己加 `/* class->method */` 头：转译产物**本身**已经带了
    （writer.py 生成时写的），再包一层会让 golden 里每条方法出现两个相同注释。
    """
    out = []
    for key in sorted(compiled_methods):
        body = compiled_methods[key]
        out.append(body)
        if not body.endswith("\n"):
            out.append("\n")
        out.append("\n")
    return "".join(out)


def golden_path(name):
    return os.path.join(GOLDEN, name)


def check_golden(testcase, name, actual_text):
    """对比 golden。设置 D2C_UPDATE_GOLDEN=1 时改写 golden 并跳过断言。"""
    path = golden_path(name)

    if UPDATE_GOLDEN:
        os.makedirs(GOLDEN, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fp:
            fp.write(actual_text)
        return

    if not os.path.exists(path):
        testcase.fail(
            "缺少 golden 文件 %s。\n"
            "首次建立基线：python3 tests/run.py --update-golden" % path
        )

    with open(path, "r", encoding="utf-8", newline="") as fp:
        expected = fp.read()

    if expected == actual_text:
        return

    # 只报第一处差异 + 行号，整份 diff 太吵（单模式就有上千行）
    expected_lines = expected.splitlines()
    actual_lines = actual_text.splitlines()
    for i in range(max(len(expected_lines), len(actual_lines))):
        e = expected_lines[i] if i < len(expected_lines) else "<EOF>"
        a = actual_lines[i] if i < len(actual_lines) else "<EOF>"
        if e != a:
            testcase.fail(
                "golden 不一致：%s 第 %d 行\n"
                "  期望: %r\n"
                "  实际: %r\n"
                "（共 %d 行 vs %d 行）\n"
                "若这是预期的行为变化：python3 tests/run.py --update-golden，"
                "然后逐条 review git diff tests/golden/"
                % (name, i + 1, e, a, len(expected_lines), len(actual_lines))
            )
