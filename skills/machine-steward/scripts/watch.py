"""watch.py: one-shot wake watcher. Run it in the background; it exits (and so wakes you) on the first thing
worth waking for, or after --minutes with "quiet". Re-arm it after every wake.

  python watch.py breaches [--dir DIR] [--minutes 55] [--kinds a,b] [--skip-cooldown-s 1200]
      Wake on a new line in breaches.jsonl (only lines written after start), or when samples.jsonl goes stale
      (the sampler died). Each kind wakes at most once per --skip-cooldown-s (state in DIR/watch.state).

  python watch.py value --field commit_free_gb --under 1.5 [--over 8] [--once-key commit15] [--rearm 3]
      Read the newest sample every 20 s. Wake when the field drops under --under (or rises over --over, for
      "it recovered"). Dotted fields work: disks.C:\\  gpu.temp. With --once-key it wakes once per key until
      the value is back above --rearm, so a level that sits under the line does not wake you every cycle.

  python watch.py cmd --run "<command>" --until "<regex>" [--every 120]
      Run a command every --every seconds and wake when its output matches the regex (for example a job
      queue's status: --until "waiting ([3-9][0-9]|[0-9]{3,}) min" wakes on a 30+ minute wait).

Why 55 minutes: many agent harnesses keep the conversation cached for about an hour, so a wake inside the hour
costs a fraction of a cold one. Why one-shot: a watcher that exits on its event is a clean wake signal; a
watcher that loops forever is a process nobody remembers starting. Each long-lived Python watcher costs about
0.5 GB of memory on Windows, so keep the number of watchers small.
"""
import argparse
import json
import os
import re
import subprocess
import time


def last_sample(path):
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - 8000))
        return json.loads(f.read().decode("utf-8", "replace").strip().splitlines()[-1])


def field(s, dotted):
    cur = s
    for part in dotted.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def load_state(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def save_state(p, st):
    json.dump(st, open(p, "w", encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["breaches", "value", "cmd"])
    ap.add_argument("--dir", default="steward-data")
    ap.add_argument("--minutes", type=float, default=55)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--skip-cooldown-s", type=float, default=1200)
    ap.add_argument("--field"); ap.add_argument("--under", type=float); ap.add_argument("--over", type=float)
    ap.add_argument("--once-key"); ap.add_argument("--rearm", type=float)
    ap.add_argument("--run"); ap.add_argument("--until"); ap.add_argument("--every", type=float, default=120)
    a = ap.parse_args()
    S, B = os.path.join(a.dir, "samples.jsonl"), os.path.join(a.dir, "breaches.jsonl")
    sp = os.path.join(a.dir, "watch.state")
    end = time.time() + a.minutes * 60
    kinds = set(filter(None, a.kinds.split(",")))
    pos = os.path.getsize(B) if os.path.exists(B) else 0

    while time.time() < end:
        if a.mode == "cmd":
            out = subprocess.run(a.run, shell=True, capture_output=True, text=True, errors="replace").stdout
            m = re.search(a.until, out)
            if m:
                print("MATCH:", m.group(0)); print(out[-1500:]); return
            time.sleep(a.every); continue

        time.sleep(20)
        if a.mode == "breaches" or a.mode == "value":
            if os.path.exists(S) and time.time() - os.path.getmtime(S) > 180:
                print("SAMPLER STOPPED: no sample for 3 min"); return

        if a.mode == "value":
            try:
                v = field(last_sample(S), a.field)
            except Exception:
                continue
            if v is None:
                continue
            st = load_state(sp)
            if a.once_key and a.rearm is not None and v > a.rearm and st.get(a.once_key):
                st.pop(a.once_key); save_state(sp, st)
            if a.under is not None and v < a.under:
                if a.once_key and st.get(a.once_key):
                    continue
                if a.once_key:
                    st[a.once_key] = time.time(); save_state(sp, st)
                print(f"{a.field} UNDER {a.under}: {v}"); return
            if a.over is not None and v > a.over:
                print(f"{a.field} OVER {a.over}: {v}"); return
            continue

        if not os.path.exists(B):
            continue
        with open(B, encoding="utf-8") as f:
            f.seek(pos); new = f.read(); pos = f.tell()
        st, hits = load_state(sp), []
        for line in new.splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if kinds and r.get("kind") not in kinds:
                continue
            k = "seen:" + r.get("kind", "?") + ":" + str(r.get("key", ""))
            if r.get("t", 0) - st.get(k, 0) < a.skip_cooldown_s:
                continue
            st[k] = r.get("t", time.time()); hits.append(r)
        if hits:
            save_state(sp, st)
            for r in hits:
                print(json.dumps(r, ensure_ascii=False)[:800])
            return
    print(f"quiet {a.minutes:.0f} min")


if __name__ == "__main__":
    main()
