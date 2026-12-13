# Sautiva Organization Portal

The portal serves organization owners. The sign-in screen and workspace shell
follow Akiba Organization Portal and use Sautiva’s primary color.

## Local development

Apply the API migrations to your development database, then start the monorepo.

```sh
npm run dev
```

Open [the organization portal](http://localhost:4001). For a custom origin, copy
`.env.local.example` to `.env.local` and set `SAUTIVA_ORGANIZATION_ORIGIN` and
`SAUTIVA_API_ORIGIN`. The API’s `OWNER_INVITATION_PORTAL_ORIGIN` must match the
portal origin in invitation emails. Use a separate HTTPS hostname for the portal
and admin in production.

## Owner onboarding

1. In Admin, register an organization, create an owner invitation, and request
   delivery.
2. Open the emailed link, set or confirm the account password, then verify the
   emailed code and accept the invitation.
3. In Admin, activate the organization.
4. In the portal, sign in with the owner’s email and password, then enter the new
   email code. Owners with multiple active organizations can specify the
   organization’s subdomain when prompted. The workspace session is scoped to
   the selected organization.

See the [API setup](../api/README.md) for database migrations, the Resend
configuration, and the delivery worker.
