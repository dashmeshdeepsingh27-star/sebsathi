"""Turn the raw Agmarknet download into SebSathi's default price file.

Usage:
    python scripts/fetch_agmarknet.py /tmp/apple_raw.csv
    python scripts/clean_agmarknet.py /tmp/apple_raw.csv data/apple_prices_agmarknet.csv

Steps: merge the different names one mandi is listed under (e.g. "Parimpore APMC"), keep the main
varieties, keep one size grade per market and variety (whichever has the most records, Large or Medium)
so sizes are not mixed, take the daily median, drop obvious entry errors, and keep series with 5+ years.
"""
import sys, pandas as pd
src, out = sys.argv[1], sys.argv[2]
df = pd.read_csv(src, parse_dates=['date'])
MARKETS = {
 'Parimpore': 'Parimpora (Srinagar)', 'Parimpore APMC': 'Parimpora (Srinagar)', 'Parimpore Srinagar (F&V)': 'Parimpora (Srinagar)',
 'Shopian': 'Shopian', 'Shopian APMC': 'Shopian', 'APMC/MAC Shopian': 'Shopian',
 'Sopore (Nowpora) (F&V)': 'Sopore (Nowpora)', 'Nowpora': 'Sopore (Nowpora)', 'Nowpora APMC': 'Sopore (Nowpora)',
 'Azadpur': 'Delhi (Azadpur)', 'Azadpur APMC': 'Delhi (Azadpur)', 'APMC Azadpur': 'Delhi (Azadpur)',
 'Narwal Jammu (F&V)': 'Jammu (Narwal)', 'Narwal Jammu (F&V) APMC': 'Jammu (Narwal)', 'MAC F&V Market Narwal Jammu': 'Jammu (Narwal)',
}
VARIETIES = {'Delicious': 'Delicious', 'Royal Delicious': 'Royal Delicious', 'American': 'American', 'Maharaji': 'Maharaji', 'Golden': 'Golden'}
# Report recent rows this script would drop, so a renamed mandi or a new grade label gets noticed.
recent = df[df.date > df.date.max() - pd.Timedelta(days=365)]
unmapped = recent[~recent.market.isin(MARKETS)].market.value_counts()
print('Markets in the last year that are not used (rename? add to MARKETS):')
print(unmapped.head(15).to_string() if len(unmapped) else '  none')
mapped = recent[recent.market.isin(MARKETS) & recent.variety.isin(VARIETIES)]
print('Grades in the last year for the markets used (only Large and Medium are kept):')
print(mapped.grade.value_counts().to_string() if len(mapped) else '  none')
print()
df = df[df.market.isin(MARKETS) & df.variety.isin(VARIETIES)].copy()
df['market'] = df.market.map(MARKETS); df['variety'] = df.variety.map(VARIETIES)
df = df[df.grade.isin(['Large', 'Medium'])]
keep = []
for (m, v), g in df.groupby(['market', 'variety']):
    grade = g.grade.value_counts().idxmax()
    g = g[g.grade == grade]
    if g.date.dt.year.nunique() < 5: continue
    keep.append(g.assign(grade=grade))
if not keep:
    sys.exit('No market and variety has 5+ years of Large or Medium prices: the download is incomplete or the names changed.')
df = pd.concat(keep)
# one price per day: median across duplicate rows
df = df.groupby(['market', 'variety', 'grade', 'date'], as_index=False)['price_per_kg'].median()
df = df[(df.price_per_kg > 3) & (df.price_per_kg < 400)]
df['date'] = df.date.dt.strftime('%Y-%m-%d')
df[['date', 'market', 'variety', 'grade', 'price_per_kg']].sort_values(['market', 'variety', 'date']).to_csv(out, index=False)
print(df.groupby(['market', 'variety', 'grade']).agg(n=('date', 'size'), first=('date', 'min'), last=('date', 'max')).to_string())
