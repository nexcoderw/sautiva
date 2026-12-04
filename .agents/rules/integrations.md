# Integrations and jobs

- Keep channel-specific protocol and payload handling in the owning module, such as `api/app/modules/channels/whatsapp/`. Translate trusted provider events into typed domain inputs.
- Authenticate inbound events before dispatch. Resolve tenancy from trusted integration configuration. Use a stable provider event ID or equivalent to deduplicate deliveries.
- Validate job payloads and use stable identifiers instead of secrets or full customer records. Re-check tenant context on execution. Make handlers idempotent when jobs can run more than once.
- Set timeout, retry, concurrency, and failure-handling policies for each new provider or job. Avoid blind retries after uncertain non-idempotent sends. Document how an operator can identify and safely recover failed work.
