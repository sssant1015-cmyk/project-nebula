"""Start the desktop app from a packaged Windows build.

The package uses relative imports, so a build tool needs one plain script to
start. Running this file from the repository also works.
"""

from __future__ import annotations

from nebula.main import main

if __name__ == "__main__":
    main()
