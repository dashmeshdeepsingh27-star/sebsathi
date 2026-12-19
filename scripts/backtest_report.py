"""SebSathi's track record on the bundled Agmarknet prices, using the app's default answers.

Usage: python scripts/backtest_report.py        (prints a table and writes public/track_record.json)

Defaults match the app: Lassipora example CA rates, fruit keeps ~2 months at home, bank/KCC loan at
7% a year, commission 7%, the market's example transport cost, "some" loss tolerance (10%), and the
grower can use home or CA storage. Each past season is replayed on 15 October using only earlier prices.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from sebsathi.data import AGMARKNET_SOURCE, load_agmarknet, series_for  # noqa: E402
from sebsathi.decision import compare_backtest  # noqa: E402
from sebsathi.model import Costs  # noqa: E402

BOX_KG = 16
# PLACEHOLDER transport per box from the orchard, by market (same numbers as public/app.js)
TRANSPORT_PER_BOX = {"Delhi (Azadpur)": 120, "Jammu (Narwal)": 70}
DEFAULT_TRANSPORT = 20


def costs_for(market: str) -> Costs:
    return Costs(hold_loss_per_month=0.04, max_hold_days=60, interest_per_month=0.07 / 12,
                 store_rent_per_month=1.5, store_handling=2.0, commission=0.07,
                 transport_per_kg=TRANSPORT_PER_BOX.get(market, DEFAULT_TRANSPORT) / BOX_KG)


def main():
    df = load_agmarknet()
    rows = []
    for (market, variety), _ in df.groupby(["market", "variety"]):
        bt = compare_backtest(series_for(df, market, variety), costs_for(market), 0.10)
        if not bt.empty:
            rows.append(bt.assign(market=market, variety=variety))
    all_ = pd.concat(rows)
    cols = ["always_sell", "always_store", "sebsathi"]
    table = all_.groupby(["market", "variety"])[cols].mean().round(1)
    table["seasons"] = all_.groupby(["market", "variety"]).size()
    table = table.sort_values("seasons", ascending=False)
    print(table.to_string())
    overall = {c: round(float(all_[c].mean()), 2) for c in cols}
    print(f"\nAll {len(all_)} market-seasons, average net Rs/kg:", overall)
    print("Advice given:", all_["advice"].value_counts().to_dict())
    out = {
        "source": AGMARKNET_SOURCE,
        "cases": len(all_),
        "overall": overall,
        "advice": {k: int(v) for k, v in all_["advice"].value_counts().items()},
        "series": [{"market": m, "variety": v, "seasons": int(r.seasons),
                    **{c: float(r[c]) for c in cols}} for (m, v), r in table.iterrows()],
    }
    (ROOT / "public" / "track_record.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
