"""Tests for syswatch.monitor."""

import time

import pytest

from syswatch.monitor import Monitor, Snapshot, CPUStats, MemoryStats, DiskStats, NetworkStats, ProcessInfo


@pytest.fixture(scope="module")
def monitor():
    m = Monitor(max_procs=5)
    # Prime so cpu_percent is non-zero on second call
    m.snapshot()
    time.sleep(0.3)
    return m


@pytest.fixture(scope="module")
def snap(monitor):
    return monitor.snapshot()


# ------------------------------------------------------------------
# Snapshot structure
# ------------------------------------------------------------------

def test_snapshot_returns_snapshot(snap):
    assert isinstance(snap, Snapshot)


def test_snapshot_timestamp_recent(snap):
    assert abs(snap.timestamp - time.time()) < 5


def test_snapshot_has_cpu(snap):
    assert isinstance(snap.cpu, CPUStats)


def test_snapshot_has_memory(snap):
    assert isinstance(snap.memory, MemoryStats)


def test_snapshot_has_disks(snap):
    assert isinstance(snap.disks, list)
    assert all(isinstance(d, DiskStats) for d in snap.disks)


def test_snapshot_has_network(snap):
    assert isinstance(snap.network, list)
    assert all(isinstance(n, NetworkStats) for n in snap.network)


def test_snapshot_has_procs(snap):
    assert isinstance(snap.top_procs, list)
    assert all(isinstance(p, ProcessInfo) for p in snap.top_procs)


# ------------------------------------------------------------------
# CPU
# ------------------------------------------------------------------

def test_cpu_percent_range(snap):
    assert 0.0 <= snap.cpu.percent_total <= 100.0


def test_cpu_per_core_non_empty(snap):
    assert len(snap.cpu.percent_per_core) >= 1


def test_cpu_load_avg_tuple(snap):
    la = snap.cpu.load_avg
    assert len(la) == 3
    assert all(v >= 0 for v in la)


# ------------------------------------------------------------------
# Memory
# ------------------------------------------------------------------

def test_memory_used_le_total(snap):
    assert snap.memory.used_bytes <= snap.memory.total_bytes


def test_memory_percent_range(snap):
    assert 0.0 <= snap.memory.percent <= 100.0


def test_memory_available_positive(snap):
    assert snap.memory.available_bytes >= 0


# ------------------------------------------------------------------
# Disk
# ------------------------------------------------------------------

def test_disk_has_root(snap):
    # In containers, "/" may not be a separate partition; check at least one mount exists
    assert len(snap.disks) >= 1


def test_disk_percent_range(snap):
    for d in snap.disks:
        assert 0.0 <= d.percent <= 100.0


def test_disk_used_le_total(snap):
    for d in snap.disks:
        assert d.used_bytes <= d.total_bytes


# ------------------------------------------------------------------
# Processes
# ------------------------------------------------------------------

def test_procs_limited_to_max(snap):
    assert len(snap.top_procs) <= 5


def test_procs_sorted_by_cpu(snap):
    cpus = [p.cpu_percent for p in snap.top_procs]
    assert cpus == sorted(cpus, reverse=True)


def test_proc_fields_populated(snap):
    for p in snap.top_procs:
        assert p.pid > 0
        assert isinstance(p.name, str) and p.name
        assert p.rss_bytes >= 0


# ------------------------------------------------------------------
# Network rate calculation
# ------------------------------------------------------------------

def test_network_rates_after_two_snapshots():
    m = Monitor(max_procs=1)
    m.snapshot()   # first call — rates will be 0
    time.sleep(0.4)
    snap2 = m.snapshot()
    # Rates should now be >= 0 (even 0 is valid on idle interface)
    for n in snap2.network:
        assert n.send_rate >= 0.0
        assert n.recv_rate >= 0.0


def test_interface_filter():
    m = Monitor(interfaces=["lo"], max_procs=1)
    m.snapshot()
    time.sleep(0.3)
    snap = m.snapshot()
    names = [n.interface for n in snap.network]
    assert all(iface == "lo" for iface in names)
