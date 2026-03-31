"""Threshold-based alert engine with cooldown and persistent log."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from .config import Config
from .monitor import Snapshot

_DEFAULT_LOG = Path.home() / ".local" / "share" / "syswatch" / "alerts.jsonl"


@dataclass
class Alert:
    ts: float
    level: str          # "warn" | "crit"
    metric: str         # e.g. "cpu", "mem", "disk:/", "net:eth0"
    value: float
    threshold: float
    message: str

    def to_json(self) -> str:
        return json.dumps(self.__dict__)

    @classmethod
    def from_json(cls, line: str) -> "Alert":
        return cls(**json.loads(line))


@dataclass
class AlertRule:
    metric: str
    threshold: float
    level: str = "warn"
    cooldown_secs: float = 300.0   # minimum seconds between repeated alerts
    _last_fired: float = field(default=0.0, repr=False, compare=False)

    def check(self, value: float, label: str = "") -> Optional[Alert]:
        now = time.time()
        if value < self.threshold:
            return None
        if (now - self._last_fired) < self.cooldown_secs:
            return None
        self._last_fired = now
        desc = label or self.metric
        return Alert(
            ts=now,
            level=self.level,
            metric=self.metric,
            value=round(value, 2),
            threshold=self.threshold,
            message=f"{desc} is {value:.1f}% (threshold {self.threshold:.0f}%)",
        )


class AlertEngine:
    """Evaluates rules against a snapshot and writes fired alerts to a log."""

    def __init__(
        self,
        cfg: Config,
        log_path: Path = _DEFAULT_LOG,
        on_alert: Optional[Callable[[Alert], None]] = None,
    ) -> None:
        self._log_path = log_path
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        self._on_alert = on_alert

        # Build default rules from config thresholds
        self._rules: List[AlertRule] = [
            AlertRule("cpu",  cfg.cpu_warn_pct,  level="warn",  cooldown_secs=120),
            AlertRule("cpu",  min(cfg.cpu_warn_pct + 15, 100), level="crit", cooldown_secs=60),
            AlertRule("mem",  cfg.mem_warn_pct,  level="warn",  cooldown_secs=120),
            AlertRule("mem",  min(cfg.mem_warn_pct + 15, 100), level="crit", cooldown_secs=60),
            AlertRule("swap", 50.0,               level="warn",  cooldown_secs=300),
            AlertRule("swap", 80.0,               level="crit",  cooldown_secs=120),
        ]

    def add_rule(self, rule: AlertRule) -> None:
        self._rules.append(rule)

    def evaluate(self, snap: Snapshot) -> List[Alert]:
        """Check all rules against *snap*; fire and log any triggered alerts."""
        fired: List[Alert] = []

        cpu_val = snap.cpu.percent_total
        mem_val = snap.memory.percent
        swap_val = snap.memory.swap_percent

        metric_values = {"cpu": cpu_val, "mem": mem_val, "swap": swap_val}

        # Per-disk rules (dynamic)
        disk_rules: List[AlertRule] = []
        for d in snap.disks:
            disk_rules.append(
                AlertRule(f"disk:{d.mountpoint}", 85.0, level="warn", cooldown_secs=300)
            )
            disk_rules.append(
                AlertRule(f"disk:{d.mountpoint}", 95.0, level="crit", cooldown_secs=120)
            )

        all_rules = self._rules + disk_rules

        for rule in all_rules:
            if rule.metric.startswith("disk:"):
                mount = rule.metric[5:]
                val = next(
                    (d.percent for d in snap.disks if d.mountpoint == mount), None
                )
                if val is None:
                    continue
                alert = rule.check(val, label=f"Disk {mount}")
            else:
                val = metric_values.get(rule.metric)
                if val is None:
                    continue
                labels = {"cpu": "CPU", "mem": "Memory", "swap": "Swap"}
                alert = rule.check(val, label=labels.get(rule.metric, rule.metric))

            if alert:
                fired.append(alert)
                self._write(alert)
                if self._on_alert:
                    self._on_alert(alert)

        return fired

    def _write(self, alert: Alert) -> None:
        with open(self._log_path, "a") as f:
            f.write(alert.to_json() + "\n")

    def load_log(self, n: int = 100) -> List[Alert]:
        """Read the last *n* alert log entries."""
        if not self._log_path.exists():
            return []
        lines = self._log_path.read_text().splitlines()
        return [Alert.from_json(l) for l in lines[-n:] if l.strip()]
