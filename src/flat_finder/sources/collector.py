"""The one loop that visits sites. Runs as its own process: python -m flat_finder.sources.collector --run N

Rules that hold for every adapter and are not theirs to change:
- a visible browser with its own profile; no proxies, no stealth, no CAPTCHA solving;
- when a site asks to confirm access or answers 403/429, that site is dropped for this run;
- at most `pages` result pages and `limit` listings per search, with a pause between listings.
"""

import argparse
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from .. import paths
from .. import settings as user_settings
from ..ai.parser import SSL_CONTEXT
from ..core import cities
from ..core.errors import note
from ..core.pricing import amount, extract, norm
from ..store import db
from . import ALL
from .base import Blocked

PAUSE_BROWSER, PAUSE_HTTP = 2, 1
USER_AGENT = 'flat-finder-pl (personal rental search, one visible browser, github.com)'
BLOCK_WORDS = ('verify you are human', 'access denied', '403 error', 'potwierdz, ze jestes', 'potwierdź, że jesteś')
NO_RESULTS = re.compile(r'nie znale[zź]liśmy|brak ogłoszeń|brak wyników|\b0 ogłoszeń\b', re.I)
PRICE = re.compile(r'(\d[\d \xa0]*(?:[,.]\d{2})?)\s*(?:zł|PLN)')


class Stopped(Exception):
    pass


class Run:
    """Progress of one search, shared with the server through the database.

    Plain pages and the browser are read at the same time, so each keeps its own line of the message.
    """

    def __init__(self, run_id):
        self.id, self.found, self.errors = run_id, 0, []
        self.lines, self.lock = {}, threading.Lock()

    def say(self, message, part='all', running=True):
        with self.lock:
            self.lines[part] = message
            if part == 'all':
                self.lines = {'all': message}
            db.kv_set(
                'search',
                {
                    'run_id': self.id,
                    'running': running,
                    'message': ' · '.join(self.lines.values()),
                    'found': self.found,
                    'errors': self.errors,
                    'updated': db.now(),
                },
            )

    def count(self):
        with self.lock:
            self.found += 1

    def error(self, where, problem):
        with self.lock:
            self.errors.append(f'{where}: {problem}')
        print(self.errors[-1], flush=True)

    def check_stop(self):
        if db.kv_get('stop') == self.id:
            raise Stopped


def raw_from_capture(d, url):
    """Fields read from a listing page in the browser, as the parser expects them."""
    price = PRICE.search(d['price'])
    if not price or not d['description'].strip():
        raise ValueError('не знайдено ціну або опис; оголошення пропущено')
    facts = norm(d.get('facts', ''))
    area = re.search(r'powierzchnia\s*:?\s*(\d+(?:[,.]\d+)?)', facts)
    rooms = re.search(r'liczba pokoi\s*:?\s*(\d+)', facts)
    # Structured fields go after the seller's text so that seasonal fees in the text win.
    return dict(
        title=d['title'],
        description=d['description'] + '\n' + d.get('facts', ''),
        rent=amount(price.group(1)),
        area=amount(area.group(1)) if area else None,
        rooms=int(rooms.group(1)) if rooms else None,
        location=d.get('location', ''),
        url=url,
    )


def keep(raw, source, city, district, run):
    """Parse one listing and store it."""
    item = extract(
        raw['title'],
        raw['description'],
        raw['rent'],
        raw['area'],
        raw['rooms'],
        raw['location'],
        raw['url'],
        city['id'],
    )
    shared = city['by_name'].get(district, {}).get('shared', {}).get(source.ID) if district else None
    if shared:
        item['flags'].append(note('district_shared', site=source.LABEL, other=shared))
    db.upsert_listing(item, source.ID, city['id'], run.id)
    run.count()
    print(f'{source.LABEL}: {item["title"]} — {item["total"]} zł', flush=True)
    return item


def too_far(card_text, s):
    """Skip only listings whose card clearly breaks the budget or the area; the description decides the rest."""
    price = re.search(r'(\d[\d \xa0]*)\s*zł', card_text)
    area = re.search(r'(\d+(?:[,.]\d+)?)\s*m[²2]', card_text)
    return bool((price and amount(price.group(1)) > s['budget']) or (area and amount(area.group(1)) < s['min_area']))


# ---------- sites read as plain pages ----------


def fetch(url, hosts):
    p = urlsplit(url)
    if p.scheme != 'https' or p.hostname not in hosts:
        raise ValueError('непідтримувана адреса')
    try:
        with urlopen(Request(url, headers={'User-Agent': USER_AGENT}), timeout=25, context=SSL_CONTEXT) as response:
            return response.read(8_000_000).decode('utf-8', 'replace')
    except HTTPError as error:
        if error.code in (403, 429):
            raise Blocked(f'сайт відповів HTTP {error.code}; збір на ньому зупинено') from error
        raise RuntimeError(f'HTTP {error.code}') from error
    except URLError as error:
        raise RuntimeError(f'немає зв’язку: {error.reason}') from error


