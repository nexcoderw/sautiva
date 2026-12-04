# Next.js frontends

- Follow the workspace's `AGENTS.md` and read the relevant installed Next.js guides. Both apps use the App Router, React, and strict TypeScript. Use server components by default and add client boundaries for browser APIs, hooks, or interactive state.
- Keep API origins, credential handling, and privileged transport in server-only code. Serialize only the data the client needs. Keep sensitive tenant data out of shared caches and browser storage.
- Type API contracts at the transport boundary. Use Zod and React Hook Form when useful for runtime parsing and form feedback. The API validates every write and access decision.
- Style pages and components with colocated CSS Modules (`.module.css`). Tailwind CSS, utility classes from Tailwind, and Tailwind tooling are prohibited in both frontends. Reserve `globals.css` for resets, design tokens, and document-wide styles.
- Keep page-specific state local and reuse Lucide icons where suitable. Support keyboard operation, visible focus, accessible names and errors, and narrow layouts.
- Represent loading, empty, error, and permission states accurately. Derive navigation and pagination from the actual API contract. Prevent stale requests from overwriting newer state.
