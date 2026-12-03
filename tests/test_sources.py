import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from helpers import HomeCase

from flat_finder import settings
from flat_finder.core import cities
from flat_finder.sources import ALL, collector, olx, otodom, trojmiasto
from flat_finder.sources.base import Blocked
from flat_finder.store import db

GDANSK = cities.get('gdansk')
PAGE = """<html><head><meta property="og:description" content="Gdańsk Jasień, ul. Przykładowa">
<script type="application/ld+json">{"@type":"Product","name":"Mieszkanie 2 pokoje",
"description":"Czynsz administracyjny 500 zł. Zmywarka. 40 m2","offers":{"price":"2000"}}</script>
</head><body><span>Liczba pokoi</span> <span class="x"> 2</span></body></html>"""
LIST = (
    '<a href="https://ogloszenia.trojmiasto.pl/nieruchomosci-mam-do-wynajecia/a-ogl1.html">a</a>'
    '<a href="https://ogloszenia.trojmiasto.pl/nieruchomosci-mam-do-wynajecia/b-ogl2.html?x=1">b</a>'
    '<a href="https://ogloszenia.trojmiasto.pl/nieruchomosci-mam-do-wynajecia/a-ogl1.html">again</a>'
    '<a href="https://evil.test/nieruchomosci-mam-do-wynajecia/c-ogl3.html">c</a>'
)


def fake_playwright():
    """Stands in for the real browser: opens nothing."""
    from unittest.mock import MagicMock

    module = MagicMock()
    module.sync_playwright.return_value.__enter__.return_value = MagicMock()
    return module


class SearchUrlTests(unittest.TestCase):
    def test_default_gdansk_searches(self):
        s = settings.defaults()
        jobs = olx.jobs(GDANSK, s)
        self.assertEqual(len(jobs), 10)
        for _, url, district in jobs:
            q = parse_qs(urlsplit(url).query)
            self.assertEqual((q['search[filter_float_price:to]'], q['search[filter_float_m:from]']), (['2700'], ['30']))
            self.assertIn(q['search[filter_enum_rooms][0]'][0], ['one', 'two'])
            self.assertIn('search[district_id]', q)
            self.assertIsNotNone(district)
        jobs = otodom.jobs(GDANSK, s)
        self.assertEqual(len(jobs), 5)
        q = parse_qs(urlsplit(jobs[0][1]).query)
        self.assertEqual((q['roomsNumber'], q['priceMax'], q['areaMin']), (['[ONE,TWO]'], ['2700'], ['30']))
        self.assertTrue(any('/piecki--migowo?' in url for _, url, _ in jobs))
        self.assertEqual(
            sorted(url.rsplit('/', 2)[1] for _, url, _ in trojmiasto.jobs(GDANSK, s)),
            ['chelm', 'jasien', 'morena', 'siedlce', 'suchanino'],
        )

    def test_district_without_site_id_adds_one_city_search(self):
        s = settings.validate(
            {'districts': ['Jasień', 'Rudniki', 'Brętowo', 'Olszynka']}
        )  # each lacks an id on one site
        for module in ALL.values():
            places = [district for _, _, district in module.jobs(GDANSK, s)]
            self.assertEqual(places.count(None), len(s['rooms']) if module is olx else 1, module.ID)
            self.assertIn('Jasień', places)
        s = settings.validate({'districts': ['Jasień', 'Oliwa', 'Osowa']})
        for module in ALL.values():
            self.assertNotIn(None, [district for _, _, district in module.jobs(GDANSK, s)], module.ID)

    def test_every_chosen_district_is_filtered_on_the_site(self):
        s = settings.validate(
            {'districts': ['Oliwa', 'Wrzeszcz Dolny', 'Wrzeszcz Górny', 'Ujeścisko-Łostowice'], 'rooms': [2]}
        )
        ids = [parse_qs(urlsplit(url).query)['search[district_id]'][0] for _, url, _ in olx.jobs(GDANSK, s)]
        self.assertEqual(ids, ['109', '770', '99'], 'OLX merges both Wrzeszcz districts: one search, not two')
        self.assertEqual(
            [url.split('/gdansk/gdansk/gdansk/')[1].split('?')[0] for _, url, _ in otodom.jobs(GDANSK, s)],
            ['oliwa', 'ujescisko--lostowice', 'wrzeszcz-dolny', 'wrzeszcz-gorny'],
        )
        self.assertEqual(
            [url.rsplit('/', 2)[1] for _, url, _ in trojmiasto.jobs(GDANSK, s)],
            ['oliwa', 'ujescisko', 'lostowice', 'wrzeszcz-dolny', 'wrzeszcz'],
        )

    def test_whole_city_and_other_cities(self):
        warsaw = cities.get('warszawa')
        s = settings.validate({'city': 'warszawa', 'rooms': [2]})
        [(place, url, district)] = otodom.jobs(warsaw, s)
        self.assertEqual((place, district), ('Warszawa', None))
        self.assertIn('/mazowieckie/warszawa/warszawa/warszawa?', url)
        self.assertIn('/wynajem/warszawa/?', olx.jobs(warsaw, s)[0][1])

    def test_only_real_listing_links_are_followed(self):
        self.assertEqual(
            olx.canonical('https://www.olx.pl/d/oferta/kawalerka-ID1.html?reason=x'),
            'https://www.olx.pl/d/oferta/kawalerka-ID1.html',
        )
        self.assertEqual(
            otodom.canonical('https://www.otodom.pl/pl/oferta/mieszkanie-ID2#map'),
            'https://www.otodom.pl/pl/oferta/mieszkanie-ID2',
        )
        for bad in [
            'https://evil.test/d/oferta/x',
            'https://www.olx.pl.evil.test/d/oferta/x',
            'https://www.olx.pl/mojolx',
            'http://www.olx.pl/d/oferta/x',
            'https://www.otodom.pl/d/oferta/x',
        ]:
            self.assertIsNone(olx.canonical(bad) if 'otodom' not in bad else otodom.canonical(bad), bad)


