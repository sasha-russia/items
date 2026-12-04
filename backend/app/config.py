from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://items:items@db:5432/items"
    secret_key: str = "dev-only-change-me"
    cookie_secure: bool = False
    public_base_url: str = "https://items.a-platonov.ru"
    token_hours: int = 12
    timezone: str = "Europe/Moscow"

    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "items"
    minio_secret_key: str = "change-me-minio"
    minio_bucket: str = "photos"
    minio_secure: bool = False

    initial_admin_email: str = ""
    initial_admin_password: str = ""
    initial_admin_name: str = "Администратор"

    photo_max_edge: int = 1600
    photo_jpeg_quality: int = 75

    @field_validator("photo_jpeg_quality")
    @classmethod
    def keep_quality_in_band(cls, value: int) -> int:
        return min(80, max(70, value))

    @field_validator("photo_max_edge")
    @classmethod
    def keep_edge_reasonable(cls, value: int) -> int:
        return min(2400, max(800, value))


settings = Settings()
