"""
analyze.py - Find ID cookies and cookie syncing in crawl data, then compare
with Englehardt & Narayanan (2016).

Usage:
    # Full method (recommended): two separate crawls, A and B
    python analyze.py --run-a data/run_a --run-b data/run_b --out results

    # Quick check on a pilot (no run B, so ID detection is looser)
    python analyze.py --run-a data/pilot --out results_pilot

    # A tracker list (Disconnect's, the one Firefox uses) labels each third
    # party as Advertising / Analytics / Social / ... It is used automatically if
    # disconnect_services.json is in the project folder, or pass it:
    python analyze.py --run-a data/run_a --run-b data/run_b --out results \
        --tracker-list disconnect_services.json

What it does, in plain words:
  1. Find "ID cookies": cookie values that look like a unique user ID.
     Same 4 rules as the 2016 paper (Section 4):
       (1) cookie lasts more than 90 days
       (2) value is 8 to 100 characters long
       (3) value never changes during the crawl
       (4) value is different in run B (a separate browser profile),
           less than 66% similar  -> so it is about *this browser*, not a
           constant like "en-US-default-settings".
  2. Look for those ID values inside other domains' URLs:
       - ID inside a request URL      -> the requested domain received it
       - ID inside the Referer        -> referring domain sent it to requested domain
       - ID inside a redirect Location -> redirecting domain sent it to the new domain
     If sender and receiver are different third parties, that is a cookie sync.
  3. Count third parties per site and which top third parties sync.
  4. Extra checks added after reading the course papers:
       - Negative control (idea from Murdoch & Danezis 2005, who re-ran every
         test with the victim absent): search Run A's traffic for Run B's IDs.
         Those IDs belong to a different browser, so every match is a false
         positive. The count should be (close to) 0.
       - Information flows (Barth et al. 2006, contextual integrity): each sync
         is written as a flow  sender -> recipient, about the user, carrying an
         attribute (the ID), in a context (the site being read). We also record
         whether the recipient could see WHICH site you were on, and whether you
         had clicked "Accept" on that site (notice-and-consent).
       - Tracker labels (the way Blacklight labels third parties using lists).
"""

import argparse
import difflib
import json
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import pandas as pd
import tldextract

# Use the public-suffix list bundled with tldextract (works offline, never changes mid-study).
_extract = tldextract.TLDExtract(suffix_list_urls=())

NINETY_DAYS = 90 * 24 * 3600
MIN_LEN, MAX_LEN = 8, 100
SIMILARITY_LIMIT = 0.66

# 2016 numbers from Englehardt & Narayanan, Section 5.5 and 5.6.
BASELINE_2016 = {
    "top50_sync": (45, 50),
    "top100_sync": (85, 100),
    "pair_link_top50": 0.85,
    "pair_link_top100": 0.66,
    "avg_third_parties": 17.7,
}


# ---------- small helpers ----------

def domain_of(url_or_host):
    """example: https://ads.tracker.co.uk/x -> tracker.co.uk  (the paper's 'PS+1')."""
    if not url_or_host:
        return None
    host = url_or_host
    if "://" in url_or_host:
        host = urlsplit(url_or_host).hostname or ""
    host = host.lstrip(".").lower()
    r = _extract(host)
    d = getattr(r, "top_domain_under_public_suffix", None) or r.registered_domain
    return d or host or None


def read_jsonl(path):
    rows = []
    if not Path(path).exists():
        return pd.DataFrame()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass  # half-written last line after a crash
    return pd.DataFrame(rows)


def load_run(folder):
    folder = Path(folder)
    run = {name: read_jsonl(folder / f"{name}.jsonl")
           for name in ("visits", "requests", "responses", "cookies")}
    if run["visits"].empty:
        raise SystemExit(f"No visits.jsonl in {folder}. Did the crawl run?")
    return run


TOKEN_SPLIT = re.compile(r"[^A-Za-z0-9_\-]+")


def url_tokens(text):
    """Break a URL into pieces that could be an ID. Decodes %xx twice
    because IDs are often URL-encoded once or twice."""
    if not text:
        return set()
    decoded = unquote(unquote(text))
    return {t for t in TOKEN_SPLIT.split(decoded) if MIN_LEN <= len(t) <= MAX_LEN}


PARAM_SPLIT = re.compile(r"[^A-Za-z0-9_\-=]+")


