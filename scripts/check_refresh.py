"""Refuse a price refresh that would lose data; print what is new.

Usage:
    python scripts/check_refresh.py data/apple_prices_agmarknet.csv /tmp/apple_new.csv

Exits with an error, so the scheduled refresh commits nothing, if the new file:
- drops a market and variety series the app already has,
- ends earlier than before for any series, or
- has more than 2% fewer rows than the current file.
These usually mean data.gov.in was down, cut off a download, or renamed a mandi.
On success it prints new rows per series, in a Markdown table for the GitHub job summary.
"""
import sys

import pandas as pd

KEY = ["market", "variety"]


def main(old_path: str, new_path: str) -> None:
    old = pd.read_csv(old_path)
    new = pd.read_csv(new_path)
    problems = []

    old_s = old.groupby(KEY).agg(rows=("date", "size"), last=("date", "max"))
    new_s = new.groupby(KEY).agg(rows=("date", "size"), last=("date", "max"))
    for key in old_s.index.difference(new_s.index):
        problems.append(f"series missing from the new data: {key[0]}, {key[1]}")
    both = old_s.index.intersection(new_s.index)
    for key in both:
        if new_s.loc[key, "last"] < old_s.loc[key, "last"]:
            problems.append(f"{key[0]}, {key[1]} now ends {new_s.loc[key, 'last']}, "
                            f"was {old_s.loc[key, 'last']}")
    if len(new) < 0.98 * len(old):
        problems.append(f"new file has {len(new)} rows, current has {len(old)}")

    if problems:
        print("Refresh refused, nothing changed:")
        for p in problems:
            print(f"- {p}")
        sys.exit(1)

    print(f"Rows: {len(old)} -> {len(new)}\n")
    print("| Market | Variety | Rows added | Last price |")
    print("| --- | --- | ---: | --- |")
    for key in new_s.index:
        added = int(new_s.loc[key, "rows"] - (old_s.loc[key, "rows"] if key in both else 0))
        print(f"| {key[0]} | {key[1]} | {added} | {new_s.loc[key, 'last']} |")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
