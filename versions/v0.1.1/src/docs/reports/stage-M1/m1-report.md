# 咩咩书编 · M1 阶段报告（MVP 功能完成）

> 阶段：M1「MVP 完整」　｜　日期：2026-12-10　｜　应用标识：fnmmeb
> 在 M0 闭环基础上，补齐 MVP 的编辑与修订能力。

## 1. M1 新增功能

| 功能 | 说明 | 状态 |
|---|---|---|
| 元数据编辑 | 表单改标题/作者(多值)/语言/简介 → 生成新 OPF（lxml，命名空间不敏感），标记未保存 | ✅ |
| 封面替换 | 上传图片(png/jpg/gif/webp/svg) → 以二进制写回包内 `images/cover_*.ext`，更新 OPF manifest `cover-image` + `meta name=cover` + guide | ✅ |
| 全书查找 | 普通/正则、区分大小写、范围(仅正文/全部文本)，返回文件/处数/上下文片段 | ✅ |
| 全书替换 | 普通(字面)/正则(支持反向引用)，一次生成多文件变更并标记未保存 | ✅ |
| 目录(TOC) | 解析 EPUB3 nav.xhtml / EPUB2 NCX 为树，展示与跳转；可一键打开目录文件编辑 | ✅ |
| 二进制变更 | 写回层支持 `contentBase64`，封面等二进制资源纳入统一保存 | ✅ |
| 保存对话框 | 另存可自定义目标路径（留空自动 `原名(编辑).epub`） | ✅ |
| 未保存拦截 | `beforeunload` 在有未保存变更时提示 | ✅ |

## 2. 新增 API
- `POST /book/{id}/metadata` → `{path, content}`（新 OPF）
- `POST /book/{id}/cover` → `{coverPath, mediaType, changes:[{path,contentBase64},{path,content}]}`
- `POST /book/{id}/search` → `{total, files:[{path,count,matches:[{index,snippet}]}]}`
- `POST /book/{id}/replace` → `{total, changes:[{path,content,count}]}`
- `GET  /book/{id}/toc` → `{path, items:[{title,href,path,children}]}`

## 3. 测试证据

### 3.1 后端 pytest
```
..............
14 passed
```
覆盖：M0 的 9 项 + M1 的元数据往返、封面替换(含二进制/PNG 头)、查找与正则、替换、目录解析、以及 HTTP 端点（metadata/cover/search/replace/toc）。

### 3.2 真实 HTTP 全链路冒烟
- 打开样本 → 2 章
- 元数据（标题/作者/语言）→ 另存副本 → 重开：**标题、作者已生效**
- 封面（PNG）→ 另存 → 重开：`cover_path` 已指向新封面
- 全书替换（正文→ZZZ）→ 另存 → 重开 → 搜索 ZZZ：**命中 2**
- 目录：`nav.xhtml`，2 项
- 另存产物：**mimetype 第一且 STORED** ✅

## 4. 关键实现
- OPF 编辑用 lxml（`resolve_entities=False, no_network=True`）；元素用命名空间通配 `{*}` 定位，兼容不同前缀。
- 封面 href 以 `posixpath.relpath` 相对 OPF 目录生成，保证 OCF 合规。
- 替换「普通模式」用 `re.escape` + 字面替换（避免替换串被当作分组引用）；「正则模式」允许 `\1` 反向引用。
- 二进制变更经 base64 进入统一写回，未改动条目仍按原压缩类型直拷。

## 5. 未完成 / 转后续
1. **M2**：章节拆分/合并、拖拽重排、包内文件增删改名、目录结构级编辑、图片/字体资源管理。
2. **打包联调/真机**：`.fpk` 构建+签名+真机双击打开/全屏验收，需构建机具备 fnpack 与 x86_64 私有运行时（本机不具备）。
3. 可选：性能基准脚本（1MB/5MB/大书样本）与前端体验打磨（代码分割减包体 656KB）。

## 6. 验证方式
```bash
cd 咩咩书编/server && ./.venv/Scripts/python.exe -m pytest -q   # 14 passed
cd ../web && npm run build
# 起服务后浏览器访问 ?path=<epub绝对路径>，试元数据/封面/目录/查找替换/另存/覆盖
```
