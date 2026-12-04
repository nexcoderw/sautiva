# Deployment

1. Identify the release target, affected services, configuration, migrations, and dependencies. Document rollout order and the recovery path before release.
2. Verify the exact candidate using the applicable checks. Confirm configuration keys, secret injection, health checks, and migration readiness.
3. Give the operator the commands and target, smoke checks, monitoring signals, rollback triggers, and recovery steps. Production publishing and deployment are human-run.
4. Follow [Git](../rules/git.md) for release-related commits, tags, and PRs. Report verification from evidence and state any checks the operator still needs to run.

## GitHub Actions

- Require the `API checks`, `Admin checks`, and `Organization checks` jobs in the branch ruleset for `main` after GitHub first reports them. All three workflows run for pull requests to `main` and merge queue revisions.
- Successful runs on `main` upload the API source bundle and the frontend production build bundles, identified by commit SHA. Use the frontend bundles with the matching Node version and install runtime dependencies from the included workspace manifests and root lockfile.
- Configure the target and the operator's release steps before connecting an artifact to a live environment.
