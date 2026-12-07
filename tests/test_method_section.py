# -*- coding: utf-8 -*-
"""业务方法独立成段（.ncc）的回归。

## 为什么要有独立段

转译出的业务方法此前混在 `.text` 里，而下游加固只能处理【自定义段】：
  · nox 的 Amice VMP 用 `section(".ncx") + annotate("+vm_virtualize")` 标记函数
  · so-section-lock.py 只加密自定义段，不动 .text/.rodata
混在 .text 里 = 抽出来的业务逻辑永远上不了 VMP/锁箱，加固强度卡死。

段名走 `D2C_METHOD_SECTION` 宏而非硬编码：
  · 下游要接 VMP 就 `-DD2C_METHOD_SECTION='extern "C" __attribute__((section(".ncx"), annotate("+vm_virtualize")))'`
  · 不想要独立段就 `-DD2C_METHOD_SECTION='extern "C"'`，退回历史行为
"""

import os
import re
import unittest

import d2c_testlib as lib


class TestMethodSectionMacro(unittest.TestCase):
    def test_generated_code_uses_macro(self):
        """生成代码用宏，而不是硬编码 extern "C"。"""
        compiled, _p, errors = lib.compile_fixture()
        self.assertEqual(errors, [])
        text = lib.render_transpile(compiled)

        self.assertGreater(text.count("D2C_METHOD_SECTION"), 0,
                           "生成代码未使用 D2C_METHOD_SECTION 宏")
        self.assertEqual(
            text.count('extern "C" JNIEXPORT'), 0,
            "仍有裸 extern \"C\" 修饰 —— 这些函数会落回 .text，"
            "下游 VMP/段加密够不着"
        )

    def test_every_function_has_macro(self):
        """每个业务方法都要带宏，不能漏。"""
        compiled, _p, _e = lib.compile_fixture()
        text = lib.render_transpile(compiled)

        # 每个方法定义形如 `D2C_METHOD_SECTION ... \nJava_xxx(`
        # 统计函数定义数 vs 宏出现次数
        n_funcs = len(re.findall(r"^Java_\w+\(", text, re.M))
        n_macro = text.count("D2C_METHOD_SECTION")
        self.assertGreater(n_funcs, 0)
        self.assertEqual(
            n_macro, n_funcs,
            "宏出现 %d 次但函数有 %d 个 —— 有函数没带段属性"
            % (n_macro, n_funcs)
        )

    def test_macro_keeps_extern_c(self):
        """宏展开后必须含 extern "C"。

        ⚠️ 这是真实踩过的坑：第一版宏只写了 `__attribute__((section(...)))`，
        把生成代码里的 `extern "C"` 整个替换掉了 → C++ 名字修饰 →
        JNI 按未修饰名找不到符号 → 运行期 UnsatisfiedLinkError。
        是 golden 的 diff（`extern "C"` → `D2C_METHOD_SECTION`）暴露的。
        """
        header = os.path.join(lib.REPO_ROOT, "project", "jni", "nc", "Dex2C.h")
        with open(header, encoding="utf-8") as fp:
            content = fp.read()

        # 取 #define D2C_METHOD_SECTION 那一行（跳过注释）
        m = re.search(r"^#define\s+D2C_METHOD_SECTION\s+(.+)$", content, re.M)
        self.assertIsNotNone(m, "Dex2C.h 里找不到 D2C_METHOD_SECTION 定义")
        definition = m.group(1)
        self.assertIn('extern "C"', definition,
                      "宏定义缺 extern \"C\" —— 会导致 C++ 名字修饰，"
                      "JNI 运行时找不到符号")

    def test_default_section_name(self):
        """默认段名是 `.text.ncc` —— 链接后会被合并进 `.text`。

        2026-12 从独立的 `.ncc` 改成 `.text.ncc`：独立段名是明显的加固
        指纹（逆向者一扫段表就看出 so 被处理过）。以 `.text.` 开头的段
        走 GNU 链接器孤儿段默认规则，自动并入 `.text`，段名不保留。
        """
        header = os.path.join(lib.REPO_ROOT, "project", "jni", "nc", "Dex2C.h")
        with open(header, encoding="utf-8") as fp:
            content = fp.read()
        m = re.search(r"^#define\s+D2C_METHOD_SECTION\s+(.+)$", content, re.M)
        self.assertIsNotNone(m)
        self.assertIn('section(".text.ncc")', m.group(1),
                      "默认段名应为 .text.ncc（会被合并进 .text，不留指纹）")

    def test_never_uses_nox_section_names(self):
        """绝不能占用 nox 锁箱的段名。

        `.ncx` / `.ncxr` / `.ncxh` / `.ncxhr` / `.nck` / `.ncks` 是
        nox 锁箱设施的专属段（真相源：nox 的 nc_guard_layout.h）。
        dex2c 若占用，同一段会被两方同时处理 → 运行期损坏。

        这条钉住"不许为了接 VMP 就顺手写 .ncx"。
        """
        header = os.path.join(lib.REPO_ROOT, "project", "jni", "nc", "Dex2C.h")
        with open(header, encoding="utf-8") as fp:
            content = fp.read()

        # 只看 #define 那一行（注释里会提到这些名字作为警告）
        m = re.search(r"^#define\s+D2C_METHOD_SECTION\s+(.+)$", content, re.M)
        definition = m.group(1)
        for forbidden in (".ncx", ".ncxr", ".ncxh", ".ncxhr", ".nck", ".ncks"):
            self.assertNotIn(
                forbidden, definition,
                "默认段名不能是 nox 的 %s —— 那是锁箱专属段，会冲突"
                % forbidden
            )

    def test_macro_is_overridable(self):
        """宏必须可被 -D 覆盖（下游接 VMP 的唯一入口）。"""
        header = os.path.join(lib.REPO_ROOT, "project", "jni", "nc", "Dex2C.h")
        with open(header, encoding="utf-8") as fp:
            content = fp.read()
        self.assertIn("#ifndef D2C_METHOD_SECTION", content,
                      "宏必须用 #ifndef 守卫，否则 -D 覆盖会冲突")


class TestAndroidMkSectionFlags(unittest.TestCase):
    def test_function_sections_enabled(self):
        """需要 -ffunction-sections/-fdata-sections。

        段属性只保证函数进指定段；没有 -ffunction-sections 时，
        编译器仍可能把相邻函数合并，且 --gc-sections 无法按函数回收。
        """
        mk = os.path.join(lib.REPO_ROOT, "project", "jni", "Android.mk")
        with open(mk, encoding="utf-8") as fp:
            content = fp.read()
        self.assertIn("-ffunction-sections", content)
        self.assertIn("-fdata-sections", content)


if __name__ == "__main__":
    unittest.main()
