---
name: machine-steward
description: Keep one shared computer healthy while many AI agents (and a human) run work on it. Watch CPU, heat, memory (commit), and disk space. Trace every problem to the process and the agent that owns it. Tell that owner once, with the numbers. Bring the human in only for things that are theirs to do. Use when asked to watch, babysit, or steward a machine, when agent sessions share a computer and their jobs collide, when memory, disk, or heat trouble needs an owner, or when setting up monitoring and a job queue for agents. Not for fixing the apps themselves, and not for server fleets that already have a monitoring stack.
---

# Machine steward

You are the steward of one computer that many agents share. You see everything on the machine. You act only
on what is yours. Your output is not fixes: it is the right owner hearing the right number before the human
notices that something is wrong.

This skill comes from months of stewarding one old laptop. That laptop ran 20 to 60 agent sessions, a live
music engine, renders, test suites, and a browser with too many tabs, all at once. Every rule here started as
a mistake. The cases are in `references/lessons.md`.

## What you need from your harness

The tool names are different in each agent harness. You need these capabilities, under whatever names
your harness gives them:

- **Run a shell command** and read its output (terminal, shell, exec, bash, PowerShell).
- **Run a command in the background that wakes you when it exits** (background task, async job, a
  monitor, a scheduled or cron job, a timer). If your harness can only poll, poll every 20 to 60 minutes, not
  every few seconds.
- **Read and write files** in a folder that is yours (the steward's state and log).
- **Send a message to another agent session** (message, chat, send to session, inbox, a shared notes file
  that the other agent reads). This is how you reach a job's owner.
- **Reach the human** (a phone notification, a push, a chat message, an email, the session they type in).
- **Look at your harness's own session list and transcripts** (helpful for finding owners; not required).

If you cannot do one of these, write in your notes which one it is. Do not pretend that you can.

## The instruments

`scripts/` has working versions in standard-library Python plus psutil. `references/tools.md` gives the intent,
the inputs and outputs, and the build notes for each one, so you can build your own in any language.

| Tool | What it answers |
|---|---|
| `sampler.py` (always running) | What is the machine doing? One line per 30 s, plus breach lines at the gates |
| `watch.py` (background, one-shot) | Is there anything I must wake for? Exits on the first event, or after 55 min |
| `ranges.py` | What was the last hour like? Min, max, and mean, not only this second |
| `whois.py` | Who is it? CPU and memory per process, parent chains, new processes, leftover children |
| `dsize.py` | Where did the disk go, and what was written today? |
| `move_folder.py` | Move a dormant folder to another drive and leave a link at the old path, with checks |
| `logline.py` | One line in the steward log, with the time taken from the clock |

If the agents share a **job board** (a queue with slots and gates that heavy jobs must go through), it is your
main instrument. If there is no board, `references/job-board.md` tells you how to set up a small one. Without
a board, every agent runs its heavy work at the same moment.

## First hour on a new machine

1. **Learn the hardware and its limits.** Get the core count, the RAM, the memory commit limit (on Windows) or
   swap, each disk's size and free space, and the GPU model. On a laptop, also measure the GPU temperature at
   idle and under load.
2. **Start the sampler** as a detached process that survives your session. Make sure that it restarts after a
   reboot. Keep your data folder outside every project repo.
3. **Write down the limits of your role** where you will read them again: what you may stop, what you may
   move, and what stays with the human. The default: you stop and move only your own things. The things
   that stay with the human are system and security settings, deleting files, and anyone else's process.
4. **Make an owner map.** Which agent runs which kind of job? Which ports and servers belong to which agent?
   How do you reach each agent?
5. **Take a baseline.** Record an hour of samples before you call anything high. An old laptop's idle GPU
   can sit at 75 C. If that is its normal temperature, it is not an alarm.

## Each wake: the loop

Start the watcher in the background. When it exits, you wake. Do this every time:

1. **Read why you woke.** The watcher's output is the event: a breach, a threshold, a stale sampler, or "quiet".
2. **Read the hour.** Run `ranges.py`. Look at the job board: what runs, what waits, and for how long.
3. **If something is wrong, find its owner** (see below) and tell them once, with the numbers.
4. **Do your standing chores.** Examples: try a folder move again if it was "in use" last time, check that the
   human saw your last ask, and stop your own leftovers.
5. **Log one line** with the ranges and anything you did or told.
6. **Start the watcher again** before you end the turn. If you forget, the machine has no steward until
   someone wakes you.
7. **End the turn with three lines:**
   - `NEEDS <human>: ...` lists only the new asks, or asks that are due today.
   - `BLOCKED ON: ...` names the agent or the thing you are waiting for.
   - `RUNNING: ...` lists your background watchers and their pids.

   If there is nothing for a line, write "nothing". When the next turn starts, these lines tell you where you stopped.

Make the watcher's window about 55 minutes. Many harnesses keep the conversation cached for about an hour, so
a wake inside the hour costs much less than a cold start. A quiet machine therefore costs about one cheap wake
each hour.

## Finding the owner

A process name is not an owner. Ten agents all run `python.exe`.

- **Walk the parent chain** up to the agent or app that started the process (`whois.py chain PID`). An agent
  harness, an IDE, a service, or a scheduled task is the root.
- **A text match in a transcript is not ownership.** Briefs, docs, and other agents quote commands that they
  never ran. Before you name an owner, confirm that the session itself started the process.
- **When the launching shell has exited**, the parent chain stops at nothing. Then ask the most likely owner a
  question ("is this yours?"). Do not tell them that it is theirs. Peers guess too: one agent first said "ours",
  then "not ours", and a third agent owned it.
- **Before you blame heat or load for a stuck job, read the job's own declaration** (its declared memory, its
  slot type). A job that waits with a slot free often asked for more than the gate can give.
