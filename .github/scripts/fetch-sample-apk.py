#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取 CI 用的样本 APK —— 从消费方公开仓库 HTTP 直接下载。

## 样本是什么

`artifact-pipeline/scripts/样本.apk`（git 跟踪，4.7 MB）
= `com.xixin.box`（简盒）v2.1.2，用户提供的私有包，无公开下载页。
它所在的仓库 `zzgs219G/artifact-pipeline` 是**公开的**，所以匿名可下。

## 为什么用 api.github.com 而不是 raw.githubusercontent.com

实测（2026-12，同一台机器）：

    raw.githubusercontent.com   不可达（Connection refused）
    api.github.com             可达
    github.com                 可达
    codeload.github.com        可达

`raw.githubusercontent.com` 在某些网络环境（含本地 Termux）被挡。
`api.github.com` 的 contents 接口带 `Accept: application/vnd.github.raw`
能直接拿到文件正文，且更可达。

## 截断是真实存在的，必须重试 + size 校验

实测同一 URL 连下 3 次：2 次完整（4,725,310 B），1 次只到 427,175 B
（HTTP 200 但连接被中途 reset）。**截断的 APK 不会立刻报错** ——
它会在 ndk-build 之后、甚至在真机上才暴露。所以：
  · 每次下载后校验大小（EXPECTED_SIZE，容差 5%）
  · 不达标就重试，最多 3 次
  · 三次都不到就明确失败，不把半个文件交出去

## 三条路线（按顺序尝试）

  1. `D2C_SAMPLE_APK_PATH`    runner 上已有文件（最高优先级，零网络）
  2. HTTP 下载公开仓库的样本   **默认路线，零配置**
  3. `D2C_SAMPLE_APK_B64`     secret（仓库转私有 / 离线时兜底）
     ⚠️ 环境变量上限 ~2MB，4.7MB 的包 base64 后 6.3MB 会 E2BIG

## 退出码

  0  取到        → 继续完整构建
  3  没有样本    → 跳过，**不算失败**（skeleton job 仍保护代码生成）
  1  真失败      → 必须红（配了但取坏了，不能被当跳过）

