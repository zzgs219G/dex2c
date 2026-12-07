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

# 默认路线是 HTTP 下载公开仓库的 4.7MB 样本。测试不能真去下 ——
# 把它指到必然不可达的地址（端口 1），走"下载失败 → 返回 3"的分支。
UNREACHABLE = "127.0.0.1:1/never"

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
            r = run_fetch(out, D2C_PIPELINE_REPO=UNREACHABLE)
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
            r = run_fetch(out, D2C_SAMPLE_APK_PATH=src, D2C_PIPELINE_REPO=UNREACHABLE)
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
            r = run_fetch(out, D2C_SAMPLE_APK_B64=b64, D2C_PIPELINE_REPO=UNREACHABLE)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.exists(out))

    def test_bad_file_returns_failure(self):
        """取到了但不是合法 APK → 必须是 1（真失败），不能当跳过。"""
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "bad.apk")
            with open(bad, "w") as fp:
                fp.write("this is not a zip")
            out = os.path.join(d, "out.apk")
            r = run_fetch(out, D2C_SAMPLE_APK_PATH=bad, D2C_PIPELINE_REPO=UNREACHABLE)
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
            r = run_fetch(out, D2C_SAMPLE_APK_PATH="/nonexistent/xx.apk",
                          D2C_PIPELINE_REPO=UNREACHABLE)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)


