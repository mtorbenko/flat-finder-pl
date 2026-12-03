"""One-time move from the first versions, which kept JSON files next to the code."""

import json
import shutil
from pathlib import Path

from .. import paths
from ..core import cities
from ..core.pricing import extract
from . import db

SOURCES = {'OLX': 'olx', 'Otodom': 'otodom'}


def _read(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return default


def looks_legacy(folder):
    return any((Path(folder) / name).exists() for name in ('results.json', 'browser-results.json'))


def import_from(folder):
    """Bring listings, AI answers, settings, the key and the browser profile into the data folder. Old files stay."""
    folder, root = Path(folder), Path(paths.ROOT)
    root.mkdir(parents=True, exist_ok=True)
    for name in ('.env', 'settings.json'):
        if (folder / name).exists() and not (root / name).exists():
            shutil.copy2(folder / name, root / name)
    if (folder / 'browser-profile').is_dir() and not (root / 'browser-profile').exists():
        shutil.move(str(folder / 'browser-profile'), str(root / 'browser-profile'))
    for key, entry in _read(folder / 'ai-cache.json', {}).items():
        if isinstance(entry, dict) and isinstance(entry.get('data'), dict):
            db.ai_put(key, entry['data'])
    old = {}
    results = _read(folder / 'results.json', {})
    for x in [
        *(results.get('items', []) if isinstance(results, dict) else []),
        *_read(folder / 'browser-results.json', []),
    ]:
        if isinstance(x, dict) and x.get('description'):
            old[x.get('url') or id(x)] = x
    for x in old.values():
        # Facts are read again from the saved text, so old and new listings have the same shape.
        item = extract(
            x.get('title', ''),
            x['description'],
            x.get('rent'),
            x.get('area'),
            x.get('rooms'),
            x.get('location') or x.get('district') or '',
            x.get('url', ''),
            cities.DEFAULT,
        )
        source = 'manual' if x.get('manual') else SOURCES.get(x.get('source'), 'trojmiasto')
        db.upsert_listing(item, source, cities.DEFAULT, seen_at=x.get('checked'))
    return len(old)
