from functools import lru_cache
from uuid import UUID

from pydantic import AnyHttpUrl, Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: PostgresDsn
    onkobank_kmplot_db_url: PostgresDsn | None = None
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    log_level: str = "INFO"
    environment: str = "development"
    onkobank_auth_base_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8081")
    onkobank_internal_auth_key: SecretStr = SecretStr("")
    onkobank_auth_application_id: UUID = UUID("bff95a32-ea98-49b6-8140-3bb5e6413b17")

    @model_validator(mode="after")
    def validate_auth_url(self) -> "Settings":
        url = self.onkobank_auth_base_url
        if url.username or url.password or url.query or url.fragment or url.path not in ("", "/"):
            raise ValueError("ONKOBANK_AUTH_BASE_URL must be an HTTP origin")
        if (
            self.onkobank_internal_auth_key.get_secret_value()
            and self.environment != "development"
            and url.scheme != "https"
        ):
            raise ValueError("ONKOBANK_AUTH_BASE_URL must use HTTPS outside development")
        return self

    def validate_database_separation(self) -> None:
        if self.onkobank_kmplot_db_url is None:
            return
        source = make_url(str(self.database_url))
        results = make_url(str(self.onkobank_kmplot_db_url))
        source_target = (source.host, source.port, source.database)
        results_target = (results.host, results.port, results.database)
        if source_target == results_target:
            raise ValueError(
                "DATABASE_URL and ONKOBANK_KMPLOT_DB_URL must identify different databases"
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
