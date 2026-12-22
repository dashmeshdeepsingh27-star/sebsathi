"""HTTP API for SebSathi. Stateless: an uploaded CSV travels with each request."""
import io
import os
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .data import AGMARKNET_CSV, AGMARKNET_SOURCE, load_agmarknet, load_prices, make_sample, series_for
from .decision import GRADE_FACTOR, allow, compare_backtest, decide, graded
from .model import Costs, options_for

MAX_CSV_BYTES = 3_000_000

app = FastAPI(title="SebSathi API", version="0.2.0",
              description="Sell / hold / store / split advice for Kashmir apple growers.")


@lru_cache(maxsize=1)
def _sample() -> pd.DataFrame:
    df = make_sample()
    df["date"] = pd.to_datetime(df["date"])
    return df


@lru_cache(maxsize=1)
def _agmarknet() -> pd.DataFrame:
    return load_agmarknet()


@lru_cache(maxsize=1)
def _agmarknet_grades() -> dict:
    return series_labels(pd.read_csv(AGMARKNET_CSV, usecols=["date", "market", "variety", "grade"]))


def series_labels(raw: pd.DataFrame) -> dict:
    """(market, variety) -> (size label, first Grade A date or None). Agmarknet switched from size
    (Large, Medium) to quality grade in November 2025; clean_agmarknet.py joins the two."""
    out = {}
    for (m, v), g in raw.groupby(["market", "variety"]):
        sizes = g[g["grade"] != "Grade A"]["grade"]
        grade_a = g[g["grade"] == "Grade A"]["date"]
        out[(m, v)] = (sizes.mode().iloc[0] if not sizes.empty else None,
                       grade_a.min() if not grade_a.empty else None)
    return out


Source = Literal["agmarknet", "demo"]


def _prices(csv: str | None, source: Source = "agmarknet") -> tuple[pd.DataFrame, str]:
    """Return (prices, kind) where kind is 'agmarknet', 'demo' or 'upload'."""
    if not csv:
        return (_sample(), "demo") if source == "demo" else (_agmarknet(), "agmarknet")
    if len(csv.encode()) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSV is larger than 3 MB.")
    try:
        df = load_prices(io.StringIO(csv))
    except (ValueError, pd.errors.ParserError) as e:
        raise HTTPException(422, str(e)) from e
    df["date"] = pd.to_datetime(df["date"])
    return df, "upload"


def harvest_date(series: pd.Series) -> pd.Timestamp:
    """Growers decide at harvest: the latest 15 October with a recent price, else the last price date."""
    for year in range(series.index.max().year, series.index.min().year, -1):
        day = pd.Timestamp(year, 10, 15)
        recent = series[day - pd.Timedelta(days=21): day]
        if not recent.empty:
            return day
    return series.index.max()


class CostsIn(BaseModel):
    hold_loss_per_month: float = Field(Costs.hold_loss_per_month, ge=0, le=0.5)
    hold_cost_per_month: float = Field(Costs.hold_cost_per_month, ge=0, le=50)
    store_loss_per_month: float = Field(Costs.store_loss_per_month, ge=0, le=0.5)
    store_rent_per_month: float = Field(Costs.store_rent_per_month, ge=0, le=50)
    store_handling: float = Field(Costs.store_handling, ge=0, le=100)
    interest_per_month: float = Field(Costs.interest_per_month, ge=0, le=0.2)
    max_hold_days: int = Field(Costs.max_hold_days, ge=0, le=365)
    commission: float = Field(Costs.commission, ge=0, le=0.3)
    transport_per_kg: float = Field(Costs.transport_per_kg, ge=0, le=50)


class MetaIn(BaseModel):
    csv: str | None = None
    source: Source = "agmarknet"


class AdviseIn(BaseModel):
    market: str
    variety: str
    date: str | None = None          # YYYY-MM-DD; default: latest harvest (15 Oct) with data
    grade: str = "A"
    boxes: int = Field(200, ge=1, le=1_000_000)
    box_kg: float = Field(16.0, gt=0, le=60)
    max_downside: float = Field(0.10, ge=0, le=0.6)
    shock: bool = False
    shock_drop: float = Field(0.2, ge=0, le=0.9)
    keep: Literal["home", "store", "either"] = "either"   # where the grower can keep apples
    costs: CostsIn = CostsIn()
    loan_owed: float | None = Field(None, ge=0)   # Rs still owed; interest then applies to that share only
    cash_by: str | None = None                     # YYYY-MM-DD the grower needs the money by
    csv: str | None = None
    source: Source = "agmarknet"


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/meta")
def meta(body: MetaIn):
    df, kind = _prices(body.csv, body.source)
    labels = _agmarknet_grades() if kind == "agmarknet" else {}
    markets = {}
    for (m, v), part in df.groupby(["market", "variety"]):
        series = part.set_index("date")["price_per_kg"].sort_index()
        markets.setdefault(m, {})[v] = {
            "default_date": harvest_date(series).date().isoformat(),
            "first": series.index.min().date().isoformat(),
            "last": series.index.max().date().isoformat(),
            "size": labels.get((m, v), (None, None))[0],
            "grade_a_from": labels.get((m, v), (None, None))[1],
        }
    return {
        "kind": kind,
        "synthetic": kind == "demo",
        "source": AGMARKNET_SOURCE if kind == "agmarknet" else None,
        "markets": markets,
        "first_date": df["date"].min().date().isoformat(),
        "last_date": df["date"].max().date().isoformat(),
        "grades": GRADE_FACTOR,
        "default_costs": asdict(Costs()),
    }


