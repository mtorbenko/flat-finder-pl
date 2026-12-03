# Architecture

## Goals

1. Show the real monthly cost of a rental, honestly: an unknown charge stays unknown.
2. Keep the user's data on their computer and keep collection polite.
3. Stay small enough that one person can understand and change any part of it.

## Data flow

```text
search button ─► app.start_search ─► collector process ─► site adapter ─► core.pricing.extract ─► store (listings)
                                                                                                        │
interface ◄── api /api/state ◄── app.state ◄── core.criteria.evaluate ◄── ai.parser.apply ◄─────────────┘
                                                                              ▲
                                               app.ai_worker ─► ai.parser.extract ─► store (ai_cache)
```

### Facts, answers and judgement

| Layer | Stored | Changes when |
|---|---|---|
| Facts from the parser | `listings.data` | the listing is collected again |
| AI answer | `ai_cache`, keyed by a hash of title, description and rent | never; a new prompt version gets new keys |
| Category and reasons | not stored | computed on every read from the current settings |

Because judgement is computed on read, changing the budget or districts re-sorts thousands of listings in a few milliseconds, and the AI queue immediately picks up listings that started to pass.

### Reasons as codes

Criteria and the parser emit codes such as `{"code": "over_budget", "budget": 2700}`. All wording lives in `frontend/src/text.js`, so the backend has no interface text and tests compare codes rather than sentences.

## Processes

| Process | Role |
|---|---|
| Server (`flat-finder`) | FastAPI on `127.0.0.1:8765`, the AI queue thread |
| Collector (`python -m flat_finder.sources.collector`) | one search run: plain-HTTP sites in a thread, browser sites in Playwright |

They share state through SQLite in WAL mode: the collector writes listings and progress (`kv` table), the server reads them. Stopping a search sets a flag the collector checks between listings, so the browser closes normally.

## Site adapters

An adapter is a module with `jobs(city, settings)` that builds search URLs from the user's criteria, plus either `links`/`parse` (plain pages) or `canonical`/`capture` (browser pages). Pauses, page limits, block detection and stopping live in the shared loop in `sources/collector.py`, so no adapter can bypass them.

## AI

`ai/parser.py` speaks the OpenAI-compatible Chat Completions API, and Gemini's native API (which accepts the newer `AQ.` keys). It asks for a strict JSON schema and falls back to JSON mode. Free tiers have small per-model daily quotas; a `PerDay` 429 marks the model as exhausted until Google's `retryDelay` and the next model in `GEMINI_MODELS` is tried. When all are exhausted the queue stops and says so instead of spending requests.

The model only categorises amounts. `ai.parser.apply` computes the totals, keeps the advertised rent, and records a note when the model's own total or rent disagrees.

## Security

- The server binds to `127.0.0.1` and rejects requests whose `Host` or `Origin` is not this program (DNS rebinding and cross-site requests).
- The AI key is written to `.env` in the data folder with owner-only permissions and never returned by the API; the interface sees only its last four characters.
- Only listing URLs of the configured hosts are followed.

## Testing

`tests/` runs without network or browser: sites are replaced by fixed HTML, the AI by a local fake server or a stub, and every test gets its own empty data folder. A guard makes any test that tries to start a real search fail.
