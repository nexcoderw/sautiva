class AuthError(Exception):
    def __init__(
        self, status_code: int, detail: str, *, retry_after: int | None = None
    ):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.retry_after = retry_after


def unauthorized() -> AuthError:
    return AuthError(401, "Invalid credentials.")
