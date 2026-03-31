"""Persistent snapshot recorder backed by SQLite."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional, Tuple

from .monitor import (
    CPUStats,
    DiskStats,
    MemoryStats,
    Monitor,
    NetworkStats,
    ProcessInfo,
    Snapshot,
)

_DEFAULT_DB = Path.home() / ".local" / "share" / "syswatch" / "history.db"

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS snapshots (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        REAL    NOT NULL,
    cpu_pct   REAL    NOT NULL,
    mem_pct   REAL    NOT NULL,
    load1     REAL    NOT NULL,
    load5     REAL    NOT NULL,
    load15    REAL    NOT NULL,
    payload   TEXT    NOT NULL   -- full JSON blob
);
CREATE INDEX IF NOT EXISTS idx_ts ON snapshots (ts);
"""


def _snap_to_row(snap: Snapshot) -> Tuple:
    payload = json.dumps(
        {
            "cpu": asdict(snap.cpu),
            "memory": asdict(snap.memory),
            "disks": [asdict(d) for d in snap.disks],
            "network": [asdict(n) for n in snap.network],
            "top_procs": [asdict(p) for p in snap.top_procs],
        }
    )
    return (
        snap.timestamp,
        snap.cpu.percent_total,
        snap.memory.percent,
        snap.cpu.load_avg[0],
        snap.cpu.load_avg[1],
        snap.cpu.load_avg[2],
        payload,
    )


def _row_to_snap(row: sqlite3.Row) -> Snapshot:
    data = json.loads(row["payload"])
    cpu_d = data["cpu"]
    return Snapshot(
        timestamp=row["ts"],
        cpu=CPUStats(
            percent_total=cpu_d["percent_total"],
            percent_per_core=cpu_d["percent_per_core"],
            freq_mhz=cpu_d["freq_mhz"],
            load_avg=tuple(cpu_d["load_avg"]),
        ),
        memory=MemoryStats(**data["memory"]),
        disks=[DiskStats(**d) for d in data["disks"]],
        network=[NetworkStats(**n) for n in data["network"]],
        top_procs=[ProcessInfo(**p) for p in data["top_procs"]],
    )


class Recorder:
    """Records and queries snapshots in a local SQLite database."""

    def __init__(self, db_path: Path = _DEFAULT_DB) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_CREATE_SQL)
        self._conn.commit()

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def record(self, snap: Snapshot) -> int:
        """Insert a snapshot; return its row id."""
        cur = self._conn.execute(
            "INSERT INTO snapshots (ts, cpu_pct, mem_pct, load1, load5, load15, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            _snap_to_row(snap),
        )
        self._conn.commit()
        return cur.lastrowid

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def recent(self, n: int = 60) -> List[Snapshot]:
        """Return the most recent *n* snapshots, oldest-first."""
        rows = self._conn.execute(
            "SELECT * FROM snapshots ORDER BY ts DESC LIMIT ?", (n,)
        ).fetchall()
        return [_row_to_snap(r) for r in reversed(rows)]

    def since(self, seconds: float) -> List[Snapshot]:
        """Return all snapshots taken in the last *seconds* seconds."""
        cutoff = time.time() - seconds
        rows = self._conn.execute(
            "SELECT * FROM snapshots WHERE ts >= ? ORDER BY ts ASC", (cutoff,)
        ).fetchall()
        return [_row_to_snap(r) for r in rows]

    def range(self, start: float, end: float) -> List[Snapshot]:
        rows = self._conn.execute(
            "SELECT * FROM snapshots WHERE ts >= ? AND ts <= ? ORDER BY ts ASC",
            (start, end),
        ).fetchall()
        return [_row_to_snap(r) for r in rows]

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]

    def oldest_ts(self) -> Optional[float]:
        row = self._conn.execute("SELECT MIN(ts) FROM snapshots").fetchone()
        return row[0] if row else None

    def newest_ts(self) -> Optional[float]:
        row = self._conn.execute("SELECT MAX(ts) FROM snapshots").fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------

    def prune(self, keep_days: float = 7.0) -> int:
        """Delete snapshots older than *keep_days*. Returns rows deleted."""
        cutoff = time.time() - keep_days * 86400
        cur = self._conn.execute("DELETE FROM snapshots WHERE ts < ?", (cutoff,))
        self._conn.commit()
        return cur.rowcount

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Recorder":
        return self

    def __exit__(self, *_) -> None:
        self.close()