用法：python3 fetch-sample-apk.py <输出路径>
"""

import base64
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

PIPELINE_REPO = os.environ.get(
    "D2C_PIPELINE_REPO", "zzgs219G/artifact-pipeline"
)
PIPELINE_REF = os.environ.get("D2C_PIPELINE_REF", "main")
PIPELINE_APK_PATH = "scripts/样本.apk"

# 样本期望大小（字节），实测值。用于校验下载完整性 —— 截断的 APK 会在
# ndk-build 之后才暴露，那时排查成本很高。
# 实测同一 URL 三次下载中出现过一次只下到 427KB（HTTP 200 但连接 reset）。
EXPECTED_SIZE = 4_725_310
SIZE_TOLERANCE = 0.05          # 允许 5% 偏差（样本更新时不必改代码）


def from_path(out):
    """路线 1：runner 上已有的文件。"""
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


def raw_url():
    """构造样本的下载地址。

    用 api.github.com 的 contents 接口（带 raw 媒体类型直接返回正文）。
    比 raw.githubusercontent.com 更可达（实测前者在某些网络被 Connection
    refused，后者通）。

    允许 D2C_SAMPLE_URL 整体覆盖（镜像站 / 自建代理 / 仓库搬家）。

    路径含中文（样本.apk），必须 percent-encode —— 不编码在某些
    HTTP 栈上会被拒或返回 404。
    """
    override = os.environ.get("D2C_SAMPLE_URL", "").strip()
    if override:
        return override
    quoted = urllib.parse.quote(PIPELINE_APK_PATH)
    return ("https://api.github.com/repos/%s/contents/%s?ref=%s"
            % (PIPELINE_REPO, quoted, PIPELINE_REF))


def from_http(out, attempts=3):
    """路线 2：HTTP 直下（默认路线，零配置）。"""
    url = raw_url()
    token = os.environ.get("D2C_PIPELINE_TOKEN", "").strip()

    headers = {
        "User-Agent": "dex2c-ci/1.0",
        # 让 contents 接口直接返回文件正文，而不是 JSON 里包 base64
        # （base64 会多 33% 流量，4.7MB → 6.3MB）
        "Accept": "application/vnd.github.raw",
    }
    if token:
        # 只在撞限流 / 仓库转私有时需要；公开仓库匿名即可
        headers["Authorization"] = "Bearer " + token

    lo = int(EXPECTED_SIZE * (1 - SIZE_TOLERANCE))
    hi = int(EXPECTED_SIZE * (1 + SIZE_TOLERANCE))

    last_err = None
    for i in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            if not (lo <= len(data) <= hi):
                # 实测同一 URL 三次里有一次只下到 427KB 却返回 HTTP 200
                print("⚠️  第 %d 次下载大小异常：%d B（期望 %d±%d%%）"
                      % (i, len(data), EXPECTED_SIZE, SIZE_TOLERANCE * 100))
                last_err = "size %d" % len(data)
                continue
            with open(out, "wb") as fp:
                fp.write(data)
            print("✅ 样本来自 %s（%d B）" % (url, len(data)))
            return True
        except urllib.error.HTTPError as e:
            last_err = "HTTP %s" % e.code
            print("⚠️  第 %d 次下载失败：HTTP %s" % (i, e.code))
            if e.code == 404:
                # 路径/分支不对，重试没意义
                break
        except Exception as e:
            last_err = "%s: %s" % (type(e).__name__, e)
            print("⚠️  第 %d 次下载失败：%s" % (i, last_err))

    print("⚠️  HTTP 下载最终失败（%s）" % last_err)
    print("   URL: %s" % url)
    print("   排查建议：")
    print("     · CI runner 上 raw.githubusercontent.com 通常可达；")
    print("       本地 Termux/受限网络可能被墙（Connection refused）")
    print("     · 用 curl -sSI 上面这个 URL 确认是否 200")
    print("     · 仓库转私有后需设 D2C_PIPELINE_TOKEN")
    return False


def from_secret_b64(out):
    """路线 3：D2C_SAMPLE_APK_B64 secret（兜底）。"""
    b64 = os.environ.get("D2C_SAMPLE_APK_B64", "").strip()
    if not b64:
        return False
    try:
        data = base64.b64decode(b64)
    except Exception as e:
        print("⚠️  D2C_SAMPLE_APK_B64 解码失败: %s" % e)
        return False
    if len(data) < 1024:
        print("⚠️  D2C_SAMPLE_APK_B64 解出内容太小（%d B），可能没设对"
              % len(data))
        return False
    with open(out, "wb") as fp:
        fp.write(data)
    print("✅ 样本来自 secret D2C_SAMPLE_APK_B64（%d B）" % len(data))
    return True


def verify(out):
    """校验是不是能读的 APK：PK 头 + 至少一个 classes*.dex。"""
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
    print("   dex: %s" % ", ".join("%s(%d B)" % (n, z.getinfo(n).file_size)
                                   for n in sorted(dexes)[:5]))
    return True


def main():
    if len(sys.argv) != 2:
        print("用法: fetch-sample-apk.py <输出路径>", file=sys.stderr)
        return 2
    out = sys.argv[1]

    if from_path(out) or from_http(out) or from_secret_b64(out):
        if verify(out):
            return 0
        print("❌ 样本内容校验失败", file=sys.stderr)
        return 1

    print("⚠️  没能取到样本 APK，跳过完整构建")
    print("   （skeleton job 仍用 fixture dex 保护代码生成，不受影响）")
    print("   可显式指定：D2C_SAMPLE_APK_PATH / D2C_SAMPLE_APK_B64 /"
          " D2C_PIPELINE_TOKEN（限流时）")
    return 3


if __name__ == "__main__":
    sys.exit(main())
