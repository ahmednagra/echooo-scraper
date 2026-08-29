# app/Core/Logger.py
import logging
import sys

from config.settings import settings

_handler = logging.StreamHandler(sys.stdout)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(name)s | %(message)s"))

logger = logging.getLogger("echooo_scraper")
logger.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)
if not logger.handlers:
    logger.addHandler(_handler)
