import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from helpers import HomeCase, facts

from flat_finder import app, paths
from flat_finder.ai import parser
from flat_finder.api.server import api
from flat_finder.store import db

KEY = 'AQ.secret-key-for-the-test-9876'


class ApiTests(HomeCase):
    def setUp(self):
        super().setUp()
        self.http = TestClient(api)
        self._restart = patch.object(app, 'restart_search')
        self.restart = self._restart.start()

    def tearDown(self):
        self._restart.stop()
        super().tearDown()

    def test_page_and_its_files_are_served(self):
        page = self.http.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn('<div id="root">', page.text)
        script = page.text.split('src="')[1].split('"')[0]
        self.assertEqual(self.http.get(script).status_code, 200)

    def test_state_has_what_the_page_needs(self):
        db.upsert_listing(facts('https://a'), 'olx', 'gdansk')
        state = self.http.get('/api/state').json()
        self.assertEqual(set(state), {'items', 'settings', 'cities', 'search', 'ai'})
        self.assertEqual(state['items'][0]['category'], 'candidate')
        self.assertEqual(len(state['cities']), 8)

    def test_other_sites_cannot_use_the_api(self):
        self.assertEqual(self.http.get('/api/state', headers={'host': 'evil.test'}).status_code, 403)
        self.assertEqual(self.http.get('/api/state', headers={'host': f'127.0.0.1:{paths.PORT + 1}'}).status_code, 403)
        self.assertEqual(self.http.post('/api/clear', headers={'origin': 'http://evil.test'}).status_code, 403)
        self.assertEqual(
            self.http.post('/api/clear', headers={'origin': f'http://localhost:{paths.PORT}'}).status_code, 200
        )
        self.assertEqual(self.http.get('/api/state', headers={'host': f'localhost:{paths.PORT}'}).status_code, 200)

    def test_problems_come_back_as_codes(self):
        answer = self.http.post('/api/settings', json={'budget': 'abc'})
        self.assertEqual(
            (answer.status_code, answer.json()), (400, {'error': 'number_needed', 'params': {'field': 'budget'}})
        )
        self.assertEqual(self.http.post('/api/import', json={'description': ''}).json()['error'], 'description_needed')
        self.assertEqual(self.http.post('/api/mark', json={}).json()['error'], 'bad_request')

    def test_settings_marks_and_import_work_together(self):
        saved = self.http.post('/api/settings', json={'city': 'warszawa', 'budget': 4000}).json()
        self.assertEqual((saved['districts'], saved['search_restarted']), ([], True))
        self.restart.assert_called_once()
        key = self.http.post(
            '/api/import',
            json={
                'title': 'Mokotów 40 m2 2 pokoje',
                'description': 'czynsz administracyjny 500 zł, zmywarka',
                'rent': 3000,
            },
        ).json()['key']
        self.http.post('/api/mark', json={'key': key, 'fav': True, 'note': 'ok'})
        [item] = self.http.get('/api/state').json()['items']
        self.assertEqual(
            (item['district'], item['total'], item['fav'], item['note'], item['category']),
            ('Mokotów', 3500, True, 'ok', 'candidate'),
        )

    def test_key_is_saved_but_never_sent_back(self):
        with patch.object(parser, '_post', return_value={}):
            saved = self.http.post('/api/ai', json={'provider': 'gemini', 'key': KEY})
        self.assertEqual(saved.status_code, 200)
        self.assertIn(KEY, (self.root / '.env').read_text())
        for url in ('/api/ai', '/api/state'):
            self.assertNotIn(KEY, json.dumps(self.http.get(url).json()))
        self.assertNotIn(KEY, saved.text)
        with patch.object(parser, '_post', side_effect=AssertionError('no request for off')):
            self.assertEqual(self.http.post('/api/ai', json={'provider': 'off'}).json()['provider'], 'off')
        self.assertEqual(self.http.post('/api/ai', json={'provider': 'nope', 'key': 'x'}).status_code, 400)

    def test_huge_request_is_refused(self):
        self.assertEqual(
            self.http.post(
                '/api/import', content=b'x' * 2_100_000, headers={'content-type': 'application/json'}
            ).status_code,
            413,
        )


if __name__ == '__main__':
    unittest.main()
