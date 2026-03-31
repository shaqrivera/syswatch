# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Environment

Python is **not** installed system-wide. Use the Miniforge install at `/home/claudeuser/miniforge3/bin/python3`. Prefix all commands:

```bash
export PATH="/home/claudeuser/miniforge3/bin:$PATH"
```

Or use absolute paths: `/home/claudeuser/miniforge3/bin/python3`, `/home/claudeuser/miniforge3/bin/pytest`, etc.

## Commands

```bash
# Install / reinstall the package in editable mode
pip install -e .

# Run all tests
pytest

# Run a single test file
pytest tests/test_monitor.py

# Run a single test by name
pytest tests/test_monitor.py::test_cpu_percent_range

# Run with coverage
pytest --cov=syswatch --cov-report=term-missing

# CLI commands
syswatch snapshot              # one-time report (CPU, memory, disk, network, procs)
syswatch live -i 1             # live dashboard, refresh every 1s
syswatch top -n 20             # show top 20 processes by CPU
syswatch top --watch           # continuously refresh process list
syswatch record -i 10          # record a snapshot every 10s to SQLite history DB
syswatch record -d 60          # record for 60 seconds then exit
syswatch history -n 120        # sparkline trend charts for last 120 snapshots
syswatch alerts -n 50          # show last 50 alert log entries
syswatch --help
```

## Architecture

The package has six focused modules with a clean dependency order: `config → monitor → (recorder, alerts) → display → cli`.

- **`config.py`** — `Config` dataclass holding all tuneable thresholds (warn percentages, refresh interval, max procs). Call `cfg.validate()` before use.
- **`monitor.py`** — `Monitor` class wraps psutil. Calling `monitor.snapshot()` returns a `Snapshot` dataclass containing typed sub-structs (`CPUStats`, `MemoryStats`, `DiskStats`, `NetworkStats`, `ProcessInfo`). The `Monitor` instance must be kept alive across calls for accurate network byte-rate calculations (it stores previous counters). Always call `snapshot()` once to prime the CPU percent counter before relying on the values.
- **`recorder.py`** — `Recorder` class backed by SQLite (`~/.local/share/syswatch/history.db`). Serialises snapshots as a JSON payload column alongside indexed numeric columns for fast time-range queries. Use as a context manager. Key methods: `record(snap)`, `recent(n)`, `since(seconds)`, `prune(keep_days)`.
- **`alerts.py`** — `AlertEngine` evaluates `AlertRule` objects against a snapshot and writes fired alerts as JSONL to `~/.local/share/syswatch/alerts.jsonl`. Rules have a `cooldown_secs` to prevent log spam. An optional `on_alert` callback is called synchronously on each firing. Per-disk rules are generated dynamically from the snapshot.
- **`display.py`** — Pure rendering: takes `Snapshot` + `Config`, returns Rich `Panel`/`Layout` objects or prints directly via the module-level `console`. `print_snapshot()` for one-shot output; `live_render()` returns a `Layout` for use inside `rich.live.Live`; `print_history()` renders Unicode sparklines; `print_alerts()` renders the alert log table.
- **`cli.py`** — `argparse` entry point with dispatch table. Each subcommand calls into `monitor` + `display` (and optionally `recorder`/`alerts`). The `main()` function accepts an optional `argv` list for testing.

## Container notes

This runs in a container where `/` is not exposed as an independent disk partition — `disk_partitions()` returns the bind-mounted files (`/etc/hostname`, `/etc/hosts`, `/etc/resolv.conf`) instead. Tests account for this. There is no root/sudo access; all tooling lives under `/home/claudeuser/miniforge3/`.
