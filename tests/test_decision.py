import pandas as pd
import pytest
from fastapi.testclient import TestClient

from sebsathi.api import app
from sebsathi.data import make_sample, series_for
from sebsathi.decision import allow, compare_backtest, decide, graded, split_share
from sebsathi.model import Costs, Option

SELL = Option("SELL", 0, 50, 50, 50)


def test_no_gain_means_sell():
    v = decide([SELL, Option("STORE", 90, 45, 51, 55)], Costs())
    assert v.action == "SELL" and v.reason == "wait_not_worth" and v.breakeven_days == 90


def test_safe_wait_keeps_whole_lot():
    v = decide([SELL, Option("STORE", 120, 48, 60, 70)], Costs(), max_downside=0.10)
    assert (v.action, v.days, v.store_share) == ("STORE", 120, 1.0)


def test_risky_gain_becomes_split_within_limit():
    wait = Option("STORE", 150, 30, 60, 80)
    v = decide([SELL, wait], Costs(), max_downside=0.10)
    assert v.action == "SPLIT" and 0 < v.store_share < 1
    # a bad year on the stored share costs at most 10% of the lot's value today
    assert v.low >= 50 * 0.9 - 1e-9
    assert v.low == pytest.approx(v.store_share * 30 + (1 - v.store_share) * 50)


def test_tiny_split_falls_back_to_sell():
    v = decide([SELL, Option("STORE", 150, 5, 60, 80)], Costs(), max_downside=0.05)
    assert v.action == "SELL" and v.reason == "too_risky"


def test_split_share_rounds_down():
    assert split_share(50, Option("STORE", 90, 30, 60, 80), 0.10) == 0.25
    assert split_share(50, Option("STORE", 90, 55, 60, 80), 0.10) == 1.0


def test_shock_holds_two_weeks_when_fruit_can_wait():
    v = decide([SELL], Costs(), shock=True, shock_drop=0.2)
    assert (v.action, v.days, v.reason) == ("HOLD", 14, "shock_hold")
    assert v.high > 50 > v.low


def test_shock_ignored_when_fruit_cannot_wait():
    v = decide([SELL], Costs(max_hold_days=7), shock=True, shock_drop=0.2)
    assert v.action == "SELL"


def test_grade_scales_prices():
    s = pd.Series([10.0, 20.0])
    assert list(graded(s, "B")) == [8.0, 16.0]
    with pytest.raises(ValueError):
        graded(s, "Z")


def test_compare_backtest_uses_past_only():
    df = make_sample()
    df["date"] = pd.to_datetime(df["date"])
    s = series_for(df, "Sopore", "Delicious")
    out = compare_backtest(s, Costs())
    assert not out.empty
    assert set(out.columns) >= {"always_sell", "always_store", "sebsathi"}
    assert (out.loc[out.advice == "SELL", "sebsathi"] == out.loc[out.advice == "SELL", "always_sell"]).all()


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_api_meta_defaults_to_agmarknet(client):
    m = client.post("/api/meta", json={}).json()
    assert m["kind"] == "agmarknet" and not m["synthetic"] and "Agmarknet" in m["source"]
    sopore = m["markets"]["Sopore (Nowpora)"]["Delicious"]
    assert sopore["default_date"].endswith("-10-15") and sopore["size"] in {"Large", "Medium"}


def test_api_advise_real_data(client):
    r = client.post("/api/advise", json={"market": "Jammu (Narwal)", "variety": "Delicious"})
    assert r.status_code == 200
    j = r.json()
    assert j["kind"] == "agmarknet" and j["date"].endswith("-10-15")
    assert j["backtest"]["average"]["seasons"] >= 5


def test_api_advise(client):
    r = client.post("/api/advise", json={"market": "Sopore", "variety": "Delicious", "boxes": 100,
                                         "source": "demo"})
    assert r.status_code == 200
    j = r.json()
    assert j["verdict"]["action"] in {"SELL", "HOLD", "STORE", "SPLIT"}
    assert j["kg"] == 1600 and j["history"] and j["backtest"]["average"]


def test_api_uploaded_csv(client):
    df = make_sample()
    df = df[(df.market == "Shopian") & (df.variety == "American")].assign(market="My Mandi")
    csv = df.to_csv(index=False)
    m = client.post("/api/meta", json={"csv": csv}).json()
    assert not m["synthetic"] and list(m["markets"]) == ["My Mandi"]
    r = client.post("/api/advise", json={"market": "My Mandi", "variety": "American", "csv": csv})
    assert r.status_code == 200 and r.json()["synthetic"] is False


def test_api_rejects_bad_input(client):
    assert client.post("/api/meta", json={"csv": "a,b\n1,2\n"}).status_code == 422
    assert client.post("/api/advise", json={"market": "Nowhere", "variety": "X"}).status_code == 422
    assert client.post("/api/advise", json={"market": "Sopore", "variety": "Delicious", "source": "demo",
                                            "date": "2030-01-01"}).status_code == 422


def test_allow_filters_by_where_grower_can_keep():
    opts = [SELL, Option("HOLD", 30, 1, 2, 3), Option("STORE", 90, 1, 2, 3)]
    assert [o.action for o in allow(opts, "home")] == ["SELL", "HOLD"]
    assert [o.action for o in allow(opts, "store")] == ["SELL", "STORE"]
    assert allow(opts, "either") == opts


def test_api_home_only_never_stores(client):
    r = client.post("/api/advise", json={"market": "Sopore", "variety": "Delicious", "date": "2024-10-15",
                                         "keep": "home", "max_downside": 0.4, "source": "demo"}).json()
    assert all(o["action"] != "STORE" for o in r["options"])
    assert r["verdict"]["action"] in {"SELL", "HOLD", "SPLIT"} and r["verdict"]["wait_action"] != "STORE"


def test_cash_date_caps_waiting(client):
    base = {"market": "Jammu (Narwal)", "variety": "Delicious", "date": "2025-10-15"}
    free = client.post("/api/advise", json=base).json()
    capped = client.post("/api/advise", json={**base, "cash_by": "2025-12-15"}).json()
    assert capped["max_wait_days"] == 61
    assert all(o["days"] <= 61 for o in capped["options"])
    assert capped["verdict"]["days"] <= 61 and free["max_wait_days"] is None


def test_loan_owed_scales_interest(client):
    base = {"market": "Jammu (Narwal)", "variety": "Delicious", "costs": {"interest_per_month": 0.01}}
    full = client.post("/api/advise", json=base).json()
    part = client.post("/api/advise", json={**base, "loan_owed": 10_000}).json()
    assert full["interest_used"] == pytest.approx(0.01)
    assert 0 < part["interest_used"] < 0.01


def test_commission_and_transport_lower_net_sale(client):
    base = {"market": "Sopore (Nowpora)", "variety": "Delicious"}
    plain = client.post("/api/advise", json=base).json()
    costly = client.post("/api/advise", json={**base, "costs": {"commission": 0.1, "transport_per_kg": 2}}).json()
    assert plain["price_today"] == costly["price_today"]
    assert costly["sell_net"] == pytest.approx(plain["price_today"] * 0.9 - 2, abs=0.01)


def test_prices_endpoint(client):
    r = client.post("/api/prices", json={"market": "Delhi (Azadpur)", "variety": "Royal Delicious"}).json()
    assert r["records"] > 1000 and r["weekly"]
    assert any(s["spring"] is not None for s in r["seasons"])
