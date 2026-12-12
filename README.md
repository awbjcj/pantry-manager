# Pantry Manager

[English](README.md) | [简体中文](README.zh-CN.md)

[![CI/CD](https://github.com/awbjcj/pantry-manager/actions/workflows/ci.yml/badge.svg)](https://github.com/awbjcj/pantry-manager/actions/workflows/ci.yml)
[![Version](https://img.shields.io/github/v/tag/awbjcj/pantry-manager?sort=semver&label=version)](https://github.com/awbjcj/pantry-manager/tags)
[![Release](https://img.shields.io/github/v/release/awbjcj/pantry-manager?label=release)](https://github.com/awbjcj/pantry-manager/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Pantry Manager helps you remember what food you have and what to use first.
Send the Telegram bot a photo of your grocery receipt. It makes a food list,
reminds you what will expire soon, and helps you plan dinner.

You can share the list with your household. The bot and Mini App work in
English, Chinese, French, and Spanish. They support Anthropic, OpenAI, Gemini,
and DeepSeek for AI tasks. Paid plans use Telegram Stars.

If you run Pantry Manager yourself, you can also connect Slack and WhatsApp.
They use the same food list and household access rules. Use Telegram for the
Mini App and Stars payments. [Set up messaging connections](docs/messaging-connections.md).

## Try the hosted bot

1. Open [@foodie_manager_bot](https://t.me/foodie_manager_bot) in Telegram and
   tap **Start**.
2. Send a photo of a grocery receipt. Or type "bought milk and two avocados."
3. Send `/pantry` to check your food list. Tap **Open app** in the bot menu to
   use buttons and forms.

You can do this on the free plan. Invite people to share your pantry, or pay
with Telegram Stars if your household needs more receipt scans, AI uses,
or room for more members. [Read the hosted bot guide](docs/hosted-service.md).

The Mini App lives at
[pantry-manager-production.up.railway.app](https://pantry-manager-production.up.railway.app).
Open it from the bot menu so Telegram can confirm who you are.

## How it works

See the [architecture overview](docs/architecture.md) for how chat commands,
the Telegram Mini App, AI providers, and storage fit together.

1. **Add food from a photo.** Send a photo of a grocery receipt. Include the
   store name or logo at the top. The bot reads the store and food names
   separately, guesses how long each food will keep, and saves the receipt and
   foods in SQLite.
2. **Get a daily reminder.** At the time you choose, the bot lists food that
   has already expired or will expire in the next 7 days. Tap a button to say
   you ate it, threw it away, put it in the fridge or freezer, or want a later reminder.
3. **Look through your pantry.** Send `/pantry` or tap **Open pantry** in the
   Mini App. View the whole list or open one food card. Choose **Receipt**,
   **Store**, **Category**, or **Expiry** to group the list. `/pantry store`
   puts groceries from the same store together across receipts. Older receipts
   without a store name and food you added by hand appear under **Unknown store**.

   To change several foods at once, tap **Select items**. Pick foods one by
   one or tap **Select this page**. Then tap **Ate**, **Tossed**, or
   **Remove** and confirm. You can pick up to 100 foods across pages. Your
   selection lasts 30 minutes. The bot skips foods already changed elsewhere
   and leaves the rest of your pantry alone. Send `/pantry batch` to go
   straight to selection, even for a list too long to send in one message.
4. **Put food in the fridge or freezer.** The bot starts a new estimate from
   the day you move the food. You can move it from its original spot to the
   fridge, then to the freezer. The bot uses saved estimates, a USDA food
   storage table, and web search to find how long it may keep.
5. **Fix an estimate.** Use `/correct` and tap **Apply** after you check the
   change. The bot can use the new estimate the next time you add the same food.
6. **Add food by hand.** Use `/add` if you have no receipt. Check the list
   the bot suggests before saving it.
7. **Find recipes.** Send `/cook` for a recipe that uses what you have. The
   bot looks at what needs using soon and what you told it in `/prefs`.
   Save recipes you like and add missing ingredients to the shopping list.
8. **Plan dinner.** Send `/plan 3` through `/plan 7` to plan several days.
   Use `/calendar` to save the plan as a calendar file. Tell the bot when you
   cook a meal so it can update your pantry and `/history`.
9. **Talk to the bot.** Try "bought milk and eggs," "remove milk from my
   shopping list," "correct yogurt to expire Friday," or "how long does
   salmon keep?"
10. **Share with your household.** Send `/invite` to share your pantry,
    shopping list, limits, and plans. On the hosted bot, the household owner
    can use `/bind` to connect a Telegram group. A connected group cannot
    switch households.
11. **Use the Mini App.** Change your settings, see what you've used, or buy
    the Family plan or extra uses with Telegram Stars. You can manage renewal
    here too.
12. **Choose how AI requests are paid for.** If you run the bot, you can pay
    per use with API keys or switch a provider to an existing Sub2API
    subscription while the bot is running.

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js and npm (only needed for a native Mini App build; Docker includes it)
- Or Docker Desktop / Docker Engine with Compose
- A Telegram bot token — create one via `@BotFather`
- An API key for at least one LLM provider capable of reading receipt photos: Anthropic, OpenAI, or Gemini (DeepSeek can't read photos and can't be the sole provider)
- Your Telegram user ID — get it from `@userinfobot`

## Quick start

```text
# 1. Copy .env.example to .env and fill in the Telegram fields plus one
#    image-capable provider key.

# 2. Build and start the complete stack.
docker compose up --build -d

# 3. Check readiness and follow startup logs.
docker compose ps
docker compose logs -f pantry-manager
```

Open <http://localhost:8000/healthz>. When you see `{"ok": true}`, open
Telegram and send `/start` from the account in `ALLOWED_TELEGRAM_USER_ID`.
Your pantry stays in the Docker volume when you restart.

Compose runs the bot for one person. It sets `HOSTED_FEATURES_ENABLED=false`,
`OPEN_REGISTRATION=false`, and `BILLING_ENABLED=false`. You get food tracking,
receipt scans, reminders, recipes, meal plans, and personal settings. Household
invites, public sign-ups, usage limits, and paid plans are for hosted mode.

For Windows, macOS, or Linux setup without Compose, or for help setting up
HTTPS for the Mini App, see [local setup](docs/local-setup.md).

### Behavior notes

- Tell the bot what to change with `/correct <id> <free text>` or what to add
  with `/add <free text>`. Check what it understood. Tap **Apply** to save it
  or **Cancel** to close it. You have 10 minutes to decide.
- Use `/llm [anthropic|openai|gemini|deepseek]` to see or change your AI
  service for supported tasks. DeepSeek can search the web. Receipt photos
  use the image-capable provider set by `INGEST_PROVIDER`.
- If you update a food while a fix is waiting, the old proposed fix expires.
  This includes moving the food, changing its reminder, or marking it eaten,
  thrown out, or removed.
- Use `/stats` to see the last 30 days of receipt accuracy, fixes, food waste,
  estimated savings, meals cooked, and AI costs.
- Use `/lang [en|zh|fr|es]` to choose your language. Each person can pick
  their own. The bot saves names in English and shows names, units, and details
  in the chosen language. It asks for all four versions of food names when it
  reads a receipt and saves them for later. Receipt cards in the Mini App can
  switch languages without scanning the receipt again.

## Versions and releases

Production commits receive automatic `major.minor.patch` version tags after CI
passes. GitHub releases are batched weekly; see [versions and releases](docs/releases.md).

## Tests

```bash
# Run all tests
uv run pytest

# Run all tests and report slow setup/call/teardown phases (same command as CI)
uv run pytest -q --durations=15

# Run the same static checks used by CI
uv run ruff check app tests bin migrations
uv run pyright app bin

# Audit runtime dependencies pinned in uv.lock
uv export --no-dev --no-emit-project --no-hashes --output-file requirements-audit.txt
uv run pip-audit --requirement requirements-audit.txt --strict --progress-spinner off
rm requirements-audit.txt

# Run a single test file
uv run pytest tests/test_core_services.py

# Run a single test by name
uv run pytest tests/test_core_services.py::test_shelf_life_defaults
```

Every test still runs. Database-heavy tests copy an empty schema into their own
temporary SQLite file; data, connections, commits, and rollbacks stay isolated.
Migration tests continue to run real upgrades and downgrades from scratch. See
[test performance](docs/testing-performance.md) for measurements and fixture guidance.

## Deploy to Railway

The hosted project is described by [Railway IaC](.railway/README.md): it
connects `awbjcj/pantry-manager` on `master`, mounts `food-data` at `/data`,
and keeps existing variable values in Railway. Application commits on
`master` deploy automatically; infrastructure changes require a separate
reviewed Railway plan and apply. GitHub Actions runs independent CI checks.

For another Railway project, adapt the project, service, repository and region
in the IaC file and provide its required variables in Railway; the imported
production configuration is not a turnkey template for a new installation.

The container runs `bin/run.py` which backs up the database, runs Alembic migrations, registers per-user digest cron jobs, then starts long-polling.

For a rollback, use the Railway service's **Deployments** view to restore a
previous successful deployment. This intentionally does not downgrade SQLite
migrations; restore a database backup separately if a migration itself must be
reverted.

## Bot commands

| Command                                      | Description                                                                       |
| -------------------------------------------- | --------------------------------------------------------------------------------- |
| Send a photo                                 | Read a grocery receipt and add the food it finds                                            |
| `/add 2 lb chicken, dozen eggs`              | Show what the bot would add. Check it before saving.                                            |
| `/list`                                      | See what food you still have                                                      |
| `/list dairy`                                | Show only dairy                                                                |
| `/list week`                                 | Show items expiring within 7 days                                                 |
| `/list expired`                              | Show already-expired items                                                        |
| `/pantry [receipt\|store\|category\|expires\|batch\|digest\|<id>]` | Open the pantry, group food by store, or update several foods at once |
| `/correct <id> <free text>`                  | Tell the bot what to fix and check the proposed change                                             |
| `/delete <id>`                               | Remove a mistake or duplicate. Saved estimates stay the same.                    |
| `/digest_at 7`                               | Get your daily reminder at 7 a.m. (choose any hour from 0 to 23)                               |
| `/tz America/New_York`                       | Set your timezone                                                                 |
| `/lang [en\|zh\|fr\|es]`                     | Show or set your language                                                         |
| `/stats`                                     | Show pantry statistics                                                            |
| `/llm [anthropic\|openai\|gemini\|deepseek]` | See or change your AI service                                                   |
| `/prefs [sentence]`                          | See what you and your household tend to eat, or change the household’s food preferences |
| `/cook`                                      | Find a recipe that uses food you already have                                               |
| `/history`                                   | Show meals your household cooked                                                  |
| `/plan [3-7]`                                | Create a 3–7 day dinner plan (default 5 days)                                     |
| `/calendar`                                  | Export the active dinner plan as an `.ics` calendar file                          |
| `/shopping`                                  | See what to buy. Tap an item when you buy it.                                    |
| `/favorites`                                 | See saved recipes. Tap one to check what you need to make it again.                    |
| `/invite [family]`                           | Invite one person (or `family` for a reusable link) to your household             |
| `/join <code>`                               | Join a household you were invited to                                              |
| `/bind`                                      | (owner) Connect this Telegram group to your household on the hosted bot            |
| `/household`                                 | List household members                                                            |
| `/leave`                                     | Leave your household                                                              |
| `/remove <id>`                               | (owner) Remove a member from your household                                       |
| `/quota`                                     | See how many receipt scans and AI actions your household has used                                 |
| `/buy`                                       | Use Telegram Stars to buy the Family plan or extra uses                         |
| `/billing`                                   | Show the current subscription status                                              |
| `/help`                                      | Show all commands                                                                 |

### Learned food preferences

`/prefs` (also available in the Mini App) shows your personal food preferences
and the household's pooled preferences alongside the explicit dietary profile.
Personal history uses the member who marks an item eaten or tossed; it does not
infer who physically ate it. Individual actions, batch updates, and cooked-meal
confirmations all contribute automatically.

Food eaten strictly before expiry gets a positive signal equal to the fraction
of its shelf life remaining: eating with 80% remaining is a stronger like than
eating with 20% remaining. Tossing strictly before expiry contributes -1.
Actions on or after expiry, removals, and invalid date ranges are neutral.
Fridge/frozen items use the date they entered their current storage state.
Each food's score is the sum of signals divided by the number of non-neutral
signals plus two neutral prior observations, so repeated history strengthens
the evidence while mixed likes/dislikes offset each other.

Household preferences softly influence `/cook` and `/plan` ranking and recipe
prompts; they never become dietary exclusions. Profiles rebuild from persistent
outcome snapshots, preserving the expiry known when the action happened. Older
eaten/tossed records have no action date or actor and remain unscored rather than
inventing those facts. The new history starts after migration `0023_pantry_outcome`.

## Environment variables

| Variable                   | Required             | Default                     | Description                                                                                                                                                                                  |
| -------------------------- | -------------------- | --------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TELEGRAM_BOT_TOKEN`       | Yes                  | —                           | Bot token from `@BotFather`                                                                                                                                                                  |
| `ALLOWED_TELEGRAM_USER_ID` | Yes                  | —                           | Bootstrap and default operator identity                                                                                                                                                      |
| `OPEN_REGISTRATION`        | No                   | `false`                     | Allow new Telegram users to provision free households; existing members and invites still work when false                                                                                    |
| `HOSTED_FEATURES_ENABLED`  | No                   | `false`                     | Enables deployment-only multi-tenant households, registration, quota/plan surfaces, and Stars billing; keep false for localhost                                                             |
| `BILLING_ENABLED`          | No                   | `false`                     | Enforce quota and expose Stars checkout; usage is still recorded when false                                                                                                                  |
| `WEB_APP_URL`              | No                   | —                           | Public HTTPS root URL for the Telegram Mini App; when set, startup installs the bot's **Open app** menu button                                                                              |
| `PORT`                     | No                   | `8000`                      | HTTP port for the Mini App, API, and `/healthz`                                                                                                                                              |
| `INGEST_PROVIDER`          | No                   | first configured            | Image-capable provider pinned for receipt ingest, independent of `/llm`; automatic preference is Gemini, then OpenAI, then Anthropic                                                        |
| `OPERATOR_TELEGRAM_IDS`    | No                   | `ALLOWED_TELEGRAM_USER_ID`  | Comma-separated IDs allowed to use the private operator bot; admin authority is deployment-controlled, not a customer role                                                                 |
| `OPERATOR_BOT_TOKEN`       | No                   | —                           | Token for the optional, separate operator bot                                                                                                                                                |
| `LLM_PROVIDER`             | No                   | `anthropic`                 | Default provider: `anthropic`, `openai`, `gemini`, or `deepseek`. Each user can override with `/llm`. DeepSeek handles text and search. Configure an image-capable provider for receipt photos |
| `ANTHROPIC_API_KEY`        | When using anthropic | —                           | Anthropic API key                                                                                                                                                                            |
| `ANTHROPIC_MODEL`          | No                   | `claude-sonnet-5-5`         | Claude model to use for receipt parsing                                                                                                                                                      |
| `ANTHROPIC_TEXT_MODEL`     | No                   | `claude-haiku-5-5`         | Claude model to use for `/correct` and `/add` proposals                                                                                                                                      |
| `ANTHROPIC_SEARCH_MODEL`   | No                   | `claude-sonnet-5-5`         | Claude model used for shelf-life web search — **requires web search enabled on the Anthropic workspace**                                                                                     |
| `OPENAI_API_KEY`           | When using openai    | —                           | OpenAI API key                                                                                                                                                                               |
| `OPENAI_MODEL`             | No                   | `gpt-6.1-terra`             | OpenAI model to use for receipt parsing, cook, and search                                                                                                                                     |
| `OPENAI_TEXT_MODEL`        | No                   | `gpt-6-luna`                | OpenAI model to use for `/correct` and `/add` proposals                                                                                                                                      |
| `GEMINI_API_KEY`           | When using gemini    | —                           | Google Gemini API key (native `google-genai` SDK)                                                                                                                                            |
| `GEMINI_MODEL`             | No                   | `gemini-4-hydrogen`          | Gemini model to use for receipt parsing                                                                                                                                                      |
| `GEMINI_TEXT_MODEL`        | No                   | `gemini-3.5-flash-lite`          | Gemini model to use for `/correct` and `/add` proposals                                                                                                                                      |
| `DEEPSEEK_API_KEY`         | When using deepseek  | —                           | DeepSeek API key for text and standalone web search; receipt photos use another provider                                                                                                    |
| `DEEPSEEK_MODEL`           | No                   | `deepseek-v4-pro`           | DeepSeek model for text and search tasks: V4 Pro (`deepseek-v4-pro`) or V4.1 Flash (`deepseek-flash`)                                                                            |
| `DEEPSEEK_BASE_URL`        | No                   | `https://api.deepseek.com`  | DeepSeek API base URL (OpenAI-compatible)                                                                                                                                                    |
| `SUB2API_BASE_URL`         | No                   | —                           | Shared fallback Sub2API gateway root; HTTPS required except for loopback HTTP in `ENV=dev`                                                                                                  |
| `SUB2API_ANTHROPIC_BASE_URL` | No                 | —                           | Optional Anthropic-specific Sub2API gateway root (overrides `SUB2API_BASE_URL`)                                                                                                             |
| `SUB2API_ANTHROPIC_TOKEN`  | No                   | —                           | Anthropic subscription-routing token; makes subscription mode the default for Anthropic                                                                                                     |
| `SUB2API_OPENAI_BASE_URL`  | No                   | —                           | Optional OpenAI-specific Sub2API gateway root (overrides `SUB2API_BASE_URL`)                                                                                                                |
| `SUB2API_OPENAI_TOKEN`     | No                   | —                           | OpenAI subscription-routing token                                                                                                                                                            |
| `SUB2API_GEMINI_BASE_URL`  | No                   | —                           | Optional Gemini-specific Sub2API gateway root (overrides `SUB2API_BASE_URL`)                                                                                                                |
| `SUB2API_GEMINI_TOKEN`     | No                   | —                           | Gemini subscription-routing token                                                                                                                                                            |
| `SUB2API_DEEPSEEK_TOKEN`   | No                   | —                           | DeepSeek subscription-routing token                                                                                                                                                          |
| `SPOONACULAR_API_KEY`      | No                   | —                           | Optional Spoonacular key; `/cook` and `/plan` otherwise use TheMealDB plus the configured LLM recipe source                                                                                   |
| `COOK_COST_CEILING_MICROS` | No                   | `100000`                    | Per-`/cook` LLM spend ceiling in micro-USD ($0.10); raise if recipes come back empty                                                                                                         |
| `PLAN_COST_CEILING_MICROS` | No                   | `150000`                    | Per-`/plan` LLM spend ceiling in micro-USD ($0.15); raise if week plans come back empty                                                                                                      |
| `DATABASE_PATH`            | No                   | `./food.db`                 | Path to the SQLite database file                                                                                                                                                             |
| `LOG_LEVEL`                | No                   | `INFO`                      | Logging level                                                                                                                                                                                |
| `ENV`                      | No                   | `dev`                       | Set to `prod` for JSON-structured logs                                                                                                                                                       |

Model defaults and Standard API token prices, in USD per million tokens,
as of November 27, 2026, with [Astra 6.3](https://developers.openai.com/api/docs/models/gpt-6.3-astra) updated December 12.

| Model | Use | Input | Output |
| --- | --- | ---: | ---: |
| `claude-sonnet-5-5` | Default for Claude receipts, recipes, and search | $2.00 | $10.00 |
| `claude-haiku-5-5` | Default for Claude text (up to 100K input tokens) | $0.10 | $0.50 |
| `claude-haiku-5-5` | Claude text (over 100K input tokens) | $0.50 | $2.50 |
| `claude-opus-5-5` | Claude override | $4.00 | $20.00 |
| `claude-fable-5-2` | Claude override | $8.00 | $40.00 |
| `gpt-6.1-terra` | Default for OpenAI receipts, recipes, and search | $1.00 | $5.00 |
| `gpt-6-luna` | Default for OpenAI text | $0.10 | $0.50 |
| `gpt-6.2-sol` | OpenAI override | $2.00 | $10.00 |
| `gpt-6.3-astra` | OpenAI override | $8.00 | $40.00 |
| `gemini-4-hydrogen` | Default for Gemini receipts, recipes, and search | $1.50 | $7.50 |
| `gemini-3.5-flash-lite` | Default for Gemini text | $0.30 | $2.50 |
| `gemini-4-neon` | Gemini override | $3.00 | $15.00 |
| `gemini-4-argon`, `gemini-4-carbon` | Gemini overrides | $4.00 | $20.00 |
| `gemini-3.6-flash`, `gemini-3.8-flash` | Gemini overrides | $1.50 | $7.50 |

The table shows regular token rates before cache discounts or search fees.
Gemini 4 Argon and Carbon cost $2/$10 through November 30, 2026.
Gemini 3.6 and 3.8 Flash cost $0.75/$3.75 through December 31, 2026.
OpenAI prompts above 272K input tokens use the long-context rates for the full
request. See [OpenAI pricing](https://developers.openai.com/api/docs/pricing),
[Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing), and
[Gemini pricing](https://aistudio.google.com/docs/pricing).

Set the corresponding model environment variable to select an override.
Food Manager remaps known older model IDs at startup and when building Agno
agents. See [the replacement map](app/model_policy.py). For Sub2API, set
both model variables to IDs your group actually serves. For example, if
your Gemini group still serves 3.8 Flash, set both `GEMINI_MODEL` and
`GEMINI_TEXT_MODEL` to `gemini-3.8-flash`. Custom gateway model IDs remain
configurable. Historical usage and cost records are preserved.

DeepSeek pricing (checked October 18, 2026, USD per million tokens):

| Model | Cache hit, off-peak / peak | Cache miss, off-peak / peak | Output, off-peak / peak |
| --- | ---: | ---: | ---: |
| `deepseek-flash` | $0.003 / $0.006 | $0.15 / $0.30 | $0.60 / $1.20 |
| `deepseek-v4-pro` | $0.022 / $0.044 | $0.66 / $1.32 | $1.98 / $3.96 |

The legacy `deepseek-v4-flash` and `deepseek-v4-flash-vision-exp` IDs bill at
Flash rates. Estimates use the response timestamp: weekday peak windows are
01:00–04:00 and 06:00–10:00 UTC. Other hours and weekends use off-peak rates;
Chinese public holidays also qualify for off-peak, but the bot conservatively
estimates peak-window holiday requests at peak rates. A missing timestamp uses
peak rates. Cached input is subtracted from ordinary input before pricing;
reasoning tokens are already included in billed output.

DeepSeek search uses the standalone `POST /v1/tools/search` API through function
tools on both models, with at most three searches per task. It charges $0.75 per
1,000 HTTP 200 requests with non-empty results; empty results and failures add no
search fee. These fees accrue alongside tokens from every model turn. The
November 1 billing start described for Harness/Claude Code/Codex server tools
does not defer standalone API charges. Built-in Responses `web_search` works
only with Pro and is ignored by Flash. Text/search tool turns send
`reasoning={"effort": "low"}` with `max_output_tokens=9216`, a hard ceiling
covering both reasoning and visible output, rather than a thinking-only budget.
Full reasoning output is replayed in memory between tool turns.
Search is requested with `tool_choice="auto"`: DeepSeek rejects forced
`required`/named tool choices while thinking is enabled. Shelf-life lookup
returns unknown unless a successful search produced evidence. See the official
[Search guide](https://api-docs.deepseek.com/zh-cn/guides/search/),
[Responses compatibility](https://api-docs.deepseek.com/guides/responses_api/), and
[DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/).

Stars subscriptions renew every 30 days. Household owners can cancel renewal
from the Mini App; top-ups expire at the end of the current quota period.
For the complete purchase, verification, top-up, and cancellation flow, see
[`docs/telegram-subscriptions.md`](docs/telegram-subscriptions.md).

## Project docs

- [`docs/adr/`](docs/adr) — architecture decision records
- [`docs/operations.md`](docs/operations.md) — running and supervising the bot in production
- [`docs/local-setup.md`](docs/local-setup.md) — native and Docker setup for Windows, macOS, and Linux
- [`docs/hosted-service.md`](docs/hosted-service.md) — live bot onboarding and promotional copy
- [`docs/telegram-subscriptions.md`](docs/telegram-subscriptions.md) — user guide for Stars subscriptions and top-ups
- [`docs/superpowers/`](docs/superpowers) — the spec + plan for every shipped version, in order
- [`CONTEXT.md`](CONTEXT.md) — domain glossary (ubiquitous language) used across the codebase
- [`CLAUDE.md`](CLAUDE.md) / [`AGENTS.md`](AGENTS.md) — architecture and conventions reference for AI coding agents working in this repo

## Contributing

This is a solo-maintained personal project, built and documented heavily with
AI coding agents. Issues and pull requests are welcome — for anything beyond a
small fix, please open an issue first to discuss the change. Run
`uv run pytest`, `uv run ruff check app tests bin migrations`, and
`uv run pyright app bin` before submitting a PR; CI runs the same checks.

## License

[MIT](LICENSE)
