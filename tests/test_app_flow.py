"""The program as the user drives it: change criteria, search again, reject, clear."""

import unittest
from unittest.mock import patch

from helpers import HomeCase, facts

from flat_finder import app, settings
from flat_finder.ai import parser
from flat_finder.core.errors import Problem
from flat_finder.store import db

ANSWER = {'rent': 2000, 'admin_regular': 300, 'evidence': 'czynsz 300', 'summary': 's', 'all_included': False}


class QueueCase(HomeCase):
    def setUp(self):
        super().setUp()
        self.use_ai()
        self.asked = []

        def extract(title, description, rent, root):
            self.asked.append(title)
            db.ai_put(parser.cache_key(title, description, rent), ANSWER)
            return ANSWER

        self._extract = patch.object(parser, 'extract', extract)
        self._extract.start()

    def tearDown(self):
        self._extract.stop()
        super().tearDown()

    def store(self, *items):
        for item in items:
            db.upsert_listing(item, 'olx', item['city'])

    def shown(self):
        return {x['url']: x for x in app.state()['items']}


class AIQueueTests(QueueCase):
    def test_only_passing_listings_are_asked_and_only_once(self):
        self.store(facts('ok'), facts('far', district='Oliwa'), facts('dear', total=9000))
        app.ai_worker()
        app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie ok'])

    def test_changing_filters_sends_newly_passing_listings(self):
        self.store(facts('ok'), facts('far', district='Oliwa'))
        app.ai_worker()
        settings.save(self.root, {'districts': ['Jasień', 'Oliwa']})
        app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie ok', 'Mieszkanie far'])
        self.assertTrue(self.shown()['far']['ai_used'])

    def test_narrowing_and_widening_filters_never_repeats_a_request(self):
        self.store(facts('ok'))
        for budget in (2700, 1000, 2700):
            settings.save(self.root, {'budget': budget})
            app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie ok'])

    def test_a_listing_found_again_uses_the_stored_answer(self):
        self.store(facts('ok', description='Opis   z\n\nodstępami'))
        app.ai_worker()
        self.store(facts('ok', description='Opis z odstępami'))
        app.ai_worker()
        self.assertEqual(len(self.asked), 1)
        self.assertTrue(self.shown()['ok']['ai_used'])

    def test_answer_changes_what_is_shown_but_not_what_is_stored(self):
        self.store(facts('ok', admin=None, total=2000))
        before = db.listings('gdansk')[0]['data']
        app.ai_worker()
        self.assertEqual((self.shown()['ok']['total'], self.shown()['ok']['admin']), (2300, 300))
        self.assertEqual(db.listings('gdansk')[0]['data'], before)

    def test_hand_rejected_listing_is_not_asked(self):
        self.store(facts('no'), facts('ok'))
        app.set_mark({'key': 'no', 'rejected': True})
        app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie ok'])

    def test_limit_stops_the_queue_and_the_next_kick_continues(self):
        self.store(facts('a'), facts('b'))
        with patch.object(parser, 'extract', side_effect=parser.AIUnavailable('ai_daily_limit')) as stopped:
            app.ai_worker()
        stopped.assert_called_once()
        self.assertIn('ліміт', app.AI['error'])
        self.assertEqual(app.AI['pending'], 2)
        self.assertIn('ai_pending', [w['code'] for w in self.shown()['a']['warnings']])
        app.ai_worker()
        self.assertEqual(sorted(self.asked), ['Mieszkanie a', 'Mieszkanie b'])

    def test_one_unreadable_answer_does_not_block_the_rest(self):
        self.store(facts('bad', total=1000), facts('ok'))
        real = parser.extract

        def flaky(title, *a):
            if 'bad' in title:
                raise RuntimeError('bad AI answer')
            return real(title, *a)

        with patch.object(parser, 'extract', flaky):
            app.ai_worker()
            app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie ok'])

    def test_clearing_keeps_answers_for_listings_found_again(self):
        self.store(facts('ok'))
        app.ai_worker()
        app.clear_listings()
        self.assertEqual(self.shown(), {})
        self.store(facts('ok'))
        app.ai_worker()
        self.assertEqual(len(self.asked), 1)

    def test_other_city_is_not_asked_until_chosen(self):
        self.store(facts('gd'), facts('wa', city='warszawa', district='Mokotów'))
        app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie gd'])
        settings.save(self.root, {'city': 'warszawa'})
        app.ai_worker()
        self.assertEqual(self.asked, ['Mieszkanie gd', 'Mieszkanie wa'])
        self.assertEqual(list(self.shown()), ['wa'])

    def test_ai_turned_off_shows_parser_values(self):
        self.store(facts('ok', admin=None, total=2000))
        app.ai_worker()
        (self.root / '.env').write_text('AI_PROVIDER=off\n')
        self.assertEqual(self.shown()['ok']['total'], 2000)
        self.assertNotIn('ai_pending', [w['code'] for w in self.shown()['ok']['warnings']])


