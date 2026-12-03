"""otodom.pl, read in the user's visible browser."""

from urllib.parse import urlencode, urlsplit, urlunsplit

from .base import ROOM_WORDS, targets

ID, LABEL, KIND = 'otodom', 'Otodom', 'browser'
HOSTS = ('www.otodom.pl', 'otodom.pl')
NEXT_LINK = 'Go to next Page'


def jobs(city, s):
    """One search per district; districts without an Otodom name share one city-wide search."""
    base = f'https://www.otodom.pl/pl/wyniki/wynajem/mieszkanie/{city["sources"]["otodom"]["path"]}'
    params = urlencode(
        {
            'priceMax': f'{s["budget"]:g}',
            'areaMin': f'{s["min_area"]:g}',
            'roomsNumber': '[' + ','.join(ROOM_WORDS[r].upper() for r in s['rooms']) + ']',
            'limit': '36',
        }
    )
    own, whole_city = targets(city, s, 'otodom')
    out = [(name, f'{base}/{slug}?{params}', name) for name, slug in own]
    if whole_city:
        out.append((city['name'], f'{base}?{params}', None))
    return out


def canonical(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or not p.path.startswith('/pl/oferta/'):
        return None
    return urlunsplit(('https', p.hostname, p.path, '', ''))


def capture(page):
    title, price, description = [
        page.locator(f'[data-cy="{name}"]').inner_text(timeout=15000)
        for name in ('adPageAdTitle', 'adPageHeaderPrice', 'adPageAdDescription')
    ]
    # Only the text before the description: avoids other listings and the mortgage calculator.
    facts = page.locator('body').inner_text().split(title, 1)[-1].split('\nOpis', 1)[0]
    return dict(title=title, price=price, description=description, facts=facts, location=facts)
