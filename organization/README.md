# Sautiva Organization Portal

The portal serves organization owners. The sign-in screen and workspace shell
follow Akiba Organization Portal and use Sautiva’s primary color.

## Local development

Apply the API migrations to your development database, then run `npm run dev`
from the repository root. Keep both the portal’s `SAUTIVA_ORGANIZATION_ORIGIN`
and the API’s `OWNER_INVITATION_PORTAL_ORIGIN` set to `http://localhost:4001`.
The application resolves the tenant from the first hostname label.

For example, an active organization with slug `yegocabs` signs in at
`http://yegocabs.localhost:4001/login`. Chromium resolves `*.localhost` to
loopback without a per-organization hosts entry. The root portal at
`http://localhost:4001` directs visitors to their workspace address. The
platform admin continues to use its own origin.

## Owner onboarding

1. In Admin, register an organization, create an owner invitation, and request
   delivery.
2. Open the link sent to the owner on their organization hostname. Set or
   confirm the password, then verify the emailed code and accept the invitation.
   Previously emailed links on the base portal origin continue to work.
3. In Admin, activate the organization.
4. Sign in at the organization’s hostname with email, password, and a fresh
   email code. The server selects the organization from the hostname and binds
   the session to its membership. Pending, suspended, archived, and unknown
   workspaces cannot sign in.

## Production routing

Set `SAUTIVA_ORGANIZATION_ORIGIN` and the API’s
`OWNER_INVITATION_PORTAL_ORIGIN` to `https://sautiva.rw`. Set the portal’s
server-only `SAUTIVA_API_ORIGIN` to the deployed API origin.

Point `sautiva.rw` and `*.sautiva.rw` to the Organization deployment. Bind both
hosts at the deployment ingress and serve TLS certificates covering the apex and
wildcard. Preserve the browser-facing host when proxying to Next.js. Explicit
DNS records for services such as Admin and the API take precedence over the
wildcard. Each approved organization then uses its existing slug, for example
`https://yegocabs.sautiva.rw/login`.

See the [API setup](../api/README.md) for migrations, Resend configuration, and
the invitation delivery worker.
