"""olx.pl, read in the user's visible browser."""

import re
from urllib.parse import urlencode, urlsplit, urlunsplit

from .base import ROOM_WORDS, targets

ID, LABEL, KIND = 'olx', 'OLX', 'browser'
HOSTS = ('www.olx.pl', 'olx.pl')
NEXT_LINK = 'Dalej'


def jobs(city, s):
    """One search per district and room count; districts without an OLX id share one city-wide search."""
    base = f'https://www.olx.pl/nieruchomosci/mieszkania/wynajem/{city["sources"]["olx"]["slug"]}/?'
    own, whole_city = targets(city, s, 'olx')
    out = []
    for name, district_id in [*own, (None, None)] if whole_city else own:
        for room in s['rooms']:
            params = {
                'search[filter_float_price:to]': f'{s["budget"]:g}',
                'search[filter_float_m:from]': f'{s["min_area"]:g}',
                'search[filter_enum_rooms][0]': ROOM_WORDS[room],
            }
            if district_id:
                params = {'search[district_id]': district_id, **params}
            out.append((name or city['name'], base + urlencode(params), name))
    return out


def canonical(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or not p.path.startswith('/d/oferta/'):
        return None
    return urlunsplit(('https', p.hostname, p.path, '', ''))


def capture(page):
    title, price, description = [
        page.locator(f'[data-testid="{name}"]').inner_text(timeout=15000)
        for name in ('offer_title', 'ad-price-container', 'ad_description')
    ]
    facts = page.locator('[data-testid="ad-parameters-container"]').inner_text(timeout=10000)
    location = ' '.join(page.locator('a').filter(has_text=re.compile(r'^Wynajem - ')).all_text_contents())
    return dict(title=title, price=price, description=description, facts=facts, location=location)
