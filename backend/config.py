from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"


class Settings(BaseSettings):
    """Runtime configuration. Secrets are supplied through environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SKYQUAKE X"
    app_version: str = "0.9.0"
    environment: str = "development"
    demo_mode: bool = True
    auto_seed: bool = True
    # Authentication bypass. When false (default), every request without a
    # bearer token acts as the local administrator and the frontend never shows
    # a login screen. Set AUTH_REQUIRED=true to restore token-based sign-in.
    auth_required: bool = False

    database_url: str = f"sqlite:///{(DATA_DIR / 'skyquake.db').as_posix()}"
    data_dir: Path = DATA_DIR
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    secret_key: str = ""
    token_ttl_minutes: int = 720
    password_iterations: int = 260_000
    max_upload_mb: int = 25

    nasa_cneos_url: str = "https://ssd-api.jpl.nasa.gov/fireball.api"
    usgs_event_url: str = "https://earthquake.usgs.gov/fdsnws/event/1/query"
    earthscope_station_url: str = "https://service.earthscope.org/fdsnws/station/1/query"
    geofon_station_url: str = "https://geofon.gfz.de/fdsnws/station/1/query"
    noaa_nws_url: str = "https://api.weather.gov"
    zenodo_record_url: str = "https://zenodo.org/api/records/15868512"
    glm_bucket_url: str = "https://www.ncei.noaa.gov/data/geostationary-lightning-mapper/access/"
    http_timeout_seconds: float = 20.0

    def resolved_secret(self) -> str:
        if self.secret_key:
            return self.secret_key
        # Local-development only fallback persisted outside source control.
        token_file = self.data_dir / ".local_secret"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if token_file.exists():
            return token_file.read_text(encoding="utf-8").strip()
        value = secrets.token_urlsafe(48)
        token_file.write_text(value, encoding="utf-8")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "observations").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "reports").mkdir(parents=True, exist_ok=True)
    return settings
