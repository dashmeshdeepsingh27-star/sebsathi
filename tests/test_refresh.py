"""The price refresh scripts: joining size labels to Grade A, and refusing refreshes that lose data."""
import subprocess
import sys
from pathlib import Path

import pandas as pd

from sebsathi.api import series_labels

ROOT = Path(__file__).resolve().parent.parent


def run(script, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
                          capture_output=True, text=True)


def season_rows(market, variety, grade, start, end, price=50.0):
    dates = pd.date_range(start, end, freq="7D")
    return pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "market": market, "variety": variety,
                         "grade": grade, "price_per_kg": price})


def raw_prices():
    """Delhi switches from Large to Grade A in Nov 2025; Jammu keeps reporting Medium."""
    return pd.concat([
        season_rows("Azadpur", "Delicious", "Large", "2015-01-01", "2025-11-05"),
        season_rows("APMC Azadpur", "Delicious", "Grade A", "2025-11-12", "2026-12-01", 60.0),
        season_rows("Azadpur APMC", "Delicious", "Grade B", "2025-11-12", "2026-12-01", 40.0),
        season_rows("Narwal Jammu (F&V) APMC", "Delicious", "Medium", "2015-01-01", "2026-12-01"),
        season_rows("Narwal Jammu (F&V) APMC", "Delicious", "Grade A", "2026-03-01", "2026-04-01", 99.0),
    ])


def test_switched_series_continues_with_grade_a(tmp_path):
    raw, out = tmp_path / "raw.csv", tmp_path / "clean.csv"
    raw_prices().to_csv(raw, index=False)
    r = run("clean_agmarknet.py", raw, out)
    assert r.returncode == 0, r.stderr
    df = pd.read_csv(out)

    delhi = df[df.market == "Delhi (Azadpur)"]
    assert set(delhi[delhi.date < "2025-11-10"].grade) == {"Large"}
    assert set(delhi[delhi.date >= "2025-11-10"].grade) == {"Grade A"}
    assert delhi.date.max() > "2026-11-01"
    assert 40.0 not in set(delhi.price_per_kg)  # Grade B is never used

    jammu = df[df.market == "Jammu (Narwal)"]
    assert set(jammu.grade) == {"Medium"}  # still reports size, so stray Grade A rows are ignored


def test_series_labels():
    raw = pd.DataFrame({
        "date": ["2025-10-01", "2025-11-12", "2025-12-01", "2026-01-01"],
        "market": ["Delhi (Azadpur)", "Delhi (Azadpur)", "Delhi (Azadpur)", "Jammu (Narwal)"],
        "variety": ["Delicious"] * 4,
        "grade": ["Large", "Grade A", "Grade A", "Medium"],
    })
    labels = series_labels(raw)
    assert labels[("Delhi (Azadpur)", "Delicious")] == ("Large", "2025-11-12")
    assert labels[("Jammu (Narwal)", "Delicious")] == ("Medium", None)


def test_check_refresh(tmp_path):
    old = pd.concat([season_rows("Jammu (Narwal)", "Delicious", "Medium", "2015-01-01", "2025-12-01"),
                     season_rows("Shopian", "Delicious", "Large", "2015-01-01", "2025-12-01")])
    old_p, new_p = tmp_path / "old.csv", tmp_path / "new.csv"
    old.to_csv(old_p, index=False)

    grown = pd.concat([old, season_rows("Shopian", "Delicious", "Grade A", "2025-12-08", "2026-01-01")])
    grown.to_csv(new_p, index=False)
    r = run("check_refresh.py", old_p, new_p)
    assert r.returncode == 0 and "| Shopian | Delicious | 4 |" in r.stdout

    old[old.market != "Shopian"].to_csv(new_p, index=False)
    r = run("check_refresh.py", old_p, new_p)
    assert r.returncode == 1 and "series missing" in r.stdout

    old[old.date < "2025-06-01"].to_csv(new_p, index=False)
    assert run("check_refresh.py", old_p, new_p).returncode == 1
