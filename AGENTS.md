# Sautiva agent instructions

The rules and workflows in `.agents/` apply across the Sautiva monorepo. The [admin](admin/AGENTS.md) and [organization](organization/AGENTS.md) instructions add workspace-specific Next.js guidance.

## Before editing

1. Read [General engineering](.agents/rules/general.md), [Git and pull requests](.agents/rules/git.md), and every topic rule that applies to the change.
2. Follow the applicable workflows below. For work spanning several areas, use the relevant rules and workflows together.
3. Inspect the relevant code and contracts before making changes. Keep follow-up changes subject to the same rules.

**The user runs all Git writes and PR actions.** For every delivery that changes code, tests, configuration, or documentation, the assistant must provide copy-paste staging and commit commands, a PR title, and a PR body. The assistant may inspect Git locally using read-only commands and must never execute or delegate Git writes or PR actions. See [Git and pull requests](.agents/rules/git.md) for the exact handoff requirements.

## Rules

| Topic | Apply when |
| --- | --- |
| [General engineering](.agents/rules/general.md) | Making any change |
| [Git and pull requests](.agents/rules/git.md) | Inspecting Git or handing off changes |
| [Architecture](.agents/rules/architecture.md) | Changing ownership, boundaries, or contracts |
| [Folder structure and naming](.agents/rules/folder-structure.md) | Adding, moving, or renaming code |
| [Backend](.agents/rules/backend.md) | Changing FastAPI routes or domain logic |
| [Frontend](.agents/rules/frontend.md) | Changing either Next.js workspace |
| [Security and tenant isolation](.agents/rules/security.md) | Handling identity, permissions, tenant data, secrets, or external input |
| [Validation and API contracts](.agents/rules/validation.md) | Accepting data or changing a wire contract |
| [Database and migrations](.agents/rules/database.md) | Changing persistence, queries, or schema |
| [Performance and reliability](.agents/rules/performance.md) | Changing queries, rendering, caching, jobs, or remote calls |
| [Testing and verification](.agents/rules/testing.md) | Implementing or verifying a change |
| [Product AI](.agents/rules/ai.md) | Changing model providers, prompts, retrieval, or tools |
| [Configuration and dependencies](.agents/rules/environment.md) | Changing configuration, dependencies, or runtime setup |
| [Observability and privacy](.agents/rules/observability.md) | Handling logs, audit events, metrics, or customer data |
| [Integrations and jobs](.agents/rules/integrations.md) | Changing webhooks, external providers, or background work |

## Workflows

- [Feature development](.agents/workflows/feature-development.md)
- [Bug fixing](.agents/workflows/bug-fixing.md)
- [Code review](.agents/workflows/code-review.md)
- [Database migration](.agents/workflows/database-migration.md)
- [Deployment](.agents/workflows/deployment.md)
