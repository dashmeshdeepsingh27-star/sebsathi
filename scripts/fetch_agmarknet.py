"""Download apple mandi prices from Agmarknet (via data.gov.in) and write SebSathi's CSV format.

Usage:
    DATA_GOV_IN_KEY=<your key> python scripts/fetch_agmarknet.py /tmp/apple_raw.csv
    python scripts/clean_agmarknet.py /tmp/apple_raw.csv data/apple_prices_agmarknet.csv

Get a free key at https://data.gov.in (sign in, then My Account -> API key).
Source dataset: "Variety-wise Daily Market Prices Data of Commodity", Directorate of Marketing
and Inspection (Agmarknet), Ministry of Agriculture and Farmers Welfare.
Prices on Agmarknet are Rs per quintal (100 kg); this script converts the modal price to Rs per kg.
"""
import csv
import io
import os
import sys
import time
import urllib.parse
import urllib.request

RESOURCE = "35985678-0d79-46b4-9ed6-6f13308a1d24"
URL = f"https://api.data.gov.in/resource/{RESOURCE}"
PAGE = 1000

# Kashmir terminal markets plus Delhi, where most Kashmir apples are sold (Azadpur). Delhi is fetched
# by state, not market name, because Agmarknet renamed "Azadpur" to "Azadpur APMC" / "APMC Azadpur"
# in late 2025; clean_agmarknet.py maps the names and drops the other Delhi markets.
FILTERS = [
    {"State": "Jammu and Kashmir"},
    {"State": "NCT of Delhi"},
]


def hide(message: str, key: str) -> str:
    """Never print the API key, even if an error message echoes the request."""
    return message.replace(key, "***")


def fetch(key: str, extra: dict) -> list[dict]:
    rows, offset = [], 0
    while True:
        params = {"api-key": key, "format": "csv", "limit": PAGE, "offset": offset,
                  "filters[Commodity]": "Apple", **{f"filters[{k}]": v for k, v in extra.items()}}
        req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": "sebsathi-data-fetch"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    text = r.read().decode("utf-8")
                break
            except Exception as e:  # noqa: BLE001 - retry any network hiccup
                print(f"  retry {attempt + 1}: {hide(str(e), key)}", file=sys.stderr)
                time.sleep(5 * (attempt + 1))
        else:
            raise SystemExit("Giving up: data.gov.in did not answer.")
        if text.lstrip().startswith("{"):
            raise SystemExit(f"data.gov.in error: {hide(text[:200], key)}")
        page = list(csv.DictReader(io.StringIO(text)))
        rows += page
        print(f"  {extra} offset {offset}: {len(page)} rows", file=sys.stderr)
        if len(page) < PAGE:
            return rows
        offset += PAGE
        time.sleep(0.5)


def main(out_path: str):
    key = os.environ.get("DATA_GOV_IN_KEY")
    if not key:
        raise SystemExit("Set DATA_GOV_IN_KEY to your data.gov.in API key.")
    raw = [r for f in FILTERS for r in fetch(key, f)]
    out = []
    for r in raw:
        try:
            d, m, y = r["Arrival_Date"].split("/")
            price = float(r["Modal_Price"]) / 100  # Rs/quintal -> Rs/kg
        except (KeyError, ValueError):
            continue
        if price <= 0:
            continue
        out.append({"date": f"{y}-{m.zfill(2)}-{d.zfill(2)}", "market": r["Market"].strip(),
                    "variety": r["Variety"].strip(), "grade": r.get("Grade", "").strip(),
                    "price_per_kg": round(price, 2)})
    out.sort(key=lambda r: (r["market"], r["variety"], r["date"]))
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "market", "variety", "grade", "price_per_kg"])
        w.writeheader()
        w.writerows(out)
    print(f"Wrote {len(out)} rows to {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "apple_raw.csv")
