# Deployment

1. Identify the release target, affected services, configuration, migrations, and dependencies. Document rollout order and the recovery path before release.
2. Verify the exact candidate using the applicable checks. Confirm configuration keys, secret injection, health checks, and migration readiness.
3. Give the operator the commands and target, smoke checks, monitoring signals, rollback triggers, and recovery steps. Production publishing and deployment are human-run.
4. Follow [Git](../rules/git.md) for release-related commits, tags, and PRs. Report verification from evidence and state any checks the operator still needs to run.
