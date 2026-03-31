"""Tests for syswatch.recorder."""

import time
from pathlib import Path

import pytest

from syswatch.recorder import Recorder
from syswatch.monitor import Monitor


@pytest.fixture
def tmp_recorder(tmp_path):
    db = tmp_path / "test_history.db"
    with Recorder(db) as rec:
        yield rec


@pytest.fixture(scope="module")
def sample_snap():
    m = Monitor(max_procs=3)
    m.snapshot()
    time.sleep(0.3)
    return m.snapshot()


def test_recorder_starts_empty(tmp_recorder):
    assert tmp_recorder.count() == 0


def test_record_inserts_row(tmp_recorder, sample_snap):
    row_id = tmp_recorder.record(sample_snap)
    assert row_id == 1
    assert tmp_recorder.count() == 1


def test_recent_returns_snapshots(tmp_recorder, sample_snap):
    tmp_recorder.record(sample_snap)
    tmp_recorder.record(sample_snap)
    snaps = tmp_recorder.recent(10)
    assert len(snaps) >= 2


def test_recent_oldest_first(tmp_path, sample_snap):
    """Snapshots from recent() should be ordered oldest → newest."""
    db = tmp_path / "order.db"
    m = Monitor(max_procs=2)
    with Recorder(db) as rec:
        for _ in range(3):
            snap = m.snapshot()
            time.sleep(0.05)
            rec.record(snap)
        snaps = rec.recent(10)
    timestamps = [s.timestamp for s in snaps]
    assert timestamps == sorted(timestamps)


def test_since_filters_by_time(tmp_path, sample_snap):
    db = tmp_path / "since.db"
    with Recorder(db) as rec:
        rec.record(sample_snap)
        snaps = rec.since(seconds=60)
        assert len(snaps) >= 1

        snaps_old = rec.since(seconds=0.001)
        assert len(snaps_old) == 0


def test_oldest_newest_ts(tmp_recorder, sample_snap):
    assert tmp_recorder.oldest_ts() is None
    tmp_recorder.record(sample_snap)
    assert tmp_recorder.oldest_ts() is not None
    assert tmp_recorder.newest_ts() is not None
    assert tmp_recorder.oldest_ts() <= tmp_recorder.newest_ts()


def test_prune_removes_old(tmp_path, sample_snap):
    db = tmp_path / "prune.db"
    with Recorder(db) as rec:
        rec.record(sample_snap)
        assert rec.count() == 1
        # Prune keeping only last 0 days → removes everything
        deleted = rec.prune(keep_days=0.0)
        assert deleted == 1
        assert rec.count() == 0


def test_roundtrip_preserves_values(tmp_path, sample_snap):
    db = tmp_path / "roundtrip.db"
    with Recorder(db) as rec:
        rec.record(sample_snap)
        snaps = rec.recent(1)
    restored = snaps[0]
    assert abs(restored.timestamp - sample_snap.timestamp) < 0.01
    assert abs(restored.cpu.percent_total - sample_snap.cpu.percent_total) < 0.01
    assert abs(restored.memory.percent - sample_snap.memory.percent) < 0.01
    assert len(restored.disks) == len(sample_snap.disks)
    assert len(restored.network) == len(sample_snap.network)


def test_context_manager_closes(tmp_path, sample_snap):
    db = tmp_path / "ctx.db"
    with Recorder(db) as rec:
        rec.record(sample_snap)
    # After __exit__, connection should be closed — re-opening should still work
    with Recorder(db) as rec2:
        assert rec2.count() == 1
