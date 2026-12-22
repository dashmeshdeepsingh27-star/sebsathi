# SebSathi

Decision helper for Kashmir apple growers: from past Agmarknet mandi prices, the grower's costs and their risk limit, it advises **SELL / HOLD / STORE / SPLIT** with a bad / typical / good ₹ range. Live at https://sebsathi.vercel.app. See README.md for the full product description.

## Stack

- Python 3.12, FastAPI, pandas and numpy. The backend is in `sebsathi/` and `app.py` re-exports `app` for Vercel.
- The frontend is plain HTML, CSS and JS in `public/` with no build step. `public/i18n.js` holds the English, Hindi and Urdu strings (Urdu is right to left).
- Deployed on Vercel (`vercel.json`). Tests, scripts and the synthetic CSV are excluded from the function bundle.

## Commands

```bash
pip install -r requirements-dev.txt
uvicorn app:app --reload          # http://localhost:8000, API docs at /docs
python -m pytest                  # full suite, about 2s
python scripts/backtest_report.py # regenerates public/track_record.json
```

## Layout

- `sebsathi/model.py`: `Costs`, `Option`, the seasonal percentile forecast (`past_ratios`, `options_for`), `net_value`, `breakeven_price` and the base `backtest`.
- `sebsathi/decision.py`: `decide()` (the verdict flow), `split_share`, grade factors (`GRADE_FACTOR`), `allow()` for storage constraints and `compare_backtest`.
- `sebsathi/data.py`: CSV loading and validation (`date,market,variety,price_per_kg`) and `make_sample()`, the synthetic data used in tests.
- `sebsathi/api.py`: `GET /api/health`, `POST /api/meta`, `/api/advise` and `/api/prices`.
- `public/app.js`: all UI logic, plus the placeholder cost constants (`STORES`, `HOME`, `TRANSPORT_PER_BOX`, loan rates). `api()` keeps the last 40 server answers in localStorage for offline use (never for an uploaded CSV). Read aloud uses the browser's `speechSynthesis`: `render()` builds `state.spoken`, and `sayable()` turns `₹1,23,968` into words the voice reads well.
- `public/sw.js`: service worker. Network first with a 4 s fallback to the saved copy, so updates show without bumping `CACHE`; bump it only when the `SHELL` file list changes. `/api/*` and the CSV are not cached here.
- `public/voice-test.html`: standalone page (not linked from the app, English only) for testing phone speech recognition per language before building voice answers.
- `public/manifest.json` and the PNG icons make the app installable; regenerate the PNGs from `icon.svg` if the logo changes.
- `scripts/`: fetch from data.gov.in (needs `DATA_GOV_IN_KEY`), clean raw Agmarknet data, `check_refresh.py` (refuses a refresh that loses data), and the backtest report.
- `.github/workflows/refresh-prices.yml`: weekly automatic price refresh. It commits the two CSVs and `public/track_record.json`.

## Conventions and gotchas

- Prices are **₹ per kg** internally. Agmarknet quotes ₹ per quintal, so divide by 100 when cleaning.
- `data/apple_prices_agmarknet.csv` and `public/apple_prices_agmarknet.csv` are identical copies. Update both together.
- Agmarknet renames mandis (e.g. Azadpur is now "Azadpur APMC" / "APMC Azadpur"); new names go in `MARKETS` in `scripts/clean_agmarknet.py`. Since about 10 November 2025 Kashmir and Delhi use Grade A/B labels; `clean_agmarknet.py` continues a switched series with Grade A (`SWITCH`), and `series_labels` in `sebsathi/api.py` tells the app where.
- Keep the forecast simple and checkable by hand (percentiles of past same-window moves). Don't swap in an opaque model without being asked.
- Cost numbers are labelled placeholders, not quotes. Keep that framing in UI text and docs.
- Any change to user-facing text needs all three languages in `public/i18n.js`.
- If the decision logic or the data changes, rerun `scripts/backtest_report.py` and update the backtest table in README.md.
- Accessibility: keep tap targets at least 44 px, give new charts a spoken description (`drawChart` builds one), and announce changes through `#announce`, not by making large areas `aria-live`. Size media queries in `em` so they follow the phone's font-size setting.
- Run `python -m pytest` before committing.
