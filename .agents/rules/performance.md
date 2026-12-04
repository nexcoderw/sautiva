# Performance and reliability

- Set explicit limits for collection queries, uploads, exports, background concurrency, and retrieval. Use deterministic ordering and bounded pagination.
- Select only needed fields, prevent N+1 queries, and check query plans for expensive or frequently used paths with representative data before adding indexes.
- Keep event-loop work non-blocking. Move long-running work to an appropriate worker. Apply timeouts to remote calls and use bounded retries only for transient failures when the operation is idempotent or deduplicated.
- Define cache ownership, lifetime, invalidation, and tenant or user scope before caching authenticated data. Treat permissions and sensitive responses as private.
- Keep client JavaScript and network payloads small. Measure before optimizing and report how the effect was verified for materially performance-sensitive changes.
