"""Where the user's own files live: database, .env, settings, browser profile. Never inside the code."""

import os
import sys
from pathlib import Path

APP = 'flat-finder-pl'


def data_dir():
    if os.environ.get('FLAT_FINDER_HOME'):
        return Path(os.environ['FLAT_FINDER_HOME']).resolve()
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / APP
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / APP
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / APP


ROOT = data_dir()
PORT = int(os.environ.get('FLAT_FINDER_PORT') or 8765)