@app.post("/api/advise")
def advise(body: AdviseIn):
    df, kind = _prices(body.csv, body.source)
    series = series_for(df, body.market, body.variety)
    if series.empty:
        raise HTTPException(422, f"No prices for {body.variety} at {body.market}.")
    try:
        series = graded(series, body.grade)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    try:
        today = pd.Timestamp(body.date) if body.date else harvest_date(series)
    except ValueError as e:
        raise HTTPException(422, "Date must be YYYY-MM-DD.") from e
    kg = body.boxes * body.box_kg
    past = series[:today]
    if past.empty:
        raise HTTPException(422, "No price on or before the chosen date.")
    price = float(past.iloc[-1])
    costs_in = body.costs.model_dump()
    if body.loan_owed is not None:
        # interest is only paid on what is still owed, not on the whole crop's value
        costs_in["interest_per_month"] *= min(1.0, body.loan_owed / max(price * kg, 1.0))
    costs = Costs(**costs_in)
    max_wait = None
    if body.cash_by:
        try:
            max_wait = max(0, (pd.Timestamp(body.cash_by) - today).days)
        except ValueError as e:
            raise HTTPException(422, "Cash date must be YYYY-MM-DD.") from e
    try:
        options = allow(options_for(series, today, costs), body.keep)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if max_wait is not None:
        options = [options[0]] + [o for o in options[1:] if o.days <= max_wait]

    verdict = decide(options, costs, body.max_downside, body.shock, body.shock_drop,
                     price=price, max_wait_days=max_wait)
    history = past[past.index >= today - pd.DateOffset(years=3)]
    bt = compare_backtest(past, costs, body.max_downside, keep=body.keep, max_wait_days=max_wait)
    totals = None
    if not bt.empty:
        totals = {k: round(float(bt[k].mean()), 2) for k in ("always_sell", "always_store", "sebsathi")}
        totals["seasons"] = len(bt)
        totals["beats_both"] = bool(totals["sebsathi"] >= max(totals["always_sell"], totals["always_store"]))

    return {
        "kind": kind,
        "synthetic": kind == "demo",
        "date": today.date().isoformat(),
        "price_today": round(price, 2),          # market price, Rs/kg
        "sell_net": round(options[0].typical, 2),  # what selling today leaves after commission and transport
        "interest_used": round(costs.interest_per_month, 5),
        "max_wait_days": max_wait,
        "kg": kg,
        "box_kg": body.box_kg,
        "verdict": verdict.as_dict(),
        "options": [{"action": o.action, "days": o.days, "low": round(o.low, 2),
                     "typical": round(o.typical, 2), "high": round(o.high, 2)} for o in options],
        "history": [{"date": d.date().isoformat(), "price": round(float(p), 2)} for d, p in history.items()],
        "backtest": {"rows": bt.to_dict("records"), "average": totals},
    }


class PricesIn(BaseModel):
    market: str
    variety: str
    csv: str | None = None
    source: Source = "agmarknet"


@app.post("/api/prices")
def prices(body: PricesIn):
    """Full price history (weekly median) and a harvest vs spring comparison per crop year."""
    df, kind = _prices(body.csv, body.source)
    series = series_for(df, body.market, body.variety)
    if series.empty:
        raise HTTPException(422, f"No prices for {body.variety} at {body.market}.")
    weekly = series.resample("W").median().dropna()
    seasons = []
    for year in range(series.index.min().year, series.index.max().year + 1):
        harvest = series[pd.Timestamp(year, 9, 15): pd.Timestamp(year, 11, 15)]
        spring = series[pd.Timestamp(year + 1, 3, 1): pd.Timestamp(year + 1, 5, 31)]
        if harvest.empty:
            continue
        h = float(harvest.median())
        sp = float(spring.median()) if not spring.empty else None
        seasons.append({"season": year, "harvest": round(h, 2), "spring": None if sp is None else round(sp, 2),
                        "change": None if sp is None else round(sp / h - 1, 4)})
    return {
        "kind": kind,
        "first": series.index.min().date().isoformat(),
        "last": series.index.max().date().isoformat(),
        "records": int(series.size),
        "weekly": [{"date": d.date().isoformat(), "price": round(float(p), 2)} for d, p in weekly.items()],
        "seasons": seasons,
    }


_public = Path(__file__).resolve().parent.parent / "public"
if _public.is_dir() and not os.environ.get("VERCEL"):  # on Vercel the CDN serves public/
    app.mount("/", StaticFiles(directory=_public, html=True), name="web")
