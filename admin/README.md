# Sautiva Platform Administration

## Local development

From the repository root, run the API and admin in separate terminals.

```sh
npm run dev:api
```

```sh
npm run dev:admin
```

Open [Sautiva Admin](http://admin.localhost:4000/login). Sign in with a provisioned platform superadmin account and a fresh six-digit authenticator code. Use the API's `create_superadmin` and `enroll_superadmin_mfa` commands to provision new accounts.

The local configuration defaults to `http://admin.localhost:4000` and `http://127.0.0.1:8000`. With the default admin origin, `http://localhost:4000` and `http://localhost:4000/login` both redirect to `http://admin.localhost:4000/login`, where the browser keeps the admin session cookie on its own hostname. Copy `.env.local.example` to `.env.local` to override these origins. Open the exact configured admin origin when using a custom setting.

The login page checks the email and password before opening `/verify`. The verification page submits the authenticator code using a five-minute HttpOnly challenge cookie. A new sign-in replaces the previous pending challenge for that account. Apply the API migration for platform sign-in challenges before running the updated admin.

If code verification returns 503 in development, check the API's `/ready` endpoint. The admin allows extra time for requests to a local API backed by hosted PostgreSQL. See the [API README](../api/README.md#sessions-and-health) for database connection settings.

## Production

Set the server variables listed in `.env.production.example`. Use HTTPS for both origins and preserve the configured admin host at the proxy. Use a dedicated, private Upstash-compatible Redis database with read-after-write consistency for the admin sessions. The server uses `GET`, `SET` with expiry, and atomic `EVAL` compare-and-swap operations for refresh-token rotation across instances. Keep the Redis token in the deployment's secret store. The local in-process session store is for development only.

The admin browser receives an opaque HTTP-only cookie. API access and refresh tokens stay in the admin server's session store. The account, sign-out, sign-out-all, and password change screens use Sautiva's platform authentication API. In **Security & MFA**, enter your current password and confirm your new password. A successful change signs you out of all sessions and returns you to the login page.

Workspace navigation matches Akiba Admin. Organization management, owner invitations, roles, users, subscriptions, and audit logs show an unavailable state until Sautiva exposes their platform APIs. Platform account creation and MFA enrollment use the operator CLI.
