#!/usr/bin/env bash
# 生成「签名」FPK：用 fnpack 1.3.4 + 开发者证书/私钥签名。
# 仍为联调形态（运行时依赖 NAS python312 + 离线 pysite），但包已签名。
set -euo pipefail
ROOT="D:/飞牛应用/咩咩书编"
cd "$ROOT"
FNPACK="D:/飞牛应用/咩咩书阁/.build/tools/fnpack-1.3.4-windows-amd64.exe"
KEY="${SIGN_KEY:-D:/飞牛应用/咩咩书阁/.secrets/developer.key}"
CERT="${SIGN_CERT:-D:/飞牛应用/咩咩书阁/.secrets/developer.crt}"
PYTHON="D:/python/python.exe"
STAGE="$ROOT/.build/nas-runtime/stage"
OUT="$ROOT/.build/nas-runtime/out"

rm -rf "$STAGE"; mkdir -p "$STAGE" "$OUT"
cp -f manifest ICON.PNG ICON_256.PNG "$STAGE/"
cp -rf config cmd app "$STAGE/"

rm -rf "$STAGE/app/server"
cp -rf server "$STAGE/app/server"
rm -rf "$STAGE/app/server/.venv" "$STAGE/app/server/.pytest_cache" "$STAGE/app/server/tests" \
       "$STAGE/app/server/logs" "$STAGE/app/server/.data"
find "$STAGE/app/server" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

rm -rf "$STAGE/app/www"; cp -rf web/dist "$STAGE/app/www"

cp -f deploy/prod-reqs.txt "$STAGE/app/requirements-prod.txt"
cp -f deploy/install_init.interim "$STAGE/cmd/install_init"
chmod +x "$STAGE"/cmd/* 2>/dev/null || true

mkdir -p "$STAGE/app/runtime/bin"
cat > "$STAGE/app/runtime/bin/python3" <<'SH'
#!/bin/sh
PYTHONPATH="${TRIM_PKGVAR:-/vol1/@appdata/fnmmeb}/pysite"
export PYTHONPATH
exec /vol1/@appcenter/python312/bin/python3 "$@"
SH
chmod +x "$STAGE/app/runtime/bin/python3"

rm -f "$OUT"/*.fpk
( cd "$OUT" && "$FNPACK" build --directory "$STAGE" --key "$KEY" --cert "$CERT" )
PKG=$(ls -1 "$OUT"/*.fpk | head -1)
echo "SIGNED FPK: $PKG"; ls -la "$PKG"
"$PYTHON" deploy/fpk_permissions.py "$PKG" --structure-check --report "$ROOT/.build/nas-runtime/fpk-signed-check.json" || true
"$PYTHON" - <<PY
import json
d=json.load(open(r"$ROOT/.build/nas-runtime/fpk-signed-check.json",encoding="utf-8"))
print("signed-check:", {k:(len(v) if isinstance(v,list) else v) for k,v in d.items()})
PY
