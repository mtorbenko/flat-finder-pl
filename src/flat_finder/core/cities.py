"""Cities are data: one TOML file each in flat_finder/cities. Sites and districts come from there."""

import re
import tomllib
import unicodedata
from pathlib import Path

from .errors import Problem

FOLDER = Path(__file__).resolve().parent.parent / 'cities'
# Words too common to identify a district on their own.
GENERIC = {
    'gorny',
    'gorna',
    'dolny',
    'male',
    'wielkie',
    'zachodnie',
    'poludnie',
    'polnoc',
    'gdansk',
    'wyspa',
    'nowy',
    'nowa',
    'nowe',
    'stare',
    'stary',
    'miasto',
    'sw',
    'vii',
    'wzgorze',
    'wzgorza',
    'dzialki',
    'kamienna',
    'babie',
    'pustki',
    'maly',
    'wielki',
    'psie',
}


def fold(text):
    text = str(text).lower().replace('ł', 'l')
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))


def _stem(word):
    return word[:-1] if len(word) >= 5 else word


def _patterns(districts):
    """Full names and aliases first; then the first word of a name, split on hyphens."""
    full, parts = [], []
    for d in districts:
        name = fold(d['name'])
        for alias in d.get('aliases', []):
            full.append((d['name'], re.compile(r'\b' + re.escape(fold(alias)))))
        full.append((d['name'], re.compile(r'\b' + re.escape(_stem(name)))))
        for part in re.split(r'[\-.]+', name.split()[0]) if (' ' in name or '-' in name) else []:
            if len(part) >= 4 and part not in GENERIC:
                parts.append((d['name'], re.compile(r'\b' + re.escape(_stem(part)))))
    return full, parts


def _load():
    cities = {}
    for path in sorted(FOLDER.glob('*.toml')):
        data = tomllib.loads(path.read_text(encoding='utf-8'))
        districts = data.get('districts', [])
        cities[path.stem] = {
            'id': path.stem,
            'name': data['name'],
            'sources': data.get('sources', {}),
            'districts': districts,
            'by_name': {d['name']: d for d in districts},
            'patterns': _patterns(districts),
        }
    return cities


CITIES = _load()
DEFAULT = 'gdansk'


def get(city_id):
    if city_id not in CITIES:
        raise Problem('unknown_city')
    return CITIES[city_id]


def detect_district(city_id, text):
    """District named earliest in the text; full names win over name parts, longer names over shorter."""
    folded = fold(text)
    for patterns in CITIES.get(city_id, {'patterns': ()})['patterns']:
        hits = [(m.start(), -len(m.group()), name) for name, rx in patterns for m in [rx.search(folded)] if m]
        if hits:
            return min(hits)[2]
    return None


def public():
    """What the interface needs to offer a choice of city, sites and districts."""
    return [
        {
            'id': c['id'],
            'name': c['name'],
            'sources': sorted(c['sources']),
            'districts': [
                {'name': d['name'], 'own_search': bool(d.get('olx') and d.get('otodom'))} for d in c['districts']
            ],
        }
        for c in sorted(CITIES.values(), key=lambda c: c['name'])
    ]
