# Pantry Manager 如何运行

[English](architecture.md) | [简体中文](architecture.zh-CN.md)

![Pantry Manager 架构](diagrams/pantry-architecture.zh-CN.svg)

[交互图与源码链接](diagrams/pantry-architecture.zh-CN.interactive.html)。在 GitHub 上请下载 HTML，再用浏览器打开。图中的内容为中文，查看器控件使用英文。

## 聊天与 Mini App

- 用环境变量配置的 Telegram 机器人通过轮询收取消息。共享的 Telegram、Slack 和 WhatsApp 连接接收平台回调，并通过 SQLite 中的发送队列投递回复和提醒。每个已关联的身份沿用所属账户的家庭权限、用量限制、语言和提醒设置。[消息连接指南](messaging-connections.zh-CN.md)
- Telegram Mini App 验证 Telegram 签名的启动数据，再执行与机器人共用的食材管理操作。后台任务和结果卡片保存在运行中的应用进程内。已保存的食材、计划、设置和账单记录保存在 SQLite 中。[Mini App 操作指南](mini-app.zh-CN.md)
- 后台食谱任务开始执行时和展示结果前，都会重新检查发起者在原家庭中的成员身份。[食谱处理代码](../app/handlers/cook.py#L204)

## AI 与存储

- 小票照片使用 `INGEST_PROVIDER` 指定的服务商。留空时，应用依次查找已配置的 Gemini、OpenAI 和 Anthropic，使用第一个支持图像的服务商。`/llm` 用于选择文字录入等任务的服务商。DeepSeek 支持文字和搜索。[服务商设置](../app/settings.py#L260) · [客户端选择](../app/client_set.py#L107)
- 服务商可以通过直连 API 或 Sub2API 网关调用。要使用网关，请设置 `SUB2API_BASE_URL` 和对应服务商的 `SUB2API_*_TOKEN`。配置了网关凭据的服务商默认走网关。[凭据选择](../app/settings.py#L186)
- 应用把食材及计算出的到期日保存到家庭食材清单，并按用户设置的时区、时间和目标位置发送提醒。[小票导入](../app/ingest_service.py#L83) · [提醒投递](messaging-connections.zh-CN.md)
