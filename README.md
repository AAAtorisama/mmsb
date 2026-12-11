# 咩咩书编（fnmmeb）

飞牛 fnOS 上的 **EPUB 精修工作台**：在文件管理器双击 `.epub`，即以**悬浮窗（可全屏）**打开；左侧章节树、中间代码编辑（CodeMirror 6）、右侧实时预览；改正文 / 元数据 / 封面 / 目录 / CSS，**默认另存副本、也能覆盖（覆盖前自动备份）**，默认不破坏原书。

- 内部标识：`fnmmeb`　｜　作者：小羊咩咩
- 与「咩咩书阁（fnmmsg）」同族：书阁负责只读书库/阅读，书编负责编辑/修复/重制，复用其技术栈与工程底座。
- 需求与技术方案：[docs/specification/咩咩书编_产品需求与技术方案_V0.1.md](docs/specification/咩咩书编_产品需求与技术方案_V0.1.md)

## 当前状态：M2（结构操作）+ 性能基准

- 后端：打开/解析；**只重写变更条目保存**（mimetype 规范、原子写、覆盖备份、二进制变更）；元数据/封面/查找替换/目录/自检；**章节拆分/合并/重排（同步 OPF manifest+spine）**；搜索批量读取优化。
- 前端：Vue3 + CodeMirror6 三栏 + 实时预览；元数据/封面/目录/查找替换面板；**拆分/合并下章/上移/下移**；另存(可自定义路径)/覆盖/自检；未保存拦截。
- 测试：后端 `pytest` **25 通过**（含资源管理 5 项）；HTTP 全链路冒烟（M0/M1/M2）通过。
- 资源管理：图片/字体等包内资源的 列出/添加/替换/删除（同步 OPF manifest，禁止删正文）。
- 性能基准（[bench.json](docs/reports/bench/bench.json)）：打开 30–40ms、读首章 ~2ms、搜索 10–50ms、另存 80–290ms。
- 目录：查看 + **按书脊一键重建目录**（拆分/合并后保持一致）；FPK 打包前静态校验 `scripts/validate_fpk.py` **39/39 通过**。
- 打包骨架齐备：`manifest`、`config/`、`cmd/`、`wizard/`、`app/ui/`、`deploy/`；`deploy/build-fpk.ps1` 可复制 server/web/dist/runtime 并调用 fnpack。
- 真机：**已安装并 running**（192.168.3.4，未签名联调形态；`stop/start` 正常、文件入口 `fileTypes:epub` 已注册、网关 `/app/fnmmeb` 路由在线）。待登录态下做双击打开/编辑/另存的 UI 验收（见 [realdevice-install-status.md](docs/reports/realdevice-install-status.md)）。

> ⚠️ 正式 `.fpk` 安装包仍需在构建机具备 **fnpack（1.3.x）+ x86_64 私有 CPython 运行时** 并签名（与本机 Windows 开发环境无关）；真机安装/双击打开/全屏验收待进行。详见 [docs/reports/stage-M0/m0-report.md](docs/reports/stage-M0/m0-report.md)。

## 技术栈
| 层 | 选型 |
|---|---|
| 前端 | Vue 3.5 + Vite 5 + CodeMirror 6（HTML/CSS） |
| 后端 | CPython 3.12 + FastAPI + Uvicorn（仅 Unix Socket） |
| EPUB | 复用书阁解析内核（container/OPF/manifest/spine/nav/封面/zip-slip/XML 防护）+ 新增写回层 |
| 部署 | 飞牛原生 FPK、统一网关、Unix Socket |
| 数据库 | **无**（编辑单文件，不需要 SQLite） |

## 目录
```text
咩咩书编/
├── manifest, ICON*.PNG
├── config/{privilege,resource}
├── app/{ui/{config,images}, www/(前端产物)}
├── cmd/            # 生命周期：main + install/upgrade/config/uninstall 钩子
├── wizard/         # 安装/升级/卸载/配置向导
├── server/app/     # FastAPI：core(通用) platform/fnos parsers/epub(复用) editor(新) api(新) main(精简)
├── web/            # Vue3 + Vite + CodeMirror6
├── deploy/         # build-fpk.ps1 + fpk_permissions.py
└── docs/           # specification(PRD) + reports
```

## 本地运行（开发验证）
```bash
# 后端依赖（首次）
cd server
python -m venv .venv
./.venv/Scripts/python.exe -m pip install fastapi "uvicorn[standard]" defusedxml lxml pytest httpx

# 前端构建
cd ../web && npm install && npm run build && cd ..

# 启动（本地 TCP 仅用于验证；生产走 Unix Socket）
FNMMEB_STATIC_DIR="$(pwd)/app/www" ./server/.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8799
# 浏览器打开 http://127.0.0.1:8799/?path=<某个 epub 的绝对路径>
```

## 测试
```bash
cd server && ./.venv/Scripts/python.exe -m pytest -q
```

## 构建 FPK（需 fnpack + x86 runtime）
```powershell
cd deploy
./build-fpk.ps1 -Fnpack /path/to/fnpack-1.3.x -Key developer.key -Cert developer.crt
# 骨架自检（无 runtime/未签名，仅本地）：./build-fpk.ps1 -AllowMissingRuntime -NoSign
```

## 安全要点
- 文件路径视为用户输入：`trim.file.userAccess` 自动授权 + `trim.file.userAcl` + 边界校验。
- 复用 ZIP 条目校验（拒绝绝对路径/`..`/反斜杠/NUL/符号链接）、XML 拒绝实体、解压预算。
- 预览 iframe 沙箱化（禁脚本）；不监听 TCP 端口；Token 不落前端。

## 里程碑
- **M0 骨架跑通** ✅（本次）
- M1 MVP 完整：编辑器/预览/元数据/封面/查找替换/自检/覆盖备份完善
- M2 正文增强：章节拆分/合并/重排、目录编辑、资源管理
- M3 二版：WYSIWYG、EPUBCheck、批量等
