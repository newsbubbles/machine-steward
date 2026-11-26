"""move_folder.py: move a dormant folder to another drive and leave a link at the old path, so every program
that used the old path still works. Only for folders the human said yes to moving.

Usage:
  python move_folder.py SRC DST            dry run: counts files and bytes, changes nothing
  python move_folder.py SRC DST --go       copy, verify, swap in a link; the source is kept as SRC.moved
  python move_folder.py SRC DST --go --remove-source
                                           same, then removes SRC.moved (only with the human's yes for that)

Steps, each one stops the folder if it fails and leaves the source as it was:
  1. copy SRC to DST (links are copied as links, never followed)
  2. compare file count and bytes of DST with SRC; any difference = stop
  3. rename SRC to SRC.moved (fails if a program holds a file open: "source in use", try again later)
  4. make the link: a junction on Windows (no admin needed), a symlink elsewhere; if that fails, rename back
  5. only with --remove-source: delete SRC.moved
Every attempt appends a line to DST's parent folder, move_manifest.jsonl, so the human can see what moved where.
Safe to rerun: a folder that is already a link is skipped, and a copy that is already complete is checked again.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time


def is_link(p):
    try:
        return os.path.islink(p) or bool(getattr(os.lstat(p), "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def tally(root):
    files = size = 0
    stack = [root]
    while stack:
        d = stack.pop()
        with os.scandir(d) as it:
            for e in it:
                if e.is_dir(follow_symlinks=False) and not is_link(e.path):
                    stack.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    files += 1; size += e.stat(follow_symlinks=False).st_size
    return files, size


def copy(src, dst):
    if os.name == "nt":
        rc = subprocess.run(["robocopy", src, dst, "/E", "/COPY:DAT", "/DCOPY:DAT", "/SJ", "/SL", "/R:1", "/W:1",
                             "/NP", "/NFL", "/NDL", "/NJH"], capture_output=True, text=True, errors="replace").returncode
        return rc < 8, f"robocopy rc {rc}"
    shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    return True, "copytree"


def link(src, dst):
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", src, dst], capture_output=True, text=True)
        return r.returncode == 0, r.stderr.strip()
    try:
        os.symlink(dst, src, target_is_directory=True); return True, ""
    except OSError as e:
        return False, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--remove-source", action="store_true")
    ap.add_argument("--why", default="", help="whose yes this is, in their words")
    a = ap.parse_args()
    src, dst = os.path.abspath(a.src), os.path.abspath(a.dst)
    man = os.path.join(os.path.dirname(dst), "move_manifest.jsonl")
    rec = {"src": src, "dst": dst, "t": time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime()), "why": a.why}

    def done(result):
        rec["result"] = result
        print(json.dumps(rec))
        if a.go:
            os.makedirs(os.path.dirname(man), exist_ok=True)
            with open(man, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        return 0 if result.startswith(("moved", "dry", "skip")) else 1

    if is_link(src): return done("skip: already a link")
    if not os.path.isdir(src): return done("skip: no such folder")
    f0, b0 = tally(src); rec.update(files=f0, gib=round(b0 / 2**30, 2))
    free = shutil.disk_usage(os.path.dirname(dst) if os.path.exists(os.path.dirname(dst)) else os.path.splitdrive(dst)[0] + os.sep).free
    rec["dst_free_gib"] = round(free / 2**30, 1)
    if not a.go: return done("dry: nothing changed")
    if free < b0 * 1.05 and not os.path.isdir(dst): return done("STOP: not enough room at the destination")
    ok, how = copy(src, dst)
    f1, b1 = tally(dst) if os.path.isdir(dst) else (0, 0)
    if not ok or (f1, b1) != (f0, b0):
        return done(f"STOP: {how}; copy has {f1} files {b1} B, source {f0} files {b0} B; source untouched")
    old = src + ".moved"
    try:
        os.rename(src, old)
    except OSError as e:
        return done(f"copied, source in use ({e.strerror}); left in place, no link. Rerun later.")
    ok, err = link(src, dst)
    if not ok:
        os.rename(old, src)
        return done("STOP: link failed, source restored: " + err)
    if a.remove_source:
        shutil.rmtree(old, ignore_errors=True)
        return done("moved" if not os.path.exists(old) else "moved; some files of " + old + " were locked, left")
    return done("moved; old copy kept at " + old + " until the human says to remove it")


if __name__ == "__main__":
    sys.exit(main())
