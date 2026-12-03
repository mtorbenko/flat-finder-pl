# Contributing

## Ground rules

These keep both users and the sites safe. Changes that break them are not accepted.

- No proxies, address rotation, stealth browser modes or automatic CAPTCHA solving.
- When a site blocks access, the collector stops on that site and tells the user.
- Pauses and limits live in the shared loop in `sources/collector.py`; an adapter cannot change them.
- The program runs locally only. No shared server and no publishing of collected listings.
- No real listings, addresses, phone numbers or keys in the repository. Tests use invented data.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cd frontend && npm install
```

## Adding a city

Create `src/flat_finder/cities/<city>.toml`:

```toml
name = "Katowice"

[sources]
olx = { slug = "katowice" }
otodom = { path = "slaskie/katowice/katowice/katowice" }

[[districts]]
name = "Ligota-Panewniki"
aliases = ["ligocie"]          # optional: forms of the name found in descriptions
olx = "123"                    # optional: the site's own district id
otodom = "ligota--panewniki"   # optional
```

Open the search URLs in a browser to check them. Districts are optional: without site ids a district is searched city-wide and recognised from the listing text. `test_every_city_file_is_usable` checks the file.

## Adding a site

Write a module in `src/flat_finder/sources/` modelled on `olx.py` (browser) or `trojmiasto.py` (plain pages), list it in `sources/__init__.py`, and add tests on invented markup. `sources/base.py` describes what an adapter provides.

## Before opening a pull request

```bash
.venv/bin/python -m ruff check . && .venv/bin/python -m ruff format --check .
.venv/bin/python -m pytest
cd frontend && npm run format:check && npm run build
```

Commit the rebuilt `src/flat_finder/web` together with interface changes. Interface text and reason wording live in `frontend/src/text.js`; reusable controls in `frontend/src/components/ui.jsx`.
