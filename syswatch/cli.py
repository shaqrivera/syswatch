"""CLI entry point for syswatch."""

from __future__ import annotations

import argparse
import sys
import time

from rich.live import Live

from . import __version__
from .config import Config
from .display import console, live_render, print_alerts, print_history, print_snapshot, print_top
from .monitor import Monitor


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="syswatch",
        description="Terminal system monitor — CPU, memory, disk, network, processes.",
    )
    parser.add_argument("--version", action="version", version=f"syswatch {__version__}")

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    # ---- snapshot --------------------------------------------------------
    sub.add_parser("snapshot", aliases=["snap", "s"], help="Print a one-time report.")

    # ---- live ------------------------------------------------------------
    live_p = sub.add_parser("live", aliases=["l"], help="Live-refreshing dashboard.")
    live_p.add_argument("-i", "--interval", type=float, default=2.0, metavar="SEC",
                        help="Refresh interval in seconds (default: 2.0).")
    live_p.add_argument("-d", "--duration", type=float, default=0.0, metavar="SEC",
                        help="Run for this many seconds then exit (0 = run until Ctrl-C).")

    # ---- top -------------------------------------------------------------
    top_p = sub.add_parser("top", aliases=["t"], help="Show top N processes by CPU.")
    top_p.add_argument("-n", "--num", type=int, default=20, metavar="N",
                       help="Number of processes to display (default: 20).")
    top_p.add_argument("-w", "--watch", action="store_true",
                       help="Continuously refresh. Press Ctrl-C to stop.")
    top_p.add_argument("-i", "--interval", type=float, default=2.0, metavar="SEC",
                       help="Refresh interval when --watch is set (default: 2.0).")

    # ---- record ----------------------------------------------------------
    rec_p = sub.add_parser("record", aliases=["rec", "r"],
                            help="Continuously record metrics to the history database.")
    rec_p.add_argument("-i", "--interval", type=float, default=10.0, metavar="SEC",
                       help="Seconds between recordings (default: 10).")
    rec_p.add_argument("-d", "--duration", type=float, default=0.0, metavar="SEC",
                       help="Record for this many seconds then exit (0 = run until Ctrl-C).")
    rec_p.add_argument("--prune-days", type=float, default=7.0, metavar="DAYS",
                       help="Delete history older than this many days on startup (default: 7).")
    rec_p.add_argument("--db", type=str, default="", metavar="PATH",
                       help="Path to SQLite database file (default: ~/.local/share/syswatch/history.db).")

    # ---- history ---------------------------------------------------------
    hist_p = sub.add_parser("history", aliases=["hist", "h"],
                             help="Show sparkline trend charts from recorded history.")
    hist_p.add_argument("-n", "--num", type=int, default=120, metavar="N",
                        help="Number of most-recent snapshots to plot (default: 120).")
    hist_p.add_argument("--db", type=str, default="", metavar="PATH",
                        help="Path to SQLite database file.")

    # ---- alerts ----------------------------------------------------------
    alert_p = sub.add_parser("alerts", aliases=["a"],
                              help="Show recent alert log entries.")
    alert_p.add_argument("-n", "--num", type=int, default=50, metavar="N",
                         help="Number of recent alerts to show (default: 50).")

    return parser


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

def cmd_snapshot(args: argparse.Namespace, cfg: Config) -> int:
    monitor = Monitor(max_procs=cfg.max_procs)
    monitor.snapshot()
    time.sleep(0.5)
    snap = monitor.snapshot()
    print_snapshot(snap, cfg)
    return 0


def cmd_live(args: argparse.Namespace, cfg: Config) -> int:
    cfg.refresh_interval = args.interval
    monitor = Monitor(max_procs=cfg.max_procs)
    monitor.snapshot()

    start = time.time()
    try:
        with Live(console=console, refresh_per_second=1, screen=True) as live:
            while True:
                snap = monitor.snapshot()
                live.update(live_render(snap, cfg))
                if args.duration and (time.time() - start) >= args.duration:
                    break
                time.sleep(cfg.refresh_interval)
    except KeyboardInterrupt:
        pass
    return 0


