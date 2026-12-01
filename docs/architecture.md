# How Pantry Manager runs

[English](architecture.md) | [简体中文](architecture.zh-CN.md)

![Pantry Manager architecture](diagrams/pantry-architecture.svg)

[Interactive diagram with source links](diagrams/pantry-architecture.interactive.html). On GitHub, download the HTML and open it in your browser.

## Chat and Mini App

- The Telegram bot configured with environment variables uses polling. Shared Telegram, Slack, and WhatsApp connections receive provider callbacks and send replies and reminders through a SQLite outbox. Each linked identity keeps its own household access, limits, language, and reminder settings. [Messaging connections](messaging-connections.md)
- The Telegram Mini App verifies signed Telegram launch data and runs the same pantry actions as the bot. Its background tasks and result cards live in the application process. Saved food, plans, settings, and billing records live in SQLite. [Mini App guide](mini-app.md)
- Deferred recipe generation checks that the original household membership is still valid when the job starts and before it shows the result. [Recipe handler](../app/handlers/cook.py#L204)

## AI and storage

- Receipt photos use `INGEST_PROVIDER`. If you leave it unset, the app chooses the first configured image provider in this order: Gemini, OpenAI, Anthropic. `/llm` sets the user's provider for tasks such as text input. DeepSeek can handle text and search. [Provider settings](../app/settings.py#L260) · [Client selection](../app/client_set.py#L107)
- A provider can use its direct API or a Sub2API gateway. To configure the gateway path, set `SUB2API_BASE_URL` and that provider's `SUB2API_*_TOKEN`. The app defaults to the gateway for providers that have gateway credentials. [Credential selection](../app/settings.py#L186)
- The app saves food and calculated expiry dates in the household's pantry. Reminder delivery uses the user's configured time zone, reminder hour, and destination. [Receipt ingest](../app/ingest_service.py#L83) · [Reminder delivery](messaging-connections.md#delivery-and-recovery)
