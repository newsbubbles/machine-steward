# The instruments: intent, contract, and how to build them

Each tool here exists because a steward without it made a specific mistake. You can use the versions in
`scripts/` as they are (Python 3.9+ and `psutil`), or build your own in any language. This file gives what each
tool must do, the inputs and outputs that other tools depend on, and the gotchas we found.

The design rules apply to every tool:

- **Read-only by default.** Only `move_folder.py` changes anything, and only with `--go`.
- **Files, not daemons that talk.** The sampler writes JSON lines, and everything else reads them. If one tool
  dies, the others still work. Any agent can also read the files directly.
- **One-shot watchers.** A watcher exits on its event. An exit is a clean wake signal in any harness. A watcher
  that loops forever is a process that nobody remembers starting.
- **Numbers in the unit of the gates.** Disk space is in GiB (2**30). Memory is in GB of 2**30. Times are UTC
  epoch seconds in the data and `HH:MMZ` in the text.

---

## sampler: the machine's vital signs

**Intent.** One place records what the machine is doing, all the time, so that every question ("was it high
all hour, or only now?", "when did the disk drop?") has data. Before the sampler existed, each agent ran its own
spot check, and none of them saw the trend.

**Contract.**
- `samples.jsonl` gets one line per period (30 s). It has `t`, `cpu`, `ram_avail_gb`, `swap_free_gb`,
  `commit_free_gb` (Windows, else null), `disks` {mount: free GiB}, and `gpu` {temp, util, clock, clock_max,
  vram_gb} (or null). It also has `top`, the top CPU users as [% of machine, name, pid, parent name], and
  `mem_top`, the memory per program name as [GB, name, process count].
- `breaches.jsonl` gets one line when a gate is crossed: `t`, `kind`, `key`, `value`, `text`, `top`.

**Gates (defaults, all configurable):**

| kind | when | why this shape |
|---|---|---|
| `cpu_high` | mean CPU of 80% or more over 10 min | a single sample at 100% means nothing; a sustained mean does |
| `heat_gpu` | the GPU at 92 C or more for 5 min | a laptop GPU spikes on every load; a held temperature is the issue |
| `disk_low` | a disk under its floor (default 10 GiB) | one line per disk; give the system disk a higher floor than the data disks |
| `commit_low` | free commit under 6 GB; fires once, re-arms above 8 | hysteresis: without it, a value that sits on the line fires every sample |
| `mem_hog` | one program name over 8 GB | browsers and app hosts grow slowly; the owner needs to hear it early |
| `stuck` | every sample at 85% or more, with a mean of 95% or more, for 30 min | "pegged with work waiting" is an incident, not a reading |

Each kind (and each key, for example a disk) fires at most once per `cooldown_s` (1 h).

**Build notes.**
- Per-process CPU needs two readings. Keep the process objects between samples (psutil's `cpu_percent(None)`
  returns 0 on the first call). Divide by the core count, so that 100% means the whole machine.
- Leave out the idle pseudo-process (pid 0, "System Idle Process"). Otherwise it is always the top CPU user.
- On Windows, the memory that counts against commit is *private bytes* (`memory_info().private`), not the
  working set.
- Commit on Windows: `GlobalMemoryStatusEx`, where `ullAvailPageFile` is the free commit and
  `ullTotalPageFile` is the commit limit. On Linux, `/proc/meminfo` has `CommitLimit` and `Committed_AS`, but
  these numbers only limit anything with `vm.overcommit_memory=2`. Otherwise, watch `MemAvailable` and free
  swap.
- One `nvidia-smi --query-gpu=... --format=csv,noheader,nounits` call per sample. Hide its console window on
  Windows (creation flag `0x08000000`), or it flashes on the desktop every 30 seconds.
- Run it at **normal** priority. At below-normal priority, a busy machine starved the sampler, and the data
  stopped when it was most needed.
- On Windows, start it with `pythonw` (no console window) as a detached process. Restart it after every reboot
  (a startup task, or your session's first step).
- A pass over about 900 processes takes a few seconds. Keep the period at 30 s or more.

**Extend it with your own breach kinds** for your setup. For example, the original had `set_load` and
`set_offboard` for a live music set (load over 70%, or an unregistered job while the set played), and
`set_dropout` (audio underruns read from the engine's log). The rule for a new kind: it names its suspects
(`top`), it has a cooldown, and it says the number.

---

## watch: the wake signal

**Intent.** Turn "something happened" into "the steward is awake now", without polling. Run it in the
background through whatever your harness offers. It exits, and your harness wakes you.

**Modes.**
- `breaches`: a new breach line (only lines written after the start), filtered by `--kinds`, with a cooldown
  for each kind and key in a state file. It also reports a **stale sampler** (no sample for 3 min). A dead
  sampler that nobody notices is the worst case, because every other alarm goes silent with it.
- `value`: one field of the newest sample, under `--under` or over `--over`. Use `--once-key` plus `--rearm`
  for a level that sits under the line: it wakes once, then waits until the value comes back up.
- `cmd`: run a command every N seconds and wake on a regex. Point it at the job board's status to wake when a
  job has waited 30 minutes.

**Build notes.**
- Read the end of the samples file (seek to the last few KB), not the whole file. It grows by about 3 MB a day.
- The window is 55 minutes. A wake inside the harness's cache window (often an hour) is cheap. "quiet 55 min" is
  a normal result. Log it and start the watcher again.
- Keep the breach watcher and a low-memory alarm as **separate** watchers. One watcher had a grace period to
  stop repeat wakes, and the grace period hid a real dip.
- Each threshold needs a cooldown or a once-per-line state. Without one, a level that stays low wakes you
  every cycle, and you learn to ignore the wake.
- Lower your own wake lines as the baseline changes, and leave a dated comment with each change. The original
  watcher's commit line went 8, 6, 4, 5, 3, 1.5 GB over two weeks, as idle sessions piled up and the human was
  told. Each comment says why.

---

## ranges: the hour in five lines

**Intent.** The first read of every wake. "CPU 9 to 50%, mean 22" tells you more than "CPU 31% now". The
logged line comes straight from it.

**Contract.** For the last N minutes, it gives the min, max, mean, and now of CPU, free commit, available RAM,
GPU temperature and use, and each disk, plus the mean CPU share of the top users over the window.

**Build notes.** Read the tail of the samples file (about 600 KB for an hour at 30 s) and skip the first,
partial line.

---

## whois: from a process to an owner

**Intent.** Every alert needs an owner and evidence. The process name is never enough.

**Modes.**
- `cpu`: measures over a window of seconds, not one instant, and shows each process with its parent chain.
- `mem`: memory per program name with counts ("python.exe x364, 17 GB" tells you that leftovers have piled up).
- `new --hours N`: what started since things were fine, grouped by the root ancestor.
- `chain PID`: the full chain, with command lines and ages. Use it as the evidence in your message.
- `find TEXT`: processes whose command line contains TEXT. After you stop a background shell on Windows, its
  children (job waiters, test runs, servers) keep running. Find them by a piece of their command line.
- `commit` (Windows): splits the commit charge into process private bytes, kernel pools, and the rest. The rest
  (shared sections, drivers) belongs to no process. On the original machine it was 18 to 20 GB of 98 GB.
  Without this split, a steward blames the biggest process for memory that it does not hold.

**Build notes.** `p.parents()` stops where a parent has exited. Report that as "its launcher has exited". It is
a fact about the process tree, not proof that the process is an orphan. Shells such as Git Bash have their own
pid space, so `$$` there is not a Windows pid.

---

## dsize: where the disk went

**Intent.** "D: dropped 16 GiB today" needs a folder and an owner within minutes, not an afternoon of `du`.

**Contract.** `dsize.py ROOT --days 1` sizes every top-level folder, biggest first, with the bytes written in
the last N days.

**Build notes.**
- Never follow links or junctions. A moved folder with a link left behind would count twice, and a junction
  loop never ends.
- On Windows, `robocopy <dir> NULL /L /S /BYTES /NFL /NDL /NJH /XJ` counts the bytes of one folder fast.
  It lists the files and copies nothing. All of a 1 TB disk took about 45 s, while Git Bash `find` did not
  finish in 10 minutes. Its `/MAXAGE` filter gave unreliable "recent" totals for us. That is why `dsize.py`
  computes the recent column itself from mtimes.
- Look for the usual growers first: the pagefile, the agents' transcript folders, package caches (uv, pip,
  Hugging Face), render intermediates, and backup copies.

---

## move_folder: free space without deleting

**Intent.** A human says "yes, move the old folders to the big drive". The move must be safe to repeat, must
never lose a file, and must leave every old path working.

**Contract.** A dry run by default. `--go` copies the folder, compares the file count and the bytes, renames the
source, makes a link at the old path, and keeps the renamed source. `--remove-source` deletes the renamed
source; it needs its own yes from the human. Each attempt goes into `move_manifest.jsonl` beside the
destination. Record whose yes it was with `--why`.

**Build notes.**
- If the rename fails, the folder is in use (a program holds a file open). That is a normal result: "copied,
  source in use, try again later". Retry the move on each wake. In practice, some folders stay held for days by a
  long-lived process. Tell the human which folders are held, and do not stop the process that holds them.
- On Windows, a junction (`mklink /J`) needs no admin rights and works for local drives. On other systems, use a
  symlink.
- If the link fails, rename the source back at once. The old path must never be missing.
- Check the free space at the destination before you copy.

---

## logline: the steward's memory between wakes

**Intent.** One line for each wake, with the hour's ranges, what you told whom, and what you did. Your next
session reads it, and so does the human when they ask "what happened last night?".

**Build notes.** Take the time from the clock, never from your own text. Agents that typed times wrote them
wrong by an hour or a day. Use UTC with a `Z`. If the human lives in another time zone, quote times in their
clock or as durations ("in 10 minutes").

---

## Tools worth building for your own setup

- **A presence check for the human's channel**: when did they last see a notification? (See SKILL.md, "Telling
  people".)
- **A stall watch** on the job board: `watch.py cmd --run "<board status>" --until "waiting ([3-9][0-9]|[0-9]{3,}) min"`.
- **A daily disk line per owner**: bytes written per project folder each day, posted once in the morning.
- **A handoff file** for the job board's maintainer. If the board's code belongs to another agent, write what
  you found as a proposal for them. Do not edit their code.
