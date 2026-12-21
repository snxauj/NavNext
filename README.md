# NavNext（下一站导航）

> 收藏所需，直达所想 · Your Web, Your Way.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

一个自托管的个人网址收藏与导航平台，参考 OneNav 的产品逻辑打造。前后端分离，程序与数据彻底分开，支持无限级分类、标签、拼音搜索、拖拽布局、数据导入导出、多套主题，以及可选的 AI 辅助（公开描述总结、自动打标签）。

> **访问前缀**：前台统一挂在 `/navnext/` 下（如 `http://127.0.0.1:5173/navnext/`）。访问站点根路径（如 `http://127.0.0.1:5173/`）会自动 302 跳转到 `/navnext/`，其他未带前缀的路径仍会被直接丢弃。

---

## 特性一览

- **无限级分类树**：像 Windows 文件夹一样管理分类，可直接在树中新增/编辑/删除，支持拖拽排序与跨分类移动。
- **书签管理**：批量识别、批量打标签、全局全选、勾选父级自动选中整棵子树；自动识别标题以外的描述、图标与标签（**名称始终由自己填写，识别不会覆盖**）。
- **前台展示**：按分类分区、分类导航、全局搜索（`/` 或 `Ctrl+K`，支持拼音首字母）、深浅主题切换、响应式布局。
- **描述智能显示**：每条书签只显示一条描述——登录且有私有描述时优先显示私有描述，否则显示公有描述，都没有则不显示，**任何情况下都不回退显示网址**。可在后台切换为"由公有/私有两个开关分别控制"的传统模式。
- **私有内容**：私有书签与私有描述仅登录后可见，服务端不会向未登录访客下发私有字段。
- **AI 辅助**：可配置多个 OpenAI 兼容接口，按功能分别启用「公开描述总结」与「自动打标签」，后者可选"仅复用已有标签"或"自动创建新标签"。
- **数据可迁移**：导入 OneNav JSON 导出文件，也可导出自己的数据；所有用户数据集中在 `data/`，换环境只需搬一个目录。
- **安全默认**：后端只监听本地回环、不对公网暴露、不提供 API 文档；配置与数据库不会被 Web 静态下载。

## 界面预览

前台右上角直接显示当前版本号，取自根目录 `VERSION`，无需手动维护。首次启动即可看到分类树、搜索框与书签卡片：

![NavNext 前台首页](docs/screenshots/home.png)

点击右上角月亮/太阳图标即可在「默认主题 / 深色主题 / 紧凑主题」之间选择：

![NavNext 主题选择菜单](docs/screenshots/theme-menu.png)

> 截图为未登录的公开视图，不包含私有描述与私有书签。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | Vue 3 + TypeScript + Vite 6 + Element Plus + Pinia + vue-router + pinyin-pro |
| 后端 | Python 3.12+ / FastAPI + Uvicorn + Pydantic(v2) + SQLAlchemy 2 + Alembic |
| 存储 | SQLite（启用 FTS 全文检索） |
| 认证 | Argon2 密码哈希 + Cookie Session |
| 配置 | YAML（示例 + 本地覆盖）+ 环境变量（`NAVNEXT_` 前缀）+ 数据库内设置 |
| 部署 | Docker Compose（nginx 反代 + 后端容器）或本地一键启动脚本 |

---

## 快速开始

### 方式一：一键启动（Windows / Linux / macOS）

Windows 双击项目根目录的 **`启动NavNext.bat`**，或在根目录执行：

```bash
python main.py
```

macOS / Linux 执行：

```bash
python3 main.py
```

无桌面环境（如 NAS、SSH）可加 `--no-browser`，不会尝试自动打开浏览器：

```bash
python3 main.py --no-browser
```

脚本会使用当前 Python 解释器，优先查找 `.tools/` 下的便携版 Node.js（Windows/Linux/macOS），找不到时使用系统 PATH 中的 Node.js/npm；首次运行会自动执行 `npm install`。按 `Ctrl+C` 一起关闭前后端。

Linux 环境需要：

- Python 3.12+
- Node.js 20+ 与 npm（在 `PATH` 中）
- 已安装后端依赖：`python3 -m pip install -r backend/requirements.txt`

- 前台：<http://127.0.0.1:5173/navnext/>
- 管理后台：前台右上角「登录管理」，或访问 <http://127.0.0.1:5173/navnext/admin>
- 其他设备访问：`http://<本机IP>:5173/navnext/`

**首次运行零配置**：自动建库、创建默认管理员 `admin / admin123456`、写入 12 个带图标的初始书签。已有数据不会被重置。

> 后端只监听 `127.0.0.1:8000` 供前端本地代理使用，不对公网暴露，也不提供 API 文档。飞牛等 NAS 环境更推荐直接使用 Docker 部署。

### 方式二：本地开发（分别启动）

后端：

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp ../data/config/app.example.yaml ../data/config/app.local.yaml
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

