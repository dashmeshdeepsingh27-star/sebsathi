# SebSathi 🍎

**Sell, hold, store or split?** A decision companion for Kashmir's apple growers.

Price apps tell a grower what apples sold for. SebSathi answers the question they actually face at harvest: *what should I do with my crop?* It turns past mandi prices, the grower's own storage costs and their appetite for risk into one verdict, with the rupee range behind it.

Built for the **Adaptics Open Innovation Hackathon 2026** (agricultural supply chain / rural development).

## What it does

| Feature | What the grower sees |
| --- | --- |
| **Verdict** | SELL, HOLD at home, STORE in a CA store, or **SPLIT** (sell part now, store the rest) |
| **Rupee range** | Bad / typical / good year value for the whole lot and per box, against selling today |
| **Break-even price** | "Waiting only pays if the price is above ₹X/kg after N days" |
| **Plain questions, not numbers** | "Where can you keep your apples?", "Which cold store?", "How long does fruit stay good at home?", "Loan from a bank or a commission agent?", "How much loss can you take?" Each answer fills in the costs behind the scenes |
| **Advanced panel** | For FPO staff and helpers: every cost number, box weight, decision date and CSV upload |
| **Grade** | A, B or C (B and C estimated from A prices) |
| **Shock switch** | Highway (NH-44) closed or a mandi glut: if fruit can wait, hold two weeks and re-check |
| **Three languages** | English, Hindi, Urdu (right to left). Link straight to one with `?lang=hi` or `?lang=ur` |
| **Honest backtest** | Replays the advice on 15 October of each past season, using only data known then, against "always sell" and "always store" |
| **Bring your own data** | Upload a CSV of real mandi prices; nothing is stored on the server |
| **Phone first** | Works in any phone browser and can be added to the home screen |

## How it decides

1. **Forecast.** For each earlier season, measure how the price moved over the same calendar window (for example 15 Oct → 150 days later). Apply the 20th, 50th and 80th percentile of those moves to today's price: a bad, typical and good year. Simple on purpose, so a grower or extension worker can check it by hand.
2. **Net value.** Subtract shrinkage, storage rent, one-time CA handling and interest for each option (hold 30–90 days, store 30–180 days).
3. **Verdict** (the decision flow from our Round 1 deck):
   - Temporary shock and fruit can wait two weeks → **HOLD** and re-check.
   - Typical gain from waiting under 5% → **SELL**.
   - Typical gain ≥ 5% and even a bad year stays within the grower's loss limit → **STORE** or **HOLD** the whole lot.
   - Typical gain ≥ 5% but a bad year is too risky → **SPLIT**: store the largest share that keeps a bad year within the limit (if that share is under 20%, just sell).
4. **Backtest.** The same rule replayed on past harvests without seeing the future.

## Data

The app runs on **real mandi prices**: Agmarknet modal prices (Directorate of Marketing and Inspection, Ministry of Agriculture and Farmers Welfare), downloaded from [data.gov.in](https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity) ("Variety-wise Daily Market Prices Data of Commodity"). The bundled file `data/apple_prices_agmarknet.csv` covers 18 market and variety series from 2003 to 2026:

- Kashmir: Sopore (Nowpora), Shopian, Parimpora (Srinagar)
- Outside the valley: Jammu (Narwal), Delhi (Azadpur)
- Varieties: Delicious, Royal Delicious, American, Maharaji, Golden

Agmarknet quotes ₹ per quintal; SebSathi uses ₹ per kg (divided by 100). Agmarknet lists size (Large, Medium), not quality grade, so each series keeps one size to avoid mixing them. To refresh the data:

```bash
DATA_GOV_IN_KEY=<your free key> python scripts/fetch_agmarknet.py /tmp/apple_raw.csv
python scripts/clean_agmarknet.py /tmp/apple_raw.csv data/apple_prices_agmarknet.csv
```

### What the backtest shows on real prices

`python scripts/backtest_report.py` replays the advice on 15 October of every past season where the outcome is known, with the app's default answers. Average net ₹/kg:

