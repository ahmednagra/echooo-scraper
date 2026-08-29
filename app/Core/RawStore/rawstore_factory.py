# app/Core/RawStore/rawstore_factory.py
from functools import lru_cache

from app.Core.RawStore.base_provider import RawStoreProvider
from app.Core.RawStore.Providers.local_provider import LocalRawStoreProvider
from config.settings import settings


@lru_cache(maxsize=1)
def get_rawstore() -> RawStoreProvider:
    if settings.RAWSTORE_PROVIDER == "local":
        return LocalRawStoreProvider(settings.RAWSTORE_LOCAL_PATH)
    raise ValueError(f"Unknown rawstore provider: {settings.RAWSTORE_PROVIDER}")
