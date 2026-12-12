# Pantry Manager

Python services track household groceries, expiry reminders and meals in SQLite. Entry points include Telegram, its Mini App, and managed Telegram, Slack and WhatsApp connections. Local and hosted access rules differ.

## Working in this checkout

- Use Python 3.12+ and `uv sync --all-groups`. Run `uv run pytest tests/test_core_services.py::test_shelf_life_defaults` for one test or `uv run pytest -q --durations=15` for the suite. CI also runs `uv run ruff check app tests bin migrations` and, on master, `uv run pyright`.
- For the Mini App, run `npm ci`, `npm test`, `npm run build` and `npm run test:ui` from `web/` as relevant. Browser tests need Chromium and port 5174.
- Test the affected behavior as you work. For cross-cutting changes, run the full Python suite once on the integrated changes. Reuse results for unchanged code and recheck fixes with focused tests.
- `uv run python bin/run.py` backs up and migrates the configured database and starts real services. Use isolated fixtures for tests. Keep credentials, private receipt images, database files, backups and infrastructure plans out of diffs and logs.

## Invariants

- Scope shared data by household. Resolve external identities to `User.id`. Telegram IDs can be absent or different. Recheck current membership on callbacks and deferred work. The deployment owner, operator and household owner have different authority.
- Preserve local bootstrap restrictions, hosted registration gates, bans and private invite redemption. Only an active household owner may bind a shared chat. A binding cannot switch households. Connection installation alone grants no household access. Keep provider authentication, Mini App signature checks and console session, origin and CSRF checks intact.
- Pass the session and business date or clock into services. SQLite timestamps use naive UTC. Use the user's time zone for reminder days. Keep billing admission, metering, payment validation and atomic ledger updates together with their tests.
- Store canonical food names in English. Resolve translations asynchronously before calling pure renderers. Preserve default English output and catalog placeholder parity across `en`, `zh`, `fr` and `es`.
- Check [migration steps](docs/development.md#schema-changes) before editing schema. Use a disposable database for generation and verification. Preserve backups, data backfills and downgrade guards.

## Read when relevant

- [Implementation notes and test paths](docs/development.md) cover receipts, storage, providers, callbacks, recipes, billing and scheduled work.
- [Domain vocabulary](CONTEXT.md) distinguishes pantry lots, storage dates, snoozes, removals and waste.
- [Architecture](docs/architecture.md), [connections](docs/messaging-connections.md), [Mini App](docs/mini-app.md) and [operations](docs/operations.md) cover runtime and deployment. Check [Railway instructions](.railway/README.md) before infrastructure work.
- `docs/superpowers/` contains dated plans and proposals. Verify behavior in the owning code, migrations and tests before treating a plan, dossier or memory as current.
