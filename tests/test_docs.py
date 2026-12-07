# -*- coding: utf-8 -*-
"""文档健康度：链接有效、文档不互相矛盾。

## 为什么值得测

本项目的历史教训是「注释承诺了一件没做的事」（`lib-ndk.sh` 的
`--strip-all` 注释与实际不符，安全后果严重）。文档同理：
写了 `docs/报错速查.md` 但实际没这个文件，或链接指向已删除的章节，
比没写更糟 —— 读者会以为有答案。

这里只做**机械可验证**的部分：
  · 文档链接指向的文件真实存在
  · README 的文档导航覆盖了 docs/ 下的每一份文档
  · 关键结论（硬约束）在多份文档里表述一致

不测内容质量 —— 那个只能人读。
"""

import os
import re
import unittest

import d2c_testlib as lib

DOCS = os.path.join(lib.REPO_ROOT, "docs")
README = os.path.join(lib.REPO_ROOT, "README.md")


def md_files():
    out = [README, os.path.join(lib.REPO_ROOT, "tests", "README.md")]
    for name in sorted(os.listdir(DOCS)):
        if name.endswith(".md"):
            out.append(os.path.join(DOCS, name))
    return [p for p in out if os.path.exists(p)]


def relative_links(path):
    """提取 markdown 里的相对 .md 链接。"""
    with open(path, encoding="utf-8") as fp:
        content = fp.read()
    links = re.findall(r"\]\(([^)\s]+\.md)(?:#[^)\s]*)?\)", content)
    out = []
    for link in links:
        if link.startswith(("http://", "https://", "mailto:")):
            continue
        out.append(link)
    return out


class TestDocLinks(unittest.TestCase):
    def test_all_relative_links_exist(self):
        """文档里的相对 .md 链接必须指向真实文件。"""
        broken = []
        for path in md_files():
            base = os.path.dirname(path)
            for link in relative_links(path):
                target = os.path.normpath(os.path.join(base, link))
                if not os.path.exists(target):
                    broken.append(
                        "%s → %s" % (os.path.relpath(path, lib.REPO_ROOT), link)
                    )
        self.assertEqual(broken, [], "文档链接指向不存在的文件：\n" + "\n".join(broken))


class TestReadmeNavigation(unittest.TestCase):
    def test_readme_links_every_doc(self):
        """README 的文档导航必须覆盖 docs/ 下的每一份文档。

        新增文档却忘了加进导航 = 没人会找到它。
        """
        with open(README, encoding="utf-8") as fp:
            readme = fp.read()

        missing = []
        for name in sorted(os.listdir(DOCS)):
            if not name.endswith(".md"):
                continue
            if name not in readme:
                missing.append(name)

        self.assertEqual(
            missing, [],
            "这些文档没出现在 README 的导航里：%s\n"
            "读者找不到它们，等于没写。" % missing
        )

    def test_readme_navigation_is_table(self):
        """导航应是表格形式（照着消费方 artifact-pipeline 的风格）。"""
        with open(README, encoding="utf-8") as fp:
            readme = fp.read()
        self.assertIn("## 文档导航", readme)
        # 表格至少要有 "要做什么 | 读哪份" 这样的表头
        section = readme.split("## 文档导航", 1)[1][:1500]
        self.assertIn("|---", section.replace(" ", ""),
                      "文档导航应为表格")


class TestRequiredDocs(unittest.TestCase):
    """几份关键文档必须在（缺了就是知识断代）。"""

    REQUIRED = {
        "项目导览.md": "第一次接触的入口",
        "变更历史.md": "为什么这么做的依据",
        "报错速查.md": "排障第一手材料",
        "维护路线图.md": "改代码的优先级与纪律",
        "dex2c分发包与体积.md": "体积与分发包",
        "d2c对比与构造函数闪退分析.md": "构造函数禁区的论证",
    }

    def test_required_docs_present(self):
        missing = [name for name in self.REQUIRED
                   if not os.path.exists(os.path.join(DOCS, name))]
        self.assertEqual(
            missing, [],
            "缺少关键文档：%s" % {n: self.REQUIRED[n] for n in missing}
        )


class TestHardConstraintsConsistency(unittest.TestCase):
    """三条硬约束在多份文档里必须说法一致。

    这些是"违反就崩"的约束。如果 README 说一套、项目导览说另一套，
    读者不知道该信哪个。
    """

    def _read(self, name):
        path = name if os.path.isabs(name) else os.path.join(DOCS, name)
        if not os.path.isabs(name) and not os.path.exists(path):
            path = name
        with open(path, encoding="utf-8") as fp:
            return fp.read()

    def test_constructor_guard_documented(self):
        """构造函数禁区必须在 README 和项目导览里都提到。"""
        for path in (README, os.path.join(DOCS, "项目导览.md")):
            content = self._read(path)
            self.assertIn("构造函数", content,
                          "%s 未提及构造函数禁区" % os.path.basename(path))
            self.assertIn("<init>", content,
                          "%s 未点名 <init> 守卫" % os.path.basename(path))

    def test_androguard_pin_documented(self):
        """不升级 androguard 的理由必须在 README 与导览里都有。"""
        for path in (README, os.path.join(DOCS, "项目导览.md")):
            content = self._read(path)
            self.assertIn("androguard", content)
            self.assertIn("4.x", content.replace("4.1.4", "4.x"),
                          "%s 未说明为何不能升到 4.x" % os.path.basename(path))

    def test_string_table_buffer_constraint(self):
        """d2c_str 缓冲约束必须在报错速查里可查。"""
        content = self._read(os.path.join(DOCS, "报错速查.md"))
        self.assertIn("d2c_str", content)
        self.assertIn("缓冲", content,
                      "报错速查未记录 d2c_str 缓冲覆盖这个事故")


class TestChangeLogStructure(unittest.TestCase):
    def test_changelog_has_toc(self):
        """变更历史必须有目录（169 次提交，没有导航无法使用）。"""
        content = self._read_changelog()
        self.assertIn("## 目录", content)

    def test_changelog_warns_against_reading_through(self):
        """必须明确写"不要通读"。"""
        content = self._read_changelog()
        self.assertIn("不要通读", content)

    def test_changelog_marks_abandoned_approaches(self):
        """必须记录放弃过的方案 —— 防止后人重复提议。"""
        content = self._read_changelog()
        for keyword in ("放弃", "Rust", "androguard"):
            self.assertIn(keyword, content,
                          "变更历史缺少「%s」相关内容" % keyword)

    def _read_changelog(self):
        with open(os.path.join(DOCS, "变更历史.md"), encoding="utf-8") as fp:
            return fp.read()


if __name__ == "__main__":
    unittest.main()
