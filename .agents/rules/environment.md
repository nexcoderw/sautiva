# Configuration and dependencies

- Use typed backend settings and follow each frontend's server/client configuration boundary. Validate required config at the component that owns it and fail clearly on invalid values.
- Keep real values in ignored environment files or the deployment secret store. Add safe placeholders to tracked examples when variables change. Treat `NEXT_PUBLIC_*` values as public and never use them for secrets.
- Use npm workspaces from the root and uv in `api/`. Keep each dependency manifest and its relevant lockfile consistent. Use the installed Next.js docs for version-sensitive decisions.
- Prefer existing dependencies when they meet the need. For new or upgraded dependencies, review scope, security, maintenance, transitive cost, and runtime compatibility. Keep incidental upgrades outside feature changes.
- Verify the target environment before starting workers or connecting to a database, queue, or external provider. Keep production operations in the [Deployment workflow](../workflows/deployment.md).
