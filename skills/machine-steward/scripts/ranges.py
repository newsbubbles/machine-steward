"""ranges.py: min / max / mean of the sampler's numbers over the last N minutes. The first read of every wake:
it tells you what the hour was like, not only what this second is like.

Usage: python ranges.py [--dir DIR] [--minutes 55]
"""
import argparse
import json
import os
import time


def rows(path, since):
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - 600_000))
        for line in f.read().decode("utf-8", "replace").splitlines()[1:]:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("t", 0) >= since:
                yield r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="steward-data")
    ap.add_argument("--minutes", type=float, default=55)
    a = ap.parse_args()
    rs = list(rows(os.path.join(a.dir, "samples.jsonl"), time.time() - a.minutes * 60))
    if not rs:
        print("no samples in the window (is the sampler running?)"); return
    cols = {"cpu %": lambda r: r.get("cpu"), "commit free GB": lambda r: r.get("commit_free_gb"),
            "RAM avail GB": lambda r: r.get("ram_avail_gb"), "GPU C": lambda r: (r.get("gpu") or {}).get("temp"),
            "GPU util %": lambda r: (r.get("gpu") or {}).get("util")}
    for m in sorted({m for r in rs for m in (r.get("disks") or {})}):
        cols[f"{m} free GiB"] = (lambda mm: lambda r: (r.get("disks") or {}).get(mm))(m)
    print(f"{len(rs)} samples, last {a.minutes:.0f} min")
    for name, get in cols.items():
        v = [x for x in map(get, rs) if isinstance(x, (int, float))]
        if v:
            print(f"  {name:18} min {min(v):7.1f}  max {max(v):7.1f}  mean {sum(v)/len(v):7.1f}  now {v[-1]:7.1f}")
    seen = {}
    for r in rs:
        for pct, n, *_ in r.get("top", [])[:3]:
            seen[n] = seen.get(n, 0) + pct
    if seen:
        tot = len(rs)
        print("  top CPU users (mean % of machine over the window): " +
              ", ".join(f"{n} {s/tot:.1f}" for n, s in sorted(seen.items(), key=lambda x: -x[1])[:5]))


if __name__ == "__main__":
    main()