### 方式三：Docker 部署

项目目录必须包含 `docker-compose.yml`、`VERSION`、`backend/`、`frontend/`、`docker/` 和 `data/`；前端镜像会在构建时读取 `VERSION`。

飞牛系统示例（所有参数与数据都在物理机当前目录）：

```bash
cd /vol4/1000/500GSSD/docker/navnext
cp .env.example .env
cp data/config/app.example.yaml data/config/app.local.yaml
# 编辑 .env：设置 NAVNEXT_HTTP_PORT（默认 18080）
# 编辑 data/config/app.local.yaml：设置 secret_key 等敏感项
docker compose up -d --build
```

访问 `http://<飞牛IP>:18080/navnext/`（若改了端口则用新端口）。访问根路径 `http://<飞牛IP>:18080/`（包括 Docker 图形界面的快捷链接）会自动跳转到 `/navnext/`，跳转使用相对地址，始终保留当前访问的端口。参数来自当前目录的 `.env`，用户数据绑定在当前目录的 `data/`，后端不映射宿主机端口，也不提供 API 文档；升级镜像不会覆盖 `data/`。

> 若使用飞牛图形界面的 Compose 项目，项目路径填 `/vol4/1000/500GSSD/docker/navnext`，Compose 内容使用项目根目录的 `docker-compose.yml`；不要在界面里额外添加命名卷，否则数据会跑到飞牛的 Docker 存储目录而不是当前物理机目录。

---

## 目录结构

```text
.
├── backend/        # FastAPI 后端（Python 3.12+）
│   ├── app/
│   │   ├── api/       # 路由：public_* / admin_* / auth / health
│   │   ├── services/  # 业务逻辑：识别、AI、标签、站点设置等
│   │   ├── models/    # ORM 模型
│   │   └── config.py  # 配置加载（data/config + 环境变量）
│   └── alembic/     # 数据库迁移（升级前自动备份到 data/backups）
├── frontend/       # Vue 3 + TypeScript 前端
│   └── src/
│       ├── views/       # HomeView 前台 + views/admin 后台
│       ├── services/    # API 封装
│       └── themes/      # 主题（default / dark / compact）
├── docker/         # Dockerfile 与 nginx 配置
├── data/           # 唯一的用户数据目录（可整体替换/迁移）
│   ├── config/     # app.example.yaml 模板 + app.local.yaml 本地覆盖（不入库）
│   ├── navnext.db  # SQLite 数据库（含 -wal / -shm）
│   ├── icons/      # 上传的图标
│   ├── backups/    # 升级前自动备份
│   ├── favicon/    # 站点图标
│   └── logs/       # 日志
├── main.py         # 跨平台一键启动脚本（Windows / Linux / macOS）
├── 启动NavNext.bat # Windows 双击启动
├── docker-compose.yml
└── README.md
```

**核心原则**：数据库、配置与所有用户数据都集中在 `data/`。程序升级或重建容器不会覆盖它；更换环境时备份/恢复或整体替换 `data/` 即完成迁移（含配置与数据库）。

---

## 配置说明

主配置：复制 `data/config/app.example.yaml` 为 `data/config/app.local.yaml` 后修改。本地覆盖文件含密钥，**请勿提交到版本库**。

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `app.name` | `NavNext` | 站点名称 |
| `app.debug` | `false` | 调试模式 |
| `app.secret_key` | 占位串 | 会话签名密钥，**生产环境必须改成随机长字符串** |
| `database.path` | `data/navnext.db` | 数据库路径（相对项目根目录） |
| `auth.session_cookie_name` | `navnext_session` | 会话 Cookie 名 |
| `auth.session_max_age` | `604800` | 会话有效期（秒） |
| `auth.cookie_secure` | `false` | 反代 HTTPS 部署建议改为 `true` |
| `security.password_hash_scheme` | `argon2` | 密码哈希算法（argon2 / bcrypt） |
| `theme.active` | `default` | 默认主题 |
| `server.host` / `port` | `0.0.0.0` / `8000` | 容器内/开发时的监听地址 |
| `ai.*` | 见示例 | AI 接口，也可在后台「系统设置」配置（后台优先） |

**优先级**：环境变量 `NAVNEXT_*` > `data/config/app.local.yaml` > `app.example.yaml`。嵌套用双下划线，如 `NAVNEXT_APP__DEBUG=false`。

**后台可配置项**（存在数据库，改完即时生效）：功能开关（公开描述总结 / 自动打标签、各自选用哪个 AI 接口与提示词）、自动打标签模式、前台显示开关（标签、公有/私有说明、智能显示描述、默认折叠分类）、AI 接口管理、管理员密码。

---

## 日常使用速查

