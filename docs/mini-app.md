# Mini App workflows

[English](mini-app.md) | [简体中文](mini-app.zh-CN.md)

| Home | Plans | Account |
| --- | --- | --- |
| ![Home shortcuts and pantry status](ui-concepts/mini-app-home.png) | ![Plans and quota top-ups](ui-concepts/mini-app-plans.png) | ![Account settings](ui-concepts/mini-app-account.png) |

These screenshots show the Mini App with sample data and hosted features enabled.

1. Open the Pantry Manager bot in Telegram. Tap **Open app** in the bot menu.
2. On **Home**, tap **Pantry**, **Scan a receipt**, **Find recipes**, or
   **Shopping list** to go straight to that task. Tap your picture for
   **Account**, or **See members** for your household.
3. In **Kitchen**, pick **Pantry**, **Meals**, **Household**, or
   **Settings & help**. Tap **More actions** to see the rest. The button below
   the form has the same name as the action you picked. You can do these tasks
   right here in the app.
4. Check **Results** when the action finishes. The latest result opens first.
   Tap **Earlier results** to see older ones.

If a form asks for a **Food number**, tap **Find a food number** and look for
a number like #12 on the food card. The app keeps what you typed while you look.
On a phone, the page scrolls to your result. On a wider screen, the form and
results sit side by side. Focus moves to **Results** when the action finishes.

In **Account**, tap **Save changes** to keep your edits or **Discard changes**
to go back. The fields pause while the app saves. If saving fails, what you typed
stays in the form.

| Area | Available workflows | Bot command equivalents |
| --- | --- | --- |
| Pantry | Browse, filter, scan JPEG/PNG receipts up to 10 MB, add food, approve/cancel corrections, undo, mark eaten/discarded, remove, snooze, refrigerate/freeze, statistics | `/pantry`, `/list`, `/add`, `/correct`, `/ate`, `/toss`, `/delete`, `/snooze`, `/stats`, photo uploads and item buttons |
| Meals | Recipe choices, alternatives, refinement, feedback, saving, shopping, cooked-meal confirmation and history | `/cook`, `/shopping`, `/favorites`, `/history` and recipe buttons |
| Planning | View the current plan, generate 3–7 days, swap meals, add missing ingredients, cancel, export an `.ics` calendar | `/plan`, `/calendar` and plan buttons |
| Preferences | Dietary preferences, exclusions, cuisines, cooking time, language, AI provider, time zone, daily digest hour | `/prefs`, `/lang`, `/llm`, `/tz`, `/digest_at` |
| Household | Members, single-use/reusable invitations, join, leave, owner-only member removal and Telegram group binding (also requires group admin rights) | `/household`, `/invite`, `/join`, `/leave`, `/remove`, `/bind` |
| Account and help | Quota, plans/top-ups, billing details, renewal cancellation, onboarding, help, natural-language requests | `/quota`, `/buy`, `/billing`, `/start`, `/help` and free text |

Household and billing tools are available in hosted mode. **Join a household**
appears when you have no active membership. Members can leave. Owners can
remove a member or connect a Telegram group. To connect a group, enter its
number. You must be a verified group admin, and the bot must have access to the group.
Use the separate operator bot for service administration.

To remove a member, open **See household members** and copy the number next to
their role. Paste the full number into **Member ID**. It can differ
from their Telegram ID.

Choose English, Chinese, French, or Spanish in **Account**. The app and new
results use the language you save. Receipt cards also switch languages on the
next refresh. They reuse the names saved when the bot read the receipt. Other
results keep the language they were written in. The bot stores English names
and shows them when a translation is missing.

The app uses the same AI services and translations as the bot. Telegram opens
its own payment screen when you pay with Stars. If you save a calendar file,
open it in your calendar app to add the plan.

The app shares labels across screens. Tests check that every label exists in
all four languages and that values like names and dates can still be filled in.

## Runtime and verification

`GET /api/workspace` returns the current user's cards, progress and
`availableActions`. The server refreshes this menu using the current membership
and configured services. The `commands` field lists actions that use the command
endpoint. Photos and free text use their own request formats.
`POST /api/workspace/actions` submits a command, a server-issued button, a
correction reply, or natural-language input. `POST /api/workspace/photo` accepts
bounded image bytes. All endpoints validate signed Telegram init data; new users
can only start or redeem an invitation until they have joined a household.

`GET /api/account` and `GET /api/workspace` identify the current membership with
`membershipVersion`. The Mini App sends that value in `X-Membership-Version`
when saving settings, starting checkout or cancelling renewal. If the user has
left and rejoined, even in the same household, the server rejects the stale
request with HTTP 412. The app reloads the account and discards the old form.
The server still verifies Telegram identity and current permissions on every
request, including requests from older clients without the header.

The in-process workspace tracks slow jobs independently of an HTTP request,
rejects concurrent submissions, and deduplicates request IDs within the workspace.
Buttons reference server-owned cards and revisions. The browser cannot supply a
callback payload, another user's identity, or a correction reply marker. Changing
households clears old cards. Authentication and domain authorization are checked
again for subsequent requests and handler execution. A deferred recipe job also
checks that the original household membership is still valid before starting
and before showing its result. [Architecture overview](architecture.md)

Food, plans, settings, and billing state remain in SQLite. Presentation cards and
jobs are process-local: cards expire after an hour without workspace requests,
and a restart clears them and stops unfinished work. Reopen the relevant feature
after a restart to see what was saved before you make the same change again. Expired
Telegram authentication requires reopening the app from Telegram. This follows
the existing single-process deployment model; multiple web replicas require a
shared job/card store before use.

Verification commands:

```sh
uv run pytest tests/test_miniapp_workspace.py tests/test_webapp_api.py tests/test_webapp_auth.py
uv run ruff check app/miniapp_workspace.py app/webapp.py bin/run.py tests/test_miniapp_workspace.py
uv run pyright
cd web
npm test # Node.js 22.18+; translation coverage and glossary checks
npm run build
npx playwright install chromium # first-time browser setup
npm run test:ui
```

Integration tests exercise real SQLite mutations with fake external providers,
including approval and undo, recipe generation, household isolation, stale-card
rejection, calendar export, upload limits, and command-catalog coverage.
Python and Chromium both use [the same input examples](../web/tests/kitchen-examples.json)
to check forms against command parsers, including signed group IDs and long member IDs.
Browser tests mock the API and cover navigation, confirmations, draft retention,
save failures, payment availability, and layouts across all four languages in
light and dark themes. They start an isolated Vite server on port 5174. Set
`MINIAPP_TEST_CHROMIUM_PATH` to use an existing Chromium executable.