class StateTests(HomeCase):
    def store(self, *items, source='olx'):
        for item in items:
            db.upsert_listing(item, source, 'gdansk')

    def test_categories(self):
        self.store(facts('good'), facts('ask', admin=None), facts('no', total=9000), facts('mine'))
        app.set_mark({'key': 'mine', 'rejected': True})
        shown = {x['url']: x for x in app.state()['items']}
        self.assertEqual(
            {k: v['category'] for k, v in shown.items()},
            {'good': 'candidate', 'ask': 'review', 'no': 'excluded', 'mine': 'excluded'},
        )
        self.assertEqual(shown['mine']['reasons'][0]['code'], 'rejected_by_hand')

    def test_notes_and_contact_are_kept(self):
        self.store(facts('a'))
        app.set_mark({'key': 'a', 'note': 'перегляд у суботу', 'contact': 'viewing', 'fav': True})
        [item] = app.state()['items']
        self.assertEqual((item['note'], item['contact'], item['fav']), ('перегляд у суботу', 'viewing', True))
        with self.assertRaises(Problem):
            app.set_mark({'key': 'a', 'contact': 'nonsense'})

    def test_same_flat_on_two_sites_is_linked(self):
        text = 'Przytulne mieszkanie dwupokojowe z balkonem blisko tramwaju, po remoncie, od zaraz, zapraszam'
        db.upsert_listing(facts('https://olx/a', description=text), 'olx', 'gdansk')
        db.upsert_listing(facts('https://oto/a', description=text + ' Kontakt przez portal'), 'otodom', 'gdansk')
        db.upsert_listing(
            facts('https://olx/b', description='Zupełnie inne mieszkanie na parterze z ogródkiem i garażem'),
            'olx',
            'gdansk',
        )
        shown = {x['url']: x for x in app.state()['items']}
        self.assertEqual([d['key'] for d in shown['https://olx/a']['same_as']], ['https://oto/a'])
        self.assertEqual(shown['https://oto/a']['same_as'][0]['source'], 'olx')
        self.assertNotIn('same_as', shown['https://olx/b'])

    def test_pasted_listing(self):
        key = app.import_manual(
            {
                'title': 'Jasień 40 m2 2 pokoje',
                'description': 'Czynsz najmu 2000 zł, czynsz administracyjny 400 zł, zmywarka',
                'rent': '2000',
            }
        )
        [item] = app.state()['items']
        self.assertEqual(
            (item['key'], item['source'], item['total'], item['category']), (key, 'manual', 2400, 'candidate')
        )
        for bad, code in [
            ({'description': ' '}, 'description_needed'),
            ({'description': 'x', 'url': 'javascript:1'}, 'bad_link'),
            ({'description': 'x', 'rent': 'дорого'}, 'number_needed'),
        ]:
            with self.assertRaises(Problem) as raised:
                app.import_manual(bad)
            self.assertEqual(raised.exception.code, code)

    def test_old_browser_marks_are_taken_over(self):
        self.store(facts('a'), facts('b'))
        app.import_marks({'fav': ['a'], 'rejected': ['b']})
        shown = {x['url']: x for x in app.state()['items']}
        self.assertTrue(shown['a']['fav'] and shown['b']['rejected'])


class SearchControlTests(HomeCase):
    class Child:
        def __init__(self):
            self.code, self.terminated = None, False

        def poll(self):
            return self.code

        def wait(self, timeout=None):
            self.code = 0

        def terminate(self):
            self.terminated = True

    def test_one_search_at_a_time_for_the_chosen_city(self):
        child = self.Child()
        with (
            patch.object(app.subprocess, 'Popen', side_effect=None, return_value=child) as popen,
            patch.object(app.threading, 'Thread'),
        ):
            self.assertTrue(app.start_search())
            self.assertFalse(app.start_search())
        popen.assert_called_once()
        self.assertEqual(popen.call_args.kwargs['env']['FLAT_FINDER_HOME'], str(self.root))
        self.assertEqual((db.last_run()['city'], db.kv_get('search')['running']), ('gdansk', True))

    def test_changing_site_criteria_restarts_the_search(self):
        with patch.object(app, 'restart_search') as restart:
            self.assertTrue(app.save_settings({'budget': 3100})['search_restarted'])
            self.assertTrue(app.save_settings({'districts': ['Oliwa']})['search_restarted'])
            self.assertEqual(restart.call_count, 2)
            self.assertFalse(app.save_settings({'budget': 3100})['search_restarted'], 'same value: nothing to redo')
            self.assertFalse(
                app.save_settings({'require_dishwasher': False, 'people': 3})['search_restarted'], 'not a site filter'
            )
            self.assertEqual(restart.call_count, 2)

    def test_restart_stops_the_old_search_before_starting_the_new(self):
        old, order = self.Child(), []
        with (
            patch.object(app, 'SEARCH', old),
            patch.object(app, 'stop_search', lambda: order.append('stop')),
            patch.object(app, 'start_search', lambda: order.append('start')),
            patch.object(app.threading, 'Thread') as thread,
        ):
            app.restart_search()
            thread.call_args.kwargs['target']()
        self.assertEqual(order, ['stop', 'start'])

    def test_stop_asks_politely_first(self):
        child = self.Child()
        db.kv_set('search', {'run_id': 7, 'running': True})
        with patch.object(app, 'SEARCH', child):
            app.stop_search()
        self.assertEqual((db.kv_get('stop'), child.terminated), (7, False))

    def test_clear_is_refused_while_searching(self):
        with patch.object(app, 'SEARCH', self.Child()), self.assertRaises(Problem):
            app.clear_listings()

    def test_dead_collector_is_reported(self):
        child, log = self.Child(), unittest.mock.Mock()
        db.kv_set('search', {'run_id': 3, 'running': True, 'found': 4, 'errors': []})
        run_id = db.run_start('gdansk')
        db.kv_set('search', {'run_id': run_id, 'running': True, 'found': 4, 'errors': []})
        app._watch(child, log, run_id)
        self.assertFalse(db.kv_get('search')['running'])
        self.assertIn('search.log', db.kv_get('search')['message'])
        self.assertEqual(db.last_run()['found'], 4)


if __name__ == '__main__':
    unittest.main()
