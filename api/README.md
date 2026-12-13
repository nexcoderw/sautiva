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
- `GET /ready` checks PostgreSQL and verifies that the application tables are visible when platform authentication is configured. It returns HTTP 200 with `{"status":"ready"}` or HTTP 503 with `{"status":"unavailable"}`. Check the selected branch, database, and Alembic revision if the connection works but the readiness check fails.
- Swagger UI and the OpenAPI schema remain development-only. Production disables them.

Platform sign-in reuses one checked-out connection across its transactions. A transient connection failure during checkout gets one retry before any sign-in writes. Once transactions begin, a lost connection returns an unavailable response. The API logs the failing operation, error type, and SQLSTATE so operators can distinguish a database outage from rejected credentials.

If local development uses a high-latency Neon branch, try a direct `DATABASE_URL` for the same branch and runtime role. The API can reuse connections to a direct endpoint through its existing SQLAlchemy pool. A cold connection may need larger local `DATABASE_CONNECT_TIMEOUT` and `DATABASE_READY_TIMEOUT` values. With the development endpoint tested here, `25` and `60` seconds allowed the initial readiness query to finish. Restart the API after changing these settings and confirm that `GET /ready` returns 200.

## Alembic

Run commands from `api/`. Select the environment explicitly and verify the configured hostname and database before any online operation.

```sh
uv run alembic heads
uv run --env-file .env.local alembic -x environment=development upgrade head --sql
uv run --env-file .env.local alembic -x environment=development current
```

Offline SQL output validates the configured target without connecting. Generate revisions against a disposable database, review the SQL and rollback or recovery procedure, and test it there. An authorized operator verifies the intended target and applies reviewed revisions through the deployment workflow. Keep migration credentials out of `alembic.ini`.

