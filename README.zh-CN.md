# Pantry Manager

[English](README.md) | [简体中文](README.zh-CN.md)

[![CI/CD](https://github.com/awbjcj/pantry-manager/actions/workflows/ci.yml/badge.svg)](https://github.com/awbjcj/pantry-manager/actions/workflows/ci.yml)
[![Version](https://img.shields.io/github/v/tag/awbjcj/pantry-manager?sort=semver&label=version)](https://github.com/awbjcj/pantry-manager/tags)
[![Release](https://img.shields.io/github/v/release/awbjcj/pantry-manager?label=release)](https://github.com/awbjcj/pantry-manager/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Pantry Manager 帮你记住家里有什么食材，哪些要先吃。把购物小票拍下来发给
Telegram 机器人，它会列出你买的食材，提醒你哪些快过期，还能帮你安排晚饭。

你可以和家人共用一份食材清单。机器人和 Mini App 支持英语、中文、法语和西班牙语。
AI 功能支持 Anthropic、OpenAI、Gemini 和 DeepSeek。付费套餐使用 Telegram Stars。

如果你自己运行 Pantry Manager，还可以接入 Slack 和 WhatsApp。它们共用食材清单和
家庭权限。要打开 Mini App 或用 Stars 付款，请使用 Telegram。
[配置消息连接](docs/messaging-connections.zh-CN.md)。

## 试用托管机器人

1. 在 Telegram 打开 [@foodie_manager_bot](https://t.me/foodie_manager_bot)，点**开始**。
2. 发一张购物小票的照片，或者直接说“买了牛奶和两个牛油果”。
3. 发 `/pantry` 看看食材清单。想用按钮和表单，就在机器人菜单里点**打开应用**。

免费套餐就能完成这些操作。你可以邀请家人共用清单。如果需要多扫几张小票、多用几次
AI 功能，或者让更多人加入，可以用 Telegram Stars 升级。[查看托管服务指南](docs/hosted-service.zh-CN.md)。

Mini App 的地址是 [pantry-manager-production.up.railway.app](https://pantry-manager-production.up.railway.app)。
请从机器人菜单进入，让 Telegram 确认你的身份。

## 工作原理

参阅[架构概览](docs/architecture.zh-CN.md)，了解聊天命令、Telegram Mini App、AI 服务商和数据存储如何配合。

1. **拍小票加食材。** 把购物小票拍下来发给机器人，记得拍到顶部的店名或标志。
   机器人会分开识别商店和食材，估算食材能放多久，再把小票和食材存到 SQLite。
2. **每天收到提醒。** 到了你选好的时间，机器人会告诉你哪些食材已经过期，哪些会在 7 天内过期。
   点按钮就能把食材标为已吃、已扔、已冷藏或已冷冻，也可以让机器人晚点提醒。
3. **查看食材。** 发 `/pantry`，或在 Mini App 点**查看食材**。你可以看完整清单、快到期的
   食材，或点开某样食材的卡片。也可以按小票、商店、类别或到期日查看，或一次更新多样食材。
4. **冷藏或冷冻。** 从放进冰箱或冷冻室那天起，机器人会重新估算食材能放多久。
   食材可以从原来的存放位置移到冷藏，再移到冷冻。机器人会参考保存过的估算、
   美国农业部（USDA）的食物保存表和网上资料。
5. **改保存时间。** 用 `/correct` 改正估算。核对后点**应用**，下次添加同名食材时可能用到这次的修正。
6. **手动加食材。** 手边没有小票，可以用 `/add`。机器人会先列出它听懂的食材，供你核对。
7. **用现有食材找食谱。** 发 `/cook`，机器人会优先用快过期的食材，也会参考你在
   `/prefs` 里写的饮食喜好。喜欢的食谱可以收藏，缺的食材可以加进购物清单。
8. **安排晚饭。** 用 `/plan 3` 到 `/plan 7` 安排接下来几天的晚饭。用 `/calendar` 保存日历文件。
   做完饭后告诉机器人，它会更新食材数量和 `/history` 里的做饭记录。
9. **直接和机器人说。** 可以说“买了牛奶和鸡蛋”“从购物清单拿掉牛奶”
   “把酸奶的到期日改成周五”或“三文鱼能放多久？”
10. **和家人一起用。** 发 `/invite` 邀请家人一起用食材清单、购物清单、额度和晚饭计划。
    托管模式下，户主可用 `/bind` 关联 Telegram 群聊。已关联的群聊不能改绑到其他家庭。
11. **用 Mini App 改设置。** 你可以查看已用次数，用 Telegram Stars 买家庭套餐或额外次数，
    也可以管理自动续费。
12. **选择 AI 付费方式。** 如果你负责运行机器人，可以用 API 密钥按次付费，也可以在不重启
    的情况下，把某项服务切换到已有的 Sub2API 订阅。

## 前置要求

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js 和 npm（仅原生构建 Mini App 时需要；Docker 已包含）
- 或者安装 Docker Desktop / Docker Engine 与 Compose
- Telegram 机器人令牌——通过 `@BotFather` 创建
- 至少一个能读取小票照片的 LLM 提供商 API 密钥：Anthropic、OpenAI 或 Gemini（DeepSeek 无法读取照片，不能作为唯一提供商）
- 你的 Telegram 用户 ID——可从 `@userinfobot` 获取

## 快速开始

```text
# 1. 将 .env.example 复制为 .env，并填写 Telegram 字段及一个
#    支持图像的提供商密钥。

# 2. 构建并启动完整服务栈。
docker compose up --build -d

# 3. 检查就绪状态并查看启动日志。
docker compose ps
docker compose logs -f pantry-manager
```

打开 <http://localhost:8000/healthz>。看到 `{"ok": true}` 后，用
`ALLOWED_TELEGRAM_USER_ID` 对应的账号给机器人发 `/start`。重启后，食材仍存在 Docker 数据卷里。

Compose 默认只给一个人用，并设置 `HOSTED_FEATURES_ENABLED=false`、
`OPEN_REGISTRATION=false` 和 `BILLING_ENABLED=false`。你可以扫小票、记食材、收提醒、找食谱、
安排晚饭和改个人设置。家庭邀请、公开注册、额度和付费套餐属于托管模式。

想在 Windows、macOS 或 Linux 上直接运行，或者为 Mini App 配置 HTTPS，请看[本地安装指南](docs/local-setup.zh-CN.md)。

### 行为说明

- `/correct <id> <自由文本>` 和 `/add <自由文本>` 使用配置的文本模型解析输入，并返回差异消息。点击**应用**提交，或点击**取消**放弃。提案在 10 分钟后失效。
- `/llm [anthropic|openai|gemini|deepseek]` 显示或修改每位用户的 LLM 提供商。DeepSeek 支持文字和搜索。小票照片独立使用 `INGEST_PROVIDER` 选定的服务商。
- 对食品库条目的任何修改（标记为已食用、已丢弃、已移除、延后提醒、已修正，或移至冷藏/冷冻）都会在同一事务中使该条目的待处理修正失效。
- `/stats` 报告过去 30 天的收据准确率、修正次数、浪费情况、预计节省金额、烹饪执行情况和 LLM 成本。
- `/lang [en|zh|fr|es]` 设置语言；每位家庭成员都可以单独选择。底层数据始终以英语保存，并在渲染消息时翻译。

## 版本标签与发布

生产提交在 CI 通过后自动生成 `主版本.次版本.修订版本` 标签，GitHub Release
每周集中发布。规则与历史版本说明见[版本标签与发布](docs/releases.zh-CN.md)。

## 测试

```bash
# 运行全部测试
uv run pytest

# 运行全部测试并报告最慢的准备、执行和清理阶段（与 CI 相同）
uv run pytest -q --durations=15

# 运行与 CI 相同的静态检查
uv run ruff check app tests bin migrations
uv run pyright app bin

# 审计 uv.lock 中锁定的运行时依赖
uv export --no-dev --no-emit-project --no-hashes --output-file requirements-audit.txt
uv run pip-audit --requirement requirements-audit.txt --strict --progress-spinner off
rm requirements-audit.txt

# 运行单个测试文件
uv run pytest tests/test_core_services.py

# 按名称运行单个测试
uv run pytest tests/test_core_services.py::test_shelf_life_defaults
```

仍会执行全部测试。数据库测试复用空白表结构，每个测试复制到自己的临时 SQLite
文件中，数据、连接、提交和回滚相互隔离；迁移测试仍从头执行真实的升级和降级。
测量结果和 fixture 使用说明见[测试性能](docs/testing-performance.md)。

## 部署到 Railway

托管项目由 [Railway IaC](.railway/README.md) 描述：服务连接
`awbjcj/pantry-manager` 的 `master` 分支，并将持久卷 `food-data`
挂载到 `/data`；现有变量值保留在 Railway 中。`master` 上的应用
提交会自动部署，基础设施变更则需要单独审查并应用 Railway 计划。
GitHub Actions 独立运行 CI 检查。

如需部署到其他 Railway 项目，请先调整 IaC 文件中的项目、服务、
仓库和区域，并在 Railway 中设置所需变量；导入的生产配置不能
直接作为新安装的模板。

容器运行 `bin/run.py`：先备份数据库、执行 Alembic 迁移、注册每位用户的摘要定时任务，然后启动长轮询。

如需回滚，请在 Railway 服务的 **Deployments** 页面恢复到此前成功的部署。此操作有意不降级 SQLite 迁移；如果迁移本身也需要回退，请单独恢复数据库备份。

## 机器人命令

| 命令 | 说明 |
| --- | --- |
| 发送照片 | 读小票，把识别到的食材加进清单 |
| `/add 2 lb chicken, dozen eggs` | 手动加食材，核对后再保存 |
| `/list` | 看看家里还有哪些食材 |
| `/list dairy` | 只看乳制品 |
| `/list week` | 显示 7 天内将过期的条目 |
| `/list expired` | 显示已经过期的条目 |
| `/pantry [digest\|<id>]` | 查看快过期的食材、完整清单，或打开单样食材的卡片 |
| `/correct <id> <自由文本>` | 说说要改哪里，保存前先核对 |
| `/delete <id>` | 移除加错的食材，保留以前存的保存时间 |
| `/digest_at 7` | 每天当地时间早上 7 点提醒（可选 0 到 23 点） |
| `/tz America/New_York` | 设置时区 |
| `/lang [en\|zh\|fr\|es]` | 显示或设置语言 |
| `/stats` | 显示食品库统计信息 |
| `/llm [anthropic\|openai\|gemini\|deepseek]` | 查看或更换 AI 服务 |
| `/prefs [句子]` | 查看或修改全家的饮食喜好 |
| `/cook` | 用家里已有的食材找食谱 |
| `/history` | 显示家庭已经烹饪的餐食 |
| `/plan [3-7]` | 创建 3–7 天晚餐计划（默认 5 天） |
| `/calendar` | 将当前晚餐计划导出为 `.ics` 日历文件 |
| `/shopping` | 看看要买什么。买到了就点一下。 |
| `/favorites` | 看看收藏的食谱。点开一道菜，就能看到再做一次需要什么。 |
| `/invite [family]` | 邀请一位成员加入家庭（使用 `family` 创建可重复使用的链接） |
| `/join <code>` | 加入邀请你的家庭 |
| `/bind` | （仅限户主）将当前托管群聊绑定到你的家庭 |
| `/household` | 列出家庭成员 |
| `/leave` | 离开家庭 |
| `/remove <id>` | （所有者）从家庭中移除成员 |
| `/quota` | 看看全家扫了多少张小票、用了多少次 AI |
| `/buy` | 用 Telegram Stars 买家庭套餐或额外次数 |
| `/billing` | 显示当前订阅状态 |
| `/help` | 显示所有命令 |

## 环境变量

| 变量 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | 是 | — | 从 `@BotFather` 获取的机器人令牌 |
| `ALLOWED_TELEGRAM_USER_ID` | 是 | — | 引导用户和默认运营者身份 |
| `OPEN_REGISTRATION` | 否 | `false` | 允许新的 Telegram 用户创建免费家庭；设为 false 时，现有成员和邀请仍可使用 |
| `HOSTED_FEATURES_ENABLED` | 否 | `false` | 启用仅供部署使用的多租户家庭、注册、额度/套餐界面和 Stars 计费；在本地运行时保持 false |
| `BILLING_ENABLED` | 否 | `false` | 强制执行额度并开放 Stars 结账；设为 false 时仍会记录用量 |
| `WEB_APP_URL` | 否 | — | Telegram Mini App 的公共 HTTPS 根 URL；设置后，启动时会安装机器人的**打开应用**菜单按钮 |
| `PORT` | 否 | `8000` | Mini App、API 和 `/healthz` 的 HTTP 端口 |
| `INGEST_PROVIDER` | 否 | 第一个已配置的提供商 | 固定用于收据导入的图像提供商，不受 `/llm` 影响；自动优先级为 Gemini、OpenAI、Anthropic |
| `OPERATOR_TELEGRAM_IDS` | 否 | `ALLOWED_TELEGRAM_USER_ID` | 以逗号分隔的运营者 Telegram ID |
| `OPERATOR_BOT_TOKEN` | 否 | — | 可选的独立运营机器人令牌 |
| `LLM_PROVIDER` | 否 | `anthropic` | 默认提供商：`anthropic`、`openai`、`gemini` 或 `deepseek`。每位用户可以通过 `/llm` 覆盖。DeepSeek 支持文字和搜索。小票照片需要配置支持图像的服务商 |
| `ANTHROPIC_API_KEY` | 使用 Anthropic 时 | — | Anthropic API 密钥 |
| `ANTHROPIC_MODEL` | 否 | `claude-sonnet-5-5` | 用于解析收据的 Claude 模型 |
| `ANTHROPIC_TEXT_MODEL` | 否 | `claude-haiku-5-5` | 用于 `/correct` 和 `/add` 提案的 Claude 模型 |
| `ANTHROPIC_SEARCH_MODEL` | 否 | `claude-sonnet-5-5` | 用于保存期网络搜索的 Claude 模型——**需要在 Anthropic 工作区启用网络搜索** |
| `OPENAI_API_KEY` | 使用 OpenAI 时 | — | OpenAI API 密钥 |
| `OPENAI_MODEL` | 否 | `gpt-6.1-terra` | 用于解析收据、菜谱及搜索的 OpenAI 模型 |
| `OPENAI_TEXT_MODEL` | 否 | `gpt-6-luna` | 用于 `/correct` 和 `/add` 提案的 OpenAI 模型 |
| `GEMINI_API_KEY` | 使用 Gemini 时 | — | Google Gemini API 密钥（原生 `google-genai` SDK） |
| `GEMINI_MODEL` | 否 | `gemini-4-hydrogen` | 用于解析收据的 Gemini 模型 |
| `GEMINI_TEXT_MODEL` | 否 | `gemini-3.5-flash-lite` | 用于 `/correct` 和 `/add` 提案的 Gemini 模型 |
| `DEEPSEEK_API_KEY` | 使用 DeepSeek 时 | — | DeepSeek API 密钥。DeepSeek 仍无法读取小票照片，但现在支持原生网络搜索 |
| `DEEPSEEK_MODEL` | 否 | `deepseek-v4-pro` | 用于文本和搜索任务的 DeepSeek 模型 |
| `DEEPSEEK_BASE_URL` | 否 | `https://api.deepseek.com` | DeepSeek API 根 URL（兼容 OpenAI） |
| `SUB2API_BASE_URL` | 否 | — | 共享回退 Sub2API 网关根地址；除 `ENV=dev` 中的回环 HTTP 外，必须使用 HTTPS |
| `SUB2API_ANTHROPIC_BASE_URL` | 否 | — | 可选的 Anthropic 专用 Sub2API 网关根地址（覆盖 `SUB2API_BASE_URL`） |
| `SUB2API_ANTHROPIC_TOKEN` | 否 | — | Anthropic 订阅路由令牌；设置后 Anthropic 默认使用订阅模式 |
| `SUB2API_OPENAI_BASE_URL` | 否 | — | 可选的 OpenAI 专用 Sub2API 网关根地址（覆盖 `SUB2API_BASE_URL`） |
| `SUB2API_OPENAI_TOKEN` | 否 | — | OpenAI 订阅路由令牌 |
| `SUB2API_GEMINI_BASE_URL` | 否 | — | 可选的 Gemini 专用 Sub2API 网关根地址（覆盖 `SUB2API_BASE_URL`） |
| `SUB2API_GEMINI_TOKEN` | 否 | — | Gemini 订阅路由令牌 |
| `SUB2API_DEEPSEEK_TOKEN` | 否 | — | DeepSeek 订阅路由令牌 |
| `SPOONACULAR_API_KEY` | 否 | — | 可选的 Spoonacular 密钥；未设置时，`/cook` 和 `/plan` 使用 TheMealDB 及配置的 LLM 菜谱源 |
| `COOK_COST_CEILING_MICROS` | 否 | `100000` | 每次 `/cook` 的 LLM 支出上限，单位为微美元（0.10 美元）；如果菜谱结果为空可提高 |
| `PLAN_COST_CEILING_MICROS` | 否 | `150000` | 每次 `/plan` 的 LLM 支出上限，单位为微美元（0.15 美元）；如果周计划结果为空可提高 |
| `DATABASE_PATH` | 否 | `./food.db` | SQLite 数据库文件路径 |
| `LOG_LEVEL` | 否 | `INFO` | 日志级别 |
| `ENV` | 否 | `dev` | 设置为 `prod` 时使用 JSON 结构化日志 |

截至 2026 年 11 月 27 日的默认模型与标准 API 价格（美元／百万 token）。[Astra 6.3](https://developers.openai.com/api/docs/models/gpt-6.3-astra) 于 12 月 12 日更新。

| 模型 | 用途 | 输入 | 输出 |
| --- | --- | ---: | ---: |
| `claude-sonnet-5-5` | Claude 收据、菜谱和搜索默认模型 | $2.00 | $10.00 |
| `claude-haiku-5-5` | Claude 文本默认模型（输入不超过 100K token） | $0.10 | $0.50 |
| `claude-haiku-5-5` | Claude 文本（输入超过 100K token） | $0.50 | $2.50 |
| `claude-opus-5-5` | 可选 Claude 模型 | $4.00 | $20.00 |
| `claude-fable-5-2` | 可选 Claude 模型 | $8.00 | $40.00 |
| `gpt-6.1-terra` | OpenAI 收据、菜谱和搜索默认模型 | $1.00 | $5.00 |
| `gpt-6-luna` | OpenAI 文本默认模型 | $0.10 | $0.50 |
| `gpt-6.2-sol` | 可选 OpenAI 模型 | $2.00 | $10.00 |
| `gpt-6.3-astra` | 可选 OpenAI 模型 | $8.00 | $40.00 |
| `gemini-4-hydrogen` | Gemini 收据、菜谱和搜索默认模型 | $1.50 | $7.50 |
| `gemini-3.5-flash-lite` | Gemini 文本默认模型 | $0.30 | $2.50 |
| `gemini-4-neon` | 可选 Gemini 模型 | $3.00 | $15.00 |
| `gemini-4-argon`, `gemini-4-carbon` | 可选 Gemini 模型 | $4.00 | $20.00 |
| `gemini-3.6-flash`, `gemini-3.8-flash` | 可选 Gemini 模型 | $1.50 | $7.50 |

表中为常规价格，缓存折扣和搜索费用另计。Gemini 4 Argon 和 Carbon 的优惠价格
为 $2/$10，截至 2026 年 11 月 30 日；Gemini 3.6 和 3.8 Flash 的优惠价格为 $0.75/$3.75，
截至 2026 年 12 月 31 日。OpenAI 输入超过 272K token 时，整个请求按长上下文价格计费。
参阅 [OpenAI 价格](https://developers.openai.com/api/docs/pricing)、
[Claude 价格](https://platform.claude.com/docs/en/about-claude/pricing)和
[Gemini 价格](https://aistudio.google.com/docs/pricing)。

通过相应的环境变量可更换模型。应用启动及构建 Agno agent 时会替换已知旧模型 ID。
具体对应关系见[模型替换表](app/model_policy.py)。使用 Sub2API 时，请为两个模型变量
填写网关分组支持的 ID。例如分组使用 Gemini 3.8 Flash 时，可将 `GEMINI_MODEL` 和
`GEMINI_TEXT_MODEL` 均设为 `gemini-3.8-flash`。自定义网关模型 ID 仍可配置，
历史用量和费用记录保持原样。

Stars 订阅每 30 天续费一次。家庭所有者可以在 Mini App 中取消续费；加量包会在当前额度周期结束时失效。完整的购买、验证、加量和取消流程请参阅 [`docs/telegram-subscriptions.zh-CN.md`](docs/telegram-subscriptions.zh-CN.md)。

## 项目文档

- [`docs/adr/`](docs/adr)——架构决策记录；ADR 0001 提供[简体中文版](docs/adr/0001-long-running-python-bot-process.zh-CN.md)
- [`docs/operations.zh-CN.md`](docs/operations.zh-CN.md)——在生产环境运行和守护机器人
- [`docs/local-setup.zh-CN.md`](docs/local-setup.zh-CN.md)——Windows、macOS 和 Linux 的原生及 Docker 安装指南
- [`docs/hosted-service.zh-CN.md`](docs/hosted-service.zh-CN.md)——在线机器人上手指南和推广文案
- [`docs/telegram-subscriptions.zh-CN.md`](docs/telegram-subscriptions.zh-CN.md)——Stars 订阅与加量包用户指南
- [`docs/superpowers/`](docs/superpowers)——按顺序保存每个已发布版本的英文规格和计划
- [`CONTEXT.zh-CN.md`](CONTEXT.zh-CN.md)——代码库使用的领域术语表（统一语言）
- [`CLAUDE.md`](CLAUDE.md) / [`AGENTS.md`](AGENTS.md)——供本仓库 AI 编码代理使用的英文架构与约定参考

## 参与贡献

这是一个由个人维护的项目，在构建和文档编写过程中大量使用 AI 编码代理。欢迎提交 Issue 和拉取请求；如果修改不只是小修复，请先创建 Issue 讨论。提交 PR 前请运行 `uv run pytest`、`uv run ruff check app tests bin migrations` 和 `uv run pyright app bin`；CI 会运行相同检查。

## 许可证

[MIT](LICENSE)
