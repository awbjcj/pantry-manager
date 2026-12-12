# 部署级消息连接

[English](messaging-connections.md) | [简体中文](messaging-connections.zh-CN.md)

[架构概览](architecture.zh-CN.md)

如果你负责运行 Pantry Manager，可以到 `/admin/connections` 连接 Telegram、Slack 或 WhatsApp。
机器人密钥由你填写一次，家人就可以用这个连接。每个人要通过邀请加入家庭，或把已有账号关联过来。
家庭角色、访问权限、使用额度和语言设置都跟着各自的账号。

部署时配置 `PUBLIC_BASE_URL`（公网 HTTPS 地址）、`CONNECTION_ADMIN_TOKEN`
（至少 32 字符的随机管理令牌）和 `CONNECTION_SECRET_KEY`（Fernet 密钥）。
生成命令见 [.env.example](../.env.example)。将密钥保存在部署平台的密钥设置中，并与数据库备份一同妥善保管。
直接更换加密密钥会使已有凭据无法解密；更换管理令牌会使现有管理会话失效。

运行 `uv run python bin/run.py` 后，打开管理页面，用部署者令牌登录。
即使还没设置 Telegram 或 AI 服务密钥，也能先打开配置页面。要用食材功能，请填好 AI 服务密钥并重启。
未配置环境变量中的 Telegram 机器人时，`ALLOWED_TELEGRAM_USER_ID` 可设为 `0`。

1. 选一个聊天应用，填入它的密钥和用来设置的账号 ID。点 **Add connection**。
2. 点 **Setup instructions**，按卡片里的说明配置 Slack OAuth 或 WhatsApp webhook。
3. 点 **Check credentials**，再用刚填的账号给机器人发一条私聊消息。
4. 点 **Refresh status**，再点 **Enable**。给机器人发 `start` 开始使用。
5. 想在哪个聊天收每日提醒，就在哪儿发 `reminders on`。提醒会改发到这里。

Telegram 新连接使用轮询；同一令牌不能由多个进程同时轮询，也不能保留旧 webhook。
原有环境变量配置会导入为 `legacy-telegram`，令牌仍只保存在环境中。
原有 Telegram 命令、小程序和 Stars 付款保持兼容。

Slack 使用工作区应用。配置页面提供 manifest、回调 URL 和安装入口。
私聊可直接发送命令；频道中使用 `/food pantry` 等命令。
家庭所有者可通过 `/food bind` 绑定共享会话，其他成员仍需加入同一家庭。重复绑定会保留原关联，不能改绑到其他家庭。

WhatsApp 使用 Meta 官方 Cloud API，需要符合要求的企业账号、业务电话号码、系统用户令牌、
应用密钥和明确选择的受支持 Graph API 版本。企业资格、权限及模板审批需在 Meta 平台完成。
24 小时客服窗口之外的提醒必须使用已批准的对应语言模板，正文包含一个 `{{1}}` 参数表示即将到期的食材数量；
可以包含静态页脚，不支持页眉或按钮。缺少模板时会跳过发送。用户仍需主动发送 `reminders on` 开启提醒。

想在另一个聊天应用里用同一个账号，先在原来的聊天发 `link`。在新聊天发 `link CODE`，
再回原来的聊天发 `confirm_link CODE`。请先关联，再在新聊天里创建家庭。验证码 10 分钟后失效。
如果新聊天已经属于另一个账号，系统无法自动合并。离开家庭或被移除后，你关联的所有聊天都会失去这个家庭的访问权限。

管理页面用英语。聊天里的机器人和入门提示支持英语、中文、法语和西班牙语。
小程序登录和 Stars 付款仍依赖环境变量配置的 Telegram 连接。

入站事件先持久化，再处理业务逻辑；出站消息进入持久化队列。
限流和明确的临时故障会有限重试。发送超时、部分发送成功或外部调用期间重启后，
结果可能未知，此时不会自动重试，以免重复付费调用或重复发消息。
提供商接受请求不代表用户设备已收到消息。当前仅支持单进程、单副本部署。

迁移保留旧 Telegram 用户的内部数值 ID，新用户使用独立生成的内部 ID，
不会给 Slack 或 WhatsApp 用户伪造 Telegram ID。历史账单保持不变。
配置托管连接或写入新的消息数据后，回滚需要同时恢复数据库和旧应用。即使还没收发过消息，降级保护也会阻止丢弃托管连接。

本次验证使用本地测试和提供商模拟响应，未连接真实 Slack 工作区或 WhatsApp 企业号码。
完整配置步骤、API 契约和恢复说明见 [英文运维指南](messaging-connections.md)。
