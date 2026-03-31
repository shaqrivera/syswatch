"""Tests for syswatch.config."""

import pytest

from syswatch.config import Config


def test_defaults():
    cfg = Config()
    assert cfg.refresh_interval == 2.0
    assert cfg.max_procs == 15
    assert cfg.cpu_warn_pct == 80.0
    assert cfg.mem_warn_pct == 80.0
    assert cfg.disk_warn_pct == 85.0
    assert cfg.net_interfaces == []


def test_validate_ok():
    cfg = Config(refresh_interval=1.0, max_procs=5, cpu_warn_pct=75.0)
    cfg.validate()  # should not raise


def test_validate_interval_too_small():
    cfg = Config(refresh_interval=0.1)
    with pytest.raises(ValueError, match="refresh_interval"):
        cfg.validate()


def test_validate_max_procs_zero():
    cfg = Config(max_procs=0)
    with pytest.raises(ValueError, match="max_procs"):
        cfg.validate()


@pytest.mark.parametrize("attr", ["cpu_warn_pct", "mem_warn_pct", "disk_warn_pct"])
def test_validate_warn_pct_out_of_range(attr):
    cfg = Config(**{attr: 0.0})
    with pytest.raises(ValueError, match=attr):
        cfg.validate()

    cfg2 = Config(**{attr: 101.0})
    with pytest.raises(ValueError, match=attr):
        cfg2.validate()


def test_custom_net_interfaces():
    cfg = Config(net_interfaces=["eth0", "lo"])
    assert "eth0" in cfg.net_interfaces
