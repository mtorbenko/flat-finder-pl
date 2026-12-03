"""ogloszenia.trojmiasto.pl (Gdańsk, Gdynia, Sopot): plain pages with structured data, no browser needed."""

import json
import re

from ..core.pricing import clean
from .base import targets

ID, LABEL, KIND = 'trojmiasto', 'Trojmiasto', 'http'
HOSTS = ('ogloszenia.trojmiasto.pl',)
BASE = 'https://ogloszenia.trojmiasto.pl/nieruchomosci-mam-do-wynajecia/mieszkanie'
LINK = re.compile(r'href="(https://ogloszenia\.trojmiasto\.pl/nieruchomosci-mam-do-wynajecia/[^"?#]*-ogl\d+\.html)')


def jobs(city, s):
    """The first page of each district that has its own page; one city page covers the rest."""
    base = f'{BASE}/{city["sources"]["trojmiasto"]["slug"]}/'
    own, whole_city = targets(city, s, 'trojmiasto')
    out = [(name, f'{base}{slug}/', name) for name, slug in own]
    if whole_city:
        out.append((city['name'], base, None))
    return out


def links(page_html):
    return list(dict.fromkeys(LINK.findall(page_html)))


def parse(page_html, url):
    for block in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page_html, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get('@type') == 'Product':
            break
    else:
        raise ValueError('сторінка оголошення змінилась: немає блоку Product')
    meta = re.search(r'<meta[^>]*property="og:description"[^>]*content="([^"]*)', page_html)
    rooms = re.search(r'Liczba pokoi</span>\s*<span[^>]*>\s*(\d+)', page_html)
    price = data.get('offers', {}).get('price')
    return dict(
        title=clean(data.get('name', 'Mieszkanie')),
        description=clean(data.get('description', '')),
        rent=float(price) if price else None,
        area=None,
        rooms=int(rooms.group(1)) if rooms else None,
        location=clean(meta.group(1)) if meta else '',
        url=url,
    )
