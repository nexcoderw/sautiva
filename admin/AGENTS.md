# Sautiva admin workspace instructions

Read the [root agent instructions](../AGENTS.md) and their applicable rules and workflows before editing this workspace. The [Git and PR handoff](../.agents/rules/git.md) applies to every change here. Follow the Next.js guidance below for framework-specific work.

## Admin design and structure

- Follow Akiba Admin's light-only design, Outfit typography, Hugeicons, and established shared controls. Use the Sautiva primary color `#37353E` through the semantic tokens in `src/app/globals.css`.
- Use colocated CSS Modules. Keep tokens, resets, and shared accessibility utilities in global CSS. Preserve responsive layouts, keyboard focus, reduced-motion behavior, and forced-colors support.
- Keep route files focused on composition. Put authentication in `src/features/auth`, workspace navigation in `src/features/platform`, and reusable controls in `src/shared/ui`. Give each domain its own folder, such as `organization/`, when adding a feature. Split components or modules as their responsibilities grow.
- Confirm platform access with the API before rendering protected content or performing mutations. Keep API tokens and secrets on the server. Use same-origin handlers and an HTTP-only session cookie. Keep temporary interface state in memory and follow the browser-storage rules enforced by ESLint.
- Validate API payloads at the boundary. Keep unavailable backend capabilities explicit in the UI and avoid demo data in the platform workspace.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
