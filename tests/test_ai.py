import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from helpers import HomeCase

from flat_finder import settings
from flat_finder.ai import parser as ai_parser
from flat_finder.core.criteria import evaluate
from flat_finder.core.pricing import extract

ANSWER = {
    'rent': 2300,
    'admin_regular': 450,
    'admin_summer': None,
    'admin_winter': None,
    'mandatory_extras': [],
    'unknown_mandatory': ['prąd'],
    'deposit': 2300,
    'optional_costs': [],
    'dishwasher': True,
    'bathtub': None,
    'all_included': False,
    'per_person_charge': False,
    'monthly_total_known': 2750,
    'evidence': 'Czynsz 2300 + 450',
    'summary': 'Оренда й адмінплатіж',
}


class FakeAPI(BaseHTTPRequestHandler):
    script = []  # list of (status, body) consumed per request
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        FakeAPI.seen.append((self.path, self.headers.get('Authorization'), body))
        status, payload = FakeAPI.script.pop(0) if FakeAPI.script else (200, json.dumps(ANSWER))
        data = json.dumps(
            {'choices': [{'message': {'content': payload}}]} if status == 200 else {'error': 'x'}
        ).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        if status == 429:
            self.send_header('Retry-After', '1')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class AIProviderTests(HomeCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeAPI)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/v1'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        super().setUp()
        FakeAPI.script, FakeAPI.seen = [], []

    def write_env(self, text):
        (self.root / '.env').write_text(text)

    def custom(self):
        self.write_env(
            f'AI_PROVIDER=custom\nAI_BASE_URL={self.url}\nAI_MODEL=test-model\nAI_API_KEY=k\nAI_MIN_INTERVAL=0\n'
        )

    def test_old_openai_env_still_works(self):
        self.write_env('OPENAI_API_KEY=sk-test\n')
        c = ai_parser.config(self.root)
        self.assertEqual((c['provider'], c['model']), ('openai', 'gpt-4o-mini'))
        self.assertTrue(ai_parser.enabled(self.root))

    def test_presets(self):
        self.write_env('AI_PROVIDER=gemini\nGEMINI_API_KEY=g\n')
        c = ai_parser.config(self.root)
        self.assertIn('generativelanguage.googleapis.com', c['base_url'])
        self.assertEqual(c['api_key'], 'g')
        self.write_env('AI_PROVIDER=ollama\n')
        self.assertTrue(ai_parser.enabled(self.root))
        self.assertIn('Ollama', ai_parser.describe(self.root))
        self.write_env('AI_PROVIDER=groq\n')
        self.assertFalse(ai_parser.enabled(self.root))
        self.write_env('')
        self.assertFalse(ai_parser.enabled(self.root))
        self.assertIsNone(ai_parser.describe(self.root))

    def test_schema_call_and_cache(self):
        self.custom()
        first = ai_parser.extract('Jasień', 'Czynsz 2300 + 450', 2300, self.root)
        again = ai_parser.extract('Jasień', 'Czynsz 2300 + 450', 2300, self.root)
        self.assertEqual(first, again)
        self.assertEqual(first['admin_regular'], 450)
        self.assertEqual(len(FakeAPI.seen), 1, 'the second call must come from the database')
        path, auth, body = FakeAPI.seen[0]
        self.assertEqual(path, '/v1/chat/completions')
        self.assertEqual(auth, 'Bearer k')
        self.assertEqual(body['response_format']['type'], 'json_schema')

    def test_falls_back_to_json_mode(self):
        self.custom()
        FakeAPI.script = [(400, None), (200, '```json\n' + json.dumps(ANSWER) + '\n```')]
        self.assertEqual(ai_parser.extract('t', 'd', 2300, self.root)['rent'], 2300)
        self.assertEqual(FakeAPI.seen[1][2]['response_format']['type'], 'json_object')

    def test_retries_rate_limit(self):
        self.custom()
        FakeAPI.script = [(429, None), (200, json.dumps(ANSWER))]
        with patch('flat_finder.ai.parser.time.sleep') as sleep:
            self.assertEqual(ai_parser.extract('t', 'd2', 2300, self.root)['deposit'], 2300)
        sleep.assert_any_call(1.0)

    def test_unreachable_endpoint_short_circuits(self):
        self.write_env('AI_PROVIDER=ollama\nAI_BASE_URL=http://127.0.0.1:9/v1\n')
        for text in ('d', 'other'):
            with self.assertRaises(ai_parser.AIUnavailable) as raised:
                ai_parser.extract('t', text, 1, self.root)
            self.assertEqual(raised.exception.code, 'ai_unreachable')

    def test_normalizes_loose_output(self):
        x = ai_parser._normalize(
            {
                'rent': '2 300',
                'mandatory_extras': [{'label': 'woda', 'amount': '40'}, 'junk'],
                'dishwasher': 'yes',
                'unknown_mandatory': None,
            }
        )
        self.assertEqual(x['rent'], 2300)
        self.assertEqual(x['mandatory_extras'], [{'label': 'woda', 'amount': 40}])
        self.assertIsNone(x['dishwasher'])
        self.assertEqual(x['unknown_mandatory'], [])


