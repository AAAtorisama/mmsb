"""咩咩书编 FPK 打包前静态校验（无第三方依赖）。

检查：manifest、config/privilege、config/resource、app/ui/config 入口、cmd 生命周期、
wizard JSON、图标尺寸、前端产物、后端入口。任一失败返回非零。

运行：python 咩咩书编/scripts/validate_fpk.py
"""

from __future__ import annotations

import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def read_manifest(path: str) -> dict:
    data = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data


def png_size(path: str) -> tuple[int, int] | None:
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
            return None
        w, h = struct.unpack(">II", head[16:24])
        return w, h
    except OSError:
        return None


def main() -> int:
    # manifest
    mpath = os.path.join(ROOT, "manifest")
    if os.path.isfile(mpath):
        m = read_manifest(mpath)
        for key in ("appname", "version", "display_name", "source", "platform"):
            check(f"manifest.{key}", bool(m.get(key)), m.get(key, ""))
        check("manifest.appname==fnmmeb", m.get("appname") == "fnmmeb", m.get("appname", ""))
        check("manifest.source==thirdparty", m.get("source") == "thirdparty", m.get("source", ""))
    else:
        check("manifest 存在", False, mpath)

    # privilege
    try:
        priv = json.load(open(os.path.join(ROOT, "config/privilege"), encoding="utf-8"))
        check("privilege.run-as==package", priv.get("defaults", {}).get("run-as") == "package", "")
        check("privilege.username==fnmmeb_user", priv.get("username") == "fnmmeb_user", priv.get("username", ""))
    except Exception as e:  # noqa: BLE001
        check("config/privilege 可解析", False, str(e))

    # resource
    try:
        res = json.load(open(os.path.join(ROOT, "config/resource"), encoding="utf-8"))
        scopes = res.get("api-scope", [])
        check("resource 含 trim.file.userAccess", "trim.file.userAccess" in scopes, str(scopes))
        check("resource 含 trim.file.userAcl", "trim.file.userAcl" in scopes, str(scopes))
    except Exception as e:  # noqa: BLE001
        check("config/resource 可解析", False, str(e))

    # 入口
    try:
        ui = json.load(open(os.path.join(ROOT, "app/ui/config"), encoding="utf-8"))
        urls = ui.get(".url", {})
        editor = urls.get("fnmmeb.editor", {})
        main_e = urls.get("fnmmeb.main", {})
        check("入口 fnmmeb.editor 存在", bool(editor), "")
        check("editor.fileTypes 含 epub", "epub" in editor.get("fileTypes", []), str(editor.get("fileTypes")))
        check("editor.type==iframe", editor.get("type") == "iframe", editor.get("type", ""))
        check("editor.gatewayPrefix==/app/fnmmeb", editor.get("gatewayPrefix") == "/app/fnmmeb", editor.get("gatewayPrefix", ""))
        check("editor.noDisplay==true", editor.get("noDisplay") is True, str(editor.get("noDisplay")))
        check("入口 fnmmeb.main.type==iframe", main_e.get("type") == "iframe", main_e.get("type", ""))
    except Exception as e:  # noqa: BLE001
        check("app/ui/config 可解析", False, str(e))

    # cmd 生命周期
    main_cmd = os.path.join(ROOT, "cmd/main")
    if os.path.isfile(main_cmd):
        body = open(main_cmd, encoding="utf-8", errors="replace").read()
        check("cmd/main 含 app.main:app", "app.main:app" in body, "")
        for v in ("start)", "stop)", "status)"):
            check(f"cmd/main 支持 {v}", v in body, "")
    else:
        check("cmd/main 存在", False, main_cmd)
    for hook in ("install_init", "install_callback", "upgrade_init", "upgrade_callback",
                 "uninstall_init", "uninstall_callback", "config_init", "config_callback"):
        check(f"cmd/{hook} 存在", os.path.isfile(os.path.join(ROOT, "cmd", hook)), "")

    # wizard
    for w in ("install", "upgrade", "uninstall", "config"):
        p = os.path.join(ROOT, "wizard", w)
        try:
            json.load(open(p, encoding="utf-8"))
            check(f"wizard/{w} 合法 JSON", True, "")
        except Exception as e:  # noqa: BLE001
            check(f"wizard/{w} 合法 JSON", False, str(e))

    # 图标尺寸
    for path, size in (("ICON.PNG", 64), ("ICON_256.PNG", 256),
                       ("app/ui/images/icon_64.png", 64), ("app/ui/images/icon_256.png", 256)):
        full = os.path.join(ROOT, path)
        dims = png_size(full) if os.path.isfile(full) else None
        check(f"图标 {path} == {size}x{size}", dims == (size, size), str(dims))

    # 产物与后端入口
    check("app/www/index.html 存在", os.path.isfile(os.path.join(ROOT, "app/www/index.html")), "")
    check("server/app/main.py 存在", os.path.isfile(os.path.join(ROOT, "server/app/main.py")), "")

    ok_count = sum(1 for _, ok, _ in results if ok)
    print("=== FPK 打包前校验 ===")
    for name, ok, detail in results:
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {name}" + (f"  ({detail})" if detail and not ok else ""))
    print(f"\n{ok_count}/{len(results)} 通过")
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
