import unittest

from helpers import HomeCase, facts

from flat_finder import settings
from flat_finder.core import cities
from flat_finder.core.criteria import evaluate
from flat_finder.core.errors import Problem


def codes(item):
    return [r['code'] for r in item['reasons']]


class SettingsTests(HomeCase):
    def test_defaults(self):
        s = settings.load(self.root)
        self.assertEqual(
            (s['city'], s['budget'], s['min_area'], s['rooms'], s['people']), ('gdansk', 2700, 30, [1, 2], 2)
        )
        self.assertEqual(len(s['districts']), 5)

    def test_partial_change_keeps_the_rest(self):
        settings.save(self.root, {'budget': '3200', 'rooms': [3, 2, 2]})
        saved = settings.save(self.root, {'min_area': 25})
        self.assertEqual((saved['budget'], saved['rooms'], saved['min_area']), (3200, [2, 3], 25))
        self.assertEqual(settings.load(self.root), saved)
        self.assertEqual(settings.save(self.root, {'reset': True}), settings.defaults())

    def test_bad_values_are_named(self):
        for bad, code in [
            ({'budget': 'abc'}, 'number_needed'),
            ({'budget': -5}, 'out_of_range'),
            ({'rooms': []}, 'rooms_needed'),
            ({'people': 99}, 'out_of_range'),
            ({'city': 'atlantis'}, 'unknown_city'),
        ]:
            with self.assertRaises(Problem) as raised:
                settings.save(self.root, bad)
            self.assertEqual(raised.exception.code, code)

    def test_changing_city_clears_districts_and_keeps_only_real_ones(self):
        saved = settings.save(self.root, {'city': 'warszawa'})
        self.assertEqual((saved['city'], saved['districts']), ('warszawa', []))
        saved = settings.save(self.root, {'districts': ['Mokotów', 'Jasień', 'Nope']})
        self.assertEqual(saved['districts'], ['Mokotów'])

    def test_no_districts_means_whole_city(self):
        saved = settings.save(self.root, {'districts': []})
        self.assertEqual(saved['districts'], [])
        self.assertEqual(evaluate(facts('a', district=None), saved)['reasons'], [])
        self.assertEqual(evaluate(facts('a', district='Oliwa'), saved)['status'], 'review')

    def test_broken_file_falls_back_to_defaults(self):
        (self.root / 'settings.json').write_text('{oops')
        self.assertEqual(settings.load(self.root), settings.defaults())


class CityTests(unittest.TestCase):
    def test_every_city_file_is_usable(self):
        self.assertIn('warszawa', cities.CITIES)
        for city in cities.CITIES.values():
            self.assertTrue(city['name'])
            self.assertTrue({'olx', 'otodom'} <= set(city['sources']), city['id'])
            for d in city['districts']:
                self.assertEqual(cities.detect_district(city['id'], d['name']), d['name'], f'{city["id"]}: {d["name"]}')

    def test_trojmiasto_only_where_it_exists(self):
        self.assertEqual(
            {c['id'] for c in cities.CITIES.values() if 'trojmiasto' in c['sources']}, {'gdansk', 'gdynia', 'sopot'}
        )

    def test_detection(self):
        detect = cities.detect_district
        self.assertEqual(detect('gdansk', '2 pokoje Wrzeszcz Górny'), 'Wrzeszcz Górny')
        self.assertEqual(detect('gdansk', 'na Morenie, blisko Oliwy'), 'Piecki-Migowo')
        self.assertEqual(detect('gdansk', 'w Oliwie, 10 min do Moreny'), 'Oliwa')
        self.assertEqual(detect('warszawa', 'na Mokotowie przy metrze'), 'Mokotów')
        self.assertIsNone(detect('gdansk', 'Gdańsk, blisko centrum handlowego'))

    def test_common_words_are_not_districts(self):
        self.assertIsNone(cities.detect_district('krakow', 'biała kuchnia, nowe meble, stare okna, miasto blisko'))
        self.assertIsNone(cities.detect_district('gdansk', 'ul. Mickiewicza 5, górny taras'))
        self.assertIsNone(cities.detect_district('gdynia', 'działki w okolicy, wielki salon'))


class CriteriaTests(unittest.TestCase):
    def test_each_criterion(self):
        s = settings.defaults()
        self.assertEqual(evaluate(facts('a'), s)['reasons'], [])
        self.assertEqual(evaluate(facts('a', total=2900), s)['status'], 'excluded')
        self.assertEqual(evaluate(facts('a', total=2900), dict(s, budget=3000))['status'], 'review')
        self.assertEqual(evaluate(facts('a', rooms=3), s)['status'], 'excluded')
        self.assertEqual(evaluate(facts('a', rooms=5), dict(s, rooms=[4]))['reasons'], [])
        self.assertEqual(evaluate(facts('a', area=25), s)['status'], 'excluded')
        self.assertEqual(codes(evaluate(facts('a', district='Oliwa'), s)), ['district_not_selected'])
        self.assertEqual(evaluate(facts('a', district='Oliwa'), s)['status'], 'excluded')
        self.assertEqual(codes(evaluate(facts('a', district=None), s)), ['district_unknown'])
        self.assertEqual(codes(evaluate(facts('a'), dict(s, require_bathtub=True))), ['no_bathtub'])

    def test_dishwasher_unknown_asks_and_denied_rejects(self):
        s = settings.defaults()
        unknown = evaluate(facts('a', dishwasher=None), s)
        self.assertEqual((codes(unknown), unknown['status']), (['no_dishwasher'], 'review'))
        self.assertEqual(evaluate(facts('a', dishwasher=False), s)['status'], 'excluded')
        self.assertEqual(evaluate(facts('a', dishwasher=False), dict(s, require_dishwasher=False))['reasons'], [])

    def test_unknown_admin_fee_needs_clarifying(self):
        s = settings.defaults()
        missing = evaluate(facts('a', admin=None), s)
        self.assertEqual((codes(missing), missing['status']), (['no_admin'], 'review'))
        self.assertEqual(evaluate(facts('a', admin=None, all_included=True), s)['reasons'], [])

    def test_stored_facts_are_not_changed_by_a_check(self):
        item = facts('a', flags=[{'code': 'short_term'}])
        evaluate(item, settings.defaults())
        evaluate(item, settings.defaults())
        self.assertEqual(item['flags'], [{'code': 'short_term'}])
        self.assertEqual(codes(item), ['short_term'])


if __name__ == '__main__':
    unittest.main()