## Verify locally

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy app alembic/env.py
uv run pytest
```

To run the PostgreSQL integration tests locally, provision a disposable PostgreSQL server on a numeric loopback address and set `SAUTIVA_TEST_DATABASE_URL` to a URL for a fresh database named `sautiva_test_*`. The suite uses test-only settings, ignores the application database environment, and rejects remote hosts or other database names. The API workflow provisions its own disposable PostgreSQL service. [GitHub Actions service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)

## Platform superadmin authentication

Set `JWT_SECRET` in the ignored environment file or deployment secret store to a cryptographically random secret of at least 32 bytes. Production requires it at startup. Use a different secret for each environment and keep the same value across workers in that environment. Set a separate Fernet key in `AUTH_MFA_ENCRYPTION_KEY` in every environment that serves platform authentication. The health endpoints can run without the MFA key, and auth endpoints then return 503.

| Setting | Default |
| --- | --- |
| `JWT_ALGORITHM` | `HS256`, the permitted signing algorithm |
| `JWT_ISSUER` | `sautiva-api` |
| `JWT_AUDIENCE` | `sautiva-platform` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 15, capped by the remaining session lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 7 from the original login, including after rotation |
| `AUTH_LOGIN_WINDOW_SECONDS` | 300 |
| `AUTH_LOGIN_IP_LIMIT` | 20 attempts per IP per window |
| `AUTH_LOGIN_EMAIL_LIMIT` | 5 login attempts per normalized email and 5 password-change attempts per authenticated user, counted separately per window |

PostgreSQL accounts for login attempts across workers and atomically rejects reuse of an accepted authenticator time step. Seeds are encrypted at rest with the separate MFA key. Expired buckets are pruned in bounded batches. The API uses the ASGI client address; deployments behind proxies must configure Uvicorn to trust only the controlled proxy addresses. Keep auth request and response bodies out of proxy and application logs.

### Password and authenticator steps

`POST /api/v1/platform/auth/login/start` checks the credentials and returns a five-minute opaque challenge. It requires an enrolled authenticator. `POST /api/v1/platform/auth/login/verify` accepts that challenge and the six-digit code. PostgreSQL stores only the challenge hash and allows one pending challenge per user. The API limits code attempts per user across challenges and consumes the challenge when it issues tokens. The combined `POST /api/v1/platform/auth/login` endpoint remains available to existing clients.

Apply revision `20261211_01` before deploying the API and admin versions that use the split flow. This revision adds the challenge table. A rollback of that revision discards pending challenges, so anyone mid-sign-in must start again.

### Apply the authentication schema

Review the offline SQL, then verify upgrade and downgrade against a disposable PostgreSQL database. An operator can apply the reviewed revision to the approved development target using the following commands from `api/`. Check the Neon branch and direct migration URL before connecting.

```sh
uv run --env-file .env.local alembic -x environment=development upgrade head --sql
uv run --env-file .env.local alembic -x environment=development current
uv run --env-file .env.local alembic -x environment=development upgrade head
```

The initial revision creates global users, authentication sessions, platform audit logs, and login rate buckets. A user can have multiple token families, and a family retains its rotated token hashes to detect reuse until expiry. Audit records can have no actor, and store action, time, and optional user and session identifiers. Downgrading this revision drops the auth tables and their data. Apply production changes only through the operator-controlled release workflow.

### Provision and test

From `api/`, after applying the migration locally:

```sh
uv run --env-file .env.local python -m app.cli.create_superadmin --environment development
```

The CLI prompts for names, email, and a non-echoed password with confirmation. New passwords must have 8–128 characters for both provisioning and password changes. An existing account is preserved. Production provisioning is a separate invocation with the production environment selected and requires typing the production confirmation phrase. Provisioning supplies an email address without asserting mailbox verification.

After applying revision `20261204_02`, enroll the existing superadmin from an interactive terminal in `api/`:

```sh
uv run --env-file .env.local python -m app.cli.enroll_superadmin_mfa --environment development
```

Enter the account's current password. Add the displayed setup key to an authenticator app as a time-based entry and confirm it with a six-digit code. Keep the setup key private. Production enrollment requires its explicit environment and a confirmation phrase. Enrollment refuses to replace an existing authenticator. Keep the encryption key available across deployments. This release has no self-service MFA reset or recovery codes.

Stop old API workers before enabling the MFA release. The migration revokes existing password-only sessions, and the new API rejects sessions without recorded MFA verification. Downgrade stops if the audit log contains enrollment events, preserving the history.

Start the API with `npm run dev:api` from the repository root. Wait for the next authenticator code after enrollment. In local Swagger UI at `http://127.0.0.1:8000/docs`, call login with the fresh code, then use its access token to authorize `me`. Try a refresh, verify that the new access token succeeds, and finish by logging out. Run `uv run pytest` from `api/` for automation, with `SAUTIVA_TEST_DATABASE_URL` pointing to a fresh disposable database for integration tests.

| Method and path under `/api/v1/platform/auth` | Credentials or JSON fields | Success |
| --- | --- | --- |
| `POST /login` | `email`, `password`, six-digit `totp_code` | `200`, access and refresh token pair |
| `POST /refresh` | `refresh_token` | `200`, replacement token pair |
| `GET /me` | Bearer access token | `200`, current profile |
| `POST /change-password` | Superadmin bearer access token and `current_password`, `new_password`, and matching `confirm_password` | `204`, every session for this superadmin revoked |
| `POST /logout` | Bearer access token | `204`, current session revoked |
| `POST /logout-all` | Bearer access token | `204`, every user session revoked |

A rotated token revokes the previous access session. Two simultaneous requests to refresh the same token can yield one token pair, after which the replay revokes that family. Clients must serialize refresh per session and require sign-in after replay. Invalid or expired credentials return 401, authenticated users with a disallowed platform role receive 403, invalid inputs return 422, and throttled credential attempts return 429 with `Retry-After`.

### Future admin transport

The API accepts Bearer access tokens and refresh tokens in JSON over a server-to-server connection. It sets no auth cookies and grants no cross-origin browser access. The future Next.js admin boundary should store API credentials server-side and expose only an opaque, host-scoped `HttpOnly` session cookie with `Secure` over HTTPS, an appropriate `SameSite` policy, and exact-origin checks and CSRF protection for browser writes. Neither API token belongs in browser storage. Give the organization portal separate sessions and membership authorization. Different localhost ports do not isolate cookies, so local integration needs distinct hostnames or equivalent server-side isolation.

