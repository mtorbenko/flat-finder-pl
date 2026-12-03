"""Choose the AI provider and store its key from the interface.

The key stays in the local .env file and is never sent back to the page.
"""

import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError

from . import parser

OFF = 'off'
KEY_URLS = {
    'gemini': 'https://aistudio.google.com/apikey',
    'groq': 'https://console.groq.com/keys',
    'openrouter': 'https://openrouter.ai/keys',
    'ollama': 'https://ollama.com',
    'openai': 'https://platform.openai.com/api-keys',
}
_MODEL = re.compile(r'^[\w.:/-]{1,120}$')


class _ModelRefused(ValueError):
    pass


def _stored(root):
    try:
        lines = (Path(root) / '.env').read_text(encoding='utf-8').splitlines()
    except FileNotFoundError:
        return {}
    pairs = (line.partition('=') for line in lines)
    return {k.strip(): v.strip().strip('"\'') for k, sep, v in pairs if sep}


def _update_env(root, updates):
    """Set the given keys, remove those set to None, keep every other line. Owner-only file."""
    path = Path(root) / '.env'
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except FileNotFoundError:
        lines = []
    kept = [line for line in lines if line.partition('=')[0].strip() not in updates]
    kept += [f'{k}={v}' for k, v in updates.items() if v is not None]
    tmp = path.with_suffix('.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write('\n'.join(kept) + '\n')
    tmp.replace(path)
    parser._down_until = 0.0  # a new configuration deserves an immediate attempt


def public_config(root):
    """What the page may know: no key, only its last four characters."""
    c, stored, providers = parser.config(root), _stored(root), []
    for pid, (_, model, key_var, _, _) in parser.PRESETS.items():
        key = stored.get(key_var, '') if key_var else ''
        providers.append(
            {
                'id': pid,
                'label': parser.LABELS[pid],
                'needs_key': bool(key_var),
                'key_url': KEY_URLS[pid],
                'model': model,
                'key_hint': key[-4:] if key else '',
            }
        )
    active = c['provider'] if parser.enabled(root) else OFF
    return {'provider': active, 'model': c['model'], 'providers': providers}


def _explain(provider, code, body):
    text = body.lower()
    if code == 429:
        return 'Ліміт запитів вичерпано. Спробуй за кілька хвилин'
    if code in (401, 403) or (code == 400 and re.search(r'auth|api[ _-]?key', text)):
        if 'ACCESS_TOKEN_TYPE_UNSUPPORTED' in body:
            return (
                'Google не прийняв цей ключ AQ. Перевір, чи скопійовано його повністю. '
                'Якщо так, це відома проблема на боці Google: створи новий ключ або вибери Groq чи OpenRouter'
            )
        return 'Провайдер не прийняв ключ. Перевір, чи скопійовано його повністю'
    if code == 404:
        return 'Модель не знайдено' + (': завантаж її командою ollama pull' if provider == 'ollama' else '')
    if code >= 500:
        return 'Сервіс провайдера тимчасово не працює. Спробуй пізніше'
    return f'Провайдер відхилив запит (HTTP {code})'


def _check(provider, key, model):
    """Try the model, then other Gemini models if Google refuses this one. Returns the working model."""
    try:
        _try_model(provider, key, model)
        return model
    except _ModelRefused as refused:
        if provider != 'gemini':
            raise ValueError(str(refused)) from refused
        for alternative in parser.GEMINI_MODELS:
            if alternative == model:
                continue
            try:
                _try_model(provider, key, alternative)
                return alternative
            except ValueError:
                pass
        raise ValueError(str(refused)) from refused


def _try_model(provider, key, model):
    """One tiny real request. Raises ValueError with a message for the user."""
    base, _, _, _, timeout = parser.PRESETS[provider]
    c = {'provider': provider, 'base_url': base, 'api_key': key, 'timeout': min(timeout, 25)}
    payload = {'model': model, 'max_tokens': 16, 'messages': [{'role': 'user', 'content': 'Reply with OK'}]}
    try:
        parser._post(c, payload)
    except HTTPError as error:
        body = error.read().decode('utf-8', 'replace')
        kind = (
            _ModelRefused
            if error.code in (404, 503) or 'PerDay' in body or 'ACCESS_TOKEN_TYPE_UNSUPPORTED' in body
            else ValueError
        )
        raise kind(_explain(provider, error.code, body)) from error
    except (URLError, OSError) as error:
        hint = (
            'Ollama не відповідає. Запусти її'
            if provider == 'ollama'
            else 'Немає зв’язку з провайдером. Перевір інтернет'
        )
        raise (_ModelRefused if provider == 'gemini' else ValueError)(hint) from error


def save(root, data):
    """Check the provider and key, and store them only if they work."""
    provider = str(data.get('provider') or '')
    if provider == OFF:
        _update_env(root, {'AI_PROVIDER': OFF, 'AI_MODEL': None, 'AI_BASE_URL': None})
        return public_config(root)
    if provider not in parser.PRESETS:
        raise ValueError('Невідомий провайдер')
    _, default_model, key_var, _, _ = parser.PRESETS[provider]
    stored, current = _stored(root), parser.config(root)
    key = str(data.get('key') or '').strip()
    if len(key) > 500 or re.search(r'\s', key):
        raise ValueError('Ключ має бути одним рядком без пробілів')
    if key_var:
        key = key or stored.get(key_var, '')
        if not key:
            raise ValueError('Встав ключ')
    else:
        key = ''
    model = str(data.get('model') or '').strip() or (
        current['model'] if current['provider'] == provider else default_model
    )
    if not _MODEL.match(model):
        raise ValueError('Некоректна назва моделі')
    model = _check(provider, key, model)
    updates = {
        'AI_PROVIDER': provider,
        'AI_API_KEY': None,
        'AI_BASE_URL': None,
        'AI_MODEL': None if model == default_model else model,
    }
    if key_var:
        updates[key_var] = key
    _update_env(root, updates)
    return public_config(root)


def delete_key(root, provider):
    if provider not in parser.PRESETS or not parser.PRESETS[provider][2]:
        raise ValueError('Невідомий провайдер')
    updates = {parser.PRESETS[provider][2]: None}
    if parser.config(root)['provider'] == provider:
        updates['AI_PROVIDER'] = OFF
    _update_env(root, updates)
    return public_config(root)
