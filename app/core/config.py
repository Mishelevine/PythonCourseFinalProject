from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    db_path: Path = Path("data/app.db")

    secret_key: str
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    post_images_dir: Path = Path("data/uploads/posts")
    max_image_size_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    max_image_pixels: int = Field(default=20_000_000, gt=0)
    max_images_per_post: int = Field(default=5, gt=0)
    image_max_width: int = Field(default=1920, gt=0)
    image_max_height: int = Field(default=1920, gt=0)

    cookie_secure: bool = True

    # Настстройки чтения переменных из .env
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


settings = Settings()
