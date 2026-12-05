import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest
import features
import run_all


@pytest.mark.parametrize("script,args,feature", [
    ("cmcc_luck.py", [], "luck"), ("cmcc_cut.py", [], "cut"),
    ("cmcc_fj_clock.py", [], "fjclock"), ("cmcc_coc.py", [], "coc"),
    ("cmcc_coc.py", ["--lucky3"], "coclucky"), ("cmcc_qqt.py", [], "qqt"),
    ("cmcc_satisfaction.py", [], "satisfaction"),
    ("cmcc_flipcard.py", [], "flipcard"), ("cmcc_zhangzhou.py", [], "flipcard"),
])
def test_direct_entry_blocks_without_credentials(script, args, feature):
    env = os.environ.copy()
    env.pop("CMCC_ENABLE_WIP", None)
    proc = subprocess.run([sys.executable, script, *args], env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=20)
    assert proc.returncode == 0
    assert "开发中" in proc.stdout
    assert "CMCC_ENABLE_WIP=" + feature in proc.stdout


def test_explicit_opt_in_is_selective_and_dynamic(monkeypatch, capsys):
    monkeypatch.delenv("CMCC_ENABLE_WIP", raising=False)
    assert features.is_wip("coc") and features.blocked("coc")
    monkeypatch.setenv("CMCC_ENABLE_WIP", " coclucky, luck ")
    assert not features.blocked("coclucky")
    assert features.blocked("coc")
    monkeypatch.setenv("CMCC_ENABLE_WIP", "*")
    assert all(not features.blocked(key) for key in features.WIP_FEATURES)
    assert not features.is_wip("qwhd")


def test_run_all_skips_wip_and_runs_stable(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("CMCC_ENABLE_WIP", raising=False)
    config = tmp_path / "config"
    config.mkdir()
    (config / "test.json").write_text("{}", encoding="utf-8")
    for key in ("qwhd", "bass", "qqt"):
        monkeypatch.setitem(run_all.PLATFORMS, key, {**run_all.PLATFORMS[key], "dir": config})
    monkeypatch.setattr(run_all, "load_policy", lambda: {})
    monkeypatch.setattr(sys, "argv", ["run_all.py", "--platform", "all", "--qqt", "--luck", "--dry-run"])
    called = []
    def fake_platform(key, *args, **kwargs):
        called.append(key)
        return [(key, "test", True, 0)]
    monkeypatch.setattr(run_all, "run_platform", fake_platform)
    monkeypatch.setattr(run_all, "run_script", mock.Mock(side_effect=AssertionError("unexpected process")))
    run_all.main()
    assert called == ["qwhd", "bass"]
    out = capsys.readouterr().out
    assert "全球通" in out and "优惠专区抽奖" in out and out.count("开发中") == 2


def test_platform_enable_reaches_runner(monkeypatch):
    monkeypatch.setenv("CMCC_ENABLE_WIP", "qqt")
    runner = mock.Mock(return_value=("test", True, 0, ""))
    monkeypatch.setattr(run_all, "run_one", runner)
    run_all.run_platform("qqt", [Path("test.json")], True, [])
    runner.assert_called_once()
