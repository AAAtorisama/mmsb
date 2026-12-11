# 咩咩书编 fnmmeb v0.1.1

飞牛 fnOS 上的 **EPUB 精修工作台**：文件管理器双击 `.epub` 即以悬浮窗（可全屏）打开，左侧章节树、中间代码编辑（CodeMirror 6）、右侧实时预览；支持元数据 / 封面 / 目录 / 查找替换 / 章节内容 / CSS 编辑 / 章节拆分合并 / 资源管理；保存只重写变更条目、默认另存副本可覆盖（自动备份）、mimetype 规范、原子写；轻量自检。

## 本版更新（v0.1.1）
- 更换应用图标为「奶油羊·微笑」：直接采用「咩咩书阁」图标**精确 alpha 圆角轮廓**，羊头放大、底边裁切，贴合飞牛桌面风格。
- 应用标识 fnmmeb；入口含文件打开方式 `fileTypes:["epub"]`。

## 安装形态（联调）
- 未签名包；依赖 NAS `python312` + 离线 `pysite`（fastapi/uvicorn/pydantic/defusedxml/lxml）。
- 安装：应用中心「手动安装」上传 `fnmmeb-0.1.1.fpk`；首次以离线 `pysite` 预置到 `@appdata/fnmmeb/pysite` 后 `start`。
- 入口：文件管理器右键/双击 epub →「用咩咩书编打开」。

## 附件
- `fnmmeb-0.1.1.fpk`：可安装应用包（联调形态，未签名）。
- `fnmmeb-source-0.1.1.zip`：该版本完整源码快照。

## 技术栈
Vue 3 + Vite + CodeMirror 6 / FastAPI + Uvicorn（Unix Socket）/ 飞牛统一网关 / FPK 打包；复用「咩咩书阁」EPUB 解析内核 + 新增写回层。
