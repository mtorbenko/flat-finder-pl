import json
import sqlite3
import unittest

from helpers import HomeCase, facts

from flat_finder import app
from flat_finder.store import db, legacy


class StoreTests(HomeCase):
    def test_database_is_created_with_the_current_schema(self):
        db.kv_set('x', {'a': 1})
        self.assertEqual(db.kv_get('x'), {'a': 1})
        with sqlite3.connect(self.root / db.FILE) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], len(list(db.MIGRATIONS.glob('*.sql'))))

    def test_listing_seen_again_keeps_first_date_and_marks(self):
        key = db.upsert_listing(facts('https://a', rent=2000), 'olx', 'gdansk', seen_at='2026-01-01 10:00')
        db.set_mark(key, fav=True, note='дзвонив')
        db.upsert_listing(facts('https://a', rent=1900), 'olx', 'gdansk', seen_at='2026-01-05 10:00')
        [row] = db.listings('gdansk')
        self.assertEqual(
            (row['first_seen_at'], row['last_seen_at'], row['data']['rent']),
            ('2026-01-01 10:00', '2026-01-05 10:00', 1900),
        )
        self.assertEqual((row['fav'], row['note']), (1, 'дзвонив'))

    def test_cities_are_kept_apart(self):
        db.upsert_listing(facts('https://a'), 'olx', 'gdansk')
        db.upsert_listing(facts('https://b'), 'olx', 'warszawa')
        self.assertEqual([r['key'] for r in db.listings('warszawa')], ['https://b'])

    def test_rejecting_removes_from_favourites(self):
        key = db.upsert_listing(facts('https://a'), 'olx', 'gdansk')
        db.set_mark(key, fav=True)
        db.set_mark(key, rejected=True)
        [row] = db.listings('gdansk')
        self.assertEqual((row['fav'], row['rejected']), (0, 1))

    def test_pasted_listings_without_links_stay_separate(self):
        keys = {db.upsert_listing(facts('', title=t), 'manual', 'gdansk') for t in ('A', 'B')}
        self.assertEqual(len(keys), 2)
        self.assertEqual(len(db.listings('gdansk')), 2)

    def test_clear_keeps_ai_answers(self):
        key = db.upsert_listing(facts('https://a'), 'olx', 'gdansk')
        db.set_mark(key, fav=True)
        db.ai_put('k', {'rent': 1})
        db.clear_listings()
        self.assertEqual((db.listings('gdansk'), db.ai_get('k')), ([], {'rent': 1}))


class LegacyTests(HomeCase):
    """Data of the first versions lay as JSON next to the code."""

    def setUp(self):
        super().setUp()
        self.old = self.root / 'old'
        self.home = self.root / 'home'
        self.old.mkdir()
        self._home = unittest.mock.patch.object(db.paths, 'ROOT', self.home)
        self._home.start()

    def tearDown(self):
        self._home.stop()
        super().tearDown()

    def test_everything_moves_once(self):
        item = {
            'title': 'Jasień 35 m2 2 pokoje',
            'description': 'Czynsz najmu 2000 zł, czynsz administracyjny 450 zł, zmywarka',
            'rent': 2000,
            'url': 'https://example.test/a',
            'checked': '2026-11-01 12:00',
            'reasons': ['Стара причина текстом'],
            'warnings': ['Старе'],
            'ai_used': True,
        }
        (self.old / 'results.json').write_text(
            json.dumps({'items': [item, dict(item, url='', manual=True, title='Ręcznie')]})
        )
        (self.old / 'browser-results.json').write_text(
            json.dumps([dict(item, url='https://example.test/b', source='OLX')])
        )
        (self.old / 'ai-cache.json').write_text(json.dumps({'k1': {'at': 'x', 'data': {'rent': 2000}}}))
        (self.old / '.env').write_text('AI_PROVIDER=off\n')
        (self.old / 'settings.json').write_text(json.dumps({'budget': 3100}))
        (self.old / 'browser-profile').mkdir()
        self.assertTrue(legacy.looks_legacy(self.old))
        self.assertEqual(legacy.import_from(self.old), 3)
        rows = {r['source']: r for r in db.listings('gdansk')}
        self.assertEqual(set(rows), {'trojmiasto', 'olx', 'manual'})
        self.assertEqual((rows['olx']['data']['total'], rows['olx']['first_seen_at']), (2450, '2026-11-01 12:00'))
        self.assertNotIn('reasons', rows['olx']['data'])
        self.assertEqual(db.ai_get('k1'), {'rent': 2000})
        self.assertTrue((self.home / '.env').exists() and (self.home / 'browser-profile').is_dir())
        self.assertEqual(app.state()['settings']['budget'], 3100)
        self.assertTrue((self.old / 'results.json').exists(), 'old files are left in place')

    def test_broken_old_files_do_not_stop_the_start(self):
        (self.old / 'results.json').write_text('{broken')
        self.assertEqual(legacy.import_from(self.old), 0)


if __name__ == '__main__':
    unittest.main()
