# config/settings.py
import os

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    APP_NAME: str = "Echooo Scraper"
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    API_PREFIX: str = "/api"
    API_V1_STR: str = "/api/v1"

    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Raw response store — fetch and parse are separate stages, this is the seam.
    RAWSTORE_PROVIDER: str = os.getenv("RAWSTORE_PROVIDER", "local")
    RAWSTORE_LOCAL_PATH: str = os.getenv("RAWSTORE_LOCAL_PATH", "./.rawstore")
    RAWSTORE_GCS_BUCKET: str = os.getenv("RAWSTORE_GCS_BUCKET", "")

    EGRESS_PROVIDER: str = os.getenv("EGRESS_PROVIDER", "direct")
    RESIDENTIAL_PROXY_URL: str = os.getenv("RESIDENTIAL_PROXY_URL", "")

    FETCH_RUNTIME: str = os.getenv("FETCH_RUNTIME", "asyncio")
    FETCH_CONCURRENCY: int = int(os.getenv("FETCH_CONCURRENCY", "32"))
    FETCH_TIMEOUT_SECONDS: int = int(os.getenv("FETCH_TIMEOUT_SECONDS", "15"))

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
