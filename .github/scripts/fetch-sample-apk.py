#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取 CI 用的样本 APK。

## 为什么不入库到本仓库

本仓库 `.gitignore` 忽略 `*.apk`（刻意如此 —— 二进制样本不该跟着引擎走，
引擎分发包 `tools/dex2c.zip` 只有 9.5 MB，塞个 4.7 MB 的 APK 进去不合适）。

## 样本从哪来

用**消费方仓库**里的同一份样本，两条路：

  1. `D2C_SAMPLE_APK_B64` secret（base64 编码的 APK）
     最直接，但需要手动配置一次。
     ⚠️ **环境变量有大小上限（实测 ~2MB，6.3MB 的 base64 直接 E2BIG）**。
       大 APK 请改用 `D2C_SAMPLE_APK_PATH`（runner 上的文件路径）——
       比如用 actions/cache 或前一步下载好的文件。

  2. 从 `artifact-pipeline` 仓库取
     样本在那边是 **git 跟踪的**（`scripts/样本.apk`），路径固定。
     需要 `D2C_PIPELINE_TOKEN`（对私有仓库的 read 权限）。

两者都没有时**不失败** —— 打 warning 跳过完整构建。skeleton job 仍然
用 fixture dex 覆盖全部代码生成路径，不会因为缺样本而失去保护。

## 样本是什么

`com.xixin.box`（简盒）v2.1.2 —— 用户提供的私有包，**没有公开下载地址**。
不写死任何 URL：写死了会在包更新/下架时静默失效。

用法：
    python3 fetch-sample-apk.py <输出路径>
    → 成功: exit 0，APK 在输出路径
    → 无样本可用: exit 3（调用方据此跳过，不当失败）
"""

import base64
import os
import subprocess
import sys

# 消费方仓库（可被环境变量覆盖，方便 fork）
PIPELINE_REPO = os.environ.get(
    "D2C_PIPELINE_REPO", "zzgs219G/artifact-pipeline"
)
# 样本在消费方仓库里的路径（git 跟踪，见该仓库 git ls-files）
PIPELINE_APK_PATH = "scripts/样本.apk"


def from_path(out):
    """路线 0：D2C_SAMPLE_APK_PATH —— runner 上已有的文件。

    大 APK 走这条：环境变量装不下 6MB 级 base64（实测 E2BIG）。
    典型用法：前一个 step 用 actions/download-artifact 或 curl 落盘，
    再把它指给这个变量。
    """
    src = os.environ.get("D2C_SAMPLE_APK_PATH", "").strip()
    if not src:
        return False
    if not os.path.exists(src):
        print("⚠️  D2C_SAMPLE_APK_PATH 指向的文件不存在: %s" % src)
        return False
    with open(src, "rb") as fsrc, open(out, "wb") as fdst:
        fdst.write(fsrc.read())
    print("✅ 样本来自 D2C_SAMPLE_APK_PATH（%d B）" % os.path.getsize(out))
    return True


def from_secret_b64(out):
    """路线 1：D2C_SAMPLE_APK_B64 secret。

    ⚠️ 环境变量上限约 2MB（内核单变量限制），6.3MB 的 base64 会 E2BIG。
    超限时明确提示改用 D2C_SAMPLE_APK_PATH，而不是静默失败。
    """
    b64 = os.environ.get("D2C_SAMPLE_APK_B64", "").strip()
    if not b64:
        return False
    try:
        data = base64.b64decode(b64)
    except Exception as e:
        print("⚠️  D2C_SAMPLE_APK_B64 base64 解码失败: %s" % e)
        return False
    if len(data) < 1024:
        print("⚠️  D2C_SAMPLE_APK_B64 解出的内容太小（%d B），可能没设对" % len(data))
        return False
    with open(out, "wb") as fp:
        fp.write(data)
    print("✅ 样本来自 secret D2C_SAMPLE_APK_B64（%d B）" % len(data))
    return True


def from_pipeline_repo(out):
    """路线 2：从 artifact-pipeline 仓库取（样本在那边是 git 跟踪的）。"""
    token = os.environ.get("D2C_PIPELINE_TOKEN", "").strip()
    if not token:
        return False

    url = "https://x-access-token:%s@github.com/%s.git" % (token, PIPELINE_REPO)
    work = os.path.join(os.path.dirname(out) or "/tmp", "d2c-pipeline-sparse")

    try:
        subprocess.run(["rm", "-rf", work], check=False)
        # sparse checkout：只要那一个文件，不拉整个仓库历史
        cmds = [
            ["git", "clone", "--filter=blob:none", "--no-checkout",
             "--depth", "1", url, work],
            ["git", "-C", work, "sparse-checkout", "init", "--no-cone"],
            ["git", "-C", work, "sparse-checkout", "set", PIPELINE_APK_PATH],
            ["git", "-C", work, "checkout"],
        ]
        for cmd in cmds:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                # 不打印 token：git 可能把 URL 带进 stderr
                msg = (r.stderr or "").replace(token, "***")
                print("⚠️  取消费方样本失败（%s）: %s" % (cmd[1], msg.strip()[:200]))
                return False

        src = os.path.join(work, PIPELINE_APK_PATH)
        if not os.path.exists(src):
            print("⚠️  消费方仓库里没找到 %s" % PIPELINE_APK_PATH)
            return False
        with open(src, "rb") as fsrc, open(out, "wb") as fdst:
            fdst.write(fsrc.read())
        size = os.path.getsize(out)
        print("✅ 样本来自 %s（%d B）" % (PIPELINE_REPO, size))
        return True
    except Exception as e:
        print("⚠️  取消费方样本异常: %s" % type(e).__name__)
        return False
    finally:
        subprocess.run(["rm", "-rf", work], check=False)


def verify(out):
    """粗校验：是不是一个能读的 APK（PK 头 + 含 classes.dex）。"""
    import zipfile

    if not os.path.exists(out):
        return False
    with open(out, "rb") as fp:
        if fp.read(2) != b"PK":
            print("❌ 取到的文件不是 ZIP/APK")
            return False
    try:
        z = zipfile.ZipFile(out)
        dexes = [n for n in z.namelist()
                 if n.startswith("classes") and n.endswith(".dex")]
    except Exception as e:
        print("❌ APK 打不开: %s" % e)
        return False
    if not dexes:
        print("❌ APK 里没有 classes*.dex")
        return False
    print("   dex 文件: %s" % ", ".join(sorted(dexes)[:5]))
    return True


def main():
    if len(sys.argv) != 2:
        print("用法: fetch-sample-apk.py <输出路径>", file=sys.stderr)
        return 2
    out = sys.argv[1]

    if from_path(out) or from_secret_b64(out) or from_pipeline_repo(out):
        if verify(out):
            return 0
        # 取到了但内容不对 —— 这是真失败，不该静默跳过
        print("❌ 样本内容校验失败", file=sys.stderr)
        return 1

    print("⚠️  没有可用样本（既无 D2C_SAMPLE_APK_B64，也无 D2C_PIPELINE_TOKEN）")
    print("   跳过完整构建。skeleton job 仍会用 fixture dex 验证代码生成。")
    print("   配置方式（任选其一）：")
    print("     · 环境变量 D2C_SAMPLE_APK_PATH = runner 上 APK 的路径（大包推荐）")
    print("     · 仓库 secret D2C_SAMPLE_APK_B64 = base64 -w0 样本.apk（< 2MB）")
    print("     · 仓库 secret D2C_PIPELINE_TOKEN = 有 %s 读权限的 token"
          % PIPELINE_REPO)
    return 3


if __name__ == "__main__":
    sys.exit(main())