| Market, variety | Seasons | Always sell at harvest | Always store 5 months | Follow SebSathi |
| --- | ---: | ---: | ---: | ---: |
| Jammu (Narwal), Delicious | 11 | 40.9 | 57.8 | 57.3 |
| Delhi (Azadpur), Delicious | 8 | 45.4 | 35.7 | 45.4 |
| Delhi (Azadpur), Royal Delicious | 7 | 62.2 | 53.5 | 55.8 |
| Parimpora (Srinagar), Delicious | 4 | 43.7 | 29.1 | 43.7 |
| Jammu (Narwal), American | 2 | 12.5 | 17.2 | 12.5 |
| Jammu (Narwal), Maharaji | 2 | 14.2 | 18.3 | 14.2 |
| Delhi (Azadpur), Golden | 1 | 35.9 | 26.0 | 35.9 |
| **All 35 market-seasons** | **35** | **43.2** | **43.1** | **47.1** |

Over all 35 cases SebSathi averaged **₹47.1/kg against ₹43.2 for always selling and ₹43.1 for always storing**, about 9% more than either simple rule. It advised SELL 26 times, STORE 7 and SPLIT 2. Read this with care: most of the gain comes from Jammu Delicious, where storing paid well, and SebSathi did worse than always selling for Delhi Royal Delicious after one losing store call. 35 cases is a small sample.

Kashmir mandis (Sopore, Shopian, Parimpora) record almost no prices in the months after harvest, so their storage outcomes cannot be checked; the app says so and points to Jammu or Delhi.

A **synthetic demo set** is still generated by `sebsathi/data.py` for tests (`"source": "demo"` in the API). You can also upload your own CSV with `date,market,variety,price_per_kg` (dates as `YYYY-MM-DD`, at least 4 seasons) in the Advanced panel; nothing is stored on the server.

### Placeholders

Every number behind the plain-language answers is an **example, not a quote**, and lives in `public/app.js` (`STORES`, `HOME`, `LOAN`):

| Answer | Fills in |
| --- | --- |
| Cold store: Lassipora, Sopore/Baramulla, Shopian, Srinagar/Budgam, Other | CA rent ₹1.4–1.6/kg/month, handling ₹2–2.5/kg |
| Fruit keeps at home ~2 months / ~1 month / ~2 weeks | longest hold 60 / 30 / 14 days, loss 4% / 6% / 10% a month |
| No loan / Bank or KCC / Commission agent | interest 0.5% / 0.75% / 1.5% a month |
| Loss you can take: very little / some / a lot | 5% / 10% / 25% of today's value |

Grade B and C prices are estimated at 80% and 60% of grade A (`GRADE_FACTOR` in `sebsathi/decision.py`).

Cost defaults (CA rent ₹1.5/kg/month, 1% CA loss/month, 5% home loss/month, 1% interest/month) are placeholders informed by reported 2024 CA rates of ₹1–2/kg/month; growers should enter local quotes.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app:app --reload        # open http://localhost:8000
python -m pytest                # 24 tests
```

## Deploy

On **Vercel**: import the repository at [vercel.com/new](https://vercel.com/new) and select Deploy. Vercel finds the FastAPI `app` in `app.py` and serves `public/` from its CDN. No settings or environment variables are needed. Or, with the Vercel CLI: `vercel deploy --prod`.

## Project layout

```
app.py                 entry point (FastAPI app)
sebsathi/model.py      seasonal forecast, net value, break-even, base backtest
sebsathi/decision.py   verdict: grade, split selling, shock hold, backtest vs simple rules
sebsathi/data.py       CSV loading and validation, synthetic data generator
sebsathi/api.py        HTTP API: POST /api/meta, POST /api/advise
public/                web app (plain HTML, CSS and JS, no build step)
tests/                 pytest suite
```

API docs are served at `/docs` when running.

## Roadmap

- **Voice and WhatsApp.** The grower answers 3 or 4 questions by voice in Kashmiri, Urdu or Hindi and gets a one-line verdict back. This suits growers who don't read or type comfortably.
- **Middleman mode.** An FPO or village agent enters local rates and prices once for many growers; growers just receive their verdict by SMS or WhatsApp.
- **Real cold store rates.** Replace the example store list with quotes collected from CA operators, updated each season.
- **Crowdsourced defaults.** Growers tap "my cost is higher / lower" and the regional defaults improve over time.

## Limits and next steps

- Agmarknet data for most series ends in November 2025; next is a scheduled refresh from data.gov.in, plus arrival volumes as a glut signal.
- The shock switch is set by the grower; next is reading NH-44 traffic advisories and mandi arrival volumes automatically.
- A few seasons is a small sample. With more data, a quantile model (for example LightGBM) can replace the seasonal baseline.
- Hindi and Urdu text should be reviewed by native speakers. Voice input and WhatsApp alerts are planned.
- Advice only: the grower decides.

## Author

Dashmesh Deep Singh, NIT Srinagar.
