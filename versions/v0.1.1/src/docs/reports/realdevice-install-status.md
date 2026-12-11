# 咩咩书编 · 真机安装状态（Round 4）

> 日期：2026-12-10　｜　设备：fnOS 1.2.1102 / x86_64 / 192.168.3.4（profile `home`，已登录，用户已授权安装）

## 1. 已完成
- **本地构建出 .fpk**：`.build/nas-runtime/out/fnmmeb.fpk`（≈389KB）。
  - `fpk_permissions.py` 结构/校验和/可执行权限检查通过（`checksum = md5(app.tgz)` 校验一致）。
  - `scripts/validate_fpk.py` **39/39** 通过。
- **运行时依赖包**：`.build/nas-runtime/pysite.tar.gz`（8.4MB，fastapi/uvicorn/pydantic/defusedxml/lxml manylinux2014-cp312）。
- **设备侧 dry-run 安装校验通过**：`app install-fpk --dry-run` 返回
  `isSystemVersionMatch: true`、`packageVerification.status: unsigned`、`reason: signature_missing`（未签名需确认，非 10111 拒绝）。
- **对照**：设备上已有多个第三方应用（FnManga / FnNovel / FnShuwu / Talebook / ermao-books / feilv-reader / lite.reader / fnmmmh / fnmmsg），说明该机支持第三方安装。
- **与「可安装的 fnmmmh.fpk」对比**：外层/`app.tgz` 结构、权限位（cmd 均 0666，设备安装会自行 chmod）、`manifest.checksum=md5(app.tgz)` 均一致。

## 2. 阻塞点：实际安装返回 10900
`app install-fpk <fpk> --yes` 反复返回：
```
Error: app-center request POST /app-center/v1/install/status failed:
({"code":10900,"data":{"outputText":"","progress":0,"status":3,"taskId":""},"msg":""})
```
`app status fnmmeb` → `installed app not found`（安装事务已回滚，未生成 `@appdata/fnmmeb`）。

### 已排除的因素（均尝试后仍 10900）
| 假设 | 处理 | 结果 |
|---|---|---|
| 签名被拒(10111) | — | 实为 10900，且 unsigned 的 dry-run 通过，非签名拒绝码 |
| `--fix` 破坏完整性 | 改为不 `--fix` 重建 | dry-run 通过；仍 10900 |
| 校验和错误 | 核对 md5(app.tgz)==manifest.checksum | 一致 |
| cmd 权限 666 | 与可安装 fnmmmh 对比 | 同为 666，非因 |
| api-scope 非法 | 精简为 userAccess/userAcl | 仍 10900 |
| 入口 fileTypes/noDisplay | 精简为单 main 入口 | 仍 10900 |
| os_min_version 过高 | 降到 1.2.0 | dry-run 版本匹配；仍 10900 |
| 安装期 pip/缺依赖 | 改 no-op install_init；预置 pysite 到 @appdata | 仍 10900 |
| `--no-start` / `--accept-license` / `--custom-parameters []` / 显式卷 / 另一入口 `app install --package-type local` | 逐一尝试 | 仍 10900（local 入口为 10016） |

结论：失败发生在 **appcenter 的安装执行/校验阶段**，与本地包结构、依赖、权限、签名(10111)无关；在无设备端 appcenter 详细日志或 root 的情况下，无法从 CLI 进一步定位。

## 2.1 签名尝试结果（Round4 续）
- 用 `fnpack 1.3.4` + 开发者证书（`Desktop/下载/developer.crt`，与书阁 `.secrets/developer.crt` 同源 md5 `eac1ba0b…`）签名构建成功，包内新增 `META-INF/{signature.json,developer.crt,checksums.json}`。
- 但设备 dry-run 判定 `packageVerification.status = invalid`、`reason = certificate_rejected` —— **该自签证书不被本机 appcenter 信任**，签名包反而被判无效。
- 结论：走签名必须使用**本设备受信任的开发者证书**（本机自签证书会被拒）；而**未签名包**的 dry-run 状态是 `unsigned / requiresConfirmation=true`（可接受但需在界面确认）。

## 3. 需要用户决策（三选一或组合）
1. **签名**：用支持签名的 `fnpack 1.3.3 + 开发者证书` 重新构建并签名后安装（最正规，可排除未签名策略因素）。
2. **提供设备端信息**：开启 SSH 或提供 appcenter 安装日志（如 `/vol1/@appstore`、`/var/log` 下的 app-center 日志）以便定位 10900 具体原因；或确认设备是否存在「允许安装未签名第三方应用」开关。
3. **网页端手动安装**：把 `fnmmeb.fpk` 通过飞牛应用中心网页「手动安装」上传，观察其给出的具体失败提示（可能比 CLI 更详细）。

## 4. 现场清理
- 安装失败后已尝试清理期间创建的 `/vol1/@appdata/fnmmeb`（若残留仅为 pysite，无应用注册，不影响系统）。
- 临时对照文件：`D:/_cmp/`（本地）。

## 5. 状态

### Round6 结果：✅ 真机已安装并运行
- 用户通过**网页应用中心手动安装** `fnmmeb.fpk` 成功（未签名 + 网页确认）。
- 执行 `deploy/nas-provision.sh`：上传并解出 `pysite` → `app start fnmmeb` → **`status = running`**。
- 生命周期：`stop` → `stopped`；`start` → `running`（`cmd/main` 正常）。
- 文件入口：`app entry list` 中存在 `fileTypes: ["epub"]` 的入口「用咩咩书编打开」与主入口「咩咩书编」。
- 网关：`GET http://192.168.3.4:5666/app/fnmmeb/health` 返回 `invalid token`(200) —— 统一网关路由已注册、后端在线，仅缺登录态。
- 服务 running 即证明 shim + `pysite` 依赖（fastapi/uvicorn/pydantic/defusedxml/lxml）在设备可正常导入。
- **UI 白屏已修复**：首开白屏 → 定位为前端相对资源路径(`./assets`)在网关子路径 `/app/fnmmeb` 下被解析成 `/app/assets` 而 404；改为 Vite 绝对基址 `/app/fnmmeb/` 并热更设备 `www` + 重启，用户确认**界面正常**。修复已固化进 `D:\fnmmeb.fpk`。
- **文件关联**：系统 epub 默认原为内置「Office文档(trim.docs)」；用户将默认改为「用咩咩书编打开」后，**双击 epub 成功在咩咩书编悬浮窗打开并加载该书**。
- **图标已更换**：应用图标换为「09_奶油羊_微笑」；项目 `ICON.PNG/ICON_256.PNG` 与 `app/ui/images/*`、设备 `ui/images/*` 与应用根 ICON、`D:\fnmmeb.fpk` 均已更新；用户确认桌面图标已变化。

> 待用户在有登录态的环境中做 UI 端到端：双击 epub → 悬浮窗(可全屏) → 编辑 → 实时预览 → 另存/覆盖。

代码/构建/测试/本地验证全部通过；**真机已可安装、可运行**。
