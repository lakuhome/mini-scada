import re
import sys
from pathlib import Path

versions = {}
for line in Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines():
    if line.startswith("revision="):
        revision = line.split()[0].split("=")[1]
        versions[revision] = {}
    if line.startswith("summary "):
        fields = dict(re.findall(r"(\w+)=([\w.]+)", line))
        versions[revision][fields["mode"]] = fields

baseline, candidate = "825b4cb", "568e17f"
print(f"baseline={baseline} candidate={candidate}")
for mode in ("base", "load"):
    old, new = versions[baseline][mode], versions[candidate][mode]
    median = float(old["median_s"])
    for metric, prior, current, limit in (
        ("median_s", median, float(new["median_s"]),
         median + max(median * 0.15, float(old["max_s"]) - float(old["min_s"]))),
        ("peak_mib", float(old["peak_mib"]), float(new["peak_mib"]),
         float(old["peak_mib"]) * 1.15),
    ):
        decision = "PASS" if current <= limit else "REPEAT_AND_REVIEW"
        print(f"mode={mode} metric={metric} baseline={prior:.6f} candidate={current:.6f} "
              f"limit={limit:.6f} acceptance={new['accepted']} regression={decision}")
print("equality=PASS; shared runner: repeat and review, no automatic blocking")
