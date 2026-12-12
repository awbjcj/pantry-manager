# Subscribe through Telegram

[English](telegram-subscriptions.md) | [简体中文](telegram-subscriptions.zh-CN.md)

You can pay with Telegram Stars for the Family plan or buy extra uses once.
Everyone in your household shares what you buy.

Subscriptions are available on the hosted bot. The version you run at home is
for one person. [Open @foodie_manager_bot](https://t.me/foodie_manager_bot).

## Subscribe in the chat

1. Open [@foodie_manager_bot](https://t.me/foodie_manager_bot) and send `/start`.
2. Send `/quota` to see how many receipt scans and AI actions your household has used.
3. Send `/buy`.
4. Tap **Family plan - 500 Stars**.
5. Check the amount on Telegram's payment screen and approve the charge that repeats every 30 days.
6. Wait for the bot to confirm your payment. Then send `/billing` to check your plan.

The Family plan renews every 30 days. Each time, your household gets 100 receipt
scans, 300 AI actions such as finding recipes, and room for up to 10 members.
Each household can have one active Family plan.

A recipe search, request for more recipes, meal plan or meal swap uses AI
actions only when it produces a usable result. A plan with at least one meal
counts as one plan. The number of actions depends on the task and provider.
Interpreting a free-text message is a separate action.

## Subscribe in the Mini App

If the bot has an **Open app** menu button:

1. Open it from the bot chat.
2. Select **Plans**.
3. Tap **Get Family plan**.
4. Check and approve the payment in Telegram.

After you pay, check **Home** for your plan and how much you've used.

## Buy a top-up

Run `/buy` or open **Plans**, then choose either:

- **+50 receipts** for 250 Stars.
- **+150 AI actions** for 250 Stars.

You pay for extra uses once. Use them before your household's current 30-day
period ends.

## Manage or cancel renewal

Only the household owner can cancel renewal in Pantry Manager:

1. Open the Mini App.
2. Select **Plans**, then **Manage plan**.
3. Select **Cancel renewal**.

This stops the next charge. Your household can still use Family until the
date shown. Send `/billing` to check.

## If checkout is unavailable

- The deployment owner turns on purchases with `BILLING_ENABLED=true`.
- Use the official Telegram app. Check that you have enough Stars and are
  still a member of the household when you pay.
- If someone in your household already bought the Family plan, send `/billing`
  to check it.
- If Telegram took your Stars and the bot hasn't confirmed, ask the bot team
  for help. Share the payment time and Telegram transaction details. Keep bot
  tokens and API keys private.
