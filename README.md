# flat-finder-pl

**A local tool for renting a flat in Poland that shows what a flat really costs per month** — rent, the administrative fee (*czynsz administracyjny*) and every other mandatory payment added up, instead of the headline price on the listing.

It searches OLX, Otodom and Trojmiasto with your own criteria, reads each listing's description, and sorts the results into *candidates*, *to clarify* and *rejected*. Everything runs on your own computer: no server, no account, no tracking.

![The interface: listings on the left, the monthly cost breakdown of the selected flat on the right](docs/images/desktop.png)

<p align="center"><img src="docs/images/mobile.png" width="300" alt="The same listing on a phone"></p>

## Why

On Polish rental sites the price you filter by is only the rent. The administrative fee, utilities and other charges are hidden in the free-text description, often as *„+ opłaty”*. In a sample of 132 listings from Gdańsk, the median administrative fee was 775 zł — 27.5 % on top of the rent — and 38 % of flats that looked within a 2 700 zł budget were over it once the fees were added.

## Features

- **Real monthly cost.** Parses Polish descriptions for rent, administrative fee, seasonal (summer/winter) fees, utilities, per-person rates and the deposit. An unknown charge is never treated as zero: the total reads *„from 2 400 zł”* and the missing items are listed.
- **Your criteria, applied instantly.** Budget for the whole month, rooms, area, districts, dishwasher, bathtub. Changing them re-evaluates stored listings at once; changing what the sites are asked for restarts the search.
- **Three sites, eight cities.** OLX and Otodom in a visible browser, Trojmiasto over plain HTTP. Gdańsk, Gdynia, Sopot, Warsaw, Kraków, Wrocław, Poznań and Łódź. In Gdańsk every district is filtered on the sites themselves.
- **Optional AI extraction.** Gemini, Groq, OpenRouter, OpenAI or a local Ollama model reads the cost structure more reliably than rules. The AI only *names* the charges; the sum is always computed locally, and disagreements are shown. Each listing is asked about once, only if it passes your criteria, and free-tier daily limits are handled by moving to the next model.
- **Working list.** Favourites, rejecting by hand, notes and contact status per listing, and detection of the same flat posted on several sites.
- **Respectful collection.** One visible browser, limited pages, pauses between listings. No proxies, no stealth, no CAPTCHA solving; a site that asks to confirm access is left alone for that run.

## Quick start

Requires Python 3.11 or newer.

| System | Run |
|---|---|
| macOS | double-click `Start.command` |
| Windows | double-click `Start.bat` |

The first start creates a virtual environment and downloads Chromium for the search, which takes a few minutes. The interface then opens at <http://127.0.0.1:8765>. Pick your city and criteria under **Критерії** and press the search button.

To try the interface on invented listings without visiting any site:

```bash
.venv/bin/python scripts/demo.py
```

The interface is in Ukrainian.

## How it works

```text
            ┌────────────────────────────┐
            │  React interface (browser) │
            └──────────────┬─────────────┘
                           │ JSON over 127.0.0.1
┌──────────────────────────▼──────────────────────────┐
│ FastAPI  ──  app.py: state, search control, AI queue │
└───────┬──────────────────┬──────────────────┬───────┘
        │                  │                  │
┌───────▼───────┐  ┌───────▼───────┐  ┌───────▼────────┐
│ core/         │  │ store/        │  │ sources/       │
│ pricing,      │  │ SQLite,       │  │ collector (own │
│ criteria,     │  │ migrations,   │  │ process) + OLX,│
│ cities        │  │ AI answers    │  │ Otodom, Trój.  │
└───────────────┘  └───────────────┘  └────────────────┘
```

- **Facts and judgement are separate.** The parser turns a description into facts once. Criteria are applied on every read, so a settings change never needs a re-scan, and an AI answer is laid over the stored facts without rewriting them.
- **One place asks the AI.** A single background queue picks the next listing that passes the current criteria and has no answer yet. Answers are keyed by the listing text, so a flat found again — on another day or another site — is never sent twice.
- **The collector runs as its own process** and talks to the server through SQLite (WAL mode), so a stuck browser never blocks the interface and can be stopped cleanly.
- **Cities are data.** Each city is a TOML file with its districts and the sites' own district ids; adding a city needs no code.

More detail in [docs/architecture.md](docs/architecture.md).

## Project layout

```text
src/flat_finder/
  core/        parsing, criteria and districts — no files, network or browser
  cities/      one TOML file per city
  sources/     site adapters and the shared collector loop
  ai/          provider presets, extraction, key setup
  store/       SQLite store, migrations, import of older data
  app.py       what the program does: state, search, AI queue, marks
  api/         FastAPI routes for the interface
  web/         the built interface (source in frontend/)
frontend/      React + Tailwind CSS source
tests/         unit and flow tests on invented data
scripts/       demo with invented listings
sylwester/     a one-off companion: houses for New Year's Eve for a group
```

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
.venv/bin/python -m ruff check . && .venv/bin/python -m ruff format --check .
```

The interface:

```bash
cd frontend && npm install
npm run dev      # hot reload, proxies /api to a running program on :8765
npm run build    # writes the bundle into src/flat_finder/web
```

The built bundle is committed so that running the program needs no Node. CI checks on macOS and Windows that the tests pass and that the committed bundle matches its source.

## Data and privacy

Everything is stored in the user's data folder — `~/Library/Application Support/flat-finder-pl` on macOS, `%LOCALAPPDATA%\flat-finder-pl` on Windows: the SQLite database, settings, the AI key and the browser profile. Nothing is sent anywhere except the pages the browser opens and, if enabled, listing descriptions to the chosen AI provider (Ollama keeps them on the computer). The server listens on `127.0.0.1` only and refuses requests from other sites.

This is a personal tool: each person runs their own copy for their own search and is responsible for respecting the terms of the sites it opens. Collected listings are never published.

## License

[MIT](LICENSE)