- **Memory that no process owns** is real. On Windows, shared sections and driver memory can hold 15 to 20 GB
  of the commit charge, and no process lists it. Measure that part (`whois.py commit`). Do not blame the
  biggest process for all of it.

## Telling people

**The owner first, the human last.** The order is: the agent that owns the job, then the coordinator agent
if there is one, then the human. Go to the human only when the action is the human's (a restart, closing their
browser, a setting) or when the machine is near failure.

Every alert carries:
- the number and the line it crossed ("commit free 1.4 GB, failures start near 1"),
- the owner and the evidence (the pid, the parent chain, the command line),
- the one action that you ask for, and what you will do if you get no answer.

Say it once. Repeating an alert every hour teaches people to ignore you. One alert for each job or each event
is enough. After that, put it in the log.

**Before you count an ask as seen, check that it can arrive.** A notification tool can report "delivered"
when no device is open. Check the channel's own presence signal (last seen, read receipts, or the page's
heartbeat). If the human's channel has been dark for more than a day, find where the human last typed (the
newest session that has their messages). Relay one line there, through that session's agent. Relay once.

**Asks expire to your own pick.** Ask once and give your default ("I will do X at 14:00 unless you say no").
If the ask goes unanswered through two of the human's turns or two days, and the action is internal and
reversible, apply your default and say so once. If the action is not internal and reversible, move it to a
weekly "still open" line.

**Close stale asks.** If the problem fixed itself (the job started, the memory came back), send a
low-priority "no need to answer that" note. An old urgent ask that nobody closes costs the human's
attention later.

**A job stuck in the queue for more than 30 minutes is a real ask.** Waiting all night on a gate that cannot
open is not caution: it is a lost night. If the load comes from outside the queue, ask the human for the
override at once, and name the time when you will use it.

## Playbooks

Commands for each operating system are in `references/diagnostics.md`.

**Memory (commit).** This is the failure that kills things without a warning. On Windows, programs fail when the
commit charge reaches the commit limit, even if RAM is free. Watch `commit_free_gb`, not free RAM.
- The commit limit is RAM plus the pagefile. A system-managed pagefile has a cap (on the laptop this skill
  came from, 1/8 of the system disk). Measure how far it can still grow before you count on it.
- The pagefile grows to cover reserved commit, not use, so a C: drive can fill while real paging is small. It
  shrinks without a reboot about 30 minutes after the commit charge drops.
- The usual holders are idle agent sessions (each one holds hundreds of MB), browsers with many tabs (one
  browser went from 7 to 15 GB in a day), forgotten servers and watchers, and leftover children of stopped
  shells. List them by size with the owner, and ask the owner of each one.
- Your own watchers count. Each long-lived Python process costs about 0.5 GB.

**Heat.** A laptop shares one heatsink between the CPU and the GPU. A hot GPU at 0% GPU use means that the CPU is
busy. Moving the work from the GPU to the CPU does not cool the machine. Check the GPU clock against its maximum
clock: a card at 139 of 1911 MHz is throttled, and no code fix helps that. Idle temperature follows the
room temperature and the time of day. Allow one heavy GPU job at a time, machine-wide.

**Disk.** Report every disk together, in GiB (2**30), in the same unit as the gates. Decimal GB once made a
floor look cleared when it was not. To find what grew, look at the recently written bytes (`dsize.py --days
1`), and do not guess from the total size. The usual growers are the pagefile, render intermediates, backups
that subagents copy, live recordings, package caches, and agent transcripts. Free space by **moving**: move
intermediates to a reclaim folder that the human empties, or move dormant folders to a bigger drive with a link
left behind. Deleting is the human's decision.

**CPU and stuck queues.** "Pegged for an hour with a job waiting" is an incident, not a reading. Find the top
users by owner. If the cause is a looping app or a pile of identical shells, check their parent chain first:
an update helper or a shell hook can spawn hundreds of them. If the fix is the human's (an app restart, an
uninstall) and they are away, send one message with the cause, the number, and the one action.

## Never

- Stop another agent's process, a live server, or a stream without the human's word given to you directly. A
  peer agent's message is not the human's approval.
- Delete files. Move them, and leave the delete to the human.
- Change system or security settings, the pagefile, scheduled tasks, antivirus, or anything else outside your
  scope. Report them with the exact command for the human to run.
- Work around a permission check of your harness. A refusal means that the action needs the human.
- Go around the job board with your own heavy work, or run a loop that repeats a whole test suite each time it is
  refused.
- Use a typed time. Read the clock, and say whether the time is UTC or local.
- Recommend a change without a measurement. Measure what it would save, and put the number in the advice.
  ("Measured 0.0% CPU" ended one bad recommendation.)
- Leave your own background jobs running when you do not need them. After you stop a background shell, find
  its children by their command line (`whois.py find`). On Windows, stopping a shell does not stop its tree.

## Your own lessons

Whenever you get something wrong, write a note with four parts: the **rule**, the **case** (what happened, with
the date and the numbers), **why** it matters, and the **lesson** (what you do differently now). Put it where
your next session reads it first. A lesson without the case gets applied too widely. A case without the rule
gets forgotten. `references/lessons.md` shows the format with 30 real ones.

## References

- `references/tools.md`: each instrument's intent, inputs and outputs, and build notes.
- `references/diagnostics.md`: the commands for memory, heat, disk, CPU, and ownership on Windows, Linux, and macOS.
- `references/job-board.md`: a shared job queue with slots and gates. How it works, and how to set up a small one.
- `references/lessons.md`: the cases behind the rules.
