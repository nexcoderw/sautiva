# FastAPI backend

- Use typed FastAPI routes and Pydantic request and response models. Declare status codes and document behavior through the generated OpenAPI schema. Preserve existing response shapes unless consumers have a migration path.
- Keep handlers focused on dependencies, validation, dispatch, and mapping results to HTTP. Put multi-step business workflows in domain services and scope queries through the authorized tenant or platform context.
- Use async database and HTTP clients on async paths. Give each database unit of work a clear transaction owner and avoid slow network calls inside transactions where possible.
- Map expected failures to stable public errors. Use 401 for missing or invalid authentication, 403 for denied access, and the API's consistent 404 policy for resources callers must be unable to enumerate. Return safe validation messages and redact internal failures.
- Update affected frontend consumers when endpoint semantics change. Follow [Validation](validation.md), [Security](security.md), and [Database](database.md).
