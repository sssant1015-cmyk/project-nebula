"""Entry point for the packaged Windows program.

PyInstaller runs this file as ``__main__``. A module inside the package cannot
use its relative imports in that role, so the launcher imports the package
first and then starts the app.
"""

from nebula.main import main

if __name__ == "__main__":
    main()
