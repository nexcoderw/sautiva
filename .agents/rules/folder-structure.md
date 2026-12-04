# Folder structure and naming

| Location | Ownership |
| --- | --- |
| `api/app/main.py` | FastAPI composition and router registration |
| `api/app/modules/<domain>/` | Domain routes, request/response schemas, business workflows, and domain queries as needed |
| `api/app/core/` | Settings and cross-cutting runtime and security primitives |
| `api/app/common/` | Small domain-neutral helpers used across modules |
| `api/app/db/` | SQLAlchemy metadata, shared model registration, and session infrastructure |
| `api/app/ai/` | Provider adapters, retrieval, orchestration, and model tool adapters |
| `api/alembic/versions/`, `api/tests/` | Schema revisions and API tests |
| `admin/src/app/`, `organization/src/app/` | Next.js routes, layouts, and route-owned code |
| `admin/public/`, `organization/public/` | Public static assets for each workspace |
| Repository root | npm workspace scripts, shared npm lockfile, and repository-wide guidance |

- Add a folder when it has a clear owner and code to house. Keep feature-only UI code near its route or feature and move genuinely reused code to an app-local shared folder when needed.
- Use `snake_case.py` for Python files and packages, `kebab-case.ts` or `kebab-case.tsx` for ordinary frontend files, and PascalCase for React component symbols. Follow Next.js conventions for reserved files, route groups, and dynamic segments.
- Keep Python tooling and `uv.lock` in `api/`. Use the root `package-lock.json` for both npm workspaces.
