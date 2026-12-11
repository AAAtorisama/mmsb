# FPK 构建说明

## 当前构建模型

- `manifest`、`config/`、`cmd/`、`wizard/`、`app/ui/` 和 `app/www/` 是 FPK 源文件。
- `deploy/build-fpk.ps1` 将 `server/` 复制到包内 `app/server/`，将 `runtime/x86_64/` 复制到包内 `app/runtime/`。
- 如后续阶段存在 `web/dist/`，构建脚本用它替换空白占位页 `app/www/`。
- Uvicorn 仅监听 `${TRIM_APPDEST}/app.sock`，不配置独立 LAN 端口。

## 本地骨架预检

```powershell
./deploy/build-fpk.ps1 -AllowMissingRuntime -NoSign
```

该命令只验证目录、清单和打包流程。缺少运行时且未签名的产物不是可交付正式 FPK，不能用于宣称 PKG-02 或 PKG-09 已通过。Windows 下生成的未签名调试包会由 `deploy/fpk_permissions.py` 检查外层 TAR 与内嵌 `app.tgz`：目录统一 0755、普通文件 0644、`cmd/*` 与 `runtime/bin/*` 0755，并同步更新 `app.tgz` 的 manifest checksum。正式签名包只校验、不改写，必须在 Linux 保留正确权限。

## 正式构建前提

1. `runtime/x86_64/bin/python3` 及完整 CPython 3.12.16、SQLite 3.54.1 和原生扩展已构建并验证为 Linux x86_64。
2. `manifest.os_min_version` 已根据真实设备安装测试填写；当前故意未填写，避免虚报兼容版本。
3. 使用支持 `--key/--cert` 的飞牛官方 fnpack，并显式提供开发者私钥与证书路径；脚本不读取或记录私钥内容。Linux 构建主机固定 `umask 022`，使正式包通过权限只读校验。
4. 构建末尾自动生成 `.fpk.sha256`；签名有效性与真实设备安装仍必须另行验证，脚本不把“调用签名参数”冒充设备验收。

```powershell
./deploy/build-fpk.ps1 -Fnpack /path/to/fnpack-1.3.3 -Key /secure/path/developer.key -Cert /secure/path/developer.crt
```

本次使用任务书基线 fnpack 1.2.3 完成 Windows 骨架构建。2026-11-26 官方页面同时提供 1.3.3，但其在当前 Windows 环境的临时输出文件 `sync` 阶段报 `Access is denied` 且未生成 `.fpk`，因此未采用；版本与 SHA-256 均记录在 `versions.txt`。1.2.3 不支持 `--nosign` 参数，本次产物仍只作为本地调试骨架，不冒充正式签名包。
