# 更新日志

本文件记录 NavNext 的所有版本变更，格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

版本唯一来源为根目录 `VERSION` 文件；升级用 `python bump_version.py <新版本>` 同步 npm 元数据，并把变更追加到本文件、打 `v<版本>` git 标签。

## [0.1.10] - 2026-12-21

本次发布修复飞牛等 NAS 部署后 Favicon 返回 403 的问题。

### 修复（Fixed）

- **静态文件权限**：前端镜像构建完成复制 `dist` 后执行 `chmod -R a+rX /usr/share/nginx/html`，统一修正从 NAS/SMB 上传文件可能带有的 600/700 权限，避免 nginx 非 root worker 无法读取 `favicon.*` 等静态资源而返回 403，导致浏览器标签页只显示默认地球图标。

## [0.1.9] - 2026-12-21

本次发布增强飞牛等 Docker 部署下 Favicon 加载的兼容性，并刷新浏览器图标缓存。

### 修复（Fixed）

- **根路径 Favicon 回退**：nginx 与 Vite 开发/预览服务器新增 `/favicon.ico` → `/navnext/favicon.ico` 的 302 跳转，兼容部分浏览器或工具直接从站点根路径请求图标的情况。
- **图标缓存刷新**：`frontend/index.html` 中的图标引用参数升级为 `?v=3`，避免飞牛部署重建后浏览器继续沿用旧的图标缓存。

## [0.1.8] - 2026-12-21

本次发布修复开发环境下 Favicon 路径被重复拼接导致图标不显示的问题。

### 修复（Fixed）

- **Favicon 路径兼容**：`frontend/index.html` 中的图标引用改为根相对路径（`/favicon.svg` 等），由 Vite 根据 `base` 统一生成 `/navnext/...`，避免开发服务器将其改写为 `/navnext/navnext/...` 导致 404、浏览器标签页只显示默认地球图标；生产构建仍输出 `/navnext/...`。
- **图标链接规范**：`favicon.ico` 改为标准的 `rel="icon"` 回退项，与 SVG / PNG / Apple Touch 图标一起覆盖桌面与移动端浏览器。

## [0.1.7] - 2026-12-21

本次发布将网页图标统一为站点品牌标识。

### 变更（Changed）

- **品牌图标**：Favicon 改为与网页左上角品牌标一致的蓝紫渐变圆角方块 + 白色「N」设计（`#4f6ef7 → #7c5cff`），同步更新 SVG、ICO、PNG 与 Apple Touch 图标，并在引用地址加入缓存版本参数，避免浏览器继续显示旧图标。

## [0.1.6] - 2026-12-21

本次发布新增站点专属网页图标，便于在浏览器标签页、收藏夹和桌面快捷方式中识别。

### 新增（Added）

- **网页图标（Favicon）**：采用蓝青渐变圆角方块 + 白色导航箭头设计，提供 `favicon.svg`、`favicon.ico`、`favicon-32x32.png`、`favicon-16x16.png` 与 `apple-touch-icon.png`，并已接入 `frontend/index.html`，统一从 `/navnext/` 前缀加载。

## [0.1.5] - 2026-12-21

本次发布修复跳转地址丢失映射端口的问题。

### 修复（Fixed）

- **相对地址跳转**：nginx 增加 `absolute_redirect off;`，根路径与 `/navnext` 的 302 响应改为相对路径 `/navnext/`，不再按 `Host` 拼出绝对地址；在飞牛快捷链接等会改写 `Host` 的场景下，浏览器会保持在当前实际访问的端口（如 `http://192.168.188.6:18080/navnext/`），不再跳到 `5666` 等宿主机 Web 端口。

## [0.1.4] - 2026-12-21

本次发布修复根路径访问空白的问题，让 Docker 快捷链接可自动进入前台。

### 修复（Fixed）

- **根路径跳转**：Docker（nginx）访问 `http://<主机>:<端口>/` 时由返回 444 改为 302 跳转到 `/navnext/`，解决飞牛等 Docker 图形界面快捷链接只打开根路径导致空白的问题；其他未带 `/navnext/` 前缀的路径仍会被静默丢弃。
- **开发/preview 一致行为**：Vite 开发服务器与 preview 的 `baseGuard` 同样将根路径 `/` 302 跳转到 `/navnext/`，保留 `/navnext` 补斜杠跳转与非法路径处理。

### 变更（Changed）

- **文档**：README 补充根路径自动跳转到 `/navnext/` 的说明（含 Docker 部署与快捷链接场景）。

## [0.1.3] - 2026-12-21

本次发布让一键启动脚本兼容 Linux / macOS，并补充 NAS 无桌面环境的启动支持。

### 新增（Added）

- **Linux/macOS 一键启动**：`main.py` 支持 `python3 main.py`，自动识别系统 Node.js/npm 和 `.tools/` 下的 Linux/macOS 便携版 Node；首次运行自动执行 `npm install`。
- **无桌面环境支持**：自动检测 `DISPLAY/WAYLAND_DISPLAY`，支持 `--no-browser`，适合 SSH、飞牛等 NAS 场景。

### 变更（Changed）

- **端口清理跨平台**：Windows 继续使用 PowerShell，Linux/macOS 改用 lsof/fuser 查找并清理残留进程。
- **文档**：README 增补 Linux 一键启动步骤、运行依赖与常见问题。

