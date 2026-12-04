# Security and tenant isolation

- Deny access by default. Authenticate callers and authorize each action server-side. Resolve organization context from verified identity and membership. Treat organization IDs, role claims from untrusted sources, headers, slugs, and model output as inputs to verify.
- Include authorized tenant scope in every tenant-owned query and mutation, including nested lookups, searches, exports, caches, retrieval, and jobs. Keep platform routes under explicit platform permissions and audit cross-tenant actions.
- Protect credentials with standard libraries. Keep session cookies HttpOnly, Secure over HTTPS, and scoped to their intended host and path. Choose SameSite deliberately and enforce CSRF defense on cookie-authenticated writes as appropriate. Use exact trusted origins for credentialed CORS.
- Protect outbound requests from SSRF with approved destinations and redirect controls. Verify webhook signatures using the provider's required raw body and headers, apply replay protection where supported, and cap payload sizes.
- Parameterize SQL, use safe rendering and URL handling, and restrict file uploads by size and supported type. Give integrations, workers, and database roles only the access they need.
- Keep credentials and sensitive customer data out of source, logs, fixtures, and PRs. Audit authentication changes, permission changes, and privileged data access without recording secrets.
- For access-sensitive changes, test denied access and cross-tenant isolation as well as the authorized path.
