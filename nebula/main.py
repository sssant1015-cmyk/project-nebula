"""Main entry point for Project Nebula."""

from __future__ import annotations

import logging
import os
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from .config import APP_NAME, APP_VERSION, DATABASE_PATH, LOG_PATH
from .database import NebulaDatabase
from .discovery_engine import DiscoveryEngine
from .ui.main_window import NebulaMainWindow
from .ui.theme import apply_theme


def setup_logging() -> None:
    """Set up application logging."""
    # A fresh install has no data folder yet, and the log file needs one.
    folder = os.path.dirname(LOG_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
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
        upgraded = database.reclassify_known_algorithms()
        directory = database.import_directory_coins()
        if curated or directory or upgraded:
            logger.info(
                "Curated coins added or filled: %s. Reclassified: %s. "
                "Directory coins added: %s", curated, upgraded, directory)
    except Exception as error:
        # A windowed program has no console, so show the failure and the log
        # path instead of exiting silently.
        logger.exception("Could not open the database")
        QMessageBox.critical(
            None, APP_NAME,
            f"Nebula could not open its database.\n\n{error}\n\n"
            f"The log file is:\n{LOG_PATH}")
        raise

    engine = DiscoveryEngine(database)
    window = NebulaMainWindow(database, engine)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
