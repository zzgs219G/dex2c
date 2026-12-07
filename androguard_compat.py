# -*- coding: utf-8 -*-
"""androguard 版本兼容层。

## 为什么需要

本项目 vendored 的是 androguard **3.3.5**（`androguard/` 目录，带 amimo 的
异常分析补丁）。主线已到 4.1.4（5.0 是 Rust 重写，未发 PyPI）。

两者 API 差异实测只有三处：

| 项 | 3.3.5 | 4.1.4 |
|---|---|---|
| 模块位置 | `androguard.core.bytecodes.apk` | `androguard.core.apk` |
| 模块位置 | `androguard.core.bytecodes.dvm` | `androguard.core.dex` |
| 日志开关 | `androguard.core.androconf.show_logging` | **已删除** |

`Analysis` / `MethodAnalysis` / `ClassAnalysis` / `Exceptions` 接口**一致**，
`Analysis.add(vm)` 签名未变（之前误读成变了 —— 那是 `BasicBlocks.add`）。

## 这个模块做什么

统一从一处 import，两个版本都往下走：

    from androguard_compat import apk, dvm, analysis, show_logging, read

这样：
  · 现在（vendored 3.3.5）：行为完全不变
  · 将来换 4.1.4：只改这一份文件，dcc.py / dex2c/ 零改动

## 还没做的部分

**amimo 的异常分析补丁无法自动移植。** 3.3.5 那份带 `may_throw_ops`
逻辑（单语句块、无 catch 边、catchall 最后处理），4.x 里没有。
换 4.x 时要么手工移植（补丁上下文变了不少），要么接受行为差异。
这个模块会在检测到 4.x 时打 warning。
"""

import warnings

_VERSION = None
_IS_V4 = False


def _detect():
    """探测当前 androguard 版本与大版本号。"""
    global _VERSION, _IS_V4
    if _VERSION is not None:
        return
    import androguard

    _VERSION = getattr(androguard, "__version__", "unknown")
    try:
        major = int(_VERSION.split(".")[0])
    except (ValueError, AttributeError):
        major = 0
    _IS_V4 = major >= 4


_detect()


def version():
    return _VERSION


def is_v4():
    return _IS_V4


# ── dex 解析层 ────────────────────────────────────────────────────────
if _IS_V4:
    # 4.x 把 bytecodes 拆成 core.apk / core.dex
    from androguard.core import apk          # noqa: F401
    from androguard.core import dex as dvm   # noqa: F401  沿用旧名 dvm，调用点零改动

    warnings.warn(
        "使用 androguard %s（>=4.x）。注意：amimo 的异常分析补丁"
        "（may_throw_ops / determineException 行为）不在这个版本里，"
        "带 try-catch 的方法转译结果可能与 3.3.5 不同。" % _VERSION,
        RuntimeWarning,
        stacklevel=2,
    )
else:
    from androguard.core.bytecodes import apk   # noqa: F401
    from androguard.core.bytecodes import dvm   # noqa: F401

# ── 分析层（两版本路径相同）──────────────────────────────────────────
from androguard.core.analysis import analysis   # noqa: F401

# ── 其它 ──────────────────────────────────────────────────────────────
try:
    from androguard.core import androconf
except ImportError:  # pragma: no cover
    androconf = None

try:
    from androguard.util import read
except ImportError:  # pragma: no cover - 4.x 里仍在，只是兜底
    def read(filename):
        with open(filename, "rb") as fp:
            return fp.read()


def show_logging(level=None):
    """4.x 删掉了 `androconf.show_logging`，这里用标准 logging 替代。

    原函数行为：配置 androguard 内部 logger 的输出级别与格式。
    我们用 logging.basicConfig 做等价的事 —— 够用，且不依赖私有 API。
    """
    if androconf is not None and hasattr(androconf, "show_logging"):
        return androconf.show_logging(level=level) if level else androconf.show_logging()

    import logging

    root = logging.getLogger()
    if level is not None:
        root.setLevel(level)
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("[%(levelname)-8s] %(name)s: %(message)s")
        )
        root.addHandler(handler)


def is_android(filename):
    """文件类型探测，两版本都有，统一入口。"""
    if androconf is not None and hasattr(androconf, "is_android"):
        return androconf.is_android(filename)
    from androguard.core import androconf as ac  # pragma: no cover
    return ac.is_android(filename)
