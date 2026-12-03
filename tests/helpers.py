"""Every test works in its own empty data folder and never reads the developer's files."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flat_finder import app, paths
from flat_finder.ai import parser


class HomeCase(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.root = Path(self._dir.name)
        self._patches = [
            patch.object(paths, 'ROOT', self.root),
            patch.dict(os.environ, dict.fromkeys(parser.ENV_KEYS, '')),
            patch.object(app, 'SEARCH', None),
            # No test may open a real browser or visit a site by accident.
            patch.object(app.subprocess, 'Popen', side_effect=AssertionError('a test tried to start a real search')),
        ]
        for p in self._patches:
            p.start()
        parser._exhausted.clear()
        parser._down_until = 0.0
        app.AI_SKIP.clear()
        app.AI_STOP.clear()
        app.AI.update(running=False, pending=0, error=None)

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._dir.cleanup()

    def use_ai(self):
        (self.root / '.env').write_text('AI_PROVIDER=ollama\nAI_MIN_INTERVAL=0\n')


def facts(url, **changes):
    """A stored listing that passes the default criteria."""
    base = dict(
        url=url,
        title='Mieszkanie ' + url,
        description='Opis ' + url,
        city='gdansk',
        district='Jasień',
        area=40,
        rooms=2,
        rent=2000,
        admin=300,
        total=2300,
        extras=[],
        dishwasher=True,
        bathtub=False,
        flags=[],
        notes=[],
        all_included=False,
    )
    base.update(changes)
    return base