def collect_http(source, city, s, run, limit):
    seen = set()
    for place, url, district in source.jobs(city, s):
        where = f'{source.LABEL} · {place}'
        run.say(f'{where}: шукаю', 'pages')
        try:
            found = [link for link in source.links(fetch(url, source.HOSTS)) if link not in seen]
        except Blocked as error:
            run.error(where, error)
            return
        except Exception as error:
            run.error(where, error)
            continue
        if not found:
            run.error(where, 'не знайдено посилань; можливо, сторінка змінилась')
        done = 0
        for link in found[:limit]:
            run.check_stop()
            seen.add(link)
            try:
                keep(source.parse(fetch(link, source.HOSTS), link), source, city, district, run)
                done += 1
                run.say(f'{where}: перевірено {done}', 'pages')
            except Blocked as error:
                run.error(where, error)
                return
            except Exception as error:
                run.error(link, error)
            time.sleep(PAUSE_HTTP)


# ---------- sites read in the visible browser ----------


def visit(page, url):
    response = page.goto(url, wait_until='domcontentloaded', timeout=45000)
    if response and response.status in (403, 429):
        raise Blocked(f'сайт відповів HTTP {response.status}; збір на ньому зупинено')
    if response and response.status >= 400:
        raise RuntimeError(f'HTTP {response.status}')
    text = page.locator('body').inner_text(timeout=15000)[:2500].lower()
    if any(word in text for word in BLOCK_WORDS):
        raise Blocked('сайт просить підтвердити доступ; збір на ньому зупинено без обходу захисту')


# Each result link with the text of its card: price and area can be read before opening the listing.
CARDS = (
    '(els) => els.map(e => ({url: e.href, text: '
    '(e.closest("article") || e.closest("[data-cy=\\"l-card\\"]") || e.parentElement.parentElement).innerText}))'
)


def collect_browser(source, city, s, run, search, detail, pages, limit, seen):
    for place, url, district in source.jobs(city, s):
        where = f'{source.LABEL} · {place}'
        run.check_stop()
        run.say(f'{where}: шукаю', 'browser')
        try:
            visit(search, url)
            count = 0
            for page_number in range(pages):
                # A page without results must not fall back to unrelated recommendations.
                if NO_RESULTS.search(search.locator('body').inner_text(timeout=15000)):
                    break
                search.locator('a[href*="/oferta/"]').first.wait_for(timeout=20000)
                for card in search.locator('a[href*="/oferta/"]').evaluate_all(CARDS):
                    link = source.canonical(card['url'])
                    if not link or link in seen:
                        continue
                    seen.add(link)
                    if too_far(card['text'], s):
                        continue
                    run.check_stop()
                    try:
                        visit(detail, link)
                        keep(raw_from_capture(source.capture(detail), link), source, city, district, run)
                        count += 1
                        run.say(f'{where}: перевірено {count}', 'browser')
                    except Blocked:
                        raise
                    except Exception as error:
                        run.error(link, str(error).splitlines()[0])
                    time.sleep(PAUSE_BROWSER)
                    if count >= limit:
                        break
                if count >= limit or page_number + 1 >= pages:
                    break
                next_link = search.get_by_role('link', name=source.NEXT_LINK, exact=True)
                href = next_link.get_attribute('href') if next_link.count() == 1 else None
                if not href:
                    break
                visit(search, urljoin(search.url, href))
        except Blocked as error:
            run.error(where, error)
            return
        except Stopped:
            raise
        except Exception as error:
            run.error(where, str(error).splitlines()[0])


def collect_pages(sources, city, s, run, limit, stopped):
    """Sites read as plain pages; runs beside the browser so the window opens at once."""
    try:
        for source in sources:
            collect_http(source, city, s, run, limit)
    except Stopped:
        stopped.set()
    except Exception as error:
        run.error('Сторінки', error)


def run_search(run_id, pages=2, limit=30):
    s = user_settings.load(paths.ROOT)
    city = cities.get(s['city'])
    active = [ALL[name] for name in s['sources'] if name in city['sources']]
    run, stopped = Run(run_id), threading.Event()
    run.say('Починаю пошук')
    plain = threading.Thread(
        target=collect_pages, args=([x for x in active if x.KIND == 'http'], city, s, run, limit, stopped)
    )
    plain.start()
    try:
        browser_sources = [x for x in active if x.KIND == 'browser']
        if browser_sources:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError:
                run.error('Браузер', 'Playwright не встановлено; запусти програму через Start')
                browser_sources = []
        if browser_sources:
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(str(paths.ROOT / 'browser-profile'), headless=False)
                try:
                    search, detail, seen = context.new_page(), context.new_page(), set()
                    for source in browser_sources:
                        collect_browser(source, city, s, run, search, detail, pages, limit, seen)
                finally:
                    context.close()
    except Stopped:
        stopped.set()
    except Exception as error:
        run.error('Браузер', str(error).splitlines()[0])
    finally:
        plain.join()
        db.run_finish(run_id, run.found, run.errors, stopped.is_set())
        run.say('Пошук зупинено' if stopped.is_set() else f'Пошук завершено, перевірено {run.found}', running=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=int, required=True)
    parser.add_argument('--pages', type=int, default=2)
    parser.add_argument('--limit', type=int, default=30)
    args = parser.parse_args()
    run_search(args.run, args.pages, args.limit)