def cmd_top(args: argparse.Namespace, cfg: Config) -> int:
    monitor = Monitor(max_procs=args.num)
    monitor.snapshot()

    if args.watch:
        try:
            with Live(console=console, refresh_per_second=1, screen=True) as live:
                while True:
                    snap = monitor.snapshot()
                    live.update(live_render(snap, cfg))
                    time.sleep(args.interval)
        except KeyboardInterrupt:
            pass
    else:
        time.sleep(0.5)
        snap = monitor.snapshot()
        print_top(snap.top_procs, args.num)

    return 0


def cmd_record(args: argparse.Namespace, cfg: Config) -> int:
    from pathlib import Path
    from .recorder import Recorder, _DEFAULT_DB
    from .alerts import AlertEngine

    db_path = Path(args.db) if args.db else _DEFAULT_DB

    def _on_alert(alert):
        ts = __import__("datetime").datetime.fromtimestamp(alert.ts).strftime("%H:%M:%S")
        level_colour = "bold red" if alert.level == "crit" else "yellow"
        console.print(
            f"[dim]{ts}[/dim] [[{level_colour}]{alert.level.upper()}[/{level_colour}]] {alert.message}"
        )

    with Recorder(db_path) as rec:
        rec.prune(keep_days=args.prune_days)
        engine = AlertEngine(cfg, on_alert=_on_alert)
        monitor = Monitor(max_procs=cfg.max_procs)
        monitor.snapshot()   # prime

        count = rec.count()
        console.print(
            f"[dim]Recording to {db_path} (existing rows: {count}, interval: {args.interval}s).[/dim]"
        )
        console.print("[dim]Press Ctrl-C to stop.[/dim]\n")

        start = time.time()
        try:
            while True:
                snap = monitor.snapshot()
                row_id = rec.record(snap)
                alerts = engine.evaluate(snap)
                ts_str = __import__("datetime").datetime.fromtimestamp(snap.timestamp).strftime("%H:%M:%S")
                console.print(
                    f"[dim]{ts_str}[/dim]  "
                    f"cpu [green]{snap.cpu.percent_total:.1f}%[/green]  "
                    f"mem [magenta]{snap.memory.percent:.1f}%[/magenta]  "
                    f"load [cyan]{snap.cpu.load_avg[0]:.2f}[/cyan]"
                    + (f"  [yellow]{len(alerts)} alert(s)[/yellow]" if alerts else ""),
                    highlight=False,
                )
                if args.duration and (time.time() - start) >= args.duration:
                    break
                time.sleep(args.interval)
        except KeyboardInterrupt:
            console.print("\n[dim]Recording stopped.[/dim]")

    return 0


def cmd_history(args: argparse.Namespace, cfg: Config) -> int:
    from pathlib import Path
    from .recorder import Recorder, _DEFAULT_DB

    db_path = Path(args.db) if args.db else _DEFAULT_DB
    if not db_path.exists():
        console.print(f"[dim]No history database found at {db_path}.[/dim]")
        console.print("[dim]Run `syswatch record` first to start collecting data.[/dim]")
        return 1

    with Recorder(db_path) as rec:
        snaps = rec.recent(args.num)

    print_history(snaps, cfg)
    return 0


def cmd_alerts(args: argparse.Namespace, cfg: Config) -> int:
    from .alerts import AlertEngine

    engine = AlertEngine(cfg)
    alerts = engine.load_log(args.num)
    print_alerts(alerts)
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    cfg = Config()

    dispatch = {
        "snapshot": cmd_snapshot, "snap": cmd_snapshot, "s": cmd_snapshot,
        "live": cmd_live,         "l":    cmd_live,
        "top":  cmd_top,          "t":    cmd_top,
        "record": cmd_record,     "rec":  cmd_record,  "r": cmd_record,
        "history": cmd_history,   "hist": cmd_history, "h": cmd_history,
        "alerts": cmd_alerts,     "a":    cmd_alerts,
    }

    handler = dispatch.get(args.command)
    if handler:
        return handler(args, cfg)

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
