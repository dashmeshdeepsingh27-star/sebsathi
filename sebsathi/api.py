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

from .data import load_prices, make_sample, series_for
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


def _prices(csv: str | None) -> tuple[pd.DataFrame, bool]:
    """Return (prices, is_synthetic)."""
    if not csv:
        return _sample(), True
    if len(csv.encode()) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSV is larger than 3 MB.")
    try:
        df = load_prices(io.StringIO(csv))
    except (ValueError, pd.errors.ParserError) as e:
        raise HTTPException(422, str(e)) from e
    df["date"] = pd.to_datetime(df["date"])
    return df, False


class CostsIn(BaseModel):
    hold_loss_per_month: float = Field(Costs.hold_loss_per_month, ge=0, le=0.5)
    hold_cost_per_month: float = Field(Costs.hold_cost_per_month, ge=0, le=50)
    store_loss_per_month: float = Field(Costs.store_loss_per_month, ge=0, le=0.5)
    store_rent_per_month: float = Field(Costs.store_rent_per_month, ge=0, le=50)
    store_handling: float = Field(Costs.store_handling, ge=0, le=100)
    interest_per_month: float = Field(Costs.interest_per_month, ge=0, le=0.2)
    max_hold_days: int = Field(Costs.max_hold_days, ge=0, le=365)


class MetaIn(BaseModel):
    csv: str | None = None


class AdviseIn(BaseModel):
    market: str
    variety: str
    date: str | None = None          # YYYY-MM-DD; default: latest price
    grade: str = "A"
    boxes: int = Field(200, ge=1, le=1_000_000)
    box_kg: float = Field(16.0, gt=0, le=60)
    max_downside: float = Field(0.10, ge=0, le=0.6)
    shock: bool = False
    shock_drop: float = Field(0.2, ge=0, le=0.9)
    keep: Literal["home", "store", "either"] = "either"   # where the grower can keep apples
    costs: CostsIn = CostsIn()
    csv: str | None = None


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/meta")
def meta(body: MetaIn):
    df, synthetic = _prices(body.csv)
    choices = {m: sorted(g["variety"].unique().tolist()) for m, g in df.groupby("market")}
    first, last = df["date"].min(), df["date"].max()
    harvest = pd.Timestamp(last.year if (last.month, last.day) >= (10, 15) else last.year - 1, 10, 15)
    return {
        "synthetic": synthetic,
        "markets": choices,
        "first_date": first.date().isoformat(),
        "last_date": last.date().isoformat(),
        # growers decide at harvest, so open on the latest 15 October rather than the last price
        "default_date": max(harvest, first).date().isoformat(),
        "grades": GRADE_FACTOR,
        "default_costs": asdict(Costs()),
    }


@app.post("/api/advise")
def advise(body: AdviseIn):
    df, synthetic = _prices(body.csv)
    series = series_for(df, body.market, body.variety)
    if series.empty:
        raise HTTPException(422, f"No prices for {body.variety} at {body.market}.")
    try:
        series = graded(series, body.grade)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    try:
        today = pd.Timestamp(body.date) if body.date else series.index.max()
    except ValueError as e:
        raise HTTPException(422, "Date must be YYYY-MM-DD.") from e
    costs = Costs(**body.costs.model_dump())
    try:
        options = allow(options_for(series, today, costs), body.keep)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    verdict = decide(options, costs, body.max_downside, body.shock, body.shock_drop)
    kg = body.boxes * body.box_kg
    now = options[0].typical
    history = series[:today]
    history = history[history.index >= today - pd.DateOffset(years=3)]
    bt = compare_backtest(series[:today], costs, body.max_downside, keep=body.keep)
    totals = None
    if not bt.empty:
        totals = {k: round(float(bt[k].mean()), 2) for k in ("always_sell", "always_store", "sebsathi")}
        totals["seasons"] = len(bt)
        totals["beats_both"] = bool(totals["sebsathi"] >= max(totals["always_sell"], totals["always_store"]))

    return {
        "synthetic": synthetic,
        "date": today.date().isoformat(),
        "price_today": round(now, 2),
        "kg": kg,
        "box_kg": body.box_kg,
        "verdict": verdict.as_dict(),
        "options": [{"action": o.action, "days": o.days, "low": round(o.low, 2),
                     "typical": round(o.typical, 2), "high": round(o.high, 2)} for o in options],
        "history": [{"date": d.date().isoformat(), "price": round(float(p), 2)} for d, p in history.items()],
        "backtest": {"rows": bt.to_dict("records"), "average": totals},
    }


_public = Path(__file__).resolve().parent.parent / "public"
if _public.is_dir() and not os.environ.get("VERCEL"):  # on Vercel the CDN serves public/
    app.mount("/", StaticFiles(directory=_public, html=True), name="web")