class ParsingTests(unittest.TestCase):
    def test_browser_capture(self):
        raw = collector.raw_from_capture(
            dict(
                title='Kawalerka',
                price='2\n\n1 800 zł',
                description='Czynsz administracyjny 680 zł',
                facts='Powierzchnia: 36 m²\nLiczba pokoi: 1',
                location='Wynajem - Gdańsk Jasień',
            ),
            'https://www.olx.pl/d/oferta/a-ID1.html',
        )
        self.assertEqual((raw['rent'], raw['area'], raw['rooms']), (1800, 36, 1))
        with self.assertRaises(ValueError):
            collector.raw_from_capture(dict(title='x', price='zapytaj', description='opis'), 'u')

    def test_trojmiasto_page(self):
        self.assertEqual(len(trojmiasto.links(LIST)), 2)
        raw = trojmiasto.parse(PAGE, 'https://ogloszenia.trojmiasto.pl/x-ogl1.html')
        self.assertEqual((raw['title'], raw['rent'], raw['rooms']), ('Mieszkanie 2 pokoje', 2000, 2))
        with self.assertRaises(ValueError):
            trojmiasto.parse('<html></html>', 'u')

    def test_card_filter_only_drops_clear_misses(self):
        s = settings.defaults()
        self.assertTrue(collector.too_far('Kawalerka\n3 500 zł\n40 m²', s))
        self.assertTrue(collector.too_far('Kawalerka\n2 000 zł\n25 m²', s))
        self.assertFalse(collector.too_far('Kawalerka\n2 000 zł\n40 m²', s))
        self.assertFalse(collector.too_far('Kawalerka bez ceny', s))


