"""What the program does, without HTTP: show listings, run a search, queue AI, keep marks."""

import os
import subprocess
import sys
import threading

from . import paths
from . import settings as user_settings
from .ai import parser as ai_parser
from .core import cities
from .core.criteria import evaluate
from .core.errors import Problem, note
from .core.pricing import extract
from .store import db

LOCK = threading.Lock()
SEARCH = None  # the running collector process
AI = {'running': False, 'pending': 0, 'error': None}
AI_STOP = threading.Event()
AI_SKIP = set()  # listings the provider could not parse; tried again on the next search
AI_ERRORS = {
    'ai_daily_limit': 'денний ліміт безкоштовного AI вичерпано, спробуй завтра',
    'ai_unreachable': 'немає зв’язку з провайдером AI',
    'ai_http': 'провайдер AI відповів помилкою',
}


# ---------- listings as shown ----------


def ai_key(data):
    return ai_parser.cache_key(data.get('title'), data.get('description'), data.get('rent'))


def present(row, s, answers, ai_on):
    """One listing as shown now: stored facts, the AI's answer if there is one, current criteria."""
    item = dict(
        row['data'],
        key=row['key'],
        source=row['source'],
        fav=bool(row['fav']),
        rejected=bool(row['rejected']),
        note=row['note'],
        contact=row['contact'],
        first_seen=row['first_seen_at'],
        last_seen=row['last_seen_at'],
    )
    answer = answers.get(ai_key(row['data'])) if ai_on else None
    if answer:
        ai_parser.apply(item, answer)
    evaluate(item, s)
    if ai_on and not answer and item['status'] != 'excluded' and not item['rejected'] and item.get('description'):
        item['warnings'].append(note('ai_pending'))
    if item['rejected']:
        item['reasons'].insert(0, note('rejected_by_hand'))
    item['category'] = (
        'excluded' if item['rejected'] or item['status'] == 'excluded' else 'review' if item['reasons'] else 'candidate'
    )
    return item


def _words(item):
    return set(str(item.get('description') or '').lower().split()[:60])


def _same_text(a, b):
    """Reposts copy the seller's text, so most of the opening words match."""
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.6


def link_duplicates(items):
    """The same flat is often posted on several sites: same area, rooms, rent and nearly the same text."""
    groups = {}
    for item in items:
        if item.get('area') and item.get('rooms') and item.get('rent'):
            groups.setdefault((round(item['area']), item['rooms'], round(item['rent'])), []).append(item)
    for group in groups.values():
        for item in group if 1 < len(group) <= 12 else []:
            same = [
                {'key': o['key'], 'source': o['source'], 'title': o['title']}
                for o in group
                if o is not item and _same_text(item, o)
            ]
            if same:
                item['same_as'] = same


def searching():
    return SEARCH is not None and SEARCH.poll() is None


def state():
    s = user_settings.load(paths.ROOT)
    ai_on = ai_parser.enabled(paths.ROOT)
    rows = db.listings(s['city'])
    answers = db.ai_many(ai_key(row['data']) for row in rows) if ai_on else {}
    items = [present(row, s, answers, ai_on) for row in rows]
    link_duplicates(items)
    search = db.kv_get('search') or {'running': False, 'message': '', 'found': 0, 'errors': [], 'updated': None}
    search['running'] = searching()
    return {
        'items': items,
        'settings': s,
        'cities': cities.public(),
        'search': search,
        'ai': {'enabled': ai_on, 'provider': ai_parser.describe(paths.ROOT), **AI},
    }


# ---------- search ----------


def _watch(child, log, run_id):
    child.wait()
    log.close()
    status = db.kv_get('search') or {}
    if status.get('run_id') == run_id and status.get('running'):  # the collector died without saying goodbye
        status.update(running=False, message='Пошук перервався з помилкою. Деталі у файлі search.log')
        db.kv_set('search', status)
        db.run_finish(run_id, status.get('found', 0), status.get('errors', []), True)
    ai_kick()


