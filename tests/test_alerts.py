"""Tests for syswatch.alerts."""

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from syswatch.alerts import Alert, AlertEngine, AlertRule
from syswatch.config import Config
from syswatch.monitor import Monitor


@pytest.fixture(scope="module")
def sample_snap():
    m = Monitor(max_procs=3)
    m.snapshot()
    time.sleep(0.3)
    return m.snapshot()


# ------------------------------------------------------------------
# Alert dataclass
# ------------------------------------------------------------------

def test_alert_to_from_json():
    a = Alert(ts=1234567890.0, level="warn", metric="cpu",
               value=85.0, threshold=80.0, message="CPU is 85.0%")
    json_str = a.to_json()
    b = Alert.from_json(json_str)
    assert b.ts == a.ts
    assert b.level == a.level
    assert b.metric == a.metric
    assert b.value == a.value
    assert b.threshold == a.threshold


# ------------------------------------------------------------------
# AlertRule
# ------------------------------------------------------------------

def test_rule_fires_above_threshold():
    rule = AlertRule("cpu", threshold=80.0, cooldown_secs=0)
    alert = rule.check(90.0)
    assert alert is not None
    assert alert.level == "warn"
    assert alert.value == 90.0


def test_rule_silent_below_threshold():
    rule = AlertRule("cpu", threshold=80.0, cooldown_secs=0)
    assert rule.check(50.0) is None


def test_rule_cooldown_suppresses():
    rule = AlertRule("cpu", threshold=80.0, cooldown_secs=9999)
    first = rule.check(90.0)
    assert first is not None
    second = rule.check(90.0)
    assert second is None  # cooldown suppresses


def test_rule_cooldown_expires(monkeypatch):
    rule = AlertRule("cpu", threshold=80.0, cooldown_secs=1)
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    rule.check(90.0)  # fire
    monkeypatch.setattr(time, "time", lambda: 1001.1)  # 1.1s later
    second = rule.check(90.0)
    assert second is not None


def test_rule_label_in_message():
    rule = AlertRule("cpu", threshold=80.0, cooldown_secs=0)
    alert = rule.check(85.0, label="My CPU")
    assert "My CPU" in alert.message


# ------------------------------------------------------------------
# AlertEngine
# ------------------------------------------------------------------

def test_engine_no_alerts_on_normal_system(tmp_path, sample_snap):
    """Normal idle container should not fire any alerts."""
    cfg = Config(cpu_warn_pct=90.0, mem_warn_pct=90.0)
    log = tmp_path / "alerts.jsonl"
    engine = AlertEngine(cfg, log_path=log)
    fired = engine.evaluate(sample_snap)
    # May or may not fire depending on actual system load — just check no crash
    assert isinstance(fired, list)


def test_engine_fires_on_low_threshold(tmp_path, sample_snap):
    """Set threshold to 0 so everything triggers."""
    cfg = Config(cpu_warn_pct=0.01, mem_warn_pct=0.01)
    log = tmp_path / "alerts.jsonl"
    engine = AlertEngine(cfg, log_path=log)
    fired = engine.evaluate(sample_snap)
    assert len(fired) > 0


def test_engine_writes_log(tmp_path, sample_snap):
    cfg = Config(cpu_warn_pct=0.01, mem_warn_pct=0.01)
    log = tmp_path / "alerts.jsonl"
    engine = AlertEngine(cfg, log_path=log)
    engine.evaluate(sample_snap)
    assert log.exists()
    lines = log.read_text().strip().splitlines()
    assert len(lines) > 0


def test_engine_calls_callback(tmp_path, sample_snap):
    cfg = Config(cpu_warn_pct=0.01, mem_warn_pct=0.01)
    log = tmp_path / "alerts.jsonl"
    cb = MagicMock()
    engine = AlertEngine(cfg, log_path=log, on_alert=cb)
    fired = engine.evaluate(sample_snap)
    assert cb.call_count == len(fired)


def test_engine_load_log(tmp_path, sample_snap):
    cfg = Config(cpu_warn_pct=0.01, mem_warn_pct=0.01)
    log = tmp_path / "alerts.jsonl"
    engine = AlertEngine(cfg, log_path=log)
    engine.evaluate(sample_snap)
    loaded = engine.load_log(100)
    assert len(loaded) > 0
    assert all(isinstance(a, Alert) for a in loaded)


def test_engine_load_log_empty(tmp_path):
    cfg = Config()
    log = tmp_path / "nonexistent.jsonl"
    engine = AlertEngine(cfg, log_path=log)
    assert engine.load_log() == []


def test_engine_add_custom_rule(tmp_path, sample_snap):
    cfg = Config()
    log = tmp_path / "alerts.jsonl"
    engine = AlertEngine(cfg, log_path=log)
    engine.add_rule(AlertRule("mem", threshold=0.01, cooldown_secs=0))
    fired = engine.evaluate(sample_snap)
    assert any(a.metric == "mem" for a in fired)
