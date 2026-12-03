CREATE TABLE listings (
    key TEXT PRIMARY KEY,            -- the listing's address, or manual:<hash> for pasted text
    source TEXT NOT NULL,            -- olx | otodom | trojmiasto | manual
    city TEXT NOT NULL,
    data TEXT NOT NULL,              -- facts read by the parser, JSON
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    run_id INTEGER                   -- the search that saw it last
);
CREATE INDEX listings_city ON listings (city);

CREATE TABLE marks (
    key TEXT PRIMARY KEY,
    fav INTEGER NOT NULL DEFAULT 0,
    rejected INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    contact TEXT NOT NULL DEFAULT '',   -- '' | written | called | viewing | declined
    updated_at TEXT NOT NULL
);

CREATE TABLE search_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    found INTEGER NOT NULL DEFAULT 0,
    errors TEXT NOT NULL DEFAULT '[]',
    stopped INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE ai_cache (
    key TEXT PRIMARY KEY,
    model TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE kv (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
