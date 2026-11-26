"""sampler.py: the steward's instrument. Writes one JSON line per period with the machine's vital signs, and a
breach line when a gate is crossed. Every other tool reads these two files, so keep this one running.

Usage:
  python sampler.py [--dir DIR] [--period 30] [--config steward.json] [--once]

Files (in DIR, default ./steward-data):
  samples.jsonl   {"t", "cpu", "ram_avail_gb", "swap_free_gb", "commit_free_gb", "disks": {mount: free GiB},
                   "gpu": {"temp", "util", "clock", "clock_max", "vram_gb"} or null,
                   "top": [[pct_of_machine, name, pid, parent_name], ...], "mem_top": [[gb, name, count], ...]}
  breaches.jsonl  {"t", "kind", "value", "text", "top"}   kinds: cpu_high, heat_gpu, disk_low, commit_low,
                   mem_hog, stuck (see CONFIG below)

Needs psutil. GPU numbers come from nvidia-smi when it is on PATH. One nvidia-smi call per sample, nothing else
heavy: it averages about 1% of the machine. One pass over ~900 processes takes a few seconds, so keep
the period at 30 s or more. Run it at normal priority (below normal starved it on a busy machine).
Free disk is GiB (2**30), the unit most job queues use; never mix it with decimal GB in one report.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

import psutil

CONFIG = {
    "cpu_high": 80.0, "cpu_high_s": 600,        # mean CPU over 10 min
    "heat_gpu": 92.0, "heat_gpu_s": 300,        # GPU temperature held 5 min
    "disk_floor_gib": {},                       # {"C:\\": 10, "/": 10}; empty = 10 GiB on every fixed disk
    "commit_low_gb": 6.0, "commit_rearm_gb": 8.0,   # fires once, re-arms only above the re-arm line
    "mem_hog_gb": 8.0,                          # one program name (all its processes) over this
    "stuck_cpu": 85.0, "stuck_mean": 95.0, "stuck_s": 1800,   # pegged: every sample >= 85, mean >= 95, 30 min
    "cooldown_s": 3600,                         # at most one breach per kind (and key) per hour
}
NCPU = psutil.cpu_count() or 1


def commit_free_gb():
    """Windows commit headroom (commit limit minus commit charge). When it reaches 0, programs fail to allocate,
    even with free RAM. Other systems: None (watch ram_avail_gb + swap_free_gb there)."""
    if os.name != "nt":
        return None
    import ctypes

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS(); m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPageFile / 2**30, 2)


def gpu():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=temperature.gpu,utilization.gpu,clocks.sm,clocks.max.sm,memory.used",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                             creationflags=0x08000000 if os.name == "nt" else 0).stdout.splitlines()[0]
        t, u, c, cm, v = [x.strip() for x in out.split(",")]
        num = lambda x: float(x) if x.replace(".", "", 1).isdigit() else None
        return {"temp": num(t), "util": num(u), "clock": num(c), "clock_max": num(cm),
                "vram_gb": round(num(v) / 1024, 2) if num(v) is not None else None}
    except Exception:
        return None


def disks():
    out = {}
    for p in psutil.disk_partitions(all=False):
        if "cdrom" in p.opts or not p.fstype:
            continue
        try:
            out[p.mountpoint] = round(shutil.disk_usage(p.mountpoint).free / 2**30, 1)
        except OSError:
            pass
    return out


_procs = {}


def processes():
    """CPU % of the whole machine per process since the last call, and memory per program name."""
    seen, rows, mem = {}, [], {}
    for p in psutil.process_iter(["name"]):
        key = (p.pid, p.info.get("name"))
        proc = _procs.get(key, p)
        seen[key] = proc
        try:
            c = proc.cpu_percent(None) / NCPU   # first call per process primes it and returns 0
            mi = proc.memory_info()
            b = getattr(mi, "private", 0) or mi.rss   # Windows private bytes count against commit; rss elsewhere
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        n = p.info.get("name") or "?"
        s, k = mem.get(n, (0, 0)); mem[n] = (s + b, k + 1)
        if c >= 0.5 and p.pid != 0 and n not in ("System Idle Process", "Idle", "idle"):
            rows.append((c, n, p.pid, proc))
    _procs.clear(); _procs.update(seen)
    rows.sort(key=lambda r: -r[0])
    top = []
    for c, n, pid, proc in rows[:6]:
        try:
            par = proc.parent(); pn = par.name() if par else ""
        except Exception:
            pn = ""
        top.append([round(c, 1), n, pid, pn])
    mem_top = sorted(([round(b / 2**30, 2), n, k] for n, (b, k) in mem.items()), key=lambda r: -r[0])[:8]
    return top, mem_top


class Gates:
    def __init__(self, cfg, path):
        self.cfg, self.path = cfg, path
        self.hist = []          # (t, cpu, gpu_temp)
        self.last = {}          # kind/key -> t of last breach
        self.armed = {}         # once-and-rearm gates
        self.peg = None

    def fire(self, t, kind, value, text, top, key=""):
        k = kind + ":" + key
        if t - self.last.get(k, 0) < self.cfg["cooldown_s"]:
            return
        self.last[k] = t
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": round(t, 1), "kind": kind, "key": key, "value": value, "text": text,
                                "top": top[:4]}) + "\n")

    def check(self, s):
        c, t = self.cfg, s["t"]
        g = (s.get("gpu") or {}).get("temp")
        self.hist.append((t, s["cpu"], g))
        self.hist = [h for h in self.hist if t - h[0] <= max(c["cpu_high_s"], c["heat_gpu_s"]) + 60]
        win = [h[1] for h in self.hist if t - h[0] <= c["cpu_high_s"]]
        if self.hist and t - self.hist[0][0] >= c["cpu_high_s"] - 60 and sum(win) / len(win) >= c["cpu_high"]:
            self.fire(t, "cpu_high", round(sum(win) / len(win), 1), f"CPU mean {sum(win)/len(win):.0f}% for "
                      f"{c['cpu_high_s']//60} min", s["top"])
        gw = [h[2] for h in self.hist if t - h[0] <= c["heat_gpu_s"] and h[2] is not None]
        if gw and t - self.hist[0][0] >= c["heat_gpu_s"] - 60 and min(gw) >= c["heat_gpu"]:
            self.fire(t, "heat_gpu", min(gw), f"GPU at {min(gw):.0f} C or more for {c['heat_gpu_s']//60} min",
                      s["top"])
        floors = c["disk_floor_gib"]
        for m, free in s["disks"].items():
            fl = floors.get(m, 10.0 if not floors else None)
            if fl is not None and free < fl:
                self.fire(t, "disk_low", free, f"{m} {free} GiB free, floor {fl}", s["top"], key=m)
        cf = s.get("commit_free_gb")
        if cf is not None:
            if cf < c["commit_low_gb"] and self.armed.get("commit", True):
                self.armed["commit"] = False
                holders = ", ".join(f"{n} {gb} GB" for gb, n, _ in s["mem_top"][:4])
                self.fire(t, "commit_low", cf, f"commit free {cf} GB; biggest: {holders}", s["top"])
            elif cf > c["commit_rearm_gb"]:
                self.armed["commit"] = True
        for gb, n, k in s["mem_top"]:
            if gb >= c["mem_hog_gb"] and n.lower() not in ("system", "memory compression", "registry"):
                self.fire(t, "mem_hog", gb, f"{n} x{k} holds {gb} GB", s["top"], key=n)
        if s["cpu"] >= c["stuck_cpu"]:
            p = self.peg or [t, 0.0, 0]
            p[1] += s["cpu"]; p[2] += 1; self.peg = p
            if t - p[0] >= c["stuck_s"] and p[1] / p[2] >= c["stuck_mean"]:
                cause = "; ".join(f"{n} {pct}%" for pct, n, _, _ in s["top"][:3])
                self.fire(t, "stuck", round(p[1] / p[2], 1), f"CPU pegged {(t-p[0])/60:.0f} min: {cause}", s["top"])
        else:
            self.peg = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="steward-data")
    ap.add_argument("--period", type=float, default=30)
    ap.add_argument("--config")
    ap.add_argument("--once", action="store_true", help="print one sample and exit (for a first look)")
    a = ap.parse_args()
    cfg = dict(CONFIG)
    if a.config:
        cfg.update(json.load(open(a.config, encoding="utf-8")))
    os.makedirs(a.dir, exist_ok=True)
    out = os.path.join(a.dir, "samples.jsonl")
    gates = Gates(cfg, os.path.join(a.dir, "breaches.jsonl"))
    psutil.cpu_percent(None); processes()
    time.sleep(2 if a.once else min(a.period, 5))
    while True:
        t0 = time.time()
        vm, sw = psutil.virtual_memory(), psutil.swap_memory()
        top, mem_top = processes()
        s = {"t": round(t0, 1), "cpu": round(psutil.cpu_percent(None), 1),
             "ram_avail_gb": round(vm.available / 2**30, 2), "swap_free_gb": round(sw.free / 2**30, 2),
             "commit_free_gb": commit_free_gb(), "disks": disks(), "gpu": gpu(),
             "top": top, "mem_top": mem_top}
        if a.once:
            print(json.dumps(s, indent=1)); return
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(s) + "\n")
        gates.check(s)
        time.sleep(max(1.0, a.period - (time.time() - t0)))


if __name__ == "__main__":
    sys.exit(main())
