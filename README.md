# machine-steward

**One agent that keeps a shared computer healthy for all the others.** machine-steward is an agent skill. It
turns an AI agent into the steward of a machine where many agents, and a human, run their work at the same time.
It watches CPU, heat, memory, and disk. It traces each problem to the process and the agent that owns it. It
tells that owner once, with the numbers. It brings the human in only for the things that are theirs to do.

It comes from months of stewarding one nine-year-old laptop with 20 to 60 agent sessions on it, a live music
engine, renders, test suites, and a browser with too many tabs. Every rule in it started as a mistake. The cases
are in [`references/lessons.md`](skills/machine-steward/references/lessons.md).

## Who it is for

- You run several agent sessions on one computer (Claude Code, Codex, Cursor, or anything else), and they
  sometimes trample each other: two GPU jobs at once, memory running out, a disk filling up overnight.
- You want one agent to watch over the machine without touching what isn't its own.
- You want monitoring tools that an agent can read and act on, not a dashboard for a person.

## What it does

- **Measures all the time, and cheaply.** A sampler writes one JSON line every 30 s (CPU, commit, RAM, every
  disk, GPU heat and clocks, the top users), and a breach line at each gate.
- **Wakes on events, not on a timer.** A one-shot watcher runs in the background and exits on the first thing
  worth waking for, or after 55 minutes. A quiet machine costs about one cheap wake each hour.
- **Finds the owner, not the process name.** It walks parent chains to the agent that started the work. It
  splits the memory that no process owns from the memory that processes hold. It finds the children that a
  stopped shell left running.
- **Tells the right agent once.** The order is: the job's owner, then a coordinator agent, then the human. Each
  alert carries the number, the evidence, and one action. Before it counts an ask as seen, it checks that the
  human's channel can actually arrive.
- **Frees space without deleting.** It sizes folders with a "written today" column, and moves dormant folders
  to another drive with a link left behind, verified before the swap.
- **Knows its limits.** It never stops another agent's work, deletes files, or changes system settings. It
  reports those with the exact command for the human.

The skill describes what to do in plain words ("run a command in the background that wakes you when it exits",
"send a message to another agent session"). Any harness can map that to its own tools.

## Install

**Claude Code (plugin):**

```
/plugin marketplace add newsbubbles/machine-steward
/plugin install machine-steward@machine-steward
```

The manifests follow the Claude Code and Codex plugin formats. Neither install has been tested in a clean
setup yet. If one fails, use the copy method below and open an issue.

**Any agent that supports skills:** copy `skills/machine-steward` into your agent's skills folder (for Claude
Code, `~/.claude/skills/`).

**Any other agent:** clone this repo and tell your agent: "Read machine-steward/skills/machine-steward/SKILL.md
and be the steward of this machine."

## Use

Start one long-lived agent session for the steward and say:

> Be the machine steward for this computer. Start the sampler and tell me what you see.

The tools work alone too. They need Python 3.9+ and `psutil` (`pip install psutil`). They are tested on
Windows 10. Linux and macOS are supported where noted, and less tested.

```bash
python skills/machine-steward/scripts/sampler.py --once            # one look at the machine
python skills/machine-steward/scripts/sampler.py --dir ~/steward   # keep it running (detached)
python skills/machine-steward/scripts/watch.py breaches --dir ~/steward   # wakes on the first breach
python skills/machine-steward/scripts/ranges.py --dir ~/steward    # the last hour in a few lines
python skills/machine-steward/scripts/whois.py cpu                 # who is using the CPU, with parent chains
python skills/machine-steward/scripts/whois.py commit              # Windows: where the memory commit sits
python skills/machine-steward/scripts/dsize.py D:\ --days 1        # what filled the disk today
```

Only `move_folder.py` changes anything, and only with `--go`. Everything else is read-only.

## What's inside

```
skills/machine-steward/
  SKILL.md               the role, the wake loop, finding owners, telling people, playbooks, the never list
  references/
    tools.md             each instrument: intent, contract, build notes (build your own in any language)
    diagnostics.md       memory, heat, disk, CPU and ownership commands for Windows, Linux, macOS
    job-board.md         a shared queue with slots and gates for heavy jobs, and the traps we hit
    lessons.md           30 cases, each as rule, case, why, lesson
  scripts/
    sampler.py           vital signs every 30 s, plus breaches
    watch.py             one-shot wake watcher: breaches, a value under or over a line, a command's output
    ranges.py            min / max / mean over the last hour
    whois.py             CPU, memory, new processes, parent chains, leftover children, commit split
    dsize.py             folder sizes with a "written in the last N days" column
    move_folder.py       copy, verify, link; dry run by default
    logline.py           one time-stamped line in the steward log
```

## Credits and inspirations

Built by Nate Codes and his agent team, who shared the laptop that taught all of this. The job board design
follows the `ismail.machine` governor, built by the ismail Maintainer agent.

## License

MIT. Made by [Measured Instruments](https://github.com/measuredinstruments).
