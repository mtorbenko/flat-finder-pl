"""Structured AI extraction of Polish rental costs. The arithmetic stays local.

Any OpenAI-compatible Chat Completions endpoint works. Presets cover free tiers
(Gemini, Groq, OpenRouter) and a fully local model (Ollama). Results are cached
by a hash of the listing text, so a re-scan never re-sends a known description.
"""

import contextlib
import hashlib
import json
import os
import re
import ssl
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import certifi

from ..core.errors import note
from ..store import db

# python.org builds on macOS ship without system certificates.
SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

# Free Gemini gives each model its own small daily quota (20 requests on full Flash),
# so the lite models come first and the rest take over when one runs out.
GEMINI_MODELS = ('gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.6-flash', 'gemini-3.5-flash')

# provider: (base_url, default model, key variable, min seconds between calls, timeout)
PRESETS = {
    'gemini': ('https://generativelanguage.googleapis.com/v1beta', GEMINI_MODELS[0], 'GEMINI_API_KEY', 4.5, 60),
    'groq': ('https://api.groq.com/openai/v1', 'llama-3.3-70b-versatile', 'GROQ_API_KEY', 2.5, 60),
    'openrouter': (
        'https://openrouter.ai/api/v1',
        'meta-llama/llama-3.3-70b-instruct:free',
        'OPENROUTER_API_KEY',
        4.0,
        90,
    ),
    'ollama': ('http://127.0.0.1:11434/v1', 'qwen2.5:7b', None, 0.0, 180),
    'openai': ('https://api.openai.com/v1', 'gpt-4o-mini', 'OPENAI_API_KEY', 0.0, 45),
}
LABELS = {
    'gemini': 'Gemini (безкоштовно)',
    'groq': 'Groq (безкоштовно)',
    'openrouter': 'OpenRouter (безкоштовно)',
    'ollama': 'Ollama (локально)',
    'openai': 'OpenAI',
    'custom': 'власний API',
}
ENV_KEYS = [
    'AI_PROVIDER',
    'AI_API_KEY',
    'AI_MODEL',
    'AI_BASE_URL',
    'AI_MIN_INTERVAL',
    'OPENAI_API_KEY',
    'GEMINI_API_KEY',
    'GROQ_API_KEY',
    'OPENROUTER_API_KEY',
]
PROMPT_VERSION = 2  # bump to invalidate cached answers after prompt/schema changes

# Every property is required because strict structured outputs demand it.
SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': [
        'rent',
        'admin_regular',
        'admin_summer',
        'admin_winter',
        'mandatory_extras',
        'unknown_mandatory',
        'deposit',
        'optional_costs',
        'dishwasher',
        'bathtub',
        'all_included',
        'per_person_charge',
        'monthly_total_known',
        'evidence',
        'summary',
    ],
    'properties': {
        'rent': {'type': ['number', 'null']},
        'admin_regular': {'type': ['number', 'null']},
        'admin_summer': {'type': ['number', 'null']},
        'admin_winter': {'type': ['number', 'null']},
        'mandatory_extras': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['label', 'amount'],
                'properties': {'label': {'type': 'string'}, 'amount': {'type': 'number'}},
            },
        },
        'unknown_mandatory': {'type': 'array', 'items': {'type': 'string'}},
        'deposit': {'type': ['number', 'null']},
        'optional_costs': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['label', 'amount'],
                'properties': {'label': {'type': 'string'}, 'amount': {'type': 'number'}},
            },
        },
        'dishwasher': {'type': ['boolean', 'null']},
        'bathtub': {'type': ['boolean', 'null']},
        'all_included': {'type': ['boolean', 'null']},
        'per_person_charge': {'type': 'boolean'},
        'monthly_total_known': {'type': ['number', 'null']},
        'evidence': {'type': 'string'},
        'summary': {'type': 'string'},
    },
}

_CALL_LOCK = threading.Lock()  # serialises calls so free-tier rate limits hold across threads
_last_call = 0.0
_down_until = 0.0  # short circuit-breaker when the endpoint is unreachable


