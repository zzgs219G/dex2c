# -*- coding: utf-8 -*-
"""CI 取样本 APK 的脚本行为。

## 为什么值得测

`fetch-sample-apk.py` 有三种结果，混淆任何两种都会导致误判：

    0  取到了     → 继续完整构建
    3  没有样本   → 跳过，**不算失败**（skeleton job 仍在保护代码生成）
    其它 真失败   → 必须红（配了 secret 但取坏了，不能被当成"跳过"）

如果 3 和 1 混了，会出现两种坏情况：
  · 真失败被当跳过 → 样本悄悄没取到，CI 绿了但从未验证过完整链路
  · 没配 secret 被当失败 → 每次 CI 都红，人会去关掉这个 workflow

## 环境变量大小限制（实测踩到）

6.3 MB 的 base64 APK 塞进环境变量会 `OSError: Argument list too long`
（内核单变量上限 ~2 MB）。所以脚本必须支持 `D2C_SAMPLE_APK_PATH`
（runner 上的文件路径），不能只依赖 base64 secret。
"""

import base64
import os
import subprocess
import sys
import tempfile
import unittest

import d2c_testlib as lib

SCRIPT = os.path.join(lib.REPO_ROOT, ".github", "scripts", "fetch-sample-apk.py")

# 不靠任何外部输入的环境（清掉三个入口变量）
CLEAN_ENV_KEYS = ("D2C_SAMPLE_APK_PATH", "D2C_SAMPLE_APK_B64", "D2C_PIPELINE_TOKEN")


def run_fetch(out_path, **env_overrides):
    env = {k: v for k, v in os.environ.items() if k not in CLEAN_ENV_KEYS}
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, SCRIPT, out_path],
        capture_output=True, text=True, env=env, timeout=300,
    )


def make_fake_apk(path, dex_size=4096):
    """造一个最小合法 APK：PK 头 + 一个 classes.dex。

    dex_size 默认 4KB —— 必须 > 1KB，因为脚本有个"解出内容太小就
    认定 secret 没设对"的保护（防 base64 被截断）。测太小会让
    这个保护误触发。
    """
    import zipfile
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("classes.dex", b"dex\n035\x00" + b"\x00" * dex_size)
    return path


class TestFetchSampleApk(unittest.TestCase):
    def test_no_sample_returns_skip_code(self):
        """没有样本时必须返回 3（跳过），不是 1（失败）。"""
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.apk")
            r = run_fetch(out)
            self.assertEqual(
                r.returncode, 3,
                "无样本应返回 3（跳过）。返回 1 会让 CI 每次红；"
                "返回 0 会让后续步骤拿到不存在的文件。\n"
                + r.stdout + r.stderr
            )
            self.assertIn("跳过完整构建", r.stdout)
            self.assertFalse(os.path.exists(out), "跳过时不该产出文件")

    def test_path_route_works(self):
        """D2C_SAMPLE_APK_PATH 路线：大 APK 的唯一可行方式。"""
        with tempfile.TemporaryDirectory() as d:
            src = make_fake_apk(os.path.join(d, "src.apk"))
            out = os.path.join(d, "out.apk")
            r = run_fetch(out, D2C_SAMPLE_APK_PATH=src)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.exists(out))
            self.assertEqual(
                os.path.getsize(src), os.path.getsize(out),
                "拷贝后大小应一致"
            )

    def test_base64_route_works_for_small_apk(self):
        with tempfile.TemporaryDirectory() as d:
            src = make_fake_apk(os.path.join(d, "src.apk"))
            with open(src, "rb") as fp:
                b64 = base64.b64encode(fp.read()).decode()
            out = os.path.join(d, "out.apk")
            r = run_fetch(out, D2C_SAMPLE_APK_B64=b64)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.exists(out))

    def test_bad_file_returns_failure(self):
        """取到了但不是合法 APK → 必须是 1（真失败），不能当跳过。"""
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "bad.apk")
            with open(bad, "w") as fp:
                fp.write("this is not a zip")
            out = os.path.join(d, "out.apk")
            r = run_fetch(out, D2C_SAMPLE_APK_PATH=bad)
            self.assertEqual(
                r.returncode, 1,
                "坏样本必须返回 1。若返回 3，CI 会静默跳过完整构建 ——"
                "配置错了却永远绿灯。\n" + r.stdout + r.stderr
            )

    def test_missing_path_is_skip_not_failure(self):
        """D2C_SAMPLE_APK_PATH 指向不存在的文件 → 当作"没有样本"（3）。

        理由：那是"没配置好"，不是"配了但坏了"。两种情况都该继续
        （skeleton 仍有效），但提示不同。
        """
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.apk")
            r = run_fetch(out, D2C_SAMPLE_APK_PATH="/nonexistent/xx.apk")
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)


class TestWorkflowWiring(unittest.TestCase):
    """workflow 里的接线不能退化成"取不到就当成功"。"""

    def test_workflow_distinguishes_skip_from_failure(self):
        import yaml
        path = os.path.join(lib.REPO_ROOT, ".github", "workflows", "build.yml")
        with open(path, encoding="utf-8") as fp:
            doc = yaml.safe_load(fp)

        steps = doc["jobs"]["full"]["steps"]
        fetch = [s for s in steps if s.get("name") == "Fetch sample APK"]
        self.assertEqual(len(fetch), 1, "找不到 Fetch sample APK 步骤")

        script = fetch[0]["run"]
        self.assertIn("rc=$?", script, "必须捕获脚本退出码")
        self.assertIn("3)", script, "必须单独处理 3（跳过）")
        self.assertIn("*", script, "其它退出码必须当失败")

    def test_later_steps_gated_on_have(self):
        """取不到样本时，构建/校验/上传都不能跑。"""
        import yaml
        path = os.path.join(lib.REPO_ROOT, ".github", "workflows", "build.yml")
        with open(path, encoding="utf-8") as fp:
            doc = yaml.safe_load(fp)

        gated = {"Transpile + build + sign", "Verify output APK", "Upload APK"}
        for step in doc["jobs"]["full"]["steps"]:
            if step.get("name") in gated:
                self.assertIn(
                    "steps.sample.outputs.have",
                    step.get("if", ""),
                    "步骤 %s 没被 steps.sample.outputs.have 门控 ——"
                    "取不到样本时会跑到空文件上" % step["name"]
                )


if __name__ == "__main__":
    unittest.main()
