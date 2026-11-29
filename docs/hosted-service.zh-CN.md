# Pantry Manager 托管服务

[English](hosted-service.md) | [简体中文](hosted-service.zh-CN.md)

## 立即开始

在 Telegram 打开 [@foodie_manager_bot](https://t.me/foodie_manager_bot)，点**开始**就能在聊天里用。

把购物小票拍下来发给机器人，它会列出你买的食材。你可以把清单和家人共享。
机器人会提醒你哪些食材要先吃，也能用家里已有的食材帮你找食谱、安排晚饭。
可以选英语、中文、法语或西班牙语。

## 为什么使用托管机器人？

- 拍一张小票，一次加好几样食材。
- 每天收到提醒。点一下就能把食材标为已吃、已扔、已冷藏或已冷冻，也可以请机器人晚点提醒。
- 和家人一起用食材清单、购物清单、饮食喜好和吃饭计划。
- 直接说“买了牛奶和鸡蛋”或“吃完了酸奶”。也可以问“三文鱼能放多久？”
- 找一道菜的食谱，或安排 3 到 7 天的晚饭。机器人会先考虑快过期的食材。
- 看看你改过哪些记录、浪费了多少食材、估计省了多少钱、做过哪些菜。
- 根据要做的事选择 Anthropic、OpenAI、Gemini 或 DeepSeek。
- 在 Telegram Mini App 改设置、看已用次数、选套餐或管理续费。

## 快速上手

1. 打开 [@foodie_manager_bot](https://t.me/foodie_manager_bot)，发 `/start`。
2. 发一张清楚的购物小票照片，或者直接说 `买了牛奶和两个牛油果`。
3. 发 `/pantry` 看看加了哪些食材。发 `/digest_at 8`，把每日提醒设在当地时间早上 8 点。
4. 用 `/prefs` 告诉机器人你爱吃什么、有什么要忌口。再发 `/cook` 找食谱，或发 `/plan 5` 安排五天晚饭。
5. 发 `/invite` 邀请一个人，或发 `/invite family` 生成一个多人可用的链接。
6. 发 `/quota` 看全家用掉了多少次。发 `/buy` 可以查看家庭套餐，或一次性加买一些次数。

从机器人菜单点**打开应用**，让 Telegram 确认你的身份。Mini App 的地址是
[pantry-manager-production.up.railway.app](https://pantry-manager-production.up.railway.app)。
以前分享的 Railway 链接也能继续用。

托管机器人部署这个版本后，就能在 Mini App 使用**厨房**。[查看 Mini App 操作指南](mini-app.zh-CN.md)。

## 可直接分享的推广文案

> 把购物小票拍下来，在 Telegram 发给 Pantry Manager。它帮你记住买了什么、哪些要先吃，
> 还会用家里已有的食材帮你安排晚饭。清单也可以和家人共用。免费试用：https://t.me/foodie_manager_bot

简短版

> 拍张购物小票，看看哪些食材要先吃、今晚能做什么。在 Telegram 试用 Pantry Manager：https://t.me/foodie_manager_bot

## 套餐

可以先免费用。家庭套餐每 30 天自动续费 500 Telegram Stars。每期可以扫 100 张小票、用 300 次
AI 功能（比如找食谱），最多可加 10 位家庭成员。也可以一次性多买一些扫小票或使用 AI 的次数。
[查看购买和取消步骤](telegram-subscriptions.zh-CN.md)。

## 服务状态

托管应用运行在 Railway 上。公共健康检查端点为 <https://pantry-manager-production.up.railway.app/healthz>。
