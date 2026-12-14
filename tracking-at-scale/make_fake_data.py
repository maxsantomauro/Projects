"""
make_fake_data.py - Build a tiny fake crawl with KNOWN cookie syncs, so you can
check analyze.py works before (or without) running a real crawl.

    python make_fake_data.py
    python analyze.py --run-a data/fake_a --run-b data/fake_b --out results_fake

Expected result: adnet.com and dsp.io sync (request URL + redirect),
ssp.net receives an ID through the Referer, and cdn-static.com does NOT sync.
Two decoy cookies must NOT count as IDs: a session cookie, and a
'pref' cookie that is the same in both runs.

It also writes data/fake_trackers.json, a tiny tracker list in the same
format as Disconnect's list: adnet.com and dsp.io are "Advertising", ssp.net
is not listed, cdn-static.com is "Content".
"""

import json
import random
import string
import time
from pathlib import Path

SITES = [f"news{i}.com" for i in range(1, 11)]


def rand_id(n=20):
    return "".join(random.choices(string.ascii_letters + string.digits, k=n))


def build(folder, seed):
    random.seed(seed)
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    now = time.time()
    year = now + 365 * 24 * 3600
    adnet_id, dsp_id = rand_id(), rand_id()
    files = {n: open(out / f"{n}.jsonl", "w") for n in ("visits", "requests", "responses", "cookies")}

    def w(name, rec):
        files[name].write(json.dumps(rec) + "\n")

    for site in SITES:
        w("visits", {"site": site, "status": "ok", "error": None,
                     "requested_url": f"https://{site}", "landing_url": f"https://www.{site}/",
                     "http_status": 200, "consent_clicked": False, "seconds": 5, "ts": now})
        reqs = [
            (f"https://www.{site}/", None),
            (f"https://cdn-static.com/lib.js", f"https://www.{site}/"),
            (f"https://pixel.adnet.com/px?r=1", f"https://www.{site}/"),
            # adnet passes ITS user ID to dsp.io in the URL
            (f"https://match.dsp.io/sync?partner=adnet&puid={adnet_id}", f"https://www.{site}/"),
            # page at adnet with ID in its URL loads ssp.net -> ID leaks via Referer
            (f"https://ssp.net/bid", f"https://pixel.adnet.com/frame?u={adnet_id}"),
        ]
        for url, ref in reqs:
            w("requests", {"site": site, "ts": now, "url": url, "method": "GET",
                           "resource_type": "script", "referer": ref, "is_navigation": False,
                           "frame_url": None, "redirected_from": None})
            w("responses", {"site": site, "ts": now, "url": url, "status": 200,
                            "location": None, "has_set_cookie": False})
        # dsp.io redirects back to adnet with ITS ID (URL-encoded) in Location
        w("responses", {"site": site, "ts": now, "url": "https://match.dsp.io/sync",
                        "status": 302,
                        "location": f"https://pixel.adnet.com/back?dsp_uid%3D{dsp_id}",
                        "has_set_cookie": True})
        cookies = [
            (".adnet.com", "uid", f"v=2&id={adnet_id}", year),
            (".dsp.io", "u", dsp_id, year),
            (".adnet.com", "sess", rand_id(), -1),                 # session cookie -> not an ID
            (".cdn-static.com", "pref", "en-US-default-theme", year),  # same in both runs -> not an ID
        ]
        for dom, name, val, exp in cookies:
            w("cookies", {"site": site, "ts": now, "domain": dom, "name": name, "value": val,
                          "expires": exp, "path": "/", "secure": True, "httpOnly": False,
                          "sameSite": "None"})
    for f in files.values():
        f.close()


if __name__ == "__main__":
    build("data/fake_a", 1)
    build("data/fake_b", 2)
    fake_list = {"license": "test data", "categories": {
        "Advertising": [{"AdNet": {"https://adnet.com/": ["adnet.com"]}},
                        {"DSP": {"https://dsp.io/": ["dsp.io"]}}],
        "Content": [{"CDN Static": {"https://cdn-static.com/": ["cdn-static.com"]}}]}}
    Path("data/fake_trackers.json").write_text(json.dumps(fake_list, indent=1), encoding="utf-8")
    print("Fake runs written to data/fake_a and data/fake_b")
    print("Fake tracker list written to data/fake_trackers.json")