def cookie_params(value):
    """Split one cookie value into (param_name, param_value) pairs.
    Paper's format: (name1=)value1|...|(nameN=)valueN, where | is any char
    except letters, digits, _ - = .
    Pieces with no name get a position name (part1, part2, ...) so that, for
    example, the two numbers inside Google's _ga cookie "GA1.1.123456789.1700000000"
    are checked separately instead of looking like one value that changed."""
    out = []
    parts = [p for p in PARAM_SPLIT.split(unquote(value or "")) if p]
    for i, part in enumerate(parts, start=1):
        if "=" in part.strip("="):
            pname, pval = part.split("=", 1)
        else:
            pname, pval = f"part{i}", part
        pval = pval.strip("=")
        if "=" in pval:
            continue
        if MIN_LEN <= len(pval) <= MAX_LEN:
            out.append((pname, pval))
    return out


def first_party_domains(visits):
    """For each site: its own domain plus the domain it landed on after redirects."""
    fp = {}
    for _, v in visits.iterrows():
        doms = {domain_of(v["site"])}
        if isinstance(v.get("landing_url"), str):
            doms.add(domain_of(v["landing_url"]))
        fp[v["site"]] = {d for d in doms if d}
    return fp


# ---------- tracker list (optional) ----------

# If a domain appears in several categories, the first one in this list wins.
CATEGORY_ORDER = ["Advertising", "Analytics", "Social", "FingerprintingInvasive",
                  "FingerprintingGeneral", "Cryptomining", "EmailAggressive", "Email",
                  "Anti-fraud", "ConsentManagers", "Content"]
# Categories we call "known trackers" (Disconnect's "Content" = trackers that also
# serve real content, like video players; Firefox doesn't block those by default).
TRACKER_CATEGORIES = {"Advertising", "Analytics", "Social", "FingerprintingInvasive",
                      "FingerprintingGeneral", "Cryptomining", "EmailAggressive", "Email"}


