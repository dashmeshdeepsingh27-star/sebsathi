"""Grower-level verdict on top of the seasonal model: grade, split selling and shocks.

The forecast and cost maths live in model.py. This module turns them into one
of four verdicts from the Round 1 decision flow:

    SELL   waiting does not pay enough
    HOLD   short wait at home (a temporary shock, or home storage is best)
    STORE  put the lot in a CA store
    SPLIT  likely gain from waiting, but a bad year would hurt too much,
           so sell part now and store the rest
"""
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .model import Costs, Option, _price_near, breakeven_price, net_value, options_for

# Price data is assumed to be for grade A. Lower grades are estimated from it.
# PLACEHOLDERS: replace with local grade spreads.
GRADE_FACTOR = {"A": 1.0, "B": 0.8, "C": 0.6}

SHOCK_HOLD_DAYS = 14   # "can the fruit safely wait 1-2 weeks?"
MIN_GAIN = 0.05        # waiting must beat selling by at least 5% in a typical year
MIN_SPLIT = 0.2        # storing less than this share is not worth the trip


@dataclass
class Verdict:
    action: str                 # SELL, HOLD, STORE or SPLIT
    days: int = 0               # how long to wait (0 for SELL)
    store_share: float = 0.0    # share of the lot to keep (1.0 for full HOLD/STORE)
    wait_action: str = ""       # HOLD or STORE: how the kept share is kept
    low: float = 0.0            # net Rs/kg for the whole lot, blended for SPLIT
    typical: float = 0.0
    high: float = 0.0
    breakeven: float | None = None   # market price needed later to match selling now
    breakeven_days: int = 0          # ...after this many days
    reason: str = ""                 # machine-readable reason code for the UI to translate
    notes: list = field(default_factory=list)

    def as_dict(self):
        return asdict(self)


def graded(series: pd.Series, grade: str) -> pd.Series:
    if grade not in GRADE_FACTOR:
        raise ValueError(f"Unknown grade {grade!r}. Use one of {', '.join(GRADE_FACTOR)}.")
    return series * GRADE_FACTOR[grade]


def split_share(sell: float, wait: Option, max_downside: float) -> float:
    """Largest share to store so that a bad year costs at most max_downside of the lot's value today."""
    loss_per_kg = sell - wait.low          # Rs/kg lost on each stored kg in a bad year
    if loss_per_kg <= 0:
        return 1.0
    share = max_downside * sell / loss_per_kg
    return float(np.clip(np.floor(share * 20) / 20, 0.0, 1.0))   # round down to 5%


