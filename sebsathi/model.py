"""Seasonal forecast, sell/hold/store decision and backtest.

Method: for each earlier year, measure how much the price changed over the same
calendar window (e.g. 15 Oct -> 90 days later). The spread of those changes,
applied to today's price, gives a low / typical / high forecast. Simple on
purpose: a grower can check it by hand.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

WINDOW_DAYS = 10   # how far from the exact date a price may be
MIN_YEARS = 3      # fewer past seasons than this -> no forecast


@dataclass
class Costs:
    """Per-kg costs. Defaults are PLACEHOLDERS: replace with local quotes."""
    hold_loss_per_month: float = 0.05    # weight/quality lost at home
    hold_cost_per_month: float = 0.3     # Rs/kg
    store_loss_per_month: float = 0.01   # controlled-atmosphere (CA) store
    store_rent_per_month: float = 1.5    # Rs/kg
    store_handling: float = 2.0          # Rs/kg once: transport, grading, in/out
    interest_per_month: float = 0.01     # cost of money tied up
    max_hold_days: int = 90
    commission: float = 0.0              # share of the sale price kept by the commission agent
    transport_per_kg: float = 0.0        # Rs/kg to get the fruit to the mandi (paid whenever you sell)


@dataclass
class Option:
    action: str        # "SELL", "HOLD" or "STORE"
    days: int
    low: float         # net Rs/kg, in today's money terms
    typical: float
    high: float


def _price_near(series: pd.Series, when: pd.Timestamp):
    """Median price within WINDOW_DAYS of `when` (inclusive), or None. Series index must be sorted."""
    idx = series.index.values
    span = np.timedelta64(WINDOW_DAYS, "D")
    at = np.datetime64(when)
    # compare in the index's own unit so numpy does not convert the whole array on each call
    lo = idx.searchsorted((at - span).astype(idx.dtype), "left")
    hi = idx.searchsorted((at + span).astype(idx.dtype), "right")
    return None if lo >= hi else float(np.median(series.values[lo:hi]))


def past_ratios(series: pd.Series, today: pd.Timestamp, days: int) -> list:
    """price(t + days) / price(t) for the same calendar date in earlier years only."""
    ratios = []
    for back in range(1, today.year - series.index.min().year + 1):
        start = today - pd.DateOffset(years=back)
        end = start + pd.Timedelta(days=days)
        if end + pd.Timedelta(days=WINDOW_DAYS) > today:
            continue  # would peek into the future
        a, b = _price_near(series, start), _price_near(series, end)
        if a and b:
            ratios.append(b / a)
    return ratios


def net_value(price: float, action: str, days: int, costs: Costs) -> float:
    """What one kg held today is worth after waiting `days` and selling at `price`.

    Commission and transport are paid on every sale, now or later.
    """
    months = days / 30
    keep = 1 - costs.commission
    if action == "SELL":
        return price * keep - costs.transport_per_kg
    if action == "HOLD":
        value = (price * keep * (1 - costs.hold_loss_per_month) ** months
                 - costs.hold_cost_per_month * months - costs.transport_per_kg)
    else:
        value = (price * keep * (1 - costs.store_loss_per_month) ** months
                 - costs.store_rent_per_month * months - costs.store_handling - costs.transport_per_kg)
    return value / (1 + costs.interest_per_month) ** months


def options_for(series: pd.Series, today: pd.Timestamp, costs: Costs,
                horizons=(30, 60, 90, 120, 150, 180)) -> list:
    history = series[:today]
    if history.empty or (today - history.index[-1]).days > 21:
        raise ValueError("No price in the last 3 weeks before the chosen date.")
    now = float(history.iloc[-1])
    sell = net_value(now, "SELL", 0, costs)
    options = [Option("SELL", 0, sell, sell, sell)]
    for days in horizons:
        ratios = past_ratios(history, today, days)
        if len(ratios) < MIN_YEARS:
            continue
        low, mid, high = np.quantile(ratios, [0.2, 0.5, 0.8]) * now
        for action in ("HOLD", "STORE"):
            if action == "HOLD" and days > costs.max_hold_days:
                continue
            options.append(Option(action, days, *(net_value(p, action, days, costs) for p in (low, mid, high))))
    return options


def recommend(options: list, max_downside: float = 0.10, min_gain: float = 0.05) -> Option:
    """Wait only if the typical gain is worth it AND a bad year costs no more than max_downside."""
    sell = options[0]
    safe = [o for o in options[1:]
            if o.typical >= sell.typical * (1 + min_gain) and o.low >= sell.typical * (1 - max_downside)]
    return max(safe, key=lambda o: o.typical) if safe else sell


def breakeven_price(now: float, action: str, days: int, costs: Costs) -> float:
    """Market price needed after `days` to do as well as selling today."""
    zero = net_value(0, action, days, costs)
    slope = net_value(1, action, days, costs) - zero
    return (now - zero) / slope


def backtest(series: pd.Series, costs: Costs, max_downside: float = 0.10,
             decision_md=(10, 15)) -> pd.DataFrame:
    """Replay the advice on each past harvest using only data known at the time."""
    rows = []
    for year in range(series.index.min().year, series.index.max().year + 1):
        today = pd.Timestamp(year, *decision_md)
        try:
            options = options_for(series, today, costs)
        except ValueError:
            continue
        if len(options) == 1:
            continue  # not enough history to have given advice
        pick = recommend(options, max_downside)
        sell_now = options[0].typical
        if pick.action == "SELL":
            actual = sell_now
        else:
            later = _price_near(series, today + pd.Timedelta(days=pick.days))
            if later is None or today + pd.Timedelta(days=pick.days) > series.index.max():
                continue  # outcome not known yet
            actual = net_value(later, pick.action, pick.days, costs)
        rows.append({"season": year, "advice": pick.action, "days": pick.days,
                     "sell_at_harvest": round(sell_now, 1), "followed_advice": round(actual, 1),
                     "gain_per_kg": round(actual - sell_now, 1)})
    return pd.DataFrame(rows)
