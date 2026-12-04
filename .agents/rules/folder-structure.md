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

## Feature ownership

- Name feature directories after the domain they own. In the API, keep auth in `api/app/modules/auth/` and organization logic in the existing `api/app/modules/organizations/` package. Keep the corresponding frontend feature files in `src/features/auth/` and `src/features/organization/` in the workspace that owns them.
- Keep Next.js pages, route handlers, and layouts in `src/app/`. Use them to compose feature components and call feature services. Use an App Router route group such as `(auth)` when grouping routes should preserve their URLs.
- Keep reusable, domain-neutral frontend components, hooks, and utilities in the owning workspace's `src/shared/`. Put cross-domain backend helpers in `api/app/common/`. Shared code must stay independent of feature modules. Create these directories when there is code to put in them.

## Keep files focused

- Give each file one primary responsibility. When a page accumulates substantial UI sections or business logic, extract named components, hooks, or service files into its feature directory.
- Split growing API modules by responsibility. Use `router.py` for HTTP wiring, `schemas.py` for request and response models, and service or query files for business logic and persistence when needed. Split large modules further by use case when that makes the code easier to navigate.
- Keep tightly related code together and preserve small, cohesive files. Avoid generic dumping grounds for components or helpers.

## Naming and tooling

- Use `snake_case.py` for Python files and packages, `kebab-case.ts` or `kebab-case.tsx` for ordinary frontend files, and PascalCase for React component symbols. Follow Next.js conventions for reserved files, route groups, and dynamic segments.
- Keep Python tooling and `uv.lock` in `api/`. Use the root `package-lock.json` for both npm workspaces.
