import logging
from logging.handlers import RotatingFileHandler

from .config import Config


def setup_logging(config: Config):
    config.log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=config.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[
            RotatingFileHandler(
                config.log_dir / "drm.log", maxBytes=10_000_000, backupCount=5, encoding="utf-8"
            ),
            logging.StreamHandler(),
        ],
    )
