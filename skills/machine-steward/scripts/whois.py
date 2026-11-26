"""whois.py: trace load to an owner. A process name is not an owner; the chain of parents up to the agent or
app that started it is.

  python whois.py cpu [--seconds 6] [--n 12]   CPU % of the whole machine per process, measured over a window,
                                                with each process's parent chain
  python whois.py mem [--n 15]                 memory by program name (private bytes on Windows, the number that
                                                counts against commit; resident size elsewhere), with counts
  python whois.py new [--hours 3]              processes started in the last N hours, grouped by name and by
                                                the root ancestor (what woke up since things were fine?)
  python whois.py chain PID                    the parent chain of one process, with command lines
  python whois.py find TEXT                    every process whose command line contains TEXT (use it after
                                                stopping a background shell: on Windows its children live on)
  python whois.py commit                       Windows only: where the commit charge sits (process private
                                                bytes, kernel pools, and the rest nobody owns, like shared memory)

Read-only. It never stops anything.
"""
import argparse
import os
import subprocess
import sys
import time

import psutil

NCPU = psutil.cpu_count() or 1


def chain(p, depth=8):
    out = []
    try:
        for a in p.parents()[:depth]:
            out.append(f"{a.name()}({a.pid})")
    except Exception:
        out.append("?")
    return " < ".join(out) or "(no parent: its launcher has exited)"


def cmd_cpu(a):
    ps = list(psutil.process_iter(["name"]))
    for p in ps:
        try: p.cpu_percent(None)
        except Exception: pass
    time.sleep(a.seconds)
    rows = []
    for p in ps:
        try: rows.append((p.cpu_percent(None) / NCPU, p))
        except Exception: pass
    rows.sort(key=lambda r: -r[0])
    print(f"CPU % of the machine over {a.seconds:.0f} s (machine now {psutil.cpu_percent(1):.0f}%)")
    rows = [r for r in rows if r[1].pid != 0 and r[1].info["name"] not in ("System Idle Process", "Idle")]
    for c, p in rows[:a.n]:
        if c < 0.3: break
        print(f"{c:6.1f}  {p.info['name']}({p.pid})  < {chain(p, 5)}")


def private(p):
    mi = p.memory_info()
    return getattr(mi, "private", 0) or mi.rss


def cmd_mem(a):
    g = {}
    for p in psutil.process_iter(["name"]):
        try: b = private(p)
        except Exception: continue
        s, k = g.get(p.info["name"], (0, 0)); g[p.info["name"]] = (s + b, k + 1)
    tot = sum(s for s, _ in g.values())
    print(f"all processes: {tot/2**30:.1f} GB")
    for n, (s, k) in sorted(g.items(), key=lambda x: -x[1][0])[:a.n]:
        print(f"{s/2**30:7.2f} GB  x{k:<3} {n}")


def cmd_new(a):
    since, g = time.time() - a.hours * 3600, {}
    for p in psutil.process_iter(["name", "create_time"]):
        if (p.info.get("create_time") or 0) < since: continue
        try:
            root = (p.parents() or [p])[-1].name()
            b = private(p)
        except Exception:
            root, b = "?", 0
        key = (p.info["name"], root)
        s, k = g.get(key, (0, 0)); g[key] = (s + b, k + 1)
    print(f"started in the last {a.hours} h:")
    for (n, r), (s, k) in sorted(g.items(), key=lambda x: -x[1][0]):
        print(f"{s/2**30:7.2f} GB  x{k:<3} {n:28} root {r}")


def cmd_chain(a):
    try:
        p = psutil.Process(a.pid)
    except psutil.NoSuchProcess:
        print(f"no process {a.pid} (it exited, or the pid came from a shell with its own pid space)"); return
    for q in [p] + p.parents():
        try: cl = " ".join(q.cmdline())[:220]
        except Exception: cl = "?"
        age = (time.time() - q.create_time()) / 60
        print(f"{q.pid:>7} {q.name():24} {age:7.0f} min  {cl}")


def cmd_find(a):
    me = os.getpid()
    for p in psutil.process_iter(["name", "cmdline", "create_time"]):
        cl = " ".join(p.info.get("cmdline") or [])
        if a.text in cl and p.pid != me and "whois.py" not in cl:
            age = (time.time() - (p.info.get("create_time") or time.time())) / 60
            print(f"{p.pid:>7} {p.info['name']:20} {age:6.0f} min  parent: {chain(p, 2)}\n        {cl[:240]}")


def cmd_commit(a):
    if os.name != "nt":
        print("commit accounting is a Windows idea; on Linux read /proc/meminfo (Committed_AS, CommitLimit)"); return
    ctrs = [r"\Memory\Committed Bytes", r"\Memory\Commit Limit", r"\Memory\Pool Paged Bytes",
            r"\Memory\Pool Nonpaged Bytes", r"\Process(_Total)\Private Bytes"]
    ps = ("(Get-Counter -Counter '" + "','".join(ctrs) + "').CounterSamples | "
          "ForEach-Object { '{0}={1}' -f $_.Path, $_.CookedValue }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    v = {}
    for line in out.splitlines():
        if "=" in line:
            k, x = line.rsplit("=", 1)
            for c in ctrs:
                if k.lower().endswith(c.lower().split("\\", 1)[1].lower()):
                    v[c] = float(x) / 2**30
    if len(v) < 5:
        print("counters not readable:\n" + out); return
    used, lim = v[ctrs[0]], v[ctrs[1]]
    procs, pools = v[ctrs[4]], v[ctrs[2]] + v[ctrs[3]]
    print(f"commit {used:.1f} of {lim:.1f} GB, free {lim-used:.1f}")
    print(f"  process private bytes {procs:.1f}   kernel pools {pools:.1f}   rest (shared sections, driver, "
          f"no single owner) {used-procs-pools:.1f}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cpu"); c.add_argument("--seconds", type=float, default=6); c.add_argument("--n", type=int, default=12)
    m = sub.add_parser("mem"); m.add_argument("--n", type=int, default=15)
    n = sub.add_parser("new"); n.add_argument("--hours", type=float, default=3)
    ch = sub.add_parser("chain"); ch.add_argument("pid", type=int)
    f = sub.add_parser("find"); f.add_argument("text")
    sub.add_parser("commit")
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
