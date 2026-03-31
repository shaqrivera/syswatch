"""System metrics collection using psutil."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import psutil


@dataclass
class CPUStats:
    percent_total: float
    percent_per_core: List[float]
    freq_mhz: Optional[float]
    load_avg: Tuple[float, float, float]  # 1, 5, 15 min


@dataclass
class MemoryStats:
    total_bytes: int
    available_bytes: int
    used_bytes: int
    percent: float
    swap_total_bytes: int
    swap_used_bytes: int
    swap_percent: float


@dataclass
class DiskStats:
    device: str
    mountpoint: str
    total_bytes: int
    used_bytes: int
    free_bytes: int
    percent: float
    fstype: str


@dataclass
class NetworkStats:
    interface: str
    bytes_sent: int
    bytes_recv: int
    packets_sent: int
    packets_recv: int
    # rates (bytes/sec) — only populated on successive calls
    send_rate: float = 0.0
    recv_rate: float = 0.0


@dataclass
class ProcessInfo:
    pid: int
    name: str
    cpu_percent: float
    mem_percent: float
    status: str
    username: str
    rss_bytes: int


@dataclass
class Snapshot:
    timestamp: float
    cpu: CPUStats
    memory: MemoryStats
    disks: List[DiskStats]
    network: List[NetworkStats]
    top_procs: List[ProcessInfo]


class Monitor:
    """Collects system metrics; tracks previous network counters for rate calc."""

    def __init__(self, interfaces: Optional[List[str]] = None, max_procs: int = 15):
        self._interfaces = interfaces or []
        self._max_procs = max_procs
        self._prev_net: Optional[Dict[str, psutil._common.snetio]] = None
        self._prev_net_time: float = 0.0
        # Prime CPU percent (first call always returns 0)
        psutil.cpu_percent(interval=None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def snapshot(self) -> Snapshot:
        return Snapshot(
            timestamp=time.time(),
            cpu=self._cpu(),
            memory=self._memory(),
            disks=self._disks(),
            network=self._network(),
            top_procs=self._top_procs(),
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _cpu(self) -> CPUStats:
        freq = psutil.cpu_freq()
        load = psutil.getloadavg()
        return CPUStats(
            percent_total=psutil.cpu_percent(interval=None),
            percent_per_core=psutil.cpu_percent(interval=None, percpu=True),
            freq_mhz=freq.current if freq else None,
            load_avg=(load[0], load[1], load[2]),
        )

    def _memory(self) -> MemoryStats:
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        return MemoryStats(
            total_bytes=vm.total,
            available_bytes=vm.available,
            used_bytes=vm.used,
            percent=vm.percent,
            swap_total_bytes=sw.total,
            swap_used_bytes=sw.used,
            swap_percent=sw.percent,
        )

    def _disks(self) -> List[DiskStats]:
        result = []
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except PermissionError:
                continue
            result.append(
                DiskStats(
                    device=part.device,
                    mountpoint=part.mountpoint,
                    total_bytes=usage.total,
                    used_bytes=usage.used,
                    free_bytes=usage.free,
                    percent=usage.percent,
                    fstype=part.fstype,
                )
            )
        return result

    def _network(self) -> List[NetworkStats]:
        now = time.time()
        counters = psutil.net_io_counters(pernic=True)
        elapsed = now - self._prev_net_time if self._prev_net_time else 0.0

        result = []
        for iface, stats in counters.items():
            if self._interfaces and iface not in self._interfaces:
                continue
            send_rate = recv_rate = 0.0
            if self._prev_net and iface in self._prev_net and elapsed > 0:
                prev = self._prev_net[iface]
                send_rate = (stats.bytes_sent - prev.bytes_sent) / elapsed
                recv_rate = (stats.bytes_recv - prev.bytes_recv) / elapsed
            result.append(
                NetworkStats(
                    interface=iface,
                    bytes_sent=stats.bytes_sent,
                    bytes_recv=stats.bytes_recv,
                    packets_sent=stats.packets_sent,
                    packets_recv=stats.packets_recv,
                    send_rate=max(0.0, send_rate),
                    recv_rate=max(0.0, recv_rate),
                )
            )

        self._prev_net = counters
        self._prev_net_time = now
        return result

    def _top_procs(self) -> List[ProcessInfo]:
        procs = []
        for proc in psutil.process_iter(
            ["pid", "name", "cpu_percent", "memory_percent", "status", "username", "memory_info"]
        ):
            try:
                info = proc.info
                procs.append(
                    ProcessInfo(
                        pid=info["pid"],
                        name=info["name"] or "<unknown>",
                        cpu_percent=info["cpu_percent"] or 0.0,
                        mem_percent=info["memory_percent"] or 0.0,
                        status=info["status"] or "?",
                        username=info["username"] or "?",
                        rss_bytes=info["memory_info"].rss if info["memory_info"] else 0,
                    )
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        procs.sort(key=lambda p: p.cpu_percent, reverse=True)
        return procs[: self._max_procs]
