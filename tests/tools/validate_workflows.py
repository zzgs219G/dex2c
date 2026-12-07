#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 .github/workflows/*.yml 的语法。

坏掉的 workflow 不会报错 —— 它只会静默不跑。这比报错更难发现：
你以为 CI 在保护你，其实它根本没启动。

检查两项：
  1. YAML 能解析，且有 on / jobs
  2. 每个 `run:` 块的 bash 语法正确（bash -n）

需要 PyYAML。CI 里有（setup-python 不带，但 Ubuntu runner 预装）；
本地没有时跳过 YAML 解析，只做 bash 检查。

用法：python3 tests/tools/validate_workflows.py
"""

import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKFLOWS = os.path.join(REPO, ".github", "workflows")


def check_bash_blocks(raw_text, path):
    """从原始文本里粗暴切出 run: 块做 bash -n。

    不用 yaml 解析结果的原因：yaml 解析需要 PyYAML，而这里希望
    在没装 PyYAML 时也能做 bash 检查（用纯文本扫描）。
    """
    problems = []
    lines = raw_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("run:"):
            indent = len(line) - len(line.lstrip())
            # 收集后续缩进更深的行
            block = []
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                if not nxt.strip():
                    block.append("")
                    j += 1
                    continue
                nxt_indent = len(nxt) - len(nxt.lstrip())
                if nxt_indent <= indent:
                    break
                block.append(nxt)
                j += 1
            if block:
                # 去掉公共缩进
                widths = [len(b) - len(b.lstrip()) for b in block if b.strip()]
                cut = min(widths) if widths else 0
                script = "\n".join(b[cut:] if b.strip() else "" for b in block)
                fd, tmp = tempfile.mkstemp(suffix=".sh")
                with os.fdopen(fd, "w") as fp:
                    fp.write(script)
                r = subprocess.run(["bash", "-n", tmp],
                                   capture_output=True, text=True)
                os.unlink(tmp)
                if r.returncode != 0:
                    problems.append(
                        "%s: run 块（第 %d 行起）bash 语法错误：\n%s"
                        % (os.path.basename(path), i + 1, r.stderr.strip())
                    )
            i = j
            continue
        i += 1
    return problems


def main():
    if not os.path.isdir(WORKFLOWS):
        print("没有 .github/workflows/，跳过")
        return 0

    files = sorted(
        os.path.join(WORKFLOWS, n) for n in os.listdir(WORKFLOWS)
        if n.endswith((".yml", ".yaml"))
    )
    if not files:
        print("没有 workflow 文件")
        return 0

    problems = []

    # 1. YAML 解析（可选）
    try:
        import yaml
    except ImportError:
        print("⚠️  没有 PyYAML，跳过 YAML 结构检查（bash 检查照做）")
        yaml = None

    for path in files:
        with open(path, encoding="utf-8") as fp:
            raw = fp.read()

        if yaml is not None:
            try:
                doc = yaml.safe_load(raw)
            except Exception as e:
                problems.append("%s: YAML 解析失败：%s"
                                % (os.path.basename(path), e))
                continue
            if not isinstance(doc, dict):
                problems.append("%s: 顶层不是 mapping" % os.path.basename(path))
                continue
            # `on` 被 YAML 当成布尔 True
            trigger = doc.get(True) or doc.get("on")
            if not trigger:
                problems.append("%s: 缺 on 触发器" % os.path.basename(path))
            if not doc.get("jobs"):
                problems.append("%s: 缺 jobs" % os.path.basename(path))

        # 2. bash 语法
        problems.extend(check_bash_blocks(raw, path))

    if problems:
        print("❌ workflow 校验失败：\n")
        for p in problems:
            print(" -", p)
        return 1

    print("✅ %d 个 workflow 校验通过（YAML%s + bash）"
          % (len(files), "" if yaml else " 跳过"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