class TestSampleUrl(unittest.TestCase):
    """下载地址必须对中文路径做 percent-encode。

    样本文件名是 `样本.apk`。不编码的 URL 在某些 HTTP 栈上会被拒或 404
    —— 而 CI 里表现为"下载失败"，排查时会误以为是网络问题。
    """

    def _mod(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("fetch_sample", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_url_percent_encodes_chinese(self):
        mod = self._mod()
        url = mod.raw_url()
        # 用 api.github.com 而不是 raw.githubusercontent.com ——
        # 实测后者在某些网络（含本地 Termux）Connection refused。
        self.assertIn("api.github.com", url)
        self.assertIn("artifact-pipeline", url)
        self.assertNotIn(
            "样本", url,
            "URL 里出现未编码的中文 —— 某些 HTTP 栈会 404"
        )
        self.assertIn(
            "%E6%A0%B7%E6%9C%AC", url,
            "应含 样本 的 UTF-8 percent-encoding"
        )

    def test_url_includes_ref(self):
        mod = self._mod()
        self.assertIn("ref=main", mod.raw_url())

    def test_requests_raw_media_type(self):
        """必须请求 raw 媒体类型，否则拿到的是 JSON 里包的 base64。

        用 base64 会多 33% 流量（4.7MB → 6.3MB），且要自己解码。
        """
        with open(SCRIPT, encoding="utf-8") as fp:
            code = fp.read()
        self.assertIn("application/vnd.github.raw", code)

    def test_expected_size_is_checked(self):
        """必须校验下载大小 —— 截断是实测存在的。

        实测同一 URL 连下 3 次：2 次完整 4,725,310 B，1 次只到 427,175 B
        却返回 HTTP 200（连接被中途 reset）。截断的 APK 不会立刻报错。
        """
        with open(SCRIPT, encoding="utf-8") as fp:
            code = fp.read()
        self.assertIn("EXPECTED_SIZE", code)
        self.assertIn("SIZE_TOLERANCE", code)

    def test_url_overridable(self):
        """D2C_SAMPLE_URL 必须能整体覆盖（镜像 / 仓库搬家）。

        ⚠️ 覆盖值要在 raw_url() 调用时读环境变量，不能在 import 期读 ——
        否则测试里设不进去，实际使用也没法按 job 切换。
        """
        mod = self._mod()
        old = os.environ.get("D2C_SAMPLE_URL")
        try:
            os.environ["D2C_SAMPLE_URL"] = "https://mirror.example/x.apk"
            self.assertEqual(mod.raw_url(), "https://mirror.example/x.apk")
        finally:
            if old is None:
                os.environ.pop("D2C_SAMPLE_URL", None)
            else:
                os.environ["D2C_SAMPLE_URL"] = old


class TestNdkVersionPinned(unittest.TestCase):
    """CI 必须固定 NDK 版本，且与消费方一致。

    ## 为什么

    消费方 artifact-pipeline 用 r29（29.0.14206865），理由是「与
    tools/nox.zip 里的 libnox.a 同版本，消除跨版本混链」。

    runner 预装三个 NDK：27.3.13750724 / 29.0.14206865 / 30.0.16248370。
    `ANDROID_NDK_LATEST_HOME` 指向 r30 —— 用了它，我们这边"编过"的东西
    到消费方那边可能炸，反之亦然。

    ## 实测教训（2026-12）

    用 r30 编动态注册变体时报
      undefined symbol: Java_xxx(_JNIEnv*, _jobject*)
    根因是 extern "C" 缺失（已修），但这也说明不同 NDK 版本会暴露
    不同的问题。CI 要和消费方用同一个版本，结论才有意义。
    """

    def test_uses_pinned_r29_not_latest(self):
        """NDK 版本固定在 locate-ndk.sh 里（2026-12 从 workflow 抽出）。"""
        wf = os.path.join(lib.REPO_ROOT, ".github", "workflows", "build.yml")
        with open(wf, encoding="utf-8") as fp:
            code = "\n".join(
                l for l in fp.read().splitlines()
                if not l.lstrip().startswith("#")
            )
        # workflow 只调用脚本，不该自己拼 NDK 路径
        self.assertIn("locate-ndk.sh", code, "workflow 应调用 locate-ndk.sh")
        self.assertNotIn(
            "ANDROID_NDK_LATEST_HOME", code,
            "不能用 ANDROID_NDK_LATEST_HOME（指向 r30，与消费方的 r29 不一致）"
        )

        script = os.path.join(lib.REPO_ROOT, ".github", "scripts",
                              "locate-ndk.sh")
        with open(script, encoding="utf-8") as fp:
            body = fp.read()
        self.assertIn("29.0.14206865", body,
                      "locate-ndk.sh 应优先 r29（29.0.14206865），与消费方一致")


class TestStepIdIntegrity(unittest.TestCase):
    """workflow 里引用的每个 step id 都必须真实定义。

    ## 为什么

    2026-12 我替换 `Locate NDK` 步骤时，误删了 full job 的
    `Fetch sample APK`（id: sample）。后果不是报错，而是：

      · `if: steps.sample.outputs.have == '1'` 面对不存在的 step
        → 条件恒假 → 后续 Transpile / Verify / Upload **全部静默跳过**
      · job 显示"成功"，但根本没出包

    比报错更难发现的失败。
    """

    def test_all_referenced_step_ids_exist(self):
        import re
        path = os.path.join(lib.REPO_ROOT, ".github", "workflows", "build.yml")
        with open(path, encoding="utf-8") as fp:
            content = fp.read()

        defined = set(re.findall(r"^\s+id:\s*(\S+)", content, re.M))
        referenced = set(re.findall(r"steps\.(\w+)\.outputs", content))
        missing = referenced - defined
        self.assertEqual(
            missing, set(),
            "workflow 引用了不存在的 step id：%s\n"
            "这些 if 条件会恒假，后续步骤静默跳过、job 却显示成功。"
            % sorted(missing)
        )


class TestWorkflowWiring(unittest.TestCase):
    """workflow 里的接线不能退化成"取不到就当成功"。"""

    def test_workflow_distinguishes_skip_from_failure(self):
        """Fetch 步骤必须区分 rc=3（跳过）与其它（失败）。

        ⚠️ 不 import yaml：CI 的 requirements.txt 里没有 PyYAML，
        测试依赖它会让 CI 直接 ModuleNotFoundError（实测踩过）。
        这里用文本断言 —— 对"某个步骤里出现了什么"足够。
        """
        path = os.path.join(lib.REPO_ROOT, ".github", "workflows", "build.yml")
        with open(path, encoding="utf-8") as fp:
            content = fp.read()

        self.assertIn("Fetch sample APK", content, "找不到 Fetch sample APK 步骤")
        # 取该步骤往后的 60 行作为它的脚本体
        idx = content.index("Fetch sample APK")
        script = "\n".join(content[idx:].splitlines()[:60])
        self.assertIn("rc=$?", script, "必须捕获脚本退出码")
        self.assertIn("3)", script, "必须单独处理 3（跳过）")
        self.assertIn("*)", script, "其它退出码必须当失败")

    def test_later_steps_gated_on_have(self):
        """取不到样本时，构建/校验/上传都不能跑。

        同样不 import yaml（CI 没有 PyYAML）。
        """
        path = os.path.join(lib.REPO_ROOT, ".github", "workflows", "build.yml")
        with open(path, encoding="utf-8") as fp:
            lines = fp.read().splitlines()

        gated = ["Transpile + build + sign", "Verify output APK", "Upload APK"]
        for step_name in gated:
            idx = next(
                (i for i, l in enumerate(lines) if l.strip() == "- name: " + step_name),
                None,
            )
            self.assertIsNotNone(idx, "找不到步骤: %s" % step_name)
            # 该步骤后面几行里必须有 if 门控
            window = "\n".join(lines[idx:idx + 4])
            self.assertIn(
                "steps.sample.outputs.have", window,
                "步骤 %s 没被 steps.sample.outputs.have 门控 ——"
                "取不到样本时会跑到空文件上" % step_name
            )


if __name__ == "__main__":
    unittest.main()
