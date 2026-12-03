"""Find a house for New Year's Eve (31 Dec - 2 Jan) for a big group in Pomorskie, from OLX Noclegi.

A one-off companion to the flat finder. It walks the Noclegi category with the site's own "20 guests"
filter, alone and with a few search words, until the results end. It opens each listing in the same
visible browser the main program uses, asks the AI about the promising ones and keeps a page of
everything found next to this file, refreshed as it goes. Ctrl+C stops it; the next run carries on.

    double-click sylwester/Sylwester.command      (macOS)
    .venv/bin/python sylwester/sylwester.py       (from the project folder; --show only rebuilds the page)

Close the main program's search first: both use the same browser profile.
"""

import argparse
import hashlib
import html
import os
import re
import time
import webbrowser
from pathlib import Path
from string import Template

from flat_finder import paths
from flat_finder.ai import parser as ai
from flat_finder.sources import olx
from flat_finder.sources.base import Blocked
from flat_finder.sources.collector import CARDS, PAUSE_BROWSER, visit
from flat_finder.store import db

HERE = Path(__file__).resolve().parent
PAGE, TEMPLATE = HERE / 'sylwester.html', Template((HERE / 'template.html').read_text(encoding='utf-8'))

# The program keeps its own Chromium next to the code, so the script needs no extra setup.
if (HERE.parent / '.browsers').is_dir():
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(HERE.parent / '.browsers'))

PEOPLE = 20
SMALL = 12  # a title that names a group under this size is noted but not opened
QUERIES = ('', 'dom', 'sylwester')  # '' is the whole category
CATEGORY = 'https://www.olx.pl/noclegi/noclegi-polska/pomorskie/'  # leaves out workers' quarters
GUESTS = 'search%5Bfilter_enum_roomsize%5D%5B0%5D=twenty'  # the site's own filter; 20 is its largest value
MAX_PAGES = 25  # OLX shows no more than this for one search
STORE_KEY = 'nye'

SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': [
        'capacity',
        'whole_place',
        'sauna',
        'free_dec31_jan2',
        'price_per_night',
        'price_for_new_year',
        'price_note',
        'summary',
    ],
    'properties': {
        'capacity': {'type': ['integer', 'null']},
        'whole_place': {'type': ['boolean', 'null']},
        'sauna': {'type': ['boolean', 'null']},
        'free_dec31_jan2': {'type': ['boolean', 'null']},
        'price_per_night': {'type': ['number', 'null']},
        'price_for_new_year': {'type': ['number', 'null']},
        'price_note': {'type': 'string'},
        'summary': {'type': 'string'},
    },
}
PROMPT = """A group of {people} people wants one place for New Year's Eve, 31 December to 2 January (2 nights).
Read this Polish lodging listing and return facts only from the text; use null when the text does not say.
capacity: the most people the whole place sleeps.
whole_place: true if the group gets the whole house or all cabins.
sauna: true/false only if stated.
free_dec31_jan2: true only if the text says New Year's Eve or these dates are free, false if it says they are taken.
price_per_night: PLN for the whole place per night; multiply a per-person price by capacity and say so in price_note.
price_for_new_year: PLN for the whole New Year's stay if the text names such a price.
price_note: short Ukrainian note on how the price is counted.
summary: one or two Ukrainian sentences for the organiser.
Advertised price on the card: {price}.

TITLE: {title}
TEXT:
{text}"""

GROUP = re.compile(r'(\d{1,3})\s*[-–]?\s*(?:os[oó]b|osobow|os\.|miejsc|gości)')
ROOMS = re.compile(r'pokoj|pokój|pokoi|apartament|kwater|pensjonat|hotel|hostel|domki|domków|pracowni', re.I)
HOUSE = re.compile(r'\b(?:dom|willa|rezydencj|dworek|chata|chałup|stodoł)\w*|na wyłączność|cały obiekt|cały dom', re.I)
PER_PERSON = re.compile(r'za osob|od osoby|/\s*os\b|zł\s*os\b|os\.?\s*/\s*dob|za łóżko|od łóżka', re.I)
PLACE = re.compile(r'\n([^\n]+) - (?:Dzisiaj|Odświeżono|\d)')


# ---------- reading a listing ----------


