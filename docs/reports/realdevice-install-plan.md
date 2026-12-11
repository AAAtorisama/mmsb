# 咩咩书编 · 真机安装计划（联调形态）

> 日期：2026-12-10　｜　设备：fnOS 1.2.1102 / x86_64 / 192.168.3.4（profile `home`，已登录）
> 形态：**联调（未签名、不内置运行时）**——复用 NAS `python312` + 离线 `pysite`，与「咩咩漫画」同款路径。

## 1. 已就绪的产物（本地）
| 产物 | 路径 | 大小 | 校验 |
|---|---|---|---|
| FPK | `.build/nas-runtime/out/fnmmeb.fpk` | 389 KB | 结构/校验和/可执行权限 **OK**（`fpk_permissions.py --fix` 后复查通过） |
| 运行时依赖 | `.build/nas-runtime/pysite.tar.gz` | 8.4 MB | fastapi/uvicorn/pydantic/defusedxml/lxml（manylinux2014 cp312）全部就位 |

FPK 内容：`manifest + config/{privilege,resource} + cmd/*（0755）+ app.tgz{ui,www,server,runtime/bin/python3 shim}`。
运行时 shim：`PYTHONPATH=$TRIM_PKGVAR/pysite exec /vol1/@appcenter/python312/bin/python3`。

## 2. 待执行的真机步骤（**需用户授权**，均为对 NAS 的写操作）
```bash
CLI  # fnos-cli（0.6.2 已缓存）
# 1) 安装校验（不落地）
$CLI --profile home --allow-insecure-http app install-fpk "<abs>/fnmmeb.fpk" --dry-run --yes
# 2) 正式安装（先创建 @appdata/fnmmeb 等目录；此时 start 可能因缺依赖失败，属预期）
$CLI --profile home --allow-insecure-http app install-fpk "<abs>/fnmmeb.fpk" --yes
# 3) 上传并解压 pysite 到应用数据目录
$CLI ... file upload /vol1/appcenter-downloads "<abs>/pysite.tar.gz" --overwrite replace --yes
$CLI ... file extract /vol1/appcenter-downloads/pysite.tar.gz /vol1/@appdata/fnmmeb --overwrite replace --yes   # -> pysite.tar
$CLI ... file extract /vol1/@appdata/fnmmeb/pysite.tar /vol1/@appdata/fnmmeb --overwrite replace --yes           # -> pysite/
$CLI ... file chown /vol1/@appdata/fnmmeb/pysite --uid <fnmmeb包用户uid> --sub --yes                            # 属主对齐包用户
# 4) 启动与验证
$CLI ... app start fnmmeb --yes
$CLI ... app status fnmmeb
$CLI ... app list            # 确认 running / 入口
```
> 具体 `uid` 与路径在执行前用只读命令查询（`file list/stat`）确认，不硬编码。

## 3. 真机验收点
1. 安装成功、`status=running`；
2. 文件管理器双击 `.epub` → 悬浮窗（可全屏）打开 → 自动授权该文件；
3. 编辑一章 → 实时预览 → 另存副本/覆盖（.bak）→ 产物可被书阁/第三方阅读器打开；
4. 元数据/封面/目录/查找替换/拆分/合并/上移/下移；
5. 网关前缀 `/app/fnmmeb` 同源可达，UI 正常加载。

## 4. 联调形态的已知限制（与咩咩漫画一致）
- 未签名、不内置运行时：依赖 NAS 的 `python312` 与 `pysite`；正式发布仍需签名包 + 私有 x86_64 运行时。
- 若真机 `pip` 不可用，pysite 必须离线预置（本计划已备好）。
- 升级：`install-fpk` 覆盖可能返回 10236，走 stop→uninstall→install→start（保留数据）。

## 5. 当前状态
本地可构建、可校验；**真机安装尚未执行**，等待用户授权后进行。
