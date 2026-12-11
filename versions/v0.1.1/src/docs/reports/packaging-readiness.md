# 咩咩书编 · 打包就绪度与增强（Round 3）

> 日期：2026-12-10　｜　应用标识：fnmmeb

## 1. 本轮增强
| 项 | 说明 | 状态 |
|---|---|---|
| 目录按书脊重建 | `POST /book/{id}/toc/rebuild`：从当前 spine 生成 nav.xhtml(EPUB3) 或 NCX(EPUB2)，拆分/合并后保持目录一致；前端「目录」面板一键重建 | ✅ 测试通过 |
| FPK 打包前静态校验 | `scripts/validate_fpk.py`：校验 manifest/权限/资源/入口/生命周期/wizard/图标尺寸/产物，**39/39 通过** | ✅ |
| 前端代码分割 | Vite `manualChunks` 将 CodeMirror 拆为独立 chunk：主包 88KB(gzip 35KB) + codemirror 570KB(gzip 196KB)，改善首屏与缓存 | ✅ |

## 2. 测试证据
- 后端 `pytest **20 passed**`（新增 TOC 重建 2 项）。
- 收尾 HTTP 冒烟：首页渲染、`/toc/rebuild` 成功（含标题）、另存后重开目录 2 项。
- `validate_fpk.py`：**39/39 通过**。

## 3. 打包就绪度
源码与打包骨架均已就绪，`deploy/build-fpk.ps1` 会：
1. 复制 `server/` → 包内 `app/server/`（清理 __pycache__）；
2. 复制 `web/dist/` → 包内 `app/www/`；
3. 复制 `runtime/x86_64/` → 包内 `app/runtime/`（正式构建必需）；
4. 调用 `fnpack build`（支持 `--key/--cert` 签名）。

### 正式构建前提（本机不具备，需构建机/真机）
- **fnpack** 1.3.x（Windows: `.build/tools/fnpack-*.exe`）。
- **x86_64 私有 CPython 运行时**（`runtime/x86_64/bin/python3`，含 fastapi/uvicorn/defusedxml/lxml 等）。
- 开发者证书/私钥（签名，规避未签名包 10111 拒绝）。
```powershell
cd deploy
./build-fpk.ps1 -Fnpack <fnpack.exe> -Key developer.key -Cert developer.crt
# 仅本机骨架预检（无 runtime、未签名，不可用于正式安装）：
./build-fpk.ps1 -AllowMissingRuntime -NoSign
```
> 本机（Windows 开发环境）无 fnpack 与 x86 runtime，**无法在此产出可安装且已验证的 .fpk**；该步骤需真机侧完成。

## 4. 真机验收清单（待执行）
1. `appcenter-cli install-fpk fnmmeb.fpk` 安装成功；
2. 文件管理器双击 `.epub` → 弹出悬浮窗（可全屏）并正确打开该文件（自动授权）；
3. 编辑一章 → 实时预览 → 另存副本/覆盖（生成 .bak）→ 产物可被咩咩书阁或第三方阅读器打开；
4. 元数据/封面/目录/查找替换/拆分/合并/重排 全流程；
5. `status/stop/start` 生命周期与重启后 `status=0`；
6. 真机性能复测（1MB/5MB 样本）。

## 5. 仍可继续（非阻塞）
- 图片/字体资源管理面板；EPUBCheck（P2）；WYSIWYG（P2）。
