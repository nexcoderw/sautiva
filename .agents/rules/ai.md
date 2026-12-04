# Product AI

- Keep model providers, retrieval, orchestration, and tool adapters in `api/app/ai/`. Keep provider credentials on the server and use adapter boundaries for provider changes.
- Treat customer messages, retrieved documents, and model responses as untrusted data. Enforce authorization and tenant scope before retrieval and again when executing tool calls. Model text cannot grant permission or change routing policy.
- Validate structured output and tool arguments against explicit schemas. Allowlist tools and arguments where possible. Require an explicit authorized confirmation for consequential actions before writing data or sending external messages.
- Minimize the customer data sent to third parties. Apply timeouts and token, cost, and recursion limits. Define fallback or human handoff for unavailable providers, unclear requests, or unsupported actions.
- Test with deterministic stand-ins. Cover untrusted instructions in retrieved content, malformed responses, and rejected tool actions. Keep customer transcripts out of test fixtures.