def start_search():
    """Search every chosen site for the current city. Returns False if a search is already running."""
    global SEARCH
    with LOCK:
        if searching():
            return False
        s = user_settings.load(paths.ROOT)
        run_id = db.run_start(s['city'])
        db.kv_set('stop', 0)
        db.kv_set(
            'search',
            {
                'run_id': run_id,
                'running': True,
                'message': 'Запускаю пошук',
                'found': 0,
                'errors': [],
                'updated': db.now(),
            },
        )
        AI_SKIP.clear()
        # Kept open for the life of the collector; _watch closes it.
        log = open(paths.ROOT / 'search.log', 'a', buffering=1, encoding='utf-8')  # noqa: SIM115
        SEARCH = subprocess.Popen(
            [sys.executable, '-m', 'flat_finder.sources.collector', '--run', str(run_id)],
            env={**os.environ, 'FLAT_FINDER_HOME': str(paths.ROOT), 'PYTHONIOENCODING': 'utf-8'},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        threading.Thread(target=_watch, args=(SEARCH, log, run_id), daemon=True).start()
    ai_kick()
    return True


def stop_search(wait=12):
    """Ask the collector to finish after the current listing; found listings stay and AI goes on with them."""
    child = SEARCH
    if child is None or child.poll() is not None:
        return
    db.kv_set('stop', (db.kv_get('search') or {}).get('run_id', 0))
    try:
        child.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        child.terminate()


SITE_CRITERIA = ('city', 'budget', 'min_area', 'rooms', 'districts', 'sources')


def restart_search():
    """Stop the running search, if any, and start a new one with the current criteria."""

    def run():
        stop_search()
        child = SEARCH
        if child is not None:
            child.wait()
        start_search()

    threading.Thread(target=run, daemon=True).start()


def save_settings(data):
    """Save criteria. When what the sites are asked for changes, the search starts over so results match."""
    before = user_settings.load(paths.ROOT)
    after = user_settings.save(paths.ROOT, data)
    restarted = any(before[key] != after[key] for key in SITE_CRITERIA)
    if restarted:
        restart_search()
    else:
        ai_kick()
    return {**after, 'search_restarted': restarted}


def clear_listings():
    if searching():
        raise Problem('search_running')
    AI_STOP.set()
    db.clear_listings()
    db.kv_set('search', {'running': False, 'message': '', 'found': 0, 'errors': [], 'updated': None})


def import_manual(data):
    """A listing pasted by the user from any site."""
    if not isinstance(data, dict) or not str(data.get('description') or '').strip():
        raise Problem('description_needed')
    url = str(data.get('url') or '').strip()
    if url and not url.startswith(('http://', 'https://')):
        raise Problem('bad_link')
    try:
        rent = float(data['rent']) if data.get('rent') not in (None, '') else None
    except (TypeError, ValueError):
        raise Problem('number_needed', field='rent') from None
    s = user_settings.load(paths.ROOT)
    item = extract(
        str(data.get('title') or 'Додане оголошення')[:300],
        str(data['description'])[:50000],
        rent,
        url=url,
        city=s['city'],
    )
    key = db.upsert_listing(item, 'manual', s['city'])
    ai_kick()
    return key


def set_mark(data):
    if not isinstance(data, dict) or not data.get('key'):
        raise Problem('bad_request')
    if data.get('contact') is not None and data['contact'] not in db.CONTACTS:
        raise Problem('bad_request')
    db.set_mark(
        str(data['key']),
        fav=data.get('fav'),
        rejected=data.get('rejected'),
        note=data.get('note'),
        contact=data.get('contact'),
    )
    if data.get('rejected') is False:
        ai_kick()


def import_marks(data):
    """Favourites and rejections that an older version kept in the browser."""
    for field in ('fav', 'rejected'):
        for key in (data.get(field) or [])[:5000] if isinstance(data, dict) else []:
            db.set_mark(str(key), **{field: True})


# ---------- AI: one queue, one listing at a time ----------


def ai_todo(rows, s, answers):
    """Listings still worth a request under the current criteria."""
    return [
        row
        for row in rows
        if row['data'].get('description')
        and not row['rejected']
        and ai_key(row['data']) not in answers
        and ai_key(row['data']) not in AI_SKIP
        and evaluate(dict(row['data']), s)['status'] != 'excluded'
    ]


def ai_worker():
    """The only place that asks the AI.

    The queue is read again before each request, so new listings and changed criteria are picked up at once.
    """
    try:
        while not AI_STOP.is_set() and ai_parser.enabled(paths.ROOT):
            s = user_settings.load(paths.ROOT)
            rows = db.listings(s['city'])
            todo = ai_todo(rows, s, db.ai_many(ai_key(row['data']) for row in rows))
            AI['pending'] = len(todo)
            if not todo:
                if not searching():
                    break
                AI_STOP.wait(3)
                continue
            data = min(todo, key=lambda row: row['data'].get('total') or float('inf'))['data']
            try:
                ai_parser.extract(data.get('title'), data.get('description'), data.get('rent'), paths.ROOT)
            except ai_parser.AIUnavailable as error:
                AI['error'] = AI_ERRORS.get(error.code, error.code)
                break
            except Exception:
                AI_SKIP.add(ai_key(data))
    finally:
        AI['running'] = False


def ai_kick():
    """Start the queue if there may be work. Nothing happens when it is running or AI is off."""
    if not ai_parser.enabled(paths.ROOT):
        return
    with LOCK:
        if AI['running']:
            return
        AI.update(running=True, error=None)
        AI_STOP.clear()
    threading.Thread(target=ai_worker, daemon=True).start()
