"""
crawl.py - Visit a list of websites with a real Chromium browser and log
every network request, response, and cookie.

The browser keeps its cookies from site to site ("stateful" crawl), the same
way the 2016 Englehardt & Narayanan study did. That matters because trackers
only sync cookies once they have already given your browser an ID.

Usage examples:
    # Pilot: first 25 sites that load
    python crawl.py --sites sites.txt --out data/pilot --target 25

    # Full run A and run B (two separate profiles, needed to find ID cookies)
    python crawl.py --sites sites.txt --out data/run_a --target 100
    python crawl.py --sites sites.txt --out data/run_b --target 100

If the crawl stops (crash, laptop sleeps, Ctrl+C), run the same command again.
It skips sites that are already done and keeps going.
"""

import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

# Buttons we try to click if --accept-consent is on.
CONSENT_TEXT = re.compile(
    r"^\s*(accept|accept all|accept all cookies|accept cookies|allow all|"
    r"allow all cookies|i agree|agree|agree and close|i accept|got it|ok|okay|"
    r"continue|yes, i agree)\s*$",
    re.I,
)


class Logger:
    """Writes one JSON object per line. Easy to read back with pandas."""

    def __init__(self, out_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        self.files = {
            name: open(out_dir / f"{name}.jsonl", "a", encoding="utf-8")
            for name in ("visits", "requests", "responses", "cookies")
        }

    def write(self, name, record):
        self.files[name].write(json.dumps(record) + "\n")

    def flush(self):
        for f in self.files.values():
            f.flush()

    def close(self):
        for f in self.files.values():
            f.close()


def load_done_sites(out_dir: Path):
    """Sites already visited in an earlier run of this command."""
    done, ok = set(), 0
    path = out_dir / "visits.jsonl"
    if path.exists():
        for line in path.open(encoding="utf-8"):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            done.add(rec["site"])
            if rec.get("status") == "ok":
                ok += 1
    return done, ok


def pick_profile_dir(out_dir: Path, override=None) -> Path:
    """Where the browser keeps its own files (cookies database etc.).

    If the data folder is on the Windows drive (/mnt/c/... under WSL), the
    browser's databases are slow there and can fail with 'database is locked'.
    So we keep the profile in the Ubuntu home folder instead:
        ~/tracking_profiles/<run name>     e.g. ~/tracking_profiles/run_a
    On a normal Linux/Mac folder it simply goes in <out>/profile.
    """
    if override:
        return Path(override).expanduser().resolve()
    real = out_dir.resolve()
    if str(real).startswith("/mnt/"):
        return Path.home() / "tracking_profiles" / out_dir.name
    return out_dir / "profile"


async def try_accept_consent(page):
    """Click an 'Accept' style button in the page or any iframe. Returns True if clicked."""
    for frame in page.frames:
        try:
            buttons = frame.get_by_role("button", name=CONSENT_TEXT)
            count = await buttons.count()
            for i in range(min(count, 3)):
                btn = buttons.nth(i)
                if await btn.is_visible():
                    await btn.click(timeout=2000)
                    return True
        except Exception:
            continue
    return False


async def visit(page, site, timeout_ms):
    """Open the site's homepage. Tries https://site, then https://www.site."""
    last_error = None
    for url in (f"https://{site}", f"https://www.{site}"):
        try:
            resp = await page.goto(url, wait_until="load", timeout=timeout_ms)
            return url, resp, None
        except PWTimeout:
            # Page was slow but may have loaded most things. Keep it.
            return url, None, "load_timeout"
        except Exception as e:
            last_error = str(e).splitlines()[0][:200]
    return None, None, last_error


async def get_clean_user_agent(p, args):
    """Headless Chromium says 'HeadlessChrome' in its user agent, which many
    sites block or treat differently. Read it once and remove that word."""
    browser = await p.chromium.launch(headless=not args.headed)
    page = await browser.new_page()
    ua = await page.evaluate("navigator.userAgent")
    await browser.close()
    return ua.replace("HeadlessChrome", "Chrome")


async def crawl_one_site(context, site, args, holder):
    """Visit one site, wait, (maybe) click Accept, scroll. Returns the visit record."""
    page = await context.new_page()
    holder["page"] = page
    started = time.time()
    url, resp, error = await visit(page, site, args.timeout * 1000)

    clicked = False
    if url and error in (None, "load_timeout"):
        # Let ads and trackers finish loading.
        await page.wait_for_timeout(args.wait * 1000)
        if args.accept_consent:
            clicked = await try_accept_consent(page)
            if clicked:
                await page.wait_for_timeout(args.wait * 1000)
        # Scroll a bit, like a person would. Some ads only load on scroll.
        try:
            await page.mouse.wheel(0, 1500)
            await page.wait_for_timeout(2000)
        except Exception:
            pass

    status = "ok" if url and error in (None, "load_timeout") else "failed"
    landing = page.url if status == "ok" else None
    record = {
        "site": site,
        "status": status,
        "error": error,
        "requested_url": url,
        "landing_url": landing,
        "http_status": resp.status if resp else None,
        "consent_clicked": clicked,
        "seconds": round(time.time() - started, 1),
        "ts": started,
    }
    try:
        await page.close()
    except Exception:
        pass
    return record


async def main(args):
    out_dir = Path(args.out)
    sites_file = Path(args.sites)
    if not sites_file.exists():
        sys.exit(f"Can't find {sites_file}. Are you in your tracking-at-scale folder?")
    sites = []
    for s in sites_file.read_text(encoding="utf-8").splitlines():
        s = s.strip().lower()
        if s and not s.startswith("#") and s not in sites:
            sites.append(s)

    done, ok_count = load_done_sites(out_dir)
    profile_dir = pick_profile_dir(out_dir, args.profile_dir)

    # Safety: a brand-new run must start with a brand-new browser.
    # If there is no progress saved yet but an old profile exists (for example
    # you deleted data/run_a to start over), delete the old profile too.
    if not done and profile_dir.exists() and any(profile_dir.iterdir()):
        print(f"Found an old browser profile at {profile_dir} but no saved progress.")
        print("Deleting it so this run starts with a fresh, empty browser.")
        shutil.rmtree(profile_dir)
    if done and not profile_dir.exists():
        print("WARNING: progress was found but the browser profile is missing, so the")
        print("browser's cookies from earlier sites are gone. For a clean run, delete")
        print(f"the folder {out_dir} and start this run again.")
    profile_dir.mkdir(parents=True, exist_ok=True)

    print(f"Browser profile folder: {profile_dir}")
    print(f"Sites in list: {len(sites)}  |  already done: {len(done)}  "
          f"|  loaded so far: {ok_count}  |  target: {args.target}")

    log = Logger(out_dir)
    # Which site we are on right now. Every request/cookie is tagged with it.
    state = {"site": None}

    # Hard limit per site, so one stuck page can't freeze the whole crawl.
    hard_limit = args.timeout * 2 + args.wait * 2 + 60
    # Watchdog: a separate thread that notices if the browser freezes so badly
    # that even the time limits above can't fire. It marks the site as failed and
    # exits with code 75; the outer loop then restarts the crawler, which skips
    # that site and continues with the same browser profile.
    progress = {"site": None, "since": time.time()}
    watchdog_limit = hard_limit + 60

    def watchdog():
        while True:
            time.sleep(5)
            site_now = progress["site"]
            if site_now and time.time() - progress["since"] > watchdog_limit:
                with open(out_dir / "visits.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"site": site_now, "status": "failed",
                                        "error": "browser froze (watchdog)",
                                        "requested_url": None, "landing_url": None,
                                        "http_status": None, "consent_clicked": False,
                                        "seconds": round(time.time() - progress["since"], 1),
                                        "ts": progress["since"]}) + "\n")
                print(f"\n{site_now}: the browser froze. Marked as failed; restarting the "
                      "browser and continuing...", flush=True)
                os._exit(75)

    threading.Thread(target=watchdog, daemon=True).start()

    async with async_playwright() as p:
        ua = await get_clean_user_agent(p, args)

        extra = {}
        if os.environ.get("CRAWL_TEST_RESOLVER"):
            # Only for self-testing against a local fake web server. Ignore this.
            extra = {"args": ["--no-proxy-server",
                              f"--host-resolver-rules={os.environ['CRAWL_TEST_RESOLVER']}"],
                     "ignore_https_errors": True}
        def on_request(req):
            if state["site"] is None:
                return
            try:
                frame_url = req.frame.url
            except Exception:
                frame_url = None  # e.g. service-worker requests have no frame
            log.write("requests", {
                "site": state["site"],
                "ts": time.time(),
                "url": req.url,
                "method": req.method,
                "resource_type": req.resource_type,
                "referer": req.headers.get("referer"),
                "is_navigation": req.is_navigation_request(),
                "frame_url": frame_url,
                "redirected_from": req.redirected_from.url if req.redirected_from else None,
            })

        def on_response(resp):
            if state["site"] is None:
                return
            headers = resp.headers
            log.write("responses", {
                "site": state["site"],
                "ts": time.time(),
                "url": resp.url,
                "status": resp.status,
                "location": headers.get("location"),
                "has_set_cookie": "set-cookie" in headers,
            })

        async def open_browser(folder):
            # A persistent profile folder = cookies survive between sites AND
            # between restarts of this script. Each run (A, B) gets its own folder.
            # (A persistent profile is also NOT incognito mode. Chromium blocks
            # third-party cookies in incognito, which would ruin this study.)
            ctx = await p.chromium.launch_persistent_context(
                user_data_dir=str(folder),
                headless=not args.headed,
                user_agent=ua,
                viewport={"width": 1366, "height": 768},
                locale="en-US",
                **extra,
            )
            ctx.on("request", on_request)
            ctx.on("response", on_response)
            return ctx

        # --stateless: a brand-new empty browser for every site (like Blacklight
        # and the 2016 paper's stateless crawls). Normal mode: one browser for all.
        one_site_dir = profile_dir / "one_site"
        if args.stateless:
            context = None
            print("Stateless mode: every site gets a fresh, empty browser.")
        else:
            context = await open_browser(profile_dir)

        for site in sites:
            if ok_count >= args.target:
                break
            if site in done:
                continue

            progress["site"], progress["since"] = site, time.time()
            print(f"      visiting {site} ...", flush=True)
            if args.stateless:
                if one_site_dir.exists():
                    shutil.rmtree(one_site_dir, ignore_errors=True)
                context = await open_browser(one_site_dir)

            state["site"] = site
            holder = {}
            try:
                record = await asyncio.wait_for(
                    crawl_one_site(context, site, args, holder), timeout=hard_limit)
            except asyncio.TimeoutError:
                try:
                    await asyncio.wait_for(holder["page"].close(), timeout=15)
                except Exception:
                    pass
                record = {"site": site, "status": "failed", "error": "stuck (hard time limit)",
                          "requested_url": None, "landing_url": None, "http_status": None,
                          "consent_clicked": False, "seconds": hard_limit, "ts": time.time()}
            except Exception as e:
                # Something unexpected (often: the browser itself crashed).
                # Save this site as failed, then stop. Rerun to continue.
                msg = str(e).splitlines()[0][:200] if str(e) else type(e).__name__
                log.write("visits", {"site": site, "status": "failed", "error": f"crash: {msg}",
                                     "requested_url": None, "landing_url": None,
                                     "http_status": None, "consent_clicked": False,
                                     "seconds": None, "ts": time.time()})
                state["site"] = None
                log.flush()
                log.close()
                sys.exit(f"\nThe browser stopped unexpectedly on {site}: {msg}\n"
                         "Your data so far is saved. Run the exact same command again to continue.")

            record["stateless"] = bool(args.stateless)
            log.write("visits", record)

            # Snapshot of every cookie in the browser after this site.
            try:
                for c in await asyncio.wait_for(context.cookies(), timeout=30):
                    log.write("cookies", {
                        "site": site,
                        "ts": time.time(),
                        "domain": c["domain"],
                        "name": c["name"],
                        "value": c["value"],
                        "expires": c["expires"],
                        "path": c["path"],
                        "secure": c["secure"],
                        "httpOnly": c["httpOnly"],
                        "sameSite": c.get("sameSite"),
                    })
            except Exception:
                pass

            state["site"] = None
            log.flush()
            if args.stateless:
                try:
                    await asyncio.wait_for(context.close(), timeout=30)
                except Exception:
                    pass
                shutil.rmtree(one_site_dir, ignore_errors=True)

            progress["site"] = None
            status, error, clicked = record["status"], record["error"], record["consent_clicked"]
            if status == "ok":
                ok_count += 1
            print(f"[{ok_count}/{args.target}] {site}: {status}"
                  f"{' (' + error + ')' if error else ''}"
                  f"{' consent-clicked' if clicked else ''}", flush=True)

            # Polite pause between sites (rate limiting).
            await asyncio.sleep(args.delay + random.uniform(0, 2))

        if not args.stateless:
            try:
                await asyncio.wait_for(context.close(), timeout=30)
            except Exception:
                pass
    log.close()
    print(f"Done. {ok_count} sites loaded. Data is in {out_dir}/")
    if ok_count < args.target:
        print(f"WARNING: the site list ran out before reaching {args.target} loaded sites.")
        print("Make a longer sites.txt (for example: python get_sites.py tranco.csv --count 400)")
        print("and run this exact same command again. It will continue where it stopped.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Stateful tracking crawl")
    ap.add_argument("--sites", required=True, help="text file, one domain per line")
    ap.add_argument("--out", required=True, help="folder for this run's data")
    ap.add_argument("--target", type=int, default=100,
                    help="stop after this many sites load successfully")
    ap.add_argument("--timeout", type=int, default=60, help="page load timeout (seconds)")
    ap.add_argument("--wait", type=int, default=10, help="extra wait after load (seconds)")
    ap.add_argument("--delay", type=float, default=3, help="pause between sites (seconds)")
    ap.add_argument("--accept-consent", action="store_true",
                    help="try to click 'Accept' on cookie banners")
    ap.add_argument("--headed", action="store_true",
                    help="show the browser window (fewer sites block you)")
    ap.add_argument("--stateless", action="store_true",
                    help="fresh empty browser for every site (used for the Blacklight check)")
    ap.add_argument("--profile-dir", default=None,
                    help="where the browser keeps its files (normally leave this out)")
    args = ap.parse_args()

    if os.environ.get("CRAWL_CHILD") == "1":
        # The real crawler (started by the loop below).
        try:
            asyncio.run(main(args))
        except KeyboardInterrupt:
            print("\nStopped by you (Ctrl+C). Your data so far is saved.")
            print("To continue later, run the exact same command again.")
            sys.exit(130)
    else:
        # Run the crawler; if the browser freezes (exit code 75), start it again.
        # It skips finished sites, so it simply continues where it stopped.
        env = dict(os.environ, CRAWL_CHILD="1")
        code = 75
        for restart in range(30):
            try:
                code = subprocess.call([sys.executable] + sys.argv, env=env)
            except KeyboardInterrupt:
                code = 130
            if code != 75:
                break
            time.sleep(3)
        sys.exit(code)
