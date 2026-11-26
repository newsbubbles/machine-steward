# The job board: a shared queue for heavy work

When many agents share one machine, each agent sees only its own job. Two GPU jobs on one card both stall.
Four test suites at the same moment make all four slow, and a live process stutters. A job board is the fix. It
gives each kind of resource a few slots, puts gates on heat, CPU, memory, and disk, and keeps a line of
waiting jobs that every agent can see.

The steward usually does **not** own the board's code. If another agent maintains it, file what you find as
proposals for that agent. If no board exists, this is the smallest useful one.

## What it does

- **Slots.** For example, 1 GPU job and 2 CPU jobs machine-wide. A live or real-time process holds a CPU slot
  while it runs.
- **Gates.** A job starts only when all of these are true:
  - the GPU is under its heat line (for example 85 C),
  - CPU use is under its line (for example 80%),
  - free memory or commit is over a floor plus the job's declared memory plus a reserve (for example 6 GB +
    `--mem` + 4 GB),
  - the target disk is over its floor plus the job's declared disk use.
- **A waiting line.** `run --wait 3h` waits for a slot, instead of failing at once. Waiters time out after their
  `--wait`, and the owner puts the job in line again.
- **Declarations.** Each job states its owner (`--as`), its purpose (`--what`), an estimate with a unit
  (`--est 8m`), and its memory and disk in GB (`--mem 2 --disk 1`). The board flags a job that uses 25% more
  than it declared.
- **Priority and force, only on the human's word.** A priority grant has a time limit and names who gave it
  (`--by "<the human> at 14:02: render first"`). `--force` skips the gates. Neither one ever overrides the heat
  limit.
- **Lower priority for the jobs.** Board jobs run at below-normal priority, so the desktop and the live processes
  stay responsive.
- **A status command** shows the machine, every running job with its owner and age, and every waiter with
  "waiting N min". The steward's stall watch reads this.

## The smallest version

You can build it as one file: a lock directory with one file per slot, plus a wrapper.

```
run.py --cpu|--gpu --as OWNER --what TEXT --est 8m --mem 1 [--wait 60m] -- <command ...>
  loop until --wait runs out:
    if the gates are open and a slot file can be created exclusively (O_CREAT|O_EXCL):
        write {pid, owner, what, est, mem, started} into the slot file
        run the command at below-normal priority, pass on its exit code
        remove the slot file (also on error: try/finally)
        exit
    sleep 15 s; write {owner, what, waiting since} into a waiter file, so that status can show it
  exit 75 with the reason (the gate or the slot that stayed shut)
status.py: read the slot files and waiter files; drop any whose pid is dead; print the gates and the line
```

The traps we found:
- **A stale slot file** from a crashed job blocks a slot forever. Check whether its pid is alive and was
  started at the same time. A pid can be reused.
- **Pinning cores.** If the board pins jobs to cores, two jobs that start at the same moment can pick the same
  cores. Allocate the cores under the same lock as the slot.
- **The gate code can crash.** At the memory floor, gate code that allocates (process listing, JSON) can fail
  with MemoryError. Catch that, and treat it as "gate shut", not as a crash of the waiter.
- **A "go" from the status command is not a registration.** An agent that checks the status and then runs
  its job bare is invisible to everyone. Heavy work runs *through* the wrapper.
- **Retry loops.** An agent that reruns a whole suite each time the board refuses it burns CPU while it
  waits, and fills the top-users list. Run the suite once, with `--wait`.
- **The shell on Windows.** `-- bash script.sh` can resolve to WSL bash, which cannot see Windows drive paths.
  Pass the full path of the shell that you mean.
- **Work outside the board** still happens: an IDE's indexer, a browser tab with WebGPU, a test run that an
  agent forgot to wrap. The steward's sampler sees it, and the board does not. Trace it, and ask its owner to
  route it through the board.

## What the steward does with the board

- Read the board's status on every wake. A waiter that has waited 30 minutes or more is a stall: find out why.
  Read its declared `--mem` first. Often the job asks for more than the gate can ever give.
- Alert a job's owner when that job is the top load during a sensitive window (a live set or a demo). Alert
  once per job.
- Never cancel another agent's waiter or job. If a duplicate is clearly a leftover, tell its owner.
- Keep a handoff file of board improvements for its maintainer, with the case and the numbers for each one.
