# 咩咩书编 · M0 阶段报告

> 阶段：M0「可运行最小闭环」　｜　日期：2026-12-10　｜　应用标识：fnmmeb
> 目标：能打开 epub、能改内容、能另存（端到端跑通），并搭好可打包骨架。

## 1. 本阶段完成项

| 模块 | 内容 | 状态 |
|---|---|---|
| 工程骨架 | 复用书阁 parsers/epub + platform/fnos + core，统一改名 fnmmeb | ✅ |
| 后端-打开解析 | container/OPF/manifest/spine/nav/封面解析，返回章节树与资源清单 | ✅ |
| 后端-读取条目 | 按需读取 XHTML/CSS 文本、图片/字体二进制 | ✅ |
| 后端-保存写回 | 只重写变更条目；mimetype 第一且 STORED；原子写；覆盖前 `.bak` 备份 | ✅ |
| 后端-自检 | mimetype/container/manifest 引用/spine/title 轻量检查（无 EPUBCheck） | ✅ |
| 后端-API | open/file/asset/save/validate/close/health，双前缀（/api/v1 与 /app/fnmmeb/api/v1） | ✅ |
| 前端 | Vue3 + CodeMirror6 三栏 + 实时预览 + 另存/覆盖/自检 | ✅ |
| 打包骨架 | manifest/config/cmd/wizard/app/ui/deploy 齐备，build-fpk.ps1 可复用 | ✅ |
| 样本生成 | 标准库生成合法 EPUB3 测试样本 | ✅ |

## 2. 测试证据

### 2.1 后端单元/集成测试（pytest）
```
.........
9 passed
```
覆盖：打开结构解析、另存往返内容一致、保存后 mimetype 首项且 STORED、覆盖生成备份、zip-slip 路径拦截、自检无误报、缺失文件/非 zip 报错、HTTP 端到端（含网关前缀）。

### 2.2 真实 HTTP 冒烟（uvicorn，本地 TCP 仅验证）
- `GET /health` → success, status ok
- `GET /app/fnmmeb/health` → success（网关前缀可达）
- `GET /` → 返回含 `#app` 的前端首页
- `POST /api/v1/book/open` → success，识别 2 章
- `POST /api/v1/book/{id}/save`（copy）→ success，生成 `demo(编辑).epub`
- `POST /api/v1/book/{id}/validate` → errors = []

## 3. 关键设计落实
- **只重写变更条目**：未改动条目按原压缩类型复制（STORED 图片直拷不重压），满足「秒存」。
- **OCF 合规**：保存后 `mimetype` 为第一项且 `STORED`，内容 `application/epub+zip`。
- **安全**：用户提交条目名经 security.validate_entry_name 校验，拒绝 `..`/绝对路径/反斜杠；预览 iframe 禁脚本。
- **复用而非重写**：解析与平台层直接复用书阁经测试内核，减少回归风险。

## 4. 已知限制 / 未完成（转 M1 及后续）
1. **正式 .fpk 未产出**：本机无 fnpack 与 x86_64 私有运行时；`.fpk` 构建与签名须在构建机/真机进行（与书阁同一前提）。真机安装/双击打开/全屏验收待做。
2. 前端为 M0 精简版：无 PWA/离线、无元数据表单化编辑、无封面替换 UI、无查找替换 UI、无目录编辑 UI（这些是 M1）。
3. 预览为「近似实时」（按章内联 CSS/重写资源），极端排版可能与真实阅读器有差异。
4. 运行时方案（内置私有 CPython vs NAS python312+离线 pysite）待真机定。

## 5. 如何验证本阶段
```bash
# 单元/集成
cd 咩咩书编/server && ./.venv/Scripts/python.exe -m pytest -q

# 前端构建
cd ../web && npm run build

# 本地起服务后用浏览器访问 ?path=<epub绝对路径>
FNMMEB_STATIC_DIR="<abs>/app/www" ./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8799
```

## 6. 下一阶段（M1）计划
- 元数据表单化编辑（标题/作者/语言/简介 → 写回 OPF）
- 封面替换（上传图片 → 更新 manifest/OPF 引用）
- 全书查找替换（普通/正则，含预览命中）
- 目录（nav/NCX）查看与文本级编辑
- 保存对话框（另存路径选择）、未保存离开提示
- 打包联调：在具备 fnpack + runtime 的构建机产出可安装 .fpk 并做真机验收
