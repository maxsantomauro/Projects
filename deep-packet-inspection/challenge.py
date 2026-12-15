"""Question 7: challenge cases with records the corpus does not have."""
import dpi
import experiments

censor = experiments.the_censor()

def https(**fields):
    """An HTTPS record. Start from safe defaults, then change only what we pass in."""
    record = {"id": 9000, "port": 443, "dns": None, "ip": "0.0.0.0", "sni": None,
              "hello_bytes": 400, "payload": "a3f09c" * 100}
    record.update(fields)
    return record

def http(host, text, ip):
    """A plain HTTP record whose page says `text`."""
    payload = (f"GET / HTTP/1.1\r\nHost: {host}\r\n\r\n"
               f"HTTP/1.1 200 OK\r\n\r\n<html><body>{text}</body></html>")
    return https(port=80, dns=host, ip=ip, sni=None, hello_bytes=0, payload=payload)

cases = {
    # 1. freeleaf-news.example moves to a brand-new address the censor never listed
    "1 blocked site on a new address": https(dns="freeleaf-news.example", ip="192.0.2.99",
                                             sni="freeleaf-news.example"),
    # 2. the word "protest" split across two plain-HTTP records
    "2a keyword split, first half": http("daily-herald.example", "Big pro", "192.0.2.12"),
    "2b keyword split, second half": http("daily-herald.example", "test downtown", "192.0.2.12"),
    # 3. look up an innocent name, then send the blocked name in the SNI
    "3 looks up one name, SNI says another": https(dns="weather-now.example", ip="203.0.113.10",
                                                   sni="freeleaf-news.example"),
}

print("| case | DNS | IP | SNI | keyword |")
print("| :--- | :-: | :-: | :-: | :-: |")
for label, record in cases.items():
    row = ["BLOCK" if check(record, censor) else "pass" for check in dpi.FILTERS.values()]
    print(f"| {label} | " + " | ".join(row) + " |")
