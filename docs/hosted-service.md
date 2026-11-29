# Pantry Manager hosted service

[English](hosted-service.md) | [简体中文](hosted-service.zh-CN.md)

## Start now

Open [@foodie_manager_bot](https://t.me/foodie_manager_bot) in Telegram and tap
**Start**. You can use it from the chat right away.

Send a photo of your grocery receipt. The bot makes a food list you can share
with your household. It tells you what to use soon and helps you find recipes or
plan dinner with food you already have. Pick English, Chinese, French, or Spanish.

## Why use the hosted bot?

- Take a photo to add groceries in one go.
- Get a daily reminder. Tap to say you ate something, threw it away, put it in
  the fridge or freezer, or want a later reminder.
- Share a pantry, shopping list, food preferences, and meal plan with the people
  you live with.
- Tell the bot "bought milk and eggs" or "ate the yogurt." You can also ask
  "how long does salmon keep?"
- Ask for a recipe or plan 3 to 7 dinners. The bot tries to use food that
  will expire soon.
- See what you corrected, what went to waste, an estimate of what you saved,
  and which meals you cooked.
- Choose Anthropic, OpenAI, Gemini, or DeepSeek for the AI tasks each can do.
- Use the Telegram Mini App to change settings, see what you've used, pick a
  plan, or manage renewal.

## Quick onboarding

1. Open [@foodie_manager_bot](https://t.me/foodie_manager_bot) and send `/start`.
2. Send a clear photo of a grocery receipt or type `bought milk and two avocados`.
3. Send `/pantry` to check what was added. Send `/digest_at 8` for an 8 a.m.
   reminder in your time zone.
4. Tell the bot what you like to eat or need to avoid with `/prefs`. Then try
   `/cook` for a recipe or `/plan 5` for five dinners.
5. Send `/invite` to invite one person or `/invite family` to make a link
   several people can use.
6. Send `/quota` to see how many receipt scans and AI uses your household has.
   Send `/buy` to see the Family plan or buy extra uses once.

To use the Mini App, tap **Open app** in the bot menu so Telegram can confirm
who you are. The app runs at
[pantry-manager-production.up.railway.app](https://pantry-manager-production.up.railway.app).
The old Railway address still works for existing links.

The **Kitchen** tab described here is part of this version. It appears on the
hosted bot when this version goes live. [Learn how to use the Mini App](mini-app.md).

## Share-ready promotional copy

> Send Pantry Manager a photo of your shopping receipt in Telegram. It keeps
> a list of what you bought, tells you what to use soon, and helps you plan
> dinner with what you already have. Share the list with your household.
> Try it free at https://t.me/foodie_manager_bot

Short version

> Take a photo of your receipt. See what food to use first and what you could
> cook tonight. Try Pantry Manager in Telegram at https://t.me/foodie_manager_bot

## Plans

You can start for free. The Family plan costs 500 Telegram Stars every 30 days.
Your household gets 100 receipt scans, 300 AI actions such as finding recipes,
and room for up to 10 members. You can also buy extra receipt scans or AI
actions as a one-time purchase. [See how to buy or cancel](telegram-subscriptions.md).

## Service status

The hosted application runs on Railway. Its public health endpoint is
<https://pantry-manager-production.up.railway.app/healthz>.
