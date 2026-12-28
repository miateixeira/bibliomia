from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BIBLIOMIA_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./bibliomia.db"
    default_owner_name: str = ""
    owner_persons: list[str] = Field(default_factory=list)
    household_members: list[str] = Field(default_factory=list)
    google_books_api_key: str | None = None
    hardcover_api_token: str | None = None
    metadata_timeout_seconds: float = 5.0
    # When running behind HA ingress, FastAPI can be given a root path.
    root_path: str = ""
    # Controls access for direct (non-ingress) requests when the port is exposed on LAN.
    # "full" preserves existing behavior; "checkout_only" limits to guest checkout/return.
    guest_access: str = "full"


@lru_cache
def get_settings() -> Settings:
    return Settings()
