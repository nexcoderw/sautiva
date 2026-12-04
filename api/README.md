# Sautiva API

## Start the API

From `api/`, run `uv sync --locked`. Use `.env.local.example` as the template for your ignored `.env.local`. From the repository root run `npm run dev:api` to load that file and listen on port 8000. For a production process, inject the variables from `.env.production.example` through the deployment secret store, or load the ignored file explicitly.

```sh
uv run uvicorn app.main:app --env-file .env.production
```

Use separate PostgreSQL targets and roles for development and production. `APP_ENV` selects the application environment, and `DATABASE_ENV` must match it when the database is configured. Startup reads the process environment supplied by the launcher. No environment file is selected implicitly.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL URL for the application role. Accepts `postgresql://`, `postgres://`, or `postgresql+asyncpg://`. |
| `DATABASE_DIRECT_URL` | Optional direct URL for Alembic, using the same database and a separate migration role when available. Required when the runtime uses a Neon pooled endpoint. |
| `DATABASE_EXPECTED_HOST`, `DATABASE_EXPECTED_NAME` | Approved database target for the selected environment. Set these independently of the URLs using the provider's branch information. For Neon, use the direct hostname. |
| `DATABASE_SSL_MODE` | Defaults to `verify-full`, which verifies the certificate and hostname. `disable` is accepted only for non-production connections to a numeric loopback address. |
| `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE` | Limits and timeouts for direct runtime connections, per API process. Time values are in seconds. |
| `DATABASE_CONNECT_TIMEOUT`, `DATABASE_READY_TIMEOUT` | Driver connection and readiness timeouts, in seconds. |

The application validates both configured URLs against the expected target before connecting. It verifies the configured environment label, hostname, and database name. Confirm the Neon project and branch separately in the provider console or deployment configuration.

Neon supplies a pooled hostname with `-pooler` and a direct hostname for the same branch. The application uses transaction pooling through Neon's proxy without a second SQLAlchemy connection pool. Alembic connects directly. Use an asyncpg-compatible URL and percent-encode special characters in credentials. Keep the `sslmode=require` suffix if supplied. If the console URL also includes the libpq option `channel_binding=require`, obtain or construct the asyncpg URL without that option. The configured TLS mode still verifies the hostname and certificate. [Neon pooled and direct connections](https://neon.com/docs/connect/connection-pooling)

## Sessions and health

FastAPI owns engine creation and disposal through its lifespan. PostgreSQL connections open lazily. Request handlers can use `Depends(get_db_session, scope="function")` for a request-scoped session. The code that owns a write uses `async with session.begin():` or commits explicitly. Session cleanup releases the connection and rolls back any uncommitted work. Register future mapped classes in `app/db/models/__init__.py` so Alembic discovers them through the shared metadata.

- `GET /health` returns HTTP 200 when the API process is responsive.
- `GET /ready` checks PostgreSQL with `SELECT 1` and returns HTTP 200 with `{"status":"ready"}` or HTTP 503 with `{"status":"unavailable"}`. An unconfigured database returns 503.
- Swagger UI and the OpenAPI schema remain development-only. Production disables them.

## Alembic

Run commands from `api/`. Select the environment explicitly and verify the configured hostname and database before any online operation.

```sh
uv run alembic heads
uv run --env-file .env.local alembic -x environment=development upgrade head --sql
uv run --env-file .env.local alembic -x environment=development current
```

Offline SQL output validates the configured target without connecting. There are no schema revisions in this phase. When the first models are added, generate a revision against a disposable database, review the SQL and rollback or recovery procedure, and test it there. An authorized operator verifies the intended target and applies reviewed revisions through the deployment workflow. Keep migration credentials out of `alembic.ini`.

## Verify locally

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy app alembic/env.py
uv run pytest
```

To run the PostgreSQL integration tests locally, provision a disposable PostgreSQL server on a numeric loopback address and set `SAUTIVA_TEST_DATABASE_URL` to a URL for a fresh database named `sautiva_test_*`. The suite uses test-only settings, ignores the application database environment, and rejects remote hosts or other database names. The API workflow provisions its own disposable PostgreSQL service. [GitHub Actions service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)
