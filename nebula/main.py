"""Main entry point for Project Nebula."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from .config import APP_NAME, APP_VERSION, DATABASE_PATH, LOG_PATH
from .database import NebulaDatabase
from .discovery_engine import DiscoveryEngine
from .ui.main_window import NebulaMainWindow
from .ui.theme import apply_theme


def setup_logging() -> None:
    """Set up application logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH),
            logging.StreamHandler(),
        ],
    )


def main() -> None:
    """Run the application."""
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting %s %s", APP_NAME, APP_VERSION)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    apply_theme(app)

    try:
        database = NebulaDatabase(DATABASE_PATH)
        curated = database.ensure_curated_coins()
        directory = database.import_directory_coins()
        if curated or directory:
            logger.info("Added %s curated and %s directory coins",
                        curated, directory)
    except Exception:
        logger.exception("Could not open the database")
        raise

    engine = DiscoveryEngine(database)
    window = NebulaMainWindow(database, engine)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
