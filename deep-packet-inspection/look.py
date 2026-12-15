"""For exploring only (Question 2). Shows the targeted visits each filter missed."""
import corpus
import dpi
import experiments

records = corpus.records()
truth = corpus.truth()
censor = experiments.the_censor()

for name, check in dpi.FILTERS.items():
    print("==", name, "filter MISSED these visits to blocked sites:")
    for r, site in zip(records, truth):
        if site in corpus.BLOCKLIST and not check(r, censor):
            print(" id", r["id"], site, "| port", r["port"], "| dns", r["dns"], "| sni", r["sni"])
    print()

print("== keyword filter BLOCKED these innocent visits (one per site):")
seen = set()
for r, site in zip(records, truth):
    if site not in corpus.BLOCKLIST and dpi.keyword_filter(r, censor) and site not in seen:
        seen.add(site)
        page = r["payload"].split("<body>")[1].split("</body>")[0]
        print(" id", r["id"], site, "| page text:", page)

