#!/usr/bin/env bash
# 云端出包并自动下载到 /sdcard/Download。
#
# 为什么要在云端：本地 Termux 编一次几分钟且吃满 CPU。云端 runner 有
# 预装 NDK + 4 核，跑完把 APK 当 artifact 带回来。
#
# 用法：
#   .github/scripts/build-and-download.sh              # 默认参数
#   .github/scripts/build-and-download.sh --static     # 静态注册模式
#   .github/scripts/build-and-download.sh --no-string-table
#
# 依赖：gh（已 gh auth login，且 token 有 workflow scope）
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_DIR"

WORKFLOW=build.yml
OUT_DIR="${D2C_OUT_DIR:-/sdcard/Download}"
DYN=true
STRTABLE=true

while [[ $# -gt 0 ]]; do
  case "$1" in
    --static)          DYN=false; shift ;;
    --dynamic)         DYN=true; shift ;;
    --no-string-table) STRTABLE=false; shift ;;
    --with-string-table) STRTABLE=true; shift ;;
    -o|--out)          OUT_DIR="$2"; shift 2 ;;
    -h|--help)         sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "❌ 未知参数: $1" >&2; exit 2 ;;
  esac
done

command -v gh >/dev/null || { echo "❌ 需要 gh（GitHub CLI）" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "❌ gh 未登录：gh auth login" >&2; exit 1; }

# 工作区必须干净 —— 否则云端跑的是最后一次 push 的代码，不是你眼前的
if [[ -n "$(git status --porcelain)" ]]; then
  echo "⚠️  工作区有未提交改动，云端只会构建已 push 的代码："
  git status --short | head -10
  echo
  read -r -p "继续？(y/N) " ans
  [[ "$ans" == "y" || "$ans" == "Y" ]] || exit 1
fi

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
SHA="$(git rev-parse --short HEAD)"
echo "=== 触发 $WORKFLOW（$BRANCH @ $SHA）==="
echo "    动态注册: $DYN"
echo "    字符串表: $STRTABLE"

# 记下触发时刻，用来在列表里认领本次 run
SINCE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

gh workflow run "$WORKFLOW" \
  --ref "$BRANCH" \
  -f full_build=true \
  -f dynamic_register="$DYN" \
  -f string_table="$STRTABLE"

echo "已触发，等待 run 出现…"
RUN_ID=""
for _ in $(seq 1 30); do
  sleep 4
  RUN_ID="$(gh run list --workflow "$WORKFLOW" --branch "$BRANCH" \
              --limit 5 --json databaseId,createdAt,event \
              --jq "[.[] | select(.event==\"workflow_dispatch\")] | .[0].databaseId" \
              2>/dev/null || true)"
  [[ -n "$RUN_ID" && "$RUN_ID" != "null" ]] && break
done

if [[ -z "$RUN_ID" || "$RUN_ID" == "null" ]]; then
  echo "❌ 没找到本次 run。手动看：gh run list --workflow $WORKFLOW" >&2
  exit 1
fi

echo "=== run $RUN_ID ==="
echo "    $(gh run view "$RUN_ID" --json url --jq .url 2>/dev/null || echo '')"

# 等完成（gh run watch 会阻塞到结束；失败时它返回非零）
set +e
gh run watch "$RUN_ID" --exit-status --interval 15
RC=$?
set -e

if [[ $RC -ne 0 ]]; then
  echo
  echo "❌ 构建失败（rc=$RC）。最后 80 行日志："
  gh run view "$RUN_ID" --log-failed 2>/dev/null | tail -80 || \
    gh run view "$RUN_ID" --log 2>/dev/null | tail -80
  exit 1
fi

echo
echo "=== 下载 artifact ==="
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
gh run download "$RUN_ID" --dir "$TMP"

APK="$(find "$TMP" -name '*.apk' -type f | head -1)"
if [[ -z "$APK" ]]; then
  echo "❌ artifact 里没有 .apk（skeleton job 只产 so，full job 才是 APK）" >&2
  echo "   内容：" >&2
  find "$TMP" -type f | head -20 >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
# 文件名带注册模式与 commit，避免多次构建互相覆盖
SUFFIX=$([[ "$DYN" == "true" ]] && echo "dyn" || echo "static")
[[ "$STRTABLE" == "true" ]] && SUFFIX="$SUFFIX-strtable"
DEST="$OUT_DIR/dex2c-${SHA}-${SUFFIX}.apk"
cp "$APK" "$DEST"

SIZE=$(stat -c%s "$DEST" 2>/dev/null || stat -f%z "$DEST")
echo "✅ $DEST（$SIZE B）"

# 顺手校验：签名 + so 在不在（远程已经验过，这里防传输损坏）
if [[ "$(head -c2 "$DEST")" != "PK" ]]; then
  echo "❌ 下载的 APK 头部不是 PK —— 传输损坏" >&2
  exit 1
fi
echo "   sha256: $(sha256sum "$DEST" | cut -d' ' -f1)"
