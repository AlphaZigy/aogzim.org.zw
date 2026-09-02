"""
Entry point for Phusion Passenger, which is what cPanel's "Setup Python App"
runs behind the scenes.

Passenger looks for this file in the application root and imports the name
`application` from it. It does not run `manage.py`, so anything the project
needs at start-up has to happen here.

After changing any code on the server, restart the app — either the Restart
button in cPanel, or:

    mkdir -p tmp && touch tmp/restart.txt
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Passenger starts with its own working directory, so the project has to put
# itself on the path before `config` can be imported.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from config.wsgi import application  # noqa: E402  (path set up above)

__all__ = ["application"]
