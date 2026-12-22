# SebSathi 🍎

**Sell, hold, store or split?** A decision companion for Kashmir's apple growers.

**Live app: [sebsathi.vercel.app](https://sebsathi.vercel.app)** (try `?lang=hi` or `?lang=ur`)

Price apps tell a grower what apples sold for. SebSathi answers the question they actually face at harvest: *what should I do with my crop?* It turns past mandi prices, the grower's own storage costs and their appetite for risk into one verdict, with the rupee range behind it.

Built for the **Adaptics Open Innovation Hackathon 2026** (agricultural supply chain / rural development).

## What it does

Four pages, with a bottom tab bar on phones and a top menu on desktop, in English, Hindi and Urdu (right to left). It **installs like an app** (Chrome's "Install app" button on the dashboard, or Share → Add to Home Screen on iPhone) and **works with no signal**: it opens offline and shows the last advice and prices it fetched, with a note saying when they were saved. A **🔊 Listen** button reads the advice aloud in English, Hindi or Urdu with the phone's own voices, offline too; if the phone has no voice for that language, it says how to add one. Buttons and choices are at least 44 px for easy tapping, the layout holds at double text size, and screen readers hear each new verdict and a description of every chart.

1. **Dashboard**: the verdict for your crop at a glance, the rupee result, the break-even price and a 3-year price trend. Your answers are remembered on the phone.
2. **Get advice**: a few taps, then **Sell, Hold, Store or Split** with a bad / typical / good ₹ range for the whole lot and per box, the break-even price and every option compared.
3. **Market prices**: real Agmarknet history for each market and variety, and harvest vs spring prices season by season.
4. **How it works**: the track record on real prices, this crop's backtest, how the decision is made, what is assumed and what's next.

| Question the grower answers | Options | What it changes |
| --- | --- | --- |
| Market, variety, grade, boxes | lists and taps | price series and lot size |
| Where can you keep your apples? | home / cold store / either | which options are allowed |
| Which cold store? | Lassipora, Sopore/Baramulla, Shopian, Srinagar/Budgam, other | CA rent and handling |
| How long does fruit keep at home? | ~2 months / ~1 month / ~2 weeks | home shrinkage and longest hold |
| Loan for this crop? | none / bank or KCC / commission agent | interest |
| Bank or KCC rate | 7% a year / 4% if repaid on time / **enter my own** | interest |
| Agent charges interest? | no / yes (**enter rate**) / not sure (18% a year) | interest |
| Must you sell through this agent? | yes / no | warns before advising a CA store |
| How much is still unpaid? (optional) | ₹ | interest only on that share of the crop's value |
| Agent's commission on sale | 6% / 8% / not sure (7%) / **enter my own** | net sale value |
| Transport to the mandi per box | usual for that market / **enter my own** | net sale value |
| Need the money by a date? | no / yes (**date**) | caps how long it may advise waiting |
| How much loss can you take? | very little / some / a lot | loss limit 5% / 10% / 25% |
| Highway closed or mandi glut? | switch + how far prices fell | two-week hold if the fruit can wait |

An **Advanced** panel (for FPO staff and helpers) shows every number behind the answers, box weight, decision date and a CSV upload. A live demo of each verdict is one tap away under "Real past cases".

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

Agmarknet quotes ₹ per quintal; SebSathi uses ₹ per kg (divided by 100). Until about 10 November 2025 Agmarknet listed size (Large, Medium), not quality grade, so each series keeps one size to avoid mixing them. Since then Kashmir and Delhi mandis list quality (Grade A, Grade B); a series that switched continues with its Grade A prices, which SebSathi's grade A already uses as the listed price. Jammu still lists size and keeps it. The forecast compares price moves within each season, so only the 2025-26 season mixes the two labels, and the app shows where the switch happens.

**Automatic refresh.** A GitHub workflow (`.github/workflows/refresh-prices.yml`) downloads the prices every Monday, cleans them, reruns the backtest and tests, and commits only if something changed; Vercel then redeploys. It needs a free data.gov.in API key saved as the repository secret `DATA_GOV_IN_KEY`. `scripts/check_refresh.py` refuses any refresh that would lose a series, shorten one, or drop rows, so an outage at data.gov.in leaves the app on the last good data. Each run's summary lists new rows and any mandi names or grade labels the cleaning step did not use. You can also start it from the Actions tab with "Run workflow".

To refresh by hand:

```bash
DATA_GOV_IN_KEY=<your free key> python scripts/fetch_agmarknet.py /tmp/apple_raw.csv
python scripts/clean_agmarknet.py /tmp/apple_raw.csv data/apple_prices_agmarknet.csv
```

### What the backtest shows on real prices

`python scripts/backtest_report.py` replays the advice on 15 October of every past season where the outcome is known, with the app's default answers (including 7% commission, the market's usual transport and a 7% bank loan), and writes `public/track_record.json` for the How it works page. Average net ₹/kg:

| Market, variety | Seasons | Always sell at harvest | Always store 5 months | Follow SebSathi |
| --- | ---: | ---: | ---: | ---: |
| Jammu (Narwal), Delicious | 11 | 33.7 | 49.3 | 48.8 |
| Delhi (Azadpur), Delicious | 8 | 34.7 | 25.5 | 34.7 |
| Delhi (Azadpur), Royal Delicious | 7 | 50.3 | 42.2 | 44.3 |
| Parimpora (Srinagar), Delicious | 4 | 39.4 | 25.4 | 39.4 |
| Jammu (Narwal), American | 2 | 7.2 | 11.2 | 7.2 |
| Jammu (Narwal), Maharaji | 2 | 8.9 | 12.3 | 8.9 |
| Delhi (Azadpur), Golden | 1 | 25.9 | 16.4 | 25.9 |
| **All 35 market-seasons** | **35** | **34.8** | **34.5** | **38.3** |

Over all 35 cases SebSathi averaged **₹38.3/kg against ₹34.8 for always selling and ₹34.5 for always storing**, about 10% more than either simple rule. It advised SELL 26 times, STORE 7 and SPLIT 2. Read this with care: most of the gain comes from Jammu Delicious, where storing paid well, and SebSathi did worse than always selling for Delhi Royal Delicious after one losing store call. 35 cases is a small sample.

Kashmir mandis (Sopore, Shopian, Parimpora) record almost no prices in the months after harvest, so their storage outcomes cannot be checked; the app says so and points to Jammu or Delhi.

A **synthetic demo set** is still generated by `sebsathi/data.py` for tests (`"source": "demo"` in the API). You can also upload your own CSV with `date,market,variety,price_per_kg` (dates as `YYYY-MM-DD`, at least 4 seasons) in the Advanced panel; nothing is stored on the server.

### Placeholders

Every number behind the plain-language answers is an **example, not a quote**, and lives in `public/app.js` (`STORES`, `HOME`, `TRANSPORT_PER_BOX` and the loan constants):

| Answer | Fills in |
| --- | --- |
| Cold store: Lassipora, Sopore/Baramulla, Shopian, Srinagar/Budgam, Other | CA rent ₹1.4–1.6/kg/month, handling ₹2–2.5/kg |
| Fruit keeps at home ~2 months / ~1 month / ~2 weeks | longest hold 60 / 30 / 14 days, loss 4% / 6% / 10% a month |
| No loan / Bank or KCC / Commission agent | 6% / 7% (or 4%, or your rate) / 18% (or your rate) a year |
| Commission | 7% unless you pick 6%, 8% or your own |
| Transport per box | ₹20 to Kashmir mandis, ₹70 to Jammu, ₹120 to Delhi, or your own |
| Loss you can take: very little / some / a lot | 5% / 10% / 25% of today's value |

Grade B and C prices are estimated at 80% and 60% of grade A (`GRADE_FACTOR` in `sebsathi/decision.py`).

Cost defaults (CA rent ₹1.5/kg/month, 1% CA loss/month, 5% home loss/month, 1% interest/month) are placeholders informed by reported 2024 CA rates of ₹1–2/kg/month; growers should enter local quotes.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app:app --reload        # open http://localhost:8000
python -m pytest                # 28 tests
```

## Deploy

On **Vercel**: import the repository at [vercel.com/new](https://vercel.com/new) and select Deploy. Vercel finds the FastAPI `app` in `app.py` and serves `public/` from its CDN. No settings or environment variables are needed. Or, with the Vercel CLI: `vercel deploy --prod`.

## Project layout

```
app.py                 entry point (FastAPI app)
sebsathi/model.py      seasonal forecast, net value, break-even, base backtest
sebsathi/decision.py   verdict: grade, split selling, shock hold, backtest vs simple rules
sebsathi/data.py       CSV loading and validation, synthetic data generator
sebsathi/api.py        HTTP API: POST /api/meta, /api/advise, /api/prices
public/                web app, 4 pages (plain HTML, CSS and JS, no build step)
public/sw.js           service worker: opens the app offline
tests/                 pytest suite
```

API docs are served at `/docs` when running.

## Roadmap

- **Voice and WhatsApp.** The advice can already be read aloud. Next, the grower answers 3 or 4 questions by voice in Kashmiri, Urdu or Hindi and gets a one-line verdict back. This suits growers who don't read or type comfortably.
- **Middleman mode.** An FPO or village agent enters local rates and prices once for many growers; growers just receive their verdict by SMS or WhatsApp.
- **Real cold store rates.** Replace the example store list with quotes collected from CA operators, updated each season.
- **Crowdsourced defaults.** Growers tap "my cost is higher / lower" and the regional defaults improve over time.

## Limits and next steps

- Grade A prices after November 2025 are joined to older size-labelled prices with no overlap to calibrate them; watch the 2025-26 season in the backtest. Next is arrival volumes as a glut signal.
- The shock switch is set by the grower; next is reading NH-44 traffic advisories and mandi arrival volumes automatically.
- A few seasons is a small sample. With more data, a quantile model (for example LightGBM) can replace the seasonal baseline.
- Hindi and Urdu text should be reviewed by native speakers. Voice input (answering by speaking) and WhatsApp alerts are planned.
- Advice only: the grower decides.

## Author

Dashmesh Deep Singh, NIT Srinagar.
