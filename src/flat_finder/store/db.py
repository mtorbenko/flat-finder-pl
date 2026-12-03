"""SQLite storage in the user's data folder. Plain sqlite3 and numbered SQL migrations.

Every call opens its own short connection, so the server threads and the collector
process can all write. WAL mode lets them read while another one writes.
"""

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .. import paths

FILE = 'flat-finder.db'
MIGRATIONS = Path(__file__).resolve().parent / 'migrations'
CONTACTS = ('', 'written', 'called', 'viewing', 'declined')
_ready = set()


def now():
    return time.strftime('%Y-%m-%d %H:%M')


def _migrate(conn):
    version = conn.execute('PRAGMA user_version').fetchone()[0]
    for path in sorted(MIGRATIONS.glob('*.sql')):
        number = int(path.name.split('_')[0])
        if number > version:
            conn.executescript(f'BEGIN;\n{path.read_text(encoding="utf-8")}\nPRAGMA user_version = {number};\nCOMMIT;')


@contextmanager
def open_db():
    root = Path(paths.ROOT)
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys = ON')
        if str(root) not in _ready:
            conn.execute('PRAGMA journal_mode = WAL')
            _migrate(conn)
            _ready.add(str(root))
        with conn:
            yield conn
    finally:
        conn.close()


def exists():
    return (Path(paths.ROOT) / FILE).exists()


def listing_key(item):
    if item.get('url'):
        return item['url']
    text = f'{item.get("title")}\n{item.get("description")}'
    return 'manual:' + hashlib.sha256(text.encode()).hexdigest()[:16]


# ---------- listings ----------


def upsert_listing(item, source, city, run_id=None, seen_at=None):
    """Store the listing's current facts. Returns the key."""
    key, seen_at = listing_key(item), seen_at or now()
    data = json.dumps(item, ensure_ascii=False)
    with open_db() as db:
        db.execute(
            """INSERT INTO listings (key, source, city, data, first_seen_at, last_seen_at, run_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (key) DO UPDATE SET
                   source = excluded.source, city = excluded.city, data = excluded.data,
                   last_seen_at = excluded.last_seen_at, run_id = COALESCE(excluded.run_id, run_id)""",
            (key, source, city, data, seen_at, seen_at, run_id),
        )
    return key


def listings(city):
    with open_db() as db:
        rows = db.execute(
            """SELECT l.*, COALESCE(m.fav, 0) AS fav, COALESCE(m.rejected, 0) AS rejected, COALESCE(m.note, '') AS note,
                                    COALESCE(m.contact, '') AS contact
                             FROM listings l LEFT JOIN marks m ON m.key = l.key WHERE l.city = ?""",
            (city,),
        ).fetchall()
    return [{**dict(row), 'data': json.loads(row['data'])} for row in rows]


def count_listings():
    with open_db() as db:
        return db.execute('SELECT COUNT(*) FROM listings').fetchone()[0]


def clear_listings():
    """Forget every listing and its marks. AI answers and settings stay."""
    with open_db() as db:
        db.execute('DELETE FROM listings')
        db.execute('DELETE FROM marks')
        db.execute('DELETE FROM search_runs')


# ---------- marks: favourite, rejected by hand, note, contact ----------


def set_mark(key, **fields):
    allowed = {k: v for k, v in fields.items() if k in ('fav', 'rejected', 'note', 'contact') and v is not None}
    if not allowed:
        return
    with open_db() as db:
        db.execute('INSERT OR IGNORE INTO marks (key, updated_at) VALUES (?, ?)', (key, now()))
        for field, value in allowed.items():
            value = int(bool(value)) if field in ('fav', 'rejected') else str(value)[:2000]
            db.execute(f'UPDATE marks SET {field} = ?, updated_at = ? WHERE key = ?', (value, now(), key))
        if allowed.get('rejected'):
            db.execute('UPDATE marks SET fav = 0 WHERE key = ?', (key,))


# ---------- search runs ----------


def run_start(city):
    with open_db() as db:
        return db.execute('INSERT INTO search_runs (city, started_at) VALUES (?, ?)', (city, now())).lastrowid


def run_finish(run_id, found, errors, stopped):
    with open_db() as db:
        db.execute(
            'UPDATE search_runs SET finished_at = ?, found = ?, errors = ?, stopped = ? WHERE id = ?',
            (now(), found, json.dumps(errors, ensure_ascii=False), int(stopped), run_id),
        )


def last_run():
    with open_db() as db:
        row = db.execute('SELECT * FROM search_runs ORDER BY id DESC LIMIT 1').fetchone()
    return dict(row) if row else None


# ---------- AI answers ----------


def ai_get(key):
    with open_db() as db:
        row = db.execute('SELECT data FROM ai_cache WHERE key = ?', (key,)).fetchone()
    return json.loads(row['data']) if row else None


def ai_many(keys):
    keys, found = list(keys), {}
    with open_db() as db:
        for start in range(0, len(keys), 500):
            chunk = keys[start : start + 500]
            for row in db.execute(f'SELECT key, data FROM ai_cache WHERE key IN ({",".join("?" * len(chunk))})', chunk):
                found[row['key']] = json.loads(row['data'])
    return found


def ai_put(key, data, model=''):
    with open_db() as db:
        db.execute(
            'INSERT OR REPLACE INTO ai_cache (key, model, data, created_at) VALUES (?, ?, ?, ?)',
            (key, model, json.dumps(data, ensure_ascii=False), now()),
        )


# ---------- small values shared between the server and the collector ----------


def kv_get(name, default=None):
    with open_db() as db:
        row = db.execute('SELECT value FROM kv WHERE name = ?', (name,)).fetchone()
    return json.loads(row['value']) if row else default


def kv_set(name, value):
    with open_db() as db:
        db.execute(
            'INSERT OR REPLACE INTO kv (name, value) VALUES (?, ?)', (name, json.dumps(value, ensure_ascii=False))
        )
