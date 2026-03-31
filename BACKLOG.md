# syswatch backlog

This file is maintained by autonomous Claude Code sessions. Each session:
1. Picks one `[ ]` item to implement
2. Marks it `[x]` when done
3. Appends 2-3 new `[ ]` ideas at the bottom of the relevant section

---

## New commands
- [ ] `syswatch export` — dump recorded history to CSV or JSON (--format csv|json, --since Nh)
- [ ] `syswatch diff` — compare two snapshots from history, highlight deltas with colour-coded +/- values
- [ ] `syswatch report` — generate a self-contained HTML file with inline Chart.js charts from recorded history
- [ ] `syswatch watch <PID>` — focus mode on a single process: CPU%, RSS, threads, open FDs, status over time
- [ ] `syswatch io` — per-process disk I/O stats (bytes read/written/sec) via psutil per-proc IO counters
- [ ] `syswatch doctor` — health check: flag zombies, near-OOM candidates, high FD users, swap pressure, disk >90%
- [ ] `syswatch summary` — digest from recorded history: avg/peak CPU, avg/peak mem, top procs by cumulative CPU
- [ ] `syswatch env` — one-shot system info: OS, kernel, uptime, CPU model, total RAM, Python version
- [ ] `syswatch bench` — microbenchmarks: CPU (hash ops/sec), memory bandwidth, disk sequential write speed
- [ ] `syswatch ports` — listening TCP/UDP ports with owning process (psutil.net_connections)
- [ ] `syswatch serve` — Prometheus /metrics endpoint (--port 9090) for scraping by external tools
- [ ] `syswatch completions bash|zsh` — generate shell completion scripts from argparse introspection

## Enhancements
- [ ] TOML config file — load Config fields from ~/.config/syswatch/config.toml, CLI flags override
- [ ] Percentile stats in `history` — p50/p95/p99 and stddev beneath each sparkline
- [ ] Per-process history in recorder — track top-N process RSS+CPU per snapshot
- [ ] Color theme support — `--theme dark|light|mono` propagated through display.py
- [ ] Streaming record mode — `syswatch record --stdout` writes NDJSON to stdout for piping
- [ ] Alert rules in TOML config — define custom AlertRule thresholds in config file
- [ ] Sortable process table — `syswatch top --sort cpu|mem|rss|name|pid`
- [ ] Process name filter — `syswatch top --filter <pattern>` filters by name glob
- [ ] Temperature panel — psutil.sensors_temperatures() if available; add to snapshot + display
- [ ] Battery panel — psutil.sensors_battery() in snapshot output when on battery
- [ ] Memory breakdown — anonymous vs. cached vs. buffers from /proc/meminfo in memory panel
- [ ] Anomaly detection in `history` — flag points exceeding mean+2σ with a marker on sparkline
- [ ] `syswatch record --tag <label>` — attach string tags to snapshots for later filtering
- [ ] Uptime and boot time in snapshot header
- [ ] Interrupt and context switch stats from /proc/stat in CPU panel
- [ ] Network interface filtering — `--iface eth0,lo` flag for network panel

## Code quality
- [ ] Type annotations audit — add missing return types across all modules
- [ ] Refactor display.py — split into display/panels.py and display/history.py
- [ ] Add test_display.py — sparkline edge cases, _bytes_human, _rate_human, _pct_colour
- [ ] Add test_cli.py — test main() dispatch with argv injection and mocked subcommands
- [ ] Benchmarks — benchmarks/ directory with Monitor.snapshot() throughput timing
- [ ] Logging — replace console.print debug lines in record command with Python logging + --verbose

---

## Completed
<!-- Sessions move items here when done, with the commit hash -->