## [0.1.2] - 2026-12-21

本次发布修复 Docker 部署时的版本读取与目录绑定问题。

### 修复（Fixed）

- **Docker 版本读取**：后端与前端镜像现在都会包含根目录 `VERSION`，避免容器内后端显示 `0.0.0` 或前端构建找不到版本文件。
- **Docker 参数与目录**：Compose 默认从当前目录 `.env` 读取端口与调试参数，用户数据继续绑定 `./data`，不使用命名卷；前端默认端口改为 `18080`，避免占用 NAS 的 80 端口。

## [0.1.1] - 2026-12-21

本次发布补齐版本可见性与文档界面图。

### 新增（Added）

- **界面版本号**：前台右上角与页脚显示实际版本号，直接读取 `VERSION` 注入值，不硬编码。
- **界面预览图**：README 增加前台首页与主题选择菜单截图，便于用户确认版本位置并选择主题。

## [0.1.0] - 2026-12-21

首个公开发布版本。完成从功能开发到可交付、可上传 GitHub 的全部工作。

### 新增（Added）

- **版本管理**：根目录 `VERSION` 作为唯一版本来源，后端 `__version__` 与 `/api/health` 运行时读取；Vite 构建注入 `import.meta.env.NAVNEXT_VERSION`；提供 `bump_version.py` 一键同步 npm 元数据；本变更日志。
- **MIT 许可证**：新增 `LICENSE`（MIT），README 同步说明。
- **项目说明**：重写 `README.md`，含特性、技术栈、三种启动方式、配置表、日常速查、备份安全、常见问题与开发说明。
- **树形书签管理**：书签管理改为类似 Windows 文件夹的无限级树，分类可直接在树中新增/编辑/删除；移除独立分类管理页，旧链接重定向到书签管理。
- **全局全选**：书签列表支持全选所有分类与书签；勾选父级自动选中整棵子树，复选框支持半选状态。
- **智能显示描述**：新增"智能显示描述"开关（默认开启）——登录且有私有描述时优先显示私有描述，否则公有，二选一，任何情况下不回退显示网址；关闭后回到由"显示公有/私有说明"两个开关分别控制的传统模式。
- **AI 辅助**：可配置多个 OpenAI 兼容接口，按功能启用"公开描述总结"与"自动打标签"；自动打标签支持"仅复用已有标签"或"自动创建"两种模式。
- **数据导入导出**：支持导入 OneNav JSON 导出文件与导出自身数据。

### 变更（Changed）

- **数据目录统一**：数据库、配置、图标、备份、日志全部集中到 `data/`，作为唯一可整体替换/迁移的用户数据目录；配置文件从原 `config/` 迁至 `data/config/`。程序升级或重建容器不会覆盖 `data/`。
- **静态访问收敛**：Web 只开放 `data/icons/` 与 `data/favicon/`，配置与数据库不再被静态下载。
- **Docker 加固**：后端不再映射宿主机 `8000` 端口，仅经 nginx 在容器网络内代理；只暴露前端 80 端口。
- **识别不覆盖名称**：书签识别功能只补全描述、图标、标签，名称始终由用户自己填写；批量识别的"覆盖"选项也只作用于描述与图标。
- **复制描述**：前台右键"复制描述"不再受显示开关影响，复制真实描述内容而非网址；无描述时提示而非回退。
- **卡片 UI**：图标与名称同一排且名称放大；描述移出窄栏、横跨整格宽度并与左边缘对齐，不再显得放不下。
- **私有描述底色**：多次调淡私有描述块的橙色底，仅保留可辨识的浅色提示。

### 修复（Fixed）

- 移除前台卡片在无描述时回退显示网址的行为。
- 修正私有描述显示/复制与显示开关的错误耦合。
- 清理过时文档（原 README 中未完成的"开发阶段"清单）。

### 安全（Security）

- 后端仅监听本地回环/容器网络，不对公网暴露；关闭 `/docs`、`/redoc`、`/openapi.json`，避免 API 路由结构被枚举。
- 敏感文件（本地配置、数据库、备份）通过 `.gitignore` 排除，不入库；`app.example.yaml` 模板保留。
- 默认管理员密码与 `secret_key` 需在生产环境修改（README 已列为上线前检查项）。

[0.1.10]: https://github.com/snxauj/NavNext/releases/tag/v0.1.10
[0.1.9]: https://github.com/snxauj/NavNext/releases/tag/v0.1.9
[0.1.8]: https://github.com/snxauj/NavNext/releases/tag/v0.1.8
[0.1.7]: https://github.com/snxauj/NavNext/releases/tag/v0.1.7
[0.1.6]: https://github.com/snxauj/NavNext/releases/tag/v0.1.6
[0.1.5]: https://github.com/snxauj/NavNext/releases/tag/v0.1.5
[0.1.4]: https://github.com/snxauj/NavNext/releases/tag/v0.1.4
[0.1.3]: https://github.com/snxauj/NavNext/releases/tag/v0.1.3
[0.1.2]: https://github.com/snxauj/NavNext/releases/tag/v0.1.2
[0.1.1]: https://github.com/snxauj/NavNext/releases/tag/v0.1.1
[0.1.0]: https://github.com/snxauj/NavNext/releases/tag/v0.1.0
