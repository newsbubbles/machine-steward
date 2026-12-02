# Lessons: the cases behind the rules

All of these happened on one shared laptop: an 8-thread CPU, 48 GB of RAM, a GTX 1080 laptop GPU with
nine-year-old thermal paste, and 20 to 60 agent sessions in one agent app. It ran a live music engine, renders,
test suites, voice models, and a browser. The machine clock was UTC. Each lesson has four parts: the **rule**,
the **case**, **why** it matters, and the **lesson** (what the steward does now).

Write your own lessons in the same shape. A lesson without its case gets applied too widely. A case without its
rule gets forgotten.

---

## Telling people

**1. Check that the channel can arrive before you count an ask as seen.**
- *Case:* For about five days, the human's phone page was closed. The notification tool kept reporting "shown
  on the phone". The steward counted four memory and stall asks as asked, and so as ready to default. The
  coordinator kept listing panel ids as if the human had seen them. Meanwhile, the human was typing in another
  agent's chat.
- *Why:* "Delivered" from a tool is not "seen". A closed channel makes every alert silent.
- *Lesson:* Check the channel's own presence signal (last seen) at every wake. Over a day dark, find the
  session where the human last typed, and relay one line through it, once. After that relay, the human closed
  browser tabs within the hour, and 9 GB of commit came back.

**2. A job stuck in line for more than 30 minutes is an ask, not a reading.**
- *Case:* A priority job waited at the CPU gate from 04:10 to 08:10. The gate could never open: the load was the
  agent app itself, antivirus, and restart churn, all outside the queue. The steward re-armed its watchers every
  two hours and logged "quiet". The human woke up to a lost night.
- *Why:* An override exists for exactly this. Waiting is also not free: the two waiters used about 40 min of CPU
  time between them.
- *Lesson:* After 30 minutes, send one line to the human: "force X at HH:MM unless you say no". If the harness's
  permission check refuses the override, it needs the human's typed word. Say that in the same line, so that
  they can type "go" before they sleep.

**3. A machine pegged for an hour while the human is away goes to the human, with the one action.**
- *Case:* The agent app looped for 11 hours overnight. An update helper also piled up 83 PowerShell processes
  through a shell hook. The steward logged it every hour and told the coordinator agent, but the human never saw it.
