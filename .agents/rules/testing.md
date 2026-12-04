# Testing and verification

- Start with the behavior at risk. Use unit tests for domain logic, integration tests for boundaries and database behavior, and focused browser tests for cross-surface flows. Add regressions for bugs existing tests would miss.
- Use synthetic tenants and identities. Isolate external providers and guard any database integration suite against shared or production targets. Cover malformed input, denied access, and cross-tenant isolation when those risks apply.
- Use configured scripts. From the root, API checks are `npm run lint:api`, `npm run test:api`, and `(cd api && uv run ruff format --check .)`. Frontend checks are `npm run lint:frontend`, `npm run typecheck:frontend`, and `npm run build:frontend`. Use workspace-specific checks for scoped changes.
- The root `npm test` is a placeholder. Frontend manifests include test tooling but currently define no test script. Verify the current manifests before proposing additional commands.
- Report checks that passed, failed, or were skipped with the reason and any remaining manual checks. See [Git](git.md) for the handoff format.
