# Results summary

- Sites attempted: 115  |  loaded OK: 100  |  failed: 15
- Cookie banner 'Accept' clicked on: 0 sites
- Requests logged: 15,659  (third-party: 9,041)
- Distinct third-party domains: 477
- Third parties per site: average 8.9, median 4, max 206
- ID cookies found: 637
  - dropped, same in run B (not user-specific): 347
  - dropped, changed during crawl: 50
  - dropped, not seen in run B: 100
- Cookie-sync events (third party to third party): 4747
- Distinct sync relationships (sender to receiver): 827
- Sites with at least one sync: 16 of 100 (16%)
- Third-party requests carrying a synced ID: 736 of 9041 (8%)
- First-party ID leaks to third parties: 1067 events
- Negative control (Run B's IDs found in Run A's traffic, should be 0): 0 events
- Tracker list: disconnect_services.json (4,139 domains)
- Third parties on the tracker list: 285 of 477 (60%)
- Known ad trackers per site (Blacklight-style count): average 3.9, median 0
- Syncing parties that are on the tracker list: 134 of 150

## Information flows (contextual integrity view)

- Distinct flows (sender -> recipient, attribute): 3040
- Sync events where the recipient could also see which site you were on: 1239 of 4747 (26%)
- Sync events on sites where 'Accept' was clicked: 0 of 4747 (0%)
- Full list: flows.csv

## Comparison with Englehardt & Narayanan (2016)

| Measure | 2016 | This study |
|---|---|---|
| Top 50 third parties that sync | 45 of 50 (90%) | 19 of 50 (38%) |
| Top 100 third parties that sync | 85 of 100 (85%) | 38 of 100 (38%) |
| Pairs of top-50 syncing parties sharing a cookie | 85% | 29% |
| Pairs of top-100 syncing parties sharing a cookie | 66% | 24% |
| Average third parties per site | 17.7 | 8.9 |

2016 sync numbers come from a 100,000-site stateful crawl; the third-party
average comes from their 55,000-site comparison crawl. This study uses far
fewer sites, so treat it as a rough comparison.

## Most connected syncing parties

| Domain | Sync partners | On % of sites |
|---|---|---|
| sonobi.com | 76 | 1% |
| media.net | 63 | 2% |
| pubmatic.com | 61 | 3% |
| trustedstack.com | 52 | 1% |
| bfmio.com | 41 | 1% |
| rubiconproject.com | 36 | 4% |
| bidswitch.net | 36 | 2% |
| openx.net | 35 | 1% |
| 1rx.io | 33 | 2% |
| adsrvr.org | 33 | 6% |
| contextweb.com | 29 | 2% |
| seedtag.com | 28 | 1% |
| lijit.com | 26 | 2% |
| yellowblue.io | 24 | 1% |
| onetag-sys.com | 23 | 1% |

## Most widely shared ID cookies

| Owner | Cookie | Shared with (domains) |
|---|---|---|
| pubmatic.com | KADUSERCOOKIE [part1] | 36 |
| trustedstack.com | data-pts [part1] | 36 |
| sonobi.com | __uin_pm [part1] | 36 |
| sonobi.com | __uin_td [part1] | 34 |
| bfmio.com | __io_cid [part1] | 34 |
| bfmio.com | __106_cid [part1] | 34 |
| adsrvr.org | TDID [part1] | 34 |
| rubiconproject.com | khaos [part1] | 30 |
| rubiconproject.com | khaos_p [part1] | 30 |
| media.net | data-r [part1] | 30 |

## Top 20 third parties

| Domain | % of sites | Syncs? | Category (tracker list) |
|---|---|---|---|
| googletagmanager.com | 30% | no | not listed |
| google.com | 28% | yes | Advertising |
| doubleclick.net | 26% | yes | Advertising |
| gstatic.com | 15% | no | Content |
| googleapis.com | 15% | no | Content |
| bing.com | 14% | yes | Advertising |
| clarity.ms | 11% | yes | Analytics |
| linkedin.com | 10% | yes | Social |
| google-analytics.com | 9% | no | Analytics |
| rlcdn.com | 9% | yes | Advertising |
| facebook.com | 9% | no | Social |
| onetrust.com | 8% | no | ConsentManagers |
| company-target.com | 8% | yes | Analytics |
| cloudflareinsights.com | 8% | no | Analytics |
| facebook.net | 7% | no | Social |
| microsoftonline.com | 7% | no | not listed |
| yastatic.net | 6% | no | not listed |
| demandbase.com | 6% | no | Analytics |
| adsrvr.org | 6% | yes | Advertising |
| adobedtm.com | 6% | no | not listed |