## Organizations and owner invitations

The admin organization directory lists and registers organizations. New
organizations start pending. Invite an owner from the organization’s **Owner
invitations** tab, then queue delivery from the invitation card. The recipient
opens the email link, supplies a password, and verifies a separate six-digit
mailbox code. Acceptance records the owner membership and audit event together.
A platform superadmin can then activate the organization.

The API exposes the admin routes under `/api/v1/platform/organizations` and owner
enrollment under `/api/v1/owner-enrollment`. OpenAPI and interactive docs remain
development-only. Apply the organization onboarding migration before deploying
the new API. For local development, run this from `api/`.

```sh
uv run --env-file .env.local alembic -x environment=development upgrade head
```

To enable delivery, configure `OWNER_INVITATION_EMAIL_ENABLED=true`,
`OWNER_INVITATION_ENCRYPTION_KEY` with a dedicated Fernet key,
`OWNER_INVITATION_RESEND_KEY` with a Resend API key, and
`OWNER_INVITATION_SENDER` with a verified sender. Set
`OWNER_INVITATION_PORTAL_ORIGIN` to the base organization portal origin
and use the same value for the frontend’s `SAUTIVA_ORGANIZATION_ORIGIN`.
Use `http://localhost:4001` locally and `https://sautiva.rw` in production.
The worker prefixes the organization slug to build each invitation URL.
See the [portal setup](../organization/README.md) for wildcard ingress and TLS
configuration. Set the frontend’s server-only `SAUTIVA_API_ORIGIN` to the API origin. In development, `npm run dev` starts the invitation worker automatically
when email is enabled. If the dev stack is already running, you can start just
the worker from the repository root with `npm run dev:invitation-worker`.
In deployed environments, run the worker as a separate process with the same
settings as the API.

```sh
uv run --env-file .env.local python -m app.cli.deliver_owner_invitations
```

A queued invitation awaits the worker. Confirmed means the provider accepted
the email. If delivery is uncertain, verify the provider outcome before revoking
or creating a replacement invitation. Public link preview is separately opt-in
through `OWNER_INVITATION_PREVIEW_ENABLED`. Owner acceptance requires email
delivery and does not use the preview endpoint.

## Organization owner sign-in

Apply revision `20261213_01` before deploying the owner portal. The revision adds
two tables and indexes for owner challenges and sessions. Rolling back to
`20261212_01` drops those tables and invalidates owner sessions and sign-in
codes. Organization records, membership, and invitations are retained. Roll the
application back before downgrading.

The owner portal uses the configured Resend sender and
`OWNER_INVITATION_EMAIL_ENABLED` to send sign-in codes after password validation.
The API exposes password verification, email-code verification, session and
logout routes under `/api/v1/owner/auth`. A session belongs to one verified
membership in an active organization. Its identity, password version,
membership, expiration and organization status are checked on every protected
API request. OTPs expire after five minutes, are single-use, and allow five
incorrect entries per challenge. Codes and session tokens are stored as digests.
In development, verify actual delivery with a test inbox before enabling the
owner portal for users.

### Verify Resend from development

Run a single delivery test from `api/` to a mailbox you have permission to use.

```sh
uv run --env-file .env.local python -m app.cli.test_resend_otp --recipient you@example.com
```

The test sends a six-digit sample code that cannot authenticate anyone. It
records the request, the provider response time, the message ID, and any
observed delivery status in `.local-audit/resend.log`. The log excludes the
recipient address, code, and API key. A successful provider response confirms
acceptance. Confirm delivery with Resend’s email timeline when the configured
key cannot retrieve delivery status.

The organization audit table records sign-in and enrollment email requests,
provider outcomes, and rejected codes for identifiable organizations.
Successful sign-in and enrollment are recorded as session creation and
invitation acceptance.
