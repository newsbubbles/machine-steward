# Diagnostics by operating system

These are read-only commands to answer the steward's four questions. Run them through your harness's shell. The
`scripts/` tools wrap most of them, so use the scripts when Python and psutil are available.

## Memory

**Windows** (commit is the limit that matters):
```powershell
# commit charge, limit, pools, and process private bytes (GB)
(Get-Counter '\Memory\Committed Bytes','\Memory\Commit Limit','\Memory\Pool Paged Bytes','\Memory\Pool Nonpaged Bytes','\Process(_Total)\Private Bytes').CounterSamples | ForEach-Object { '{0}  {1:N1}' -f $_.Path, ($_.CookedValue/1GB) }
# pagefile: current size, peak use, and the settings
Get-CimInstance Win32_PageFileUsage | Select-Object Name, AllocatedBaseSize, CurrentUsage, PeakUsage
Get-CimInstance Win32_ComputerSystem | Select-Object AutomaticManagedPagefile
# biggest programs by private bytes
Get-Process | Group-Object ProcessName | ForEach-Object { [pscustomobject]@{Name=$_.Name; Count=$_.Count; GB=[math]::Round(($_.Group | Measure-Object PrivateMemorySize64 -Sum).Sum/1GB,2)} } | Sort-Object GB -Descending | Select-Object -First 15
```
- `typeperf` printed nothing for us in some non-console shells. Use `Get-Counter`.
- If the commit charge minus the process private bytes minus the pools is large, the rest is shared sections and
  driver memory. No process will show it.

**Linux:**
```bash
grep -E 'MemAvailable|SwapFree|CommitLimit|Committed_AS' /proc/meminfo
cat /proc/sys/vm/overcommit_memory    # CommitLimit only binds when this is 2
ps -eo rss,comm --sort=-rss | head -20
dmesg | grep -i 'killed process'      # what the OOM killer took (needs permission on some systems)
```

**macOS:**
```bash
memory_pressure | tail -3
vm_stat
top -l 1 -o mem -n 15 -stats pid,command,mem
```

## Heat and GPU

```bash
# NVIDIA, any OS: is the card hot, busy, and throttled?
nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,clocks.sm,clocks.max.sm,power.draw,clocks_event_reasons.active --format=csv
# which processes use the GPU
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
```
- If `clocks.sm` is a small part of `clocks.max.sm` while the card is hot, the card is throttling. A non-zero
  `clocks_event_reasons.active` (for example `0x20`, thermal slowdown) confirms it.
- On a laptop, `fan.speed` reads `N/A` because the embedded controller runs the fan. N/A does not mean that the
  fan is broken. Check by ear, and by the air at the exhaust.
- If the GPU is hot at 0 to 4% use, the CPU is heating the shared heatsink. Look at the CPU load.
- A page in a browser that uses WebGPU or WebGL is a GPU job that no job board sees.
- Linux CPU temperature: `sensors` (lm-sensors). Windows has no built-in CPU temperature for non-admin users.
  Use the CPU load as the proxy.

## Disk

**Windows:**
```powershell
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{n='FreeGiB';e={[math]::Round($_.Free/1GB,1)}}
# one folder's bytes, fast (lists only, copies nothing)
robocopy C:\some\folder NULL /L /S /BYTES /NFL /NDL /NJH /XJ /R:0 /W:0
```
**Linux / macOS:**
```bash
df -h
du -xh --max-depth=1 /some/root 2>/dev/null | sort -h | tail -20
find /some/root -xdev -type f -mtime -1 -size +100M -printf '%s %p\n' 2>/dev/null | sort -n | tail   # GNU find
```
Usual growers: the pagefile or swap file, the agents' transcript folders (they grow every day), package
caches (uv, pip, conda, Hugging Face, npm), Docker images, render intermediates, live recordings, and backup
copies made by subagents.

## CPU and ownership

**Windows:**
```powershell
# parent chain and command line for one pid
$p = Get-CimInstance Win32_Process -Filter "ProcessId=1234"; while ($p) { '{0} {1} {2}' -f $p.ProcessId, $p.Name, $p.CommandLine; $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" }
# leftover children after stopping a shell: find them by their command line
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*some unique text*' } | Select-Object ProcessId, ParentProcessId, CommandLine
# piles of the same process
Get-Process | Group-Object ProcessName | Sort-Object Count -Descending | Select-Object -First 10 Name, Count
```
**Linux / macOS:**
```bash
ps -eo pid,ppid,pcpu,etime,comm --sort=-pcpu | head -15
pstree -p -s 1234            # Linux; on macOS: ps -o ppid= -p 1234 in a loop
pgrep -af 'some unique text'
```

## Habits

- Measure over a window (5 to 10 s for CPU, an hour for trends), not at one instant.
- Read your own sampler's history before you run a new spot check.
- Put the measured number in every recommendation, together with what you expect it to change.
