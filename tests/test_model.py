import io

import pandas as pd
import pytest

from sebsathi.data import load_prices, make_sample, series_for
from sebsathi.model import (Costs, Option, backtest, breakeven_price, net_value,
                            options_for, past_ratios, recommend)


@pytest.fixture(scope="module")
def series():
    df = make_sample()
    df["date"] = pd.to_datetime(df["date"])
    return series_for(df, "Sopore", "Delicious")


def test_missing_column_rejected():
    with pytest.raises(ValueError, match="missing"):
        load_prices(io.StringIO("date,market\n2025-01-01,Sopore\n"))


def test_bad_rows_dropped():
    csv = "date,market,variety,price_per_kg\n2025-01-01,S,D,50\nbad,S,D,50\n2025-01-08,S,D,-1\n"
    assert len(load_prices(io.StringIO(csv))) == 1


def test_no_future_leak(series):
    today = pd.Timestamp("2023-10-15")
    changed = series.copy()
    changed[changed.index > today] *= 10
    assert past_ratios(series, today, 90) == past_ratios(changed, today, 90)
    assert options_for(series, today, Costs()) == options_for(changed, today, Costs())


def test_breakeven_matches_selling_now():
    for action in ("HOLD", "STORE"):
        price = breakeven_price(50, action, 90, Costs())
        assert net_value(price, action, 90, Costs()) == pytest.approx(50)


def test_risky_wait_becomes_sell():
    sell = Option("SELL", 0, 50, 50, 50)
    risky = Option("STORE", 90, 30, 70, 90)
    assert recommend([sell, risky], max_downside=0.1) is sell
    assert recommend([sell, risky], max_downside=0.5) is risky


def test_short_history_gives_only_sell(series):
    assert len(options_for(series["2025-01-01":], pd.Timestamp("2026-10-15"), Costs())) == 1


def test_stale_data_rejected(series):
    with pytest.raises(ValueError):
        options_for(series, pd.Timestamp("2027-06-01"), Costs())


def test_backtest_runs(series):
    out = backtest(series, Costs())
    assert not out.empty and out["season"].min() >= 2021