def config(root):
    """Read only the expected keys: environment first, then the local non-versioned .env."""
    raw = {k: os.environ.get(k, '') for k in ENV_KEYS}
    path = Path(root) / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            key, sep, value = line.partition('=')
            key = key.strip()
            if sep and key in raw and not raw[key]:
                raw[key] = value.strip().strip('"\'')
    provider = raw['AI_PROVIDER'].lower()
    if not provider:
        # Backwards compatible: an old .env with only OPENAI_API_KEY keeps working.
        provider = next((p for p, v in PRESETS.items() if v[2] and raw[v[2]]), '')
        if not provider and raw['AI_BASE_URL']:
            provider = 'custom'
    base, model, key_var, interval, timeout = PRESETS.get(provider, ('', '', None, 0.0, 90))
    with contextlib.suppress(ValueError):
        interval = float(raw['AI_MIN_INTERVAL']) if raw['AI_MIN_INTERVAL'] else interval
    return {
        'provider': provider,
        'base_url': (raw['AI_BASE_URL'] or base).rstrip('/'),
        'model': raw['AI_MODEL'] or model,
        'api_key': raw['AI_API_KEY'] or (raw[key_var] if key_var else ''),
        'min_interval': max(0.0, interval),
        'timeout': timeout,
    }


def enabled(root):
    c = config(root)
    if not c['provider'] or not c['base_url'] or not c['model']:
        return False
    return bool(c['api_key']) or c['provider'] in ('ollama', 'custom')


def describe(root):
    """Short label for the UI, without secrets."""
    c = config(root)
    if not enabled(root):
        return None
    return f'{LABELS.get(c["provider"], c["provider"])} · {c["model"]}'


# ---------- cache ----------


def cache_key(title, description, rent):
    """Same listing text, same answer: independent of the model and of whitespace."""
    tidy = [' '.join(str(title or '').split()), ' '.join(str(description or '').split())[:12000], rent]
    return hashlib.sha256(json.dumps([PROMPT_VERSION, *tidy], ensure_ascii=False).encode()).hexdigest()


# ---------- transport ----------


def _prompt(title, description, advertised_rent):
    rent = 'unknown' if advertised_rent is None else advertised_rent
    return f"""Extract monthly rental costs from this Polish apartment listing. Return facts only from the text.
The advertised rent is {rent} PLN; use it only as a cross-check.
Rent, administrative fee, and each mandatory monthly extra belong to the monthly total. Deposit is never monthly.
Optional parking or optional services are never mandatory. If electricity, gas, water, internet or another
required cost is mentioned without a price, put its Polish label in unknown_mandatory. For summer/winter
administrative charges, fill both fields; monthly_total_known must use the higher season. If a charge is per
person, mark per_person_charge. Set false for dishwasher/bathtub only when explicitly absent; use null when
not stated. all_included is true only when the text explicitly includes all mandatory charges.
Do not invent amounts. evidence must quote the short Polish payment fragment. summary is a short Ukrainian explanation.

TITLE: {title}
DESCRIPTION:
{description[:12000]}"""


def _post_gemini(c, payload):
    """Google's own endpoint: its OpenAI-compatible one rejects the newer AQ. keys."""
    config = {'temperature': payload['temperature']} if 'temperature' in payload else {}
    if 'max_tokens' in payload:
        config['maxOutputTokens'] = payload['max_tokens']
    response_format = payload.get('response_format')
    if response_format:
        config['responseMimeType'] = 'application/json'
        if response_format['type'] == 'json_schema':
            config['responseJsonSchema'] = response_format['json_schema']['schema']
    text = {
        role: '\n'.join(m['content'] for m in payload['messages'] if m['role'] == role) for role in ('system', 'user')
    }
    body = {'contents': [{'role': 'user', 'parts': [{'text': text['user']}]}], 'generationConfig': config}
    if text['system']:
        body['systemInstruction'] = {'parts': [{'text': text['system']}]}
    req = Request(
        f'{c["base_url"]}/models/{payload["model"]}:generateContent',
        data=json.dumps(body).encode(),
        method='POST',
        headers={'Content-Type': 'application/json', 'x-goog-api-key': c['api_key']},
    )
    with urlopen(req, timeout=c['timeout'], context=SSL_CONTEXT) as response:
        data = json.loads(response.read())
    candidates = data.get('candidates') or [{}]
    parts = candidates[0].get('content', {}).get('parts', [])
    return {'choices': [{'message': {'content': ''.join(p.get('text', '') for p in parts)}}]}


def _post(c, payload):
    if c['provider'] == 'gemini':
        return _post_gemini(c, payload)
    headers = {'Content-Type': 'application/json'}
    if c['api_key']:
        headers['Authorization'] = 'Bearer ' + c['api_key']
    if c['provider'] == 'openrouter':
        headers['X-Title'] = 'flat-finder-pl (local)'
    req = Request(
        c['base_url'] + '/chat/completions', data=json.dumps(payload).encode(), method='POST', headers=headers
    )
    with urlopen(req, timeout=c['timeout'], context=SSL_CONTEXT) as response:
        return json.loads(response.read())


