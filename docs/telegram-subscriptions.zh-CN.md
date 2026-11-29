# 通过 Telegram 订阅

[English](telegram-subscriptions.md) | [简体中文](telegram-subscriptions.zh-CN.md)

家庭套餐和额外次数都用 Telegram Stars 付款。买到的次数全家一起用。

托管版机器人可以订阅。自己在电脑上运行的版本只给一个人用。[打开 @foodie_manager_bot](https://t.me/foodie_manager_bot)。

## 在聊天中订阅

1. 打开 [@foodie_manager_bot](https://t.me/foodie_manager_bot) 并发送 `/start`。
2. 发 `/quota` 看看全家扫了多少张小票，用了多少次 AI 功能。
3. 发送 `/buy`。
4. 点击**家庭套餐 - 500 Stars**。
5. 在 Telegram 付款页面核对金额，再确认每 30 天扣一次 Stars。
6. 等机器人确认付款后，发 `/billing` 看看套餐是否生效。

家庭套餐每 30 天续费一次。每期可以扫 100 张小票、用 300 次 AI 功能（比如找食谱），最多可加 10 位家庭成员。一个家庭一次只能开一个家庭套餐。

## 在 Mini App 中订阅

如果机器人菜单中有**打开应用**按钮：

1. 在聊天里点**打开应用**。
2. 点**套餐**。
3. 点**购买家庭套餐**。
4. 在 Telegram 核对金额并确认付款。

付完后，到**首页**看当前套餐和已用次数。

## 购买加量包

运行 `/buy` 或打开**套餐**，然后选择：

- **+50 张收据**，250 Stars。
- **+150 次 AI 操作**，250 Stars。

额外次数只付一次钱。请在本期 30 天结束前用完。

## 管理或取消续费

只有户主可以在 Pantry Manager 里取消续费。

1. 打开 Mini App。
2. 选择**套餐**，然后选择**管理套餐**。
3. 选择**取消续费**。

取消后，下次就不会扣款。全家可以继续用到页面显示的日期。发 `/billing` 可以查看状态。

## 无法结账时

- 运行服务的人要用 `BILLING_ENABLED=true` 打开购买功能。
- 请在 Telegram 官方应用里付款。先确认 Stars 够用，付款时你也要仍是家庭成员。
- 如果家人已经买了家庭套餐，发 `/billing` 就能查看。
- 如果 Telegram 已扣 Stars，机器人还没确认，请找机器人管理员。告诉他们付款时间和 Telegram 交易详情。机器人令牌和 API 密钥要自己保管。
