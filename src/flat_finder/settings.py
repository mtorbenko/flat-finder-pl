"""The user's search criteria and preferences, stored in settings.json in the data folder."""

import json
from pathlib import Path

from .core import cities
from .core.errors import Problem

FILE = 'settings.json'
SOURCES = ('olx', 'otodom', 'trojmiasto')
DEFAULTS = {
    'city': cities.DEFAULT,
    'budget': 2700,  # whole monthly sum, zł
    'people': 2,
    'min_area': 30,  # m²
    'rooms': [1, 2],  # 4 means "4 or more"
    'require_dishwasher': True,
    'require_bathtub': False,
    'districts': ['Jasień', 'Chełm', 'Suchanino', 'Siedlce', 'Piecki-Migowo'],  # empty: the whole city
    'sources': list(SOURCES),
}


def defaults():
    return json.loads(json.dumps(DEFAULTS))


def _num(value, lo, hi, field):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise Problem('number_needed', field=field) from None
    if not lo <= value <= hi:
        raise Problem('out_of_range', field=field, min=lo, max=hi)
    return int(value) if value == int(value) else value


def validate(data, base=None):
    """Clean settings from `data` laid over `base`, or raise Problem."""
    out = json.loads(json.dumps(base)) if base else defaults()
    if not isinstance(data, dict):
        raise Problem('bad_request')
    if 'budget' in data:
        out['budget'] = _num(data['budget'], 100, 100000, 'budget')
    if 'people' in data:
        out['people'] = int(_num(data['people'], 1, 10, 'people'))
    if 'min_area' in data:
        out['min_area'] = _num(data['min_area'], 0, 500, 'min_area')
    if 'rooms' in data:
        rooms = sorted({int(_num(r, 1, 4, 'rooms')) for r in data['rooms'] or []})
        if not rooms:
            raise Problem('rooms_needed')
        out['rooms'] = rooms
    for key in ('require_dishwasher', 'require_bathtub'):
        if key in data:
            out[key] = bool(data[key])
    if 'city' in data and data['city'] != out.get('city'):
        cities.get(data['city'])
        out['city'], out['districts'] = data['city'], []
    city = cities.CITIES.get(out.get('city')) or cities.get(cities.DEFAULT)
    out['city'] = city['id']
    wanted = set(data['districts'] or []) if 'districts' in data else set(out.get('districts') or [])
    out['districts'] = [name for name in city['by_name'] if name in wanted]
    if 'sources' in data:
        out['sources'] = [s for s in SOURCES if s in set(data['sources'] or [])]
    if not [s for s in out['sources'] if s in city['sources']]:
        out['sources'] = [s for s in SOURCES if s in city['sources']]
    return out


def load(root):
    try:
        return validate(json.loads((Path(root) / FILE).read_text(encoding='utf-8')))
    except (FileNotFoundError, ValueError, TypeError):
        return defaults()


def save(root, data):
    """Apply a partial change; {'reset': True} restores the defaults."""
    current = load(root)
    clean = defaults() if isinstance(data, dict) and data.get('reset') else validate(data, current)
    path = Path(root) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)
    return clean