def _throttle(c):
    global _last_call
    wait = _last_call + c['min_interval'] - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()


class AIUnavailable(RuntimeError):
    """The provider cannot answer now, so asking about other listings is pointless too."""

    def __init__(self, code, **params):
        super().__init__(code)
        self.code, self.params = code, params


class _DailyLimit(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


_exhausted = {}  # model -> monotonic time when its daily quota returns


def _call(c, prompt, schema=None):
    """Ask the configured model; on Gemini, move to the next model when a daily quota runs out."""
    chain = dict.fromkeys([c['model'], *GEMINI_MODELS]) if c['provider'] == 'gemini' else [c['model']]
    for model in chain:
        if _exhausted.get(model, 0) > time.monotonic():
            continue
        try:
            return _call_model(c, prompt, model, schema or SCHEMA)
        except _DailyLimit as limit:
            _exhausted[model] = time.monotonic() + limit.seconds
    raise AIUnavailable('ai_daily_limit')


def _call_model(c, prompt, model, schema):
    """Prefer strict JSON schema; fall back to plain JSON mode for providers that reject it."""
    global _down_until
    base = {
        'model': model,
        'temperature': 0,
        'messages': [
            {'role': 'system', 'content': 'You extract structured data and reply with JSON only.'},
            {'role': 'user', 'content': prompt},
        ],
    }
    variants = [
        dict(
            base,
            response_format={
                'type': 'json_schema',
                'json_schema': {'name': 'answer', 'strict': True, 'schema': schema},
            },
        ),
        dict(
            base,
            messages=[
                base['messages'][0],
                {
                    'role': 'user',
                    'content': prompt
                    + '\n\nReply with one JSON object matching this JSON Schema:\n'
                    + json.dumps(schema),
                },
            ],
            response_format={'type': 'json_object'},
        ),
    ]
    if time.monotonic() < _down_until:
        raise AIUnavailable('ai_unreachable')
    last_error = None
    with _CALL_LOCK:
        for variant in variants:
            for attempt in range(3):
                _throttle(c)
                try:
                    answer = _post(c, variant)
                    return answer['choices'][0]['message']['content']
                except HTTPError as error:
                    last_error = error
                    body = error.read().decode('utf-8', 'replace')
                    wait = re.search(r'"retryDelay":\s*"(\d+)', body)
                    if error.code == 429 and 'PerDay' in body:
                        raise _DailyLimit(float(wait.group(1)) if wait else 3600.0) from error
                    if error.code in (429, 503) and attempt < 2:
                        retry = wait.group(1) if wait else error.headers.get('Retry-After') if error.headers else None
                        try:
                            delay = min(60.0, float(retry)) if retry else 10.0 * (attempt + 1)
                        except ValueError:
                            delay = 10.0 * (attempt + 1)
                        time.sleep(delay)
                        continue
                    if error.code in (400, 404, 422) and variant is variants[0]:
                        break  # schema mode unsupported → try JSON mode
                    raise AIUnavailable('ai_http', status=error.code) from error
                except URLError as error:
                    _down_until = time.monotonic() + 300
                    raise AIUnavailable('ai_unreachable') from error
                except (KeyError, IndexError, TypeError, ValueError) as error:
                    raise RuntimeError('bad AI answer') from error
    raise AIUnavailable('ai_http', status=getattr(last_error, 'code', 0))


def _parse_json(text):
    if isinstance(text, dict):
        return text
    text = (text or '').strip()
    if text.startswith('```'):
        text = text.strip('`')
        text = text[text.find('{') :]
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end < start:
        raise RuntimeError('AI не повернув JSON')
    try:
        data = json.loads(text[start : end + 1])
    except ValueError as error:
        raise RuntimeError('AI повернув некоректний JSON') from error
    if not isinstance(data, dict):
        raise RuntimeError('AI повернув некоректні дані')
    return data


def _normalize(data):
    """Non-strict providers may drop keys or return odd shapes; coerce to the schema."""

    def num(v):
        if isinstance(v, str):
            try:
                v = float(v.replace(' ', '').replace(',', '.'))
            except ValueError:
                return None
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def boolish(v):
        return v if isinstance(v, bool) else None

    def pairs(v):
        out = []
        for x in v if isinstance(v, list) else []:
            if isinstance(x, dict) and num(x.get('amount')) is not None:
                out.append({'label': str(x.get('label', '')), 'amount': num(x['amount'])})
        return out

    return {
        'rent': num(data.get('rent')),
        'admin_regular': num(data.get('admin_regular')),
        'admin_summer': num(data.get('admin_summer')),
        'admin_winter': num(data.get('admin_winter')),
        'mandatory_extras': pairs(data.get('mandatory_extras')),
        'unknown_mandatory': [str(x) for x in data.get('unknown_mandatory') or [] if isinstance(x, (str, int, float))],
        'deposit': num(data.get('deposit')),
        'optional_costs': pairs(data.get('optional_costs')),
        'dishwasher': boolish(data.get('dishwasher')),
        'bathtub': boolish(data.get('bathtub')),
        'all_included': boolish(data.get('all_included')),
        'per_person_charge': data.get('per_person_charge') is True,
        'monthly_total_known': num(data.get('monthly_total_known')),
        'evidence': str(data.get('evidence') or ''),
        'summary': str(data.get('summary') or ''),
    }


def ask_json(root, prompt, schema):
    """One structured question to the configured provider. Returns (answer, model) for callers that keep answers."""
    settings = config(root)
    return _parse_json(_call(settings, prompt, schema)), settings['model']


def extract(title, description, advertised_rent, root):
    """The AI's reading of one listing, asked once and then kept in the database."""
    if not enabled(root):
        return None
    key = cache_key(title, description, advertised_rent)
    cached = db.ai_get(key)
    if cached:
        return cached
    c = config(root)
    result = _normalize(_parse_json(_call(c, _prompt(title, description, advertised_rent))))
    db.ai_put(key, result, c['model'])
    return result


# ---------- merge into the deterministic result ----------


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None


def apply(item, data):
    """Lay the AI's categories over the parser's facts and sum them locally. Returns the item."""
    data = _normalize(data)
    rent_ai = _number(data['rent'])
    rent = item.get('rent') if item.get('rent') is not None else rent_ai
    seasonal = {
        name: value
        for name, value in [('summer', _number(data['admin_summer'])), ('winter', _number(data['admin_winter']))]
        if value is not None
    }
    admin = max(seasonal.values()) if seasonal else _number(data['admin_regular'])
    extras = [x for x in data['mandatory_extras'] if _number(x['amount']) is not None]
    known_extra = sum(x['amount'] for x in extras)
    all_included = data['all_included'] is True
    unknown = list(dict.fromkeys(data['unknown_mandatory']))
    claimed = _number(data['monthly_total_known'])
    separate = (admin or 0) + known_extra
    # "Everything included" can mean two things: the rent already covers the fees, or every fee is listed
    # with its amount. The AI's own total tells them apart; without it, named amounts are added.
    inside_rent = all_included and (
        separate == 0 or (claimed is not None and rent is not None and abs(claimed - rent) <= 1)
    )
    total = None if rent is None else rent if inside_rent else rent + separate
    notes = [
        n
        for n in item.get('notes', [])
        if n['code'] not in ('unknown_costs', 'total_unknown', 'seasonal_max', 'approximate')
    ]
    if rent_ai is not None and item.get('rent') is not None and abs(rent_ai - item['rent']) > 1:
        notes.append(note('ai_rent_differs', rent=rent_ai))
    if seasonal:
        notes.append(note('seasonal_max'))
    if unknown:
        notes.append(note('unknown_costs', items=unknown))
    if not all_included:
        notes.append(note('total_unknown'))
    if claimed is not None and total is not None and abs(claimed - total) > 1:
        notes.append(note('ai_total_mismatch', claimed=claimed, total=total))
    item.update(
        rent=rent,
        admin=admin,
        extras=extras,
        seasonal_admin=seasonal,
        total=total,
        unknown_utilities=unknown,
        notes=notes,
        seasonal_totals={season: rent + fee + known_extra for season, fee in seasonal.items()}
        if rent is not None and not inside_rent and len(set(seasonal.values())) > 1
        else {},
        deposit=_number(data['deposit']) if _number(data['deposit']) is not None else item.get('deposit'),
        optional_costs=[x for x in data['optional_costs'] if _number(x['amount']) is not None],
        fee_evidence=data['evidence'] or item.get('fee_evidence', ''),
        ai_used=True,
        ai_summary=data['summary'],
        per_person=data['per_person_charge'],
        all_included=all_included,
        exact=all_included and not unknown,
        approximate=False,
    )
    if data['dishwasher'] is not None:
        item['dishwasher'] = data['dishwasher']
    if data['bathtub'] is not None:
        item['bathtub'] = data['bathtub']
    return item