def biggest_group(text):
    """The largest head count the text mentions, or None."""
    found = [int(n) for n in GROUP.findall(text.lower()) if 2 <= int(n) <= 120]
    return max(found) if found else None


def worth_asking(text):
    group = biggest_group(text)
    return group >= 14 if group else bool(re.search(r'grup|imprez|duż[yae]', text.lower()))


def ask(title, text, price):
    """The AI's reading of one listing, asked once and kept in the program's database."""
    key = 'nye:' + hashlib.sha256(f'{title}\n{text}'.encode()).hexdigest()
    cached = db.ai_get(key)
    if cached:
        return cached
    prompt = PROMPT.format(people=PEOPLE, price=price, title=title, text=text[:8000])
    answer, model = ai.ask_json(paths.ROOT, prompt, SCHEMA)
    db.ai_put(key, answer, model)
    return answer


# ---------- judging a listing ----------


def sleeps(row):
    return (row.get('ai') or {}).get('capacity') or row.get('group') or 0


def has_sauna(row):
    stated = (row.get('ai') or {}).get('sauna')
    return stated if stated is not None else ('saun' in row['text'].lower() or None)


def one_house(row):
    """One building for the whole group, priced as a whole: not rooms, apartments, cabins or beds."""
    title = row['title']
    if ROOMS.search(title) or PER_PERSON.search(f'{title} {row.get("price", "")}'):
        return False
    if (row.get('ai') or {}).get('whole_place') is False:
        return False
    return bool(HOUSE.search(title)) and not PER_PERSON.search(row.get('text', '')[:1500])


def wanted(row):
    return one_house(row) and sleeps(row) >= PEOPLE


def score(row):
    """Higher is better: fits the group, free on the dates, has a sauna."""
    free = (row.get('ai') or {}).get('free_dec31_jan2')
    capacity = sleeps(row)
    return (
        4 * (capacity >= PEOPLE)
        + 2 * (PEOPLE > capacity >= 14)
        + 3 * (free is True)
        - 6 * (free is False)
        + 1 * bool(has_sauna(row))
    )


# ---------- the page ----------


def _cell(value):
    if value is None:
        return '—'
    if isinstance(value, bool):
        return 'так' if value else 'ні'
    return html.escape(str(value))


def _money(value):
    return '—' if value is None else f'{value:,.0f} zł'.replace(',', ' ')


def _row_html(row):
    answer = row.get('ai') or {}
    facts = [
        ('Людей', _cell(sleeps(row) or None)),
        ('Сауна', _cell(has_sauna(row))),
        ('Вільно 31–2', _cell(answer.get('free_dec31_jan2'))),
        ('Ціна на OLX', html.escape(row['price']) or '—'),
        ('За ніч, увесь будинок', _money(answer.get('price_per_night'))),
        ('За Новий рік', _money(answer.get('price_for_new_year'))),
    ]
    note = answer.get('summary') or ('' if row.get('ai') else 'AI не питали: група замала або не вказана')
    note = ' '.join(filter(None, [answer.get('price_note'), note]))
    cells = ''.join(f'<td class="fact" data-label="{label}">{value}</td>' for label, value in facts)
    title = html.escape(row['title'])
    link = f'<a href="{html.escape(row["url"])}" target="_blank" rel="noopener">{title}</a>'
    kind = 'house' if wanted(row) else 'other'
    place = html.escape(row['place'])
    return (
        f'<tr class="{kind}"><td class="name">{link}<small>{place}</small></td>'
        f'{cells}<td class="note">{html.escape(note)}</td></tr>'
    )


def page_html(rows, live=None):
    """The whole page. While a search runs it refreshes itself every few seconds."""
    status = (
        f'<p class="live">● {html.escape(live)}. Сторінка оновлюється сама кожні 5 секунд</p>'
        if live
        else '<p>Пошук завершено або зупинено.</p>'
    )
    return TEMPLATE.substitute(
        refresh='<meta http-equiv="refresh" content="5">' if live else '',
        status=status,
        people=PEOPLE,
        total=len(rows),
        houses=sum(map(wanted, rows)),
        rows='\n'.join(_row_html(row) for row in sorted(rows, key=score, reverse=True)),
    )


def write_page(rows, live=None, show=False):
    shown = [row for row in rows.values() if not row.get('small')]
    tmp = PAGE.with_suffix('.tmp')
    tmp.write_text(page_html(shown, live), encoding='utf-8')
    tmp.replace(PAGE)  # the browser never reads a half-written page
    if show:
        webbrowser.open(PAGE.as_uri())
    return shown


