# Observability and privacy

- Log structured operational events with enough context to investigate a failure, such as a request, job, or delivery ID. Keep public errors and logs free of credentials, raw prompts, customer messages, and sensitive identifiers unless specifically approved and protected.
- Use low-cardinality metric dimensions. Monitor latency, errors, retries, queue lag, and provider spend where relevant. Give new operational dependencies a visible failure signal.
- Keep security audit events distinct from debug logging. Record actor, action, resource, outcome, and time for privileged and security-sensitive actions using permitted identifiers.
- Collect only necessary personal data. Respect configured retention, deletion, access, and export behavior across the database, search indexes, attachments, caches, and third-party processors.