class CollectorTests(HomeCase):
    def setUp(self):
        super().setUp()
        settings.save(self.root, {'sources': ['trojmiasto'], 'districts': ['Jasień']})
        self.sleep = patch.object(collector.time, 'sleep')
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()
        super().tearDown()

    def run_with(self, fetch):
        run_id = db.run_start('gdansk')
        with patch.object(collector, 'fetch', fetch):
            collector.run_search(run_id, limit=30)
        return db.kv_get('search'), db.last_run()

    def test_listings_are_stored_and_the_run_is_recorded(self):
        status, run = self.run_with(lambda url, hosts: PAGE if url.endswith('.html') else LIST)
        rows = db.listings('gdansk')
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            (rows[0]['source'], rows[0]['data']['total'], rows[0]['data']['district']), ('trojmiasto', 2500, 'Jasień')
        )
        self.assertEqual((status['running'], status['found'], status['errors']), (False, 2, []))
        self.assertEqual((run['found'], run['stopped']), (2, 0))
        self.assertIsNotNone(run['finished_at'])

    def test_block_stops_the_site_and_is_reported(self):
        def fetch(url, hosts):
            if url.endswith('.html'):
                raise Blocked('сайт відповів HTTP 403')
            return LIST

        status, _ = self.run_with(fetch)
        self.assertEqual((status['found'], len(status['errors'])), (0, 1))
        self.assertIn('403', status['errors'][0])

    def test_one_bad_listing_does_not_stop_the_rest(self):
        pages = iter(['<html>changed</html>', PAGE])
        status, _ = self.run_with(lambda url, hosts: next(pages) if url.endswith('.html') else LIST)
        self.assertEqual((status['found'], len(status['errors'])), (1, 1))

    def test_stop_request_ends_the_run_and_keeps_what_was_found(self):
        def fetch(url, hosts):
            if url.endswith('.html'):
                db.kv_set('stop', db.last_run()['id'])
                return PAGE
            return LIST

        status, run = self.run_with(fetch)
        self.assertEqual((status['message'], status['found'], run['stopped']), ('Пошук зупинено', 1, 1))

    def test_browser_starts_without_waiting_for_plain_pages(self):
        import threading

        settings.save(self.root, {'sources': ['trojmiasto', 'olx']})
        pages_may_finish, order = threading.Event(), []

        def fetch(url, hosts):
            self.assertTrue(pages_may_finish.wait(5), 'the browser part never started')
            order.append('pages')
            return PAGE if url.endswith('.html') else LIST

        def browser(*a):
            order.append('browser')
            pages_may_finish.set()

        with (
            patch.object(collector, 'collect_browser', browser),
            patch.dict('sys.modules', {'playwright.sync_api': fake_playwright()}),
        ):
            status, _ = self.run_with(fetch)
        self.assertEqual(order[0], 'browser')
        self.assertEqual((status['found'], status['running']), (2, False))

    def test_fetch_refuses_other_hosts(self):
        with self.assertRaises(ValueError):
            collector.fetch('https://evil.test/x', trojmiasto.HOSTS)
        with self.assertRaises(ValueError):
            collector.fetch('http://ogloszenia.trojmiasto.pl/x', trojmiasto.HOSTS)

    def test_shared_district_is_flagged(self):
        settings.save(self.root, {'districts': ['Chełm']})
        raw = dict(
            title='Chełm 40 m2 2 pokoje',
            description='zmywarka',
            rent=2000,
            area=40,
            rooms=2,
            location='',
            url='https://www.olx.pl/d/oferta/a-ID1.html',
        )
        item = collector.keep(raw, olx, GDANSK, 'Chełm', collector.Run(1))
        self.assertEqual(item['flags'][0]['code'], 'district_shared')
        self.assertEqual(
            collector.keep(dict(raw, url='https://x/2'), otodom, GDANSK, 'Chełm', collector.Run(1))['flags'], []
        )


if __name__ == '__main__':
    unittest.main()