| 我想做的事 | 怎么做 |
| --- | --- |
| 修改管理员密码 | `cd backend && python create_admin.py --username admin --password '你的强密码'` |
| 调整前台显示 | 后台 → 系统设置 → 显示设置（描述显示模式也在这里） |
| 让描述显示更聪明 | 打开「智能显示描述」：私有优先、二选一、不显示网址 |
| 批量补全书签信息 | 后台 → 书签管理 → 勾选 → 识别（**不会改名称**） |
| 管理分类 | 后台 → 书签管理 的树形视图（分类管理已并入此处） |
| 搜索 | 前台按 `/` 或 `Ctrl+K`，支持拼音首字母 |
| 查看当前版本 | 前台右上角版本号或页脚（取自根目录 `VERSION`） |
| 从 OneNav 迁移 | 后台 → 书签管理 → 导入 OneNav JSON |
| 导出数据 | 后台 → 书签管理 → 导出 |
| 换一台机器继续用 | 复制整个 `data/` 目录到新环境 |
| 升级后想回退 | 从 `data/backups/` 取对应备份 |

---

## 数据、备份与安全

- **备份/迁移**：停掉服务后复制整个 `data/`；恢复时覆盖回去即可。数据库为 SQLite，`-wal`/`-shm` 文件也要一起带上。
- **自动备份**：Alembic 迁移升级前会把当前数据库复制到 `data/backups/`。
- **静态访问**：Web 只开放 `data/icons/` 与 `data/favicon/`；配置、数据库、备份不会被公开下载。
- **公网暴露**：本地模式后端仅监听 `127.0.0.1`；Docker 模式只暴露前端 80 端口，后端端口不映射到宿主机。两者都**不提供 `/docs`、`/redoc`、`/openapi.json`**。
- **敏感文件**：`data/config/app.local.yaml`、`data/navnext.db` 等不要提交到 Git（`.gitignore` 已排除；`app.example.yaml` 模板会保留）。
- **上线前检查清单**：改默认管理员密码 → 改 `secret_key` → 反向代理 HTTPS 时设 `cookie_secure=true` → 确认 `data/config/app.local.yaml` 未被提交。

---

## 常见问题

**Q：打开前台是空白 / 接口 500？**
确认后端已启动、`data/config/app.local.yaml` 存在且依赖已安装。Vite 代理指向 `127.0.0.1:8000`，后端没起来时登录/接口会报 500。

**Q：Windows 下 `python` 提示"无法加载 npm.ps1 / 禁止运行脚本"？**
优先双击 `启动NavNext.bat`；它会用脚本内置方式调用 npm，绕过 PowerShell 执行策略。

**Q：Linux / 飞牛下 `python: command not found`？**
系统通常只有 `python3`，改用：

```bash
python3 main.py
```

如果提示缺少后端依赖，先安装：

```bash
python3 -m pip install -r backend/requirements.txt
```

还需要确保 `node` 和 `npm` 在 PATH 中；NAS 上更推荐直接用 Docker Compose 部署，不需要在宿主机装 Python/Node。

**Q：端口 8000 / 5173 被占用？**
一键启动脚本会尝试结束残留的 NavNext 进程（Windows 使用 PowerShell，Linux/macOS 使用 lsof/fuser）；也可手动关闭占用端口的程序后重试。

**Q：改了配置没生效？**
环境变量优先级最高，检查是否有 `NAVNEXT_*` 覆盖；改动 `app.local.yaml` 后需重启后端。后台"系统设置"里的项存在数据库中，改完即时生效，不受 YAML 影响。

**Q：识别书签时名称被改成网页标题了？**
不会。名称始终由自己填写，识别只补全描述、图标与标签。若批量识别时勾选了覆盖选项，也只覆盖描述与图标。

---

## 开发

```bash
# 前端类型检查 / 构建
cd frontend && npm run typecheck && npm run build

# 后端数据库迁移
cd backend && alembic upgrade head
```

数据库迁移用 Alembic，新增模型字段后执行 `alembic revision --autogenerate -m "说明"` 再 `alembic upgrade head`。后端代码规范：路由在 `app/api/`，可复用逻辑放 `app/services/`，配置集中在 `app/config.py`。

## 版本管理与发布

版本号唯一来源是根目录 `VERSION`。后端 `__version__`、`/api/health` 和前端 `import.meta.env.NAVNEXT_VERSION` 都自动读取它，无需手动改多处；前台右上角与页脚也会显示这个实际版本，便于确认当前运行的是哪个版本。

发布一个新版本的标准流程：

```bash
# 1. 升版本（同步 VERSION / package.json / package-lock.json）
python bump_version.py 0.2.0

# 2. 在 CHANGELOG.md 的对应版本下补充变更内容

# 3. 提交并打标签
git add -A
git commit -m "release: v0.2.0"
git tag -a v0.2.0 -m "NavNext v0.2.0"
git push && git push --tags
```

当前版本与完整变更见 [`VERSION`](VERSION) 与 [`CHANGELOG.md`](CHANGELOG.md)。

---

## License

本项目采用 [MIT License](LICENSE)，可自由使用、修改与商用，只需保留版权声明。