class ApplyTests(unittest.TestCase):
    """The AI names the costs; the sum is always computed here."""

    def item(self, rent=2500):
        return extract('Mieszkanie Jasień 35 m² 2 pokoje', 'Opis zmywarka', rent)

    def test_sums_only_monthly_mandatory_costs(self):
        answer = dict(
            ANSWER,
            rent=2500,
            admin_regular=None,
            admin_summer=660,
            admin_winter=1000,
            mandatory_extras=[{'label': 'woda', 'amount': 40}],
            deposit=3300,
            optional_costs=[{'label': 'miejsce postojowe', 'amount': 200}],
            monthly_total_known=3540,
        )
        x = ai_parser.apply(self.item(), answer)
        self.assertEqual((x['total'], x['seasonal_totals']['summer'], x['deposit']), (3540, 3200, 3300))
        self.assertEqual(x['optional_costs'][0]['amount'], 200)
        self.assertTrue(x['ai_used'])
        self.assertEqual(x['unknown_utilities'], ['prąd'])
        self.assertNotIn('ai_total_mismatch', [n['code'] for n in x['notes']])

    def test_disagreements_are_reported_not_hidden(self):
        x = ai_parser.apply(self.item(2000), dict(ANSWER, rent=2300, monthly_total_known=9999))
        self.assertEqual(x['rent'], 2000)
        self.assertEqual(
            [n['code'] for n in x['notes']], ['ai_rent_differs', 'unknown_costs', 'total_unknown', 'ai_total_mismatch']
        )

    def test_explicit_no_dishwasher_excludes(self):
        x = evaluate(ai_parser.apply(self.item(2000), dict(ANSWER, dishwasher=False)), settings.defaults())
        self.assertEqual(x['status'], 'excluded')

    def test_all_costs_listed_are_still_added(self):
        # "Opłata podstawowa 2240, administracyjna 600, media 380, razem 3220": complete, but not inside the rent.
        answer = dict(
            ANSWER,
            rent=2240,
            admin_regular=600,
            admin_summer=600,
            admin_winter=600,
            mandatory_extras=[{'label': 'Media', 'amount': 380}],
            unknown_mandatory=[],
            all_included=True,
            monthly_total_known=3220,
        )
        x = ai_parser.apply(self.item(2240), answer)
        self.assertEqual((x['total'], x['exact'], x['seasonal_totals']), (3220, True, {}))
        self.assertNotIn('ai_total_mismatch', [n['code'] for n in x['notes']])
        self.assertEqual(evaluate(x, settings.defaults())['status'], 'excluded')

    def test_fees_inside_the_rent_are_not_added_twice(self):
        answer = dict(
            ANSWER, rent=2500, admin_regular=600, unknown_mandatory=[], all_included=True, monthly_total_known=2500
        )
        self.assertEqual(ai_parser.apply(self.item(2500), answer)['total'], 2500)

    def test_all_included_is_exact(self):
        x = ai_parser.apply(self.item(2000), dict(ANSWER, all_included=True, unknown_mandatory=[], admin_regular=None))
        self.assertEqual((x['total'], x['exact']), (2000, True))
        self.assertEqual(evaluate(x, settings.defaults())['reasons'], [])


if __name__ == '__main__':
    unittest.main()
