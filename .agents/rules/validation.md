# Validation and API contracts

- Validate each trust boundary before using its data. Cover HTTP path/query/body values, webhook payloads, job arguments, file uploads, config, external responses, and model output.
- Use Pydantic for API validation and Zod where frontend runtime validation is needed. Set explicit lengths, ranges, allowed values, collection limits, and nullability. Reject unsupported input and avoid silently coercing security-sensitive values.
- Define write schemas with an explicit field allowlist. Use distinct create, update, and response models when fields or semantics differ. Preserve the distinction between omitted and explicitly null fields for partial updates.
- Validate business invariants in the domain layer after establishing authorization. Enforce persistent invariants with database constraints where possible and handle conflicts consistently.
- Return stable field errors with actionable messages. Preserve wire naming, cursor behavior, timestamps, and error semantics across the API and both clients.
