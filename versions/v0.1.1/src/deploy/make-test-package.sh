#!/usr/bin/env bash
# 生成「联调形态」测试 FPK：依赖离线预置到 $TRIM_PKGVAR/pysite，包内不含原生 .so，
# 运行时 shim 走 NAS python312。正式发布须签名包 + 私有 x86_64 运行时。
set -euo pipefail
ROOT="D:/飞牛应用/咩咩书编"
cd "$ROOT"
FNPACK="D:/_fnmanga_tools/fnpack.exe"
PYTHON="D:/python/python.exe"
STAGE="$ROOT/.build/nas-runtime/stage"
OUT="$ROOT/.build/nas-runtime/out"

rm -rf "$STAGE"; mkdir -p "$STAGE" "$OUT"
cp -f manifest ICON.PNG ICON_256.PNG "$STAGE/"
cp -rf config cmd app "$STAGE/"

# 保留 wizard（tips-only，CLI 安装无需交互参数）
# rm -rf "$STAGE/wizard"

# 后端 server -> app/server，清理构建无关目录
rm -rf "$STAGE/app/server"
cp -rf server "$STAGE/app/server"
rm -rf "$STAGE/app/server/.venv" "$STAGE/app/server/.pytest_cache" "$STAGE/app/server/tests" \
       "$STAGE/app/server/logs" "$STAGE/app/server/.data"
find "$STAGE/app/server" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

# 前端产物
rm -rf "$STAGE/app/www"; cp -rf web/dist "$STAGE/app/www"

# 依赖清单 + 联调 install_init
cp -f deploy/prod-reqs.txt "$STAGE/app/requirements-prod.txt"
cp -f deploy/install_init.interim "$STAGE/cmd/install_init"
chmod +x "$STAGE"/cmd/* 2>/dev/null || true

# 运行时 shim：NAS python312 + PYTHONPATH=$TRIM_PKGVAR/pysite
mkdir -p "$STAGE/app/runtime/bin"
cat > "$STAGE/app/runtime/bin/python3" <<'SH'
#!/bin/sh
PYTHONPATH="${TRIM_PKGVAR:-/vol1/@appdata/fnmmeb}/pysite"
export PYTHONPATH
exec /vol1/@appcenter/python312/bin/python3 "$@"
SH
chmod +x "$STAGE/app/runtime/bin/python3"

rm -f "$OUT"/*.fpk
( cd "$OUT" && "$FNPACK" build --directory "$STAGE" )
PKG=$(ls -1 "$OUT"/*.fpk | head -1)
echo "FPK: $PKG"
ls -la "$PKG"
"$PYTHON" deploy/fpk_permissions.py "$PKG" --structure-check --report "$ROOT/.build/nas-runtime/fpk-content-check.json" || true
echo "-- structure report --"; sed -n '1,60p' "$ROOT/.build/nas-runtime/fpk-content-check.json" 2>/dev/null