def decide(options: list, costs: Costs, max_downside: float = 0.10,
           shock: bool = False, shock_drop: float = 0.0, price: float | None = None,
           max_wait_days: int | None = None) -> Verdict:
    """Apply the Round 1 decision flow to the model's options.

    `price` is today's market price (before commission and transport); `max_wait_days` caps how
    long the grower can wait, e.g. because they need cash by a date.
    """
    sell = options[0]
    now = sell.typical                      # net value of selling today
    market = price if price is not None else now
    if max_wait_days is not None:
        options = [sell] + [o for o in options[1:] if o.days <= max_wait_days]
    can_wait_shock = costs.max_hold_days >= SHOCK_HOLD_DAYS and (max_wait_days is None
                                                                  or max_wait_days >= SHOCK_HOLD_DAYS)

    # 1. Temporary shock (road shut, mandi glut) and the fruit can wait two weeks: hold and re-check.
    if shock and can_wait_shock and 0 < shock_drop < 1:
        recovered = market / (1 - shock_drop)
        value = net_value(recovered, "HOLD", SHOCK_HOLD_DAYS, costs)
        need = breakeven_price(now, "HOLD", SHOCK_HOLD_DAYS, costs)
        if value > now:
            half = net_value((market + recovered) / 2, "HOLD", SHOCK_HOLD_DAYS, costs)
            return Verdict("HOLD", SHOCK_HOLD_DAYS, 1.0, "HOLD",
                           low=net_value(market, "HOLD", SHOCK_HOLD_DAYS, costs), typical=half, high=value,
                           breakeven=need, breakeven_days=SHOCK_HOLD_DAYS, reason="shock_hold")
        # shock too small to be worth waiting out: fall through to the normal flow
    waits = options[1:]
    if not waits:
        return Verdict("SELL", low=now, typical=now, high=now, reason="no_history")

    # 2. Is the likely net from waiting clearly higher than selling today?
    worth = [o for o in waits if o.typical >= now * (1 + MIN_GAIN)]
    if not worth:
        best = max(waits, key=lambda o: o.typical)
        return Verdict("SELL", low=now, typical=now, high=now, reason="wait_not_worth",
                       breakeven=breakeven_price(now, best.action, best.days, costs), breakeven_days=best.days)

    # 3. Is even a bad year acceptable? Then wait with the whole lot.
    safe = [o for o in worth if o.low >= now * (1 - max_downside)]
    if safe:
        best = max(safe, key=lambda o: o.typical)
        return Verdict(best.action, best.days, 1.0, best.action, best.low, best.typical, best.high,
                       breakeven_price(now, best.action, best.days, costs), best.days, reason="safe_wait")

    # 4. Likely gain but too much risk: split. Pick the wait with the best typical gain on the kept share.
    def blended(o):
        s = split_share(now, o, max_downside)
        return s, s * o.typical + (1 - s) * now

    best = max(worth, key=lambda o: blended(o)[1])
    share, _ = blended(best)
    if share < MIN_SPLIT:
        return Verdict("SELL", low=now, typical=now, high=now, reason="too_risky",
                       breakeven=breakeven_price(now, best.action, best.days, costs), breakeven_days=best.days)
    mix = lambda v: share * v + (1 - share) * now  # noqa: E731
    return Verdict("SPLIT", best.days, share, best.action, mix(best.low), mix(best.typical), mix(best.high),
                   breakeven_price(now, best.action, best.days, costs), best.days, reason="split")


def realised(series: pd.Series, today: pd.Timestamp, verdict: Verdict, costs: Costs):
    """What following a verdict actually earned per kg, or None if the outcome is not known yet."""
    now = net_value(float(series[:today].iloc[-1]), "SELL", 0, costs)
    if verdict.action == "SELL":
        return now
    end = today + pd.Timedelta(days=verdict.days)
    later = _price_near(series, end)
    if later is None or end > series.index.max():
        return None
    kept = net_value(later, verdict.wait_action, verdict.days, costs)
    return verdict.store_share * kept + (1 - verdict.store_share) * now


def allow(options: list, keep: str = "either") -> list:
    """Drop the waiting options a grower cannot use: keep is 'home', 'store' or 'either'."""
    banned = {"home": "STORE", "store": "HOLD"}.get(keep)
    return [o for o in options if o.action != banned]


def compare_backtest(series: pd.Series, costs: Costs, max_downside: float = 0.10,
                     store_days: int = 150, decision_md=(10, 15), keep: str = "either",
                     max_wait_days: int | None = None) -> pd.DataFrame:
    """Each past harvest: SebSathi's advice vs always selling and always storing, using only past data."""
    rows = []
    for year in range(series.index.min().year, series.index.max().year + 1):
        today = pd.Timestamp(year, *decision_md)
        try:
            options = options_for(series, today, costs)
        except ValueError:
            continue
        if len(options) == 1:
            continue
        verdict = decide(allow(options, keep), costs, max_downside, max_wait_days=max_wait_days)
        ours = realised(series, today, verdict, costs)
        later = _price_near(series, today + pd.Timedelta(days=store_days))
        if ours is None or later is None or today + pd.Timedelta(days=store_days) > series.index.max():
            continue
        sell_now = options[0].typical
        rows.append({
            "season": year,
            "advice": verdict.action,
            "days": verdict.days,
            "store_share": verdict.store_share,
            "always_sell": round(sell_now, 2),
            "always_store": round(net_value(later, "STORE", store_days, costs), 2),
            "sebsathi": round(ours, 2),
        })
    return pd.DataFrame(rows)
