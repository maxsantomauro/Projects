"""For exploring only (Question 4). Shows every visit to one innocent site."""
import corpus
import dpi
import experiments

SITE = "weather-now.example"
censor = experiments.the_censor()

for r, site in zip(corpus.records(), corpus.truth()):
    if site == SITE:
        print("id", r["id"], "| port", r["port"], "| dns", r["dns"], "| ip", r["ip"],
            "| sni", r["sni"], "| IP filter blocks it:", dpi.ip_filter(r, censor))

print()
print("Addresses the censor blocks:", sorted(censor.ips))
print("Public DNS says freeleaf-news.example is at:", corpus.resolve("freeleaf-news.example"))
