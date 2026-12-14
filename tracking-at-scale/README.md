# YouTube video presentation
https://www.youtube.com/watch?v=UyONVTZz9tM&t=31s

# Tracking at Scale: Has Cookie Syncing Decreased Since 2016?

Final project for Privacy and Censorship by Max Santomauro.
A Python + Playwright crawler visits 100 popular websites, records every
request, redirect and cookie, finds ID cookies and cookie syncing using the
method of Englehardt & Narayanan (2016), and compares the results with theirs.
The paper is `Tracking at Scale Final Report.pdf`.

## Reproduce the main result

The paper's main result is Table 2 (the comparison with 2016). It comes from the raw crawl data in `data/run_a` and
`data/run_b`, which is included.

On a Linux operating system (e.g. Ubuntu), open a terminal inside the unzipped folder and do the following:

```bash
# 1. One-time setup
sudo apt install -y python3-venv python3-pip
python3 -m venv ~/venvs/tracking
source ~/venvs/tracking/bin/activate   # run this line again every time you open a new terminal
pip install -r requirements.txt

# 2. Re-run the analysis on the submitted data
python3 analyze.py --run-a data/run_a --run-b data/run_b --out results_check

# 3. Compare with the submitted results (prints the message if identical)
diff results_check/summary.md results/summary.md && echo "SAME as the paper"
```

- **Table 2** is the "Comparison with Englehardt & Narayanan (2016)" table in
  `results_check/summary.md`.
- The comparison chart (used in the presentation) is `results/sync_vs_2016.png`.

To check the analyzer itself on fake data with known answers (Figure 1 of the paper):

```bash
python3 make_fake_data.py
python3 analyze.py --run-a data/fake_a --run-b data/fake_b --out results_fake --tracker-list data/fake_trackers.json
```

Expected: 2 ID cookies, 3 sync relationships (30 events), negative control 0.

## Files

| File | What it does |
|---|---|
| `Tracking at Scale Final Report.pdf` | The paper |
| `get_sites.py` | Turns the Tranco top-sites list into `sites.txt` (skips servers that aren't websites) |
| `crawl.py` | Opens each site in headless Chromium and logs every request, redirect and cookie |
| `check_crawl.py` | Health check of a crawl folder (loaded/failed sites, tracker cookies found) |
| `analyze.py` | Finds ID cookies and cookie syncing, compares with 2016, makes charts |
| `make_fake_data.py` | Makes a small fake crawl with known syncs, to test `analyze.py` |
| `hand_check.py` | Picks random sync events (seed 1) for a manual check; will not overwrite a `hand_check.csv` that already has verdicts (add `--force` to replace it) |
| `requirements.txt` | Python libraries |
| `sites.txt` | The site list used for every crawl (Tranco list 7462X, top 250 after skipping 99 server domains) |
| `skipped_domains.txt` | The 99 domains that were skipped |
| `disconnect_services.json` | Disconnect's tracker list; `analyze.py` reads it automatically to label third parties |
| `data/run_a/`, `data/run_b/` | Raw crawl data from November 7, 2026 (visits, requests, responses, cookies) |
| `results/` | Output of `analyze.py` for Runs A and B (`summary.md`, CSV tables, charts) and `hand_check.csv` (the 10 hand-checked sync events with verdicts) |

## Re-crawl from scratch (optional, about 2 hours)

A new crawl will not give exactly the same numbers, because websites change daily.

```bash
python3 -m playwright install --with-deps chromium        # one time
python3 get_sites.py tranco.csv --count 250                 # tranco.csv = Tranco list 7462X from https://tranco-list.eu
python3 crawl.py --sites sites.txt --out data/run_a --target 100
python3 crawl.py --sites sites.txt --out data/run_b --target 100
python3 check_crawl.py data/run_a
python3 analyze.py --run-a data/run_a --run-b data/run_b --out results
python3 hand_check.py results
```

If a crawl stops, run the same command again.

`hand_check.py` stops without changing anything if `results/hand_check.csv`
already has verdicts, so the submitted verdicts are safe. Use
`python3 hand_check.py results --force` only if you want a fresh, empty file.

## Busiest-site check

One site produced most of the sync events. This removes that site's events and
recounts, to show the main result does not depend on it. It finds the busiest
site by itself, so nothing is typed in by hand:

```bash
python3 -c "
import pandas as pd
ev = pd.read_csv('results/sync_events.csv')
s = ev[ev.kind == 'third_party_sync']
busiest = s.site.value_counts().index[0]
print('All sync events:', len(s))
print('Events on the busiest site:', (s.site == busiest).sum())
s = s[s.site != busiest]
syncing = set(s.sender) | set(s.receiver)
top = pd.read_csv('results/third_party_prevalence.csv').domain
print('Sync events without the busiest site:', len(s))
print('Top 50 that sync without it:', sum(d in syncing for d in top[:50]), 'of 50')
print('Top 100 that sync without it:', sum(d in syncing for d in top[:100]), 'of 100')
"
```

Expected: 4747 events in all, 3420 on the busiest site (72%); 1327 without it; 17 of 50; 28 of 100.
