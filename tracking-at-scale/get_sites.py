"""
get_sites.py - Turn the Tranco top-sites list into sites.txt.

1. Download the list from https://tranco-list.eu (click "Download the latest list").
   It is a CSV like:  1,google.com
2. Run:  python get_sites.py tranco.csv --count 250

We write MORE than 100 sites on purpose. Some top domains are not real
websites (CDNs, ad servers, API hosts) and will fail to load. The crawler
stops once 100 sites have loaded, so the extras are backups.
"""

import argparse
import csv
from pathlib import Path

# Top-list domains that are infrastructure, not websites people visit.
# If a word appears ANYWHERE in a domain, that domain is skipped.
# Add to this list if you find more in your pilot run.
SKIP_WORDS = (
    # content delivery networks and cloud hosting
    "googleapis", "gstatic", "akamai", "akadns", "cloudfront", "amazonaws", "fastly",
    "cdn", "azureedge", "azure", "trafficmanager", "edgekey", "edgesuite", "cloudapp",
    "cloudflare-dns", "msedge", "windows.net", "office.net", "live.net", "aaplimg",
    "apple-dns", "icloud-content", "mzstatic", "googleusercontent", "googlevideo", "cloud", "w2rt6byl5nf1opmc-a"
    "ytimg", "ggpht", "fbcdn", "facebook.net", "whatsapp.net", "tiktokv", "byteoversea",
    "ibyteimg", "nflxvideo", "nflximg", "nflxso", "nflxext", "jsdelivr", "unpkg",
    # internet plumbing (DNS, certificates, updates, connectivity checks)
    "root-servers", "gtld-servers", "gvt1", "gvt2", "1e100", "msftncsi",
    "msftconnecttest", "windowsupdate", "digicert", "ocsp", "pki.goog", "dns",
    "ntp.org", "safebrowsing",
    # ad / analytics servers (they are the trackers, not sites people visit)
    "doubleclick", "googlesyndication", "googletagmanager", "googletagservices",
    "googleadservices", "google-analytics", "app-measurement", "adnxs", "adsrvr",
    "rubiconproject", "pubmatic", "casalemedia", "criteo", "scorecardresearch",
    "demdex", "omtrdc", "2mdn", "appsflyer", "adjust.com", "branch.io", "onesignal",
    "sentry.io", "datadoghq", "nr-data", "newrelic", "hotjar", "amplitude",
    "mixpanel", "segment.io", "doubleverify", "moatads", "adsafeprotected",
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tranco_csv")
    ap.add_argument("--count", type=int, default=250)
    ap.add_argument("--out", default="sites.txt")
    args = ap.parse_args()

    picked, skipped = [], []
    with open(args.tranco_csv, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) < 2:
                continue
            domain = row[1].strip().lower()
            if not domain or domain in picked:
                continue
            if any(w in domain for w in SKIP_WORDS):
                skipped.append(domain)
                continue
            picked.append(domain)
            if len(picked) >= args.count:
                break

    Path(args.out).write_text("\n".join(picked) + "\n", encoding="utf-8")
    print(f"Wrote {len(picked)} sites to {args.out}")
    print(f"Skipped {len(skipped)} infrastructure domains along the way.")
    if skipped:
        print("First 20 skipped:", ", ".join(skipped[:20]))
    Path("skipped_domains.txt").write_text("\n".join(skipped) + "\n", encoding="utf-8")
    print("Full list of skipped domains saved to skipped_domains.txt")


if __name__ == "__main__":
    main()
