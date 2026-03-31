"""Rich-based rendering for syswatch metrics."""

from __future__ import annotations

import datetime
from typing import List

from rich.columns import Columns
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from .config import Config
from .monitor import CPUStats, DiskStats, MemoryStats, NetworkStats, ProcessInfo, Snapshot


console = Console()


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def _bytes_human(n: int) -> str:
    """Format bytes as a human-readable string."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n //= 1024
    return f"{n:.1f} PB"


def _rate_human(bps: float) -> str:
    return _bytes_human(int(bps)) + "/s"


def _pct_colour(pct: float, warn: float = 80.0) -> str:
    if pct >= warn:
        return "bold red"
    if pct >= warn * 0.75:
        return "yellow"
    return "green"


def _bar(pct: float, warn: float = 80.0, width: int = 20) -> Text:
    filled = int(pct / 100 * width)
    bar = "█" * filled + "░" * (width - filled)
    colour = _pct_colour(pct, warn)
    return Text(f"[{bar}] {pct:5.1f}%", style=colour)


# ---------------------------------------------------------------------------
# CPU panel
# ---------------------------------------------------------------------------

def _cpu_panel(cpu: CPUStats, cfg: Config) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column(style="dim", no_wrap=True)
    table.add_column()

    table.add_row("Total", _bar(cpu.percent_total, cfg.cpu_warn_pct))
    if cpu.freq_mhz:
        table.add_row("Freq", Text(f"{cpu.freq_mhz:.0f} MHz", style="cyan"))
    load = cpu.load_avg
    table.add_row("Load", Text(f"{load[0]:.2f}  {load[1]:.2f}  {load[2]:.2f}", style="cyan"))

    if len(cpu.percent_per_core) > 1:
        cores_per_row = 4
        for i in range(0, len(cpu.percent_per_core), cores_per_row):
            chunk = cpu.percent_per_core[i : i + cores_per_row]
            label = f"Core {i}-{i+len(chunk)-1}"
            bars = "  ".join(
                Text.assemble(
                    Text(f"c{i+j} ", style="dim"),
                    _bar(c, cfg.cpu_warn_pct, width=8),
                ).plain
                for j, c in enumerate(chunk)
            )
            # Use plain rich text for per-core bars
            row_text = Text()
            for j, c in enumerate(chunk):
                row_text.append(f"c{i+j} ", style="dim")
                row_text.append_text(_bar(c, cfg.cpu_warn_pct, width=8))
                if j < len(chunk) - 1:
                    row_text.append("  ")
            table.add_row(label, row_text)

    return Panel(table, title="[bold]CPU[/bold]", border_style="blue")


# ---------------------------------------------------------------------------
# Memory panel
# ---------------------------------------------------------------------------

def _memory_panel(mem: MemoryStats, cfg: Config) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column(style="dim", no_wrap=True)
    table.add_column()

    table.add_row("RAM", _bar(mem.percent, cfg.mem_warn_pct))
    table.add_row(
        "Used",
        Text(f"{_bytes_human(mem.used_bytes)} / {_bytes_human(mem.total_bytes)}", style="cyan"),
    )
    table.add_row(
        "Free",
        Text(_bytes_human(mem.available_bytes), style="cyan"),
    )
    if mem.swap_total_bytes > 0:
        table.add_row("Swap", _bar(mem.swap_percent, cfg.mem_warn_pct))
        table.add_row(
            "Swap used",
            Text(
                f"{_bytes_human(mem.swap_used_bytes)} / {_bytes_human(mem.swap_total_bytes)}",
                style="cyan",
            ),
        )

    return Panel(table, title="[bold]Memory[/bold]", border_style="magenta")


# ---------------------------------------------------------------------------
# Disk panel
# ---------------------------------------------------------------------------

def _disk_panel(disks: List[DiskStats], cfg: Config) -> Panel:
    table = Table(show_header=True, header_style="bold dim", box=None, padding=(0, 1))
    table.add_column("Mount", style="cyan", no_wrap=True)
    table.add_column("FS", style="dim")
    table.add_column("Usage")
    table.add_column("Used", justify="right")
    table.add_column("Total", justify="right")

    for d in disks:
        table.add_row(
            d.mountpoint,
            d.fstype,
            _bar(d.percent, cfg.disk_warn_pct, width=16),
            _bytes_human(d.used_bytes),
            _bytes_human(d.total_bytes),
        )

    return Panel(table, title="[bold]Disk[/bold]", border_style="yellow")


# ---------------------------------------------------------------------------
# Network panel
# ---------------------------------------------------------------------------

def _network_panel(nets: List[NetworkStats]) -> Panel:
    table = Table(show_header=True, header_style="bold dim", box=None, padding=(0, 1))
    table.add_column("Interface", style="cyan", no_wrap=True)
    table.add_column("↑ Rate", justify="right")
    table.add_column("↓ Rate", justify="right")
    table.add_column("Sent total", justify="right")
    table.add_column("Recv total", justify="right")

    for n in nets:
        table.add_row(
            n.interface,
            Text(_rate_human(n.send_rate), style="green"),
            Text(_rate_human(n.recv_rate), style="blue"),
            _bytes_human(n.bytes_sent),
            _bytes_human(n.bytes_recv),
        )

    return Panel(table, title="[bold]Network[/bold]", border_style="cyan")


# ---------------------------------------------------------------------------
# Process table
# ---------------------------------------------------------------------------

def _procs_panel(procs: List[ProcessInfo]) -> Panel:
    table = Table(show_header=True, header_style="bold dim", box=None, padding=(0, 1))
    table.add_column("PID", justify="right", style="dim")
    table.add_column("Name", style="cyan")
    table.add_column("User", style="dim")
    table.add_column("CPU%", justify="right")
    table.add_column("MEM%", justify="right")
    table.add_column("RSS", justify="right")
    table.add_column("Status", style="dim")

    for p in procs:
        cpu_style = "red bold" if p.cpu_percent > 50 else ("yellow" if p.cpu_percent > 20 else "")
        table.add_row(
            str(p.pid),
            p.name[:30],
            (p.username or "?")[:12],
            Text(f"{p.cpu_percent:.1f}", style=cpu_style),
            f"{p.mem_percent:.1f}",
            _bytes_human(p.rss_bytes),
            p.status,
        )

    return Panel(table, title="[bold]Processes[/bold]", border_style="white")


# ---------------------------------------------------------------------------
# Public entrypoints
# ---------------------------------------------------------------------------

def print_snapshot(snap: Snapshot, cfg: Config) -> None:
    """Print a one-shot full snapshot report."""
    ts = datetime.datetime.fromtimestamp(snap.timestamp).strftime("%Y-%m-%d %H:%M:%S")
    console.print(f"\n[bold dim]syswatch snapshot — {ts}[/bold dim]\n")
    console.print(_cpu_panel(snap.cpu, cfg))
    console.print(_memory_panel(snap.memory, cfg))
    if snap.disks:
        console.print(_disk_panel(snap.disks, cfg))
    if snap.network:
        console.print(_network_panel(snap.network))
    if snap.top_procs:
        console.print(_procs_panel(snap.top_procs))


def print_top(procs: List[ProcessInfo], max_procs: int) -> None:
    """Print process table only."""
    console.print(_procs_panel(procs[:max_procs]))


def live_render(snap: Snapshot, cfg: Config) -> Layout:
    """Build a Layout for Rich Live rendering."""
    ts = datetime.datetime.fromtimestamp(snap.timestamp).strftime("%H:%M:%S")

    layout = Layout()
    layout.split_column(
        Layout(name="header", size=1),
        Layout(name="top", size=12),
        Layout(name="middle", size=10),
        Layout(name="procs"),
    )

    layout["header"].update(
        Text(f"  syswatch live  [{ts}]  (q to quit)", style="bold white on dark_blue")
    )
    layout["top"].split_row(
        Layout(_cpu_panel(snap.cpu, cfg), name="cpu"),
        Layout(_memory_panel(snap.memory, cfg), name="mem"),
    )
    layout["middle"].split_row(
        Layout(_disk_panel(snap.disks, cfg) if snap.disks else Panel("No disks"), name="disk"),
        Layout(_network_panel(snap.network) if snap.network else Panel("No network"), name="net"),
    )
    layout["procs"].update(_procs_panel(snap.top_procs))

    return layout


# ---------------------------------------------------------------------------
# Sparkline / history rendering
# ---------------------------------------------------------------------------

_SPARK_CHARS = " ▁▂▃▄▅▆▇█"


def _sparkline(values: List[float], width: int = 60, vmin: float = 0.0, vmax: float = 100.0) -> Text:
    """Render a Unicode sparkline for a series of float values."""
    if not values:
        return Text(" " * width, style="dim")

    # Downsample or pad to exactly `width` chars
    if len(values) > width:
        step = len(values) / width
        values = [values[int(i * step)] for i in range(width)]
    elif len(values) < width:
        values = [0.0] * (width - len(values)) + list(values)

    span = vmax - vmin if vmax != vmin else 1.0
    text = Text()
    for v in values:
        norm = max(0.0, min(1.0, (v - vmin) / span))
        idx = int(norm * (len(_SPARK_CHARS) - 1))
        ch = _SPARK_CHARS[idx]
        if v >= 80:
            style = "bold red"
        elif v >= 60:
            style = "yellow"
        else:
            style = "green"
        text.append(ch, style=style)
    return text


def _history_series_panel(
    label: str,
    values: List[float],
    timestamps: List[float],
    unit: str = "%",
    border_style: str = "blue",
    width: int = 60,
) -> Panel:
    if not values:
        return Panel(Text("No data recorded yet.", style="dim"), title=f"[bold]{label}[/bold]")

    current = values[-1]
    avg = sum(values) / len(values)
    peak = max(values)

    stats_row = Text()
    stats_row.append(f"now {current:.1f}{unit}", style=_pct_colour(current))
    stats_row.append(f"  avg {avg:.1f}{unit}", style="cyan")
    stats_row.append(f"  peak {peak:.1f}{unit}", style="bold magenta")

    if timestamps:
        span_secs = timestamps[-1] - timestamps[0]
        if span_secs >= 3600:
            span_str = f"{span_secs/3600:.1f}h"
        elif span_secs >= 60:
            span_str = f"{span_secs/60:.0f}m"
        else:
            span_str = f"{span_secs:.0f}s"
        stats_row.append(f"  over {span_str}", style="dim")

    spark = _sparkline(values, width=width)

    table = Table.grid(padding=(0, 0))
    table.add_row(spark)
    table.add_row(stats_row)

    return Panel(table, title=f"[bold]{label}[/bold]", border_style=border_style)


def print_history(snaps: List[Snapshot], cfg: Config) -> None:
    """Print sparkline trend charts for all key metrics."""
    if not snaps:
        console.print("[dim]No recorded history found. Run `syswatch record` first.[/dim]")
        return

    timestamps = [s.timestamp for s in snaps]
    cpu_vals = [s.cpu.percent_total for s in snaps]
    mem_vals = [s.memory.percent for s in snaps]
    load_vals = [s.cpu.load_avg[0] for s in snaps]

    console.print()
    console.print(Rule("[bold]syswatch history[/bold]", style="dim"))
    console.print(f"[dim]{len(snaps)} snapshots[/dim]\n")

    console.print(_history_series_panel("CPU %", cpu_vals, timestamps, border_style="blue"))
    console.print(_history_series_panel("Memory %", mem_vals, timestamps, border_style="magenta"))

    # Load average (normalise against CPU count)
    import psutil
    cpu_count = psutil.cpu_count() or 1
    load_norm = [v / cpu_count * 100 for v in load_vals]
    console.print(
        _history_series_panel("Load avg (1m, % of cores)", load_norm, timestamps, border_style="yellow")
    )

    # Per-disk history
    mount_sets: dict[str, List[float]] = {}
    for s in snaps:
        seen = set()
        for d in s.disks:
            mount_sets.setdefault(d.mountpoint, []).append(d.percent)
            seen.add(d.mountpoint)
    for mount, vals in mount_sets.items():
        console.print(
            _history_series_panel(f"Disk {mount}", vals, timestamps, border_style="yellow")
        )

    console.print()


def print_alerts(alerts: list) -> None:
    """Pretty-print a list of Alert objects."""
    if not alerts:
        console.print("[dim]No alerts in log.[/dim]")
        return

    table = Table(show_header=True, header_style="bold dim", box=None, padding=(0, 1))
    table.add_column("Time", style="dim", no_wrap=True)
    table.add_column("Level")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", justify="right")
    table.add_column("Threshold", justify="right")
    table.add_column("Message")

    for a in alerts:
        ts_str = datetime.datetime.fromtimestamp(a.ts).strftime("%m-%d %H:%M:%S")
        level_style = "bold red" if a.level == "crit" else "yellow"
        table.add_row(
            ts_str,
            Text(a.level.upper(), style=level_style),
            a.metric,
            f"{a.value:.1f}%",
            f"{a.threshold:.0f}%",
            a.message,
        )

    console.print(Panel(table, title="[bold]Alert Log[/bold]", border_style="red"))
