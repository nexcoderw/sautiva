# Application architecture

- `api/` owns business workflows, identity, authorization, tenant isolation, data access, integrations, and product AI. `admin/` serves platform operators and `organization/` serves organization users. Keep access policies for those surfaces distinct.
- Treat the API as the source of truth. Keep policy and persistent writes out of frontend components. Any Next.js server adapter must preserve API authorization and expose only the fields its UI needs.
- Organize backend code by business capability. Cross-module use goes through an explicit service or contract. Keep provider SDKs behind business-facing adapters and avoid cyclic imports.
- Keep the monolith modular. Introduce shared packages, new infrastructure, or services when a concrete boundary or operational need justifies their maintenance.
- Preserve deployed API and worker contracts during rolling changes. Describe any deliberate breaking change and its consumer migration in the pull request.
