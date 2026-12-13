from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables with the APP_ prefix, or from backend/.env."""

    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env")

    data_dir: Path = Path("data")
    cors_origins: list[str] = ["http://localhost:5173"]
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 480
    # Largest video accepted by POST /api/videos (3 GB, to confirm with the lab).
    max_video_bytes: int = 3 * 1024**3
    # Lab folders on the workstation, searched by experiment number (US-30).
    # None means the folder is not configured and nothing is looked up there.
    video_dir: Path | None = None
    trajectories_dir: Path | None = None
    illumination_dir: Path | None = None
    unet_model_dir: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