# ---------- the search ----------


def search_url(query, page):
    return f'{CATEGORY}{f"q-{query}/" if query else ""}?{GUESTS}&page={page}'


class Search:
    """One run over every search phrase and page, remembering what it has seen between runs."""

    def __init__(self, limit=None):
        self.rows = db.kv_get(STORE_KEY) or {}
        self.limit, self.opened, self.skipped = limit, 0, 0
        self.use_ai = ai.enabled(paths.ROOT)

    def full(self):
        return self.limit is not None and self.opened >= self.limit

    def save(self, live=None):
        db.kv_set(STORE_KEY, self.rows)
        write_page(self.rows, live)

    def run(self, search, detail):
        for query in QUERIES:
            seen = set()
            for number in range(1, MAX_PAGES + 1):
                if self.full():
                    return
                visit(search, search_url(query, number))
                cards = search.locator('a[href*="/oferta/"]').evaluate_all(CARDS)
                links = {olx.canonical(card['url']) for card in cards} - {None}
                if not links or links <= seen:  # past the last page OLX shows it again
                    break
                seen |= links
                where = f'{query or "вся категорія"}, сторінка {number}'
                print(f'— {where}: {len(links)} оголошень', flush=True)
                self.save(f'Шукаю: {where}')
                for card in cards:
                    self.consider(card, detail, where)

    def consider(self, card, detail, where):
        link = olx.canonical(card['url'])
        if not link or link in self.rows or self.full():
            return
        title = next((line.strip() for line in card['text'].splitlines() if line.strip()), '')
        place = (PLACE.search(card['text']) or [None, ''])[1]
        group = biggest_group(title)
        if group and group < SMALL:  # clearly too small: remember it without opening it
            self.rows[link] = dict(url=link, title=title, price='', place=place, text='', group=group, small=True)
            self.skipped += 1
            return
        try:
            visit(detail, link)
            page = olx.capture(detail)
        except Blocked:
            raise
        except Exception as error:
            print('пропущено:', link, str(error).splitlines()[0], flush=True)
            return
        self.rows[link] = self.read(link, place, page)
        self.opened += 1
        self.save(f'Шукаю: {where}, відкрито {self.opened}')
        row = self.rows[link]
        print(f'{self.opened}. {row["title"][:70]} · людей: {row["group"]} · AI: {"так" if "ai" in row else "ні"}')
        time.sleep(PAUSE_BROWSER)

    def read(self, link, place, page):
        text = page['description'] + '\n' + page['facts']
        title = page['title'].strip()
        row = dict(
            url=link,
            title=title,
            price=' '.join(page['price'].split()),
            place=place,
            text=text,
            group=biggest_group(f'{title} {text}'),
        )
        if self.use_ai and worth_asking(f'{title} {text}'):
            try:
                row['ai'] = ask(title, text, row['price'])
            except Exception as error:
                print('AI не відповів:', getattr(error, 'code', error), flush=True)
                self.use_ai = not isinstance(error, ai.AIUnavailable)
        return row


def run(limit=None):
    from playwright.sync_api import sync_playwright

    search = Search(limit)
    write_page(search.rows, 'Запускаю пошук', show=True)
    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(str(paths.ROOT / 'browser-profile'), headless=False)
            try:
                search.run(context.new_page(), context.new_page())
            finally:
                context.close()
    except Blocked as error:
        print('OLX зупинив доступ, спробуй пізніше:', error, flush=True)
    except KeyboardInterrupt:
        print('Зупинено. Наступний запуск продовжить.', flush=True)
    finally:
        search.save()
        shown = write_page(search.rows)
        print(
            f'Відкрито нових: {search.opened}, пропущено як замалі: {search.skipped}, '
            f'у таблиці: {len(shown)}. Результат: {PAGE}',
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--limit', type=int, help='stop after opening this many new listings')
    parser.add_argument('--show', action='store_true', help='only rebuild the page from what is already collected')
    options = parser.parse_args()
    if options.show:
        write_page(db.kv_get(STORE_KEY) or {}, show=True)
        print('Таблиця:', PAGE)
    else:
        run(options.limit)


if __name__ == '__main__':
    main()
