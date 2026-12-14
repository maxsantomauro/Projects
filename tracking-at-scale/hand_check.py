"""
hand_check.py - Pick random cookie-sync events for you to check by hand.

    python hand_check.py results            (picks 10)
    python hand_check.py results --n 15

For each event it shows who sent the ID, who got it, the ID itself, and the
web address with the ID marked like >>>this<<<. It also saves the same rows to
results/hand_check.csv with an empty "verdict" column for you to fill in
(Real sync / Accidental / Not sure). If hand_check.csv already has verdicts,
it stops instead of erasing them (add --force to replace the file anyway).
"""

import argparse
import random
from pathlib import Path

import pandas as pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results_folder")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1, help="change to get a different random pick")
    ap.add_argument("--force", action="store_true", help="replace hand_check.csv even if it has verdicts")
    args = ap.parse_args()

    folder = Path(args.results_folder)
    old = folder / "hand_check.csv"
    if old.exists() and not args.force and pd.read_csv(old)["verdict"].notna().any():
        raise SystemExit(f"{old} already has verdicts, so it was not changed. Add --force to replace it.")
    ev_path, id_path = folder / "sync_events.csv", folder / "id_cookies.csv"
    if not ev_path.exists():
        raise SystemExit(f"No sync_events.csv in {folder}. Run analyze.py first.")
    ev = pd.read_csv(ev_path)
    ids = pd.read_csv(id_path) if id_path.exists() else pd.DataFrame()
    ev = ev[ev["kind"] == "third_party_sync"]
    if ev.empty:
        raise SystemExit("No third-party sync events to check.")

    # Try to pick events from different senders so the check is varied.
    rng = random.Random(args.seed)
    rows, used = [], set()
    shuffled = ev.sample(frac=1, random_state=args.seed)
    for _, r in shuffled.iterrows():
        if r["sender"] not in used:
            rows.append(r)
            used.add(r["sender"])
        if len(rows) >= args.n:
            break
    if len(rows) < args.n:  # not enough different senders: fill up with any
        rest = [r for _, r in shuffled.iterrows() if not any(r.equals(x) for x in rows)]
        rows += rest[: args.n - len(rows)]

    out = []
    for i, r in enumerate(rows, start=1):
        match = ids[(ids["owner"] == r["owner"]) & (ids["cookie_name"] == r["cookie_name"])
                    & (ids["param"].astype(str) == str(r["param"]))] if not ids.empty else ids
        value = str(match.iloc[0]["value"]) if len(match) else ""
        url = str(r["url"])
        evidence = str(r.get("evidence", url))
        shown = evidence.replace(value, f">>>{value}<<<") if value and value in evidence else evidence
        print(f"#{i}  {r['sender']}  ->  {r['receiver']}   (on {r['site']}, found in {r['found_in']})")
        print(f"    ID: {value}  (cookie '{r['cookie_name']}' from {r['owner']})")
        if r["found_in"] == "referer":
            print(f"    Request went to: {url}")
            print(f"    ID was in the page that asked (referer): {shown}\n")
        else:
            print(f"    URL: {shown}\n")
        out.append({"number": i, "site": r["site"], "sender": r["sender"],
                    "receiver": r["receiver"], "found_in": r["found_in"], "id_value": value,
                    "url": url, "evidence": evidence, "verdict": "", "note": ""})

    pd.DataFrame(out).to_csv(folder / "hand_check.csv", index=False)
    print(f"Saved to {folder / 'hand_check.csv'}. Open it in VS Code (not Excel) and fill in 'verdict'.")


if __name__ == "__main__":
    main()
