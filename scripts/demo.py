"""Run the interface on made-up listings, without visiting any site.

    .venv/bin/python scripts/demo.py            # opens http://127.0.0.1:8766
    .venv/bin/python scripts/demo.py --screenshots docs/images

The listings below are invented for demonstration. The data lives in a temporary folder that is
deleted on exit, so the demo never touches your own search.
"""

import argparse
import os
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

PORT = 8766
LISTINGS = [
    # (source, title, description, rent, url)
    (
        'olx',
        'Jasna kawalerka przy parku, Siedlce 34 m2',
        'Czynsz najmu 2100 zł + czynsz administracyjny 450 zł. '
        'Prąd według zużycia. Kuchnia ze zmywarką, łazienka z wanną. Kaucja 2100 zł.',
        2100,
    ),
    (
        'otodom',
        '2 pokoje z balkonem, Wrzeszcz Górny, 41 m2',
        'Wynajem 2300 zł, opłaty administracyjne 520 zł. '
        'Internet 60 zł miesięcznie. W kuchni zmywarka. Kaucja dwumiesięczna.',
        2300,
    ),
    (
        'trojmiasto',
        'Mieszkanie 2 pokoje, Piecki-Migowo, 45 m2',
        'Czynsz najmu 2400 zł, czynsz administracyjny 380 zł '
        'zimą, 320 zł latem. Zmywarka, prysznic. Opcjonalnie miejsce postojowe 150 zł.',
        2400,
    ),
    (
        'olx',
        'Kawalerka po remoncie, Suchanino 31 m2',
        'Cena najmu 1950 zł. Opłaty ok. 400 zł uśredniając przez cały '
        'rok + prąd. Zmywarka w zabudowie. Kaucja 2000 zł.',
        1950,
    ),
    (
        'otodom',
        'Nowe 2 pokoje, Chełm 38 m2, wszystko w cenie',
        'Cena 2650 zł, wszystkie opłaty są wliczone w cenę. Zmywarka, pralka, wanna.',
        2650,
    ),
    (
        'olx',
        'Przytulne 2 pokoje, Zaspa-Młyniec 44 m2',
        'Wynajmę mieszkanie 2300 zł + opłaty. Kuchnia z oknem, zmywarka. Blisko tramwaju.',
        2300,
    ),
    ('trojmiasto', 'Kawalerka Strzyża 29 m2', 'Wynajem 1800 zł + czynsz administracyjny 350 zł. Zmywarka.', 1800),
    (
        'otodom',
        '3 pokoje dla rodziny, Oliwa 62 m2',
        'Czynsz najmu 3400 zł + opłaty administracyjne 700 zł. Zmywarka, wanna, ogródek.',
        3400,
    ),
    ('olx', 'Pokój w mieszkaniu studenckim, Wrzeszcz', 'Pokój 900 zł za osobę, media wliczone.', 900),
    (
        'trojmiasto',
        'Mieszkanie 2 pokoje bez zmywarki, Aniołki 40 m2',
        'Wynajem 2200 zł, czynsz administracyjny 480 zł. Brak zmywarki, prysznic.',
        2200,
    ),
    ('otodom', 'Studio na doby, Śródmieście', 'Wynajem krótkoterminowy, 250 zł za dobę.', 250),
    (
        'olx',
        'Duże 2 pokoje z garażem, Wzgórze Mickiewicza 52 m2',
        'Wynajem 2500 zł, czynsz administracyjny 650 zł, garaż w cenie. Zmywarka. Kaucja 3000 zł.',
        2500,
    ),
]


def seed(root):
    """Fill a fresh data folder with the invented listings and a couple of marks."""
    from flat_finder import settings
    from flat_finder.core.pricing import extract
    from flat_finder.store import db

    (root / '.env').write_text('AI_PROVIDER=off\n', encoding='utf-8')
    settings.save(root, {'budget': 3000, 'districts': []})
    keys = []
    for number, (source, title, description, rent) in enumerate(LISTINGS, 1):
        item = extract(title, description, rent, url=f'https://example.invalid/oferta/{number}')
        keys.append(db.upsert_listing(item, source, 'gdansk', seen_at=f'2026-11-{10 + number % 9:02d} 12:00'))
    db.set_mark(keys[0], fav=True, note='Перегляд у суботу о 12:00', contact='viewing')
    db.set_mark(keys[1], contact='written')
    db.kv_set(
        'search',
        {
            'running': False,
            'message': 'Пошук завершено, перевірено 12',
            'found': 12,
            'errors': [],
            'updated': '2026-11-20 18:30',
        },
    )


def screenshots(url, folder):
    from playwright.sync_api import sync_playwright

    folder.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, size, scheme in [
            ('desktop', (1440, 900), 'light'),
            ('desktop-dark', (1440, 900), 'dark'),
            ('mobile', (390, 844), 'light'),
        ]:
            page = browser.new_page(
                viewport=dict(width=size[0], height=size[1]), color_scheme=scheme, device_scale_factor=2
            )
            page.goto(url)
            page.wait_for_selector('[role=option]')
            if name == 'mobile':
                page.locator('[role=option]').first.click()
                page.wait_for_timeout(500)
            page.screenshot(path=str(folder / f'{name}.png'))
            print('saved', folder / f'{name}.png')
        browser.close()


def main():
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument('--screenshots', type=Path, help='save screenshots to this folder and exit')
    args = options.parse_args()

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        os.environ['FLAT_FINDER_HOME'], os.environ['FLAT_FINDER_PORT'] = str(root), str(PORT)
        browsers = Path(__file__).resolve().parent.parent / '.browsers'
        if browsers.is_dir():
            os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(browsers))
        import uvicorn

        from flat_finder.api.server import api

        seed(root)
        server = uvicorn.Server(uvicorn.Config(api, host='127.0.0.1', port=PORT, log_level='warning'))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.05)
        url = f'http://127.0.0.1:{PORT}'
        try:
            if args.screenshots:
                screenshots(url, args.screenshots)
            else:
                print(f'Demo: {url} (Ctrl+C to stop)')
                webbrowser.open(url)
                thread.join()
        except KeyboardInterrupt:
            pass
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == '__main__':
    sys.exit(main())
