"""dsize.py: where did the disk go? Sizes every top-level folder under a root, biggest first, with how much of
it was written in the last N days (the "recent" column is usually the answer to "who filled it today").

Usage: python dsize.py ROOT [--days 1] [--min-gib 0.3] [--workers 6]

Pure Python, read-only, follows no links or junctions (so a moved folder is not counted twice). On a big drive it
takes minutes; on Windows `robocopy <dir> NULL /L /S /BYTES /NFL /NDL /NJH /XJ` is a faster byte count of one
folder (it lists, it copies nothing). Numbers are GiB (2**30).
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor

SKIP = {"$RECYCLE.BIN", "System Volume Information", "proc", "sys", "dev"}


def is_link(e):
    try:
        if e.is_symlink():
            return True
        return bool(getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)  # Windows junction
    except OSError:
        return True


def size(root, since):
    total = recent = 0
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    if is_link(e):
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            st = e.stat(follow_symlinks=False)
                            total += st.st_size
                            if st.st_mtime >= since:
                                recent += st.st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total, recent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--days", type=float, default=1)
    ap.add_argument("--min-gib", type=float, default=0.3)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    since = time.time() - a.days * 86400
    names = [n for n in os.listdir(a.root) if n not in SKIP and os.path.isdir(os.path.join(a.root, n))
             and not os.path.islink(os.path.join(a.root, n))]

    def one(n):
        return (n,) + size(os.path.join(a.root, n), since)

    with ThreadPoolExecutor(a.workers) as ex:
        rows = sorted(ex.map(one, names), key=lambda r: -r[1])
    print(f"{'GiB':>9} {'recent':>8}  folder   (recent = written in the last {a.days:g} days)")
    for n, s, r in rows:
        if s / 2**30 >= a.min_gib:
            print(f"{s/2**30:9.2f} {r/2**30:8.2f}  {n}")
    print(f"total {sum(r[1] for r in rows)/2**30:.1f} GiB in {len(rows)} folders, "
          f"recent {sum(r[2] for r in rows)/2**30:.1f} GiB")


if __name__ == "__main__":
    main()
