"""Configuration dataclass for syswatch."""

from dataclasses import dataclass, field
from typing import List


@dataclass
class Config:
    refresh_interval: float = 2.0      # seconds between live refreshes
    max_procs: int = 15                # max processes shown in `top` command
    cpu_warn_pct: float = 80.0         # CPU % threshold for warning colour
    mem_warn_pct: float = 80.0         # Memory % threshold for warning colour
    disk_warn_pct: float = 85.0        # Disk % threshold for warning colour
    net_interfaces: List[str] = field(default_factory=list)  # empty = all

    def validate(self) -> None:
        if self.refresh_interval < 0.5:
            raise ValueError("refresh_interval must be >= 0.5 seconds")
        if self.max_procs < 1:
            raise ValueError("max_procs must be >= 1")
        for attr in ("cpu_warn_pct", "mem_warn_pct", "disk_warn_pct"):
            val = getattr(self, attr)
            if not (0.0 < val <= 100.0):
                raise ValueError(f"{attr} must be between 0 and 100")
