from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_env: str = "production"
    api_docs_enabled: bool = True

    @property
    def expose_api_docs(self) -> bool:
        return self.api_docs_enabled and self.app_env.strip().lower() in {
            "development",
            "local",
        }
