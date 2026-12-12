# 本地安装

[English](local-setup.md) | [简体中文](local-setup.zh-CN.md)

一个程序就能运行机器人、安排提醒，并提供 Mini App 页面和 API。设置了运营机器人时，它也在这个程序里运行。每个 Telegram 机器人令牌同一时间只能给一个正在运行的 Pantry Manager 使用。

本地模式是一台只给你用的私人机器人。保留默认设置 `HOSTED_FEATURES_ENABLED=false`。公开注册、家庭邀请和成员管理、使用额度、付费套餐和 Stars 付款属于托管模式。

## 1. 创建 Telegram 机器人

先创建 `.env`。已有该文件时，请保留原配置。

```powershell
# Windows PowerShell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

```bash
# macOS 或 Linux
if [ ! -e .env ]; then cp .env.example .env; fi
```

请把 `.env` 留在自己电脑上。里面有机器人令牌和 AI 服务密钥。

1. 在 Telegram 中打开 `@BotFather` 并运行 `/newbot`。
2. 将机器人令牌复制到 `.env` 中的 `TELEGRAM_BOT_TOKEN`。
3. 从 `@userinfobot` 获取你的 Telegram 数字 ID，并填入 `ALLOWED_TELEGRAM_USER_ID`。
4. 填入 Anthropic、OpenAI 或 Gemini 的密钥，让机器人能看懂小票照片。DeepSeek 可以处理文字和搜索。要用 DeepSeek，也请设置一个能看照片的服务。

## 2. 以原生方式启动全部组件

要求：Python 3.12 或更高版本、`uv`，以及用于构建 Mini App 的 Node.js/npm。

```powershell
# Windows PowerShell，在仓库根目录运行
uv sync
Push-Location web
npm ci
npm run build
Pop-Location
uv run python bin/run.py
```

```bash
# macOS 或 Linux，在仓库根目录运行
uv sync
(cd web && npm ci && npm run build)
uv run python bin/run.py
```

启动时，Pantry Manager 会先备份现有 SQLite 数据库，再用 Alembic 更新它。接着在 `PORT`（默认 8000）启动 Web 服务，安排提醒，并开始查看 Telegram 消息。打开 <http://localhost:8000/healthz>，看到 `{"ok": true}` 就说明 Web 服务已启动。

如果只修改了 Python 代码，重启进程即可。修改 Mini App 后，请运行 `npm run build` 重新构建 `web/dist`，然后重启。Vite 的独立开发服务器适合界面开发（`cd web && npm run dev`），但在 Telegram 之外会使用模拟数据；集成构建由 Python 进程提供。

## 3. 使用 Docker Compose 启动全部组件

要求：Windows/macOS 使用 Docker Desktop；Linux 使用 Docker Engine 和 Compose 插件。

```text
docker compose up --build -d
docker compose ps
docker compose logs -f pantry-manager
```

Compose 服务会构建 React Mini App 和 Python 运行环境，公开 <http://localhost:8000>，并把 SQLite 数据保存在名为 `food-data` 的卷中。停止服务但保留数据：

```text
docker compose down
```

仅当你明确要删除本地数据库时，才使用 `docker compose down --volumes`。

### 从旧名称升级

Compose 服务已更名。在原 Compose 项目中运行一次
`docker compose up --build -d --remove-orphans`，以替换旧容器并保留现有
`food-data` 数据卷。如果检出目录已更改，请将 `COMPOSE_PROJECT_NAME` 设为
原项目名，以继续使用原数据卷。直接使用 `docker run` 的部署请挂载现有的
`food-manager-data` 数据卷。

## 4. 直接构建并运行镜像

```text
docker build -t pantry-manager:local .
docker volume create pantry-manager-data
docker run --name pantry-manager --env-file .env \
  -e DATABASE_PATH=/data/food.db -e PORT=8000 \
  -e HOSTED_FEATURES_ENABLED=false -e BILLING_ENABLED=false \
  -e OPEN_REGISTRATION=false \
  -p 8000:8000 -v pantry-manager-data:/data pantry-manager:local
```

在 PowerShell 中，可将 `docker run` 命令写在一行，或将每行末尾的 `\` 替换为 PowerShell 的反引号续行符。

## 5. 在本地启用 Telegram Mini App

你可以在 localhost 检查服务和 API。想在 Telegram 里打开 Mini App，需要一个公网 HTTPS 地址。

1. 在本地 8000 端口启动应用。
2. 通过 HTTPS 开发隧道公开该端口。
3. 将 `.env` 中的 `WEB_APP_URL` 设置为隧道的公共 HTTPS 根 URL。
4. 重启 pantry-manager。启动时，它会向 Telegram 注册**打开应用**菜单按钮。

应将隧道 URL 视为公开地址：除非确有需要，否则保持注册关闭，且不要分享该地址。Mini App API 请求会使用 Telegram 初始化数据进行身份验证；直接在普通浏览器中打开 URL 无法访问用户账户。

## 可选系统

- 设置 `OPERATOR_BOT_TOKEN`，可在同一进程中运行私有运营机器人。只有 `OPERATOR_TELEGRAM_IDS` 中的用户可以访问；默认情况下为引导用户。
- 当 `HOSTED_FEATURES_ENABLED=false` 时，`BILLING_ENABLED` 和 `OPEN_REGISTRATION` 会被忽略。在公共机器上启用托管功能前，请遵循 [`operations.zh-CN.md`](operations.zh-CN.md) 并配置运营控制。
- 设置 `SUB2API_BASE_URL` 和提供商对应的 `SUB2API_*_TOKEN`，可通过 Sub2API 使用已有的 AI 提供商订阅。仅在开发环境中允许回环 HTTP；其他网关 URL 必须使用 HTTPS。

## 故障排查

- **设置验证失败：**检查默认提供商是否配置了 API 密钥或 Sub2API 令牌，并确认至少有一个已配置的提供商能够处理图像。
- **Mini App 没有菜单按钮：**`WEB_APP_URL` 必须是 Telegram 可访问的公共 HTTPS 地址；修改后请重启。
- **端口 8000 被占用：**原生启动时可修改 `PORT`。使用 Compose 时，还需修改 `compose.yaml` 中 `8000:8000` 的主机端口。
- **Telegram 报告轮询冲突：**停止另一个使用相同机器人令牌的本地或已部署进程。
- **Docker 数据消失：**确认 `DATABASE_PATH` 为 `/data/food.db`，且 `/data` 由命名卷持久化。
