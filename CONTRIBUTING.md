# Contributing

Issues and pull requests are welcome. For a larger change, please open an issue first. Report security
problems [privately](docs/security.md#reporting-a-problem).

## Setup

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 24 and Docker for the database.

```bash
cp .env.example .env
```

In `.env`, change the receiver of the demo webhooks, because it does not run in a container now:

```bash
PAPERLINE_WEBHOOK_ALLOWED_PRIVATE_HOSTS=127.0.0.1:9000
```

Start the database:

```bash
docker run --detach --name paperline-db --publish 127.0.0.1:5432:5432 \
  --env POSTGRES_USER=paperline --env POSTGRES_PASSWORD=paperline-dev postgres:18-alpine
```

**Backend**, in three terminals. `UV_ENV_FILE` makes uv read the settings. In PowerShell write
`$env:UV_ENV_FILE = "../.env"`.

```bash
cd backend
export UV_ENV_FILE=../.env
uv sync
uv run alembic upgrade head
uv run paperline seed-demo
uv run paperline serve
```

```bash
cd backend
export UV_ENV_FILE=../.env
uv run paperline worker
```

```bash
cd backend
export UV_ENV_FILE=../.env
uv run paperline demo-receiver
```

**Frontend**, at <http://localhost:5174>:

```bash
cd frontend
npm ci
npm run dev
```

An overview with a month of runs is more useful to look at. This tool executes about 90 real runs with
the demo workflows and moves the finished ones to earlier days:

```bash
cd backend
uv run python tools/demo_history.py --url http://localhost:5174
```

## Checks

CI runs all of them.

```bash
# backend/
export PAPERLINE_TEST_DATABASE_URL=postgresql+psycopg://paperline:paperline-dev@localhost:5432/postgres
uv run ruff check . && uv run ruff format --check .
uv run mypy && uv run lint-imports
uv run pytest -n 4

# frontend/
npm run typecheck && npm run lint && npx prettier --check .
npm test

# frontend/, with the running demo from the README
npx playwright install chromium
npm run e2e
```

The tests create their own databases on this server and delete them again. Without
`PAPERLINE_TEST_DATABASE_URL`, the tests that need a database are skipped.

## After a change

| Changed | Do |
| --- | --- |
| The API | `uv run paperline openapi > ../docs/openapi.json`, then `npm run api` in `frontend/` |
| A text of the interface | Its Turkish entry in [`tr.ts`](frontend/src/i18n/tr.ts), or in [`server.ts`](frontend/src/i18n/server.ts) if the server writes it |
| A model of the database | `uv run alembic revision --autogenerate -m "..."`, read the result, then `uv run python tools/draw_schema.py` |
| A promise of the engine | [docs/execution.md](docs/execution.md) and its test |
| An important decision | A new file in [docs/adr](docs/adr/README.md) |

## Rules

- A new route goes into the permission table of
  [`test_authorization.py`](backend/tests/api/test_authorization.py). The test fails without it.
- `domain` stays free of input and output. Other packages follow the
  [layers](docs/architecture.md#layers-of-the-backend).
- No test with a replacement for the database.
- Only invented companies and people in examples. Never add a real document.
- Do not write numbers into the documentation that were not measured.
