import re
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[1]
Port = Annotated[int, Field(ge=1, le=65535)]
PositiveInt = Annotated[int, Field(gt=0)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True)

    app_env: Literal["development", "test", "production"] = "development"
    api_host: str = "127.0.0.1"
    api_port: Port = 8000
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    postgres_host: str = "127.0.0.1"
    postgres_port: Port = 5432
    postgres_db: str = "airihak"
    postgres_user: str = "airihak"
    postgres_password: SecretStr

    media_root: Path = ROOT / "var/media"
    artifacts_root: Path = ROOT / "var/artifacts"
    dataset_root: Path = ROOT / "dataset"
    model_weights_path: Path = ROOT / "var/artifacts/models/fruit-detector.pt"
    model_config_path: Path = ROOT / "ml/fruit-detector-v1.json"
    model_device: str = "auto"
    max_upload_bytes: PositiveInt = 15_728_640
    max_image_pixels: PositiveInt = 25_000_000
    draft_ttl_hours: PositiveInt = 24
    telegram_bot_token: SecretStr | None = None

    @field_validator("telegram_bot_token")
    @classmethod
    def validate_telegram_token(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value():
            return None
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", value.get_secret_value()):
            raise ValueError("Invalid Telegram bot token format")
        return value

    @field_validator("postgres_password")
    @classmethod
    def require_password(cls, value: SecretStr) -> SecretStr:
        if value.get_secret_value() in ("", "replace_with_local_password"):
            raise ValueError("Set a local PostgreSQL password")
        return value

    @field_validator("cors_origins")
    @classmethod
    def require_http_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or parsed.path
                or origin != f"{parsed.scheme}://{parsed.netloc}"
                or any(char.isspace() or char in "*\\" for char in origin)
            ):
                raise ValueError("Use exact HTTP(S) origins without paths")
            _ = parsed.port
        return origins

    @field_validator("media_root", "artifacts_root", "dataset_root", "model_weights_path", "model_config_path")
    @classmethod
    def resolve_path(cls, value: Path) -> Path:
        return (ROOT / value).resolve()

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
