#!/usr/bin/env bash
# 真机「装好即用」置备脚本：假设 fnmmeb.fpk 已通过网页手动安装。
# 作用：上传并解出离线依赖 pysite -> 启动服务 -> 查看状态。
set -u
CLI="/c/Users/lhydy/AppData/Local/Cache/fnos-cli/0.6.2/windows-x64/fnos-cli.exe"
PYSITE="D:/飞牛应用/咩咩书编/.build/nas-runtime/pysite.tar.gz"
run() { "$CLI" --profile home --allow-insecure-http "$@"; }

echo "== 1) 检查是否已安装 =="
if ! run app status fnmmeb >/dev/null 2>&1; then
  echo "!! fnmmeb 尚未安装。请先在网页『应用中心 → 手动安装』上传 fnmmeb.fpk 并确认未签名风险。"
  exit 1
fi

echo "== 2) 确认应用数据目录 =="
run file ls /vol1/@appdata/fnmmeb 2>&1 | grep '"name"' | head

echo "== 3) 上传并解出 pysite 依赖 =="
run file upload /vol1/appcenter-downloads "$PYSITE" --overwrite replace --yes
run file extract /vol1/appcenter-downloads/pysite.tar.gz /vol1/@appdata/fnmmeb --overwrite replace --yes
run file extract /vol1/@appdata/fnmmeb/pysite.tar /vol1/@appdata/fnmmeb --overwrite replace --yes

echo "== 4) 尝试对齐属主为包用户（若可取得 uid） =="
UID_JSON=$(run file prop /vol1/@appdata/fnmmeb 2>/dev/null || true)
echo "$UID_JSON" | head -5

echo "== 5) 启动并查看状态 =="
run app start fnmmeb --yes
run app status fnmmeb
echo "完成。若 running，请到文件管理器双击 epub 验证悬浮窗打开。"