- *Why:* The fix (restart the app, uninstall the helper) was the human's, and a log line reaches no human.
- *Lesson:* After one hour pegged, send one message with the cause, the number, and the action ("restart the app,
  1 min"). If processes pile up, check their parent chain first.

**4. Tell the job's owner, not the room.**
- *Case:* During a live set, another agent's CPU render held the second CPU slot. The stream underran. Eight
  load alerts up to 99.9% sat in a shared feed, and nobody acted on them.
- *Why:* An alert in a feed that someone reads every few hours is too late for a live event.
- *Lesson:* When the load passes 90% in a sensitive window, message the owner of the top board job directly,
  once per job.

**5. Say it once.**
- *Case:* A 24/7 stream held the CPU at 73 to 83% and woke the steward every 20 minutes, with nothing to do.
  Later, a live set woke it four times in one evening, when only the set itself was on top.
- *Lesson:* Wake only when the load is over 90% *and* something other than the expected processes is in the top
  four. Use a cooldown for each kind (5 min at 95% or more, 20 min below that).

**6. Close a stale ask.**
- *Case:* The steward asked for an override on a stalled job. Twenty minutes later, the job started by itself.
- *Lesson:* Send a low-priority "no need to answer that one" at once. An urgent ask that nobody closes still
  costs the human's attention later.

**7. Asks expire to your own pick.**
- *Case:* The same asks sat in 5 to 10 turn-ends in a row, some of them under internal codes that the human did
  not know.
- *Lesson:* Ask once, in plain words, with your default. After two of the human's turns or two days, apply the
  default if the action is internal and reversible, and say so once. Otherwise, move it to a weekly
  "still open" line.

## Finding the owner

**8. A text match in a transcript is not ownership.**
- *Case:* The steward named an agent as the owner of a test run because its transcript contained that
  command. The command came from a brief that the agent had quoted. Another agent ran it.
- *Lesson:* Walk the parent chain to the agent app's process, and confirm that the session started the process
  before you name the session.

**9. When the launching shell is gone, ask as a question.**
- *Case:* An off-board pytest run had no living parent. One peer agent said "ours", then "not ours". A third
  agent owned it.
- *Lesson:* "Is this yours?", to the most likely owner. Never "yours is using 30%". Peers guess too.

**10. Read the job's declaration before you blame the machine.**
- *Case:* A waiter sat in line with a slot free, and the steward blamed heat. The job had declared more memory
  than the gate could give.
- *Lesson:* Read the waiter's command line (`--mem`, the slot type) first.

**11. Memory that no process owns is real.**
- *Case:* Commit was at 98 of 107 GB. All processes together held 80 GB of private bytes, and the kernel pools
  held 4. The other 18 to 20 GB were shared sections and drivers, owned by no process.
- *Lesson:* Split the commit charge before you assign blame. Do not ask the biggest process to give back memory
  that it does not hold.
- *Later case:* For at least a day about 31 GB of commit stayed "unowned". Then, in one sample, it fell to 3 GB, the
  process count fell from about 1600 to 900, and Windows shrank the pagefile by 20 GB. The virtual machine
  process (`vmmem`, used by WSL and Docker) had been in the CPU top list that morning and was gone after. A VM's
  memory does not show in any process's private bytes, so it lands in "unowned".
- *Lesson, added:* When the unowned part is large, check for `vmmem` or `vmmemWSL` first and ask who runs the
  VM. That is a holder you can name.

**12. Stopping a shell does not stop its children (Windows).**
- *Case:* An agent stopped its background retry loop. The loop's job-board waiter kept waiting. The next run
  queued a second identical waiter, and the steward found two of them on the board.
- *Lesson:* After you stop a background shell, find its children by a piece of their command line, and stop the
  ones that are yours. Tell the other agents to do the same.

**13. Checking is not registering.**
- *Case:* An agent ran the board's status, saw "cpu job: go", then ran a 1080p slow encode bare at 99.9% CPU.
  A second job could have started beside it.
- *Lesson:* Heavy work runs through the board's wrapper. A status read reserves nothing.

**14. Retry loops hide in the top-users list.**
- *Case:* An agent's loop reran a whole test suite each time the board refused it. It sat in the top four CPU
  users for 2 hours, outside the board, while the heat alert fired three times.
- *Lesson:* Run a suite once, through the board, with a wait.

## Memory

**15. The commit limit is fixed by the pagefile's cap.**
- *Case:* The system-managed pagefile was capped at 1/8 of the system disk (59.5 GB). With the RAM, that made a
  commit limit of about 107 GB that could not grow. The free commit sat at 2 to 3 GB for most of a day.
- *Lesson:* Measure the cap once and write it down. Programs fail near 1 GB free, so that is the crash line.

**16. The pagefile shrinks without a reboot.**
- *Case:* The pagefile grew from 26 to 53 GB, and the system disk fell to almost 0 free. About 25 minutes after
  8 GB of idle commit was stopped (a voice clone and leftover test processes), Windows released the extra 27 GB.
  Real paging had peaked at about 6 GB.
- *Lesson:* When the system disk fills from pagefile growth, cut the idle commit and wait 30 minutes. A reboot
  is not the only fix. The steward had said that it was, twice.

**17. Browsers grow, and idle sessions add up.**
- *Case:* One browser went from 7 to 15 GB in a day. The agent app's sessions held about 28 GB together.
  Archiving 11 quiet sessions and closing tabs brought the free commit from about 2 GB back to 9 to 12 GB.
- *Lesson:* List the holders by size, with their owner. The human closes tabs and archives sessions. You ask,
  with the number.

**18. Your own watchers count.**
- *Case:* Each long-lived Python watcher cost 0.57 to 0.61 GB of commit. Five of them used about 2.9 GB while
  the machine was near its floor.
- *Lesson:* Few watchers, and one-shot ones. Stop yours first when memory is short.

## Heat

**19. One heatsink: a hot GPU can mean a busy CPU.**
- *Case:* The GPU read 84 to 88 C at 0 to 4% GPU use while the CPU was busy. An agent moved work from the GPU
  to the CPU to "let it cool", and the temperature stayed the same.
- *Lesson:* On a laptop, cool the machine by cutting total load. Idle temperature also follows the time of day
  (about 74 C at night, 78 to 81 C by day, on this machine).

**20. Two GPU jobs on a throttled card both stall.**
- *Case:* Two speech-model jobs ran in parallel on a card pinned at 139 of 1911 MHz. After 85 minutes, neither
  had made any output. The human called a machine-wide stop.
- *Lesson:* One heavy GPU job machine-wide. Check the clock against its maximum before blaming the code.

## Disk

**21. Use one unit, the gate's unit.**
- *Case:* The steward reported "D: back over the 15 GB floor at 15.9" (decimal GB). The board read 14.8 GiB and
  kept the jobs held.
- *Lesson:* GiB (2**30) everywhere, the same as the gates.

**22. Watch every disk.**
- *Case:* The system disk ran low while the steward's monitor line named only the data disk. The human noticed
  first.
- *Lesson:* Report all the disks together, every time. The system disk gets its own floor.

**23. Move, never delete. Expect "in use".**
- *Case:* The human said yes to moving 16 dormant folders to a new drive. 12 moved. 4 stayed "copied, source in
  use" for days, because a long-lived process held a file in each.
- *Lesson:* Retry on each wake. Tell the human which folders are held and by what. Do not stop the holder.

## The steward's own habits

**24. Measure before you recommend.**
- *Case:* The steward suggested disabling two tool servers to cut CPU load. Measured afterwards, they used 0.0%.
  The human had already acted on the advice.
- *Lesson:* Sample first, count how often a threshold would have fired on past data, then say "measured X,
  expect Y".

**25. Below-normal priority starved the sampler.**
- *Case:* The sampler ran at below-normal priority. On the busiest day it fell minutes behind, and the data was
  missing when it was most needed.
- *Lesson:* Instruments run at normal priority and stay cheap.

**26. Hysteresis on every threshold.**
- *Case:* The low-commit alert fired, re-armed, and fired again 25 minutes later (11.4, then 10.9 GB) while the
  pagefile grew. Later, a wake line that sat at the new baseline woke the steward every cycle for a day.
- *Lesson:* Fire once and re-arm above a higher line. When the baseline moves, lower your own wake line, and
  leave a dated comment that says why.

**27. Keep the alarm and the wake separate.**
- *Case:* A watcher that had a grace period, to stop repeat wakes, missed a real dip under the crash line.
- *Lesson:* One watcher wakes you for routine breaches. A separate one-shot watcher is the alarm for the crash
  line.

**28. Read the clock. Never type a time.**
- *Case:* Agents wrote times that were an hour off ("about 11:20", really 12:29) and a day off (they thought
  it was still the night before).
- *Lesson:* Take every time from the clock, in UTC with a Z. For the human, quote their clock as it reads, or
  use durations.

**29. Cut your own load first, at once.**
- *Case:* During a live set at 93% CPU, the steward's own server restart stayed an "open item". The human
  wanted it handled at once, because the set came first.
- *Lesson:* Your own jobs, servers, and restarts are reversible, so cut them immediately and report it in one
  line. Another agent's job: message its owner.

**30. Stay in scope.**
- *Case:* The human said that the steward made them feel safe, because it acted only inside the agents' own
  world and never on the rest of the computer.
- *Lesson:* Observe everything. Act on your own things. For anything outside (system settings, scheduled
  tasks, antivirus, another project's server), report it to the human with the exact command.
