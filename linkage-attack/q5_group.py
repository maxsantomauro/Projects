"""Answer 5: one group from the level 1, k = 2 release whose records all
share a diagnosis."""

from collections import defaultdict
import attack, data

QI = ("zip", "dob", "sex")

release = [attack.generalize(r, 1) for r in data.hospital()]
release = attack.suppress(release, QI, 2)  # the level 1, k = 2

groups = defaultdict(list)

for r in release:
    groups[attack.key(r, QI)].append(r["diagnosis"])

same = [(k, d) for k, d in groups.items() if len(set(d)) == 1]

same.sort(key=lambda kd: -len(kd[1]))  # biggest group first

k, d = same[0]

print(f"{len(same)} groups ({sum(len(x) for _, x in same)} patients) share one diagnosis")
print(f"example group {k}: {len(d)} patients, all {d[0]}")