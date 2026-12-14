"""
check_crawl.py - Quick health check of one crawl folder.

    python check_crawl.py data/pilot

Tells you: how many sites loaded or failed (and why), how long each site
took, how much data was saved, how many cookie banners were clicked, and
whether well-known ad-tracker cookies showed up. If NO ad-tracker cookies
show up, third-party cookies are being blocked and the study can't work.
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Big ad/tracking companies. If the browser gets cookies from some of these,
# third-party cookies are working.
KNOWN_TRACKERS = (
    "doubleclick.net", "adnxs.com", "rubiconproject.com", "pubmatic.com",
    "casalemedia.com", "criteo.com", "adsrvr.org", "openx.net", "3lift.com",
    "bidswitch.net", "taboola.com", "outbrain.com", "demdex.net", "everesttech.net",
    "amazon-adsystem.com", "scorecardresearch.com", "bing.com", "facebook.com",
    "quantserve.com", "agkn.com", "rlcdn.com", "tapad.com", "smartadserver.com",
    "sharethrough.com", "lijit.com", "media.net", "contextweb.com", "crwdcntrl.net",
    "mathtag.com", "yieldmo.com", "adform.net", "teads.tv", "33across.com",
    "gumgum.com", "sonobi.com", "indexww.com", "linkedin.com", "yahoo.com",
    "sharethis.com", "id5-sync.com", "turn.com", "addthis.com", "tiktok.com",
)


def read_jsonl(path):
    rows = []
    if not path.exists():
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return rows


def count_lines(path):
    if not path.exists():
        return 0
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def matches(cookie_domain, tracker):
    d = cookie_domain.lstrip(".").lower()
    return d == tracker or d.endswith("." + tracker)


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python check_crawl.py FOLDER     (example: python check_crawl.py data/pilot)")
    folder = Path(sys.argv[1])
    visits = read_jsonl(folder / "visits.jsonl")
    if not visits:
        sys.exit(f"No visits.jsonl in {folder}. Check the folder name with: ls data")

    ok = [v for v in visits if v.get("status") == "ok"]
    failed = [v for v in visits if v.get("status") != "ok"]
    times = [v["seconds"] for v in visits if isinstance(v.get("seconds"), (int, float))]
    slow = [v for v in ok if v.get("error") == "load_timeout"]
    clicked = sum(1 for v in visits if v.get("consent_clicked"))

    print(f"Folder: {folder}")
    print(f"Sites tried: {len(visits)}   loaded: {len(ok)}   failed: {len(failed)}"
          f"   ({100 * len(failed) / len(visits):.0f}% failed)")
    if times:
        print(f"Average time per site: {sum(times) / len(times):.0f} seconds")
    if slow:
        print(f"Loaded but slow (hit the time limit, data still kept): {len(slow)}")
    print(f"Cookie banners clicked: {clicked}")

    if failed:
        print("Failed sites and why:")
        for v in failed:
            print(f"  - {v['site']}: {v.get('error')}")

    print(f"Requests saved: {count_lines(folder / 'requests.jsonl'):,}")
    print(f"Responses saved: {count_lines(folder / 'responses.jsonl'):,}")

    # Cookies: count distinct cookies, and look for well-known trackers.
    distinct = set()
    tracker_sites = defaultdict(set)
    n_records = 0
    path = folder / "cookies.jsonl"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    c = json.loads(line)
                except json.JSONDecodeError:
                    continue
                n_records += 1
                distinct.add((c["domain"], c["name"]))
                for t in KNOWN_TRACKERS:
                    if matches(c["domain"], t):
                        tracker_sites[t].add(c["site"])
    print(f"Cookie records saved: {n_records:,}   (distinct cookies: {len(distinct):,})")

    if tracker_sites:
        print("Ad/tracker cookies found (good, third-party cookies are working):")
        for t, s in sorted(tracker_sites.items(), key=lambda x: -len(x[1]))[:12]:
            print(f"  - {t}")
    else:
        print("WARNING: no well-known ad-tracker cookies found.")
        print("  Third-party cookies may be blocked, or your network blocks ads.")
        print("  See 'No well-known ad-tracker cookies' in the guide's Troubleshooting.")

    # Sites that 'loaded' but made almost no outside requests are often not
    # real websites (API or server names). Worth a look.
    per_site = Counter()
    req_path = folder / "requests.jsonl"
    if req_path.exists():
        with open(req_path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                per_site[r["site"]] += 1
    tiny = [v["site"] for v in ok if per_site[v["site"]] <= 3]
    if tiny:
        print("Loaded, but made 3 or fewer requests (maybe not a real website, check by hand):")
        for s in tiny:
            print(f"  - {s}")

    if visits and len(failed) / len(visits) > 0.30:
        print("NOTE: more than 30% of sites failed. See Step 4.2 in the guide.")


if __name__ == "__main__":
    main()
