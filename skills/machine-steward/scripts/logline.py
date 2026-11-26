"""logline.py: append one time-stamped line to the steward's log. The time comes from the clock, never typed.

Usage: echo "commit 9.0-10.5, CPU 9-50%, queue empty" | python logline.py [LOGFILE]
Default LOGFILE: steward-data/steward.log. Times are UTC with a Z, so they never shift with a time zone.
"""
import os
import sys
import time

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join("steward-data", "steward.log")
text = " ".join(sys.stdin.read().split())
if text:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    line = time.strftime("%m-%d %H:%MZ ", time.gmtime()) + text
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)