def load_tracker_list(path):
    """Read Disconnect's services.json -> {domain: (company, category)}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cats = data.get("categories", {})
    order = CATEGORY_ORDER + [c for c in cats if c not in CATEGORY_ORDER]
    out = {}
    for cat in order:
        for item in cats.get(cat, []):
            for company, sites in item.items():
                if not isinstance(sites, dict):
                    continue
                for _, doms in sites.items():
                    if not isinstance(doms, list):
                        continue
                    for dom in doms:
                        d = domain_of(str(dom))
                        if d and d not in out:
                            out[d] = (company, cat)
    return out


# ---------- step 1: ID cookies ----------

def cookie_candidates(cookies):
    """key = (cookie_domain, cookie_name, param_name) -> set of values seen,
    keeping only long-lived cookies (rule 1) of the right length (rule 2)."""
    values = defaultdict(set)
    if cookies.empty:
        return values
    for _, c in cookies.iterrows():
        exp = c.get("expires", -1)
        if exp is None or exp <= 0 or exp - c["ts"] < NINETY_DAYS:
            continue
        cdom = str(c["domain"]).lstrip(".").lower()
        for pname, pval in cookie_params(c["value"]):
            values[(cdom, c["name"], pname)].add(pval)
    return values


def find_id_cookies(run_a, run_b=None):
    a_vals = cookie_candidates(run_a["cookies"])
    b_vals = cookie_candidates(run_b["cookies"]) if run_b else None

    ids, dropped = [], Counter()
    for key, vals in a_vals.items():
        if len(vals) != 1:                     # rule 3: must not change
            dropped["changed during crawl"] += 1
            continue
        val = next(iter(vals))
        if b_vals is not None:                 # rule 4: must differ between profiles
            other = b_vals.get(key)
            if not other:
                dropped["not seen in run B"] += 1
                continue
            sim = max(difflib.SequenceMatcher(None, val, o).ratio() for o in other)
            if sim >= SIMILARITY_LIMIT:
                dropped["same in run B (not user-specific)"] += 1
                continue
        cdom, cname, pname = key
        ids.append({"cookie_domain": cdom, "owner": domain_of(cdom),
                    "cookie_name": cname, "param": pname, "value": val})
    return pd.DataFrame(ids), dropped


# ---------- step 2: cookie syncing ----------

def find_sync_events(run, id_df, fp_domains):
    id_lookup = defaultdict(list)
    for _, r in id_df.iterrows():
        id_lookup[r["value"]].append(r)

    events = []

    def check(site, text, sender, receiver, how, url, req_id=None, evidence=None, ref=None):
        if not sender or not receiver or sender == receiver:
            return
        fps = fp_domains.get(site, set())
        if receiver in fps:
            return  # ID went to the site itself, not to a third party
        # Could the receiver also tell WHICH site you were reading? Yes if the
        # Referer was the site's page, or the site's name is inside the address.
        revealed = bool(isinstance(ref, str) and domain_of(ref) in fps) or \
            any(f in str(url) for f in fps)
        for tok in url_tokens(text) & id_lookup.keys():
            for idc in id_lookup[tok]:
                events.append({
                    "site": site,
                    "request_id": req_id,
                    "found_in": how,
                    "owner": idc["owner"],
                    "cookie_name": idc["cookie_name"],
                    "param": idc["param"],
                    "sender": sender,
                    "receiver": receiver,
                    "kind": "first_party_leak" if sender in fps else "third_party_sync",
                    "url": url[:300],
                    # where the ID was actually seen (for referer rows this is the referer)
                    "evidence": (evidence or url)[:300],
                    "site_revealed": revealed,
                })

    req = run["requests"]
    for idx, r in req.iterrows():
        rd = domain_of(r["url"])
        # (a) ID in the request URL: the cookie's owner sent it, rd received it
        for tok in url_tokens(r["url"]) & id_lookup.keys():
            for idc in id_lookup[tok]:
                check(r["site"], tok, idc["owner"], rd, "request_url", r["url"], idx,
                      ref=r.get("referer"))
        # (b) ID in the Referer: referring domain sent it, rd received it
        ref = r.get("referer")
        if isinstance(ref, str):
            check(r["site"], ref, domain_of(ref), rd, "referer", r["url"], idx,
                  evidence=ref, ref=ref)

    # (c) ID in a redirect's Location header
    resp = run["responses"]
    if not resp.empty and "location" in resp:
        for _, r in resp[resp["location"].notna()].iterrows():
            target = urljoin(r["url"], r["location"])
            check(r["site"], target, domain_of(r["url"]), domain_of(target),
                  "redirect_location", target)

    ev = pd.DataFrame(events)
    if not ev.empty:
        # A redirect shows up twice (Location header + the new request URL).
        # Count that transfer once.
        ev = ev.drop_duplicates(subset=["site", "owner", "cookie_name",
                                        "param", "sender", "receiver", "url"])
        ev["request_id"] = ev["request_id"].astype("Int64")
    return ev


EMPTY_EVENTS = ["site", "request_id", "found_in", "owner", "cookie_name", "param",
                "sender", "receiver", "kind", "url", "evidence", "site_revealed",
                "consent_clicked"]


# ---------- step 3: third parties ----------

def third_party_table(run, fp_domains):
    req = run["requests"].copy()
    if req.empty:
        req = pd.DataFrame(columns=["site", "url"])
    req["domain"] = req["url"].map(domain_of)
    req["is_third_party"] = [d not in fp_domains.get(s, set())
                             for s, d in zip(req["site"], req["domain"])]
    tp = req[req["is_third_party"] & req["domain"].notna()]
    per_site = tp.groupby("site")["domain"].nunique()
    prevalence = tp.groupby("domain")["site"].nunique().sort_values(ascending=False)
    return req, tp, per_site, prevalence


def pair_link_probability(parties, cookies_by_party):
    pairs = list(combinations(parties, 2))
    if not pairs:
        return None
    linked = sum(1 for a, b in pairs if cookies_by_party[a] & cookies_by_party[b])
    return linked / len(pairs)


# ---------- charts ----------

def make_charts(out, prevalence, n_sites, syncing, top_rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    top = prevalence.head(20)[::-1]
    colors = ["#c2410c" if d in syncing else "#94a3b8" for d in top.index]
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh(top.index, top.values / n_sites * 100, color=colors)
    ax.set_xlabel("% of sites")
    ax.set_title("Top 20 third parties (orange = takes part in cookie syncing)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "top_third_parties.png", dpi=150)
    plt.close(fig)

    labels = [r[0] for r in top_rows]
    then = [r[1] for r in top_rows]
    now = [r[2] for r in top_rows]
    x = range(len(labels))
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar([i - 0.2 for i in x], then, width=0.4, label="2016 (100k sites)", color="#94a3b8")
    ax.bar([i + 0.2 for i in x], now, width=0.4, label="This study", color="#c2410c")
    ax.set_xticks(list(x), labels)
    ax.set_ylabel("% that sync cookies")
    ax.set_ylim(0, 100)
    ax.set_title("Share of top third parties that sync cookies")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "sync_vs_2016.png", dpi=150)
    plt.close(fig)


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-a", required=True)
    ap.add_argument("--run-b", help="second crawl with a separate profile (recommended)")
    ap.add_argument("--out", default="results")
    ap.add_argument("--no-charts", action="store_true")
    ap.add_argument("--tracker-list", default=None,
                    help="Disconnect services.json (default: disconnect_services.json if present)")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    run_a = load_run(args.run_a)
    run_b = load_run(args.run_b) if args.run_b else None

    tl_path = args.tracker_list
    if tl_path is None and Path("disconnect_services.json").exists():
        tl_path = "disconnect_services.json"
    trackers = load_tracker_list(tl_path) if tl_path else {}

    visits = run_a["visits"]
    ok_sites = visits[visits["status"] == "ok"]
    n_sites = len(ok_sites)
    fp = first_party_domains(ok_sites)
    # Only analyze traffic from sites that loaded.
    for name in ("requests", "responses", "cookies"):
        if not run_a[name].empty:
            run_a[name] = run_a[name][run_a[name]["site"].isin(fp)]

    # Step 1
    id_df, dropped = find_id_cookies(run_a, run_b)
    id_df.to_csv(out / "id_cookies.csv", index=False)

    # Step 2
    if id_df.empty:
        id_df = pd.DataFrame(columns=["cookie_domain", "owner", "cookie_name", "param", "value"])
    ev = find_sync_events(run_a, id_df, fp)
    if ev.empty:
        ev = pd.DataFrame(columns=EMPTY_EVENTS)
    clicked_col = (ok_sites["consent_clicked"] if "consent_clicked" in ok_sites
                   else pd.Series(False, index=ok_sites.index))
    consent_by_site = dict(zip(ok_sites["site"], clicked_col.fillna(False)))
    ev["consent_clicked"] = ev["site"].map(consent_by_site).fillna(False).astype(bool)
    ev.to_csv(out / "sync_events.csv", index=False)
    sync = ev[ev["kind"] == "third_party_sync"] if not ev.empty else ev
    leaks = ev[ev["kind"] == "first_party_leak"] if not ev.empty else ev

    # Step 3
    req, tp, per_site, prevalence = third_party_table(run_a, fp)
    per_site = per_site.reindex(list(fp), fill_value=0)

    def label(d):
        return trackers.get(d, ("", ""))

    prev_df = prevalence.rename("sites").to_frame()
    prev_df["company"] = [label(d)[0] for d in prev_df.index]
    prev_df["category"] = [label(d)[1] for d in prev_df.index]
    prev_df.to_csv(out / "third_party_prevalence.csv", index_label="domain")

    site_df = per_site.rename("third_parties").to_frame()
    if trackers:
        tp_doms = tp.groupby("site")["domain"].apply(set)
        site_df["known_trackers"] = [sum(1 for d in tp_doms.get(s_, set())
                                         if label(d)[1] in TRACKER_CATEGORIES)
                                     for s_ in site_df.index]
        site_df["ad_trackers"] = [sum(1 for d in tp_doms.get(s_, set())
                                      if label(d)[1] == "Advertising")
                                  for s_ in site_df.index]
    site_df.to_csv(out / "third_parties_per_site.csv", index_label="site")

    syncing = set(sync["sender"]) | set(sync["receiver"]) if not sync.empty else set()

    # Which top third parties sync? (the 2016 headline number)
    def top_n_sync(n):
        top = list(prevalence.index[:n])
        k = sum(1 for d in top if d in syncing)
        return k, len(top)

    t50, t100 = top_n_sync(50), top_n_sync(100)

    # How connected are syncing parties? (2016: 85% / 66% of pairs share a cookie)
    cookies_by_party = defaultdict(set)
    for _, e in sync.iterrows():
        key = (e["owner"], e["cookie_name"], e["param"])
        cookies_by_party[e["sender"]].add(key)
        cookies_by_party[e["receiver"]].add(key)
    syncing_ranked = [d for d in prevalence.index if d in syncing]
    link50 = pair_link_probability(syncing_ranked[:50], cookies_by_party)
    link100 = pair_link_probability(syncing_ranked[:100], cookies_by_party)

    # Partner counts and "promiscuous" cookies
    if not sync.empty:
        pairs = (sync.groupby(["sender", "receiver"])
                 .agg(events=("site", "size"), sites=("site", "nunique"))
                 .sort_values("events", ascending=False))
        pairs.to_csv(out / "sync_pairs.csv")
        partners = defaultdict(set)
        for (s, r) in pairs.index:
            partners[s].add(r)
            partners[r].add(s)
        top_partners = sorted(((d, len(p)) for d, p in partners.items()),
                              key=lambda x: -x[1])[:15]
        promisc = (sync.groupby(["owner", "cookie_name", "param"])["receiver"]
                   .nunique().sort_values(ascending=False).head(10))
        sites_with_sync = sync["site"].nunique()
        n_pairs = len(pairs)
    else:
        pd.DataFrame(columns=["sender", "receiver", "events", "sites"]).to_csv(
            out / "sync_pairs.csv", index=False)
        top_partners, promisc, sites_with_sync, n_pairs = [], pd.Series(dtype=int), 0, 0

    tp_requests = len(tp)
    # Count actual requests (not unique web addresses): the same sync URL can
    # be loaded on many different sites, and each load is a separate request.
    sync_requests = (sync["request_id"].dropna().nunique() if not sync.empty else 0)

    # Negative control (Murdoch & Danezis style "victim absent" run):
    # look for Run B's IDs in Run A's traffic. They belong to another browser,
    # so any match is a coincidence = false positive.
    nc_events = None
    if run_b is not None:
        id_b, _ = find_id_cookies(run_b, run_a)
        if not id_b.empty:
            nc = find_sync_events(run_a, id_b, fp)
            nc_events = nc[nc["kind"] == "third_party_sync"] if not nc.empty else nc
            (nc if not nc.empty else pd.DataFrame(columns=EMPTY_EVENTS[:-1])).to_csv(
                out / "negative_control.csv", index=False)
        else:
            nc_events = pd.DataFrame()

    # Information flows (contextual integrity): one row per
    # (sender, recipient, attribute), with the contexts (sites) it happened in.
    if not sync.empty:
        flows = (sync.assign(attribute=sync["owner"] + " ID cookie '" + sync["cookie_name"]
                             + "' [" + sync["param"].astype(str) + "]")
                 .groupby(["sender", "receiver", "attribute"])
                 .agg(events=("site", "size"), sites=("site", "nunique"),
                      site_revealed_share=("site_revealed", "mean"),
                      after_accept_share=("consent_clicked", "mean"),
                      example_sites=("site", lambda x: ", ".join(sorted(set(x))[:5])))
                 .reset_index().sort_values("events", ascending=False))
        flows.insert(2, "subject", "the browser's user")
        flows.round(2).to_csv(out / "flows.csv", index=False)
    else:
        flows = pd.DataFrame()
        pd.DataFrame(columns=["sender", "receiver", "subject", "attribute", "events", "sites",
                              "site_revealed_share", "after_accept_share", "example_sites"]
                     ).to_csv(out / "flows.csv", index=False)

    # ---- write summary ----
    def pct(a, b):
        return f"{(100 * a / b):.0f}%" if b else "n/a"

    b = BASELINE_2016
    L = []
    L.append("# Results summary\n")
    L.append(f"- Sites attempted: {len(visits)}  |  loaded OK: {n_sites}  |  failed: {len(visits) - n_sites}")
    if "consent_clicked" in ok_sites:
        L.append(f"- Cookie banner 'Accept' clicked on: {int(ok_sites['consent_clicked'].sum())} sites")
    L.append(f"- Requests logged: {len(req):,}  (third-party: {tp_requests:,})")
    L.append(f"- Distinct third-party domains: {len(prevalence)}")
    if n_sites:
        L.append(f"- Third parties per site: average {per_site.mean():.1f}, median {per_site.median():.0f}, max {per_site.max()}")
    else:
        L.append("- Third parties per site: n/a (no sites loaded)")
    L.append(f"- ID cookies found: {len(id_df)}" + ("" if run_b else "  (no run B: rule 4 skipped, so this is an overcount)"))
    for reason, k in dropped.items():
        L.append(f"  - dropped, {reason}: {k}")
    L.append(f"- Cookie-sync events (third party to third party): {len(sync)}")
    L.append(f"- Distinct sync relationships (sender to receiver): {n_pairs}")
    L.append(f"- Sites with at least one sync: {sites_with_sync} of {n_sites} ({pct(sites_with_sync, n_sites)})")
    L.append(f"- Third-party requests carrying a synced ID: {sync_requests} of {tp_requests} ({pct(sync_requests, tp_requests)})")
    L.append(f"- First-party ID leaks to third parties: {len(leaks)} events")
    if nc_events is None:
        L.append("- Negative control: n/a (needs --run-b)")
    else:
        L.append(f"- Negative control (Run B's IDs found in Run A's traffic, should be 0): "
                 f"{len(nc_events)} events")
    if trackers:
        known = [d for d in prevalence.index if label(d)[1] in TRACKER_CATEGORIES]
        L.append(f"- Tracker list: {tl_path} ({len(trackers):,} domains)")
        L.append(f"- Third parties on the tracker list: {len(known)} of {len(prevalence)} "
                 f"({pct(len(known), len(prevalence))})")
        if n_sites:
            L.append(f"- Known ad trackers per site (Blacklight-style count): average "
                     f"{site_df['ad_trackers'].mean():.1f}, median {site_df['ad_trackers'].median():.0f}")
        if syncing:
            ks = sum(1 for d in syncing if label(d)[1] in TRACKER_CATEGORIES)
            L.append(f"- Syncing parties that are on the tracker list: {ks} of {len(syncing)}")
    else:
        L.append("- Tracker list: not used (download disconnect_services.json, guide Step 3.4)")
    L.append("")
    L.append("## Information flows (contextual integrity view)\n")
    if not sync.empty:
        rev = int(sync["site_revealed"].sum())
        acc = int(sync["consent_clicked"].sum())
        L.append(f"- Distinct flows (sender -> recipient, attribute): {len(flows)}")
        L.append(f"- Sync events where the recipient could also see which site you were on: "
                 f"{rev} of {len(sync)} ({pct(rev, len(sync))})")
        L.append(f"- Sync events on sites where 'Accept' was clicked: {acc} of {len(sync)} "
                 f"({pct(acc, len(sync))})")
        L.append("- Full list: flows.csv")
    else:
        L.append("- No sync events, so no flows.")
    L.append("")
    L.append("## Comparison with Englehardt & Narayanan (2016)\n")
    L.append("| Measure | 2016 | This study |")
    L.append("|---|---|---|")
    L.append(f"| Top 50 third parties that sync | {b['top50_sync'][0]} of 50 (90%) | {t50[0]} of {t50[1]} ({pct(*t50)}) |")
    L.append(f"| Top 100 third parties that sync | {b['top100_sync'][0]} of 100 (85%) | {t100[0]} of {t100[1]} ({pct(*t100)}) |")
    f50 = f"{link50:.0%}" if link50 is not None else "n/a"
    f100 = f"{link100:.0%}" if link100 is not None else "n/a"
    L.append(f"| Pairs of top-50 syncing parties sharing a cookie | 85% | {f50} |")
    L.append(f"| Pairs of top-100 syncing parties sharing a cookie | 66% | {f100} |")
    avg_tp = f"{per_site.mean():.1f}" if n_sites else "n/a"
    L.append(f"| Average third parties per site | {b['avg_third_parties']} | {avg_tp} |")
    L.append("")
    L.append("2016 sync numbers come from a 100,000-site stateful crawl; the third-party")
    L.append("average comes from their 55,000-site comparison crawl. This study uses far")
    L.append("fewer sites, so treat it as a rough comparison.\n")
    if top_partners:
        L.append("## Most connected syncing parties\n")
        L.append("| Domain | Sync partners | On % of sites |")
        L.append("|---|---|---|")
        for d, k in top_partners:
            L.append(f"| {d} | {k} | {pct(prevalence.get(d, 0), n_sites)} |")
        L.append("")
        L.append("## Most widely shared ID cookies\n")
        L.append("| Owner | Cookie | Shared with (domains) |")
        L.append("|---|---|---|")
        for (owner, cname, param), k in promisc.items():
            name = cname + (f" [{param}]" if param else "")
            L.append(f"| {owner} | {name} | {k} |")
        L.append("")
    L.append("## Top 20 third parties\n")
    L.append("| Domain | % of sites | Syncs? | Category (tracker list) |")
    L.append("|---|---|---|---|")
    for d, k in prevalence.head(20).items():
        cat = label(d)[1] or ("not listed" if trackers else "n/a")
        L.append(f"| {d} | {pct(k, n_sites)} | {'yes' if d in syncing else 'no'} | {cat} |")

    (out / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))

    if not args.no_charts and len(prevalence):
        make_charts(out, prevalence, n_sites, syncing, [
            ("Top 50", 90, 100 * t50[0] / t50[1] if t50[1] else 0),
            ("Top 100", 85, 100 * t100[0] / t100[1] if t100[1] else 0),
        ])
    print(f"\nFiles written to {out}/")


if __name__ == "__main__":
    main()
