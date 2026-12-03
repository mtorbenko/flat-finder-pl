import io
import json
import stat
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from helpers import HomeCase

from flat_finder.ai import parser, setup

KEY = 'AIzaSECRET-test-value-1234'


def rejected(code, body):
    def fail(*a):
        raise HTTPError('u', code, 'x', None, io.BytesIO(body.encode()))

    return fail


class AISetupTests(HomeCase):
    def saved(self):
        return (self.root / '.env').read_text()

    def test_key_saved_after_check_and_never_returned(self):
        with patch.object(parser, '_post', return_value={}) as post:
            out = setup.save(self.root, {'provider': 'gemini', 'key': KEY})
        post.assert_called_once()
        self.assertIn('GEMINI_API_KEY=' + KEY, self.saved())
        self.assertEqual(out['provider'], 'gemini')
        self.assertNotIn(KEY, json.dumps(out))
        self.assertNotIn(KEY, json.dumps(setup.public_config(self.root)))
        self.assertEqual(next(p for p in out['providers'] if p['id'] == 'gemini')['key_hint'], '1234')
        if sys.platform != 'win32':  # Windows has no owner-only mode bits
            self.assertEqual(stat.S_IMODE((self.root / '.env').stat().st_mode), 0o600)

    def test_bad_key_is_explained_and_not_saved(self):
        with (
            patch.object(parser, '_post', rejected(400, '{"message":"Invalid Auth key."}')),
            self.assertRaisesRegex(ValueError, 'не прийняв ключ'),
        ):
            setup.save(self.root, {'provider': 'gemini', 'key': 'AQ.bad'})
        self.assertFalse((self.root / '.env').exists())

    def test_gemini_uses_native_endpoint_with_one_credential(self):
        class Reply(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        answer = {'candidates': [{'content': {'parts': [{'text': '{"rent": 1}'}]}}]}
        c = {'provider': 'gemini', 'base_url': parser.PRESETS['gemini'][0], 'api_key': 'AQ.Ab-key', 'timeout': 5}
        payload = {
            'model': 'gemini-2.5-flash',
            'temperature': 0,
            'response_format': {'type': 'json_object'},
            'messages': [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': 'U'}],
        }
        with patch.object(parser, 'urlopen', return_value=Reply(json.dumps(answer).encode())) as call:
            out = parser._post(c, payload)
        req = call.call_args[0][0]
        body = json.loads(req.data)
        self.assertTrue(req.full_url.endswith('/v1beta/models/gemini-2.5-flash:generateContent'))
        self.assertEqual(req.get_header('X-goog-api-key'), 'AQ.Ab-key')
        self.assertIsNone(req.get_header('Authorization'))
        self.assertEqual(body['systemInstruction']['parts'][0]['text'], 'S')
        self.assertEqual(body['generationConfig']['responseMimeType'], 'application/json')
        self.assertEqual(out['choices'][0]['message']['content'], '{"rent": 1}')

    def test_aq_key_falls_back_to_model_that_accepts_it(self):
        def post(c, payload):
            if payload['model'] != 'gemini-3.5-flash':
                rejected(401, 'ACCESS_TOKEN_TYPE_UNSUPPORTED')()
            return {}

        with patch.object(parser, '_post', post):
            out = setup.save(self.root, {'provider': 'gemini', 'key': 'AQ.Ab-key'})
        self.assertEqual(out['model'], 'gemini-3.5-flash')
        self.assertIn('AQ.Ab-key', self.saved())

    def test_retired_gemini_model_is_replaced(self):
        def post(c, payload):
            if payload['model'] != 'gemini-3.1-flash-lite':
                rejected(404, 'no longer available to new users')()
            return {}

        with patch.object(parser, '_post', post):
            out = setup.save(self.root, {'provider': 'gemini', 'key': 'AQ.Ab-key'})
        self.assertEqual(out['model'], 'gemini-3.1-flash-lite')
        self.assertIn('AI_MODEL=gemini-3.1-flash-lite', self.saved())

    def test_aq_key_rejected_everywhere_is_not_saved(self):
        with (
            patch.object(parser, '_post', rejected(401, 'ACCESS_TOKEN_TYPE_UNSUPPORTED')),
            self.assertRaisesRegex(ValueError, 'на боці Google'),
        ):
            setup.save(self.root, {'provider': 'gemini', 'key': 'AQ.Ab-key'})
        self.assertFalse((self.root / '.env').exists())

    def test_empty_field_keeps_stored_key(self):
        (self.root / '.env').write_text(f'AI_PROVIDER=gemini\nGEMINI_API_KEY={KEY}\nAI_MIN_INTERVAL=9\n')
        with patch.object(parser, '_post', return_value={}) as post:
            setup.save(self.root, {'provider': 'gemini', 'key': ''})
        self.assertEqual(post.call_args[0][0]['api_key'], KEY)
        self.assertIn(KEY, self.saved())
        self.assertIn('AI_MIN_INTERVAL=9', self.saved())

    def test_key_cannot_add_env_lines(self):
        with self.assertRaises(ValueError):
            setup.save(self.root, {'provider': 'gemini', 'key': 'a\nAI_BASE_URL=http://evil'})

    def test_off_stays_off_with_a_stored_key(self):
        (self.root / '.env').write_text(f'AI_PROVIDER=gemini\nGEMINI_API_KEY={KEY}\n')
        setup.save(self.root, {'provider': 'off'})
        self.assertFalse(parser.enabled(self.root))
        self.assertIn(KEY, self.saved())

    def test_delete_key_turns_active_provider_off(self):
        (self.root / '.env').write_text(f'AI_PROVIDER=gemini\nGEMINI_API_KEY={KEY}\n')
        out = setup.delete_key(self.root, 'gemini')
        self.assertNotIn(KEY, self.saved())
        self.assertEqual(out['provider'], 'off')


class QuotaTests(HomeCase):
    C = {
        'provider': 'gemini',
        'model': parser.GEMINI_MODELS[0],
        'base_url': 'u',
        'api_key': 'k',
        'timeout': 5,
        'min_interval': 0,
    }
    DAILY = '{"violations":[{"quotaId":"GenerateRequestsPerDayPerProjectPerModel-FreeTier"}],"retryDelay":"19173s"}'

    def test_daily_limit_moves_to_next_model_and_remembers(self):
        seen = []

        def post(c, payload):
            seen.append(payload['model'])
            if payload['model'] == parser.GEMINI_MODELS[0]:
                rejected(429, self.DAILY)()
            return {'choices': [{'message': {'content': '{}'}}]}

        with patch.object(parser, '_post', post):
            parser._call(self.C, 'p')
            parser._call(self.C, 'p')
        self.assertEqual(seen, [parser.GEMINI_MODELS[0], parser.GEMINI_MODELS[1], parser.GEMINI_MODELS[1]])

    def test_all_models_exhausted_stops_calling(self):
        calls = []

        def post(c, payload):
            calls.append(1)
            rejected(429, self.DAILY)()

        with patch.object(parser, '_post', post):
            for _ in range(2):
                with self.assertRaises(parser.AIUnavailable) as raised:
                    parser._call(self.C, 'p')
                self.assertEqual(raised.exception.code, 'ai_daily_limit')
        self.assertEqual(len(calls), len(parser.GEMINI_MODELS))

    def test_short_limit_waits_as_google_asks(self):
        answers = [
            rejected(429, '{"quotaId":"PerMinute","retryDelay":"17s"}'),
            lambda *a: {'choices': [{'message': {'content': '{}'}}]},
        ]
        with (
            patch.object(parser, '_post', lambda c, p: answers.pop(0)(c, p)),
            patch.object(parser.time, 'sleep') as sleep,
        ):
            parser._call(self.C, 'p')
        self.assertEqual(sleep.call_args[0][0], 17.0)


if __name__ == '__main__':
    unittest.main()
