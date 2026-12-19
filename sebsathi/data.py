"""Price data: loading, validation, the real Agmarknet default set and a SYNTHETIC generator."""
from pathlib import Path

import numpy as np
import pandas as pd

AGMARKNET_CSV = Path(__file__).resolve().parent.parent / "data" / "apple_prices_agmarknet.csv"
AGMARKNET_SOURCE = ("Agmarknet modal prices (Directorate of Marketing and Inspection, Ministry of "
                    "Agriculture and Farmers Welfare) via data.gov.in")

COLUMNS = ["date", "market", "variety", "price_per_kg"]


def load_prices(source) -> pd.DataFrame:
    """Load a price CSV (path or file object) with columns: date (YYYY-MM-DD), market, variety, price_per_kg."""
    df = pd.read_csv(source)
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(missing)}")
    df = df[COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
    df["price_per_kg"] = pd.to_numeric(df["price_per_kg"], errors="coerce")
    df = df.dropna()
    df = df[df["price_per_kg"] > 0]
    if df.empty:
        raise ValueError("No valid rows found. Dates must be YYYY-MM-DD and prices positive numbers.")
    # one price per day per market/variety
    return (df.groupby(["market", "variety", "date"], as_index=False)["price_per_kg"]
              .median().sort_values("date"))


def load_agmarknet() -> pd.DataFrame:
    """The bundled real apple prices, with dates parsed."""
    df = load_prices(AGMARKNET_CSV)
    df["date"] = pd.to_datetime(df["date"])
    return df


def series_for(df: pd.DataFrame, market: str, variety: str) -> pd.Series:
    part = df[(df["market"] == market) & (df["variety"] == variety)]
    return part.set_index("date")["price_per_kg"].sort_index()


def make_sample(end: str = "2026-12-14", seed: int = 7) -> pd.DataFrame:
    """Made-up weekly prices with a harvest dip and spring rise. For demo and tests only."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2018-09-03", end, freq="W-MON")
    markets = {"Sopore": 1.00, "Shopian": 1.03, "Delhi (Azadpur)": 1.25}
    varieties = {"Delicious": 60, "American": 45, "Maharaji": 32}
    # month-wise seasonal shape: cheapest at harvest (Oct), dearest in spring
    months = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]
    shape = [1.10, 1.16, 1.22, 1.28, 1.30, 1.26, 1.18, 1.05, 0.95, 0.88, 0.93, 1.03, 1.10]
    season = np.interp(dates.month + (dates.day - 1) / 31, months, shape)
    # each crop year (Sep-Aug) is stronger or weaker, so storing sometimes loses money
    crop_year = dates.year - (dates.month < 9)
    strength = {y: rng.uniform(-0.6, 1.4) for y in sorted(set(crop_year))}
    level = np.array([1 + 0.05 * (y - 2018) for y in crop_year])
    swing = 1 + (season - 1) * np.array([strength[y] for y in crop_year])
    rows = []
    for market, m in markets.items():
        for variety, base in varieties.items():
            noise = rng.normal(1, 0.04, len(dates))
            prices = base * m * level * swing * noise
            rows += [(d.date().isoformat(), market, variety, round(p, 1)) for d, p in zip(dates, prices)]
    return pd.DataFrame(rows, columns=COLUMNS)
