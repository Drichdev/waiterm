import logging
from logging.handlers import RotatingFileHandler

from rich.logging import RichHandler

from waiterm.config import settings


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("waiterm")
    logger.setLevel(settings.log_level.upper())

    if logger.handlers:
        return logger  # déjà configuré (évite les doublons de handlers)

    file_handler = RotatingFileHandler(
        settings.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    # Utile en debug hors Textual (ex: scripts, tests) : sortie console riche
    if settings.log_level.upper() == "DEBUG":
        rich_handler = RichHandler(rich_tracebacks=True, show_path=False)
        logger.addHandler(rich_handler)

    return logger


logger = setup_logging()
