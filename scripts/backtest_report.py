"""Print SebSathi's backtest on the bundled Agmarknet prices, with the app's default answers.

Usage: python scripts/backtest_report.py
Defaults match the app: Lassipora example CA rates, fruit keeps ~2 months at home, bank/KCC loan,
"some" loss tolerance (10%), apples can go either home or to a CA store.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from sebsathi.data import load_agmarknet, series_for  # noqa: E402
from sebsathi.decision import compare_backtest  # noqa: E402
from sebsathi.model import Costs  # noqa: E402

costs = Costs(hold_loss_per_month=0.04, max_hold_days=60, interest_per_month=0.0075,
              store_rent_per_month=1.5, store_handling=2.0)
df = load_agmarknet()
rows = []
for (market, variety), _ in df.groupby(["market", "variety"]):
    bt = compare_backtest(series_for(df, market, variety), costs, 0.10)
    if not bt.empty:
        rows.append(bt.assign(market=market, variety=variety))
all_ = pd.concat(rows)
cols = ["always_sell", "always_store", "sebsathi"]
table = all_.groupby(["market", "variety"])[cols].mean().round(1)
table["seasons"] = all_.groupby(["market", "variety"]).size()
print(table.to_string())
print(f"\nAll {len(all_)} market-variety-seasons, average net Rs/kg:",
      {c: round(float(all_[c].mean()), 2) for c in cols})
print("Advice given:", all_["advice"].value_counts().to_dict())
